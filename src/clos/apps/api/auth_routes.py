"""Authentication and integration API key routes."""

import logging
from collections.abc import AsyncIterator
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from pydantic import BaseModel, EmailStr, Field
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from clos.adapters.db.auth_repository import SqlAlchemyAuthRepository
from clos.adapters.db.session import make_session_factory
from clos.adapters.quota import LoginGuardPort, LoginThrottledError
from clos.adapters.security.crypto import Argon2PasswordHasher, JwtTokenIssuer
from clos.application.auth import (
    AuthenticationError,
    AuthorizationError,
    AuthService,
    Principal,
    TokenPair,
)
from clos.apps.api.limits import enforce
from clos.config import settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/v1", tags=["authentication"])


class LoginBody(BaseModel):
    tenant_slug: str = Field(min_length=1, max_length=80)
    email: EmailStr
    password: str = Field(min_length=12, max_length=1024)


class RefreshBody(BaseModel):
    refresh_token: str = Field(min_length=1)


class ApiKeyBody(BaseModel):
    label: str = Field(min_length=1, max_length=120)
    permissions: list[str] = Field(min_length=1)
    expires_at: datetime | None = None


class TokenPairBody(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class CurrentUserBody(BaseModel):
    user_id: UUID
    tenant_id: UUID
    email: EmailStr
    role: str


class CreatedApiKeyBody(BaseModel):
    key_id: UUID
    api_key: str
    label: str
    permissions: list[str]


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    factory: async_sessionmaker[AsyncSession] | None = getattr(
        request.app.state, "session_factory", None
    )
    if factory is None:
        if settings.database_url is None:
            raise HTTPException(status_code=503, detail="Database is not configured")
        factory = make_session_factory(settings.database_url)
        request.app.state.session_factory = factory
    async with factory() as session, session.begin():
        yield session


def get_auth_service(session: AsyncSession = Depends(get_session, scope="function")) -> AuthService:
    if settings.auth_jwt_secret is None:
        raise HTTPException(status_code=503, detail="Authentication is not configured")
    issuer = JwtTokenIssuer(settings.auth_jwt_secret.get_secret_value())
    return AuthService(
        SqlAlchemyAuthRepository(session),
        Argon2PasswordHasher(),
        issuer,
        access_token_seconds=settings.access_token_seconds,
        refresh_token_days=settings.refresh_token_days,
    )


async def get_principal(
    request: Request,
    authorization: str | None = Header(default=None),
    service: AuthService = Depends(get_auth_service),
) -> Principal:
    principal = await authenticate(authorization, service)
    await enforce(request, principal.tenant_id, str(principal.user_id))
    return principal


def get_login_guard(request: Request) -> LoginGuardPort:
    guard: LoginGuardPort | None = getattr(request.app.state, "login_guard", None)
    if guard is None:
        raise HTTPException(status_code=503, detail="Login protection is not configured")
    return guard


async def authenticate(authorization: str | None, service: AuthService) -> Principal:
    if authorization is None or not authorization.lower().startswith("bearer "):
        raise AuthenticationError("Missing bearer credentials")
    token = authorization[7:].strip()
    if token.startswith("clos."):
        return await service.authenticate_api_key(token)
    return await service.authenticate_access_token(token)


@router.post("/auth/token", response_model=TokenPairBody)
async def login(
    body: LoginBody,
    request: Request,
    service: AuthService = Depends(get_auth_service),
    guard: LoginGuardPort = Depends(get_login_guard),
) -> TokenPair:
    ip = request.client.host if request.client is not None else "unknown"
    try:
        await guard.check(body.tenant_slug, str(body.email), ip)
    except LoginThrottledError as exc:
        raise HTTPException(
            status_code=429,
            detail="Too many failed login attempts",
            headers={"Retry-After": str(exc.retry_after)},
        ) from exc
    except RedisError as exc:
        raise HTTPException(status_code=503, detail="Login protection unavailable") from exc
    try:
        pair = await service.login(body.tenant_slug, str(body.email), body.password)
    except AuthenticationError:
        try:
            await guard.record_failure(body.tenant_slug, str(body.email), ip)
        except RedisError:
            # Never mask a credential failure with a guard-storage failure.
            logger.warning("login failure was not recorded for throttling", exc_info=True)
        raise
    try:
        await guard.record_success(body.tenant_slug, str(body.email), ip)
    except RedisError:
        # The login already succeeded; a stale lockout clears via its TTL.
        logger.warning("login lockout counter was not reset", exc_info=True)
    return pair


@router.post("/auth/refresh", response_model=TokenPairBody)
async def refresh(body: RefreshBody, service: AuthService = Depends(get_auth_service)) -> TokenPair:
    return await service.refresh(body.refresh_token)


@router.get("/auth/me", response_model=CurrentUserBody)
async def current_user(principal: Principal = Depends(get_principal)) -> CurrentUserBody:
    return CurrentUserBody(
        user_id=principal.user_id,
        tenant_id=principal.tenant_id,
        email=principal.email,
        role=principal.role.value,
    )


@router.post(
    "/integration-api-keys",
    response_model=CreatedApiKeyBody,
    status_code=status.HTTP_201_CREATED,
)
async def create_api_key(
    body: ApiKeyBody,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=1, max_length=200),
    principal: Principal = Depends(get_principal),
    service: AuthService = Depends(get_auth_service),
) -> CreatedApiKeyBody:
    try:
        key_id, raw_key = await service.create_api_key(
            principal, body.label, body.permissions, body.expires_at, idempotency_key
        )
    except AuthorizationError:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return CreatedApiKeyBody(
        key_id=key_id,
        api_key=raw_key,
        label=body.label,
        permissions=body.permissions,
    )


@router.delete("/integration-api-keys/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_api_key(
    key_id: UUID,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=1, max_length=200),
    principal: Principal = Depends(get_principal),
    service: AuthService = Depends(get_auth_service),
) -> Response:
    del idempotency_key  # Revoke is naturally idempotent for an existing key.
    if not await service.revoke_api_key(principal, key_id):
        raise HTTPException(status_code=404, detail="API key not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
