"""Celery task that executes and resumes supervisor graphs."""

import asyncio
import math
from datetime import UTC, datetime
from uuid import UUID

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from opentelemetry.trace import StatusCode
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.engine import make_url

from clos.adapters.db.agent_runs import SQLAgentRunRepository
from clos.adapters.db.approvals import SQLApprovalWorkflow
from clos.adapters.db.delivery import Journal
from clos.adapters.db.run_snapshots import runners
from clos.adapters.db.session import make_session_factory
from clos.adapters.delivery_control import DeliveryPaused, check_active
from clos.adapters.llm.cache import HybridLLMCache
from clos.adapters.llm.factory import build_worker_llm
from clos.adapters.notifications import AuditStreamNotifier
from clos.agents.supervisor.graph import build_supervisor_graph, checkpoint_config
from clos.application.approvals import ApprovalItem, ApprovalService
from clos.application.delivery import events
from clos.application.runs import execute_supervisor_run
from clos.apps.worker.main import celery_app
from clos.config import settings
from clos.telemetry import flush_observations, run_observation

_llm_cache: HybridLLMCache | None = None


def _shared_llm_cache() -> HybridLLMCache:
    """One process-wide hybrid LLM cache; each worker reuses its Redis client."""
    global _llm_cache
    if _llm_cache is None:
        _llm_cache = HybridLLMCache(
            Redis.from_url(settings.redis_url, socket_timeout=2, socket_connect_timeout=2)
        )
    return _llm_cache


def _psycopg_url(url: str) -> str:
    return make_url(url).set(drivername="postgresql").render_as_string(hide_password=False)


async def _is_stopped(tenant_id: UUID) -> bool:
    try:
        await check_active(tenant_id)
    except (DeliveryPaused, RedisError):
        return True
    return False


async def _execute(tenant_id: UUID, run_id: UUID, message: str) -> dict[str, object]:
    try:
        with run_observation(tenant_id, run_id, "supervisor.execute") as span:
            result = await _execute_graph(tenant_id, run_id, message)
            outcome = (
                "awaiting_approval"
                if result.get("__interrupt__")
                else str(result.get("status", "failed"))
            )
            span.set_attribute("clos.outcome", outcome)
            if outcome in {"budget_exceeded", "failed"}:
                span.set_status(StatusCode.ERROR)
            return result
    finally:
        await asyncio.to_thread(flush_observations)


async def _execute_graph(tenant_id: UUID, run_id: UUID, message: str) -> dict[str, object]:
    if settings.database_url is None:
        raise RuntimeError("DATABASE_URL is required by the agent worker")
    llm = build_worker_llm(settings, cache=_shared_llm_cache())
    factory = make_session_factory(settings.database_url)
    token = events.set(Journal(factory, tenant_id, run_id).emit)
    try:
        async with AsyncPostgresSaver.from_conn_string(
            _psycopg_url(settings.database_url)
        ) as saver:
            graph = build_supervisor_graph(
                llm, checkpointer=saver, agent_runners=runners(factory), is_stopped=_is_stopped
            )
            snapshot = await graph.aget_state(checkpoint_config(tenant_id, run_id))
            saved = None
            if snapshot.values and (not snapshot.next or snapshot.interrupts):
                saved = dict(snapshot.values)
                if snapshot.interrupts:
                    saved["__interrupt__"] = snapshot.interrupts
            return await execute_supervisor_run(
                graph,
                SQLAgentRunRepository(factory),
                tenant_id=tenant_id,
                run_id=run_id,
                message=message,
                recover=bool(snapshot.values),
                saved_result=saved,
            )
    finally:
        events.reset(token)
        close = getattr(llm, "aclose", None)
        if close is not None:
            await close()
        await factory.kw["bind"].dispose()


class CeleryRunResumer:
    async def resume(self, item: ApprovalItem) -> None:
        payload: dict[str, object] = {
            "approval_id": str(item.approval_id),
            "decision": item.status,
        }
        if item.status == "approved":
            payload["tool_input"] = item.context.get("tool_input", {})
        celery_app.send_task(
            "clos.resume_supervisor_run", args=[str(item.tenant_id), str(item.run_id), payload]
        )


