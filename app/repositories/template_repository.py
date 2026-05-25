from __future__ import annotations

import uuid

from sqlalchemy import Select, or_, select
from sqlalchemy.orm import Session

from app.domain.models import Channel, Template, TemplateMatchMode


class TemplateRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list_by_company(self, *, company_id: str, channel: Channel | None = None) -> list[Template]:
        stmt: Select[tuple[Template]] = select(Template).where(Template.company_id == company_id)
        if channel is not None:
            stmt = stmt.where(or_(Template.channel == channel, Template.channel.is_(None)))
        stmt = stmt.order_by(Template.priority.desc(), Template.created_at.asc())
        return list(self.session.scalars(stmt).all())

    def list_active_for_company_channel(self, *, company_id: str, channel: Channel) -> list[Template]:
        stmt: Select[tuple[Template]] = (
            select(Template)
            .where(
                Template.company_id == company_id,
                Template.is_active.is_(True),
                or_(Template.channel == channel, Template.channel.is_(None)),
            )
            .order_by(Template.priority.desc(), Template.created_at.asc())
        )
        return list(self.session.scalars(stmt).all())

    def get_by_id(self, *, company_id: str, template_id: uuid.UUID) -> Template | None:
        stmt = select(Template).where(Template.id == template_id, Template.company_id == company_id)
        return self.session.scalar(stmt)

    def list_by_ids(self, *, company_id: str, template_ids: list[uuid.UUID]) -> list[Template]:
        if not template_ids:
            return []
        stmt = select(Template).where(
            Template.company_id == company_id,
            Template.id.in_(template_ids),
        )
        return list(self.session.scalars(stmt).all())

    def create(
        self,
        *,
        company_id: str,
        key: str,
        name: str,
        channel: Channel | None,
        match_mode: TemplateMatchMode,
        match_value: str,
        response_text: str,
        priority: int,
        is_active: bool,
    ) -> Template:
        template = Template(
            company_id=company_id,
            key=key,
            name=name,
            channel=channel,
            match_mode=match_mode,
            match_value=match_value,
            response_text=response_text,
            priority=priority,
            is_active=is_active,
        )
        self.session.add(template)
        self.session.flush()
        return template

    def delete(self, template: Template) -> None:
        self.session.delete(template)
