"""Memory index outages return an explicit retryable problem response."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from clos.agents.common import RetrievedDocument
from clos.application.auth import Principal
from clos.apps.api import memory_routes
from clos.apps.api.auth_routes import get_principal
from clos.apps.api.main import app
from clos.domain.identity import Role


class BrokenMemory:
    async def context(self, tenant: UUID, customer: UUID) -> str:
        return ""

    async def search(
        self, tenant: UUID, customer: UUID, query: str, limit: int
    ) -> list[RetrievedDocument]:
        raise httpx.ConnectError("Qdrant offline")


@asynccontextmanager
async def broken_runtime(_sessions: object) -> AsyncIterator[BrokenMemory]:
    yield BrokenMemory()


def test_search_reports_index_outage_as_problem(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(memory_routes, "memory_runtime", broken_runtime)
    tenant, user, customer = uuid4(), uuid4(), uuid4()
    app.dependency_overrides[get_principal] = lambda: Principal(
        user_id=user, tenant_id=tenant, role=Role.OWNER, email="owner@example.test"
    )
    try:
        with TestClient(app) as client:
            app.state.session_factory = object()
            response = client.post(
                f"/v1/customers/{customer}/memory/search", json={"query": "Where is my order?"}
            )
            assert response.status_code == 503
            assert response.headers["content-type"].startswith("application/problem+json")
            assert response.json()["code"] == "SERVICE_UNAVAILABLE"
            assert response.json()["detail"] == "Memory index unavailable"
    finally:
        app.dependency_overrides.clear()
