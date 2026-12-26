"""MCP tool output_format integration (no engine, no network)."""

import asyncio
import json
import os
import re

import pytest

from lichess_analyzer_mcp.models.game import GameAnalysis, GameSummary, MoveAnalysis
from lichess_analyzer_mcp.tools import coaching_single_game as cs

ROOT = os.path.join(os.path.dirname(__file__), "..")


def _analysis() -> GameAnalysis:
    game = GameSummary(
        id="testgame",
        platform="lichess",
        opening="Test Opening",
        opening_eco="C20",
        color="white",
        result="1-0",
        time_control="300+0",
        date="2026.11.09",
    )
    quiet = MoveAnalysis(
        ply=1,
        move_uci="e2e4",
        move_san="e4",
        eval_before=20,
        eval_after=20,
        win_prob_before=0.5,
        win_prob_after=0.5,
        centipawn_loss=0.0,
        classification="good",
        best_move_uci="e2e4",
        best_move_san="e4",
        is_tactical_motif=False,
        motif_type=None,
        phase="opening",
        fen="rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1",
    )
    bad = MoveAnalysis(
        ply=3,
        move_uci="d1h5",
        move_san="Qh5",
        eval_before=30,
        eval_after=-90,
        win_prob_before=0.55,
        win_prob_after=0.3,
        centipawn_loss=120.0,
        classification="inaccuracy",
        best_move_uci="g1f3",
        best_move_san="Nf3",
        is_tactical_motif=True,
        motif_type="check",
        phase="opening",
        fen="rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2",
        engine_lines=[{"rank": 1, "san": "Nf3", "eval_cp": 30, "pv": ["Nf3", "Nc6", "Bb5"]}],
        played_rank=4,
    )
    analysis = GameAnalysis(game=game, moves=[quiet, bad], total_acpl=40.0, accuracy=90.0)
    analysis.phase_stats = analysis._compute_phase_stats()
    return analysis


def _install(monkeypatch):
    analysis = _analysis()
    data = {
        "analysis": analysis.to_dict(),
        "analysis_obj": analysis,
        "color": "white",
        "timings": {"io_s": 0.0},
    }
    monkeypatch.setattr(cs, "collect_single_game", lambda *a, **k: data)
    monkeypatch.setattr(cs, "scan_single_game", lambda obj: ([], {}))


def test_default_is_compact_v2(monkeypatch):
    _install(monkeypatch)
    result = asyncio.run(
        cs.lichess_coaching_single_game("testgame", color="white", depth=14, use_llm=False)
    )
    assert result["v"] == "3.0"
    assert result["game"]["id"] == "testgame"
    assert result["flags"][0]["ply"] == 3
    assert "report" not in result  # 3.0: compact does not duplicate the report


def test_detailed_returns_schema_12(monkeypatch):
    _install(monkeypatch)
    result = asyncio.run(
        cs.lichess_coaching_single_game(
            "testgame", color="white", depth=14, output_format="detailed", use_llm=False
        )
    )
    assert result["schema_version"] == "1.2"
    assert result["game_id"] == "testgame"
    assert result["report_meta"]["truncated"] is False
    # P0-7: the flagged inaccuracy has no pattern (detection is stubbed) and
    # must therefore explain itself.
    flag = result["flagged_moves"][0]
    assert flag["pattern_status"] == "unclassified"
    assert flag["unclassified_reason"] in (
        "quiet_positional",
        "forcing_move_unexplained",
        "capture_unexplained",
        "evidence_gap",
        "mechanism_not_identified",
    )
    assert result["patterns_meta"]["coverage"] == {
        "flagged": 1,
        "matched": 0,
        "unclassified": 1,
    }
    assert result["unclassified"][0]["ply"] == 3


