"""Gold-set narrative preparation: versioned prompt, request bundle, resumable generation."""

from __future__ import annotations

import json

from lichess_analyzer_mcp.services.narrative_gold import (
    GOLD_NARRATIVE_PROMPT_VERSION,
    GOLD_NARRATIVE_SYSTEM_PROMPT,
    GOLD_V2_PROMPT_VERSION,
    GOLD_V2_SYSTEM_PROMPT,
    GOLD_V3_PROMPT_VERSION,
    GOLD_V3_SYSTEM_PROMPT,
    build_gold_prompt,
    gold_prompt_identity,
    prompt_contract,
)
from lichess_analyzer_mcp.services.narrative_vector import build_narrative_vector_v2
from scripts.prepare_gold_narratives import (
    generate_submissions,
    prepare_bundle,
    run_identity,
)

META = {
    "result": "0-1",
    "color": "white",
    "opening": "Vienna Game",
    "time_control": "180+2",
    "acpl": 41.1,
}
MOVES = [
    {
        "ply": 45,
        "san": "Qxb7",
        "classification": "blunder",
        "cp_loss": 420,
        "phase": "middlegame",
        "win_prob_before": 0.62,
        "win_prob_after": 0.18,
        "best_move_san": "Qd2",
        "explanation": "Dáma po braní nemá únik.",
    }
]


def _gold():
    return {
        "schema": "narrative_gold_set_candidates",
        "version": "0.1",
        "candidates": [
            {
                "game_id": "abcd1234",
                "color": "white",
                "split": "dev",
                "depth": 14,
                "reference_vector": build_narrative_vector_v2(META, MOVES),
            }
        ],
    }


def test_gold_prompt_is_versioned_and_research_informed():
    identity = gold_prompt_identity()
    assert identity["prompt_version"] == GOLD_NARRATIVE_PROMPT_VERSION == "gold-v1"
    assert len(identity["prompt_hash"]) == 16
    assert "Hlavní mechanismus" in GOLD_NARRATIVE_SYSTEM_PROMPT
    assert "Přenos do hry" in GOLD_NARRATIVE_SYSTEM_PROMPT
    assert "Důkazní kázeň" in GOLD_NARRATIVE_SYSTEM_PROMPT
    assert "## Co se stalo" in GOLD_NARRATIVE_SYSTEM_PROMPT
    prompt = build_gold_prompt("- 23. Qxb7, šance 60 % → 20 %", 1600)
    assert "23. Qxb7" in prompt
    assert "LIMIT: nejvýše 1480 znaků" in prompt


def test_prepare_bundle_builds_requests_from_reference_vector():
    gold = _gold()
    bundle = prepare_bundle(gold)
    assert bundle["schema"] == "narrative_gold_requests"
    assert bundle["prompt"]["prompt_version"] == "gold-v1"
    assert len(bundle["requests"]) == 1
    request = bundle["requests"][0]
    assert request["fixture_id"] == "gold-01"
    assert request["game_id"] == "abcd1234"
    assert request["color"] == "white"
    assert request["split"] == "dev"
    assert request["reference_vector_hash"] == gold["candidates"][0]["reference_vector"]["hash"]
    assert "23. Qxb7" in request["fact_pack"]
    assert "23. Qxb7" in request["user_prompt"]


def test_prepare_bundle_supports_base_v2_baseline():
    bundle = prepare_bundle(_gold(), prompt_variant="base-v2")
    assert bundle["prompt"]["prompt_version"] == "base-v2"
    assert bundle["prompt"]["prompt_hash"] != "767441a2f9b5da4f"
    assert "DOPLŇUJÍCÍ PRAVIDLA PRO HODNOCENÍ GOLD SETU" not in bundle["system_prompt"]
    request = bundle["requests"][0]
    assert request["prompt_version"] == "base-v2"
    assert "23. Qxb7" in request["user_prompt"]


def test_gold_v2_is_separate_versioned_prompt_with_failure_lessons():
    identity = prompt_contract(GOLD_V2_PROMPT_VERSION)
    assert identity["prompt_version"] == GOLD_V2_PROMPT_VERSION == "gold-v2"
    assert identity["prompt_hash"] != gold_prompt_identity()["prompt_hash"]
    assert "GOLD_V2_ADDENDUM" not in identity
    system = identity["system_prompt"]
    assert system == GOLD_V2_SYSTEM_PROMPT
    assert GOLD_NARRATIVE_SYSTEM_PROMPT in system
    for marker in (
        "největší propad",
        "Pěšcové braní",
        "mechanismus ve faktech není",
        "varování",
        "Koučovský standard",
    ):
        assert marker in system


