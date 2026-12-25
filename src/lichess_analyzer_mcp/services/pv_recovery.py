"""Recover engine lines (PV) for flagged moves that lost them to the deadline.

FIX-014: the top-level analysis has a hard wall-clock budget. When that budget
is exhausted, later flagged moves can end up with `engine_lines == []` -
including the single most important blunder of the game. Silently omitting the
PV makes the compact JSON unexplainable ("why was Qf4+ better than Re8+?").

This module retries only blunders and mistakes that have no engine lines, with
a dedicated per-position timeout. It never invents a PV: when the retry also
fails, the caller gets an explicit reason (`engine_timeout` / `engine_error`)
and the compact serializer emits `pv_unavailable`.
"""

from __future__ import annotations

from lichess_analyzer_mcp.config.depth import NODE_CAPS
from lichess_analyzer_mcp.services import engine_client
from lichess_analyzer_mcp.services.game_analyzer import (
    _build_explanation,
    _engine_lines_to_dicts,
)

RETRY_CLASSES = ("blunder", "mistake")
DEFAULT_TIMEOUT_S = 15.0
RETRY_HASH_MB = 64
MAX_RETRIES = 3


def _reason(error: str | None, lines: list[dict]) -> str:
    """Why a retry produced no usable PV (explicit, never silent)."""
    if lines:
        return ""
    if error and "timed out" in error.lower():
        return "engine_timeout"
    if error:
        return "engine_error"
    return "no_engine_lines"


PLAYED_PROBE_CLASSES = ("blunder", "mistake")
PLAYED_PROBE_MAX = 3
PLAYED_PROBE_TIMEOUT_S = 8.0
PLAYED_PROBE_PV_PLIES = 5


def recover_missing_played_pv(
    analysis,
    *,
    depth: int,
    max_probes: int = PLAYED_PROBE_MAX,
    timeout_s: float = PLAYED_PROBE_TIMEOUT_S,
) -> dict[int, list[str]]:
    """Deep-only probe of the position after a played mistake/blunder outside top-3 MultiPV.

    Returns ``{ply: [san, ...]}`` (max 5 plies after the played move) without
    mutating moves or persisting cache: the probe is a separate evidence source
    (``pv_played_basis=after_move_probe``) for the deep narrative only. No PV is
    fabricated when the engine gives no line; the caller keeps its explicit
    ``rank_not_in_engine_lines`` reason.
    """
    moves = getattr(analysis, "moves", None) or []
    candidates = []
    for move in moves:
        if getattr(move, "classification", None) not in PLAYED_PROBE_CLASSES:
            continue
        if getattr(move, "analyzed", False) is not True:
            continue
        lines = [
            line for line in (getattr(move, "engine_lines", None) or []) if isinstance(line, dict)
        ]
        rank = getattr(move, "played_rank", None)
        if isinstance(rank, int) and not isinstance(rank, bool) and 1 <= rank <= len(lines):
            continue  # multipv continuation already available for pv_played
        if not lines:
            continue  # recover_missing_pv handles missing engine_lines
        if not (getattr(move, "fen", "") or "") or not (getattr(move, "move_uci", "") or ""):
            continue
        candidates.append(move)
    if not candidates or int(max_probes) <= 0:
        return {}
    import chess

    out: dict[int, list[str]] = {}
    probes = 0
    prev_hash = engine_client.get_current_hash()
    if prev_hash is not None and prev_hash != RETRY_HASH_MB:
        try:
            engine_client.get_engine(hash_mb=RETRY_HASH_MB)
        except Exception:
            pass
    try:
        for move in candidates:
            if probes >= int(max_probes):
                break
            try:
                board = chess.Board(str(getattr(move, "fen", "") or ""))
                played = chess.Move.from_uci(str(getattr(move, "move_uci", "") or ""))
            except ValueError:
                continue
            if not board.is_legal(played):
                continue
            board.push(played)
            probes += 1
            analysis.engine_calls = int(getattr(analysis, "engine_calls", 0)) + 1
            lines_after, _error = engine_client.analyze_position_ex(
                board.fen(),
                depth=depth,
                multipv=1,
                timeout_s=timeout_s,
                nodes=int(NODE_CAPS.get(depth) or 0),
            )
            normalized = _engine_lines_to_dicts(lines_after) if lines_after else []
            pv_raw = normalized[0].get("pv") if normalized else None
            pv = [str(san) for san in (pv_raw or []) if isinstance(san, str) and san.strip()][
                :PLAYED_PROBE_PV_PLIES
            ]
            if not pv:
                continue
            try:
                ply = int(getattr(move, "ply"))
            except (TypeError, ValueError):
                continue
            out[ply] = pv
    finally:
        if prev_hash is not None and prev_hash != RETRY_HASH_MB:
            try:
                engine_client.get_engine(hash_mb=prev_hash)
            except Exception:
                pass
    return out


