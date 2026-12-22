"""Read-only privacy-safe audit of local narrative corpus (I1).

Scans `data/reports/`, `data/game_cache/` and the local `analytics.db`
narratives table. It emits counts and anonymized metadata only: no usernames,
no report text, no PGNs, no tokens, no secrets. Use it to build the candidate
pool for the versioned gold set (I2).

Usage:
    python -X utf8 scripts/audit_narrative_corpus.py --out data/narrative_corpus_manifest.json
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
from collections import Counter
from typing import Any

_FILE_RE = re.compile(r"^([A-Za-z0-9]+)_(white|black)_d(\d+)")
_GAME_RE = re.compile(r"^single_game_([A-Za-z0-9]+)_")
_DB_IDENTITY_COLUMNS = (
    "contract",
    "prompt_version",
    "prompt_hash",
    "fact_pack_version",
    "fact_pack_variant",
    "fact_pack_hash",
    "validator_version",
    "analysis_run_id",
    "engine_policy",
    "depth",
    "input_facts_hash",
    "cache_identity",
)


def _load_json(path: str) -> tuple[dict[str, Any] | None, str | None]:
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        return None, type(exc).__name__
    return (data, None) if isinstance(data, dict) else (None, "not_an_object")


def _pick_report_blocks(doc: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    compact = doc.get("compact") if isinstance(doc.get("compact"), dict) else {}
    detailed = doc.get("detailed") if isinstance(doc.get("detailed"), dict) else {}
    if not compact and isinstance(doc.get("v"), str) and isinstance(doc.get("game"), dict):
        compact = doc
    if not detailed and isinstance(doc.get("schema_version"), str) and "flagged_moves" in doc:
        detailed = doc
    return compact, detailed


def _report_record(path: str, rel: str) -> dict[str, Any]:
    doc, error = _load_json(path)
    record: dict[str, Any] = {
        "file": rel,
        "bytes": os.path.getsize(path),
        "valid_json": error is None,
    }
    if error or doc is None:
        record["error"] = error
        return record
    compact, detailed = _pick_report_blocks(doc)
    game = compact.get("game") if isinstance(compact.get("game"), dict) else {}
    match = _GAME_RE.match(os.path.basename(path))
    game_id = game.get("id") or detailed.get("game_id") or (match.group(1) if match else "")
    color = game.get("color") or detailed.get("color") or ""
    depth = game.get("depth") if game.get("depth") is not None else detailed.get("depth")
    pipeline = compact.get("pipeline") if isinstance(compact.get("pipeline"), dict) else {}
    detailed_meta = (
        detailed.get("report_meta") if isinstance(detailed.get("report_meta"), dict) else {}
    )
    llm = detailed.get("llm") if isinstance(detailed.get("llm"), dict) else {}
    identity = llm.get("narrative_identity")
    vector = llm.get("narrative_vector")
    report_text = detailed.get("report") or compact.get("report") or ""
    flags = compact.get("flags") if isinstance(compact.get("flags"), list) else None
    if flags is None:
        detailed_flags = detailed.get("flagged_moves")
        flags = detailed_flags if isinstance(detailed_flags, list) else []
    patterns = compact.get("patterns") if isinstance(compact.get("patterns"), list) else []
    record.update(
        {
            "game_id": str(game_id or ""),
            "color": str(color or ""),
            "depth": depth if isinstance(depth, int) else None,
            "compact_version": compact.get("v"),
            "detailed_version": detailed.get("schema_version"),
            "source": detailed_meta.get("source") or pipeline.get("coaching") or None,
            "provider": llm.get("provider"),
            "analysis_run_id": (
                (detailed.get("analysis") or {}).get("run_id")
                if isinstance(detailed.get("analysis"), dict)
                else None
            ),
            "engine_policy": (
                (compact.get("summary") or {}).get("src")
                if isinstance(compact.get("summary"), dict)
                else None
            ),
            "has_narrative_identity": isinstance(identity, dict) and bool(identity),
            "has_narrative_vector": isinstance(vector, dict) and bool(vector.get("hash")),
            "report_chars": len(str(report_text or "")),
            "flags": len(flags),
            "patterns": len(patterns),
        }
    )
    return record


def _cache_record(path: str, rel: str) -> dict[str, Any]:
    doc, error = _load_json(path)
    record: dict[str, Any] = {
        "file": rel,
        "bytes": os.path.getsize(path),
        "valid_json": error is None,
    }
    if error or doc is None:
        record["error"] = error
        return record
    match = _FILE_RE.match(os.path.basename(path))
    game = doc.get("game") if isinstance(doc.get("game"), dict) else {}
    moves = doc.get("moves") if isinstance(doc.get("moves"), list) else []
    classes = Counter(
        str(move.get("classification"))
        for move in moves
        if isinstance(move, dict) and move.get("classification")
    )
    record.update(
        {
            "game_id": str(game.get("id") or (match.group(1) if match else "")),
            "color": str(game.get("color") or (match.group(2) if match else "")),
            "depth": int(match.group(3)) if match else None,
            "moves_analyzed": sum(
                1 for move in moves if isinstance(move, dict) and move.get("analyzed", True)
            ),
            "blunders": int(classes.get("blunder", 0)),
            "mistakes": int(classes.get("mistake", 0)),
            "inaccuracies": int(classes.get("inaccuracy", 0)),
            "evaluation_errors": doc.get("evaluation_errors"),
            "policy_run_id": doc.get("policy_run_id") or doc.get("run_id"),
            "nodes_cap": doc.get("nodes_cap"),
            "engine_hash_mb": doc.get("engine_hash_mb"),
        }
    )
    return record


def _db_summary(db_path: str) -> dict[str, Any]:
    result: dict[str, Any] = {
        "present": os.path.isfile(db_path),
        "narrative_rows": 0,
        "narratives_with_complete_identity": 0,
        "narratives_legacy_or_incomplete": 0,
        "narratives_with_vector": 0,
        "identity_columns": [],
    }
    if not result["present"]:
        return result
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
    except sqlite3.Error as exc:
        result["error"] = type(exc).__name__
        return result
    try:
        tables = {
            row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        if "narratives" not in tables:
            return result
        present = {row[1] for row in conn.execute("PRAGMA table_info(narratives)")}
        identity_cols = [name for name in _DB_IDENTITY_COLUMNS if name in present]
        result["identity_columns"] = identity_cols
        select_cols = ["provider", "model"] + identity_cols
        if "game_id" in present:
            select_cols.append("game_id")
        if "color" in present:
            select_cols.append("color")
        for row in conn.execute(f"SELECT {', '.join(select_cols)} FROM narratives"):
            result["narrative_rows"] += 1
            complete = all(
                row[name] not in (None, "") for name in _DB_IDENTITY_COLUMNS if name in present
            )
            if all(name in present for name in _DB_IDENTITY_COLUMNS) and complete:
                result["narratives_with_complete_identity"] += 1
            else:
                result["narratives_legacy_or_incomplete"] += 1
        return result
    except sqlite3.Error as exc:
        result["error"] = type(exc).__name__
        return result
    finally:
        conn.close()


def _key(record: dict[str, Any]) -> tuple[str, str]:
    return (str(record.get("game_id") or ""), str(record.get("color") or ""))


def audit_corpus(reports_dir: str, cache_dir: str, db_path: str) -> dict[str, Any]:
    """Return a privacy-safe manifest for the local narrative corpus."""
    reports: list[dict[str, Any]] = []
    if os.path.isdir(reports_dir):
        for dirpath, _dirnames, filenames in os.walk(reports_dir):
            for filename in sorted(filenames):
                if not filename.endswith(".json"):
                    continue
                full = os.path.join(dirpath, filename)
                rel = os.path.relpath(full, reports_dir).replace(os.sep, "/")
                reports.append(_report_record(full, rel))

    caches: list[dict[str, Any]] = []
    if os.path.isdir(cache_dir):
        for filename in sorted(os.listdir(cache_dir)):
            full = os.path.join(cache_dir, filename)
            if os.path.isfile(full) and filename.endswith(".json"):
                caches.append(_cache_record(full, filename))

    valid_reports = [item for item in reports if item.get("valid_json")]
    valid_caches = [item for item in caches if item.get("valid_json")]
    report_by_key: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for item in valid_reports:
        if _key(item) != ("", ""):
            report_by_key.setdefault(_key(item), []).append(item)
    cache_by_key: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for item in valid_caches:
        if _key(item) != ("", ""):
            cache_by_key.setdefault(_key(item), []).append(item)

    linked = sorted(set(report_by_key) & set(cache_by_key))
    report_only = sorted(set(report_by_key) - set(cache_by_key))
    cache_only = sorted(set(cache_by_key) - set(report_by_key))

    candidates: list[dict[str, Any]] = []
    for key in linked:
        r_items = report_by_key[key]
        c_items = cache_by_key[key]
        depths = sorted(
            {
                item.get("depth")
                for item in [*r_items, *c_items]
                if isinstance(item.get("depth"), int)
            }
        )
        sources = sorted({str(item.get("source")) for item in r_items if item.get("source")})
        candidates.append(
            {
                "game_id": key[0],
                "color": key[1],
                "depths": depths,
                "report_files": len(r_items),
                "cache_files": len(c_items),
                "report_sources": sources,
                "has_llm_report": any(item.get("has_narrative_identity") for item in r_items)
                or any("llm" in source for source in sources),
                "has_narrative_identity": any(
                    item.get("has_narrative_identity") for item in r_items
                ),
                "has_narrative_vector": any(item.get("has_narrative_vector") for item in r_items),
                "cache_flags": sum(
                    int(item.get("blunders") or 0)
                    + int(item.get("mistakes") or 0)
                    + int(item.get("inaccuracies") or 0)
                    for item in c_items
                ),
            }
        )

    manifest: dict[str, Any] = {
        "schema": "narrative_corpus_audit",
        "version": "0.1",
        "privacy": "no usernames, report text, PGNs, tokens or secrets",
        "counts": {
            "report_files": len(reports),
            "report_files_valid_json": len(valid_reports),
            "report_files_invalid_json": len(reports) - len(valid_reports),
            "unique_report_keys": len(report_by_key),
            "cache_files": len(caches),
            "cache_files_valid_json": len(valid_caches),
            "cache_files_invalid_json": len(caches) - len(valid_caches),
            "unique_cache_keys": len(cache_by_key),
            "linked_keys": len(linked),
            "report_only_keys": len(report_only),
            "cache_only_keys": len(cache_only),
        },
        "reports": {
            "compact_versions": dict(
                Counter(
                    str(item.get("compact_version"))
                    for item in valid_reports
                    if item.get("compact_version")
                )
            ),
            "detailed_versions": dict(
                Counter(
                    str(item.get("detailed_version"))
                    for item in valid_reports
                    if item.get("detailed_version")
                )
            ),
            "sources": dict(
                Counter(str(item.get("source")) for item in valid_reports if item.get("source"))
            ),
            "providers": dict(
                Counter(str(item.get("provider")) for item in valid_reports if item.get("provider"))
            ),
            "with_narrative_identity": sum(
                1 for item in valid_reports if item.get("has_narrative_identity")
            ),
            "with_narrative_vector": sum(
                1 for item in valid_reports if item.get("has_narrative_vector")
            ),
            "with_analysis_run_id": sum(1 for item in valid_reports if item.get("analysis_run_id")),
            "with_engine_policy": sum(1 for item in valid_reports if item.get("engine_policy")),
        },
        "cache": {
            "depth_counts": dict(
                Counter(str(item.get("depth")) for item in valid_caches if item.get("depth"))
            ),
            "color_counts": dict(
                Counter(str(item.get("color")) for item in valid_caches if item.get("color"))
            ),
            "files_with_policy_run_id": sum(
                1 for item in valid_caches if item.get("policy_run_id")
            ),
            "files_with_evaluation_errors": sum(
                1 for item in valid_caches if item.get("evaluation_errors")
            ),
        },
        "db": _db_summary(db_path),
        "candidates": candidates,
    }
    return manifest


def _parse_args() -> argparse.Namespace:
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    parser = argparse.ArgumentParser(description=__doc__ or "")
    parser.add_argument("--reports", default=os.path.join(root, "data", "reports"))
    parser.add_argument("--cache", default=os.path.join(root, "data", "game_cache"))
    parser.add_argument("--db", default=os.path.join(root, "data", "analytics.db"))
    parser.add_argument("--out", default="")
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    manifest = audit_corpus(args.reports, args.cache, args.db)
    text = json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as handle:
            handle.write(text)
    else:
        print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
