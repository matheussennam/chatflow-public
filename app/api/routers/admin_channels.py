from __future__ import annotations

import logging
from typing import Any

import httpx
from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.api.dependencies import get_company_id_from_user, get_current_user
from app.core.config import get_settings
from app.core.errors import IntegrationError

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/admin/channels",
    tags=["admin", "channels"],
    dependencies=[Depends(get_current_user)],
)


# ── Schemas ──────────────────────────────────────────────────────


class InstanceCreateResponse(BaseModel):
    instance_name: str
    status: str


class ConnectionStateResponse(BaseModel):
    instance_name: str
    state: str


class QrCodeResponse(BaseModel):
    instance_name: str
    pairing_code: str | None = None
    qr_code: str | None = None
    count: int | None = None


class DisconnectResponse(BaseModel):
    instance_name: str
    status: str


# ── Evolution API helper ─────────────────────────────────────────


async def _evolution_request(
    method: str,
    path: str,
    *,
    json_body: dict[str, Any] | None = None,
    timeout_seconds: float = 8.0,
) -> dict[str, Any]:
    settings = get_settings()
    if not settings.evolution_api_base_url or not settings.evolution_api_token:
        raise IntegrationError(
            message="Evolution API não configurada. Defina EVOLUTION_API_BASE_URL e EVOLUTION_API_TOKEN no .env",
            code="evolution_not_configured",
        )

    url = f"{settings.evolution_api_base_url.rstrip('/')}{path}"
    headers = {"apikey": settings.evolution_api_token}

    async with httpx.AsyncClient(timeout=timeout_seconds) as client:
        try:
            if method == "GET":
                resp = await client.get(url, headers=headers)
            elif method == "POST":
                resp = await client.post(url, json=json_body or {}, headers=headers)
            elif method == "DELETE":
                resp = await client.delete(url, headers=headers)
            else:
                raise ValueError(f"Unsupported method: {method}")
        except httpx.HTTPError as exc:
            raise IntegrationError(
                message=f"Falha ao conectar com Evolution API: {exc}",
                code="evolution_network_error",
            ) from exc

    if resp.status_code >= 400:
        body_text = resp.text[:500]
        logger.warning(
            "evolution_api_error",
            extra={
                "event": "evolution_api_error",
                "status_code": resp.status_code,
                "body": body_text,
                "path": path,
            },
        )
        raise IntegrationError(
            message=f"Evolution API retornou erro ({resp.status_code}): {body_text}",
            code="evolution_api_error",
        )

    try:
        return resp.json()
    except Exception:
        return {}


# ── Endpoints ────────────────────────────────────────────────────


@router.post("/whatsapp/instance", response_model=InstanceCreateResponse)
async def create_whatsapp_instance(
    company_id: str = Depends(get_company_id_from_user),
) -> InstanceCreateResponse:
    """Create an Evolution API instance for this tenant."""
    settings = get_settings()
    webhook_url = f"{settings.app_base_url.rstrip('/')}{settings.api_prefix}/webhooks/whatsapp"

    try:
        await _evolution_request(
            "POST",
            "/instance/create",
            json_body={
                "instanceName": company_id,
                "integration": "WHATSAPP-BAILEYS",
                "qrcode": True,
                "webhook": {
                    "url": webhook_url,
                    "events": [
                        "MESSAGES_UPSERT",
                    ],
                    "webhookByEvents": False,
                    "webhookBase64": False,
                },
            },
        )
    except IntegrationError as exc:
        # 409 or 403 = instance already exists — that's fine
        # Evolution v2 returns 403 with "already in use" for duplicate names
        err_msg = str(exc.message).lower()
        is_duplicate = "409" in err_msg or "403" in err_msg or "already" in err_msg
        if is_duplicate:
            logger.info(
                "whatsapp_instance_already_exists",
                extra={"event": "whatsapp_instance_already_exists", "company_id": company_id},
            )
            return InstanceCreateResponse(instance_name=company_id, status="already_exists")
        raise

    logger.info(
        "whatsapp_instance_created",
        extra={"event": "whatsapp_instance_created", "company_id": company_id},
    )
    return InstanceCreateResponse(instance_name=company_id, status="created")


