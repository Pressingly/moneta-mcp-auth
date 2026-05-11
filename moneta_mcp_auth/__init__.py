"""Shared auth building blocks for Moneta MCP servers.

This package factors the duplicated Cognito/OAuth plumbing out of
``plane-mcp-server`` and ``surfsense-mcp-server`` into a small library
of focused, composable helpers. Each MCP server keeps its product-specific
specializations (Plane's ID-token forwarding, SurfSense's HTTPS-vs-HTTP
scheme dispatch, SurfSense's ``/auth/jwt/login`` flow, etc.) and reaches
for these helpers to handle the shared pieces:

- ``cognito.CognitoUsernameFallbackVerifier`` — token verifier that accepts
  Cognito access tokens (``username`` claim) and ID tokens
  (``cognito:username`` claim) without per-deployment branching.
- ``storage.build_oauth_storage`` — Valkey/Redis-backed OAuth state with
  Fernet encryption at rest, opt-in via ``MCP_OAUTH_STORAGE_URL``.
- ``identity.auth_headers_for_token`` — pick ``Authorization: Bearer`` vs
  ``X-Auth-Request-User`` based on whether the upstream is HTTPS (through
  Traefik+mPass) or HTTP (direct on the docker network).
- ``redirects.parse_allowed_client_redirect_uris`` — parse
  ``MCP_ALLOWED_CLIENT_REDIRECT_URIS`` with caller-supplied defaults.
- ``env.configure_json_logging`` / ``env.resolve_log_level`` — JSON
  formatter for structured logging, env-driven log level resolution.
- ``http_app.healthz`` / ``http_app.resolve_cors_origins`` /
  ``http_app.resolve_http_port`` — Starlette helpers shared across the
  two HTTP-mode entry points.
- ``stdio.PasswordTokenCache`` — generic TTL-cached
  email/password-to-JWT exchange with concurrent-login serialization.

Targets ``fastmcp >= 3.2.0, < 4.0.0``.
"""

from __future__ import annotations

from moneta_mcp_auth.cognito import CognitoUsernameFallbackVerifier
from moneta_mcp_auth.env import (
    JSONFormatter,
    configure_json_logging,
    resolve_log_level,
    warn_if_storage_missing_in_production,
)
from moneta_mcp_auth.http_app import healthz, resolve_cors_origins, resolve_http_port
from moneta_mcp_auth.identity import (
    auth_headers_for_token,
    bearer_header,
    request_token,
    username_header,
)
from moneta_mcp_auth.redirects import parse_allowed_client_redirect_uris
from moneta_mcp_auth.stdio import PasswordTokenCache
from moneta_mcp_auth.storage import ValkeyConfig, build_oauth_storage, parse_storage_url

__all__ = [
    "CognitoUsernameFallbackVerifier",
    "JSONFormatter",
    "PasswordTokenCache",
    "ValkeyConfig",
    "auth_headers_for_token",
    "bearer_header",
    "build_oauth_storage",
    "configure_json_logging",
    "healthz",
    "parse_allowed_client_redirect_uris",
    "parse_storage_url",
    "request_token",
    "resolve_cors_origins",
    "resolve_http_port",
    "resolve_log_level",
    "username_header",
    "warn_if_storage_missing_in_production",
]
