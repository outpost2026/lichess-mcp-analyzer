"""ISSUE-3: mate-aware capped secondary metrics and wp_loss."""

from lichess_analyzer_mcp.services.eval_metrics import (
    cap_cp,
    capped_cp_loss,
    capped_metrics,
    win_prob_loss,
)


def test_cap_cp_and_capped_cp_loss_mate_sentinel():
    assert cap_cp(9995) == 1000.0
    assert cap_cp(-9997) == -1000.0
    assert cap_cp(850) == 850.0
    assert cap_cp(True) is None
    # 3E7f9UcC-style missed mates
    assert capped_cp_loss({"best_eval": 9995, "eval_after": 850, "centipawn_loss": 9145}) == 150.0
    assert capped_cp_loss({"best_eval": 10000, "eval_after": 1041, "centipawn_loss": 8959}) == 0.0
    assert capped_cp_loss({"best_eval": 9997, "eval_after": 985, "centipawn_loss": 9012}) == 15.0
    # legacy/fixture move without anchor reconstructs best = after + cp_loss
    assert capped_cp_loss({"eval_after": -90, "centipawn_loss": 120}) == 120.0
    assert capped_cp_loss({"centipawn_loss": 120}) is None
    assert capped_cp_loss({}) is None


def test_capped_metrics_overall_and_phases_skip_unanalyzed():
    moves = [
        {
            "classification": "best",
            "best_eval": 30,
            "eval_after": 20,
            "centipawn_loss": 10,
            "phase": "opening",
            "analyzed": True,
        },
        {
            "classification": "blunder",
            "best_eval": 9995,
            "eval_after": 850,
            "centipawn_loss": 9145,
            "phase": "middlegame",
            "analyzed": True,
        },
        {
            "classification": "unanalyzed",
            "best_eval": 0,
            "eval_after": 0,
            "centipawn_loss": None,
            "phase": "endgame",
            "analyzed": False,
        },
    ]
    got = capped_metrics(moves)
    # capped losses: 10 and 150 -> ACPL 80.0; accuracy_capped is calibrated
    # Lichess-style accuracy (D64), not the old linear cp-loss average.
    assert got["acpl_capped"] == 80.0
    assert got["accuracy_capped"] == 95.0
    assert got["phases_capped"] == {"opening": 10.0, "middlegame": 150.0, "endgame": None}
    assert capped_metrics([{"classification": "unanalyzed", "analyzed": False}]) == {}


def test_win_prob_loss_non_negative_and_rounded():
    assert win_prob_loss({"win_prob_before": 0.8762, "win_prob_after": 0.5502}) == 0.326
    assert win_prob_loss({"win_prob_before": 0.5, "win_prob_after": 0.6}) == 0.0
    assert win_prob_loss({"win_prob_before": None, "win_prob_after": 0.5}) is None
    assert win_prob_loss({"win_prob_before": True, "win_prob_after": 0.5}) is None
