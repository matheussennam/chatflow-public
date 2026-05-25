from app.domain.template_router import TemplateCandidate, route_message


def test_route_message_matches_highest_priority_template() -> None:
    templates = [
        TemplateCandidate(
            key="fallback_oi",
            match_mode="contains",
            match_value="oi",
            response_text="Ola! Como posso ajudar?",
            priority=10,
        ),
        TemplateCandidate(
            key="financeiro",
            match_mode="contains",
            match_value="boleto",
            response_text="Envie seu CPF para localizar o boleto.",
            priority=100,
        ),
    ]

    result = route_message("Preciso de ajuda com boleto em aberto", templates)

    assert result.matched is True
    assert result.template_key == "financeiro"
    assert result.response_text == "Envie seu CPF para localizar o boleto."
    assert result.reason == "template_match"


def test_route_message_returns_no_match_for_unknown_text() -> None:
    templates = [
        TemplateCandidate(
            key="saudacao",
            match_mode="exact",
            match_value="oi",
            response_text="Ola!",
            priority=10,
        )
    ]

    result = route_message("quero falar sobre cancelamento", templates)

    assert result.matched is False
    assert result.template_key is None
    assert result.reason == "no_match"


def test_route_message_ignores_inactive_templates() -> None:
    templates = [
        TemplateCandidate(
            key="inactive",
            match_mode="contains",
            match_value="suporte",
            response_text="Resposta antiga",
            priority=999,
            is_active=False,
        )
    ]

    result = route_message("preciso de suporte", templates)

    assert result.matched is False
    assert result.reason == "no_match"


def test_route_message_supports_starts_with() -> None:
    templates = [
        TemplateCandidate(
            key="inicio",
            match_mode="starts_with",
            match_value="ola",
            response_text="Oi!",
            priority=1,
        )
    ]

    result = route_message("ola tudo bem", templates)
    assert result.matched is True
    assert result.template_key == "inicio"


def test_route_message_empty_text() -> None:
    templates = [
        TemplateCandidate(
            key="any",
            match_mode="contains",
            match_value="oi",
            response_text="Oi",
        )
    ]

    result = route_message(" ", templates)
    assert result.matched is False
    assert result.reason == "empty_text"
