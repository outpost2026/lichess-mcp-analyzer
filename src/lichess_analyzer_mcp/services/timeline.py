"""T3.1/T3.2: merge the two single-perspective analyses into `game_full` 1.0.

Why this module exists
----------------------
`analyze_pgn` walks the whole PGN but only evaluates the plies of one colour,
so the dual cache already holds every ply exactly once: the white run measured
White's plies, the black run measured Black's. The full-game view is therefore
a **merge layer**, not a second engine pass.

Two things the merge must not do:

- it must not re-evaluate or interpolate anything (values come from the two
  caches verbatim);
- it must not publish a mover-POV number under a White-POV name. Every eval
  field in `game_full` 1.0 is White POV, and the mover-POV value travels next
  to it so the invariant is checkable.

`cp_loss` is a loss magnitude, so it is never sign-flipped. `win_prob` is
flipped for Black (1 - p), because a probability is not a score.

Missing plies are reported, never filled: `status="partial"` plus
`missing_plies` (known length) or an explicit unknown total.
"""

from __future__ import annotations

import re
from typing import Iterable, NoReturn

import chess

from lichess_analyzer_mcp.models.game import GameAnalysis, MoveAnalysis
from lichess_analyzer_mcp.services.piece_reads import reads_for_flag

SCHEMA_NAME = "game_full"
SCHEMA_V = "1.0"
POV = "white"

STATUS_COMPLETE = "complete"
STATUS_PARTIAL = "partial"

_EPS = 1e-6

_PLY_REQUIRED = {
    "ply",
    "mover_color",
    "san",
    "uci",
    "class",
    "cp_loss",
    "eval_before_mover_cp",
    "eval_after_mover_cp",
    "eval_before_white_cp",
    "eval_after_white_cp",
    "win_prob_white_before",
    "win_prob_white_after",
    "fen_before",
    "best",
    "rank",
    "analyzed",
}
# Additive over 1.0: old readers ignore them, new UI can highlight the forcing
# piece that the engine actually published in the PV and replay the engine's
# continuation move by move. Purely a projection of measured `engine_lines`;
# a missing line stays absent, never fabricated.
_PLY_OPTIONAL = {"piece_reads", "best_pv", "played_pv", "best_uci"}
_MAX_PV_MOVES = 12
_UCI_RE = re.compile(r"^[a-h][1-8][a-h][1-8][qrbn]?$")


class TimelineMismatchError(ValueError):
    """Two analyses cannot describe the same game."""

    code = "TIMELINE_MISMATCH"


def _fail(path: str, message: str) -> NoReturn:
    raise ValueError(f"game_full schema {SCHEMA_V}: {path} {message}")


def mover_color(ply: int) -> str:
    """Odd ply = White, even ply = Black. One definition, used everywhere."""
    return "white" if ply % 2 == 1 else "black"


def _clean_pv(value: object) -> list[str]:
    """SAN list of one measured engine line, or [] when absent/malformed."""
    if not isinstance(value, list):
        return []
    moves = [item.strip() for item in value if isinstance(item, str) and len(item.strip()) >= 2]
    return moves[:_MAX_PV_MOVES]


def _best_move_fields(move: MoveAnalysis) -> tuple[str, str | None]:
    """Return canonical ``(best_san, best_uci)`` when the UCI is legal.

    Older cache entries can carry ``best_move_uci`` but an empty
    ``best_move_san`` (or a non-canonical SAN). The board needs both: exact
    UCI for the arrow origin and SAN for labels/PV matching. An illegal or
    missing UCI is never published; the stored SAN stays untouched.
    """
    best_san = str(move.best_move_san or "").strip()
    best_uci = str(move.best_move_uci or "").strip().lower()
    if not best_uci or not move.fen:
        return best_san, None
    try:
        board = chess.Board(str(move.fen))
        candidate = chess.Move.from_uci(best_uci)
    except (ValueError, TypeError):
        return best_san, None
    if not board.is_legal(candidate):
        return best_san, None
    return board.san(candidate), best_uci


