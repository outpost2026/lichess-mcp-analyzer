"""Compact single-game JSON (schema 2.7) - pure serialization, no IO.

The full contract v1.2 payload exists for debugging and cross-game work. For
LLM consumption only a small, lossless-for-coaching subset is needed: game
metadata, summary, flagged moves, patterns, short PVs and FENs for the
expensive moments.

Design rules (handoff lichess_fix_v2):
  R1 derive, don't store   — win_prob / check / explanation are dropped
  R2 one source of truth   — flags[] is authoritative, report is a summary
  R3 count, don't enumerate — no legal-move lists
  R4 PV capped at 3 moves
  R5 instrumentation out   — timings, cache, engine policy not emitted
  R6 no empty arrays       — patterns only at top level
  R7 FEN only above 100 cp
  R8 no null noise         — optional keys omitted when empty

v3 additions (handoff lichess_fix_v3):
  - eval_before/eval_after for cp > 200 or blunder/mistake (FIX-015)
  - username in the game block when known (FIX-020)
  - patterns per flag (CAND-E) and consecutive-error clusters (CAND-F)
  - pv_unavailable[ply] = reason when a blunder/mistake has no PV (FIX-014)

2.1 additions (P0-7 / P0-8):
  - flags[].pstatus = "matched" | "unclassified"; an unclassified flag always
    carries `why` (the measured reason no pattern covers it, never a guessed
    mechanism — D4 keeps new patterns out until the taxonomy is calibrated).
  - patterns_meta is mandatory, so an empty `patterns` list always has a reason.
  - patterns_meta.coverage = {flagged, matched, unclassified}.
  - phase_method = which phase source the detectors used (P0-3).
  - top-level `unclassified` = the discovery feed: critical moments no pattern
    explains, ordered by ply. Omitted only when empty.
  - summary.phases is grouped by `effective_phase` (the phase the detectors
    used), not by the raw ply segment; the detailed payload publishes
    `segment_stats` and `chess_phase_stats` next to it (P1).

2.2 additions (D29-D34, additive over 2.1; `single_game_v2_compact.json`
stays the frozen 2.1 snapshot):
  - flags[].game_impact is mandatory (nullable): the label that separates a
    thrown-away win from a missed mate (D29).
  - flags[].mate_missed / mate_via: the best line mates for the mover and the
    played move does not (D31). `for` already means "the mover mates after the
    played move", so no `for_missed` value exists. 2.3 did not actually emit
    `mate_after` — fixed additively in 2.4.
  - top-level pv_played / pv_played_unavailable: the engine continuation after
    the played move, from the same multipv search (D32). It is a line, not the
    opponent's actual reply.
  - clusters[].plies: which plies the run contains, so an LLM does not have to
    cross-reference flags[] (D32).
  - summary.acc_warning: `contains_mate_level_outlier` when a linear accuracy
    score would hide a mate-level swing (D33).

2.3 additions (P0-4, additive over 2.2; `single_game_v2_compact_2.2.json`
stays the frozen 2.2 snapshot):
  - patterns[].support = measured share of flagged moves covered by that
    pattern (`flagged_moves_in_game` basis), null when no move was measured.
  - confidence_dims = one payload-level explanation of the three confidence
    dimensions: `conf` is the ordinal detection strength, support is measured,
    behavioral confidence is null because no mechanism calibration exists.

2.4 additions (LLM-input clarity; `single_game_v2_compact_2.3.json` stays the
frozen 2.3 snapshot):
  - flags[].mate_after = direction of a `*_to_mate` impact (`for` = mover mates,
    `against` = mover is mated). 2.3 documented this key but never emitted it,
    so an LLM could not tell who was mated.
  - pipeline = analysis completeness vs coaching source vs llm_requested,
    derived by the shared `services/pipeline_status` module. `status=degraded`
    with `use_llm=false` is offline ETL, not a failed analysis.

2.5 changes (handoff 2026-11-17; `single_game_v2_compact_2.4.json` frozen):
  - REMOVED the deprecated `eval_before`/`eval_after` aliases; the POV-named
    `eval_before_mover_cp`/`eval_after_mover_cp` are now the only eval keys.
    The validator still accepts 2.4 payloads with the aliases.
  - `summary.acc_warning` may be `contains_mate_level_outlier`,
    `contains_blunder` or `contains_mistake` (P1-1).

2.6 changes (calibration wave 1, 2026-11-17; 2.5 frozen):
  - flags[].bcp = the D12 best-eval anchor; the non-anchor
    `eval_before_mover_cp` is gone, so `cp == bcp - eval_after_mover_cp`
    is directly checkable (C-1).
  - patterns[].nm / mit = short pattern name and actionable mitigation,
    full versions stay in detailed (C-2).

2.7 changes (handoff 2.7 wave 1; `single_game_v2_compact_2.6.json` frozen):
  - `summary.src` names the exact engine policy (C-3).
  - `flags[].alts` = searched rank 2/3 SANs for played rank >= 3 (§4.10/4.11):
    no new engine call, no invented PV; the played move's own line is still
    unavailable when it fell outside multipv.
  - top-level `piece_reads` = forcing pieces actually named in measured PVs,
    capped at the two highest-cp flags (§4.1).
  - `pv_played_unavailable` gains `rank_unknown` and is emitted for every
    flag with an unmeasured/out-of-window rank (§4.9 / N-2).

Null policy (FIX-016), documented in the schema as well:
  - `rank: null`  -> rank was not measured (engine timeout), never 0 or 1.
  - `motif`        -> omitted when the move has no tactical motif; a motif is
                      always a string when present.
  - eval fields    -> omitted when the flag is outside the FIX-015 window or
                      the evaluation was not measured.
  - `acpl` / phase ACPL -> null when the phase had no measured move.

Nothing here invents data: unavailable values are emitted as `null` (and the
schema explicitly allows it) or the key is omitted.
"""

from __future__ import annotations

import json
import re
from typing import Any

from lichess_analyzer_mcp.models.pattern import (
    PATTERN_STATUSES,
    PATTERN_STATUS_MATCHED,
    PATTERN_STATUS_UNCLASSIFIED,
    UNCLASSIFIED_NOT_CLASSIFIED,
    UNCLASSIFIED_REASONS,
)
from lichess_analyzer_mcp.services.confidence_dims import (
    BEHAVIORAL_REASON_NOT_CALIBRATED,
    CONFIDENCE_KIND_DETECTION,
    SUPPORT_BASIS_SINGLE_GAME,
    dimensions_block,
)
from lichess_analyzer_mcp.services.eval_consistency import cp_loss_reconstructs
from lichess_analyzer_mcp.services.pipeline_status import pipeline_block
from lichess_analyzer_mcp.services.piece_reads import reads_for_flag
from lichess_analyzer_mcp.services.color_contract import normalize_color
from lichess_analyzer_mcp.services.game_impact import (
    GAME_IMPACT_VALUES,
    PV_PLAYED_UNAVAILABLE_REASONS,
    game_impact,
    mate_missed,
    pv_played,
)

SCHEMA_V = "3.0"
# Older payloads are still read by the dependency-free validator; the current
# JSON Schema file describes 3.0 (2.9/2.8/2.7/2.6 stay frozen).
SUPPORTED_VERSIONS = ("2.6", "2.7", "2.8", "2.9", "3.0")
_V28_PLUS = ("2.8", "2.9", "3.0")
_V29_PLUS = ("2.9", "3.0")

# 2.6/C-2: a pattern ID alone is not coaching signal. Stable short labels,
# mirrored from the detailed pattern library (full name/mitigation stay there).
_PATTERN_SHORT_NAMES = {
    "A": "anonymous_effect",
    "B": "automatic_grab",
    "C": "attention_tunneling",
    "G": "color_modulator",
    "I": "bait_trap",
    "I2": "gift_exploitation",
    "J": "check_block",
    "N": "xray_pin_violation",
    "O": "stagnation_panic",
    "P": "visual_misrecognition",
    "Q": "active_defense",
    "Q1": "desperate_gambit",
    "Q2": "win_despite_blunder",
    "R": "endgame_relaxation",
    "S": "capture_aversion",
    "T": "tactical_shaped_error",
    "U": "unseen_threat",
    "V": "wrong_check_response",
}
_PATTERN_SHORT_MITIGATIONS = {
    "U": "Zkontroluj hrozby pred tichym tahem",
    "V": "V sachu vyber obranu podle motoru",
    "C": "U 3+ chyb udelaj pauzu",
    "B": "Pred braním zkontroluj protihru",
    "J": "V sachu nejdriv kralske tahy",
    "R": "V koncovce zkontroluj protihru",
    "T": "Over dopad taktického tahu",
}


def _short_pattern_name(pid: str, full_name: str) -> str:
    if pid in _PATTERN_SHORT_NAMES:
        return _PATTERN_SHORT_NAMES[pid]
    slug = re.sub(r"[^a-z0-9]+", "_", (full_name or pid).lower()).strip("_")
    return slug[:24] or pid


def _short_mitigation(pid: str, text: str) -> str:
    if pid in _PATTERN_SHORT_MITIGATIONS:
        return _PATTERN_SHORT_MITIGATIONS[pid]
    clean = " ".join((text or "").split())
    if not clean:
        return "Prozkoumej engine radu pro tento tah"
    if len(clean) <= 50:
        return clean
    cut = clean[:50].rsplit(" ", 1)[0]
    return cut or clean[:50]


MAX_REPORT_CHARS = 900
FEN_CP_THRESHOLD = 100
EVAL_CP_THRESHOLD = 200
ACCURACY_WARNINGS = (
    "contains_mate_level_outlier",
    "contains_blunder",
    "contains_mistake",
)
PV_UNAVAILABLE_REASONS = (
    "engine_timeout",
    "engine_error",
    "no_engine_lines",
    "engine_lines_empty",
    "retry_budget_exhausted",
    "no_fen",
)

