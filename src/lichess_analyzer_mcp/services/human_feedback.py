"""Thin orchestration for the S-layer human-feedback MCP tool.

The MCP surface ``lichess_human_feedback`` exposes four deterministic,
LLM-free actions over the local human annotation layer:

* ``status`` - read-only freshness + coverage of the P0 retrieval store and
  the SQLite S-layer archive against live source files (human_notes,
  human_review, reports, pgn_cache);
* ``sync``   - rebuild stale derived artifacts (P0 JSONL/JSON + SQLite human_*
  tables). Never edits source files, never calls an LLM; unchanged inputs
  perform zero writes (``noop=True``, P103);
* ``search`` - BM25 + structured filters + RRF over live event cards with
  abstention (built from source files, so there is no stale index);
* ``gaps``   - read-only annotation gap report from live event cards.

Design boundaries
-----------------
* Source of truth stays on disk (``data/human_notes``, ``data/human_review``,
  ``data/reports``, ``data/pgn_cache``).
* ``status``/``search``/``gaps`` never create the SQLite file or any output
  directory; only ``sync`` writes derived artifacts.
* ``sync`` refuses to write when no reviewed games exist (it would otherwise
  replace a good archive with empty artifacts).
* Freshness is anchored on two input hashes (P58 / GT-139):
  ``dataset_sha256`` (review/report/PGN derived events + games) and
  ``notes_sha256`` (raw human_notes content, which feeds human_notes rows even
  when events do not change), plus a live comparison of ``human_notes.updated``
  vs ``human_review.source.notes_updated`` to expose stale reviews.

Paths resolve from the repository default (``<repo>/data``), overridable by
``LICHESS_DATA_DIR`` and ``LICHESS_ANALYTICS_DB`` (tests, bridge child jobs).
"""

from __future__ import annotations

import json
import os
import sqlite3
import sys
from pathlib import Path
from typing import Any

from lichess_analyzer_mcp.services.human_feedback_retrieval import (
    ALLOWED_FILTERS,
    _load_reviews,
    build_event_store,
    build_gap_report,
    dataset_hash,
    default_data_dir,
    evaluate_retrieval,
    format_gap_summary,
    notes_sources_sha256,
    search_events,
    write_outputs,
)
from lichess_analyzer_mcp.services.human_llm_cache import find_fresh_entry
from lichess_analyzer_mcp.services.logger import get_logger

log = get_logger("human_feedback")

STATUS_SCHEMA = "human_feedback_status_v1"
SYNC_SCHEMA = "human_feedback_sync_v1"
SEARCH_SCHEMA = "human_feedback_search_v1"
GAPS_VIEW_SCHEMA = "human_feedback_gaps_view_v1"

_COLOR_VALUES = ("white", "black")
_BOOL_FILTERS = ("has_note", "is_flag")
_TOP_K_MAX = 50
_CORE_P0_FILES = ("events.jsonl", "games.jsonl", "gap_report.json", "dataset_meta.json")


def resolve_paths(data_dir: str | None = None, db_path: str | None = None) -> dict[str, str]:
    """Resolve data / P0 out / SQLite DB paths.

    Explicit arguments win; env overrides (``LICHESS_DATA_DIR`` for the data
    root, ``LICHESS_ANALYTICS_DB`` for the DB) apply only when the argument is
    omitted. An explicit ``data_dir`` always derives the DB path from itself,
    so a test/temp data dir can never touch the production DB through env.
    """
    explicit_data = bool(data_dir is not None and str(data_dir).strip())
    if explicit_data:
        base = os.path.abspath(str(data_dir).strip())
    else:
        base = os.path.abspath(
            os.environ.get("LICHESS_DATA_DIR", "").strip() or str(default_data_dir())
        )
    default_db = os.path.join(base, "analytics.db")
    if db_path is not None and str(db_path).strip():
        db = os.path.abspath(str(db_path).strip())
    elif explicit_data:
        db = default_db
    else:
        db = os.path.abspath(os.environ.get("LICHESS_ANALYTICS_DB", "").strip() or default_db)
    return {
        "data_dir": base,
        "out_dir": os.path.join(base, "human_retrieval"),
        "db_path": db,
    }


def _read_json_object(path: str) -> dict[str, Any] | None:
    try:
        with open(path, encoding="utf-8") as fh:
            doc = json.load(fh)
    except (OSError, json.JSONDecodeError):
        return None
    return doc if isinstance(doc, dict) else None


