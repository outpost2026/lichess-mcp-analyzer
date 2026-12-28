"""Game analysis: per-move Stockfish classification."""

import glob
import json
import os
import re
import time
from typing import Any

import chess

from lichess_analyzer_mcp.models.game import (
    GameAnalysis,
    GameSummary,
    MoveAnalysis,
    normalize_termination,
)
from lichess_analyzer_mcp.config.depth import (
    DEPTH_DEFAULTS,
    MIN_USEFUL_ENGINE_S,
    NODE_CAPS,
)
from lichess_analyzer_mcp.services.budget import Budget, budget_for_mode
from lichess_analyzer_mcp.models.analysis import (
    BlunderFactSheet,
    BoardState,
    LegalMovesSummary,
    EngineLine,
    PatternMatchInfo,
    ContextWindowMove,
    ContextWindow,
    DETECTOR_VERSION,
)
from lichess_analyzer_mcp.services import engine_client
from lichess_analyzer_mcp.services import board_facts
from lichess_analyzer_mcp.services.color_contract import normalize_color
from lichess_analyzer_mcp.services.eval_consistency import (
    cp_loss_reconstructs,
    eval_delta,
    eval_invariant_holds,
)
from lichess_analyzer_mcp.services.logger import get_logger
from lichess_analyzer_mcp.services.pattern_detector import per_move_patterns

_logger = get_logger("game_analyzer")

CACHE_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "..", "data", "game_cache")

# ── Adaptive Hash (deterministic, zero heuristics) ───────────────────────────
# Ply = total half-moves from PGN, depth = Stockfish depth.
# Volba hash podle měření depth 12/14 na 20 hrách systeq (hashfull <10% target).
# 64 MB stačí pro <40 ply depth 14, 128 pro 40-80 ply, 256 pro 80+ ply nebo depth 18.
# Deterministická tabulka, žádná heuristika, jen ply+depth → hash.

ADAPTIVE_HASH_TABLE = {
    # (max_ply, depth): hash_mb
    # depth 12
    (40, 12): 64,
    (80, 12): 64,
    (999, 12): 64,
    # depth 14
    (40, 14): 64,
    (80, 14): 128,
    (999, 14): 256,
    # depth 18
    (40, 18): 128,
    (80, 18): 256,
    (999, 18): 512,
}


def choose_adaptive_hash(ply_count: int, depth: int) -> int:
    """Deterministická volba hash podle ply a depth. Žádná heuristika."""
    # depth bucket
    d = 12 if depth <= 12 else 14 if depth <= 14 else 18
    for max_ply, d_key in sorted(ADAPTIVE_HASH_TABLE):
        if d_key == d and ply_count <= max_ply:
            return ADAPTIVE_HASH_TABLE[(max_ply, d_key)]
    return 64


def _ply_count_from_pgn(pgn: str) -> int:
    try:
        import chess.pgn
        import io

        game = chess.pgn.read_game(io.StringIO(pgn))
        if game is None:
            return 30
        return sum(1 for _ in game.mainline_moves())
    except Exception:
        return 30


def parse_clock_data(pgn: str) -> dict:
    """D23/T-16: parse Lichess `[%clk H:MM:SS]` comments from a PGN.

    Returns `{"status": "ok", "plies": {ply: remaining_clock}}` when at least
    one clock was measured, otherwise `{"status": "clock_data_unavailable"}`.
    No wall-clock guessing: time trouble may only be claimed from these values.
    """
    plies: dict[int, str] = {}
    try:
        import chess.pgn
        import io

        game = chess.pgn.read_game(io.StringIO(pgn))
        if game is None:
            return {"status": "clock_data_unavailable"}
        node = game
        ply = 0
        while node.variations:
            child = node.variation(0)
            ply += 1
            match = re.search(r"\[%clk\s+(\d{1,2}:\d{2}(?::\d{2})?)\]", child.comment or "")
            if match:
                plies[ply] = match.group(1)
            node = child  # type: ignore[assignment]
    except Exception:
        return {"status": "clock_data_unavailable"}
    if not plies:
        return {"status": "clock_data_unavailable"}
    return {"status": "ok", "plies": plies}


def _clock_lookup(plies: dict, ply: int) -> object:
    if ply in plies:
        return plies[ply]
    text = str(ply)
    if text in plies:
        return plies[text]
    return None


def clock_seconds(value: object) -> float | None:
    """Parse PGN `[%clk M:SS]` / `[%clk H:MM:SS]` to seconds; None if invalid."""
    if not isinstance(value, str):
        return None
    match = re.fullmatch(r"\s*(\d{1,3}):(\d{2})(?::(\d{2}))?\s*", value)
    if not match:
        return None
    if match.group(3) is not None:
        hours, minutes, seconds = int(match.group(1)), int(match.group(2)), int(match.group(3))
    else:
        hours, minutes, seconds = 0, int(match.group(1)), int(match.group(2))
    if minutes >= 60 or seconds >= 60:
        return None
    return float(hours * 3600 + minutes * 60 + seconds)


def clock_increment_seconds(time_control: object) -> float:
    """Increment part of `300+3`; 0 when absent/not measured."""
    match = re.search(r"\+\s*(\d+(?:\.\d+)?)", str(time_control or ""))
    return float(match.group(1)) if match else 0.0


def clock_fields_for_ply(
    clock_plies: dict, *, ply: int, time_control: object
) -> tuple[float | None, float | None]:
    """Return `(time_spent_s, clock_remaining_s)` for one ply; never guessed.

    PGN `%clk` is the remaining clock after the move (with increment). Time
    spent is computed from the same side's previous measured clock (ply-2):
    `prev_clock + increment - current_clock`. First measured move of a side /
    missing predecessor -> time_spent_s None (omitted in JSON).
    """
    if not isinstance(clock_plies, dict) or ply <= 0:
        return None, None
    current = clock_seconds(_clock_lookup(clock_plies, ply))
    if current is None:
        return None, None
    previous = clock_seconds(_clock_lookup(clock_plies, ply - 2))
    if previous is None:
        return None, round(current, 1)
    spent = previous + clock_increment_seconds(time_control) - current
    return round(max(0.0, spent), 1), round(current, 1)


