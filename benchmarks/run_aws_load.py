"""Run one bounded Locust capacity probe against the AWS demo dashboard.

The target is the public Next.js origin, not the API's private port. Credentials
come from CLOS_LOAD_TENANT_SLUG, CLOS_LOAD_EMAIL and CLOS_LOAD_PASSWORD. The
probe is read-only unless --include-writes is explicitly supplied. Results are
saved even when the load gate fails; --allow-failures is only for exploratory
capacity sweeps and does not turn a failed gate into a passing one.
"""

import argparse
import csv
import hashlib
import json
import os
import platform
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlparse

import httpx

LOCUST = "2.42.1"
CREDENTIAL_VARIABLES = (
    "CLOS_LOAD_TENANT_SLUG",
    "CLOS_LOAD_EMAIL",
    "CLOS_LOAD_PASSWORD",
)


def normalise_host(value: str) -> str:
    """Accept only an HTTP(S) origin because the dashboard is mounted at /."""
    host = value.strip().rstrip("/")
    parsed = urlparse(host)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("host must be an http:// or https:// origin")
    if parsed.username or parsed.password:
        raise ValueError("host must not contain credentials")
    if parsed.path or parsed.query or parsed.fragment:
        raise ValueError("host must not contain a path, query or fragment")
    return host


def credentials() -> dict[str, str]:
    missing = [name for name in CREDENTIAL_VARIABLES if not os.environ.get(name)]
    if missing:
        raise ValueError("Missing environment variables: " + ", ".join(missing))
    return {name: os.environ[name] for name in CREDENTIAL_VARIABLES}


def preflight(host: str, login: dict[str, str]) -> None:
    """Fail before generating load if login or the proxy session is broken."""
    payload = {
        "tenant_slug": login["CLOS_LOAD_TENANT_SLUG"],
        "email": login["CLOS_LOAD_EMAIL"],
        "password": login["CLOS_LOAD_PASSWORD"],
    }
    with httpx.Client(
        base_url=host,
        follow_redirects=False,
        trust_env=False,
        timeout=15,
    ) as client:
        response = client.post("/api/session", json=payload, headers={"Origin": host})
        if response.status_code != 200:
            raise RuntimeError(f"Login preflight returned HTTP {response.status_code}")
        response = client.get("/api/backend/auth/me")
        if response.status_code != 200:
            raise RuntimeError(f"Session preflight returned HTTP {response.status_code}")
        try:
            profile = response.json()
        except ValueError as exc:
            raise RuntimeError("Session preflight returned invalid JSON") from exc
        if not isinstance(profile, dict) or not profile.get("user_id"):
            raise RuntimeError("Session preflight response missing user_id")