@router.get("/whatsapp/qrcode", response_model=QrCodeResponse)
async def get_whatsapp_qrcode(
    company_id: str = Depends(get_company_id_from_user),
) -> QrCodeResponse:
    """Get QR code data to connect WhatsApp."""
    import asyncio

    settings = get_settings()
    webhook_url = f"{settings.app_base_url.rstrip('/')}{settings.api_prefix}/webhooks/whatsapp"

    async def _ensure_instance() -> dict[str, Any]:
        """Create instance if it doesn't exist. Returns create response."""
        try:
            return await _evolution_request(
                "POST",
                "/instance/create",
                json_body={
                    "instanceName": company_id,
                    "integration": "WHATSAPP-BAILEYS",
                    "qrcode": True,
                    "webhook": {
                        "url": webhook_url,
                        "events": ["MESSAGES_UPSERT"],
                        "webhookByEvents": False,
                        "webhookBase64": False,
                    },
                },
                timeout_seconds=15.0,
            )
        except IntegrationError:
            return {}  # Instance may already exist (403/409)

    async def _get_qr() -> dict[str, Any]:
        """Try to get QR code from Evolution."""
        try:
            return await _evolution_request("GET", f"/instance/connect/{company_id}", timeout_seconds=20.0)
        except IntegrationError:
            return {}

    async def _get_state() -> str:
        try:
            status_data = await _evolution_request(
                "GET",
                f"/instance/connectionState/{company_id}",
                timeout_seconds=6.0,
            )
            instance_data = status_data.get("instance", {})
            if isinstance(instance_data, dict):
                return str(instance_data.get("state", "close"))
            return "close"
        except IntegrationError:
            return "close"

    async def _restart_instance() -> None:
        try:
            await _evolution_request(
                "POST",
                f"/instance/restart/{company_id}",
                json_body={},
                timeout_seconds=10.0,
            )
        except IntegrationError:
            # Best effort: some Evolution builds may reject restart depending on state.
            return

    def _extract_qr(data: dict[str, Any]) -> str | None:
        """Extract QR code from multiple Evolution response shapes."""
        if not isinstance(data, dict):
            return None

        direct = data.get("base64") or data.get("code") or data.get("qrCode")
        if isinstance(direct, str) and direct.strip():
            return direct.strip()

        qr_obj = data.get("qrcode")
        if isinstance(qr_obj, dict):
            nested = qr_obj.get("base64") or qr_obj.get("code") or qr_obj.get("qrcode")
            if isinstance(nested, str) and nested.strip():
                return nested.strip()
        elif isinstance(qr_obj, str) and qr_obj.strip():
            return qr_obj.strip()

        nested_data = data.get("data")
        if isinstance(nested_data, dict):
            nested = nested_data.get("base64") or nested_data.get("code")
            if isinstance(nested, str) and nested.strip():
                return nested.strip()
            nested_qr_obj = nested_data.get("qrcode")
            if isinstance(nested_qr_obj, dict):
                nested_qr = nested_qr_obj.get("base64") or nested_qr_obj.get("code")
                if isinstance(nested_qr, str) and nested_qr.strip():
                    return nested_qr.strip()
            elif isinstance(nested_qr_obj, str) and nested_qr_obj.strip():
                return nested_qr_obj.strip()
        return None

    def _extract_pairing_code(data: dict[str, Any]) -> str | None:
        if not isinstance(data, dict):
            return None
        pairing = data.get("pairingCode") or data.get("pairing_code")
        if isinstance(pairing, str) and pairing.strip():
            return pairing.strip()
        nested_data = data.get("data")
        if isinstance(nested_data, dict):
            nested_pairing = nested_data.get("pairingCode") or nested_data.get("pairing_code")
            if isinstance(nested_pairing, str) and nested_pairing.strip():
                return nested_pairing.strip()
        return None

    def _extract_count(data: dict[str, Any]) -> int | None:
        if not isinstance(data, dict):
            return None
        value = data.get("count")
        try:
            return int(value) if value is not None else None
        except (TypeError, ValueError):
            return None

    # Step 1: Ensure instance exists
    create_data = await _ensure_instance()
    logger.info(
        "qr_create_response",
        extra={
            "event": "qr_create_response",
            "company_id": company_id,
            "keys": list(create_data.keys()) if create_data else [],
            "has_code": bool(create_data.get("code")),
            "has_base64": bool(create_data.get("base64")),
            "has_qrcode": bool(create_data.get("qrcode")),
        },
    )
    qr_code = _extract_qr(create_data)
    pairing_code = _extract_pairing_code(create_data)
    qr_count = _extract_count(create_data)

    # Step 2: If create didn't return QR, retry connect a few times.
    restarted_once = False
    if not qr_code and not pairing_code:
        for attempt in range(4):
            if attempt > 0:
                await asyncio.sleep(1.2)
            data = await _get_qr()
            logger.info(
                "qr_connect_response",
                extra={
                    "event": "qr_connect_response",
                    "company_id": company_id,
                    "attempt": attempt + 1,
                    "keys": list(data.keys()) if data else [],
                    "has_code": bool(data.get("code")),
                    "has_base64": bool(data.get("base64")),
                    "has_pairing_code": bool(data.get("pairingCode") or data.get("pairing_code")),
                },
            )
            qr_code = _extract_qr(data)
            pairing_code = _extract_pairing_code(data)
            qr_count = _extract_count(data) or qr_count
            if qr_code or pairing_code:
                break
            state = await _get_state()
            if state == "open":
                break
            # Recovery for stuck `connecting` with no QR payload: force a restart once.
            if not restarted_once and state == "connecting":
                restarted_once = True
                await _restart_instance()
                await asyncio.sleep(2.0)

    logger.info(
        "whatsapp_qrcode_requested",
        extra={
            "event": "whatsapp_qrcode_requested",
            "company_id": company_id,
            "has_qr": bool(qr_code),
            "has_pairing_code": bool(pairing_code),
        },
    )

    return QrCodeResponse(
        instance_name=company_id,
        pairing_code=pairing_code,
        qr_code=qr_code,
        count=qr_count,
    )


