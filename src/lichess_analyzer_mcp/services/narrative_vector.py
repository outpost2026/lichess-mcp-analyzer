"""Deterministic narrative fact vector (derived projection, not a new report).

The vector is the single structured source for the LLM fact pack. Every fact
carries a stable id, a source reference, and an explicit status (measured /
derived / hypothesis). `render_fact_pack_v2()` is the only prompt renderer, so
the text prompt and the machine-readable facts cannot drift apart.

This is a view over deterministic analysis fields, not another persisted
report contract. `narrative_vector_hash()` hashes the actual facts of one game,
which is distinct from the contract/code hash in `narrative_v2`.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from collections.abc import Iterable, Mapping
from typing import Any

from lichess_analyzer_mcp.services.narrative_v2 import (
    CLASS_CS,
    COLOR_CS,
    OUTCOME_CS,
    OUTCOME_DETAIL_CS,
    PATTERN_CS,
    PHASE_CS,
    TERMINATION_CS,
    _DECISIVE_IMPACTS,
    _IMPACT_CS,
    _clean_mechanism,
    _format_pv,
    _pct,
    _swing,
    move_label,
    player_outcome,
)
from lichess_analyzer_mcp.models.game import PHASE_METHOD_DEFAULT, effective_phase_of
from lichess_analyzer_mcp.services.move_quality import (  # noqa: F401
    build_positive_profile,  # re-export: existing tests/import path
)

NARRATIVE_VECTOR_SCHEMA = "narrative_fact_vector"
NARRATIVE_VECTOR_VERSION = "0.4"
FACT_STATUSES = frozenset({"measured", "derived", "hypothesis"})
_POSITIVE_PROFILE_KEYS = ("best", "good", "inaccuracy", "mistake", "blunder")
_DEEP_PAWN_TAG_CS = {
    "isolated_pawn": "izolovaný pěšec",
    "doubled_pawns": "zdvojené pěšce",
    "passed_pawn": "volný pěšec",
    "open_file": "otevřený sloupec",
    "semi_open_file": "polootevřený sloupec",
    "king_in_center": "král v centru",
}
_TACTICAL_MOTIF_CS = {
    "fork": "vidlička",
    "pin": "svázání",
    "skewer": "napadení skrz figuru",
    "discovered_attack": "odkrytý útok",
    "discovered_check": "odkrytý šach",
    "double_check": "dvojí šach",
    "hanging_piece": "nechráněná figura",
    "back_rank_mate": "mat na základní řadě",
}
_PIECE_NAME_CS = {"K": "král", "Q": "dáma", "R": "věž", "B": "střelec", "N": "jezdec", "P": "pěšec"}
_PIECE_ACC_CS = {
    "K": "krále",
    "Q": "dámu",
    "R": "věž",
    "B": "střelce",
    "N": "jezdce",
    "P": "pěšce",
}
_PIECE_GEN_CS = {
    "K": "krále",
    "Q": "dámy",
    "R": "věže",
    "B": "střelce",
    "N": "jezdce",
    "P": "pěšce",
}
# Motif lines cost tokens; turning points come first.
_MAX_TACTIC_LINES = 6
_DEEP_TERMINAL_CS = {
    "mate_for_mover": "hráč na konci větve matuje",
    "mate_against": "hráč je na konci větve matován",
    "check": "šach na konci větve",
    "draw": "remízový konec větve",
    "none": "bez matu i šachu na konci větve",
}


def _flagged_phase(move: Mapping[str, Any]) -> str:
    """Effective phase for a flagged-move dict (matches detectors/phase_stats)."""
    return effective_phase_of(
        str(move.get("segment") or move.get("phase") or ""),
        str(move.get("phase_method") or PHASE_METHOD_DEFAULT),
        str(move.get("chess_phase") or ""),
    )


def _add(
    facts: list[dict[str, Any]],
    entity: str,
    claim: str,
    value: Any,
    *,
    kind: str,
    source: str,
    status: str = "measured",
) -> None:
    if status not in FACT_STATUSES:
        raise ValueError(f"unknown fact status {status!r}")
    facts.append(
        {
            "id": f"{entity}.{claim}",
            "entity": entity,
            "kind": kind,
            "claim": claim,
            "value": value,
            "source": source,
            "status": status,
        }
    )


def _gap(
    gaps: list[dict[str, Any]],
    entity: str,
    claim: str,
    reason: Any,
    *,
    source: str,
) -> None:
    gaps.append(
        {
            "id": f"{entity}.{claim}",
            "entity": entity,
            "claim": claim,
            "reason": str(reason),
            "source": source,
        }
    )


def _deep_ply_key(value: Any) -> tuple[int, str]:
    text = str(value)
    return (int(text), text) if text.isdigit() else (10**9, text)


def _add_deep_facts(
    facts: list[dict[str, Any]],
    gaps: list[dict[str, Any]],
    deep_facts: Mapping[str, Any] | None,
) -> None:
    """Append optional deep-only facts; compact vectors pass None unchanged."""
    if not isinstance(deep_facts, Mapping):
        return
    raw_flags = deep_facts.get("flags")
    if not isinstance(raw_flags, Mapping):
        return
    for key in sorted(raw_flags, key=_deep_ply_key):
        item = raw_flags.get(key)
        if not isinstance(item, Mapping):
            continue
        ply_raw = item.get("ply", key)
        if isinstance(ply_raw, bool) or not isinstance(ply_raw, int):
            text = str(ply_raw)
            if not text.isdigit():
                continue
            ply_raw = int(text)
        ply = int(ply_raw)
        san = str(item.get("san") or "")
        entity = f"deep.{ply}"
        snapshot = item.get("snapshot")
        if isinstance(snapshot, Mapping):
            if san:
                _add(
                    facts,
                    entity,
                    "move_label",
                    move_label(ply, san),
                    kind="deep_position",
                    source=f"deep_facts.flags[{ply}].san",
                    status="derived",
                )
            balance = snapshot.get("material_balance_mover_cp")
            if isinstance(balance, (int, float)) and not isinstance(balance, bool):
                _add(
                    facts,
                    entity,
                    "material_balance_mover_pawns",
                    round(float(balance) / 100.0, 1),
                    kind="deep_position",
                    source=f"deep_facts.flags[{ply}].snapshot.material_balance_mover_cp",
                    status="derived",
                )
            tags = snapshot.get("pawn_structure_tags")
            if isinstance(tags, list):
                clean = [
                    str(tag) for tag in tags if isinstance(tag, str) and tag in _DEEP_PAWN_TAG_CS
                ]
                pawn_tags = [tag for tag in clean if tag != "king_in_center"]
                _add(
                    facts,
                    entity,
                    "pawn_structure_tags",
                    clean,
                    kind="deep_position",
                    source=f"deep_facts.flags[{ply}].snapshot.pawn_structure_tags",
                    status="derived",
                )
                _add(
                    facts,
                    entity,
                    "pawn_structure_labels",
                    ", ".join(_DEEP_PAWN_TAG_CS[tag] for tag in pawn_tags) or "žádné",
                    kind="deep_position",
                    source="derived:_DEEP_PAWN_TAG_CS(pawn_structure_tags)",
                    status="derived",
                )
                if "king_in_center" in clean:
                    _add(
                        facts,
                        entity,
                        "king_placement_label",
                        _DEEP_PAWN_TAG_CS["king_in_center"],
                        kind="deep_position",
                        source="derived:_DEEP_PAWN_TAG_CS(king_in_center)",
                        status="derived",
                    )
        horizon = item.get("pv_horizon")
        if not isinstance(horizon, Mapping):
            continue
        for side, prefix, offset, source_key in (
            ("best", "best", 0, "engine_lines"),
            ("played", "played", 1, "pv_played"),
        ):
            line = horizon.get(side)
            if not isinstance(line, Mapping):
                continue
            if line.get("available") is not True:
                _gap(
                    gaps,
                    entity,
                    f"{prefix}_horizon_unavailable",
                    str(line.get("reason") or "unavailable"),
                    source=f"deep_facts.flags[{ply}].pv_horizon.{side}.{source_key}",
                )
                continue
            raw_line = line.get("line")
            if isinstance(raw_line, list):
                sans = [str(san) for san in raw_line if isinstance(san, str) and san]
                formatted = _format_pv(ply + offset, sans)
                if formatted:
                    _add(
                        facts,
                        entity,
                        f"{prefix}_horizon_line",
                        formatted,
                        kind="deep_pv_horizon",
                        source=f"deep_facts.flags[{ply}].pv_horizon.{side}.line",
                        status="derived",
                    )
            for claim, source_field in (
                ("material_delta_mover_pawns", "material_delta_mover_cp"),
                ("horizon_plies", "horizon_plies"),
            ):
                value = line.get(source_field)
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    continue
                if claim == "material_delta_mover_pawns":
                    value = round(float(value) / 100.0, 1)
                _add(
                    facts,
                    entity,
                    f"{prefix}_{claim}",
                    value,
                    kind="deep_pv_horizon",
                    source=f"deep_facts.flags[{ply}].pv_horizon.{side}.{source_field}",
                    status="derived",
                )
            basis = line.get("basis")
            if isinstance(basis, str) and basis:
                _add(
                    facts,
                    entity,
                    f"{prefix}_horizon_basis",
                    basis,
                    kind="deep_pv_horizon",
                    source=f"deep_facts.flags[{ply}].pv_horizon.{side}.basis",
                    status="derived",
                )
            terminal = line.get("terminal")
            if isinstance(terminal, str) and terminal:
                _add(
                    facts,
                    entity,
                    f"{prefix}_terminal",
                    terminal,
                    kind="deep_pv_horizon",
                    source=f"deep_facts.flags[{ply}].pv_horizon.{side}.terminal",
                    status="derived",
                )
                _add(
                    facts,
                    entity,
                    f"{prefix}_terminal_label",
                    _DEEP_TERMINAL_CS.get(terminal, terminal),
                    kind="deep_pv_horizon",
                    source=f"derived:_DEEP_TERMINAL_CS(pv_horizon.{side}.terminal)",
                    status="derived",
                )
            if line.get("partial") is True and line.get("reason"):
                _gap(
                    gaps,
                    entity,
                    f"{prefix}_horizon_partial",
                    str(line["reason"]),
                    source=f"deep_facts.flags[{ply}].pv_horizon.{side}.reason",
                )
    history = deep_facts.get("history")
    if isinstance(history, Mapping) and history.get("used") is True:
        if history.get("available") is not True or not history.get("prior_games"):
            _gap(
                gaps,
                "deep.history",
                "unavailable",
                "no_prior_valid_history",
                source="deep_facts.history.available",
            )
        else:
            prior_games = history.get("prior_games")
            if isinstance(prior_games, int) and not isinstance(prior_games, bool):
                _add(
                    facts,
                    "deep.history",
                    "prior_games",
                    prior_games,
                    kind="deep_history",
                    source="deep_facts.history.prior_games",
                    status="derived",
                )
            rows = history.get("patterns")
            if isinstance(rows, list):
                for row in rows[:3]:
                    if not isinstance(row, Mapping):
                        continue
                    pid = str(row.get("pattern_id") or "").strip()
                    prior = row.get("prior_games")
                    if not pid or isinstance(prior, bool) or not isinstance(prior, int):
                        continue
                    entity = f"deep.history.{pid}"
                    label = PATTERN_CS.get(pid, str(row.get("pattern_name") or pid))
                    _add(
                        facts,
                        entity,
                        "pattern_label",
                        label,
                        kind="deep_history",
                        source=f"deep_facts.history.patterns[{pid}].pattern_id",
                        status="derived",
                    )
                    _add(
                        facts,
                        entity,
                        "prior_games",
                        prior,
                        kind="deep_history",
                        source=f"deep_facts.history.patterns[{pid}].prior_games",
                        status="derived",
                    )
                    phase = row.get("dominant_phase")
                    if isinstance(phase, str) and phase in PHASE_CS:
                        _add(
                            facts,
                            entity,
                            "dominant_phase_label",
                            PHASE_CS[phase],
                            kind="deep_history",
                            source=f"deep_facts.history.patterns[{pid}].dominant_phase",
                            status="derived",
                        )


def _cz_join(parts: list[str]) -> str:
    clean = [part for part in parts if part]
    if not clean:
        return "?"
    if len(clean) == 1:
        return clean[0]
    return ", ".join(clean[:-1]) + " a " + clean[-1]


def _piece_phrase(info: Any, case: str = "nom") -> str:
    if not isinstance(info, Mapping):
        return "figura"
    piece = str(info.get("piece") or "?").upper()
    name = _PIECE_NAME_CS.get(piece, str(info.get("piece") or "figura"))
    color = str(info.get("color") or "").lower()
    if color not in ("white", "black"):
        return name
    feminine = name in ("dáma", "věž")
    if case == "acc":
        adjective = (
            ("bílou" if color == "white" else "černou")
            if feminine
            else ("bílého" if color == "white" else "černého")
        )
        name = _PIECE_ACC_CS.get(piece, name)
    else:
        adjective = (
            ("bílá" if color == "white" else "černá")
            if feminine
            else ("bílý" if color == "white" else "černý")
        )
    return f"{adjective} {name}"


def _piece_at(info: Any, case: str = "nom") -> str:
    if not isinstance(info, Mapping):
        return "figura"
    square = str(info.get("square") or "?")
    return f"{_piece_phrase(info, case)} na {square}"


def _moved_phrase(moved: Any) -> str:
    if not isinstance(moved, Mapping):
        return "přesunu figury"
    piece = str(moved.get("piece") or "?").upper()
    name = _PIECE_GEN_CS.get(piece, "figury")
    return f"tahu {name} z {moved.get('from', '?')} na {moved.get('to', '?')}"


def _tactical_witness_phrase(motif: str, witness: Any) -> str:
    if not isinstance(witness, Mapping):
        return ""
    if motif == "fork":
        targets: list[str] = []
        for target in witness.get("targets") or []:
            if not isinstance(target, Mapping):
                continue
            # "attacked" targets are defended or too cheap: not part of the fork.
            if target.get("kind") == "attacked":
                continue
            if target.get("kind") == "check":
                targets.append(f"krále na {target.get('square', '?')}")
            else:
                targets.append(_piece_at(target, "acc"))
        if not targets:
            return ""
        return f"{_piece_at(witness.get('attacker'))} útočí současně na {_cz_join(targets)}."
    if motif == "pin":
        slider = _piece_at(witness.get("slider"))
        front = _piece_at(witness.get("front"), "acc")
        back_info = witness.get("back")
        back_square = back_info.get("square", "?") if isinstance(back_info, Mapping) else "?"
        if witness.get("subtype") == "absolute":
            phrase = f"{slider} váže {front} před králem na {back_square}."
        else:
            phrase = (
                f"{slider} váže {front}; na stejné linii dál stojí cennější {_piece_at(back_info)}."
            )
        return phrase + _threat_phrase(witness)
    if motif == "skewer":
        return (
            f"{_piece_at(witness.get('slider'))} napadá {_piece_at(witness.get('front'), 'acc')}; "
            f"na stejné linii dál stojí {_piece_at(witness.get('back'))}." + _threat_phrase(witness)
        )
    if motif == "discovered_attack":
        return (
            f"po {_moved_phrase(witness.get('moved'))} se otevřela linie a "
            f"{_piece_at(witness.get('slider'))} útočí na "
            f"{_piece_at(witness.get('target'), 'acc')} (hrozba braní, ne vynucený zisk)."
        )
    if motif == "discovered_check":
        target_info = witness.get("target")
        target_square = target_info.get("square", "?") if isinstance(target_info, Mapping) else "?"
        return (
            f"po {_moved_phrase(witness.get('moved'))} dává "
            f"{_piece_at(witness.get('slider'))} odkrytý šach králi na {target_square}."
        )
    if motif == "double_check":
        checkers = [
            _piece_at(checker)
            for checker in witness.get("checkers") or []
            if isinstance(checker, Mapping)
        ]
        return f"po tahu dávají šach současně {_cz_join(checkers)}."
    if motif == "hanging_piece":
        phrase = (
            f"{_piece_at(witness.get('attacker'))} napadá {_piece_at(witness.get('target'), 'acc')}"
        )
        if _is_defended(witness):
            return phrase + "; cíl je krytý, ale výměna vychází pro útočníka (hrozba, ne zisk)."
        return phrase + " (hrozba braní, ne vynucený zisk)."
    if motif == "back_rank_mate":
        raw_king = witness.get("king")
        king = raw_king if isinstance(raw_king, Mapping) else {}
        return f"mat na základní řadě proti králi na {king.get('square', '?')}."
    return ""


def _threat_phrase(witness: Mapping[str, Any]) -> str:
    threat = witness.get("threat")
    if not isinstance(threat, Mapping) or not isinstance(threat.get("attacker"), Mapping):
        return ""
    return (
        f" Hrozí braní na {threat.get('target', '?')} "
        f"({_piece_at(threat.get('attacker'))}), zisk ale není vynucený."
    )


def _is_defended(witness: Any) -> bool:
    if not isinstance(witness, Mapping):
        return False
    defenders = witness.get("defenders")
    return isinstance(defenders, int) and defenders > 0


def _engine_reply_label(move: Mapping[str, Any], ply: int, san: str) -> str:
    """Numbered opponent reply that carries an `allowed` motif (line starting with the move)."""
    for line in move.get("engine_lines") or []:
        pv = line.get("pv") if isinstance(line, Mapping) else None
        if isinstance(pv, list) and len(pv) > 1 and str(pv[0]).rstrip("+#") == san.rstrip("+#"):
            return move_label(ply + 1, pv[1])
    return ""


def _drop_duplicate_hanging(raw: list[Any]) -> list[Any]:
    """A discovered attack also registers as hanging_piece on the same target."""
    discovered = {
        str((hit.get("witness") or {}).get("target", {}).get("square"))
        for hit in raw
        if isinstance(hit, Mapping) and hit.get("motif") == "discovered_attack"
    }
    return [
        hit
        for hit in raw
        if not (
            isinstance(hit, Mapping)
            and hit.get("motif") == "hanging_piece"
            and str((hit.get("witness") or {}).get("target", {}).get("square")) in discovered
        )
    ]


def _add_tactical_motif_facts(
    facts: list[dict[str, Any]], moves: Iterable[Mapping[str, Any]]
) -> None:
    """Map D65 tactical_motifs witnesses to readable Czech facts (role-aware)."""
    for move in moves:
        tactics = move.get("tactical_motifs")
        if not isinstance(tactics, Mapping):
            continue
        ply_raw = move.get("ply")
        if isinstance(ply_raw, bool) or not isinstance(ply_raw, int):
            continue
        ply = ply_raw
        san = str(move.get("san") or move.get("move_san") or "?")
        best_san = str(move.get("best_move_san") or "")
        for role in ("executed", "missed", "allowed"):
            raw_hits = tactics.get(role)
            if not isinstance(raw_hits, list):
                continue
            grouped: dict[str, list[dict[str, Any]]] = {}
            for hit in _drop_duplicate_hanging(raw_hits):
                if not isinstance(hit, Mapping):
                    continue
                motif = str(hit.get("motif") or "")
                if motif not in _TACTICAL_MOTIF_CS:
                    continue
                grouped.setdefault(motif, []).append(dict(hit))
            for motif, group in sorted(grouped.items()):
                phrases = [
                    phrase
                    for phrase in (
                        _tactical_witness_phrase(motif, hit.get("witness")) for hit in group
                    )
                    if phrase
                ]
                if not phrases:
                    continue
                label = _TACTICAL_MOTIF_CS[motif]
                if motif == "hanging_piece" and all(
                    _is_defended(hit.get("witness")) for hit in group
                ):
                    label = "napadení kryté figury"
                if role == "executed":
                    intro = f"Tvůj tah {move_label(ply, san)} vytvořil motiv {label}: "
                elif role == "missed":
                    if best_san:
                        intro = (
                            f"Správný tah {move_label(ply, best_san)} by vytvořil motiv {label}: "
                        )
                    else:
                        intro = f"Motiv {label} by mohl vytvořit správný tah: "
                else:
                    reply = _engine_reply_label(move, ply, san)
                    how = f" odpovědí {reply}" if reply else ""
                    intro = (
                        f"Po tvém tahu {move_label(ply, san)} může soupeř{how} "
                        f"(možné pokračování) vytvořit motiv {label}: "
                    )
                entity = f"tactic.{ply}.{role}.{motif}"
                source = f"flagged_moves[ply={ply}].tactical_motifs.{role}[motif={motif}]"
                _add(
                    facts,
                    entity,
                    "summary",
                    intro + " ".join(phrases),
                    kind="tactical_motif",
                    source=source,
                    status="derived",
                )
                for key in ("rule_id", "kb_version", "basis"):
                    values = sorted({str(hit.get(key) or "") for hit in group if hit.get(key)})
                    if values:
                        _add(
                            facts,
                            entity,
                            key,
                            ", ".join(values),
                            kind="tactical_motif",
                            source=f"{source}[].{key}",
                            status="derived",
                        )


def _add_repertoire_facts(
    facts: list[dict[str, Any]], repertoire_match: Mapping[str, Any] | None
) -> None:
    """Gambit KB context facts (v3 BUG-05); context, never an excuse for other errors."""
    if not isinstance(repertoire_match, Mapping) or not repertoire_match.get("id"):
        return
    entry_id = str(repertoire_match.get("id") or "")
    name = str(repertoire_match.get("name_cs") or entry_id)
    _add(
        facts,
        "repertoire",
        "id",
        entry_id,
        kind="repertoire_match",
        source="repertoire_match.id",
    )
    _add(
        facts,
        "repertoire",
        "name_cs",
        name,
        kind="repertoire_match",
        source="repertoire_match.name_cs",
    )
    gambit_ply = repertoire_match.get("gambit_ply")
    if isinstance(gambit_ply, int) and not isinstance(gambit_ply, bool) and gambit_ply > 0:
        _add(
            facts,
            "repertoire",
            "gambit_ply",
            gambit_ply,
            kind="repertoire_match",
            source="repertoire_match.gambit_ply",
        )
    for key in ("strategic_idea_cs", "common_pitfall_cs", "matched_by"):
        value = str(repertoire_match.get(key) or "").strip()
        if value:
            _add(
                facts,
                "repertoire",
                key,
                value,
                kind="repertoire_match",
                source=f"repertoire_match.{key}",
            )
    squares = [
        str(square)
        for square in (repertoire_match.get("key_squares") or [])
        if isinstance(square, str) and square
    ]
    if squares:
        _add(
            facts,
            "repertoire",
            "key_squares_text",
            ", ".join(squares),
            kind="repertoire_match",
            source="repertoire_match.key_squares",
            status="derived",
        )
    motifs = [
        str(motif)
        for motif in (repertoire_match.get("typical_motifs") or [])
        if isinstance(motif, str) and motif
    ]
    if motifs:
        _add(
            facts,
            "repertoire",
            "typical_motifs_text",
            ", ".join(motifs),
            kind="repertoire_match",
            source="repertoire_match.typical_motifs",
            status="derived",
        )


def _add_comeback_facts(
    facts: list[dict[str, Any]], points: Iterable[Mapping[str, Any]] | None
) -> None:
    """Observed post-blunder comeback points (v3 BUG-02), max 2."""
    rows = [point for point in (points or []) if isinstance(point, Mapping)][:2]
    if not rows:
        return
    _add(
        facts,
        "comeback",
        "count",
        len(rows),
        kind="comeback",
        source="derived:comeback_turning_points",
        status="derived",
    )
    primary_ply = rows[0].get("primary_blunder_ply")
    primary_san = str(rows[0].get("primary_blunder_san") or "")
    if (
        isinstance(primary_ply, int)
        and not isinstance(primary_ply, bool)
        and primary_ply > 0
        and primary_san
    ):
        _add(
            facts,
            "comeback",
            "primary_blunder_label",
            move_label(primary_ply, primary_san),
            kind="comeback",
            source="comeback_turning_points[0].primary_blunder_ply/san",
            status="derived",
        )
    for index, point in enumerate(rows, 1):
        ply = point.get("ply")
        san = str(point.get("san") or "")
        if isinstance(ply, bool) or not isinstance(ply, int) or ply <= 0 or not san:
            continue
        entity = f"comeback.{index}"
        source_prefix = f"comeback_turning_points[{index - 1}]"
        _add(
            facts,
            entity,
            "move_label",
            move_label(ply, san),
            kind="comeback",
            source=f"{source_prefix}.ply/san",
            status="derived",
        )
        side = str(point.get("side") or "")
        _add(
            facts,
            entity,
            "side_label",
            "hráč" if side == "player" else "soupeř",
            kind="comeback",
            source=f"{source_prefix}.side",
            status="derived",
        )
        kind = str(point.get("kind") or "")
        _add(
            facts,
            entity,
            "kind_label",
            "taktický tah hráče" if kind == "player_move" else "chyba soupeře",
            kind="comeback",
            source=f"{source_prefix}.kind",
            status="derived",
        )
        swing = point.get("swing_pp")
        if isinstance(swing, (int, float)) and not isinstance(swing, bool):
            _add(
                facts,
                entity,
                "swing_pp",
                round(float(swing), 1),
                kind="comeback",
                source=f"{source_prefix}.swing_pp",
                status="derived",
            )
        for key, claim in (
            ("win_prob_before", "win_prob_before_pct"),
            ("win_prob_after", "win_prob_after_pct"),
        ):
            pct = _pct(point.get(key))
            if pct is not None:
                _add(
                    facts,
                    entity,
                    claim,
                    pct,
                    kind="comeback",
                    source=f"derived:_pct({source_prefix}.{key})",
                    status="derived",
                )
        source = str(point.get("source") or "").strip()
        if source:
            _add(
                facts,
                entity,
                "source",
                source,
                kind="comeback",
                source=f"{source_prefix}.source",
                status="derived",
            )


def build_narrative_vector_v2(
    meta: dict[str, Any],
    moves: Iterable[dict[str, Any]],
    opponent_moves: Iterable[dict[str, Any]] = (),
    *,
    max_turning: int = 3,
    include_pv: bool = False,
    deep_facts: Mapping[str, Any] | None = None,
    deep_fact_version: str | None = None,
    repertoire_match: Mapping[str, Any] | None = None,
    comeback_turning_points: Iterable[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build the versioned fact vector from the same fields as the v2 pack."""
    move_list = [m for m in moves if m.get("ply") is not None]
    opp_list = [m for m in opponent_moves if m.get("ply") is not None]
    facts: list[dict[str, Any]] = []
    gaps: list[dict[str, Any]] = []

    color_raw = str(meta.get("color", "?") or "?")
    color_cs = COLOR_CS.get(color_raw.lower(), color_raw)
    result_raw = meta.get("result", "?")
    outcome = player_outcome(result_raw, color_raw)
    outcome_detail = OUTCOME_DETAIL_CS[outcome].format(color=color_cs)

    _add(facts, "game", "result", result_raw, kind="summary", source="game.result")
    _add(facts, "game", "color", color_raw, kind="summary", source="game.color")
    _add(
        facts,
        "game",
        "color_label",
        color_cs,
        kind="summary",
        source="derived:COLOR_CS(game.color)",
        status="derived",
    )
    _add(
        facts,
        "game",
        "player_result",
        OUTCOME_CS[outcome],
        kind="summary",
        source="derived:player_outcome(game.result, game.color)",
        status="derived",
    )
    _add(
        facts,
        "game",
        "player_result_detail",
        outcome_detail,
        kind="summary",
        source="derived:player_outcome(game.result, game.color)",
        status="derived",
    )
    _add(
        facts,
        "game",
        "opening",
        meta.get("opening", "?"),
        kind="summary",
        source="game.opening",
    )
    _add(
        facts,
        "game",
        "time_control",
        meta.get("time_control", "?"),
        kind="summary",
        source="game.time_control",
    )
    termination = str(meta.get("termination") or "").strip()
    if termination:
        _add(
            facts,
            "game",
            "termination",
            termination,
            kind="summary",
            source="game.termination",
        )

    warning = meta.get("accuracy_warning")
    if warning and "mate" in str(warning):
        _add(
            facts,
            "game",
            "accuracy_warning",
            str(warning),
            kind="summary",
            source="analysis.accuracy_warning",
        )
    elif meta.get("acpl") is not None:
        _add(
            facts,
            "game",
            "acpl",
            meta["acpl"],
            kind="summary",
            source="analysis.acpl",
        )
    if isinstance(meta.get("acpl_capped"), (int, float)) and not isinstance(
        meta.get("acpl_capped"), bool
    ):
        _add(
            facts,
            "game",
            "acpl_capped",
            meta["acpl_capped"],
            kind="summary",
            source="analysis.acpl_capped",
        )
    if isinstance(meta.get("accuracy_capped"), (int, float)) and not isinstance(
        meta.get("accuracy_capped"), bool
    ):
        _add(
            facts,
            "game",
            "accuracy_capped",
            meta["accuracy_capped"],
            kind="summary",
            source="analysis.accuracy_capped",
        )

    stats = meta.get("phase_stats")
    raw_phases_capped = meta.get("phases_capped")
    phases_capped: Mapping[str, Any] = (
        raw_phases_capped if isinstance(raw_phases_capped, Mapping) else {}
    )
    if isinstance(stats, dict) and stats:
        for key in ("opening", "middlegame", "endgame"):
            item = stats.get(key)
            if not isinstance(item, dict):
                continue
            move_count = item.get("move_count")
            if move_count is not None and int(move_count) <= 0:
                continue
            entity = f"phase_profile.{key}"
            if item.get("acpl") is not None:
                _add(
                    facts,
                    entity,
                    "acpl",
                    item["acpl"],
                    kind="phase_profile",
                    source=f"analysis.phase_stats.{key}.acpl",
                    status="derived",
                )
            capped_acpl = phases_capped.get(key)
            if isinstance(capped_acpl, (int, float)) and not isinstance(capped_acpl, bool):
                _add(
                    facts,
                    entity,
                    "acpl_capped",
                    capped_acpl,
                    kind="phase_profile",
                    source=f"analysis.phases_capped.{key}",
                    status="derived",
                )
            if move_count is not None:
                _add(
                    facts,
                    entity,
                    "move_count",
                    move_count,
                    kind="phase_profile",
                    source=f"analysis.phase_stats.{key}.move_count",
                    status="derived",
                )
            if item.get("flagged") is not None:
                _add(
                    facts,
                    entity,
                    "flagged",
                    item["flagged"],
                    kind="phase_profile",
                    source=f"analysis.phase_stats.{key}.flagged",
                    status="derived",
                )

    quality_meta = meta.get("quality")
    quality_meta = quality_meta if isinstance(quality_meta, Mapping) else {}
    player_quality = quality_meta.get("player")
    profile = (
        player_quality
        if isinstance(player_quality, Mapping) and player_quality.get("total")
        else meta.get("positive_profile")
    )
    if isinstance(profile, Mapping) and profile.get("total"):
        _add(
            facts,
            "positive",
            "total",
            int(profile["total"]),
            kind="move_profile",
            source="analysis.moves[].classification",
            status="derived",
        )
        for key in _POSITIVE_PROFILE_KEYS:
            if profile.get(key) is not None:
                _add(
                    facts,
                    "positive",
                    key,
                    int(profile[key]),
                    kind="move_profile",
                    source=f"analysis.moves[].classification={key}",
                    status="derived",
                )
        share = profile.get("quality_share")
        if isinstance(share, (int, float)) and not isinstance(share, bool):
            _add(
                facts,
                "positive",
                "quality_share",
                round(float(share), 4),
                kind="move_profile",
                source="quality.player.quality_share",
                status="derived",
            )
    opponent_quality = quality_meta.get("opponent")
    if isinstance(opponent_quality, Mapping) and opponent_quality.get("total"):
        for key in ("total", "good", "inaccuracy", "mistake", "blunder"):
            value = opponent_quality.get(key)
            if isinstance(value, int) and not isinstance(value, bool):
                _add(
                    facts,
                    "opponent_quality",
                    key,
                    value,
                    kind="move_quality",
                    source=f"quality.opponent.{key}",
                    status="derived",
                )
        share = opponent_quality.get("quality_share")
        if isinstance(share, (int, float)) and not isinstance(share, bool):
            _add(
                facts,
                "opponent_quality",
                "quality_share",
                round(float(share), 4),
                kind="move_quality",
                source="quality.opponent.quality_share",
                status="derived",
            )

    if move_list:
        _add(
            facts,
            "flags",
            "count",
            len(move_list),
            kind="flagged_count",
            source="flagged_moves",
            status="derived",
        )

    # 1) turning points ranked by win-probability swing, never by raw cp.
    turning = sorted(move_list, key=_swing, reverse=True)[:max_turning]
    turning = [m for m in turning if _swing(m) >= 10]
    for m in sorted(turning, key=lambda x: int(x["ply"])):
        ply = int(m["ply"])
        entity = f"turning.{ply}"
        _add(
            facts,
            entity,
            "move_label",
            move_label(ply, m.get("san")),
            kind="turning_point",
            source=f"flagged_moves[ply={ply}].ply+san",
            status="derived",
        )
        if isinstance(m.get("prev_move"), str) and m["prev_move"]:
            _add(
                facts,
                entity,
                "prev_move",
                m["prev_move"],
                kind="turning_point",
                source=f"flagged_moves[ply={ply}].prev_move",
            )
            _add(
                facts,
                entity,
                "prev_move_label",
                move_label(ply - 1, m["prev_move"]),
                kind="turning_point",
                source="derived:move_label(ply-1, prev_move)",
                status="derived",
            )
        before = _pct(m.get("win_prob_before"))
        after = _pct(m.get("win_prob_after"))
        if before is not None:
            _add(
                facts,
                entity,
                "win_prob_before_pct",
                before,
                kind="turning_point",
                source=f"flagged_moves[ply={ply}].win_prob_before",
                status="derived",
            )
        if after is not None:
            _add(
                facts,
                entity,
                "win_prob_after_pct",
                after,
                kind="turning_point",
                source=f"flagged_moves[ply={ply}].win_prob_after",
                status="derived",
            )
        phase_raw = _flagged_phase(m) or "?"
        _add(
            facts,
            entity,
            "phase",
            phase_raw,
            kind="turning_point",
            source=f"flagged_moves[ply={ply}].phase",
        )
        _add(
            facts,
            entity,
            "phase_label",
            PHASE_CS.get(phase_raw, phase_raw),
            kind="turning_point",
            source="derived:PHASE_CS(flagged_moves.phase)",
            status="derived",
        )
        cls_raw = m.get("classification")
        board_phase_raw = m.get("board_phase")
        if isinstance(board_phase_raw, str) and board_phase_raw in PHASE_CS:
            _add(
                facts,
                entity,
                "board_phase",
                board_phase_raw,
                kind="turning_point",
                source=f"flagged_moves[ply={ply}].board_phase",
            )
            _add(
                facts,
                entity,
                "board_phase_label",
                PHASE_CS[board_phase_raw],
                kind="turning_point",
                source="derived:PHASE_CS(flagged_moves.board_phase)",
                status="derived",
            )
        if cls_raw in CLASS_CS:
            _add(
                facts,
                entity,
                "classification",
                str(cls_raw),
                kind="turning_point",
                source=f"flagged_moves[ply={ply}].classification",
            )
            _add(
                facts,
                entity,
                "classification_label",
                CLASS_CS[str(cls_raw)],
                kind="turning_point",
                source="derived:CLASS_CS(flagged_moves.classification)",
                status="derived",
            )
        if m.get("best_move_san"):
            _add(
                facts,
                entity,
                "best_move_san",
                m["best_move_san"],
                kind="turning_point",
                source=f"flagged_moves[ply={ply}].best_move_san",
            )
        if m.get("played_rank"):
            _add(
                facts,
                entity,
                "played_rank",
                m["played_rank"],
                kind="turning_point",
                source=f"flagged_moves[ply={ply}].played_rank",
            )
        motif_raw = m.get("motif")
        if motif_raw:
            _add(
                facts,
                entity,
                "structural_motif_type",
                str(motif_raw),
                kind="turning_point",
                source=f"flagged_moves[ply={ply}].motif (legacy motif_type)",
            )
        if m.get("mate_missed"):
            _add(
                facts,
                entity,
                "mate_missed",
                m["mate_missed"],
                kind="turning_point",
                source=f"flagged_moves[ply={ply}].mate_missed",
            )
        if m.get("in_check_before"):
            _add(
                facts,
                entity,
                "in_check_before",
                m["in_check_before"],
                kind="turning_point",
                source=f"flagged_moves[ply={ply}].in_check_before",
            )
        mechanism = _clean_mechanism(m.get("explanation"))
        if mechanism:
            _add(
                facts,
                entity,
                "mechanism",
                mechanism,
                kind="turning_point",
                source=f"flagged_moves[ply={ply}].explanation (sanitized)",
                status="derived",
            )
        if include_pv:
            lines = m.get("engine_lines") or []
            best_pv: list[Any] = []
            if isinstance(lines, list) and lines and isinstance(lines[0], dict):
                best_pv = lines[0].get("pv") or []
            if best_pv:
                best_line = _format_pv(ply, best_pv)
                if best_line:
                    _add(
                        facts,
                        entity,
                        "engine_lines_pv",
                        best_line,
                        kind="turning_point",
                        source=f"flagged_moves[ply={ply}].engine_lines[0].pv",
                        status="derived",
                    )
            played_pv = m.get("pv_played") or []
            if played_pv and m.get("pv_played_unavailable") is None:
                played_line = _format_pv(ply + 1, played_pv)
                if played_line:
                    _add(
                        facts,
                        entity,
                        "played_pv",
                        played_line,
                        kind="turning_point",
                        source=f"flagged_moves[ply={ply}].pv_played",
                        status="derived",
                    )
        if m.get("pv_played_unavailable") is not None:
            _gap(
                gaps,
                entity,
                "played_pv_unavailable",
                m.get("pv_played_unavailable"),
                source=f"flagged_moves[ply={ply}].pv_played_unavailable",
            )

    # 1b) decisive impact that the swing filter may have dropped.
    decisive = [m for m in move_list if m.get("game_impact") in _DECISIVE_IMPACTS]
    turning_plies = {int(m["ply"]) for m in turning}
    for m in [x for x in decisive if int(x["ply"]) not in turning_plies][:2]:
        ply = int(m["ply"])
        entity = f"decisive.{ply}"
        _add(
            facts,
            entity,
            "move_label",
            move_label(ply, m.get("san")),
            kind="decisive_point",
            source=f"flagged_moves[ply={ply}].ply+san",
            status="derived",
        )
        impact_raw = str(m.get("game_impact"))
        _add(
            facts,
            entity,
            "game_impact",
            impact_raw,
            kind="decisive_point",
            source=f"flagged_moves[ply={ply}].game_impact",
        )
        _add(
            facts,
            entity,
            "impact_label",
            _IMPACT_CS.get(impact_raw, "změna průběhu"),
            kind="decisive_point",
            source="derived:_IMPACT_CS(flagged_moves.game_impact)",
            status="derived",
        )
        if m.get("best_move_san"):
            _add(
                facts,
                entity,
                "best_move_san",
                m["best_move_san"],
                kind="decisive_point",
                source=f"flagged_moves[ply={ply}].best_move_san",
            )
        if m.get("pv_played_unavailable") is not None:
            _gap(
                gaps,
                entity,
                "played_pv_unavailable",
                m.get("pv_played_unavailable"),
                source=f"flagged_moves[ply={ply}].pv_played_unavailable",
            )

    # 1c) qualitative PV board facts. Coordinates belong to the PV branch.
    reads = meta.get("piece_reads")
    if isinstance(reads, dict):
        by_ply = {int(m["ply"]): m.get("san") for m in move_list if m.get("ply") is not None}

        def _read_key(value: Any) -> int:
            text = str(value)
            return int(text) if text.isdigit() else 0

        for key in sorted(reads, key=_read_key)[:2]:
            if not str(key).isdigit():
                continue
            ply = int(key)
            items = reads[key]
            if not isinstance(items, list) or not by_ply.get(ply):
                continue
            threat = next(
                (r for r in items if isinstance(r, dict) and r.get("semantic") == "threat"),
                None,
            )
            if not isinstance(threat, dict) or not threat.get("th"):
                continue
            entity = f"piece_read.{ply}"
            _add(
                facts,
                entity,
                "move_label",
                move_label(ply, by_ply[ply]),
                kind="piece_read",
                source=f"flagged_moves[ply={ply}].ply+san",
                status="derived",
            )
            _add(
                facts,
                entity,
                "threat",
                threat["th"],
                kind="piece_read",
                source=f"piece_reads[ply={key}][semantic=threat].th",
            )
            if threat.get("sq"):
                _add(
                    facts,
                    entity,
                    "square",
                    threat["sq"],
                    kind="piece_read",
                    source=f"piece_reads[ply={key}][semantic=threat].sq",
                )

    # 2) opponent errors the player did not punish.
    missed: list[tuple[dict[str, Any], dict[str, Any]]] = []
    by_ply = {int(m["ply"]): m for m in move_list}
    for o in sorted(opp_list, key=_swing, reverse=True):
        if _swing(o) < 15:
            continue
        reply = by_ply.get(int(o["ply"]) + 1)
        if reply is not None and _swing(reply) >= 10:
            missed.append((o, reply))
    if missed:
        for o, r in missed[:2]:
            o_ply = int(o["ply"])
            r_ply = int(r["ply"])
            entity = f"missed.{o_ply}.{r_ply}"
            _add(
                facts,
                entity,
                "opponent_move_label",
                move_label(o_ply, o.get("san")),
                kind="missed_opportunity",
                source=f"opponent_moves[ply={o_ply}].ply+san",
                status="derived",
            )
            _add(
                facts,
                entity,
                "opponent_san",
                o.get("san"),
                kind="missed_opportunity",
                source=f"opponent_moves[ply={o_ply}].san",
            )
            _add(
                facts,
                entity,
                "reply_move_label",
                move_label(r_ply, r.get("san")),
                kind="missed_opportunity",
                source=f"flagged_moves[ply={r_ply}].ply+san",
                status="derived",
            )
            _add(
                facts,
                entity,
                "reply_san",
                r.get("san"),
                kind="missed_opportunity",
                source=f"flagged_moves[ply={r_ply}].san",
            )
            if r.get("best_move_san"):
                _add(
                    facts,
                    entity,
                    "reply_best_move_san",
                    r["best_move_san"],
                    kind="missed_opportunity",
                    source=f"flagged_moves[ply={r_ply}].best_move_san",
                )

    # 3) error profile: counts are derived measurements, patterns are hypotheses.
    if move_list:
        by_class = Counter(m.get("classification") for m in move_list if m.get("classification"))
        for cls_key in ("blunder", "mistake", "inaccuracy"):
            count = by_class.get(cls_key)
            if count:
                _add(
                    facts,
                    f"error_profile.by_class.{cls_key}",
                    "count",
                    count,
                    kind="error_profile",
                    source="flagged_moves[].classification",
                    status="derived",
                )
        by_phase = Counter(_flagged_phase(m) for m in move_list)
        for phase_key in ("opening", "middlegame", "endgame"):
            count = by_phase.get(phase_key)
            if count:
                _add(
                    facts,
                    f"error_profile.by_phase.{phase_key}",
                    "count",
                    count,
                    kind="error_profile",
                    source="flagged_moves[].phase",
                    status="derived",
                )
        leaders = by_phase.most_common(2)
        if leaders and (len(leaders) == 1 or leaders[0][1] > leaders[1][1]):
            phase, count = leaders[0]
            _add(
                facts,
                "error_profile",
                "most_common_phase",
                {"phase": phase, "count": count},
                kind="error_profile",
                source="derived:Counter(flagged_moves[].phase).most_common(1)",
                status="derived",
            )
    hypotheses = meta.get("pattern_hypotheses") or []
    if isinstance(hypotheses, list):
        seen_labels: set[str] = set()
        order = 0
        for item in hypotheses[:2]:
            if not isinstance(item, dict):
                continue
            pattern_id = str(item.get("pattern_id") or "")
            label = PATTERN_CS.get(pattern_id)
            if not label or label in seen_labels:
                continue
            seen_labels.add(label)
            order += 1
            _add(
                facts,
                f"pattern_hypothesis.{pattern_id or order}",
                "label",
                label,
                kind="pattern_hypothesis",
                source=f"patterns[pattern_id={pattern_id}].pattern_id",
                status="hypothesis",
            )
    coverage = meta.get("pattern_coverage")
    if isinstance(coverage, dict) and coverage.get("flagged") and "matched" in coverage:
        _add(
            facts,
            "pattern_coverage",
            "flagged",
            coverage["flagged"],
            kind="pattern_coverage",
            source="patterns_meta.coverage.flagged",
            status="derived",
        )
        _add(
            facts,
            "pattern_coverage",
            "matched",
            coverage["matched"],
            kind="pattern_coverage",
            source="patterns_meta.coverage.matched",
            status="derived",
        )
    if meta.get("what_worked"):
        worked = meta["what_worked"]
        _add(
            facts,
            "what_worked",
            "phase",
            worked,
            kind="what_worked",
            source="derived:best_phase(analysis.phase_stats)",
            status="derived",
        )
        _add(
            facts,
            "what_worked",
            "phase_label",
            PHASE_CS.get(worked, worked),
            kind="what_worked",
            source="derived:PHASE_CS(what_worked.phase)",
            status="derived",
        )
    if meta.get("clock_note"):
        _add(
            facts,
            "clock",
            "note",
            meta["clock_note"],
            kind="clock",
            source="clock_data.plies",
            status="derived",
        )

    _add_tactical_motif_facts(facts, move_list)
    _add_repertoire_facts(facts, repertoire_match)
    _add_comeback_facts(facts, comeback_turning_points)
    _add_deep_facts(facts, gaps, deep_facts)
    vector: dict[str, Any] = {
        "schema": NARRATIVE_VECTOR_SCHEMA,
        "version": NARRATIVE_VECTOR_VERSION,
        "facts": facts,
        "gaps": gaps,
    }
    if deep_fact_version:
        vector["deep_fact_version"] = str(deep_fact_version)
    vector["hash"] = narrative_vector_hash(vector)
    return vector