def clock_data_for_game(game_id: str) -> dict:
    """P84/D23: read clock facts from the clock-aware PGN cache.

    A cached analysis produced by `analyze_pgn` carries no `[%clk]` comments,
    so the report must fall back to `.clocks.pgn` (written by
    `lichess_client.fetch_game_pgn(..., clocks=True)`). No value is ever
    derived from `time_control` (D10a).
    """
    safe = _sanitize_id(game_id)
    path = os.path.join(os.path.dirname(CACHE_DIR), "pgn_cache", f"{safe}.clocks.pgn")
    try:
        if not os.path.isfile(path):
            return {"status": "clock_data_unavailable"}
        with open(path, encoding="utf-8", errors="replace") as fh:
            return parse_clock_data(fh.read())
    except Exception:
        return {"status": "clock_data_unavailable"}


def clock_timeline_for_game(game_id: str) -> dict:
    """Return measured clock fields per ply from the clock-aware PGN cache.

    Read-only helper for the report dashboard (top time-spend moves). Values
    are measured from ``[%clk]`` only; missing clocks/plies are never guessed.
    """
    safe = _sanitize_id(game_id)
    path = os.path.join(os.path.dirname(CACHE_DIR), "pgn_cache", f"{safe}.clocks.pgn")
    unavailable: dict[str, Any] = {
        "schema": "game_clocks_v1",
        "game_id": safe,
        "status": "clock_data_unavailable",
        "time_control": None,
        "plies": [],
    }
    try:
        if not os.path.isfile(path):
            return unavailable
        with open(path, encoding="utf-8", errors="replace") as fh:
            pgn = fh.read()
        clock_info = parse_clock_data(pgn)
        if clock_info.get("status") != "ok":
            return unavailable
        import io

        import chess.pgn

        game = chess.pgn.read_game(io.StringIO(pgn))
        if game is None:
            return unavailable
        time_control = str(game.headers.get("TimeControl") or "")
        clock_plies = clock_info.get("plies") or {}
        board = game.board()
        rows: list[dict] = []
        for index, move in enumerate(game.mainline_moves(), start=1):
            san = board.san(move)
            mover_color = "white" if index % 2 == 1 else "black"
            board.push(move)
            spent, remaining = clock_fields_for_ply(
                clock_plies, ply=index, time_control=time_control
            )
            if remaining is None:
                continue
            rows.append(
                {
                    "ply": index,
                    "san": san,
                    "mover_color": mover_color,
                    "time_spent_s": spent,
                    "clock_remaining_s": remaining,
                }
            )
    except Exception:
        return unavailable
    if not rows:
        return unavailable
    return {
        "schema": "game_clocks_v1",
        "game_id": safe,
        "status": "ok",
        "time_control": time_control,
        "plies": rows,
    }


def _sanitize_id(raw: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]", "", raw)


def _policy_token(depth: int, mode: str) -> str:
    """Cache-key suffix for the engine policy.

    Results depend on the search policy, so a cache entry produced with a
    different policy must never be served. Legacy (batch) callers keep an
    empty token and therefore keep their existing cache files.
    """
    if mode == "legacy":
        return ""
    nodes = int(NODE_CAPS.get(depth) or 0)
    return f"n{nodes}" if nodes else ""


def _cache_path(game_id: str, depth: int, color: str = "white", policy: str = "") -> str:
    safe = _sanitize_id(game_id)
    d = os.path.join(CACHE_DIR, f"{safe}_{color}_d{depth}{policy}.json")
    return d


def _detect_game_profile(tc: str) -> str:
    """Vrátí klíč do DEPTH_DEFAULTS podle time control.

    Returns 'bullet' | 'blitz' | 'rapid' | 'classical' | 'correspondence' | 'unknown'.
    """
    if not tc or tc == "?":
        return "unknown"
    tc = tc.strip()
    if tc.startswith("-"):
        return "correspondence"
    match = re.match(r"^(\d+)", tc)
    if not match:
        return "unknown"
    seconds = int(match.group(1))
    if seconds <= 120:
        return "bullet"
    if seconds <= 480:
        return "blitz"
    if seconds <= 1800:
        return "rapid"
    return "classical"


def _load_cached_analysis(
    game_id: str,
    depth: int,
    color: str = "white",
    exact_depth: bool = False,
    policy: str = "",
) -> GameAnalysis | None:
    path = _cache_path(game_id, depth, color, policy)
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return GameAnalysis.from_dict(json.load(f))
        except Exception:
            pass
    if exact_depth:
        return None
    # Depth approximation: try nearest depth if exact match not found.
    # The policy suffix is part of the pattern: a depth-approximated entry
    # produced under another engine policy would silently change the numbers.
    pattern = os.path.join(CACHE_DIR, f"{game_id}_{color}_d*{policy}.json")
    for fpath in sorted(glob.glob(pattern), reverse=True):
        try:
            with open(fpath, "r", encoding="utf-8") as f:
                return GameAnalysis.from_dict(json.load(f))
        except Exception:
            continue
    return None


def _save_cached_analysis(
    game_id: str, depth: int, analysis: GameAnalysis, policy: str = ""
) -> None:
    os.makedirs(CACHE_DIR, exist_ok=True)
    color = analysis.game.color
    path = _cache_path(game_id, depth, color, policy)
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(analysis.to_dict(), f, ensure_ascii=False)
        os.replace(tmp, path)
    except Exception:
        pass


