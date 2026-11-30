# 0020. Audited tenant dashboard controls

- Status: proposed
- Date: 2026-11-30

## Context

Phase 9 needs merchant-facing autonomy and emergency stop controls. Autonomy rows already live in PostgreSQL, while admission and delivery use Redis pause keys.

## Decision drivers

Owner-only promotion, an explicit human action, immediate admission stop, audit history, idempotent retries, and tenant isolation.

## Options considered

- Expose tenant-scoped API commands that update the existing autonomy table and Redis pause key with audit records.
- Let the dashboard write Redis directly.
- Add a separate policy service and event bus.

## Evidence and review

The existing worker and API already check the Redis pause keys; the existing autonomy table has tenant RLS. Comparative performance and failure rates are not measured yet. Browser access to Redis is not acceptable. A separate service is not justified by current evidence. No dissent was recorded in implementation review.

## Decision

Use authenticated API commands. Only an owner may change autonomy or the tenant kill switch. Require an idempotency key, serialize changes per tenant, and write an audit record. The dashboard reads current modes and stop state from the API. The global operator stop remains a separate operational control.

## Consequences

Redis availability is required for an emergency stop command. A later production-hardening slice should reconcile a durable stop record with Redis after restarts. Global control requires a separate operator identity and must never be granted to a tenant owner.
