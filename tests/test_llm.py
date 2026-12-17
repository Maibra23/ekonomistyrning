"""Tests for utils/llm.py.

Avoids real network calls. Mocks Streamlit secrets and env vars.
The InferenceClient itself is not exercised here; that is done in
tests/manual_llm_smoke.py.
"""
from __future__ import annotations

from unittest.mock import patch

from utils.llm import (
    DEFAULT_MODEL,
    DEFAULT_PROVIDER,
    SESSION_CALL_CAP,
    LLMUnavailableError,
    extract_numbers,
    get_active_model,
    get_hf_token,
    get_llm_config,
    is_llm_available,
    verify_grounding,
)


def test_get_hf_token_from_env(monkeypatch):
    monkeypatch.setenv("HF_TOKEN", "hf_test_value")
    with patch("utils.llm.get_hf_token.__wrapped__", create=True):
        pass
    monkeypatch.delenv("HF_TOKEN", raising=False)
    monkeypatch.setenv("HF_TOKEN", "hf_test_value")
    assert get_hf_token() == "hf_test_value"


def test_get_hf_token_missing(monkeypatch):
    monkeypatch.delenv("HF_TOKEN", raising=False)
    assert get_hf_token() is None


def test_is_llm_available_false_when_missing(monkeypatch):
    monkeypatch.delenv("HF_TOKEN", raising=False)
    assert is_llm_available() is False


def test_is_llm_available_true_with_token(monkeypatch):
    monkeypatch.setenv("HF_TOKEN", "hf_test")
    assert is_llm_available() is True


def test_get_llm_config_defaults(monkeypatch):
    monkeypatch.delenv("HF_TOKEN", raising=False)
    monkeypatch.delenv("LLM_MODEL", raising=False)
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    monkeypatch.delenv("LLM_HUMANIZER_FALLBACK", raising=False)
    config = get_llm_config()
    assert config.token is None
    assert config.model == DEFAULT_MODEL
    assert config.provider == DEFAULT_PROVIDER
    assert config.humanizer_fallback is False


def test_get_llm_config_from_env(monkeypatch):
    monkeypatch.setenv("HF_TOKEN", "hf_x")
    monkeypatch.setenv("LLM_PROVIDER", "together")
    monkeypatch.setenv("LLM_HUMANIZER_FALLBACK", "true")
    config = get_llm_config()
    assert config.token == "hf_x"
    assert config.model == DEFAULT_MODEL
    # The provider is pinned like the model; an old secret cannot unpin it.
    assert config.provider == DEFAULT_PROVIDER == "deepinfra"
    assert config.humanizer_fallback is True


def test_default_model_is_qwen3_14b():
    assert DEFAULT_MODEL == "Qwen/Qwen3-14B"
    assert get_active_model() == DEFAULT_MODEL


def test_llm_model_setting_cannot_change_the_model(monkeypatch):
    monkeypatch.delenv("HF_TOKEN", raising=False)
    for value in ("Qwen/Qwen3-8B", "Qwen/Qwen3-Next-80B-A3B-Instruct", "anything"):
        monkeypatch.setenv("LLM_MODEL", value)
        assert get_active_model() == DEFAULT_MODEL
        assert get_llm_config().model == DEFAULT_MODEL


def test_session_state_cannot_change_the_model(monkeypatch):
    import streamlit as st

    monkeypatch.setattr(st, "session_state", {"llm_model": "Qwen/Qwen3-Next-80B-A3B-Instruct"})
    assert get_active_model() == DEFAULT_MODEL


def test_extract_numbers_swedish_format():
    text = "NPV är 1 234,56 kr och kalkylräntan 8 %."
    nums = extract_numbers(text)
    assert 1234.56 in nums
    assert 8.0 in nums


def test_extract_numbers_with_nbsp():
    text = "Resultatet blir 12\u00a0345 kr."
    nums = extract_numbers(text)
    assert 12345.0 in nums


def test_extract_numbers_decimal_only():
    text = "Avkastningen är 12,5 %."
    nums = extract_numbers(text)
    assert 12.5 in nums


def test_extract_numbers_handles_negative():
    text = "Förlusten blir -1 234 kr."
    nums = extract_numbers(text)
    assert -1234.0 in nums