def refresh_cached_analysis(game_id: str, depth: int, mode: str, analysis: GameAnalysis) -> bool:
    """FIX-028: persist post-analysis repairs (recovered PV) into an existing cache.

    The analysis cache is written before `recover_missing_pv` runs, so without
    this the recovery would re-run the engine on every cache hit. Only an
    existing cache entry is refreshed - a PGN run never creates one.
    """
    path = _cache_path(game_id, depth, analysis.game.color, _policy_token(depth, mode))
    if not os.path.isfile(path):
        return False
    _save_cached_analysis(game_id, depth, analysis, policy=_policy_token(depth, mode))
    return os.path.isfile(path)


def analyze_pgn(
    pgn: str,
    player_color: str = "white",
    depth: int = 0,
    game_id: str | None = None,
    use_cache: bool = True,
    strict_depth: bool = False,
    deadline_s: float | None = None,
    mode: str = "legacy",
) -> GameAnalysis:
    """Analyze one PGN.

    `deadline_s` is a hard wall-clock budget for the whole call (P0.2).
    Batch callers keep `mode="legacy"` (no stage deadline) so their
    behaviour is unchanged; the single-game tool passes `fast` or `deep`.
    A cache hit returns early and is marked on the object as `_cache_hit`
    (not serialized, so it cannot leak into the cache file).
    """
    player_color = normalize_color(player_color)
    if depth == 0:
        depth = DEPTH_DEFAULTS["standard"]["single_game"]
    policy = _policy_token(depth, mode)
    if use_cache:
        if game_id is None:
            import io
            import chess.pgn

            game_node = chess.pgn.read_game(io.StringIO(pgn))
            if game_node is not None:
                site = game_node.headers.get("Site", "")
                if "/" in site:
                    game_id = site.split("/")[-1]
        if game_id:
            cached = _load_cached_analysis(
                game_id, depth, player_color, exact_depth=strict_depth, policy=policy
            )
            if cached is not None:
                needs_termination = not cached.game.termination
                needs_prev = any(m.ply and not m.prev_move_san for m in cached.moves)
                if needs_termination or needs_prev:
                    # ISSUE-1/ISSUE-6: legacy caches predate termination and
                    # prev_move; the PGN in hand carries both, so enrich the
                    # in-memory object without an engine re-analysis.
                    try:
                        import io

                        import chess.pgn

                        node = chess.pgn.read_game(io.StringIO(pgn))
                        if node is not None:
                            if needs_termination:
                                cached.game.termination = normalize_termination(
                                    node.headers.get("Termination", "")
                                )
                            if needs_prev:
                                probe = node.board()
                                sans: dict[int, str] = {}
                                for index, main_move in enumerate(node.mainline_moves(), start=1):
                                    try:
                                        sans[index] = probe.san(main_move)
                                    except Exception:
                                        pass
                                    probe.push(main_move)
                                for cached_move in cached.moves:
                                    ply = int(cached_move.ply or 0)
                                    if ply <= 1 or cached_move.prev_move_san:
                                        continue
                                    prev_san = sans.get(ply - 1, "")
                                    if prev_san:
                                        cached_move.prev_move_san = prev_san
                    except Exception:
                        pass
                cached._cache_hit = True
                cached._cache_layer = "game"
                return cached

    analysis = _run_analyze_pgn(pgn, player_color, depth, deadline_s=deadline_s, mode=mode)
    analysis._cache_hit = False
    analysis._cache_layer = "none"

    if use_cache and game_id:
        # A partial analysis must never become the cached truth — otherwise
        # every later run silently replays the gap (observed: 13 of 25 moves
        # lost after one engine timeout).
        if analysis.unanalyzed_plies:
            _logger.warning(
                "not caching partial analysis for %s: %d unanalyzed plies",
                game_id,
                len(analysis.unanalyzed_plies),
            )
        else:
            _save_cached_analysis(game_id, depth, analysis, policy=policy)

    return analysis


def _extract_legal_moves(board: chess.Board) -> LegalMovesSummary:
    """Classify legal moves into captures, king_moves, blocks, checks."""
    if board.turn is None:
        return LegalMovesSummary()
    legal = list(board.legal_moves)
    captures = []
    king_moves = []
    blocks = []
    checks = []
    in_check = board.is_check()
    for mv in legal:
        san = board.san(mv)
        if board.gives_check(mv):
            checks.append(san)
        piece = board.piece_at(mv.from_square)
        is_king = piece is not None and piece.piece_type == chess.KING
        is_capture = board.is_capture(mv)
        if is_king:
            king_moves.append(san)
        elif is_capture:
            captures.append(san)
        if in_check and not is_king and not is_capture:
            sim = board.copy()
            sim.push(mv)
            if not sim.is_check():
                blocks.append(san)
    return LegalMovesSummary(
        total=len(legal),
        captures=captures,
        king_moves=king_moves,
        blocks=blocks,
        checks=checks,
    )


def _detect_tactical_motif(
    board, move, gives_check: bool, is_capture: bool, is_promotion: bool, was_in_check: bool
) -> tuple[bool, str | None]:
    """Detect basic tactical motifs from move context.

    Returns (is_tactical, motif_type). Heuristic — not exhaustive.
    """
    # Escape from check — defensive, not tactical motif
    if was_in_check and not gives_check:
        return False, None

    # Promotion
    if is_promotion:
        return True, "promotion"

    # Check + capture = potentially discovered attack or fork
    if gives_check and is_capture:
        return True, "discovered_check_capture"

    # Gives check (without capture) — could be fork or simple check
    if gives_check:
        return True, "check"

    # Capture of higher-value piece
    if is_capture:
        captured_piece = board.piece_at(move.to_square)
        if captured_piece and captured_piece.piece_type in (chess.QUEEN, chess.ROOK):
            return True, "high_value_capture"
        return True, "capture"

    return False, None


def _classify_move(cp_loss: float) -> str:
    if cp_loss >= 300:
        return "blunder"
    if cp_loss >= 150:
        return "mistake"
    if cp_loss >= 50:
        return "inaccuracy"
    if cp_loss >= 20:
        return "good"
    return "best"


