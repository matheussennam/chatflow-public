from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from time import perf_counter
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.core.errors import ConflictError, NotFoundError, ValidationAppError
from app.domain.models import (
    AutomationFlow,
    CatalogItem,
    H7BlueprintSnapshot,
    H7SyncLock,
    H7SyncRun,
    Template,
    User,
)
from app.repositories.settings_repository import SettingsRepository
from app.services.blueprints.service import BlueprintService
from app.services.catalog_h7_sync_service import H7CatalogSyncService

logger = logging.getLogger(__name__)


MONITOR_INTERVAL_HOURS = 6
MONITOR_LOCK_MINUTES = 20
MONITOR_FAILSAFE_MIN_COVERAGE_RATIO = 0.5
SETTING_NEXT_RUN_AT = "h7_monitor_next_run_at"


@dataclass
class H7MonitorRunResult:
    run_id: str
    status: str
    snapshot_version: int | None
    published: bool
    next_run_at: str | None
    counts: dict[str, int]
    warnings: list[str]
    payload_hash: str | None


class H7MonitorService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def run_sync(
        self,
        *,
        company_id: str,
        trigger: str = "manual",
        publish_mode: str = "auto_and_json",
        scope: str = "full",
        upsert: bool = True,
        only_active: bool = True,
        deactivate_missing: bool = True,
        fail_safe_min_ratio: float = MONITOR_FAILSAFE_MIN_COVERAGE_RATIO,
    ) -> H7MonitorRunResult:
        owner_token = str(uuid.uuid4())
        if not self._acquire_lock(company_id=company_id, owner_token=owner_token):
            raise ConflictError(
                message="Sincronização H7 já está em execução para essa empresa.",
                code="h7_sync_already_running",
            )

        start_perf = perf_counter()
        run = H7SyncRun(
            company_id=company_id,
            trigger=trigger,
            publish_mode=publish_mode,
            scope=scope,
            status="running",
            deactivate_missing=deactivate_missing,
            started_at=datetime.now(UTC),
        )
        self.db.add(run)
        self.db.commit()
        self.db.refresh(run)

        snapshot_version: int | None = None
        payload_hash: str | None = None
        published = False
        warnings: list[str] = []
        counts = {
            "scanned": 0,
            "created": 0,
            "updated": 0,
            "deactivated": 0,
            "unchanged": 0,
            "skipped": 0,
            "categories_count": 0,
            "products_count": 0,
            "promo_detected_count": 0,
        }

        try:
            sync_service = H7CatalogSyncService(self.db)
            sync_result = sync_service.sync(
                company_id=company_id,
                upsert=upsert,
                only_active=only_active,
                deactivate_missing=deactivate_missing,
                commit=False,
            )
            warnings = list(sync_result.get("warnings") or [])
            counts = {
                "scanned": int(sync_result.get("scanned") or 0),
                "created": int(sync_result.get("created") or 0),
                "updated": int(sync_result.get("updated") or 0),
                "deactivated": int(sync_result.get("deactivated") or 0),
                "unchanged": int(sync_result.get("unchanged") or 0),
                "skipped": int(sync_result.get("skipped") or 0),
                "categories_count": int(sync_result.get("categories_count") or 0),
                "products_count": int(sync_result.get("products_count") or 0),
                "promo_detected_count": int(sync_result.get("promo_detected_count") or 0),
            }

            suspect_reason = self._detect_suspect_coverage(
                company_id=company_id,
                current_products_count=counts["products_count"],
                ratio_threshold=fail_safe_min_ratio,
            )
            if suspect_reason:
                self.db.rollback()
                run.status = "suspect"
                run.error_message = suspect_reason
            else:
                self.db.commit()
                run.status = "success"

                if publish_mode == "auto_and_json" and scope == "full":
                    json_final = self.build_json_final(company_id=company_id)
                    payload_hash = self._payload_hash(json_final)
                    snapshot = self._create_snapshot(
                        company_id=company_id,
                        json_final=json_final,
                        payload_hash=payload_hash,
                        source_run_id=run.id,
                    )
                    snapshot_version = snapshot.version
                    BlueprintService(self.db).apply_import(
                        company_id=company_id,
                        payload=json_final,
                        upsert_flows=True,
                        activate_flows=True,
                        upsert_catalog=True,
                    )
                    published = True

            now = datetime.now(UTC)
            run.finished_at = now
            run.duration_ms = int((perf_counter() - start_perf) * 1000)
            run.scanned = counts["scanned"]
            run.created_count = counts["created"]
            run.updated_count = counts["updated"]
            run.deactivated_count = counts["deactivated"]
            run.unchanged_count = counts["unchanged"]
            run.skipped_count = counts["skipped"]
            run.categories_count = counts["categories_count"]
            run.products_count = counts["products_count"]
            run.promo_detected_count = counts["promo_detected_count"]
            run.warnings = warnings
            run.payload_hash = payload_hash
            run.snapshot_version = snapshot_version
            run.metadata_json = {"promo_rule_used": "sale_or_off"}
            self.db.add(run)

            next_run_at = now + timedelta(hours=MONITOR_INTERVAL_HOURS)
            self._upsert_next_run_setting(company_id=company_id, next_run_at=next_run_at)
            self.db.commit()

            return H7MonitorRunResult(
                run_id=str(run.id),
                status=run.status,
                snapshot_version=snapshot_version,
                published=published,
                next_run_at=next_run_at.isoformat(),
                counts=counts,
                warnings=warnings,
                payload_hash=payload_hash,
            )
        except Exception as exc:
            self.db.rollback()
            run.status = "failed"
            run.error_message = str(exc)
            run.finished_at = datetime.now(UTC)
            run.duration_ms = int((perf_counter() - start_perf) * 1000)
            run.warnings = warnings
            run.scanned = counts.get("scanned", 0)
            run.created_count = counts.get("created", 0)
            run.updated_count = counts.get("updated", 0)
            run.deactivated_count = counts.get("deactivated", 0)
            run.unchanged_count = counts.get("unchanged", 0)
            run.skipped_count = counts.get("skipped", 0)
            run.categories_count = counts.get("categories_count", 0)
            run.products_count = counts.get("products_count", 0)
            run.promo_detected_count = counts.get("promo_detected_count", 0)
            self.db.add(run)
            self.db.commit()
            raise
        finally:
            self._release_lock(company_id=company_id, owner_token=owner_token)

    def build_json_final(self, *, company_id: str) -> dict[str, Any]:
        templates = (
            self.db.query(Template)
            .filter(Template.company_id == company_id)
            .order_by(Template.priority.desc(), Template.created_at.asc())
            .all()
        )
        flows = (
            self.db.query(AutomationFlow)
            .filter(AutomationFlow.company_id == company_id)
            .order_by(AutomationFlow.created_at.asc())
            .all()
        )
        products = (
            self.db.query(CatalogItem)
            .filter(CatalogItem.company_id == company_id)
            .order_by(CatalogItem.category.asc(), CatalogItem.name.asc())
            .all()
        )
        settings_map = SettingsRepository(self.db).as_map(company_id=company_id)

        json_final = {
            "templates": [
                {
                    "key": row.key,
                    "name": row.name,
                    "channel": row.channel.value if row.channel else None,
                    "match_mode": row.match_mode.value,
                    "match_value": row.match_value,
                    "response_text": row.response_text,
                    "priority": row.priority,
                    "is_active": row.is_active,
                }
                for row in templates
            ],
            "flows": [
                {
                    "name": row.name,
                    "description": row.description or "",
                    "trigger_keywords": list(row.trigger_keywords or []),
                    "steps": list(row.steps or []),
                    "status": row.status.value if hasattr(row.status, "value") else str(row.status),
                }
                for row in flows
            ],
            "products": [
                {
                    "name": row.name,
                    "description": row.description,
                    "price": row.price,
                    "image_url": row.image_url,
                    "category": row.category,
                    "is_active": row.is_active,
                    "external_ref": str((row.metadata_json or {}).get("external_ref") or "").strip() or None,
                }
                for row in products
            ],
            "global_fallback": settings_map.get(
                "global_fallback",
                {
                    "text": (
                        "Não tenho certeza se entendi 😅\n"
                        "Você quer ver catálogo, promoções, retirar pedido ou falar com atendente?"
                    )
                },
            ),
            "timeouts": settings_map.get(
                "timeouts",
                {
                    "after_15_minutes": {"text": "Oi! Posso te ajudar com mais alguma coisa? 😊"},
                    "after_24_hours": {"text": "Vou encerrar por agora, mas é só chamar quando quiser."},
                },
            ),
            "analytics": settings_map.get(
                "analytics",
                {
                    "events": [
                        "flow_started",
                        "state_viewed",
                        "entity_collected",
                        "conversion_completed",
                        "handoff_requested",
                        "timeout_15m",
                        "timeout_24h",
                    ]
                },
            ),
        }
        return json_final

    def get_latest_snapshot(self, *, company_id: str) -> H7BlueprintSnapshot | None:
        return (
            self.db.query(H7BlueprintSnapshot)
            .filter(H7BlueprintSnapshot.company_id == company_id)
            .order_by(H7BlueprintSnapshot.version.desc())
            .first()
        )

    def export_latest_json(self, *, company_id: str) -> dict[str, Any]:
        snapshot = self.get_latest_snapshot(company_id=company_id)
        if snapshot is not None:
            return dict(snapshot.json_final or {})

        json_final = self.build_json_final(company_id=company_id)
        payload_hash = self._payload_hash(json_final)
        self._create_snapshot(
            company_id=company_id,
            json_final=json_final,
            payload_hash=payload_hash,
            source_run_id=None,
        )
        self.db.commit()
        return json_final

    def rollback_to_snapshot(
        self,
        *,
        company_id: str,
        version: int | None = None,
    ) -> dict[str, Any]:
        owner_token = str(uuid.uuid4())
        if not self._acquire_lock(company_id=company_id, owner_token=owner_token):
            raise ConflictError(
                message="Rollback bloqueado: sincronização em execução para essa empresa.",
                code="h7_sync_already_running",
            )

        run = H7SyncRun(
            company_id=company_id,
            trigger="rollback",
            publish_mode="auto_and_json",
            scope="full",
            status="running",
            deactivate_missing=False,
            started_at=datetime.now(UTC),
        )
        self.db.add(run)
        self.db.commit()
        self.db.refresh(run)

        try:
            target = self._resolve_rollback_snapshot(company_id=company_id, version=version)
            BlueprintService(self.db).apply_import(
                company_id=company_id,
                payload=dict(target.json_final or {}),
                upsert_flows=True,
                activate_flows=True,
                upsert_catalog=True,
            )

            restored_json = dict(target.json_final or {})
            payload_hash = self._payload_hash(restored_json)
            restored_snapshot = self._create_snapshot(
                company_id=company_id,
                json_final=restored_json,
                payload_hash=payload_hash,
                source_run_id=run.id,
                metadata={"rollback_from_version": target.version},
            )

            run.status = "success"
            run.snapshot_version = restored_snapshot.version
            run.payload_hash = payload_hash
            run.finished_at = datetime.now(UTC)
            run.duration_ms = 0
            run.metadata_json = {
                "rollback_from_version": target.version,
                "restored_version": restored_snapshot.version,
            }
            self.db.add(run)
            self.db.commit()
            return {
                "restored_from_version": target.version,
                "restored_to_version": restored_snapshot.version,
                "run_id": str(run.id),
            }
        except Exception as exc:
            self.db.rollback()
            run.status = "failed"
            run.error_message = str(exc)
            run.finished_at = datetime.now(UTC)
            self.db.add(run)
            self.db.commit()
            raise
        finally:
            self._release_lock(company_id=company_id, owner_token=owner_token)

    def list_runs(
        self,
        *,
        company_id: str,
        limit: int = 20,
    ) -> list[H7SyncRun]:
        return (
            self.db.query(H7SyncRun)
            .filter(H7SyncRun.company_id == company_id)
            .order_by(H7SyncRun.started_at.desc())
            .limit(max(1, min(limit, 100)))
            .all()
        )

    def serialize_run(self, run: H7SyncRun) -> dict[str, Any]:
        return self._serialize_run(run)

    def status(self, *, company_id: str) -> dict[str, Any]:
        latest = (
            self.db.query(H7SyncRun)
            .filter(H7SyncRun.company_id == company_id)
            .order_by(H7SyncRun.started_at.desc())
            .first()
        )
        recent_failed = (
            self.db.query(H7SyncRun)
            .filter(H7SyncRun.company_id == company_id, H7SyncRun.status.in_(["failed", "suspect"]))
            .order_by(H7SyncRun.started_at.desc())
            .limit(5)
            .all()
        )

        repo = SettingsRepository(self.db)
        next_run_setting = repo.get(company_id=company_id, key=SETTING_NEXT_RUN_AT)
        next_run_at: str | None = None
        if next_run_setting and isinstance(next_run_setting.value, str):
            next_run_at = next_run_setting.value
        elif latest and latest.started_at:
            next_run_at = (latest.started_at + timedelta(hours=MONITOR_INTERVAL_HOURS)).isoformat()

        return {
            "last_run": self._serialize_run(latest) if latest else None,
            "next_run_at": next_run_at,
            "recent_failures": [self._serialize_run(item) for item in recent_failed],
        }

    def _resolve_rollback_snapshot(
        self,
        *,
        company_id: str,
        version: int | None,
    ) -> H7BlueprintSnapshot:
        query = self.db.query(H7BlueprintSnapshot).filter(H7BlueprintSnapshot.company_id == company_id)
        if version is not None:
            snapshot = query.filter(H7BlueprintSnapshot.version == version).first()
            if snapshot is None:
                raise NotFoundError(message=f"Snapshot version {version} não encontrado", code="snapshot_not_found")
            return snapshot

        latest = query.order_by(H7BlueprintSnapshot.version.desc()).first()
        if latest is None:
            raise NotFoundError(message="Nenhum snapshot disponível para rollback", code="snapshot_not_found")
        previous = (
            query.filter(H7BlueprintSnapshot.version < latest.version)
            .order_by(H7BlueprintSnapshot.version.desc())
            .first()
        )
        if previous is None:
            raise ValidationAppError(
                message="Não existe snapshot anterior para rollback.",
                code="snapshot_previous_not_found",
            )
        return previous

    def _create_snapshot(
        self,
        *,
        company_id: str,
        json_final: dict[str, Any],
        payload_hash: str,
        source_run_id: uuid.UUID | None,
        metadata: dict[str, Any] | None = None,
    ) -> H7BlueprintSnapshot:
        latest_version = (
            self.db.query(func.max(H7BlueprintSnapshot.version))
            .filter(H7BlueprintSnapshot.company_id == company_id)
            .scalar()
        ) or 0
        snapshot = H7BlueprintSnapshot(
            company_id=company_id,
            version=int(latest_version) + 1,
            source_run_id=source_run_id,
            payload_hash=payload_hash,
            json_final=json_final,
            metadata_json=metadata or {},
        )
        self.db.add(snapshot)
        self.db.flush()
        return snapshot

    @staticmethod
    def _payload_hash(payload: dict[str, Any]) -> str:
        serialized = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(serialized.encode("utf-8")).hexdigest()

    def _detect_suspect_coverage(
        self,
        *,
        company_id: str,
        current_products_count: int,
        ratio_threshold: float,
    ) -> str | None:
        if current_products_count <= 0:
            return "Falha de segurança: scraping retornou zero produtos válidos."

        baseline = (
            self.db.query(H7SyncRun)
            .filter(H7SyncRun.company_id == company_id, H7SyncRun.status == "success")
            .order_by(H7SyncRun.started_at.desc())
            .first()
        )
        if baseline is None or baseline.products_count <= 0:
            return None

        if current_products_count < int(max(1, baseline.products_count * ratio_threshold)):
            return (
                "Falha de segurança: cobertura de scraping abaixo do limiar. "
                f"Atual: {current_products_count}, baseline: {baseline.products_count}."
            )
        return None

    def _acquire_lock(self, *, company_id: str, owner_token: str) -> bool:
        now = datetime.now(UTC)
        lock_until = now + timedelta(minutes=MONITOR_LOCK_MINUTES)

        update_stmt = text(
            """
            UPDATE h7_sync_locks
            SET owner_token = :owner_token,
                lock_until = :lock_until,
                updated_at = :updated_at
            WHERE company_id = :company_id
              AND lock_until < :now
            """
        )
        updated = self.db.execute(
            update_stmt,
            {
                "owner_token": owner_token,
                "lock_until": lock_until,
                "updated_at": now,
                "company_id": company_id,
                "now": now,
            },
        ).rowcount
        if updated and updated > 0:
            self.db.commit()
            return True

        lock_row = H7SyncLock(
            company_id=company_id,
            owner_token=owner_token,
            lock_until=lock_until,
        )
        self.db.add(lock_row)
        try:
            self.db.commit()
            return True
        except IntegrityError:
            self.db.rollback()
            return False

    def _release_lock(self, *, company_id: str, owner_token: str) -> None:
        now = datetime.now(UTC)
        self.db.execute(
            text(
                """
                UPDATE h7_sync_locks
                SET lock_until = :now,
                    updated_at = :updated_at
                WHERE company_id = :company_id
                  AND owner_token = :owner_token
                """
            ),
            {
                "now": now,
                "updated_at": now,
                "company_id": company_id,
                "owner_token": owner_token,
            },
        )
        self.db.commit()

    def _upsert_next_run_setting(self, *, company_id: str, next_run_at: datetime) -> None:
        repo = SettingsRepository(self.db)
        repo.upsert(company_id=company_id, key=SETTING_NEXT_RUN_AT, value=next_run_at.isoformat())

    @staticmethod
    def _serialize_run(run: H7SyncRun) -> dict[str, Any]:
        return {
            "id": str(run.id),
            "company_id": run.company_id,
            "trigger": run.trigger,
            "publish_mode": run.publish_mode,
            "scope": run.scope,
            "status": run.status,
            "started_at": run.started_at.isoformat() if run.started_at else None,
            "finished_at": run.finished_at.isoformat() if run.finished_at else None,
            "duration_ms": run.duration_ms,
            "scanned": run.scanned,
            "created": run.created_count,
            "updated": run.updated_count,
            "deactivated": run.deactivated_count,
            "unchanged": run.unchanged_count,
            "skipped": run.skipped_count,
            "categories_count": run.categories_count,
            "products_count": run.products_count,
            "promo_detected_count": run.promo_detected_count,
            "warnings": list(run.warnings or []),
            "error_message": run.error_message,
            "snapshot_version": run.snapshot_version,
            "payload_hash": run.payload_hash,
        }