_PHASES = ("opening", "middlegame", "endgame")
_CLASSES = ("blunder", "mistake", "inaccuracy")
_SEVERITIES = ("low", "medium", "high", "critical")
_RESULTS = ("1-0", "0-1", "1/2-1/2", "*")


def _cp(value) -> float | int | None:
    if not isinstance(value, (int, float)):
        return None
    return int(value) if float(value).is_integer() else round(float(value), 1)


def _summary_src(analysis: dict) -> str:
    """2.7: compact label of the exact engine policy from detailed provenance."""
    sources = (analysis.get("eval_provenance") or {}).get("eval_source") or {}
    key = next(iter(sources), "")
    if not key:
        return "unknown"
    label = str(key).removeprefix("stockfish_").replace("n150000", "n150k")
    label = re.sub(r"^(d\d+)_", r"\1", label)
    return re.sub(r"_cache_run_[0-9a-f]+$", "_cache", label)


def _severity(conf: float | None, declared: str | None) -> str:
    if declared in _SEVERITIES:
        return declared
    # Deterministic mapping used only when the detector omitted the field.
    c = conf if isinstance(conf, (int, float)) else 0.0
    if c >= 0.75:
        return "critical"
    if c >= 0.5:
        return "high"
    if c >= 0.25:
        return "medium"
    return "low"


def _opening(meta: dict) -> str:
    name = (meta.get("opening") or "").strip()
    eco = (meta.get("opening_eco") or "").strip()
    if eco and name:
        return f"{eco} {name}"
    return name or eco


def _phase(stats: dict, phase: str) -> list:
    entry = stats.get(phase) or {}
    acpl = entry.get("acpl")
    flagged = entry.get("flagged", entry.get("errors", 0))
    raw_move_count = entry.get("move_count")
    move_count = (
        int(raw_move_count)
        if isinstance(raw_move_count, int)
        and not isinstance(raw_move_count, bool)
        and raw_move_count >= 0
        else 0
    )
    return [
        acpl if isinstance(acpl, (int, float)) else None,
        int(flagged or 0),
        move_count,
    ]


def _fen_by_ply(moves: list[dict] | None) -> dict[int, str]:
    if not moves:
        return {}
    return {int(m["ply"]): m.get("fen", "") for m in moves if m.get("ply") and m.get("fen")}


def _flag(
    flag: dict,
    fens: dict[int, str],
    cover: dict[int, list[str]] | None = None,
) -> dict:
    ply = int(flag.get("ply") or 0)
    cp = _cp(flag.get("cp_loss"))
    rank = int(flag["played_rank"]) if int(flag.get("played_rank") or 0) >= 1 else None
    out = {
        "ply": ply,
        "move": flag.get("san") or "",
        "class": flag.get("classification"),
        "cp": cp,
        "best": flag.get("best_move_san") or "",
    }
    # ISSUE-6: opponent's immediately preceding SAN (omitted for first move /
    # legacy cache), and clock context when measured (never invented).
    prev_move = flag.get("prev_move")
    if isinstance(prev_move, str) and prev_move:
        out["prev_move"] = prev_move
    for clock_key in ("time_spent_s", "clock_remaining_s"):
        clock_value = flag.get(clock_key)
        if isinstance(clock_value, (int, float)) and not isinstance(clock_value, bool):
            out[clock_key] = round(float(clock_value), 1)
    wp_loss = flag.get("wp_loss")
    if isinstance(wp_loss, (int, float)) and not isinstance(wp_loss, bool):
        if 0.0 <= float(wp_loss) <= 1.0:
            out["wp_loss"] = round(float(wp_loss), 4)
    board_phase_value = flag.get("board_phase")
    if board_phase_value in ("opening", "middlegame", "endgame"):
        out["board_phase"] = board_phase_value
    # FIX-016: null means "not measured", never zero and never a guess.
    # 3.0 R8: omit the key when not measured; 2.x keep mandatory null.
    if SCHEMA_V != "3.0" or rank is not None:
        out["rank"] = rank
    # D29/2.2: the label that separates "threw the win away" from "missed the
    # mate". Derived from the mover-POV evals, so a legacy payload without the
    # field still gets it. Null = the evals were not measured.
    impact, _mate_after = game_impact(
        flag.get("eval_before_mover_cp", flag.get("eval_before")),
        flag.get("eval_after_mover_cp", flag.get("eval_after")),
    )
    out["game_impact"] = impact
    # 2.4: `{winning,equal,losing}_to_mate` is ambiguous without the direction.
    # Prefer the detailed flag's measured value; fall back to the same pure
    # classifier for legacy payloads that predate the field.
    # 3.0 R8: mate_after exists exactly for a `*_to_mate` transition; omit null.
    mate_after = flag.get("mate_after") or _mate_after
    if SCHEMA_V != "3.0" or mate_after is not None:
        out["mate_after"] = mate_after
    # 2.6/C-1: publish the D12 anchor `bcp` instead of the non-anchor
    # `eval_before_mover_cp`. `cp = bcp - eval_after_mover_cp` is then
    # arithmetically checkable by the LLM; a legacy payload without an anchor
    # keeps the old pair so no measured value is silently dropped.
    bcp = _cp(flag.get("best_eval_mover_cp", flag.get("best_eval")))
    out["bcp"] = bcp
    if isinstance(cp, (int, float)) and (
        cp > EVAL_CP_THRESHOLD or out["class"] in ("blunder", "mistake")
    ):
        eval_after = _cp(flag.get("eval_after_mover_cp", flag.get("eval_after")))
        if bcp is not None and eval_after is not None and cp_loss_reconstructs(bcp, eval_after, cp):
            # 2.6: the anchor is the only published "before" value. A legacy
            # payload without an anchor keeps `bcp: null`; its raw pair stays
            # available in detailed 1.2 instead of being guessed here.
            out["eval_after_mover_cp"] = eval_after
    # 2.7/Wave 1: alternatives the engine actually searched (ranks 2/3).
    # No new engine call and no invented SAN: a rank-4 played move has no PV
    # of its own, so these lines are the only measured "what was better".
    if int(flag.get("played_rank") or 0) >= 4:
        alts = [
            str(line["san"])
            for line in (flag.get("engine_lines") or [])
            if line.get("rank") in (2, 3) and line.get("san")
        ][:1]  # size budget: one best alternative is enough to explain the loss
        if alts:
            out["alts"] = alts
    # FIX-016: a genuinely absent motif is omitted; present motifs stay strings.
    motif = flag.get("motif")
    if motif:
        out["motif"] = motif
    # FIX-027: a blunder whose best line is a forced mate must not read as
    # "eval unknown". Only blunders carry the field (compact size budget).
    if out["class"] == "blunder":
        lines = flag.get("engine_lines") or []
        best_line = min(lines, key=lambda line: line.get("rank") or 99) if lines else {}
        mate_in = best_line.get("mate_in")
        if isinstance(mate_in, int) and mate_in != 0:
            out["mate_in"] = mate_in
    # D31/2.2: the best line mates for the mover and the played move does not.
    # `cp_loss` measures the distance to the mate, so without this key the
    # single most instructive blunder reads as a plain 9027 cp swing.
    missed_in, missed_via = mate_missed(flag)
    if missed_in:
        out["mate_missed"] = int(missed_in)
        if missed_via:
            out["mate_via"] = missed_via
    # CAND-E: which behavioural patterns this single mistake feeds.
    if cover and ply in cover:
        out["patterns"] = cover[ply]
    # P0-7: every flag is either covered by a pattern (`patterns` present) or
    # explains itself (`why` present). 3.0 drops the redundant `pstatus` key.
    status = flag.get("pattern_status")
    why = flag.get("unclassified_reason")
    if status not in PATTERN_STATUSES:
        status = PATTERN_STATUS_MATCHED if (cover and ply in cover) else PATTERN_STATUS_UNCLASSIFIED
        why = None
    if status == PATTERN_STATUS_UNCLASSIFIED:
        # A payload that predates P0-7 is reported as `not_classified`; the
        # serializer never invents a mechanism it cannot measure.
        out["why"] = why or UNCLASSIFIED_NOT_CLASSIFIED
    return out


def _clusters(flags: list[dict], min_count: int = 3) -> list[dict]:
    """CAND-F: consecutive flagged moves (same side, every second ply)."""
    out: list[dict] = []
    run: list[dict] = []
    for flag in flags:
        if not isinstance(flag.get("cp"), (int, float)):
            continue
        if run and int(flag["ply"]) == int(run[-1]["ply"]) + 2:
            run.append(flag)
            continue
        if len(run) >= min_count:
            out.append(_cluster(run))
        run = [flag]
    if len(run) >= min_count:
        out.append(_cluster(run))
    return out


def _cluster(run: list[dict]) -> dict:
    plies = [int(flag["ply"]) for flag in run]
    return {
        "from": plies[0],
        "to": plies[-1],
        "count": len(run),
        "total_cp": _cp(sum(flag["cp"] for flag in run)),
        # 2.2/D32: the plies themselves, so the narrator does not have to
        # cross-reference flags[] to find out which moves the run contains.
        "plies": plies,
    }


# 2.9: every mate transition is decisive, including winning_to_mate and
# losing_to_mate (the 3.LLM handoff showed both were silently dropped).
_DECISIVE_IMPACTS = {
    "winning_to_losing",
    "equal_to_losing",
    "equal_to_mate",
    "winning_to_mate",
    "losing_to_mate",
}
MOMENTUM_CP = 500
DECISIVE_CP = 250
DECISIVE_WP_LOSS = 0.15


