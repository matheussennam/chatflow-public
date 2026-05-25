from __future__ import annotations

from collections import deque
from typing import Any

from app.core.errors import ValidationAppError

VALID_STEP_TYPES = {
    "SEND_MESSAGE",
    "SEND_BUTTONS",
    "SEND_LIST",
    "ASK_QUESTION",
    "CAPTURE_LEAD",
    "SEND_CATALOG",
    "SEND_COUPON",
    "SCHEDULE",
    "DELAY",
    "CONDITION",
    "HANDOFF",
    "HTTP_REQUEST",
}

# Step types where the engine waits for user input (can break loops)
_INTERACTIVE_TYPES = {"SEND_BUTTONS", "SEND_LIST", "ASK_QUESTION"}


def validate_flow_steps(steps: list[dict[str, Any]]) -> list[str]:
    """Validate flow step structure, references, reachability, loops, and handoff."""
    errors: list[str] = []
    step_count = len(steps)

    if step_count == 0:
        errors.append("Flow must have at least one step")
        return errors

    # ── Per-step structural checks ──────────────────────────────────

    has_handoff = False

    for idx, step in enumerate(steps):
        if not isinstance(step, dict):
            errors.append(f"Step {idx}: must be dict, got {type(step).__name__}")
            continue

        step_type = (step.get("type", "") or "").upper()
        if not step_type:
            errors.append(f"Step {idx}: missing type field")
            continue

        if step_type not in VALID_STEP_TYPES:
            errors.append(f"Step {idx}: invalid type {step_type}")
            continue

        if step_type == "HANDOFF":
            has_handoff = True

        ns = step.get("next_step")
        if ns is not None:
            try:
                ns_int = int(ns)
                if ns_int < 0 or ns_int >= step_count:
                    errors.append(f"Step {idx}: next_step={ns_int} out of range [0,{step_count - 1}]")
            except (ValueError, TypeError):
                errors.append(f"Step {idx}: next_step must be int")

        on_resp = step.get("on_response")
        if on_resp and isinstance(on_resp, dict):
            for key, target in on_resp.items():
                try:
                    t_int = int(target)
                    if t_int < 0 or t_int >= step_count:
                        errors.append(f"Step {idx}: on_response[{key}]={t_int} out of range")
                except (ValueError, TypeError):
                    errors.append(f"Step {idx}: on_response[{key}] must be int")

        if step_type == "CONDITION":
            cfg = step.get("config", {})
            for key in ["then_step", "else_step"]:
                val = cfg.get(key)
                if val is not None:
                    try:
                        v_int = int(val)
                        if v_int < 0 or v_int >= step_count:
                            errors.append(f"Step {idx}: {key}={v_int} out of range")
                    except (ValueError, TypeError):
                        errors.append(f"Step {idx}: {key} must be int")

    # Stop early if structural errors exist (graph checks need valid refs)
    if errors:
        return errors

    # ── Handoff requirement ─────────────────────────────────────────

    if not has_handoff:
        errors.append("Flow must have at least one HANDOFF step")

    # ── Reachability check (BFS from step 0) ────────────────────────

    adj = _build_adjacency(steps)
    visited = set()
    queue = deque([0])
    visited.add(0)
    while queue:
        node = queue.popleft()
        for neighbour in adj.get(node, []):
            if neighbour not in visited:
                visited.add(neighbour)
                queue.append(neighbour)

    for idx in range(step_count):
        if idx not in visited:
            errors.append(f"Step {idx}: unreachable from step 0")

    # ── Loop-without-exit check ─────────────────────────────────────
    # Find strongly connected components (cycles). A cycle is OK only if
    # it contains an interactive step or has an edge leading outside the cycle.

    sccs = _tarjan_scc(step_count, adj)
    for scc in sccs:
        if len(scc) < 2:
            continue  # single node — not a real cycle (self-loops checked separately)

        scc_set = set(scc)
        has_exit = False
        has_interactive = False

        for node in scc:
            step_type = (steps[node].get("type", "") or "").upper()
            if step_type in _INTERACTIVE_TYPES:
                has_interactive = True
                break
            for neighbour in adj.get(node, []):
                if neighbour not in scc_set:
                    has_exit = True
                    break
            if has_exit:
                break

        if not has_exit and not has_interactive:
            errors.append(f"Steps {sorted(scc)}: loop without exit or interactive step")

    return errors


def validate_flow_steps_strict(steps: list[dict[str, Any]]) -> None:
    """Validate flow steps and raise ValidationAppError if invalid."""
    errors = validate_flow_steps(steps)
    if errors:
        raise ValidationAppError(
            message="Flow validation failed",
            code="flow_validation_error",
            details={"errors": errors},
        )


# ── Graph helpers ───────────────────────────────────────────────────


def _build_adjacency(steps: list[dict[str, Any]]) -> dict[int, list[int]]:
    """Build adjacency list from steps. Includes implicit next (idx+1)."""
    adj: dict[int, list[int]] = {}
    step_count = len(steps)

    for idx, step in enumerate(steps):
        targets: list[int] = []
        step_type = (step.get("type", "") or "").upper()

        # Explicit next_step
        ns = step.get("next_step")
        if ns is not None:
            targets.append(int(ns))
        elif step_type not in ("HANDOFF",):
            # Implicit: fall through to idx + 1 (unless it's a terminal type)
            implicit_next = idx + 1
            if implicit_next < step_count:
                targets.append(implicit_next)

        # on_response branches
        on_resp = step.get("on_response")
        if on_resp and isinstance(on_resp, dict):
            for target in on_resp.values():
                t = int(target)
                if t not in targets:
                    targets.append(t)

        # condition branches
        if step_type == "CONDITION":
            cfg = step.get("config", {})
            for key in ["then_step", "else_step"]:
                val = cfg.get(key)
                if val is not None:
                    t = int(val)
                    if t not in targets:
                        targets.append(t)

        adj[idx] = targets

    return adj


def _tarjan_scc(n: int, adj: dict[int, list[int]]) -> list[list[int]]:
    """Find all strongly connected components using Tarjan's algorithm."""
    index_counter = [0]
    stack: list[int] = []
    on_stack = [False] * n
    index = [-1] * n
    lowlink = [-1] * n
    result: list[list[int]] = []

    def strongconnect(v: int) -> None:
        index[v] = index_counter[0]
        lowlink[v] = index_counter[0]
        index_counter[0] += 1
        stack.append(v)
        on_stack[v] = True

        for w in adj.get(v, []):
            if 0 <= w < n:
                if index[w] == -1:
                    strongconnect(w)
                    lowlink[v] = min(lowlink[v], lowlink[w])
                elif on_stack[w]:
                    lowlink[v] = min(lowlink[v], index[w])

        if lowlink[v] == index[v]:
            component: list[int] = []
            while True:
                w = stack.pop()
                on_stack[w] = False
                component.append(w)
                if w == v:
                    break
            result.append(component)

    for v in range(n):
        if index[v] == -1:
            strongconnect(v)

    return result
