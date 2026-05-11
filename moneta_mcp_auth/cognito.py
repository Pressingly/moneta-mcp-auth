"""Cognito token verifier with ``username`` / ``cognito:username`` fallback.

Cognito issues two token shapes that both ``AWSCognitoProvider`` consumers
have to read identity from:

- **Access tokens** carry the username under the ``username`` claim.
- **ID tokens** carry it under ``cognito:username`` (and oauth2-proxy in
  the Moneta devstack is configured with ``--user-id-claim=cognito:username``
  to match the cookie flow).

FastMCP's stock :class:`AWSCognitoTokenVerifier` only reads one of those.
``CognitoUsernameFallbackVerifier`` reads either, normalizes to ``username``
in the returned ``AccessToken.claims``, and drops every other claim — the
filtered shape (``sub``, ``username``, ``cognito:groups``) is the union
of what plane-mcp and surfsense-mcp actually use downstream. Callers that
need additional claims should extend the dict in their own provider
subclass (see ``plane_mcp.cognito_http._PlaneCognitoProvider``).
"""

from __future__ import annotations

from fastmcp.server.auth.auth import AccessToken
from fastmcp.server.auth.providers.aws import AWSCognitoTokenVerifier
from fastmcp.server.auth.providers.jwt import JWTVerifier


class CognitoUsernameFallbackVerifier(AWSCognitoTokenVerifier):
    """Accept both Cognito access-token (``username``) and ID-token (``cognito:username``) shapes."""

    async def verify_token(self, token: str) -> AccessToken | None:
        access_token = await JWTVerifier.verify_token(self, token)
        if not access_token:
            return None
        raw = access_token.claims or {}
        username = raw.get("username") or raw.get("cognito:username")
        cognito_claims = {
            "sub": raw.get("sub"),
            "username": username,
            "cognito:groups": raw.get("cognito:groups", []),
        }
        return AccessToken(
            token=access_token.token,
            client_id=access_token.client_id,
            scopes=access_token.scopes,
            expires_at=access_token.expires_at,
            claims=cognito_claims,
        )
