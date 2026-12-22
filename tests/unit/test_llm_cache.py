"""Hybrid LLM response cache: exact prompt replay plus near-paraphrase replay."""

import asyncio
import json

import pytest

from clos.adapters.llm.cache import CachingLLM, HybridLLMCache
from clos.application.llm import LLMRequest, LLMResponse


class FakeRedis:
    def __init__(self) -> None:
        self.strings: dict[str, bytes] = {}
        self.hashes: dict[str, dict[str, str | bytes]] = {}
        self.string_ex: dict[str, int] = {}
        self.expirations: dict[str, int] = {}

    async def get(self, key: str) -> bytes | None:
        return self.strings.get(key)

    async def set(self, key: str, value: bytes, ex: int | None = None) -> bool:
        self.strings[key] = value
        if ex is not None:
            self.string_ex[key] = ex
        return True

    async def hset(self, name: str, key: str, value: str | bytes) -> int:
        self.hashes.setdefault(name, {})[key] = value
        return 1

    async def hgetall(self, name: str) -> dict[str, str | bytes]:
        return dict(self.hashes.get(name, {}))

    async def hdel(self, name: str, *keys: str) -> int:
        bucket = self.hashes.get(name, {})
        return sum(1 for key in keys if bucket.pop(key, None) is not None)

    async def expire(self, name: str, seconds: int) -> bool:
        self.expirations[name] = seconds
        return True


def request(prompt: str, *, tenant: str = "tenant-1", task: str = "classify") -> LLMRequest:
    return LLMRequest(task=task, prompt=prompt, tenant_id=tenant, run_id="run-1")


def response(text: str) -> LLMResponse:
    return LLMResponse(text=text, model="fake", input_tokens=10, output_tokens=5)


def make_cache(**kwargs: object) -> tuple[HybridLLMCache, FakeRedis]:
    redis = FakeRedis()
    cache = HybridLLMCache(redis, **kwargs)  # type: ignore[arg-type]
    return cache, redis


def age_all_candidates(redis: FakeRedis, when: float) -> None:
    for fields in redis.hashes.values():
        for field, raw in fields.items():
            entry = json.loads(raw)
            entry["t"] = when
            fields[field] = json.dumps(entry).encode()


def test_exact_prompt_hit_replays_the_response() -> None:
    cache, redis = make_cache()
    asyncio.run(cache.set(request("What is the return policy?"), response("30 days")))
    hit = asyncio.run(cache.get(request("What is the return policy?")))
    assert hit is not None
    assert hit.text == "30 days"
    assert hit.input_tokens == 10  # token counts replay for budgets
    assert all(ttl == 600 for ttl in redis.string_ex.values())
    assert all(ttl == 600 for ttl in redis.expirations.values())


def test_unseen_prompt_misses() -> None:
    cache, _ = make_cache()
    asyncio.run(cache.set(request("alpha"), response("first")))
    assert asyncio.run(cache.get(request("beta"))) is None


def test_tenant_and_task_scope_isolate_entries() -> None:
    cache, _ = make_cache()
    asyncio.run(cache.set(request("shared words here"), response("tenant-1 answer")))
    assert asyncio.run(cache.get(request("shared words here", tenant="tenant-2"))) is None
    assert asyncio.run(cache.get(request("shared words here", task="aggregate"))) is None


def test_semantic_hit_for_a_near_paraphrase() -> None:
    cache, _ = make_cache(similarity_threshold=0.9)
    original = "Please tell me the return policy for damaged items in my order"
    asyncio.run(cache.set(request(original), response("30-day returns")))
    paraphrase = "Please tell me the return policy for damaged items in this order"
    hit = asyncio.run(cache.get(request(paraphrase)))
    assert hit is not None
    assert hit.text == "30-day returns"


def test_unrelated_prompt_stays_below_threshold() -> None:
    cache, _ = make_cache(similarity_threshold=0.97)
    asyncio.run(cache.set(request("What is the return policy for my order?"), response("30 days")))
    assert asyncio.run(cache.get(request("cancel shipment tracking number lookup"))) is None


def test_stale_semantic_entries_are_skipped() -> None:
    cache, redis = make_cache(semantic_ttl=600, similarity_threshold=0.5)
    original = "What is the return policy for my order today"
    asyncio.run(cache.set(request(original), response("old")))
    age_all_candidates(redis, when=0.0)  # epoch: far older than semantic_ttl
    paraphrase = "What is the return policy for my order today please"
    assert asyncio.run(cache.get(request(paraphrase))) is None


def test_candidate_bucket_is_capped_oldest_first() -> None:
    cache, redis = make_cache(max_candidates=3)
    for index in range(5):
        asyncio.run(cache.set(request(f"prompt number {index}"), response(str(index))))
        # Distinct timestamps so the trim has a deterministic order.
        age_all_candidates(redis, when=float(index))
    (bucket,) = redis.hashes.values()
    assert len(bucket) == 3
    kept = {json.loads(json.loads(raw)["r"])["text"] for raw in bucket.values()}
    assert kept == {"2", "3", "4"}


def test_threshold_validation() -> None:
    with pytest.raises(ValueError):
        make_cache(similarity_threshold=0.0)
    with pytest.raises(ValueError):
        make_cache(exact_ttl=0)
    with pytest.raises(ValueError):
        make_cache(max_candidates=0)


class CountingPrimary:
    def __init__(self, reply: str) -> None:
        self.reply = reply
        self.calls = 0

    async def complete(self, request: LLMRequest) -> LLMResponse:
        self.calls += 1
        return response(self.reply)


class ExplodingCache:
    async def get(self, request: LLMRequest) -> LLMResponse | None:
        raise ConnectionError("cache down")

    async def set(self, request: LLMRequest, reply: LLMResponse) -> None:
        raise ConnectionError("cache down")


class WriteExplodingCache:
    async def get(self, request: LLMRequest) -> LLMResponse | None:
        return None

    async def set(self, request: LLMRequest, reply: LLMResponse) -> None:
        raise ConnectionError("cache down")


def test_caching_llm_miss_calls_primary_and_stores() -> None:
    cache, _ = make_cache()
    primary = CountingPrimary("fresh")
    llm = CachingLLM(primary, cache)
    out = asyncio.run(llm.complete(request("hello")))
    assert out.text == "fresh"
    assert primary.calls == 1
    assert asyncio.run(cache.get(request("hello"))) is not None


def test_caching_llm_hit_skips_primary() -> None:
    cache, _ = make_cache()
    asyncio.run(cache.set(request("hello"), response("cached")))
    primary = CountingPrimary("fresh")
    llm = CachingLLM(primary, cache)
    out = asyncio.run(llm.complete(request("hello")))
    assert out.text == "cached"
    assert primary.calls == 0


def test_caching_llm_survives_a_dead_cache() -> None:
    primary = CountingPrimary("fresh")
    llm = CachingLLM(primary, ExplodingCache())
    out = asyncio.run(llm.complete(request("hello")))
    assert out.text == "fresh"
    assert primary.calls == 1  # fail-open: the provider path always runs


def test_caching_llm_returns_provider_result_when_the_write_fails() -> None:
    primary = CountingPrimary("fresh")
    llm = CachingLLM(primary, WriteExplodingCache())
    out = asyncio.run(llm.complete(request("hello")))
    assert out.text == "fresh"
    assert primary.calls == 1