def test_gold_v3_adds_positive_fact_and_habit_rules():
    identity = prompt_contract(GOLD_V3_PROMPT_VERSION)
    assert identity["prompt_version"] == GOLD_V3_PROMPT_VERSION == "gold-v3"
    assert identity["prompt_hash"] != prompt_contract(GOLD_V2_PROMPT_VERSION)["prompt_hash"]
    assert identity["system_prompt"] == GOLD_V3_SYSTEM_PROMPT
    assert GOLD_V2_SYSTEM_PROMPT in identity["system_prompt"]
    for marker in ("Čistá partie", "Tvoje tahy", "Když …,\n   tak …", "Fáze bez"):
        assert marker in identity["system_prompt"]
    bundle = prepare_bundle(_gold(), prompt_variant=GOLD_V3_PROMPT_VERSION)
    assert bundle["prompt"]["prompt_version"] == "gold-v3"
    assert bundle["requests"][0]["prompt_version"] == "gold-v3"


def test_prepare_bundle_supports_gold_v2_variant():
    bundle = prepare_bundle(_gold(), prompt_variant=GOLD_V2_PROMPT_VERSION)
    assert bundle["prompt"]["prompt_version"] == "gold-v2"
    assert "DODATKOVÁ PRAVIDLA PRO gold-v2" in bundle["system_prompt"]
    request = bundle["requests"][0]
    assert request["prompt_version"] == "gold-v2"
    assert request["prompt_hash"] == bundle["prompt"]["prompt_hash"]
    assert "23. Qxb7" in request["user_prompt"]


def test_generate_submissions_uses_injected_call_and_resumes(tmp_path):
    bundle = prepare_bundle(_gold())
    out = str(tmp_path / "submissions.json")
    calls = {"count": 0}

    def fake_call(prompt, context):
        calls["count"] += 1
        return (
            "## Co se stalo\nProhráls jako bílý.",
            [{"provider": "Test", "model": "test-model"}],
            False,
            "Test",
        )

    first = generate_submissions(bundle, out, call_fn=fake_call)
    assert calls["count"] == 1
    assert len(first["narratives"]) == 1
    assert first["narratives"][0]["model"] == "test-model"
    assert first["narratives"][0]["prompt_version"] == "gold-v1"
    assert isinstance(first["narratives"][0]["latency_s"], float)
    assert set(first["narratives"][0]["usage"]) == {
        "prompt_tokens",
        "completion_tokens",
        "reasoning_tokens",
        "cost_usd",
        "provider_route",
    }
    assert first["failures"] == []

    second = generate_submissions(bundle, out, call_fn=fake_call)
    assert calls["count"] == 1
    assert len(second["narratives"]) == 1
    assert json.loads(open(out, encoding="utf-8").read())["schema"] == "narrative_gold_submissions"

    # A later gold-set revision removes obsolete perspectives from the output.
    old = json.loads(open(out, encoding="utf-8").read())
    old["narratives"].append({"game_id": "oldgame1", "color": "white", "text": "obsolete"})
    with open(out, "w", encoding="utf-8") as handle:
        json.dump(old, handle)
    third = generate_submissions(bundle, out, call_fn=fake_call)
    assert len(third["narratives"]) == 1
    assert calls["count"] == 1


def test_generate_submissions_regenerates_when_prompt_hash_changes(tmp_path):
    out = str(tmp_path / "submissions.json")
    calls = {"count": 0}

    def fake_call(prompt, context):
        calls["count"] += 1
        return ("## Co se stalo\nText.", [{"provider": "Test", "model": "m"}], False, "Test")

    generate_submissions(prepare_bundle(_gold(), prompt_variant="gold-v1"), out, call_fn=fake_call)
    assert calls["count"] == 1
    result = generate_submissions(
        prepare_bundle(_gold(), prompt_variant="gold-v2"), out, call_fn=fake_call
    )
    assert calls["count"] == 2
    assert result["narratives"][0]["prompt_version"] == "gold-v2"


def test_generate_submissions_records_provider_failure(tmp_path):
    bundle = prepare_bundle(_gold())
    out = str(tmp_path / "submissions.json")

    def failing_call(prompt, context):
        raise TimeoutError("provider down")

    result = generate_submissions(bundle, out, call_fn=failing_call)
    assert result["narratives"] == []
    assert result["failures"][0]["error"] == "TimeoutError"


