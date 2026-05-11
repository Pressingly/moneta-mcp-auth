"""Unit tests for :mod:`moneta_mcp_auth.storage`.

These cover the pure-Python parsing and env-validation paths; the
``ValkeyStore`` construction itself is exercised end-to-end in the
consumer repos against the devstack Valkey instance.
"""

from __future__ import annotations

import pytest

from moneta_mcp_auth.storage import ValkeyConfig, build_oauth_storage, parse_storage_url


class TestParseStorageUrl:
    def test_minimal_redis_url(self):
        cfg = parse_storage_url("redis://valkey:6379")
        assert cfg == ValkeyConfig(host="valkey", port=6379, db=0, username=None, password=None)

    def test_valkey_scheme_accepted(self):
        cfg = parse_storage_url("valkey://valkey:6379/11")
        assert cfg.db == 11

    def test_db_path_parsed(self):
        cfg = parse_storage_url("redis://valkey:6379/11")
        assert cfg.db == 11

    def test_user_password(self):
        cfg = parse_storage_url("redis://user:pw@valkey:6380/3")
        assert cfg == ValkeyConfig(host="valkey", port=6380, db=3, username="user", password="pw")

    def test_default_port_when_missing(self):
        cfg = parse_storage_url("redis://valkey/0")
        assert cfg.port == 6379

    def test_rejects_other_schemes(self):
        with pytest.raises(ValueError, match="scheme must be redis"):
            parse_storage_url("https://valkey:6379/0")

    def test_rejects_missing_host(self):
        with pytest.raises(ValueError, match="missing a hostname"):
            parse_storage_url("redis://:6379/0")

    def test_rejects_non_numeric_db(self):
        with pytest.raises(ValueError, match="numeric DB index"):
            parse_storage_url("redis://valkey:6379/not-a-number")


class TestBuildOauthStorage:
    def test_returns_none_when_env_unset(self, monkeypatch):
        monkeypatch.delenv("MCP_OAUTH_STORAGE_URL", raising=False)
        assert build_oauth_storage() is None

    def test_returns_none_when_env_blank(self, monkeypatch):
        monkeypatch.setenv("MCP_OAUTH_STORAGE_URL", "   ")
        assert build_oauth_storage() is None

    def test_raises_when_url_set_but_no_key_material(self, monkeypatch):
        monkeypatch.setenv("MCP_OAUTH_STORAGE_URL", "redis://valkey:6379/11")
        monkeypatch.delenv("OIDC_CLIENT_SECRET", raising=False)
        monkeypatch.delenv("MCP_JWT_SIGNING_KEY", raising=False)
        with pytest.raises(ValueError, match="Fernet encryption key"):
            build_oauth_storage()

    def test_raises_when_url_malformed(self, monkeypatch):
        monkeypatch.setenv("MCP_OAUTH_STORAGE_URL", "https://valkey:6379/0")
        monkeypatch.setenv("OIDC_CLIENT_SECRET", "test-secret")
        with pytest.raises(ValueError, match="scheme must be redis"):
            build_oauth_storage()

    def test_custom_env_var_name(self, monkeypatch):
        monkeypatch.setenv("MY_STORAGE_URL", "redis://valkey:6379/0")
        monkeypatch.delenv("MCP_OAUTH_STORAGE_URL", raising=False)
        # Custom env name with no key material still raises (validates we read MY_STORAGE_URL, not the default)
        monkeypatch.delenv("OIDC_CLIENT_SECRET", raising=False)
        monkeypatch.delenv("MCP_JWT_SIGNING_KEY", raising=False)
        with pytest.raises(ValueError, match="Fernet encryption key"):
            build_oauth_storage(env="MY_STORAGE_URL")

    def test_default_env_returns_none_when_only_custom_set(self, monkeypatch):
        monkeypatch.setenv("MY_STORAGE_URL", "redis://valkey:6379/0")
        monkeypatch.delenv("MCP_OAUTH_STORAGE_URL", raising=False)
        # Default env is unset → returns None (proves we don't read MY_STORAGE_URL by accident)
        assert build_oauth_storage() is None

    def test_custom_key_material_envs(self, monkeypatch):
        monkeypatch.setenv("MCP_OAUTH_STORAGE_URL", "redis://valkey:6379/0")
        monkeypatch.delenv("OIDC_CLIENT_SECRET", raising=False)
        monkeypatch.delenv("MCP_JWT_SIGNING_KEY", raising=False)
        monkeypatch.delenv("MY_KEY", raising=False)
        with pytest.raises(ValueError, match=r"\['MY_KEY'\]"):
            build_oauth_storage(key_material_envs=("MY_KEY",))

    def test_first_listed_key_material_env_wins(self, monkeypatch):
        """When both are set, the first env in ``key_material_envs`` wins.

        The default order is (OIDC_CLIENT_SECRET, MCP_JWT_SIGNING_KEY) —
        confidential clients (with a real client secret) are the typical
        prod setup; the signing key is the public/PKCE fallback. Spy on
        ``derive_jwt_key`` to capture the material fed into HKDF.
        """
        pytest.importorskip("glide")
        from moneta_mcp_auth import storage as storage_module

        monkeypatch.setenv("MCP_OAUTH_STORAGE_URL", "redis://valkey:6379/11")
        monkeypatch.setenv("OIDC_CLIENT_SECRET", "preferred-client-secret")
        monkeypatch.setenv("MCP_JWT_SIGNING_KEY", "should-be-ignored")

        real_derive = storage_module.derive_jwt_key
        captured: list[str] = []

        def spy(*, high_entropy_material: str, salt: str) -> bytes:
            captured.append(high_entropy_material)
            return real_derive(high_entropy_material=high_entropy_material, salt=salt)

        monkeypatch.setattr(storage_module, "derive_jwt_key", spy)
        build_oauth_storage()
        assert captured == ["preferred-client-secret"]