def _derive_opponent_moves(analysis: GameAnalysis, opponent_sans: dict[int, str]) -> list[dict]:
    """N2: derive opponent moves from adjacent measured player win probabilities.

    No extra engine calls and no invented cp_loss: for two consecutive analysed
    player moves `prev` (ply p) and `next` (ply p+2), the opponent move at p+1
    changed the player's win probability from `prev.win_prob_after` to
    `next.win_prob_before`. From the opponent's POV that is
    `1 - prev.win_prob_after -> 1 - next.win_prob_before`; a positive swing
    means the opponent's move helped the player. `source` names the derivation
    so consumers never mistake it for a directly measured engine cp_loss.
    """
    out: list[dict] = []
    moves = sorted(
        (m for m in analysis.moves if getattr(m, "ply", None) is not None),
        key=lambda m: int(m.ply),
    )
    for prev, nxt in zip(moves, moves[1:]):
        if int(nxt.ply) != int(prev.ply) + 2:
            continue
        if not (getattr(prev, "analyzed", False) and getattr(nxt, "analyzed", False)):
            continue
        o_ply = int(prev.ply) + 1
        san = opponent_sans.get(o_ply)
        if not san:
            continue
        before_player = getattr(prev, "win_prob_after", None)
        after_player = getattr(nxt, "win_prob_before", None)
        if not (
            isinstance(before_player, (int, float))
            and not isinstance(before_player, bool)
            and isinstance(after_player, (int, float))
            and not isinstance(after_player, bool)
        ):
            continue
        win_before = round(1.0 - float(before_player), 6)
        win_after = round(1.0 - float(after_player), 6)
        out.append(
            {
                "ply": o_ply,
                "san": str(san),
                "win_prob_before": win_before,
                "win_prob_after": win_after,
                "swing_pp": round((win_before - win_after) * 100.0, 1),
                "source": "derived_adjacent_player_evals",
            }
        )
    return out


def _detect_segment(ply: int) -> str:
    """Časová segment podle ply (P0-3: není šachová fáze).

    Dříve `_detect_phase`; skutečná materiálová fáze je
    `board_facts.chess_phase`, autoritativní zdroj rizí `phase_method`
    (`models.game.effective_phase`).
    """
    if ply <= 20:
        return "opening"
    if ply <= 50:
        return "middlegame"
    return "endgame"


def _per_blunder_patterns(
    move: MoveAnalysis,
    in_check: bool,
    prev_move: MoveAnalysis | None = None,
) -> list[PatternMatchInfo]:
    """BFS cesta k per-move patternům (P0-2: thin wrapper nad per_move_patterns).

    Dříve vlastní kopie B/J/R/S/C (bez T) — nyní volá společné jádro
    v ``pattern_detector.per_move_patterns``, takže BFS (BlunderFactSheet)
    a single-game (compact) dávají stejné patterny i confidence.
    """
    return [
        PatternMatchInfo(
            pattern_id=c["pattern_id"],
            pattern_name=c["pattern_name"],
            confidence=c["strength"],
            evidence=c["detail"],
        )
        for c in per_move_patterns(move, prev_move, in_check)
    ]


def _win_prob_from_cp(cp: float) -> float:
    """Canonical win probability used by this pipeline (Elo-style logistic).

    NOTE: this is NOT the Lichess/lila sigmoid (0.00368208 exp). The shadow
    Lichess-style value is computed separately in the extension UI (E9).
    Changing this formula would alter `game_full` 1.0 semantics.
    """
    if cp is None:
        return 0.5
    return 1.0 / (1.0 + 10 ** (-cp / 400.0))


_DEAD_ENGINE_MARKERS = (
    "event loop dead",
    "engine terminated",
    "engine died",
    "not ready",
)


def _engine_is_dead(result: dict | None) -> bool:
    """True when the engine process itself failed (not a slow position)."""
    if not result or "error" not in result:
        return False
    text = str(result.get("error", "")).lower()
    return any(marker in text for marker in _DEAD_ENGINE_MARKERS)


def _align_engine_lines_with_anchor(
    lines: list[dict],
    *,
    best_move_san: str,
    best_eval_mover_cp: float | None,
) -> list[dict]:
    """P0-3: publish the D12 anchor on the engine line of the same move.

    `best_eval` comes from `evaluate_move` (pre-move best-move search) while
    `engine_lines` come from a separate multipv search of the same position.
    Two searches can disagree by tens of centipawns even for the same SAN.
    Publish the anchor value on that line so `best_eval_mover_cp` and
    `engine_lines[0].eval_cp` cannot silently contradict each other. Other
    lines keep their own measured multipv value; no PV is invented.
    """
    if not lines or not best_move_san or best_eval_mover_cp is None:
        return lines
    for index, line in enumerate(lines):
        if line.get("san") == best_move_san:
            line["eval_cp"] = best_eval_mover_cp
            if index == 0:
                return lines
            # The anchor move was searched at a lower multipv rank. Put it at
            # rank 1 so `engine_lines[0].eval_cp` is always the cp_loss anchor;
            # the remaining lines keep their own measured order and values.
            anchor = lines.pop(index)
            lines.insert(0, anchor)
            for rank, entry in enumerate(lines, start=1):
                entry["rank"] = rank
            return lines
    # The anchor move fell outside the multipv window: publish it explicitly
    # as rank 1 and shift the searched lines, never guess a PV for it.
    lines.insert(
        0,
        {
            "rank": 1,
            "san": best_move_san,
            "eval_cp": best_eval_mover_cp,
            "mate_in": None,
            "pv": [best_move_san],
        },
    )
    for rank, line in enumerate(lines, start=1):
        line["rank"] = rank
    return lines


