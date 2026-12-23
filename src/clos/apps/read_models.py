"""Shared read models behind the dashboard routes and the MCP server (ADR 0037).

Every function is tenant-scoped through ``tenant_session``, so PostgreSQL RLS
applies to MCP callers exactly as it does to HTTP callers. Not found conditions
surface as ``LookupError``; route handlers translate that into HTTP 404.
"""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from clos.adapters.db.models import (
    AgentRun,
    ApprovalRequest,
    Carrier,
    InventoryItem,
    Order,
    Product,
    Shipment,
    Warehouse,
)
from clos.adapters.db.session import tenant_session


class Overview(BaseModel):
    active_runs: int
    pending_approvals: int
    open_shipments: int
    delayed_shipments: int
    stockouts: int


class ShipmentItem(BaseModel):
    shipment_id: UUID
    order_id: UUID
    order_reference: str | None
    carrier: str | None
    tracking_number: str | None
    status: str
    promised_at: datetime | None
    delayed: bool


class InventoryAlert(BaseModel):
    inventory_item_id: UUID
    sku: str
    product_name: str
    warehouse: str
    quantity: int
    reserved_quantity: int
    available_quantity: int


class PriceReview(BaseModel):
    approval_id: UUID
    run_id: UUID
    action: str
    status: str
    created_at: datetime


class Page[T](BaseModel):
    items: list[T]
    next_cursor: UUID | None


def page[T](items: list[T], limit: int, get_id: str) -> Page[T]:
    has_more = len(items) > limit
    visible = items[:limit]
    cursor = getattr(visible[-1], get_id) if has_more and visible else None
    return Page(items=visible, next_cursor=cursor)


async def dashboard_overview(factory: async_sessionmaker[AsyncSession], tenant: UUID) -> Overview:
    now = datetime.now(UTC)
    async with tenant_session(factory, tenant) as db:
        active_runs = await db.scalar(
            select(func.count())
            .select_from(AgentRun)
            .where(
                AgentRun.tenant_id == tenant,
                AgentRun.status.in_(["queued", "running", "awaiting_approval"]),
            )
        )
        pending = await db.scalar(
            select(func.count())
            .select_from(ApprovalRequest)
            .where(ApprovalRequest.tenant_id == tenant, ApprovalRequest.status == "pending")
        )
        open_shipments = await db.scalar(
            select(func.count())
            .select_from(Shipment)
            .where(
                Shipment.tenant_id == tenant,
                Shipment.status.not_in(["delivered", "cancelled"]),
            )
        )
        delayed = await db.scalar(
            select(func.count())
            .select_from(Shipment)
            .where(
                Shipment.tenant_id == tenant,
                Shipment.status.not_in(["delivered", "cancelled"]),
                Shipment.promised_at < now,
            )
        )
        stockouts = await db.scalar(
            select(func.count())
            .select_from(InventoryItem)
            .where(
                InventoryItem.tenant_id == tenant,
                InventoryItem.quantity <= InventoryItem.reserved_quantity,
            )
        )
    return Overview(
        active_runs=active_runs or 0,
        pending_approvals=pending or 0,
        open_shipments=open_shipments or 0,
        delayed_shipments=delayed or 0,
        stockouts=stockouts or 0,
    )


async def list_shipments(
    factory: async_sessionmaker[AsyncSession],
    tenant: UUID,
    *,
    limit: int = 50,
    cursor: UUID | None = None,
) -> Page[ShipmentItem]:
    async with tenant_session(factory, tenant) as db:
        query = (
            select(Shipment, Order.external_ref, Carrier.name)
            .join(Order, (Order.id == Shipment.order_id) & (Order.tenant_id == tenant))
            .outerjoin(Carrier, (Carrier.id == Shipment.carrier_id) & (Carrier.tenant_id == tenant))
            .where(Shipment.tenant_id == tenant)
            .order_by(Shipment.id)
            .limit(limit + 1)
        )
        if cursor:
            query = query.where(Shipment.id > cursor)
        rows = (await db.execute(query)).all()
    now = datetime.now(UTC)
    items = [
        ShipmentItem(
            shipment_id=shipment.id,
            order_id=shipment.order_id,
            order_reference=reference,
            carrier=carrier,
            tracking_number=shipment.tracking_number,
            status=shipment.status,
            promised_at=shipment.promised_at,
            delayed=bool(
                shipment.promised_at
                and shipment.promised_at < now
                and shipment.status not in {"delivered", "cancelled"}
            ),
        )
        for shipment, reference, carrier in rows
    ]
    return page(items, limit, "shipment_id")


async def inventory_alerts(
    factory: async_sessionmaker[AsyncSession],
    tenant: UUID,
    *,
    limit: int = 50,
    cursor: UUID | None = None,
) -> Page[InventoryAlert]:
    async with tenant_session(factory, tenant) as db:
        query = (
            select(InventoryItem, Product.sku, Product.name, Warehouse.name)
            .join(Product, (Product.id == InventoryItem.product_id) & (Product.tenant_id == tenant))
            .join(
                Warehouse,
                (Warehouse.id == InventoryItem.warehouse_id) & (Warehouse.tenant_id == tenant),
            )
            .where(
                InventoryItem.tenant_id == tenant,
                InventoryItem.quantity <= InventoryItem.reserved_quantity,
            )
            .order_by(InventoryItem.id)
            .limit(limit + 1)
        )
        if cursor:
            query = query.where(InventoryItem.id > cursor)
        rows = (await db.execute(query)).all()
    items = [
        InventoryAlert(
            inventory_item_id=item.id,
            sku=sku,
            product_name=name,
            warehouse=warehouse,
            quantity=item.quantity,
            reserved_quantity=item.reserved_quantity,
            available_quantity=item.quantity - item.reserved_quantity,
        )
        for item, sku, name, warehouse in rows
    ]
    return page(items, limit, "inventory_item_id")


async def pricing_recommendations(
    factory: async_sessionmaker[AsyncSession],
    tenant: UUID,
    *,
    limit: int = 50,
    cursor: UUID | None = None,
) -> Page[PriceReview]:
    async with tenant_session(factory, tenant) as db:
        query = (
            select(ApprovalRequest)
            .where(
                ApprovalRequest.tenant_id == tenant,
                ApprovalRequest.action.ilike("%price%"),
            )
            .order_by(ApprovalRequest.id)
            .limit(limit + 1)
        )
        if cursor:
            query = query.where(ApprovalRequest.id > cursor)
        rows = (await db.scalars(query)).all()
    items = [
        PriceReview(
            approval_id=row.id,
            run_id=row.agent_run_id,
            action=row.action,
            status=row.status,
            created_at=row.created_at,
        )
        for row in rows
    ]
    return page(items, limit, "approval_id")


async def run_status(
    factory: async_sessionmaker[AsyncSession], tenant: UUID, run_id: UUID
) -> dict[str, Any]:
    async with tenant_session(factory, tenant) as db:
        run = await db.get(AgentRun, run_id)
        if not run:
            raise LookupError("Run not found")
        return {
            "run_id": run.id,
            "status": run.status,
            "response": (run.explanation or {}).get("response"),
        }
