"""Multi-stage narrative pipeline and explicit provider/model selection."""

from __future__ import annotations

import pytest

from lichess_analyzer_mcp.services import coaching_base, llm_client
from lichess_analyzer_mcp.services.narrative_pipeline import (
    NARRATIVE_EDITOR_SYSTEM_PROMPT,
    narrative_engine_policy_key,
    narrative_profile_cache_key,
    narrative_profile_options,
    normalize_narrative_depth,
    resolve_narrative_selection,
    run_narrative_pipeline,
)
from lichess_analyzer_mcp.services.narrative_vector import build_narrative_vector_v2


def test_shared_cache_identity_helpers_are_single_source():
    assert narrative_profile_cache_key("compact", "deepseek", False) == "deepseek"
    assert narrative_profile_cache_key("deep", "a>b", True) == "a>b|hist=1"
    assert narrative_profile_cache_key("deep", "a>b", False) == "a>b|hist=0"
    # Display provenance labels change on cache hit; the identity token must not.
    assert narrative_engine_policy_key(14) == "d14n150k"
    assert narrative_engine_policy_key(18) == narrative_engine_policy_key(18)


def test_profile_selection_is_allowlisted_and_canonical():
    luna = resolve_narrative_selection("luna")
    assert luna == {
        "profile": "luna",
        "provider": "OpenRouter",
        "model": "openai/gpt-6-luna",
    }
    custom = resolve_narrative_selection("default", provider="opencode_go", model="glm-5.3-flash")
    assert custom == {
        "profile": "custom",
        "provider": "OpenCode Go",
        "model": "glm-5.3-flash",
    }
    with pytest.raises(ValueError, match="unknown_narrative_profile"):
        resolve_narrative_selection("nope")
    with pytest.raises(ValueError, match="unknown_narrative_provider"):
        resolve_narrative_selection("default", provider="Unknown", model="x")
    with pytest.raises(ValueError, match="narrative_model_requires_provider"):
        resolve_narrative_selection("default", model="x")
    with pytest.raises(ValueError, match="invalid_narrative_model"):
        resolve_narrative_selection("default", provider="OpenRouter", model="bad model")


def test_new_model_candidates_are_allowlisted_and_provider_bound():
    expected = {
        "deepseek": ("OpenCode Go", "deepseek-v4.1-flash"),
        "big_pickle": ("OpenCode Zen", "big-pickle"),
        "sonnet": ("OpenRouter", "anthropic/claude-sonnet-5.6"),
        "mimo": ("OpenRouter", "xiaomi/mimo-v2.6-flash"),
        "mistral": ("OpenRouter", "mistralai/mistral-large-2512"),
    }
    for profile, (provider, model) in expected.items():
        selection = resolve_narrative_selection(profile)
        assert selection == {"profile": profile, "provider": provider, "model": model}
    options = {item["id"]: item for item in narrative_profile_options()}
    assert set(expected) <= set(options)
    assert all("api_key" not in str(item).lower() for item in options.values())


def test_openrouter_overflow_profiles_are_allowlisted_and_catalogue_is_not_contract():
    """OpenRouter fallback models (OpenCode Go limits) live in the profile catalogue.

    The catalogue is configuration: it must resolve to OpenRouter and must not
    be part of the narrative contract source hash (adding a model never
    invalidates cached narratives).
    """
    import inspect

    from lichess_analyzer_mcp.services import narrative_profiles, narrative_v2
    from lichess_analyzer_mcp.services.narrative_pipeline import PROFILE_DEFINITIONS

    overflow = {
        "glm_or": "z-ai/glm-5.3-flash",
        "glm_free": "z-ai/glm-5.3:free",
        "gemini_flash": "google/gemini-3.8-flash",
        "gemini_lite": "google/gemini-3.1-flash-lite",
        "qwen_flash": "qwen/qwen3.8-flash",
        "kimi_flash": "moonshotai/kimi-k3.2-flash",
        "mistral_flash": "mistralai/mistral-5-flash",
        "grok": "x-ai/grok-4.3",
    }
    for profile, model in overflow.items():
        assert resolve_narrative_selection(profile) == {
            "profile": profile,
            "provider": "OpenRouter",
            "model": model,
        }
    # deepseek-v4.1-flash-1214 via OpenRouter stays out (documented reasoning
    # budget risk); it is only offered through the OpenCode Go `deepseek` profile.
    assert all(
        item["model"] != "deepseek/deepseek-v4.1-flash-1214"
        for item in PROFILE_DEFINITIONS.values()
    )
    # Pipeline re-exports the same dict object the catalogue owns.
    assert PROFILE_DEFINITIONS is narrative_profiles.PROFILE_DEFINITIONS
    source = inspect.getsource(narrative_v2._contract_source_hash)
    assert "narrative_profiles.py" not in source
    assert '"narrative_pipeline.py"' in source
    options = {item["id"]: item for item in narrative_profile_options()}
    assert set(overflow) <= set(options)
    assert all(options[name]["provider"] == "OpenRouter" for name in overflow)