def _engine_lines_to_dicts(lines: list[dict]) -> list[dict]:
    """Normalize raw engine lines into the contract shape."""
    out = []
    for rank, el in enumerate(lines, start=1):
        pv_san = list(el.get("pv_san") or [])
        out.append(
            {
                "rank": rank,
                "san": pv_san[0] if pv_san else "",
                "eval_cp": el.get("score_cp"),
                "mate_in": el.get("mate"),
                "pv": pv_san,
            }
        )
    return out


def _build_explanation(move: MoveAnalysis, engine_lines: list[dict]) -> str:
    """Deterministic explanation from measured data only (P0.5).

    No inference beyond the engine lines and the move context; returns an
    empty string when there is nothing measured to say.
    """
    if not engine_lines:
        return ""
    best = engine_lines[0]
    best_san = best.get("san") or "?"
    best_cp = best.get("eval_cp")
    mate_in = best.get("mate_in")
    if isinstance(mate_in, int) and mate_in > 0:
        eval_txt = f"mat v {mate_in}"
    elif isinstance(mate_in, int) and mate_in < 0:
        eval_txt = f"mat v {-mate_in} proti hráči"
    else:
        eval_txt = (
            f"hodnocení {best_cp:+.0f} cp" if isinstance(best_cp, (int, float)) else "hodnocení ?"
        )
    parts = [f"Hráno {move.move_san}; motor preferuje {best_san} ({eval_txt})."]
    if move.played_rank > 1:
        # We only measured len(engine_lines) candidates. Claiming a concrete
        # rank beyond that would be invented precision (DATA-FABRICATION-001).
        if move.engine_lines and move.played_rank > len(move.engine_lines):
            parts.append(f"Tah nebyl v top {len(move.engine_lines)}.")
        else:
            parts.append(f"Tah byl {move.played_rank}. v pořadí kandidátů.")
    if move.centipawn_loss is not None:
        parts.append(f"Ztráta {move.centipawn_loss:.0f} cp oproti nejlepšímu tahu.")
    if move.was_in_check:
        parts.append("Pozice byla v šachu.")
    if move.is_tactical_motif and move.motif_type:
        parts.append(f"Motiv: {move.motif_type}.")
    return " ".join(parts)


def _unanalyzed_move(
    ply: int,
    board: chess.Board,
    move: chess.Move,
    fen_before: str,
    prev_move_san: str = "",
) -> MoveAnalysis:
    """Explicit placeholder for a move the engine never measured.

    `analyzed=False` + `cp_loss=None` in the output; never a silent zero.
    """
    return MoveAnalysis(
        ply=ply,
        move_uci=move.uci(),
        move_san=board.san(move),
        eval_before=0.0,
        eval_after=0.0,
        win_prob_before=0.5,
        win_prob_after=0.5,
        centipawn_loss=0.0,
        classification="unanalyzed",
        best_move_uci="",
        best_move_san="",
        is_tactical_motif=False,
        motif_type=None,
        phase=_detect_segment(ply),
        chess_phase=board_facts.chess_phase(fen_before),
        fen=fen_before,
        prev_move_san=prev_move_san,
        was_in_check=board.is_check(),
        gives_check=board.gives_check(move),
        analyzed=False,
        explanation_source="none",
    )