def test_detailed_payload_validates_against_schema_12(monkeypatch):
    jsonschema = pytest.importorskip("jsonschema")
    _install(monkeypatch)
    result = asyncio.run(
        cs.lichess_coaching_single_game(
            "testgame", color="white", depth=14, output_format="detailed", use_llm=False
        )
    )
    schema = json.load(open(os.path.join(ROOT, "schemas/single_game_v1.2.json"), encoding="utf-8"))
    jsonschema.validate(result, schema)


def test_detailed_payload_carries_run_identity_and_provenance(monkeypatch):
    """P0-6: the detailed payload states what its numbers rest on."""
    _install(monkeypatch)
    result = asyncio.run(
        cs.lichess_coaching_single_game(
            "testgame", color="white", depth=14, output_format="detailed", use_llm=False
        )
    )
    assert re.fullmatch(r"[0-9a-f]{16}", result["analysis"]["run_id"])
    provenance = result["analysis"]["eval_provenance"]
    assert provenance["moves_measured"] == 2
    assert provenance["cp_loss_basis"]["unknown"] == 2
    assert result["flagged_moves"][0]["cp_loss_basis"] == "unknown"
    # 2.4: offline ETL is not an analysis failure.
    assert result["pipeline"] == {
        "analysis": "complete",
        "coaching": "deterministic_fallback",
        "llm_requested": False,
    }


def test_full_is_deprecated_alias_for_detailed(monkeypatch):
    _install(monkeypatch)
    result = asyncio.run(
        cs.lichess_coaching_single_game(
            "testgame", color="white", depth=14, output_format="full", use_llm=False
        )
    )
    assert result["schema_version"] == "1.2"


def test_compact_output_is_schema_22(monkeypatch):
    _install(monkeypatch)
    result = asyncio.run(
        cs.lichess_coaching_single_game(
            "testgame", color="white", depth=14, output_format="compact", use_llm=False
        )
    )
    assert result["v"] == "3.0"
    assert result["game"]["id"] == "testgame"
    assert result["flags"][0]["ply"] == 3
    assert result["flags"][0]["rank"] == 4
    assert result["summary"]["phases"]["opening"] == [60.0, 1, 2]
    assert result["summary"]["moves_analyzed"] == 2
    assert "pstatus" not in result["flags"][0]
    assert "patterns" not in result["flags"][0]
    assert result["flags"][0]["why"] == "quiet_positional"


def test_both_returns_compact_and_detailed(monkeypatch):
    _install(monkeypatch)
    result = asyncio.run(
        cs.lichess_coaching_single_game(
            "testgame", color="white", depth=14, output_format="both", use_llm=False
        )
    )
    assert set(result) == {"compact", "detailed"}
    assert result["compact"]["v"] == "3.0"
    assert result["detailed"]["schema_version"] == "1.2"


def test_quality_profile_reaches_compact_detailed_report_and_cards(monkeypatch):
    analysis = _analysis()
    analysis.opponent_moves = [
        {
            "ply": 2,
            "san": "e5",
            "win_prob_before": 0.4,
            "win_prob_after": 0.25,
            "swing_pp": 15.0,
            "source": "derived_adjacent_player_evals",
        }
    ]
    data = {
        "analysis": analysis.to_dict(),
        "analysis_obj": analysis,
        "color": "white",
        "timings": {"io_s": 0.0},
    }
    monkeypatch.setattr(cs, "collect_single_game", lambda *a, **k: data)
    monkeypatch.setattr(cs, "scan_single_game", lambda obj: ([], {}))
    result = asyncio.run(
        cs.lichess_coaching_single_game(
            "testgame", color="white", depth=14, output_format="both", use_llm=False
        )
    )
    player = {
        "total": 2,
        "best": 0,
        "good": 1,
        "inaccuracy": 1,
        "mistake": 0,
        "blunder": 0,
        "quality_share": 0.5,
        "source": "analysis.moves[].classification",
    }
    opponent = {
        "total": 1,
        "good": 0,
        "inaccuracy": 1,
        "mistake": 0,
        "blunder": 0,
        "quality_share": 0.0,
        "source": "derived_adjacent_player_evals",
    }
    assert result["detailed"]["analysis"]["quality"] == {"player": player, "opponent": opponent}
    assert result["compact"]["quality"] == {"player": player, "opponent": opponent}
    report = result["detailed"]["report"]
    assert "## Kvalita tahů (distribuce klasifikací)" in report
    assert (
        "- Hráč: kvalitních 1 z 2 (50.0 %) — nejlepších 0, dobrých 1, "
        "nepřesností 1, chyb 0, hrubých chyb 0." in report
    )
    assert (
        "- Soupeř (odvozeno z okolních šancí, bez engine klasifikace): "
        "kvalitních 0 z 1 (0.0 %) — dobrých 0, nepřesností 1, chyb 0, hrubých chyb 0." in report
    )
    assert "- Kvalitní tahy hráče: 1 z 2 (50.0 %; nejlepších 0, dobrých 1)." in report
    assert "| Quality moves | 50 % | 2 | measured moves (classification)" in report


