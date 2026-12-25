"""ISSUE-4: deterministic move-quality profile for player and opponent."""

from lichess_analyzer_mcp.services.move_quality import (
    OPPONENT_BLUNDER_PP,
    OPPONENT_INACCURACY_PP,
    OPPONENT_MISTAKE_PP,
    build_move_quality,
    build_opponent_quality,
    build_player_quality,
    build_positive_profile,
)
from lichess_analyzer_mcp.services.narrative_vector import build_positive_profile as legacy_positive


def test_player_quality_counts_skip_unanalyzed_and_unknown():
    moves = [
        {"classification": "best"},
        {"classification": "good"},
        {"classification": "inaccuracy"},
        {"classification": "mistake"},
        {"classification": "blunder"},
        {"classification": "unanalyzed"},
        {"classification": None},
        {},
        "not-a-move",
    ]
    got = build_player_quality(moves)
    assert got == {
        "total": 5,
        "best": 1,
        "good": 1,
        "inaccuracy": 1,
        "mistake": 1,
        "blunder": 1,
        "quality_share": 0.4,
        "source": "analysis.moves[].classification",
    }
    assert build_positive_profile(moves) == {
        "total": 5,
        "best": 1,
        "good": 1,
        "inaccuracy": 1,
        "mistake": 1,
        "blunder": 1,
    }
    assert legacy_positive(moves) == build_positive_profile(moves)
    assert build_positive_profile([{"classification": None}]) is None
    assert build_player_quality([{"classification": "unanalyzed"}]) is None


def test_opponent_quality_thresholds_and_no_invented_best():
    assert OPPONENT_INACCURACY_PP < OPPONENT_MISTAKE_PP < OPPONENT_BLUNDER_PP
    opponent = [
        {"swing_pp": 34.9},  # blunder boundary inclusive
        {"swing_pp": 34.89},  # mistake
        {"swing_pp": 20.34},  # mistake boundary inclusive
        {"swing_pp": 20.33},  # inaccuracy
        {"swing_pp": 7.15},  # inaccuracy boundary inclusive
        {"swing_pp": 7.14},  # good
        {"swing_pp": -3.0},  # good (improved opponent position)
        {"swing_pp": None},  # skipped
        {"san": "e5"},  # skipped (no measured swing)
        "not-a-move",
    ]
    got = build_opponent_quality(opponent)
    assert got == {
        "total": 7,
        "good": 2,
        "inaccuracy": 2,
        "mistake": 2,
        "blunder": 1,
        "quality_share": 0.2857,
        "source": "derived_adjacent_player_evals",
    }
    assert "best" not in got
    assert build_opponent_quality([]) is None
    assert build_opponent_quality([{"swing_pp": True}]) is None


def test_build_move_quality_sides_and_absence():
    assert build_move_quality([], []) is None
    player = build_move_quality([{"classification": "best"}, {"classification": "good"}], [])
    assert player is not None and "opponent" not in player
    assert player["player"]["quality_share"] == 1.0
    opp = build_move_quality([], [{"swing_pp": 40.0}, {"swing_pp": 1.0}])
    assert opp is not None and "player" not in opp
    assert opp["opponent"]["blunder"] == 1
    assert opp["opponent"]["quality_share"] == 0.5
    both = build_move_quality(
        [{"classification": "blunder"}],
        [{"swing_pp": 1.0}],
    )
    assert set(both or {}) == {"player", "opponent"}
    assert both["player"]["quality_share"] == 0.0
