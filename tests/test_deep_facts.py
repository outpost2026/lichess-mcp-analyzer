"""P3 deep-only deterministic facts: PV horizon + position snapshot."""

from __future__ import annotations

from lichess_analyzer_mcp.services.deep_facts import (
    NARRATIVE_DEEP_FACT_VERSION,
    build_deep_facts,
    build_history_facts,
    position_snapshot,
    pv_horizon,
)


def test_position_snapshot_startpos_has_only_king_in_center():
    snap = position_snapshot(
        "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
        "white",
    )
    assert snap is not None
    assert snap["material_balance_mover_cp"] == 0
    assert snap["pawn_structure_tags"] == ["king_in_center"]
    assert snap["king_in_center"] is True
    assert snap["king_square"] == "e1"
    assert snap["open_files"] == []
    assert snap["semi_open_files_mover"] == []


def test_position_snapshot_pawn_tags_are_conservative_and_mover_relative():
    # White pawns a2/c2, no black pawns: both isolated + passed, open files b,d-h.
    snap = position_snapshot("4k3/8/8/8/8/8/P1P5/4K3 w - - 0 1", "white")
    assert snap is not None
    assert snap["pawn_structure_tags"] == [
        "isolated_pawn",
        "passed_pawn",
        "open_file",
        "king_in_center",
    ]
    assert snap["passed_pawns_mover"] == ["a2", "c2"]
    assert snap["isolated_pawn_files_mover"] == ["a", "c"]
    assert "b" in snap["open_files"] and "d" in snap["open_files"]
    assert snap["semi_open_files_mover"] == []

    # Black has pawn b7 vs white a2/a3: doubled + isolated + semi-open b + open c-h.
    doubled = position_snapshot("4k3/1p6/8/8/8/P7/P7/4K3 w - - 0 1", "white")
    assert doubled is not None
    assert "doubled_pawns" in doubled["pawn_structure_tags"]
    assert "isolated_pawn" in doubled["pawn_structure_tags"]
    assert "semi_open_file" in doubled["pawn_structure_tags"]
    assert "passed_pawn" not in doubled["pawn_structure_tags"]
    assert doubled["doubled_pawn_files_mover"] == ["a"]
    assert doubled["semi_open_files_mover"] == ["b"]

    # Same board from Black's perspective: the pawn tags flip side.
    black = position_snapshot("4k3/1p6/8/8/8/P7/P7/4K3 b - - 0 1", "black")
    assert black is not None
    assert black["material_balance_mover_cp"] == -100
    assert black["semi_open_files_mover"] == ["a"]
    assert black["passed_pawns_mover"] == []  # white a2/a3 controls the adjacent file ahead
    assert black["king_square"] == "e8"
    assert black["king_in_center"] is True


def test_position_snapshot_passed_pawn_requires_no_opponent_pawn_ahead():
    fen = "4k3/8/8/4P3/3p4/8/8/4K3 w - - 0 1"
    snap = position_snapshot(fen, "white")
    assert snap is not None
    assert snap["passed_pawns_mover"] == ["e5"]
    assert position_snapshot("not-a-fen", "white") is None
    assert position_snapshot(fen, "both") is None


def test_pv_horizon_best_line_material_delta_and_mate_terminal():
    # White can capture the black rook on e2: +500 cp material delta at horizon.
    capture = pv_horizon(
        "4k3/p7/8/8/8/8/4r2P/4K3 w - - 0 1",
        "white",
        engine_lines=[{"rank": 1, "san": "Kxe2", "pv": ["Kxe2"]}],
    )
    best = capture["best"]
    assert best["available"] is True
    assert best["line"] == ["Kxe2"]
    assert best["horizon_plies"] == 1
    assert best["material_delta_mover_cp"] == 500
    assert best["material_balance_mover_cp"] == 0
    assert best["terminal"] == "none"

    mate = pv_horizon(
        "6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1",
        "white",
        engine_lines=[{"rank": 1, "san": "Ra8#", "pv": ["Ra8#"]}],
    )["best"]
    assert mate["available"] is True
    assert mate["terminal"] == "mate_for_mover"
    assert mate["line"] == ["Ra8#"]

    check = pv_horizon(
        "4k3/8/8/8/8/8/8/4K2R w K - 0 1",
        "white",
        engine_lines=[{"rank": 1, "san": "Rh8+", "pv": ["Rh8+"]}],
    )["best"]
    assert check["terminal"] == "check"


def test_pv_horizon_best_rank_selection_partial_and_invalid_san():
    lines = [
        {"rank": 2, "san": "d4", "pv": ["d4", "d5"]},
        {"rank": 1, "san": "e4", "pv": ["e4", "e5", "Nf3"]},
    ]
    out = pv_horizon(
        "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
        "white",
        engine_lines=lines,
    )["best"]
    assert out["line"] == ["e4", "e5", "Nf3"]
    assert out["horizon_plies"] == 3
    assert out["material_delta_mover_cp"] == 0

    partial = pv_horizon(
        "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
        "white",
        engine_lines=[{"rank": 1, "san": "e4", "pv": ["e4", "not_a_move", "Nf3"]}],
    )["best"]
    assert partial["available"] is True
    assert partial["partial"] is True
    assert partial["reason"] == "invalid_san_partial"
    assert partial["line"] == ["e4"]

    invalid = pv_horizon(
        "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
        "white",
        engine_lines=[{"rank": 1, "san": "nope", "pv": ["nope"]}],
    )["best"]
    assert invalid["available"] is False
    assert invalid["reason"] == "invalid_san"
    assert invalid["material_delta_mover_cp"] is None