def test_depth_and_profile_options_are_safe(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "x")
    monkeypatch.delenv("OPENCODE_API_KEY", raising=False)
    assert normalize_narrative_depth("") == "compact"
    assert normalize_narrative_depth("DEEP") == "deep"
    with pytest.raises(ValueError, match="unknown_narrative_depth"):
        normalize_narrative_depth("gold")
    options = {item["id"]: item for item in narrative_profile_options()}
    assert options["default"]["available"] is True
    assert options["luna"]["available"] is True
    assert options["glm"]["available"] is False
    assert "model" in options["luna"] and "api_key" not in str(options).lower()


def _fake_stage(calls, responses):
    def call(system, user, selection, timeout_s):
        calls.append((system, user, selection, timeout_s))
        index = min(len(calls) - 1, len(responses) - 1)
        return responses[index]

    return call


def test_compact_depth_is_a_single_call():
    calls = []
    draft = "## Co se stalo\nText."
    result = run_narrative_pipeline(
        "prompt",
        "system",
        "FACTS",
        1600,
        depth="compact",
        call_stage=_fake_stage(calls, [(draft, [{"provider": "P"}], False, "P")]),
    )
    assert result["report"] == draft
    assert result["provider"] == "P"
    assert result["exhausted"] is False
    assert len(calls) == 1
    assert len(result["stages"]) == 1
    assert result["stages"][0]["stage"] == "draft"


def test_deep_depth_uses_factual_editor_and_keeps_its_output():
    calls = []
    draft = "## Co se stalo\nNávrh s nepodloženou příčinou."
    edited = "## Co se stalo\nFakta mechanismus neuvádějí."
    result = run_narrative_pipeline(
        "user prompt",
        "system prompt",
        "Výsledek: 1-0.",
        1600,
        depth="deep",
        call_stage=_fake_stage(
            calls,
            [
                (draft, [{"provider": "Draft", "model": "d"}], False, "Draft"),
                (edited, [{"provider": "Editor", "model": "e"}], False, "Editor"),
            ],
        ),
        draft_selection={"provider": "Draft", "model": "d"},
        editor_selection={"provider": "Editor", "model": "e"},
        timeout_s=30.0,
    )
    assert result["report"] == edited
    assert result["provider"] == "Editor"
    assert result["exhausted"] is False
    assert [stage["stage"] for stage in result["stages"]] == ["draft", "editor"]
    assert len(result["cascade_log"]) == 2
    assert len(calls) == 2
    assert calls[0][0] == "system prompt"
    assert calls[1][0] == NARRATIVE_EDITOR_SYSTEM_PROMPT
    assert "Výsledek: 1-0." in calls[1][1]
    assert draft in calls[1][1]
    assert calls[1][2] == {"provider": "Editor", "model": "e"}


def _claim_vector():
    meta = {
        "result": "0-1",
        "color": "white",
        "opening": "Vienna Game",
        "time_control": "180+2",
        "acpl": 41.1,
    }
    moves = [
        {
            "ply": 45,
            "san": "Qxb7",
            "classification": "blunder",
            "cp_loss": 420,
            "phase": "middlegame",
            "win_prob_before": 0.62,
            "win_prob_after": 0.18,
            "best_move_san": "Qd2",
            "played_rank": 6,
        }
    ]
    return build_narrative_vector_v2(meta, moves)


def test_deep_pipeline_audits_draft_and_final_against_vector():
    vector = _claim_vector()
    calls = []
    draft = "Prohráls jako bílý, ale 23. Qxb7 a číslo 777."
    edited = "Prohráls jako bílý, 23. Qxb7 byla chyba, správně bylo 23. Qd2."
    result = run_narrative_pipeline(
        "prompt",
        "system",
        "FACTS\n23. Qxb7\n23. Qd2",
        1600,
        depth="deep",
        call_stage=_fake_stage(
            calls,
            [
                (draft, [{"provider": "Draft"}], False, "Draft"),
                (edited, [{"provider": "Editor"}], False, "Editor"),
            ],
        ),
        timeout_s=30.0,
        vector=vector,
    )
    audit = result["claim_audit"]
    assert audit["version"] == "0.3"
    assert audit["vector_hash"] == vector["hash"]
    assert audit["draft"]["violations"] == ["claim_number:777"]
    assert audit["draft"]["summary"]["unsupported"] == 1
    assert audit["final"]["violations"] == []
    assert audit["final"]["summary"]["unsupported"] == 0
    assert audit["violations"] == []
    assert result["report"] == edited


