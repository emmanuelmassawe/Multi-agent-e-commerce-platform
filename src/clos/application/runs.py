"""Use case for tenant-scoped, resumable supervisor runs."""

from typing import Any, Protocol
from uuid import UUID

from langgraph.types import Command

from clos.agents.supervisor.graph import UsageRecord, checkpoint_config
from clos.application.guardrails import REFERRAL, PolicyViolation, inspect_text


class RunRepositoryPort(Protocol):
    async def start(self, tenant_id: UUID, run_id: UUID) -> None: ...

    async def finish(
        self,
        tenant_id: UUID,
        run_id: UUID,
        *,
        status: str,
        explanation: dict[str, Any],
        usage_records: list[UsageRecord],
    ) -> None: ...


class CompiledGraphPort(Protocol):
    async def ainvoke(self, state: Any, config: dict[str, dict[str, str]]) -> dict[str, Any]: ...


async def execute_supervisor_run(
    graph: CompiledGraphPort,
    repository: RunRepositoryPort,
    *,
    tenant_id: UUID,
    run_id: UUID,
    message: str,
    resume: dict[str, object] | None = None,
    recover: bool = False,
    saved_result: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Start or resume a graph and persist final status plus token usage."""
    await repository.start(tenant_id, run_id)
    if resume is None and not recover and saved_result is None:
        try:
            message = inspect_text(message)
        except PolicyViolation as exc:
            message = ""
            saved_result = {"status": "failed", "policy_reason": str(exc), "response": REFERRAL}
    initial_state: dict[str, object] = {
        "tenant_id": str(tenant_id),
        "run_id": str(run_id),
        "message": message,
        "agent_results": [],
        "steps": 0,
        "tokens": 0,
        "usage_records": [],
    }
    graph_input: object = Command(resume=resume) if resume is not None else initial_state
    result = (
        saved_result
        if saved_result is not None
        else await graph.ainvoke(
            None if recover else graph_input, checkpoint_config(tenant_id, run_id)
        )
    )
    interrupts = result.get("__interrupt__", ())
    interrupt_payload = None
    if interrupts:
        interrupt_payload = getattr(interrupts[0], "value", None)
        if isinstance(interrupt_payload, dict):
            result["pending_approval"] = interrupt_payload
    await repository.finish(
        tenant_id,
        run_id,
        status="awaiting_approval" if interrupts else str(result.get("status", "failed")),
        explanation={
            "intent": result.get("intent"),
            "agents": result.get("agents", []),
            "response": result.get("response", ""),
            "pending_approval": interrupt_payload,
            "policy_reason": result.get("policy_reason"),
            "budget": {
                "reason": result.get("budget_reason"),
                "tokens": result.get("tokens", 0),
                "steps": result.get("steps", 0),
                "tool_calls": result.get("tool_calls", 0),
            },
        },
        usage_records=result.get("usage_records", []),
    )
    return result
