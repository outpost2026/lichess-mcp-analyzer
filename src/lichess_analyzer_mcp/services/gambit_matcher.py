"""Deterministic Gambit Repertoire KB (v1.0).

A small, explicit opening-book config (``config/gambit_repertoire.json``)
lets the coaching layer recognise a known gambit line and stop treating the
intentional gambit move as an opening mistake. The KB is domain context, not
a detector: matching is an exact UCI prefix on the player's side, with a
conservative ECO fallback for transpositions inside the first six plies.

No engine/network call is made here. Unknown or malformed entries are ignored
rather than guessed.
"""

from __future__ import annotations

import json
import os
from collections.abc import Mapping, Sequence
from typing import Any

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
DEFAULT_REPERTOIRE_PATH = os.path.join(ROOT, "config", "gambit_repertoire.json")
REPERTOIRE_SCHEMA = "gambit_repertoire"
REPERTOIRE_VERSION = "1.0"
ECO_FALLBACK_MAX_PLY = 6
MIN_ECO_FALLBACK_PLIES = 4


def _norm_side(value: Any) -> str:
    text = str(value or "").strip().lower()
    if text in ("white", "w"):
        return "white"
    if text in ("black", "b"):
        return "black"
    return ""


def _norm_uci_list(value: Any) -> list[str]:
    if not isinstance(value, (list, tuple)):
        return []
    out = [str(item).strip().lower() for item in value if isinstance(item, str) and item.strip()]
    return out


def _entry(raw: Any) -> dict[str, Any] | None:
    if not isinstance(raw, Mapping):
        return None
    entry_id = str(raw.get("id") or "").strip()
    name_cs = str(raw.get("name_cs") or "").strip()
    side = _norm_side(raw.get("side"))
    trigger = _norm_uci_list(raw.get("trigger_moves_uci"))
    raw_ply = raw.get("gambit_ply")
    if isinstance(raw_ply, bool) or raw_ply is None:
        return None
    try:
        gambit_ply = int(raw_ply)
    except (TypeError, ValueError):
        return None
    if not entry_id or not name_cs or not side or not trigger or gambit_ply <= 0:
        return None
    if gambit_ply > len(trigger):
        return None
    return {
        "id": entry_id,
        "name_cs": name_cs,
        "side": side,
        "trigger_moves_uci": trigger,
        "gambit_ply": gambit_ply,
        "eco_prefixes": [
            str(code).strip().upper()
            for code in (raw.get("eco_prefixes") or [])
            if isinstance(code, str) and str(code).strip()
        ],
        "strategic_idea_cs": str(raw.get("strategic_idea_cs") or "").strip(),
        "key_squares": [
            str(square).strip()
            for square in (raw.get("key_squares") or [])
            if isinstance(square, str) and str(square).strip()
        ],
        "typical_motifs": [
            str(motif).strip()
            for motif in (raw.get("typical_motifs") or [])
            if isinstance(motif, str) and str(motif).strip()
        ],
        "common_pitfall_cs": str(raw.get("common_pitfall_cs") or "").strip(),
    }


def load_gambit_repertoire(path: str | None = None) -> list[dict[str, Any]]:
    """Load and validate the gambit config; malformed entries are dropped."""
    target = path or DEFAULT_REPERTOIRE_PATH
    with open(target, encoding="utf-8") as handle:
        doc = json.load(handle)
    raw_entries = doc.get("gambits") if isinstance(doc, dict) else doc
    if not isinstance(raw_entries, list):
        return []
    seen: set[str] = set()
    entries: list[dict[str, Any]] = []
    for raw in raw_entries:
        entry = _entry(raw)
        if entry is None or entry["id"] in seen:
            continue
        seen.add(entry["id"])
        entries.append(entry)
    return entries


def moves_uci_from_pgn(pgn: str) -> list[str]:
    """Full UCI move list from a PGN (all plies, both sides)."""
    if not isinstance(pgn, str) or not pgn.strip():
        return []
    import io

    import chess.pgn

    try:
        game = chess.pgn.read_game(io.StringIO(pgn))
    except Exception:  # noqa: BLE001 - malformed PGN means no match, never a crash
        return []
    if game is None:
        return []
    return [move.uci() for move in game.mainline_moves()]


