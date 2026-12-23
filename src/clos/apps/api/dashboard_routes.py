"""Tenant-scoped operational read models for the merchant dashboard.

The public shapes are defined in docs/api/openapi.yaml; see ADR 0019.
Query logic lives in ``clos.apps.read_models`` so the MCP server (ADR 0037)
can serve the same reads without HTTP.
"""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy import select

from clos.adapters.db.models import Conversation, Customer, Message
from clos.adapters.db.session import tenant_session
from clos.application.auth import Principal
from clos.apps.api.auth_routes import get_principal
from clos.apps.api.delivery_routes import factory, require
from clos.apps.read_models import (
    InventoryAlert,
    Overview,
    Page,
    PriceReview,
    ShipmentItem,
    dashboard_overview,
    list_shipments,
    page,
    pricing_recommendations,
)
from clos.apps.read_models import inventory_alerts as read_inventory_alerts

router = APIRouter(prefix="/v1", tags=["dashboard"])
Auth = Annotated[Principal, Depends(get_principal)]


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


@router.get("/dashboard/overview", response_model=Overview, operation_id="getDashboardOverview")
async def overview(principal: Auth, request: Request) -> Overview:
    require(principal, "read")
    return await dashboard_overview(factory(request), principal.tenant_id)


@router.get("/shipments", response_model=Page[ShipmentItem], operation_id="listShipments")
async def shipments(
    principal: Auth,
    request: Request,
    limit: int = Query(default=50, ge=1, le=100),
    cursor: UUID | None = None,
) -> Page[ShipmentItem]:
    require(principal, "read")
    return await list_shipments(factory(request), principal.tenant_id, limit=limit, cursor=cursor)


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
    return await read_inventory_alerts(
        factory(request), principal.tenant_id, limit=limit, cursor=cursor
    )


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
    return await pricing_recommendations(
        factory(request), principal.tenant_id, limit=limit, cursor=cursor
    )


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