@router.get("/whatsapp/status", response_model=ConnectionStateResponse)
async def get_whatsapp_status(
    company_id: str = Depends(get_company_id_from_user),
) -> ConnectionStateResponse:
    """Check WhatsApp connection state."""
    data = await _evolution_request("GET", f"/instance/connectionState/{company_id}")

    instance_data = data.get("instance", {})
    state = instance_data.get("state", "close") if isinstance(instance_data, dict) else "close"

    return ConnectionStateResponse(instance_name=company_id, state=state)


@router.post("/whatsapp/disconnect", response_model=DisconnectResponse)
async def disconnect_whatsapp(
    company_id: str = Depends(get_company_id_from_user),
) -> DisconnectResponse:
    """Logout from WhatsApp (keeps instance)."""
    await _evolution_request("DELETE", f"/instance/logout/{company_id}")

    logger.info(
        "whatsapp_disconnected",
        extra={"event": "whatsapp_disconnected", "company_id": company_id},
    )
    return DisconnectResponse(instance_name=company_id, status="logged_out")


@router.delete("/whatsapp/instance", response_model=DisconnectResponse)
async def delete_whatsapp_instance(
    company_id: str = Depends(get_company_id_from_user),
) -> DisconnectResponse:
    """Delete the Evolution API instance entirely."""
    await _evolution_request("DELETE", f"/instance/delete/{company_id}")

    logger.info(
        "whatsapp_instance_deleted",
        extra={"event": "whatsapp_instance_deleted", "company_id": company_id},
    )
    return DisconnectResponse(instance_name=company_id, status="deleted")
