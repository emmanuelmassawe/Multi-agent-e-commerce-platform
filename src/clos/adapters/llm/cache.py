"""Hybrid LLM response cache: exact prompt match, then feature-space similarity."""

import hashlib
import json
import time
from collections.abc import Awaitable, Callable
from typing import Any, cast

from redis.asyncio import Redis

from clos.application.llm import LLMCachePort, LLMPort, LLMRequest, LLMResponse
from clos.application.memory import Features, features


def _exact_key(request: LLMRequest) -> str:
    digest = hashlib.sha256(
        f"{request.tenant_id}\n{request.task}\n{request.prompt}".encode()
    ).hexdigest()
    return f"clos:llm:exact:{digest}"


def _bucket(request: LLMRequest) -> str:
    # Tenant and task scope every semantic candidate: no cross-tenant or
    # cross-task replay is possible by construction.
    return f"clos:llm:sem:{request.tenant_id}:{request.task}"


def _cosine(a: list[float], b: list[float]) -> float:
    # features() returns unit-normalised dense vectors: the dot product is
    # the cosine similarity.
    return sum(x * y for x, y in zip(a, b, strict=True))


class HybridLLMCache(LLMCachePort):
    """Exact SHA-256 prompt replay first, then near-paraphrase replay.

    The semantic tier compares the prompt's local hashed embedding against a
    bounded per-tenant/task bucket of recent entries: similarity is
    feature-space (token-overlap weighted), not a neural embedding model —
    conservative by design, with short TTLs bounding any staleness.
    """

    def __init__(
        self,
        redis: Redis,
        *,
        exact_ttl: int = 600,
        semantic_ttl: int = 600,
        similarity_threshold: float = 0.97,
        max_candidates: int = 64,
        embed: Callable[[str], Features] = features,
    ) -> None:
        if min(exact_ttl, semantic_ttl) < 1 or max_candidates < 1:
            raise ValueError("Cache TTLs and candidate cap must be positive")
        if not 0.0 < similarity_threshold <= 1.0:
            raise ValueError("Similarity threshold must be within (0, 1]")
        self.redis = redis
        self.exact_ttl = exact_ttl
        self.semantic_ttl = semantic_ttl
        self.similarity_threshold = similarity_threshold
        self.max_candidates = max_candidates
        self.embed = embed

    async def get(self, request: LLMRequest) -> LLMResponse | None:
        raw = await self.redis.get(_exact_key(request))
        if raw is not None:
            return LLMResponse.model_validate(json.loads(raw))
        return await self._semantic(request)

    async def set(self, request: LLMRequest, response: LLMResponse) -> None:
        payload = json.dumps(response.model_dump()).encode()
        exact = _exact_key(request)
        await self.redis.set(exact, payload, ex=self.exact_ttl)
        entry = json.dumps(
            {
                "v": self.embed(request.prompt).dense,
                "r": payload.decode(),
                "t": time.time(),
            }
        )
        bucket = _bucket(request)
        await cast(Awaitable[int], self.redis.hset(bucket, exact, entry))
        await self.redis.expire(bucket, self.semantic_ttl)
        await self._trim(bucket)

    async def _semantic(self, request: LLMRequest) -> LLMResponse | None:
        bucket = _bucket(request)
        candidates = await cast(Awaitable[dict[Any, Any]], self.redis.hgetall(bucket))
        if not candidates:
            return None
        query = self.embed(request.prompt).dense
        now = time.time()
        best_score = -1.0
        best: LLMResponse | None = None
        for raw in candidates.values():
            entry = json.loads(raw)
            if now - float(entry["t"]) > self.semantic_ttl:
                continue
            score = _cosine(query, [float(v) for v in entry["v"]])
            if score > best_score:
                best_score = score
                best = LLMResponse.model_validate_json(entry["r"])
        if best is not None and best_score >= self.similarity_threshold:
            return best
        return None

    async def _trim(self, bucket: str) -> None:
        candidates = await cast(Awaitable[dict[Any, Any]], self.redis.hgetall(bucket))
        if len(candidates) <= self.max_candidates:
            return
        oldest = sorted(
            ((field, json.loads(raw)["t"]) for field, raw in candidates.items()),
            key=lambda pair: pair[1],
        )
        excess = len(oldest) - self.max_candidates
        for field, _timestamp in oldest[:excess]:
            await cast(Awaitable[int], self.redis.hdel(bucket, field))


class CachingLLM:
    """LLMPort wrapper: cache hits replay, misses go to the primary provider.

    The cache is fail-open by contract: any cache error is swallowed so the
    provider path always works, and cached responses keep their original
    token counts so budgets and usage records stay consistent.
    """

    def __init__(self, primary: LLMPort, cache: LLMCachePort) -> None:
        self.primary = primary
        self.cache = cache

    async def complete(self, request: LLMRequest) -> LLMResponse:
        try:
            hit = await self.cache.get(request)
        except Exception:  # cache outages must not break inference
            hit = None
        if hit is not None:
            return hit
        response = await self.primary.complete(request)
        try:
            await self.cache.set(request, response)
        except Exception:  # best-effort write
            pass
        return response

    async def aclose(self) -> None:
        close = getattr(self.primary, "aclose", None)
        if close is not None:
            await close()