def test_invalid_output_format_returns_error(monkeypatch):
    _install(monkeypatch)
    result = asyncio.run(
        cs.lichess_coaching_single_game(
            "testgame", color="white", depth=14, output_format="xml", use_llm=False
        )
    )
    assert result["status"] == "error"
    assert result["error"]


def test_use_llm_false_does_not_call_providers(monkeypatch):
    _install(monkeypatch)

    def boom(*args, **kwargs):
        raise AssertionError("LLM cascade must not be called")

    monkeypatch.setattr(cs, "safe_llm_call", boom)
    result = asyncio.run(
        cs.lichess_coaching_single_game(
            "testgame", color="white", depth=14, output_format="detailed", use_llm=False
        )
    )
    assert result["llm"]["reason"] == "llm_disabled"
    assert result["report_meta"]["source"] == "deterministic"


def test_offline_deterministic_report_is_structured_and_has_no_format_valid(monkeypatch):
    _install(monkeypatch)
    result = asyncio.run(
        cs.lichess_coaching_single_game(
            "testgame", color="white", depth=14, output_format="detailed", use_llm=False
        )
    )
    assert "format_valid" not in result["llm"]
    assert "format_violations" not in result["llm"]
    report = result["report"]
    assert "Hra 1-0, Test Opening, ACPL 40.0." in report
    headline = next(line for line in report.splitlines() if line.startswith("Hra "))
    assert "60.0" not in headline
    assert "- Rozhodující chyba:" in report
    assert "Žádný blunder" not in report  # decisive inaccuracy must not sound harmless
    assert "Konkrétní drill nelze odvodit" not in report
    assert "Fázově nejslabší: opening: ACPL 60.0, 1 chyb" in report


def test_mcp_sampling_fallback_receives_active_v2_system_prompt(monkeypatch):
    _install(monkeypatch)
    monkeypatch.setenv("NARRATIVE_V2", "1")
    monkeypatch.setattr(
        cs,
        "safe_llm_call",
        lambda *a, **k: (
            None,
            [{"provider": "test", "error": "No API key"}],
            True,
            "deterministic",
        ),
    )
    captured = {}

    async def fake_sample(ctx, prompt, system_prompt=""):
        captured["system"] = system_prompt
        captured["prompt"] = prompt
        content = (
            "## Co se stalo\nHra 1-0.\n\n"
            "## Klíčový moment\n2. Qh5 byla nepřesnost.\n\n"
            "## Co se povedlo\nBez dalších chyb.\n\n"
            "## Do další hry\nKdyž přijde tichý tah, tak zkontroluj hrozby."
        )
        return content, {"provider": "MCP Sampling (IDE model)", "model": "test"}

    monkeypatch.setattr(cs, "mcp_sample_fallback", fake_sample)
    result = asyncio.run(
        cs.build_response(
            game_id="testgame",
            username="",
            detected_color="white",
            depth=14,
            mode="fast",
            deadline_s=60.0,
            call_started=__import__("time").perf_counter(),
            analysis_obj=_analysis(),
            io_s=0.0,
            use_llm=True,
            ctx=object(),
            output_format="detailed",
        )
    )
    from lichess_analyzer_mcp.services.narrative_v2 import NARRATIVE_SYSTEM_PROMPT_V2

    assert captured["system"] == NARRATIVE_SYSTEM_PROMPT_V2
    assert captured["prompt"].startswith("Napiš rozbor partie podle pravidel")
    assert result["llm"]["provider"] == "mcp_sampling"
    assert result["llm"]["format_valid"] is True
    assert result["report"].startswith("## Co se stalo")


