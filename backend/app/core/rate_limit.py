"""Sliding-window in-memory rate limiter with proxy-aware client key resolution."""

from __future__ import annotations

import math
import time
from collections import defaultdict, deque
from threading import Lock

from fastapi import Request

from app.core.errors import AppError


def resolve_client_ip(request: Request, trust_proxy: bool) -> str:
    """Resolve client IP from X-Forwarded-For only when trust_proxy=True."""
    if trust_proxy:
        forwarded = request.headers.get("X-Forwarded-For", "").strip()
        if forwarded:
            first_ip = forwarded.split(",")[0].strip()
            if first_ip:
                return first_ip
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


class SlidingWindowRateLimiter:
    """Thread-safe 60-second sliding-window rate limiter keyed by bucket and client IP."""

    def __init__(self, window_seconds: int = 60) -> None:
        self._window_seconds = window_seconds
        self._buckets: dict[tuple[str, str], deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check(self, bucket: str, client_key: str, limit: int) -> None:
        """Record request if within limit, otherwise raise AppError(429) with Retry-After."""
        if limit <= 0:
            return
        now = time.monotonic()
        cutoff = now - self._window_seconds
        key = (bucket, client_key)

        with self._lock:
            q = self._buckets[key]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= limit:
                retry_after = max(1, math.ceil(self._window_seconds - (now - q[0])))
                raise AppError(
                    status_code=429,
                    code="rate_limited",
                    message="Too many requests. Please wait before retrying.",
                    headers={"Retry-After": str(retry_after)},
                )
            q.append(now)

    def clear(self) -> None:
        """Reset all tracked client request windows."""
        with self._lock:
            self._buckets.clear()