class H7MonitorScheduler:
    def __init__(
        self,
        *,
        session_factory: sessionmaker[Session],
        interval_hours: int = MONITOR_INTERVAL_HOURS,
    ) -> None:
        self.session_factory = session_factory
        self.interval_hours = interval_hours
        self._task: asyncio.Task | None = None
        self._stop_event = asyncio.Event()
        self.next_run_at: datetime | None = None

    def start(self) -> None:
        if self._task and not self._task.done():
            return
        self._stop_event.clear()
        self._task = asyncio.create_task(self._runner(), name="h7_monitor_job")
        logger.info("h7_monitor_scheduler_started", extra={"event": "h7_monitor_scheduler_started"})

    async def stop(self) -> None:
        self._stop_event.set()
        if self._task:
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        logger.info("h7_monitor_scheduler_stopped", extra={"event": "h7_monitor_scheduler_stopped"})

    async def _runner(self) -> None:
        while not self._stop_event.is_set():
            try:
                self._run_all_companies_once()
            except Exception:
                logger.exception(
                    "h7_monitor_scheduler_cycle_failed", extra={"event": "h7_monitor_scheduler_cycle_failed"}
                )

            self.next_run_at = datetime.now(UTC) + timedelta(hours=self.interval_hours)
            try:
                await asyncio.wait_for(
                    self._stop_event.wait(),
                    timeout=self.interval_hours * 3600,
                )
            except TimeoutError:
                continue

    def _run_all_companies_once(self) -> None:
        session = self.session_factory()
        try:
            company_ids = [
                str(value)
                for value in session.execute(select(User.company_id).distinct()).scalars().all()
                if str(value).strip()
            ]
        finally:
            session.close()

        for company_id in company_ids:
            run_session = self.session_factory()
            try:
                service = H7MonitorService(run_session)
                result = service.run_sync(
                    company_id=company_id,
                    trigger="scheduled",
                    publish_mode="auto_and_json",
                    scope="full",
                    upsert=True,
                    only_active=True,
                    deactivate_missing=True,
                )
                logger.info(
                    "h7_monitor_sync_success",
                    extra={
                        "event": "h7_monitor_sync_success",
                        "company_id": company_id,
                        "run_id": result.run_id,
                        "status": result.status,
                        "snapshot_version": result.snapshot_version,
                    },
                )
            except ConflictError:
                logger.info(
                    "h7_monitor_sync_skipped_lock",
                    extra={"event": "h7_monitor_sync_skipped_lock", "company_id": company_id},
                )
            except Exception:
                logger.exception(
                    "h7_monitor_sync_failed",
                    extra={"event": "h7_monitor_sync_failed", "company_id": company_id},
                )
            finally:
                run_session.close()
