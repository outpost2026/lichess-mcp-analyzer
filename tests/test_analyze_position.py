"""Derived single-position engine analysis (per-position deep-dive)."""

from __future__ import annotations

import pytest

from scripts import analyze_position


def test_analyze_fen_projects_multipv_lines(monkeypatch):
    from lichess_analyzer_mcp.services import engine_client

    captured = {}

    def fake_analyze(fen, depth=0, multipv=3, timeout_s=None):
        captured.update(fen=fen, depth=depth, multipv=multipv, timeout_s=timeout_s)
        return [
            {
                "depth": 20,
                "score_cp": 45,
                "mate": None,
                "pv": ["e2e4", "e7e5"],
                "pv_san": ["e4", "e5"],
            },
            {
                "depth": 20,
                "score_cp": None,
                "mate": -3,
                "pv": ["d2d4"],
                "pv_san": ["d4"],
            },
        ], None

    monkeypatch.setattr(engine_client, "analyze_position_ex", fake_analyze)
    fen = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
    result = analyze_position.analyze_fen(fen, depth=20, multipv=3, timeout_s=12.0)
    assert result["schema"] == "position_analysis"
    assert result["version"] == "0.1"
    assert result["fen"] == fen
    assert result["side_to_move"] == "white"
    assert result["score_pov"] == "side_to_move"
    assert result["depth_requested"] == 20
    assert result["multipv"] == 3
    assert captured == {
        "fen": fen,
        "depth": 20,
        "multipv": 3,
        "timeout_s": 12.0,
    }
    assert result["lines"][0] == {
        "rank": 1,
        "depth": 20,
        "score_cp": 45,
        "mate": None,
        "pv": ["e2e4", "e7e5"],
        "pv_san": ["e4", "e5"],
    }
    assert result["lines"][1]["mate"] == -3


def test_analyze_fen_serializes_move_objects_to_uci(monkeypatch):
    from lichess_analyzer_mcp.services import engine_client

    class FakeMove:
        def uci(self):
            return "e2e4"

    monkeypatch.setattr(
        engine_client,
        "analyze_position_ex",
        lambda *a, **k: (
            [
                {
                    "depth": 20,
                    "score_cp": 0,
                    "mate": None,
                    "pv": [FakeMove()],
                    "pv_san": ["e4"],
                }
            ],
            None,
        ),
    )
    result = analyze_position.analyze_fen(
        "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", depth=20
    )
    assert result["lines"][0]["pv"] == ["e2e4"]
    assert result["lines"][0]["pv_san"] == ["e4"]


def test_analyze_fen_rejects_invalid_fen_and_engine_error(monkeypatch):
    with pytest.raises(ValueError):
        analyze_position.analyze_fen("not-a-fen", depth=20)

    from lichess_analyzer_mcp.services import engine_client

    monkeypatch.setattr(
        engine_client,
        "analyze_position_ex",
        lambda *args, **kwargs: ([], "engine call timed out"),
    )
    with pytest.raises(RuntimeError, match="timed out"):
        analyze_position.analyze_fen(
            "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
            depth=20,
        )