def best_phase_key(
    phase_stats: Mapping[str, Any] | None,
    phases_capped: Mapping[str, Any] | None = None,
) -> str:
    """Pick the strongest phase from capped ACPL, not raw mate-outlier ACPL.

    fCCfpmUi D69: raw endgame ACPL 1802 (mate outlier) made `opening` (28.7)
    look strongest even though capped values were endgame 7.2 < opening 28.7.
    Tie-break by fewer flagged moves; `phases_capped` comes from
    `capped_metrics(metric_moves)`.
    """
    phases = {
        str(key): value
        for key, value in (phase_stats or {}).items()
        if isinstance(value, Mapping) and (value.get("move_count") or 0) > 0
    }
    if not phases:
        return ""
    capped = phases_capped if isinstance(phases_capped, Mapping) else {}

    def rank(key: str) -> tuple[float, int, int]:
        raw_acpl = capped.get(key)
        if isinstance(raw_acpl, (int, float)) and not isinstance(raw_acpl, bool):
            acpl = float(raw_acpl)
        else:
            phase_acpl = phases[key].get("acpl")
            if isinstance(phase_acpl, (int, float)) and not isinstance(phase_acpl, bool):
                acpl = float(phase_acpl)
            else:
                acpl = float("inf")
        flagged = phases[key].get("flagged")
        if flagged is None:
            flagged = phases[key].get("errors")
        try:
            errors = int(flagged or 0)
        except (TypeError, ValueError):
            errors = 10**6
        order = ("opening", "middlegame", "endgame")
        return (acpl, errors, order.index(key) if key in order else 99)

    return min(phases, key=rank)


