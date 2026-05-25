from __future__ import annotations

from dataclasses import dataclass

MAX_INBOUND_TEXT_LEN = 4000


@dataclass(frozen=True, slots=True)
class SafetyEvaluation:
    is_valid: bool
    normalized_text: str
    reason: str


def evaluate_inbound_text(text: str | None) -> SafetyEvaluation:
    if text is None:
        return SafetyEvaluation(is_valid=False, normalized_text="", reason="missing_text")

    normalized = " ".join(str(text).strip().split())
    if not normalized:
        return SafetyEvaluation(is_valid=False, normalized_text="", reason="empty_text")

    if len(normalized) > MAX_INBOUND_TEXT_LEN:
        return SafetyEvaluation(
            is_valid=False,
            normalized_text=normalized[:MAX_INBOUND_TEXT_LEN],
            reason="text_too_long",
        )

    return SafetyEvaluation(is_valid=True, normalized_text=normalized, reason="ok")
