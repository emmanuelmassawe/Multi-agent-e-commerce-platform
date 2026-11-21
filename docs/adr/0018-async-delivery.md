# 0018. Asynchronous runs and integration delivery

## Status
Accepted for Phase 6 after technical review of the options and the delivery tests.

## Context and decision drivers
A broker outage between a database commit and publish must not lose an accepted request. Clients reconnect to streams and providers redeliver notifications. Only credentials or per-tenant integration secrets establish scope.

## Options considered
Publishing directly after commit leaves a loss window. Broker-only retry queues do not provide a tenant-scoped replay receipt. A PostgreSQL outbox with Celery consumers fits the existing stack and RLS policies.

## Decision
Persist each command with an idempotency fingerprint in the same transaction as its run or inbound receipt. Beat dispatches due work through RabbitMQ. Consumers acquire a row lock with SKIP LOCKED, bound retries and park exhausted work in a PostgreSQL dead-letter queue. Owner replay reuses the same identity and is audited. External delivery is at least once. Subscribers deduplicate the signed event ID. Keep a sequenced run journal and use Last-Event-ID for SSE. Authenticate live approval sockets using bearer credentials. Polling, limits and integration enablement are configurable.

## Consequences
A worker uses one transaction while processing a job. Bound the operation time and cap delivery batches. Recovery resumes from LangGraph checkpoints. No arbitrary destination URL is accepted from API callers.

## Review
The HTTP admission test exercises concurrent retries through the unique database constraint. The failure-and-replay test recovers a missing shipment using the original job identity. These checks favor the transactional outbox over direct publication after commit. Holding a row lock while the consumer works occupies a database connection. The batch limit and processing timeout bound this cost. Subscriber deduplication remains required when an acknowledgement is lost.

## Verification
Concurrent submissions sharing a key returned one run and generated one tool call through a RabbitMQ-backed worker. Integration tests also cover bad signatures, idempotent owner replay, signed outbound receipts and duplicate schedule ticks. See the [delivery tests](../../tests/integration/test_async_delivery.py) and the [local HTTP load measurement](../benchmarks.md#phase-6-run-admission).