def _side_moves(moves: Sequence[str], side: str) -> list[str]:
    parity = 1 if side == "white" else 0
    return [move for ply, move in enumerate(moves, 1) if ply % 2 == parity]


def match_gambit_repertoire(
    moves_uci: Sequence[str],
    side: Any,
    eco: str = "",
    *,
    repertoire: Sequence[Mapping[str, Any]] | None = None,
) -> dict[str, Any] | None:
    """Return the first gambit matching the player's side, or ``None``.

    Step 1: exact UCI prefix of the whole trigger sequence on the given side.
    Step 2: ECO prefix fallback for a transposition inside the first six plies
    (the actual gambit move must appear at the entry's ``gambit_ply`` and the
    player's earlier trigger moves must appear in order on that side).
    """
    side_name = _norm_side(side)
    moves = _norm_uci_list(list(moves_uci or []))
    if not side_name or not moves:
        return None
    entries = list(repertoire) if repertoire is not None else load_gambit_repertoire()
    normalized = [entry for entry in (_entry(item) for item in entries) if entry is not None]

    exact: list[dict[str, Any]] = []
    for entry in normalized:
        trigger = entry["trigger_moves_uci"]
        if entry["side"] != side_name:
            continue
        if len(moves) >= len(trigger) and moves[: len(trigger)] == trigger:
            exact.append(entry)
    if exact:
        best = sorted(exact, key=lambda entry: (-len(entry["trigger_moves_uci"]), entry["id"]))[0]
        return {**best, "gambit_ply": int(best["gambit_ply"]), "matched_by": "uci_prefix"}

    eco_code = str(eco or "").strip().upper()[:3]
    limit = min(len(moves), ECO_FALLBACK_MAX_PLY)
    if not eco_code or len(moves) < MIN_ECO_FALLBACK_PLIES or limit < MIN_ECO_FALLBACK_PLIES:
        return None
    fallback: list[dict[str, Any]] = []
    for entry in normalized:
        if entry["side"] != side_name:
            continue
        if eco_code not in entry["eco_prefixes"]:
            continue
        gambit_ply = int(entry["gambit_ply"])
        trigger = entry["trigger_moves_uci"]
        if not 1 <= gambit_ply <= limit or len(moves) < gambit_ply:
            continue
        if moves[gambit_ply - 1] != trigger[-1]:
            continue
        player_moves = _side_moves(moves[:gambit_ply], side_name)
        trigger_player_moves = _side_moves(trigger, side_name)
        if len(player_moves) > len(trigger_player_moves):
            continue
        if player_moves != trigger_player_moves[: len(player_moves)]:
            continue
        fallback.append(entry)
    if not fallback:
        return None
    best = sorted(fallback, key=lambda entry: (int(entry["gambit_ply"]), entry["id"]))[0]
    return {**best, "gambit_ply": int(best["gambit_ply"]), "matched_by": "eco_transposition"}


def find_gambit_match(
    pgn: str = "",
    *,
    side: Any,
    eco: str = "",
    moves_uci: Sequence[str] | None = None,
    repertoire: Sequence[Mapping[str, Any]] | None = None,
) -> dict[str, Any] | None:
    """Convenience wrapper: match from an explicit move list or a PGN."""
    moves = list(moves_uci) if moves_uci is not None else moves_uci_from_pgn(pgn)
    return match_gambit_repertoire(moves, side, eco, repertoire=repertoire)


def compact_repertoire_match(match: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """Lean ``compact.game.repertoire_match`` view: id, name_cs, gambit_ply."""
    if not isinstance(match, Mapping) or not match.get("id"):
        return None
    try:
        gambit_ply = int(match.get("gambit_ply") or 0)
    except (TypeError, ValueError):
        return None
    return {
        "id": str(match["id"]),
        "name_cs": str(match.get("name_cs") or match["id"]),
        "gambit_ply": gambit_ply,
    }


def public_repertoire_match(match: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """Detailed/deep view of a match (full KB entry + matched_by)."""
    if not isinstance(match, Mapping):
        return None
    entry = _entry(match)
    if entry is None:
        return None
    matched_by = str(match.get("matched_by") or "uci_prefix")
    return {**entry, "matched_by": matched_by}
