"""Compiles named-state blueprint flows into indexed runtime format.

Blueprint format uses string IDs for readability:
    {"id": "greet", "next": "menu", "branches": {"btn": "target"}}

Runtime format uses 0-based integer indices for flow_engine.py:
    {"next_step": 1, "on_response": {"btn": 2}}
"""

from __future__ import annotations

from typing import Any

from app.core.errors import ValidationAppError

_TERMINAL_ID_HINTS = (
    "bye",
    "end",
    "finish",
    "encerrar",
    "final",
    "fim",
)


def _is_terminal_candidate(step: dict[str, Any], *, step_id: str) -> bool:
    """Infer terminal message steps in named-state blueprints.

    Rules:
    - explicit `type: end` is always terminal
    - `send_message` with no `next`/`branches` and terminal-ish state id
    """
    raw_type = str(step.get("type") or "").strip().lower()
    if raw_type == "end":
        return True
    if raw_type != "send_message":
        return False
    if step.get("next") is not None:
        return False
    if isinstance(step.get("branches"), dict) and step.get("branches"):
        return False

    state_id = (step_id or "").strip().lower()
    return any(token in state_id for token in _TERMINAL_ID_HINTS)


def compile_flow(blueprint_flow: dict[str, Any]) -> dict[str, Any]:
    """Convert a named-state blueprint flow to indexed runtime format.

    Args:
        blueprint_flow: Flow definition with named step IDs.

    Returns:
        Dict ready for AutomationFlow creation (name, description,
        trigger_keywords, steps, status).

    Raises:
        ValidationAppError: If step IDs are duplicated or references are broken.
    """
    raw_steps = blueprint_flow.get("steps", [])

    # Build id → index map
    id_to_index: dict[str, int] = {}
    for i, step in enumerate(raw_steps):
        step_id = step.get("id")
        if not step_id:
            raise ValidationAppError(
                message=f"Step {i}: missing 'id' field",
                code="blueprint_compile_error",
            )
        if step_id in id_to_index:
            raise ValidationAppError(
                message=f"Step {i}: duplicate id '{step_id}'",
                code="blueprint_compile_error",
            )
        id_to_index[step_id] = i

    def _resolve(ref: str, context: str) -> int:
        if ref not in id_to_index:
            raise ValidationAppError(
                message=f"{context}: unknown step id '{ref}'",
                code="blueprint_compile_error",
            )
        return id_to_index[ref]

    # Compile each step
    compiled_steps: list[dict[str, Any]] = []
    for i, step in enumerate(raw_steps):
        raw_type = str(step.get("type") or "").strip().lower()
        config = step.get("config", {})
        if not isinstance(config, dict):
            config = {}
        config = dict(config)

        compiled_type = "send_message" if raw_type == "end" else raw_type
        if _is_terminal_candidate(step, step_id=step.get("id", "")):
            config["terminal"] = True

        compiled: dict[str, Any] = {
            "type": compiled_type,
            "config": config,
        }

        # Convert "next" → "next_step"
        next_ref = step.get("next")
        if next_ref is not None:
            compiled["next_step"] = _resolve(next_ref, f"Step {i} ({step['id']})")

        # Convert "branches" → "on_response"
        branches = step.get("branches")
        if branches and isinstance(branches, dict):
            compiled["on_response"] = {
                btn_id: _resolve(target, f"Step {i} ({step['id']}).branches[{btn_id}]")
                for btn_id, target in branches.items()
            }

        compiled_steps.append(compiled)

    return {
        "name": blueprint_flow.get("name", "Unnamed Flow"),
        "description": blueprint_flow.get("description", ""),
        "trigger_keywords": blueprint_flow.get("trigger_keywords", []),
        "steps": compiled_steps,
        "status": blueprint_flow.get("status", "active"),
    }
