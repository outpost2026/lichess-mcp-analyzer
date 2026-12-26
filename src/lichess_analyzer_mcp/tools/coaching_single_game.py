import hashlib
import os
import time
from collections.abc import Mapping
from typing import Any, cast

from lichess_analyzer_mcp.app import app
from lichess_analyzer_mcp.config.depth import (
    BUDGETS,
    DEPTH_DEFAULTS,
    ENGINE_THREADS,
    NODE_CAPS,
)
from lichess_analyzer_mcp.services import engine_client
from lichess_analyzer_mcp.services.audit import auditable
from lichess_analyzer_mcp.services.budget import budget_for_mode
from lichess_analyzer_mcp.services.color_contract import (
    VALID_COLORS,
    normalize_color,
)
from lichess_analyzer_mcp.services.coaching_base import (
    collect_single_game,
    mcp_sample_fallback,
    safe_llm_call,
)
from lichess_analyzer_mcp.services.confidence_dims import dimensions_block
from lichess_analyzer_mcp.services.eval_provenance import (
    configured_eval_source as _configured_eval_source,
    cp_loss_basis as _cp_loss_basis,
    provenance_summary as _provenance_summary,
    run_id as _run_id,
)
from lichess_analyzer_mcp.services.game_impact import (
    GAME_IMPACT_DEAD_ZONE_CP as _GAME_IMPACT_DEAD_ZONE_CP,
    GAME_IMPACT_STATES,
    MATE_CP_THRESHOLD as _MATE_CP_THRESHOLD,
    game_impact as _game_impact_impl,
    impact_state as _impact_state_impl,
    mate_missed as _mate_missed,
    pv_played as _pv_played,
)
from lichess_analyzer_mcp.services.llm_client import (
    NARRATIVE_SYSTEM_PROMPT,
    get_llm_status,
)
from lichess_analyzer_mcp.services.narrative_v2 import (
    DEEP_HEADINGS,
    HEADINGS,
    NARRATIVE_DEEP_CHAR_LIMIT,
    NARRATIVE_DEEP_SYSTEM_PROMPT,
    NARRATIVE_DEEP_VERSION,
    NARRATIVE_SYSTEM_PROMPT_V2,
    build_prompt_deep,
    build_prompt_v2,
    fact_pack_variant,
    grounding_ready,
    narrative_contract_identity,
    narrative_v2_enabled,
    validate_outcome_claim,
    validate_specificity,
)
from lichess_analyzer_mcp.services.narrative_pipeline import (
    DEEP_EDITOR_CHAR_MARGIN,
    DEFAULT_NARRATIVE_DEPTH,
    NARRATIVE_DEEP_EDITOR_SYSTEM_PROMPT,
    NARRATIVE_EDITOR_SYSTEM_PROMPT,
    narrative_identity_signature,
    narrative_profile_cache_key,
    normalize_narrative_depth,
    resolve_narrative_selection,
    run_narrative_pipeline,
)
from lichess_analyzer_mcp.services.narrative_vector import (
    best_phase_key,
    build_narrative_vector_v2,
    render_fact_pack_v2,
)
from lichess_analyzer_mcp.services.move_quality import build_move_quality
from lichess_analyzer_mcp.services.eval_metrics import capped_metrics, win_prob_loss
from lichess_analyzer_mcp.services.deep_facts import (
    NARRATIVE_DEEP_FACT_VERSION,
    build_deep_facts,
)
from lichess_analyzer_mcp.services.comeback import comeback_turning_points
from lichess_analyzer_mcp.services.accuracy import (
    ACCURACY_METHOD_WINPROB,
    accuracy_from_moves,
)
from lichess_analyzer_mcp.services.board_facts import board_phase
from lichess_analyzer_mcp.services.logger import get_logger
from lichess_analyzer_mcp.services.pipeline_status import pipeline_block
from lichess_analyzer_mcp.services.pattern_detector import (
    PATTERN_STATUS_MATCHED,
    PATTERN_STATUS_UNCLASSIFIED,
    scan_single_game,
    unclassified_reason_from_flag,
)
from lichess_analyzer_mcp.services.piece_reads import reads_for_flag
from lichess_analyzer_mcp.services.narrative_validator import validate_narrative_format
from lichess_analyzer_mcp.services.prompt_builder import (
    build_narrative_fact_pack,
    build_prompt,
)
from lichess_analyzer_mcp.services.tactical_motifs import tactical_motifs_for_move
from lichess_analyzer_mcp.models.analysis import DETECTOR_VERSION
from lichess_analyzer_mcp.models.game import (
    PHASE_METHOD_DEFAULT,
    GameAnalysis,
    effective_phase,
    effective_phase_of,
)

log = get_logger("coaching_single_game")

SCHEMA_VERSION = "1.2"
_FLAGGED = ("blunder", "mistake", "inaccuracy")
_OUTPUT_FORMATS = ("compact", "detailed", "both")


def _normalize_format(value: str) -> str:
    """Validate `output_format`; `full` stays a deprecated alias for one cycle."""
    requested = (value or "compact").strip().lower()
    if requested == "full":
        log.warning("output_format='full' is deprecated; use 'detailed'")
        return "detailed"
    if requested not in _OUTPUT_FORMATS:
        raise ValueError(f"invalid output_format {value!r}; expected one of {_OUTPUT_FORMATS}")
    return requested


def _report_truncated(text: str) -> bool:
    """True when the text ends inside an unclosed JSON-like structure.

    FIX-011: a report must never end mid-array/object. A deterministic report
    built by `ide_fallback._critical_moments()` cannot, but an LLM or a future
    formatter might truncate; the flag makes that observable instead of silent.
    """
    stripped = text.rstrip()
    if not stripped:
        return False
    if stripped[-1] in "[{,:":
        return True
    return stripped.count("[") != stripped.count("]") or stripped.count("{") != stripped.count("}")


def _node_cap(depth: int) -> int:
    """Fixed node ceiling for this depth (0 = depth-only, legacy policy)."""
    return int(NODE_CAPS.get(depth) or 0)


def _cache_policy(depth: int) -> str:
    """Cache-key suffix; must match game_analyzer._policy_token."""
    cap = _node_cap(depth)
    return f"n{cap}" if cap else ""


def _engine_block(depth: int, hash_mb: int | None) -> dict:
    cap = _node_cap(depth)
    return {
        "limit": "depth+nodes" if cap else "depth",
        "depth": depth,
        "nodes_cap": cap or None,
        "hash_mb": hash_mb,
        "threads": ENGINE_THREADS,
    }


def _fmt_loss(move: dict) -> str:
    value = move.get("centipawn_loss")
    return f"{value:.0f}" if isinstance(value, (int, float)) else "n/a"


# ── D15 / T-18 / D29: game_impact ───────────────────────────────────────────
# The classification lives in `services/game_impact.py`, because compact 2.7
# publishes the same labels and must not re-implement the thresholds. The
# module-level aliases keep the historical private names importable.
GAME_IMPACT_DEAD_ZONE_CP = _GAME_IMPACT_DEAD_ZONE_CP
MATE_CP_THRESHOLD = _MATE_CP_THRESHOLD
_GAME_IMPACT_PRE_STATES = GAME_IMPACT_STATES
_game_impact = _game_impact_impl
_impact_state = _impact_state_impl


