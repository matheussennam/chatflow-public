from app.core.logging import clear_log_context, get_log_context, mask_contact_id, set_log_context


def test_mask_contact_id_long():
    assert mask_contact_id("5511999887766") == "55***66"


def test_mask_contact_id_short():
    assert mask_contact_id("ab") == "**"


def test_mask_contact_id_none():
    assert mask_contact_id(None) is None


def test_log_context_roundtrip():
    set_log_context(request_id="req-1", company_id="acme")
    ctx = get_log_context()
    assert ctx["request_id"] == "req-1"
    assert ctx["company_id"] == "acme"
    clear_log_context()
    ctx = get_log_context()
    assert ctx["request_id"] is None