def test_mcp_sampling_fallback_receives_legacy_prompt_when_v2_disabled(monkeypatch):
    _install(monkeypatch)
    monkeypatch.setenv("NARRATIVE_V2", "0")
    monkeypatch.setattr(
        cs,
        "safe_llm_call",
        lambda *a, **k: (
            None,
            [{"provider": "test", "error": "No API key"}],
            True,
            "deterministic",
        ),
    )
    captured = {}

    async def fake_sample(ctx, prompt, system_prompt=""):
        captured["system"] = system_prompt
        return "# Coaching Report\n\n" + ("obsah " * 12), {"provider": "MCP Sampling", "model": "t"}

    monkeypatch.setattr(cs, "mcp_sample_fallback", fake_sample)
    asyncio.run(
        cs.build_response(
            game_id="testgame",
            username="",
            detected_color="white",
            depth=14,
            mode="fast",
            deadline_s=60.0,
            call_started=__import__("time").perf_counter(),
            analysis_obj=_analysis(),
            io_s=0.0,
            use_llm=True,
            ctx=object(),
            output_format="detailed",
        )
    )
    from lichess_analyzer_mcp.services.llm_client import NARRATIVE_SYSTEM_PROMPT

    assert captured["system"] == NARRATIVE_SYSTEM_PROMPT


def test_build_response_passes_opponent_moves_to_v2_vector(monkeypatch):
    analysis = _analysis()
    analysis.opponent_moves = [
        {
            "ply": 2,
            "san": "e5",
            "win_prob_before": 0.4,
            "win_prob_after": 0.25,
            "swing_pp": 15.0,
            "source": "derived_adjacent_player_evals",
        }
    ]
    data = {
        "analysis": analysis.to_dict(),
        "analysis_obj": analysis,
        "color": "white",
        "timings": {"io_s": 0.0},
    }
    monkeypatch.setattr(cs, "collect_single_game", lambda *a, **k: data)
    monkeypatch.setattr(cs, "scan_single_game", lambda obj: ([], {}))
    monkeypatch.setenv("NARRATIVE_V2", "1")
    original = cs.build_narrative_vector_v2
    seen = {}

    def spy(meta, moves, opponent_moves=(), **kwargs):
        seen["opponent_moves"] = opponent_moves
        return original(meta, moves, opponent_moves, **kwargs)

    monkeypatch.setattr(cs, "build_narrative_vector_v2", spy)
    asyncio.run(
        cs.build_response(
            game_id="testgame",
            username="",
            detected_color="white",
            depth=14,
            mode="fast",
            deadline_s=60.0,
            call_started=__import__("time").perf_counter(),
            analysis_obj=analysis,
            io_s=0.0,
            use_llm=False,
            ctx=None,
            output_format="detailed",
        )
    )
    assert seen["opponent_moves"] == analysis.opponent_moves


def test_build_response_defaults_to_narrative_v2(monkeypatch):
    _install(monkeypatch)
    monkeypatch.delenv("NARRATIVE_V2", raising=False)
    result = asyncio.run(
        cs.build_response(
            game_id="testgame",
            username="",
            detected_color="white",
            depth=14,
            mode="fast",
            deadline_s=60.0,
            call_started=__import__("time").perf_counter(),
            analysis_obj=_analysis(),
            io_s=0.0,
            use_llm=False,
            ctx=None,
            output_format="detailed",
        )
    )
    assert result["llm"]["narrative_identity"]["contract"] == "v2"
    assert result["llm"]["narrative_vector"] is not None
    assert result["llm"]["narrative_pipeline"]["depth"] == "compact"


