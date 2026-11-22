"""Aggregate operational metrics. Source text and tenant identifiers stay out of labels."""

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from secrets import compare_digest

from fastapi import APIRouter, Request, Response
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Histogram,
    generate_latest,
)
from prometheus_client.core import CounterMetricFamily, GaugeMetricFamily, Metric
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from clos.adapters.db.models import AsyncJob, AuditLog, MemoryJob, Tenant
from clos.adapters.db.operational_metrics import OperationalMetrics
from clos.adapters.db.session import tenant_session
from clos.config import settings
from clos.runtime_metrics import process_metrics


def can_scrape_tenants(request: Request) -> bool:
    expected = (
        settings.metrics_scrape_token.get_secret_value() if settings.metrics_scrape_token else ""
    )
    if settings.metrics_token_file:
        expected = Path(settings.metrics_token_file).read_text(encoding="ascii").strip()
    supplied = request.headers.get("authorization", "")
    return bool(expected) and compare_digest(supplied.encode(), f"Bearer {expected}".encode())


router = APIRouter()
registry = CollectorRegistry()
rejected_runs = Counter(
    "guardrail_admissions_rejected_total",
    "Run submissions rejected by content policy",
    ["reason"],
    registry=registry,
)

retrieval_seconds = Histogram(
    "retrieval_latency_seconds", "Support retrieval and SQL hydration time", registry=registry
)
empty_results = Counter(
    "retrieval_empty_total", "Completed searches without evidence", registry=registry
)


@router.get("/metrics", include_in_schema=False)
async def metrics(request: Request) -> Response:
    data = generate_latest(registry)
    operational = OperationalMetrics() if can_scrape_tenants(request) else None
    if operational:
        data += process_metrics()
    sessions: async_sessionmaker[AsyncSession] | None = getattr(
        request.app.state, "session_factory", None
    )
    if sessions is not None:
        snapshot = CollectorRegistry()
        delivery = GaugeMetricFamily(
            "delivery_jobs", "Durable jobs awaiting work or replay", labels=["status"]
        )

        if operational:
            snapshot.register(operational)
        totals = {"pending": 0, "dead": 0}
        oldest = 0.0
        drift = 0
        async with sessions() as db:
            tenants = list(await db.scalars(select(Tenant.id)))
        for tenant in tenants:
            async with tenant_session(sessions, tenant) as db:
                if operational:
                    await operational.load(db, tenant)
                counts = await db.execute(
                    select(AsyncJob.status, func.count())
                    .where(AsyncJob.tenant_id == tenant, AsyncJob.status.in_(tuple(totals)))
                    .group_by(AsyncJob.status)
                )
                for status, count in counts:
                    totals[status] += count
                pending = await db.scalar(
                    select(func.min(MemoryJob.created_at)).where(
                        MemoryJob.tenant_id == tenant, MemoryJob.status == "pending"
                    )
                )
                if pending:
                    oldest = max(oldest, (datetime.now(UTC) - pending).total_seconds())
                drift += (
                    await db.scalar(
                        select(func.count())
                        .select_from(AuditLog)
                        .where(AuditLog.tenant_id == tenant, AuditLog.action == "memory.drift")
                    )
                    or 0
                )
        for status, count in totals.items():
            delivery.add_metric([status], count)

        class QueueMetrics:
            def collect(self) -> Iterator[Metric]:
                yield delivery
                yield GaugeMetricFamily(
                    "outbox_lag_seconds", "Age of oldest pending memory job", value=oldest
                )
                yield CounterMetricFamily(
                    "qdrant_drift_total", "Recorded checks that found index drift", value=drift
                )

        snapshot.register(QueueMetrics())
        data += generate_latest(snapshot)
    return Response(data, headers={"Content-Type": CONTENT_TYPE_LATEST})
