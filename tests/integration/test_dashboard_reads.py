"""Dashboard read endpoints expose only the authenticated tenant's records."""

import asyncio
import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from clos.adapters.db.models import (
    AgentRun,
    ApprovalRequest,
    Conversation,
    Customer,
    Message,
    Tenant,
)
from clos.adapters.db.session import make_session_factory, tenant_session
from clos.application.auth import Principal
from clos.apps.api.auth_routes import get_principal
from clos.apps.api.main import app
from clos.config import settings
from clos.domain.identity import Role


def test_dashboard_counts_and_price_review_are_tenant_scoped(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Dedicated PostgreSQL required")
    monkeypatch.setattr(settings, "database_url", url)
    own, other, own_run, other_run = uuid4(), uuid4(), uuid4(), uuid4()
    own_conversation, other_conversation = uuid4(), uuid4()
    now = datetime.now(UTC)

    async def data(cleanup: bool = False) -> None:
        factory = make_session_factory(url)
        try:
            if cleanup:
                async with factory.begin() as db:
                    await db.execute(delete(Tenant).where(Tenant.id.in_([own, other])))
                return
            async with factory.begin() as db:
                db.add_all(
                    [
                        Tenant(id=own, name="Own", slug=own.hex),
                        Tenant(id=other, name="Other", slug=other.hex),
                    ]
                )
            for tenant, run, conversation in [
                (own, own_run, own_conversation),
                (other, other_run, other_conversation),
            ]:
                async with tenant_session(factory, tenant) as db:
                    db.add(
                        AgentRun(
                            id=run,
                            tenant_id=tenant,
                            agent_name="pricing",
                            status="awaiting_approval",
                        )
                    )
                    await db.flush()
                    db.add(
                        ApprovalRequest(
                            tenant_id=tenant,
                            agent_run_id=run,
                            action="apply_price_change",
                            risk_level="write_high",
                            status="pending",
                            expires_at=now + timedelta(hours=1),
                        )
                    )
                    customer = Customer(
                        tenant_id=tenant,
                        display_name="Own customer" if tenant == own else "Other customer",
                    )
                    db.add(customer)
                    await db.flush()
                    db.add(
                        Conversation(
                            id=conversation,
                            tenant_id=tenant,
                            customer_id=customer.id,
                            status="open",
                        )
                    )
                    await db.flush()
                    db.add(
                        Message(
                            tenant_id=tenant,
                            conversation_id=conversation,
                            direction="inbound",
                            body="Own message" if tenant == own else "Other message",
                        )
                    )
        finally:
            await factory.kw["bind"].dispose()

    asyncio.run(data())
    app.dependency_overrides[get_principal] = lambda: Principal(
        user_id=uuid4(), tenant_id=own, role=Role.OWNER, email="owner@example.test"
    )
    try:
        with TestClient(app) as client:
            overview = client.get("/v1/dashboard/overview")
            assert overview.status_code == 200
            assert overview.json()["active_runs"] == 1
            assert overview.json()["pending_approvals"] == 1
            reviews = client.get("/v1/pricing/recommendations")
            assert reviews.status_code == 200
            assert len(reviews.json()["items"]) == 1
            assert reviews.json()["items"][0]["run_id"] == str(own_run)
            assert client.get("/v1/shipments").json() == {"items": [], "next_cursor": None}
            assert client.get("/v1/inventory/alerts").json() == {
                "items": [],
                "next_cursor": None,
            }
            conversations = client.get("/v1/conversations")
            assert conversations.status_code == 200
            assert len(conversations.json()["items"]) == 1
            assert conversations.json()["items"][0]["conversation_id"] == str(own_conversation)
            messages = client.get(f"/v1/conversations/{own_conversation}/messages")
            assert messages.json()["items"][0]["body"] == "Own message"
            assert client.get(f"/v1/conversations/{other_conversation}/messages").status_code == 404
    finally:
        app.dependency_overrides.clear()
        asyncio.run(data(cleanup=True))
