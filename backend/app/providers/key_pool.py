"""Gemini API Key Pool Manager with Redis Round-Robin and Cooldown Tracking (Task 3.1).

Adheres strictly to EduSense Security & AI-RAG rules:
- Never logs or stores raw API keys in Redis or application logs.
- Identifies keys solely by their non-reversible SHA-256 8-char hex prefix (`key_id`).
- Gracefully degrades to in-process thread-safe Round-Robin & cooldown tracking if Redis is unavailable.
"""

from __future__ import annotations

import hashlib
import inspect
import logging
import threading
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from redis import Redis as SyncRedis
from redis import from_url as sync_redis_from_url
from redis.asyncio import Redis as AsyncRedis
from redis.exceptions import RedisError

from app.clients.redis_client import get_redis_client
from app.core.config import settings

logger = logging.getLogger("edusense.providers.key_pool")

RR_INDEX_KEY: str = "ai:keypool:rr_index"
COOLDOWN_KEY_PREFIX: str = "ai:keypool:cooldown:"
DEFAULT_COOLDOWN_SECONDS: int = 60


def compute_key_id(api_key: str) -> str:
    """Compute a non-reversible 8-character SHA-256 hex prefix identifying an API key."""
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()[:8]


@dataclass(frozen=True)
class KeyEntry:
    """Represents a pooled API key without exposing the secret in repr/logs."""

    key_id: str
    api_key: str = field(repr=False)


def _is_active_cooldown_value(value: Any) -> bool:
    """Return True if a Redis cooldown value represents an active cooldown flag."""
    if value is None:
        return False
    if isinstance(value, (str, bytes)):
        return len(value) > 0
    if isinstance(value, (int, bool)):
        return bool(value)
    return False


