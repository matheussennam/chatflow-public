from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.domain.models import H7BlueprintSnapshot, H7SyncRun, Template, TemplateMatchMode
from app.services.h7_monitor_service import H7MonitorService


def test_h7_monitor_run_sync_success_creates_run_and_snapshot(db_session, monkeypatch):
    company_id = "acme"
    db_session.add(
        Template(
            company_id=company_id,
            key="oi",
            name="Boas vindas",
            match_mode=TemplateMatchMode.CONTAINS,
            match_value="oi",
            response_text="Olá!",
            priority=100,
            is_active=True,
        )
    )
    db_session.commit()

    monkeypatch.setattr(
        "app.services.h7_monitor_service.H7CatalogSyncService.sync",
        lambda self, **kwargs: {
            "scanned": 120,
            "created": 5,
            "updated": 7,
            "deactivated": 2,
            "unchanged": 100,
            "skipped": 6,
            "warnings": [],
            "categories_count": 8,
            "products_count": 112,
            "promo_detected_count": 31,
        },
    )

    result = H7MonitorService(db_session).run_sync(
        company_id=company_id,
        trigger="manual",
        publish_mode="auto_and_json",
        scope="full",
    )
    assert result.status == "success"
    assert result.published is True
    assert result.snapshot_version is not None
    assert result.counts["products_count"] == 112

    run = (
        db_session.query(H7SyncRun)
        .filter(H7SyncRun.company_id == company_id)
        .order_by(H7SyncRun.started_at.desc())
        .first()
    )
    assert run is not None
    assert run.status == "success"
    assert run.products_count == 112

    snapshot = (
        db_session.query(H7BlueprintSnapshot)
        .filter(H7BlueprintSnapshot.company_id == company_id)
        .order_by(H7BlueprintSnapshot.version.desc())
        .first()
    )
    assert snapshot is not None
    assert snapshot.version == result.snapshot_version


def test_h7_monitor_run_sync_marks_suspect_when_coverage_drops(db_session, monkeypatch):
    company_id = "acme"
    db_session.add(
        H7SyncRun(
            company_id=company_id,
            trigger="scheduled",
            publish_mode="auto_and_json",
            scope="full",
            status="success",
            deactivate_missing=True,
            started_at=datetime.now(UTC) - timedelta(hours=6),
            finished_at=datetime.now(UTC) - timedelta(hours=6, minutes=-1),
            products_count=140,
        )
    )
    db_session.commit()

    monkeypatch.setattr(
        "app.services.h7_monitor_service.H7CatalogSyncService.sync",
        lambda self, **kwargs: {
            "scanned": 25,
            "created": 1,
            "updated": 1,
            "deactivated": 1,
            "unchanged": 2,
            "skipped": 20,
            "warnings": ["site parcial"],
            "categories_count": 2,
            "products_count": 20,
            "promo_detected_count": 3,
        },
    )

    result = H7MonitorService(db_session).run_sync(
        company_id=company_id,
        trigger="scheduled",
        publish_mode="auto_and_json",
        scope="full",
    )
    assert result.status == "suspect"
    assert result.published is False
    assert result.snapshot_version is None

    latest = (
        db_session.query(H7SyncRun)
        .filter(H7SyncRun.company_id == company_id)
        .order_by(H7SyncRun.started_at.desc())
        .first()
    )
    assert latest is not None
    assert latest.status == "suspect"