def _is_momentum_flag(flag: dict) -> bool:
    """3.0 flag predicate: winning_to_winning swing worth narrating."""
    if flag.get("game_impact") != "winning_to_winning":
        return False
    mate_missed_value = flag.get("mate_missed")
    cp_value = flag.get("cp")
    return (
        isinstance(mate_missed_value, int)
        and not isinstance(mate_missed_value, bool)
        and mate_missed_value > 0
    ) or (
        isinstance(cp_value, (int, float))
        and not isinstance(cp_value, bool)
        and cp_value > MOMENTUM_CP
    )


def _is_decisive_flag(flag: dict) -> bool:
    """3.0 flag predicate: state transition or big error outside winning_to_winning.

    Non-winning_to_winning errors qualify by cp_loss >= 250 OR wp_loss >= 0.15;
    this catches major blunders even when the eval was already losing (e.g.
    losing_to_losing Qxe5) without duplicating winning_to_winning momentum
    swings/missed mates.
    """
    impact = str(flag.get("game_impact") or "")
    if impact in _DECISIVE_IMPACTS:
        return True
    if impact == "winning_to_winning":
        return False
    cp_value = flag.get("cp")
    wp_value = flag.get("wp_loss")
    return (
        isinstance(cp_value, (int, float))
        and not isinstance(cp_value, bool)
        and cp_value >= DECISIVE_CP
    ) or (
        isinstance(wp_value, (int, float))
        and not isinstance(wp_value, bool)
        and wp_value >= DECISIVE_WP_LOSS
    )


def _decisive_moves(flags: list[dict]) -> list[dict]:
    """2.8: moves that left winning/equal, ranked by size (REVIEW-CROSS).

    The deterministic report already ranks these ahead of a larger `cp` that
    stayed winning; the payload must carry the same verdict as structured data.
    """
    out = [
        {
            "ply": int(flag["ply"]),
            "move": flag["move"],
            "cp": _cp(flag.get("cp")),
            "game_impact": flag["game_impact"],
            "mate_missed": flag.get("mate_missed"),
            "mate_via": flag.get("mate_via"),
            "best": flag.get("best") or "",
        }
        for flag in flags
        if flag.get("game_impact") in _DECISIVE_IMPACTS
    ]
    out.sort(key=lambda row: -(row["cp"] if row["cp"] is not None else 0))
    return out


def _momentum_moves(flags: list[dict]) -> list[dict]:
    """2.9: winning-to-winning swings that still deserve a narrative slot."""
    out = [
        {
            "ply": int(flag["ply"]),
            "move": flag["move"],
            "cp": _cp(flag.get("cp")),
            "game_impact": flag["game_impact"],
            "mate_missed": flag.get("mate_missed"),
            "mate_via": flag.get("mate_via"),
            "best": flag.get("best") or "",
        }
        for flag in flags
        if flag.get("game_impact") == "winning_to_winning"
        and (
            (isinstance(flag.get("mate_missed"), int) and flag["mate_missed"] > 0)
            or (isinstance(flag.get("cp"), (int, float)) and flag["cp"] > MOMENTUM_CP)
        )
    ]
    out.sort(key=lambda row: -(row["cp"] if row["cp"] is not None else 0))
    return out


_CONFIDENCE_DIMS_3 = (
    "published_kind",
    "behavioral_confidence",
    "behavioral_confidence_reason",
    "n_patterns",
)


def _compact_confidence_dims(n_patterns: int) -> dict:
    block = dimensions_block(n_patterns)
    if SCHEMA_V in ("2.8", "2.9"):
        return block
    return {key: block[key] for key in _CONFIDENCE_DIMS_3}


def _precision_block() -> dict:
    """2.8: honest placeholder. No labeled outcome data => no invented number."""
    return {"opening": None, "middlegame": None, "endgame": None, "basis": "not_calibrated"}


def _pv(flag: dict) -> list[str]:
    lines = flag.get("engine_lines") or []
    ranked = sorted(lines, key=lambda line: line.get("rank") or 99)
    if not ranked:
        return []
    return [san for san in (ranked[0].get("pv") or [])[:3] if san]


_PIECE_READ_LEAN_KEYS = ("sq", "pc", "th", "semantic")


def _compact_piece_reads(reads: list[dict]) -> list[dict]:
    """3.0 lean read shape: drop constants/derived/unused fields.

    `pc` is a FEN piece symbol (case = side), `th` is the SAN (target/capture/
    check), `semantic` separates threat vs recapture vs check. The constant
    `role=monster`, derived `side`/`kind` and `target`/`victim` stay in
    detailed/game_full/timeline payloads (2.x compact keeps the full shape).
    """
    if SCHEMA_V != "3.0":
        return reads
    return [{key: read[key] for key in _PIECE_READ_LEAN_KEYS if key in read} for read in reads]


def _clip_report(text: str, limit: int = MAX_REPORT_CHARS) -> str | None:
    """Clip at the last sentence/paragraph boundary inside the limit.

    The deterministic report starts with a ~250-char disclaimer that the
    pipeline never called an LLM. In compact JSON that fact already lives in
    `llm.status`, so the preamble is dropped and the budget goes to the actual
    coaching content instead.
    """
    text = (text or "").strip()
    if not text:
        return None
    first_section = text.find("\n## ")
    if text.startswith("# ") and first_section > 0:
        preamble = text[:first_section].lower()
        if "deterministick" in preamble:
            text = text[first_section + 1 :]
    if len(text) <= limit:
        return text
    window = text[:limit]
    cuts = [window.rfind(sep) for sep in (". ", ".\n", "\n\n")]
    cut = max(cuts)
    if cut >= limit // 3:
        return window[: cut + 1].rstrip()
    return None  # no safe boundary — omit rather than emit broken text


def _llm(block: dict | None) -> dict | None:
    if not block:
        return None
    provider = block.get("provider") or "unknown"
    status = block.get("status")
    reason = block.get("reason")
    if status == "failed" or reason == "all_providers_failed":
        # A genuine cascade failure stays failed (existing contract/test).
        status = "failed"
    elif provider == "deterministic" or status == "degraded":
        # Review 2026-11-18: `llm_disabled` / offline ETL is NOT a failed game
        # analysis. The 2.4 notes and services/pipeline_status.py define it
        # as `degraded`; distinguish it from all_providers_failed above.
        status = "degraded"
    if status not in ("ok", "degraded", "failed"):
        status = "failed"
    out = {"status": status, "provider": provider}
    if reason and reason != "ok":
        out["reason"] = reason
    return out


def _phase_method(moves: list[dict] | None) -> str:
    """Which phase source the detectors used (P0-3) — never guessed."""
    values = {
        m.get("phase_method")
        for m in (moves or [])
        if isinstance(m, dict) and m.get("phase_method")
    }
    if not values:
        return "ply_segment"
    if len(values) == 1:
        return str(next(iter(values)))
    return "mixed"


def _compact_quality(quality: Any) -> dict[str, Any] | None:
    """3.0 additive quality profile from detailed `analysis.quality`."""
    if not isinstance(quality, dict):
        return None
    out: dict[str, Any] = {}
    for side in ("player", "opponent"):
        side_block = quality.get(side)
        if isinstance(side_block, dict):
            out[side] = dict(side_block)
    return out or None


def _patterns_meta(full: dict, coverage: dict) -> dict:
    """P0-8: patterns_meta is mandatory, so an empty `patterns` list has a reason."""
    src = full.get("patterns_meta") or {}
    out: dict[str, Any]
    if SCHEMA_V == "3.0":
        # 3.0 calibration: compact is single-game by contract, so the constant
        # scope/cross_game_suppressed flags and long reason prose are dropped;
        # the short reason still states why patterns are empty/matched.
        if coverage["matched"] > 0:
            reason = "per-move evidence only; cross-game detectors suppressed"
        elif coverage["flagged"] > 0:
            reason = "no flagged move met a single-game pattern threshold; cross-game detectors suppressed"
        else:
            reason = "no flagged moves; cross-game detectors suppressed"
        out = {"reason": reason, "coverage": coverage}
    else:
        reason = (src.get("reason") or "").strip()
        if not reason:
            reason = (
                "No flagged move met a single-game pattern threshold; cross-game detectors suppressed (>=3 games)."
                if coverage["unclassified"]
                else "Single-game scope: per-move evidence only; cross-game detectors suppressed (>=3 games)."
            )
        out = {
            "scope": "single_game",
            "cross_game_suppressed": True,
            "reason": reason,
            "coverage": coverage,
        }
    detector_version = src.get("detector_version")
    if isinstance(detector_version, str) and detector_version:
        out["detector_version"] = detector_version
    return out


