"""Owner controls are audited, tenant-scoped and stop admissions."""

import asyncio
import os
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from redis.asyncio import Redis
from sqlalchemy import delete, select

from clos.adapters.db.models import AuditLog, Tenant, User
from clos.adapters.db.session import make_session_factory, tenant_session
from clos.adapters.delivery_control import DeliveryPaused, check_active
from clos.application.auth import Principal
from clos.apps.api.auth_routes import get_principal
from clos.apps.api.main import app
from clos.config import settings
from clos.domain.identity import Role


def test_owner_controls_stop_runs_and_audit_changes(monkeypatch: pytest.MonkeyPatch) -> None:
    url = os.environ.get("TEST_DATABASE_URL")
    if not url or os.environ.get("TEST_REDIS") != "1":
        pytest.skip("Dedicated PostgreSQL and Redis required")
    monkeypatch.setattr(settings, "database_url", url)
    tenant, owner = uuid4(), uuid4()
    monkeypatch.setattr(settings, "platform_operator_tenant_id", tenant)

    async def setup() -> None:
        factory = make_session_factory(url)
        try:
            async with factory.begin() as db:
                db.add(Tenant(id=tenant, slug=tenant.hex, name="Control fixture"))
            async with tenant_session(factory, tenant) as db:
                db.add(
                    User(
                        id=owner,
                        tenant_id=tenant,
                        email="owner@example.test",
                        full_name="Owner",
                        password_hash="fixture",
                        role="owner",
                    )
                )
        finally:
            await factory.kw["bind"].dispose()

    async def assert_stopped() -> None:
        with pytest.raises(DeliveryPaused):
            await check_active(tenant)

    async def cleanup() -> None:
        async with Redis.from_url(settings.redis_url) as redis:
            await redis.delete(f"clos:pause:{tenant}")
            await redis.delete("clos:pause:global")
        factory = make_session_factory(url)
        try:
            async with factory.begin() as db:
                await db.execute(delete(Tenant).where(Tenant.id == tenant))
        finally:
            await factory.kw["bind"].dispose()

    asyncio.run(setup())
    app.dependency_overrides[get_principal] = lambda: Principal(
        user_id=owner, tenant_id=tenant, role=Role.OWNER, email="owner@example.test"
    )
    try:
        with TestClient(app) as client:
            initial = client.get("/v1/settings")
            assert initial.status_code == 200
            assert initial.json()["autonomy"]["pricing"] == "shadow"
            assert initial.json()["can_manage_global_stop"] is True
            assert initial.json()["run_budget"]["max_steps"] == 24
            assert initial.json()["price_rule_count"] == 0
            assert initial.json()["integrations"]["shopify"] is False
            assert "secret" not in initial.text
            headers = {"Idempotency-Key": "stop-once"}
            stopped = client.post(
                "/v1/settings/kill-switch", json={"enabled": True}, headers=headers
            )
            assert stopped.status_code == 200
            assert stopped.json()["kill_switch_active"] is True
            asyncio.run(assert_stopped())
            assert (
                client.post(
                    "/v1/settings/kill-switch", json={"enabled": True}, headers=headers
                ).status_code
                == 200
            )
            assert (
                client.post(
                    "/v1/settings/kill-switch", json={"enabled": False}, headers=headers
                ).status_code
                == 409
            )
            changed = client.post(
                "/v1/settings/autonomy-changes",
                json={"agent_name": "pricing", "mode": "assisted"},
                headers={"Idempotency-Key": "mode-once"},
            )
            assert changed.status_code == 200
            assert changed.json()["autonomy"]["pricing"] == "assisted"
            global_stop = client.post(
                "/v1/settings/global-kill-switch",
                json={"enabled": True},
                headers={"Idempotency-Key": "global-once"},
            )
            assert global_stop.status_code == 200
            assert global_stop.json()["global_stop_active"] is True
            asyncio.run(assert_stopped())
            with pytest.raises(DeliveryPaused):
                asyncio.run(check_active(uuid4()))
            factory = make_session_factory(url)

            async def audited() -> None:
                async with tenant_session(factory, tenant) as db:
                    actions = list(
                        await db.scalars(
                            select(AuditLog.action).where(AuditLog.tenant_id == tenant)
                        )
                    )
                    assert actions.count("kill_switch_changed") == 1
                    assert actions.count("autonomy_changed") == 1
                    assert actions.count("global_kill_switch_changed") == 1
                await factory.kw["bind"].dispose()

            asyncio.run(audited())
            app.dependency_overrides[get_principal] = lambda: Principal(
                user_id=uuid4(), tenant_id=tenant, role=Role.VIEWER, email="viewer@example.test"
            )
            assert (
                client.post(
                    "/v1/settings/kill-switch",
                    json={"enabled": False},
                    headers={"Idempotency-Key": "viewer"},
                ).status_code
                == 403
            )
            assert (
                client.post(
                    "/v1/settings/global-kill-switch",
                    json={"enabled": False},
                    headers={"Idempotency-Key": "viewer-global"},
                ).status_code
                == 403
            )
            app.dependency_overrides[get_principal] = lambda: Principal(
                user_id=owner,
                tenant_id=uuid4(),
                role=Role.OWNER,
                email="other-owner@example.test",
            )
            assert (
                client.post(
                    "/v1/settings/global-kill-switch",
                    json={"enabled": False},
                    headers={"Idempotency-Key": "other-global"},
                ).status_code
                == 403
            )
    finally:
        app.dependency_overrides.clear()
        asyncio.run(cleanup())