def test_extract_numbers_ignores_non_numeric():
    text = "Inga siffror här alls."
    nums = extract_numbers(text)
    assert nums == []


def test_verify_grounding_all_match():
    text = "NPV är 12 345 kr och IRR 9,5 %."
    expected = {"npv": 12345, "irr": 9.5}
    result = verify_grounding(text, expected)
    assert "npv" in result["matched"]
    assert "irr" in result["matched"]
    assert result["missing"] == []


def test_verify_grounding_with_tolerance():
    text = "NPV är 12 350 kr."
    expected = {"npv": 12345}
    result = verify_grounding(text, expected, tolerance=0.01)
    assert "npv" in result["matched"]


def test_verify_grounding_missing_number():
    text = "Resultatet är gott."
    expected = {"npv": 12345}
    result = verify_grounding(text, expected)
    assert "npv" in result["missing"]
    assert "npv" not in result["matched"]


def test_verify_grounding_zero_value():
    text = "Saldot är 0 kr."
    expected = {"saldo": 0}
    result = verify_grounding(text, expected)
    assert "saldo" in result["matched"]


def test_verify_grounding_fraction_accepted_as_percent():
    # The tutor cites säkerhetsmarginal as 56,2 % while the calculator
    # stores it as the fraction 0,562. This must count as grounded.
    text = "Säkerhetsmarginalen är 56,2 % vilket ger marginal."
    expected = {"sakerhetsmarginal_pct": 0.562}
    result = verify_grounding(text, expected)
    assert "sakerhetsmarginal_pct" in result["matched"]
    assert result["missing"] == []


def test_verify_grounding_fraction_also_accepts_decimal_form():
    text = "Säkerhetsmarginalen är 0,562 av volymen."
    expected = {"sakerhetsmarginal_pct": 0.562}
    result = verify_grounding(text, expected)
    assert "sakerhetsmarginal_pct" in result["matched"]


def test_verify_grounding_fraction_still_flags_wrong_value():
    text = "Säkerhetsmarginalen är 80 %."
    expected = {"sakerhetsmarginal_pct": 0.562}
    result = verify_grounding(text, expected)
    assert "sakerhetsmarginal_pct" in result["missing"]


def test_llm_unavailable_error_is_exception():
    err = LLMUnavailableError("test")
    assert isinstance(err, Exception)
    assert str(err) == "test"


def test_session_call_cap_constant():
    assert SESSION_CALL_CAP == 50


# ---------------------------------------------------------------------------
# Session cap exception
# ---------------------------------------------------------------------------

def test_llm_session_cap_error_is_subclass_of_unavailable():
    from utils.llm import LLMSessionCapError, LLMUnavailableError

    assert issubclass(LLMSessionCapError, LLMUnavailableError)


def test_llm_session_cap_error_caught_as_unavailable():
    from utils.llm import LLMSessionCapError, LLMUnavailableError

    try:
        raise LLMSessionCapError("test")
    except LLMUnavailableError as exc:
        assert isinstance(exc, LLMSessionCapError)


def test_session_cap_message_is_user_friendly_swedish():
    from utils.llm import SESSION_CAP_MESSAGE

    assert "förklaringar" in SESSION_CAP_MESSAGE.lower()
    # The copy must not promise that a reload preserves inputs: session
    # state dies on a real browser reload.
    assert "Uppdatera sidan" not in SESSION_CAP_MESSAGE
    assert "autosave" not in SESSION_CAP_MESSAGE.lower()
    # User-facing copy must not leak the LLM/tutor abstraction.
    assert "LLM" not in SESSION_CAP_MESSAGE
    assert "tutor" not in SESSION_CAP_MESSAGE.lower()


def test_cached_chat_raises_session_cap_when_used_up(monkeypatch):
    from utils import llm as llm_mod
    from utils.llm import LLMSessionCapError, cached_chat

    monkeypatch.setattr(llm_mod, "get_session_calls_remaining", lambda: 0)
    import pytest

    with pytest.raises(LLMSessionCapError):
        cached_chat("sys", "user")


# ---------------------------------------------------------------------------
# Model chain and provider routing
# ---------------------------------------------------------------------------


class _Reply:
    def __init__(self, text: str) -> None:
        message = type("M", (), {"content": text})()
        self.choices = [type("C", (), {"message": message})()]