def test_clock_text_avoids_forbidden_ply_token(monkeypatch):
    _install(monkeypatch)
    import lichess_analyzer_mcp.services.game_analyzer as ga

    monkeypatch.setattr(
        ga,
        "clock_data_for_game",
        lambda gid: {"status": "ok", "plies": {1: "0:02:00", 3: "0:01:50"}},
    )
    result = asyncio.run(
        cs.lichess_coaching_single_game(
            "testgame", color="white", depth=14, output_format="detailed", use_llm=False
        )
    )
    base = result["report"].split("\n\n## Insight Cards")[0]
    assert "půltah 1 0:02:00 -> půltah 3 0:01:50 (2 měřených půltahů)" in base
    assert "ply 1" not in base.lower()


def test_flag_clock_fields_and_prev_move_in_compact(monkeypatch):
    analysis = _analysis()
    analysis.moves[1].prev_move_san = "e5"
    data = {
        "analysis": analysis.to_dict(),
        "analysis_obj": analysis,
        "color": "white",
        "timings": {"io_s": 0.0},
    }
    monkeypatch.setattr(cs, "collect_single_game", lambda *a, **k: data)
    monkeypatch.setattr(cs, "scan_single_game", lambda obj: ([], {}))
    import lichess_analyzer_mcp.services.game_analyzer as ga

    monkeypatch.setattr(
        ga,
        "clock_data_for_game",
        lambda gid: {
            "status": "ok",
            "plies": {1: "0:05:00", 2: "0:05:00", 3: "0:04:58", 4: "0:04:59"},
        },
    )
    result = asyncio.run(
        cs.lichess_coaching_single_game(
            "testgame", color="white", depth=14, output_format="both", use_llm=False
        )
    )
    flag = result["compact"]["flags"][0]
    assert flag["prev_move"] == "e5"
    assert flag["clock_remaining_s"] == 298.0
    assert flag["time_spent_s"] == 2.0
    detailed_flag = result["detailed"]["flagged_moves"][0]
    assert detailed_flag["prev_move"] == "e5"
    assert detailed_flag["clock_remaining_s"] == 298.0
    assert detailed_flag["time_spent_s"] == 2.0
    assert (
        "půltah 1 0:05:00 -> půltah 3 0:04:58 (2 měřených půltahů)" in result["detailed"]["report"]
    )


def test_offline_etl_skips_pv_recovery_and_cache_refresh(monkeypatch):
    _install(monkeypatch)

    def boom(*args, **kwargs):
        raise AssertionError("offline ETL must not run PV recovery or refresh cache")

    import lichess_analyzer_mcp.services.game_analyzer as ga
    import lichess_analyzer_mcp.services.pv_recovery as pv

    monkeypatch.setattr(pv, "recover_missing_pv", boom)
    monkeypatch.setattr(ga, "refresh_cached_analysis", boom)
    result = asyncio.run(
        cs.lichess_coaching_single_game(
            "testgame", color="white", depth=14, output_format="detailed", use_llm=False
        )
    )
    assert result["status"] == "degraded"


def test_offline_etl_never_rewrites_existing_cache_without_change(monkeypatch, tmp_path):
    _install(monkeypatch)
    analysis = _analysis()

    calls = []
    import lichess_analyzer_mcp.services.game_analyzer as ga
    import lichess_analyzer_mcp.services.pv_recovery as pv

    monkeypatch.setattr(pv, "recover_missing_pv", lambda *a, **k: calls.append("recover") or {})
    monkeypatch.setattr(ga, "refresh_cached_analysis", lambda *a, **k: calls.append("refresh"))
    # recover_pv=True explicitly exercises the guard even on the offline path
    result = asyncio.run(
        cs.build_response(
            game_id="testgame",
            username="",
            detected_color="white",
            depth=14,
            mode="fast",
            deadline_s=60.0,
            call_started=__import__("time").perf_counter(),
            analysis_obj=analysis,
            io_s=0.0,
            use_llm=False,
            ctx=None,
            output_format="detailed",
            recover_pv=True,
        )
    )
    assert result["status"] == "degraded"
    assert calls == ["recover"]  # recovery ran, but nothing recovered -> no cache refresh


