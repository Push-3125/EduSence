"""Comprehensive Token Counting, 2-Tier Budget, Pre-Filter & Cache Service (YC 3).

Implements all requirements of YC 3:
1. Exact token counting via `tiktoken` (eliminates `.split()` heuristics and hard `[:60]` slicing).
2. 2-Tier Token Budgets:
   - Tier 1 (Per-feature / request): `max_input_tokens` and `max_output_tokens` from `settings`.
   - Tier 2 (Per-user / daily): Atomic Redis counter per `(user_id, YYYY-MM-DD)`, fail-closed when Redis is down.
3. Automatic Pre-filter: removes repeated headers/footers, page numbers, dense TOC dot-leaders,
   and trailing References/Bibliography blocks before embedding or LLM invocation.
4. Input-Hash Cache: caches AI results in Redis keyed by `(content_hash, clo_hash, mode, model)`.
5. Model Routing & Budget-Exceeded Fallback Hook: routes light vs heavy tasks; when daily budget
   is exceeded, signals automatic fallback to Local Ollama (`fallback_reason="budget_exceeded"`),
   blocking only when Ollama is unavailable.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import uuid
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import lru_cache
from typing import Annotated, Any, Literal

import tiktoken
from fastapi import Depends
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.clients.redis_client import get_redis_client
from app.core.config import settings

logger = logging.getLogger("edusense.services.token_budget")

TaskComplexity = Literal["light", "standard", "heavy"]

# Atomic Redis Lua script: check & reserve daily token budget
_RESERVE_TOKENS_LUA = """
local key = KEYS[1]
local amount = tonumber(ARGV[1])
local budget = tonumber(ARGV[2])
local ttl = tonumber(ARGV[3])

local current = tonumber(redis.call('GET', key) or '0')
if (current + amount) > budget then
    return {0, current, budget}
end
local updated = redis.call('INCRBY', key, amount)
if redis.call('TTL', key) < 0 then
    redis.call('EXPIRE', key, ttl)
