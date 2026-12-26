"""Unit tests for the AWS load runner's input and statistics helpers."""

import pytest
from benchmarks.run_aws_load import normalise_host, percentile


def test_normalise_host_accepts_an_origin() -> None:
    assert normalise_host(" https://example.com/ ") == "https://example.com"


@pytest.mark.parametrize(
    "value",
    [
        "example.com",
        "https://example.com/dashboard",
        "https://user@example.com",
        "https://example.com?query=value",
    ],
)
def test_normalise_host_rejects_non_origins_and_credentials(value: str) -> None:
    with pytest.raises(ValueError):
        normalise_host(value)


def test_percentile_preserves_a_real_zero() -> None:
    row = {"95%": "0", "Median Response Time": "12"}
    assert percentile(row, "95%", "Median Response Time") == 0


def test_percentile_uses_fallback_for_missing_values() -> None:
    row = {"95%": "N/A", "Median Response Time": "12"}
    assert percentile(row, "95%", "Median Response Time") == 12
