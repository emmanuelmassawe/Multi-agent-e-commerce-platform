# Benchmark results

## Phase 2 synthetic supervisor run

Measured on 2026-11-18 with `FakeLLM`; these figures measure local graph overhead only and do not
represent Gemini latency, quality, token billing, or production throughput.

| Run | Dataset | Success rate | p50 | p95 | p99 | Mean synthetic tokens | Tool calls |
|---|---:|---:|---:|---:|---:|---:|---:|
| Supervisor graph | 5 prompts, 500 runs | 100% | 4.43 ms | 11.66 ms | 21.10 ms | 198 | 0 |

Exact environment, source-tree SHA-256, route-level results, tool versions, and command are in
[the raw result](../benchmarks/results/2026-11-18-a563c1fe-phase2-fake.json). Reproduce with:

```powershell
.venv\Scripts\python.exe benchmarks/run_fake_supervisor.py
```

This benchmark used a dirty working tree; the result records the base git SHA and a source-tree
SHA-256 so the measured code snapshot remains identifiable. It is a serial, in-process run without
PostgreSQL checkpoint I/O or RabbitMQ delivery. Real Gemini latency and cost, concurrency, and
queue throughput are **not measured yet**.

## Phase 3 synthetic agent operations

This benchmark runs 100 serial iterations for each fake-backed agent operation on a one-item
synthetic dataset. It measures in-process logic and fake adapter overhead only; it excludes database,
queue, network integration, and LLM latency. Results are in
[the raw Phase 3 result](../benchmarks/results/2026-11-18-08fc6552-phase3-fake.json), including the
source-tree hash and environment. Reproduce with:

```powershell
uv run python benchmarks/run_fake_agents.py
```

These synthetic microsecond-scale timings are not production performance targets. Real integrations,
concurrency, and business outcome rates are **not measured yet**.

## Phase 4 approvals

Approval decision latency, dashboard event delivery latency, and interrupt-to-resume latency are
**not measured yet**. PostgreSQL integration tests validate correctness and checkpoint recovery but
do not report performance numbers.

## Phase 5 customer-scoped retrieval

One local Qdrant 1.12.4 instance ranked synthetic SKU policies from two tenants. Each mode ran 32 serial queries per size. Each query had one known relevant passage. Times include the HTTP request, local feature extraction and filtering, and exclude PostgreSQL hydration and answer generation.

| Points | Eligible | Dense p95 (ms) | Hybrid p95 (ms) | Dense / hybrid recall@5 |
| ---: | ---: | ---: | ---: | ---: |
| 128 | 64 | 99.68 | 91.79 | 1.00 / 1.00 |
| 1,024 | 512 | 139.16 | 79.23 | 1.00 / 1.00 |

[Raw results, exact command, code digests and environment](../benchmarks/results/2026-11-19-0927d4fc-retrieval.json). Merchant-language semantic relevance and concurrent production latency remain unmeasured.

CI reruns the 128-point fixture and fails if hybrid recall@5 drops below 0.95. This is a regression guard for seeded SKU lookups. A latency gate needs repeated measurements on a stable runner.

The [November 20 rerun](../benchmarks/results/2026-11-20-d6d95d82-retrieval.json) used a positive sparse score threshold and a stable ordering for equal scores. Hybrid recall@5 was 1.00 for both sizes. Hybrid p95 was 57.16 ms at 128 points and 73.14 ms at 1,024 points. Each mode ran 32 queries per size.

The [Phase 10 local retrieval run](../benchmarks/results/2026-12-01-226df0d0-retrieval.json) used 128 points across two tenants and 32 serial queries per mode. Tenant-filtered hybrid recall@5 was 1.00 and p95 was 66.88 ms; dense p95 was 66.75 ms. The provisional synthetic regression gate requires hybrid recall@5 of at least 0.95 and p95 at or below 500 ms on the 128-point fixture. This does not measure concurrent retrieval or merchant-language relevance.

The [Phase 10 Qdrant outage drill](../benchmarks/results/20261202T100336Z-226df0d0-qdrant-outage.json) stopped local Qdrant, confirmed the Qdrant endpoint was unavailable while API liveness and PostgreSQL readiness remained available, then restarted Qdrant. The measured local drill took 11.422 seconds. It did not submit customer-memory searches during the outage or measure a production recovery objective.

The [2026-12-02 synthetic snapshot drill](../benchmarks/results/20261202T093034Z-226df0d0-qdrant-snapshot.json) restored a disposable Qdrant collection containing two points from different tenants. The restored point count was two and a tenant-filtered query returned only the intended point. The local snapshot round-trip took 17.454 seconds; it does not represent full service recovery or RTO.