async def _resume(tenant_id: UUID, run_id: UUID, decision: dict[str, object]) -> dict[str, object]:
    try:
        with run_observation(tenant_id, run_id, "supervisor.resume") as span:
            result = await _resume_graph(tenant_id, run_id, decision)
            outcome = (
                "awaiting_approval"
                if result.get("__interrupt__")
                else str(result.get("status", "failed"))
            )
            span.set_attribute("clos.outcome", outcome)
            if outcome in {"budget_exceeded", "failed"}:
                span.set_status(StatusCode.ERROR)
            return result
    finally:
        await asyncio.to_thread(flush_observations)


async def _resume_graph(
    tenant_id: UUID, run_id: UUID, decision: dict[str, object]
) -> dict[str, object]:
    if settings.database_url is None:
        raise RuntimeError("DATABASE_URL is required by the agent worker")
    llm = build_worker_llm(settings, cache=_shared_llm_cache())
    factory = make_session_factory(settings.database_url)
    token = events.set(Journal(factory, tenant_id, run_id).emit)
    try:
        async with AsyncPostgresSaver.from_conn_string(
            _psycopg_url(settings.database_url)
        ) as saver:
            graph = build_supervisor_graph(
                llm, checkpointer=saver, agent_runners=runners(factory), is_stopped=_is_stopped
            )
            return await execute_supervisor_run(
                graph,
                SQLAgentRunRepository(factory),
                tenant_id=tenant_id,
                run_id=run_id,
                message="",
                resume=decision,
            )
    finally:
        events.reset(token)
        close = getattr(llm, "aclose", None)
        if close is not None:
            await close()
        await factory.kw["bind"].dispose()


async def _expire_approvals(tenant_id: UUID, approval_id: UUID) -> int:
    if settings.database_url is None:
        raise RuntimeError("DATABASE_URL is required by the agent worker")
    factory = make_session_factory(settings.database_url)
    try:
        workflow = SQLApprovalWorkflow(factory)
        service = ApprovalService(
            workflow,
            AuditStreamNotifier(),
            resumer=CeleryRunResumer(),
        )
        expired = await service.expire_due(tenant_id)
        request = await workflow.get_request(tenant_id, approval_id)
        if request is not None and request.status == "pending":
            remaining = max(1, math.ceil((request.expires_at - datetime.now(UTC)).total_seconds()))
            celery_app.send_task(
                "clos.expire_approval_request",
                args=[str(tenant_id), str(approval_id)],
                countdown=remaining,
            )
        return len(expired)
    finally:
        await factory.kw["bind"].dispose()


# Celery ships without typing metadata; task behavior is covered through its registered config.
@celery_app.task(  # type: ignore[untyped-decorator]
    name="clos.execute_supervisor_run",
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_jitter=True,
    max_retries=3,
)
def execute_supervisor_run_task(tenant_id: str, run_id: str, message: str) -> dict[str, object]:
    """Run one tenant-scoped graph; redelivery resumes from its PostgreSQL checkpoint."""
    return asyncio.run(_execute(UUID(tenant_id), UUID(run_id), message))


@celery_app.task(  # type: ignore[untyped-decorator]
    name="clos.resume_supervisor_run",
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_jitter=True,
    max_retries=3,
)
def resume_supervisor_run_task(
    tenant_id: str, run_id: str, decision: dict[str, object]
) -> dict[str, object]:
    """Resume only the checkpoint addressed by the tenant/run pair."""
    return asyncio.run(_resume(UUID(tenant_id), UUID(run_id), decision))


@celery_app.task(  # type: ignore[untyped-decorator]
    name="clos.expire_approval_request",
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_jitter=True,
    max_retries=3,
)
def expire_approval_request_task(tenant_id: str, approval_id: str) -> int:
    """Expire overdue requests and resume their graphs with rejection decisions."""
    return asyncio.run(_expire_approvals(UUID(tenant_id), UUID(approval_id)))
