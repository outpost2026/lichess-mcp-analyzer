"""Deterministic comeback turning points (v3 audit BUG-02)."""

from __future__ import annotations

import json

import pytest

from lichess_analyzer_mcp.services.comeback import (
    COMEBACK_MAX_POINTS,
    comeback_turning_points,
)

POINT = {
    "ply": 34,
    "san": "Qd7",
    "side": "opponent",
    "kind": "opponent_error",
    "swing_pp": 15.6,
    "win_prob_before": 0.457,
    "win_prob_after": 0.613,
    "primary_blunder_ply": 25,
    "primary_blunder_san": "Bxd6",
    "source": "derived_adjacent_player_evals",
}

BLUNDER = {
    "ply": 25,
    "move_san": "Bxd6",
    "classification": "blunder",
    "analyzed": True,
    "win_prob_before": 0.91,
    "win_prob_after": 0.284,
}


def test_win_after_losing_blunder_extracts_top_two_points():
    moves = [
        BLUNDER,
        {
            "ply": 33,
            "move_san": "Rxb7",
            "classification": "best",
            "analyzed": True,
            "win_prob_before": 0.448,
            "win_prob_after": 0.457,  # +0.9 pp, below threshold
        },
    ]
    opponent_moves = [
        # Before the blunder: must never be a comeback point.
        {
            "ply": 24,
            "san": "OlderMove",
            "win_prob_before": 0.50,
            "win_prob_after": 0.10,
            "swing_pp": 40.0,
        },
        {
            "ply": 34,
            "san": "Qd7",
            "win_prob_before": 0.543,
            "win_prob_after": 0.387,
            "swing_pp": 15.6,
            "source": "derived_adjacent_player_evals",
        },
        {
            "ply": 36,
            "san": "Ra7",
            "win_prob_before": 0.375,
            "win_prob_after": 0.025,
            "swing_pp": 35.0,
            "source": "derived_adjacent_player_evals",
        },
    ]
    points = comeback_turning_points(moves, opponent_moves, result="1-0", color="white")
    assert len(points) == COMEBACK_MAX_POINTS == 2
    assert [p["ply"] for p in points] == [36, 34]
    first = points[0]
    assert first["san"] == "Ra7"
    assert first["side"] == "opponent"
    assert first["kind"] == "opponent_error"
    assert first["swing_pp"] == 35.0
    # Opponent POV 0.375 -> 0.025 becomes player POV 0.625 -> 0.975.
    assert first["win_prob_before"] == 0.625
    assert first["win_prob_after"] == 0.975
    assert first["primary_blunder_ply"] == 25
    assert first["primary_blunder_san"] == "Bxd6"
    assert first["source"] == "derived_adjacent_player_evals"


def test_own_move_after_blunder_can_be_a_comeback_point():
    moves = [
        BLUNDER,
        {
            "ply": 29,
            "move_san": "b4",
            "classification": "best",
            "analyzed": True,
            "win_prob_before": 0.30,
            "win_prob_after": 0.45,  # +15 pp
        },
        {
            "ply": 31,
            "move_san": "Bd3",
            "classification": "best",
            "analyzed": True,
            "win_prob_before": 0.45,
            "win_prob_after": 0.50,  # +5 pp ignored
        },
    ]
    opponent_moves = [
        {
            "ply": 32,
            "san": "Qd7",
            "win_prob_before": 0.56,
            "win_prob_after": 0.44,
            "swing_pp": 12.0,
        }
    ]
    points = comeback_turning_points(moves, opponent_moves, result="1-0", color="white")
    assert [p["ply"] for p in points] == [29, 32]
    assert points[0]["side"] == "player"
    assert points[0]["kind"] == "player_move"
    assert points[0]["swing_pp"] == 15.0
    assert points[0]["source"] == "analysis.moves[].win_prob_before/after"
    assert points[1]["swing_pp"] == 12.0