def _engine_pv_fields(move: MoveAnalysis, *, best_san: str | None = None) -> dict[str, list[str]]:
    """Project the measured PVs the UI may replay on the board.

    `best_pv` is the rank-1 line (the engine's best continuation from this
    position, starting with the best move). `played_pv` is the line the engine
    measured for the move that was actually played, when that move was inside
    the searched MultiPV window. Both are SAN lists from `engine_lines`; an
    empty/missing line is omitted, never synthesised.
    """
    lines = [line for line in (move.engine_lines or []) if isinstance(line, dict)]
    if not lines:
        return {}
    best_san = (move.best_move_san if best_san is None else best_san or "").strip()
    played_san = (move.move_san or "").strip()
    best_line: dict | None = None
    for line in lines:
        if line.get("rank") == 1:
            best_line = line
            break
    if best_line is None and best_san:
        for line in lines:
            if str(line.get("san") or "").strip() == best_san:
                best_line = line
                break
    played_line: dict | None = None
    if played_san:
        for line in lines:
            if str(line.get("san") or "").strip() == played_san:
                played_line = line
                break
    fields: dict[str, list[str]] = {}
    best_pv = _clean_pv(best_line.get("pv")) if best_line else []
    if not best_pv and best_line and str(best_line.get("san") or "").strip():
        best_pv = [str(best_line["san"]).strip()]
    if best_pv:
        fields["best_pv"] = best_pv
    played_pv = _clean_pv(played_line.get("pv")) if played_line else []
    if not played_pv and played_line and str(played_line.get("san") or "").strip():
        played_pv = [str(played_line["san"]).strip()]
    if played_pv:
        fields["played_pv"] = played_pv
    return fields


def _to_white_cp(value: float | None, color: str) -> float | None:
    if value is None:
        return None
    return float(value) if color == "white" else -float(value)


def _to_white_prob(value: float | None, color: str) -> float | None:
    if value is None:
        return None
    return float(value) if color == "white" else 1.0 - float(value)


def _ply_entry(move: MoveAnalysis, color: str) -> dict:
    measured = bool(move.analyzed)
    best_san, best_uci = _best_move_fields(move)
    entry = {
        "ply": int(move.ply),
        "mover_color": color,
        "san": move.move_san,
        "uci": move.move_uci,
        # An unmeasured move has no class and no loss; null is the contract.
        "class": move.classification if measured else None,
        "cp_loss": float(move.centipawn_loss) if measured else None,
        "eval_before_mover_cp": float(move.eval_before) if measured else None,
        "eval_after_mover_cp": float(move.eval_after) if measured else None,
        "eval_before_white_cp": _to_white_cp(move.eval_before, color) if measured else None,
        "eval_after_white_cp": _to_white_cp(move.eval_after, color) if measured else None,
        "win_prob_white_before": _to_white_prob(move.win_prob_before, color) if measured else None,
        "win_prob_white_after": _to_white_prob(move.win_prob_after, color) if measured else None,
        "fen_before": move.fen,
        "best": best_san,
        "rank": int(move.played_rank) if measured and move.played_rank >= 1 else None,
        "analyzed": measured,
    }
    if best_uci:
        entry["best_uci"] = best_uci
    reads = reads_for_flag({"fen_before": move.fen, "engine_lines": move.engine_lines})
    if reads:
        entry["piece_reads"] = reads
    entry.update(_engine_pv_fields(move, best_san=best_san))
    return entry


def _game_block(analyses: dict[str, GameAnalysis]) -> dict:
    first = next(iter(analyses.values()))
    game = first.game
    return {
        "id": game.id,
        "white": game.player_name if game.color == "white" else game.opponent_name,
        "black": game.player_name if game.color == "black" else game.opponent_name,
        "result": game.result,
        "opening": game.opening,
        "eco": game.opening_eco,
        "time_control": game.time_control,
        "date": game.date,
        "url": game.url,
    }


def _repertoire_matches(analyses: dict[str, GameAnalysis]) -> list[dict]:
    """Deterministic Gambit KB matches for both sides of the merged game.

    The report can be opened from either perspective, so the timeline exposes
    every detected gambit (side + gambit_ply) instead of one player-specific
    match. Empty list = no known gambit; the UI then shows no book claim.
    """
    by_ply: dict[int, str] = {}
    for analysis in analyses.values():
        for move in analysis.moves:
            uci = str(move.move_uci or "").strip().lower()
            if uci:
                by_ply[int(move.ply)] = uci
    moves = [by_ply[ply] for ply in sorted(by_ply)]
    if not moves:
        return []
    from lichess_analyzer_mcp.services.gambit_matcher import (
        match_gambit_repertoire,
        public_repertoire_match,
    )

    first = next(iter(analyses.values()))
    eco = str(first.game.opening_eco or "")
    matches: list[dict] = []
    for side in ("white", "black"):
        public = public_repertoire_match(match_gambit_repertoire(moves, side, eco))
        if not public:
            continue
        matches.append(
            {
                "id": str(public["id"]),
                "name_cs": str(public["name_cs"]),
                "side": str(public["side"]),
                "gambit_ply": int(public["gambit_ply"]),
                "matched_by": str(public.get("matched_by") or "uci_prefix"),
                "strategic_idea_cs": str(public.get("strategic_idea_cs") or ""),
                "common_pitfall_cs": str(public.get("common_pitfall_cs") or ""),
            }
        )
    return sorted(matches, key=lambda item: (item["gambit_ply"], item["side"]))