def to_compact_v2(
    full: dict,
    *,
    game_meta: dict | None = None,
    moves: list[dict] | None = None,
    pv_unavailable: dict[int | str, str] | None = None,
    include_report: bool = True,
) -> dict:
    """Serialize a contract v1.2 coaching payload to schema 2.7.

    Args:
        full: `lichess_coaching_single_game` response (schema 1.2).
        game_meta: `analysis["game"]` (GameSummary dict) — full payload does
            not carry it, so callers that have it should pass it.
        moves: optional `analysis["moves"]`; used for `fen_before` when the
            flagged move itself does not carry a FEN.
        pv_unavailable: optional `{ply: reason}` from `pv_recovery`. When a
            blunder/mistake still has no PV, the reason is published instead
            of silently omitting the key (FIX-014).
    """
    meta = game_meta or {}
    analysis = full.get("analysis") or {}
    fens = _fen_by_ply(moves)

    game = {
        "id": full.get("game_id") or meta.get("id") or "",
        "color": normalize_color(full.get("color") or meta.get("color")),
        "result": meta.get("result") if meta.get("result") in _RESULTS else "*",
        "opening": _opening(meta),
        "depth": int(full.get("depth") or 0),
    }
    if meta.get("time_control"):
        game["tc"] = meta["time_control"]
    # FIX-020: keeps compact JSONs groupable by player without the full payload.
    # Anonymous games (Lichess/PGN placeholder) must not look like a real player.
    username = (full.get("username") or meta.get("player_name") or "").strip()
    if username.lower() in ("anonymous", "?", "-"):
        username = ""
    if username:
        game["username"] = username
    date = (meta.get("date") or "").strip()
    if re.fullmatch(r"\d{4}\.\d{2}\.\d{2}", date):
        date = date.replace(".", "-")  # PGN style -> ISO-ish, stable for LLM
    # An unknown PGN date is "????.??.??" - never publish a placeholder.
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        game["date"] = date
    termination = meta.get("termination") or ""
    if not termination and isinstance(full.get("game"), dict):
        termination = full["game"].get("termination") or ""
    if isinstance(termination, str) and termination.strip():
        game["termination"] = termination.strip()
    # v3 gambit KB: lean matched-entry context (the gambit_ply book move is
    # excluded from active flags and scoring metrics; audit stays in detailed).
    from lichess_analyzer_mcp.services.gambit_matcher import compact_repertoire_match

    repertoire_match = compact_repertoire_match(full.get("repertoire_match"))
    if repertoire_match:
        game["repertoire_match"] = repertoire_match

    stats = analysis.get("phase_stats") or {}
    raw_moves_analyzed = analysis.get("moves_analyzed")
    moves_analyzed = (
        int(raw_moves_analyzed)
        if isinstance(raw_moves_analyzed, int) and not isinstance(raw_moves_analyzed, bool)
        else None
    )
    summary = {
        # 2.7/C-3: exact engine policy, not just "stockfish".
        "src": _summary_src(analysis),
        "acpl": analysis.get("acpl"),
        "acc": analysis.get("accuracy"),
        # 3.0: the measured move denominator so compact alone can build N-aware cards.
        "moves_analyzed": moves_analyzed,
        "phases": {phase: _phase(stats, phase) for phase in _PHASES},
    }
    # D64: calibrated Lichess win-percentage accuracy; the method must stay
    # visible in the payload so legacy internal_cp_linear rows are not mixed up.
    acc_method = analysis.get("accuracy_method")
    if isinstance(acc_method, str) and acc_method:
        summary["acc_method"] = acc_method
    # D33/2.2: a linear score hides a mate-level outlier; the warning travels
    # with the number it qualifies.
    acc_warning = analysis.get("accuracy_warning")
    if acc_warning in ACCURACY_WARNINGS:
        summary["acc_warning"] = acc_warning
    # ISSUE-3: additive mate-aware secondary ACPL/accuracy; raw acpl/acc stay
    # canonical for classification, warnings and existing consumers.
    for capped_key in ("acpl_capped", "accuracy_capped", "phases_capped"):
        if capped_key in analysis:
            summary[capped_key] = analysis[capped_key]

    patterns = []
    pattern_plies: dict[int, list[str]] = {}
    for pattern in full.get("patterns") or []:
        plies = sorted({int(e["ply"]) for e in pattern.get("evidence") or [] if e.get("ply")})
        pattern_id = pattern.get("pattern_id") or ""
        patterns.append(
            {
                "id": pattern_id,
                # 2.6/C-2: an ID alone is not coaching signal. Full name and
                # mitigation remain in detailed 1.2; these are bounded views.
                "nm": _short_pattern_name(pattern_id, str(pattern.get("pattern_name") or "")),
                "mit": _short_mitigation(pattern_id, str(pattern.get("mitigation") or "")),
                "conf": pattern.get("strength", pattern.get("confidence")),
                "freq": int(pattern.get("frequency") or 1),
                "sev": _severity(
                    pattern.get("strength", pattern.get("confidence")), pattern.get("severity")
                ),
                "plie": plies,
                # P0-4/2.3: measured coverage, not another name for `conf`.
                # The detailed payload publishes the basis and denominator;
                # a legacy payload without them gets null, never a guess.
                "support": pattern.get("evidence_support"),
            }
        )
        for ply in plies:
            if pattern_id:
                pattern_plies.setdefault(ply, []).append(pattern_id)

    flags = []
    pv: dict[str, list[str]] = {}
    missing_pv: list[tuple[str, str | None]] = []
    played_pv: dict[str, list[str]] = {}
    played_unavailable: dict[str, str] = {}
    piece_candidates: list[tuple[float, str, list[dict]]] = []
    for raw in sorted(full.get("flagged_moves") or [], key=lambda f: f.get("ply") or 0):
        if raw.get("classification") not in _CLASSES:
            continue
        flag = _flag(raw, fens, pattern_plies)
        flags.append(flag)
        ply_key = str(flag["ply"])
        line = _pv(raw)
        if line:
            pv[ply_key] = line
        elif flag["class"] in ("blunder", "mistake"):
            missing_pv.append((ply_key, raw.get("pv_error")))
        # D32: the engine continuation after the played move. Same policy as
        # pv_unavailable: only blunders/mistakes pay for an explicit reason.
        continuation, played_reason = pv_played(raw)
        rank = raw.get("played_rank")
        if rank in (None, 0, ""):
            # 2.7/§4.9: engine never measured a rank (timeout / legacy cache).
            # 3.0: `flags[].rank = null` already says this; do not repeat the
            # same fact as a pv_played_unavailable map entry.
            if SCHEMA_V != "3.0":
                played_unavailable[ply_key] = "rank_unknown"
        elif continuation:
            played_pv[ply_key] = continuation[:3]
        elif played_reason and flag["class"] in ("blunder", "mistake"):
            played_unavailable[ply_key] = played_reason
        elif (
            isinstance(rank, int)
            and rank > len(raw.get("engine_lines") or [])
            and "patterns" in flag
        ):
            # 2.7/N-2: out-of-window rank is explicit for matched flags — the
            # ones an LLM will actually narrate with a pattern.
            played_unavailable[ply_key] = "rank_not_in_engine_lines"
        reads = reads_for_flag(raw)
        if reads and isinstance(flag["cp"], (int, float)) and flag["cp"] > FEN_CP_THRESHOLD:
            piece_candidates.append((float(flag["cp"]), ply_key, reads))

    piece_reads: dict[str, list[dict]] = {}
    for _cp_value, ply_key, reads in sorted(piece_candidates, reverse=True)[:3]:
        piece_reads[ply_key] = _compact_piece_reads(reads)

    # 3.0 flags carry decisive/momentum booleans (no duplicated top-level lists).
    for flag in flags:
        if _is_momentum_flag(flag):
            flag["momentum"] = True
        elif _is_decisive_flag(flag):
            flag["decisive"] = True

    coverage = {
        "flagged": len(flags),
        "matched": sum(1 for flag in flags if flag.get("patterns")),
        "unclassified": sum(1 for flag in flags if not flag.get("patterns")),
    }
    unclassified = [
        {"ply": flag["ply"], "class": flag["class"], "cp": flag["cp"], "why": flag.get("why")}
        for flag in flags
        if not flag.get("patterns")
    ]

    compact: dict = {
        "v": SCHEMA_V,
        "game": game,
        "summary": summary,
        "phase_method": _phase_method(moves),
        "flags": flags,
        "patterns": patterns,
        "patterns_meta": _patterns_meta(full, coverage),
        # P0-4/2.3: one explanation for the confidence dimensions. 3.0 drops
        # the constant `kinds`/`support_basis` prose (published_kind + null
        # behavioral_confidence still prevent reading conf as a probability).
        "confidence_dims": _compact_confidence_dims(len(patterns)),
        # 2.4: same shared decomposition as the detailed payload; no second
        # implementation of the degraded/offline distinction.
        "pipeline": pipeline_block(
            status=str(full.get("status") or ""),
            partial=bool(full.get("partial")),
            llm_reason=(full.get("llm") or {}).get("reason"),
            report_source=(full.get("report_meta") or {}).get("source"),
        ),
    }

    # 3.0 additive: deterministic move-quality distribution (ISSUE-4). The
    # detailed analysis block carries the canonical object; compact mirrors it
    # without duplicating per-move data.
    quality_block = _compact_quality((full.get("analysis") or {}).get("quality"))
    if quality_block:
        compact["quality"] = quality_block

    # 3.0 drops the constant `precision` placeholder and duplicated top-level
    # decisive_moves/momentum_moves lists (flags carry booleans instead);
    # 2.8/2.9 keep them in their frozen schemas.
    if SCHEMA_V in ("2.8", "2.9"):
        compact["precision"] = _precision_block()
        compact["decisive_moves"] = _decisive_moves(flags)
    if SCHEMA_V == "2.9":
        compact["momentum_moves"] = _momentum_moves(flags)

    # 2.7/Wave 1: qualitative board signal for the highest-cp moments.
    if piece_reads:
        compact["piece_reads"] = piece_reads

    # P0-7: the discovery feed — critical moments no pattern explains. Omitted
    # when empty (R8: no null noise), never omitted when non-empty.
    # 3.0: each flag already carries patterns/why; do not duplicate the subset.
    if unclassified and SCHEMA_V != "3.0":
        compact["unclassified"] = unclassified

    if pv:
        compact["pv"] = pv
    unavailable: dict[str, str] = {}
    for key, reason in (pv_unavailable or {}).items():
        key_str = str(int(key))
        if key_str not in pv and reason:
            unavailable[key_str] = str(reason)
    for missing_ply, missing_reason in missing_pv:
        if missing_ply not in pv and missing_ply not in unavailable:
            unavailable[missing_ply] = str(missing_reason or "engine_lines_empty")
    if unavailable:
        compact["pv_unavailable"] = unavailable

    if SCHEMA_V in _V28_PLUS:
        # Measured share of a pattern's plies that carry a PV. Null only when
        # the pattern has no plies (nothing to measure), never a guess.
        for pattern in compact["patterns"]:
            plies = pattern.get("plie") or []
            pattern["pv_coverage"] = (
                round(sum(1 for ply in plies if str(ply) in pv) / len(plies), 4) if plies else None
            )

    # 2.2/D32: what the engine searched after the played move. Kept separate
    # from `pv` (which is the best line) so the two can never be confused.
    if played_pv:
        compact["pv_played"] = played_pv
    if played_unavailable:
        compact["pv_played_unavailable"] = played_unavailable

    clusters = _clusters(flags)
    if clusters:
        compact["clusters"] = clusters
    fen_before = {
        str(flag["ply"]): fens[flag["ply"]]
        for flag in flags
        if flag["cp"] is not None and flag["cp"] > FEN_CP_THRESHOLD and flag["ply"] in fens
    }
    if fen_before:
        compact["fen_before"] = fen_before
    comeback = full.get("comeback_turning_points")
    if isinstance(comeback, list) and comeback:
        compact["comeback_turning_points"] = [
            dict(item) for item in comeback[:2] if isinstance(item, dict)
        ]
    if include_report:
        report = _clip_report(full.get("report") or "")
        if report:
            compact["report"] = report
    llm = _llm(full.get("llm"))
    if llm:
        compact["llm"] = llm
    return compact


