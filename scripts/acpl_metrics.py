"""Mate-outlier-safe ACPL math shared by the card and the analytics DB.

Both consumers reduce the same compact payload; keeping the rule here avoids
two slightly different definitions of "clean ACPL". Raw payload values are
never modified — this module only derives projections.
"""

from __future__ import annotations

from typing import Any

PHASE_KEYS = ("opening", "middlegame", "endgame")

# A cp loss above this value is a mate-level sentinel, not a pawn loss
# (_accuracy_warning in coaching_single_game uses the same threshold).
MATE_OUTLIER_CP = 5000.0


def flag_loss(flag: dict[str, Any]) -> float | None:
    """cp_loss of a compact flag (`cp`) or a detailed flag (`cp_loss`)."""
    raw = flag.get("cp")
    if raw is None:
        raw = flag.get("cp_loss")
    if isinstance(raw, bool) or raw is None:
        return None
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None


def is_mate_outlier(flag: dict[str, Any]) -> bool:
    loss = flag_loss(flag)
    if loss is not None and loss > MATE_OUTLIER_CP:
        return True
    return bool(
        flag.get("mate_after")
        or flag.get("mate_in")
        or flag.get("mate_via")
        or flag.get("mate_missed")
    )


def measured_moves(analysis: dict[str, Any], phase_stats: dict[str, Any]) -> int | None:
    for key in ("moves_analyzed", "player_moves_total", "moves_total"):
        value = analysis.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0:
            return int(value)
    total = 0
    for stats in phase_stats.values():
        if isinstance(stats, dict):
            count = stats.get("move_count")
            if isinstance(count, (int, float)) and not isinstance(count, bool):
                total += int(count)
    return total or None


def clean_acpl(
    summary: dict[str, Any],
    analysis: dict[str, Any],
    flags: list[dict[str, Any]],
    phase_stats: dict[str, Any],
) -> tuple[Any, int, int | None]:
    """ACPL with mate-sentinel move losses removed from the mean.

    A mate score is encoded near 10000 cp, so one mate blunder adds ~9600 cp
    to the sum and swamps the average (864 ACPL instead of 63). The raw ACPL
    stays untouched; the third element is the remaining denominator.
    """
    raw = summary.get("acpl")
    measured = measured_moves(analysis, phase_stats)
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        return None, 0, measured
    outliers = [flag for flag in flags if is_mate_outlier(flag)]
    if not outliers:
        return raw, 0, measured
    losses = [flag_loss(flag) for flag in outliers]
    if (
        not measured
        or len(outliers) >= measured
        or any(loss is None or loss <= 0 for loss in losses)
    ):
        return None, 0, measured
    remaining = float(raw) * measured - sum(loss for loss in losses if loss is not None)
    if remaining < 0:
        return None, 0, measured
    return round(remaining / (measured - len(outliers)), 1), len(outliers), measured - len(outliers)


def clean_phases(
    phase_stats: dict[str, Any], detailed_flags: list[dict[str, Any]]
) -> dict[str, list[Any]]:
    """Per-phase ACPL with mate sentinels removed (same shape as compact phases)."""
    if not phase_stats or not detailed_flags:
        return {}
    cleaned: dict[str, list[Any]] = {}
    for key in PHASE_KEYS:
        stats = phase_stats.get(key)
        if not isinstance(stats, dict):
            continue
        acpl = stats.get("acpl")
        moves = stats.get("move_count")
        if (
            isinstance(acpl, bool)
            or not isinstance(acpl, (int, float))
            or isinstance(moves, bool)
            or not isinstance(moves, (int, float))
            or moves <= 0
        ):
            continue
        outliers = [
            flag
            for flag in detailed_flags
            if str(flag.get("phase") or "") == key and is_mate_outlier(flag)
        ]
        if not outliers:
            cleaned[key] = [acpl, stats.get("flagged")]
            continue
        losses = [flag_loss(flag) for flag in outliers]
        if len(outliers) >= moves or any(loss is None or loss <= 0 for loss in losses):
            continue
        remaining = float(acpl) * float(moves) - sum(loss for loss in losses if loss is not None)
        if remaining < 0:
            continue
        cleaned[key] = [round(remaining / (moves - len(outliers)), 1), stats.get("flagged")]
    return cleaned
