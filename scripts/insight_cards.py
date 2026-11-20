"""I1/I4/I5 CLI: render Insight cards from cached compact 2.9 reports.

Read-only over data/reports. No engine, no network, no LLM, no schema change.

Usage:
    python -X utf8 scripts/insight_cards.py data/reports/single_game_*.json
    python -X utf8 scripts/insight_cards.py --color white path/to/report.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from lichess_analyzer_mcp.services.insight_cards import (  # noqa: E402
    build_insight_cards,
    render_insight_section,
)


def _pick_compact(payload: dict[str, Any], color: str) -> tuple[dict[str, Any], int | None]:
    if isinstance(payload.get("compact"), dict):
        compact = payload["compact"]
        detailed = payload.get("detailed") if isinstance(payload.get("detailed"), dict) else {}
        analysis = detailed.get("analysis") if isinstance(detailed.get("analysis"), dict) else {}
        moves = analysis.get("moves_analyzed")
        return compact, moves if isinstance(moves, int) else None
    if color in payload and isinstance(payload.get(color), dict):
        return payload[color], None  # cached report has no move denominator
    if isinstance(payload.get("v"), str):
        return payload, None
    raise ValueError("unrecognised report structure")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", type=Path)
    parser.add_argument("--color", default="white", choices=("white", "black"))
    parser.add_argument("--json", action="store_true", help="print raw insight dicts")
    args = parser.parse_args()

    insights_all = []
    for path in args.paths:
        payload = json.loads(path.read_text(encoding="utf-8"))
        compact, moves_n = _pick_compact(payload, args.color)
        game = compact.get("game") if isinstance(compact.get("game"), dict) else {}
        insights = build_insight_cards(compact, moves_analyzed=moves_n)
        insights_all.append(
            {"game": game.get("id"), "color": game.get("color"), "insights": insights}
        )

    if args.json:
        print(json.dumps(insights_all, ensure_ascii=False, indent=2))
        return 0

    for entry in insights_all:
        game, insights = entry["game"], entry["insights"]
        print(f"=== {game} ({entry['color']}) ===")
        for card in insights["cards"]:
            ex = card["example"]
            example = (
                f"p{ex['ply']} {ex['move']} ({int(ex['cp'])} cp)"
                if ex.get("ply") is not None and ex.get("cp") is not None
                else "no exact ply in compact"
            )
            print(
                f"- {card['id']:<18} value={card['value']} {card['unit']:<5} "
                f"n={card['n']} dir={card['direction']:<9} sufficient={card['sufficient']} "
                f"example={example}"
            )
        highlights = insights["highlights"]
        print(f"  strengths={[c['id'] for c in highlights['strengths']]}")
        print(f"  issues={[c['id'] for c in highlights['issues']]}")
        print(f"  insufficient={[i['id'] for i in insights['insufficient']]}")
        print()
    print(render_insight_section(insights_all[-1]["insights"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
