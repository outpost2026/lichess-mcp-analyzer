"""Deep-only pv_played probe fallback (v3 audit BUG-03)."""

from __future__ import annotations

import chess

from lichess_analyzer_mcp.models.game import GameAnalysis, GameSummary, MoveAnalysis
from lichess_analyzer_mcp.services import pv_recovery
from lichess_analyzer_mcp.services.deep_facts import pv_horizon
from lichess_analyzer_mcp.services.narrative_vector import (
    build_narrative_vector_v2,
    render_fact_pack_v2,
)
from lichess_analyzer_mcp.tools import coaching_single_game as cs

FEN_AFTER_E4_E5 = "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2"


def _move(ply: int, uci: str, san: str, classification: str, rank: int):
    return MoveAnalysis(
        ply=ply,
        move_uci=uci,
        move_san=san,
        eval_before=50,
        eval_after=-160,
        win_prob_before=0.55,
        win_prob_after=0.35,
        centipawn_loss=210.0,
        classification=classification,
        best_move_uci="g1f3",
        best_move_san="Nf3",
        is_tactical_motif=False,
        motif_type=None,
        phase="opening",
        fen=FEN_AFTER_E4_E5,
        analyzed=True,
        engine_lines=[{"rank": 1, "san": "Nf3", "eval_cp": 50, "pv": ["Nf3", "Nc6"]}],
        played_rank=rank,
    )


def _analysis():
    game = GameSummary(
        id="probe123",
        platform="lichess",
        opening="Test Opening",
        opening_eco="C20",
        color="white",
        result="1-0",
        time_control="180+2",
        date="2026.12.25",
    )
    moves = [
        _move(3, "g1f3", "Nf3", "mistake", 0),  # candidate 1
        _move(5, "b1c3", "Nc3", "blunder", 0),  # candidate 2
        _move(7, "d2d4", "d4", "blunder", 1),  # rank in top-3 -> skip
        _move(9, "f1c4", "Bc4", "inaccuracy", 0),  # not mistake/blunder -> skip
    ]
    analysis = GameAnalysis(game=game, moves=moves, total_acpl=100.0)
    analysis.engine_calls = 4
    return analysis


def test_probe_fills_only_outside_top3_mistake_blunder(monkeypatch):
    calls: list[str] = []

    def fake_analyze(fen, depth=0, multipv=3, timeout_s=None, nodes=0):
        calls.append(fen)
        return (
            [
                {
                    "pv_san": ["Qd8", "c3", "Bd7", "d4", "exd4", "Qxd4"],
                    "score_cp": -140,
                    "mate": None,
                }
            ],
            None,
        )

    monkeypatch.setattr(pv_recovery.engine_client, "get_current_hash", lambda: None)
    monkeypatch.setattr(pv_recovery.engine_client, "analyze_position_ex", fake_analyze)
    analysis = _analysis()
    out = pv_recovery.recover_missing_played_pv(analysis, depth=12, max_probes=2)
    assert list(out) == [3, 5]
    assert len(calls) == 2
    # 5-ply cap after the played move.
    assert out[3] == ["Qd8", "c3", "Bd7", "d4", "exd4"]
    assert out[5] == out[3]
    assert analysis.engine_calls == 6
    # Probe is the position AFTER the played move: black to move, knight on f3/c3.
    first = chess.Board(calls[0])
    assert first.turn == chess.BLACK
    assert first.piece_at(chess.F3).symbol() == "N"
    second = chess.Board(calls[1])
    assert second.turn == chess.BLACK
    assert second.piece_at(chess.C3).symbol() == "N"


def test_probe_failure_and_no_candidates_do_not_fabricate(monkeypatch):
    monkeypatch.setattr(pv_recovery.engine_client, "get_current_hash", lambda: None)
    monkeypatch.setattr(
        pv_recovery.engine_client,
        "analyze_position_ex",
        lambda *a, **k: ([], "engine_timeout"),
    )
    analysis = _analysis()
    assert pv_recovery.recover_missing_played_pv(analysis, depth=12) == {}
    assert analysis.engine_calls == 6
    # Only rank-in-lines / inaccuracy moves -> no candidate, no engine call.
    analysis.moves = [analysis.moves[2], analysis.moves[3]]
    calls = []
    monkeypatch.setattr(
        pv_recovery.engine_client,
        "analyze_position_ex",
        lambda *a, **k: calls.append(1) or ([], None),
    )
    assert pv_recovery.recover_missing_played_pv(analysis, depth=12) == {}
    assert calls == []


def test_flagged_moves_apply_probe_and_mark_basis():
    raw = {
        "moves": [
            {
                "ply": 49,
                "move_uci": "f1c4",
                "move_san": "Bc3",
                "classification": "mistake",
                "centipawn_loss": 157.0,
                "eval_before": 60,
                "eval_after": -97,
                "win_prob_before": 0.67,
                "win_prob_after": 0.48,
                "best_move_san": "Na5",
                "engine_lines": [{"rank": 1, "san": "Na5", "pv": ["Na5", "Bb5"]}],
                "played_rank": 0,
                "phase": "middlegame",
                "segment": "middlegame",
                "analyzed": True,
                "fen": FEN_AFTER_E4_E5,
            }
        ]
    }
    plain = cs._flagged_moves(raw)
    assert plain[0]["pv_played"] == []
    assert plain[0]["pv_played_unavailable"] == "rank_not_in_engine_lines"
    assert "pv_played_basis" not in plain[0]
    probed = cs._flagged_moves(raw, probed_played_pv={49: ["Qd8", "c3", "Bd7"]})
    assert probed[0]["pv_played"] == ["Qd8", "c3", "Bd7"]
    assert probed[0]["pv_played_unavailable"] is None
    assert probed[0]["pv_played_basis"] == "after_move_probe"


def test_deep_facts_and_renderer_mark_probe_basis():
    horizon = pv_horizon(
        chess.STARTING_FEN,
        "white",
        engine_lines=[{"rank": 1, "san": "e4", "pv": ["e4", "e5"]}],
        pv_played=["e5", "Nf3", "Nc6"],
        played_uci="e2e4",
        played_san="e4",
        pv_played_basis="after_move_probe",
    )
    assert horizon["played"]["available"] is True
    assert horizon["played"]["basis"] == "after_move_probe"
    assert "basis" not in horizon["best"]
    deep = {
        "version": "1.1",
        "max_pv_plies": 5,
        "flags": {
            "1": {
                "ply": 1,
                "san": "e4",
                "snapshot": None,
                "pv_horizon": horizon,
            }
        },
    }
    vector = build_narrative_vector_v2(
        {
            "result": "1-0",
            "color": "white",
            "opening": "Test",
            "time_control": "180+2",
        },
        [],
        deep_facts=deep,
        deep_fact_version="1.1",
    )
    facts = {(f["entity"], f["claim"]): f["value"] for f in vector["facts"]}
    assert facts[("deep.1", "played_horizon_basis")] == "after_move_probe"
    assert ("deep.1", "best_horizon_basis") not in facts
    pack = render_fact_pack_v2(vector)
    assert "varianta po odehraném tahu: 1... e5 2. Nf3 2... Nc6" in pack
    assert "zdroj: sonda pozice po tahu (samostatný dotaz)" in pack
    assert "materiál na horizontu" not in pack
    assert "bez matu i šachu" not in pack