## Phase 6 run admission

Locust submitted unique synthetic inventory requests over HTTP to one local Uvicorn process, using one authenticated tenant and four concurrent virtual users. Redis enforced quotas and PostgreSQL committed each run and its outbox job before acknowledgement. The worker was excluded from this measurement.

| Requests | Errors | Requests/s | p50 | p95 | p99 |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 65 | 0 | 7.04 | 350 ms | 2,600 ms | 3,100 ms |

Reproduce with a migrated `TEST_DATABASE_URL`, a local Redis instance and `uv run --locked python benchmarks/run_api_load.py --users 4 --seconds 15`. Run this against a dedicated database with other workers stopped. CI fails if any measured admission fails or no requests complete. Latency and throughput targets require a stated workload and repeated measurements on the deployment hardware. The local sample records acceptance latency only. [Raw Locust statistics, environment and source revision](../benchmarks/results/2026-11-21T103822Z-80869dde-api.json).

## Phase 7 synthetic security evaluation

All 13 scripted security cases passed on the recorded run. The cases cover blocked input, identifier minimization, malformed model output, restricted claims, untrusted tool and retrieval content, and isolation between synthetic customers and tenants. The evaluator writes the individual outcome of every case and exits unsuccessfully on a failure, error, skip or empty suite. No live Gemini calls were made. Accuracy on merchant traffic and the false-positive rate remain unmeasured. [Raw results, exact command and environment](../benchmarks/results/2026-11-22T084206Z-d5da7078-security.json).

The [Phase 7 HTTP rerun](../benchmarks/results/2026-11-22T084710Z-d5da7078-api.json) recorded 142 run submissions, zero failures and p95 admission latency of 930 ms. Both the saved statistics and the Locust terminal summary counted all 142 submissions. The [earlier periodic CSV snapshot](../benchmarks/results/2026-11-22T084258Z-d5da7078-api.json) captured 219 requests before the terminal count reached 224. The benchmark now writes its statistics after the virtual users stop.

## Phase 10 local admission gate

The [2026-12-01 local run](../benchmarks/results/2026-12-01T161618Z-226df0d0-api.json) submitted 28 synthetic requests with four Locust users, zero failures and p95 of 520 ms. The worker and Beat were stopped during the run. The provisional CI regression threshold is p95 at or below 5,000 ms with zero failures for the 15-second fixture. This is a local admission sample; it excludes run completion, Gemini and queue processing. The owner has not supplied a production response-time SLO.

## Phase 10 online migration rehearsal

[The 2026-12-02 local result](../benchmarks/results/20261202T094454Z-226df0d0-online-migration.json) applied the additive concurrent `agent_runs(tenant_id, status)` index from revision 0005 to 0006 on PostgreSQL 16.16 while one synthetic tenant made authenticated dashboard requests to the running API. All 28 reads succeeded, including 26 during the 11.498-second migration; PostgreSQL reported the final index valid. The fixture was removed afterward. The saved result includes the exact command, source digests and host metadata. This is one local rehearsal, not a measured production deployment or a general zero-downtime guarantee.

## Phase 10 worker kill drill

[The 2026-12-02 local drill](../benchmarks/results/20261202T100254Z-226df0d0-worker-kill.json) sent SIGKILL to an idle Compose worker. The worker stopped, API liveness and PostgreSQL readiness remained available, and the worker process restarted. The drill took 5.156 seconds. It did not run an in-flight task, verify broker redelivery or measure checkpoint-to-completion time. The separate checkpoint-resume integration test verifies graph continuation after a worker process ends at a persisted pause point.

## Phase 8 golden decisions

All eight synthetic cases matched their reference decisions in the recorded deterministic run.
The report includes the dataset and prompt fingerprints, source revision and command.
Live Gemini judge quality on merchant traffic is not measured yet.
[Per-case results](../benchmarks/results/20261127T165025Z-2b998a3b-agent-evals.json)

## AWS dashboard capacity probe

`benchmarks/aws_locustfile.py` and `benchmarks/run_aws_load.py` provide a bounded,
authenticated dashboard ramp through the demo's Next.js proxy. The default is
read-only; run admission is explicitly opt-in. HTTP 429 is reported separately
as quota/backpressure rather than treated as proof of infrastructure capacity.
No AWS dashboard capacity result has been recorded yet. Follow the
[AWS load-test runbook](runbooks/aws-load-test.md), then save the generated JSON
with its date, source revision, environment and exact command.
