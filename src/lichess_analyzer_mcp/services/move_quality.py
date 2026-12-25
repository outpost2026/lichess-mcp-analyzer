"""Deterministic move-quality profile for the analysed player and opponent.

ISSUE-4: the share of quality moves (best/good) among all classified moves is
a deterministic, high-SNR signal that does not need a new engine call.

* Player moves are engine-classified in ``analysis.moves[]`` already:
  ``best``/``good``/``inaccuracy``/``mistake``/``blunder`` (plus
  ``unanalyzed`` for genuinely unmeasured placeholders, which is excluded).
* Opponent moves are not engine-searched by the single-game pipeline (N2).
  Their buckets are derived from the already persisted adjacent player
  win-probability swings in ``opponent_moves[]``: ``swing_pp`` is the
  opponent's win-probability loss in percentage points (positive = the move
  hurt the opponent). We map the canonical cp-loss thresholds 50/150/300 to
  win-probability loss at an equal position via the pipeline's Elo-style
  logistic. Opponent ``best`` is therefore not measured and is never
  invented; non-error moves are counted as ``good``.

The single source of these counts is shared by compact/detailed serializers,
the V2 narrative fact pack, the deterministic report and insight cards.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping
from typing import Any

PLAYER_CLASSES = ("best", "good", "inaccuracy", "mistake", "blunder")
QUALITY_CLASSES = ("best", "good")
ERROR_CLASSES = ("inaccuracy", "mistake", "blunder")
SOURCE_PLAYER = "analysis.moves[].classification"
SOURCE_OPPONENT = "derived_adjacent_player_evals"

# game_analyzer._classify_move thresholds: inaccuracy >= 50, mistake >= 150,
# blunder >= 300 cp. At an equal position the pipeline's logistic
# p = 1 / (1 + 10 ** (-cp/400)) gives these win-probability losses:
# 50 cp -> 7.15 pp, 150 cp -> 20.34 pp, 300 cp -> 34.90 pp.
OPPONENT_INACCURACY_PP = 7.15
OPPONENT_MISTAKE_PP = 20.34
OPPONENT_BLUNDER_PP = 34.90


def player_quality_counts(
    moves: Iterable[Mapping[str, Any]],
) -> dict[str, int] | None:
    """Count measured player moves by engine classification.

    ``unanalyzed`` placeholders and unknown/empty classifications are not
    measured moves and are excluded from both the total and the class counts.
    """
    counts: Counter[str] = Counter()
    for move in moves or ():
        if not isinstance(move, Mapping):
            continue
        classification = move.get("classification")
        if classification in PLAYER_CLASSES:
            counts[str(classification)] += 1
    total = sum(counts.values())
    if total <= 0:
        return None
    out = {"total": int(total)}
    for key in PLAYER_CLASSES:
        out[key] = int(counts.get(key, 0))
    return out


def build_positive_profile(
    moves: Iterable[Mapping[str, Any]],
) -> dict[str, int] | None:
    """Backward-compatible player counts used by the V2 fact pack.

    Returns ``None`` when no move carries a measured classification. The
    ``unanalyzed`` placeholder is excluded (it is not a move quality).
    """
    return player_quality_counts(moves)


def build_player_quality(
    moves: Iterable[Mapping[str, Any]],
) -> dict[str, Any] | None:
    counts = player_quality_counts(moves)
    if counts is None:
        return None
    total = counts["total"]
    quality_count = counts["best"] + counts["good"]
    out: dict[str, Any] = dict(counts)
    out["quality_share"] = round(quality_count / total, 4)
    out["source"] = SOURCE_PLAYER
    return out


def build_opponent_quality(
    opponent_moves: Iterable[Mapping[str, Any]] | None,
) -> dict[str, Any] | None:
    """Derive opponent quality buckets from existing win-prob swings.

    No engine call is made for opponent moves. Only entries with a numeric
    ``swing_pp`` are counted; entries without one are not guessed. ``best`` is
    intentionally absent because it is not measured without an engine search.
    """
    counts = {
        "total": 0,
        "good": 0,
        "inaccuracy": 0,
        "mistake": 0,
        "blunder": 0,
    }
    for move in opponent_moves or ():
        if not isinstance(move, Mapping):
            continue
        swing = move.get("swing_pp")
        if isinstance(swing, bool) or not isinstance(swing, (int, float)):
            continue
        swing_value = float(swing)
        counts["total"] += 1
        if swing_value >= OPPONENT_BLUNDER_PP:
            counts["blunder"] += 1
        elif swing_value >= OPPONENT_MISTAKE_PP:
            counts["mistake"] += 1
        elif swing_value >= OPPONENT_INACCURACY_PP:
            counts["inaccuracy"] += 1
        else:
            counts["good"] += 1
    if counts["total"] <= 0:
        return None
    out: dict[str, Any] = {key: int(value) for key, value in counts.items()}
    out["quality_share"] = round(out["good"] / out["total"], 4)
    out["source"] = SOURCE_OPPONENT
    return out


def build_move_quality(
    moves: Iterable[Mapping[str, Any]],
    opponent_moves: Iterable[Mapping[str, Any]] | None = None,
) -> dict[str, Any] | None:
    """Return ``{player, opponent}`` quality profile, or None if no data.

    ``player`` uses engine classifications; ``opponent`` is the derived
    win-prob proxy. Each side is omitted when it has no measured entries.
    """
    player = build_player_quality(moves)
    opponent = build_opponent_quality(opponent_moves)
    out: dict[str, Any] = {}
    if player is not None:
        out["player"] = player
    if opponent is not None:
        out["opponent"] = opponent
    return out or None