def _deep_report(*, bad: bool = False) -> str:
    number = " a padlo 777" if bad else ""
    return (
        f"## Hlavní diagnóza\nVyhráls jako bílý v Test Opening{number}. "
        "Jediná nepřesnost přišla v zahájení.\n\n"
        "## Kritické momenty\n2. Qh5 byla nepřesnost, správně bylo 2. Nf3. "
        "PV větev ukazuje 2... Nc6 a 3. Bb5.\n\n"
        "## Mechanismus a historie\nMotivem byl šach; hlubší fakta neuvádějí, "
        "proč jsi zvolil 2. Qh5.\n\n"
        "## Co fungovalo\nZahájení zůstalo bez dalších chyb a kvalita tahů byla 50.0 %.\n\n"
        "## Plán na další hry\nKdyž přijde šachová taktická příležitost, tak zkontroluj "
        "kandidáta na nejlepší tah. Cvičení (10 minut): přehraj variantu 2... Nc6 3. Bb5. "
        "Kontrola: ověř, že nejdřív zkontroluješ šach."
    )


def test_deep_build_response_retries_on_critical_claim_violation(monkeypatch):
    _install(monkeypatch)
    monkeypatch.setenv("NARRATIVE_V2", "1")
    analysis = _analysis()
    bad = _deep_report(bad=True)
    good = _deep_report()
    calls = []

    def fake_safe_llm_call(user_prompt, game_id, **kwargs):
        calls.append(kwargs.get("system_prompt", ""))
        payload = bad if len(calls) <= 2 else good
        return payload, [{"provider": "FakeProvider", "model": "fake-model"}], False, "FakeProvider"

    monkeypatch.setattr(cs, "safe_llm_call", fake_safe_llm_call)
    result = asyncio.run(
        cs.build_response(
            game_id="testgame",
            username="",
            detected_color="white",
            depth=14,
            mode="fast",
            deadline_s=60.0,
            call_started=__import__("time").perf_counter(),
            analysis_obj=analysis,
            io_s=0.0,
            use_llm=True,
            ctx=None,
            output_format="detailed",
            narrative_depth="deep",
        )
    )
    pipeline = result["llm"]["narrative_pipeline"]
    # D66: the bad draft has a critical claim violation -> draft + editor; the
    # retry is a clean draft that passes the deterministic gate -> editor skipped.
    assert len(calls) == 3
    assert calls[0] == cs.NARRATIVE_DEEP_SYSTEM_PROMPT
    assert calls[1] == cs.NARRATIVE_DEEP_EDITOR_SYSTEM_PROMPT
    assert calls[2] == cs.NARRATIVE_DEEP_SYSTEM_PROMPT
    assert result["report"] == good
    assert result["llm"]["format_valid"] is True
    assert result["llm"]["format_violations"] == []
    assert pipeline["blueprint_version"] == "1.0"
    assert pipeline["claim_audit"]["final"]["violations"] == []
    assert pipeline["claim_audit"]["draft"]["violations"] == []
    assert len(pipeline["claim_audit_attempts"]) == 2
    assert pipeline["claim_audit_attempts"][0]["draft"]["violations"] == ["claim_number:777"]
    assert pipeline["claim_audit_attempts"][1]["final"]["violations"] == []
    assert len(result["cascade_log"]) == 3


