# Shared security helpers: HMAC verification, CSV sanitization, auth rate limiting.
from __future__ import annotations

import hashlib
import hmac
import ipaddress
import socket
import time
from collections import defaultdict, deque
from threading import Lock
from urllib.parse import urlparse


def verify_meta_signature(*, body: bytes, signature_header: str, app_secret: str) -> bool:
    """Validate X-Hub-Signature-256 from Meta webhooks."""
    if not signature_header or not app_secret:
        return False
    prefix = "sha256="
    if not signature_header.startswith(prefix):
        return False
    expected = prefix + hmac.new(app_secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature_header)


_CSV_DANGEROUS_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def sanitize_csv_field(value: str | None) -> str:
    """Prevent CSV injection by escaping dangerous leading characters."""
    if not value:
        return ""
    if value[0] in _CSV_DANGEROUS_PREFIXES:
        return "'" + value
    return value


class AuthRateLimiter:
    """Simple per-key rate limiter for auth endpoints (login / register)."""

    def __init__(self, *, window_seconds: int = 300, max_attempts: int = 10) -> None:
        self.window_seconds = window_seconds
        self.max_attempts = max_attempts
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        with self._lock:
            bucket = self._events[key]
            while bucket and now - bucket[0] > self.window_seconds:
                bucket.popleft()
            if len(bucket) >= self.max_attempts:
                return False
            bucket.append(now)
            return True


_BLOCKED_NETS = (
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("169.254.0.0/16"),
)


def is_safe_url(url: str) -> bool:
    """Block requests to private/internal networks (basic SSRF hardening)."""
    parsed = urlparse((url or "").strip())
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return False
    try:
        infos = socket.getaddrinfo(parsed.hostname, None)
    except (socket.gaierror, ValueError):
        return False

    for _, _, _, _, addr in infos:
        try:
            ip = ipaddress.ip_address(addr[0])
        except ValueError:
            return False
        if any(ip in net for net in _BLOCKED_NETS):
            return False
    return True
