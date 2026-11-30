"""Audited tenant autonomy and emergency stop commands (ADR 0020)."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from clos.adapters.db.models import AuditLog, AutonomySetting, Tenant
from clos.adapters.db.session import tenant_session
from clos.application.auth import Principal
from clos.apps.api.auth_routes import get_principal
from clos.apps.api.delivery_routes import factory, require
from clos.config import settings
from clos.domain.identity import AutonomyMode, Role

router = APIRouter(prefix="/v1/settings", tags=["settings"])
Auth = Annotated[Principal, Depends(get_principal)]
Key = Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=200)]
AgentName = Literal["inventory", "pricing", "logistics", "support"]
AGENTS: tuple[AgentName, ...] = ("inventory", "pricing", "logistics", "support")


class SettingsBody(BaseModel):
    kill_switch_active: bool
    global_stop_active: bool
    autonomy: dict[str, AutonomyMode]


class KillSwitchBody(BaseModel):
    enabled: bool


class AutonomyBody(BaseModel):
    agent_name: AgentName
    mode: AutonomyMode


def require_owner(principal: Principal) -> None:
    if principal.role != Role.OWNER or principal.api_key_permissions is not None:
        raise HTTPException(status_code=403, detail="Owner role required")


async def current(request: Request, principal: Principal) -> SettingsBody:
    require(principal, "read")
    tenant = principal.tenant_id
    async with tenant_session(factory(request), tenant) as db:
        rows = (
            await db.execute(
                select(AutonomySetting.agent_name, AutonomySetting.mode).where(
                    AutonomySetting.tenant_id == tenant
                )
            )
        ).all()
    modes: dict[str, AutonomyMode] = {name: AutonomyMode.SHADOW for name in AGENTS}
    modes.update({name: AutonomyMode(mode) for name, mode in rows if name in AGENTS})
    try:
        async with Redis.from_url(settings.redis_url, socket_timeout=2) as redis:
            global_stop, tenant_stop = await redis.mget(
                ["clos:pause:global", f"clos:pause:{tenant}"]
            )
    except RedisError as exc:
        raise HTTPException(status_code=503, detail="Control state unavailable") from exc
    return SettingsBody(
        kill_switch_active=bool(tenant_stop),
        global_stop_active=bool(global_stop),
        autonomy=modes,
    )


@router.get("", response_model=SettingsBody, operation_id="getTenantSettings")
async def get_settings(principal: Auth, request: Request) -> SettingsBody:
    return await current(request, principal)


async def existing_action(db: AsyncSession, tenant: UUID, action: str, key: str) -> AuditLog | None:
    result = await db.scalar(
        select(AuditLog).where(
            AuditLog.tenant_id == tenant,
            AuditLog.action == action,
            AuditLog.details["idempotency_key"].as_string() == key,
        )
    )
    return result


@router.post("/kill-switch", response_model=SettingsBody, operation_id="setTenantKillSwitch")
async def set_kill_switch(
    body: KillSwitchBody, key: Key, principal: Auth, request: Request
) -> SettingsBody:
    require_owner(principal)
    tenant = principal.tenant_id
    async with tenant_session(factory(request), tenant) as db:
        await db.execute(select(Tenant.id).where(Tenant.id == tenant).with_for_update())
        prior = await existing_action(db, tenant, "kill_switch_changed", key)
        if prior:
            if prior.details.get("enabled") != body.enabled:
                raise HTTPException(status_code=409, detail="Idempotency key reused")
        else:
            try:
                async with Redis.from_url(settings.redis_url, socket_timeout=2) as redis:
                    if body.enabled:
                        await redis.set(f"clos:pause:{tenant}", "1")
                    else:
                        await redis.delete(f"clos:pause:{tenant}")
            except RedisError as exc:
                raise HTTPException(status_code=503, detail="Control state unavailable") from exc
            db.add(
                AuditLog(
                    tenant_id=tenant,
                    actor_id=principal.user_id,
                    action="kill_switch_changed",
                    entity_type="tenant",
                    entity_id=tenant,
                    details={"enabled": body.enabled, "idempotency_key": key},
                )
            )
    return await current(request, principal)


@router.post("/autonomy-changes", response_model=SettingsBody, operation_id="changeAgentAutonomy")
async def change_autonomy(
    body: AutonomyBody, key: Key, principal: Auth, request: Request
) -> SettingsBody:
    require_owner(principal)
    tenant = principal.tenant_id
    async with tenant_session(factory(request), tenant) as db:
        await db.execute(select(Tenant.id).where(Tenant.id == tenant).with_for_update())
        prior = await existing_action(db, tenant, "autonomy_changed", key)
        if prior:
            if (
                prior.details.get("agent_name") != body.agent_name
                or prior.details.get("mode") != body.mode.value
            ):
                raise HTTPException(status_code=409, detail="Idempotency key reused")
        else:
            row = await db.scalar(
                select(AutonomySetting).where(
                    AutonomySetting.tenant_id == tenant,
                    AutonomySetting.agent_name == body.agent_name,
                )
            )
            if row is None:
                row = AutonomySetting(
                    tenant_id=tenant,
                    agent_name=body.agent_name,
                    mode=AutonomyMode.SHADOW.value,
                )
                db.add(row)
                await db.flush()
            old_mode = row.mode
            row.mode = body.mode.value
            row.updated_by = principal.user_id
            db.add(
                AuditLog(
                    tenant_id=tenant,
                    actor_id=principal.user_id,
                    action="autonomy_changed",
                    entity_type="autonomy_setting",
                    entity_id=row.id,
                    details={
                        "agent_name": body.agent_name,
                        "old_mode": old_mode,
                        "mode": body.mode.value,
                        "idempotency_key": key,
                    },
                )
            )
    return await current(request, principal)