def build_narrative_vector_from_report(
    report: Mapping[str, Any],
    *,
    include_pv: bool = True,
    positive_profile: dict[str, int] | None = None,
    deep_facts: Mapping[str, Any] | None = None,
    deep_fact_version: str | None = None,
) -> dict[str, Any]:
    """Build the vector from a persisted compact 2.9 + detailed 1.2 report."""
    raw_compact = report.get("compact")
    compact: dict[str, Any] = raw_compact if isinstance(raw_compact, dict) else {}
    raw_detailed = report.get("detailed")
    detailed: dict[str, Any] = raw_detailed if isinstance(raw_detailed, dict) else {}
    if not detailed:
        raise ValueError("report has no detailed block")
    raw_game = detailed.get("game")
    game: dict[str, Any] = raw_game if isinstance(raw_game, dict) else {}
    raw_analysis = detailed.get("analysis")
    analysis: dict[str, Any] = raw_analysis if isinstance(raw_analysis, dict) else {}
    raw_compact_game = compact.get("game")
    compact_game: dict[str, Any] = raw_compact_game if isinstance(raw_compact_game, dict) else {}

    result = game.get("result", compact_game.get("result", "?"))
    color = detailed.get("color", compact_game.get("color", "?"))
    opening = game.get("opening", compact_game.get("opening", "?"))
    time_control = game.get("time_control", compact_game.get("time_control", "?"))
    if time_control == "?" and compact_game.get("tc"):
        time_control = compact_game.get("tc")
    termination = game.get("termination", compact_game.get("termination", ""))

    raw_phase_stats = analysis.get("phase_stats")
    phase_stats: dict[str, Any] = raw_phase_stats if isinstance(raw_phase_stats, dict) else {}
    present_phases: dict[str, dict[str, Any]] = {}
    for key, value in phase_stats.items():
        if isinstance(value, dict) and (value.get("move_count") or 0) > 0:
            present_phases[str(key)] = value
    best_phase = best_phase_key(present_phases, analysis.get("phases_capped"))

    raw_patterns = detailed.get("patterns")
    patterns: list[Any] = raw_patterns if isinstance(raw_patterns, list) else []
    pattern_hypotheses: list[dict[str, Any]] = []
    for item in patterns[:2]:
        if isinstance(item, dict):
            pattern_hypotheses.append(
                {
                    "pattern_id": item.get("pattern_id"),
                    "pattern_name": item.get("pattern_name"),
                }
            )
    raw_flagged = detailed.get("flagged_moves")
    flagged: list[dict[str, Any]] = (
        [move for move in raw_flagged if isinstance(move, dict)]
        if isinstance(raw_flagged, list)
        else []
    )
    pattern_coverage = {
        "flagged": len(flagged),
        "matched": sum(1 for move in flagged if move.get("pattern_status") == "matched"),
    }
    meta: dict[str, Any] = {
        "result": result,
        "color": color,
        "opening": opening,
        "time_control": time_control,
        "termination": str(termination or ""),
        "acpl": analysis.get("acpl"),
        "acpl_capped": analysis.get("acpl_capped"),
        "accuracy_capped": analysis.get("accuracy_capped"),
        "accuracy_warning": analysis.get("accuracy_warning") or "none",
        "what_worked": best_phase,
        "phase_stats": phase_stats,
        "phases_capped": analysis.get("phases_capped"),
        "pattern_hypotheses": pattern_hypotheses,
        "pattern_coverage": pattern_coverage,
    }
    if positive_profile:
        meta["positive_profile"] = positive_profile
    quality = analysis.get("quality")
    if not isinstance(quality, dict):
        quality = compact.get("quality")
    if isinstance(quality, dict) and quality:
        meta["quality"] = quality
    piece_reads = compact.get("piece_reads")
    if isinstance(piece_reads, dict):
        meta["piece_reads"] = piece_reads
    repertoire_match = detailed.get("repertoire_match")
    if not isinstance(repertoire_match, Mapping):
        static_repertoire = (
            (detailed.get("game") or {}).get("repertoire_match")
            if isinstance(detailed.get("game"), Mapping)
            else None
        )
        if isinstance(static_repertoire, Mapping):
            repertoire_match = static_repertoire
        elif isinstance(compact_game.get("repertoire_match"), Mapping):
            repertoire_match = compact_game.get("repertoire_match")
    comeback_points = detailed.get("comeback_turning_points")
    if not isinstance(comeback_points, list):
        comeback_points = compact.get("comeback_turning_points")
    return build_narrative_vector_v2(
        meta,
        flagged,
        include_pv=include_pv,
        deep_facts=deep_facts,
        deep_fact_version=deep_fact_version,
        repertoire_match=repertoire_match if isinstance(repertoire_match, Mapping) else None,
        comeback_turning_points=comeback_points if isinstance(comeback_points, list) else None,
    )


