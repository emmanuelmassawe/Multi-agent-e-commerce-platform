"""Terraform apply preflight rejects changes outside the approved idle scope."""

from copy import deepcopy
from typing import Any

import pytest
from scripts.check_idle_terraform_plan import BOOTSTRAP_COUNTS, DEV_COUNTS, check_plan

ACCOUNT = "151620905426"
EMAIL = "alerts@example.com"


def plan_for(scope: str) -> dict[str, Any]:
    """Build a synthetic plan with the expected resource shape."""
    counts = BOOTSTRAP_COUNTS if scope == "bootstrap" else DEV_COUNTS
    changes: list[dict[str, Any]] = []
    bucket_purposes = iter(("documents", "reports", "backups"))
    for resource_type, count in counts.items():
        for _ in range(count):
            after: dict[str, Any] = {}
            if resource_type == "aws_s3_bucket":
                if scope == "bootstrap":
                    suffix = (
                        "tfstate"
                        if not any(c["type"] == "aws_s3_bucket" for c in changes)
                        else "cloudtrail"
                    )
                    after["bucket"] = f"clos-{suffix}-{ACCOUNT}-eu-north-1"
                else:
                    after["bucket"] = f"clos-dev-{ACCOUNT}-eu-north-1-{next(bucket_purposes)}"
            if resource_type == "aws_vpc_endpoint":
                after["vpc_endpoint_type"] = "Gateway"
            if resource_type == "aws_budgets_budget":
                after.update(
                    name="clos-monthly-account-cost",
                    limit_amount="20",
                    notification=[
                        {"threshold": value, "subscriber_email_addresses": [EMAIL]}
                        for value in (80, 100)
                    ],
                )
            if resource_type == "aws_cloudtrail":
                after["name"] = "clos-terraform-state-data"
            changes.append(
                {
                    "mode": "managed",
                    "type": resource_type,
                    "change": {"actions": ["create"], "after": after},
                }
            )
    return {
        "variables": {"aws_region": {"value": "eu-north-1"}},
        "resource_changes": changes,
    }


@pytest.mark.parametrize("scope,expected", [("bootstrap", 18), ("dev", 64)])
def test_accepts_only_expected_plan_shape(scope: str, expected: int) -> None:
    assert check_plan(plan_for(scope), scope, ACCOUNT, EMAIL) == expected


def test_rejects_missing_budget_alerts() -> None:
    plan = plan_for("bootstrap")
    budget = next(c for c in plan["resource_changes"] if c["type"] == "aws_budgets_budget")
    budget["change"]["after"]["notification"] = []

    with pytest.raises(ValueError, match="email alerts"):
        check_plan(plan, "bootstrap", ACCOUNT, EMAIL)


def test_rejects_non_create_and_extra_costly_resource() -> None:
    plan = plan_for("dev")
    replacement = deepcopy(plan)
    replacement["resource_changes"][0]["change"]["actions"] = ["delete", "create"]
    with pytest.raises(ValueError, match="non-create"):
        check_plan(replacement, "dev", ACCOUNT, EMAIL)

    plan["resource_changes"].append(
        {"mode": "managed", "type": "aws_nat_gateway", "change": {"actions": ["create"]}}
    )
    with pytest.raises(ValueError, match="outside approved scope"):
        check_plan(plan, "dev", ACCOUNT, EMAIL)


def test_rejects_interface_endpoint_and_wrong_account_bucket() -> None:
    plan = plan_for("dev")
    endpoint = next(c for c in plan["resource_changes"] if c["type"] == "aws_vpc_endpoint")
    endpoint["change"]["after"]["vpc_endpoint_type"] = "Interface"
    with pytest.raises(ValueError, match="gateway endpoint"):
        check_plan(plan, "dev", ACCOUNT, EMAIL)

    plan = plan_for("dev")
    with pytest.raises(ValueError, match="bucket names"):
        check_plan(plan, "dev", "000000000000", EMAIL)
