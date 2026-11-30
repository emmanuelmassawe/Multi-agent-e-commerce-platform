"""The emergency stop cancels a graph at its next node checkpoint."""

import asyncio
from uuid import UUID, uuid4

from clos.adapters.llm.providers import FakeLLM
from clos.agents.supervisor.graph import build_supervisor_graph


def test_stopped_tenant_never_calls_llm() -> None:
    async def stopped(_tenant_id: UUID) -> bool:
        return True

    async def scenario() -> None:
        graph = build_supervisor_graph(FakeLLM(fail=True), is_stopped=stopped)
        result = await graph.ainvoke(
            {
                "tenant_id": str(uuid4()),
                "run_id": str(uuid4()),
                "message": "Check stock",
                "agent_results": [],
                "steps": 0,
                "tokens": 0,
                "usage_records": [],
            }
        )
        assert result["status"] == "cancelled"
        assert result["response"] == "Run stopped by operator."
        assert result["usage_records"] == []

    asyncio.run(scenario())
