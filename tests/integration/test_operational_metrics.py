"""Retained histories, RLS and credential boundaries on a real PostgreSQL scrape."""

import asyncio
import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from prometheus_client.parser import text_string_to_metric_families
from prometheus_client.samples import Sample
from pydantic import SecretStr
from sqlalchemy import delete

from clos.adapters.db.models import AgentRun, ApprovalRequest, Tenant, TokenUsage
from clos.adapters.db.session import make_session_factory, tenant_session
from clos.apps.api.main import app
from clos.config import settings


def test_scrape_uses_durable_outcomes_and_distinguishes_unknown_cost(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Dedicated PostgreSQL required")
    monkeypatch.setattr(settings, "database_url", url)
    tenant, run = uuid4(), uuid4()
    key = uuid4().hex
    monkeypatch.setattr(settings, "metrics_scrape_token", SecretStr(key))
    monkeypatch.setattr(settings, "metrics_token_file", None)
    now = datetime.now(UTC)

    async def seed(cleanup: bool = False) -> None:
        factory = make_session_factory(str(url))
        try:
            async with tenant_session(factory, tenant) as db:
                if cleanup:
                    await db.execute(delete(Tenant).where(Tenant.id == tenant))
                    return
                db.add(Tenant(id=tenant, name="Fixture", slug=tenant.hex))
                await db.flush()
                db.add(
                    AgentRun(
                        id=run,
                        tenant_id=tenant,
                        agent_name="supervisor",
                        status="budget_exceeded",
                        explanation={"budget": {"reason": "step"}},
                        created_at=now - timedelta(seconds=3),
                        updated_at=now,
                    )
                )
                await db.flush()
                db.add(
                    TokenUsage(
                        tenant_id=tenant,
                        agent_run_id=run,
                        model="fixture",
                        input_tokens=4,
                        output_tokens=2,
                    )
                )
                db.add(
                    ApprovalRequest(
                        tenant_id=tenant,
                        agent_run_id=run,
                        action="sample",
                        risk_level="write_high",
                        status="approved",
                        expires_at=now,
                        decided_at=now,
                        created_at=now - timedelta(seconds=2),
                    )
                )
        finally:
            await factory.kw["bind"].dispose()

    asyncio.run(seed())
    try:
        with TestClient(app) as client:
            assert str(tenant) not in client.get("/metrics").text
            assert (
                str(tenant)
                not in client.get("/metrics", headers={"Authorization": "Bearer wrong"}).text
            )
            for _ in range(2):
                response = client.get("/metrics", headers={"Authorization": f"Bearer {key}"})
                assert response.status_code == 200
                samples = [
                    s
                    for f in text_string_to_metric_families(response.text)
                    for s in f.samples
                    if s.labels.get("tenant") == str(tenant)
                ]

                def values(
                    name: str, *, observed: list[Sample] = samples, **labels: str
                ) -> list[float]:
                    return [
                        s.value
                        for s in observed
                        if s.name == name and labels.items() <= s.labels.items()
                    ]

                assert values("budget_exceeded_total", budget="step") == [1]
                assert values("agent_run_duration_seconds_count") == [1]
                assert values("agent_run_duration_seconds_sum") == [3]
                assert values("approval_latency_seconds_sum") == [2]
                assert values("approval_outcome_total", outcome="approved") == [1]
                assert values("llm_tokens_total", direction="input") == [4]
                assert values("llm_unpriced_calls_total") == [1]
                assert values("llm_cost_usd_total") == []
    finally:
        asyncio.run(seed(cleanup=True))