def test_no_comeback_without_result_contradiction_or_points():
    opponent = [
        {"ply": 34, "san": "Qd7", "win_prob_before": 0.54, "win_prob_after": 0.38, "swing_pp": 16.0}
    ]
    # Lost as white although the blunder was winning->losing: no comeback.
    assert comeback_turning_points([BLUNDER], opponent, result="0-1", color="white") == []
    # Known result but no post-blunder jump above the threshold.
    small = [
        {"ply": 34, "san": "Qd7", "win_prob_before": 0.50, "win_prob_after": 0.44, "swing_pp": 6.0}
    ]
    assert comeback_turning_points([BLUNDER], small, result="1-0", color="white") == []
    # Blunder that did not flip a winning position into a losing one.
    mild = [dict(BLUNDER, win_prob_before=0.55, win_prob_after=0.30)]
    assert comeback_turning_points(mild, opponent, result="1-0", color="white") == []
    # A draw can also contradict a losing post-blunder state.
    draw_points = comeback_turning_points([BLUNDER], opponent, result="1/2-1/2", color="white")
    assert len(draw_points) == 1
    # Unknown result never invents a comeback.
    assert comeback_turning_points([BLUNDER], opponent, result="*", color="white") == []


def test_compact_serializer_emits_and_validates_comeback_points():
    from tests.test_compact_serializer import FULL, GAME_META

    full = json.loads(json.dumps(FULL))
    full["comeback_turning_points"] = [POINT]
    out = __import__(
        "lichess_analyzer_mcp.services.compact_serializer", fromlist=["to_compact_v2"]
    ).to_compact_v2(full, game_meta=GAME_META)
    validate = __import__(
        "lichess_analyzer_mcp.services.compact_serializer", fromlist=["validate_compact"]
    ).validate_compact
    validate(out)
    assert out["comeback_turning_points"] == [POINT]
    jsonschema = pytest.importorskip("jsonschema")
    schema = json.load(open("schemas/single_game_v2_compact_3.0.json", encoding="utf-8"))
    jsonschema.validate(out, schema)
    bad = json.loads(json.dumps(out))
    bad["comeback_turning_points"] = [dict(POINT, side="nobody")]
    with pytest.raises(ValueError):
        validate(bad)
    bad_swing = json.loads(json.dumps(out))
    bad_swing["comeback_turning_points"] = [dict(POINT, win_prob_after=1.5)]
    with pytest.raises(ValueError):
        validate(bad_swing)


def test_narrative_vector_renders_comeback_facts():
    from lichess_analyzer_mcp.services.narrative_vector import (
        build_narrative_vector_v2,
        render_fact_pack_v2,
    )
    from lichess_analyzer_mcp.services.narrative_claims import audit_narrative_claims

    vector = build_narrative_vector_v2(
        {"result": "1-0", "color": "white", "opening": "Caro-Kann", "time_control": "180+2"},
        [],
        comeback_turning_points=[POINT],
    )
    facts = {
        (fact["entity"], fact["claim"]): fact["value"]
        for fact in vector["facts"]
        if str(fact.get("entity", "")).startswith("comeback")
    }
    assert facts[("comeback", "count")] == 1
    assert facts[("comeback", "primary_blunder_label")] == "13. Bxd6"
    assert facts[("comeback.1", "move_label")] == "17... Qd7"
    assert facts[("comeback.1", "side_label")] == "soupeř"
    assert facts[("comeback.1", "kind_label")] == "chyba soupeře"
    assert facts[("comeback.1", "swing_pp")] == 15.6
    assert facts[("comeback.1", "win_prob_before_pct")] == 45
    assert facts[("comeback.1", "win_prob_after_pct")] == 60
    pack = render_fact_pack_v2(vector)
    assert "Cesta zpět po primárním blunderu (pozorovaná čísla, ne výmluva):" in pack
    assert (
        "- 17... Qd7, strana: soupeř, chyba soupeře, šance na výhru 45 % → 60 %, "
        "+15.6 p.b., po primárním blunderu 13. Bxd6." in pack
    )
    audit = audit_narrative_claims(pack, vector)
    assert audit["summary"]["unsupported"] == 0
    assert audit["summary"]["contradicted"] == 0


