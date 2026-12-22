"""Single-position engine deep-dive (derived annotation, not a game report).

Analyzes one FEN at an exact requested depth with MultiPV, without touching
the game analysis cache or canonical game report. Output is intentionally a
small derived payload for the HTML chart's "explore this position" action.

Usage:
    python -X utf8 scripts/analyze_position.py --fen "<FEN>" --depth 20 --multipv 3 --out out.json
"""

from __future__ import annotations

import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

POSITION_SCHEMA = "position_analysis"
POSITION_VERSION = "0.1"


def analyze_fen(
    fen: str,
    *,
    depth: int = 20,
    multipv: int = 3,
    timeout_s: float = 180.0,
) -> dict:
    """Run a fresh Stockfish search for one FEN and return a small projection."""
    import chess

    from lichess_analyzer_mcp.services.engine_client import analyze_position_ex

    board = chess.Board(str(fen).strip())
    lines, error = analyze_position_ex(
        board.fen(), depth=int(depth), multipv=int(multipv), timeout_s=float(timeout_s)
    )
    if error:
        raise RuntimeError(str(error))
    projected = []
    for rank, line in enumerate(lines[: int(multipv)], 1):
        raw_pv = list(line.get("pv") or [])
        pv_uci = [item.uci() if hasattr(item, "uci") else str(item) for item in raw_pv]
        projected.append(
            {
                "rank": rank,
                "depth": line.get("depth"),
                "score_cp": line.get("score_cp"),
                "mate": line.get("mate"),
                "pv": pv_uci,
                "pv_san": [str(item) for item in (line.get("pv_san") or [])],
            }
        )
    return {
        "schema": POSITION_SCHEMA,
        "version": POSITION_VERSION,
        "fen": board.fen(),
        "side_to_move": "white" if board.turn == chess.WHITE else "black",
        "score_pov": "side_to_move",
        "depth_requested": int(depth),
        "multipv": int(multipv),
        "lines": projected,
    }


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__ or "")
    parser.add_argument("--fen", required=True)
    parser.add_argument("--depth", type=int, default=20)
    parser.add_argument("--multipv", type=int, default=3)
    parser.add_argument("--timeout-s", type=float, default=180.0)
    parser.add_argument("--out", default="")
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    try:
        payload = analyze_fen(
            args.fen,
            depth=args.depth,
            multipv=args.multipv,
            timeout_s=args.timeout_s,
        )
    except Exception as exc:  # noqa: BLE001 - CLI must report clean error
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
    else:
        print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
