"""Deterministic advisory: is a deep narrative worth offering?

The recommendation is deliberately *not* a model call and does not live in
compact 3.0. It joins two evidence sources:

* the current compact 3.0 game payload (length, win-probability loss,
  decisive transitions, missed-mate momentum swings);
* the single-user local history from ``analytics.db`` (same pattern seen in at
  least three previous games of the same detector version, high/critical
  severity). The user may switch history off; the UI still chooses compact or
  deep and deep generation always needs an explicit click.

Everything here is advisory and transparent: each trigger returns a reason
code/text, and a missing signal is omitted, never guessed.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

MIN_MOVES_ANALYZED = 20
WP_LOSS_THRESHOLD = 0.18
HISTORY_MIN_PRIOR_GAMES = 3
HISTORY_HIGH_SEVERITIES = frozenset({"high", "critical"})
DISCLAIMER = (
    "Doporučení je pouze pomocné; compact i deep zůstávají na volbě uživatele "
    "a deep se nikdy nespustí automaticky."
)


def _num(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _int(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return int(value)


def _pct(value: float) -> str:
    text = f"{value * 100:.1f}".rstrip("0").rstrip(".")
    return f"{text} %"


def _game_signals(compact: Mapping[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    summary = compact.get("summary")
    summary = summary if isinstance(summary, Mapping) else {}
    moves = _int(summary.get("moves_analyzed"))
    flags = [f for f in (compact.get("flags") or []) if isinstance(f, Mapping)]

    wp_values = [
        value for value in (_num(flag.get("wp_loss")) for flag in flags) if value is not None
    ]
    max_wp = max(wp_values) if wp_values else None

    decisive_plies: list[int] = []
    missed_mate_plies: list[int] = []
    for flag in flags:
        ply = _int(flag.get("ply"))
        if ply is None:
            continue
        if flag.get("decisive") is True and ply not in decisive_plies:
            decisive_plies.append(ply)
        mate_missed = _int(flag.get("mate_missed"))
        if (
            flag.get("momentum") is True
            and mate_missed is not None
            and mate_missed > 0
            and ply not in missed_mate_plies
        ):
            missed_mate_plies.append(ply)

    decisive_plies.sort()
    missed_mate_plies.sort()
    signals = {
        "moves_analyzed": moves,
        "max_wp_loss": round(max_wp, 4) if max_wp is not None else None,
        "decisive_plies": decisive_plies,
        "missed_mate_swing_plies": missed_mate_plies,
    }
    reasons: list[dict[str, Any]] = []
    if moves is not None and moves >= MIN_MOVES_ANALYZED:
        reasons.append(
            {
                "scope": "game",
                "code": "game_length",
                "text": f"Délka partie: {moves} měřených tahů hráče (práh {MIN_MOVES_ANALYZED}).",
            }
        )
    if max_wp is not None and max_wp >= WP_LOSS_THRESHOLD:
        reasons.append(
            {
                "scope": "game",
                "code": "wp_loss_swing",
                "text": (
                    f"Největší pokles šance na výhru: {_pct(max_wp)} "
                    f"(práh {_pct(WP_LOSS_THRESHOLD)})."
                ),
            }
        )
    if decisive_plies:
        reasons.append(
            {
                "scope": "game",
                "code": "decisive_transition",
                "text": (
                    f"Rozhodující změna stavu hry v {len(decisive_plies)} "
                    f"tazích (ply {', '.join(str(p) for p in decisive_plies)})."
                ),
            }
        )
    if missed_mate_plies:
        reasons.append(
            {
                "scope": "game",
                "code": "missed_mate_swing",
                "text": (
                    f"Zmeškaný mat v {len(missed_mate_plies)} tazích bez změny "
                    f"výsledku (ply {', '.join(str(p) for p in missed_mate_plies)})."
                ),
            }
        )
    return signals, reasons


def _history_signals(
    compact: Mapping[str, Any],
    history: Mapping[str, Any] | None,
    *,
    history_used: bool,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    if not history_used or not isinstance(history, Mapping):
        return {
            "used": bool(history_used),
            "available": False,
            "prior_games": 0,
            "same_detector_only": False,
            "patterns": [],
        }, []

    available = history.get("available") is True
    prior_games = _int(history.get("prior_games")) or 0
    same_detector = history.get("same_detector_only") is True
    history_patterns = history.get("patterns")
    history_patterns = history_patterns if isinstance(history_patterns, Mapping) else {}

    current_patterns = [
        pattern for pattern in (compact.get("patterns") or []) if isinstance(pattern, Mapping)
    ]
    by_id: dict[str, Mapping[str, Any]] = {}
    for pattern in current_patterns:
        pattern_id = str(pattern.get("id") or "").strip()
        if pattern_id and pattern_id not in by_id:
            by_id[pattern_id] = pattern

    rows: list[dict[str, Any]] = []
    reasons: list[dict[str, Any]] = []
    for pattern_id in sorted(by_id):
        pattern = by_id[pattern_id]
        row = history_patterns.get(pattern_id)
        if not isinstance(row, Mapping):
            continue
        prior = _int(row.get("prior_games")) or 0
        min_n = row.get("min_n_met") is True and prior >= HISTORY_MIN_PRIOR_GAMES
        severity = str(pattern.get("sev") or "").strip().lower()
        triggered = bool(
            available and same_detector and min_n and severity in HISTORY_HIGH_SEVERITIES
        )
        entry = {
            "pattern_id": pattern_id,
            "name": str(pattern.get("nm") or pattern_id),
            "severity": severity or None,
            "prior_games": prior,
            "min_n_met": min_n,
            "dominant_phase": row.get("dominant_phase"),
            "last_seen_date": row.get("last_seen_date"),
            "triggered": triggered,
        }
        rows.append(entry)
        if triggered:
            label = entry["name"]
            reasons.append(
                {
                    "scope": "history",
                    "code": "history_recurring_pattern",
                    "text": (
                        f"Stejný vzor ({label}) se objevil v {prior} předchozích hrách "
                        f"(stejný detektor; hypotéza, ne pravděpodobnost)."
                    ),
                }
            )
    signals = {
        "used": True,
        "available": available,
        "prior_games": prior_games,
        "excluded_ambiguous_games": _int(history.get("excluded_ambiguous_games")) or 0,
        "same_detector_only": same_detector,
        "patterns": rows,
    }
    return signals, reasons


def build_deep_recommendation(
    compact: Mapping[str, Any],
    history: Mapping[str, Any] | None = None,
    *,
    history_used: bool = True,
) -> dict[str, Any]:
    """Return an explainable `deep | compact` advisory from game + own history."""
    game_signals, reasons = _game_signals(compact)
    history_signals, history_reasons = _history_signals(compact, history, history_used=history_used)
    reasons.extend(history_reasons)
    return {
        "recommended": "deep" if reasons else "compact",
        "reasons": reasons,
        "game_signals": game_signals,
        "history_signals": history_signals,
        "disclaimer": DISCLAIMER,
    }
