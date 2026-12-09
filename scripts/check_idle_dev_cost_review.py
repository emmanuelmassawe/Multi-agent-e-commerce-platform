"""Review the exact idle-dev Infracost scenario before a USD 20 apply decision."""

import argparse
import json
import sys
from collections import Counter
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from scripts.check_idle_terraform_plan import BOOTSTRAP_COUNTS, DEV_COUNTS
from scripts.check_infracost_budget import MONTHLY_BUDGET_USD, has_price_breakdown

REVIEWED_DEV_UNSUPPORTED = Counter(
    {
        "aws_subnet": 9,
        "aws_vpc": 1,
        "aws_ecr_lifecycle_policy": 2,
        "aws_ecs_cluster_capacity_providers": 1,
        "aws_data_transfer": 3,
    }
)
S3_COMPONENTS = {
    "Storage": Decimal("1"),
    "PUT, COPY, POST, LIST requests": Decimal("10"),
    "GET, SELECT, and all other requests": Decimal("10"),
}


def load_resources(path: Path, count: int) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Read one report and require a matching resource inventory."""
    try:
        report: dict[str, Any] = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"{path}: cannot read report") from exc
    projects = report.get("projects")
    if report.get("currency") != "USD" or not isinstance(projects, list) or len(projects) != 1:
        raise ValueError(f"{path}: expected one USD project")
    project = projects[0]
    resources = project.get("resources")
    summary = report.get("summary")
    if not isinstance(resources, list) or len(resources) != count or not isinstance(summary, dict):
        raise ValueError(f"{path}: resource inventory differs from reviewed scope")
    if summary.get("resources") != count or any(
        item.get("severity") == "critical" for item in project.get("diagnostics", [])
    ):
        raise ValueError(f"{path}: incomplete scan")
    return report, resources


def quantity(resource: dict[str, Any], component_name: str) -> Decimal:
    """Find a cost component in a resource or nested S3 storage class."""
    for component in resource.get("cost_components") or []:
        if component.get("name") == component_name:
            try:
                return Decimal(str(component["quantity"]))
            except (KeyError, InvalidOperation) as exc:
                raise ValueError("invalid usage quantity") from exc
    for child in resource.get("subresources") or []:
        try:
            return quantity(child, component_name)
        except LookupError:
            continue
    raise LookupError(component_name)


def require_quantities(
    resources: list[dict[str, Any]], name: str, expected: dict[str, Decimal]
) -> None:
    matches = [item for item in resources if item.get("name") == name and item.get("is_supported")]
    if len(matches) != 1:
        raise ValueError(f"missing supported priced resource: {name}")
    for component, amount in expected.items():
        try:
            actual = quantity(matches[0], component)
        except LookupError as exc:
            raise ValueError(f"missing {component} usage for {name}") from exc
        if actual != amount:
            raise ValueError(f"unexpected {component} usage for {name}")


def monthly_cost(report: dict[str, Any]) -> Decimal:
    try:
        value = Decimal(str(report["summary"]["total_monthly_cost"]))
    except (KeyError, InvalidOperation) as exc:
        raise ValueError("monthly subtotal is missing") from exc
    if not value.is_finite() or value < 0:
        raise ValueError("monthly subtotal is invalid")
    return value


def component_total(resource: dict[str, Any]) -> Decimal:
    """Sum Infracost's priced components, including S3 storage classes."""
    try:
        own = sum(
            (
                Decimal(str(item["total_monthly_cost"]))
                for item in resource.get("cost_components") or []
            ),
            Decimal(0),
        )
    except (KeyError, InvalidOperation) as exc:
        raise ValueError("invalid cost component") from exc
    return own + sum(
        (component_total(child) for child in resource.get("subresources") or []), Decimal(0)
    )