_REQUIRED_TOP = {
    "v",
    "game",
    "summary",
    "phase_method",
    "flags",
    "patterns",
    "patterns_meta",
    "confidence_dims",
    "pipeline",
}
_REQUIRED_GAME = {"id", "color", "result", "opening", "depth"}
_REQUIRED_FLAG = {
    "ply",
    "move",
    "class",
    "cp",
    "best",
    "rank",
    "pstatus",
    "game_impact",
    "mate_after",
    "bcp",
}
_REQUIRED_PATTERN = {"id", "nm", "mit", "conf", "freq", "sev", "plie", "support", "pv_coverage"}
_REQUIRED_PATTERNS_META = {"scope", "cross_game_suppressed", "reason", "coverage"}
_REQUIRED_CONFIDENCE_DIMS = {
    "kinds",
    "published_kind",
    "support_basis",
    "behavioral_confidence",
    "behavioral_confidence_reason",
    "n_patterns",
}
_REQUIRED_PIPELINE = {"analysis", "coaching", "llm_requested"}
_PIPELINE_ANALYSIS = ("complete", "partial", "failed")
_PIPELINE_COACHING = ("llm", "deterministic_fallback", "data_only", "failed")
_PHASE_METHODS = ("ply_segment", "material", "mixed")
_ACCURACY_METHODS = ("internal_cp_linear", "lichess_winprob_exp")


_COMEBACK_KEYS = {
    "ply",
    "san",
    "side",
    "kind",
    "swing_pp",
    "win_prob_before",
    "win_prob_after",
    "primary_blunder_ply",
    "primary_blunder_san",
    "source",
}


def _validate_comeback_turning_points(value: Any) -> None:
    if not isinstance(value, list) or not 1 <= len(value) <= 2:
        _fail("$.comeback_turning_points", "must be a list of 1-2 points")
    for index, item in enumerate(value):
        path = f"$.comeback_turning_points[{index}]"
        if not isinstance(item, dict):
            _fail(path, "must be an object")
        _check_keys(item, _COMEBACK_KEYS, _COMEBACK_KEYS, path)
        for key in ("ply", "primary_blunder_ply"):
            number = item[key]
            if isinstance(number, bool) or not isinstance(number, int) or number < 1:
                _fail(f"{path}.{key}", "must be a positive integer")
        for key in ("san", "primary_blunder_san", "source"):
            if not isinstance(item[key], str) or not item[key]:
                _fail(f"{path}.{key}", "must be a non-empty string")
        if item["side"] not in ("player", "opponent"):
            _fail(f"{path}.side", "must be player or opponent")
        if item["kind"] not in ("player_move", "opponent_error"):
            _fail(f"{path}.kind", "must be player_move or opponent_error")
        swing = item["swing_pp"]
        if isinstance(swing, bool) or not isinstance(swing, (int, float)) or swing < 0:
            _fail(f"{path}.swing_pp", "must be a non-negative number")
        for key in ("win_prob_before", "win_prob_after"):
            prob = item[key]
            if isinstance(prob, bool) or not isinstance(prob, (int, float)) or not 0 <= prob <= 1:
                _fail(f"{path}.{key}", "must be a number in [0, 1]")


def _fail(path: str, message: str) -> None:
    raise ValueError(f"compact schema {SCHEMA_V}: {path} {message}")


def _check_keys(obj: dict, required: set[str], allowed: set[str], path: str) -> None:
    missing = required - obj.keys()
    if missing:
        _fail(path, f"missing keys {sorted(missing)}")
    extra = obj.keys() - allowed
    if extra:
        _fail(path, f"unexpected keys {sorted(extra)}")


def _validate_quality(block: Any) -> None:
    """Validate the 3.0 additive quality profile (ISSUE-4)."""
    if not isinstance(block, dict) or not block:
        _fail("$.quality", "must be a non-empty object")
    _check_keys(block, {"player"}, {"player", "opponent"}, "$.quality")
    for side in ("player", "opponent"):
        if side not in block:
            continue
        path = f"$.quality.{side}"
        side_block = block[side]
        if not isinstance(side_block, dict):
            _fail(path, "must be an object")
        required = {"total", "good", "inaccuracy", "mistake", "blunder", "quality_share", "source"}
        if side == "player":
            required.add("best")
        _check_keys(side_block, required, required, path)
        for key in ("total", "best", "good", "inaccuracy", "mistake", "blunder"):
            if key in side_block:
                value = side_block[key]
                if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                    _fail(f"{path}.{key}", "must be an integer >= 0")
        total = side_block["total"]
        if total <= 0:
            _fail(f"{path}.total", "must be >= 1")
        class_sum = sum(
            side_block.get(key, 0) for key in ("best", "good", "inaccuracy", "mistake", "blunder")
        )
        if total != class_sum:
            _fail(f"{path}.total", "must equal the sum of class counts")
        share = side_block["quality_share"]
        if (
            isinstance(share, bool)
            or not isinstance(share, (int, float))
            or not 0 <= float(share) <= 1
        ):
            _fail(f"{path}.quality_share", "must be a number in [0, 1]")
        quality_count = side_block.get("best", 0) + side_block["good"]
        expected_share = round(quality_count / total, 4)
        if abs(float(share) - expected_share) > 0.0001:
            _fail(f"{path}.quality_share", f"must equal {expected_share}")
        if not isinstance(side_block["source"], str) or not side_block["source"]:
            _fail(f"{path}.source", "must be a non-empty string")


