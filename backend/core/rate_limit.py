"""Lightweight sliding-window rate limiter for sensitive endpoints."""

import threading
import time
from collections import defaultdict, deque

from fastapi import Request

from core.config import settings
from core.errors import AppError


class SlidingWindowLimiter:
    """In-memory per-key sliding-window rate limiter."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, max_requests: int, window_seconds: int) -> None:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._hits[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= max_requests:
                raise AppError(
                    "rate_limited",
                    "Too many requests. Please wait a moment and try again.",
                    429,
                )
            bucket.append(now)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = SlidingWindowLimiter()


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",", maxsplit=1)[0].strip()
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def rate_limit(scope: str, max_requests: int | None = None, window_seconds: int | None = None):
    """FastAPI dependency enforcing a per-IP rate limit for a given scope."""

    def dependency(request: Request) -> None:
        limit = max_requests if max_requests is not None else settings.auth_rate_limit_requests
        window = (
            window_seconds
            if window_seconds is not None
            else settings.auth_rate_limit_window_seconds
        )
        key = f"{scope}:{client_ip(request)}"
        limiter.check(key, limit, window)

    return dependency