class _HTTPError(Exception):
    def __init__(self, status: int) -> None:
        super().__init__(f"HTTP {status}")
        self.response = type("R", (), {"status_code": status})()


class _FakeInference:
    """Records the routed model ids and fails for the ones in ``failures``."""

    def __init__(self, failures: dict[str, Exception] | None = None) -> None:
        self.failures = failures or {}
        self.models: list[str] = []

    def chat_completion(self, *, messages, model, **kwargs):
        self.models.append(model)
        if model in self.failures:
            raise self.failures[model]
        return _Reply(f"svar från {model}")


def _client_with(fake: _FakeInference):
    from utils.llm import LLMClient

    client = LLMClient(token="hf_x")
    client._client = fake
    return client


def test_models_are_routed_to_deepinfra():
    from utils.llm import FALLBACK_MODEL, routed_model

    assert routed_model(DEFAULT_MODEL) == "Qwen/Qwen3-14B:deepinfra"
    assert routed_model(FALLBACK_MODEL) == "Qwen/Qwen3-Next-80B-A3B-Instruct:deepinfra"
    assert routed_model("Qwen/Qwen3-14B:together") == "Qwen/Qwen3-14B:together"
    assert routed_model(DEFAULT_MODEL, "auto") == DEFAULT_MODEL


def test_chat_uses_the_default_model_first():
    fake = _FakeInference()
    assert _client_with(fake).chat("sys", "fråga") == "svar från Qwen/Qwen3-14B:deepinfra"
    assert fake.models == ["Qwen/Qwen3-14B:deepinfra"]


def test_routes_try_nextbit_before_the_fallback_model():
    from utils.llm import ROUTES

    assert ROUTES == (
        "Qwen/Qwen3-14B:deepinfra",
        "Qwen/Qwen3-14B:nextbit",
        "Qwen/Qwen3-Next-80B-A3B-Instruct:deepinfra",
    )


def test_chat_tries_nextbit_when_deepinfra_fails():
    fake = _FakeInference({"Qwen/Qwen3-14B:deepinfra": _HTTPError(429)})
    answer = _client_with(fake).chat("sys", "fråga")
    assert answer == "svar från Qwen/Qwen3-14B:nextbit"
    assert fake.models == ["Qwen/Qwen3-14B:deepinfra", "Qwen/Qwen3-14B:nextbit"]


def test_chat_falls_back_when_both_providers_fail():
    fake = _FakeInference({
        "Qwen/Qwen3-14B:deepinfra": _HTTPError(400),
        "Qwen/Qwen3-14B:nextbit": _HTTPError(503),
    })
    answer = _client_with(fake).chat("sys", "fråga")
    assert answer == "svar från Qwen/Qwen3-Next-80B-A3B-Instruct:deepinfra"
    assert fake.models == [
        "Qwen/Qwen3-14B:deepinfra",
        "Qwen/Qwen3-14B:nextbit",
        "Qwen/Qwen3-Next-80B-A3B-Instruct:deepinfra",
    ]


def test_chat_does_not_fall_back_on_a_token_error():
    import pytest

    for status in (401, 402, 403):
        fake = _FakeInference({"Qwen/Qwen3-14B:deepinfra": _HTTPError(status)})
        with pytest.raises(LLMUnavailableError):
            _client_with(fake).chat("sys", "fråga")
        assert fake.models == ["Qwen/Qwen3-14B:deepinfra"]


def test_chat_raises_when_every_model_fails():
    import pytest

    fake = _FakeInference({
        "Qwen/Qwen3-14B:deepinfra": _HTTPError(500),
        "Qwen/Qwen3-14B:nextbit": _HTTPError(500),
        "Qwen/Qwen3-Next-80B-A3B-Instruct:deepinfra": _HTTPError(500),
    })
    with pytest.raises(LLMUnavailableError):
        _client_with(fake).chat("sys", "fråga")
    assert len(fake.models) == 3


def test_instruct_fallback_gets_no_no_think_switch():
    from utils.llm import FALLBACK_MODEL, _with_no_think

    assert _with_no_think("Fråga", FALLBACK_MODEL) == "Fråga"
    assert _with_no_think("Fråga", DEFAULT_MODEL).endswith("/no_think")
