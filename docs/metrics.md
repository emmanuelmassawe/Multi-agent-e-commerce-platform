# Metrics and measurement status

All benchmark figures remain **not measured yet** unless produced by a script in `benchmarks/` or
observed from live metrics. Phase 2 uses the deterministic fake LLM in tests; its token and cost
values are synthetic and are not production measurements.

## Run and agent metrics

Prometheus authenticates to `/metrics` for the following tenant-labelled series. A merchant JWT
or anonymous request receives only the aggregate memory, delivery and admission metrics below.
The provisioned Grafana dashboard **Agent runs and approvals** uses the private scrape.

| Metric | Labels | Observation |
|---|---|---|
| `agent_run_duration_seconds` | tenant, agent, outcome | Histogram from admission to terminal state, including approval waits |
| `agent_run_success_total` | tenant, agent, outcome | Terminal runs grouped by outcome. The success numerator selects completed runs |
| `llm_tokens_total` | tenant, agent, model, direction | Persisted input and output token counts |
| `llm_cost_usd_total` | tenant, agent, model | Sum of reported USD charges |
| `llm_unpriced_calls_total` | tenant, agent, model | Usage records with unknown cost |
| `budget_exceeded_total` | tenant, budget | Terminal budget stops, including unspecified reasons from older records |
| `oldest_active_run_seconds` | tenant | Age since the oldest queued or running run last changed state |
| `tool_call_duration_seconds` | tenant, tool, outcome | Handler attempt latency. Each retry is observed separately |
| `tool_call_errors_total` | tenant, tool, risk_level | Failed handler attempts |
| `inventory_stockout_forecast_total` | tenant, outcome | Inventory positions with an estimated or unknown forecast |
| `inventory_reorder_proposal_total` | tenant, approval_required | Reorder drafts |
| `pricing_recommendation_total` | tenant, approval_required | Recommendations with an attributable tenant context |
| `logistics_delay_assessment_total` | tenant, outcome | Delayed, on-time and unknown assessments with tenant context |
| `support_answer_draft_total` | tenant, evidence_found | Drafts with or without safe retrieved evidence |
| `support_escalation_draft_total` | tenant | Escalation drafts |
| `approvals_pending` | tenant, agent | Pending approval rows |
| `approval_latency_seconds` | tenant, agent, outcome | Time from request creation to recorded decision |
| `approval_outcome_total` | tenant, agent, outcome | Decisions with a decision timestamp |

Run, approval and usage series reflect retained PostgreSQL records under tenant RLS. A replay
of a completed run contributes one row. Deleting source history can reset the corresponding
series. Tool and business counters reflect calls in instrumented processes and reset when
the Compose metric volume is unmounted. Snapshot reads do not increment business proposal counters.
Fake model usage is identified by its model label. Gemini usage with unknown cost increments
the unpriced counter. See the [operations runbook](runbooks/observability.md).

## Benchmark status

The synthetic supervisor graph benchmark has been run: 500 serial runs across five route cases,
100% completion, p50 4.43 ms, p95 11.66 ms, p99 21.10 ms, 198 mean synthetic tokens, and zero tool
calls. These figures exclude database checkpoints and queue delivery. Real Gemini latency/tokens/cost,
production agent actions, concurrency, queue throughput, and recovery time are **not measured yet**.
The local PostgreSQL checkpoint integration test verifies process termination and resume behavior,
but it does not report recovery performance.

## Phase 5 memory

The API exposes `retrieval_latency_seconds` (support retrieval and hydration), `retrieval_empty_total`, `outbox_lag_seconds` (age of the oldest pending memory job), and `qdrant_drift_total` (audited checks finding a mismatch) at `/metrics`. Scrapes aggregate across tenants and never include customer IDs or content. The two database metrics require a configured database and read each tenant under RLS. The Compose Grafana **Customer memory** dashboard uses the provisioned Prometheus data source.

## Async delivery

The API exports `delivery_jobs{status="pending"}` and `delivery_jobs{status="dead"}` from PostgreSQL under tenant RLS, aggregated without tenant or customer identifiers. The provisioned **Async delivery** dashboard displays both counts.

## Phase 7 run admission

The API increments `guardrail_admissions_rejected_total{reason}` when an authenticated run submission fails the content policy. The label is the fixed policy reason. The **Guardrails** dashboard displays the rejection rate per reason. A worker-side response referral is recorded separately in the tenant-scoped run explanation.