def _flagged_moves(
    analysis: dict,
    *,
    depth: int | None = None,
    nodes_cap: int = 0,
    cache_hit: bool = False,
    run_id: str | None = None,
    probed_played_pv: Mapping[int, Any] | None = None,
) -> list[dict]:
    out = []
    for m in analysis.get("moves", []):
        if m.get("classification") not in _FLAGGED:
            continue
        game_impact, mate_after = _game_impact(m.get("eval_before"), m.get("eval_after"))
        # D31: a missed mate is invisible in `cp_loss` (it is measured against
        # the mate, not against the position). Publish it explicitly.
        mate_in, mate_via = _mate_missed(m)
        wp_loss = win_prob_loss(m)
        # D32: the engine continuation after the played move. Unavailable is
        # an explicit reason, never a silently missing key.
        played_pv, played_pv_reason = _pv_played(m)
        probed_basis = False
        if not played_pv and probed_played_pv and played_pv_reason == "rank_not_in_engine_lines":
            probed = probed_played_pv.get(int(m.get("ply") or 0))
            if isinstance(probed, (list, tuple)):
                cleaned = [str(san) for san in probed if isinstance(san, str) and san]
                if cleaned:
                    played_pv = cleaned
                    played_pv_reason = None
                    probed_basis = True
        out.append(
            {
                "ply": m.get("ply"),
                "san": m.get("move_san"),
                **({"prev_move": str(m["prev_move_san"])} if m.get("prev_move_san") else {}),
                "uci": m.get("move_uci"),
                "classification": m.get("classification"),
                "cp_loss": m.get("centipawn_loss"),
                # D9: every eval field names its point of view. The legacy
                # keys stay as aliases for one release.
                "eval_before_mover_cp": m.get("eval_before"),
                "eval_after_mover_cp": m.get("eval_after"),
                # D12: the anchor cp_loss is measured from
                # (cp_loss = max(0, best_eval_mover_cp - eval_after_mover_cp)).
                # null = not measured (legacy cache or remote cloud eval).
                "best_eval_mover_cp": m.get("best_eval"),
                # P0-6: what the loss was measured from and where the evals
                # came from. The basis is derivable from the published anchor,
                # so even a legacy cache gets a truthful value; the source is
                # NOT derivable and stays null when it was never recorded.
                "cp_loss_basis": m.get("cp_loss_basis")
                or _cp_loss_basis(m.get("best_eval"), m.get("eval_after"), m.get("centipawn_loss")),
                "eval_source": _configured_eval_source(
                    m.get("eval_source"),
                    depth=depth,
                    nodes_cap=nodes_cap,
                    hash_mb=analysis.get("engine_hash_mb"),
                    cache_hit=cache_hit,
                    run_id=run_id,
                ),
                "eval_before": m.get("eval_before"),
                "eval_after": m.get("eval_after"),
                # D15/T-18: did the game change, not only how much was lost.
                # `mate_after` disambiguates the `*_to_mate` labels.
                "game_impact": game_impact,
                "mate_after": mate_after,
                # D31: best line mates for the mover, the played move does not.
                "mate_missed": mate_in,
                "mate_via": mate_via,
                "win_prob_before": m.get("win_prob_before"),
                "win_prob_after": m.get("win_prob_after"),
                **({"wp_loss": wp_loss} if wp_loss is not None else {}),
                # P0-3: the same effective phase the detectors and phase_stats
                # use; material mode resolves chess_phase, ply mode the segment.
                "phase": effective_phase_of(
                    str(m.get("segment") or m.get("phase") or ""),
                    str(m.get("phase_method") or PHASE_METHOD_DEFAULT),
                    str(m.get("chess_phase") or ""),
                ),
                **({"board_phase": _board_phase_of_move(m)} if _board_phase_of_move(m) else {}),
                # LLM needs the position to narrate the move; the FEN is
                # already measured in the cache, so this costs no engine call.
                "fen_before": m.get("fen") or "",
                "best_move_san": m.get("best_move_san") or None,
                "played_rank": m.get("played_rank") or None,
                "engine_lines": m.get("engine_lines") or [],
                # D32: engine continuation after the played move (a line, not
                # the opponent's actual reply).
                "pv_played": played_pv,
                "pv_played_unavailable": played_pv_reason,
                **({"pv_played_basis": "after_move_probe"} if probed_basis else {}),
                "motif": m.get("motif_type"),
                # D65: motif roles from cache, no engine call; motif_type stays unchanged.
                "tactical_motifs": tactical_motifs_for_move(m),
                # `check` = the played move gives check (matches motif
                # semantics). The pre-move state has its own field.
                "check": bool(m.get("gives_check")),
                "in_check_before": bool(m.get("was_in_check")),
                "explanation": m.get("explanation") or "",
                "explanation_source": m.get("explanation_source") or "none",
            }
        )
    return out


ACCURACY_WARNING_MATE_OUTLIER = "contains_mate_level_outlier"
# P1-1: a linear score also hides ordinary blunders/mistakes. Ordered by
# severity so the strongest present signal wins; mate stays first (D33).
ACCURACY_WARNING_BLUNDER = "contains_blunder"
ACCURACY_WARNING_MISTAKE = "contains_mistake"
_ACCURACY_WARNINGS = (
    ACCURACY_WARNING_MATE_OUTLIER,
    ACCURACY_WARNING_BLUNDER,
    ACCURACY_WARNING_MISTAKE,
)


def _accuracy_warning(flagged: list[dict]) -> str | None:
    """D33/P1-1: name the largest error class the linear `accuracy` hides.

    `accuracy = mean(max(0, 100 - 0.15*cp_loss))`; one 9148 cp blunder barely
    moves it, so `97.3` must never be quoted without a warning. The score is
    not re-scaled — only the severity label is added.
    """
    for flag in flagged:
        if flag.get("mate_missed"):
            return ACCURACY_WARNING_MATE_OUTLIER
        after = flag.get("eval_after_mover_cp")
        if isinstance(after, (int, float)) and abs(float(after)) >= MATE_CP_THRESHOLD:
            return ACCURACY_WARNING_MATE_OUTLIER
    for flag in flagged:
        cp = flag.get("cp_loss")
        if not isinstance(cp, (int, float)):
            continue
        if cp > 5000:
            return ACCURACY_WARNING_MATE_OUTLIER
        if cp >= 300:
            return ACCURACY_WARNING_BLUNDER
    if any(
        isinstance(flag.get("cp_loss"), (int, float)) and flag["cp_loss"] >= 150 for flag in flagged
    ):
        return ACCURACY_WARNING_MISTAKE
    return None


_ANONYMOUS_NAMES = ("anonymous", "?", "-")


def _public_name(value) -> str:
    """Never publish a placeholder as a player name (FIX-020)."""
    name = str(value or "").strip()
    return "" if name.lower() in _ANONYMOUS_NAMES else name


def _game_block(game_info: dict, game_id: str) -> dict:
    """Who played whom; the LLM attributes every flag through this block.

    PGN headers carry the names (case preserved). Anonymous games expose an
    empty string instead of "?" so the model cannot invent a player. An
    unknown rating is null, never 0 - 0 reads as a real rating.
    """

    def _rating(value):
        try:
            number = int(value)
        except (TypeError, ValueError):
            return None
        return number if number > 0 else None

    block = {
        "id": game_info.get("id") or game_id,
        "player_name": _public_name(game_info.get("player_name")),
        "opponent_name": _public_name(game_info.get("opponent_name")),
        "player_rating": _rating(game_info.get("player_rating")),
        "opponent_rating": _rating(game_info.get("opponent_rating")),
        "time_control": game_info.get("time_control", ""),
        "date": game_info.get("date", ""),
        "url": game_info.get("url", ""),
        "opening": game_info.get("opening", ""),
        "opening_eco": game_info.get("opening_eco", ""),
        "result": game_info.get("result", ""),
    }
    termination = game_info.get("termination")
    if termination:
        block["termination"] = str(termination)
    return block


def _move_counts(analysis: dict) -> dict:
    """T2.2: player plies, whole-game plies, opponent plies - never guessed.

    `analysis["moves"]` holds only the analyzed player's plies, so the old
    `moves_total` was silently half of the game. `game_plies_total` comes from
    the PGN walk; a legacy cache without it publishes null instead of a
    reconstructed number.
    """
    moves = analysis.get("moves") or []
    player_total = len(moves)
    try:
        game_total = int(analysis.get("game_plies_total") or 0)
    except (TypeError, ValueError):
        game_total = 0
    return {
        "player_moves_total": player_total,
        "game_plies_total": game_total if game_total > 0 else None,
        "opponent_moves_total": (max(0, game_total - player_total) if game_total > 0 else None),
        # Deprecated alias, kept for one release (T2.2).
        "moves_total": player_total,
    }


def _annotate_coverage(flagged: list[dict], coverage: dict[int, dict]) -> None:
    """P0-7: attach pattern coverage to every flagged move in place.

    A flagged move that is missing from `coverage` (legacy cache without the
    measurement) is still never silent: it becomes `unclassified` with a
    derived reason instead of an empty story.
    """
    for item in flagged:
        raw_ply = item.get("ply")
        try:
            cov = coverage.get(int(raw_ply)) if raw_ply is not None else None
        except (TypeError, ValueError):
            cov = None
        if cov is None:
            item["pattern_status"] = PATTERN_STATUS_UNCLASSIFIED
            item["unclassified_reason"] = unclassified_reason_from_flag(item)
        else:
            item["pattern_status"] = cov["pattern_status"]
            item["unclassified_reason"] = cov.get("unclassified_reason")


def _coverage_summary(flagged: list[dict]) -> tuple[dict, dict]:
    """Counts for `patterns_meta.coverage` and the reason histogram (P0-7/P0-8).

    Derived from the annotated flags, never from a parallel map: the compact
    validator requires `coverage.flagged == len(flags)`, so a stubbed or
    legacy detection path must still add up.
    """
    flagged_count = len(flagged)
    matched = sum(1 for item in flagged if item.get("pattern_status") == PATTERN_STATUS_MATCHED)
    reasons: dict[str, int] = {}
    for item in flagged:
        if item.get("pattern_status") == PATTERN_STATUS_MATCHED:
            continue
        reason = item.get("unclassified_reason")
        if reason:
            reasons[reason] = reasons.get(reason, 0) + 1
    summary = {
        "flagged": flagged_count,
        "matched": matched,
        "unclassified": flagged_count - matched,
    }
    return summary, dict(sorted(reasons.items()))


def _unclassified_items(flagged: list[dict]) -> list[dict]:
    """Explicit queue of critical moments no pattern explains (discovery feed)."""
    return [
        {
            "ply": item.get("ply"),
            "san": item.get("san"),
            "class": item.get("classification"),
            "cp_loss": item.get("cp_loss"),
            "reason": item.get("unclassified_reason"),
        }
        for item in flagged
        if item.get("pattern_status") == PATTERN_STATUS_UNCLASSIFIED
    ]


