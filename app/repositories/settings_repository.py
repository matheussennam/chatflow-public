from __future__ import annotations

from typing import Any

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.domain.models import Setting


class SettingsRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list_by_company(self, *, company_id: str) -> list[Setting]:
        stmt: Select[tuple[Setting]] = (
            select(Setting).where(Setting.company_id == company_id).order_by(Setting.key.asc())
        )
        return list(self.session.scalars(stmt).all())

    def get(self, *, company_id: str, key: str) -> Setting | None:
        stmt = select(Setting).where(Setting.company_id == company_id, Setting.key == key)
        return self.session.scalar(stmt)

    def upsert(self, *, company_id: str, key: str, value: Any) -> Setting:
        existing = self.get(company_id=company_id, key=key)
        if existing is not None:
            existing.value = value
            self.session.add(existing)
            self.session.flush()
            return existing

        setting = Setting(company_id=company_id, key=key, value=value)
        self.session.add(setting)
        self.session.flush()
        return setting

    def as_map(self, *, company_id: str) -> dict[str, Any]:
        return {item.key: item.value for item in self.list_by_company(company_id=company_id)}
