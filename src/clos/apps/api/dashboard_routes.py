"""Tenant-scoped operational read models for the merchant dashboard.

The public shapes are defined in docs/api/openapi.yaml; see ADR 0019.
"""

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy import func, select

from clos.adapters.db.models import (
    AgentRun,
    ApprovalRequest,
    Carrier,
    Conversation,
    Customer,
    InventoryItem,
    Message,
    Order,
    Product,
    Shipment,
    Warehouse,
)
from clos.adapters.db.session import tenant_session
from clos.application.auth import Principal
from clos.apps.api.auth_routes import get_principal
from clos.apps.api.delivery_routes import factory, require

router = APIRouter(prefix="/v1", tags=["dashboard"])
Auth = Annotated[Principal, Depends(get_principal)]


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


class ConversationItem(BaseModel):
    conversation_id: UUID
    customer_name: str
    status: str
    updated_at: datetime


class MessageItem(BaseModel):
    message_id: UUID
    direction: str
    body: str
    created_at: datetime


class Page[T](BaseModel):
    items: list[T]
    next_cursor: UUID | None


def page[T](items: list[T], limit: int, get_id: str) -> Page[T]:
    has_more = len(items) > limit
    visible = items[:limit]
    cursor = getattr(visible[-1], get_id) if has_more and visible else None
    return Page(items=visible, next_cursor=cursor)


@router.get("/dashboard/overview", response_model=Overview, operation_id="getDashboardOverview")
async def overview(principal: Auth, request: Request) -> Overview:
    require(principal, "read")
    tenant = principal.tenant_id
    now = datetime.now(UTC)
    async with tenant_session(factory(request), tenant) as db:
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


@router.get("/shipments", response_model=Page[ShipmentItem], operation_id="listShipments")
async def shipments(
    principal: Auth,
    request: Request,
    limit: int = Query(default=50, ge=1, le=100),
    cursor: UUID | None = None,
) -> Page[ShipmentItem]:
    require(principal, "read")
    tenant = principal.tenant_id
    async with tenant_session(factory(request), tenant) as db:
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


@router.get(
    "/inventory/alerts", response_model=Page[InventoryAlert], operation_id="listInventoryAlerts"
)
async def inventory_alerts(
    principal: Auth,
    request: Request,
    limit: int = Query(default=50, ge=1, le=100),
    cursor: UUID | None = None,
) -> Page[InventoryAlert]:
    require(principal, "read")
    tenant = principal.tenant_id
    async with tenant_session(factory(request), tenant) as db:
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


@router.get(
    "/pricing/recommendations",
    response_model=Page[PriceReview],
    operation_id="listPriceRecommendations",
)
async def price_recommendations(
    principal: Auth,
    request: Request,
    limit: int = Query(default=50, ge=1, le=100),
    cursor: UUID | None = None,
) -> Page[PriceReview]:
    require(principal, "read")
    tenant = principal.tenant_id
    async with tenant_session(factory(request), tenant) as db:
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


@router.get(
    "/conversations", response_model=Page[ConversationItem], operation_id="listConversations"
)
async def conversations(
    principal: Auth,
    request: Request,
    limit: int = Query(default=50, ge=1, le=100),
    cursor: UUID | None = None,
) -> Page[ConversationItem]:
    require(principal, "read")
    tenant = principal.tenant_id
    async with tenant_session(factory(request), tenant) as db:
        query = (
            select(Conversation, Customer.display_name)
            .join(
                Customer,
                (Customer.id == Conversation.customer_id) & (Customer.tenant_id == tenant),
            )
            .where(Conversation.tenant_id == tenant)
            .order_by(Conversation.id)
            .limit(limit + 1)
        )
        if cursor:
            query = query.where(Conversation.id > cursor)
        rows = (await db.execute(query)).all()
    items = [
        ConversationItem(
            conversation_id=row.id,
            customer_name=name,
            status=row.status,
            updated_at=row.updated_at,
        )
        for row, name in rows
    ]
    return page(items, limit, "conversation_id")


@router.get(
    "/conversations/{conversation_id}/messages",
    response_model=Page[MessageItem],
    operation_id="listConversationMessages",
)
async def conversation_messages(
    conversation_id: UUID,
    principal: Auth,
    request: Request,
    limit: int = Query(default=50, ge=1, le=100),
    cursor: UUID | None = None,
) -> Page[MessageItem]:
    require(principal, "read")
    tenant = principal.tenant_id
    async with tenant_session(factory(request), tenant) as db:
        exists = await db.scalar(
            select(Conversation.id).where(
                Conversation.id == conversation_id, Conversation.tenant_id == tenant
            )
        )
        if not exists:
            raise HTTPException(status_code=404, detail="Conversation not found")
        query = (
            select(Message)
            .where(
                Message.tenant_id == tenant,
                Message.conversation_id == conversation_id,
            )
            .order_by(Message.id)
            .limit(limit + 1)
        )
        if cursor:
            query = query.where(Message.id > cursor)
        rows = (await db.scalars(query)).all()
    return page(
        [
            MessageItem(
                message_id=row.id,
                direction=row.direction,
                body=row.body,
                created_at=row.created_at,
            )
            for row in rows
        ],
        limit,
        "message_id",
    )
