"""Kill and restart the local Compose worker while checking API availability."""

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
        return httpx.get(url, timeout=3, trust_env=False).status_code == 200
    except httpx.TransportError:
        return False


def worker_running(docker: str) -> bool:
    result = subprocess.run(
        [docker, "compose", "ps", "--format", "json", "worker"],
        capture_output=True,
        text=True,
        check=True,
    )
    return any(json.loads(line).get("State") == "running" for line in result.stdout.splitlines())


def main() -> None:
    docker = shutil.which("docker")
    if docker is None:
        raise SystemExit("Docker CLI is required")
    live = "http://127.0.0.1:8000/health/live"
    ready = "http://127.0.0.1:8000/health/ready"
    if not worker_running(docker) or not healthy(live) or not healthy(ready):
        raise SystemExit("Worker and API must be running before the local drill")
    start = time.perf_counter()
    killed = False
    worker_stopped = False
    api_survived = False
    try:
        subprocess.run([docker, "compose", "kill", "worker"], check=True)
        killed = True
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline and worker_running(docker):
            time.sleep(0.2)
        worker_stopped = not worker_running(docker)
        api_survived = healthy(live) and healthy(ready)
    finally:
        if killed:
            subprocess.run([docker, "compose", "start", "worker"], check=True)
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline and not worker_running(docker):
        time.sleep(0.5)
    worker_restored = worker_running(docker)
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
        "dataset": "0 in-flight tasks; 1 idle worker and 1 API instance",
        "command": subprocess.list2cmdline([sys.executable, str(Path(__file__))]),
        "scope": "Local idle worker SIGKILL/restart; no in-flight task or broker replay measured.",
        "worker_stopped_after_kill": worker_stopped,
        "api_live_and_ready_during_outage": api_survived,
        "worker_running_after_restart": worker_restored,
        "drill_seconds": round(time.perf_counter() - start, 3),
    }
    target = Path("benchmarks/results") / (
        f"{datetime.now(UTC):%Y%m%dT%H%M%SZ}-{git_sha[:8]}-worker-kill.json"
    )
    target.write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")
    print(target)
    if not (worker_stopped and api_survived and worker_restored):
        raise SystemExit("Worker kill drill failed; inspect the result before retrying")


if __name__ == "__main__":
    main()
