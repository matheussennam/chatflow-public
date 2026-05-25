from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class TemplateCandidate:
    key: str
    match_mode: str
    match_value: str
    response_text: str
    priority: int = 100
    is_active: bool = True


@dataclass(frozen=True, slots=True)
class RouteDecision:
    matched: bool
    template_key: str | None = None
    response_text: str | None = None
    reason: str = "no_match"


SUPPORTED_MATCH_MODES = {"contains", "exact", "starts_with"}


def normalize_text(value: str) -> str:
    return " ".join(value.lower().strip().split())


def _matches(text: str, candidate: TemplateCandidate) -> bool:
    if not candidate.is_active:
        return False

    mode = candidate.match_mode
    expected = normalize_text(candidate.match_value)
    if not expected:
        return False

    if mode == "exact":
        return text == expected
    if mode == "contains":
        return expected in text
    if mode == "starts_with":
        return text.startswith(expected)
    return False


def route_message(text: str, templates: Iterable[TemplateCandidate]) -> RouteDecision:
    normalized = normalize_text(text)
    if not normalized:
        return RouteDecision(matched=False, reason="empty_text")

    ordered_templates = sorted(
        templates,
        key=lambda item: (-item.priority, normalize_text(item.match_value), item.key),
    )

    for candidate in ordered_templates:
        if candidate.match_mode not in SUPPORTED_MATCH_MODES:
            continue
        if _matches(normalized, candidate):
            return RouteDecision(
                matched=True,
                template_key=candidate.key,
                response_text=candidate.response_text,
                reason="template_match",
            )

    return RouteDecision(matched=False, reason="no_match")
