"""Exercise actual graph fan-out, tool instrumentation and trace privacy."""

import asyncio
import json
from uuid import uuid4

import pytest
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from clos import telemetry
from clos.adapters.llm.providers import FakeLLM
from clos.agents.common import AgentContext
from clos.agents.supervisor.graph import build_supervisor_graph
from clos.runtime_metrics import tool_attempt


def test_run_hierarchy_resume_and_safe_error_attributes(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = TracerProvider(id_generator=telemetry.RunIdGenerator())
    exporter = InMemorySpanExporter()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    monkeypatch.setattr(telemetry, "_provider", lambda pid: provider)
    tenant, run = uuid4(), uuid4()
    secret = "private-fixture-marker"

    class Inventory:
        async def run(self, message: str, context: AgentContext) -> str:
            with tool_attempt(context.tenant_id, "read_stock", "read"):
                return "Snapshot complete"

    async def execute() -> None:
        graph = build_supervisor_graph(FakeLLM(), agent_runners={"inventory": Inventory()})
        with telemetry.run_observation(tenant, run, "supervisor.execute"):
            result = await graph.ainvoke(
                {
                    "tenant_id": str(tenant),
                    "run_id": str(run),
                    "message": f"check stock {secret}",
                    "agent_results": [],
                    "steps": 0,
                    "tokens": 0,
                    "usage_records": [],
                }
            )
            assert result["status"] == "completed"
        with pytest.raises(ValueError), telemetry.run_observation(tenant, run, "supervisor.resume"):
            raise ValueError(secret)

    asyncio.run(execute())
    spans = {s.name: s for s in exporter.get_finished_spans()}
    assert set(spans) == {
        "supervisor.execute",
        "supervisor.resume",
        "agent.inventory",
        "tool.read_stock",
        "llm.classify",
        "llm.respond",
    }
    for s in spans.values():
        assert s.context and s.context.trace_id == run.int
        assert secret not in s.to_json()
        assert s.start_time is not None and s.end_time is not None and s.end_time >= s.start_time
    for child, parent in [
        ("llm.classify", "supervisor.execute"),
        ("llm.respond", "supervisor.execute"),
        ("agent.inventory", "supervisor.execute"),
        ("tool.read_stock", "agent.inventory"),
    ]:
        assert spans[child].parent == spans[parent].context
    attrs = spans["llm.respond"].attributes or {}
    assert json.loads(str(attrs["langfuse.observation.usage_details"]))["total"] > 0
    assert json.loads(str(attrs["langfuse.observation.cost_details"])) == {"total": 0}
    assert spans["supervisor.resume"].status.status_code.name == "ERROR"
    provider.shutdown()
