"""Unit tests for :mod:`moneta_mcp_auth.stdio`."""

from __future__ import annotations

import asyncio
import time

import pytest

from moneta_mcp_auth.stdio import PasswordTokenCache


class TestPasswordTokenCache:
    async def test_first_get_calls_login(self):
        calls = 0

        async def login() -> str:
            nonlocal calls
            calls += 1
            return "token-1"

        cache = PasswordTokenCache(login, ttl_seconds=60)
        assert await cache.get() == "token-1"
        assert calls == 1

    async def test_second_get_uses_cache(self):
        calls = 0

        async def login() -> str:
            nonlocal calls
            calls += 1
            return f"token-{calls}"

        cache = PasswordTokenCache(login, ttl_seconds=60)
        assert await cache.get() == "token-1"
        assert await cache.get() == "token-1"
        assert calls == 1

    async def test_concurrent_get_serializes_login(self):
        calls = 0
        gate = asyncio.Event()

        async def login() -> str:
            nonlocal calls
            calls += 1
            await gate.wait()
            return f"token-{calls}"

        cache = PasswordTokenCache(login, ttl_seconds=60)

        # Kick off 10 concurrent gets; they should all wait on the single
        # in-flight login. Without serialization we'd see calls == 10.
        async def runner():
            return await cache.get()

        tasks = [asyncio.create_task(runner()) for _ in range(10)]
        # Yield to let all tasks reach the login lock; then release the login.
        await asyncio.sleep(0.01)
        gate.set()
        results = await asyncio.gather(*tasks)
        assert calls == 1
        assert set(results) == {"token-1"}

    async def test_invalidate_forces_new_login(self):
        calls = 0

        async def login() -> str:
            nonlocal calls
            calls += 1
            return f"token-{calls}"

        cache = PasswordTokenCache(login, ttl_seconds=60)
        assert await cache.get() == "token-1"
        cache.invalidate()
        assert await cache.get() == "token-2"
        assert calls == 2

    async def test_expired_cache_refreshes(self):
        calls = 0

        async def login() -> str:
            nonlocal calls
            calls += 1
            return f"token-{calls}"

        # ttl_seconds is clamped to 60 minimum, but we can poke the expiry
        # by reaching into internals — the test of the *behavior* (refresh on
        # expiry) doesn't care how the expiry got set.
        cache = PasswordTokenCache(login, ttl_seconds=60)
        assert await cache.get() == "token-1"
        cache._expires_at = time.time() - 1  # force expiry
        assert await cache.get() == "token-2"

    def test_ttl_clamped_to_60(self):
        async def login() -> str:
            return "x"

        cache = PasswordTokenCache(login, ttl_seconds=5)
        assert cache.ttl_seconds == 60

    def test_ttl_default(self):
        async def login() -> str:
            return "x"

        cache = PasswordTokenCache(login)
        assert cache.ttl_seconds == 3300

    async def test_login_exception_propagates(self):
        async def login() -> str:
            raise RuntimeError("login failed")

        cache = PasswordTokenCache(login, ttl_seconds=60)
        with pytest.raises(RuntimeError, match="login failed"):
            await cache.get()

    async def test_login_exception_does_not_poison_cache(self):
        attempts = 0

        async def login() -> str:
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                raise RuntimeError("flaky")
            return "token-good"

        cache = PasswordTokenCache(login, ttl_seconds=60)
        with pytest.raises(RuntimeError):
            await cache.get()
        # Second attempt should retry, not return a poisoned cached value
        assert await cache.get() == "token-good"
        assert attempts == 2
