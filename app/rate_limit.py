"""Configurable rate-limiting backends (single-process memory default, optional Redis)."""

from __future__ import annotations

import hashlib
import logging
import time
from collections import defaultdict, deque
from threading import Lock
from typing import Protocol

logger = logging.getLogger(__name__)


class RateLimiter(Protocol):
    """Protocol implemented by all rate-limiting backends."""

    def check(self, key: str, limit: int, window_secs: int) -> tuple[bool, int]:
        """Return (allowed, retry_after_seconds)."""


def _anonymize_ip(client_ip: str) -> str:
    """Hash client IP so rate-limit state never retains raw IP addresses."""
    return hashlib.sha256(client_ip.encode("utf-8", errors="ignore")).hexdigest()[:16]


class InMemoryRateLimiter:
    """Single-process sliding-window rate limiter suitable for dev and single-worker demos."""

    def __init__(self) -> None:
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check(self, key: str, limit: int, window_secs: int) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - window_secs
        with self._lock:
            dq = self._buckets[key]
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if len(dq) >= limit:
                retry_after = max(1, int(window_secs - (now - dq[0])) + 1)
                return False, retry_after
            dq.append(now)
            if len(self._buckets) > 5000:
                stale = [k for k, v in self._buckets.items() if not v or v[-1] <= cutoff]
                for k in stale:
                    del self._buckets[k]
        return True, 0


class RedisRateLimiter:
    """Multi-worker Redis-backed fixed-window rate limiter (requires optional `redis` package)."""

    def __init__(self, redis_url: str) -> None:
        import redis  # lazy optional dependency

        self._client = redis.Redis.from_url(redis_url, socket_timeout=2.0, socket_connect_timeout=2.0)
        self._client.ping()

    def check(self, key: str, limit: int, window_secs: int) -> tuple[bool, int]:
        redis_key = f"fg:rl:{key}"
        pipe = self._client.pipeline(transaction=True)
        pipe.incr(redis_key)
        pipe.ttl(redis_key)
        count, ttl = pipe.execute()
        if int(ttl) < 0:
            self._client.expire(redis_key, window_secs)
            ttl = window_secs
        if int(count) > limit:
            return False, max(1, int(ttl))
        return True, 0


def build_bucket_key(client_ip: str, scope: str) -> str:
    """Construct a non-PII bucket key from client IP and scope."""
    return f"{_anonymize_ip(client_ip)}:{scope}"


def create_rate_limiter(backend: str = "memory", redis_url: str = "") -> RateLimiter:
    """Build configured rate limiter with safe fallback to in-memory limiting."""
    mode = (backend or "memory").strip().lower()
    if mode == "redis":
        if not redis_url:
            logger.warning(
                "RATE_LIMIT_BACKEND=redis requested without RATE_LIMIT_REDIS_URL; falling back to in-memory limiter."
            )
            return InMemoryRateLimiter()
        try:
            limiter = RedisRateLimiter(redis_url)
            logger.info("Using Redis-backed rate limiter.")
            return limiter
        except Exception as exc:
            logger.warning(
                "Redis rate limiter unavailable (%s); falling back to single-process in-memory limiter.",
                type(exc).__name__,
            )
            return InMemoryRateLimiter()
    return InMemoryRateLimiter()
