"""Gambit Repertoire KB integration (v3 audit BUG-05).

A recognised gambit move (2. f4 in King's Gambit) is book: excluded from
compact flags, ACPL/accuracy/quality and active detailed flags; the detailed
audit keeps it in `repertoire_book_moves` and the event pack gets KB context.
"""

from __future__ import annotations

import asyncio

import chess
import pytest

from lichess_analyzer_mcp.models.game import GameAnalysis, GameSummary, MoveAnalysis
from lichess_analyzer_mcp.services.compact_serializer import validate_compact
from lichess_analyzer_mcp.tools import coaching_single_game as cs

PGN = "1. e4 e5 2. f4 exf4 3. Nf3 *"


def _fen_after(*ucis: str) -> str:
    board = chess.Board()
    for uci in ucis:
        board.push(chess.Move.from_uci(uci))
    return board.fen()


def _gambit_analysis() -> GameAnalysis:
    game = GameSummary(
        id="gambit12",
        platform="lichess",
        opening="C30 King's Gambit",
        opening_eco="C30",
        color="white",
        result="1-0",
        time_control="180+2",
        date="2026.12.25",
    )
    moves = [
        MoveAnalysis(
            ply=1,
            move_uci="e2e4",
            move_san="e4",
            eval_before=20,
            eval_after=20,
            win_prob_before=0.55,
            win_prob_after=0.55,
            centipawn_loss=0.0,
            classification="best",
            best_move_uci="e2e4",
            best_move_san="e4",
            is_tactical_motif=False,
            motif_type=None,
            phase="opening",
            fen=chess.STARTING_FEN,
        ),
        MoveAnalysis(
            ply=3,
            move_uci="f2f4",
            move_san="f4",
            eval_before=30,
            eval_after=-90,
            win_prob_before=0.56,
            win_prob_after=0.42,
            centipawn_loss=120.0,
            classification="inaccuracy",
            best_move_uci="g1f3",
            best_move_san="Nf3",
            is_tactical_motif=False,
            motif_type=None,
            phase="opening",
            fen=_fen_after("e2e4", "e7e5"),
        ),
        MoveAnalysis(
            ply=5,
            move_uci="g1f3",
            move_san="Nf3",
            eval_before=-20,
            eval_after=-20,
            win_prob_before=0.45,
            win_prob_after=0.45,
            centipawn_loss=0.0,
            classification="best",
            best_move_uci="g1f3",
            best_move_san="Nf3",
            is_tactical_motif=False,
            motif_type=None,
            phase="opening",
            fen=_fen_after("e2e4", "e7e5", "f2f4", "e5f4"),
        ),
    ]
    analysis = GameAnalysis(game=game, moves=moves, total_acpl=43.333)
    analysis.game_plies_total = 5
    analysis.auto_annotate()
    return analysis


def _run(monkeypatch, *, pgn: str = PGN, output_format: str = "both"):
    analysis = _gambit_analysis()
    seen_scan: list[set[int] | None] = []

    def fake_scan(obj, exclude_plies=None):
        seen_scan.append(exclude_plies)
        return [], {}

    monkeypatch.setattr(cs, "scan_single_game", fake_scan)
    result = asyncio.run(
        cs.build_response(
            game_id="gambit12",
            username="",
            detected_color="white",
            depth=14,
            mode="fast",
            deadline_s=60.0,
            call_started=__import__("time").perf_counter(),
            analysis_obj=analysis,
            pgn=pgn,
            io_s=0.0,
            use_llm=False,
            ctx=None,
            output_format=output_format,
        )
    )
    return result, seen_scan


def test_kings_gambit_book_move_is_excluded_from_flags_and_metrics(monkeypatch):
    jsonschema = pytest.importorskip("jsonschema")
    result, seen_scan = _run(monkeypatch)
    compact = result["compact"]
    detailed = result["detailed"]

    assert seen_scan == [{3}]
    assert compact["game"]["repertoire_match"] == {
        "id": "kings_gambit",
        "name_cs": "Královský gambit",
        "gambit_ply": 3,
    }
    # 2. f4 is no longer a compact/active flag or a quality error.
    assert compact["flags"] == []
    assert compact["quality"]["player"]["total"] == 2
    assert compact["quality"]["player"]["inaccuracy"] == 0
    assert compact["summary"]["acpl"] == 0.0
    assert compact["summary"]["acc"] == 100.0
    assert compact["summary"]["phases"]["opening"] == [0.0, 0, 2]
    assert "fen_before" not in compact  # no active flag above cp threshold

    # Detailed audit keeps the suppressed engine flag with its reason.
    assert detailed["flagged_moves"] == []
    book = detailed["repertoire_book_moves"]
    assert len(book) == 1
    assert book[0]["ply"] == 3 and book[0]["san"] == "f4"
    assert book[0]["classification"] == "inaccuracy"
    assert book[0]["book_by_repertoire"] is True
    assert book[0]["suppression_reason"] == "gambit_repertoire_book"
    assert book[0]["repertoire_id"] == "kings_gambit"
    assert detailed["repertoire_match"]["id"] == "kings_gambit"
    assert detailed["repertoire_match"]["matched_by"] == "uci_prefix"
    assert detailed["repertoire_match"]["strategic_idea_cs"]
    assert detailed["analysis"]["acpl"] == 0.0
    assert detailed["analysis"]["accuracy"] == 100.0
    assert detailed["analysis"]["moves_analyzed"] == 2
    assert detailed["analysis"]["phase_stats"]["opening"] == {
        "acpl": 0.0,
        "move_count": 2,
        "flagged": 0,
    }

    validate_compact(compact)
    compact_schema = __import__("json").load(
        open("schemas/single_game_v2_compact_3.0.json", encoding="utf-8")
    )
    jsonschema.validate(compact, compact_schema)
    detailed_schema = __import__("json").load(
        open("schemas/single_game_v1.2.json", encoding="utf-8")
    )
    jsonschema.validate(detailed, detailed_schema)


def test_without_pgn_no_gambit_suppression(monkeypatch):
    result, seen_scan = _run(monkeypatch, pgn="")
    compact = result["compact"]
    assert seen_scan == [None]
    assert "repertoire_match" not in compact["game"]
    assert len(compact["flags"]) == 1
    assert compact["flags"][0]["ply"] == 3
    assert compact["quality"]["player"]["inaccuracy"] == 1
    assert "repertoire_book_moves" not in result["detailed"]


def test_tool_wrapper_passes_pgn_to_build_response(monkeypatch):
    analysis = _gambit_analysis()
    monkeypatch.setattr(cs, "scan_single_game", lambda obj, exclude_plies=None: ([], {}))
    monkeypatch.setattr(
        cs,
        "collect_single_game",
        lambda *a, **k: {
            "analysis": analysis.to_dict(),
            "analysis_obj": analysis,
            "color": "white",
            "pgn": PGN,
            "timings": {"io_s": 0.0},
        },
    )
    result = asyncio.run(
        cs.lichess_coaching_single_game(
            "gambit12", color="white", depth=14, output_format="compact", use_llm=False
        )
    )
    assert result["flags"] == []
    assert result["game"]["repertoire_match"]["id"] == "kings_gambit"
