"""Atomic, bounded Redis counters for authenticated tenant and actor quotas."""

from collections.abc import Awaitable
from dataclasses import dataclass
from hashlib import sha256
from typing import Protocol, cast
from uuid import UUID

from redis.asyncio import Redis

_SCRIPT = """
local ttl = 60
local remaining = {}
local reset = {}
for i = 1, 2 do
  remaining[i] = tonumber(ARGV[i]) - tonumber(redis.call('GET', KEYS[i]) or '0')
  reset[i] = redis.call('TTL', KEYS[i])
  if reset[i] < 1 then reset[i] = ttl end
end
for i = 1, 2 do
  if remaining[i] <= 0 then return {0, tonumber(ARGV[i]), 0, reset[i]} end
end
for i = 1, 2 do
  if redis.call('INCR', KEYS[i]) == 1 then redis.call('EXPIRE', KEYS[i], ttl) end
end
local i = remaining[1] <= remaining[2] and 1 or 2
return {1, tonumber(ARGV[i]), remaining[i]-1, reset[i]}
"""


@dataclass(frozen=True)
class Quota:
    allowed: bool
    limit: int
    remaining: int
    reset: int

    def headers(self) -> dict[str, str]:
        return {
            "RateLimit-Limit": str(self.limit),
            "RateLimit-Remaining": str(self.remaining),
            "RateLimit-Reset": str(self.reset),
        }


class RateLimitPort(Protocol):
    async def take(self, tenant: UUID, actor: str) -> Quota: ...


class RedisRateLimit:
    def __init__(self, redis: Redis, tenant_limit: int, user_limit: int) -> None:
        self.redis = redis
        self.tenant_limit = tenant_limit
        self.user_limit = user_limit

    async def take(self, tenant: UUID, actor: str) -> Quota:
        prefix = f"clos:quota:{{{tenant}}}"
        raw = await cast(
            Awaitable[object],
            self.redis.eval(
                _SCRIPT,
                2,
                prefix,
                prefix + ":" + actor,
                str(self.tenant_limit),
                str(self.user_limit),
            ),
        )
        allowed, limit, remaining, reset = cast(list[int], raw)
        return Quota(bool(allowed), limit, remaining, reset)


class LoginThrottledError(Exception):
    """Raised when a login attempt is blocked by lockout or IP throttle."""

    def __init__(self, retry_after: int) -> None:
        super().__init__("Too many failed login attempts")
        self.retry_after = max(1, retry_after)


class LoginGuardPort(Protocol):
    async def check(self, tenant_slug: str, email: str, ip: str) -> None: ...

    async def record_failure(self, tenant_slug: str, email: str, ip: str) -> None: ...

    async def record_success(self, tenant_slug: str, email: str, ip: str) -> None: ...


def _attempt_digest(value: str) -> str:
    # Hash so raw emails and client addresses never appear as Redis keys.
    return sha256(value.strip().lower().encode()).hexdigest()


class RedisLoginGuard:
    """Failure-based login throttling: account lockout plus per-IP spray limit.

    Only failed attempts count, so legitimate logins never contribute to a
    lockout. Keys carry ``EXPIRE NX`` so a crash between INCR and EXPIRE can
    never leave an unbounded counter behind, and both windows roll forward
    automatically without any cleanup job.
    """

    def __init__(
        self,
        redis: Redis,
        *,
        max_failures: int = 5,
        lockout_seconds: int = 900,
        ip_max_failures: int = 20,
        ip_window_seconds: int = 300,
    ) -> None:
        if min(max_failures, ip_max_failures) < 1:
            raise ValueError("Failure thresholds must be positive")
        if min(lockout_seconds, ip_window_seconds) < 1:
            raise ValueError("Throttle windows must be positive")
        self.redis = redis
        self.max_failures = max_failures
        self.lockout_seconds = lockout_seconds
        self.ip_max_failures = ip_max_failures
        self.ip_window_seconds = ip_window_seconds

    def _account_key(self, tenant_slug: str, email: str) -> str:
        return "clos:login-lock:" + _attempt_digest(f"{tenant_slug}|{email}")

    def _ip_key(self, ip: str) -> str:
        return "clos:login-ip:" + _attempt_digest(ip)

    async def check(self, tenant_slug: str, email: str, ip: str) -> None:
        probes = (
            (self._account_key(tenant_slug, email), self.max_failures, self.lockout_seconds),
            (self._ip_key(ip), self.ip_max_failures, self.ip_window_seconds),
        )
        for key, limit, window in probes:
            raw = await self.redis.get(key)
            if raw is None or int(raw) < limit:
                continue
            remaining = await self.redis.ttl(key)
            raise LoginThrottledError(remaining if remaining > 0 else window)

    async def record_failure(self, tenant_slug: str, email: str, ip: str) -> None:
        for key, window in (
            (self._account_key(tenant_slug, email), self.lockout_seconds),
            (self._ip_key(ip), self.ip_window_seconds),
        ):
            await self.redis.incr(key)
            await self.redis.expire(key, window, nx=True)

    async def record_success(self, tenant_slug: str, email: str, ip: str) -> None:
        # A verified login clears the account counter; the IP counter only
        # counts failures, so there is nothing to reset on that side.
        await self.redis.delete(self._account_key(tenant_slug, email))
