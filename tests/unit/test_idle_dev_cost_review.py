"""The deployment cost review accepts only the priced idle-dev scenario."""

import json
from collections import Counter
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from scripts.check_idle_dev_cost_review import REVIEWED_DEV_UNSUPPORTED, reviewed_total
from scripts.check_idle_terraform_plan import BOOTSTRAP_COUNTS, DEV_COUNTS


def component(name: str, quantity: str, cost: str) -> dict[str, str]:
    return {"name": name, "quantity": quantity, "total_monthly_cost": cost}


def s3_components() -> list[dict[str, str]]:
    return [
        component("Storage", "1", "0.023"),
        component("PUT, COPY, POST, LIST requests", "10", "0.05"),
        component("GET, SELECT, and all other requests", "10", "0.004"),
    ]


def report_for(scope: str) -> dict[str, Any]:
    """Make a priced synthetic report with the same relevant resource shape."""
    if scope == "bootstrap":
        counts = Counter(BOOTSTRAP_COUNTS)
    elif scope == "dev":
        counts = Counter(DEV_COUNTS | {"aws_data_transfer": 4})
    else:
        counts = Counter({"aws_secretsmanager_secret": 1})
    resources: list[dict[str, Any]] = []
    s3_names = iter(("documents", "reports", "backups"))
    ecr_names = iter(("api", "web"))
    for resource_type, count in counts.items():
        for index in range(count):
            supported = not (
                scope == "dev"
                and resource_type in REVIEWED_DEV_UNSUPPORTED
                and (resource_type != "aws_data_transfer" or index > 0)
            )
            name = f"{resource_type}.{index}"
            parts = [component("Other", "0", "0")]
            nested: list[dict[str, Any]] = []
            if scope == "bootstrap":
                if resource_type == "aws_s3_bucket":
                    name = f"aws_s3_bucket.{('state', 'audit')[index]}"
                    nested = [{"name": "Standard", "cost_components": s3_components()}]
                elif resource_type == "aws_cloudtrail":
                    name = "aws_cloudtrail.state_data"
                    parts = [component("Data events", "0.1", "0.01")]
                elif resource_type == "aws_kms_key":
                    parts = [component("Customer master key", "1", "1")]
            elif scope == "dev":
                if resource_type == "aws_s3_bucket":
                    purpose = next(s3_names)
                    name = f'module.foundation.module.s3.aws_s3_bucket.storage["{purpose}"]'
                    nested = [{"name": "Standard", "cost_components": s3_components()}]
                elif resource_type == "aws_ecr_repository":
                    service = next(ecr_names)
                    name = f'module.foundation.module.ecr.aws_ecr_repository.runtime["{service}"]'
                    parts = [component("Storage", "1", "0.1")]
                elif resource_type == "aws_cloudwatch_log_group":
                    name = "module.foundation.module.network.aws_cloudwatch_log_group.flow_logs"
                    parts = [
                        component("Data ingested", "1", "0.54"),
                        component("Archival Storage", "1", "0.028"),
                    ]
                elif resource_type == "aws_data_transfer":
                    name = "aws_data_transfer.eu_north_1"
                    parts = [
                        component("Intra-region data transfer", "2", "0.02"),
                        component("Outbound data transfer to Internet (first 10TB)", "1", "0.09"),
                        component("Outbound data transfer to other regions", "1", "0.02"),
                    ]
                elif resource_type == "aws_kms_key":
                    parts = [component("Customer master key", "1", "1")]
            else:
                name = "aws_secretsmanager_secret.existing_cost_only"
                parts = [component("Secret", "1", "0.4")]
            resources.append(
                {
                    "type": resource_type,
                    "name": name,
                    "is_supported": supported,
                    "is_free": False,
                    "cost_components": parts if supported else None,
                    "subresources": nested if supported else None,
                }
            )
    total = {"bootstrap": "1.164", "dev": "3.129", "secret": "0.4"}[scope]
    return {
        "currency": "USD",
        "projects": [{"resources": resources, "diagnostics": []}],
        "summary": {"resources": len(resources), "total_monthly_cost": total},
    }


def write_reports(tmp_path: Path) -> tuple[Path, Path, Path]:
    paths = (
        tmp_path / "bootstrap.json",
        tmp_path / "dev.json",
        tmp_path / "secret.json",
    )
    for scope, path in zip(("bootstrap", "dev", "secret"), paths, strict=True):
        path.write_text(json.dumps(report_for(scope)), encoding="utf-8")
    return paths


def test_accepts_reviewed_scenario(tmp_path: Path) -> None:
    assert reviewed_total(*write_reports(tmp_path)) == Decimal("4.693")


def test_rejects_changed_usage_or_unsupported_resource(tmp_path: Path) -> None:
    paths = write_reports(tmp_path)
    dev = json.loads(paths[1].read_text(encoding="utf-8"))
    s3 = next(item for item in dev["projects"][0]["resources"] if item["type"] == "aws_s3_bucket")
    s3["subresources"][0]["cost_components"][0]["quantity"] = "0"
    paths[1].write_text(json.dumps(dev), encoding="utf-8")
    with pytest.raises(ValueError, match="unexpected Storage usage"):
        reviewed_total(*paths)

    dev = report_for("dev")
    unsupported = next(item for item in dev["projects"][0]["resources"] if not item["is_supported"])
    unsupported["type"] = "aws_nat_gateway"
    paths[1].write_text(json.dumps(dev), encoding="utf-8")
    with pytest.raises(ValueError, match="resource types differ"):
        reviewed_total(*paths)


def test_rejects_subtotal_without_matching_components(tmp_path: Path) -> None:
    paths = write_reports(tmp_path)
    bootstrap = json.loads(paths[0].read_text(encoding="utf-8"))
    bootstrap["summary"]["total_monthly_cost"] = "0"
    paths[0].write_text(json.dumps(bootstrap), encoding="utf-8")
    with pytest.raises(ValueError, match="subtotal differs"):
        reviewed_total(*paths)
