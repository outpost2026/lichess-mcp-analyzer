"""I7 measurement: close the Q4 experiment using accumulated d14 cache.

Q4 (`declined_forcing_move_at_pivot`) is OFF in production. This script turns
the flag ON *in-process only*, measures how often the candidate actually fires
on cached flagged moves, and reports whether the D4 admission gate can be met.

No engine, no network, no cache mutation, no contract change.

Run: python -X utf8 scripts/measure_q4_experiment.py [--games 99]
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# Must be set BEFORE importing pattern_detector (flag is read at import time).
os.environ["LICHESS_EXPERIMENTAL_Q4"] = "1"

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "data" / "game_cache"
OUT = ROOT / "data" / "runs" / "Q4_experiment_measurement_2026-11-20.json"
FLAGGED = ("blunder", "mistake", "inaccuracy")

from lichess_analyzer_mcp.models.game import GameAnalysis  # noqa: E402
from lichess_analyzer_mcp.services.pattern_detector import (  # noqa: E402
    EXPERIMENTAL_Q4_ENABLED,
    per_move_patterns,
)


def _forcing(san: str) -> bool:
    return any(token in san for token in ("x", "+", "#"))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--games", type=int, default=99)
    args = parser.parse_args()

    files = sorted(CACHE.glob("*_d14n150000.json"))[: args.games]
    if not files:
        print(json.dumps({"error": "no d14n150000 cache files"}))
        return 2

    games = 0
    flagged_moves = 0
    moves_with_best = 0
    forcing_best_moves = 0
    q4_hits = 0
    games_with_q4 = 0
    per_game: list[dict] = []
    examples: list[dict] = []

    for path in files:
        with open(path, encoding="utf-8", errors="replace") as fh:
            data = json.load(fh)
        analysis = GameAnalysis.from_dict(data)
        games += 1
        game_hits = 0
        for move in analysis.moves:
            if (
                not move.analyzed
                or move.centipawn_loss is None
                or move.classification not in FLAGGED
            ):
                continue
            flagged_moves += 1
            best = str(getattr(move, "best_move_san", "") or "")
            played = str(getattr(move, "move_san", "") or "")
            if best:
                moves_with_best += 1
            if best and _forcing(best):
                forcing_best_moves += 1
            ids = {c["pattern_id"] for c in per_move_patterns(move)}
            if "Q4" in ids:
                q4_hits += 1
                game_hits += 1
                if len(examples) < 20:
                    examples.append(
                        {
                            "game": analysis.game.id,
                            "ply": move.ply,
                            "move": played,
                            "best": best,
                            "cp_loss": move.centipawn_loss,
                        }
                    )
        if game_hits:
            games_with_q4 += 1
        per_game.append({"game": analysis.game.id, "q4_hits": game_hits})

    result = {
        "measurement": "Q4 experimental candidate (D4 gate closure)",
        "date": "2026-11-20",
        "cache_pattern": "*_d14n150000.json",
        "flag_enabled_in_process": EXPERIMENTAL_Q4_ENABLED,
        "games": games,
        "games_with_q4": games_with_q4,
        "flagged_moves": flagged_moves,
        "moves_with_measured_best": moves_with_best,
        "forcing_best_moves": forcing_best_moves,
        "q4_hits": q4_hits,
        "q4_rate_per_flagged_move": round(q4_hits / flagged_moves, 5) if flagged_moves else None,
        "q4_rate_per_forcing_best": (
            round(q4_hits / forcing_best_moves, 5) if forcing_best_moves else None
        ),
        "d4_gate": {
            "N_min": 30,
            "N_observed": q4_hits,
            "N_met": q4_hits >= 30,
            "games_min": 10,
            "games_with_q4": games_with_q4,
            "games_met": games_with_q4 >= 10,
            "lift_min": 1.4,
            "lift_evaluable": False,
            "lift_reason": (
                "no labelled outcomes / cross-game cohort for the candidate; "
                "a per-move rate is not a lift over a control"
            ),
            "false_positive_ceiling_evaluable": False,
            "fp_reason": "no labelled FP ground truth in cache",
        },
        "examples": examples,
        "per_game_nonzero": [g for g in per_game if g["q4_hits"] > 0],
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    print(
        json.dumps(
            {k: v for k, v in result.items() if k not in ("examples", "per_game_nonzero")}, indent=2
        )
    )
    print(json.dumps(examples[:5], indent=2))
    print(f"full detail: {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
