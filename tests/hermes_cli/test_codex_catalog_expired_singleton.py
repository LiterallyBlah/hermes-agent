"""Codex catalogue reads use a live pool entry when the singleton has expired."""

import base64
import json
import time

import pytest

from hermes_cli import auth, codex_models, models


def _token(subject, expires):
    payload = json.dumps({
        "sub": subject, "exp": expires,
        "https://api.openai.com/auth": {"chatgpt_account_id": subject},
    }).encode()
    encoded = base64.urlsafe_b64encode(payload).rstrip(b"=").decode()
    return f"e30.{encoded}.test-signature"


@pytest.mark.parametrize("pool_status", ["ok", "exhausted", "dead", "expired"])
@pytest.mark.parametrize("has_singleton", [True, False])
def test_catalog_uses_healthy_pool_without_mutating_auth(tmp_path, monkeypatch, pool_status, has_singleton):
    monkeypatch.setattr("pathlib.Path.home", lambda: tmp_path)
    home = tmp_path / "profile"
    home.mkdir()
    monkeypatch.setenv("HERMES_HOME", str(home))
    singleton = _token("expired-singleton", 1)
    pooled = _token("active-account", 1 if pool_status == "expired" else time.time() + 3600)
    row = {
        "id": "active-account", "source": "manual:device_code", "auth_type": "oauth",
        "access_token": pooled, "refresh_token": "dummy-pool-refresh",
        "base_url": "https://catalog.example/codex", "last_status": pool_status,
    }
    if pool_status == "exhausted":
        row["last_error_reset_at"] = time.time() + 3600
    path = home / "auth.json"
    providers = {"openai-codex": {"tokens": {
        "access_token": singleton, "refresh_token": "dummy-singleton-refresh",
    }}} if has_singleton else {}
    original = json.dumps({
        "providers": providers,
        "credential_pool": {"openai-codex": [
            {"access_token": singleton, "last_status": "exhausted"}, row,
        ]},
    })
    path.write_text(original)
    seen = []

    def fetch(token, base_url=None):
        seen.append((token, base_url))
        return ["account-visible-model"]

    monkeypatch.setattr(codex_models, "_fetch_models_from_api", fetch)
    monkeypatch.setattr(auth, "_refresh_codex_auth_tokens", lambda *_: pytest.fail("picker refreshed OAuth"))
    result = models._codex_catalog("openai-codex", True)
    if pool_status == "ok":
        assert result == ["account-visible-model"]
        assert seen == [(pooled, row["base_url"])]
        identity = codex_models.codex_catalog_credential_identity()
        assert "active-account" in identity
        assert row["base_url"] in identity
    else:
        assert seen == []
        identity = codex_models.codex_catalog_credential_identity()
        assert identity.startswith(("expired", "missing"))
    assert path.read_text() == original
    assert not (home / "auth.lock").exists()
