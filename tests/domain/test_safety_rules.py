from app.domain.safety_rules import MAX_INBOUND_TEXT_LEN, evaluate_inbound_text


def test_safety_rules_rejects_missing_text() -> None:
    result = evaluate_inbound_text(None)
    assert result.is_valid is False
    assert result.reason == "missing_text"


def test_safety_rules_rejects_empty_text() -> None:
    result = evaluate_inbound_text("   ")
    assert result.is_valid is False
    assert result.reason == "empty_text"


def test_safety_rules_rejects_too_long_text() -> None:
    text = "x" * (MAX_INBOUND_TEXT_LEN + 5)
    result = evaluate_inbound_text(text)
    assert result.is_valid is False
    assert result.reason == "text_too_long"
    assert len(result.normalized_text) == MAX_INBOUND_TEXT_LEN


def test_safety_rules_accepts_text() -> None:
    result = evaluate_inbound_text("oi  tudo   bem")
    assert result.is_valid is True
    assert result.normalized_text == "oi tudo bem"