class GeminiKeyPoolManager:
    """Manages Round-Robin rotation and 429 cooldown flags for a pool of Gemini API keys."""

    RR_INDEX_KEY: str = RR_INDEX_KEY
    COOLDOWN_KEY_PREFIX: str = COOLDOWN_KEY_PREFIX
    DEFAULT_COOLDOWN_SECONDS: int = DEFAULT_COOLDOWN_SECONDS

    def __init__(
        self,
        api_keys: Sequence[str] | None = None,
        redis_client: Any | None = None,
        sync_redis_client: Any | None = None,
        cooldown_seconds: int = DEFAULT_COOLDOWN_SECONDS,
    ) -> None:
        """Initialize the key pool manager.

        Args:
            api_keys: Explicit sequence of API keys. When None, loads from application settings.
            redis_client: Optional async Redis client (or test double).
            sync_redis_client: Optional sync Redis client (or test double).
            cooldown_seconds: Cooldown TTL in seconds applied when a key hits 429 rate limits.
        """
        if api_keys is None:
            raw_keys: list[str] = list(getattr(settings, "gemini_api_keys", []) or [])
            single_key = getattr(settings, "gemini_api_key", None)
            if single_key and str(single_key).strip():
                raw_keys.append(str(single_key).strip())
        else:
            raw_keys = [str(k) for k in api_keys]

        deduped_keys: list[str] = []
        seen_keys: set[str] = set()
        for raw in raw_keys:
            cleaned = raw.strip()
            if cleaned and cleaned not in seen_keys:
                seen_keys.add(cleaned)
                deduped_keys.append(cleaned)

        self._entries: tuple[KeyEntry, ...] = tuple(
            KeyEntry(key_id=compute_key_id(key), api_key=key) for key in deduped_keys
        )
        self._key_ids: tuple[str, ...] = tuple(entry.key_id for entry in self._entries)
        self._redis = redis_client
        self._sync_redis = sync_redis_client
        self.cooldown_seconds = max(1, int(cooldown_seconds))

        self._lock = threading.Lock()
        self._local_rr_index: int = 0
        self._local_cooldowns: dict[str, float] = {}

    def __repr__(self) -> str:
        """Return safe representation containing only non-reversible key_ids."""
        return (
            f"GeminiKeyPoolManager(key_ids={list(self._key_ids)}, "
            f"cooldown_seconds={self.cooldown_seconds})"
        )

    @property
    def entries(self) -> tuple[KeyEntry, ...]:
        """Return immutable tuple of KeyEntry objects in pool order."""
        return self._entries

    @property
    def key_ids(self) -> tuple[str, ...]:
        """Return immutable tuple of safe 8-char SHA-256 key IDs."""
        return self._key_ids

    @property
    def key_count(self) -> int:
        """Return total number of keys configured in the pool."""
        return len(self._entries)

    @property
    def is_empty(self) -> bool:
        """Return True if no API keys are configured in the pool."""
        return len(self._entries) == 0

    @classmethod
    def cooldown_redis_key(cls, key_id: str) -> str:
        """Build the namespaced Redis key used for key cooldown tracking."""
        return f"{cls.COOLDOWN_KEY_PREFIX}{key_id}"

    # -----------------------------------------------------------------------
    # Internal Client & In-Memory Fallback Helpers
    # -----------------------------------------------------------------------

    def _get_async_redis(self) -> Any | None:
        """Return async Redis client, returning None if unavailable."""
        if self._redis is not None:
            return self._redis
        try:
            return get_redis_client()
        except Exception as exc:
            logger.warning("Async Redis client unavailable for key pool (%s); using local fallback.", exc)
            return None

    def _get_sync_redis(self) -> Any | None:
        """Return sync Redis client, returning None if unavailable."""
        if self._sync_redis is not None:
            return self._sync_redis
        if self._redis is not None and not isinstance(self._redis, AsyncRedis):
            return self._redis
        with self._lock:
            if self._sync_redis is None:
                try:
                    self._sync_redis = sync_redis_from_url(
                        settings.redis_url,
                        encoding="utf-8",
                        decode_responses=True,
                        socket_connect_timeout=1.0,
                        socket_timeout=1.0,
                    )
                except Exception as exc:
                    logger.warning(
                        "Sync Redis client unavailable for key pool (%s); using local fallback.",
                        exc,
                    )
                    return None
            return self._sync_redis

    def _next_local_rr_counter(self) -> int:
        """Increment and return in-process Round-Robin counter safely."""
        with self._lock:
            self._local_rr_index += 1
            return self._local_rr_index

    def _set_local_cooldown(self, key_id: str, ttl_seconds: int) -> None:
        """Record an in-process cooldown expiration timestamp for fallback resilience."""
        expires_at = time.monotonic() + max(1, ttl_seconds)
        with self._lock:
            self._local_cooldowns[key_id] = expires_at

    def _get_local_cooldown_ids(self) -> set[str]:
        """Return active in-process cooled-down key IDs and prune expired entries."""
        now = time.monotonic()
        with self._lock:
            expired = [kid for kid, exp in self._local_cooldowns.items() if now >= exp]
            for kid in expired:
                self._local_cooldowns.pop(kid, None)
            return set(self._local_cooldowns.keys())

    async def _maybe_await(self, value: Any) -> Any:
        """Await value when awaitable, allowing both AsyncMock and sync test doubles."""
        if inspect.isawaitable(value):
            return await value
        return value

    def _order_entries(
        self,
        rr_counter: int,
        cooled_down_ids: set[str],
        allow_cooldown_fallback: bool,
    ) -> list[KeyEntry]:
        """Order pool entries starting at Round-Robin offset, filtering cooled-down keys."""
        total = len(self._entries)
        if total == 0:
            return []
        start_idx = (rr_counter - 1) % total
        rotated = [self._entries[(start_idx + offset) % total] for offset in range(total)]
        available = [entry for entry in rotated if entry.key_id not in cooled_down_ids]
        if available:
            return available
        if allow_cooldown_fallback:
            return rotated
        return []

    # -----------------------------------------------------------------------
    # Synchronous Key Pool API
    # -----------------------------------------------------------------------

    def _next_rr_counter_sync(self) -> int:
        """Atomically increment Round-Robin counter in Redis (sync) with local fallback."""
        client: SyncRedis | Any | None = self._get_sync_redis()
        if client is not None:
            try:
                val = client.incr(self.RR_INDEX_KEY)
                if isinstance(val, int) and not isinstance(val, bool):
                    return val
            except (RedisError, OSError, TimeoutError, ConnectionError, RuntimeError) as exc:
                logger.warning(
                    "Redis INCR %s failed (%s); falling back to local Round-Robin counter.",
                    self.RR_INDEX_KEY,
                    exc,
                )
        return self._next_local_rr_counter()

    def _get_cooldown_ids_sync(self) -> set[str]:
        """Fetch active cooldown flags from Redis (sync) with local fallback."""
        if not self._entries:
            return set()
        client = self._get_sync_redis()
        if client is not None:
            redis_keys = [self.cooldown_redis_key(entry.key_id) for entry in self._entries]
            try:
                values = client.mget(redis_keys)
                if isinstance(values, (list, tuple)) and len(values) == len(self._entries):
                    return {
                        entry.key_id
                        for entry, val in zip(self._entries, values, strict=True)
                        if _is_active_cooldown_value(val)
                    }
                # Fallback if a mock only implemented .get()
                cooled: set[str] = set()
                for entry, rkey in zip(self._entries, redis_keys, strict=True):
                    if _is_active_cooldown_value(client.get(rkey)):
                        cooled.add(entry.key_id)
                return cooled
            except (RedisError, OSError, TimeoutError, ConnectionError, RuntimeError) as exc:
                logger.warning(
                    "Redis cooldown lookup failed (%s); falling back to local cooldown state.",
                    exc,
                )
        return self._get_local_cooldown_ids()

    def get_ordered_candidates(self, allow_cooldown_fallback: bool = False) -> list[KeyEntry]:
        """Return Round-Robin ordered candidate keys, skipping keys currently in cooldown."""
        if not self._entries:
            return []
        rr_counter = self._next_rr_counter_sync()
        cooled_down_ids = self._get_cooldown_ids_sync()
        return self._order_entries(rr_counter, cooled_down_ids, allow_cooldown_fallback)

    def select_key(self, allow_cooldown_fallback: bool = False) -> KeyEntry | None:
        """Select the next available API key using Round-Robin and cooldown filtering."""
        candidates = self.get_ordered_candidates(allow_cooldown_fallback=allow_cooldown_fallback)
        return candidates[0] if candidates else None

    def mark_cooldown(self, key_id: str, ttl_seconds: int | None = None) -> None:
        """Mark key_id as rate-limited in Redis (with TTL) and local fallback on Redis error."""
        ttl = max(1, int(ttl_seconds if ttl_seconds is not None else self.cooldown_seconds))
        redis_key = self.cooldown_redis_key(key_id)
        client = self._get_sync_redis()
        if client is not None:
            try:
                client.set(redis_key, "1", ex=ttl)
                logger.warning(
                    "Marked Gemini API key_id=%s in cooldown for %ds.",
                    key_id,
                    ttl,
                )
                return
            except (RedisError, OSError, TimeoutError, ConnectionError, RuntimeError) as exc:
                logger.warning(
                    "Failed to record Redis cooldown for key_id=%s (%s); recording locally.",
                    key_id,
                    exc,
                )
        self._set_local_cooldown(key_id, ttl)
        logger.warning(
            "Marked Gemini API key_id=%s in local cooldown for %ds.",
            key_id,
            ttl,
        )

    def is_in_cooldown(self, key_id: str) -> bool:
        """Check whether key_id is currently marked in cooldown."""
        client = self._get_sync_redis()
        if client is not None:
            try:
                val = client.get(self.cooldown_redis_key(key_id))
                return _is_active_cooldown_value(val)
            except (RedisError, OSError, TimeoutError, ConnectionError, RuntimeError):
                pass
        return key_id in self._get_local_cooldown_ids()

    # -----------------------------------------------------------------------
    # Asynchronous Key Pool API
    # -----------------------------------------------------------------------

    async def _next_rr_counter_async(self) -> int:
        """Atomically increment Round-Robin counter in Redis (async) with local fallback."""
        client = self._get_async_redis()
        if client is not None:
            try:
                val = await self._maybe_await(client.incr(self.RR_INDEX_KEY))
                if isinstance(val, int) and not isinstance(val, bool):
                    return val
            except (RedisError, OSError, TimeoutError, ConnectionError, RuntimeError) as exc:
                logger.warning(
                    "Async Redis INCR %s failed (%s); falling back to local Round-Robin counter.",
                    self.RR_INDEX_KEY,
                    exc,
                )
        return self._next_local_rr_counter()

    async def _get_cooldown_ids_async(self) -> set[str]:
        """Fetch active cooldown flags from Redis (async) with local fallback."""
        if not self._entries:
            return set()
        client = self._get_async_redis()
        if client is not None:
            redis_keys = [self.cooldown_redis_key(entry.key_id) for entry in self._entries]
            try:
                values = await self._maybe_await(client.mget(redis_keys))
                if isinstance(values, (list, tuple)) and len(values) == len(self._entries):
                    return {
                        entry.key_id
                        for entry, val in zip(self._entries, values, strict=True)
                        if _is_active_cooldown_value(val)
                    }
                cooled: set[str] = set()
                for entry, rkey in zip(self._entries, redis_keys, strict=True):
                    val = await self._maybe_await(client.get(rkey))
                    if _is_active_cooldown_value(val):
                        cooled.add(entry.key_id)
                return cooled
            except (RedisError, OSError, TimeoutError, ConnectionError, RuntimeError) as exc:
                logger.warning(
                    "Async Redis cooldown lookup failed (%s); falling back to local cooldown state.",
                    exc,
                )
        return self._get_local_cooldown_ids()

    async def aget_ordered_candidates(
        self, allow_cooldown_fallback: bool = False
    ) -> list[KeyEntry]:
        """Asynchronously return Round-Robin ordered candidate keys, skipping cooled-down keys."""
        if not self._entries:
            return []
        rr_counter = await self._next_rr_counter_async()
        cooled_down_ids = await self._get_cooldown_ids_async()
        return self._order_entries(rr_counter, cooled_down_ids, allow_cooldown_fallback)

    async def aselect_key(self, allow_cooldown_fallback: bool = False) -> KeyEntry | None:
        """Asynchronously select the next available API key using Round-Robin and cooldown."""
        candidates = await self.aget_ordered_candidates(
            allow_cooldown_fallback=allow_cooldown_fallback
        )
        return candidates[0] if candidates else None

    async def amark_cooldown(self, key_id: str, ttl_seconds: int | None = None) -> None:
        """Asynchronously mark key_id in cooldown on Redis (with TTL) and local fallback."""
        ttl = max(1, int(ttl_seconds if ttl_seconds is not None else self.cooldown_seconds))
        redis_key = self.cooldown_redis_key(key_id)
        client = self._get_async_redis()
        if client is not None:
            try:
                await self._maybe_await(client.set(redis_key, "1", ex=ttl))
                logger.warning(
                    "Marked Gemini API key_id=%s in cooldown for %ds.",
                    key_id,
                    ttl,
                )
                return
            except (RedisError, OSError, TimeoutError, ConnectionError, RuntimeError) as exc:
                logger.warning(
                    "Failed to record async Redis cooldown for key_id=%s (%s); recording locally.",
                    key_id,
                    exc,
                )
        self._set_local_cooldown(key_id, ttl)
        logger.warning(
            "Marked Gemini API key_id=%s in local cooldown for %ds.",
            key_id,
            ttl,
        )

    async def ais_in_cooldown(self, key_id: str) -> bool:
        """Asynchronously check whether key_id is currently marked in cooldown."""
        client = self._get_async_redis()
        if client is not None:
            try:
                val = await self._maybe_await(client.get(self.cooldown_redis_key(key_id)))
                return _is_active_cooldown_value(val)
            except (RedisError, OSError, TimeoutError, ConnectionError, RuntimeError):
                pass
        return key_id in self._get_local_cooldown_ids()


__all__ = [
    "COOLDOWN_KEY_PREFIX",
    "DEFAULT_COOLDOWN_SECONDS",
    "RR_INDEX_KEY",
    "GeminiKeyPoolManager",
    "KeyEntry",
    "compute_key_id",
]