def _board_phase_of_move(move: dict) -> str:
    """ISSUE-2 second view: readable board phase, never replaces phase_method."""
    raw = move.get("board_phase")
    if isinstance(raw, str) and raw in ("opening", "middlegame", "endgame"):
        return raw
    fen = move.get("fen") or move.get("fen_before") or ""
    ply = move.get("ply")
    if not fen or not isinstance(ply, int) or isinstance(ply, bool):
        return ""
    return board_phase(str(fen), ply=ply)


def _phase_summary(analysis: GameAnalysis, exclude_plies: set[int] | None = None) -> dict:
    """Souhrn po fázích - stejná fáze, jakou používají detektory (P1).

    Dřív se četl surový `phase` (ply segment), zatímco detektory rozhodují
    přes `effective_phase`; u `phase_method=material` se tím souhrn a detekce
    rozešly. `segment_stats` a `chess_phase_stats` zůstávají jako auditní řezy.
    `exclude_plies` vynechá tahy potlačené jako gambitový repertoár (KB).
    """
    result = {}
    moves = [move for move in analysis.moves if not (exclude_plies and move.ply in exclude_plies)]
    for phase in ("opening", "middlegame", "endgame"):
        phase_moves = [m for m in moves if m.analyzed and effective_phase(m) == phase]
        if not phase_moves:
            continue
        measured = [m for m in phase_moves if isinstance(m.centipawn_loss, (int, float))]
        acpl = (
            round(sum(m.centipawn_loss for m in measured) / len(measured), 1) if measured else None
        )
        result[phase] = {
            "acpl": acpl,
            "move_count": len(phase_moves),
            "flagged": sum(1 for m in phase_moves if m.classification in _FLAGGED),
        }
    return result


def _metric_acpl(moves: list[dict], exclude_plies: set[int] | None = None) -> float | None:
    """Mean centipawn loss over measured moves, skipping excluded book plies."""
    losses: list[float] = []
    for move in moves:
        if not move.get("analyzed", True):
            continue
        if exclude_plies and int(move.get("ply") or 0) in exclude_plies:
            continue
        loss = move.get("centipawn_loss")
        if isinstance(loss, bool) or not isinstance(loss, (int, float)):
            continue
        losses.append(float(loss))
    if not losses:
        return None
    return sum(losses) / len(losses)


def _phase_breakdown(phase_stats: dict) -> str:
    """FIX-021: weakest phases first, clean phases never called weakest.

    A phase is clean only when it measured 0 flagged moves *and* ACPL 0.0
    (or no measured move). Weak phases are sorted by ACPL desc, tie-break
    flagged desc. Returns "žádná slabá fáze" when every phase is clean.
    """
    weak = {
        p: s
        for p, s in phase_stats.items()
        if not (
            s.get("flagged", 0) == 0
            and (s.get("acpl") is None or float(s.get("acpl") or 0.0) == 0.0)
        )
    }
    clean = [p for p in phase_stats if p not in weak]
    ordered = sorted(
        weak.items(),
        key=lambda kv: (
            kv[1].get("acpl") if isinstance(kv[1].get("acpl"), (int, float)) else -1.0,
            kv[1].get("flagged", 0),
        ),
        reverse=True,
    )
    if ordered:
        text = "; ".join(
            f"{p}: ACPL {s.get('acpl', '?')}, {s.get('flagged', 0)} chyb" for p, s in ordered
        )
    else:
        text = "žádná slabá fáze"
    if clean:
        text += f" | čisté fáze: {', '.join(clean)}"
    return text


def _llm_attempts(cascade_log: list[dict]) -> list[dict]:
    attempts = []
    for entry in cascade_log:
        status = entry.get("http_status")
        error = entry.get("error") or ""
        retryable = status in (429,) or (isinstance(status, int) and status >= 500)
        if status is None and "timed out" in error.lower():
            retryable = True
        attempt = {
            "provider": entry.get("provider", "?"),
            "model": entry.get("model"),
            "http_status": status,
            "skipped": bool(entry.get("skipped")),
            "error": error or None,
            "retryable": retryable,
        }
        cost = entry.get("cost_usd")
        if isinstance(cost, (int, float)) and not isinstance(cost, bool):
            attempt["cost_usd"] = round(float(cost), 6)
        attempts.append(attempt)
    return attempts


def _token_totals(cascade_log: list[dict]) -> dict:
    inp = 0
    out = 0
    reasoning = 0
    for entry in cascade_log:
        inp += int(entry.get("prompt_tokens") or entry.get("estimated_input_tokens") or 0)
        out += int(entry.get("completion_tokens") or 0)
        reasoning += int(entry.get("reasoning_tokens") or 0)
    return {"input": inp, "output": out, "reasoning": reasoning}


def _cost_total(cascade_log: list[dict]) -> float:
    total = 0.0
    for entry in cascade_log:
        if not isinstance(entry, dict) or entry.get("skipped"):
            continue
        cost = entry.get("cost_usd")
        if isinstance(cost, (int, float)) and not isinstance(cost, bool):
            total += float(cost)
    return round(total, 6)


def _detector_version_label() -> str:
    return DETECTOR_VERSION + (
        "+Q4-exp"
        if os.environ.get("LICHESS_EXPERIMENTAL_Q4", "").strip().lower() in {"1", "true", "yes"}
        else ""
    )


def _deep_history_facts(
    game_id: str,
    patterns: list[dict],
    detector_version: str,
) -> dict[str, Any]:
    """Build deep-only history facts from the local single-user DB.

    History is optional context; a missing DB/table yields an explicit gap,
    never guessed statistics. The caller decides whether the user allowed
    history (narrative_include_history).
    """
    from lichess_analyzer_mcp.services.deep_facts import build_history_facts

    db_path = os.environ.get("LICHESS_ANALYTICS_DB", "").strip()
    if not db_path:
        db_path = os.path.join(
            os.path.dirname(
                os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            ),
            "data",
            "analytics.db",
        )
    if not os.path.isfile(db_path):
        return build_history_facts(
            patterns,
            {"available": False, "prior_games": 0, "patterns": {}},
        )
    pattern_ids = [
        str(pattern.get("pattern_id"))
        for pattern in patterns
        if isinstance(pattern, dict) and pattern.get("pattern_id")
    ]
    try:
        from scripts.analytics_db import player_history

        history = player_history(
            db_path,
            current_game_id=game_id,
            pattern_ids=pattern_ids,
            detector_version=detector_version or None,
        )
    except Exception:  # noqa: BLE001 - optional local context must not fail analysis
        history = {"available": False, "prior_games": 0, "patterns": {}}
    return build_history_facts(patterns, history)


_SOFT_VIOLATION_PREFIXES = ("too_long", "ungrounded_number:", "generic:")


def _has_hard_violations(violations: list[str]) -> bool:
    """Structural/factual errors block publishing; minor style ones do not.

    A full GLM retry takes ~16 s and rarely fits into the remaining 25 s LLM
    budget after the first call. Minor issues (a stray derived number, 20 chars
    over the soft length, a generic phrase) therefore must not turn an
    otherwise grounded narrative into a hard failure.
    """
    return any(not v.startswith(_SOFT_VIOLATION_PREFIXES) for v in violations)


def _contract_retry_note(violations: list[str], char_limit: int | None = None) -> str:
    """Actionable Czech retry note instead of a generic 'make it shorter'."""
    hints: list[str] = []
    for violation in violations:
        token = violation.split(":", 1)[1] if ":" in violation else ""
        if violation.startswith("missing:"):
            hint = f"přidej sekci {token}"
        elif violation.startswith("forbidden:"):
            hint = f"odstraň zakázaný token '{token}'"
        elif violation.startswith("ungrounded_move:"):
            hint = f"odstraň nepodložený tah {token}"
        elif violation.startswith("ungrounded_number:"):
            hint = f"odstraň nepodložené číslo {token}"
        elif violation.startswith("generic:"):
            hint = f"nahraď frázi '{token}' konkrétní radou"
        elif violation.startswith("outcome_mismatch:"):
            if token == "expected_win":
                hint = "oprav výsledek: hráč partii VYHRÁL (nepiš, že prohrál)"
            elif token == "expected_loss":
                hint = "oprav výsledek: hráč partii PROHRÁL (nepiš, že vyhrál)"
            else:
                hint = "oprav výsledek: partie skončila remízou"
        elif violation.startswith("too_long"):
            actual = f" z {token}" if token else ""
            target = f" na max {char_limit}" if char_limit else ""
            hint = f"zkrať text{actual}{target} znaků"
        elif violation == "truncated":
            hint = "ukonči poslední větu tečkou"
        elif violation == "too_few_move_refs":
            hint = "cituj alespoň 2–3 tahy přesně podle faktů"
        elif violation == "no_if_then_habit":
            hint = "napiš návyk ve tvaru 'Když ..., tak ...'"
        elif violation == "empty":
            hint = "napiš celý rozbor"
        elif violation.startswith("claim_number:"):
            hint = f"odstraň nepodložené číslo {token} (není ve faktech)"
        elif violation.startswith("claim_move:"):
            hint = f"odstraň nepodložený tah {token} (není ve faktech)"
        elif violation.startswith("claim_best_move:"):
            hint = f"oprav tvrzení o nejlepším tahu {token} (není ve faktech)"
        elif violation.startswith("claim_outcome:"):
            hint = "oprav výsledkové tvrzení podle faktů"
        elif violation.startswith("claim_phase:"):
            hint = "oprav tvrzení o rozdělení chyb do fází podle faktů"
        elif violation.startswith("boilerplate:"):
            hint = f"odstraň technickou nebo metodickou frázi ({token})"
        elif violation.startswith("jargon:"):
            hint = (
                f"odstraň nevhodný technický výraz ({token}) a použij přirozenou šachovou češtinu"
            )
        elif violation.startswith("self_logging:"):
            hint = f"odstraň administrativní pokyn ({token})"
        elif violation == "habit_too_specific":
            hint = (
                "návyk napiš obecně bez konkrétních polí a tahů; konkrétní tahy dej jen do cvičení"
            )
        else:
            hint = violation
        if hint not in hints:
            hints.append(hint)
    return (
        "Předchozí odpověď porušila kontrakt: "
        + "; ".join(hints[:4])
        + ". Napiš znovu celý text přesně podle systémových pravidel."
    )


