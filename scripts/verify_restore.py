"""Verify a logical PostgreSQL backup by restoring into a disposable database."""

import argparse
import json
import os
import platform
import re
import shutil
import subprocess
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from uuid import uuid4


def command(*args: str, input_file: Path | None = None) -> str:
    if input_file is None:
        return subprocess.check_output(args, text=True).strip()
    with input_file.open("rb") as stream:
        return subprocess.check_output(args, stdin=stream, text=True).strip()


def database_state(docker: str, container: str, database: str) -> tuple[int, int, str]:
    query = (
        "SELECT (SELECT count(*) FROM information_schema.tables "
        "WHERE table_schema = 'public'), "
        "(SELECT count(*) FROM tenants), "
        "(SELECT version_num FROM alembic_version)"
    )
    result = command(
        docker,
        "exec",
        container,
        "psql",
        "-X",
        "-A",
        "-t",
        "-F",
        "|",
        "-U",
        "clos",
        "-d",
        database,
        "-c",
        query,
    )
    tables, tenants, migration = result.split("|")
    return int(tables), int(tenants), migration


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-db", default="clos")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,47}", args.source_db):
        parser.error("Source database name must use lowercase letters, digits and underscores")
    docker = shutil.which("docker")
    if docker is None:
        parser.error("Docker CLI is required")
    container = command(docker, "compose", "ps", "-q", "postgres")
    if not container:
        parser.error("Compose PostgreSQL container is not running")
    target = "clos_restore_" + uuid4().hex[:12]
    started = perf_counter()
    source = database_state(docker, container, args.source_db)
    if source[0] < 1:
        raise RuntimeError("Source database has no public tables")
    created = False
    with tempfile.TemporaryDirectory(prefix="clos-restore-") as directory:
        dump = Path(directory) / "backup.dump"
        try:
            with dump.open("wb") as stream:
                subprocess.run(
                    [
                        docker,
                        "exec",
                        container,
                        "pg_dump",
                        "-Fc",
                        "-U",
                        "clos",
                        "-d",
                        args.source_db,
                    ],
                    stdout=stream,
                    check=True,
                )
            if dump.stat().st_size == 0:
                raise RuntimeError("PostgreSQL backup is empty")
            command(docker, "exec", container, "createdb", "-U", "clos", target)
            created = True
            command(
                docker,
                "exec",
                "-i",
                container,
                "pg_restore",
                "--exit-on-error",
                "-U",
                "clos",
                "-d",
                target,
                input_file=dump,
            )
            restored = database_state(docker, container, target)
            if restored != source:
                raise RuntimeError(f"Restore mismatch: source={source}, restored={restored}")
            git_sha = command("git", "rev-parse", "HEAD")
            result = {
                "date": datetime.now(UTC).isoformat(),
                "git_sha": git_sha,
                "environment": platform.platform(),
                "processor": platform.processor(),
                "logical_cpus": os.cpu_count(),
                "postgres": command(
                    docker,
                    "exec",
                    container,
                    "psql",
                    "-X",
                    "-A",
                    "-t",
                    "-U",
                    "clos",
                    "-d",
                    args.source_db,
                    "-c",
                    "SHOW server_version",
                ),
                "command": f"python scripts/verify_restore.py --source-db {args.source_db}",
                "scope": "Logical backup and isolated restore; not a PITR or failover measurement.",
                "public_tables": source[0],
                "tenants": source[1],
                "migration": source[2],
                "dump_bytes": dump.stat().st_size,
                "restore_drill_seconds": round(perf_counter() - started, 3),
                "verified": True,
            }
            output = Path("benchmarks/results") / (
                f"{datetime.now(UTC):%Y%m%dT%H%M%SZ}-{git_sha[:8]}-restore.json"
            )
            output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")
            print(output)
        finally:
            if created:
                command(
                    docker,
                    "exec",
                    container,
                    "dropdb",
                    "--if-exists",
                    "--force",
                    "-U",
                    "clos",
                    target,
                )


if __name__ == "__main__":
    main()
