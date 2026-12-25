"""Mate-aware secondary evaluation metrics (ISSUE-3).

Raw centipawn loss is deliberately kept for detector classification and
`game_impact` (a missed mate must remain a blunder via `mate_missed` /
`game_impact`). Mate scores are sentinel ~10000 cp, so raw ACPL/accuracy can be
dominated by a few missed mates while the player is still winning.

This module computes a second, additive view: cap both evaluations at
+/-1000 cp before taking their difference and aggregating ACPL/accuracy.
Nothing here changes canonical `centipawn_loss`, classifications, patterns or
cache keys.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from lichess_analyzer_mcp.models.game import PHASE_METHOD_DEFAULT, PHASES, effective_phase_of
from lichess_analyzer_mcp.services.accuracy import accuracy_from_eval_pairs

CAP_CP = 1000.0


def _num(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def cap_cp(value: Any) -> float | None:
    number = _num(value)
    if number is None:
        return None
    return max(-CAP_CP, min(CAP_CP, number))


def capped_cp_loss(move: Mapping[str, Any]) -> float | None:
    """Capped cp loss from mover POV; None when evals cannot be reconstructed."""
    best = move.get("best_eval")
    if _num(best) is None:
        best = move.get("best_eval_mover_cp")
    after = move.get("eval_after")
    if _num(after) is None:
        after = move.get("eval_after_mover_cp")
    raw_loss = _num(move.get("centipawn_loss"))
    after_num = _num(after)
    raw_loss_num = _num(raw_loss)
    if _num(best) is None and after_num is not None and raw_loss_num is not None:
        # Legacy/fixture move without anchor: reconstruct the anchor only when
        # the algebra holds (best_eval = eval_after + cp_loss).
        best = after_num + raw_loss_num
    best_cap = cap_cp(best)
    after_cap = cap_cp(after)
    if best_cap is None or after_cap is None:
        return None
    return round(max(0.0, best_cap - after_cap), 1)


def move_phase(move: Mapping[str, Any]) -> str:
    phase = effective_phase_of(
        str(move.get("segment") or move.get("phase") or ""),
        str(move.get("phase_method") or PHASE_METHOD_DEFAULT),
        str(move.get("chess_phase") or ""),
    )
    return phase if phase in PHASES else ""


def _aggregate(losses: list[float]) -> float | None:
    if not losses:
        return None
    return round(sum(losses) / len(losses), 1)


def _move_eval_pair(move: Mapping[str, Any]) -> tuple[float | None, float | None]:
    before = _num(move.get("eval_before"))
    if before is None:
        before = _num(move.get("eval_before_mover_cp"))
    if before is None:
        before = _num(move.get("best_eval"))
    after = _num(move.get("eval_after"))
    if after is None:
        after = _num(move.get("eval_after_mover_cp"))
    return before, after


def capped_metrics(moves: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """Return additive `{acpl_capped, accuracy_capped, phases_capped}` if measured.

    `acpl_capped` uses capped cp losses; `accuracy_capped` uses the calibrated
    Lichess win-percentage formula (D64) over capped before/after evals.
    """
    all_losses: list[float] = []
    phase_losses: dict[str, list[float]] = {phase: [] for phase in PHASES}
    eval_pairs: list[tuple[float | None, float | None]] = []
    for move in moves or ():
        if not isinstance(move, Mapping):
            continue
        if move.get("analyzed") is False or move.get("classification") == "unanalyzed":
            continue
        loss = capped_cp_loss(move)
        if loss is None:
            continue
        all_losses.append(loss)
        phase = move_phase(move)
        if phase:
            phase_losses[phase].append(loss)
        eval_pairs.append(_move_eval_pair(move))
    overall = _aggregate(all_losses)
    if overall is None:
        return {}
    accuracy_capped = accuracy_from_eval_pairs(eval_pairs)
    out: dict[str, Any] = {
        "acpl_capped": overall,
    }
    if accuracy_capped is not None:
        out["accuracy_capped"] = accuracy_capped
    if any(phase_losses.values()):
        phases_out: dict[str, float | None] = {}
        for phase in PHASES:
            phase_agg = _aggregate(phase_losses[phase])
            phases_out[phase] = phase_agg
        out["phases_capped"] = phases_out
    return out


def win_prob_loss(move: Mapping[str, Any]) -> float | None:
    """Non-negative player-POV win-probability loss, rounded to 4 decimals."""
    before = _num(move.get("win_prob_before"))
    after = _num(move.get("win_prob_after"))
    if before is None or after is None:
        return None
    return round(max(0.0, before - after), 4)