def _json_map(value: Any) -> dict[str, Any]:
    try:
        parsed = json.loads(value) if isinstance(value, str) else value
    except (TypeError, ValueError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _json_list(value: Any) -> list[Any]:
    try:
        parsed = json.loads(value) if isinstance(value, str) else value
    except (TypeError, ValueError):
        return []
    return parsed if isinstance(parsed, list) else []


def _load_note_docs(data_dir: str) -> tuple[dict[str, dict[str, Any]], list[str]]:
    """Read raw human_notes_v1 files keyed by game_id (read-only)."""
    notes_dir = os.path.join(data_dir, "human_notes")
    docs: dict[str, dict[str, Any]] = {}
    warnings: list[str] = []
    if not os.path.isdir(notes_dir):
        return docs, warnings
    for name in sorted(os.listdir(notes_dir)):
        if not name.endswith(".json"):
            continue
        doc = _read_json_object(os.path.join(notes_dir, name))
        if doc is None:
            warnings.append(f"notes unreadable: {name}")
            continue
        game_id = str(doc.get("game_id") or os.path.splitext(name)[0])
        docs[game_id] = doc
    return docs, warnings


def _live_note_stats(note_docs: dict[str, dict[str, Any]], data_dir: str) -> dict[str, int]:
    """Read-only live-note coverage counts (CP1) computed from files on disk."""
    reviews, _review_warnings = _load_reviews(Path(data_dir) / "human_review")
    live_move_notes = 0
    live_games_with_move_notes = 0
    live_game_notes = 0
    covered = 0
    reviewed_current_games = 0
    stale_llm_excluded = 0
    llm_coded_notes_fresh = 0
    llm_coded_games = 0
    for gid, doc in note_docs.items():
        moves: list[dict[str, Any]] = []
        for item in doc.get("move_notes") or []:
            if not isinstance(item, dict):
                continue
            ply_raw = item.get("ply")
            if isinstance(ply_raw, bool) or not isinstance(ply_raw, int):
                continue
            if not str(item.get("text") or "").strip():
                continue
            moves.append(item)
        gnotes = [
            item
            for item in doc.get("game_notes") or []
            if isinstance(item, dict) and str(item.get("text") or "").strip()
        ]
        live_move_notes += len(moves)
        live_game_notes += len(gnotes)
        if not moves:
            continue
        live_games_with_move_notes += 1
        review_entry = reviews.get(gid)
        review = review_entry[1] if review_entry else {}
        rnotes: dict[int, dict[str, Any]] = {}
        for rn in review.get("notes") or []:
            if isinstance(rn, dict) and isinstance(rn.get("ply"), int):
                if not isinstance(rn.get("ply"), bool):
                    rnotes[int(rn["ply"])] = rn
        matched = 0
        game_coded = False
        for item in moves:
            ply = int(item["ply"])
            text = str(item.get("text") or "").strip()
            rn = rnotes.get(ply)
            if rn is not None and str(rn.get("comment") or "").strip() == text:
                matched += 1
            elif (
                rn is not None and isinstance(rn.get("llm"), dict) and rn["llm"].get("cause_codes")
            ):
                stale_llm_excluded += 1
            entry = find_fresh_entry(data_dir, gid, ply, text, codebook_version="v1")
            if entry is not None:
                llm_coded_notes_fresh += 1
                game_coded = True
        covered += matched
        if matched == len(moves):
            reviewed_current_games += 1
        if game_coded:
            llm_coded_games += 1
    return {
        "live_move_notes": live_move_notes,
        "live_games_with_move_notes": live_games_with_move_notes,
        "live_game_notes": live_game_notes,
        "reviewed_current_games": reviewed_current_games,
        "live_notes_covered_by_current_review": covered,
        "stale_llm_excluded": stale_llm_excluded,
        "llm_coded_notes_fresh": llm_coded_notes_fresh,
        "llm_coded_games": llm_coded_games,
    }


def _live_stale_reviews(
    note_docs: dict[str, dict[str, Any]],
    reviewed_ids: set[str],
    review_notes_updated: dict[str, Any],
) -> dict[str, str]:
    """Same staleness rule as the SQLite sync, computed live from sources."""
    stale: dict[str, str] = {}
    for game_id, doc in note_docs.items():
        if game_id not in reviewed_ids:
            stale[game_id] = "review_missing"
            continue
        notes_updated = str(doc.get("updated") or "")
        reviewed_updated = str(review_notes_updated.get(game_id) or "")
        if notes_updated and reviewed_updated and notes_updated != reviewed_updated:
            stale[game_id] = "notes_newer_than_review"
    return stale


def _eval_state(eval_path: str, live_hash: str | None) -> dict[str, Any]:
    present = os.path.isfile(eval_path)
    if not present:
        return {"present": False, "state": "missing", "dataset_sha256": None, "matches_live": None}
    doc = _read_json_object(eval_path)
    if doc is None:
        return {
            "present": True,
            "state": "unreadable",
            "dataset_sha256": None,
            "matches_live": None,
        }
    stored = doc.get("dataset_sha256")
    matches = bool(live_hash and stored == live_hash)
    return {
        "present": True,
        "state": "fresh" if matches else "stale",
        "dataset_sha256": stored,
        "matches_live": matches,
    }


def _p0_freshness(out_dir: str, live_hash: str | None) -> dict[str, Any]:
    meta_path = os.path.join(out_dir, "dataset_meta.json")
    eval_info = _eval_state(os.path.join(out_dir, "eval_report.json"), live_hash)
    if not os.path.isfile(meta_path):
        return {
            "present": False,
            "state": "missing",
            "dataset_sha256": None,
            "matches_live": None,
            "events": None,
            "games": None,
            "eval": eval_info,
        }
    meta = _read_json_object(meta_path)
    if meta is None:
        return {
            "present": True,
            "state": "unreadable",
            "dataset_sha256": None,
            "matches_live": None,
            "events": None,
            "games": None,
            "eval": eval_info,
        }
    stored = meta.get("dataset_sha256")
    matches = bool(live_hash and stored == live_hash)
    return {
        "present": True,
        "state": "fresh" if matches else "stale",
        "dataset_sha256": stored,
        "matches_live": matches,
        "events": meta.get("n_events"),
        "games": meta.get("n_games"),
        "eval": eval_info,
    }


def _sqlite_freshness(
    db_path: str, live_hash: str | None, live_notes_sha: str | None
) -> dict[str, Any]:
    """Read-only freshness probe (never creates/migrates the DB file)."""
    if not os.path.isfile(db_path):
        return {"present": False, "state": "missing", "dataset_sha256": None, "matches_live": None}
    conn: sqlite3.Connection | None = None
    try:
        uri = Path(db_path).resolve().as_uri() + "?mode=ro"
        conn = sqlite3.connect(uri, uri=True, timeout=5)
        conn.row_factory = sqlite3.Row
        tables = {
            str(row[0])
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        if "store_meta" not in tables:
            return {
                "present": True,
                "state": "stale",
                "reason": "s_layer_tables_missing",
                "dataset_sha256": None,
                "matches_live": False,
            }
        meta = {
            str(row["key"]): row["value"]
            for row in conn.execute("SELECT key, value FROM store_meta").fetchall()
        }
    except sqlite3.Error as exc:
        return {
            "present": True,
            "state": "unreadable",
            "detail": f"{type(exc).__name__}: {exc}",
            "dataset_sha256": None,
            "matches_live": None,
        }
    finally:
        if conn is not None:
            conn.close()
    stored = meta.get("human_feedback_dataset_sha256")
    if not stored:
        return {
            "present": True,
            "state": "stale",
            "reason": "s_layer_meta_missing",
            "schema_version": meta.get("archive_schema_version"),
            "dataset_sha256": None,
            "matches_live": False,
        }
    dataset_matches = bool(live_hash and stored == live_hash)
    stored_notes = meta.get("human_feedback_notes_sha256")
    notes_match = bool(stored_notes and live_notes_sha and stored_notes == live_notes_sha)
    if dataset_matches and notes_match:
        state, reason = "fresh", None
    elif not dataset_matches:
        state, reason = "stale", "dataset_changed_since_sync"
    elif not stored_notes:
        state, reason = "stale", "notes_hash_missing"
    else:
        state, reason = "stale", "notes_changed_since_sync"
    synced_raw = meta.get("human_feedback_synced_ts")
    try:
        synced_ts = int(synced_raw) if synced_raw else None
    except (TypeError, ValueError):
        synced_ts = None
    info: dict[str, Any] = {
        "present": True,
        "state": state,
        "schema_version": meta.get("archive_schema_version"),
        "dataset_sha256": stored,
        "matches_live": dataset_matches,
        "notes_sha256": stored_notes,
        "notes_matches_live": notes_match,
        "synced_ts": synced_ts,
        "recorded_unreviewed_games": sorted(
            str(g) for g in _json_list(meta.get("human_feedback_unreviewed_games"))
        ),
        "recorded_stale_reviews": _json_map(meta.get("human_feedback_stale_reviews")),
    }
    if reason:
        info["reason"] = reason
    return info


def _artifact_state(p0: dict[str, Any], sqlite_info: dict[str, Any]) -> tuple[str, list[str]]:
    """Combine P0 + SQLite + optional eval freshness into one state + targets."""
    targets: list[str] = []
    states: list[str] = []
    if p0.get("state") != "fresh":
        targets.append("p0")
        states.append(str(p0.get("state")))
    eval_info = p0.get("eval") or {}
    if eval_info.get("present") and eval_info.get("state") != "fresh":
        targets.append("p0.eval")
        states.append(str(eval_info.get("state")))
    if sqlite_info.get("state") != "fresh":
        targets.append("sqlite")
        states.append(str(sqlite_info.get("state")))
    if not states:
        return "fresh", targets
    if any(state in ("stale", "unreadable") for state in states):
        return "stale", targets
    # Only "missing" states remain; both required artifacts absent = never built.
    required_missing = int(p0.get("state") == "missing") + int(
        sqlite_info.get("state") == "missing"
    )
    if required_missing == 2:
        return "not_built", targets
    return "partial", targets


def feedback_status(*, data_dir: str | None = None, db_path: str | None = None) -> dict[str, Any]:
    """Read-only freshness + coverage snapshot of the S-layer archive."""
    paths = resolve_paths(data_dir, db_path)
    events, games, sources, warnings = build_event_store(paths["data_dir"])
    note_docs, note_warnings = _load_note_docs(paths["data_dir"])
    warnings = [*warnings, *note_warnings]
    live_hash = dataset_hash(events, games) if (events or games) else None
    live_notes_sha = notes_sources_sha256(os.path.join(paths["data_dir"], "human_notes"))

    reviewed_ids = {str(source.get("game_id") or "") for source in sources}
    review_notes_updated = {
        str(source.get("game_id") or ""): source.get("notes_updated") for source in sources
    }
    stale_reviews = _live_stale_reviews(note_docs, reviewed_ids, review_notes_updated)
    live_stats = _live_note_stats(note_docs, paths["data_dir"])
    gap = build_gap_report(events, games)

    p0 = _p0_freshness(paths["out_dir"], live_hash)
    sqlite_info = _sqlite_freshness(paths["db_path"], live_hash, live_notes_sha)

    if not events and not games and not note_docs:
        state = "no_data"
        stale_targets: list[str] = []
    else:
        artifact_state, stale_targets = _artifact_state(p0, sqlite_info)
        if not sources:
            # Raw notes exist but no review has been generated yet.
            state = "needs_review"
        elif artifact_state == "fresh":
            state = "needs_review" if stale_reviews else "fresh"
        else:
            state = artifact_state

    next_actions: list[str] = []
    if state != "no_data":
        if (
            sources
            and any(target in ("p0", "p0.eval", "sqlite") for target in stale_targets)
            and (events or games)
        ):
            next_actions.append("sync")
        if stale_reviews:
            next_actions.append("review")

    return {
        "schema": STATUS_SCHEMA,
        "action": "status",
        "status": "ok",
        "state": state,
        "dataset_sha256": live_hash,
        "notes_sha256": live_notes_sha,
        "counts": {
            "note_files": len(note_docs),
            "reviewed_games": sum(1 for game in games if game.get("has_review")),
            "events": len(events),
            "flagged_total": gap["totals"]["flagged_total"],
            "commented_flags": gap["totals"]["commented_flags"],
            "missing_flags": gap["totals"]["missing_flags"],
            "comment_coverage": gap["totals"]["comment_coverage"],
            "unreviewed_games": sorted(
                game_id for game_id, reason in stale_reviews.items() if reason == "review_missing"
            ),
            **live_stats,
        },
        "freshness": {
            "stale_targets": stale_targets,
            "p0_store": p0,
            "sqlite_archive": sqlite_info,
            "reviews": {
                "reviewed_games": len(games),
                "note_files": len(note_docs),
                "current": not stale_reviews,
                "stale_reviews": stale_reviews,
            },
        },
        "next_actions": next_actions,
        "warnings": warnings,
    }


def _write_eval_report(out_dir: str, eval_report: dict[str, Any]) -> str:
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "eval_report.json")
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(eval_report, ensure_ascii=False, indent=2) + "\n")
    return path


