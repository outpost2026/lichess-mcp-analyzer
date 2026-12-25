"""P2 deterministic recommend_deep rules (game + single-user history)."""

from __future__ import annotations

from lichess_analyzer_mcp.services.deep_recommendation import build_deep_recommendation


def _compact(*, moves=10, flags=None, patterns=None):
    return {
        "v": "3.0",
        "summary": {"moves_analyzed": moves},
        "flags": flags or [],
        "patterns": patterns or [],
    }


def _history(*, patterns, available=True, prior_games=5, same_detector=True):
    return {
        "scope": "single_user_local_history",
        "available": available,
        "prior_games": prior_games,
        "excluded_ambiguous_games": 1,
        "same_detector_only": same_detector,
        "patterns": patterns,
    }


def _pattern_row(prior_games, *, min_n=None, dominant="middlegame"):
    return {
        "pattern_id": "T",
        "prior_games": prior_games,
        "min_n_met": prior_games >= 3 if min_n is None else min_n,
        "dominant_phase": dominant,
        "last_seen_date": "2026-12-01",
        "detector_versions": ["DBCL-A"],
    }


def test_quiet_short_game_without_history_recommends_compact():
    out = build_deep_recommendation(
        _compact(moves=19, flags=[{"ply": 5, "wp_loss": 0.05}]),
        None,
    )
    assert out["recommended"] == "compact"
    assert out["reasons"] == []
    assert out["game_signals"]["max_wp_loss"] == 0.05
    assert out["history_signals"]["used"] is True
    assert out["history_signals"]["available"] is False
    assert "volbě uživatele" in out["disclaimer"]


def test_game_rules_length_wp_loss_decisive_and_missed_mate():
    out = build_deep_recommendation(
        _compact(
            moves=20,
            flags=[
                {"ply": 12, "wp_loss": 0.18},
                {"ply": 20, "decisive": True},
                {"ply": 24, "momentum": True, "mate_missed": 2},
                {"ply": 26, "momentum": True},
            ],
        )
    )
    assert out["recommended"] == "deep"
    codes = [reason["code"] for reason in out["reasons"]]
    assert codes == [
        "game_length",
        "wp_loss_swing",
        "decisive_transition",
        "missed_mate_swing",
    ]
    signals = out["game_signals"]
    assert signals["max_wp_loss"] == 0.18
    assert signals["decisive_plies"] == [20]
    assert signals["missed_mate_swing_plies"] == [24]


def test_missing_wp_loss_is_ignored_not_zero_and_decisive_only_on_true():
    out = build_deep_recommendation(
        _compact(
            moves=19,
            flags=[
                {"ply": 4, "decisive": False, "momentum": True, "mate_missed": 0},
                {"ply": 8, "wp_loss": None},
            ],
        )
    )
    assert out["recommended"] == "compact"
    assert out["game_signals"]["max_wp_loss"] is None


def test_history_recurring_high_pattern_triggers_and_low_or_below_n_does_not():
    compact = _compact(
        patterns=[
            {"id": "T", "nm": "unseen_threat", "sev": "high"},
            {"id": "C", "nm": "attention_tunneling", "sev": "critical"},
            {"id": "B", "nm": "automatic_grab", "sev": "low"},
            {"id": "U", "nm": "no_history", "sev": "high"},
        ]
    )
    history = _history(
        patterns={
            "T": _pattern_row(3),
            "C": _pattern_row(2),
            "B": _pattern_row(9),
        }
    )
    out = build_deep_recommendation(compact, history)
    assert out["recommended"] == "deep"
    assert [r["code"] for r in out["reasons"]] == ["history_recurring_pattern"]
    assert "unseen_threat" in out["reasons"][0]["text"]
    rows = {row["pattern_id"]: row for row in out["history_signals"]["patterns"]}
    assert rows["T"]["triggered"] is True
    assert rows["C"]["triggered"] is False
    assert rows["B"]["triggered"] is False
    assert "U" not in rows
    assert out["history_signals"]["prior_games"] == 5
    assert out["history_signals"]["excluded_ambiguous_games"] == 1


def test_history_can_be_switched_off_or_mismatched_detector():
    compact = _compact(patterns=[{"id": "T", "nm": "unseen_threat", "sev": "high"}])
    history = _history(patterns={"T": _pattern_row(5)})
    off = build_deep_recommendation(compact, history, history_used=False)
    assert off["recommended"] == "compact"
    assert off["history_signals"]["used"] is False
    assert off["history_signals"]["patterns"] == []

    mismatch = build_deep_recommendation(
        compact,
        _history(patterns={"T": _pattern_row(5)}, same_detector=False),
    )
    assert mismatch["recommended"] == "compact"
    assert mismatch["history_signals"]["same_detector_only"] is False
    assert mismatch["history_signals"]["patterns"][0]["triggered"] is False


def test_game_and_history_reasons_are_both_returned():
    out = build_deep_recommendation(
        _compact(
            moves=20,
            patterns=[{"id": "T", "nm": "unseen_threat", "sev": "high"}],
        ),
        _history(patterns={"T": _pattern_row(4)}),
    )
    assert [r["scope"] for r in out["reasons"]] == ["game", "history"]
    assert out["recommended"] == "deep"
