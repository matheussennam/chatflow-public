from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

import httpx

from app.core.config import Settings
from app.core.errors import EvolutionSendError
from app.core.security import is_safe_url
from app.integrations.http_client import HttpClient

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class SendResult:
    provider_message_id: str | None
    status: str
    status_code: int | None = None
    provider_error: str | None = None
    fallback_used: bool = False


class WhatsAppClient:
    """Stub inicial para MVP.

    Mantém contrato assíncrono e logging estruturado. A implementação real com Evolution
    pode ser adicionada sem mudar o service.
    """

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.http = HttpClient(timeout=8.0, max_retries=2, backoff=0.3)

    def _evolution_headers(self) -> dict[str, str]:
        return {"apikey": self.settings.evolution_api_token or ""}

    def _evolution_base_url(self) -> str:
        return self.settings.evolution_api_base_url.rstrip("/")

    @staticmethod
    def _provider_message_id(payload: Any) -> str | None:
        if not isinstance(payload, dict):
            return None
        key_obj = payload.get("key")
        if isinstance(key_obj, dict):
            key_id = key_obj.get("id")
            if isinstance(key_id, str) and key_id.strip():
                return key_id
        msg_id = payload.get("messageId")
        if isinstance(msg_id, str) and msg_id.strip():
            return msg_id
        return None

    @staticmethod
    def _buttons_fallback_text(*, body_text: str, buttons: list[dict[str, str]]) -> str:
        lines = [body_text]
        for i, btn in enumerate(buttons, 1):
            title = str(btn.get("title") or btn.get("id") or f"Opcao {i}")
            lines.append(f"{i}. {title}")
        return "\n".join(lines)

    @staticmethod
    def _list_fallback_text(*, body_text: str, sections: list[dict[str, Any]]) -> str:
        lines = [body_text]
        idx = 1
        for section in sections:
            for row in section.get("rows", []) or []:
                title = str(row.get("title") or row.get("id") or f"Opcao {idx}")
                lines.append(f"{idx}. {title}")
                idx += 1
        return "\n".join(lines)

    async def _send_text_fallback(
        self,
        *,
        company_id: str,
        contact_id: str,
        text: str,
        status_code: int | None,
        provider_error: str | None,
    ) -> SendResult:
        fallback_result = await self.send_text(
            company_id=company_id,
            contact_id=contact_id,
            text=text,
        )
        return SendResult(
            provider_message_id=fallback_result.provider_message_id,
            status="fallback_text",
            status_code=status_code,
            provider_error=provider_error,
            fallback_used=True,
        )

    async def send_text(
        self,
        *,
        company_id: str,
        contact_id: str,
        text: str,
        reply_to_message_id: str | None = None,
    ) -> SendResult:
        if not self.settings.evolution_api_base_url or not self.settings.evolution_api_token:
            logger.info(
                "whatsapp_send_stub",
                extra={
                    "event": "whatsapp_send_stub",
                    "company_id": company_id,
                    "contact_id": contact_id,
                    "message_id": reply_to_message_id,
                },
            )
            return SendResult(provider_message_id=None, status="mocked")

        url = f"{self._evolution_base_url()}/message/sendText/{company_id}"
        payload = {
            "number": contact_id,
            "text": text,
        }
        headers = self._evolution_headers()

        async with httpx.AsyncClient(timeout=self.http.timeout) as client:
            try:
                response = await self.http.request(lambda: client.post(url, json=payload, headers=headers))
                if response.status_code >= 400:
                    raise EvolutionSendError(message=f"Evolution send failed ({response.status_code})")
                data = response.json()
            except httpx.HTTPError as exc:
                raise EvolutionSendError(message="Evolution send failed (network)") from exc

        return SendResult(
            provider_message_id=self._provider_message_id(data),
            status="sent",
            status_code=response.status_code,
        )

    # ── Interactive messages ────────────────────────────────────────

    async def send_buttons(
        self,
        *,
        company_id: str,
        contact_id: str,
        body_text: str,
        buttons: list[dict[str, str]],
        header: str | None = None,
        footer: str | None = None,
    ) -> SendResult:
        """Send an interactive button message (max 3 buttons).

        Each button dict: {"id": "btn_1", "title": "Yes"}
        Falls back to numbered text when Evolution is not configured.
        """
        if not self.settings.evolution_api_base_url or not self.settings.evolution_api_token:
            fallback = self._buttons_fallback_text(body_text=body_text, buttons=buttons)
            return await self.send_text(company_id=company_id, contact_id=contact_id, text=fallback)

        url = f"{self._evolution_base_url()}/message/sendButtons/{company_id}"
        btn_payload = [{"buttonId": b["id"], "buttonText": {"displayText": b["title"]}} for b in buttons[:3]]
        payloads: list[dict[str, Any]] = [
            {
                "number": contact_id,
                "buttonMessage": {
                    "text": body_text,
                    "buttons": btn_payload,
                    **({"title": header} if header else {}),
                    **({"footerText": footer} if footer else {}),
                },
            },
            {
                "number": contact_id,
                "title": header or "",
                "description": body_text,
                "footerText": footer or "",
                "buttons": btn_payload,
            },
            {
                "number": contact_id,
                "text": body_text,
                "buttons": [{"id": b["id"], "buttonText": str(b["title"]), "type": 1} for b in buttons[:3]],
            },
        ]
        headers = self._evolution_headers()
        last_status_code: int | None = None
        last_error: str | None = None

        async with httpx.AsyncClient(timeout=self.http.timeout) as client:
            for attempt, payload in enumerate(payloads, start=1):
                try:
                    response = await self.http.request(lambda p=payload: client.post(url, json=p, headers=headers))
                except httpx.HTTPError as exc:
                    logger.warning(
                        "whatsapp_send_buttons_network_error",
                        extra={
                            "event": "whatsapp_send_buttons_network_error",
                            "company_id": company_id,
                            "contact_id": contact_id,
                            "attempt": attempt,
                            "error": str(exc),
                        },
                    )
                    last_error = str(exc)
                    continue

                if response.status_code < 400:
                    data = response.json() if response.content else {}
                    return SendResult(
                        provider_message_id=self._provider_message_id(data),
                        status="sent",
                        status_code=response.status_code,
                    )

                last_status_code = response.status_code
                last_error = response.text[:300]
                logger.warning(
                    "whatsapp_send_buttons_api_error",
                    extra={
                        "event": "whatsapp_send_buttons_api_error",
                        "company_id": company_id,
                        "contact_id": contact_id,
                        "attempt": attempt,
                        "status_code": response.status_code,
                        "response": response.text[:300],
                    },
                )

        fallback_text = self._buttons_fallback_text(body_text=body_text, buttons=buttons)
        return await self._send_text_fallback(
            company_id=company_id,
            contact_id=contact_id,
            text=fallback_text,
            status_code=last_status_code,
            provider_error=last_error,
        )

    async def send_list(
        self,
        *,
        company_id: str,
        contact_id: str,
        body_text: str,
        button_text: str,
        sections: list[dict],
        header: str | None = None,
        footer: str | None = None,
    ) -> SendResult:
        """Send an interactive list message.

        sections = [{"title": "Section", "rows": [{"id": "row1", "title": "Row 1", "description": "..."}]}]
        """
        if not self.settings.evolution_api_base_url or not self.settings.evolution_api_token:
            fallback = self._list_fallback_text(body_text=body_text, sections=sections)
            return await self.send_text(company_id=company_id, contact_id=contact_id, text=fallback)

        url = f"{self._evolution_base_url()}/message/sendList/{company_id}"
        row_id_sections = [
            {
                "title": str(section.get("title") or "Opções"),
                "rows": [
                    {
                        "rowId": str(row.get("id") or ""),
                        "title": str(row.get("title") or "Opção"),
                        "description": str(row.get("description") or ""),
                    }
                    for row in (section.get("rows") or [])
                ],
            }
            for section in sections
        ]
        payloads: list[dict[str, Any]] = [
            {
                "number": contact_id,
                "listMessage": {
                    "text": body_text,
                    "buttonText": button_text,
                    "sections": sections,
                    **({"title": header} if header else {}),
                    **({"footerText": footer} if footer else {}),
                },
            },
            {
                "number": contact_id,
                "title": header or "",
                "description": body_text,
                "buttonText": button_text,
                "footerText": footer or "",
                "sections": row_id_sections,
            },
            {
                "number": contact_id,
                "text": body_text,
                "buttonText": button_text,
                "sections": row_id_sections,
            },
        ]
        headers = self._evolution_headers()
        last_status_code: int | None = None
        last_error: str | None = None

        async with httpx.AsyncClient(timeout=self.http.timeout) as client:
            for attempt, payload in enumerate(payloads, start=1):
                try:
                    response = await self.http.request(lambda p=payload: client.post(url, json=p, headers=headers))
                except httpx.HTTPError as exc:
                    logger.warning(
                        "whatsapp_send_list_network_error",
                        extra={
                            "event": "whatsapp_send_list_network_error",
                            "company_id": company_id,
                            "contact_id": contact_id,
                            "attempt": attempt,
                            "error": str(exc),
                        },
                    )
                    last_error = str(exc)
                    continue

                if response.status_code < 400:
                    data = response.json() if response.content else {}
                    return SendResult(
                        provider_message_id=self._provider_message_id(data),
                        status="sent",
                        status_code=response.status_code,
                    )

                last_status_code = response.status_code
                last_error = response.text[:300]
                logger.warning(
                    "whatsapp_send_list_api_error",
                    extra={
                        "event": "whatsapp_send_list_api_error",
                        "company_id": company_id,
                        "contact_id": contact_id,
                        "attempt": attempt,
                        "status_code": response.status_code,
                        "response": response.text[:300],
                    },
                )

        fallback_text = self._list_fallback_text(body_text=body_text, sections=sections)
        return await self._send_text_fallback(
            company_id=company_id,
            contact_id=contact_id,
            text=fallback_text,
            status_code=last_status_code,
            provider_error=last_error,
        )

    async def send_media(
        self,
        *,
        company_id: str,
        contact_id: str,
        media_type: str,
        media_url: str,
        caption: str = "",
    ) -> SendResult:
        """Send image / video / document via Evolution.

        media_type: "image" | "video" | "document"
        """
        if not is_safe_url(media_url):
            logger.warning(
                "whatsapp_send_media_blocked_ssrf",
                extra={
                    "event": "whatsapp_send_media_blocked_ssrf",
                    "company_id": company_id,
                    "contact_id": contact_id,
                    "media_url": media_url,
                },
            )
            fallback_text = caption.strip() or "Nao consegui carregar a midia agora."
            if media_url.strip():
                fallback_text = f"{fallback_text}\nLink: {media_url}"
            return await self._send_text_fallback(
                company_id=company_id,
                contact_id=contact_id,
                text=fallback_text,
                status_code=400,
                provider_error="unsafe_media_url",
            )

        if not self.settings.evolution_api_base_url or not self.settings.evolution_api_token:
            text = f"[{media_type}] {media_url}"
            if caption:
                text += f"\n{caption}"
            return await self.send_text(company_id=company_id, contact_id=contact_id, text=text)

        url = f"{self._evolution_base_url()}/message/sendMedia/{company_id}"
        payloads: list[dict[str, Any]] = [
            {
                "number": contact_id,
                "mediatype": media_type,
                "media": media_url,
                "caption": caption,
            },
            {
                "number": contact_id,
                "mediaType": media_type,
                "media": media_url,
                "caption": caption,
            },
            {
                "number": contact_id,
                "mediatype": media_type,
                "media": media_url,
                "fileName": "media",
                "caption": caption,
            },
        ]
        headers = self._evolution_headers()
        last_status_code: int | None = None
        last_error: str | None = None

        async with httpx.AsyncClient(timeout=self.http.timeout) as client:
            for attempt, payload in enumerate(payloads, start=1):
                try:
                    response = await self.http.request(lambda p=payload: client.post(url, json=p, headers=headers))
                except httpx.HTTPError as exc:
                    logger.warning(
                        "whatsapp_send_media_network_error",
                        extra={
                            "event": "whatsapp_send_media_network_error",
                            "company_id": company_id,
                            "contact_id": contact_id,
                            "attempt": attempt,
                            "error": str(exc),
                        },
                    )
                    last_error = str(exc)
                    continue

                if response.status_code < 400:
                    data = response.json() if response.content else {}
                    return SendResult(
                        provider_message_id=self._provider_message_id(data),
                        status="sent",
                        status_code=response.status_code,
                    )

                last_status_code = response.status_code
                last_error = response.text[:300]
                logger.warning(
                    "whatsapp_send_media_api_error",
                    extra={
                        "event": "whatsapp_send_media_api_error",
                        "company_id": company_id,
                        "contact_id": contact_id,
                        "attempt": attempt,
                        "status_code": response.status_code,
                        "response": response.text[:300],
                    },
                )

        fallback_text = caption.strip() if caption.strip() else media_url
        if caption.strip() and media_url.strip():
            fallback_text = f"{caption}\nFoto: {media_url}"
        return await self._send_text_fallback(
            company_id=company_id,
            contact_id=contact_id,
            text=fallback_text,
            status_code=last_status_code,
            provider_error=last_error,
        )