def source_digest() -> str:
    root = Path(__file__).resolve().parent.parent
    paths = [
        *(root / "src/clos").rglob("*.py"),
        root / "benchmarks/aws_locustfile.py",
        Path(__file__).resolve(),
        root / "apps/web/app/api/session/route.ts",
        root / "apps/web/app/api/backend/[...path]/route.ts",
        root / "apps/web/lib/cookies.ts",
        root / "apps/web/lib/origin.ts",
        root / "deploy/demo/docker-compose.demo.yml",
        root / "deploy/demo/start.sh",
        root / "infra/terraform/envs/demo/user-data.tftpl",
        root / "uv.lock",
    ]
    digest = hashlib.sha256()
    for path in sorted(set(paths), key=lambda item: item.as_posix()):
        if not path.is_file():
            continue
        digest.update(path.relative_to(root).as_posix().encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def read_rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf8") as stream:
        return [
            {key: str(value or "") for key, value in row.items()} for row in csv.DictReader(stream)
        ]


def number(row: dict[str, str], key: str) -> float:
    try:
        return float(row.get(key, "0"))
    except ValueError:
        return 0.0


def percentile(row: dict[str, str], key: str, fallback: str) -> float:
    value = row.get(key, "")
    if value in {"", "N/A"}:
        return number(row, fallback)
    return number(row, key)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default=os.environ.get("CLOS_LOAD_URL"))
    parser.add_argument("--users", type=int, default=1)
    parser.add_argument("--spawn-rate", type=float, default=1.0)
    parser.add_argument("--seconds", type=int, default=60)
    parser.add_argument("--wait-seconds", type=float, default=2.0)
    parser.add_argument("--request-timeout", type=float, default=15.0)
    parser.add_argument("--max-p95-ms", type=float)
    parser.add_argument("--include-writes", action="store_true")
    parser.add_argument(
        "--allow-failures",
        action="store_true",
        help="Save a failed probe and exit 0 for a sweep; gate_passed remains false",
    )
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if not args.host:
        parser.error("Provide --host or CLOS_LOAD_URL")
    if args.users < 1 or args.spawn_rate <= 0 or args.seconds < 2:
        parser.error("Expected users >= 1, spawn-rate > 0 and seconds >= 2")
    if args.wait_seconds < 0 or args.request_timeout <= 0:
        parser.error("Expected wait-seconds >= 0 and request-timeout > 0")
    if args.max_p95_ms is not None and args.max_p95_ms <= 0:
        parser.error("Expected max-p95-ms > 0")
    try:
        host = normalise_host(args.host)
        login = credentials()
    except ValueError as exc:
        parser.error(str(exc))
    try:
        preflight(host, login)
    except (RuntimeError, httpx.HTTPError) as exc:
        parser.error(f"Preflight failed: {exc}")

    with tempfile.TemporaryDirectory() as directory:
        final_csv = Path(directory) / "requests.csv"
        failures_csv = final_csv.with_name("requests.failures.csv")
        env = {
            **os.environ,
            **login,
            "CLOS_LOAD_WAIT_SECONDS": str(args.wait_seconds),
            "CLOS_LOAD_REQUEST_TIMEOUT": str(args.request_timeout),
            "CLOS_LOAD_INCLUDE_WRITES": "1" if args.include_writes else "0",
            "CLOS_LOAD_FINAL_CSV": str(final_csv),
        }
        command = [
            "uvx",
            "--from",
            f"locust=={LOCUST}",
            "locust",
            "-f",
            "benchmarks/aws_locustfile.py",
            "--headless",
            "--host",
            host,
            "-u",
            str(args.users),
            "-r",
            str(args.spawn_rate),
            "-t",
            f"{args.seconds}s",
            "--only-summary",
        ]
        try:
            load = subprocess.run(
                command,
                env=env,
                timeout=args.seconds + 180,
                check=False,
            )
        except FileNotFoundError as exc:
            raise SystemExit("uvx is required to run the pinned Locust version") from exc
        if not final_csv.is_file() or not failures_csv.is_file():
            raise SystemExit("Locust did not write terminal statistics")
        rows = read_rows(final_csv)
        failure_rows = read_rows(failures_csv)

    total = next((row for row in rows if row.get("Name") == "Aggregated"), None)
    if total is None:
        raise SystemExit("Locust statistics have no Aggregated row")
    request_count = int(number(total, "Request Count"))
    failure_count = int(number(total, "Failure Count"))
    now = datetime.now(UTC)
    sha = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    p95 = percentile(total, "95%", "Median Response Time")
    gate_failed = (
        load.returncode != 0
        or request_count == 0
        or failure_count > 0
        or (args.max_p95_ms is not None and p95 > args.max_p95_ms)
    )
    result = {
        "timestamp": now.isoformat(),
        "git_sha": sha,
        "source_sha256": source_digest(),
        "environment": platform.platform(),
        "processor": platform.processor(),
        "logical_cpus": os.cpu_count(),
        "python": platform.python_version(),
        "locust": LOCUST,
        "host": host,
        "command": subprocess.list2cmdline(
            [sys.executable, "benchmarks/run_aws_load.py", *sys.argv[1:]]
        ),
        "workload": {
            "virtual_users": args.users,
            "spawn_rate_per_second": args.spawn_rate,
            "seconds": args.seconds,
            "wait_seconds": args.wait_seconds,
            "include_writes": args.include_writes,
            "scope": (
                "Authenticated dashboard reads through the Next.js proxy"
                if not args.include_writes
                else "Authenticated dashboard reads plus synthetic run admission"
            ),
            "quota_note": "HTTP 429 is application quota/backpressure, not proof of AWS capacity",
        },
        "rps": number(total, "Requests/s"),
        "p50_ms": percentile(total, "50%", "Median Response Time"),
        "p95_ms": p95,
        "p99_ms": percentile(total, "99%", "Max Response Time"),
        "max_p95_ms": args.max_p95_ms,
        "requests": request_count,
        "failures": failure_count,
        "error_rate": failure_count / request_count if request_count else None,
        "gate_passed": not gate_failed,
        "failure_details": failure_rows,
        "locust_stats": rows,
    }
    target = args.output or Path("benchmarks/results") / (
        f"{now:%Y-%m-%dT%H%M%SZ}-{sha[:8]}-aws.json"
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")
    print(
        f"{target}\nusers={args.users} requests={request_count} "
        f"failures={failure_count} rps={result['rps']:.2f} p95_ms={p95:.0f}"
    )
    if gate_failed and not args.allow_failures:
        raise SystemExit(
            "Load gate failed; inspect the saved JSON and failure_details. "
            "HTTP 429 may be the configured quota rather than infrastructure failure."
        )
    if gate_failed:
        print("Warning: gate_passed=false; this was an exploratory failed probe.")


if __name__ == "__main__":
    main()
