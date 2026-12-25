"""Calibrated move accuracy (Lichess win-percentage formula, deterministic).

Replaces the uncalibrated ``internal_cp_linear`` score as the published
``accuracy`` metric. The formula mirrors lichess-org/lila
``AccuracyPercent.scala`` (source checked 2026-12-25):

* ``Win% = 100 / (1 + exp(-0.00368208 * clamp(cp, -1000, 1000)))``
* per-move ``winDiff = max(0, win_before - win_after)`` (mover POV, percentage
  points)
* ``move accuracy = clamp(103.1668100711649 * exp(-0.04354415386753951 *
  winDiff) - 3.166924740191411 + 1, 0, 100)`` (the ``+1`` is Lichess'
  uncertainty bonus)
* game accuracy = mean of a volatility-weighted mean and the harmonic mean of
  the player's own move accuracies (sliding win%-window standard deviation,
  clamped to [0.5, 12]).

No engine or network call is made; values come only from the measured
``eval_before``/``eval_after`` pair of each player move (already in the cache).
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from typing import Any

ACCURACY_METHOD_WINPROB = "lichess_winprob_exp"
# Legacy method kept only so old payload/cache rows remain readable.
ACCURACY_METHOD_INTERNAL_LINEAR = "internal_cp_linear"

WIN_CP_CLAMP = 1000.0
WIN_LOGISTIC_K = 0.00368208
ACC_A = 103.1668100711649
ACC_K = 0.04354415386753951
ACC_B = -3.166924740191411
ACC_UNCERTAINTY_BONUS = 1.0


def _num(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def clamp_cp(cp: float) -> float:
    """Clamp centipawns to the Lichess eval ceiling +/-1000."""
    return max(-WIN_CP_CLAMP, min(WIN_CP_CLAMP, float(cp)))


def win_percent(cp: Any) -> float | None:
    """Lichess Win% (0-100) from Stockfish centipawns, mover POV."""
    value = _num(cp)
    if value is None:
        return None
    ceiled = clamp_cp(value)
    return 100.0 / (1.0 + math.exp(-WIN_LOGISTIC_K * ceiled))


def move_accuracy(before_cp: Any, after_cp: Any) -> float | None:
    """Calibrated accuracy (0-100) of one move from eval before/after (mover POV)."""
    before = win_percent(before_cp)
    after = win_percent(after_cp)
    if before is None or after is None:
        return None
    win_diff = max(0.0, before - after)
    raw = ACC_A * math.exp(-ACC_K * win_diff) + ACC_B + ACC_UNCERTAINTY_BONUS
    return max(0.0, min(100.0, raw))


def _pstdev(values: list[float]) -> float:
    if len(values) < 2:
        return 0.0
    mean = sum(values) / len(values)
    variance = sum((value - mean) ** 2 for value in values) / len(values)
    return math.sqrt(variance)


def accuracy_from_win_values(
    win_pairs: Iterable[tuple[float, float]],
) -> float | None:
    """Aggregate own-move win% pairs using the lila gameAccuracy recipe."""
    pairs = list(win_pairs)
    if not pairs:
        return None
    seq: list[float] = []
    for before, after in pairs:
        seq.append(float(before))
        seq.append(float(after))
    window = max(2, min(8, (len(seq) - 1) // 10))
    pair_count = len(seq) - 1
    weights: list[float] = []
    for index in range(pair_count):
        start = max(0, index - (window - 2))
        chunk = seq[start : start + window]
        if len(chunk) < 2:
            chunk = seq[:window]
        weights.append(max(0.5, min(12.0, _pstdev(chunk))))

    accuracies: list[float] = []
    own_weights: list[float] = []
    for move_index, (before, after) in enumerate(pairs):
        win_diff = max(0.0, float(before) - float(after))
        raw = ACC_A * math.exp(-ACC_K * win_diff) + ACC_B + ACC_UNCERTAINTY_BONUS
        accuracies.append(max(0.0, min(100.0, raw)))
        own_weights.append(weights[2 * move_index])
    weight_sum = sum(own_weights)
    if weight_sum > 0:
        weighted = sum(a * w for a, w in zip(accuracies, own_weights)) / weight_sum
    else:
        weighted = sum(accuracies) / len(accuracies)
    if any(a <= 0.0 for a in accuracies):
        harmonic = 0.0
    else:
        harmonic = len(accuracies) / sum(1.0 / a for a in accuracies)
    return round((weighted + harmonic) / 2.0, 1)


def _move_eval_pair(move: Any) -> tuple[float, float] | None:
    if isinstance(move, Mapping):
        if move.get("analyzed") is False or move.get("classification") == "unanalyzed":
            return None
        before = _num(move.get("eval_before"))
        after = _num(move.get("eval_after"))
        if before is None:
            before = _num(move.get("eval_before_mover_cp"))
        if after is None:
            after = _num(move.get("eval_after_mover_cp"))
    else:
        if not getattr(move, "analyzed", True):
            return None
        before = _num(getattr(move, "eval_before", None))
        after = _num(getattr(move, "eval_after", None))
    if before is None or after is None:
        return None
    return before, after


def accuracy_from_eval_pairs(pairs: Iterable[tuple[Any, Any]]) -> float | None:
    """Calibrated accuracy from raw (eval_before, eval_after) cp pairs."""
    win_pairs: list[tuple[float, float]] = []
    for before, after in pairs:
        before_win = win_percent(before)
        after_win = win_percent(after)
        if before_win is None or after_win is None:
            continue
        win_pairs.append((before_win, after_win))
    return accuracy_from_win_values(win_pairs)


def accuracy_from_moves(moves: Iterable[Any]) -> float | None:
    """Calibrated game accuracy from player's measured moves (objects or dicts)."""
    pairs: list[tuple[float, float]] = []
    for move in moves or ():
        pair = _move_eval_pair(move)
        if pair is not None:
            pairs.append(pair)
    return accuracy_from_eval_pairs(pairs)


def internal_linear_accuracy(moves: Iterable[Any]) -> float | None:
    """Legacy ``mean(max(0, 100 - 0.15 * cp_loss))`` kept for diagnostics only."""
    values: list[float] = []
    for move in moves or ():
        if isinstance(move, Mapping):
            if move.get("analyzed") is False:
                continue
            loss = _num(move.get("centipawn_loss"))
        else:
            if not getattr(move, "analyzed", True):
                continue
            loss = _num(getattr(move, "centipawn_loss", None))
        if loss is None:
            continue
        values.append(max(0.0, 100.0 - 0.15 * loss))
    if not values:
        return None
    return round(sum(values) / len(values), 1)
