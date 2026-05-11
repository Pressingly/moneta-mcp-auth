"""Shared env-driven runtime helpers: JSON logging and config-or-warn checks.

Both MCP servers had near-identical copies of:

- A :class:`JSONFormatter` that emits one JSON object per log record
  (timestamp, level, logger, message, optional error block).
- A :func:`configure_json_logging` step that swaps FastMCP's Rich handler
  on the ``fastmcp`` logger for a JSON handler on stderr — invoked from
  the CLI entry point, not at import time, so importing the package
  doesn't mutate global logging state.
- A :func:`resolve_log_level` reader for ``MCP_LOG_LEVEL`` + ``MCP_ENV``.
- A :func:`warn_if_storage_missing_in_production` warning for operators
  who run the image in production without external OAuth-state storage.

Centralizing them here means a fix to log shape lands in one place
instead of two.
"""

from __future__ import annotations

import json
import logging
import os
import sys
from datetime import datetime, timezone

_FASTMCP_LOGGER_NAME = "fastmcp"

_VALID_LOG_LEVELS: dict[str, int] = {
    "DEBUG": logging.DEBUG,
    "INFO": logging.INFO,
    "WARNING": logging.WARNING,
    "ERROR": logging.ERROR,
    "CRITICAL": logging.CRITICAL,
}


class JSONFormatter(logging.Formatter):
    """One JSON object per log record (timestamp, level, logger, message, optional error)."""

    def format(self, record: logging.LogRecord) -> str:
        log_entry: dict[str, object] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if record.exc_info and record.exc_info[1]:
            log_entry["error"] = {
                "type": type(record.exc_info[1]).__name__,
                "message": str(record.exc_info[1]),
            }
        return json.dumps(log_entry)


def resolve_log_level(
    *,
    level_env: str = "MCP_LOG_LEVEL",
    env_mode: str = "MCP_ENV",
) -> int:
    """Pick the runtime log level from env vars.

    Resolution order:

    1. ``<level_env>`` (explicit override; case-insensitive).
    2. ``<env_mode>=production`` → ``INFO`` (quieter for hosted deploys).
    3. Anything else (including ``development``) → ``DEBUG``.

    A bogus ``<level_env>`` (e.g. ``verbose``) logs a warning via the
    root logger and falls through to the env-derived default rather
    than blocking startup.
    """
    raw = os.getenv(level_env, "").strip().upper()
    if raw:
        if raw in _VALID_LOG_LEVELS:
            return _VALID_LOG_LEVELS[raw]
        logging.warning(
            "%s=%r is not a known level; expected one of %s. Falling back to %s-derived default.",
            level_env,
            raw,
            ", ".join(_VALID_LOG_LEVELS),
            env_mode,
        )

    env = os.getenv(env_mode, "development").strip().lower()
    return logging.INFO if env == "production" else logging.DEBUG


def configure_json_logging(
    level: int | None = None,
    *,
    logger_name: str = _FASTMCP_LOGGER_NAME,
) -> None:
    """Replace FastMCP's Rich handlers with a JSON formatter on ``logger_name``.

    Called from CLI ``main()``, not at import time — importing this module
    must not mutate global logging handlers (would leak across tests and
    any in-process consumer that imports the package).

    ``level`` defaults to :func:`resolve_log_level` so callers normally
    don't pass it. Tests pass an explicit level to avoid touching env vars.
    """
    if level is None:
        level = resolve_log_level()

    target = logging.getLogger(logger_name)

    for handler in target.handlers[:]:
        target.removeHandler(handler)

    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(JSONFormatter())
    target.addHandler(handler)
    target.setLevel(level)
    target.propagate = False


def configure_uvicorn_json_logging(level: int) -> None:
    """Mirror :func:`configure_json_logging` onto the ``uvicorn`` and ``uvicorn.error`` loggers.

    Uvicorn ships its own colorized formatter on these two loggers. When we
    launch the HTTP server we want every line in the same JSON shape so log
    aggregators (Datadog, ELK) can parse without per-source rules.
    """
    for uv_logger_name in ("uvicorn", "uvicorn.error"):
        uv_logger = logging.getLogger(uv_logger_name)
        for h in uv_logger.handlers[:]:
            uv_logger.removeHandler(h)
        uv_handler = logging.StreamHandler(sys.stderr)
        uv_handler.setFormatter(JSONFormatter())
        uv_logger.addHandler(uv_handler)
        uv_logger.setLevel(level)


def warn_if_storage_missing_in_production(
    *,
    storage_env: str = "MCP_OAUTH_STORAGE_URL",
    env_mode: str = "MCP_ENV",
    logger: logging.Logger | None = None,
) -> None:
    """Warn when running in production without external OAuth-state storage.

    Without ``<storage_env>`` set, FastMCP keeps OAuth state in an encrypted
    file tree on the container's writable layer. That state is wiped on
    container recreation (``docker compose down && up``), forcing every
    MCP client to re-OAuth. Warn but don't block — someone running the
    image for evaluation shouldn't be forced to stand up Valkey first.
    """
    env = os.getenv(env_mode, "development").strip().lower()
    if env != "production":
        return
    if os.getenv(storage_env, "").strip():
        return
    log = logger or logging.getLogger(_FASTMCP_LOGGER_NAME)
    log.warning(
        "%s is unset in production — OAuth state will live on the container "
        "filesystem and be lost on container recreation. Point this at a "
        "Valkey/Redis URL (e.g. redis://valkey:6379/<db>) for persistent, "
        "multi-replica-safe storage.",
        storage_env,
    )
