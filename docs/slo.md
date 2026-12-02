# Service objectives (draft)

The owner has not provided a production availability objective, expected concurrency, run completion target, or recovery objective. No production SLO is approved. This file defines the measurement boundaries so a later target can be reviewed without confusing local benchmarks with live service quality.

| User journey | Proposed indicator | Current source | Target status |
|---|---|---|---|
| Submit a supervised run | Successful authenticated `POST /v1/runs` admissions divided by all valid attempts; p95 admission latency | Synthetic Locust fixture only | No production target. CI fixture gate: zero errors and p95 ≤ 5,000 ms at 4 users for 15 seconds. |
| Finish an agent run | Completed runs divided by terminal runs; latency from admission to terminal state | `agent_run_success_total`, `agent_run_duration_seconds` | Not set. Approval wait time must be reported separately before choosing a target. |
| Retrieve customer memory | Tenant-filtered search recall and p95 latency; errors while the index is unavailable | Synthetic Qdrant benchmark and `retrieval_latency_seconds` | No production target. CI fixture gate: recall@5 ≥ 0.95 and hybrid p95 ≤ 500 ms for 128 points and 32 serial queries. |
| Recover a failed worker | Time from process loss to successful replay from the last checkpoint | Checkpoint recovery test and local idle worker kill drill | In-flight recovery time not measured yet. |
| Restore merchant data | Last recoverable PostgreSQL commit and time until API, outbox and Qdrant are consistent | Local logical restore drill only | RPO and RTO not set; requires a WAL/PITR and failover drill in Phase 11. |

The synthetic gates are engineering regression limits, not customer commitments. Measure real traffic and dependency failures over a defined window before setting an error budget, alert thresholds or a public SLA. Keep tenant identifiers out of external traces and public dashboards.