def test_pv_horizon_played_line_includes_played_capture_and_continuation():
    out = pv_horizon(
        "4k3/p7/8/8/8/8/4r2P/4K3 w - - 0 1",
        "white",
        engine_lines=[],
        pv_played=["Kd7"],
        played_uci="e1e2",
        played_san="Kxe2",
    )
    assert out["best"]["available"] is False
    assert out["best"]["reason"] == "no_engine_lines"
    played = out["played"]
    assert played["available"] is True
    assert played["played_move"] == "e1e2"
    assert played["line"] == ["Kd7"]
    assert played["material_delta_mover_cp"] == 500
    assert played["horizon_plies"] == 1

    missing = pv_horizon(
        "4k3/p7/8/8/8/8/4r2P/4K3 w - - 0 1",
        "white",
        pv_played=[],
        played_san="Kxe2",
    )["played"]
    assert missing["available"] is False
    assert missing["reason"] == "no_played_pv"

    bad = pv_horizon(
        "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
        "white",
        pv_played=["e5"],
        played_san="Zz9",
    )["played"]
    assert bad["available"] is False
    assert bad["reason"] == "played_move_unparsable"


def test_history_facts_filter_current_patterns_sort_and_respect_switch():
    patterns = [
        {"pattern_id": "U", "pattern_name": "unseen_threat", "severity": "high"},
        {"pattern_id": "T", "pattern_name": "tactical_shaped_move_error", "severity": "medium"},
        {"pattern_id": "B", "pattern_name": "automatic_grab", "severity": "high"},
    ]
    history = {
        "available": True,
        "prior_games": 42,
        "excluded_ambiguous_games": 19,
        "same_detector_only": True,
        "patterns": {
            "T": {
                "prior_games": 12,
                "min_n_met": True,
                "dominant_phase": "middlegame",
                "last_seen_date": "2026-12-20",
                "detector_versions": ["DBCL-1"],
            },
            "U": {
                "prior_games": 7,
                "min_n_met": True,
                "dominant_phase": "endgame",
                "last_seen_date": "2026-12-19",
                "detector_versions": ["DBCL-1"],
            },
            "B": {
                "prior_games": 2,
                "min_n_met": False,
                "dominant_phase": None,
                "last_seen_date": None,
                "detector_versions": ["DBCL-1"],
            },
            "C": {
                "prior_games": 30,
                "min_n_met": True,
                "dominant_phase": "opening",
                "last_seen_date": "2026-12-18",
                "detector_versions": ["DBCL-1"],
            },
        },
    }
    out = build_history_facts(patterns, history, limit=3)
    assert out["used"] is True
    assert out["available"] is True
    assert out["prior_games"] == 42
    assert out["excluded_ambiguous_games"] == 19
    assert [row["pattern_id"] for row in out["patterns"]] == ["T", "U", "B"]
    assert out["patterns"][0]["prior_games"] == 12
    assert out["patterns"][0]["dominant_phase"] == "middlegame"
    assert out["patterns"][2]["min_n_met"] is False

    assert build_history_facts(patterns, None)["used"] is False
    unavailable = build_history_facts(patterns, {"available": False, "prior_games": 0})
    assert unavailable["used"] is True
    assert unavailable["available"] is False
    assert unavailable["patterns"] == []


def test_build_deep_facts_bounds_flags_and_keeps_version():
    flags = [
        {
            "ply": 10,
            "san": "Kxe2",
            "cp_loss": 500,
            "fen_before": "4k3/p7/8/8/8/8/4r2P/4K3 w - - 0 1",
            "uci": "e1e2",
            "engine_lines": [{"rank": 1, "san": "Kxe2", "pv": ["Kxe2"]}],
            "pv_played": ["Kd7"],
        },
        {
            "ply": 4,
            "san": "Nf3",
            "cp_loss": 20,
            "fen_before": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
        },
    ]
    facts = build_deep_facts(flags, color="white", limit=1)
    assert facts["version"] == NARRATIVE_DEEP_FACT_VERSION
    assert facts["max_pv_plies"] == 5
    assert list(facts["flags"]) == ["10"]
    row = facts["flags"]["10"]
    assert row["san"] == "Kxe2"
    assert row["snapshot"]["material_balance_mover_cp"] == -500
    assert row["pv_horizon"]["best"]["material_delta_mover_cp"] == 500
    assert row["pv_horizon"]["played"]["line"] == ["Kd7"]
    assert build_deep_facts(flags, color="both")["flags"] == {}
    assert build_deep_facts("not-a-list", color="white")["flags"] == {}