def _sync_sqlite(
    paths: dict[str, str], events: list[dict[str, Any]], games: list[dict[str, Any]]
) -> dict[str, Any]:
    """Refresh SQLite S-layer tables through scripts/analytics_db.py.

    The installed MCP server only has ``<repo>/src`` on sys.path, so the repo
    root is added explicitly before importing the scripts package (GT-029).
    """
    repo_root = str(Path(__file__).resolve().parents[3])
    try:
        if repo_root not in sys.path:
            sys.path.insert(0, repo_root)
        from scripts.analytics_db import sync_human_feedback  # noqa: PLC0415

        synced = sync_human_feedback(
            paths["db_path"], paths["data_dir"], events=events, games=games
        )
        return {
            "ok": bool(synced.get("ok", True)),
            "db_path": paths["db_path"],
            **{key: value for key, value in synced.items() if key != "ok"},
        }
    except Exception as exc:  # noqa: BLE001 - report partial sync, never lose P0 result
        log.exception("sqlite S-layer sync failed | db=%s", paths["db_path"])
        return {
            "ok": False,
            "db_path": paths["db_path"],
            "error": f"{type(exc).__name__}: {exc}",
        }


def feedback_sync(
    *, include_eval: bool = False, data_dir: str | None = None, db_path: str | None = None
) -> dict[str, Any]:
    """Rebuild stale derived S-layer artifacts; identical inputs = 0 writes."""
    paths = resolve_paths(data_dir, db_path)
    events, games, sources, warnings = build_event_store(paths["data_dir"])
    if not sources or (not events and not games):
        return {
            "schema": SYNC_SCHEMA,
            "action": "sync",
            "status": "error",
            "reason": "no_reviewed_games",
            "detail": "No human_review + report pairs found; nothing was written.",
            "dataset_sha256": None,
            "written": {},
            "warnings": warnings,
        }
    live_hash = dataset_hash(events, games)
    live_notes_sha = notes_sources_sha256(os.path.join(paths["data_dir"], "human_notes"))
    gap = build_gap_report(events, games)

    p0 = _p0_freshness(paths["out_dir"], live_hash)
    core_present = all(
        os.path.isfile(os.path.join(paths["out_dir"], name)) for name in _CORE_P0_FILES
    )
    core_fresh = p0.get("state") == "fresh" and core_present
    eval_info = p0.get("eval") or {}
    eval_present = bool(eval_info.get("present"))
    eval_fresh = eval_info.get("state") == "fresh"
    # A previously generated eval report must not silently become stale.
    refresh_eval = bool(include_eval) or eval_present
    eval_needs_write = refresh_eval and not eval_fresh
    core_needs_write = not core_fresh

    sqlite_info = _sqlite_freshness(paths["db_path"], live_hash, live_notes_sha)
    sqlite_needs_write = sqlite_info.get("state") != "fresh"

    written: dict[str, str] = {}
    eval_report: dict[str, Any] | None = None
    if core_needs_write:
        if eval_needs_write:
            eval_report = evaluate_retrieval(events, games)
        written = write_outputs(
            paths["out_dir"],
            events,
            games,
            sources=sources,
            warnings=warnings,
            gap_report=gap,
            eval_report=eval_report,
        )
    elif eval_needs_write:
        eval_report = evaluate_retrieval(events, games)
        written["eval_report"] = _write_eval_report(paths["out_dir"], eval_report)

    if sqlite_needs_write:
        sqlite_result = _sync_sqlite(paths, events, games)
    else:
        sqlite_result = {
            "ok": True,
            "skipped": True,
            "noop": True,
            "reason": "up_to_date",
            "db_path": paths["db_path"],
        }

    if eval_report is not None:
        eval_summary: dict[str, Any] = {
            "written": True,
            "dataset_sha256": eval_report.get("dataset_sha256"),
            "n_queries": eval_report.get("n_queries"),
            "n_evaluated": eval_report.get("n_evaluated"),
            "hits_at_5": eval_report.get("hits_at_5"),
            "mrr_at_5": eval_report.get("mrr_at_5"),
        }
    elif eval_present and eval_fresh:
        eval_summary = {"written": False, "reason": "up_to_date", "dataset_sha256": live_hash}
    else:
        eval_summary = {"written": False, "reason": "not_requested"}

    noop = not written and not sqlite_needs_write
    return {
        "schema": SYNC_SCHEMA,
        "action": "sync",
        "status": "ok" if sqlite_result.get("ok") else "partial",
        "noop": noop,
        "dataset_sha256": live_hash,
        "notes_sha256": live_notes_sha,
        "events": len(events),
        "games": len(games),
        "gap": gap["totals"],
        "written": written,
        "eval_report": eval_summary,
        "sqlite": sqlite_result,
        "warnings": warnings,
    }


