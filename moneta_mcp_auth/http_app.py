"""Starlette helpers shared across MCP-server HTTP entry points.

Each MCP server's HTTP entry point needs the same three things — a
``/healthz`` probe, a CORS origin resolver, and a port resolver — so
they live here instead of being duplicated in every ``__main__.py``.
"""

from __future__ import annotations

import logging
import os

from fastmcp.utilities.logging import get_logger
from starlette.requests import Request
from starlette.responses import JSONResponse

logger = get_logger(__name__)

_DEFAULT_HTTP_PORT = 8211


async def healthz(_request: Request) -> JSONResponse:
    """Standard 200 OK ``{"status": "ok"}`` probe for Docker / k8s healthchecks."""
    return JSONResponse({"status": "ok"})


def resolve_cors_origins(
    *,
    env: str = "MCP_ALLOWED_ORIGINS",
    env_mode: str = "MCP_ENV",
    log: logging.Logger | None = None,
) -> list[str]:
    """Parse ``<env>``; fall back to ``['*']`` when unset or invalid.

    In production this function still defaults to ``['*']``, but emits a
    warning so operators can tighten CORS by setting explicit origins.
    """
    out_log = log or logger
    raw = os.getenv(env, "").strip()
    env_value = os.getenv(env_mode, "development").strip().lower()

    if raw:
        origins = [o.strip() for o in raw.split(",") if o.strip()]
        if origins:
            if env_value == "production" and "*" in origins:
                out_log.warning(
                    "%s contains '*' in production — tighten to explicit origins before public exposure",
                    env,
                )
            return origins

    if env_value == "production":
        out_log.warning(
            "%s is unset in production — defaulting to '*'. Set %s to restrict CORS.",
            env,
            env,
        )
    return ["*"]


def resolve_http_port(
    *,
    env: str = "MCP_HTTP_PORT",
    default: int = _DEFAULT_HTTP_PORT,
    log: logging.Logger | None = None,
) -> int:
    """Resolve the HTTP listener port from ``<env>`` (default :data:`_DEFAULT_HTTP_PORT`).

    Garbage values fall back to the default rather than crashing the
    container at boot — operators who mistype the env var get a usable
    server they can then reconfigure.
    """
    out_log = log or logger
    raw = os.getenv(env, "").strip()
    if not raw:
        return default
    try:
        port = int(raw)
    except ValueError:
        out_log.warning("%s=%r is not an integer; using default %d", env, raw, default)
        return default
    if not (1 <= port <= 65535):
        out_log.warning("%s=%d is out of range; using default %d", env, port, default)
        return default
    return port
