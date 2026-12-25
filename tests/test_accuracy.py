"""D64: calibrated Lichess-style accuracy replaces internal_cp_linear."""

from __future__ import annotations

from lichess_analyzer_mcp.models.game import GameAnalysis, GameSummary, MoveAnalysis
from lichess_analyzer_mcp.services.accuracy import (
    ACCURACY_METHOD_WINPROB,
    accuracy_from_eval_pairs,
    accuracy_from_moves,
    accuracy_from_win_values,
    internal_linear_accuracy,
    move_accuracy,
    win_percent,
)

# 24 white moves of mzIxzQ0q (eval_before, eval_after, cp_loss), player POV.
MZ_EVAL_PAIRS = [
    (48, 35),
    (41, 7),
    (44, -53),
    (-68, -69),
    (-39, -60),
    (-76, -71),
    (-61, -71),
    (-54, -71),
    (-47, -63),
    (-72, -55),
    (-45, -75),
    (-78, -94),
    (-71, -150),
    (-137, -245),
    (-225, -303),
    (-320, -414),
    (-407, -407),
    (-399, -491),
    (-514, -470),
    (-527, -509),
    (-510, -518),
    (-512, -523),
    (-536, -681),
    (-693, -723),
]
MZ_CP_LOSSES = [
    0,
    43,
    89,
    19,
    5,
    0,
    3,
    8,
    14,
    0,
    36,
    30,
    75,
    104,
    58,
    102,
    0,
    0,
    0,
    0,
    0,
    0,
    154,
    134,
]


def _moves():
    return [
        {
            "analyzed": True,
            "eval_before": before,
            "eval_after": after,
            "centipawn_loss": loss,
        }
        for (before, after), loss in zip(MZ_EVAL_PAIRS, MZ_CP_LOSSES)
    ]


def test_lichess_formula_known_values_and_clamping():
    assert win_percent(0) == 50.0
    assert win_percent(1000) == win_percent(5000)  # eval ceiling +/-1000 cp
    assert win_percent(-1000) == win_percent(-5000)
    assert win_percent(1000) > 97.0
    assert win_percent(-1000) < 3.0
    assert win_percent(None) is None
    assert win_percent(True) is None
    # Win% 55 -> 50 (5 percentage points) => Lichess formula ~80.8 %.
    assert accuracy_from_win_values([(55.0, 50.0)]) == 80.8
    assert accuracy_from_win_values([(50.0, 55.0)]) == 100.0
    assert move_accuracy(0, 0) == 100.0
    assert move_accuracy(0, 100) == 100.0  # winning chances did not drop
    # Monotonic severity and mate-sentinel clamping.
    assert move_accuracy(0, -100) > move_accuracy(0, -500) > move_accuracy(0, -1000)
    assert move_accuracy(0, -1000) == move_accuracy(0, -2000)
    assert move_accuracy(10000, 850) == move_accuracy(1000, 850)


def test_mzIxzQ0q_calibrated_accuracy_replaces_inflated_linear_score():
    moves = _moves()
    calibrated = accuracy_from_moves(moves)
    legacy = internal_linear_accuracy(moves)
    assert calibrated == 87.5
    assert legacy == 94.5
    assert calibrated is not None and legacy is not None
    # The old linear score inflated the bad game by 7 percentage points.
    assert legacy - calibrated == 7.0
    # All-best zero-change sequence stays perfect.
    flat = [{"analyzed": True, "eval_before": 20 + i, "eval_after": 20 + i} for i in range(10)]
    assert accuracy_from_moves(flat) == 100.0
    # No measured evals -> no invented accuracy.
    assert accuracy_from_moves([]) is None
    assert accuracy_from_moves([{"analyzed": False, "eval_before": 0, "eval_after": -500}]) is None


def test_accuracy_is_not_linearized_by_big_single_move():
    # One huge loss should hurt calibrated accuracy far more than the old
    # linear mean over ten otherwise clean moves.
    moves = [{"analyzed": True, "eval_before": 0, "eval_after": 0} for _ in range(9)]
    moves.append({"analyzed": True, "eval_before": 0, "eval_after": -900})
    legacy_moves = [{"analyzed": True, "centipawn_loss": 0.0} for _ in range(9)] + [
        {"analyzed": True, "centipawn_loss": 900.0}
    ]
    calibrated = accuracy_from_moves(moves)
    legacy = internal_linear_accuracy(legacy_moves)
    assert calibrated is not None and legacy is not None
    assert calibrated < 90.0
    assert legacy == 90.0
    assert calibrated < legacy


def test_phase_stats_and_auto_annotate_use_calibrated_accuracy():
    game = GameAnalysis(
        game=GameSummary(
            id="testgame",
            platform="lichess",
            opening="Test",
            opening_eco="C00",
            color="white",
            result="1-0",
        )
    )
    game.moves = [
        MoveAnalysis(
            ply=1,
            move_uci="e2e4",
            move_san="e4",
            eval_before=30,
            eval_after=30,
            win_prob_before=0.5,
            win_prob_after=0.5,
            centipawn_loss=0.0,
            classification="best",
            best_move_uci="e2e4",
            best_move_san="e4",
            is_tactical_motif=False,
            motif_type=None,
            phase="opening",
        ),
        MoveAnalysis(
            ply=3,
            move_uci="f2f4",
            move_san="f4",
            eval_before=30,
            eval_after=-120,
            win_prob_before=0.54,
            win_prob_after=0.34,
            centipawn_loss=150.0,
            classification="mistake",
            best_move_uci="g1f3",
            best_move_san="Nf3",
            is_tactical_motif=False,
            motif_type=None,
            phase="opening",
        ),
    ]
    game.auto_annotate()
    expected = accuracy_from_moves(game.moves)
    assert expected is not None and expected < 100.0
    assert game.accuracy == expected
    assert game.accuracy_method == ACCURACY_METHOD_WINPROB
    assert game.internal_accuracy_score == expected
    assert game.phase_stats["opening"]["accuracy"] == expected
    # Legacy cache row with old linear accuracy gets the calibrated number on load.
    raw = game.to_dict()
    raw["accuracy"] = 88.8
    raw["internal_accuracy_score"] = 88.8
    raw["accuracy_method"] = "internal_cp_linear"
    loaded = GameAnalysis.from_dict(raw)
    assert loaded.accuracy == expected
    assert loaded.accuracy_method == ACCURACY_METHOD_WINPROB
    assert accuracy_from_eval_pairs([(0, 0), (0, -100)]) is not None
