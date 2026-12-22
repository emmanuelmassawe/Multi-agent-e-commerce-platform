# 0035. Login brute-force lockout and per-IP throttle

- Status: accepted
- Date: 2026-12-09

## Context

Authenticated traffic is already rate limited (per-tenant and per-actor Redis
quota with `RateLimit-*` headers and a fail-closed 503), but that control runs
*after* authentication. `POST /v1/auth/token` had no pre-authentication
throttling: Argon2 slows each individual guess, yet nothing stopped a patient
spray from continuing indefinitely, and no account lockout existed at all.

## Decision drivers

- Close the brute-force and credential-stuffing gap at the login endpoint.
- Never lock out legitimate users behind shared NAT (offices, CGNAT).
- No user enumeration: responses must not reveal whether a tenant or account
  exists.
- Reuse the existing Redis; no new infrastructure, no migrations, no extra
  dependency on the database for the hot auth path.
- Fail closed when protection storage is unavailable, consistent with the
  request quota's 503 posture — but never let a guard-storage error mask a
  credential 401.

## Options considered

1. Failed-attempt table in PostgreSQL — rejected: write amplification on every
   failed login, adds a database dependency to the authentication path, and
   needs a migration for what should be a short-lived counter.
2. Reverse-proxy or WAF layer (nginx `limit_req`, AWS WAF) — rejected for now:
   neither the local topology nor the seven-day demo runs such a layer, so the
   protection would silently not exist where the app is actually exercised.
   Can still be layered on later; this does not prevent it.
3. Redis failure counters (chosen): TTL-bounded counters per account and per
   IP, mirroring the existing `RedisRateLimit` pattern.

## Decision

Add `RedisLoginGuard` (implementing `LoginGuardPort`) in `adapters/quota.py`,
wired into the login route:

- **Account lockout**: `5` failed logins per `(tenant_slug, email)` block that
  pair for `900s` (15 minutes) with `429` and a `Retry-After` header. A
  verified login deletes the counter, so a correct password always clears an
  earlier typo streak.
- **IP throttle**: `20` failures per client IP per `300s` (5 minutes) → `429`.
  Only failures increment, so shared offices with many successful logins never
  contribute to each other's throttling.
- **Keys are SHA-256 digests** of `tenant|email` and of the IP — raw emails and
  addresses never appear as Redis keys. Counters use `EXPIRE NX`, so a crash
  between `INCR` and `EXPIRE` can never leave an unbounded key, and no cleanup
  job is needed.
- **Failure recording never masks credentials**: if Redis dies between the
  pre-check and the password result, the original `401` is still returned and
  the miss is logged. If Redis is down before the attempt, the endpoint fails
  closed with `503` (same as the request quota).
- **Refresh tokens are not throttled**: they are high-entropy random strings,
  stored only as SHA-256 hashes and consumed on use, so guessing is infeasible
  without a volume control.
- Thresholds are settings (`login_max_failures`, `login_lockout_seconds`,
  `login_ip_max_failures`, `login_ip_window_seconds`) with the defaults above.

## Consequences

- Per-account brute force hits the lockout after five failures; single-IP
  spraying across many accounts hits the IP window. Both surface as `429` +
  `Retry-After` instead of an endless stream of `401`s.
- Enumeration is not aided: an unknown tenant or email participates in the
  same counters as a real one (keys are digest of slug|email regardless of
  user existence), and the lockout response does not depend on whether the
  account exists.
- Behind a future reverse proxy the observed client IP is the proxy address
  unless trusted forwarding is configured — a deployment note for when a proxy
  is introduced (current topologies connect directly to uvicorn).
- Redis keys expire with their windows; nothing to roll back beyond removing
  the guard wiring. Lockout state is shared across instances through the
  single Redis, matching the quota behaviour.
