"""Stop local Compose Qdrant, verify API survival, and restore the index service."""

import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import httpx


def healthy(url: str) -> bool:
    try:
        return httpx.get(url, timeout=2, trust_env=False).status_code == 200
    except httpx.TransportError:
        return False


def main() -> None:
    docker = shutil.which("docker")
    if docker is None:
        raise SystemExit("Docker CLI is required")
    qdrant = "http://127.0.0.1:6333/"
    live = "http://127.0.0.1:8000/health/live"
    ready = "http://127.0.0.1:8000/health/ready"
    if not all(healthy(url) for url in (qdrant, live, ready)):
        raise SystemExit("Qdrant and API must be healthy before the drill")
    start = time.perf_counter()
    stopped = False
    unavailable = False
    api_survived = False
    try:
        stopped = True
        subprocess.run([docker, "compose", "stop", "qdrant"], check=True)
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline and healthy(qdrant):
            time.sleep(0.2)
        unavailable = not healthy(qdrant)
        api_survived = healthy(live) and healthy(ready)
    finally:
        if stopped:
            subprocess.run([docker, "compose", "up", "-d", "--no-deps", "qdrant"], check=True)
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline and not healthy(qdrant):
        time.sleep(0.5)
    restored = healthy(qdrant)
    git_sha = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    docker_version = subprocess.check_output(
        [docker, "version", "--format", "{{.Server.Version}}"], text=True
    ).strip()
    compose_version = subprocess.check_output(
        [docker, "compose", "version", "--short"], text=True
    ).strip()
    result = {
        "date": datetime.now(UTC).isoformat(),
        "git_sha": git_sha,
        "source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "environment": platform.platform(),
        "processor": platform.processor(),
        "logical_cpus": os.cpu_count(),
        "python": platform.python_version(),
        "docker": docker_version,
        "docker_compose": compose_version,
        "dataset": "0 search requests; 1 Qdrant instance and 1 API instance",
        "command": subprocess.list2cmdline([sys.executable, str(Path(__file__)), *sys.argv[1:]]),
        "scope": (
            "Local Qdrant stop/restart; API live and PostgreSQL readiness only. No search workload."
        ),
        "qdrant_unavailable_during_stop": unavailable,
        "api_live_and_ready_during_outage": api_survived,
        "qdrant_restored": restored,
        "drill_seconds": round(time.perf_counter() - start, 3),
    }
    target = Path("benchmarks/results") / (
        f"{datetime.now(UTC):%Y%m%dT%H%M%SZ}-{git_sha[:8]}-qdrant-outage.json"
    )
    target.write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")
    print(target)
    if not (unavailable and api_survived and restored):
        raise SystemExit("Qdrant outage drill failed; inspect the result before retrying")


if __name__ == "__main__":
    main()
