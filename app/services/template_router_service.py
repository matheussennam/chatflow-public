from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError, ValidationAppError
from app.domain.models import Channel, Template, TemplateMatchMode
from app.domain.template_router import RouteDecision, TemplateCandidate, route_message
from app.repositories.template_repository import TemplateRepository


@dataclass(slots=True)
class TemplateCreateInput:
    key: str
    name: str
    channel: Channel | None
    match_mode: str
    match_value: str
    response_text: str
    priority: int = 100
    is_active: bool = True


class TemplateRouterService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.template_repository = TemplateRepository(session)

    def route(self, *, company_id: str, channel: Channel, text: str) -> RouteDecision:
        templates = self.template_repository.list_active_for_company_channel(
            company_id=company_id,
            channel=channel,
        )
        candidates = [
            TemplateCandidate(
                key=item.key,
                match_mode=item.match_mode.value,
                match_value=item.match_value,
                response_text=item.response_text,
                priority=item.priority,
                is_active=item.is_active,
            )
            for item in templates
        ]
        return route_message(text, candidates)

    def list_templates(self, *, company_id: str, channel: Channel | None = None) -> list[Template]:
        return self.template_repository.list_by_company(company_id=company_id, channel=channel)

    def get_template(self, *, company_id: str, template_id: uuid.UUID) -> Template:
        template = self.template_repository.get_by_id(company_id=company_id, template_id=template_id)
        if template is None:
            raise NotFoundError(message="Template not found", code="template_not_found")
        return template

    def create_template(self, *, company_id: str, payload: TemplateCreateInput) -> Template:
        match_mode = self._parse_match_mode(payload.match_mode)
        self._validate_template_payload(payload.match_value, payload.response_text)

        try:
            template = self.template_repository.create(
                company_id=company_id,
                key=payload.key.strip(),
                name=payload.name.strip(),
                channel=payload.channel,
                match_mode=match_mode,
                match_value=payload.match_value.strip(),
                response_text=payload.response_text.strip(),
                priority=payload.priority,
                is_active=payload.is_active,
            )
            self.session.commit()
            self.session.refresh(template)
            return template
        except IntegrityError as exc:
            self.session.rollback()
            raise ConflictError(message="Template key already exists", code="template_key_conflict") from exc

    def update_template(self, *, company_id: str, template_id: uuid.UUID, updates: dict[str, Any]) -> Template:
        template = self.get_template(company_id=company_id, template_id=template_id)

        if "match_mode" in updates and updates["match_mode"] is not None:
            template.match_mode = self._parse_match_mode(str(updates["match_mode"]))
        if "channel" in updates:
            template.channel = updates["channel"]
        if "key" in updates and updates["key"] is not None:
            template.key = str(updates["key"]).strip()
        if "name" in updates and updates["name"] is not None:
            template.name = str(updates["name"]).strip()
        if "match_value" in updates and updates["match_value"] is not None:
            template.match_value = str(updates["match_value"]).strip()
        if "response_text" in updates and updates["response_text"] is not None:
            template.response_text = str(updates["response_text"]).strip()
        if "priority" in updates and updates["priority"] is not None:
            template.priority = int(updates["priority"])
        if "is_active" in updates and updates["is_active"] is not None:
            template.is_active = bool(updates["is_active"])

        self._validate_template_payload(template.match_value, template.response_text)

        try:
            self.session.add(template)
            self.session.commit()
            self.session.refresh(template)
            return template
        except IntegrityError as exc:
            self.session.rollback()
            raise ConflictError(message="Template update conflicts with existing key") from exc

    def delete_template(self, *, company_id: str, template_id: uuid.UUID) -> None:
        template = self.get_template(company_id=company_id, template_id=template_id)
        self.template_repository.delete(template)
        self.session.commit()

    def delete_templates(self, *, company_id: str, template_ids: list[uuid.UUID]) -> int:
        if not template_ids:
            return 0
        items = self.template_repository.list_by_ids(company_id=company_id, template_ids=template_ids)
        for item in items:
            self.template_repository.delete(item)
        self.session.commit()
        return len(items)

    def _parse_match_mode(self, value: str) -> TemplateMatchMode:
        try:
            return TemplateMatchMode(value)
        except ValueError as exc:
            raise ValidationAppError(
                message="Invalid match_mode. Use: contains, exact, starts_with",
                code="invalid_match_mode",
            ) from exc

    def _validate_template_payload(self, match_value: str, response_text: str) -> None:
        if not match_value or not match_value.strip():
            raise ValidationAppError(message="match_value is required", code="match_value_required")
        if not response_text or not response_text.strip():
            raise ValidationAppError(message="response_text is required", code="response_text_required")