def _source_block(analyses: dict[str, GameAnalysis]) -> dict:
    """Both colours are always present; an absent perspective says so."""
    block = {}
    for color in ("white", "black"):
        analysis = analyses.get(color)
        if analysis is None:
            block[color] = {
                "available": False,
                "mode": "",
                "acpl": None,
                "moves_measured": 0,
            }
            continue
        block[color] = {
            "available": True,
            "mode": analysis.mode,
            "acpl": round(analysis.total_acpl, 1),
            "moves_measured": sum(1 for m in analysis.moves if m.analyzed),
        }
    return block


def build_full_game(*analyses: GameAnalysis) -> dict:
    """Merge one or two single-perspective analyses into `game_full` 1.0.

    One analysis is legal: the result is a `partial` payload that names the
    colour it does not have. Two analyses of the same colour, or two different
    games, are errors — a merge must never guess which game it is describing.
    """
    by_color: dict[str, GameAnalysis] = {}
    for analysis in analyses:
        color = analysis.game.color
        if color not in ("white", "black"):
            raise TimelineMismatchError(f"analysis colour must be white or black, got {color!r}")
        if color in by_color:
            raise TimelineMismatchError(f"two analyses for colour {color!r}")
        by_color[color] = analysis

    if not by_color:
        raise TimelineMismatchError("at least one analysis is required")

    ids = {a.game.id for a in by_color.values() if a.game.id}
    if len(ids) > 1:
        raise TimelineMismatchError(f"analyses describe different games: {sorted(ids)}")

    entries: dict[int, dict] = {}
    for color, analysis in by_color.items():
        for move in analysis.moves:
            expected_color = mover_color(int(move.ply))
            if expected_color != color:
                raise TimelineMismatchError(
                    f"ply {move.ply} belongs to {expected_color}, but the {color} "
                    "analysis reported it"
                )
            if int(move.ply) in entries:
                raise TimelineMismatchError(f"ply {move.ply} appears in both analyses")
            entries[int(move.ply)] = _ply_entry(move, color)

    totals = [a.game_plies_total for a in by_color.values() if a.game_plies_total > 0]
    plies_total = max(totals) if totals else None

    if plies_total is not None:
        missing = [ply for ply in range(1, plies_total + 1) if ply not in entries]
        if any(ply > plies_total for ply in entries):
            raise TimelineMismatchError(f"analysis contains a ply beyond plies_total={plies_total}")
    else:
        # No PGN walk recorded the game length: name the gap, never invent it.
        missing = []

    unanalyzed = sorted(ply for ply, entry in entries.items() if not entry["analyzed"])
    expected_colours = {"white", "black"}
    complete = (
        plies_total is not None
        and not missing
        and not unanalyzed
        and set(by_color) == expected_colours
        and len(entries) == plies_total
    )

    plies = [entries[ply] for ply in sorted(entries)]
    game_block = _game_block(by_color)
    repertoire_matches = _repertoire_matches(by_color)
    if repertoire_matches:
        game_block["repertoire_matches"] = repertoire_matches
    return {
        "schema": SCHEMA_NAME,
        "v": SCHEMA_V,
        "pov": POV,
        "game": game_block,
        "status": STATUS_COMPLETE if complete else STATUS_PARTIAL,
        "plies_total": plies_total,
        "missing_plies": missing,
        "unanalyzed_plies": unanalyzed,
        "coverage": {
            "white_plies": sum(1 for e in plies if e["mover_color"] == "white"),
            "black_plies": sum(1 for e in plies if e["mover_color"] == "black"),
            "merged_plies": len(plies),
            "expected_plies": plies_total,
            "missing_colours": sorted(expected_colours - set(by_color)),
        },
        "source": _source_block(by_color),
        "plies": plies,
    }


