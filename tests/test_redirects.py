"""Unit tests for :mod:`moneta_mcp_auth.redirects`."""

from __future__ import annotations

import pytest

from moneta_mcp_auth.redirects import parse_allowed_client_redirect_uris


class TestParseAllowedClientRedirectUris:
    def test_returns_none_when_unset_and_no_defaults(self, monkeypatch):
        monkeypatch.delenv("MCP_ALLOWED_CLIENT_REDIRECT_URIS", raising=False)
        assert parse_allowed_client_redirect_uris() is None

    def test_returns_none_when_blank_and_no_defaults(self, monkeypatch):
        monkeypatch.setenv("MCP_ALLOWED_CLIENT_REDIRECT_URIS", "   ")
        assert parse_allowed_client_redirect_uris() is None

    def test_returns_defaults_when_unset(self, monkeypatch):
        monkeypatch.delenv("MCP_ALLOWED_CLIENT_REDIRECT_URIS", raising=False)
        defaults = ("http://127.0.0.1:*/*", "http://localhost:*/*")
        assert parse_allowed_client_redirect_uris(defaults=defaults) == list(defaults)

    def test_parses_csv(self, monkeypatch):
        monkeypatch.setenv("MCP_ALLOWED_CLIENT_REDIRECT_URIS", "cursor://*, vscode://*, http://127.0.0.1:*/*")
        assert parse_allowed_client_redirect_uris() == [
            "cursor://*",
            "vscode://*",
            "http://127.0.0.1:*/*",
        ]

    def test_skips_empty_csv_entries(self, monkeypatch):
        monkeypatch.setenv("MCP_ALLOWED_CLIENT_REDIRECT_URIS", "cursor://*, ,, vscode://*")
        assert parse_allowed_client_redirect_uris() == ["cursor://*", "vscode://*"]

    def test_env_overrides_defaults(self, monkeypatch):
        monkeypatch.setenv("MCP_ALLOWED_CLIENT_REDIRECT_URIS", "cursor://*")
        defaults = ("http://localhost:*/*",)
        assert parse_allowed_client_redirect_uris(defaults=defaults) == ["cursor://*"]

    def test_require_non_empty_raises_when_unset_no_defaults(self, monkeypatch):
        monkeypatch.delenv("MCP_ALLOWED_CLIENT_REDIRECT_URIS", raising=False)
        with pytest.raises(ValueError, match="required but unset"):
            parse_allowed_client_redirect_uris(require_non_empty=True)

    def test_require_non_empty_passes_with_defaults(self, monkeypatch):
        monkeypatch.delenv("MCP_ALLOWED_CLIENT_REDIRECT_URIS", raising=False)
        assert parse_allowed_client_redirect_uris(
            defaults=("cursor://*",),
            require_non_empty=True,
        ) == ["cursor://*"]

    def test_require_non_empty_passes_with_env(self, monkeypatch):
        monkeypatch.setenv("MCP_ALLOWED_CLIENT_REDIRECT_URIS", "cursor://*")
        assert parse_allowed_client_redirect_uris(require_non_empty=True) == ["cursor://*"]

    def test_custom_env_name(self, monkeypatch):
        monkeypatch.setenv("MY_REDIRECTS", "windsurf://*")
        monkeypatch.delenv("MCP_ALLOWED_CLIENT_REDIRECT_URIS", raising=False)
        assert parse_allowed_client_redirect_uris(env="MY_REDIRECTS") == ["windsurf://*"]
