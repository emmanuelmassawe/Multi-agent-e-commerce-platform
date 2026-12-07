"""Synthetic Infracost reports exercise the account budget review gate."""

import json
from decimal import Decimal
from pathlib import Path

import pytest
from scripts.check_infracost_budget import (
    MONTHLY_BUDGET_USD,
    report_monthly_cost,
    total_monthly_cost,
)


def write_report(path: Path, cost: str, *, unsupported: int = 0) -> Path:
    path.write_text(
        json.dumps(
            {
                "currency": "USD",
                "projects": [{"name": path.stem}],
                "totalMonthlyCost": cost,
                "summary": {
                    "totalUnsupportedResources": unsupported,
                    "totalNoPriceResources": 0,
                },
            }
        ),
        encoding="utf-8",
    )
    return path


def test_sums_all_proposed_roots(tmp_path: Path) -> None:
    bootstrap = write_report(tmp_path / "bootstrap.json", "4.50")
    dev = write_report(tmp_path / "dev.json", "15.51")

    assert total_monthly_cost([bootstrap, dev]) > MONTHLY_BUDGET_USD


def test_rejects_incomplete_cost_estimate(tmp_path: Path) -> None:
    report = write_report(tmp_path / "dev.json", "0", unsupported=1)

    with pytest.raises(ValueError, match="estimate is incomplete"):
        report_monthly_cost(report)


def test_rejects_missing_or_duplicate_reports(tmp_path: Path) -> None:
    report = write_report(tmp_path / "dev.json", "1")

    with pytest.raises(ValueError, match="distinct"):
        total_monthly_cost([report, report])
    with pytest.raises(ValueError, match="cannot read"):
        report_monthly_cost(tmp_path / "missing.json")


def test_accepts_complete_report_within_target(tmp_path: Path) -> None:
    report = write_report(tmp_path / "dev.json", "20")

    assert report_monthly_cost(report) == Decimal("20")