def validate_compact(data: dict) -> None:
    """Structural validation mirroring `schemas/single_game_v2_compact_3.0.json`.

    Dependency-free on purpose: ETL must run in any environment. The test
    suite additionally validates real output against the JSON Schema file.
    Raises ValueError on the first problem.
    """
    if not isinstance(data, dict):
        _fail("$", "must be an object")
    optional_top = {
        "pv",
        "pv_unavailable",
        "pv_played",
        "pv_played_unavailable",
        "clusters",
        "fen_before",
        "comeback_turning_points",
        "piece_reads",
        "report",
        "llm",
    }
    if data["v"] != "3.0":
        optional_top.add("unclassified")
    else:
        optional_top.add("quality")
    if data["v"] in ("2.8", "2.9"):
        optional_top.add("precision")
        optional_top.add("decisive_moves")
    if data["v"] == "2.9":
        optional_top.add("momentum_moves")
    _check_keys(data, _REQUIRED_TOP, _REQUIRED_TOP | optional_top, "$")
    if data["v"] in ("2.8", "2.9"):
        for key in ("precision", "decisive_moves"):
            if key not in data:
                _fail(f"$.{key}", f"required in {data['v']}")
    if data["v"] == "2.9" and "momentum_moves" not in data:
        _fail("$.momentum_moves", f"required in {data['v']}")
    if data["v"] not in SUPPORTED_VERSIONS:
        _fail("$.v", f"must be one of {SUPPORTED_VERSIONS}")
    # 2.5 payloads may still carry the non-anchor eval_before_mover_cp.
    legacy_aliases = data["v"] == "2.5"
    if data["phase_method"] not in _PHASE_METHODS:
        _fail("$.phase_method", f"must be one of {_PHASE_METHODS}")
    if "quality" in data:
        _validate_quality(data["quality"])
    if "comeback_turning_points" in data:
        _validate_comeback_turning_points(data["comeback_turning_points"])

    game = data["game"]
    _check_keys(
        game,
        _REQUIRED_GAME,
        _REQUIRED_GAME | {"username", "tc", "date", "termination", "repertoire_match"},
        "$.game",
    )
    if "repertoire_match" in game:
        rep = game["repertoire_match"]
        if not isinstance(rep, dict):
            _fail("$.game.repertoire_match", "must be an object")
        _check_keys(
            rep,
            {"id", "name_cs", "gambit_ply"},
            {"id", "name_cs", "gambit_ply"},
            "$.game.repertoire_match",
        )
        if not isinstance(rep["id"], str) or not rep["id"]:
            _fail("$.game.repertoire_match.id", "must be a non-empty string")
        if not isinstance(rep["name_cs"], str) or not rep["name_cs"]:
            _fail("$.game.repertoire_match.name_cs", "must be a non-empty string")
        if (
            isinstance(rep["gambit_ply"], bool)
            or not isinstance(rep["gambit_ply"], int)
            or rep["gambit_ply"] < 1
        ):
            _fail("$.game.repertoire_match.gambit_ply", "must be a positive integer")
    if not isinstance(game["id"], str) or not game["id"]:
        _fail("$.game.id", "must be a non-empty string")
    if game["color"] not in ("white", "black"):
        _fail("$.game.color", "must be white or black")
    if game["result"] not in _RESULTS:
        _fail("$.game.result", f"must be one of {_RESULTS}")
    if not isinstance(game["opening"], str):
        _fail("$.game.opening", "must be a string")
    if not isinstance(game["depth"], int) or not 8 <= game["depth"] <= 24:
        _fail("$.game.depth", "must be an integer 8..24")
    if "username" in game and (not isinstance(game["username"], str) or not game["username"]):
        _fail("$.game.username", "must be a non-empty string when present")
    if "termination" in game and (
        not isinstance(game["termination"], str) or not game["termination"]
    ):
        _fail("$.game.termination", "must be a non-empty string when present")

    summary = data["summary"]
    required_summary = {"acpl", "acc", "phases"}
    if data["v"] in ("2.7", "2.8", "2.9", "3.0"):
        required_summary.add("src")
    if data["v"] == "3.0":
        required_summary.add("moves_analyzed")
    allowed_summary = required_summary | {"acc_method", "acc_warning"}
    if data["v"] == "3.0":
        allowed_summary.update(
            {"moves_analyzed", "acpl_capped", "accuracy_capped", "phases_capped"}
        )
    _check_keys(
        summary,
        required_summary,
        allowed_summary,
        "$.summary",
    )
    if "src" in summary and (not isinstance(summary["src"], str) or not summary["src"]):
        _fail("$.summary.src", "must be a non-empty engine policy label")
    if data["v"] == "3.0":
        moves_analyzed = summary["moves_analyzed"]
        if moves_analyzed is not None and (
            isinstance(moves_analyzed, bool)
            or not isinstance(moves_analyzed, int)
            or moves_analyzed < 0
        ):
            _fail("$.summary.moves_analyzed", "must be an integer >= 0 or null")
    for key in ("acpl", "acc"):
        value = summary[key]
        if value is not None and not isinstance(value, (int, float)):
            _fail(f"$.summary.{key}", "must be number or null")
    if "acc_method" in summary and summary["acc_method"] not in _ACCURACY_METHODS:
        _fail("$.summary.acc_method", f"must be one of {_ACCURACY_METHODS}")
    if "acc_warning" in summary and summary["acc_warning"] not in ACCURACY_WARNINGS:
        _fail("$.summary.acc_warning", f"must be one of {ACCURACY_WARNINGS}")
    if "acpl_capped" in summary:
        capped_acpl = summary["acpl_capped"]
        if (
            isinstance(capped_acpl, bool)
            or not isinstance(capped_acpl, (int, float))
            or float(capped_acpl) < 0
        ):
            _fail("$.summary.acpl_capped", "must be a number >= 0")
    if "accuracy_capped" in summary:
        capped_acc = summary["accuracy_capped"]
        if (
            isinstance(capped_acc, bool)
            or not isinstance(capped_acc, (int, float))
            or not 0 <= float(capped_acc) <= 100
        ):
            _fail("$.summary.accuracy_capped", "must be a number in [0, 100]")
    if "phases_capped" in summary:
        capped_phases = summary["phases_capped"]
        if not isinstance(capped_phases, dict):
            _fail("$.summary.phases_capped", "must be an object")
        _check_keys(capped_phases, set(_PHASES), set(_PHASES), "$.summary.phases_capped")
        for phase in _PHASES:
            value = capped_phases[phase]
            if value is not None and (
                isinstance(value, bool) or not isinstance(value, (int, float)) or float(value) < 0
            ):
                _fail(f"$.summary.phases_capped.{phase}", "must be a number >= 0 or null")
    phases = summary["phases"]
    _check_keys(phases, set(_PHASES), set(_PHASES), "$.summary.phases")
    phase_len = 3 if data["v"] == "3.0" else 2
    for phase in _PHASES:
        entry = phases[phase]
        if not isinstance(entry, list) or len(entry) != phase_len:
            expected_shape = (
                "[acpl, flag_count, move_count]" if phase_len == 3 else "[acpl, flag_count]"
            )
            _fail(f"$.summary.phases.{phase}", f"must be {expected_shape}")
        acpl = entry[0]
        count = entry[1]
        if acpl is not None and (isinstance(acpl, bool) or not isinstance(acpl, (int, float))):
            _fail(f"$.summary.phases.{phase}[0]", "must be number or null")
        if isinstance(count, bool) or not isinstance(count, int) or count < 0:
            _fail(f"$.summary.phases.{phase}[1]", "must be an integer >= 0")
        if phase_len == 3:
            move_count = entry[2]
            if isinstance(move_count, bool) or not isinstance(move_count, int) or move_count < 0:
                _fail(f"$.summary.phases.{phase}[2]", "must be an integer >= 0")

    is_30 = data.get("v") == "3.0"
    required_flag = _REQUIRED_FLAG if data["v"] in SUPPORTED_VERSIONS else _REQUIRED_FLAG - {"bcp"}
    if is_30:
        # 3.0 R8/SNR: rank/mate_after omitted when null; pstatus derivable from
        # patterns/why and therefore omitted; decisive/momentum are booleans.
        required_flag = _REQUIRED_FLAG - {"rank", "mate_after", "pstatus"}
    allowed_flag = _REQUIRED_FLAG | {
        "motif",
        "alts",
        "eval_after_mover_cp",
        *(({"eval_before_mover_cp"}) if legacy_aliases else set()),
        *(({"eval_before", "eval_after"}) if legacy_aliases else set()),
        "patterns",
        "mate_in",
        "mate_missed",
        "mate_via",
        "why",
        "prev_move",
        "time_spent_s",
        "clock_remaining_s",
        "wp_loss",
        "board_phase",
        "decisive",
        "momentum",
    }
    if is_30:
        allowed_flag = allowed_flag - {"pstatus"}
    for idx, flag in enumerate(data["flags"]):
        path = f"$.flags[{idx}]"
        _check_keys(flag, required_flag, allowed_flag, path)
        if not isinstance(flag["ply"], int) or flag["ply"] < 1:
            _fail(f"{path}.ply", "must be an integer >= 1")
        if flag["class"] not in _CLASSES:
            _fail(f"{path}.class", f"must be one of {_CLASSES}")
        if not isinstance(flag["cp"], (int, float)):
            _fail(f"{path}.cp", "must be a number")
        if not isinstance(flag["best"], str):
            _fail(f"{path}.best", "must be a string")
        if "rank" in flag:
            if is_30:
                if (
                    isinstance(flag["rank"], bool)
                    or not isinstance(flag["rank"], int)
                    or flag["rank"] < 1
                ):
                    _fail(f"{path}.rank", "must be an integer >= 1 when present")
            elif flag["rank"] is not None and (
                isinstance(flag["rank"], bool)
                or not isinstance(flag["rank"], int)
                or flag["rank"] < 1
            ):
                _fail(f"{path}.rank", "must be an integer >= 1 or null")
        if "motif" in flag and not isinstance(flag["motif"], str):
            _fail(f"{path}.motif", "must be a string")
        if "prev_move" in flag and (
            not isinstance(flag["prev_move"], str) or not flag["prev_move"]
        ):
            _fail(f"{path}.prev_move", "must be a non-empty SAN string when present")
        for clock_key in ("time_spent_s", "clock_remaining_s"):
            if clock_key in flag:
                clock_value = flag[clock_key]
                if (
                    isinstance(clock_value, bool)
                    or not isinstance(clock_value, (int, float))
                    or float(clock_value) < 0
                ):
                    _fail(f"{path}.{clock_key}", "must be a number >= 0")
        if "wp_loss" in flag:
            wp_loss_value = flag["wp_loss"]
            if (
                isinstance(wp_loss_value, bool)
                or not isinstance(wp_loss_value, (int, float))
                or not 0 <= float(wp_loss_value) <= 1
            ):
                _fail(f"{path}.wp_loss", "must be a number in [0, 1]")
        if "board_phase" in flag and flag["board_phase"] not in _PHASES:
            _fail(f"{path}.board_phase", f"must be one of {_PHASES}")
        for bool_key in ("decisive", "momentum"):
            if bool_key in flag and not isinstance(flag[bool_key], bool):
                _fail(f"{path}.{bool_key}", "must be a boolean")
        if "alts" in flag:
            alts = flag["alts"]
            if not isinstance(alts, list) or len(alts) != 1:
                _fail(f"{path}.alts", "must be a one-element array of a SAN string")
            if not all(isinstance(san, str) and san for san in alts):
                _fail(f"{path}.alts", "SAN moves must be non-empty strings")
        for key in (
            "eval_before",
            "eval_after",
            "eval_before_mover_cp",
            "eval_after_mover_cp",
        ):
            if key in flag and not isinstance(flag[key], (int, float)):
                _fail(f"{path}.{key}", "must be a number")
        if "bcp" in flag and flag["bcp"] is not None and not isinstance(flag["bcp"], (int, float)):
            _fail(f"{path}.bcp", "must be a number or null")
        if isinstance(flag.get("bcp"), (int, float)) and isinstance(
            flag.get("eval_after_mover_cp"), (int, float)
        ):
            expected_loss = float(flag["bcp"]) - float(flag["eval_after_mover_cp"])
            if abs(expected_loss - float(flag["cp"])) > 1:
                _fail(f"{path}.bcp", "cp must equal bcp - eval_after_mover_cp")
        if "mate_in" in flag:
            if not isinstance(flag["mate_in"], int) or flag["mate_in"] == 0:
                _fail(f"{path}.mate_in", "must be a non-zero integer")
        # 2.2/D31: a missed mate always names its length and (when known) the
        # mating move. `mate_via` alone would be a SAN with no length.
        if flag["game_impact"] is not None and flag["game_impact"] not in GAME_IMPACT_VALUES:
            _fail(f"{path}.game_impact", f"must be one of {GAME_IMPACT_VALUES} or null")
        # 2.4: a mate impact without a direction is not narratable.
        mate_after = flag.get("mate_after") if is_30 else flag["mate_after"]
        if is_30:
            if mate_after not in ("for", "against", None):
                _fail(f"{path}.mate_after", "must be 'for' or 'against' when present")
        elif mate_after not in ("for", "against", None):
            _fail(f"{path}.mate_after", "must be 'for', 'against' or null")
        is_mate_impact = isinstance(flag["game_impact"], str) and flag["game_impact"].endswith(
            "_to_mate"
        )
        if is_mate_impact and mate_after is None:
            _fail(f"{path}.mate_after", "required for a *_to_mate game_impact")
        if not is_mate_impact:
            if is_30 and "mate_after" in flag:
                _fail(f"{path}.mate_after", "must be absent unless game_impact ends in _to_mate")
            if not is_30 and mate_after is not None:
                _fail(f"{path}.mate_after", "must be null unless game_impact ends in _to_mate")
        if "mate_missed" in flag:
            if not isinstance(flag["mate_missed"], int) or flag["mate_missed"] < 1:
                _fail(f"{path}.mate_missed", "must be an integer >= 1")
        if "mate_via" in flag:
            if "mate_missed" not in flag:
                _fail(f"{path}.mate_via", "requires mate_missed")
            if not isinstance(flag["mate_via"], str) or not flag["mate_via"]:
                _fail(f"{path}.mate_via", "must be a non-empty string")
        if "patterns" in flag:
            if not isinstance(flag["patterns"], list) or not flag["patterns"]:
                _fail(f"{path}.patterns", "must be a non-empty array")
            if not all(isinstance(p, str) and p for p in flag["patterns"]):
                _fail(f"{path}.patterns", "must contain non-empty strings")
        # P0-7: a flagged move is either covered by a pattern or explains itself.
        if is_30:
            if "patterns" in flag:
                if "why" in flag:
                    _fail(f"{path}.why", "must be absent when patterns is present")
            elif flag.get("why") not in UNCLASSIFIED_REASONS:
                _fail(f"{path}.why", f"must be one of {UNCLASSIFIED_REASONS} when unclassified")
        else:
            if flag["pstatus"] not in PATTERN_STATUSES:
                _fail(f"{path}.pstatus", f"must be one of {PATTERN_STATUSES}")
            if flag["pstatus"] == PATTERN_STATUS_UNCLASSIFIED:
                if flag.get("why") not in UNCLASSIFIED_REASONS:
                    _fail(f"{path}.why", f"must be one of {UNCLASSIFIED_REASONS} when unclassified")
                if "patterns" in flag:
                    _fail(f"{path}.patterns", "must be absent when pstatus is unclassified")
            else:
                if "why" in flag:
                    _fail(f"{path}.why", "must be absent when pstatus is matched")
                if "patterns" not in flag:
                    _fail(f"{path}.patterns", "must be present when pstatus is matched")

    if data["v"] in _V28_PLUS:
        required_pattern = _REQUIRED_PATTERN
    elif data["v"] == "2.7":
        required_pattern = _REQUIRED_PATTERN - {"pv_coverage"}
    else:
        # 2.6 and older payloads may predate short names and pv coverage.
        required_pattern = _REQUIRED_PATTERN - {"nm", "mit", "pv_coverage"}
    for idx, pattern in enumerate(data["patterns"]):
        path = f"$.patterns[{idx}]"
        _check_keys(pattern, required_pattern, _REQUIRED_PATTERN, path)
        if not isinstance(pattern["id"], str) or not pattern["id"]:
            _fail(f"{path}.id", "must be a non-empty string")
        for key in ("nm", "mit"):
            if key in pattern and (not isinstance(pattern[key], str) or not pattern[key]):
                _fail(f"{path}.{key}", "must be a non-empty string")
        if isinstance(pattern.get("mit"), str) and len(pattern["mit"]) > 50:
            _fail(f"{path}.mit", "must be at most 50 characters")
        if not isinstance(pattern["conf"], (int, float)) or not 0 <= pattern["conf"] <= 1:
            _fail(f"{path}.conf", "must be a number 0..1")
        if not isinstance(pattern["freq"], int) or pattern["freq"] < 1:
            _fail(f"{path}.freq", "must be an integer >= 1")
        if pattern["sev"] not in _SEVERITIES:
            _fail(f"{path}.sev", f"must be one of {_SEVERITIES}")
        if not isinstance(pattern["plie"], list) or not all(
            isinstance(p, int) for p in pattern["plie"]
        ):
            _fail(f"{path}.plie", "must be an array of integers")
        support = pattern["support"]
        if support is not None and (not isinstance(support, (int, float)) or not 0 <= support <= 1):
            _fail(f"{path}.support", "must be a number 0..1 or null")
        if "pv_coverage" in pattern:
            pc = pattern["pv_coverage"]
            if pc is not None and (not isinstance(pc, (int, float)) or not 0 <= pc <= 1):
                _fail(f"{path}.pv_coverage", "must be a number 0..1 or null")

    if data["v"] in ("2.8", "2.9"):
        precision = data["precision"]
        _check_keys(
            precision,
            {"opening", "middlegame", "endgame", "basis"},
            {"opening", "middlegame", "endgame", "basis"},
            "$.precision",
        )
        for phase in ("opening", "middlegame", "endgame"):
            value = precision[phase]
            if value is not None and (not isinstance(value, (int, float)) or not 0 <= value <= 1):
                _fail(f"$.precision.{phase}", "must be a number 0..1 or null")
        if precision["basis"] != "not_calibrated":
            _fail("$.precision.basis", "must be 'not_calibrated' until labeled data exists")
        decisive_keys = {"ply", "move", "cp", "game_impact"}
        if data["v"] == "2.9":
            decisive_keys |= {"mate_missed", "mate_via", "best"}
        for idx, move in enumerate(data["decisive_moves"]):
            path = f"$.decisive_moves[{idx}]"
            _check_keys(move, decisive_keys, decisive_keys, path)
            if not isinstance(move["ply"], int) or move["ply"] < 1:
                _fail(f"{path}.ply", "must be a positive integer")
            if move["game_impact"] not in _DECISIVE_IMPACTS:
                _fail(f"{path}.game_impact", f"must be one of {sorted(_DECISIVE_IMPACTS)}")
            if move["cp"] is not None and (
                not isinstance(move["cp"], (int, float)) or move["cp"] < 0
            ):
                _fail(f"{path}.cp", "must be a non-negative number or null")
        if data["v"] == "2.9":
            momentum_keys = {"ply", "move", "cp", "game_impact", "mate_missed", "mate_via", "best"}
            for idx, move in enumerate(data["momentum_moves"]):
                path = f"$.momentum_moves[{idx}]"
                _check_keys(move, momentum_keys, momentum_keys, path)
                if move["game_impact"] != "winning_to_winning":
                    _fail(f"{path}.game_impact", "momentum_moves must stay winning_to_winning")

    dims = data["confidence_dims"]
    if data["v"] == "3.0":
        required_dims = set(_CONFIDENCE_DIMS_3)
    else:
        required_dims = _REQUIRED_CONFIDENCE_DIMS
    _check_keys(dims, required_dims, required_dims, "$.confidence_dims")
    if dims["published_kind"] != CONFIDENCE_KIND_DETECTION:
        _fail("$.confidence_dims.published_kind", f"must be {CONFIDENCE_KIND_DETECTION!r}")
    if data["v"] != "3.0" and dims["support_basis"] != SUPPORT_BASIS_SINGLE_GAME:
        _fail("$.confidence_dims.support_basis", f"must be {SUPPORT_BASIS_SINGLE_GAME!r}")
    if dims["behavioral_confidence"] is not None:
        _fail("$.confidence_dims.behavioral_confidence", "must be null until calibration exists")
    if dims["behavioral_confidence_reason"] != BEHAVIORAL_REASON_NOT_CALIBRATED:
        _fail(
            "$.confidence_dims.behavioral_confidence_reason",
            f"must be {BEHAVIORAL_REASON_NOT_CALIBRATED!r}",
        )
    if not isinstance(dims["n_patterns"], int) or dims["n_patterns"] != len(data["patterns"]):
        _fail("$.confidence_dims.n_patterns", "must equal the number of patterns")

    pipeline = data["pipeline"]
    _check_keys(pipeline, _REQUIRED_PIPELINE, _REQUIRED_PIPELINE, "$.pipeline")
    if pipeline["analysis"] not in _PIPELINE_ANALYSIS:
        _fail("$.pipeline.analysis", f"must be one of {_PIPELINE_ANALYSIS}")
    if pipeline["coaching"] not in _PIPELINE_COACHING:
        _fail("$.pipeline.coaching", f"must be one of {_PIPELINE_COACHING}")
    if not isinstance(pipeline["llm_requested"], bool):
        _fail("$.pipeline.llm_requested", "must be a boolean")

    meta = data["patterns_meta"]
    if data["v"] == "3.0":
        _check_keys(
            meta,
            {"reason", "coverage"},
            {"reason", "coverage", "detector_version"},
            "$.patterns_meta",
        )
    else:
        _check_keys(
            meta,
            _REQUIRED_PATTERNS_META,
            _REQUIRED_PATTERNS_META | {"detector_version"},
            "$.patterns_meta",
        )
        if meta["scope"] != "single_game":
            _fail("$.patterns_meta.scope", "must be 'single_game'")
        if meta["cross_game_suppressed"] is not True:
            _fail("$.patterns_meta.cross_game_suppressed", "must be true")
    if not isinstance(meta["reason"], str) or not meta["reason"]:
        _fail("$.patterns_meta.reason", "must be a non-empty string")
    counts = meta["coverage"]
    _check_keys(
        counts,
        {"flagged", "matched", "unclassified"},
        {"flagged", "matched", "unclassified"},
        "$.patterns_meta.coverage",
    )
    for key in ("flagged", "matched", "unclassified"):
        if not isinstance(counts[key], int) or counts[key] < 0:
            _fail(f"$.patterns_meta.coverage.{key}", "must be an integer >= 0")
    if counts["matched"] + counts["unclassified"] != counts["flagged"]:
        _fail(
            "$.patterns_meta.coverage",
            "matched + unclassified must equal flagged",
        )
    if counts["flagged"] != len(data["flags"]):
        _fail("$.patterns_meta.coverage.flagged", "must equal the number of flags")

    unclassified = data.get("unclassified")
    if unclassified is not None:
        if not isinstance(unclassified, list) or not unclassified:
            _fail("$.unclassified", "must be a non-empty array when present")
        expected = {
            (flag["ply"], flag["class"]) for flag in data["flags"] if "patterns" not in flag
        }
        seen = set()
        for idx, item in enumerate(unclassified):
            path = f"$.unclassified[{idx}]"
            _check_keys(item, {"ply", "class", "cp", "why"}, {"ply", "class", "cp", "why"}, path)
            if not isinstance(item["ply"], int) or item["ply"] < 1:
                _fail(f"{path}.ply", "must be an integer >= 1")
            if item["class"] not in _CLASSES:
                _fail(f"{path}.class", f"must be one of {_CLASSES}")
            if not isinstance(item["cp"], (int, float)):
                _fail(f"{path}.cp", "must be a number")
            if item["why"] not in UNCLASSIFIED_REASONS:
                _fail(f"{path}.why", f"must be one of {UNCLASSIFIED_REASONS}")
            seen.add((item["ply"], item["class"]))
        if seen != expected:
            _fail("$.unclassified", "must list exactly the unclassified flags")

    pv = data.get("pv")
    if pv is not None:
        if not isinstance(pv, dict):
            _fail("$.pv", "must be an object")
        for key, line in pv.items():
            if not re.fullmatch(r"[1-9]\d*", str(key)):
                _fail(f"$.pv[{key!r}]", "key must be a ply number")
            if not isinstance(line, list) or not 1 <= len(line) <= 3:
                _fail(f"$.pv[{key!r}]", "must be an array of 1..3 SAN moves")
            if not all(isinstance(san, str) for san in line):
                _fail(f"$.pv[{key!r}]", "SAN moves must be strings")

    pv_unavailable = data.get("pv_unavailable")
    if pv_unavailable is not None:
        if not isinstance(pv_unavailable, dict):
            _fail("$.pv_unavailable", "must be an object")
        for key, reason in pv_unavailable.items():
            if not re.fullmatch(r"[1-9]\d*", str(key)):
                _fail(f"$.pv_unavailable[{key!r}]", "key must be a ply number")
            if reason not in PV_UNAVAILABLE_REASONS:
                _fail(
                    f"$.pv_unavailable[{key!r}]",
                    f"reason must be one of {PV_UNAVAILABLE_REASONS}",
                )

    # 2.2/D32: the played-move continuation mirrors pv/pv_unavailable, but the
    # two maps must never describe the same ply (that would be two lines for
    # one position with no way to tell which is which).
    played_pv = data.get("pv_played")
    if played_pv is not None:
        if not isinstance(played_pv, dict) or not played_pv:
            _fail("$.pv_played", "must be a non-empty object")
        for key, line in played_pv.items():
            if not re.fullmatch(r"[1-9]\d*", str(key)):
                _fail(f"$.pv_played[{key!r}]", "key must be a ply number")
            if not isinstance(line, list) or not 1 <= len(line) <= 3:
                _fail(f"$.pv_played[{key!r}]", "must be an array of 1..3 SAN moves")
            if not all(isinstance(san, str) and san for san in line):
                _fail(f"$.pv_played[{key!r}]", "SAN moves must be non-empty strings")
    played_unavailable = data.get("pv_played_unavailable")
    if played_unavailable is not None:
        if not isinstance(played_unavailable, dict) or not played_unavailable:
            _fail("$.pv_played_unavailable", "must be a non-empty object")
        for key, reason in played_unavailable.items():
            if not re.fullmatch(r"[1-9]\d*", str(key)):
                _fail(f"$.pv_played_unavailable[{key!r}]", "key must be a ply number")
            if reason not in PV_PLAYED_UNAVAILABLE_REASONS:
                _fail(
                    f"$.pv_played_unavailable[{key!r}]",
                    f"reason must be one of {PV_PLAYED_UNAVAILABLE_REASONS}",
                )
            if played_pv and key in played_pv:
                _fail(f"$.pv_played_unavailable[{key!r}]", "ply already has pv_played")

    piece_reads = data.get("piece_reads")
    if piece_reads is not None:
        if not isinstance(piece_reads, dict) or not piece_reads:
            _fail("$.piece_reads", "must be a non-empty object")
        for key, reads in piece_reads.items():
            if not re.fullmatch(r"[1-9]\d*", str(key)):
                _fail(f"$.piece_reads[{key!r}]", "key must be a ply number")
            if not isinstance(reads, list) or not 1 <= len(reads) <= 2:
                _fail(f"$.piece_reads[{key!r}]", "must list 1..2 piece reads")
            for read in reads:
                if not isinstance(read, dict):
                    _fail(f"$.piece_reads[{key!r}]", "unexpected piece-read shape")
                keys = set(read)
                if data.get("v") == "3.0":
                    if keys != set(_PIECE_READ_LEAN_KEYS):
                        _fail(f"$.piece_reads[{key!r}]", "unexpected piece-read shape")
                    if (
                        not isinstance(read.get("sq"), str)
                        or not read["sq"]
                        or not isinstance(read.get("pc"), str)
                        or len(read["pc"]) != 1
                        or not isinstance(read.get("th"), str)
                        or not read["th"]
                    ):
                        _fail(f"$.piece_reads[{key!r}]", "sq/pc/th must be non-empty strings")
                    if read.get("semantic") not in ("threat", "recapture", "check"):
                        _fail(
                            f"$.piece_reads[{key!r}]",
                            "semantic must be threat/recapture/check",
                        )
                    continue
                required = {"sq", "pc", "role", "th"}
                additive = {"side", "target", "victim", "kind", "semantic"}
                if not required <= keys or not keys <= required | additive:
                    _fail(f"$.piece_reads[{key!r}]", "unexpected piece-read shape")
                if read["role"] != "monster":
                    _fail(f"$.piece_reads[{key!r}]", "role must be monster")
                if keys & additive:
                    if read.get("side") not in ("white", "black"):
                        _fail(f"$.piece_reads[{key!r}]", "side must be white or black")
                    target = read.get("target")
                    if not isinstance(target, str) or not 2 <= len(target) <= 3:
                        _fail(f"$.piece_reads[{key!r}]", "target must be a square name")
                    victim = read.get("victim")
                    if victim is not None and (not isinstance(victim, str) or len(victim) != 1):
                        _fail(f"$.piece_reads[{key!r}]", "victim must be a piece symbol or null")
                    if read.get("kind") not in ("capture", "check", "mate"):
                        _fail(f"$.piece_reads[{key!r}]", "kind must be capture/check/mate")
                    if read.get("semantic") not in ("threat", "recapture", "check"):
                        _fail(
                            f"$.piece_reads[{key!r}]",
                            "semantic must be threat/recapture/check",
                        )

    clusters = data.get("clusters")
    if clusters is not None:
        if not isinstance(clusters, list):
            _fail("$.clusters", "must be an array")
        for idx, cluster in enumerate(clusters):
            path = f"$.clusters[{idx}]"
            _check_keys(
                cluster,
                {"from", "to", "count", "total_cp", "plies"},
                {"from", "to", "count", "total_cp", "plies"},
                path,
            )
            if not isinstance(cluster["from"], int) or cluster["from"] < 1:
                _fail(f"{path}.from", "must be an integer >= 1")
            if not isinstance(cluster["to"], int) or cluster["to"] < cluster["from"]:
                _fail(f"{path}.to", "must be an integer >= from")
            if not isinstance(cluster["count"], int) or cluster["count"] < 3:
                _fail(f"{path}.count", "must be an integer >= 3")
            if not isinstance(cluster["total_cp"], (int, float)):
                _fail(f"{path}.total_cp", "must be a number")
            # 2.2/D32: the ply list must describe exactly the run it summarises.
            plies = cluster["plies"]
            if not isinstance(plies, list) or len(plies) != cluster["count"]:
                _fail(f"{path}.plies", "must list one ply per counted move")
            if not all(isinstance(p, int) and p >= 1 for p in plies):
                _fail(f"{path}.plies", "must contain positive integers")
            if plies[0] != cluster["from"] or plies[-1] != cluster["to"]:
                _fail(f"{path}.plies", "must start at `from` and end at `to`")

    fen_before = data.get("fen_before")
    if fen_before is not None:
        if not isinstance(fen_before, dict):
            _fail("$.fen_before", "must be an object")
        for key, fen in fen_before.items():
            if not re.fullmatch(r"[1-9]\d*", str(key)):
                _fail(f"$.fen_before[{key!r}]", "key must be a ply number")
            if not isinstance(fen, str) or len(fen.split()) < 4:
                _fail(f"$.fen_before[{key!r}]", "must be a FEN string")

    report = data.get("report")
    if report is not None:
        if not isinstance(report, str):
            _fail("$.report", "must be a string or null")
        if len(report) > MAX_REPORT_CHARS:
            _fail("$.report", f"must be <= {MAX_REPORT_CHARS} chars")

    llm = data.get("llm")
    if llm is not None:
        _check_keys(llm, {"status", "provider"}, {"status", "provider", "reason"}, "$.llm")
        if llm["status"] not in ("ok", "degraded", "failed"):
            _fail("$.llm.status", "must be ok/degraded/failed")
        if not isinstance(llm["provider"], str):
            _fail("$.llm.provider", "must be a string")


def compact_size(data: dict) -> int:
    """Characters of the minified JSON — the number used in the size budget."""
    return len(json.dumps(data, ensure_ascii=False, separators=(",", ":")))
