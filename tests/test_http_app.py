"""Unit tests for :mod:`moneta_mcp_auth.http_app`."""

from __future__ import annotations

import asyncio
import json
import logging

import pytest
from starlette.requests import Request

from moneta_mcp_auth.http_app import healthz, resolve_cors_origins, resolve_http_port


@pytest.fixture
def captured_logger(caplog):
    """A propagating logger so caplog sees the records (see test_env.py)."""
    logger = logging.getLogger("moneta-test-http")
    logger.setLevel(logging.DEBUG)
    logger.propagate = True
    return logger


class TestHealthz:
    def test_returns_ok(self):
        scope = {"type": "http", "method": "GET", "path": "/healthz", "headers": []}
        request = Request(scope)
        response = asyncio.run(healthz(request))
        assert response.status_code == 200
        assert json.loads(response.body) == {"status": "ok"}


class TestResolveCorsOrigins:
    def test_defaults_to_wildcard_when_unset(self, monkeypatch):
        monkeypatch.delenv("MCP_ALLOWED_ORIGINS", raising=False)
        monkeypatch.delenv("MCP_ENV", raising=False)
        assert resolve_cors_origins() == ["*"]

    def test_parses_csv(self, monkeypatch):
        monkeypatch.setenv("MCP_ALLOWED_ORIGINS", "https://a.example, https://b.example")
        assert resolve_cors_origins() == ["https://a.example", "https://b.example"]

    def test_blank_falls_back_to_wildcard(self, monkeypatch):
        monkeypatch.setenv("MCP_ALLOWED_ORIGINS", "   ")
        monkeypatch.delenv("MCP_ENV", raising=False)
        assert resolve_cors_origins() == ["*"]

    def test_warns_in_production_when_unset(self, monkeypatch, caplog, captured_logger):
        monkeypatch.delenv("MCP_ALLOWED_ORIGINS", raising=False)
        monkeypatch.setenv("MCP_ENV", "production")
        with caplog.at_level(logging.WARNING):
            assert resolve_cors_origins(log=captured_logger) == ["*"]
        assert any("unset in production" in rec.message for rec in caplog.records)

    def test_warns_in_production_when_wildcard_explicit(self, monkeypatch, caplog, captured_logger):
        monkeypatch.setenv("MCP_ALLOWED_ORIGINS", "*")
        monkeypatch.setenv("MCP_ENV", "production")
        with caplog.at_level(logging.WARNING):
            assert resolve_cors_origins(log=captured_logger) == ["*"]
        assert any("contains '*' in production" in rec.message for rec in caplog.records)


class TestResolveHttpPort:
    def test_default_when_unset(self, monkeypatch):
        monkeypatch.delenv("MCP_HTTP_PORT", raising=False)
        assert resolve_http_port() == 8211

    def test_explicit_override(self, monkeypatch):
        monkeypatch.setenv("MCP_HTTP_PORT", "9000")
        assert resolve_http_port() == 9000

    def test_garbage_falls_back(self, monkeypatch, caplog, captured_logger):
        monkeypatch.setenv("MCP_HTTP_PORT", "not-a-port")
        with caplog.at_level(logging.WARNING):
            assert resolve_http_port(log=captured_logger) == 8211
        assert any("not an integer" in rec.message for rec in caplog.records)

    def test_out_of_range_falls_back(self, monkeypatch, caplog, captured_logger):
        monkeypatch.setenv("MCP_HTTP_PORT", "99999")
        with caplog.at_level(logging.WARNING):
            assert resolve_http_port(log=captured_logger) == 8211
        assert any("out of range" in rec.message for rec in caplog.records)

    def test_custom_default(self, monkeypatch):
        monkeypatch.delenv("MCP_HTTP_PORT", raising=False)
        assert resolve_http_port(default=3333) == 3333
