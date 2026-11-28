"""Settings and structured logging smoke tests."""

import logging

import pytest

from clos.config import Settings
from clos.logging import configure_logging


def test_settings_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.delenv("LOG_LEVEL", raising=False)
    settings = Settings()
    assert settings.app_env == "production"
    assert settings.log_level == "INFO"


def test_configure_logging_accepts_level() -> None:
    configure_logging("DEBUG")
    assert logging.getLogger().level == logging.DEBUG