def reviewed_total(bootstrap: Path, dev: Path, existing_secret: Path) -> Decimal:
    """Require the owner-approved usage profile and reviewed zero-fee constructs."""
    boot_report, boot_resources = load_resources(bootstrap, 18)
    dev_report, dev_resources = load_resources(dev, 68)
    secret_report, secret_resources = load_resources(existing_secret, 1)
    if Counter(item.get("type") for item in boot_resources) != BOOTSTRAP_COUNTS:
        raise ValueError("bootstrap resource types differ from the reviewed plan")
    if Counter(item.get("type") for item in dev_resources) != Counter(
        DEV_COUNTS | {"aws_data_transfer": 4}
    ):
        raise ValueError("dev resource types differ from the reviewed plan")
    if [item.get("type") for item in secret_resources] != ["aws_secretsmanager_secret"]:
        raise ValueError("existing account resource types differ from the reviewed list")
    if any(not item.get("is_supported") for item in boot_resources + secret_resources):
        raise ValueError("bootstrap or existing-secret report has unsupported resources")
    unsupported = [item for item in dev_resources if not item.get("is_supported")]
    if Counter(item.get("type") for item in unsupported) != REVIEWED_DEV_UNSUPPORTED:
        raise ValueError("dev unsupported resources differ from the reviewed list")
    if any(item.get("cost_components") or item.get("subresources") for item in unsupported):
        raise ValueError("an unsupported resource has an unpriced cost component")
    if any(
        item.get("is_free") is not True and not has_price_breakdown(item)
        for item in boot_resources + dev_resources + secret_resources
        if item.get("is_supported")
    ):
        raise ValueError("a paid supported resource has no price breakdown")
    for name in ("aws_s3_bucket.state", "aws_s3_bucket.audit"):
        require_quantities(boot_resources, name, S3_COMPONENTS)
    require_quantities(boot_resources, "aws_cloudtrail.state_data", {"Data events": Decimal("0.1")})
    for purpose in ("documents", "reports", "backups"):
        require_quantities(
            dev_resources,
            f'module.foundation.module.s3.aws_s3_bucket.storage["{purpose}"]',
            S3_COMPONENTS,
        )
    for service in ("api", "web"):
        require_quantities(
            dev_resources,
            f'module.foundation.module.ecr.aws_ecr_repository.runtime["{service}"]',
            {"Storage": Decimal("1")},
        )
    require_quantities(
        dev_resources,
        "module.foundation.module.network.aws_cloudwatch_log_group.flow_logs",
        {"Data ingested": Decimal("1"), "Archival Storage": Decimal("1")},
    )
    require_quantities(
        dev_resources,
        "aws_data_transfer.eu_north_1",
        {
            "Intra-region data transfer": Decimal("2"),
            "Outbound data transfer to Internet (first 10TB)": Decimal("1"),
            "Outbound data transfer to other regions": Decimal("1"),
        },
    )
    require_quantities(
        secret_resources, "aws_secretsmanager_secret.existing_cost_only", {"Secret": Decimal("1")}
    )
    for report, resources in (
        (boot_report, boot_resources),
        (dev_report, dev_resources),
        (secret_report, secret_resources),
    ):
        priced = sum(
            (component_total(item) for item in resources if item.get("is_supported")), Decimal(0)
        )
        if priced != monthly_cost(report):
            raise ValueError("report subtotal differs from priced components")
    return sum(map(monthly_cost, (boot_report, dev_report, secret_report)), Decimal(0))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bootstrap", type=Path)
    parser.add_argument("dev", type=Path)
    parser.add_argument("existing_secret", type=Path)
    args = parser.parse_args()
    try:
        total = reviewed_total(args.bootstrap, args.dev, args.existing_secret)
    except ValueError as exc:
        print(f"Idle-dev cost review rejected: {exc}", file=sys.stderr)
        return 2
    print(f"Reviewed planning subtotal: USD {total:.3f}; target: USD {MONTHLY_BUDGET_USD:.2f}")
    if total > MONTHLY_BUDGET_USD:
        print("Account target exceeded", file=sys.stderr)
        return 1
    print("Scenario approved for cost review; actual AWS spend is not capped by this check.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
