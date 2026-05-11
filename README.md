# moneta-mcp-auth

Shared Cognito/OAuth auth building blocks for [Moneta](https://github.com/Pressingly) MCP servers — currently consumed by [`plane-mcp-server`](https://github.com/Pressingly/plane-mcp-server) and [`surfsense-mcp-server`](https://github.com/Pressingly/surfsense-mcp-server).

This is **not** a framework. Each MCP server still owns its own product-specific provider subclasses, transports, and tools. This package factors out the genuinely duplicated pieces — Cognito token verification, OAuth state storage, identity-header relay, redirect-URI parsing, JSON logging, healthz + CORS + port helpers, password-fallback token caching — so a fix lands in one place.

Targets `fastmcp >= 3.2.0, < 4.0.0`.

## Install

Pin a git tag from `pyproject.toml`:

```toml
dependencies = [
    "moneta-mcp-auth @ git+https://github.com/Pressingly/moneta-mcp-auth.git@v0.1.0",
    # ...
]
```

For fast iteration in the Moneta devstack, sibling-clone this repo next to the consumer:

```
pressingly/
├── moneta-mcp-auth/
├── plane-mcp-server/
└── surfsense-mcp-server/
```

…and the devstack's `docker-compose.dev.yml` will bind-mount it into the MCP containers and `uv pip install -e` over the wheel.

## What's in the box

| Module | Public surface |
|---|---|
| `moneta_mcp_auth.cognito` | `CognitoUsernameFallbackVerifier` — `AWSCognitoTokenVerifier` that accepts both `username` and `cognito:username` claims. |
| `moneta_mcp_auth.storage` | `build_oauth_storage()` — Valkey-backed OAuth state with Fernet encryption, opt-in via `MCP_OAUTH_STORAGE_URL`. `parse_storage_url()` + `ValkeyConfig` for tests. |
| `moneta_mcp_auth.identity` | `auth_headers_for_token(token, *, upstream_is_https, claim_name="username")` — picks `Authorization: Bearer` (HTTPS upstream, goes through mPass) vs `X-Auth-Request-User` (HTTP upstream, direct docker network). `request_token()` returns the in-flight `AccessToken` or `None` in stdio mode. |
| `moneta_mcp_auth.redirects` | `parse_allowed_client_redirect_uris(env, defaults, require_non_empty)` — parses `MCP_ALLOWED_CLIENT_REDIRECT_URIS` with caller-controlled defaults. |
| `moneta_mcp_auth.env` | `JSONFormatter`, `configure_json_logging`, `configure_uvicorn_json_logging`, `resolve_log_level`, `warn_if_storage_missing_in_production`. |
| `moneta_mcp_auth.http_app` | `healthz` handler, `resolve_cors_origins`, `resolve_http_port`. |
| `moneta_mcp_auth.stdio` | `PasswordTokenCache(login_fn, ttl_seconds)` — TTL-cached JWT with serialized concurrent logins; `.get()`, `.invalidate()`. |

All public symbols are also re-exported from the package root for convenience.

## Env vars

| Variable | Used by | Default | Purpose |
|---|---|---|---|
| `MCP_OAUTH_STORAGE_URL` | `storage` | unset → file store | `redis://` / `valkey://` URL for OAuth state persistence |
| `OIDC_CLIENT_SECRET` | `storage` | — | Preferred key material for Fernet-wrapping the OAuth state |
| `MCP_JWT_SIGNING_KEY` | `storage` | — | Fallback key material (public/PKCE clients) |
| `MCP_ALLOWED_CLIENT_REDIRECT_URIS` | `redirects` | caller defaults / `None` | Comma-separated fnmatch patterns for DCR allow-list |
| `MCP_LOG_LEVEL` | `env` | — | Explicit log level override |
| `MCP_ENV` | `env`, `http_app` | `development` | Used to derive log level + CORS warnings |
| `MCP_ALLOWED_ORIGINS` | `http_app` | `*` | Comma-separated CORS allow-list |
| `MCP_HTTP_PORT` | `http_app` | `8211` | HTTP listener port |

Consumers can override any env-var name via keyword args; defaults are listed above.

## Dev

```bash
uv venv && uv pip install -e ".[dev]"
pytest
ruff check moneta_mcp_auth/ tests/
ruff format moneta_mcp_auth/ tests/
```
