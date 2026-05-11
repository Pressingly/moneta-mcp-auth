"""Parser for ``MCP_ALLOWED_CLIENT_REDIRECT_URIS`` (and friends).

FastMCP's OAuth Dynamic Client Registration shim accepts an
``allowed_client_redirect_uris`` list to restrict which client redirect
URIs the ``/register`` endpoint will mint registrations for. The list is
matched with fnmatch wildcards (e.g. ``cursor://*``,
``http://127.0.0.1:*/*``).

Both MCP servers parse the same comma-separated env var but want
different defaults: surfsense ships safe localhost defaults for the
common Claude Desktop / Cursor / MCP Inspector case; plane requires
explicit configuration and raises if empty. This helper takes both
behaviors as parameters so the two servers can share the parsing.
"""

from __future__ import annotations

import os


def parse_allowed_client_redirect_uris(
    *,
    env: str = "MCP_ALLOWED_CLIENT_REDIRECT_URIS",
    defaults: tuple[str, ...] = (),
    require_non_empty: bool = False,
) -> list[str] | None:
    """Parse the comma-separated allow-list from ``env``.

    Returns:
        * a list of patterns when ``env`` is set to a non-empty value,
        * ``list(defaults)`` when ``env`` is unset/empty and ``defaults``
          is non-empty,
        * ``None`` when ``env`` is unset/empty and ``defaults`` is empty
          (FastMCP interprets ``None`` as "allow all" — the right choice
          when the caller wants permissive defaults).

    Raises ``ValueError`` when ``require_non_empty=True`` and the result
    would be ``None`` or an empty list. Use this for production deployments
    that want to fail fast rather than accidentally minting registrations
    for arbitrary redirect URIs (which would let an attacker DCR-register
    a malicious client and exfiltrate user tokens once a user authorizes).
    """
    raw = os.getenv(env, "").strip()
    if raw:
        out = [uri.strip() for uri in raw.split(",") if uri.strip()]
        if out:
            return out

    if defaults:
        return list(defaults)

    if require_non_empty:
        raise ValueError(
            f"{env} is required but unset/empty; set comma-separated fnmatch patterns "
            "(e.g. cursor://*,http://127.0.0.1:*/*)"
        )

    return None
