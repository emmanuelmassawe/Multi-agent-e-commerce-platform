"""MCP server contract: published tools, descriptions, and input validation.

The stdio entry point itself is exercised by clients (Claude, inspector);
here we pin the tool surface so renames or dropped descriptions fail fast.
Tests stay synchronous (``asyncio.run``) to match the rest of the suite.
"""

import asyncio
from typing import Any
from uuid import uuid4

import pytest

from clos.apps import mcp_server
from clos.config import settings

EXPECTED_TOOLS = {
    "dashboard_overview",
    "list_shipments",
    "list_inventory_alerts",
    "list_price_recommendations",
    "search_customer_memory",
    "get_run_status",
}


def test_tools_are_registered_with_descriptions() -> None:
    tools = asyncio.run(mcp_server.mcp.list_tools())
    assert {tool.name for tool in tools} == EXPECTED_TOOLS
    for tool in tools:
        assert tool.description
        assert len(tool.description) > 20


def test_invalid_uuid_is_rejected_before_any_config_or_db(monkeypatch: Any) -> None:
    monkeypatch.setattr(settings, "database_url", None)
    with pytest.raises(ValueError, match="tenant_id must be a UUID"):
        asyncio.run(mcp_server.dashboard_overview("not-a-uuid"))
    with pytest.raises(ValueError, match="cursor must be a UUID"):
        asyncio.run(mcp_server.list_shipments(str(uuid4()), cursor="nope"))
    with pytest.raises(ValueError, match="customer_id must be a UUID"):
        asyncio.run(mcp_server.search_customer_memory(str(uuid4()), "nope", "query"))
    with pytest.raises(ValueError, match="run_id must be a UUID"):
        asyncio.run(mcp_server.get_run_status(str(uuid4()), "nope"))


def test_unconfigured_database_is_reported(monkeypatch: Any) -> None:
    monkeypatch.setattr(settings, "database_url", None)
    with pytest.raises(RuntimeError, match="DATABASE_URL is not configured"):
        asyncio.run(mcp_server.dashboard_overview(str(uuid4())))


def test_stdio_entry_point() -> None:
    assert callable(mcp_server.main)
    assert mcp_server.mcp.name == "clos"
