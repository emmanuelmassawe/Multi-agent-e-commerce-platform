"""Two-tier (process LRU over Redis) cache for the local hashed embedding."""

import asyncio

import pytest
from redis.exceptions import ConnectionError as RedisConnectionError

from clos.adapters.embedding_cache import HybridEmbeddingCache
from clos.application.memory import Features, features


class FakeRedis:
    def __init__(self, *, broken: bool = False) -> None:
        self.data: dict[str, bytes] = {}
        self.expirations: dict[str, int] = {}
        self.gets = 0
        self.broken = broken

    async def get(self, key: str) -> bytes | None:
        self.gets += 1
        if self.broken:
            raise RedisConnectionError("redis unavailable")
        return self.data.get(key)

    async def set(self, key: str, value: bytes, ex: int | None = None) -> bool:
        if self.broken:
            raise RedisConnectionError("redis unavailable")
        self.data[key] = value
        if ex is not None:
            self.expirations[key] = ex
        return True


def test_miss_computes_and_populates_both_tiers() -> None:
    redis = FakeRedis()
    cache = HybridEmbeddingCache(redis)  # type: ignore[arg-type]
    value = asyncio.run(cache.get_or_compute("Low stock on SKU-1"))
    assert value == features("Low stock on SKU-1")
    assert redis.gets == 1
    assert any(key.startswith("clos:emb:") for key in redis.data)
    assert all(ttl > 0 for ttl in redis.expirations.values())


def test_first_tier_hit_skips_redis_entirely() -> None:
    redis = FakeRedis()
    cache = HybridEmbeddingCache(redis)  # type: ignore[arg-type]
    asyncio.run(cache.get_or_compute("hello world"))
    gets_after_miss = redis.gets
    asyncio.run(cache.get_or_compute("hello world"))
    assert redis.gets == gets_after_miss  # served from the process LRU


def test_second_tier_hit_populates_process_tier_without_recompute() -> None:
    redis = FakeRedis()
    first = HybridEmbeddingCache(redis)  # type: ignore[arg-type]
    asyncio.run(first.get_or_compute("repeatable text"))

    computations = 0

    def counting_compute(text: str) -> Features:
        nonlocal computations
        computations += 1
        return features(text)

    second = HybridEmbeddingCache(redis, compute=counting_compute)  # type: ignore[arg-type]
    value = asyncio.run(second.get_or_compute("repeatable text"))
    assert computations == 0  # L2 served it; a fresh process L1 was filled
    assert value == features("repeatable text")


def test_redis_outage_still_computes_and_keeps_local_tier() -> None:
    cache = HybridEmbeddingCache(FakeRedis(broken=True))  # type: ignore[arg-type]
    value = asyncio.run(cache.get_or_compute("degraded path"))
    assert value == features("degraded path")
    # The L1 copy survives the outage: the next call needs no Redis at all.
    again = asyncio.run(cache.get_or_compute("degraded path"))
    assert again == value


def test_local_tier_evicts_least_recently_used() -> None:
    computations: list[str] = []

    def counting_compute(text: str) -> Features:
        computations.append(text)
        return features(text)

    cache = HybridEmbeddingCache(
        FakeRedis(),  # type: ignore[arg-type]
        max_local=2,
        compute=counting_compute,
    )
    asyncio.run(cache.get_or_compute("one"))
    asyncio.run(cache.get_or_compute("two"))
    asyncio.run(cache.get_or_compute("one"))  # touch "one" so "two" is oldest
    asyncio.run(cache.get_or_compute("three"))
    assert len(cache._local) == 2
    # Empty the backing store so only the process tier can answer.
    cache.redis = FakeRedis()  # type: ignore[assignment]
    computations.clear()
    asyncio.run(cache.get_or_compute("one"))  # resident (was touched) -> no recompute
    asyncio.run(cache.get_or_compute("two"))  # evicted -> recompute
    assert computations == ["two"]


def test_key_normalisation_shares_entries_across_case_and_spacing() -> None:
    redis = FakeRedis()
    cache = HybridEmbeddingCache(redis)  # type: ignore[arg-type]
    asyncio.run(cache.get_or_compute("Ship  on Friday"))
    gets = redis.gets
    asyncio.run(cache.get_or_compute("  ship on friday "))
    assert redis.gets == gets  # same normalised key


def test_sparse_keys_survive_the_serialisation_roundtrip() -> None:
    redis = FakeRedis()
    cache = HybridEmbeddingCache(redis)  # type: ignore[arg-type]
    original = asyncio.run(cache.get_or_compute("round trip"))
    assert all(isinstance(key, int) for key in original.sparse)
    # Read the L2 copy back through a fresh process tier.
    fresh = HybridEmbeddingCache(redis)  # type: ignore[arg-type]
    restored = asyncio.run(fresh.get_or_compute("round trip"))
    assert restored.sparse == original.sparse
    assert restored.dense == pytest.approx(original.dense)


def test_cache_dimensions_must_be_positive() -> None:
    with pytest.raises(ValueError):
        HybridEmbeddingCache(FakeRedis(), max_local=0)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        HybridEmbeddingCache(FakeRedis(), ttl_seconds=0)  # type: ignore[arg-type]
