"""Aggregate durable run, approval and usage records in each tenant's RLS transaction."""

from uuid import UUID

from prometheus_client.core import CounterMetricFamily, GaugeMetricFamily, HistogramMetricFamily
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

BUCKETS = (0.1, 0.5, 1, 5, 15, 60, 300, 1800, 86400)

RUN_DURATION_QUERY = text("""
    SELECT agent_name, status, count(*), sum(seconds),
           count(*) FILTER (WHERE seconds <= :bucket_0),
           count(*) FILTER (WHERE seconds <= :bucket_1),
           count(*) FILTER (WHERE seconds <= :bucket_2),
           count(*) FILTER (WHERE seconds <= :bucket_3),
           count(*) FILTER (WHERE seconds <= :bucket_4),
           count(*) FILTER (WHERE seconds <= :bucket_5),
           count(*) FILTER (WHERE seconds <= :bucket_6),
           count(*) FILTER (WHERE seconds <= :bucket_7),
           count(*) FILTER (WHERE seconds <= :bucket_8)
    FROM (
        SELECT agent_name, status, extract(epoch FROM updated_at-created_at) AS seconds
        FROM agent_runs WHERE tenant_id=:tenant AND status IN
        ('completed','failed','cancelled','budget_exceeded')
    ) s GROUP BY 1,2
""")

APPROVAL_LATENCY_QUERY = text("""
    SELECT agent_name, status, count(*), sum(seconds),
           count(*) FILTER (WHERE seconds <= :bucket_0),
           count(*) FILTER (WHERE seconds <= :bucket_1),
           count(*) FILTER (WHERE seconds <= :bucket_2),
           count(*) FILTER (WHERE seconds <= :bucket_3),
           count(*) FILTER (WHERE seconds <= :bucket_4),
           count(*) FILTER (WHERE seconds <= :bucket_5),
           count(*) FILTER (WHERE seconds <= :bucket_6),
           count(*) FILTER (WHERE seconds <= :bucket_7),
           count(*) FILTER (WHERE seconds <= :bucket_8)
    FROM (
        SELECT r.agent_name, a.status,
               extract(epoch FROM a.decided_at-a.created_at) AS seconds
        FROM approval_requests a JOIN agent_runs r
        ON r.id=a.agent_run_id AND r.tenant_id=a.tenant_id
        WHERE a.tenant_id=:tenant AND a.decided_at IS NOT NULL
    ) s GROUP BY 1,2
""")


class OperationalMetrics:
    def __init__(self) -> None:
        run_labels = ["tenant", "agent", "outcome"]
        model_labels = ["tenant", "agent", "model"]
        self.runs = CounterMetricFamily(
            "agent_run_success", "Terminal runs by outcome", labels=run_labels
        )
        self.duration = HistogramMetricFamily(
            "agent_run_duration_seconds", "Run creation to terminal outcome", labels=run_labels
        )
        self.breaches = CounterMetricFamily(
            "budget_exceeded", "Terminal budget breaches", labels=["tenant", "budget"]
        )
        self.age = GaugeMetricFamily(
            "oldest_active_run_seconds", "Oldest queued or running run age", labels=["tenant"]
        )
        self.tokens = CounterMetricFamily(
            "llm_tokens", "Recorded LLM usage", labels=[*model_labels, "direction"]
        )
        self.cost = CounterMetricFamily(
            "llm_cost_usd", "Known LLM cost in USD", labels=model_labels
        )
        self.unpriced = CounterMetricFamily(
            "llm_unpriced_calls", "Usage rows without reported USD cost", labels=model_labels
        )
        self.pending = GaugeMetricFamily(
            "approvals_pending", "Pending decisions", labels=["tenant", "agent"]
        )
        self.latency = HistogramMetricFamily(
            "approval_latency_seconds", "Elapsed time until decision", labels=run_labels
        )
        self.decisions = CounterMetricFamily(
            "approval_outcome", "Decided requests", labels=run_labels
        )

    def collect(
        self,
    ) -> tuple[CounterMetricFamily | GaugeMetricFamily | HistogramMetricFamily, ...]:
        return (
            self.runs,
            self.duration,
            self.breaches,
            self.age,
            self.tokens,
            self.cost,
            self.unpriced,
            self.pending,
            self.latency,
            self.decisions,
        )

    async def load(self, db: AsyncSession, tenant: UUID) -> None:
        params = {"tenant": tenant}
        tid = str(tenant)
        age = await db.scalar(
            text("""
            SELECT extract(epoch FROM now() - min(updated_at)) FROM agent_runs
            WHERE tenant_id=:tenant AND status IN ('queued','running')
        """),
            params,
        )
        self.age.add_metric([tid], max(0, float(age or 0)))
        breaches = dict.fromkeys(("token", "step", "wall-clock"), 0)
        for reason, count in (
            await db.execute(
                text("""
            SELECT coalesce(explanation->'budget'->>'reason','unspecified'), count(*)
            FROM agent_runs WHERE tenant_id=:tenant AND status='budget_exceeded' GROUP BY 1
        """),
                params,
            )
        ).tuples():
            breaches[reason] = count
        for reason, count in breaches.items():
            self.breaches.add_metric([tid, reason], count)
        for agent, model, incoming, outgoing, cost, unknown in (
            await db.execute(
                text("""
            SELECT r.agent_name,u.model,sum(input_tokens),sum(output_tokens),sum(cost_usd),
                   count(*) FILTER (WHERE cost_usd IS NULL)
            FROM token_usage u JOIN agent_runs r ON r.id=u.agent_run_id AND r.tenant_id=u.tenant_id
            WHERE u.tenant_id=:tenant GROUP BY 1,2
        """),
                params,
            )
        ).tuples():
            labels = [tid, agent, model]
            self.tokens.add_metric([*labels, "input"], incoming)
            self.tokens.add_metric([*labels, "output"], outgoing)
            self.unpriced.add_metric(labels, unknown)
            if cost is not None:
                self.cost.add_metric(labels, float(cost))
        for agent, count in (
            await db.execute(
                text("""
            SELECT r.agent_name,count(*) FROM approval_requests a JOIN agent_runs r
            ON r.id=a.agent_run_id AND r.tenant_id=a.tenant_id
            WHERE a.tenant_id=:tenant AND a.status='pending' GROUP BY 1
        """),
                params,
            )
        ).tuples():
            self.pending.add_metric([tid, agent], count)
        # Each query returns one row per agent/outcome, independent of history length.
        histogram_params: dict[str, UUID | float | int] = {"tenant": tenant}
        histogram_params.update({f"bucket_{i}": bound for i, bound in enumerate(BUCKETS)})
        for query, histogram, counter in (
            (RUN_DURATION_QUERY, self.duration, self.runs),
            (APPROVAL_LATENCY_QUERY, self.latency, self.decisions),
        ):
            for agent, outcome, count, total, *counts in (
                await db.execute(query, histogram_params)
            ).tuples():
                labels = [tid, agent, outcome]
                buckets = [(str(b), n) for b, n in zip(BUCKETS, counts, strict=True)]
                histogram.add_metric(labels, [*buckets, ("+Inf", count)], float(total))
                counter.add_metric(labels, count)
