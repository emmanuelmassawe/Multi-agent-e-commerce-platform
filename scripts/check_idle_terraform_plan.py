"""Reject Terraform plans outside the approved bootstrap or idle dev scope."""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

REGION = "eu-north-1"
BOOTSTRAP_COUNTS = {
    "aws_budgets_budget": 1,
    "aws_cloudtrail": 1,
    "aws_kms_alias": 1,
    "aws_kms_key": 1,
    "aws_s3_bucket": 2,
    "aws_s3_bucket_lifecycle_configuration": 2,
    "aws_s3_bucket_ownership_controls": 2,
    "aws_s3_bucket_policy": 2,
    "aws_s3_bucket_public_access_block": 2,
    "aws_s3_bucket_server_side_encryption_configuration": 2,
    "aws_s3_bucket_versioning": 2,
}
DEV_COUNTS = {
    "aws_cloudwatch_log_group": 1,
    "aws_default_security_group": 1,
    "aws_ecr_lifecycle_policy": 2,
    "aws_ecr_repository": 2,
    "aws_ecs_cluster": 1,
    "aws_ecs_cluster_capacity_providers": 1,
    "aws_flow_log": 1,
    "aws_iam_role": 1,
    "aws_iam_role_policy": 1,
    "aws_internet_gateway": 1,
    "aws_kms_alias": 1,
    "aws_kms_key": 2,
    "aws_route": 1,
    "aws_route_table": 7,
    "aws_route_table_association": 9,
    "aws_s3_bucket": 3,
    "aws_s3_bucket_lifecycle_configuration": 3,
    "aws_s3_bucket_ownership_controls": 3,
    "aws_s3_bucket_policy": 3,
    "aws_s3_bucket_public_access_block": 3,
    "aws_s3_bucket_server_side_encryption_configuration": 3,
    "aws_s3_bucket_versioning": 3,
    "aws_subnet": 9,
    "aws_vpc": 1,
    "aws_vpc_endpoint": 1,
}


def check_plan(plan: dict[str, Any], scope: str, account: str, alert_email: str) -> int:
    """Check the planned additions, returning their count without printing values."""
    if plan.get("variables", {}).get("aws_region", {}).get("value") != REGION:
        raise ValueError("plan region differs from approved eu-north-1")
    changes = plan.get("resource_changes")
    if not isinstance(changes, list):
        raise ValueError("resource changes are missing")
    expected_counts = BOOTSTRAP_COUNTS if scope == "bootstrap" else DEV_COUNTS
    created: list[dict[str, Any]] = []
    for change in changes:
        if not isinstance(change, dict):
            raise ValueError("invalid resource change")
        if change.get("mode") == "data":
            if change.get("change", {}).get("actions") != ["read"]:
                raise ValueError("unexpected data-source action")
            continue
        if change.get("mode") != "managed":
            raise ValueError("unexpected resource mode")
        if change.get("change", {}).get("actions") != ["create"]:
            raise ValueError("plan contains a non-create action")
        if change.get("type") not in expected_counts:
            raise ValueError("plan contains a resource type outside approved scope")
        created.append(change)
    if Counter(item["type"] for item in created) != expected_counts:
        raise ValueError("resource counts differ from the approved plan shape")
    if scope == "bootstrap":
        budgets = [item for item in created if item["type"] == "aws_budgets_budget"]
        if len(budgets) != 1:
            raise ValueError("expected one account budget")
        budget = budgets[0]["change"]["after"]
        notifications = budget.get("notification", [])
        if (
            budget.get("name") != "clos-monthly-account-cost"
            or str(budget.get("limit_amount")) != "20"
            or not isinstance(notifications, list)
            or {str(item.get("threshold")) for item in notifications} != {"80", "100"}
            or any(
                item.get("subscriber_email_addresses") != [alert_email] for item in notifications
            )
        ):
            raise ValueError("USD 20 budget or 80/100 percent email alerts are missing")
        buckets = {
            item["change"]["after"].get("bucket")
            for item in created
            if item["type"] == "aws_s3_bucket"
        }
        if buckets != {
            f"clos-tfstate-{account}-{REGION}",
            f"clos-cloudtrail-{account}-{REGION}",
        }:
            raise ValueError("bootstrap bucket names do not match account and region")
        trails = [item for item in created if item["type"] == "aws_cloudtrail"]
        if len(trails) != 1 or trails[0]["change"]["after"].get("name") != (
            "clos-terraform-state-data"
        ):
            raise ValueError("state data-event trail is missing")
    else:
        endpoints = [item for item in created if item["type"] == "aws_vpc_endpoint"]
        if (
            len(endpoints) != 1
            or endpoints[0]["change"]["after"].get("vpc_endpoint_type") != "Gateway"
        ):
            raise ValueError("dev must contain only the S3 gateway endpoint")
        dev_buckets = {
            item["change"]["after"].get("bucket")
            for item in created
            if item["type"] == "aws_s3_bucket"
        }
        if dev_buckets != {
            f"clos-dev-{account}-{REGION}-{purpose}"
            for purpose in ("documents", "reports", "backups")
        }:
            raise ValueError("dev bucket names do not match account and region")
    return len(created)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scope", choices=("bootstrap", "dev"))
    parser.add_argument("plan", type=Path)
    parser.add_argument("--account", required=True)
    parser.add_argument("--alert-email", default="")
    args = parser.parse_args()
    try:
        plan = json.loads(args.plan.read_text(encoding="utf-8"))
        count = check_plan(plan, args.scope, args.account, args.alert_email)
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        print(f"Plan rejected: {exc}", file=sys.stderr)
        return 2
    print(f"Approved {args.scope} plan shape: {count} additions, no updates or deletes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
