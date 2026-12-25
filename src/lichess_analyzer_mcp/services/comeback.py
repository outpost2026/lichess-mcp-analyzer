"""Deterministic comeback turning points (v3 audit BUG-02).

When a player's blunder flips the game from winning to losing, yet the final
result contradicts that post-blunder evaluation state, 1-2 largest positive
player win-probability jumps after the blunder are published as
``comeback_turning_points``. They are derived only from measured/derived win
probabilities already in the analysis (player moves + N2 opponent moves); no
engine call is made and no causality is invented.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

COMEBACK_MAX_POINTS = 2
COMEBACK_MIN_SWING_PP = 10.0
PRIMARY_BLUNDER_MIN_WP_BEFORE = 0.60
PRIMARY_BLUNDER_MAX_WP_AFTER = 0.40
CONTRADICTION_WP_MAX = 0.40


def _num(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _int(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return int(value)


def _player_outcome(result: Any, color: Any) -> str:
    res = str(result or "").strip()
    side = str(color or "").strip().lower()
    if res == "1/2-1/2":
        return "draw"
    if res == "1-0":
        if side == "white":
            return "win"
        if side == "black":
            return "loss"
    if res == "0-1":
        if side == "black":
            return "win"
        if side == "white":
            return "loss"
    return "unknown"


def _contradicts_post_blunder_state(player_outcome: str, wp_after: float) -> bool:
    """Result contradicts the state right after the primary blunder."""
    if wp_after > CONTRADICTION_WP_MAX:
        return False
    return player_outcome in ("win", "draw")


def comeback_turning_points(
    moves: Iterable[Mapping[str, Any]],
    opponent_moves: Iterable[Mapping[str, Any]],
    *,
    result: Any,
    color: Any,
) -> list[dict[str, Any]]:
    """Return 0-2 deterministic comeback points, sorted by swing then ply."""
    outcome = _player_outcome(result, color)
    if outcome not in ("win", "draw"):
        return []
    move_list = [m for m in moves if isinstance(m, Mapping)]
    opp_list = [m for m in opponent_moves if isinstance(m, Mapping)]

    primary_candidates: list[tuple[float, int, Mapping[str, Any]]] = []
    for move in move_list:
        if str(move.get("classification") or "") != "blunder":
            continue
        ply = _int(move.get("ply"))
        before = _num(move.get("win_prob_before"))
        after = _num(move.get("win_prob_after"))
        if ply is None or before is None or after is None:
            continue
        if before < PRIMARY_BLUNDER_MIN_WP_BEFORE or after > PRIMARY_BLUNDER_MAX_WP_AFTER:
            continue
        primary_candidates.append((before - after, ply, move))
    if not primary_candidates:
        return []
    # Most severe winning->losing blunder; earliest ply breaks ties.
    _swing, primary_ply, primary = max(primary_candidates, key=lambda item: (item[0], -item[1]))
    primary_san = str(primary.get("move_san") or primary.get("san") or "?")
    before = _num(primary.get("win_prob_before"))
    after = _num(primary.get("win_prob_after"))
    if before is None or after is None:
        return []
    if not _contradicts_post_blunder_state(outcome, after):
        return []

    points: list[dict[str, Any]] = []
    for move in move_list:
        ply = _int(move.get("ply"))
        if ply is None or ply <= primary_ply:
            continue
        if not move.get("analyzed", True):
            continue
        wp_before = _num(move.get("win_prob_before"))
        wp_after = _num(move.get("win_prob_after"))
        if wp_before is None or wp_after is None:
            continue
        gain_pp = (wp_after - wp_before) * 100.0
        if gain_pp < COMEBACK_MIN_SWING_PP:
            continue
        points.append(
            {
                "ply": ply,
                "san": str(move.get("move_san") or move.get("san") or "?"),
                "side": "player",
                "kind": "player_move",
                "swing_pp": round(gain_pp, 1),
                "win_prob_before": round(wp_before, 4),
                "win_prob_after": round(wp_after, 4),
                "primary_blunder_ply": primary_ply,
                "primary_blunder_san": primary_san,
                "source": "analysis.moves[].win_prob_before/after",
            }
        )
    for move in opp_list:
        ply = _int(move.get("ply"))
        if ply is None or ply <= primary_ply:
            continue
        swing = _num(move.get("swing_pp"))
        opp_before = _num(move.get("win_prob_before"))
        opp_after = _num(move.get("win_prob_after"))
        if swing is None or opp_before is None or opp_after is None:
            continue
        if swing < COMEBACK_MIN_SWING_PP:
            continue
        # Opponent POV -> player POV.
        player_before = 1.0 - opp_before
        player_after = 1.0 - opp_after
        points.append(
            {
                "ply": ply,
                "san": str(move.get("san") or "?"),
                "side": "opponent",
                "kind": "opponent_error",
                "swing_pp": round(swing, 1),
                "win_prob_before": round(player_before, 4),
                "win_prob_after": round(player_after, 4),
                "primary_blunder_ply": primary_ply,
                "primary_blunder_san": primary_san,
                "source": str(move.get("source") or "derived_adjacent_player_evals"),
            }
        )
    if not points:
        return []
    points.sort(key=lambda item: (-float(item["swing_pp"]), int(item["ply"])))
    return points[:COMEBACK_MAX_POINTS]
