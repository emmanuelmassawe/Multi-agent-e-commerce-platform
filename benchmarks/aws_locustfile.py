"""Locust workload for the authenticated seven-day AWS dashboard.

The default workload is read-only and goes through the Next.js proxy on port
80. Set CLOS_LOAD_INCLUDE_WRITES=1 only for a disposable demo when run
admission and queue load are explicitly wanted. Credentials are read from
CLOS_LOAD_TENANT_SLUG, CLOS_LOAD_EMAIL and CLOS_LOAD_PASSWORD; never commit
them. CLOS_LOAD_WAIT_SECONDS controls the pause between tasks (default 2).
"""

import csv
import os
from pathlib import Path
from uuid import uuid4

from locust import HttpUser, constant, events, task  # type: ignore[import-not-found]
from locust.env import Environment  # type: ignore[import-not-found]
from locust.stats import PERCENTILES_TO_REPORT, StatsCSV  # type: ignore[import-not-found]

WAIT_SECONDS = float(os.environ.get("CLOS_LOAD_WAIT_SECONDS", "2"))
REQUEST_TIMEOUT = float(os.environ.get("CLOS_LOAD_REQUEST_TIMEOUT", "15"))
INCLUDE_WRITES = os.environ.get("CLOS_LOAD_INCLUDE_WRITES", "").strip().lower() in {
    "1",
    "true",
    "yes",
    "on",
}
if WAIT_SECONDS < 0 or REQUEST_TIMEOUT <= 0:
    raise ValueError("CLOS_LOAD_WAIT_SECONDS must be >= 0 and timeout must be > 0")


@events.test_stop.add_listener  # type: ignore[untyped-decorator]
def save_completed_stats(environment: Environment, **_: object) -> None:
    """Write terminal request and failure statistics for the runner."""
    path = os.environ.get("CLOS_LOAD_FINAL_CSV")
    if not path:
        return
    requests_path = Path(path)
    requests_path.parent.mkdir(parents=True, exist_ok=True)
    failures_path = requests_path.with_name(f"{requests_path.stem}.failures{requests_path.suffix}")
    with requests_path.open("w", newline="", encoding="utf8") as stream:
        StatsCSV(environment, PERCENTILES_TO_REPORT).requests_csv(csv.writer(stream))
    with failures_path.open("w", newline="", encoding="utf8") as stream:
        StatsCSV(environment, PERCENTILES_TO_REPORT).failures_csv(csv.writer(stream))


class AwsDashboardUser(HttpUser):  # type: ignore[misc]
    """One browser-like session; Locust gives each user its own cookie jar."""

    wait_time = constant(WAIT_SECONDS)
    authenticated = False

    def _origin_headers(self) -> dict[str, str]:
        if not self.host:
            return {}
        return {"Origin": self.host.rstrip("/")}

    def on_start(self) -> None:
        self.authenticated = False
        credentials = {
            "tenant_slug": os.environ["CLOS_LOAD_TENANT_SLUG"],
            "email": os.environ["CLOS_LOAD_EMAIL"],
            "password": os.environ["CLOS_LOAD_PASSWORD"],
        }
        with self.client.post(
            "/api/session",
            json=credentials,
            headers=self._origin_headers(),
            name="login",
            catch_response=True,
            timeout=REQUEST_TIMEOUT,
        ) as response:
            if response.status_code != 200:
                response.failure(f"Login returned HTTP {response.status_code}")
                return
            response.success()
        self.authenticated = True

    def _get(self, path: str, name: str, required_key: str) -> None:
        if not self.authenticated:
            return
        with self.client.get(
            path,
            name=name,
            catch_response=True,
            timeout=REQUEST_TIMEOUT,
        ) as response:
            if response.status_code == 429:
                response.failure("HTTP 429: request quota exhausted")
                return
            if response.status_code != 200:
                response.failure(f"Unexpected HTTP {response.status_code}")
                return
            try:
                payload = response.json()
            except ValueError:
                response.failure("Response was not valid JSON")
                return
            if not isinstance(payload, dict) or required_key not in payload:
                response.failure(f"Response missing {required_key}")
                return
            response.success()

    @task(2)  # type: ignore[untyped-decorator]
    def current_user(self) -> None:
        self._get("/api/backend/auth/me", "auth/me", "user_id")

    @task(4)  # type: ignore[untyped-decorator]
    def overview(self) -> None:
        self._get("/api/backend/dashboard/overview", "dashboard overview", "active_runs")

    @task(3)  # type: ignore[untyped-decorator]
    def shipments(self) -> None:
        self._get("/api/backend/shipments?limit=20", "shipments", "items")

    @task(2)  # type: ignore[untyped-decorator]
    def inventory(self) -> None:
        self._get("/api/backend/inventory/alerts?limit=20", "inventory alerts", "items")

    @task(2)  # type: ignore[untyped-decorator]
    def pricing(self) -> None:
        self._get(
            "/api/backend/pricing/recommendations?limit=20",
            "pricing recommendations",
            "items",
        )

    @task(2)  # type: ignore[untyped-decorator]
    def conversations(self) -> None:
        self._get("/api/backend/conversations?limit=20", "conversations", "items")

    @task(1)  # type: ignore[untyped-decorator]
    def settings(self) -> None:
        self._get("/api/backend/settings", "settings", "kill_switch_active")

    @task(1)  # type: ignore[untyped-decorator]
    def approvals(self) -> None:
        self._get("/api/backend/approvals?status=pending&limit=20", "approvals", "items")

    @task  # type: ignore[untyped-decorator]
    def submit_run(self) -> None:
        """Opt-in run admission; each call has a unique idempotency key."""
        if not self.authenticated:
            return
        headers = {
            **self._origin_headers(),
            "Idempotency-Key": str(uuid4()),
        }
        with self.client.post(
            "/api/backend/runs",
            json={"message": "Synthetic AWS capacity probe"},
            headers=headers,
            name="submit run",
            catch_response=True,
            timeout=REQUEST_TIMEOUT,
        ) as response:
            if response.status_code == 429:
                response.failure("HTTP 429: request quota exhausted")
                return
            if response.status_code != 202:
                response.failure(f"Run admission returned HTTP {response.status_code}")
                return
            try:
                payload = response.json()
            except ValueError:
                response.failure("Run admission response was not valid JSON")
                return
            if not isinstance(payload, dict) or not payload.get("run_id"):
                response.failure("Run admission response missing run_id")
                return
            response.success()


# Keep the default workload strictly read-only. The write task is registered
# only when the operator explicitly opts in through the environment.
if not INCLUDE_WRITES:
    AwsDashboardUser.tasks = [
        item for item in AwsDashboardUser.tasks if item != AwsDashboardUser.submit_run
    ]
