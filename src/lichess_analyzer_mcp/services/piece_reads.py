"""P0 (handoff 2.7) piece_reads: qualitative board facts from measured PVs.

An LLM can say "Nxe4 lost 320 cp" from the numbers, but not "you left the
rook on f1 alive and it threatens Rxf2+" unless the JSON carries that fact.
This module derives piece reads ONLY from SANs that the engine actually
published in `engine_lines` (and from the FEN of the position). It never infers
a threat that is not in the search output, and it skips unparsable SANs.

2.9/Wave 2 keeps the frozen `role: "monster"` alias for old readers and adds
additive, machine-checkable detail: which side moved, the target square, the
captured piece (if any), the forcing kind and whether the forcing move is a
recapture. A recapture is NOT labelled as a threat to the player.
"""

from __future__ import annotations

import chess

_MAX_READS = 2
_MAX_PV_SANS = 4


def reads_for_flag(flag: dict) -> list[dict]:
    """Return at most two piece reads for one flagged move."""
    fen = flag.get("fen_before") or ""
    lines = flag.get("engine_lines") or []
    if not fen or not lines:
        return []
    try:
        board = chess.Board(fen)
    except ValueError:
        return []

    out: list[dict] = []
    seen: set[tuple[str, str]] = set()
    last_capture = None
    pv = list(lines[0].get("pv") or [])[:_MAX_PV_SANS]
    for san in pv:
        if not isinstance(san, str) or not san:
            continue
        try:
            move = board.parse_san(san)
        except (ValueError, AssertionError):
            break  # a broken PV must not produce a made-up piece read
        piece = board.piece_at(move.from_square)
        capture = board.is_capture(move) or "x" in san
        check = board.gives_check(move) or "+" in san or "#" in san
        if piece and (capture or check):
            square = chess.square_name(move.from_square)
            key = (square, piece.symbol())
            if key not in seen:
                seen.add(key)
                victim = board.piece_at(move.to_square)
                out.append(
                    {
                        "sq": square,
                        "pc": piece.symbol(),
                        "role": "monster",  # frozen alias for 2.7/2.8 readers
                        "th": san,
                        "side": "white" if piece.color == chess.WHITE else "black",
                        "target": chess.square_name(move.to_square),
                        "victim": victim.symbol() if capture and victim else None,
                        "kind": "mate" if "#" in san else "check" if check else "capture",
                        "semantic": (
                            "recapture"
                            if capture and last_capture == move.to_square
                            else "check"
                            if check
                            else "threat"
                        ),
                    }
                )
                if len(out) >= _MAX_READS:
                    break
        if capture:
            last_capture = move.to_square
        board.push(move)
    return out
