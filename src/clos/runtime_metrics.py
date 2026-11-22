"""Process-local observations merged at scrape time when workers use shared mmap storage."""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from time import perf_counter
from uuid import UUID

from prometheus_client import CollectorRegistry, Counter, Histogram, generate_latest, multiprocess
from prometheus_client.core import Metric

from clos.telemetry import observation

registry = CollectorRegistry()
tool_duration = Histogram(
    "tool_call_duration_seconds",
    "Elapsed time per actual tool handler attempt",
    ["tenant", "tool", "outcome"],
    registry=registry,
)
tool_errors = Counter(
    "tool_call_errors_total",
    "Failed tool attempts",
    ["tenant", "tool", "risk_level"],
    registry=registry,
)
forecasts = Counter(
    "inventory_stockout_forecast_total",
    "Inventory position forecasts",
    ["tenant", "outcome"],
    registry=registry,
)
reorders = Counter(
    "inventory_reorder_proposal_total",
    "Reorder proposals",
    ["tenant", "approval_required"],
    registry=registry,
)
prices = Counter(
    "pricing_recommendation_total",
    "Pricing decisions",
    ["tenant", "approval_required"],
    registry=registry,
)
delays = Counter(
    "logistics_delay_assessment_total",
    "Delay assessments",
    ["tenant", "outcome"],
    registry=registry,
)
answers = Counter(
    "support_answer_draft_total", "Support drafts", ["tenant", "evidence_found"], registry=registry
)
escalations = Counter(
    "support_escalation_draft_total", "Support escalation drafts", ["tenant"], registry=registry
)


@contextmanager
def tool_attempt(tenant: UUID, name: str, risk: str) -> Iterator[None]:
    started = perf_counter()
    outcome = "error"
    try:
        with observation("tool." + name, "tool") as span:
            span.set_attribute("clos.tool.risk", risk)
            yield
        outcome = "success"
    finally:
        tool_duration.labels(str(tenant), name, outcome).observe(perf_counter() - started)
        if outcome == "error":
            tool_errors.labels(str(tenant), name, risk).inc()


def process_metrics() -> bytes:
    directory = os.getenv("PROMETHEUS_MULTIPROC_DIR")
    if directory is None:
        return generate_latest(registry)
    # API and worker containers can have the same PID; each owns a distinct subdirectory.
    shared = Path(os.getenv("CLOS_METRICS_ROOT", directory))
    files = [str(path) for path in shared.rglob("*.db")]
    merged = CollectorRegistry()
    names = {metric.name for metric in registry.collect()}

    class RuntimeCollector:
        def collect(self) -> Iterator[Metric]:
            for metric in multiprocess.MultiProcessCollector.merge(files):  # type: ignore[no-untyped-call]
                if metric.name in names:
                    yield metric

    merged.register(RuntimeCollector())
    return generate_latest(merged)