end
return {1, updated, budget}
"""


class TokenBudgetError(Exception):
    """Base error for token budget service."""


class TokenBudgetExceededError(TokenBudgetError):
    """Raised when daily user token budget is exceeded and Local Ollama fallback is unavailable."""

    def __init__(self, used_tokens: int, daily_budget: int) -> None:
        self.used_tokens = used_tokens
        self.daily_budget = daily_budget
        super().__init__(
            f"Daily token budget exceeded ({used_tokens}/{daily_budget}) and Local Ollama fallback is unavailable."
        )


class TokenBudgetUnavailableError(TokenBudgetError):
    """Raised when Redis is unavailable (fail-closed per Invariant 7)."""


@dataclass(frozen=True)
class FeatureTokenBudget:
    """Configured per-request token limits for a specific AI feature."""

    feature: str
    max_input_tokens: int
    max_output_tokens: int


@dataclass(frozen=True)
class TokenBudgetDecision:
    """Outcome of pre-flight daily token budget check."""

    allowed: bool
    used_tokens: int
    daily_budget: int
    route_to_ollama: bool = False
    fallback_reason: Literal["none", "budget_exceeded"] = "none"


# ---------------------------------------------------------------------------
# 1. Exact Tokenizer (`tiktoken`)
# ---------------------------------------------------------------------------


@lru_cache(maxsize=8)
def _get_encoding(encoding_name: str = "cl100k_base") -> tiktoken.Encoding:
    return tiktoken.get_encoding(encoding_name)


def count_tokens(text: str | None, model: str | None = None) -> int:
    """Count tokens accurately using tiktoken (replaces `.split()` and char heuristics)."""
    if not text:
        return 0
    try:
        if model:
            try:
                enc = tiktoken.encoding_for_model(model)
            except KeyError:
                enc = _get_encoding("cl100k_base")
        else:
            enc = _get_encoding("cl100k_base")
        return len(enc.encode(text, disallowed_special=()))
    except Exception:
        # Ultra-safe fallback if tiktoken fails on exotic surrogate bytes
        return max(1, len(text) // 4)


def truncate_text_to_tokens(text: str, max_tokens: int, model: str | None = None) -> str:
    """Truncate text cleanly at exact token boundary using tiktoken."""
    if not text or max_tokens <= 0:
        return ""
    enc = _get_encoding("cl100k_base")
    token_ids = enc.encode(text, disallowed_special=())
    if len(token_ids) <= max_tokens:
        return text
    return enc.decode(token_ids[:max_tokens])


# ---------------------------------------------------------------------------
# 2. Per-Feature Request Budget Helpers
# ---------------------------------------------------------------------------


def get_feature_token_budget(feature: str) -> FeatureTokenBudget:
    """Return configured (max_input_tokens, max_output_tokens) for a feature."""
    key = (feature or "").strip().lower()
    if key in ("summary", "course_summary", "chapter_summary", "document_summarization"):
        return FeatureTokenBudget(
            feature=key,
            max_input_tokens=settings.max_input_tokens_summary,
            max_output_tokens=settings.max_output_tokens_summary,
        )
    if key in ("question_gen", "questions", "question_generation"):
        return FeatureTokenBudget(
            feature=key,
            max_input_tokens=settings.max_input_tokens_question_gen,
            max_output_tokens=settings.max_output_tokens_question_gen,
        )
    if key in ("grading", "essay_grading", "practice_grading"):
        return FeatureTokenBudget(
            feature=key,
            max_input_tokens=settings.max_input_tokens_grading,
            max_output_tokens=settings.max_output_tokens_grading,
        )
    if key in ("clo_extract", "clo_extraction"):
        return FeatureTokenBudget(
            feature=key,
            max_input_tokens=settings.max_input_tokens_clo_extract,
            max_output_tokens=settings.max_output_tokens_clo_extract,
        )
    return FeatureTokenBudget(
        feature=key or "chat",
        max_input_tokens=settings.max_input_tokens_chat,
        max_output_tokens=settings.max_output_tokens_chat,
    )


def fit_contexts_to_token_budget(
    contexts: list[str],
    feature: str = "summary",
    *,
    max_input_tokens: int | None = None,
    reserved_prompt_tokens: int = 450,
) -> list[str]:
    """Pack context blocks strictly within feature input token budget (replaces hard `[:60]` slicing)."""
    budget = max_input_tokens or get_feature_token_budget(feature).max_input_tokens
    available = max(256, budget - reserved_prompt_tokens)
    packed: list[str] = []
    used = 0
    for block in contexts:
        clean = (block or "").strip()
        if not clean:
            continue
        t_cnt = count_tokens(clean)
        if used + t_cnt <= available:
            packed.append(clean)
            used += t_cnt
        else:
            remaining = available - used
            if remaining >= 120:
                packed.append(truncate_text_to_tokens(clean, remaining))
            break
    return packed


# ---------------------------------------------------------------------------
# 3. Automatic Pre-Filter (Headers/Footers, Page Numbers, TOC, References)
# ---------------------------------------------------------------------------

_PAGE_NUMBER_RE = re.compile(
    r"^\s*(?:[-–—]\s*)?(?:page|trang|slide)?\s*\d{1,4}(?:\s*(?:/|of|trên)\s*\d{1,4})?\s*(?:[-–—])?\s*$",
    re.IGNORECASE,
)
_TOC_DOT_LEADER_RE = re.compile(r"^.{3,120}\.{4,}\s*\d{1,4}\s*$")
_REFERENCES_HEADING_RE = re.compile(
    r"^\s*(?:#{1,4}\s*)?(?:\d+\.?\s*)?(?:references|bibliography|works\s+cited|tài\s+liệu\s+tham\s+khảo)\s*$",
    re.IGNORECASE,
)
_COPYRIGHT_FOOTER_RE = re.compile(
    r"^\s*(?:©|\(c\)|copyright|all\s+rights\s+reserved|bản\s+quyền).*$",
    re.IGNORECASE,
)


def prefilter_document_pages(pages: list[str]) -> list[str]:
    """Strip repeated headers/footers, page numbers, TOC dot-leaders, and trailing References."""
    if not pages:
        return []

    # Detect repeated short header/footer lines appearing on >= 3 distinct pages
    line_page_freq: Counter[str] = Counter()
    for page in pages:
        seen_on_page: set[str] = set()
        raw_lines = [ln.strip() for ln in (page or "").splitlines() if ln.strip()]
        candidates = raw_lines[:2] + raw_lines[-2:] if len(raw_lines) > 4 else raw_lines
        for ln in candidates:
            if len(ln) <= 120:
                norm = re.sub(r"\s+", " ", ln.lower())
                if norm not in seen_on_page:
                    seen_on_page.add(norm)
                    line_page_freq[norm] += 1

    min_repeat = 3 if len(pages) >= 4 else 999
    repeated_lines = {ln for ln, freq in line_page_freq.items() if freq >= min_repeat}

    cleaned_pages: list[str] = []
    in_references_tail = False
    total_pages = len(pages)

    for idx, page in enumerate(pages):
        # Only drop trailing References section when it starts in the final 25% of the document
        is_tail_zone = total_pages >= 4 and idx >= int(total_pages * 0.75)
        if in_references_tail and is_tail_zone:
            continue

        kept_lines: list[str] = []
        for raw_ln in (page or "").splitlines():
            ln = raw_ln.strip()
            if not ln:
                continue
            if _PAGE_NUMBER_RE.match(ln):
                continue
            if _COPYRIGHT_FOOTER_RE.match(ln):
                continue
            if _TOC_DOT_LEADER_RE.match(ln):
                continue
            norm = re.sub(r"\s+", " ", ln.lower())
            if norm in repeated_lines:
                continue
            if is_tail_zone and _REFERENCES_HEADING_RE.match(ln):
                in_references_tail = True
                break
            kept_lines.append(ln)

        cleaned_pages.append("\n".join(kept_lines))
    return cleaned_pages


def prefilter_text(text: str) -> str:
    """Clean a single text block by stripping page numbers, footers, and TOC dot-leaders."""
    if not text:
        return ""
    kept: list[str] = []
    for raw_ln in text.splitlines():
        ln = raw_ln.strip()
        if not ln:
            continue
        if _PAGE_NUMBER_RE.match(ln) or _COPYRIGHT_FOOTER_RE.match(ln) or _TOC_DOT_LEADER_RE.match(ln):
            continue
        kept.append(ln)
    return "\n".join(kept)


# ---------------------------------------------------------------------------
# 4. Deterministic Input-Hash Cache Key & Model Router
# ---------------------------------------------------------------------------


def compute_input_cache_key(
    *,
    content_text: str,
    clo_codes: list[str] | None = None,
    mode: str = "default",
    model: str = "",
) -> str:
    """Build deterministic SHA-256 cache key from (content_hash, clo_hash, mode, model)."""
    c_hash = hashlib.sha256((content_text or "").encode("utf-8")).hexdigest()[:24]
    clo_norm = ",".join(sorted((c or "").strip().upper() for c in (clo_codes or []) if c))
    clo_hash = hashlib.sha256(clo_norm.encode("utf-8")).hexdigest()[:12]
    raw = f"{c_hash}:{clo_hash}:{(mode or '').strip().lower()}:{(model or '').strip().lower()}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def select_model_for_task(complexity: TaskComplexity = "standard") -> str:
    """Route lightweight tasks to cheaper models and complex synthesis/grading to primary model."""
    primary_provider = (settings.llm_primary_provider or "deepseek").strip().lower()
    if complexity == "light":
        if primary_provider == "deepseek" and settings.deepseek_enabled and settings.deepseek_api_key:
            return settings.deepseek_model
        if settings.gemini_fallback_models:
            return settings.gemini_fallback_models[0]
        return settings.gemini_model
    if primary_provider == "deepseek" and settings.deepseek_enabled and settings.deepseek_api_key:
        return settings.deepseek_model
    return settings.gemini_model


# ---------------------------------------------------------------------------
# 5. TokenBudgetService (Redis Atomic Daily Budget + Cache)
# ---------------------------------------------------------------------------


class TokenBudgetService:
    """Manages daily per-user token budget (fail-closed Redis) and input-hash AI response caching."""

    CACHE_TTL_SECONDS: int = 86400  # 24 hours
    BUDGET_TTL_SECONDS: int = 172800  # 48 hours

    def __init__(self, redis_client: Redis | None = None) -> None:
        self._redis = redis_client

    @staticmethod
    def _daily_budget_key(user_id: uuid.UUID) -> str:
        today = datetime.now(UTC).strftime("%Y-%m-%d")
        return f"edusense:token_budget:{user_id}:{today}"

    @staticmethod
    def _cache_key(digest: str) -> str:
        return f"edusense:ai_cache:{digest}"

    def resolve_daily_budget(self, plan_code: str = "free") -> int:
        """Resolve daily token budget (pro tier gets 3x base daily budget)."""
        base = max(1000, int(settings.daily_user_token_budget))
        if (plan_code or "").strip().lower() == "pro":
            return base * 3
        return base

    async def get_daily_usage(self, user_id: uuid.UUID, plan_code: str = "free") -> tuple[int, int]:
        """Return (used_tokens_today, daily_budget) from Redis."""
        budget = self.resolve_daily_budget(plan_code)
        if self._redis is None:
            return 0, budget
        try:
            raw = await self._redis.get(self._daily_budget_key(user_id))
            used = int(raw) if raw is not None else 0
            return max(0, used), budget
        except RedisError as exc:
            logger.error("Redis unavailable while reading daily token budget: %s", exc)
            raise TokenBudgetUnavailableError(
                "Token budget service is temporarily unavailable."
            ) from exc

    async def check_and_reserve_daily_tokens(
        self,
        *,
        user_id: uuid.UUID,
        estimated_tokens: int,
        plan_code: str = "free",
    ) -> TokenBudgetDecision:
        """Atomically check & reserve daily tokens in Redis (fail-closed if Redis down).

        When budget is exceeded:
        - If `settings.ollama_enabled` is True -> signals `route_to_ollama=True`,
          `fallback_reason="budget_exceeded"`.
        - Otherwise raises `TokenBudgetExceededError`.
        """
        budget = self.resolve_daily_budget(plan_code)
        amount = max(1, int(estimated_tokens))
        if self._redis is None:
            raise TokenBudgetUnavailableError("Redis client not configured for token budget.")

        key = self._daily_budget_key(user_id)
        try:
            res = await self._redis.eval(  # type: ignore[misc]
                _RESERVE_TOKENS_LUA,
                1,
                key,
                str(amount),
                str(budget),
                str(self.BUDGET_TTL_SECONDS),
            )
            allowed_flag = int(res[0]) == 1
            used = int(res[1])
        except RedisError as exc:
            logger.error("Redis error reserving daily tokens (fail-closed): %s", exc)
            raise TokenBudgetUnavailableError(
                "Token budget service is temporarily unavailable."
            ) from exc

        if allowed_flag:
            return TokenBudgetDecision(
                allowed=True,
                used_tokens=used,
                daily_budget=budget,
                route_to_ollama=False,
                fallback_reason="none",
            )

        if settings.ollama_enabled:
            logger.warning(
                "User %s exceeded daily token budget (%d/%d); routing to Local Ollama.",
                user_id,
                used,
                budget,
            )
            return TokenBudgetDecision(
                allowed=True,
                used_tokens=used,
                daily_budget=budget,
                route_to_ollama=True,
                fallback_reason="budget_exceeded",
            )

        raise TokenBudgetExceededError(used_tokens=used, daily_budget=budget)

    async def record_daily_tokens(
        self,
        *,
        user_id: uuid.UUID,
        tokens: int,
    ) -> int:
        """Increment Redis daily token usage counter after an AI call completes."""
        amount = max(0, int(tokens))
        if self._redis is None or amount <= 0:
            return 0
        key = self._daily_budget_key(user_id)
        try:
            updated = int(await self._redis.incrby(key, amount))
            await self._redis.expire(key, self.BUDGET_TTL_SECONDS)
            return updated
        except RedisError:
            logger.warning("Failed to record daily token usage in Redis for user %s", user_id)
            return 0

    async def reconcile_actual_tokens(
        self,
        *,
        user_id: uuid.UUID,
        estimated_tokens: int,
        actual_tokens: int,
    ) -> None:
        """Adjust Redis daily token counter by (actual - estimated) after provider response."""
        if self._redis is None:
            return
        delta = int(actual_tokens) - int(estimated_tokens)
        if delta == 0:
            return
        key = self._daily_budget_key(user_id)
        try:
            updated = await self._redis.incrby(key, delta)
            if updated < 0:
                await self._redis.set(key, 0, ex=self.BUDGET_TTL_SECONDS)
        except RedisError:
            logger.warning("Failed to reconcile actual token delta for user %s", user_id)

    async def get_cached_result(self, cache_digest: str) -> dict[str, Any] | None:
        """Retrieve cached AI result by deterministic input hash."""
        if self._redis is None:
            return None
        try:
            raw = await self._redis.get(self._cache_key(cache_digest))
            if not raw:
                return None
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else None
        except Exception:
            return None

    async def set_cached_result(
        self,
        cache_digest: str,
        payload: dict[str, Any],
        ttl_seconds: int | None = None,
    ) -> None:
        """Store AI result in Redis cache keyed by deterministic input hash."""
        if self._redis is None:
            return
        try:
            await self._redis.set(
                self._cache_key(cache_digest),
                json.dumps(payload, ensure_ascii=False),
                ex=ttl_seconds or self.CACHE_TTL_SECONDS,
            )
        except Exception:
            logger.debug("Failed to cache AI result for digest %s", cache_digest)


async def get_token_budget_service(
    redis_client: Annotated[Redis, Depends(get_redis_client)],
) -> TokenBudgetService:
    """FastAPI dependency provider for TokenBudgetService."""
    return TokenBudgetService(redis_client=redis_client)
