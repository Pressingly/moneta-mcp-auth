"""Generic email/password-to-JWT cache for stdio MCP transports.

Stdio mode runs as a subprocess of an MCP client (Claude Desktop, Cursor,
…) on a developer laptop. Backends that issue short-lived JWTs from
something like ``fastapi-users`` need a way to:

1. Hold a paste-style env-var JWT as the primary path (so the developer
   just refreshes a token when one expires).
2. Optionally fall back to an email/password login, cache the resulting
   JWT for a TTL just inside the server-side expiry, and serialize
   concurrent logins so an empty cache + N parallel tool calls produce
   one login, not N.
3. Allow the HTTP client to invalidate the cache on 401 and retry once,
   handling the corner case where the cached token outlives the
   server-side token.

:class:`PasswordTokenCache` is the reusable cache + lock + retry-gate
piece. The login function is injected by the caller because the
``POST /auth/jwt/login`` URL, request shape, and response parsing are
backend-specific.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from threading import Lock

LoginFn = Callable[[], Awaitable[str]]

_DEFAULT_TTL_SECONDS = 3300  # 55 min — comfortably inside the typical 60-min JWT expiry


class PasswordTokenCache:
    """TTL-cached JWT obtained by calling ``login_fn()``.

    Two locks, by design:

    * ``_state_lock`` (``threading.Lock``) guards the cache state. Reads
      and writes are tiny; a sync lock is the right tool.
    * ``_login_lock`` (``asyncio.Lock``) serializes the actual login call
      so an empty cache + N parallel tool callers produces one
      ``POST /auth/jwt/login``, not N. Re-check the cache inside the lock —
      by the time we acquire it, an earlier caller may have already
      populated it.

    Construct one cache instance per backend per process (typically as a
    module-level singleton). It is safe to share across coroutines.
    """

    def __init__(self, login_fn: LoginFn, *, ttl_seconds: int = _DEFAULT_TTL_SECONDS) -> None:
        self._login_fn = login_fn
        # Clamp to a minimum of 60s so a misconfigured TTL can't hammer the
        # login endpoint on every tool call.
        self._ttl_seconds = max(60, ttl_seconds)
        self._token: str | None = None
        self._expires_at: float = 0.0
        self._state_lock = Lock()
        self._login_lock = asyncio.Lock()

    @property
    def ttl_seconds(self) -> int:
        return self._ttl_seconds

    def invalidate(self) -> None:
        """Drop the cached token so the next :meth:`get` forces a fresh login."""
        with self._state_lock:
            self._token = None
            self._expires_at = 0.0

    def _get_cached(self) -> str | None:
        with self._state_lock:
            if self._token and time.time() < self._expires_at:
                return self._token
        return None

    def _store(self, token: str) -> None:
        with self._state_lock:
            self._token = token
            self._expires_at = time.time() + self._ttl_seconds

    async def get(self) -> str:
        """Return a fresh-enough JWT, calling ``login_fn`` only when needed."""
        cached = self._get_cached()
        if cached:
            return cached
        async with self._login_lock:
            cached = self._get_cached()
            if cached:
                return cached
            token = await self._login_fn()
            self._store(token)
            return token
