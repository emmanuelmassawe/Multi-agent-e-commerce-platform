# 0021. Memory index outage response

- Status: accepted
- Date: 2026-12-01

## Context

Customer memory search depends on the derived Qdrant index. The current request dependency translates repository validation and lookup errors, but an HTTP transport or Qdrant server failure propagates as an unclassified API error. PostgreSQL remains the source of truth for memory.

## Decision drivers

- A retrieval failure must never be presented as a successful answer without evidence.
- Clients need a stable, retryable error while operators restore Qdrant or rebuild the index.
- Other API resources should remain available during an index outage.

## Options considered

1. Return an empty evidence set and a generic referral. This conceals an operational failure and could mislead the merchant.
2. Let the exception become a generic HTTP 500. This gives no stable indication of an unavailable derived dependency.
3. Return HTTP 503 with the existing RFC 9457 problem response and stable `SERVICE_UNAVAILABLE` code. The client can retry, and no answer is fabricated.

## Evidence and review

Code inspection of `memory_runtime`, `QdrantVectorStore`, and the memory route shows Qdrant HTTP failures are not currently classified. The unit test added with this decision exercises the failure translation. A live Qdrant outage drill remains separate. No latency or outage-frequency number is inferred. Review selected option 3 because it preserves the no-evidence safety rule and gives a distinct recovery signal. Option 1 was rejected for concealing an outage; option 2 for unstable error semantics.

## Decision

Map Qdrant HTTP transport and non-success status errors raised while serving a memory request to HTTP 503 with `application/problem+json` and stable `SERVICE_UNAVAILABLE`. Do not fabricate a support answer. Keep PostgreSQL admission and unrelated dashboard routes available when Qdrant is down.

## Consequences

The caller must retry after Qdrant recovery. Workers retain their existing retry behavior for outbox delivery. Readiness remains tied to PostgreSQL, because the API can still serve non-memory routes during an index outage. Alerting must use Qdrant health and memory-delivery metrics separately.
