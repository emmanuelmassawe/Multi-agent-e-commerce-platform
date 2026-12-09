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


def test_accepts_v2_scan_and_rejects_unpriced_resources(tmp_path: Path) -> None:
    report = tmp_path / "v2.json"
    summary: dict[str, int | str] = {
        "resources": 2,
        "costed_resources": 1,
        "free_resources": 1,
        "total_monthly_cost": "19.25",
    }
    payload = {
        "currency": "USD",
        "projects": [
            {
                "name": "dev",
                "resources": [
                    {"is_supported": True, "is_free": False, "monthly_cost": "19.25"},
                    {"is_supported": True, "is_free": True},
                ],
            }
        ],
        "summary": summary,
    }
    report.write_text(json.dumps(payload), encoding="utf-8")
    assert report_monthly_cost(report) == Decimal("19.25")

    summary["free_resources"] = 0
    report.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="estimate incomplete"):
        report_monthly_cost(report)


def test_rejects_supported_paid_resource_without_monthly_price(tmp_path: Path) -> None:
    report = tmp_path / "unpriced-usage.json"
    report.write_text(
        json.dumps(
            {
                "currency": "USD",
                "projects": [
                    {
                        "resources": [
                            {
                                "is_supported": True,
                                "is_free": False,
                                "monthly_cost": None,
                            }
                        ]
                    }
                ],
                "summary": {
                    "resources": 1,
                    "costed_resources": 1,
                    "free_resources": 0,
                    "total_monthly_cost": "0",
                },
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="without price breakdowns"):
        report_monthly_cost(report)


def test_accepts_supported_s3_price_in_subresource(tmp_path: Path) -> None:
    report = tmp_path / "s3.json"
    report.write_text(
        json.dumps(
            {
                "currency": "USD",
                "projects": [
                    {
                        "resources": [
                            {
                                "is_supported": True,
                                "is_free": False,
                                "subresources": [
                                    {
                                        "cost_components": [
                                            {"name": "Storage", "total_monthly_cost": "0.023"}
                                        ]
                                    }
                                ],
                            }
                        ]
                    }
                ],
                "summary": {
                    "resources": 1,
                    "costed_resources": 1,
                    "free_resources": 0,
                    "total_monthly_cost": "0.023",
                },
            }
        ),
        encoding="utf-8",
    )

    assert report_monthly_cost(report) == Decimal("0.023")


def test_rejects_v2_unsupported_resource_hidden_in_costed_count(tmp_path: Path) -> None:
    report = tmp_path / "unsupported.json"
    report.write_text(
        json.dumps(
            {
                "currency": "USD",
                "projects": [{"resources": [{"is_supported": False, "is_free": False}]}],
                "summary": {
                    "resources": 1,
                    "costed_resources": 1,
                    "free_resources": 0,
                    "total_monthly_cost": "127.56",
                },
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="unsupported resources"):
        report_monthly_cost(report)


def test_rejects_zero_cost_scan_with_critical_diagnostic(tmp_path: Path) -> None:
    report = tmp_path / "failed-scan.json"
    report.write_text(
        json.dumps(
            {
                "currency": "USD",
                "projects": [
                    {
                        "project_name": "dev",
                        "diagnostics": [
                            {"severity": "critical", "message": "Local module could not be loaded"}
                        ],
                    }
                ],
                "summary": {
                    "resources": 0,
                    "costed_resources": 0,
                    "free_resources": 0,
                    "total_monthly_cost": "0",
                },
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="critical Infracost diagnostic"):
        report_monthly_cost(report)


def test_reads_powershell_utf16_report(tmp_path: Path) -> None:
    report = write_report(tmp_path / "powershell.json", "1.25")
    report.write_text(report.read_text(encoding="utf-8"), encoding="utf-16")

    assert report_monthly_cost(report) == Decimal("1.25")
