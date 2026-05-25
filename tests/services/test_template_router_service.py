from __future__ import annotations

from app.domain.models import Template, TemplateMatchMode
from app.services.template_router_service import TemplateRouterService


def test_delete_templates_bulk_removes_selected(db_session):
    company_id = "acme"
    other_company_id = "other"

    t1 = Template(
        company_id=company_id,
        key="k1",
        name="Template 1",
        channel=None,
        match_mode=TemplateMatchMode.CONTAINS,
        match_value="oi",
        response_text="resposta 1",
        priority=100,
        is_active=True,
    )
    t2 = Template(
        company_id=company_id,
        key="k2",
        name="Template 2",
        channel=None,
        match_mode=TemplateMatchMode.CONTAINS,
        match_value="bom dia",
        response_text="resposta 2",
        priority=100,
        is_active=True,
    )
    t3 = Template(
        company_id=other_company_id,
        key="k3",
        name="Template 3",
        channel=None,
        match_mode=TemplateMatchMode.CONTAINS,
        match_value="hello",
        response_text="resposta 3",
        priority=100,
        is_active=True,
    )
    db_session.add_all([t1, t2, t3])
    db_session.commit()

    service = TemplateRouterService(db_session)
    deleted = service.delete_templates(company_id=company_id, template_ids=[t1.id, t3.id])

    assert deleted == 1
    remaining_company_templates = db_session.query(Template).filter(Template.company_id == company_id).all()
    assert len(remaining_company_templates) == 1
    assert remaining_company_templates[0].key == "k2"
    assert db_session.query(Template).filter(Template.company_id == other_company_id).count() == 1
