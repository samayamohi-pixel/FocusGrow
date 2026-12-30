"""Configurable rate-limiting backends (single-process memory default, strict Redis in prod)."""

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

    def __init__(self, redis_url: str, fail_closed: bool = True) -> None:
        import redis  # lazy optional dependency

        self._fail_closed = fail_closed
        self._client = redis.Redis.from_url(
            redis_url, socket_timeout=2.0, socket_connect_timeout=2.0
        )
        self._client.ping()

    def check(self, key: str, limit: int, window_secs: int) -> tuple[bool, int]:
        redis_key = f"fg:rl:{key}"
        try:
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
        except Exception as exc:
            logger.error(
                "Redis rate limiter operation failed (%s); fail_closed=%s.",
                type(exc).__name__,
                self._fail_closed,
            )
            if self._fail_closed:
                return False, max(1, int(window_secs))
            return True, 0


def build_bucket_key(client_ip: str, scope: str) -> str:
    """Construct a non-PII bucket key from client IP and scope."""
    return f"{_anonymize_ip(client_ip)}:{scope}"


def create_rate_limiter(
    backend: str = "memory",
    redis_url: str = "",
    env: str = "development",
) -> RateLimiter:
    """Build configured rate limiter.

    - In `development`/`testing`/`staging`, falls back to in-memory limiting if Redis is unset or unreachable.
    - In `production`, `RATE_LIMIT_BACKEND=redis` requires `RATE_LIMIT_REDIS_URL` and fails fast if
      Redis is unavailable — never silently downgrading to single-process memory limiting.
    """
    mode = (backend or "memory").strip().lower()
    is_prod = (env or "development").strip().lower() == "production"

    if mode != "redis":
        return InMemoryRateLimiter()

    if not redis_url:
        if is_prod:
            logger.error("RATE_LIMIT_BACKEND=redis requires RATE_LIMIT_REDIS_URL in production.")
            raise RuntimeError(
                "RATE_LIMIT_REDIS_URL must be configured when RATE_LIMIT_BACKEND=redis in production."
            )
        logger.warning(
            "RATE_LIMIT_BACKEND=redis requested without RATE_LIMIT_REDIS_URL; falling back to in-memory limiter in %s.",
            env,
        )
        return InMemoryRateLimiter()

    try:
        limiter = RedisRateLimiter(redis_url, fail_closed=is_prod)
        logger.info("Using Redis-backed rate limiter (fail_closed=%s).", is_prod)
        return limiter
    except Exception as exc:
        if is_prod:
            logger.error(
                "Redis rate limiter unreachable in production (%s); refusing to downgrade to in-memory limiting.",
                type(exc).__name__,
            )
            raise RuntimeError(
                f"Redis rate limiter is unreachable in production ({type(exc).__name__})."
            ) from exc
        logger.warning(
            "Redis rate limiter unavailable (%s) in %s; falling back to single-process in-memory limiter.",
            type(exc).__name__,
            env,
        )
        return InMemoryRateLimiter()