def _is_fallback_entry(entry: dict) -> bool:
    """The deterministic tail of the cascade is not a provider attempt."""
    return bool(entry.get("fallback")) or entry.get("source") == "deterministic"


def _llm_skip(use_llm: bool, cascade_log: list[dict]) -> tuple[bool, str | None]:
    """D28: `timings.llm_s == 0.0` must say *why* no provider was contacted.

    `llm_s` alone cannot distinguish "the LLM answered instantly" from "the
    negative cache short-circuited every provider". This returns
    `(llm_skipped, llm_skip_reason)` from the cascade log, never from timing.
    The deterministic fallback entry is not a provider, so it never counts as
    an attempt.
    """
    if not use_llm:
        return True, "llm_disabled"
    entries = [
        entry for entry in cascade_log if isinstance(entry, dict) and not _is_fallback_entry(entry)
    ]
    if not entries:
        return True, "no_provider_configured"
    if not all(entry.get("skipped") for entry in entries):
        return False, None
    text = " ".join(str(entry.get("error") or "") for entry in entries).lower()
    if "negative cache" in text:
        return True, "negative_cache"
    if "no api key" in text:
        return True, "no_api_key"
    if "unknown provider" in text:
        return True, "unknown_provider"
    return True, "all_providers_skipped"


async def build_response(
    *,
    game_id: str,
    username: str,
    detected_color: str,
    depth: int,
    mode: str,
    deadline_s: float,
    call_started: float,
    analysis_obj,
    pgn: str = "",
    io_s: float,
    use_llm: bool,
    ctx,
    output_format: str,
    narrative_depth: str = DEFAULT_NARRATIVE_DEPTH,
    narrative_provider: str = "",
    narrative_model: str = "",
    narrative_editor_provider: str = "",
    narrative_editor_model: str = "",
    narrative_include_history: bool = True,
    recover_pv: bool | None = None,
) -> dict:
    """Build a contract v1.2 response (optionally serialized to the 2.2 shape).

    Public so the CLI (`scripts/coach.py`) can reuse the exact same pipeline for
    PGN input, which never reaches the MCP tool's Lichess fetch.
    """
    detected_color = normalize_color(detected_color)
    narrative_depth = normalize_narrative_depth(narrative_depth)
    draft_selection = resolve_narrative_selection(
        "default", provider=narrative_provider, model=narrative_model
    )
    editor_selection = (
        resolve_narrative_selection(
            "default",
            provider=narrative_editor_provider,
            model=narrative_editor_model,
        )
        if (narrative_editor_provider or narrative_editor_model)
        else draft_selection
    )
    from lichess_analyzer_mcp.services.pv_recovery import recover_missing_pv

    # FIX-014: a blunder whose PV was lost to the analysis deadline is retried
    # here, after the budget is released. Failures stay explicit.
    # Offline ETL (use_llm=False) must stay deadline-bounded and side-effect
    # free: recovery runs only for the LLM path (or an explicit recover_pv=True).
    do_recover = use_llm if recover_pv is None else bool(recover_pv)
    pv_unavailable: dict = {}
    if do_recover:
        moves_before = sum(
            len(getattr(move, "engine_lines", None) or []) for move in analysis_obj.moves
        )
        pv_unavailable = recover_missing_pv(analysis_obj, depth=depth)
        moves_after = sum(
            len(getattr(move, "engine_lines", None) or []) for move in analysis_obj.moves
        )
        # FIX-028: persist recovered PV so a later cache hit does not re-run
        # the engine retry. Never rewrite the cache when nothing was recovered.
        if moves_after != moves_before:
            try:
                from lichess_analyzer_mcp.services.game_analyzer import (
                    refresh_cached_analysis,
                )

                refresh_cached_analysis(game_id, depth, mode, analysis_obj)
            except Exception:
                pass
    # v3 audit BUG-03: deep-only probe of the position after a mistake/blunder
    # whose played move is outside top-3 MultiPV. In-memory evidence only; the
    # probe never persists to cache and never touches compact output.
    probed_played_pv: dict[int, list[str]] = {}
    if narrative_depth == "deep" and use_llm and do_recover and narrative_v2_enabled():
        from lichess_analyzer_mcp.services.pv_recovery import recover_missing_played_pv

        try:
            probed_played_pv = recover_missing_played_pv(analysis_obj, depth=depth)
        except Exception:
            probed_played_pv = {}
    analysis = analysis_obj.to_dict()
    if not analysis.get("moves"):
        raise ValueError("analysis produced no moves")
    game_info = analysis.get("game", {})

    # Gambit Repertoire KB (v3 audit BUG-05): a recognised gambit move is book,
    # not a coaching mistake. Matching needs the full PGN move list; callers
    # without PGN (legacy direct calls, synthetic tests) skip the KB.
    repertoire_match: dict[str, Any] | None = None
    if pgn:
        from lichess_analyzer_mcp.services.gambit_matcher import (
            find_gambit_match,
            public_repertoire_match,
        )

        repertoire_match = public_repertoire_match(
            find_gambit_match(
                pgn,
                side=detected_color,
                eco=str(game_info.get("opening_eco") or ""),
            )
        )
    book_ply = int(repertoire_match["gambit_ply"]) if repertoire_match else None
    exclude_plies = {book_ply} if book_ply is not None else None

    # P0-4: one policy id for the per-flag source labels and the aggregate.
    policy_id = _run_id(
        depth=depth,
        mode=mode,
        nodes_cap=_node_cap(depth),
        threads=ENGINE_THREADS,
        detector_version=DETECTOR_VERSION,
        schema_version=SCHEMA_VERSION,
    )
    if exclude_plies:
        patterns, coverage = scan_single_game(analysis_obj, exclude_plies=exclude_plies)
    else:
        patterns, coverage = scan_single_game(analysis_obj)
    all_flagged = _flagged_moves(
        analysis,
        depth=depth,
        nodes_cap=_node_cap(depth),
        cache_hit=bool(getattr(analysis_obj, "_cache_hit", False)),
        run_id=policy_id,
        probed_played_pv=probed_played_pv or None,
    )
    book_flagged: list[dict[str, Any]] = []
    if book_ply is not None:
        for item in all_flagged:
            if int(item.get("ply") or 0) != book_ply:
                continue
            entry = dict(item)
            entry["book_by_repertoire"] = True
            entry["suppression_reason"] = "gambit_repertoire_book"
            entry["repertoire_id"] = str((repertoire_match or {}).get("id") or "")
            entry["repertoire_name"] = str((repertoire_match or {}).get("name_cs") or "")
            book_flagged.append(entry)
        flagged = [item for item in all_flagged if int(item.get("ply") or 0) != book_ply]
    else:
        flagged = all_flagged
    _annotate_coverage(flagged, coverage)
    unclassified = _unclassified_items(flagged)
    coverage_counts, unclassified_reasons = _coverage_summary(flagged)
    unanalyzed = analysis.get("unanalyzed_plies", []) or []

    phase_stats = _phase_summary(analysis_obj, exclude_plies=exclude_plies)
    moves = analysis.get("moves", [])
    metric_moves = (
        [m for m in moves if int(m.get("ply") or 0) not in exclude_plies]
        if exclude_plies
        else moves
    )
    acpl_value = analysis.get("total_acpl")
    accuracy_value = analysis.get("accuracy")
    internal_accuracy_value = analysis.get("internal_accuracy_score")
    accuracy_method_value = analysis.get("accuracy_method") or ACCURACY_METHOD_WINPROB
    if exclude_plies:
        metric_acpl = _metric_acpl(metric_moves, exclude_plies)
        if metric_acpl is not None:
            acpl_value = metric_acpl
    # D64: publish calibrated Lichess win-percentage accuracy from measured
    # eval_before/eval_after pairs (works for old caches too; no engine call).
    metric_accuracy = accuracy_from_moves(metric_moves)
    if metric_accuracy is not None:
        accuracy_value = metric_accuracy
        internal_accuracy_value = metric_accuracy
        accuracy_method_value = ACCURACY_METHOD_WINPROB
    from lichess_analyzer_mcp.models.game import phase_stats_by

    filtered_obj_moves = [
        m for m in analysis_obj.moves if not (exclude_plies and m.ply in exclude_plies)
    ]
    segment_stats = phase_stats_by(filtered_obj_moves, lambda m: m.segment)
    chess_phase_stats = phase_stats_by(filtered_obj_moves, lambda m: (m.chess_phase or "").strip())

    # ISSUE-4: one canonical deterministic quality profile for both sides.
    # Player counts use engine classifications already in analysis.moves;
    # opponent buckets are derived from N2 opponent_moves without new engine calls.
    raw_opponent_moves = getattr(analysis_obj, "opponent_moves", None)
    opponent_moves = raw_opponent_moves if isinstance(raw_opponent_moves, list) else []
    # v3 audit BUG-02: observed comeback points when the result contradicts
    # the post-blunder evaluation state (no extra engine call).
    comeback_points = comeback_turning_points(
        moves,
        opponent_moves,
        result=game_info.get("result", "?"),
        color=detected_color,
    )
    quality = build_move_quality(metric_moves, opponent_moves)
    # ISSUE-3: additive mate-aware secondary metrics; canonical cp_loss and
    # classifications stay untouched for detectors/cache identity.
    capped = capped_metrics(metric_moves)

    clock_data = analysis.get("clock_data")
    if not isinstance(clock_data, dict) or clock_data.get("status") != "ok":
        # A cached analysis has no PGN comments; fall back to the clock-aware
        # PGN cache instead of reporting time data as unavailable (P0-2).
        from lichess_analyzer_mcp.services.game_analyzer import clock_data_for_game

        clock_data = clock_data_for_game(game_id)
    if clock_data.get("status") == "ok":
        clock_plies = clock_data.get("plies") or {}
        # Single-perspective report: only the player's own clocks, never mix
        # White's first clock with Black's last clock. ISSUE-6 also enriches
        # flagged moves with clock_remaining_s / time_spent_s below.
        from lichess_analyzer_mcp.services.game_analyzer import clock_fields_for_ply

        player_parity = 1 if detected_color == "white" else 0
        player_clock_items = sorted(
            (int(ply_key), str(clock_value))
            for ply_key, clock_value in clock_plies.items()
            if str(ply_key).isdigit() and int(ply_key) % 2 == player_parity
        )
        items = player_clock_items
        if items:
            first_ply, first_clock = items[0]
            last_ply, last_clock = items[-1]
            # High-SNR: a compact clock trajectory instead of 12 raw comments.
            # "půltah" (not "ply") keeps the fact printable in the LLM narrative:
            # validate_narrative_format forbids the token `ply`.
            clock_text = (
                f"půltah {first_ply} {first_clock} -> půltah {last_ply} {last_clock} "
                f"({len(items)} měřených půltahů)"
            )
        else:
            clock_text = "clock_data_unavailable"
        for item in flagged:
            try:
                flag_ply = int(item.get("ply") or 0)
            except (TypeError, ValueError):
                flag_ply = 0
            spent, remaining = clock_fields_for_ply(
                clock_plies,
                ply=flag_ply,
                time_control=game_info.get("time_control"),
            )
            if remaining is not None:
                item["clock_remaining_s"] = remaining
            if spent is not None:
                item["time_spent_s"] = spent
    else:
        clock_text = "clock_data_unavailable"

    # Narrative fact pack: only what a coach would retell, never the raw dump
    # already visible in the HTML analytical dashboard.
    top_moments = sorted(
        flagged,
        key=lambda m: float(m.get("cp_loss") or 0),
        reverse=True,
    )[:3]
    narrative_moments = []
    for move in top_moments:
        ply = int(move.get("ply") or 0)
        label = f"{max(1, (ply + 1) // 2)}. {move.get('san') or move.get('uci') or '?'}"
        loss = float(move.get("cp_loss") or 0)
        narrative_moments.append(
            {
                "label": label,
                "loss_pawns": round(loss / 100, 2),
                "phase": str(move.get("phase") or "?"),
                "impact": str(move.get("game_impact") or ""),
                "best": move.get("best_move_san"),
            }
        )
    phases = {
        key: value
        for key, value in (phase_stats or {}).items()
        if isinstance(value, dict) and (value.get("move_count") or 0) > 0
    }
    best_phase = best_phase_key(phases, capped.get("phases_capped"))
    patterns_brief = [
        f"{p.get('pattern_name') or p.get('pattern_id') or '?'} ({p.get('severity', '?')})"
        for p in (patterns or [])[:2]
    ]
    drill_seed = ""
    if narrative_moments:
        first = narrative_moments[0]
        drill_seed = f"před {first['label']} zkontrolovat {(first.get('best') or 'nejlepší tah')}"

    use_v2 = narrative_v2_enabled()
    fact_variant = fact_pack_variant()
    narrative_identity = narrative_contract_identity(use_v2=use_v2, variant=fact_variant)
    deep_v2 = use_v2 and narrative_depth == "deep"
    # 1100 was only for the removed legacy Pollinations provider; 1600 fits
    # compact's four grounded sections; deep has its own 5-section blueprint
    # with a higher 3200-char hard ceiling (soft prompt limit 3000).
    if narrative_depth == "deep":
        char_limit_default = NARRATIVE_DEEP_CHAR_LIMIT
        raw_limit = os.environ.get("NARRATIVE_DEEP_CHAR_LIMIT") or os.environ.get(
            "NARRATIVE_CHAR_LIMIT", ""
        )
    else:
        char_limit_default = 1600
        raw_limit = os.environ.get("NARRATIVE_CHAR_LIMIT", "")
    try:
        char_limit = int(raw_limit) if str(raw_limit).strip() else char_limit_default
    except (TypeError, ValueError):
        char_limit = char_limit_default
    prompt_data = {
        "fact_pack": build_narrative_fact_pack(
            {
                "result": game_info.get("result", "?"),
                "color": detected_color,
                "opening": game_info.get("opening", "?"),
                "time_control": game_info.get("time_control", "?"),
                "acpl": round(acpl_value if isinstance(acpl_value, (int, float)) else 0, 1),
                "accuracy_warning": _accuracy_warning(flagged) or "none",
                "what_worked": best_phase,
                "narrative_moments": narrative_moments,
                "patterns_brief": patterns_brief,
                "clock_note": clock_text if clock_text != "clock_data_unavailable" else "",
                "drill_seed": drill_seed,
            }
        ),
        "char_limit": char_limit,
        "retry_note": "",
    }
    narrative_system = NARRATIVE_SYSTEM_PROMPT
    v2_pack = ""
    narrative_vector_summary: dict[str, Any] | None = None
    input_facts_hash = hashlib.sha256(
        str(prompt_data.get("fact_pack") or "").encode("utf-8")
    ).hexdigest()[:16]

    def _make_prompt(limit: int, note: str = "") -> str:
        if use_v2:
            if deep_v2:
                return build_prompt_deep(v2_pack, limit, note)
            return build_prompt_v2(v2_pack, limit, note)
        return build_prompt(1, {**prompt_data, "char_limit": limit, "retry_note": note})

    if use_v2:
        # 2.9/Wave 2: qualitative PV board facts and honest pattern coverage.
        # Both are derived from the same deterministic flags the card uses.
        piece_signal: dict[str, list[dict]] = {}
        for move in flagged:
            reads = reads_for_flag(move)
            if reads:
                piece_signal[str(int(move["ply"]))] = reads
        pattern_coverage = {
            "flagged": len(flagged),
            "matched": sum(
                1 for move in flagged if move.get("pattern_status") == PATTERN_STATUS_MATCHED
            ),
        }
        # P3: deep-only deterministic facts (PV horizon + position snapshot).
        # Compact never computes/emits them; the helper reads existing flagged
        # data and makes no engine calls.
        deep_facts = (
            build_deep_facts(flagged, color=detected_color) if narrative_depth == "deep" else None
        )
        if deep_facts is not None and narrative_include_history and use_llm:
            deep_facts["history"] = _deep_history_facts(
                game_id,
                patterns or [],
                _detector_version_label(),
            )
        # v2 (docs/AUDIT_NARRATIVE_V2.md): grounded move references + if-then habit.
        # `flagged` holds the player's moves only; opponent errors need a follow-up.
        narrative_vector = build_narrative_vector_v2(
            {
                "result": game_info.get("result", "?"),
                "color": detected_color,
                "opening": game_info.get("opening", "?"),
                "time_control": game_info.get("time_control", "?"),
                "termination": str(game_info.get("termination") or ""),
                "acpl": round(acpl_value if isinstance(acpl_value, (int, float)) else 0, 1),
                "accuracy_warning": _accuracy_warning(flagged) or "none",
                "what_worked": best_phase,
                "phase_stats": phase_stats,
                "phases_capped": capped.get("phases_capped"),
                "repertoire_match": repertoire_match,
                "pattern_hypotheses": [
                    {
                        "pattern_id": p.get("pattern_id"),
                        "pattern_name": p.get("pattern_name"),
                    }
                    for p in (patterns or [])[:2]
                    if isinstance(p, dict)
                ],
                "clock_note": clock_text if clock_text != "clock_data_unavailable" else "",
                "piece_reads": piece_signal,
                "pattern_coverage": pattern_coverage,
                **({"quality": quality} if quality else {}),
                **(
                    {
                        "acpl_capped": capped["acpl_capped"],
                        "accuracy_capped": capped["accuracy_capped"],
                    }
                    if "acpl_capped" in capped
                    else {}
                ),
            },
            flagged,
            opponent_moves,
            include_pv=fact_variant == "rich",
            deep_facts=deep_facts,
            deep_fact_version=(NARRATIVE_DEEP_FACT_VERSION if narrative_depth == "deep" else None),
            repertoire_match=repertoire_match,
            comeback_turning_points=comeback_points,
        )
        v2_pack = render_fact_pack_v2(narrative_vector)
        input_facts_hash = narrative_vector["hash"]
        narrative_vector_summary = {
            "schema": narrative_vector["schema"],
            "version": narrative_vector["version"],
            "hash": narrative_vector["hash"],
            "facts": len(narrative_vector["facts"]),
            "gaps": len(narrative_vector["gaps"]),
        }
        if narrative_vector.get("deep_fact_version"):
            narrative_vector_summary["deep_fact_version"] = narrative_vector["deep_fact_version"]
        if deep_facts is not None:
            narrative_vector_summary["history_used"] = bool(
                isinstance(deep_facts.get("history"), dict)
                and deep_facts["history"].get("used") is True
            )
        narrative_system = NARRATIVE_DEEP_SYSTEM_PROMPT if deep_v2 else NARRATIVE_SYSTEM_PROMPT_V2
    narrative_identity = {
        **narrative_identity,
        "input_facts_hash": input_facts_hash,
        "narrative_depth": narrative_depth,
        "narrative_profile": narrative_profile_cache_key(
            narrative_depth,
            narrative_identity_signature(narrative_depth, draft_selection, editor_selection),
            narrative_include_history,
        ),
    }
    prompt = _make_prompt(char_limit)
    report_data = {
        "result": game_info.get("result", "?"),
        "color": detected_color,
        "opening": game_info.get("opening", "?"),
        "time_control": game_info.get("time_control", "?"),
        "termination": str(game_info.get("termination") or ""),
        "acpl": (
            round(float(acpl_value), 1)
            if isinstance(acpl_value, (int, float)) and not isinstance(acpl_value, bool)
            else None
        ),
        "accuracy_warning": _accuracy_warning(flagged) or "none",
        "accuracy": accuracy_value,
        "accuracy_method": accuracy_method_value,
        "phase_stats": phase_stats,
        "flags": flagged,
        "quality": quality,
        "acpl_capped": capped.get("acpl_capped"),
        "accuracy_capped": capped.get("accuracy_capped"),
        "phases_capped": capped.get("phases_capped"),
        "clock_text": "" if clock_text == "clock_data_unavailable" else clock_text,
    }

    elapsed = time.perf_counter() - call_started
    # Both depths are narrative stages: compact can also need a retry after the
    # deterministic gate, so it must not be capped at the old single-call 25 s.
    # The whole game deadline bounds engine + LLM; the retry shares the rest.
    llm_timeout = max(
        2.0,
        deadline_s - elapsed - float(budget_for_mode(mode)["reserve_s"]),
    )
    deep_budget = llm_timeout
    t_llm = time.perf_counter()

    def _run_narrative_llm(user_prompt: str, system_prompt: str, budget_s: float) -> dict:
        def stage(
            stage_system: str,
            stage_user: str,
            selection: Mapping[str, str] | None,
            stage_timeout: float | None,
        ) -> tuple[str | None, list[dict], bool, str]:
            kwargs: dict[str, Any] = {}
            if selection and selection.get("provider"):
                kwargs["provider_name"] = selection["provider"]
            if selection and selection.get("model"):
                kwargs["model"] = selection["model"]
            return safe_llm_call(
                stage_user,
                f"single_game:{game_id}",
                timeout_s=stage_timeout if stage_timeout is not None else budget_s,
                system_prompt=stage_system,
                deterministic_data=report_data,
                **kwargs,
            )

        return run_narrative_pipeline(
            user_prompt,
            system_prompt,
            v2_pack if use_v2 else "",
            char_limit,
            depth=narrative_depth,
            call_stage=stage,
            draft_selection=draft_selection,
            editor_selection=editor_selection,
            timeout_s=budget_s,
            vector=narrative_vector if use_v2 else None,
            editor_system_prompt=(
                NARRATIVE_DEEP_EDITOR_SYSTEM_PROMPT if deep_v2 else NARRATIVE_EDITOR_SYSTEM_PROMPT
            ),
            editor_char_margin=DEEP_EDITOR_CHAR_MARGIN if deep_v2 else 120,
        )

    pipeline_result: dict[str, Any] | None = None
    if use_llm:
        pipeline_result = _run_narrative_llm(prompt, narrative_system, deep_budget)
        report = pipeline_result["report"]
        cascade_log = pipeline_result["cascade_log"]
        cascade_exhausted = pipeline_result["exhausted"]
        report_source = pipeline_result["provider"]
    else:
        # Offline ETL contract: no provider is contacted. The report is built
        # from structured facts, never by regex-parsing the prompt, and is
        # never labelled as LLM output.
        from lichess_analyzer_mcp.services.ide_fallback import generate_structured_report

        report, token_log = generate_structured_report(
            report_data, input_chars=len(prompt) + len(narrative_system)
        )
        cascade_log = [token_log]
        cascade_exhausted = True
        report_source = "deterministic"
    # MCP sampling fallback — use IDE's LLM when external APIs are exhausted.
    # `cascade_exhausted` is also True for the deterministic fallback, so a
    # real LLM gets a chance before the deterministic text is final.
    if use_llm and cascade_exhausted and ctx is not None:
        try:
            mcp_content, mcp_log = await mcp_sample_fallback(ctx, prompt, narrative_system)
            from lichess_analyzer_mcp.services.coaching_base import (
                _is_valid_coaching_content,
            )

            if _is_valid_coaching_content(mcp_content):
                report = mcp_content
                report_source = "mcp_sampling"
                cascade_log.append(mcp_log)
        except Exception as e:
            log.warning("MCP sampling fallback failed: %s", e)
            cascade_log.append({"provider": "MCP Sampling", "error": str(e)})

    non_llm_sources = ("deterministic", "data_dump", "none", None)
    report_is_llm = report_source not in non_llm_sources
    claim_audit = (
        pipeline_result.get("claim_audit")
        if use_llm and isinstance(pipeline_result, dict)
        else None
    )
    if not isinstance(claim_audit, dict):
        claim_audit = None
    claim_audit_attempts: list[dict[str, Any]] = [claim_audit] if claim_audit else []

    def _contract_violations(text: str) -> list[str]:
        violations = validate_narrative_format(
            text or "",
            char_limit,
            headings=DEEP_HEADINGS if deep_v2 else None,
        )
        if use_v2 and grounding_ready(v2_pack):
            violations += validate_specificity(
                text,
                v2_pack,
                headings=DEEP_HEADINGS if deep_v2 else HEADINGS,
                habit_heading="## Plán na další hry" if deep_v2 else "## Do další hry",
                min_move_refs=3 if deep_v2 else 2,
            )
            violations += validate_outcome_claim(
                text or "", game_info.get("result", "?"), detected_color
            )
        return violations

    format_violations = _contract_violations(report or "") if report_is_llm else []
    # P4: critical claim-audit failures (contradicted outcome/phase, unsupported
    # move/best-move/number) join the hard contract gate for deep runs.
    claim_violations: list[str] = []
    if claim_audit is not None and report_is_llm:
        claim_violations = [str(v) for v in (claim_audit.get("violations") or [])]
    combined_violations = format_violations + claim_violations
    if combined_violations and report_is_llm:
        violations_hard = _has_hard_violations(combined_violations)
    else:
        violations_hard = False
    if combined_violations and violations_hard and report_is_llm:
        # The retry must stay inside the same LLM budget as the first call;
        # otherwise the total exceeds the 28 s bridge timeout (MV3 fetch).
        retry_budget = llm_timeout - (time.perf_counter() - t_llm)
        if retry_budget >= 2.0:
            retry_prompt = _make_prompt(
                max(600, int(char_limit * 0.65)),
                _contract_retry_note(combined_violations, char_limit),
            )
            retry_result = _run_narrative_llm(
                retry_prompt,
                narrative_system,
                max(1.0, retry_budget),
            )
            retry_report = retry_result["report"]
            cascade_log.extend(retry_result["cascade_log"])
            retry_source = retry_result["provider"]
            if retry_report and retry_source not in ("deterministic", "data_dump", "none", None):
                retry_violations = _contract_violations(retry_report)
                retry_claim_audit = retry_result.get("claim_audit")
                retry_claim_violations: list[str] = []
                if isinstance(retry_claim_audit, dict):
                    claim_audit_attempts.append(retry_claim_audit)
                    retry_claim_violations = [
                        str(v) for v in (retry_claim_audit.get("violations") or [])
                    ]
                if len(retry_violations) + len(retry_claim_violations) < len(combined_violations):
                    report = retry_report
                    report_source = retry_source
                    format_violations = retry_violations
                    claim_violations = retry_claim_violations
                    pipeline_result = retry_result
                    if isinstance(retry_claim_audit, dict):
                        claim_audit = retry_claim_audit
    format_violations = format_violations + claim_violations
    llm_s = time.perf_counter() - t_llm

    llm_ok = report_source not in ("deterministic", "data_dump", "none", None)
    source_label = (
        "llm" if llm_ok else ("deterministic" if report_source == "deterministic" else "data_dump")
    )

    # ── status precedence: error > partial > degraded > ok ──
    errors = analysis.get("errors", []) or []
    if unanalyzed:
        status = "partial"
    elif errors or not llm_ok:
        status = "degraded"
    else:
        status = "ok"

    total_s = time.perf_counter() - call_started
    analysis_timings = analysis.get("timings", {}) or {}
    cache_hit = bool(getattr(analysis_obj, "_cache_hit", False))
    # A cache hit ran no engine in this call; the stored stage timings
    # describe the run that produced the file, not this response.
    engine_s = 0.0 if cache_hit else float(analysis_timings.get("engine_s", 0.0))
    engine_calls = 0 if cache_hit else int(analysis.get("engine_calls", 0))
    engine_timeouts = 0 if cache_hit else int(analysis.get("engine_timeouts", 0))
    engine_retries = 0 if cache_hit else int(analysis.get("engine_retries", 0))
    overhead_s = max(0.0, total_s - io_s - engine_s - llm_s)
    llm_skipped, llm_skip_reason = _llm_skip(use_llm, cascade_log)
    timings = {
        "io_s": round(io_s, 3),
        "engine_s": round(engine_s, 3),
        "llm_s": round(llm_s, 3),
        "overhead_s": round(overhead_s, 3),
        "total_s": round(total_s, 3),
        "deadline_s": round(float(deadline_s), 3),
        "budget_used": round(total_s / deadline_s, 3) if deadline_s else None,
        "engine_calls": engine_calls,
        "engine_timeouts": engine_timeouts,
        "engine_retries": engine_retries,
        "cache_hit": cache_hit,
        # D28: llm_s alone cannot tell "fast answer" from "never asked".
        "llm_skipped": llm_skipped,
        "llm_skip_reason": llm_skip_reason,
    }

    llm_status = get_llm_status()
    tokens = _token_totals(cascade_log)
    patterns_meta = {
        "scope": "single_game",
        "cross_game_suppressed": True,
        "reason": (
            "Single-game scope: per-move evidence only; cross-game detectors suppressed (>=3 games)."
            if patterns
            else "No flagged move met a single-game pattern threshold; cross-game detectors suppressed (>=3 games)."
        ),
        # Q4 experiment: label the payload so flag-on output can never be
        # mistaken for a production DBCL detection run. Cache is keyed by the
        # policy token only - experimental runs must use a fresh/cleared cache.
        "detector_version": _detector_version_label(),
        "coverage": coverage_counts,
    }
    if unclassified_reasons:
        patterns_meta["unclassified_reasons"] = unclassified_reasons

    analysis_block = {
        "acpl": round(acpl_value, 1) if isinstance(acpl_value, (int, float)) else None,
        "accuracy": accuracy_value,
        "accuracy_method": accuracy_method_value,
        # D33: explicit warning when a mate-level outlier is present; null
        # means the score describes every flagged move.
        "accuracy_warning": _accuracy_warning(flagged),
        "internal_accuracy_score": internal_accuracy_value,
        "moves_analyzed": sum(1 for m in metric_moves if m.get("analyzed", True)),
        **_move_counts(analysis),
        "evaluation_errors": analysis.get("evaluation_errors", 0),
        "phase_stats": phase_stats,
        "segment_stats": segment_stats,
        "chess_phase_stats": chess_phase_stats,
        # P0-6 / T-02: a payload must say what its numbers rest on. `run_id`
        # identifies the policy; `eval_provenance` counts how many measured
        # moves are actually reconstructible from the D12 anchor (N-03).
        "run_id": policy_id,
        "eval_provenance": _provenance_summary(
            metric_moves,
            depth=depth,
            nodes_cap=_node_cap(depth),
            hash_mb=analysis.get("engine_hash_mb"),
            cache_hit=cache_hit,
            run_id=policy_id,
        ),
        # P0-4: name the dimension behind `confidence` before an LLM reads an
        # ordinal detector weight as a probability.
        "confidence_dimensions": dimensions_block(len(patterns)),
    }
    if quality is not None:
        analysis_block["quality"] = quality
    analysis_block.update(capped)
    board_phase_stats: dict[str, dict] = {}
    for phase_name in ("opening", "middlegame", "endgame"):
        phase_moves = [
            m
            for m in metric_moves
            if m.get("analyzed", True) and _board_phase_of_move(m) == phase_name
        ]
        measured = [m for m in phase_moves if isinstance(m.get("centipawn_loss"), (int, float))]
        if not measured:
            continue
        acpl_capped_phase = sum(float(m["centipawn_loss"]) for m in measured) / len(measured)
        accuracy_phase = accuracy_from_moves(phase_moves)
        board_phase_stats[phase_name] = {
            "acpl": round(acpl_capped_phase, 1),
            "accuracy": round(accuracy_phase, 1) if accuracy_phase is not None else 0.0,
            "move_count": len(phase_moves),
            "errors": sum(
                1
                for m in phase_moves
                if m.get("classification") in ("blunder", "mistake", "inaccuracy")
            ),
        }
    if board_phase_stats:
        analysis_block["board_phase_stats"] = board_phase_stats

    cache = {
        "hit": cache_hit,
        "layer": getattr(analysis_obj, "_cache_layer", "none"),
        "key": f"{game_id}_{detected_color}_d{depth}{_cache_policy(depth)}",
    }

    report_text = report or ""
    # 2.4: one reason string feeds both `llm.reason` (legacy) and `pipeline`
    # (new), so an offline ETL run can never be labelled as a failed analysis.
    llm_reason = "ok" if llm_ok else ("llm_disabled" if not use_llm else "all_providers_failed")
    if llm_ok and format_violations:
        llm_reason = "format_warning"
    response = {
        "schema_version": SCHEMA_VERSION,
        "game_id": game_id,
        # Names/ratings were already parsed from the PGN but never published;
        # without them the LLM cannot attribute a flag to a player.
        "game": _game_block(game_info, game_id),
        "username": username,
        "color": detected_color,
        "mode": mode,
        "depth": depth,
        "status": status,
        # 2.4: explicit decomposition; `status` stays unchanged for 1.2 consumers.
        "pipeline": pipeline_block(
            status=status,
            partial=bool(unanalyzed),
            llm_reason=llm_reason,
            report_source=source_label,
        ),
        "partial": bool(unanalyzed),
        "errors": errors,
        "unanalyzed_plies": unanalyzed,
        "timings": timings,
        "engine": _engine_block(
            depth,
            analysis.get("engine_hash_mb")
            or (None if cache_hit else engine_client.get_current_hash()),
        ),
        "cache": cache,
        "analysis": analysis_block,
        "flagged_moves": flagged,
        **({"repertoire_match": repertoire_match} if repertoire_match else {}),
        **({"repertoire_book_moves": book_flagged} if book_flagged else {}),
        **({"comeback_turning_points": comeback_points} if comeback_points else {}),
        "patterns": patterns,
        "patterns_meta": patterns_meta,
        "unclassified": unclassified,
        "llm": {
            "status": "ok" if llm_ok else "degraded",
            "provider": report_source,
            "degraded": not llm_ok,
            "reason": llm_reason,
            "attempts": _llm_attempts(cascade_log),
            "configured_providers": llm_status.get("total_configured", 0),
            "timeout_s": round(llm_timeout, 3),
            "tokens": tokens,
            "output_diagnostics": {
                "output_tokens": tokens.get("output", 0),
                "reasoning_tokens": tokens.get("reasoning", 0),
                "report_chars": len(report_text),
                "output_tokens_per_char": round(
                    tokens.get("output", 0) / max(1, len(report_text)), 2
                ),
            },
            "cost_usd": _cost_total(cascade_log),
            **(
                {"format_valid": not format_violations, "format_violations": format_violations}
                if llm_ok
                else {}
            ),
            "narrative_identity": narrative_identity,
            "narrative_vector": narrative_vector_summary,
            "narrative_pipeline": {
                "depth": narrative_depth,
                **({"blueprint_version": NARRATIVE_DEEP_VERSION} if deep_v2 else {}),
                "draft_profile": draft_selection.get("profile", ""),
                "draft_provider": draft_selection.get("provider", ""),
                "draft_model": draft_selection.get("model", ""),
                "editor_provider": editor_selection.get("provider", ""),
                "editor_model": editor_selection.get("model", ""),
                "stages": (pipeline_result or {}).get("stages", []),
                "editor_skipped": bool((pipeline_result or {}).get("editor_skipped", False)),
                "editor_skip_reason": (pipeline_result or {}).get("editor_skip_reason"),
                "editor_gate_violations": (pipeline_result or {}).get("editor_gate_violations", []),
                **({"claim_audit": claim_audit} if claim_audit is not None else {}),
                **({"claim_audit_attempts": claim_audit_attempts} if claim_audit_attempts else {}),
            },
        },
        "report": report_text,
        "report_meta": {
            "source": source_label,
            "format": "markdown",
            "chars": len(report_text),
            "full_chars": len(report_text),
            "truncated": _report_truncated(report_text),
        },
        # Legacy alias kept for one release (K7).
        "cascade_log": cascade_log,
        "flags": {
            "cloud_eval": "off_by_default",
            "bfs_scope": "blunder+mistake+inaccuracy",
        },
    }

    # FIX-017: compact is the default; schema 1.2 is opt-in as "detailed".
    if output_format in ("compact", "both"):
        from lichess_analyzer_mcp.services.compact_serializer import (
            to_compact_v2,
            validate_compact,
        )
        from lichess_analyzer_mcp.services.insight_cards import (
            build_insight_cards,
            render_insight_section,
        )

        # SNR (3.0): the compact payload no longer duplicates the report text.
        # The structured fields are the source; the markdown report lives in
        # detailed and cards are reproducible from compact 3.0 fields alone.
        compact = to_compact_v2(
            response,
            game_meta=game_info,
            moves=moves,
            pv_unavailable=pv_unavailable,
            include_report=False,
        )
        validate_compact(compact)

        # I1/I4/I5: report-only Insight cards over compact 3.0. Appended to the
        # detailed report only; compact stays lean and self-contained.
        moves_n = analysis_block.get("moves_analyzed")
        insights = build_insight_cards(
            compact, moves_analyzed=moves_n if isinstance(moves_n, int) else None
        )
        long_section = render_insight_section(insights)
        if long_section:
            resp = cast(dict[str, Any], response)
            report_value = resp.get("report")
            base_report = report_value.rstrip() if isinstance(report_value, str) else ""
            new_report = f"{base_report}\n\n{long_section}" if base_report else long_section
            resp["report"] = new_report
            meta = resp.get("report_meta")
            if isinstance(meta, dict):
                meta["chars"] = len(new_report)
                meta["full_chars"] = len(new_report)
        if output_format == "compact":
            return compact
        return {"compact": compact, "detailed": response}
    return response


