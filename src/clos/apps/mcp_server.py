"""Read-only MCP server exposing CLOS operational reads over stdio (ADR 0037).

The tools mirror the public REST read endpoints and reuse
``clos.apps.read_models`` verbatim, so HTTP and MCP callers get identical,
tenant-scoped answers. PostgreSQL RLS enforces tenancy for every query;
inputs are validated as UUIDs before a session is opened. Run with
``python -m clos.apps.mcp_server`` (stdio transport).
"""

from typing import Any
from uuid import UUID

from mcp.server.mcpserver import MCPServer
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from clos.adapters.db.session import make_session_factory
from clos.adapters.memory_runtime import memory_runtime
from clos.apps import read_models
from clos.config import settings

mcp = MCPServer(
    name="clos",
    description="Read-only access to CLOS operational data: dashboard overview, "
    "shipments, inventory alerts, price recommendations, customer memory, and run status.",
    instructions="All tools are read-only and tenant-scoped. Pass the tenant_id you "
    "operate for; invalid identifiers are rejected before any query runs.",
)

SessionFactory = async_sessionmaker[AsyncSession]


def _factory() -> SessionFactory:
    if not settings.database_url:
        raise RuntimeError("DATABASE_URL is not configured")
    return make_session_factory(settings.database_url)


def _uuid(value: str, field: str) -> UUID:
    try:
        return UUID(value)
    except ValueError as exc:
        raise ValueError(f"{field} must be a UUID") from exc


def _page(result: read_models.Page[Any]) -> dict[str, Any]:
    return result.model_dump(mode="json")


@mcp.tool(
    name="dashboard_overview",
    description="Counts of active runs, pending approvals, open and delayed shipments, "
    "and stockouts for a tenant.",
)
async def dashboard_overview(tenant_id: str) -> dict[str, Any]:
    """Return the five dashboard counters for the tenant."""
    tenant = _uuid(tenant_id, "tenant_id")
    overview = await read_models.dashboard_overview(_factory(), tenant)
    return overview.model_dump(mode="json")


@mcp.tool(
    name="list_shipments",
    description="Cursor-paginated shipments with order reference, carrier, tracking "
    "number, and delay flag.",
)
async def list_shipments(
    tenant_id: str, limit: int = 50, cursor: str | None = None
) -> dict[str, Any]:
    """List shipments for the tenant, ordered by shipment id."""
    tenant = _uuid(tenant_id, "tenant_id")
    parsed_cursor = _uuid(cursor, "cursor") if cursor else None
    result = await read_models.list_shipments(_factory(), tenant, limit=limit, cursor=parsed_cursor)
    return _page(result)


@mcp.tool(
    name="list_inventory_alerts",
    description="Cursor-paginated inventory items whose quantity is at or below their "
    "reserved quantity, with sku, product, warehouse, and availability.",
)
async def list_inventory_alerts(
    tenant_id: str, limit: int = 50, cursor: str | None = None
) -> dict[str, Any]:
    """List stockout-risk inventory rows for the tenant."""
    tenant = _uuid(tenant_id, "tenant_id")
    parsed_cursor = _uuid(cursor, "cursor") if cursor else None
    result = await read_models.inventory_alerts(
        _factory(), tenant, limit=limit, cursor=parsed_cursor
    )
    return _page(result)


@mcp.tool(
    name="list_price_recommendations",
    description="Cursor-paginated price-change approvals with run id, action, status, "
    "and creation time.",
)
async def list_price_recommendations(
    tenant_id: str, limit: int = 50, cursor: str | None = None
) -> dict[str, Any]:
    """List pending and historical price recommendations for the tenant."""
    tenant = _uuid(tenant_id, "tenant_id")
    parsed_cursor = _uuid(cursor, "cursor") if cursor else None
    result = await read_models.pricing_recommendations(
        _factory(), tenant, limit=limit, cursor=parsed_cursor
    )
    return _page(result)


@mcp.tool(
    name="search_customer_memory",
    description="Semantic search over a customer's stored support memory, returning "
    "matching passages with their source document.",
)
async def search_customer_memory(
    tenant_id: str, customer_id: str, query: str, limit: int = 10
) -> list[dict[str, Any]]:
    """Search one customer's memory chunks for the given query text."""
    tenant = _uuid(tenant_id, "tenant_id")
    customer = _uuid(customer_id, "customer_id")
    async with memory_runtime(_factory()) as repo:
        found = await repo.search(tenant, customer, query, limit=limit)
    return [
        {"document_id": str(doc.document_id), "text": doc.text, "source": doc.source}
        for doc in found
    ]


@mcp.tool(
    name="get_run_status",
    description="Status and final response text of one agent run; raises an error when "
    "the run id is unknown to the tenant.",
)
async def get_run_status(tenant_id: str, run_id: str) -> dict[str, Any]:
    """Fetch status and response for a single run."""
    tenant = _uuid(tenant_id, "tenant_id")
    run = _uuid(run_id, "run_id")
    try:
        return await read_models.run_status(_factory(), tenant, run)
    except LookupError as exc:
        raise ValueError(str(exc)) from exc


def main() -> None:
    """Serve the read tools over stdio until the client disconnects."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
