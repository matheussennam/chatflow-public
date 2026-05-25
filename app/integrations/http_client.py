from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any

import httpx


class HttpClient:
    def __init__(self, *, timeout: float = 10.0, max_retries: int = 2, backoff: float = 0.4) -> None:
        self.timeout = timeout
        self.max_retries = max_retries
        self.backoff = backoff

    async def request(self, func: Callable[[], Any]) -> Any:
        attempt = 0
        last_exc: Exception | None = None
        while attempt <= self.max_retries:
            try:
                return await func()
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_exc = exc
                if attempt >= self.max_retries:
                    break
                await asyncio.sleep(self.backoff * (2**attempt))
                attempt += 1
        if last_exc:
            raise last_exc
        raise httpx.TransportError("request failed")
