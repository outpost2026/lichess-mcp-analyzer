"""Regression tests for the LLM coaching pipeline fix (2026-12-11)."""

from __future__ import annotations

from lichess_analyzer_mcp.config.depth import BUDGETS
from lichess_analyzer_mcp.services import coaching_base, llm_client, provider_health


def test_default_model_and_fast_budget():
    assert llm_client.PROVIDERS[0]["name"] == "OpenRouter"
    assert llm_client.PROVIDERS[0]["default_model"] == "openai/gpt-6-luna"
    assert llm_client.PROVIDER_PRICING["OpenRouter"] == {"input": 0.10, "output": 0.50}
    opencode = next(p for p in llm_client.PROVIDERS if p["name"] == "OpenCode Go")
    assert opencode["default_model"] == "glm-5.3-flash"
    assert BUDGETS["fast"]["llm_s"] == 25.0
    assert BUDGETS["fast"]["total_s"] == 75.0
    assert (
        BUDGETS["fast"]["engine_s"]
        + BUDGETS["fast"]["llm_s"]
        + BUDGETS["fast"]["io_s"]
        + BUDGETS["fast"]["reserve_s"]
        == BUDGETS["fast"]["total_s"]
    )


def test_no_configured_key_means_no_pinned_provider_and_deterministic_fallback(monkeypatch):
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("OPENCODE_API_KEY", raising=False)
    status = llm_client.get_llm_status()
    assert status["pinned_provider"] is None
    assert status["active_provider"] is None
    assert status["total_configured"] == 0


def test_legacy_providers_are_removed(monkeypatch):
    names = {p["name"] for p in llm_client.PROVIDERS}
    for legacy in ("NVIDIA", "Cerebras", "Pollinations"):
        assert legacy not in names
        assert legacy not in llm_client.PROVIDER_PRICING
    monkeypatch.setenv("NVIDIA_API_KEY", "x")
    monkeypatch.setenv("CEREBRAS_API_KEY", "x")
    monkeypatch.setenv("POLLINATIONS_API_KEY", "x")
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("OPENCODE_API_KEY", raising=False)
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    assert llm_client.list_available_providers() == []
    assert llm_client._resolve_pinned_provider() == ""
    monkeypatch.setenv("OPENCODE_API_KEY", "y")
    available = {p["provider"] for p in llm_client.list_available_providers()}
    assert available == {"OpenCode Go", "OpenCode Zen"}
    assert llm_client._resolve_pinned_provider() == "OpenCode Go"


def test_deadline_split_gives_first_provider_full_budget(monkeypatch):
    calls = []
    providers = [
        {
            "name": "FakeA",
            "api_key_var": "FAKE_A_KEY",
            "model_var": "FAKE_A_MODEL",
            "default_model": "a",
            "base_url": "https://example.invalid/v1",
        },
        {
            "name": "FakeB",
            "api_key_var": "FAKE_B_KEY",
            "model_var": "FAKE_B_MODEL",
            "default_model": "b",
            "base_url": "https://example.invalid/v1",
        },
    ]
    monkeypatch.setenv("FAKE_A_KEY", "x")
    monkeypatch.setenv("FAKE_B_KEY", "y")
    monkeypatch.setenv("LLM_PROVIDER", "")
    monkeypatch.setattr(llm_client, "PINNED_PROVIDER", "")

    def fake_call(system, user, cfg, timeout_s=None):
        calls.append((cfg["name"], timeout_s))
        return "A" * 120, {"provider": cfg["name"], "error": None}

    monkeypatch.setattr(llm_client, "PROVIDERS", providers)
    monkeypatch.setattr(llm_client, "_call_llm", fake_call)
    monkeypatch.setattr(provider_health, "should_attempt", lambda name: True)
    monkeypatch.setattr(provider_health, "record_result", lambda *a, **k: None)

    report, log, exhausted, source = coaching_base.safe_llm_call("prompt", timeout_s=10.0)
    assert source == "FakeA"
    assert exhausted is False
    assert calls[0] == ("FakeA", 10.0)


class _Response:
    status_code = 200

    def __init__(self, data):
        self._data = data

    def json(self):
        return self._data

    def raise_for_status(self):
        return None