def narrative_vector_hash(vector: Mapping[str, Any]) -> str:
    """Canonical content hash of the vector facts/gaps, excluding `hash`."""
    payload: dict[str, Any] = {
        "schema": vector.get("schema"),
        "version": vector.get("version"),
        "facts": sorted(
            vector.get("facts", []),
            key=lambda item: str(item.get("id", "")) if isinstance(item, Mapping) else "",
        ),
        "gaps": sorted(
            vector.get("gaps", []),
            key=lambda item: str(item.get("id", "")) if isinstance(item, Mapping) else "",
        ),
    }
    deep_version = vector.get("deep_fact_version")
    if isinstance(deep_version, str) and deep_version:
        payload["deep_fact_version"] = deep_version
    blob = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


def _fmt_pawns(value: float) -> str:
    return "0.0" if abs(value) < 0.05 else f"{value:+.1f}"


def _groups(vector: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    grouped: dict[str, dict[str, Any]] = {}
    for fact in vector.get("facts", []):
        if not isinstance(fact, Mapping):
            continue
        entity = fact.get("entity")
        claim = fact.get("claim")
        if not isinstance(entity, str) or not isinstance(claim, str):
            continue
        grouped.setdefault(entity, {})[claim] = fact.get("value")
    return grouped


def render_fact_pack_v2(vector: Mapping[str, Any]) -> str:
    """Render the existing Czech fact-pack text solely from the vector."""
    groups = _groups(vector)
    out: list[str] = []

    game = groups.get("game", {})
    out.append(
        f"Výsledek: {game.get('result', '?')}. Hráč hraje za: {game.get('color_label', '?')}. "
        f"Výsledek pro hráče: {str(game.get('player_result', 'NEZNÁMÝ')).lower()} "
        f"({game.get('player_result_detail', 'výsledek není známý')}). "
        f"Zahájení: {game.get('opening', '?')}. Tempo: {game.get('time_control', '?')}."
    )
    termination = str(game.get("termination") or "").strip()
    if termination and termination != "normal":
        out.append(f"Ukončení: {TERMINATION_CS.get(termination, termination)} ({termination}).")
    warning = game.get("accuracy_warning")
    if warning and "mate" in str(warning):
        out.append("ACPL je zkreslená matovou odchylkou; nehodnoť podle ní úroveň hry.")
    elif game.get("acpl") is not None:
        out.append(f"Průměrná ztráta na tah: {game['acpl']} (míra ztrát, ne známka).")
    capped_acpl = game.get("acpl_capped")
    if capped_acpl is not None:
        raw_acpl = game.get("acpl")
        differs = raw_acpl is None or abs(float(capped_acpl) - float(raw_acpl)) >= 0.1
        if (warning and "mate" in str(warning)) or differs:
            capped_line = f"ACPL po omezení matových skoků: {capped_acpl}"
            if game.get("accuracy_capped") is not None:
                capped_line += f" (accuracy {game['accuracy_capped']} %)"
            out.append(capped_line + ".")

    phase_entries: list[str] = []
    for key in ("opening", "middlegame", "endgame"):
        profile = groups.get(f"phase_profile.{key}")
        if not profile:
            continue
        bits: list[str] = []
        raw_acpl = profile.get("acpl")
        capped_acpl = profile.get("acpl_capped")
        capped_value = (
            float(capped_acpl)
            if isinstance(capped_acpl, (int, float)) and not isinstance(capped_acpl, bool)
            else None
        )
        raw_value = (
            float(raw_acpl)
            if isinstance(raw_acpl, (int, float)) and not isinstance(raw_acpl, bool)
            else None
        )
        use_capped = capped_value is not None and (
            raw_value is None or abs(capped_value - raw_value) >= 0.05
        )
        if use_capped and capped_value is not None:
            bits.append(f"ACPL {capped_value:.1f} po omezení matových skoků")
        elif raw_acpl is not None:
            bits.append(f"ACPL {raw_acpl}")
        if profile.get("move_count") is not None:
            bits.append(f"tahů {profile['move_count']}")
        if profile.get("flagged") is not None:
            bits.append(f"chyb {profile['flagged']}")
        if bits:
            phase_entries.append(f"{PHASE_CS.get(key, key)} ({', '.join(bits)})")
    if phase_entries:
        out.append("Profil fází: " + "; ".join(phase_entries) + ".")
    clean_phases = [
        str(PHASE_CS.get(key, key))
        for key in ("opening", "middlegame", "endgame")
        if groups.get(f"phase_profile.{key}", {}).get("flagged") == 0
    ]
    if clean_phases:
        out.append("Fáze bez zaznamenané chyby: " + ", ".join(clean_phases) + ".")

    repertoire = groups.get("repertoire", {})
    if repertoire.get("name_cs"):
        rep_line = (
            "Repertoár (teorie zahájení z knihovny gambitů; kontext, ne omluva jiných chyb): "
            f"{repertoire['name_cs']}"
        )
        if repertoire.get("gambit_ply"):
            rep_line += f" – gambitový tah na tahu {repertoire['gambit_ply']} je kniha, ne chyba"
        if repertoire.get("matched_by"):
            rep_line += f" (shoda: {repertoire['matched_by']})"
        rep_line += "."
        if repertoire.get("strategic_idea_cs"):
            rep_line += f" Strategická myšlenka: {repertoire['strategic_idea_cs']}"
        if repertoire.get("key_squares_text"):
            rep_line += f" Klíčová pole: {repertoire['key_squares_text']}."
        if repertoire.get("common_pitfall_cs"):
            rep_line += f" Častá past: {repertoire['common_pitfall_cs']}"
        out.append(rep_line)

    comeback_root = groups.get("comeback", {})
    comeback_entities = sorted(
        entity for entity in groups if entity.startswith("comeback.") and entity != "comeback"
    )
    if comeback_root.get("count") and comeback_entities:
        out.append("Cesta zpět po primárním blunderu (pozorovaná čísla, ne výmluva):")
        for entity in comeback_entities:
            item = groups[entity]
            bits = [
                str(item.get("move_label", "?")),
                f"strana: {item.get('side_label', '?')}",
                str(item.get("kind_label") or "změna"),
            ]
            if (
                item.get("win_prob_before_pct") is not None
                and item.get("win_prob_after_pct") is not None
            ):
                bits.append(
                    f"šance na výhru {item['win_prob_before_pct']} % → {item['win_prob_after_pct']} %"
                )
            if item.get("swing_pp") is not None:
                bits.append(f"+{item['swing_pp']} p.b.")
            if comeback_root.get("primary_blunder_label"):
                bits.append(f"po primárním blunderu {comeback_root['primary_blunder_label']}")
            out.append("- " + ", ".join(bits) + ".")

    move_profile = groups.get("positive", {})
    if move_profile.get("total"):
        profile_bits = [f"celkem {move_profile['total']}"]
        for key, label in (
            ("best", "nejlepších"),
            ("good", "dobrých"),
            ("inaccuracy", "nepřesností"),
            ("mistake", "chyb"),
            ("blunder", "hrubých chyb"),
        ):
            if move_profile.get(key):
                profile_bits.append(f"{label} {move_profile[key]}")
        profile_line = "Tvoje tahy: " + ", ".join(profile_bits)
        share = move_profile.get("quality_share")
        if isinstance(share, (int, float)) and not isinstance(share, bool):
            profile_line += f" (kvalitních {round(float(share) * 100, 1):.1f} %)"
        out.append(profile_line + ".")

    opp_profile = groups.get("opponent_quality", {})
    if opp_profile.get("total"):
        opp_bits = [f"celkem {opp_profile['total']}"]
        for key, label in (
            ("best", "nejlepších"),
            ("good", "dobrých"),
            ("inaccuracy", "nepřesností"),
            ("mistake", "chyb"),
            ("blunder", "hrubých chyb"),
        ):
            if opp_profile.get(key):
                opp_bits.append(f"{label} {opp_profile[key]}")
        opp_line = "Soupeřovy tahy (odvozeno z okolních šancí): " + ", ".join(opp_bits)
        share = opp_profile.get("quality_share")
        if isinstance(share, (int, float)) and not isinstance(share, bool):
            opp_line += f" (kvalitních {round(float(share) * 100, 1):.1f} %)"
        out.append(opp_line + ".")

    if groups.get("flags", {}).get("count") is not None:
        out.append(f"Tahy s chybou celkem: {groups['flags']['count']}.")

    turning_entities = [entity for entity in groups if entity.startswith("turning.")]
    if turning_entities:
        out.append("Zlomové tahy hráče (seřazeno podle dopadu na šanci na výhru):")
    for entity in turning_entities:
        item = groups[entity]
        parts = [str(item.get("move_label", "?"))]
        prev_label = item.get("prev_move_label") or item.get("prev_move")
        if prev_label:
            parts.append(f"po předchozím tahu soupeře {prev_label}")
        before = item.get("win_prob_before_pct")
        after = item.get("win_prob_after_pct")
        if before is not None and after is not None:
            parts.append(f"šance na výhru {before} % → {after} %")
        phase_label = str(item.get("phase_label", "?"))
        board_phase_label = item.get("board_phase_label")
        if board_phase_label and board_phase_label != phase_label:
            parts.append(f"{board_phase_label} (ve fázích počítáno jako {phase_label})")
        else:
            parts.append(str(board_phase_label or phase_label))
        if item.get("classification_label"):
            parts.append(str(item["classification_label"]))
        if item.get("best_move_san"):
            parts.append(f"správně bylo {item['best_move_san']}")
        if item.get("played_rank"):
            parts.append(f"zahraný tah byl až {item['played_rank']}. nejlepší")
        if item.get("mate_missed"):
            parts.append("přehlédnutý mat")
        if item.get("in_check_before"):
            parts.append("hráč byl před tahem v šachu")
        line = "- " + ", ".join(parts)
        if item.get("mechanism"):
            line += f". Okolnosti: {item['mechanism']}"
        extras: list[str] = []
        if item.get("engine_lines_pv"):
            extras.append(f"Pokračování nejlepšího tahu: {item['engine_lines_pv']}")
        if item.get("played_pv"):
            extras.append(f"Po zahrání: {item['played_pv']}")
        if extras:
            line += ". " + ". ".join(extras)
        out.append(line)

    for entity in [entity for entity in groups if entity.startswith("decisive.")]:
        item = groups[entity]
        parts = [str(item.get("move_label", "?")), str(item.get("impact_label", "změna průběhu"))]
        if item.get("best_move_san"):
            parts.append(f"správně bylo {item['best_move_san']}")
        out.append("- Rozhodující tah: " + ", ".join(parts))

    key_plies = {
        entity.split(".")[1] for entity in groups if entity.startswith(("turning.", "decisive."))
    }
    tactic_entities = sorted(
        (entity for entity in groups if entity.startswith("tactic.")),
        key=lambda entity: (
            entity.split(".")[1] not in key_plies,
            _deep_ply_key(entity.split(".")[1]),
        ),
    )
    summaries: dict[str, str] = {}
    for entity in tactic_entities:
        summary = groups[entity].get("summary")
        if isinstance(summary, str) and summary and summary not in summaries:
            summaries[summary] = entity.split(".")[1]
        if len(summaries) >= _MAX_TACTIC_LINES:
            break
    if summaries:
        out.append("Taktické motivy ověřené z postavení (hrozby nemusí být vynucené):")
        for summary, _ply in sorted(summaries.items(), key=lambda item: _deep_ply_key(item[1])):
            out.append("- " + summary)

    history_root = groups.get("deep.history", {})
    history_prior = history_root.get("prior_games")
    history_entities = sorted(
        entity
        for entity in groups
        if entity.startswith("deep.history.") and entity != "deep.history"
    )
    if isinstance(history_prior, int) and not isinstance(history_prior, bool):
        out.append("Historie hráče (jen pozorování z předchozích her):")
        if history_entities:
            for entity in history_entities:
                item = groups[entity]
                bits = [f"vzorec {item.get('pattern_label', '?')}"]
                prior = item.get("prior_games")
                if isinstance(prior, int) and not isinstance(prior, bool):
                    bits.append(f"počet předchozích her se vzorcem: {prior}")
                phase = item.get("dominant_phase_label")
                if isinstance(phase, str) and phase:
                    bits.append(f"nejčastěji ve fázi {phase}")
                out.append("- " + "; ".join(bits) + ".")
        else:
            out.append(f"- V historii je {history_prior} předchozích her bez shody vzorců.")

    deep_entities = sorted(
        (
            entity
            for entity in groups
            if entity.startswith("deep.") and entity.split(".", 1)[1].isdigit()
        ),
        key=lambda entity: _deep_ply_key(entity.split(".", 1)[1]),
    )
    if deep_entities:
        out.append(
            "Hlubší ověřená fakta k vybraným tahům (varianty jsou možná pokračování, "
            "ne odehraná hra):"
        )
    for entity in deep_entities:
        item = groups[entity]
        label = str(item.get("move_label") or "?")
        snapshot_bits: list[str] = []
        balance = item.get("material_balance_mover_pawns")
        if isinstance(balance, (int, float)) and not isinstance(balance, bool):
            snapshot_bits.append(f"materiálová bilance hráče: {_fmt_pawns(float(balance))} pěšců")
        tags_label = item.get("pawn_structure_labels")
        if isinstance(tags_label, str) and tags_label and tags_label != "žádné":
            snapshot_bits.append(f"pěšcová struktura: {tags_label}")
        king_label = item.get("king_placement_label")
        if isinstance(king_label, str) and king_label:
            snapshot_bits.append(f"postavení krále: {king_label}")
        if snapshot_bits:
            out.append(f"- {label}: " + "; ".join(snapshot_bits) + ".")
        for prefix, title in (
            ("best", "lepší varianta"),
            ("played", "varianta po odehraném tahu"),
        ):
            horizon_line = item.get(f"{prefix}_horizon_line")
            if not isinstance(horizon_line, str) or not horizon_line:
                continue
            bits = [f"{title}: {horizon_line}"]
            if item.get(f"{prefix}_horizon_basis") == "after_move_probe":
                bits.append("ze samostatné analýzy pozice po tahu")
            delta = item.get(f"{prefix}_material_delta_mover_pawns")
            if (
                isinstance(delta, (int, float))
                and not isinstance(delta, bool)
                and abs(float(delta)) >= 0.05
            ):
                bits.append(
                    f"materiál na konci varianty pro hráče: {_fmt_pawns(float(delta))} pěšců"
                )
            terminal_value = item.get(f"{prefix}_terminal")
            terminal_label = item.get(f"{prefix}_terminal_label")
            if (
                isinstance(terminal_value, str)
                and terminal_value != "none"
                and isinstance(terminal_label, str)
                and terminal_label
            ):
                bits.append(terminal_label)
            out.append(f"- {label} — " + "; ".join(bits) + ".")

    for entity in [entity for entity in groups if entity.startswith("piece_read.")]:
        item = groups[entity]
        square = f" z pole {item['square']}" if item.get("square") else ""
        out.append(
            f"- Možná hrozba z pozice před {item.get('move_label', '?')}: "
            f"{item.get('threat', '?')}{square} (neodehraná hra)."
        )

    missed_entities = [entity for entity in groups if entity.startswith("missed.")]
    if missed_entities:
        out.append("Soupeřovy chyby, které hráč nevyužil:")
    for entity in missed_entities:
        item = groups[entity]
        line = (
            f"- soupeř {item.get('opponent_move_label', '?')} (chyba), "
            f"hráč odpověděl {item.get('reply_move_label', '?')}"
        )
        if item.get("reply_best_move_san"):
            line += f", lepší {item['reply_best_move_san']}"
        out.append(line)

    class_parts: list[str] = []
    for cls_key in ("blunder", "mistake", "inaccuracy"):
        item = groups.get(f"error_profile.by_class.{cls_key}", {})
        if item.get("count"):
            class_parts.append(f"{item['count']}× {CLASS_CS[cls_key]}")
    if class_parts:
        out.append("Chyby celkem: " + ", ".join(class_parts) + ".")

    phase_parts: list[str] = []
    for phase_key in ("opening", "middlegame", "endgame"):
        item = groups.get(f"error_profile.by_phase.{phase_key}", {})
        if item.get("count"):
            phase_parts.append(f"{PHASE_CS.get(phase_key, phase_key)} {item['count']}")
    if phase_parts:
        out.append("Chyby podle fází: " + ", ".join(phase_parts) + ".")

    most_common = groups.get("error_profile", {}).get("most_common_phase")
    if isinstance(most_common, dict):
        phase = str(most_common.get("phase", "?"))
        out.append(
            f"Nejvíc chyb ve fázi: {PHASE_CS.get(phase, phase)} ({most_common.get('count')})."
        )

    labels: list[str] = []
    for entity in [entity for entity in groups if entity.startswith("pattern_hypothesis.")]:
        pattern_label = groups[entity].get("label")
        if pattern_label and str(pattern_label) not in labels:
            labels.append(str(pattern_label))
    if labels:
        out.append("Možné vzorce (nepotvrzené z jedné partie): " + "; ".join(labels) + ".")

    coverage = groups.get("pattern_coverage", {})
    if coverage.get("flagged") and "matched" in coverage:
        out.append(
            f"Vzorce z jedné partie jsou jen vodítko: {coverage['matched']} z "
            f"{coverage['flagged']} tahů mělo pojmenovaný vzorec."
        )

    worked = groups.get("what_worked", {})
    if worked.get("phase_label"):
        out.append(f"Nejpevnější fáze: {worked['phase_label']}.")

    clock = groups.get("clock", {})
    if clock.get("note"):
        out.append(f"Čas: {clock['note']}.")

    return "\n".join(out)