def test_build_response_exposes_comeback_and_feeds_narrative_vector():
    import asyncio

    from lichess_analyzer_mcp.models.game import GameAnalysis, GameSummary, MoveAnalysis
    from lichess_analyzer_mcp.services.compact_serializer import validate_compact
    from lichess_analyzer_mcp.services.narrative_vector import (
        build_narrative_vector_from_report,
        render_fact_pack_v2,
    )
    from lichess_analyzer_mcp.tools import coaching_single_game as cs

    game = GameSummary(
        id="cb123456",
        platform="lichess",
        opening="Caro-Kann Defense",
        opening_eco="B15",
        color="white",
        result="1-0",
        time_control="180+2",
        date="2026.12.25",
    )
    moves = [
        MoveAnalysis(
            ply=25,
            move_uci="c5d6",
            move_san="Bxd6",
            eval_before=520,
            eval_after=-240,
            win_prob_before=0.91,
            win_prob_after=0.284,
            centipawn_loss=600.0,
            classification="blunder",
            best_move_uci="f1e2",
            best_move_san="Be2",
            is_tactical_motif=False,
            motif_type=None,
            phase="middlegame",
            fen="8/8/8/8/8/8/8/K6k w - - 0 1",
            analyzed=True,
        ),
        MoveAnalysis(
            ply=29,
            move_uci="a2a4",
            move_san="a4",
            eval_before=10,
            eval_after=120,
            win_prob_before=0.30,
            win_prob_after=0.45,
            centipawn_loss=0.0,
            classification="best",
            best_move_uci="a2a4",
            best_move_san="a4",
            is_tactical_motif=False,
            motif_type=None,
            phase="middlegame",
            fen="8/8/8/8/8/8/8/K6k w - - 0 1",
            analyzed=True,
        ),
    ]
    analysis = GameAnalysis(game=game, moves=moves, total_acpl=100.0)
    analysis.auto_annotate()
    analysis.opponent_moves = [
        {
            "ply": 34,
            "san": "Qd7",
            "win_prob_before": 0.543,
            "win_prob_after": 0.387,
            "swing_pp": 15.6,
            "source": "derived_adjacent_player_evals",
        }
    ]

    def fake_scan(obj, exclude_plies=None):
        return [], {}

    import lichess_analyzer_mcp.tools.coaching_single_game as cs_module

    original_scan = cs_module.scan_single_game
    cs_module.scan_single_game = fake_scan
    try:
        result = asyncio.run(
            cs.build_response(
                game_id="cb123456",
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
                output_format="both",
            )
        )
    finally:
        cs_module.scan_single_game = original_scan

    compact = result["compact"]
    detailed = result["detailed"]
    assert [p["ply"] for p in compact["comeback_turning_points"]] == [34, 29]
    assert detailed["comeback_turning_points"] == compact["comeback_turning_points"]
    validate_compact(compact)
    jsonschema = pytest.importorskip("jsonschema")
    schema = json.load(open("schemas/single_game_v2_compact_3.0.json", encoding="utf-8"))
    jsonschema.validate(compact, schema)
    # Rebuilding the vector from the saved report keeps the comeback facts.
    vector = build_narrative_vector_from_report(result)
    facts = {(f["entity"], f["claim"]): f["value"] for f in vector["facts"]}
    assert facts[("comeback", "count")] == 2
    assert facts[("comeback.1", "move_label")] == "17... Qd7"
    assert facts[("comeback.2", "move_label")] == "15. a4"
    pack = render_fact_pack_v2(vector)
    assert "Cesta zpět po primárním blunderu" in pack
    assert "13. Bxd6" in pack