def test_run_identity_changes_with_config():
    bundle = prepare_bundle(_gold())
    base = run_identity(
        bundle, pipeline_depth="compact", draft_selection=None, editor_selection=None
    )
    deep = run_identity(
        bundle,
        pipeline_depth="deep",
        draft_selection={"profile": "glm", "provider": "OpenCode Go", "model": "glm-5.3-flash"},
        editor_selection={
            "profile": "luna",
            "provider": "OpenRouter",
            "model": "openai/gpt-6-luna",
        },
    )
    same = run_identity(
        bundle, pipeline_depth="compact", draft_selection=None, editor_selection=None
    )
    assert base["run_id"] != deep["run_id"]
    assert base["run_id"] == same["run_id"]
    assert len(base["run_id"]) == 16
    assert base["prompt_hash"] == bundle["prompt"]["prompt_hash"]
    assert base["gold_version"] == _gold()["version"]
    assert base["runner_commit"]  # resolvable inside the tracked repo


def test_generate_submissions_does_not_reuse_other_config(tmp_path):
    bundle = prepare_bundle(_gold())
    out = str(tmp_path / "submissions.json")
    calls = {"count": 0}

    def fake_call(prompt, context):
        calls["count"] += 1
        return (
            "## Co se stalo\nText.",
            [{"provider": "Test", "model": "test-model"}],
            False,
            "Test",
        )

    first = generate_submissions(bundle, out, call_fn=fake_call)
    assert calls["count"] == 1
    assert first["run_identity"]["pipeline_depth"] == "compact"
    assert first["narratives"][0]["run_id"] == first["run_identity"]["run_id"]

    # Deep run against the same file must not silently reuse compact outputs.
    second = generate_submissions(
        bundle,
        out,
        call_fn=fake_call,
        pipeline_depth="deep",
        draft_selection={"profile": "glm", "provider": "Test", "model": "test-model"},
        editor_selection={"profile": "luna", "provider": "Test", "model": "test-model"},
    )
    assert calls["count"] == 2
    assert second["run_identity"]["pipeline_depth"] == "deep"
    assert second["run_identity"]["run_id"] != first["run_identity"]["run_id"]

    # And a repeat of the deep config resumes without new provider calls.
    third = generate_submissions(
        bundle,
        out,
        call_fn=fake_call,
        pipeline_depth="deep",
        draft_selection={"profile": "glm", "provider": "Test", "model": "test-model"},
        editor_selection={"profile": "luna", "provider": "Test", "model": "test-model"},
    )
    assert calls["count"] == 2
    assert third["narratives"][0]["run_id"] == second["run_identity"]["run_id"]


def test_generate_submissions_rejects_legacy_mismatched_provider(tmp_path):
    bundle = prepare_bundle(_gold())
    out = str(tmp_path / "submissions.json")
    legacy = json.loads(json.dumps(_legacy_payload(bundle)))
    # Legacy record written by a different provider configuration (no run_id).
    legacy["narratives"][0]["provider"] = "Other"
    legacy["narratives"][0]["model"] = "other-model"
    with open(out, "w", encoding="utf-8") as handle:
        json.dump(legacy, handle)
    calls = {"count": 0}

    def fake_call(prompt, context):
        calls["count"] += 1
        return (
            "## Co se stalo\nText.",
            [{"provider": "Test", "model": "test-model"}],
            False,
            "Test",
        )

    result = generate_submissions(
        bundle,
        out,
        call_fn=fake_call,
        draft_selection={"profile": "custom", "provider": "Test", "model": "test-model"},
    )
    assert calls["count"] == 1
    assert result["narratives"][0]["provider"] == "Test"


def _legacy_payload(bundle):
    request = bundle["requests"][0]
    return {
        "schema": "narrative_gold_submissions",
        "version": "0.1",
        "prompt": bundle["prompt"],
        "narratives": [
            {
                "game_id": request["game_id"],
                "color": request["color"],
                "fixture_id": request["fixture_id"],
                "text": "## Co se stalo\nStaré.",
                "provider": "Test",
                "model": "test-model",
                "prompt_version": request["prompt_version"],
                "prompt_hash": request["prompt_hash"],
                "pipeline_depth": "compact",
            }
        ],
        "failures": [],
    }
