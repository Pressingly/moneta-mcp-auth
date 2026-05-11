"""Unit tests for :mod:`moneta_mcp_auth.env`."""

from __future__ import annotations

import json
import logging

import pytest

from moneta_mcp_auth.env import (
    JSONFormatter,
    configure_json_logging,
    resolve_log_level,
    warn_if_storage_missing_in_production,
)


@pytest.fixture
def captured_logger(caplog):
    """A propagating logger so caplog actually sees the records.

    fastmcp's get_logger() returns a logger configured with propagate=False
    and its own handler, so warnings from default callers don't reach root
    (where caplog attaches). The env helpers accept an explicit logger arg
    for exactly this reason — use it.
    """
    logger = logging.getLogger("moneta-test-captured")
    logger.setLevel(logging.DEBUG)
    logger.propagate = True
    return logger


class TestJSONFormatter:
    def _record(self, **overrides) -> logging.LogRecord:
        defaults: dict = {
            "name": "fastmcp.test",
            "level": logging.INFO,
            "pathname": "/tmp/x.py",
            "lineno": 1,
            "msg": "hello %s",
            "args": ("world",),
            "exc_info": None,
        }
        defaults.update(overrides)
        return logging.LogRecord(
            name=defaults["name"],
            level=defaults["level"],
            pathname=defaults["pathname"],
            lineno=defaults["lineno"],
            msg=defaults["msg"],
            args=defaults["args"],
            exc_info=defaults["exc_info"],
        )

    def test_basic_record(self):
        out = JSONFormatter().format(self._record())
        payload = json.loads(out)
        assert payload["level"] == "INFO"
        assert payload["logger"] == "fastmcp.test"
        assert payload["message"] == "hello world"
        assert "timestamp" in payload
        assert "error" not in payload

    def test_includes_error_block_when_exc_info(self):
        try:
            raise ValueError("boom")
        except ValueError:
            import sys

            record = self._record(exc_info=sys.exc_info())
        payload = json.loads(JSONFormatter().format(record))
        assert payload["error"] == {"type": "ValueError", "message": "boom"}


class TestResolveLogLevel:
    def test_explicit_override_wins(self, monkeypatch):
        monkeypatch.setenv("MCP_LOG_LEVEL", "warning")
        monkeypatch.setenv("MCP_ENV", "production")
        assert resolve_log_level() == logging.WARNING

    def test_production_defaults_to_info(self, monkeypatch):
        monkeypatch.delenv("MCP_LOG_LEVEL", raising=False)
        monkeypatch.setenv("MCP_ENV", "production")
        assert resolve_log_level() == logging.INFO

    def test_development_defaults_to_debug(self, monkeypatch):
        monkeypatch.delenv("MCP_LOG_LEVEL", raising=False)
        monkeypatch.setenv("MCP_ENV", "development")
        assert resolve_log_level() == logging.DEBUG

    def test_unset_env_defaults_to_debug(self, monkeypatch):
        monkeypatch.delenv("MCP_LOG_LEVEL", raising=False)
        monkeypatch.delenv("MCP_ENV", raising=False)
        assert resolve_log_level() == logging.DEBUG

    def test_invalid_explicit_falls_through(self, monkeypatch):
        monkeypatch.setenv("MCP_LOG_LEVEL", "verbose")
        monkeypatch.setenv("MCP_ENV", "production")
        # Falls through to env-derived (INFO for production)
        assert resolve_log_level() == logging.INFO

    def test_custom_env_names(self, monkeypatch):
        monkeypatch.setenv("MY_LEVEL", "error")
        monkeypatch.delenv("MCP_LOG_LEVEL", raising=False)
        assert resolve_log_level(level_env="MY_LEVEL") == logging.ERROR


class TestConfigureJsonLogging:
    def test_replaces_existing_handlers(self):
        target_name = "test.configure.json.logging"
        logger = logging.getLogger(target_name)
        # Seed with a placeholder handler we expect to be removed.
        seed = logging.NullHandler()
        logger.addHandler(seed)

        configure_json_logging(level=logging.WARNING, logger_name=target_name)

        assert seed not in logger.handlers
        assert len(logger.handlers) == 1
        assert isinstance(logger.handlers[0].formatter, JSONFormatter)
        assert logger.level == logging.WARNING
        assert logger.propagate is False


class TestWarnIfStorageMissing:
    def test_no_warn_in_development(self, monkeypatch, caplog):
        monkeypatch.setenv("MCP_ENV", "development")
        monkeypatch.delenv("MCP_OAUTH_STORAGE_URL", raising=False)
        with caplog.at_level(logging.WARNING):
            warn_if_storage_missing_in_production()
        assert not caplog.records

    def test_no_warn_in_production_when_storage_set(self, monkeypatch, caplog):
        monkeypatch.setenv("MCP_ENV", "production")
        monkeypatch.setenv("MCP_OAUTH_STORAGE_URL", "redis://valkey:6379/0")
        with caplog.at_level(logging.WARNING):
            warn_if_storage_missing_in_production()
        assert not caplog.records

    def test_warns_in_production_without_storage(self, monkeypatch, caplog, captured_logger):
        monkeypatch.setenv("MCP_ENV", "production")
        monkeypatch.delenv("MCP_OAUTH_STORAGE_URL", raising=False)
        with caplog.at_level(logging.WARNING):
            warn_if_storage_missing_in_production(logger=captured_logger)
        assert any("MCP_OAUTH_STORAGE_URL" in rec.message for rec in caplog.records)