def test_reasoning_exhausted_is_not_leaked_as_content(monkeypatch):
    captured = {}

    def fake_post(url, headers, json, timeout):
        captured["headers"] = headers
        return _Response(
            {
                "choices": [
                    {
                        "message": {
                            "content": "",
                            "reasoning": "SECRET CHAIN OF THOUGHT",
                        }
                    }
                ],
                "usage": {
                    "completion_tokens": 1200,
                    "completion_tokens_details": {"reasoning_tokens": 1200},
                },
            }
        )

    monkeypatch.setattr("httpx.post", fake_post)
    monkeypatch.setenv("NO_SUCH_KEY", "test-key")
    cfg = {
        "name": "FakeProvider",
        "api_key_var": "NO_SUCH_KEY",
        "model_var": "FAKE_MODEL",
        "default_model": "fake-model",
        "base_url": "https://example.invalid/v1",
    }
    content, log = llm_client._call_llm("system", "user", cfg, timeout_s=5.0)
    assert content in (None, "")
    assert log["reasoning_exhausted"] is True
    assert captured["headers"]["Authorization"] == "Bearer test-key"


def test_pinned_provider_prefers_openrouter_then_go(monkeypatch):
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setenv("OPENCODE_API_KEY", "x")
    assert llm_client._resolve_pinned_provider() == "OpenCode Go"
    monkeypatch.setenv("OPENROUTER_API_KEY", "or")
    assert llm_client._resolve_pinned_provider() == "OpenRouter"
    monkeypatch.delenv("OPENCODE_API_KEY", raising=False)
    assert llm_client._resolve_pinned_provider() == "OpenRouter"
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    assert llm_client._resolve_pinned_provider() == ""
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    assert llm_client._resolve_pinned_provider() == "groq"


def test_openrouter_request_headers_model_override_and_reported_cost(monkeypatch):
    captured = {}

    def fake_post(url, headers, json, timeout):
        captured["url"] = url
        captured["headers"] = headers
        captured["payload"] = json
        return _Response(
            {
                "provider": "DeepInfra",
                "choices": [{"message": {"content": "A" * 120}}],
                "usage": {
                    "prompt_tokens": 100,
                    "completion_tokens": 20,
                    "cost": 0.00043,
                },
            }
        )

    monkeypatch.setattr("httpx.post", fake_post)
    monkeypatch.setenv("OPENROUTER_API_KEY", "or-key")
    monkeypatch.setenv("OPENROUTER_MODEL", "openai/gpt-oss-120b")
    cfg = next(p for p in llm_client.PROVIDERS if p["name"] == "OpenRouter")
    content, log = llm_client._call_llm("system", "user", cfg, timeout_s=5.0)
    assert content == "A" * 120
    assert captured["url"] == "https://openrouter.ai/api/v1/chat/completions"
    assert captured["headers"]["Authorization"] == "Bearer or-key"
    assert captured["headers"]["X-Title"] == "lichess-analyzer-mcp"
    assert "x-opencode-session" not in captured["headers"]
    assert captured["payload"]["model"] == "openai/gpt-oss-120b"
    assert captured["payload"]["provider"] == {
        "order": ["OpenAI"],
        "allow_fallbacks": True,
    }
    assert "reasoning_effort" not in captured["payload"]
    assert log["provider"] == "OpenRouter"
    assert log["model"] == "openai/gpt-oss-120b"
    assert log["provider_route"] == "DeepInfra"
    assert log["reported_cost_usd"] == 0.00043
    assert log["cost_usd"] == 0.00043
    assert log["cost_basis"] == "provider_reported"
    assert log["error"] is None


def test_opencode_go_headers_and_allowance(monkeypatch):
    captured = {}

    def fake_post(url, headers, json, timeout):
        captured["url"] = url
        captured["headers"] = headers
        captured["payload"] = json
        return _Response(
            {
                "choices": [{"message": {"content": "A" * 120}}],
                "usage": {
                    "prompt_tokens": 10,
                    "completion_tokens": 20,
                    "opencode": {
                        "billing_source": "go",
                        "allowance": 0.00037,
                        "list_cost": 0.001,
                    },
                },
            }
        )

    monkeypatch.setattr("httpx.post", fake_post)
    monkeypatch.setenv("OPENCODE_API_KEY", "x")
    cfg = next(p for p in llm_client.PROVIDERS if p["name"] == "OpenCode Go")
    content, log = llm_client._call_llm("system", "user", cfg, timeout_s=5.0)
    assert content == "A" * 120
    assert captured["url"] == "https://opencode.ai/inference/go/openai/v1/chat/completions"
    assert captured["headers"]["User-Agent"] == "lichess-analyzer-mcp/1.0"
    assert captured["headers"]["x-opencode-session"].startswith("ses_")
    assert captured["payload"]["reasoning_effort"] == "low"
    assert log["opencode"]["billing_source"] == "go"
    assert log["opencode"]["allowance"] == 0.00037
    # Go draws from subscription; list_cost is the comparable API price.
    assert log["cost_usd"] == 0.001
    assert log["cost_basis"] == "opencode_list_cost"
    assert log["allowance_usd"] == 0.00037