@app.tool("lichess_coaching_single_game")
@auditable
async def lichess_coaching_single_game(
    game_id: str,
    username: str = "",
    color: str = "",
    depth: int = 0,
    mode: str = "fast",
    output_format: str = "compact",
    use_llm: bool = True,
    ctx=None,
    narrative_depth: str = DEFAULT_NARRATIVE_DEPTH,
    narrative_provider: str = "",
    narrative_model: str = "",
    narrative_editor_provider: str = "",
    narrative_editor_model: str = "",
    narrative_include_history: bool = True,
):
    """Deep coaching report for a single game.

    Fetches PGN, runs Stockfish analysis, detects single-game patterns,
    and generates an LLM coaching report. Depth 0 = auto (14).

    The detailed response follows contract v1.2 (see
    docs/PLAN_SINGLE_GAME_CALIBRATION_2026-11-07.md): every stage reports
    time, every flagged move carries an explanation or an explicit
    `explanation_source="none"`, and an unmeasured move never looks like a
    perfect one (`cp_loss=null`, `analyzed=false`).

    Auto-detects player color from username via game metadata or PGN headers.
    If username is provided and the player cannot be found, an explicit `color`
    is used; with neither, the call fails with `COLOR_UNDETECTED`. `color`
    accepts only `white` or `black` — `both` is a CLI mode, not a colour, and
    is rejected with `INVALID_COLOR` (D6a).

    Falls back to MCP sampling (IDE's current LLM) when external API providers
    are unavailable.

    Args:
        game_id: Lichess game ID (8 chars)
        username: Lichess username (auto-detects color — recommended)
        color: 'white' or 'black'; fallback when no username or detection fails
        depth: Stockfish analysis depth (8-24, 0=auto)
        mode: Budget profile — 'fast' (60 s hard deadline) or 'deep' (120 s)
        output_format: 'compact' (schema 2.5, default), 'detailed' (contract
            v1.2) or 'both' -> {"compact": ..., "detailed": ...}.
            'full' is a deprecated alias for 'detailed'.
        use_llm: False skips every LLM provider (deterministic report only)
    """
    call_started = time.perf_counter()
    mode = mode if mode in BUDGETS else "fast"
    budget_cfg = budget_for_mode(mode)

    if depth == 0:
        depth = DEPTH_DEFAULTS["standard"]["single_game"]
    depth = max(
        DEPTH_DEFAULTS["limits"]["min"],
        min(DEPTH_DEFAULTS["limits"]["max_single_game"], depth),
    )

    deadline_s = float(budget_cfg["total_s"])

    requested_color = (color or "").strip().lower()
    resolved_color = requested_color if requested_color in VALID_COLORS else ""

    try:
        output_format = _normalize_format(output_format)
        data = collect_single_game(
            game_id,
            color,
            depth,
            username=username,
            deadline_s=deadline_s,
            mode=mode,
            include_obj=True,
        )
        analysis_obj = data.get("analysis_obj")
        if analysis_obj is None:
            raise ValueError("analysis produced no moves")
        return await build_response(
            game_id=game_id,
            username=username,
            detected_color=data["color"],
            depth=depth,
            mode=mode,
            deadline_s=deadline_s,
            call_started=call_started,
            analysis_obj=analysis_obj,
            pgn=str(data.get("pgn") or ""),
            io_s=float(data.get("timings", {}).get("io_s", 0.0)),
            use_llm=use_llm,
            ctx=ctx,
            output_format=output_format,
            narrative_depth=narrative_depth,
            narrative_provider=narrative_provider,
            narrative_model=narrative_model,
            narrative_editor_provider=narrative_editor_provider,
            narrative_editor_model=narrative_editor_model,
            narrative_include_history=narrative_include_history,
        )
    except Exception as e:
        log.exception("coaching single game error | game=%s", game_id)
        return {
            "schema_version": SCHEMA_VERSION,
            "game_id": game_id,
            "username": username,
            "color": resolved_color,
            "mode": mode,
            "depth": depth,
            "status": "error",
            "partial": False,
            "errors": [{"code": getattr(e, "code", "PIPELINE_ERROR"), "message": str(e)}],
            "unanalyzed_plies": [],
            "timings": {
                "io_s": 0.0,
                "engine_s": 0.0,
                "llm_s": 0.0,
                "overhead_s": round(time.perf_counter() - call_started, 3),
                "total_s": round(time.perf_counter() - call_started, 3),
                "deadline_s": deadline_s,
                "budget_used": None,
                "engine_calls": 0,
                "engine_timeouts": 0,
                "engine_retries": 0,
                "cache_hit": False,
                # D28: the pipeline never reached the LLM stage.
                "llm_skipped": True,
                "llm_skip_reason": "pipeline_error",
            },
            "engine": _engine_block(depth, None),
            "cache": {"hit": False, "layer": "none", "key": None},
            "analysis": {
                "acpl": None,
                "accuracy": None,
                "moves_analyzed": 0,
                "player_moves_total": 0,
                "game_plies_total": None,
                "opponent_moves_total": None,
                "moves_total": 0,
                "evaluation_errors": 0,
                "phase_stats": {},
            },
            "flagged_moves": [],
            "report": "",
            "report_meta": {
                "source": "none",
                "format": "markdown",
                "chars": 0,
                "full_chars": 0,
                "truncated": False,
            },
            "patterns": [],
            "patterns_meta": {
                "scope": "single_game",
                "cross_game_suppressed": True,
                "reason": "Pipeline failed before pattern detection.",
                "detector_version": DETECTOR_VERSION,
                "coverage": {"flagged": 0, "matched": 0, "unclassified": 0},
            },
            "unclassified": [],
            "llm": {
                "status": "degraded",
                "provider": "none",
                "degraded": True,
                "reason": "pipeline_error",
                "attempts": [],
                "configured_providers": get_llm_status().get("total_configured", 0),
                "timeout_s": 0.0,
                "tokens": {"input": 0, "output": 0},
            },
            "cascade_log": [],
            "error": str(e),
        }
