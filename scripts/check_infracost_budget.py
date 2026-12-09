"""Fail a deployment review when complete Infracost reports exceed the account target."""

import argparse
import json
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path

MONTHLY_BUDGET_USD = Decimal("20")


def has_price_breakdown(resource: dict[str, object]) -> bool:
    """Infracost can place priced S3 components inside subresources."""
    if resource.get("monthly_cost") is not None:
        return True
    components = resource.get("cost_components")
    if isinstance(components, list) and components:
        return True
    subresources = resource.get("subresources")
    return isinstance(subresources, list) and any(
        isinstance(child, dict) and has_price_breakdown(child) for child in subresources
    )


def report_monthly_cost(path: Path) -> Decimal:
    """Read a complete USD Infracost report, rejecting unknown prices."""
    try:
        content = path.read_bytes()
        encoding = "utf-16" if content.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
        report = json.loads(content.decode(encoding))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"{path}: cannot read Infracost JSON: {exc}") from exc
    if not isinstance(report, dict) or report.get("currency") != "USD":
        raise ValueError(f"{path}: Infracost currency must be USD")
    projects = report.get("projects")
    if not isinstance(projects, list) or not projects:
        raise ValueError(f"{path}: Infracost report contains no projects")
    for project in projects:
        if not isinstance(project, dict):
            raise ValueError(f"{path}: invalid Infracost project")
        diagnostics = project.get("diagnostics", [])
        if not isinstance(diagnostics, list):
            raise ValueError(f"{path}: invalid Infracost diagnostics")
        if any(
            isinstance(diagnostic, dict) and diagnostic.get("severity") == "critical"
            for diagnostic in diagnostics
        ):
            raise ValueError(f"{path}: critical Infracost diagnostic; estimate is incomplete")
    summary = report.get("summary")
    if not isinstance(summary, dict):
        raise ValueError(f"{path}: Infracost resource coverage summary is missing")
    if "totalMonthlyCost" in report:
        for field in ("totalUnsupportedResources", "totalNoPriceResources"):
            count = summary.get(field)
            if not isinstance(count, int) or count < 0:
                raise ValueError(f"{path}: {field} is missing or invalid")
            if count:
                raise ValueError(f"{path}: {field} is {count}; estimate is incomplete")
        raw_cost = report["totalMonthlyCost"]
    else:
        resources = summary.get("resources")
        costed = summary.get("costed_resources")
        free = summary.get("free_resources")
        if not all(isinstance(count, int) and count >= 0 for count in (resources, costed, free)):
            raise ValueError(f"{path}: Infracost resource coverage counts are missing or invalid")
        assert isinstance(resources, int) and isinstance(costed, int) and isinstance(free, int)
        if resources == 0:
            raise ValueError(f"{path}: no resources were priced or classified")
        if costed + free != resources:
            raise ValueError(f"{path}: unpriced resources make the estimate incomplete")
        listed_resources = []
        for project in projects:
            project_resources = project.get("resources")
            if not isinstance(project_resources, list):
                raise ValueError(f"{path}: project resource coverage is missing")
            listed_resources.extend(project_resources)
        if len(listed_resources) != resources:
            raise ValueError(f"{path}: project resource count does not match summary")
        if any(
            not isinstance(resource, dict) or resource.get("is_supported") is not True
            for resource in listed_resources
        ):
            raise ValueError(f"{path}: unsupported resources make the estimate incomplete")
        if any(
            resource.get("is_free") is not True and not has_price_breakdown(resource)
            for resource in listed_resources
        ):
            raise ValueError(
                f"{path}: paid resources without price breakdowns make the estimate incomplete"
            )
        raw_cost = summary.get("total_monthly_cost")
    try:
        cost = Decimal(str(raw_cost))
    except InvalidOperation as exc:
        raise ValueError(f"{path}: monthly cost is missing or invalid") from exc
    if not cost.is_finite() or cost < 0:
        raise ValueError(f"{path}: monthly cost must be finite and nonnegative")
    return cost


def total_monthly_cost(paths: list[Path]) -> Decimal:
    """Sum distinct infrastructure reports for the same AWS account."""
    if not paths or len({path.resolve() for path in paths}) != len(paths):
        raise ValueError("provide distinct Infracost reports for each proposed root")
    return sum((report_monthly_cost(path) for path in paths), Decimal(0))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", nargs="+", type=Path, help="Infracost breakdown JSON files")
    args = parser.parse_args()
    try:
        total = total_monthly_cost(args.reports)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 2
    print(f"Proposed monthly cost: USD {total:.2f}; account target: USD {MONTHLY_BUDGET_USD:.2f}")
    if total > MONTHLY_BUDGET_USD:
        print("Cost target exceeded; revise the plan before deployment.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