def validate_game_full(data: dict) -> None:
    """Semantic validation of a `game_full` 1.0 payload.

    Mirrors `schemas/game_full_v1.0.json` and adds the invariants a JSON
    Schema cannot express:

    - ply order and parity vs `mover_color`;
    - White-POV eval is exactly the mover-POV value, negated for Black;
    - `cp_loss` is a magnitude (>= 0) and is null exactly when unmeasured;
    - `status="complete"` implies full coverage and no gaps.
    """
    if not isinstance(data, dict):
        _fail("$", "must be an object")
    if data.get("schema") != SCHEMA_NAME:
        _fail("$.schema", f"must be {SCHEMA_NAME!r}")
    if data.get("v") != SCHEMA_V:
        _fail("$.v", f"must be {SCHEMA_V!r}")
    if data.get("pov") != POV:
        _fail("$.pov", "must be 'white'")
    if data.get("status") not in (STATUS_COMPLETE, STATUS_PARTIAL):
        _fail("$.status", "must be 'complete' or 'partial'")

    plies = data.get("plies")
    if not isinstance(plies, list) or not plies:
        _fail("$.plies", "must be a non-empty array")

    plies_total = data.get("plies_total")
    if plies_total is not None and not isinstance(plies_total, int):
        _fail("$.plies_total", "must be an integer or null")

    previous = 0
    for index, entry in enumerate(plies):
        path = f"$.plies[{index}]"
        if not isinstance(entry, dict):
            _fail(path, "must be an object")
        missing = _PLY_REQUIRED - entry.keys()
        if missing:
            _fail(path, f"is missing {sorted(missing)}")
        extra = entry.keys() - _PLY_REQUIRED - _PLY_OPTIONAL
        if extra:
            _fail(path, f"has unexpected keys {sorted(extra)}")

        ply = entry["ply"]
        if not isinstance(ply, int) or ply < 1:
            _fail(f"{path}.ply", "must be a positive integer")
        if ply <= previous:
            _fail(f"{path}.ply", "must be strictly increasing (no duplicate plies)")
        previous = ply
        if plies_total is not None and ply > plies_total:
            _fail(f"{path}.ply", f"exceeds plies_total={plies_total}")

        color = entry["mover_color"]
        if color != mover_color(ply):
            _fail(f"{path}.mover_color", f"must be {mover_color(ply)!r} for ply {ply}")

        analyzed = entry["analyzed"]
        if not isinstance(analyzed, bool):
            _fail(f"{path}.analyzed", "must be a boolean")

        if "piece_reads" in entry:
            reads = entry["piece_reads"]
            if not isinstance(reads, list) or not 1 <= len(reads) <= 2:
                _fail(f"{path}.piece_reads", "must list 1..2 piece reads")
            for read in reads:
                keys = set(read) if isinstance(read, dict) else set()
                required = {"sq", "pc", "role", "th"}
                additive = {"side", "target", "victim", "kind", "semantic"}
                if not required <= keys or not keys <= required | additive:
                    _fail(f"{path}.piece_reads", "unexpected piece-read shape")
                if read["role"] != "monster":
                    _fail(f"{path}.piece_reads", "role must be monster")
                if keys & additive:
                    if read.get("side") not in ("white", "black"):
                        _fail(f"{path}.piece_reads", "side must be white or black")
                    if read.get("kind") not in ("capture", "check", "mate"):
                        _fail(f"{path}.piece_reads", "kind must be capture/check/mate")
                    if read.get("semantic") not in ("threat", "recapture", "check"):
                        _fail(f"{path}.piece_reads", "semantic must be threat/recapture/check")

        for pv_key in ("best_pv", "played_pv"):
            if pv_key not in entry:
                continue
            pv = entry[pv_key]
            if (
                not isinstance(pv, list)
                or not 1 <= len(pv) <= _MAX_PV_MOVES
                or any(not isinstance(san, str) or len(san.strip()) < 2 for san in pv)
            ):
                _fail(
                    f"{path}.{pv_key}",
                    f"must be a list of 1..{_MAX_PV_MOVES} non-empty SAN strings",
                )

        if "best_uci" in entry:
            best_uci = entry["best_uci"]
            if not isinstance(best_uci, str) or not _UCI_RE.match(best_uci):
                _fail(f"{path}.best_uci", "must be a lowercase UCI move")

        cp_loss = entry["cp_loss"]
        if analyzed:
            if not isinstance(cp_loss, (int, float)) or cp_loss < 0:
                _fail(f"{path}.cp_loss", "must be a number >= 0 when analyzed")
        elif cp_loss is not None:
            _fail(f"{path}.cp_loss", "must be null when not analyzed")

        for mover_key, white_key in (
            ("eval_before_mover_cp", "eval_before_white_cp"),
            ("eval_after_mover_cp", "eval_after_white_cp"),
        ):
            mover_value = entry[mover_key]
            white_value = entry[white_key]
            if mover_value is None or white_value is None:
                if mover_value is not None or white_value is not None:
                    _fail(f"{path}.{white_key}", "must be null when the move is unmeasured")
                if analyzed:
                    _fail(f"{path}.{mover_key}", "must be a number when analyzed")
                continue
            if not isinstance(mover_value, (int, float)) or not isinstance(
                white_value, (int, float)
            ):
                _fail(f"{path}.{white_key}", "must be a number")
            expected = mover_value if color == "white" else -mover_value
            if abs(white_value - expected) > _EPS:
                _fail(
                    f"{path}.{white_key}",
                    f"breaks White-POV invariant: expected {expected}, got {white_value}",
                )

        for prob_key in ("win_prob_white_before", "win_prob_white_after"):
            prob = entry[prob_key]
            if prob is not None and not (0.0 <= prob <= 1.0):
                _fail(f"{path}.{prob_key}", "must be within [0, 1]")

    missing_plies = data.get("missing_plies")
    if not isinstance(missing_plies, list):
        _fail("$.missing_plies", "must be an array")
    if missing_plies != sorted(missing_plies) or len(set(missing_plies)) != len(missing_plies):
        _fail("$.missing_plies", "must be sorted and unique")
    present = {entry["ply"] for entry in plies}
    for ply in missing_plies:
        if ply in present:
            _fail("$.missing_plies", f"ply {ply} is both present and missing")
        if not isinstance(ply, int) or ply < 1:
            _fail("$.missing_plies", "must contain positive integers")

    unanalyzed = data.get("unanalyzed_plies")
    if not isinstance(unanalyzed, list):
        _fail("$.unanalyzed_plies", "must be an array")
    measured_failures = sorted(e["ply"] for e in plies if not e["analyzed"])
    if unanalyzed != measured_failures:
        _fail("$.unanalyzed_plies", "must list exactly the unmeasured plies")

    game = data.get("game")
    if not isinstance(game, dict):
        _fail("$.game", "must be an object")
    repertoire_matches = game.get("repertoire_matches")
    if repertoire_matches is not None:
        if not isinstance(repertoire_matches, list):
            _fail("$.game.repertoire_matches", "must be an array")
        for index, match in enumerate(repertoire_matches):
            match_path = f"$.game.repertoire_matches[{index}]"
            if not isinstance(match, dict):
                _fail(match_path, "must be an object")
            if not isinstance(match.get("id"), str) or not match.get("id"):
                _fail(f"{match_path}.id", "must be a non-empty string")
            if not isinstance(match.get("name_cs"), str) or not match.get("name_cs"):
                _fail(f"{match_path}.name_cs", "must be a non-empty string")
            if match.get("side") not in ("white", "black"):
                _fail(f"{match_path}.side", "must be 'white' or 'black'")
            gambit_ply = match.get("gambit_ply")
            if isinstance(gambit_ply, bool) or not isinstance(gambit_ply, int) or gambit_ply < 1:
                _fail(f"{match_path}.gambit_ply", "must be a positive integer")

    source = data.get("source")
    if not isinstance(source, dict) or set(source) != {"white", "black"}:
        _fail("$.source", "must contain exactly the white and black entries")
    for color in ("white", "black"):
        entry = source[color]
        path = f"$.source.{color}"
        if not isinstance(entry, dict):
            _fail(path, "must be an object")
        if set(entry) != {"available", "mode", "acpl", "moves_measured"}:
            _fail(path, "must have exactly available/mode/acpl/moves_measured")
        if not entry["available"]:
            if entry["moves_measured"] != 0 or entry["acpl"] is not None:
                _fail(path, "an unavailable perspective must not publish measurements")

    if data.get("status") == STATUS_COMPLETE:
        if missing_plies:
            _fail("$.status", "cannot be 'complete' with missing plies")
        if unanalyzed:
            _fail("$.status", "cannot be 'complete' with unmeasured plies")
        if plies_total is None:
            _fail("$.status", "cannot be 'complete' without plies_total")
        if len(plies) != plies_total:
            _fail("$.status", "cannot be 'complete' when merged plies != plies_total")
        if data.get("coverage", {}).get("missing_colours"):
            _fail("$.status", "cannot be 'complete' with a missing colour")
        if not all(source[c]["available"] for c in ("white", "black")):
            _fail("$.status", "cannot be 'complete' with an unavailable perspective")


def merge_cached(analyses: Iterable[GameAnalysis]) -> dict:
    """Convenience wrapper: build + validate, so callers cannot skip the gate."""
    payload = build_full_game(*analyses)
    validate_game_full(payload)
    return payload
