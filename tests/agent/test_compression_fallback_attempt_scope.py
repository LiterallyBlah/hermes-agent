"""A failed main-model fallback must not strand future compression on that route.

Real task config and Codex pool selection reproduce the Metis case: the summary
model is available, but the main model has a model-specific entitlement block.
Only the physical auxiliary request is replaced; no provider requests are made.
"""

import base64
import json
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

import agent.auxiliary_client as aux
from agent.context_compressor import ContextCompressor
from hermes_cli.auth import read_credential_pool, write_credential_pool

MAIN = "gpt-daybreak-blue-latest"
SUMMARY = "gpt-5.6-luna"


@pytest.mark.parametrize("explicit_summary_override", [True, False])
def test_next_attempt_retries_aux_after_both_routes_fail(tmp_path, monkeypatch, explicit_summary_override):
    home = tmp_path / "hermes"
    home.mkdir()
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setenv("HERMES_HOME", str(home))
    monkeypatch.setattr(aux, "_client_cache", {})
    (home / "config.yaml").write_text(
        f"model:\n  provider: openai-codex\n  default: {MAIN}\n"
        f"auxiliary:\n  compression:\n    provider: openai-codex\n    model: {SUMMARY}\n"
    )
    payload = base64.urlsafe_b64encode(json.dumps({"exp": int(time.time()) + 86400}).encode()).rstrip(b"=").decode()
    write_credential_pool("openai-codex", [{
        "id": "scoped-test", "label": "test credential", "auth_type": "oauth",
        "priority": 0, "source": "manual:device_code",
        "access_token": f"e30.{payload}.test-signature", "refresh_token": "test-refresh",
        "model_cooldowns": {MAIN: time.time() + 3600},
    }])
    blocked = read_credential_pool("openai-codex")[0]["model_cooldowns"]
    compressor = ContextCompressor(
        model=MAIN, provider="openai-codex", quiet_mode=True,
        config_context_length=272000,
        summary_model_override=SUMMARY if explicit_summary_override else "",
    )
    messages = [{"role": "user", "content": "Inspect the ticket renderer."},
                {"role": "assistant", "content": "The checks are recorded."}]

    def response(text):
        return SimpleNamespace(choices=[SimpleNamespace(
            message=SimpleNamespace(content=text), finish_reason="stop")])

    with patch.object(aux, "_resolve_call_client", wraps=aux._resolve_call_client) as routes, patch.object(
        aux, "_relay_sync_completion", side_effect=[response(" "), response("Recovered summary of the ticket renderer checks.")]
    ) as network:
        assert compressor._generate_summary(messages) is None
        assert "no credentials were found" in compressor._last_summary_error
        assert network.call_count == 1  # The blocked main model never reaches the network.
        compressor._summary_failure_cooldown_until = 0  # Advance to the next admitted attempt, without sleeping.
        summary = compressor._generate_summary(messages)

    assert summary is not None and "Recovered summary" in summary
    assert [c.kwargs["resolved_model"] for c in routes.call_args_list] == [SUMMARY, MAIN, SUMMARY]
    assert network.call_count == 2
    assert compressor._last_summary_error is None
    assert read_credential_pool("openai-codex")[0]["model_cooldowns"] == blocked
    aux.shutdown_cached_clients()


@pytest.mark.parametrize("superseded", [False, True])
def test_cancelled_main_retry_restores_only_its_own_route(monkeypatch, superseded):
    from agent.conversation_compression import (
        _COMPRESSOR_ATTEMPT_GENERATION, _claim_compressor_attempt,
        _mark_compressor_working_attempt,
    )

    compressor = ContextCompressor(
        model=MAIN, provider="openai-codex", quiet_mode=True,
        config_context_length=272000, summary_model_override=SUMMARY,
    )
    generation = _claim_compressor_attempt(compressor)
    _mark_compressor_working_attempt(compressor, generation)
    token = _COMPRESSOR_ATTEMPT_GENERATION.set(generation)

    def cancel_retry(*args, **kwargs):
        assert compressor._summary_model_fallen_back is True
        assert compressor.summary_model == ""
        if superseded:
            newer = _claim_compressor_attempt(compressor)
            _mark_compressor_working_attempt(compressor, newer)
            compressor.summary_model = "replacement-summary-model"
        raise aux.AuxiliaryExplicitCancellation()

    monkeypatch.setattr(compressor, "_generate_summary", cancel_retry)
    try:
        with pytest.raises(aux.AuxiliaryExplicitCancellation):
            compressor._on_summary_failure(RuntimeError("empty content"), [], None, "")
    finally:
        _COMPRESSOR_ATTEMPT_GENERATION.reset(token)

    assert compressor.summary_model == ("replacement-summary-model" if superseded else SUMMARY)
    assert compressor._summary_model_fallen_back is superseded
