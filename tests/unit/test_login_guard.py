"""Failure-based login throttling counters (lockout and per-IP spray limit)."""

import asyncio

import pytest

from clos.adapters.quota import LoginThrottledError, RedisLoginGuard


class FakeRedis:
    """Minimal async Redis stand-in for the counters the guard uses."""

    def __init__(self) -> None:
        self.data: dict[str, int] = {}
        self.ttls: dict[str, int] = {}

    async def get(self, key: str) -> str | None:
        value = self.data.get(key)
        return None if value is None else str(value)

    async def incr(self, key: str) -> int:
        self.data[key] = self.data.get(key, 0) + 1
        return self.data[key]

    async def expire(self, key: str, seconds: int, *, nx: bool = False) -> bool:
        if nx and key in self.ttls:
            return False
        self.ttls[key] = seconds
        return True

    async def ttl(self, key: str) -> int:
        if key not in self.data:
            return -2
        return self.ttls.get(key, -1)

    async def delete(self, *keys: str) -> int:
        removed = 0
        for key in keys:
            if key in self.data:
                del self.data[key]
                removed += 1
            self.ttls.pop(key, None)
        return removed


def make_guard() -> tuple[RedisLoginGuard, FakeRedis]:
    redis = FakeRedis()
    return RedisLoginGuard(redis), redis  # type: ignore[arg-type]


def test_clean_attempt_is_allowed() -> None:
    guard, _ = make_guard()
    asyncio.run(guard.check("acme", "owner@example.org", "203.0.113.7"))


def test_lockout_after_max_failures_and_retry_after() -> None:
    guard, _ = make_guard()

    async def scenario() -> None:
        for _ in range(5):
            await guard.record_failure("acme", "owner@example.org", "203.0.113.7")
        with pytest.raises(LoginThrottledError) as excinfo:
            await guard.check("acme", "owner@example.org", "203.0.113.7")
        assert excinfo.value.retry_after > 0

    asyncio.run(scenario())


def test_lockout_is_scoped_to_one_account() -> None:
    guard, _ = make_guard()

    async def scenario() -> None:
        for _ in range(5):
            await guard.record_failure("acme", "owner@example.org", "203.0.113.7")
        # Different account, different tenant, and a fresh IP stay usable.
        await guard.check("acme", "other@example.org", "198.51.100.9")
        await guard.check("globex", "owner@example.org", "198.51.100.9")

    asyncio.run(scenario())


def test_verified_login_resets_the_account_counter() -> None:
    guard, _ = make_guard()

    async def scenario() -> None:
        for _ in range(4):
            await guard.record_failure("acme", "owner@example.org", "203.0.113.7")
        await guard.record_success("acme", "owner@example.org", "203.0.113.7")
        for _ in range(4):
            await guard.record_failure("acme", "owner@example.org", "203.0.113.7")
        # Counter restarted at 4, so the fifth failure has not locked yet.
        await guard.check("acme", "owner@example.org", "203.0.113.7")

    asyncio.run(scenario())


def test_ip_window_throttles_after_its_own_threshold() -> None:
    guard, _ = make_guard()

    async def scenario() -> None:
        for index in range(20):
            await guard.record_failure("acme", f"user{index}@example.org", "203.0.113.7")
        # Each account saw only one failure, but the shared IP is throttled.
        with pytest.raises(LoginThrottledError):
            await guard.check("acme", "fresh@example.org", "203.0.113.7")
        await guard.check("acme", "fresh@example.org", "198.51.100.9")

    asyncio.run(scenario())


def test_counters_expire_windows_are_set_once() -> None:
    guard, redis = make_guard()

    async def scenario() -> None:
        await guard.record_failure("acme", "owner@example.org", "203.0.113.7")
        first = dict(redis.ttls)
        await guard.record_failure("acme", "owner@example.org", "203.0.113.7")
        assert redis.ttls == first  # EXPIRE NX keeps the original window
        assert all(value > 0 for value in first.values())

    asyncio.run(scenario())


def test_thresholds_must_be_positive() -> None:
    with pytest.raises(ValueError):
        RedisLoginGuard(FakeRedis(), max_failures=0)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        RedisLoginGuard(FakeRedis(), lockout_seconds=0)  # type: ignore[arg-type]