def test_compact_pipeline_never_audits_claims():
    calls = []
    draft = "## Co se stalo\nText."
    result = run_narrative_pipeline(
        "prompt",
        "system",
        "FACTS",
        1600,
        depth="compact",
        call_stage=_fake_stage(calls, [(draft, [{"provider": "P"}], False, "P")]),
        vector=_claim_vector(),
    )
    assert result["claim_audit"] is None


def test_deep_pipeline_uses_custom_editor_prompt_and_margin():
    calls = []
    draft = "## Hlavní diagnóza\nText."
    edited = "## Hlavní diagnóza\nUpraveno."
    result = run_narrative_pipeline(
        "prompt",
        "system",
        "FACTS",
        3200,
        depth="deep",
        call_stage=_fake_stage(
            calls,
            [
                (draft, [{"provider": "D"}], False, "D"),
                (edited, [{"provider": "E"}], False, "E"),
            ],
        ),
        timeout_s=30.0,
        editor_system_prompt="DEEP EDITOR SYSTEM",
        editor_char_margin=200,
    )
    assert calls[1][0] == "DEEP EDITOR SYSTEM"
    assert "LIMIT: nejvýše 3000 znaků." in calls[1][1]
    assert result["report"] == edited


def test_deep_editor_prompt_keeps_blueprint_and_caveats():
    from lichess_analyzer_mcp.services.narrative_pipeline import (
        NARRATIVE_DEEP_EDITOR_SYSTEM_PROMPT,
    )
    from lichess_analyzer_mcp.services.narrative_v2 import DEEP_HEADINGS

    for heading in DEEP_HEADINGS:
        assert heading in NARRATIVE_DEEP_EDITOR_SYSTEM_PROMPT
    assert "možné" in NARRATIVE_DEEP_EDITOR_SYSTEM_PROMPT
    assert "pokračování" in NARRATIVE_DEEP_EDITOR_SYSTEM_PROMPT
    assert "obecný návyk" in NARRATIVE_DEEP_EDITOR_SYSTEM_PROMPT
    assert "Cvičení (10 minut)" in NARRATIVE_DEEP_EDITOR_SYSTEM_PROMPT


def test_deep_depth_falls_back_to_draft_when_editor_fails():
    calls = []
    draft = "## Co se stalo\nText."
    result = run_narrative_pipeline(
        "prompt",
        "system",
        "FACTS",
        1600,
        depth="deep",
        call_stage=_fake_stage(
            calls,
            [
                (draft, [{"provider": "Draft"}], False, "Draft"),
                (None, [{"provider": "Editor", "error": "timeout"}], True, "Editor"),
            ],
        ),
        timeout_s=30.0,
    )
    assert result["report"] == draft
    assert result["provider"] == "Draft"
    assert result["exhausted"] is False
    assert len([stage for stage in result["stages"] if stage["stage"] == "editor"]) == 1
    assert len(calls) == 2


def test_deep_depth_does_not_edit_unusable_draft():
    calls = []
    result = run_narrative_pipeline(
        "prompt",
        "system",
        "FACTS",
        1600,
        depth="deep",
        call_stage=_fake_stage(calls, [(None, [{"error": "no key"}], True, "deterministic")]),
        timeout_s=30.0,
    )
    assert result["report"] is None
    assert result["exhausted"] is True
    assert len(calls) == 1


def test_safe_llm_call_explicit_provider_and_model_bounds_cascade(monkeypatch):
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
    calls = []
    monkeypatch.setattr(llm_client, "PROVIDERS", providers)
    monkeypatch.setattr(
        "lichess_analyzer_mcp.services.provider_health.should_attempt", lambda name: True
    )
    monkeypatch.setattr(
        "lichess_analyzer_mcp.services.provider_health.record_result", lambda *a, **k: None
    )
    monkeypatch.setenv("FAKE_A_KEY", "a-key")
    monkeypatch.setenv("FAKE_B_KEY", "b-key")
    monkeypatch.setattr(llm_client, "PINNED_PROVIDER", "FakeA")

    def fake_call(system, user, cfg, timeout_s=None, model_override=None):
        calls.append((cfg["name"], model_override))
        return "A" * 120, {"provider": cfg["name"], "error": None}

    monkeypatch.setattr(llm_client, "_call_llm", fake_call)
    report, log, exhausted, source = coaching_base.safe_llm_call(
        "prompt", timeout_s=10.0, provider_name="FakeB", model="custom-model"
    )
    assert report == "A" * 120
    assert exhausted is False
    assert source == "FakeB"
    assert calls == [("FakeB", "custom-model")]


