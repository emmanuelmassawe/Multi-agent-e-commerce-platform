"""Two-tier cache for the local hashed embedding: process LRU over Redis."""

import hashlib
import json
from collections import OrderedDict
from collections.abc import Callable

from redis.asyncio import Redis
from redis.exceptions import RedisError

from clos.application.memory import EmbeddingCachePort, Features, features


def _key(text: str) -> str:
    # features() is casefold/whitespace insensitive, so normalize the key too.
    return hashlib.sha256(" ".join(text.split()).casefold().encode()).hexdigest()


def _encode(value: Features) -> bytes:
    return json.dumps(
        {"dense": value.dense, "sparse": {str(k): v for k, v in value.sparse.items()}}
    ).encode()


def _decode(raw: bytes | str) -> Features:
    data = json.loads(raw)
    return Features(
        dense=[float(v) for v in data["dense"]],
        sparse={int(k): float(v) for k, v in data["sparse"].items()},
    )


class HybridEmbeddingCache(EmbeddingCachePort):
    """L1 in-process LRU (no I/O) in front of L2 Redis, compute as last resort.

    The embedding itself is a cheap pure function, so every layer must be
    faster than recomputing: L1 hits cost microseconds, L2 hits one Redis
    round trip, and any Redis failure simply falls back to computing — the
    cache can never block retrieval or ingestion.
    """

    def __init__(
        self,
        redis: Redis,
        *,
        max_local: int = 2048,
        ttl_seconds: int = 86_400,
        compute: Callable[[str], Features] = features,
    ) -> None:
        if max_local < 1 or ttl_seconds < 1:
            raise ValueError("Cache size and TTL must be positive")
        self.redis = redis
        self.max_local = max_local
        self.ttl_seconds = ttl_seconds
        self.compute = compute
        self._local: OrderedDict[str, Features] = OrderedDict()

    def _remember(self, key: str, value: Features) -> None:
        self._local[key] = value
        self._local.move_to_end(key)
        while len(self._local) > self.max_local:
            self._local.popitem(last=False)

    async def get_or_compute(self, text: str) -> Features:
        key = _key(text)
        hit = self._local.get(key)
        if hit is not None:
            self._local.move_to_end(key)
            return hit
        try:
            raw = await self.redis.get("clos:emb:" + key)
            if raw is not None:
                value = _decode(raw)
                self._remember(key, value)
                return value
        except (RedisError, ValueError, KeyError):
            # L2 is best-effort: a Redis outage or a corrupt entry must not
            # block the caller, which can always recompute locally.
            pass
        value = self.compute(text)
        self._remember(key, value)
        try:
            await self.redis.set("clos:emb:" + key, _encode(value), ex=self.ttl_seconds)
        except RedisError:
            pass
        return value
