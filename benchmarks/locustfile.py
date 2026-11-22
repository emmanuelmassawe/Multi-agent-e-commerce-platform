"""Synthetic authenticated run admission workload. Invoked by run_api_load.py."""

import csv
import os
from pathlib import Path
from uuid import uuid4

from locust import HttpUser, events, task  # type: ignore[import-not-found]
from locust.env import Environment  # type: ignore[import-not-found]
from locust.stats import PERCENTILES_TO_REPORT, StatsCSV  # type: ignore[import-not-found]


@events.test_stop.add_listener  # type: ignore[untyped-decorator]
def save_completed_stats(environment: Environment, **_: object) -> None:
    path = os.environ.get("CLOS_BENCH_FINAL_CSV")
    if path:
        with Path(path).open("w", newline="", encoding="utf8") as stream:
            StatsCSV(environment, PERCENTILES_TO_REPORT).requests_csv(csv.writer(stream))


class Merchant(HttpUser):  # type: ignore[misc]
    @task  # type: ignore[untyped-decorator]
    def submit(self) -> None:
        with self.client.post(
            "/v1/runs",
            headers={
                "Authorization": "Bearer " + os.environ["CLOS_BENCH_TOKEN"],
                "Idempotency-Key": str(uuid4()),
            },
            json={"message": "Check synthetic inventory"},
            catch_response=True,
        ) as response:
            if response.status_code != 202 or not response.json().get("run_id"):
                response.failure(f"Expected accepted run, received {response.status_code}")