def recover_missing_pv(
    analysis,
    *,
    depth: int,
    timeout_s: float = DEFAULT_TIMEOUT_S,
    max_retries: int = MAX_RETRIES,
) -> dict[int | str, str]:
    """Retry the engine-line lookup for blunders/mistakes without a PV.

    Mutates `analysis.moves` in place (engine_lines, played_rank,
    best_move_san, explanation) and the engine counters. Returns
    `{ply: reason}` for flagged moves that still have no PV afterwards.

    The retry uses the same deterministic policy as the main analysis
    (depth + node ceiling, single thread, fresh hash) so a recovered line is
    reproducible. Only the wall-clock guard is new.
    """
    moves = getattr(analysis, "moves", None) or []
    candidates = [
        move
        for move in moves
        if getattr(move, "classification", None) in RETRY_CLASSES
        and not getattr(move, "engine_lines", None)
    ]
    if not candidates:
        return {}

    missing: dict[int | str, str] = {}
    prev_hash = engine_client.get_current_hash()
    if prev_hash is not None and prev_hash != RETRY_HASH_MB:
        try:
            engine_client.get_engine(hash_mb=RETRY_HASH_MB)
        except Exception:
            # A hash reconfiguration is an optimisation, never a hard error.
            pass

    try:
        for index, move in enumerate(candidates):
            ply = int(getattr(move, "ply", 0) or 0)
            if index >= max_retries:
                missing[ply] = "retry_budget_exhausted"
                continue
            fen = getattr(move, "fen", "") or ""
            if not fen:
                missing[ply] = "no_fen"
                continue
            lines, error = engine_client.analyze_position_ex(
                fen,
                depth=depth,
                multipv=3,
                timeout_s=timeout_s,
                nodes=int(NODE_CAPS.get(depth) or 0),
            )
            analysis.engine_calls = int(getattr(analysis, "engine_calls", 0)) + 1
            analysis.engine_retries = int(getattr(analysis, "engine_retries", 0)) + 1
            if not lines:
                reason = _reason(error, lines)
                if reason == "engine_timeout":
                    analysis.engine_timeouts = int(getattr(analysis, "engine_timeouts", 0)) + 1
                missing[ply] = reason
                continue

            move.engine_lines = _engine_lines_to_dicts(lines)
            rank = 0
            for entry in move.engine_lines:
                if entry.get("san") == getattr(move, "move_san", None):
                    rank = int(entry.get("rank") or 0)
                    break
            # Review 2026-11-18: no fabricated rank outside multipv; keep 0
            # (serializer maps it to rank:null / rank_not_in_engine_lines).
            move.played_rank = rank
            if not getattr(move, "best_move_san", ""):
                move.best_move_san = move.engine_lines[0].get("san") or ""
            move.explanation = _build_explanation(move, move.engine_lines)
            move.explanation_source = "deterministic"
    finally:
        if prev_hash is not None and prev_hash != RETRY_HASH_MB:
            try:
                engine_client.get_engine(hash_mb=prev_hash)
            except Exception:
                pass

    return missing
