"""Unit tests for :mod:`moneta_mcp_auth.identity`."""

from __future__ import annotations

import pytest
from fastmcp.server.auth.auth import AccessToken

from moneta_mcp_auth.identity import (
    auth_headers_for_token,
    bearer_header,
    request_token,
    username_header,
)


def _make_token(*, token: str = "raw-jwt-string", claims: dict | None = None) -> AccessToken:
    return AccessToken(
        token=token,
        client_id="test-client",
        scopes=["openid"],
        expires_at=2_000_000_000,
        claims=claims or {},
    )


class TestRequestToken:
    def test_returns_none_outside_http_scope(self):
        # No active FastMCP HTTP request scope → get_access_token() raises RuntimeError;
        # request_token() must swallow and return None so callers can fall back.
        assert request_token() is None


class TestUsernameHeader:
    def test_returns_x_auth_request_user(self):
        tok = _make_token(claims={"username": "alice"})
        assert username_header(tok) == {"X-Auth-Request-User": "alice"}

    def test_custom_claim_name(self):
        tok = _make_token(claims={"cognito:username": "bob"})
        assert username_header(tok, claim_name="cognito:username") == {"X-Auth-Request-User": "bob"}

    def test_raises_when_claim_missing(self):
        tok = _make_token(claims={})
        with pytest.raises(RuntimeError, match="'username' claim missing"):
            username_header(tok)

    def test_raises_when_claim_empty(self):
        tok = _make_token(claims={"username": ""})
        with pytest.raises(RuntimeError, match="'username' claim missing"):
            username_header(tok)

    def test_raises_when_claim_not_string(self):
        tok = _make_token(claims={"username": 12345})
        with pytest.raises(RuntimeError, match="'username' claim missing"):
            username_header(tok)


class TestBearerHeader:
    def test_returns_authorization_bearer(self):
        tok = _make_token(token="abc.def.ghi")
        assert bearer_header(tok) == {"Authorization": "Bearer abc.def.ghi"}

    def test_raises_when_token_empty(self):
        tok = _make_token(token="")
        with pytest.raises(RuntimeError, match="no raw token string"):
            bearer_header(tok)


class TestAuthHeadersForToken:
    def test_https_picks_bearer(self):
        tok = _make_token(token="abc", claims={"username": "alice"})
        assert auth_headers_for_token(tok, upstream_is_https=True) == {"Authorization": "Bearer abc"}

    def test_http_picks_username(self):
        tok = _make_token(token="abc", claims={"username": "alice"})
        assert auth_headers_for_token(tok, upstream_is_https=False) == {"X-Auth-Request-User": "alice"}

    def test_http_uses_custom_claim(self):
        tok = _make_token(claims={"cognito:username": "carol"})
        assert auth_headers_for_token(
            tok,
            upstream_is_https=False,
            claim_name="cognito:username",
        ) == {"X-Auth-Request-User": "carol"}

    def test_https_ignores_username_missing(self):
        # Bearer path doesn't read claims, so a missing username is fine.
        tok = _make_token(token="abc", claims={})
        assert auth_headers_for_token(tok, upstream_is_https=True) == {"Authorization": "Bearer abc"}