def _run_analyze_pgn(
    pgn: str,
    player_color: str = "white",
    depth: int = 0,
    deadline_s: float | None = None,
    mode: str = "legacy",
) -> GameAnalysis:
    player_color = normalize_color(player_color)
    if depth == 0:
        depth = DEPTH_DEFAULTS["standard"]["single_game"]

    t_start = time.perf_counter()
    if mode == "legacy":
        # Batch/legacy callers: no per-game stage deadline (pre-2026-11
        # behaviour). Engine calls still use the 15 s guard.
        total_s = (
            float(deadline_s) if deadline_s else float(DEPTH_DEFAULTS["limits"]["max_time_single"])
        )
        engine_budget_s = total_s
    else:
        budget_cfg = budget_for_mode(mode)
        total_s = float(deadline_s) if deadline_s else float(budget_cfg["total_s"])
        total_s = max(1.0, total_s)
        engine_budget_s = min(
            float(budget_cfg["engine_s"]),
            max(0.5, total_s - float(budget_cfg["reserve_s"])),
        )
    _budget = Budget(total_s, label=f"single_game:{mode}")
    engine_deadline = t_start + engine_budget_s
    engine_time_s = 0.0
    bfs_engine_lines_calls = 0
    # Deterministic policy: single thread + fixed depth + fixed node ceiling.
    # Legacy callers keep the historical depth-only behaviour.
    nodes = 0 if mode == "legacy" else int(NODE_CAPS.get(depth) or 0)

    # Adaptive hash — deterministic, zero heuristics (ply+depth → hash)
    try:
        ply_cnt = _ply_count_from_pgn(pgn)
        h = choose_adaptive_hash(ply_cnt, depth)
        engine_client.get_engine(hash_mb=h)
        _logger.info("adaptive hash %d MB for ply %d depth %d", h, ply_cnt, depth)
    except Exception:
        pass
    import chess.pgn
    import io

    game_node = chess.pgn.read_game(io.StringIO(pgn))
    if game_node is None:
        raise ValueError("Invalid PGN")
    headers = game_node.headers
    result = headers.get("Result", "*")
    site = headers.get("Site", "")

    def _safe_elo(val: str) -> int:
        try:
            return int(val)
        except (ValueError, TypeError):
            return 0

    game_id = site.split("/")[-1] if "/" in site else ""
    game_summary = GameSummary(
        id=game_id,
        platform="lichess" if "lichess" in site else "chesscom",
        opening=headers.get("Opening", ""),
        opening_eco=headers.get("ECO", ""),
        color=player_color,
        result=result,
        player_name=headers.get("White", "")
        if player_color == "white"
        else headers.get("Black", ""),
        opponent_name=headers.get("Black", "")
        if player_color == "white"
        else headers.get("White", ""),
        opponent_rating=_safe_elo(headers.get("BlackElo", "0"))
        if player_color == "white"
        else _safe_elo(headers.get("WhiteElo", "0")),
        player_rating=_safe_elo(headers.get("WhiteElo", "0"))
        if player_color == "white"
        else _safe_elo(headers.get("BlackElo", "0")),
        time_control=headers.get("TimeControl", ""),
        date=headers.get("Date", ""),
        url=site,
        termination=normalize_termination(headers.get("Termination", "")),
    )
    analysis = GameAnalysis(game=game_summary)
    analysis.mode = mode
    analysis.deadline_s = round(total_s, 3)
    # P0-4: persist the producing engine policy with the cache so a later hit
    # can name `stockfish_d14_n150000_h512_cache_run_...` instead of `unknown`.
    analysis.nodes_cap = nodes
    analysis.engine_hash_mb = engine_client.get_current_hash()
    board = game_node.board()
    player_side = chess.WHITE if player_color == "white" else chess.BLACK
    opponent_sans: dict[int, str] = {}

    # Pre-count player plies so the per-move cap is derived from what is left
    # of the game budget, not from a constant (the "15 s × N" failure mode).
    player_plies_total = 0
    _probe = game_node.board()
    _pnode: chess.pgn.GameNode = game_node
    while _pnode.variations:
        _pnode = _pnode.variations[0]
        if _probe.turn == player_side:
            player_plies_total += 1
        if _pnode.move is not None:
            _probe.push(_pnode.move)
    player_plies_seen = 0

    ply = 0
    total_cp = 0.0
    move_count = 0
    prev_san = ""
    node: chess.pgn.GameNode = game_node
    while node.variations:
        node = node.variations[0]
        move = node.move
        if move is None:
            break
        ply += 1
        fen_before = board.fen()
        try:
            curr_san = board.san(move)
        except Exception:
            curr_san = ""
        move_prev_san = prev_san
        if board.turn != player_side:
            # N2: opponent moves are not engine-analysed; only their SAN is
            # recorded so adjacent player evals can derive the swing later.
            if curr_san:
                opponent_sans[ply] = curr_san
        if board.turn == player_side:
            player_plies_seen += 1
            remaining_moves = max(1, player_plies_total - player_plies_seen + 1)
            remaining_engine = max(0.0, engine_deadline - time.perf_counter())

            if remaining_engine < MIN_USEFUL_ENGINE_S:
                analysis.deadline_hit = True
                analysis.unanalyzed_plies.append(ply)
                analysis.errors.append(
                    {
                        "code": "BUDGET_EXHAUSTED",
                        "ply": ply,
                        "message": f"no engine time left ({remaining_engine:.2f}s, budget {_budget.remaining():.2f}s)",
                    }
                )
                analysis.moves.append(
                    _unanalyzed_move(ply, board, move, fen_before, prev_move_san=move_prev_san)
                )
                board.push(move)
                prev_san = curr_san
                continue

            per_move_s = remaining_engine / remaining_moves
            # One `evaluate_move` costs up to three depth-limited analyses
            # (before / best / played). A cap of ~3 s was routinely exceeded
            # in sharp middlegames; the timeout then killed the engine. Floor
            # at 6 s per move, still bounded by what is actually left.
            call_cap = max(
                MIN_USEFUL_ENGINE_S,
                min(remaining_engine, max(6.0, per_move_s * 1.5)),
            )
            eval_result = None
            t_engine = time.perf_counter()
            try:
                if move in board.legal_moves:
                    eval_result = engine_client.evaluate_move(
                        fen_before, move.uci(), depth=depth, timeout_s=call_cap, nodes=nodes
                    )
            except Exception as e:
                eval_result = {"error": str(e)}
            engine_time_s += time.perf_counter() - t_engine
            analysis.engine_calls += 1

            # A dead engine may cost one move at most, never the rest of the
            # game: restart it and retry the same move once.
            if _engine_is_dead(eval_result):
                remaining_retry = max(0.0, engine_deadline - time.perf_counter())
                if remaining_retry >= MIN_USEFUL_ENGINE_S:
                    engine_client.reset_engine()
                    retry_cap = max(
                        MIN_USEFUL_ENGINE_S,
                        min(remaining_retry, max(6.0, per_move_s * 1.5)),
                    )
                    t_engine = time.perf_counter()
                    try:
                        eval_result = engine_client.evaluate_move(
                            fen_before, move.uci(), depth=depth, timeout_s=retry_cap, nodes=nodes
                        )
                    except Exception as e:
                        eval_result = {"error": str(e)}
                    engine_time_s += time.perf_counter() - t_engine
                    analysis.engine_calls += 1
                    analysis.engine_retries += 1

            if (
                not eval_result
                or "error" in eval_result
                or eval_result.get("centipawn_loss") is None
            ):
                analysis.evaluation_errors += 1
                err_text = str((eval_result or {}).get("error", "no evaluation"))
                code = "ENGINE_TIMEOUT" if "timed out" in err_text else "ENGINE_ERROR"
                if code == "ENGINE_TIMEOUT":
                    analysis.engine_timeouts += 1
                    analysis.deadline_hit = True
                analysis.unanalyzed_plies.append(ply)
                analysis.errors.append({"code": code, "ply": ply, "message": err_text})
                analysis.moves.append(
                    _unanalyzed_move(ply, board, move, fen_before, prev_move_san=move_prev_san)
                )
                board.push(move)
                prev_san = curr_san
                continue

            cp_loss = float(eval_result["centipawn_loss"])
            phase = _detect_segment(ply)
            was_in_check = board.is_check()
            gives_check = board.gives_check(move)
            is_capture = board.is_capture(move)
            is_promotion = move.promotion is not None
            tactical, motif = _detect_tactical_motif(
                board, move, gives_check, is_capture, is_promotion, was_in_check
            )
            eval_before_val = eval_result.get("eval_before", 0) if eval_result else 0
            eval_after_val = eval_result.get("eval_after", 0) if eval_result else 0
            best_eval_val = eval_result.get("best_eval") if eval_result else None
            # P0-3: the anchor move is known from `evaluate_move`. Board is
            # still pre-move here, so SAN conversion is exact and never guessed.
            anchor_san = ""
            best_uci = eval_result.get("best_move_uci") if eval_result else None
            if best_uci:
                try:
                    anchor_san = board.san(chess.Move.from_uci(best_uci))
                except Exception:  # noqa: S110 - invalid UCI stays unmeasured
                    anchor_san = ""
            if anchor_san and anchor_san == board.san(move):
                # Two independent searches can rate the SAME move differently.
                # If the played move is the anchor, a non-zero loss would say
                # "you blundered by playing the engine's best move" — a logical
                # contradiction (QxL4Tr8u black 58). Keep the formula, fix the
                # anchor: loss 0, best_eval == eval_after.
                if cp_loss > 0:
                    _logger.warning(
                        "ANOMALY_CP_SAME_MOVE_AS_BEST ply=%s san=%s cp_loss=%.1f",
                        ply,
                        anchor_san,
                        cp_loss,
                    )
                    cp_loss = 0.0
                    best_eval_val = eval_after_val
            classification = _classify_move(cp_loss)
            # FIX-023: a large divergence would make the compact eval pair
            # contradict cp_loss ("eval rose while the move lost 237 cp").
            if not eval_invariant_holds(eval_before_val, eval_after_val, cp_loss):
                _logger.warning(
                    "ANOMALY_CP_EVAL_MISMATCH ply=%s cp_loss=%.1f "
                    "eval_before=%s eval_after=%s eval_delta=%s",
                    ply,
                    cp_loss,
                    eval_before_val,
                    eval_after_val,
                    eval_delta(eval_before_val, eval_after_val),
                )
            # D12: cp_loss is measured from the best move, so `best_eval` is
            # its anchor. If the triple does not reconstruct, the published
            # numbers are wrong even when the pair above "looks" consistent.
            if best_eval_val is not None and not cp_loss_reconstructs(
                best_eval_val, eval_after_val, cp_loss
            ):
                _logger.warning(
                    "ANOMALY_CP_LOSS_NOT_RECONSTRUCTIBLE ply=%s cp_loss=%.1f "
                    "best_eval=%s eval_after=%s",
                    ply,
                    cp_loss,
                    best_eval_val,
                    eval_after_val,
                )
            move_analysis = MoveAnalysis(
                ply=ply,
                move_uci=move.uci(),
                move_san=curr_san or board.san(move),
                eval_before=eval_before_val,
                eval_after=eval_after_val,
                best_eval=best_eval_val,
                win_prob_before=_win_prob_from_cp(eval_before_val),
                win_prob_after=_win_prob_from_cp(eval_after_val),
                centipawn_loss=cp_loss,
                classification=classification,
                best_move_uci=eval_result.get("best_move_uci", "") if eval_result else "",
                best_move_san="",
                is_tactical_motif=tactical,
                motif_type=motif,
                phase=phase,
                chess_phase=board_facts.chess_phase(fen_before),
                fen=fen_before,
                prev_move_san=move_prev_san,
                was_in_check=was_in_check,
                gives_check=gives_check,
                # P0-6: the engine names the provenance; the analyzer stores it
                # verbatim instead of re-deriving it later from partial data.
                cp_loss_basis=eval_result.get("cp_loss_basis") or "",
                eval_source=eval_result.get("eval_source") or "",
            )
            if classification == "blunder":
                analysis.blunders.append(move_analysis)
            elif classification == "mistake":
                analysis.mistakes.append(move_analysis)
            elif classification == "inaccuracy":
                analysis.inaccuracies.append(move_analysis)
            total_cp += cp_loss
            move_count += 1
            analysis.moves.append(move_analysis)
            # DBCL: every flagged move gets a fact sheet (P0.5).
            # Inaccuracies receive the same light surface from the top-3 lines.
            if classification in ("blunder", "mistake", "inaccuracy"):
                legal = _extract_legal_moves(board)
                prev_move = analysis.moves[-2] if len(analysis.moves) >= 2 else None
                patterns = _per_blunder_patterns(move_analysis, was_in_check, prev_move)

                engine_lines_raw: list[dict] = []
                remaining_engine = max(0.0, engine_deadline - time.perf_counter())
                if remaining_engine >= MIN_USEFUL_ENGINE_S and bfs_engine_lines_calls < 10:
                    bfs_cap = max(
                        MIN_USEFUL_ENGINE_S,
                        min(remaining_engine, max(5.0, per_move_s * 2.0)),
                    )
                    t_engine = time.perf_counter()
                    engine_lines_raw, lines_error = engine_client.analyze_position_ex(
                        fen_before, depth=depth, multipv=3, timeout_s=bfs_cap, nodes=nodes
                    )
                    engine_time_s += time.perf_counter() - t_engine
                    analysis.engine_calls += 1
                    bfs_engine_lines_calls += 1
                    if lines_error:
                        # One retry: a single slow call must not strip a
                        # flagged move of its top-3 lines (FIX-004).
                        remaining_retry = max(0.0, engine_deadline - time.perf_counter())
                        if remaining_retry >= MIN_USEFUL_ENGINE_S:
                            retry_cap = max(
                                MIN_USEFUL_ENGINE_S,
                                min(remaining_retry, max(5.0, per_move_s * 2.0)),
                            )
                            t_engine = time.perf_counter()
                            engine_lines_raw, lines_error = engine_client.analyze_position_ex(
                                fen_before,
                                depth=depth,
                                multipv=3,
                                timeout_s=retry_cap,
                                nodes=nodes,
                            )
                            engine_time_s += time.perf_counter() - t_engine
                            analysis.engine_calls += 1
                            bfs_engine_lines_calls += 1
                    if lines_error:
                        analysis.engine_timeouts += 1
                        analysis.errors.append(
                            {
                                "code": "ENGINE_LINES_ERROR",
                                "ply": ply,
                                "message": lines_error,
                            }
                        )

                move_analysis.engine_lines = _align_engine_lines_with_anchor(
                    _engine_lines_to_dicts(engine_lines_raw),
                    best_move_san=anchor_san,
                    best_eval_mover_cp=best_eval_val,
                )
                played_move_rank = 0
                for entry in move_analysis.engine_lines:
                    if entry["san"] == move_analysis.move_san:
                        played_move_rank = entry["rank"]
                        break
                # Review 2026-11-18: do NOT synthesize an exact rank when the
                # played move was outside the searched multipv. 0 is mapped to
                # rank:null by the serializer; rank_not_in_engine_lines carries
                # the honest reason. len(lines)+1 was invented precision.
                move_analysis.played_rank = played_move_rank
                # P0-3: `best_move_san` must name the move the cp_loss anchor
                # was measured from, not a possibly different multipv winner.
                if anchor_san:
                    move_analysis.best_move_san = anchor_san
                elif move_analysis.engine_lines and not move_analysis.best_move_san:
                    move_analysis.best_move_san = move_analysis.engine_lines[0]["san"]

                if move_analysis.engine_lines:
                    move_analysis.explanation = _build_explanation(
                        move_analysis, move_analysis.engine_lines
                    )
                    move_analysis.explanation_source = "deterministic"
                elif move_analysis.best_move_uci:
                    # The multi-PV call timed out, but the main evaluation did
                    # measure a best move. Say that, instead of dropping the
                    # explanation for a flagged move (P0.5).
                    best_san = ""
                    try:
                        best_san = board.san(chess.Move.from_uci(move_analysis.best_move_uci))
                    except Exception:
                        best_san = ""
                    if best_san:
                        move_analysis.best_move_san = best_san
                        move_analysis.explanation = (
                            f"Hráno {move_analysis.move_san}; motor preferuje {best_san}. "
                            f"Ztráta {cp_loss:.0f} cp oproti nejlepšímu tahu."
                        )
                        move_analysis.explanation_source = "deterministic"
                    else:
                        move_analysis.explanation = ""
                        move_analysis.explanation_source = "none"
                else:
                    move_analysis.explanation = ""
                    move_analysis.explanation_source = "none"

                engine_lines = [
                    EngineLine(
                        rank=e["rank"],
                        move_san=e["san"],
                        eval_cp=e["eval_cp"] if e["eval_cp"] is not None else 0,
                        mate_in=e.get("mate_in"),
                        win_prob=_win_prob_from_cp(e["eval_cp"]),
                        pv=e["pv"],
                    )
                    for e in move_analysis.engine_lines
                ]
                eval_before = move_analysis.eval_before or 0
                eval_after = move_analysis.eval_after or 0
                win_before = _win_prob_from_cp(eval_before)
                win_after = _win_prob_from_cp(eval_after)
                bfs = BlunderFactSheet(
                    game_id=game_id,
                    ply=ply,
                    move_played_san=move_analysis.move_san,
                    move_played_uci=move_analysis.move_uci,
                    centipawn_loss=cp_loss,
                    eval_before=eval_before,
                    eval_after=eval_after,
                    win_prob_before=win_before,
                    win_prob_after=win_after,
                    win_prob_delta=win_after - win_before,
                    fen_before=fen_before,
                    board_state=BoardState(
                        was_in_check=was_in_check,
                        checking_pieces=[chess.square_name(sq) for sq in board.checkers()]
                        if was_in_check
                        else [],
                        capture_checking_piece_possible=board_facts.capture_checking_piece_possible(
                            fen_before
                        ),
                        king_capture_possible=board_facts.king_capture_possible(fen_before),
                        king_capture_played=board_facts.king_capture_played(
                            fen_before, move_analysis.move_uci, was_in_check
                        ),
                    ),
                    legal_moves=legal,
                    engine_lines=engine_lines,
                    played_move_rank=played_move_rank,
                    phase=phase,
                    pattern_matches=patterns,
                    detector_version=DETECTOR_VERSION,
                )
                analysis.blunder_fact_sheets.append(bfs)
        board.push(move)
        prev_san = curr_san
    if move_count > 0:
        analysis.total_acpl = total_cp / move_count
    # Fill context window for each BFS
    for bfs in analysis.blunder_fact_sheets:
        before = []
        after = []
        bfs_ply = bfs.ply
        for m in analysis.moves:
            if m.analyzed and abs(m.ply - bfs_ply) <= 3 and m.ply != bfs_ply:
                cwm = ContextWindowMove(
                    ply=m.ply,
                    move_san=m.move_san,
                    eval_after=m.eval_after,
                    win_prob_after=m.win_prob_after,
                )
                if m.ply < bfs_ply:
                    before.append(cwm)
                else:
                    after.append(cwm)
        before.sort(key=lambda x: x.ply)
        after.sort(key=lambda x: x.ply)
        bfs.context_window = ContextWindow(moves_before=before, moves_after=after)
    elapsed = time.perf_counter() - t_start
    analysis.game_plies_total = ply
    analysis.opponent_moves = _derive_opponent_moves(analysis, opponent_sans)
    analysis.timings = {
        "engine_s": round(engine_time_s, 3),
        "parse_s": round(max(0.0, elapsed - engine_time_s), 3),
    }
    analysis.deadline_hit = analysis.deadline_hit or bool(analysis.unanalyzed_plies)
    analysis.auto_annotate()
    # Clear hash deterministically for next game (prevent pollution, keep <10% hashfull)
    try:
        engine_client.clear_hash()
    except Exception:
        pass
    return analysis
