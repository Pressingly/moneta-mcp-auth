"""Per-request identity headers for upstream backend calls.

In HTTP mode FastMCP's ``AWSCognitoProvider`` validates the inbound
Bearer against the Cognito user pool's JWKS and exposes the filtered
claims via :func:`fastmcp.server.dependencies.get_access_token`. There
are two supported ways to relay that identity to a downstream service:

* **HTTPS upstream** (request traverses Traefik + mPass) — Traefik strips
  ``X-Auth-Request-*`` headers, so we forward the validated Cognito
  Bearer untouched and let oauth2-proxy validate it (against the same
  JWKS) and set ``X-Auth-Request-User`` itself before the request
  reaches the app.
* **HTTP upstream** (direct on the docker network with no Traefik in the
  path) — we inject ``X-Auth-Request-User`` ourselves from the validated
  token's username claim. The Cognito Bearer is *not* forwarded; trust
  is the docker network boundary.

Callers pick which to use with the ``upstream_is_https`` flag on
:func:`auth_headers_for_token`. The recommended pattern is to derive that
flag from the ``*_BASE_URL`` env var the caller already uses, e.g.::

    upstream_is_https = os.getenv("SURFSENSE_BASE_URL", "").startswith("https://")
    headers = auth_headers_for_token(token, upstream_is_https=upstream_is_https)
"""

from __future__ import annotations

from fastmcp.server.auth.auth import AccessToken
from fastmcp.server.dependencies import get_access_token


def request_token() -> AccessToken | None:
    """Return the FastMCP-validated access token for the in-flight HTTP request.

    Returns ``None`` outside an HTTP request scope (i.e. in stdio mode), where
    ``get_access_token()`` raises ``RuntimeError`` because there's no auth
    context to read from. Callers use the ``None`` return as the signal to
    fall back to stdio JWT resolution.
    """
    try:
        return get_access_token()
    except RuntimeError:
        return None


def username_header(token: AccessToken, *, claim_name: str = "username") -> dict[str, str]:
    """Build ``{X-Auth-Request-User: <username>}`` from a validated token.

    Used on the trusted internal-DNS path (HTTP upstream). Raises
    ``RuntimeError`` with an actionable message if the username claim is
    missing or non-string. We fail fast rather than silently send a request
    with no identity, because a header-less request would be auto-provisioned
    as some other (anonymous-ish) user on the backend.

    ``claim_name`` defaults to ``"username"`` (Cognito access token shape).
    Callers using ID tokens directly can pass ``"cognito:username"`` instead,
    but the recommended path is to validate with
    :class:`moneta_mcp_auth.cognito.CognitoUsernameFallbackVerifier`, which
    normalizes both claim names to ``username``.
    """
    claims = token.claims or {}
    username = claims.get(claim_name)
    if not isinstance(username, str) or not username:
        raise RuntimeError(
            f"Cognito {claim_name!r} claim missing on validated token — cannot identify "
            "the upstream user. Check the Cognito user pool's user_id_claim and that "
            "CognitoUsernameFallbackVerifier (or equivalent) is in use."
        )
    return {"X-Auth-Request-User": username}


def bearer_header(token: AccessToken) -> dict[str, str]:
    """Forward the validated Cognito Bearer to oauth2-proxy / mPass.

    Used on the public-URL path (HTTPS upstream). Traefik's
    ``strip-auth-headers`` middleware removes any ``X-Auth-Request-*`` we
    might inject, so identity has to ride the standard ``Authorization``
    header for oauth2-proxy to pick up. ``token.token`` is the raw JWT
    string FastMCP's verifier already validated against the Cognito JWKS,
    so oauth2-proxy will validate the same JWT against the same JWKS and
    accept it.
    """
    raw = token.token
    if not raw:
        raise RuntimeError(
            "Validated AccessToken has no raw token string — cannot forward "
            "to oauth2-proxy. This means the verifier produced a token without "
            "preserving the original JWT, which should not happen."
        )
    return {"Authorization": f"Bearer {raw}"}


def auth_headers_for_token(
    token: AccessToken,
    *,
    upstream_is_https: bool,
    claim_name: str = "username",
) -> dict[str, str]:
    """Pick the relay strategy based on whether the call goes through mPass.

    ``upstream_is_https=True`` (request goes through Traefik+mPass) →
    :func:`bearer_header`; ``False`` (direct docker-network call) →
    :func:`username_header` with ``claim_name`` (default ``"username"``).
    """
    if upstream_is_https:
        return bearer_header(token)
    return username_header(token, claim_name=claim_name)
