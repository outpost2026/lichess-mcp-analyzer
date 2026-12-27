"""Deep-only deterministic facts for the narrative fact vector (P3).

Nothing here changes compact 3.0 or creates a new public report contract. The
result is an internal projection consumed only when ``narrative_depth=deep``:

* PV horizon: apply the measured best PV and the played move + continuation for
  up to five plies with python-chess; report material delta from the original
  position (mover POV), terminal status and partial/invalid reasons. This is a
  material snapshot at a line horizon, never an "exact game consequence".
* Position snapshot: material balance and conservatively defined pawn tags at
  the flagged move's ``fen_before``.

All definitions are deterministic and total: invalid FEN/SAN yields explicit
unavailability, never an exception or a guessed chess claim.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from typing import Any

import chess

NARRATIVE_DEEP_FACT_VERSION = "1.1"


def deep_facts_hash(deep_facts: Mapping[str, Any] | None) -> str:
    """Stable hash of the exact deep-fact snapshot (version + PV/snapshot + history).

    Used as the content part of the deep narrative cache identity (GT-139 /
    P58): a change in local history, deep PV/snapshot inputs or
    `NARRATIVE_DEEP_FACT_VERSION` must invalidate a cached deep narrative even
    when the current game's analysis run id stays the same.
    """
    payload = json.dumps(
        deep_facts if isinstance(deep_facts, Mapping) else {},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


MAX_PV_PLIES = 5
MAX_DEEP_FLAGS = 4
MAX_DEEP_HISTORY_PATTERNS = 3

MATERIAL_CP: dict[int, int] = {
    chess.PAWN: 100,
    chess.KNIGHT: 300,
    chess.BISHOP: 300,
    chess.ROOK: 500,
    chess.QUEEN: 900,
    chess.KING: 0,
}
_PAWN_TAG_ORDER = (
    "isolated_pawn",
    "doubled_pawns",
    "passed_pawn",
    "open_file",
    "semi_open_file",
    "king_in_center",
)


def _board(fen: Any) -> chess.Board | None:
    if not isinstance(fen, str) or not fen.strip():
        return None
    try:
        return chess.Board(fen)
    except (ValueError, TypeError):
        return None


def _mover_color(value: Any) -> bool | None:
    text = str(value or "").strip().lower()
    if text == "white":
        return chess.WHITE
    if text == "black":
        return chess.BLACK
    return None


def _mover_balance_cp(board: chess.Board, mover_color: bool) -> int:
    white = 0
    black = 0
    for piece in board.piece_map().values():
        value = MATERIAL_CP.get(piece.piece_type, 0)
        if piece.color == chess.WHITE:
            white += value
        else:
            black += value
    return white - black if mover_color == chess.WHITE else black - white


def _terminal_status(board: chess.Board, mover_color: bool) -> str:
    if board.is_checkmate():
        return "mate_against" if board.turn == mover_color else "mate_for_mover"
    if board.is_game_over():
        return "draw"
    if board.is_check():
        return "check"
    return "none"


def _empty_horizon(reason: str) -> dict[str, Any]:
    return {
        "available": False,
        "reason": reason,
        "partial": False,
        "line": [],
        "horizon_plies": 0,
        "material_delta_mover_cp": None,
        "material_balance_mover_cp": None,
        "terminal": None,
    }


def _apply_line(
    board: chess.Board,
    line: list[Any],
    *,
    mover_color: bool,
    initial_balance: int,
    max_plies: int,
    unavailable_reason: str = "no_pv",
) -> dict[str, Any]:
    sans = [san for san in line[:max_plies] if isinstance(san, str) and san.strip()]
    if not sans:
        return _empty_horizon(unavailable_reason)
    applied: list[str] = []
    reason: str | None = None
    partial = False
    for san in sans:
        if board.is_game_over():
            break
        try:
            move = board.parse_san(san)
        except (ValueError, AssertionError):
            reason = "invalid_san" if not applied else "invalid_san_partial"
            partial = bool(applied)
            break
        board.push(move)
        applied.append(san)
    if not applied:
        return _empty_horizon(reason or "invalid_san")
    return {
        "available": True,
        "reason": reason,
        "partial": partial,
        "line": applied,
        "horizon_plies": len(applied),
        "material_delta_mover_cp": _mover_balance_cp(board, mover_color) - initial_balance,
        "material_balance_mover_cp": _mover_balance_cp(board, mover_color),
        "terminal": _terminal_status(board, mover_color),
    }


def _best_line(engine_lines: Any) -> tuple[list[Any], str | None]:
    if not isinstance(engine_lines, list) or not engine_lines:
        return [], "no_engine_lines"
    rank = 99
    picked: Mapping[str, Any] | None = None
    for line in engine_lines:
        if not isinstance(line, Mapping):
            continue
        raw_rank = line.get("rank")
        line_rank = (
            raw_rank
            if isinstance(raw_rank, int) and not isinstance(raw_rank, bool) and raw_rank > 0
            else 99
        )
        if picked is None or line_rank < rank:
            picked = line
            rank = line_rank
    if picked is None:
        return [], "no_best_pv"
    pv = picked.get("pv")
    if not isinstance(pv, list) or not pv:
        return [], "no_best_pv"
    return list(pv), None


def _played_move_on_board(
    board: chess.Board, uci: Any, san: Any
) -> tuple[chess.Move | None, str | None]:
    if isinstance(uci, str) and uci.strip():
        try:
            move = chess.Move.from_uci(uci.strip())
            if move in board.legal_moves:
                return move, None
        except ValueError:
            pass
    if isinstance(san, str) and san.strip():
        try:
            move = board.parse_san(san.strip())
            if move in board.legal_moves:
                return move, None
        except (ValueError, AssertionError):
            pass
    return None, "played_move_unparsable"


def pv_horizon(
    fen_before: Any,
    mover_color_value: Any,
    *,
    engine_lines: Any = None,
    pv_played: Any = None,
    played_uci: Any = "",
    played_san: Any = "",
    pv_played_unavailable: Any = None,
    pv_played_basis: Any = None,
    max_plies: int = MAX_PV_PLIES,
) -> dict[str, Any]:
    """Return best/played line horizon facts from one pre-move FEN."""
    original = _board(fen_before)
    mover_color = _mover_color(mover_color_value)
    if original is None or mover_color is None:
        return {
            "best": _empty_horizon("invalid_fen"),
            "played": _empty_horizon("invalid_fen"),
        }
    initial_balance = _mover_balance_cp(original, mover_color)
    limit = max(1, int(max_plies))

    best_pv, best_reason = _best_line(engine_lines)
    if best_pv:
        best_board = original.copy()
        best_result = _apply_line(
            best_board,
            best_pv,
            mover_color=mover_color,
            initial_balance=initial_balance,
            max_plies=limit,
            unavailable_reason=best_reason or "no_best_pv",
        )
    else:
        best_result = _empty_horizon(best_reason or "no_best_pv")

    played_board = original.copy()
    played_move, played_error = _played_move_on_board(played_board, played_uci, played_san)
    if played_move is None:
        played_result = _empty_horizon(played_error or "played_move_unparsable")
    else:
        played_board.push(played_move)
        unavailable = str(pv_played_unavailable or "").strip()
        continuation = pv_played if isinstance(pv_played, list) else []
        if unavailable:
            played_result = _empty_horizon(unavailable)
        else:
            # Played move itself + up to limit-1 continuation plies <= limit.
            played_result = _apply_line(
                played_board,
                continuation,
                mover_color=mover_color,
                initial_balance=initial_balance,
                max_plies=max(0, limit - 1),
                unavailable_reason="no_played_pv",
            )
        if played_result.get("available"):
            played_result["played_move"] = played_move.uci()
            basis = str(pv_played_basis or "").strip()
            if basis:
                played_result["basis"] = basis
    return {"best": best_result, "played": played_result}


def position_snapshot(fen_before: Any, mover_color_value: Any) -> dict[str, Any] | None:
    """Material + conservative pawn/king tags at ``fen_before`` (mover POV)."""
    board = _board(fen_before)
    mover_color = _mover_color(mover_color_value)
    if board is None or mover_color is None:
        return None
    opponent = not mover_color
    own_pawns = list(board.pieces(chess.PAWN, mover_color))
    opponent_pawns = list(board.pieces(chess.PAWN, opponent))
    own_files = {
        chess.square_file(square): [
            chess.square_rank(sq)
            for sq in own_pawns
            if chess.square_file(sq) == chess.square_file(square)
        ]
        for square in own_pawns
    }
    opponent_by_file: dict[int, list[int]] = {}
    for sq in opponent_pawns:
        opponent_by_file.setdefault(chess.square_file(sq), []).append(chess.square_rank(sq))

    isolated_files = sorted(
        file_index
        for file_index, ranks in own_files.items()
        if not any(
            neighbor in own_files
            for neighbor in (file_index - 1, file_index + 1)
            if 0 <= neighbor <= 7
        )
        and ranks
    )
    doubled_files = sorted(file_index for file_index, ranks in own_files.items() if len(ranks) >= 2)
    passed_squares: list[str] = []
    for sq in own_pawns:
        file_index = chess.square_file(sq)
        rank = chess.square_rank(sq)
        blocked = False
        for check_file in (file_index - 1, file_index, file_index + 1):
            if not 0 <= check_file <= 7:
                continue
            for opp_rank in opponent_by_file.get(check_file, []):
                if mover_color == chess.WHITE and opp_rank > rank:
                    blocked = True
                elif mover_color == chess.BLACK and opp_rank < rank:
                    blocked = True
            if blocked:
                break
        if not blocked:
            passed_squares.append(chess.square_name(sq))
    passed_squares.sort()

    all_pawn_files = set(own_files) | set(opponent_by_file)
    open_files = [
        chess.FILE_NAMES[file_index] for file_index in range(8) if file_index not in all_pawn_files
    ]
    semi_open_files = [
        chess.FILE_NAMES[file_index]
        for file_index in range(8)
        if file_index in opponent_by_file and file_index not in own_files
    ]
    king_square = board.king(mover_color)
    king_in_center = False
    king_name: str | None = None
    if king_square is not None:
        king_name = chess.square_name(king_square)
        file_index = chess.square_file(king_square)
        rank = chess.square_rank(king_square)
        home_ranks = (0, 1) if mover_color == chess.WHITE else (6, 7)
        king_in_center = file_index in (3, 4, 5) and rank in home_ranks

    raw_tags = {
        "isolated_pawn": bool(isolated_files),
        "doubled_pawns": bool(doubled_files),
        "passed_pawn": bool(passed_squares),
        "open_file": bool(open_files),
        "semi_open_file": bool(semi_open_files),
        "king_in_center": king_in_center,
    }
    tags = [tag for tag in _PAWN_TAG_ORDER if raw_tags[tag]]
    return {
        "material_balance_mover_cp": _mover_balance_cp(board, mover_color),
        "pawn_structure_tags": tags,
        "king_in_center": king_in_center,
        "king_square": king_name,
        "open_files": open_files,
        "semi_open_files_mover": semi_open_files,
        "passed_pawns_mover": passed_squares,
        "isolated_pawn_files_mover": [chess.FILE_NAMES[f] for f in isolated_files],
        "doubled_pawn_files_mover": [chess.FILE_NAMES[f] for f in doubled_files],
    }


def build_history_facts(
    patterns: Any,
    history: Mapping[str, Any] | None,
    *,
    limit: int = MAX_DEEP_HISTORY_PATTERNS,
) -> dict[str, Any]:
    """Build deep-only single-user history facts for currently matched patterns.

    `history` is the read-only result of player_history(); when None the user
    switched history off and no facts/gap are added. When requested but the DB
    has no usable prior game, a gap is recorded. Only aggregate counts and
    deterministic dominant phases cross into the fact vector; never identities,
    probabilities or psychological diagnoses.
    """
    if not isinstance(history, Mapping):
        return {"used": False, "available": False, "prior_games": 0, "patterns": []}
    prior_games_raw = history.get("prior_games")
    prior_games = (
        int(prior_games_raw)
        if isinstance(prior_games_raw, int) and not isinstance(prior_games_raw, bool)
        else 0
    )
    available = history.get("available") is True
    out: dict[str, Any] = {
        "used": True,
        "available": available,
        "prior_games": max(0, prior_games),
        "excluded_ambiguous_games": int(history.get("excluded_ambiguous_games") or 0),
        "same_detector_only": history.get("same_detector_only") is True,
        "patterns": [],
    }
    if not available or prior_games <= 0 or not isinstance(patterns, list):
        return out
    current: dict[str, Mapping[str, Any]] = {}
    for item in patterns:
        if not isinstance(item, Mapping):
            continue
        pid = str(item.get("pattern_id") or "").strip()
        if pid and pid not in current:
            current[pid] = item
    history_rows = history.get("patterns")
    history_rows = history_rows if isinstance(history_rows, Mapping) else {}
    rows: list[dict[str, Any]] = []
    for pid, row in history_rows.items():
        if not isinstance(row, Mapping) or pid not in current:
            continue
        prior = row.get("prior_games")
        if isinstance(prior, bool) or not isinstance(prior, int) or prior <= 0:
            continue
        pattern = current[pid]
        rows.append(
            {
                "pattern_id": str(pid),
                "pattern_name": str(pattern.get("pattern_name") or pattern.get("name") or pid),
                "severity": str(pattern.get("severity") or ""),
                "prior_games": prior,
                "min_n_met": row.get("min_n_met") is True,
                "dominant_phase": row.get("dominant_phase"),
                "last_seen_date": row.get("last_seen_date"),
                "detector_versions": list(row.get("detector_versions") or []),
            }
        )
    rows.sort(key=lambda entry: (-int(entry["prior_games"]), entry["pattern_id"]))
    out["patterns"] = rows[: max(1, min(int(limit), 10))]
    return out


def build_deep_facts(
    flagged_moves: Any,
    *,
    color: str,
    limit: int = MAX_DEEP_FLAGS,
) -> dict[str, Any]:
    """Build bounded PV-horizon + position-snapshot facts for deep mode."""
    out: dict[str, Any] = {
        "version": NARRATIVE_DEEP_FACT_VERSION,
        "max_pv_plies": MAX_PV_PLIES,
        "flags": {},
    }
    if not isinstance(flagged_moves, list) or _mover_color(color) is None:
        return out
    rows: list[tuple[float, int, Mapping[str, Any]]] = []
    for flag in flagged_moves:
        if not isinstance(flag, Mapping):
            continue
        ply_raw = flag.get("ply")
        if isinstance(ply_raw, bool) or not isinstance(ply_raw, int) or ply_raw <= 0:
            continue
        loss = flag.get("cp_loss")
        if isinstance(loss, bool) or not isinstance(loss, (int, float)):
            loss = flag.get("cp")
        cp = float(loss) if isinstance(loss, (int, float)) and not isinstance(loss, bool) else 0.0
        rows.append((-cp, ply_raw, flag))
    rows.sort(key=lambda item: (item[0], item[1]))
    for _neg_cp, ply, flag in rows[: max(1, min(int(limit), 10))]:
        fen = flag.get("fen_before") or flag.get("fen")
        if not isinstance(fen, str) or not fen.strip():
            continue
        snapshot = position_snapshot(fen, color)
        horizon = pv_horizon(
            fen,
            color,
            engine_lines=flag.get("engine_lines"),
            pv_played=flag.get("pv_played"),
            played_uci=flag.get("uci"),
            played_san=flag.get("san") or flag.get("move"),
            pv_played_unavailable=flag.get("pv_played_unavailable"),
            pv_played_basis=flag.get("pv_played_basis"),
        )
        out["flags"][str(ply)] = {
            "ply": ply,
            "san": str(flag.get("san") or flag.get("move") or ""),
            "snapshot": snapshot,
            "pv_horizon": horizon,
        }
    return out
