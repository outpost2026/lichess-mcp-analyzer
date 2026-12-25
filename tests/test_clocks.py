"""ISSUE-6: prev_move plus PGN clock fields (no invented values)."""

import json

import pytest

from lichess_analyzer_mcp.models.game import GameAnalysis, GameSummary, MoveAnalysis
from lichess_analyzer_mcp.services import game_analyzer as ga
from lichess_analyzer_mcp.services.compact_serializer import to_compact_v2, validate_compact


def _summary():
    return GameSummary(
        id="clock1",
        platform="lichess",
        opening="Test",
        opening_eco="C20",
        color="white",
        result="1-0",
        time_control="300+3",
    )


def _move(ply, san="Nf3", prev_move_san=""):
    return MoveAnalysis(
        ply=ply,
        move_uci="g1f3",
        move_san=san,
        eval_before=20.0,
        eval_after=10.0,
        win_prob_before=0.5,
        win_prob_after=0.45,
        centipawn_loss=60.0,
        classification="inaccuracy",
        best_move_uci="",
        best_move_san="",
        is_tactical_motif=False,
        motif_type=None,
        phase="opening",
        prev_move_san=prev_move_san,
    )


def test_clock_seconds_increment_and_fields():
    assert ga.clock_seconds("0:05:00") == 300.0
    assert ga.clock_seconds("4:59") == 299.0
    assert ga.clock_seconds("1:02:03") == 3723.0
    assert ga.clock_seconds("bad") is None
    assert ga.clock_seconds(None) is None
    assert ga.clock_seconds("0:60") is None
    assert ga.clock_increment_seconds("300+3") == 3.0
    assert ga.clock_increment_seconds("180+2") == 2.0
    assert ga.clock_increment_seconds("") == 0.0

    plies = {1: "0:05:00", 3: "0:04:59", 5: "0:05:01"}
    assert ga.clock_fields_for_ply(plies, ply=1, time_control="300+3") == (None, 300.0)
    # 299 + 3 increment - 301 = 1 second spent on move 5.
    assert ga.clock_fields_for_ply(plies, ply=5, time_control="300+3") == (1.0, 301.0)
    # string keys from JSON cache and missing clock are handled honestly
    assert ga.clock_fields_for_ply({"3": "0:04:59"}, ply=3, time_control="300+0") == (None, 299.0)
    assert ga.clock_fields_for_ply(plies, ply=2, time_control="300+3") == (None, None)


def test_analyze_pgn_cache_hit_enriches_prev_move_from_pgn(monkeypatch):
    cached = GameAnalysis(game=_summary(), moves=[_move(3)])
    monkeypatch.setattr(ga, "_load_cached_analysis", lambda *a, **k: cached)
    pgn = "1. e4 e5 2. Nf3 Nc6 1-0\n"
    got = ga.analyze_pgn(
        pgn, "white", depth=14, game_id="clock1", use_cache=True, strict_depth=True
    )
    assert got.moves[0].prev_move_san == "e5"
    assert got._cache_hit is True


def test_compact_flag_clock_and_prev_move_fields_validate():
    jsonschema = pytest.importorskip("jsonschema")
    from tests.test_compact_serializer import FULL, GAME_META

    full = json.loads(json.dumps(FULL))
    full["flagged_moves"][0].update(
        {"prev_move": "e5", "time_spent_s": 4.0, "clock_remaining_s": 298.0}
    )
    out = to_compact_v2(full, game_meta=GAME_META)
    validate_compact(out)
    flag = out["flags"][0]
    assert flag["prev_move"] == "e5"
    assert flag["time_spent_s"] == 4.0
    assert flag["clock_remaining_s"] == 298.0
    schema = json.load(open("schemas/single_game_v2_compact_3.0.json", encoding="utf-8"))
    jsonschema.validate(out, schema)
    bad = json.loads(json.dumps(out))
    bad["flags"][0]["time_spent_s"] = -1
    with pytest.raises(ValueError):
        validate_compact(bad)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(bad, schema)