def _invalid_search(
    reason: str, detail: str, query: str, filters: dict[str, Any]
) -> dict[str, Any]:
    return {
        "schema": SEARCH_SCHEMA,
        "action": "search",
        "status": "error",
        "matched": False,
        "reason": reason,
        "detail": detail,
        "query": query,
        "filters": filters,
        "count": 0,
        "results": [],
        "abstained": True,
    }


def feedback_search(
    query: str = "",
    *,
    top_k: int = 5,
    filters: dict[str, Any] | None = None,
    data_dir: str | None = None,
) -> dict[str, Any]:
    """Search live event cards with BM25 + filters + RRF and abstention."""
    paths = resolve_paths(data_dir)
    cleaned: dict[str, Any] = {}
    for key, value in (filters or {}).items():
        if value is None or value == "":
            continue
        cleaned[str(key)] = value
    unknown = sorted(set(cleaned) - ALLOWED_FILTERS)
    if unknown:
        env = _invalid_search(
            "unknown_filter", f"unknown filters: {', '.join(unknown)}", query, cleaned
        )
        env["unknown_filters"] = unknown
        return env
    color = cleaned.get("color")
    if color is not None and color not in _COLOR_VALUES:
        return _invalid_search("invalid_filter", "color must be 'white' or 'black'", query, cleaned)
    for key in _BOOL_FILTERS:
        if key in cleaned and not isinstance(cleaned[key], bool):
            return _invalid_search("invalid_filter", f"{key} must be a boolean", query, cleaned)
    try:
        requested_top_k = int(top_k) if top_k is not None else 5
    except (TypeError, ValueError):
        return _invalid_search("invalid_filter", "top_k must be an integer", query, cleaned)
    applied_top_k = max(1, min(requested_top_k, _TOP_K_MAX))
    clamped: dict[str, Any] | None = None
    if applied_top_k != requested_top_k:
        # P50: silent clamping = inconsistent behaviour; expose + log it.
        log.warning("[clamp] top_k=%s clamped to %s", requested_top_k, applied_top_k)
        clamped = {"top_k": {"requested": requested_top_k, "applied": applied_top_k}}

    events, games, _sources, warnings = build_event_store(paths["data_dir"])
    live_hash = dataset_hash(events, games) if (events or games) else None
    result = search_events(events, query, filters=cleaned, top_k=applied_top_k)
    out: dict[str, Any] = {
        "schema": SEARCH_SCHEMA,
        "action": "search",
        "status": "ok",
        "dataset_sha256": live_hash,
        "n_events": len(events),
        **result,
    }
    if clamped:
        out["clamped"] = clamped
    if warnings:
        out["warnings"] = warnings
    return out


def feedback_gaps(*, data_dir: str | None = None) -> dict[str, Any]:
    """Read-only annotation gap report from live event cards."""
    paths = resolve_paths(data_dir)
    events, games, _sources, warnings = build_event_store(paths["data_dir"])
    gap = build_gap_report(events, games)
    out: dict[str, Any] = {
        "schema": GAPS_VIEW_SCHEMA,
        "action": "gaps",
        "status": "ok",
        "dataset_sha256": dataset_hash(events, games) if (events or games) else None,
        "summary": format_gap_summary(gap),
        "gap": gap,
    }
    if warnings:
        out["warnings"] = warnings
    return out


__all__ = [
    "GAPS_VIEW_SCHEMA",
    "SEARCH_SCHEMA",
    "STATUS_SCHEMA",
    "SYNC_SCHEMA",
    "feedback_gaps",
    "feedback_search",
    "feedback_status",
    "feedback_sync",
    "resolve_paths",
]