def test_safe_llm_call_explicit_provider_without_key_does_not_use_other_provider(monkeypatch):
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
    monkeypatch.setattr(llm_client, "PROVIDERS", providers)
    monkeypatch.setenv("FAKE_A_KEY", "a-key")
    monkeypatch.delenv("FAKE_B_KEY", raising=False)
    monkeypatch.setattr(llm_client, "PINNED_PROVIDER", "FakeA")
    calls = []
    monkeypatch.setattr(
        llm_client,
        "_call_llm",
        lambda *a, **k: calls.append((a, k)) or ("x" * 120, {"provider": "X", "error": None}),
    )
    _report, log, exhausted, source = coaching_base.safe_llm_call(
        "prompt", timeout_s=10.0, provider_name="FakeB", model="custom"
    )
    assert calls == []
    assert exhausted is True
    assert source in ("deterministic", "data_dump")
    assert any(entry.get("provider") == "FakeB" and entry.get("skipped") for entry in log)


def _clean_deep_draft() -> str:
    return (
        "## Hlavní diagnóza\nProhráls jako bílý; rozhodla chyba 23. Qxb7.\n\n"
        "## Kritické momenty\nPo 23. Qxb7 bylo správně Qd2.\n\n"
        "## Mechanismus a historie\nMotiv rozhodl střední hru.\n\n"
        "## Co fungovalo\nZ dat nelze prokázat konkrétní sílu.\n\n"
        "## Plán na další hry\nKdyž přijde podobná taktická příležitost, tak zkontroluj "
        "kandidáta na nejlepší tah. Cvičení (10 minut): rozeber pozici po 23. Qxb7."
    )


def test_deep_pipeline_skips_editor_when_clean_draft_passes_gate():
    from lichess_analyzer_mcp.services.narrative_vector import render_fact_pack_v2

    calls = []
    draft = _clean_deep_draft()
    vector = _claim_vector()
    result = run_narrative_pipeline(
        "prompt",
        "system",
        render_fact_pack_v2(vector),
        3200,
        depth="deep",
        call_stage=_fake_stage(calls, [(draft, [{"provider": "Draft"}], False, "Draft")]),
        timeout_s=30.0,
        vector=vector,
    )
    assert result["report"] == draft
    assert result["provider"] == "Draft"
    assert result["editor_skipped"] is True
    assert result["editor_skip_reason"] == "clean_draft"
    assert result["editor_gate_violations"] == []
    assert [stage["stage"] for stage in result["stages"]] == ["draft"]
    assert len(calls) == 1
    assert result["claim_audit"]["violations"] == []


def test_deep_pipeline_skips_editor_on_soft_style_only_draft():
    from lichess_analyzer_mcp.services.narrative_vector import render_fact_pack_v2

    calls = []
    vector = _claim_vector()
    # A generic phrase is a soft (publishable) style deviation, not a factual
    # contract break: the editor must not be paid for it.
    draft = _clean_deep_draft().replace(
        "Z dat nelze prokázat konkrétní sílu.", "Celkově to bylo lepší."
    )
    result = run_narrative_pipeline(
        "prompt",
        "system",
        render_fact_pack_v2(vector),
        3200,
        depth="deep",
        call_stage=_fake_stage(calls, [(draft, [{"provider": "Draft"}], False, "Draft")]),
        timeout_s=30.0,
        vector=vector,
    )
    assert result["report"] == draft
    assert result["editor_skipped"] is True
    assert result["editor_skip_reason"] == "soft_warning_only"
    assert result["editor_gate_violations"] == []
    assert [stage["stage"] for stage in result["stages"]] == ["draft"]
    assert len(calls) == 1


def test_deep_pipeline_still_edits_draft_with_boilerplate_or_logging():
    from lichess_analyzer_mcp.services.narrative_v2 import DEEP_HEADINGS
    from lichess_analyzer_mcp.services.narrative_vector import render_fact_pack_v2

    calls = []
    vector = _claim_vector()
    dirty = _clean_deep_draft().replace(
        "Motiv rozhodl střední hru.", "Větev má materiál na horizontu 0.0."
    )
    edited = _clean_deep_draft()
    result = run_narrative_pipeline(
        "prompt",
        "system",
        render_fact_pack_v2(vector),
        3200,
        depth="deep",
        call_stage=_fake_stage(
            calls,
            [
                (dirty, [{"provider": "Draft"}], False, "Draft"),
                (edited, [{"provider": "Editor"}], False, "Editor"),
            ],
        ),
        timeout_s=30.0,
        vector=vector,
        editor_system_prompt="DEEP EDITOR",
    )
    assert [stage["stage"] for stage in result["stages"]] == ["draft", "editor"]
    assert result["editor_skipped"] is False
    assert result["editor_skip_reason"] == "draft_gate_failed"
    assert "boilerplate:materiál na horizontu" in result["editor_gate_violations"]
    assert result["report"] == edited
    assert len(calls) == 2
    assert calls[1][0] == "DEEP EDITOR"
    assert all(heading in result["report"] for heading in DEEP_HEADINGS)
