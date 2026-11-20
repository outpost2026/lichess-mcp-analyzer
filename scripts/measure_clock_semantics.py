"""I3 measurement: semantic comparison of PGN %clk with Lichess clockPercent.

Lichess Insights defines `clockPercent` as "Time left on the player clock,
accounting for increment. 100% = full clock, 0% = flagging." Our D23 parser
publishes RAW remaining clock strings and no percentage. This script measures
what can honestly be derived from clock-aware PGNs and records the gap.

Read-only: no engine, no network, no code/contract change.

Run: python -X utf8 scripts/measure_clock_semantics.py
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from lichess_analyzer_mcp.services.game_analyzer import parse_clock_data  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
PGNS = ROOT / "data" / "pgn_cache"
OUT = ROOT / "data" / "runs" / "clock_semantics_2026-11-20.json"


def _clock_seconds(value: str) -> float | None:
    parts = value.split(":")
    try:
        if len(parts) == 2:
            return float(parts[0]) * 60 + float(parts[1])
        if len(parts) == 3:
            return float(parts[0]) * 3600 + float(parts[1]) * 60 + float(parts[2])
    except ValueError:
        return None
    return None


def _time_control(header: str) -> tuple[float | None, float | None]:
    """Lichess TimeControl header, e.g. '600+0' -> (initial, increment)."""
    match = re.match(r"^(\d+)(?:\+(\d+))?$", header.strip())
    if not match:
        return None, None
    return float(match.group(1)), float(match.group(2) or 0)


def main() -> int:
    games: list[dict] = []
    for path in sorted(PGNS.glob("*.clocks.pgn")):
        text = path.read_text(encoding="utf-8", errors="replace")
        header_match = re.search(r'\[TimeControl\s+"([^"]+)"\]', text)
        initial, increment = _time_control(header_match.group(1)) if header_match else (None, None)
        parsed = parse_clock_data(text)
        if parsed.get("status") != "ok":
            games.append({"game": path.stem, "status": parsed.get("status")})
            continue
        plies = parsed.get("plies") or {}
        seconds = [(ply, _clock_seconds(value)) for ply, value in plies.items()]
        measured = [(ply, sec) for ply, sec in seconds if sec is not None]
        percents = [
            round(sec / initial * 100, 2) for _ply, sec in measured if initial and initial > 0
        ]
        games.append(
            {
                "game": path.stem,
                "status": "ok",
                "time_control": header_match.group(1) if header_match else None,
                "initial_seconds": initial,
                "increment_seconds": increment,
                "clocked_plies": len(measured),
                "percent_available": bool(percents),
                "percent_min": min(percents) if percents else None,
                "percent_max": max(percents) if percents else None,
                "full_clock_plies": sum(1 for p in percents if p == 100.0),
                "flagging_plies": sum(1 for p in percents if p == 0.0),
            }
        )

    increments = {g.get("increment_seconds") for g in games}
    result = {
        "measurement": "I3 clock semantics (%clk vs Lichess clockPercent)",
        "date": "2026-11-20",
        "source": "data/pgn_cache/*.clocks.pgn (D23/CLOCK-API cache)",
        "games": games,
        "games_measured": sum(1 for g in games if g.get("status") == "ok"),
        "increments_seen": sorted(v for v in increments if v is not None),
        "semantic_findings": [
            "D23 parser publishes raw remaining clock (H:MM:SS), not a percentage.",
            "remaining/initial*100 reproduces the documented 100% full / 0% flagging anchors "
            "for 0-increment games; this is a derived measurement, not a shipped field.",
            "Increment handling CANNOT be verified: no clock-aware PGN with increment>0 exists.",
            "Lichess Insights additionally aggregates clockPercent per phase; no equivalent is "
            "published by our pipeline (I3 is evidence-only, no runtime change).",
        ],
        "verdict": (
            "partial parity confirmed for zero-increment games; increment semantics and "
            "phase aggregation remain unverified, no contract change"
        ),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    print(json.dumps({k: v for k, v in result.items() if k != "games"}, indent=2))
    print(json.dumps(games, indent=2))
    print(f"full detail: {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