def test_pinned_provider_is_exposed_and_limits_cascade(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "y")
    monkeypatch.setattr(provider_health, "should_attempt", lambda name: True)
    monkeypatch.setattr(provider_health, "record_result", lambda *a, **k: None)
    seen = []

    def fake_call(system, user, cfg, timeout_s=None):
        seen.append(cfg["name"])
        return "A" * 120, {"provider": cfg["name"], "error": None}

    monkeypatch.setattr(llm_client, "_call_llm", fake_call)
    monkeypatch.setattr(llm_client, "PINNED_PROVIDER", "groq")
    coaching_base.safe_llm_call("prompt", timeout_s=10.0)
    assert seen == ["Groq"]
    assert llm_client.get_llm_status()["pinned_provider"] == "groq"


class _StatusResponse(_Response):
    def __init__(self, data, status_code=200):
        super().__init__(data)
        self.status_code = status_code


def _fake_cfg():
    return {
        "name": "FakeProvider",
        "api_key_var": "NO_SUCH_KEY",
        "model_var": "FAKE_MODEL",
        "default_model": "fake-model",
        "base_url": "https://example.invalid/v1",
    }


def test_5xx_retries_once_with_short_backoff(monkeypatch):
    calls = []
    responses = [
        _StatusResponse({}, 503),
        _Response({"choices": [{"message": {"content": "A" * 120}}]}),
    ]

    def fake_post(url, headers, json, timeout):
        calls.append(timeout)
        return responses[len(calls) - 1]

    monkeypatch.setattr("httpx.post", fake_post)
    monkeypatch.setattr(llm_client, "LLM_RETRY_BACKOFF_S", 0.0)
    monkeypatch.setenv("NO_SUCH_KEY", "test-key")
    content, log = llm_client._call_llm("system", "user", _fake_cfg(), timeout_s=5.0)
    assert content == "A" * 120
    assert len(calls) == 2
    assert log["attempts"] == 2
    assert log["retry_statuses"] == [503]
    assert log["error"] is None
    assert log["latency_s"] >= 0.0


def test_5xx_persistent_fails_after_retry(monkeypatch):
    calls = []

    def fake_post(url, headers, json, timeout):
        calls.append(1)
        return _StatusResponse({}, 503)

    monkeypatch.setattr("httpx.post", fake_post)
    monkeypatch.setattr(llm_client, "LLM_RETRY_BACKOFF_S", 0.0)
    monkeypatch.setenv("NO_SUCH_KEY", "test-key")
    content, log = llm_client._call_llm("system", "user", _fake_cfg(), timeout_s=5.0)
    assert content is None
    assert len(calls) == 2
    assert log["http_status"] == 503
    assert log["error"] == "Server error (503) — FakeProvider"


def test_finish_reason_length_is_rejected_as_truncated(monkeypatch):
    def fake_post(url, headers, json, timeout):
        return _Response(
            {
                "choices": [
                    {
                        "message": {"content": "## Co se stalo\nHra 1-0. Pokra"},
                        "finish_reason": "length",
                    }
                ]
            }
        )

    monkeypatch.setattr("httpx.post", fake_post)
    monkeypatch.setenv("NO_SUCH_KEY", "test-key")
    content, log = llm_client._call_llm("system", "user", _fake_cfg(), timeout_s=5.0)
    assert content is None
    assert log["finish_reason"] == "length"
    assert log["truncated"] is True
    assert "truncated" in log["error"].lower()


def test_latency_summary_p50_p95():
    values = [
        {"latency_s": 0.4},
        {"latency_s": 1.2},
        {"latency_s": 2.0},
        {"latency_s": 3.6},
        {},
        {"latency_s": True},
        {"latency_s": None},
    ]
    summary = llm_client.latency_summary(values)
    assert summary == {"n": 4, "p50": 1.2, "p95": 3.6, "max": 3.6}
    assert llm_client.latency_summary([]) == {"n": 0, "p50": None, "p95": None, "max": None}