def test_deep_build_response_reports_unfixed_claim_violation_as_invalid(monkeypatch):
    _install(monkeypatch)
    monkeypatch.setenv("NARRATIVE_V2", "1")
    analysis = _analysis()
    bad = _deep_report(bad=True)

    def fake_safe_llm_call(user_prompt, game_id, **kwargs):
        return bad, [{"provider": "FakeProvider", "model": "fake-model"}], False, "FakeProvider"

    monkeypatch.setattr(cs, "safe_llm_call", fake_safe_llm_call)
    result = asyncio.run(
        cs.build_response(
            game_id="testgame",
            username="",
            detected_color="white",
            depth=14,
            mode="fast",
            deadline_s=60.0,
            call_started=__import__("time").perf_counter(),
            analysis_obj=analysis,
            io_s=0.0,
            use_llm=True,
            ctx=None,
            output_format="detailed",
            narrative_depth="deep",
        )
    )
    assert result["llm"]["format_valid"] is False
    assert "claim_number:777" in result["llm"]["format_violations"]
    pipeline = result["llm"]["narrative_pipeline"]
    assert "claim_number:777" in pipeline["claim_audit"]["violations"]
    assert len(pipeline["claim_audit_attempts"]) == 2
    assert all(
        "claim_number:777" in attempt["violations"] for attempt in pipeline["claim_audit_attempts"]
    )


def test_deep_only_played_pv_probe_runs_only_for_deep_llm(monkeypatch):
    _install(monkeypatch)
    monkeypatch.setenv("NARRATIVE_V2", "1")
    analysis = _analysis()
    import lichess_analyzer_mcp.services.pv_recovery as pv

    calls = []
    monkeypatch.setattr(
        pv,
        "recover_missing_played_pv",
        lambda obj, depth=0, **kwargs: calls.append(depth) or {},
    )
    monkeypatch.setattr(
        cs,
        "safe_llm_call",
        lambda *a, **k: (
            _deep_report(),
            [{"provider": "FakeProvider", "model": "m"}],
            False,
            "FakeProvider",
        ),
    )
    common = dict(
        game_id="testgame",
        username="",
        detected_color="white",
        depth=14,
        mode="fast",
        deadline_s=60.0,
        analysis_obj=analysis,
        io_s=0.0,
        use_llm=True,
        ctx=None,
        output_format="detailed",
    )
    asyncio.run(
        cs.build_response(
            **common,
            call_started=__import__("time").perf_counter(),
            narrative_depth="compact",
        )
    )
    assert calls == []
    asyncio.run(
        cs.build_response(
            **common,
            call_started=__import__("time").perf_counter(),
            narrative_depth="deep",
        )
    )
    assert calls == [14]


def test_deep_build_response_enforces_deep_blueprint_not_compact(monkeypatch):
    _install(monkeypatch)
    monkeypatch.setenv("NARRATIVE_V2", "1")
    analysis = _analysis()
    compact_like = (
        "## Co se stalo\nVyhráls jako bílý.\n\n"
        "## Klíčový moment\n2. Qh5 byla nepřesnost, správně bylo 2. Nf3.\n\n"
        "## Co se povedlo\nZahájení bylo klidné.\n\n"
        "## Do další hry\nKdyž přijde šach, tak skontroluj 2. Nf3. "
        "Cvičení (10 minut): přehraj variantu."
    )

    def fake_safe_llm_call(user_prompt, game_id, **kwargs):
        return (
            compact_like,
            [{"provider": "FakeProvider", "model": "fake-model"}],
            False,
            "FakeProvider",
        )

    monkeypatch.setattr(cs, "safe_llm_call", fake_safe_llm_call)
    result = asyncio.run(
        cs.build_response(
            game_id="testgame",
            username="",
            detected_color="white",
            depth=14,
            mode="fast",
            deadline_s=60.0,
            call_started=__import__("time").perf_counter(),
            analysis_obj=analysis,
            io_s=0.0,
            use_llm=True,
            ctx=None,
            output_format="detailed",
            narrative_depth="deep",
        )
    )
    violations = result["llm"]["format_violations"]
    assert "missing:## Hlavní diagnóza" in violations
    assert "missing:## Plán na další hry" in violations
    assert result["llm"]["format_valid"] is False
