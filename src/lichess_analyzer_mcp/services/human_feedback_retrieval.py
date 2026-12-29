"""P0: read-only retrieval over human-annotated chess feedback (S-layer).

This module is deliberately independent of deterministic pattern detection and
of the narrative pipeline. It builds event/game cards from existing artifacts
(``data/human_review``, ``data/reports``, ``data/pgn_cache``), indexes the
author's own words plus deterministic engine/clock tags with BM25, fuses two
rankers with RRF, supports structured filters and abstention, and produces a
read-only gap report and a leave-one-game-out evaluation report.

Fact, author claim and analyst interpretation stay in separate fields:

- ``engine_fact``: deterministic report/clock facts,
- ``author_claim``: the player's raw note text (``written_after_analysis``),
- ``analyst_interpretation``: optional validated LLM cause codes / local tags.

No source file is modified. Outputs are written under ``data/human_retrieval``
(gitignored) by the CLI.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import unicodedata
from pathlib import Path
from typing import Any

from lichess_analyzer_mcp.services.human_llm_cache import (
    fresh_entry_from_doc,
    load_cache_doc,
)
from lichess_analyzer_mcp.services.human_review import parse_pgn

SCHEMA = "human_feedback_retrieval_v1"
EVENT_SCHEMA = "human_feedback_event_v1"
GAME_SCHEMA = "human_feedback_game_v1"
GAP_SCHEMA = "human_feedback_gap_report_v1"
EVAL_SCHEMA = "human_feedback_eval_v1"

SEVERITY_RANK = {"blunder": 0, "mistake": 1, "inaccuracy": 2}
PRIORITY_LABELS = {
    "high": 0,
    "pattern_bt_priority": 0,
    "normal": 1,
}

_GAME_ID_RE = re.compile(r"^[A-Za-z0-9]{8}$")

# Small deterministic query expansion. Keys/values are already normalized
# (lowercase, ASCII, no diacritics) because tokenization strips diacritics.
SYNONYM_MAP: dict[str, list[str]] = {
    "time": ["cas", "tisen", "trouble", "time"],
    "trouble": ["tisen", "cas", "problem", "time"],
    "cas": ["time", "tisen"],
    "tisen": ["time", "cas", "trouble"],
    "capture": ["brani", "beru", "grab"],
    "brani": ["capture", "beru"],
    "beru": ["capture", "brani"],
    "grab": ["capture", "brani"],
    "quiet": ["tichy", "tiche", "quiet"],
    "tichy": ["quiet", "tiche"],
    "tiche": ["quiet", "tichy"],
    "check": ["sach", "check"],
    "sach": ["check"],
    "fear": ["strach", "bal", "bojim"],
    "strach": ["fear", "bal"],
    "opening": ["zahajeni", "opening"],
    "zahajeni": ["opening"],
    "mistake": ["chyba", "mistake"],
    "chyba": ["mistake"],
    "blunder": ["hruba", "blunder"],
    "inaccuracy": ["nepresnost", "inaccuracy"],
}

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_CLOCK_RE = re.compile(r"(\d+)(\.\.\.|\.)\s+([^\s{}]+)\s*\{\s*\[%clk\s+(\d+):(\d+):(\d+)\]\s*\}")
_TC_RE = re.compile(r'\[TimeControl\s+"(\d+)\+(\d+)"\]')


def _as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _as_int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        try:
            return int(value)
        except ValueError:
            return None
    return None


def _as_float(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def normalize_text(value: Any) -> str:
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return text.lower()


def tokenize(value: Any) -> list[str]:
    return _TOKEN_RE.findall(normalize_text(value))


def expand_tokens(tokens: list[str]) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for token in tokens:
        for item in [token, *SYNONYM_MAP.get(token, [])]:
            if item and item not in seen:
                seen.add(item)
                out.append(item)
    return out


def _split_report(doc: dict[str, Any], color: str = "") -> tuple[dict[str, Any], dict[str, Any]]:
    """Return (compact, detailed) for the requested perspective."""
    if isinstance(doc.get("white"), dict) or isinstance(doc.get("black"), dict):
        if color in ("white", "black") and isinstance(doc.get(color), dict):
            block = doc[color]
            return _as_dict(block.get("compact")), _as_dict(block.get("detailed"))
        for name in ("white", "black"):
            block = doc.get(name)
            if isinstance(block, dict):
                return _as_dict(block.get("compact")), _as_dict(block.get("detailed"))
        return {}, {}
    return _as_dict(doc.get("compact")), _as_dict(doc.get("detailed"))


def _pattern_map(compact: dict[str, Any], detailed: dict[str, Any]) -> dict[int, list[str]]:
    out: dict[int, set[str]] = {}
    for item in compact.get("flags") or []:
        if not isinstance(item, dict):
            continue
        ply = _as_int(item.get("ply"))
        if ply is None:
            continue
        raw = item.get("patterns") or item.get("pattern_ids") or []
        if isinstance(raw, list):
            for entry in raw:
                if isinstance(entry, dict):
                    pid = entry.get("id") or entry.get("pattern_id")
                else:
                    pid = entry
                if isinstance(pid, str) and pid.strip():
                    out.setdefault(ply, set()).add(pid.strip())
    for pattern in detailed.get("patterns") or []:
        if not isinstance(pattern, dict):
            continue
        pid = pattern.get("pattern_id") or pattern.get("id")
        if not isinstance(pid, str) or not pid.strip():
            continue
        for evidence in pattern.get("evidence") or []:
            if not isinstance(evidence, dict):
                continue
            ply = _as_int(evidence.get("ply"))
            if ply is not None:
                out.setdefault(ply, set()).add(pid.strip())
    return {ply: sorted(ids) for ply, ids in out.items()}


def flags_from_report(
    compact: dict[str, Any], detailed: dict[str, Any]
) -> dict[int, dict[str, Any]]:
    """Normalize engine facts for all flagged plies of the report perspective."""
    patterns = _pattern_map(compact, detailed)
    flags: dict[int, dict[str, Any]] = {}
    for item in compact.get("flags") or []:
        if not isinstance(item, dict):
            continue
        ply = _as_int(item.get("ply"))
        if ply is None:
            continue
        flags[ply] = {
            "ply": ply,
            "san": str(item.get("move") or item.get("san") or ""),
            "uci": str(item.get("uci") or ""),
            "classification": item.get("class") or item.get("classification"),
            "cp_loss": _as_float(item.get("cp", item.get("cp_loss"))),
            "wp_loss": _as_float(item.get("wp_loss")),
            "best_move_san": item.get("best") or item.get("best_move_san"),
            "eval_before_mover_cp": item.get("eval_before_mover_cp"),
            "eval_after_mover_cp": item.get("eval_after_mover_cp"),
            "played_rank": item.get("played_rank"),
            "game_impact": item.get("game_impact"),
            "phase": item.get("board_phase") or item.get("phase"),
            "motif": item.get("motif"),
            "eval_source": item.get("eval_source"),
            "engine_best_pv": [],
            "time_spent_s": _as_float(item.get("time_spent_s")),
            "clock_remaining_s": _as_float(item.get("clock_remaining_s")),
            "patterns": list(patterns.get(ply, [])),
        }
    for item in detailed.get("flagged_moves") or []:
        if not isinstance(item, dict):
            continue
        ply = _as_int(item.get("ply"))
        if ply is None:
            continue
        current = flags.get(ply, {"ply": ply, "patterns": list(patterns.get(ply, []))})
        lines = item.get("engine_lines")
        best_pv: list[str] = []
        if isinstance(lines, list):
            best_line = next(
                (line for line in lines if isinstance(line, dict) and line.get("rank") == 1), {}
            )
            if isinstance(best_line, dict) and isinstance(best_line.get("pv"), list):
                best_pv = [str(x) for x in best_line["pv"]]
        current.update(
            {
                "san": current.get("san") or str(item.get("san") or ""),
                "classification": item.get("classification", current.get("classification")),
                "cp_loss": _as_float(item.get("cp_loss", current.get("cp_loss"))),
                "wp_loss": _as_float(item.get("wp_loss", current.get("wp_loss"))),
                "best_move_san": item.get("best_move_san") or current.get("best_move_san"),
                "eval_before_mover_cp": item.get(
                    "eval_before_mover_cp", current.get("eval_before_mover_cp")
                ),
                "eval_after_mover_cp": item.get(
                    "eval_after_mover_cp", current.get("eval_after_mover_cp")
                ),
                "played_rank": item.get("played_rank", current.get("played_rank")),
                "game_impact": item.get("game_impact", current.get("game_impact")),
                "phase": item.get("phase") or current.get("phase"),
                "motif": item.get("motif") or current.get("motif"),
                "eval_source": item.get("eval_source") or current.get("eval_source"),
                "engine_best_pv": best_pv or list(current.get("engine_best_pv") or []),
                "patterns": list(patterns.get(ply, current.get("patterns") or [])),
            }
        )
        flags[ply] = current
    return flags


def parse_pgn_clocks(pgn_text: str) -> dict[int, dict[str, Any]]:
    """Parse ``[%clk ...]`` after each mainline move and derive time spent.

    ``spent = clock(side previous) - clock(current) + increment``; for a side's
    first move the base time from ``[TimeControl "base+inc"]`` is used.
    Missing rows are simply omitted (never fabricated).
    """
    if not pgn_text:
        return {}
    tc = _TC_RE.search(pgn_text)
    base: int | None = None
    inc: int | None = None
    if tc:
        base = int(tc.group(1))
        inc = int(tc.group(2))
    prev: dict[bool, int] = {}
    out: dict[int, dict[str, Any]] = {}
    for match in _CLOCK_RE.finditer(pgn_text):
        number = int(match.group(1))
        black = match.group(2) == "..."
        ply = number * 2 if black else number * 2 - 1
        clock = int(match.group(4)) * 3600 + int(match.group(5)) * 60 + int(match.group(6))
        spent: float | None = None
        if inc is not None:
            if black not in prev:
                spent = float(base - clock + inc) if base is not None else None
            else:
                spent = float(prev[black] - clock + inc)
        prev[black] = clock
        out[ply] = {
            "ply": ply,
            "san": match.group(3),
            "mover_color": "black" if black else "white",
            "clock_remaining_s": float(clock),
            "time_spent_s": spent,
        }
    return out


def _move_label(ply: int, san: str) -> str:
    number = (ply + 1) // 2
    dots = "..." if ply % 2 == 0 else "."
    return f"{number}{dots}{san}".strip()


def _latest_report_for(
    reports_dir: Path, game_id: str, preferred: str = "", color: str = ""
) -> Path | None:
    if preferred:
        candidate = reports_dir / preferred
        if candidate.is_file():
            return candidate
    hits = sorted(
        reports_dir.glob(f"single_game_{game_id}_*.json"),
        key=lambda path: (path.stat().st_mtime, path.name),
        reverse=True,
    )
    if not hits:
        return None
    if not color:
        return hits[0]
    for path in hits:
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        compact, detailed = _split_report(doc)
        found = str(
            _as_dict(compact.get("game")).get("color")
            or _as_dict(detailed.get("game")).get("color")
            or ""
        )
        if not found or found == color:
            return path
    return hits[0]


def _review_key(path: Path, doc: dict[str, Any]) -> tuple[str, float, str]:
    generated = str(doc.get("generated") or "")
    try:
        mtime = path.stat().st_mtime
    except OSError:
        mtime = 0.0
    return (generated, mtime, path.name)


def _load_reviews(reviews_dir: Path) -> tuple[dict[str, tuple[Path, dict[str, Any]]], list[str]]:
    selected: dict[str, tuple[Path, dict[str, Any]]] = {}
    warnings: list[str] = []
    if not reviews_dir.is_dir():
        return selected, [f"human_review directory not found: {reviews_dir}"]
    for path in sorted(reviews_dir.glob("*.json")):
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            warnings.append(f"review unreadable: {path.name}: {exc}")
            continue
        doc = _as_dict(raw)
        if doc.get("schema") != "human_review_v1":
            continue
        game_id = str(doc.get("game_id") or "")
        if not game_id:
            continue
        current = selected.get(game_id)
        if current is None or _review_key(path, doc) > _review_key(current[0], current[1]):
            selected[game_id] = (path, doc)
    return selected, warnings


def _note_fact_fields(note: dict[str, Any]) -> dict[str, Any]:
    snap = _as_dict(note.get("engine_snapshot"))
    engine = _as_dict(note.get("engine"))
    merged = {**snap, **{k: v for k, v in engine.items() if v is not None}}
    return {
        "classification": merged.get("classification"),
        "cp_loss": merged.get("cp_loss"),
        "wp_loss": merged.get("wp_loss"),
        "best_move_san": merged.get("best_move_san"),
        "eval_before_mover_cp": merged.get("eval_before_mover_cp"),
        "eval_after_mover_cp": merged.get("eval_after_mover_cp"),
        "played_rank": merged.get("played_rank"),
        "game_impact": merged.get("game_impact"),
        "phase": merged.get("phase"),
        "motif": merged.get("motif"),
        "engine_best_pv": list(engine.get("engine_best_pv") or []),
        "eval_source": merged.get("eval_source"),
        "depth": snap.get("depth"),
    }


def _cause_codes(note: dict[str, Any]) -> list[str]:
    llm = note.get("llm")
    if isinstance(llm, dict):
        raw = llm.get("cause_codes")
        if isinstance(raw, list):
            return [str(item) for item in raw if isinstance(item, str)]
    return []


def _event_fact_text(event: dict[str, Any]) -> str:
    fact = event.get("engine_fact") or {}
    parts = [
        "flag" if event.get("is_flag") else str(event.get("kind") or ""),
        str(event.get("classification") or fact.get("classification") or ""),
        str(event.get("phase") or fact.get("phase") or ""),
        str(event.get("motif") or fact.get("motif") or ""),
        " ".join(event.get("patterns") or []),
        str(event.get("san") or ""),
        str(event.get("best_move_san") or fact.get("best_move_san") or ""),
        "noted" if event.get("has_note") else "unnoted",
        str(event.get("color") or ""),
        str(event.get("move_label") or ""),
    ]
    return " ".join(part for part in parts if part).strip()


def _load_live_notes(
    notes_dir: Path,
) -> tuple[dict[str, tuple[Path, dict[str, Any]]], list[str]]:
    """Read live ``human_notes_v1`` files keyed by game_id (read-only)."""
    selected: dict[str, tuple[Path, dict[str, Any]]] = {}
    warnings: list[str] = []
    if not notes_dir.is_dir():
        return selected, warnings
    for path in sorted(notes_dir.glob("*.json")):
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            warnings.append(f"live notes unreadable: {path.name}: {exc}")
            continue
        doc = _as_dict(raw)
        if not doc:
            continue
        game_id = str(doc.get("game_id") or path.stem)
        if not _GAME_ID_RE.fullmatch(game_id):
            warnings.append(f"live notes invalid game id: {path.name}")
            continue
        selected[game_id] = (path, doc)
    return selected, warnings


def _live_move_notes(doc: dict[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for item in doc.get("move_notes") or []:
        if not isinstance(item, dict) or _as_int(item.get("ply")) is None:
            continue
        if not str(item.get("text") or "").strip():
            continue
        out.append(dict(item))
    return out


def _live_game_notes(doc: dict[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for item in doc.get("game_notes") or []:
        if not isinstance(item, dict):
            continue
        if not str(item.get("text") or "").strip():
            continue
        out.append(dict(item))
    return out


def _pgn_for(
    pgn_dir: Path, game_id: str, preferred: str = ""
) -> tuple[Path | None, str, str | None]:
    candidates: list[Path] = []
    if preferred:
        candidates.append(pgn_dir / preferred)
    candidates.append(pgn_dir / f"{game_id}.clocks.pgn")
    for path in candidates:
        if path.is_file():
            try:
                return path, path.read_text(encoding="utf-8", errors="replace"), None
            except OSError as exc:
                return None, "", f"pgn unreadable for {game_id}: {exc}"
    if pgn_dir.is_dir():
        for path in sorted(pgn_dir.glob(f"*{game_id}*.pgn")):
            if path.is_file():
                try:
                    return path, path.read_text(encoding="utf-8", errors="replace"), None
                except OSError as exc:
                    return None, "", f"pgn unreadable for {game_id}: {exc}"
    return None, "", None


def _build_events_and_games(
    reviews_dir: Path,
    reports_dir: Path,
    pgn_dir: Path,
    notes_dir: Path | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    reviews, warnings = _load_reviews(reviews_dir)
    if notes_dir is None:
        notes_dir = reviews_dir.parent / "human_notes"
    live_docs, live_warnings = _load_live_notes(Path(notes_dir))
    warnings.extend(live_warnings)
    data_root = Path(notes_dir).parent
    events: list[dict[str, Any]] = []
    games: list[dict[str, Any]] = []
    game_ids = set(reviews)
    for gid, (_live_path, live_doc) in live_docs.items():
        if _live_move_notes(live_doc) or _live_game_notes(live_doc):
            game_ids.add(gid)
    for game_id in sorted(game_ids):
        review_entry = reviews.get(game_id)
        review_path, review = review_entry if review_entry else (None, {})
        live_entry = live_docs.get(game_id)
        live_path, live_doc = live_entry if live_entry else (None, {})
        live_moves = _live_move_notes(live_doc) if live_path is not None else []
        live_game_cards = _live_game_notes(live_doc) if live_path is not None else []
        has_live = bool(live_moves or live_game_cards)
        color = str(review.get("color") or live_doc.get("color") or "")
        source = _as_dict(review.get("source"))
        preferred = str(source.get("report") or "")
        report_path = _latest_report_for(reports_dir, game_id, preferred, color)
        report_doc: dict[str, Any] = {}
        if report_path is not None:
            try:
                report_doc = _as_dict(json.loads(report_path.read_text(encoding="utf-8")))
            except (OSError, json.JSONDecodeError) as exc:
                warnings.append(f"report unreadable for {game_id}: {exc}")
                report_path = None
        if report_path is None:
            if has_live:
                warnings.append(
                    f"report missing for {game_id}; indexed from human_notes and snapshot"
                )
            else:
                warnings.append(f"report not found; skipping {game_id}")
                continue
        compact, detailed = _split_report(report_doc, color)
        report_game = _as_dict(compact.get("game"))
        flags = flags_from_report(compact, detailed) if report_doc else {}
        if not color:
            color = str(
                report_game.get("color") or _as_dict(detailed.get("game")).get("color") or ""
            )
        pgn_path, pgn_text, pgn_warning = _pgn_for(pgn_dir, game_id, str(source.get("pgn") or ""))
        if pgn_warning:
            warnings.append(pgn_warning)
        clocks = parse_pgn_clocks(pgn_text)
        plies_pgns = parse_pgn(pgn_text) if pgn_text else {}
        review_notes = [
            note
            for note in review.get("notes") or []
            if isinstance(note, dict) and _as_int(note.get("ply")) is not None
        ]
        review_notes_by_ply = {int(note["ply"]): note for note in review_notes}
        review_llm_raw = review.get("llm")
        review_llm: dict[str, Any] = review_llm_raw if isinstance(review_llm_raw, dict) else {}
        review_codebook_ok = str(review_llm.get("codebook_version") or "") == "v1"
        cache_doc: dict[str, Any] | None = None
        if live_path is not None:
            try:
                cache_doc, cache_error = load_cache_doc(data_root, game_id)
            except ValueError:
                cache_doc, cache_error = None, "invalid_game_id"
            if cache_error:
                warnings.append(f"llm cache unreadable for {game_id}: {cache_error}")
            notes_by_ply: dict[int, dict[str, Any]] = {
                int(note["ply"]): dict(note) for note in live_moves
            }
            for ply, live_note in notes_by_ply.items():
                text = str(live_note.get("text") or "")
                entry = fresh_entry_from_doc(cache_doc, ply=ply, text=text, codebook_version="v1")
                if entry is not None and isinstance(entry.get("llm"), dict):
                    live_note["llm"] = entry["llm"]
                    continue
                rnote = review_notes_by_ply.get(ply)
                if (
                    rnote is not None
                    and review_codebook_ok
                    and isinstance(rnote.get("llm"), dict)
                    and rnote["llm"].get("cause_codes")
                    and str(rnote.get("comment") or "").strip() == text.strip()
                ):
                    live_note["llm"] = rnote["llm"]
                else:
                    live_note["llm"] = None
        else:
            notes_by_ply = {}
            for ply, rnote in review_notes_by_ply.items():
                rllm = rnote.get("llm") if isinstance(rnote.get("llm"), dict) else None
                if not (rllm and rllm.get("cause_codes") and review_codebook_ok):
                    rllm = None
                notes_by_ply[ply] = {
                    "ply": ply,
                    "san": str(rnote.get("san") or ""),
                    "uci": str(rnote.get("uci") or ""),
                    "text": str(rnote.get("comment") or ""),
                    "updated": rnote.get("updated"),
                    "written_after_analysis": rnote.get("written_after_analysis"),
                    "llm": rllm,
                }
        game_notes = (
            [item for item in live_doc.get("game_notes") or [] if isinstance(item, dict)]
            if live_path is not None
            else [item for item in review.get("game_notes") or [] if isinstance(item, dict)]
        )
        game_note_cards = [item for item in game_notes if str(item.get("text") or "").strip()]
        game_note_text = " ".join(
            str(item.get("text") or "").strip()
            for item in game_notes
            if str(item.get("text") or "").strip()
        )

        # Top unflagged player move by time spent (deterministic P0 time_budget card).
        top_unflagged_ply: int | None = None
        if color in ("white", "black"):
            candidates = [
                row
                for ply, row in clocks.items()
                if row.get("mover_color") == color
                and ply not in flags
                and row.get("time_spent_s") is not None
            ]
            if candidates:
                top = max(
                    candidates,
                    key=lambda row: (float(row["time_spent_s"]), -int(row["ply"])),
                )
                top_unflagged_ply = int(top["ply"])

        def make_event(
            *,
            ply: int,
            san: str,
            uci: str = "",
            kind: str,
            is_flag: bool,
            flag: dict[str, Any] | None,
            note: dict[str, Any] | None,
            extra_fact: dict[str, Any] | None = None,
        ) -> dict[str, Any]:
            clock_row = clocks.get(ply, {})
            flag = flag or {}
            note = note or {}
            snapshot = _as_dict(note.get("engine_snapshot"))
            engine_fact: dict[str, Any] = {
                "classification": flag.get("classification", snapshot.get("classification")),
                "cp_loss": flag.get("cp_loss", snapshot.get("cp_loss")),
                "wp_loss": flag.get("wp_loss", snapshot.get("wp_loss")),
                "best_move_san": flag.get("best_move_san", snapshot.get("best_move_san")),
                "eval_before_mover_cp": flag.get(
                    "eval_before_mover_cp", snapshot.get("eval_before_mover_cp")
                ),
                "eval_after_mover_cp": flag.get(
                    "eval_after_mover_cp", snapshot.get("eval_after_mover_cp")
                ),
                "played_rank": flag.get("played_rank"),
                "game_impact": flag.get("game_impact"),
                "phase": flag.get("phase"),
                "motif": flag.get("motif"),
                "patterns": list(flag.get("patterns") or []),
                "engine_best_pv": list(flag.get("engine_best_pv") or []),
                "eval_source": flag.get("eval_source"),
                "depth": snapshot.get("depth"),
                "time_spent_s": (
                    flag.get("time_spent_s")
                    if flag.get("time_spent_s") is not None
                    else clock_row.get("time_spent_s")
                ),
                "clock_remaining_s": (
                    flag.get("clock_remaining_s")
                    if flag.get("clock_remaining_s") is not None
                    else clock_row.get("clock_remaining_s")
                ),
            }
            if extra_fact:
                engine_fact.update(extra_fact)
            note_text = str(note.get("text") or note.get("comment") or "")
            has_note = bool(note_text.strip())
            event = {
                "schema": EVENT_SCHEMA,
                "event_id": f"{game_id}:{ply}",
                "game_id": game_id,
                "color": color or None,
                "ply": ply,
                "san": san,
                "uci": uci or str(note.get("uci") or ""),
                "move_label": _move_label(ply, san) if ply > 0 else "game",
                "kind": kind,
                "is_flag": is_flag,
                "has_note": has_note,
                "classification": engine_fact.get("classification"),
                "phase": engine_fact.get("phase"),
                "motif": engine_fact.get("motif"),
                "best_move_san": engine_fact.get("best_move_san"),
                "patterns": list(engine_fact.get("patterns") or []),
                "engine_fact": engine_fact,
                "author_claim": {
                    "present": has_note,
                    "text": note_text,
                    "written_after_analysis": (
                        bool(note.get("written_after_analysis"))
                        if has_note and note.get("written_after_analysis") is not None
                        else None
                    ),
                    "note_updated": note.get("updated") if has_note else None,
                    "game_note": game_note_text,
                },
                "analyst_interpretation": {
                    "cause_codes": _cause_codes(note),
                    "note_state": "noted" if has_note else "unnoted",
                    "tokens": note.get("tokens") if isinstance(note.get("tokens"), list) else [],
                },
                "source": {
                    "review": review_path.name if review_path is not None else None,
                    "report": report_path.name if report_path is not None else None,
                    "pgn": (pgn_path.name if pgn_path is not None and pgn_path.is_file() else None),
                },
            }
            event["author_text"] = note_text.strip()
            raw_ids = note.get("practice_attempt_ids")
            event["practice_attempt_ids"] = (
                [x for x in raw_ids if isinstance(x, str)][:20] if isinstance(raw_ids, list) else []
            )
            event["fact_text"] = _event_fact_text(event)
            return event

        def _identity(
            ply: int, flag: dict[str, Any] | None, note: dict[str, Any] | None
        ) -> tuple[str, str]:
            flag_row = flag or {}
            note_row = note or {}
            pgn_row = plies_pgns.get(ply) or {}
            clock_row = clocks.get(ply) or {}
            san = str(
                flag_row.get("san")
                or note_row.get("san")
                or pgn_row.get("san")
                or clock_row.get("san")
                or ""
            )
            uci = str(flag_row.get("uci") or note_row.get("uci") or pgn_row.get("uci") or "")
            return san, uci

        claimed_plies: set[int] = set(flags)
        for ply in sorted(flags):
            flag = flags[ply]
            note = notes_by_ply.get(ply)
            san, uci = _identity(ply, flag, note)
            events.append(
                make_event(
                    ply=ply,
                    san=san,
                    uci=uci,
                    kind="flag",
                    is_flag=True,
                    flag=flag,
                    note=note,
                )
            )
        if top_unflagged_ply is not None:
            claimed_plies.add(top_unflagged_ply)
            clock_row = clocks.get(top_unflagged_ply, {})
            note = notes_by_ply.get(top_unflagged_ply)
            san, uci = _identity(top_unflagged_ply, None, note)
            events.append(
                make_event(
                    ply=top_unflagged_ply,
                    san=san,
                    uci=uci,
                    kind="time_budget",
                    is_flag=False,
                    flag=None,
                    note=note,
                    extra_fact={
                        "time_spent_s": clock_row.get("time_spent_s"),
                        "clock_remaining_s": clock_row.get("clock_remaining_s"),
                    },
                )
            )
        for ply in sorted(notes_by_ply):
            if ply in claimed_plies:
                continue
            note = notes_by_ply[ply]
            clock_row = clocks.get(ply, {})
            san, uci = _identity(ply, None, note)
            events.append(
                make_event(
                    ply=ply,
                    san=san,
                    uci=uci,
                    kind="note_only",
                    is_flag=False,
                    flag=None,
                    note=note,
                    extra_fact={
                        "time_spent_s": clock_row.get("time_spent_s"),
                        "clock_remaining_s": clock_row.get("clock_remaining_s"),
                    },
                )
            )
        if plies_pgns:
            for ply in sorted(notes_by_ply):
                if ply not in plies_pgns:
                    warnings.append(f"note_ply_out_of_range:{game_id}:{ply}")
        elif notes_by_ply:
            warnings.append(f"pgn missing for {game_id}")
        for idx, item in enumerate(game_note_cards, start=1):
            gtext = str(item.get("text") or "").strip()
            gevent = make_event(
                ply=0,
                san="",
                uci="",
                kind="game_note",
                is_flag=False,
                flag=None,
                note={
                    "text": gtext,
                    "updated": item.get("updated"),
                    "written_after_analysis": item.get("written_after_analysis"),
                },
            )
            gevent["event_id"] = f"{game_id}:game:{item.get('id') or idx}"
            gevent["ply"] = 0
            gevent["author_text"] = gtext
            gevent["fact_text"] = ""
            gevent["best_move_san"] = None
            gevent["classification"] = None
            events.append(gevent)

        if review_path is not None:
            summary = _as_dict(review.get("engine_summary"))
            engine_summary = {
                "notes_total": summary.get("notes_total"),
                "game_notes_total": summary.get("game_notes_total"),
                "flagged_total": summary.get("flagged_total"),
                "commented_flags": summary.get("commented_flags") or [],
                "uncommented_flagged_plies": summary.get("uncommented_flagged_plies") or [],
                "comment_coverage": summary.get("comment_coverage"),
                "tokens_total": summary.get("tokens_total"),
            }
        else:
            flagged_sorted = sorted(flags)
            commented = [ply for ply in flagged_sorted if notes_by_ply.get(ply)]
            engine_summary = {
                "notes_total": len(notes_by_ply),
                "game_notes_total": len(game_notes),
                "flagged_total": len(flagged_sorted),
                "commented_flags": commented,
                "uncommented_flagged_plies": [
                    ply for ply in flagged_sorted if ply not in commented
                ],
                "comment_coverage": (
                    round(len(commented) / len(flagged_sorted), 4) if flagged_sorted else None
                ),
                "tokens_total": None,
            }
        review_matches_live = False
        if live_moves and review_notes_by_ply:
            review_matches_live = all(
                review_notes_by_ply.get(int(note["ply"])) is not None
                and str(review_notes_by_ply[int(note["ply"])].get("comment") or "").strip()
                == str(note.get("text") or "").strip()
                for note in live_moves
            )
        game = {
            "schema": GAME_SCHEMA,
            "game_id": game_id,
            "color": color or None,
            "has_review": review_path is not None,
            "live_move_notes_count": len(live_moves),
            "review_matches_live_notes": review_matches_live,
            "opening": report_game.get("opening"),
            "result": report_game.get("result"),
            "termination": report_game.get("termination"),
            "date": report_game.get("date"),
            "time_control": report_game.get("tc"),
            "depth": report_game.get("depth"),
            "engine_summary": engine_summary,
            "game_note": {
                "present": bool(game_note_text),
                "text": game_note_text,
                "written_after_analysis": (
                    bool(game_notes[0].get("written_after_analysis"))
                    if game_notes and game_notes[0].get("written_after_analysis") is not None
                    else None
                ),
            },
            "source": {
                "review": review_path.name if review_path is not None else None,
                "report": report_path.name if report_path is not None else None,
                "pgn": (pgn_path.name if pgn_path is not None and pgn_path.is_file() else None),
                "notes": live_path.name if live_path is not None else None,
            },
            "author_text": game_note_text,
            "fact_text": " ".join(
                str(value)
                for value in (
                    report_game.get("opening"),
                    report_game.get("result"),
                    report_game.get("termination"),
                    report_game.get("color"),
                )
                if value
            ),
        }
        games.append(game)

    events.sort(key=lambda e: (e["game_id"], int(e["ply"]), str(e["kind"])))
    games.sort(key=lambda g: g["game_id"])
    return events, games, reviews_as_list(reviews), warnings


def reviews_as_list(reviews: dict[str, tuple[Path, dict[str, Any]]]) -> list[dict[str, Any]]:
    """Lightweight source summaries for warnings/manifest (not used by search)."""
    out: list[dict[str, Any]] = []
    for game_id in sorted(reviews):
        path, doc = reviews[game_id]
        source = _as_dict(doc.get("source"))
        out.append(
            {
                "game_id": game_id,
                "file": path.name,
                "generated": doc.get("generated"),
                "status": doc.get("status"),
                # Freshness anchor: live-status compares this with human_notes.updated.
                "notes_updated": source.get("notes_updated"),
            }
        )
    return out


def build_event_store(
    data_dir: str | Path,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    """Build event cards and game cards from existing data files (read-only)."""
    root = Path(data_dir)
    events, games, sources, warnings = _build_events_and_games(
        root / "human_review", root / "reports", root / "pgn_cache", root / "human_notes"
    )
    return events, games, sources, warnings


def _priority_label(event: dict[str, Any]) -> str:
    classification = str(event.get("classification") or "")
    if classification in ("mistake", "blunder"):
        return "high"
    if any(pid in ("B", "T") for pid in event.get("patterns") or []):
        return "pattern_bt_priority"
    return "normal"


def build_gap_report(events: list[dict[str, Any]], games: list[dict[str, Any]]) -> dict[str, Any]:
    """Read-only annotation gaps per game (uses the same flag definition as review)."""
    game_rows: list[dict[str, Any]] = []
    total_flags = 0
    total_commented = 0
    total_missing = 0
    total_games = len(games)
    for game in games:
        game_id = game["game_id"]
        game_events = [
            event
            for event in events
            if event["game_id"] == game_id and event.get("kind") != "game_note"
        ]
        flag_events = [event for event in game_events if event.get("is_flag")]
        missing = [event for event in flag_events if not event.get("has_note")]
        missing_rows = [
            {
                "ply": event["ply"],
                "move_label": event["move_label"],
                "classification": event.get("classification"),
                "priority": _priority_label(event),
                "cp_loss": event.get("engine_fact", {}).get("cp_loss"),
                "best_move_san": event.get("best_move_san"),
                "patterns": event.get("patterns") or [],
                "clock_remaining_s": event.get("engine_fact", {}).get("clock_remaining_s"),
                "time_spent_s": event.get("engine_fact", {}).get("time_spent_s"),
            }
            for event in sorted(
                missing,
                key=lambda e: (
                    PRIORITY_LABELS.get(_priority_label(e), 1),
                    SEVERITY_RANK.get(str(e.get("classification") or ""), 9),
                    int(e["ply"]),
                ),
            )
        ]
        note_only = [
            {
                "ply": event["ply"],
                "move_label": event["move_label"],
                "kind": event.get("kind"),
            }
            for event in game_events
            if not event.get("is_flag") and event.get("has_note")
        ]
        top_time = next(
            (event for event in game_events if event.get("kind") == "time_budget"), None
        )
        row = {
            "game_id": game_id,
            "color": game.get("color"),
            "flagged_total": len(flag_events),
            "commented_count": sum(1 for event in flag_events if event.get("has_note")),
            "missing_count": len(missing_rows),
            "comment_coverage": game.get("engine_summary", {}).get("comment_coverage"),
            "missing_flags": missing_rows,
            "game_note_present": bool(game.get("game_note", {}).get("present")),
            "missing_game_note": not bool(game.get("game_note", {}).get("present")),
            "note_only": note_only,
            "top_unflagged_time": (
                {
                    "ply": top_time["ply"],
                    "move_label": top_time["move_label"],
                    "time_spent_s": top_time.get("engine_fact", {}).get("time_spent_s"),
                    "clock_remaining_s": top_time.get("engine_fact", {}).get("clock_remaining_s"),
                    "has_note": bool(top_time.get("has_note")),
                }
                if top_time
                else None
            ),
        }
        game_rows.append(row)
        total_flags += len(flag_events)
        total_commented += row["commented_count"]
        total_missing += len(missing_rows)
    return {
        "schema": GAP_SCHEMA,
        "dataset_games": total_games,
        "totals": {
            "flagged_total": total_flags,
            "commented_flags": total_commented,
            "missing_flags": total_missing,
            "comment_coverage": round(total_commented / total_flags, 4) if total_flags else None,
        },
        "games": game_rows,
    }


class BM25Index:
    """Small dependency-free BM25 over one text field of event cards."""

    def __init__(self, docs: list[dict[str, Any]], field: str, k1: float = 1.5, b: float = 0.75):
        self.k1 = k1
        self.b = b
        self.n_docs = len(docs)
        self.doc_tokens: list[list[str]] = [tokenize(doc.get(field, "")) for doc in docs]
        self.doc_len = [len(tokens) for tokens in self.doc_tokens]
        self.avgdl = (sum(self.doc_len) / self.n_docs) if self.n_docs else 0.0
        self.df: dict[str, int] = {}
        for tokens in self.doc_tokens:
            for token in set(tokens):
                self.df[token] = self.df.get(token, 0) + 1

    def idf(self, token: str) -> float:
        df = self.df.get(token, 0)
        return math.log(1.0 + (self.n_docs - df + 0.5) / (df + 0.5))

    def score(self, query_tokens: list[str]) -> list[float]:
        scores = [0.0] * self.n_docs
        if not query_tokens or not self.n_docs:
            return scores
        unique_query = list(dict.fromkeys(query_tokens))
        for index, tokens in enumerate(self.doc_tokens):
            if not tokens:
                continue
            tf: dict[str, int] = {}
            for token in tokens:
                tf[token] = tf.get(token, 0) + 1
            total = 0.0
            for q in unique_query:
                freq = tf.get(q, 0)
                if not freq:
                    continue
                denom = freq + self.k1 * (
                    1.0 - self.b + self.b * self.doc_len[index] / (self.avgdl or 1.0)
                )
                total += self.idf(q) * (freq * (self.k1 + 1.0) / denom)
            scores[index] = total
        return scores

    def rank(self, query_tokens: list[str]) -> list[int]:
        scores = self.score(query_tokens)
        return sorted(
            (index for index, value in enumerate(scores) if value > 0.0),
            key=lambda index: (-scores[index], index),
        )


ALLOWED_FILTERS = {
    "game_id",
    "color",
    "classification",
    "phase",
    "motif",
    "pattern",
    "has_note",
    "is_flag",
    "kind",
    "ply",
}


def _matches_filters(event: dict[str, Any], filters: dict[str, Any]) -> bool:
    for key, value in filters.items():
        if value is None or value == "":
            continue
        if key == "pattern":
            if str(value) not in (event.get("patterns") or []):
                return False
        elif key == "has_note":
            if bool(event.get("has_note")) != bool(value):
                return False
        elif key == "is_flag":
            if bool(event.get("is_flag")) != bool(value):
                return False
        elif key == "ply":
            if int(event.get("ply") or 0) != int(value):
                return False
        else:
            if event.get(key) != value:
                return False
    return True


def _public_event(event: dict[str, Any]) -> dict[str, Any]:
    """Stable case card returned by search (no internal index fields)."""
    return {
        "event_id": event["event_id"],
        "game_id": event["game_id"],
        "ply": event["ply"],
        "move_label": event["move_label"],
        "kind": event["kind"],
        "is_flag": event["is_flag"],
        "has_note": event["has_note"],
        "classification": event.get("classification"),
        "phase": event.get("phase"),
        "patterns": event.get("patterns") or [],
        "engine_fact": event.get("engine_fact"),
        "author_claim": event.get("author_claim"),
        "analyst_interpretation": event.get("analyst_interpretation"),
        "source": event.get("source"),
    }


def search_events(
    events: list[dict[str, Any]],
    query: str = "",
    *,
    filters: dict[str, Any] | None = None,
    top_k: int = 5,
    rrf_k: int = 60,
    allow_filter_only: bool = True,
    include_game_notes: bool = False,
) -> dict[str, Any]:
    """Search event cards: structured filters + BM25 (author/facts) + RRF.

    Returns the sibling-repo-style envelope: ``matched``, ``reason``, ``count``,
    ``results``. No lexical/structural overlap => ``matched: false`` (abstain).
    """
    top_k = max(1, min(int(top_k or 5), 50))
    raw_filters = dict(filters or {})
    unknown = sorted(set(raw_filters) - ALLOWED_FILTERS)
    if unknown:
        return {
            "matched": False,
            "reason": "unknown_filter",
            "unknown_filters": unknown,
            "query": query,
            "filters": raw_filters,
            "count": 0,
            "results": [],
        }
    candidates = [event for event in events if _matches_filters(event, raw_filters)]
    if not include_game_notes and str(raw_filters.get("kind") or "") != "game_note":
        candidates = [event for event in candidates if event.get("kind") != "game_note"]
    if not candidates:
        return {
            "matched": False,
            "reason": "no_filter_match" if raw_filters else "no_events",
            "query": query,
            "filters": raw_filters,
            "count": 0,
            "results": [],
        }
    query_tokens = expand_tokens(tokenize(query))
    if not query_tokens:
        if not raw_filters:
            return {
                "matched": False,
                "reason": "empty_query",
                "query": query,
                "filters": raw_filters,
                "count": 0,
                "results": [],
                "abstained": True,
            }
        ordered = sorted(
            candidates,
            key=lambda event: (
                0 if event.get("is_flag") and event.get("has_note") else 1,
                PRIORITY_LABELS.get(_priority_label(event), 1),
                SEVERITY_RANK.get(str(event.get("classification") or ""), 9),
                int(event["ply"]),
            ),
        )
        results = []
        for event in ordered[:top_k]:
            card = _public_event(event)
            card["score"] = 0.0
            results.append(card)
        return {
            "matched": True,
            "reason": "filter_only",
            "query": query,
            "filters": raw_filters,
            "count": len(ordered),
            "results": results,
            "abstained": False,
        }

    author_index = BM25Index(candidates, "author_text")
    fact_index = BM25Index(candidates, "fact_text")
    author_scores = author_index.score(query_tokens)
    fact_scores = fact_index.score(query_tokens)
    has_overlap = any(score > 0 for score in author_scores) or any(
        score > 0 for score in fact_scores
    )
    if not has_overlap:
        return {
            "matched": False,
            "reason": "no_token_overlap",
            "query": query,
            "filters": raw_filters,
            "count": 0,
            "results": [],
            "abstained": True,
        }
    author_rank = author_index.rank(query_tokens)
    fact_rank = fact_index.rank(query_tokens)
    rrf: dict[int, float] = {}
    for rank, index in enumerate(author_rank, start=1):
        rrf[index] = rrf.get(index, 0.0) + 1.0 / (rrf_k + rank)
    for rank, index in enumerate(fact_rank, start=1):
        rrf[index] = rrf.get(index, 0.0) + 1.0 / (rrf_k + rank)
    ordered_indices = sorted(
        rrf,
        key=lambda index: (
            -rrf[index],
            PRIORITY_LABELS.get(_priority_label(candidates[index]), 1),
            SEVERITY_RANK.get(str(candidates[index].get("classification") or ""), 9),
            candidates[index]["game_id"],
            int(candidates[index]["ply"]),
        ),
    )
    results = []
    for index in ordered_indices[:top_k]:
        card = _public_event(candidates[index])
        card["score"] = round(rrf[index], 6)
        card["bm25_author"] = round(author_scores[index], 6)
        card["bm25_facts"] = round(fact_scores[index], 6)
        results.append(card)
    return {
        "matched": True,
        "reason": None,
        "query": query,
        "filters": raw_filters,
        "count": len(ordered_indices),
        "results": results,
        "abstained": False,
    }


def _severity_sort_key(event: dict[str, Any]) -> tuple[int, int, int]:
    return (
        PRIORITY_LABELS.get(_priority_label(event), 1),
        SEVERITY_RANK.get(str(event.get("classification") or ""), 9),
        int(event["ply"]),
    )


def _pick_evenly(items: list[Any], limit: int) -> list[Any]:
    if limit <= 0 or not items:
        return []
    if len(items) <= limit:
        return list(items)
    step = (len(items) - 1) / (limit - 1) if limit > 1 else 0
    picked: list[int] = []
    for index in range(limit):
        pos = int(round(index * step))
        if not picked or picked[-1] != pos:
            picked.append(pos)
    return [items[pos] for pos in picked[:limit]]


def generate_auto_queries(
    events: list[dict[str, Any]],
    games: list[dict[str, Any]],
    *,
    text_limit: int = 12,
    structured_limit: int = 10,
) -> list[dict[str, Any]]:
    """Deterministic 20-30 query starter set: text (notes) + structured (flags).

    Text queries are the author's own words from held-out games; proxy relevance
    is same ``classification`` in another game (NOT ground-truth cause labels).
    Structured queries are filter queries over held-out flag attributes.
    Two negative controls check abstention.
    """
    queries: list[dict[str, Any]] = []
    noted = [
        event
        for event in events
        if event.get("has_note")
        and event.get("is_flag")
        and event.get("classification")
        and _as_dict(event.get("author_claim")).get("text")
    ]
    noted.sort(key=lambda e: (e["game_id"], int(e["ply"])))
    # Spread text queries across games where possible.
    by_game: dict[str, list[dict[str, Any]]] = {}
    for event in noted:
        by_game.setdefault(event["game_id"], []).append(event)
    text_events: list[dict[str, Any]] = []
    if by_game:
        game_ids = sorted(by_game)
        per_game = max(1, text_limit // len(game_ids))
        for game_id in game_ids:
            text_events.extend(_pick_evenly(by_game[game_id], per_game))
        if len(text_events) < text_limit:
            extras = [e for e in noted if e not in text_events]
            text_events.extend(_pick_evenly(extras, text_limit - len(text_events)))
    text_events = text_events[:text_limit]
    for index, event in enumerate(text_events, start=1):
        queries.append(
            {
                "id": f"text-{index:02d}:{event['event_id']}",
                "kind": "text",
                "query": str(event["author_claim"]["text"]),
                "filters": {},
                "holdout_game": event["game_id"],
                "expected_profile": {
                    "classification": event.get("classification"),
                    "phase": event.get("phase"),
                    "patterns": list(event.get("patterns") or []),
                },
                "label_source": "proxy:same_classification_in_another_game",
            }
        )
    structured_events: list[dict[str, Any]] = []
    flags_by_game: dict[str, list[dict[str, Any]]] = {}
    for event in events:
        if event.get("is_flag"):
            flags_by_game.setdefault(event["game_id"], []).append(event)
    per_game_struct = max(1, structured_limit // max(1, len(flags_by_game)))
    for game_id in sorted(flags_by_game):
        rows = sorted(flags_by_game[game_id], key=_severity_sort_key)
        structured_events.extend(_pick_evenly(rows, per_game_struct))
    if len(structured_events) < structured_limit:
        extras = [e for e in events if e.get("is_flag") and e not in structured_events]
        structured_events.extend(_pick_evenly(extras, structured_limit - len(structured_events)))
    structured_events = structured_events[:structured_limit]
    for index, event in enumerate(structured_events, start=1):
        holdout = event["game_id"]
        pool = [item for item in events if item.get("game_id") != holdout]
        filters: dict[str, Any] = {}
        if event.get("classification"):
            filters["classification"] = event["classification"]
        # Add narrowing facets only when they keep at least one match in the
        # remaining games; otherwise the held-out query would be unsatisfiable
        # by construction (evaluation noise, not retrieval failure).
        for extra_key, extra_value in (
            ("phase", event.get("phase")),
            ("pattern", (event.get("patterns") or [None])[0]),
        ):
            if not extra_value:
                continue
            trial = {**filters, extra_key: extra_value}
            if any(_matches_filters(item, trial) for item in pool):
                filters = trial
        if not filters:
            continue
        queries.append(
            {
                "id": f"struct-{index:02d}:{event['event_id']}",
                "kind": "structured",
                "query": "",
                "filters": filters,
                "holdout_game": event["game_id"],
                "expected_profile": {
                    "classification": event.get("classification"),
                    "phase": event.get("phase"),
                    "patterns": list(event.get("patterns") or []),
                },
                "label_source": "deterministic_filter_match",
            }
        )
    queries.append(
        {
            "id": "negative-01",
            "kind": "negative",
            "query": "quantum entanglement xylophone",
            "filters": {},
            "holdout_game": None,
            "expected_profile": None,
            "label_source": "abstention_control",
        }
    )
    queries.append(
        {
            "id": "negative-02",
            "kind": "negative",
            "query": "zzzz qqqq wwww",
            "filters": {},
            "holdout_game": None,
            "expected_profile": None,
            "label_source": "abstention_control",
        }
    )
    return queries


def _relevant_for_query(candidate: dict[str, Any], query: dict[str, Any]) -> bool:
    kind = query.get("kind")
    if kind == "negative":
        return False
    if kind == "structured":
        return _matches_filters(candidate, query.get("filters") or {})
    profile = query.get("expected_profile") or {}
    classification = profile.get("classification")
    if classification and candidate.get("classification") != classification:
        return False
    patterns = profile.get("patterns") or []
    if patterns:
        candidate_patterns = set(candidate.get("patterns") or [])
        if not any(pid in candidate_patterns for pid in patterns):
            return False
    # Exclude the held-out game from index; relevant events are other games.
    return candidate.get("game_id") != query.get("holdout_game")


def evaluate_retrieval(
    events: list[dict[str, Any]],
    games: list[dict[str, Any]],
    queries: list[dict[str, Any]] | None = None,
    *,
    top_k: int = 5,
    include_game_notes: bool = False,
) -> dict[str, Any]:
    """Leave-one-game-out evaluation with proxy labels + abstention controls."""
    work_events = (
        list(events)
        if include_game_notes
        else [event for event in events if event.get("kind") != "game_note"]
    )
    query_list = queries if queries is not None else generate_auto_queries(work_events, games)
    details: list[dict[str, Any]] = []
    metrics_rows: list[dict[str, float]] = []
    abstention_total = 0
    abstention_correct = 0
    for query in query_list:
        kind = query.get("kind")
        if kind == "negative":
            abstention_total += 1
            result = search_events(
                work_events,
                query.get("query", ""),
                filters=query.get("filters") or {},
                top_k=top_k,
            )
            correct = (not result.get("matched")) and result.get("reason") == "no_token_overlap"
            if correct:
                abstention_correct += 1
            details.append(
                {
                    "id": query.get("id"),
                    "kind": kind,
                    "query": query.get("query"),
                    "holdout_game": None,
                    "matched": result.get("matched"),
                    "reason": result.get("reason"),
                    "abstained": correct,
                    "top_5_events": [card["event_id"] for card in result.get("results") or []],
                }
            )
            continue
        holdout = query.get("holdout_game")
        pool = [event for event in work_events if event.get("game_id") != holdout]
        if not pool:
            continue
        relevant = [event for event in pool if _relevant_for_query(event, query)]
        if not relevant:
            details.append(
                {
                    "id": query.get("id"),
                    "kind": kind,
                    "query": query.get("query"),
                    "holdout_game": holdout,
                    "skipped": "no_relevant_proxy_event_in_pool",
                }
            )
            continue
        result = search_events(
            pool,
            query.get("query", ""),
            filters=query.get("filters") or {},
            top_k=top_k,
        )
        returned = result.get("results") or []
        relevant_ids = {event["event_id"] for event in relevant}
        hits = [card["event_id"] for card in returned if card["event_id"] in relevant_ids]
        recall = (len(hits) / len(relevant_ids)) if relevant_ids else 0.0
        precision = (len(hits) / len(returned)) if returned else 0.0
        mrr = 0.0
        for rank, card in enumerate(returned, start=1):
            if card["event_id"] in relevant_ids:
                mrr = 1.0 / rank
                break
        row = {
            "hits_at_5": 1.0 if hits else 0.0,
            "mrr_at_5": mrr,
            "recall_at_5": recall,
            "precision_at_5": precision,
        }
        metrics_rows.append(row)
        details.append(
            {
                "id": query.get("id"),
                "kind": kind,
                "query": query.get("query"),
                "filters": query.get("filters") or {},
                "holdout_game": holdout,
                "matched": result.get("matched"),
                "reason": result.get("reason"),
                "n_relevant": len(relevant_ids),
                "n_returned": len(returned),
                "relevant_in_top_k": hits,
                "metrics": row,
                "label_source": query.get("label_source"),
            }
        )

    def mean(key: str) -> float | None:
        if not metrics_rows:
            return None
        return round(sum(row[key] for row in metrics_rows) / len(metrics_rows), 4)

    return {
        "schema": EVAL_SCHEMA,
        "mode": "leave_one_game_out",
        # Freshness anchor: an eval report computed on older event cards is stale.
        "dataset_sha256": dataset_hash(events, games),
        "top_k": top_k,
        "n_queries": len(query_list),
        "n_evaluated": len(metrics_rows),
        "hits_at_5": mean("hits_at_5"),
        "mrr_at_5": mean("mrr_at_5"),
        "recall_at_5": mean("recall_at_5"),
        "precision_at_5": mean("precision_at_5"),
        "abstention_controls": abstention_total,
        "abstention_correct": abstention_correct,
        "abstention_accuracy": round(abstention_correct / abstention_total, 4)
        if abstention_total
        else None,
        "proxy_label_note": (
            "Text-query relevance is a deterministic proxy (same classification + any shared "
            "pattern from the held-out event, in another game); it is NOT human-judged cause "
            "relevance and NOT a validated pattern metric."
        ),
        "queries": details,
    }


def _jsonl_text(rows: list[dict[str, Any]]) -> str:
    return "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows)


def dataset_hash(events: list[dict[str, Any]], games: list[dict[str, Any]]) -> str:
    payload = _jsonl_text(events) + _jsonl_text(games)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def notes_sources_sha256(notes_dir: str | Path) -> str:
    """Content identity of raw ``human_notes/*.json`` files (sorted, byte-exact).

    Review-derived events do not include raw note text, so the SQLite S-layer
    needs its own input hash: a raw note edit changes ``human_notes`` rows even
    when the event dataset hash is unchanged (P58 / GT-139).
    """
    root = Path(notes_dir)
    digest = hashlib.sha256()
    if root.is_dir():
        for path in sorted(root.glob("*.json"), key=lambda item: item.name):
            digest.update(path.name.encode("utf-8"))
            digest.update(b"\0")
            try:
                digest.update(path.read_bytes())
            except OSError:
                digest.update(b"<unreadable>")
            digest.update(b"\0")
    return digest.hexdigest()


def write_outputs(
    out_dir: str | Path,
    events: list[dict[str, Any]],
    games: list[dict[str, Any]],
    *,
    sources: list[dict[str, Any]] | None = None,
    warnings: list[str] | None = None,
    gap_report: dict[str, Any] | None = None,
    eval_report: dict[str, Any] | None = None,
) -> dict[str, str]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths: dict[str, str] = {}
    events_path = out / "events.jsonl"
    events_path.write_text(_jsonl_text(events), encoding="utf-8", newline="\n")
    paths["events"] = str(events_path)
    games_path = out / "games.jsonl"
    games_path.write_text(_jsonl_text(games), encoding="utf-8", newline="\n")
    paths["games"] = str(games_path)
    gap = gap_report if gap_report is not None else build_gap_report(events, games)
    gap_path = out / "gap_report.json"
    gap_path.write_text(json.dumps(gap, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    paths["gap_report"] = str(gap_path)
    if eval_report is not None:
        eval_path = out / "eval_report.json"
        eval_path.write_text(
            json.dumps(eval_report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        paths["eval_report"] = str(eval_path)
    meta = {
        "schema": SCHEMA,
        "dataset_sha256": dataset_hash(events, games),
        "n_events": len(events),
        "n_games": len(games),
        "sources": sources or [],
        "warnings": warnings or [],
    }
    meta_path = out / "dataset_meta.json"
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    paths["dataset_meta"] = str(meta_path)
    return paths


def load_events_jsonl(path: str | Path) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                events.append(json.loads(line))
    return events


def format_gap_summary(report: dict[str, Any]) -> str:
    totals = report.get("totals") or {}
    lines = [
        f"games={report.get('dataset_games')} flags={totals.get('flagged_total')} "
        f"commented={totals.get('commented_flags')} missing={totals.get('missing_flags')} "
        f"coverage={totals.get('comment_coverage')}"
    ]
    for game in report.get("games") or []:
        if not game.get("missing_flags") and not game.get("missing_game_note"):
            continue
        missing = ", ".join(
            f"{item['move_label']} ({item['classification'] or item['priority']})"
            for item in game.get("missing_flags") or []
        )
        top = game.get("top_unflagged_time")
        extra = []
        if missing:
            extra.append(f"missing: {missing}")
        if not game.get("game_note_present"):
            extra.append("no game note")
        if top and not top.get("has_note"):
            extra.append(f"top-time unflagged {top['move_label']} ({top.get('time_spent_s')} s)")
        lines.append(f"{game['game_id']}: " + "; ".join(extra))
    return "\n".join(lines)


def default_data_dir() -> Path:
    return Path(__file__).resolve().parents[3] / "data"


def default_out_dir() -> Path:
    return default_data_dir() / "human_retrieval"


def env_root() -> Path:
    return Path(__file__).resolve().parents[3]


__all__ = [
    "ALLOWED_FILTERS",
    "BM25Index",
    "EVAL_SCHEMA",
    "EVENT_SCHEMA",
    "GAME_SCHEMA",
    "GAP_SCHEMA",
    "SCHEMA",
    "SYNONYM_MAP",
    "build_event_store",
    "build_gap_report",
    "dataset_hash",
    "default_data_dir",
    "default_out_dir",
    "evaluate_retrieval",
    "expand_tokens",
    "flags_from_report",
    "format_gap_summary",
    "generate_auto_queries",
    "load_events_jsonl",
    "normalize_text",
    "notes_sources_sha256",
    "parse_pgn_clocks",
    "search_events",
    "tokenize",
    "write_outputs",
]
