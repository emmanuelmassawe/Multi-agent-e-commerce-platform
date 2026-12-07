"""Fail a deployment review when complete Infracost reports exceed the account target."""

import argparse
import json
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path

MONTHLY_BUDGET_USD = Decimal("20")


def report_monthly_cost(path: Path) -> Decimal:
    """Read a complete USD Infracost breakdown, rejecting unknown prices."""
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"{path}: cannot read Infracost JSON: {exc}") from exc
    if not isinstance(report, dict) or report.get("currency") != "USD":
        raise ValueError(f"{path}: Infracost currency must be USD")
    summary = report.get("summary")
    if not isinstance(summary, dict):
        raise ValueError(f"{path}: Infracost resource coverage summary is missing")
    for field in ("totalUnsupportedResources", "totalNoPriceResources"):
        count = summary.get(field)
        if not isinstance(count, int) or count < 0:
            raise ValueError(f"{path}: {field} is missing or invalid")
        if count:
            raise ValueError(f"{path}: {field} is {count}; estimate is incomplete")
    if not report.get("projects"):
        raise ValueError(f"{path}: Infracost report contains no projects")
    try:
        cost = Decimal(str(report["totalMonthlyCost"]))
    except (KeyError, InvalidOperation) as exc:
        raise ValueError(f"{path}: totalMonthlyCost is missing or invalid") from exc
    if not cost.is_finite() or cost < 0:
        raise ValueError(f"{path}: totalMonthlyCost must be finite and nonnegative")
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
