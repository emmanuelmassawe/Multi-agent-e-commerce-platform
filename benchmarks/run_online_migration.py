"""Apply the additive Alembic migration while authenticated dashboard reads continue."""

import asyncio
import hashlib
import json
import os
import platform
import subprocess
import sys
import threading
import time
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

import httpx
from sqlalchemy import delete, text

from clos.adapters.db.models import Tenant, User
from clos.adapters.db.session import make_session_factory, tenant_session
from clos.adapters.security.crypto import JwtTokenIssuer
from clos.domain.identity import Role


async def fixture(database_url: str, tenant: UUID, user: UUID, *, cleanup: bool) -> None:
    sessions = make_session_factory(database_url)
    try:
        if cleanup:
            async with sessions.begin() as db:
                await db.execute(delete(Tenant).where(Tenant.id == tenant))
            return
        async with sessions.begin() as db:
            db.add(Tenant(id=tenant, slug=tenant.hex, name="Migration drill"))
        async with tenant_session(sessions, tenant) as db:
            db.add(
                User(
                    id=user,
                    tenant_id=tenant,
                    email="migration@example.invalid",
                    full_name="Synthetic migration actor",
                    password_hash="unused",
                    role="owner",
                )
            )
    finally:
        await sessions.kw["bind"].dispose()


async def schema_state(admin_url: str) -> tuple[str, bool | None, str]:
    sessions = make_session_factory(admin_url)
    try:
        async with sessions() as db:
            revision = str(await db.scalar(text("SELECT version_num FROM alembic_version")))
            valid = await db.scalar(
                text(
                    "SELECT i.indisvalid FROM pg_index i "
                    "JOIN pg_class c ON c.oid = i.indexrelid "
                    "WHERE c.relname = 'ix_agent_runs_tenant_status'"
                )
            )
            postgres = str(await db.scalar(text("SHOW server_version")))
            return revision, valid, postgres
    finally:
        await sessions.kw["bind"].dispose()


def main() -> None:
    app_url = os.environ["DATABASE_URL"]
    admin_url = os.environ["DATABASE_ADMIN_URL"]
    secret = os.environ["AUTH_JWT_SECRET"]
    base_url = os.getenv("API_BASE_URL", "http://127.0.0.1:8000")
    initial, _, postgres = asyncio.run(schema_state(admin_url))
    if initial != "0005_async_delivery":
        raise SystemExit(f"Expected migration 0005 before rehearsal, found {initial}")
    tenant, user = uuid4(), uuid4()
    asyncio.run(fixture(app_url, tenant, user, cleanup=False))
    token = JwtTokenIssuer(secret).create_access_token(
        user_id=user, tenant_id=tenant, role=Role.OWNER, expires_in_seconds=600
    )
    observations: list[tuple[float, int | str]] = []
    stop = threading.Event()

    def poll() -> None:
        with httpx.Client(
            base_url=base_url,
            headers={"Authorization": f"Bearer {token}"},
            trust_env=False,
            timeout=5,
        ) as client:
            while not stop.is_set():
                try:
                    response = client.get("/v1/dashboard/overview")
                    observations.append((time.perf_counter(), response.status_code))
                except httpx.HTTPError as exc:
                    observations.append((time.perf_counter(), type(exc).__name__))
                stop.wait(0.1)

    reader = threading.Thread(target=poll, daemon=True)
    reader.start()
    try:
        time.sleep(1)
        migration_start = time.perf_counter()
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            env={**os.environ, "DATABASE_ADMIN_URL": admin_url},
            capture_output=True,
            text=True,
            check=True,
            timeout=120,
        )
        migration_end = time.perf_counter()
        time.sleep(1)
    finally:
        stop.set()
        reader.join(timeout=10)
        asyncio.run(fixture(app_url, tenant, user, cleanup=True))
    final, valid, _ = asyncio.run(schema_state(admin_url))
    statuses = [value for _, value in observations]
    during = [
        value for instant, value in observations if migration_start <= instant <= migration_end
    ]
    git_sha = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    sources = [Path(__file__), Path("migrations/versions/0006_online_run_status_index.py")]
    report = {
        "date": datetime.now(UTC).isoformat(),
        "git_sha": git_sha,
        "source_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sources},
        "environment": platform.platform(),
        "processor": platform.processor(),
        "logical_cpus": os.cpu_count(),
        "python": platform.python_version(),
        "postgres": postgres,
        "command": subprocess.list2cmdline([sys.executable, str(Path(__file__))]),
        "scope": "Local live API reads during an additive concurrent index migration.",
        "before_revision": initial,
        "after_revision": final,
        "index_valid": valid,
        "migration_seconds": round(migration_end - migration_start, 3),
        "dashboard_reads": len(statuses),
        "dashboard_reads_during_migration": len(during),
        "failed_reads": sum(status != 200 for status in statuses),
    }
    path = Path("benchmarks/results") / (
        f"{datetime.now(UTC):%Y%m%dT%H%M%SZ}-{git_sha[:8]}-online-migration.json"
    )
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    print(path)
    if final != "0006_online_run_status_index" or valid is not True:
        raise SystemExit("Migration did not produce a valid index")
    if len(statuses) < 2 or not during or any(status != 200 for status in statuses):
        raise SystemExit("Dashboard reads failed during the migration drill")


if __name__ == "__main__":
    main()
