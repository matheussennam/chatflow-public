from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from app.domain.template_router import normalize_text

DEFAULT_HANDOFF_KEYWORDS = (
    "humano",
    "atendente",
    "falar com pessoa",
    "suporte humano",
    "representante",
)


@dataclass(frozen=True, slots=True)
class HandoffDecision:
    should_handoff: bool
    reason: str = ""


def should_handoff(text: str, keywords: Iterable[str] | None = None) -> HandoffDecision:
    normalized = normalize_text(text)
    if not normalized:
        return HandoffDecision(should_handoff=False, reason="empty_text")

    for keyword in keywords or DEFAULT_HANDOFF_KEYWORDS:
        candidate = normalize_text(keyword)
        if candidate and candidate in normalized:
            return HandoffDecision(should_handoff=True, reason=f"keyword:{candidate}")

    return HandoffDecision(should_handoff=False, reason="no_handoff_keyword")
