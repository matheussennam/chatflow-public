from __future__ import annotations

import logging
from dataclasses import dataclass

import httpx

from app.core.config import Settings
from app.core.errors import InstagramSendError
from app.integrations.http_client import HttpClient

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class SendResult:
    provider_message_id: str | None
    status: str


class InstagramClient:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.http = HttpClient(timeout=8.0, max_retries=2, backoff=0.3)

    async def send_text(
        self,
        *,
        company_id: str,
        contact_id: str,
        text: str,
        reply_to_message_id: str | None = None,
    ) -> SendResult:
        if not self.settings.instagram_access_token:
            logger.info(
                "instagram_send_stub",
                extra={
                    "event": "instagram_send_stub",
                    "company_id": company_id,
                    "contact_id": contact_id,
                    "message_id": reply_to_message_id,
                },
            )
            return SendResult(provider_message_id=None, status="mocked")

        url = f"{self.settings.meta_api_base_url.rstrip('/')}/{self.settings.meta_api_version}/me/messages"
        payload = {
            "recipient": {"id": contact_id},
            "message": {"text": text},
            "messaging_type": "RESPONSE",
        }
        headers = {"Authorization": f"Bearer {self.settings.instagram_access_token}"}

        async with httpx.AsyncClient(timeout=self.http.timeout) as client:
            try:
                response = await self.http.request(lambda: client.post(url, json=payload, headers=headers))
                if response.status_code >= 400:
                    raise InstagramSendError(message=f"Instagram send failed ({response.status_code})")
                data = response.json()
            except httpx.HTTPError as exc:
                raise InstagramSendError(message="Instagram send failed (network)") from exc

        provider_id = None
        if isinstance(data, dict):
            provider_id = data.get("message_id")

        return SendResult(provider_message_id=provider_id, status="sent")

    # ── Interactive messages ────────────────────────────────────────

    async def send_quick_replies(
        self,
        *,
        company_id: str,
        contact_id: str,
        text: str,
        quick_replies: list[dict[str, str]],
    ) -> SendResult:
        """Send quick-reply buttons via Instagram Messaging API.

        quick_replies = [{"title": "Yes", "payload": "YES"}, ...]
        """
        if not self.settings.instagram_access_token:
            fallback = text + "\n"
            for i, qr in enumerate(quick_replies, 1):
                fallback += f"\n{i}. {qr['title']}"
            return await self.send_text(company_id=company_id, contact_id=contact_id, text=fallback)

        url = f"{self.settings.meta_api_base_url.rstrip('/')}/{self.settings.meta_api_version}/me/messages"
        qr_items = [
            {"content_type": "text", "title": qr["title"], "payload": qr.get("payload", qr["title"])}
            for qr in quick_replies[:13]
        ]
        payload = {
            "recipient": {"id": contact_id},
            "message": {"text": text, "quick_replies": qr_items},
            "messaging_type": "RESPONSE",
        }
        headers = {"Authorization": f"Bearer {self.settings.instagram_access_token}"}

        async with httpx.AsyncClient(timeout=self.http.timeout) as client:
            try:
                response = await self.http.request(lambda: client.post(url, json=payload, headers=headers))
                if response.status_code >= 400:
                    raise InstagramSendError(message=f"Instagram quick_replies failed ({response.status_code})")
                data = response.json()
            except httpx.HTTPError as exc:
                raise InstagramSendError(message="Instagram quick_replies failed (network)") from exc

        provider_id = data.get("message_id") if isinstance(data, dict) else None
        return SendResult(provider_message_id=provider_id, status="sent")

    async def send_generic_template(
        self,
        *,
        company_id: str,
        contact_id: str,
        elements: list[dict],
    ) -> SendResult:
        """Send a generic template (carousel) via Instagram.

        elements = [{"title": "...", "subtitle": "...", "image_url": "...", "buttons": [...]}]
        """
        if not self.settings.instagram_access_token:
            fallback = ""
            for el in elements:
                fallback += f"📦 {el.get('title', '')}\n{el.get('subtitle', '')}\n\n"
            return await self.send_text(company_id=company_id, contact_id=contact_id, text=fallback.strip())

        url = f"{self.settings.meta_api_base_url.rstrip('/')}/{self.settings.meta_api_version}/me/messages"
        payload = {
            "recipient": {"id": contact_id},
            "message": {
                "attachment": {
                    "type": "template",
                    "payload": {
                        "template_type": "generic",
                        "elements": elements[:10],
                    },
                }
            },
            "messaging_type": "UPDATE",
        }
        headers = {"Authorization": f"Bearer {self.settings.instagram_access_token}"}

        async with httpx.AsyncClient(timeout=self.http.timeout) as client:
            try:
                response = await self.http.request(lambda: client.post(url, json=payload, headers=headers))
                if response.status_code >= 400:
                    raise InstagramSendError(message=f"Instagram generic_template failed ({response.status_code})")
                data = response.json()
            except httpx.HTTPError as exc:
                raise InstagramSendError(message="Instagram generic_template failed (network)") from exc

        provider_id = data.get("message_id") if isinstance(data, dict) else None
        return SendResult(provider_message_id=provider_id, status="sent")
