#!/usr/bin/env python3
"""Human review (S-layer): join player notes with engine facts and PGN.

Deterministic by default; optional ``--llm`` adds validated semantic coding
(claim quotes, cause codes, affect markers). Output is ``human_review_v1`` in
``data/human_review/`` and is never fed into deterministic detection or the
narrative fact pack.

Examples
--------
    .venv\\Scripts\\python.exe -X utf8 scripts\\human_review.py --game-id WiRmSpup
    .venv\\Scripts\\python.exe -X utf8 scripts\\human_review.py --game-id WiRmSpup --llm
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import UTC, datetime
from typing import Any

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from lichess_analyzer_mcp.services.human_llm_cache import (  # noqa: E402
    build_note_prompt_v1,
    build_usage,
    cache_key,
    entry_is_fresh,
    load_cache_doc,
    make_entry,
    save_cache_doc,
    validate_note_coding_v1,
)
from lichess_analyzer_mcp.services.human_notes import GAME_ID_RE  # noqa: E402
from lichess_analyzer_mcp.services.human_review import (  # noqa: E402
    CAUSE_CODES,
    CLAIM_TYPES,
    LLM_PROMPT_VERSION,
    _strip_fences,
    apply_llm_coding,
    build_human_review,
    build_llm_messages,
    parse_llm_coding,
    parse_pgn,
)

DATA_DIR = os.path.join(ROOT, "data")
REPORTS_DIR = os.path.join(DATA_DIR, "reports")
NOTES_DIR = os.path.join(DATA_DIR, "human_notes")
PGN_DIR = os.path.join(DATA_DIR, "pgn_cache")
OUT_DIR = os.path.join(DATA_DIR, "human_review")


def _sync_archive_best_effort(review_path: str) -> None:
    """Refresh the SQLite S-layer when the review lands in <data>/human_review/."""
    review_dir = os.path.dirname(os.path.abspath(review_path))
    data_dir = os.path.dirname(review_dir)
    if os.path.basename(review_dir) != "human_review" or not os.path.isdir(
        os.path.join(data_dir, "reports")
    ):
        return
    try:
        from scripts.analytics_db import sync_human_feedback  # noqa: PLC0415

        sync_human_feedback(os.path.join(data_dir, "analytics.db"), data_dir)
    except Exception as exc:  # noqa: BLE001 - DB archive is derived, never fatal for the review
        print(f"warning: sqlite archive sync failed: {type(exc).__name__}: {exc}", file=sys.stderr)


def _load_env() -> None:
    path = os.path.join(ROOT, ".env")
    if not os.path.isfile(path):
        return
    with open(path, encoding="utf-8-sig") as fh:
        for line in fh:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, _, value = line.partition("=")
                if key.strip() and key.strip() not in os.environ:
                    os.environ[key.strip()] = value.strip()


def _find_report(game_id: str, color: str = "", reports_dir: str | None = None) -> str | None:
    base = reports_dir or REPORTS_DIR
    if not os.path.isdir(base):
        return None
    prefix = f"single_game_{game_id}_"
    hits = sorted(
        (
            os.path.join(base, name)
            for name in os.listdir(base)
            if name.startswith(prefix) and name.endswith(".json")
        ),
        key=os.path.getmtime,
        reverse=True,
    )
    if not color:
        return hits[0] if hits else None
    for path in hits:
        try:
            with open(path, encoding="utf-8") as fh:
                doc = json.load(fh)
        except (OSError, json.JSONDecodeError):
            continue
        compact = doc.get("compact") if isinstance(doc.get("compact"), dict) else {}
        found = str(
            ((compact.get("game") or {}).get("color"))
            or (doc.get("detailed") or {}).get("color")
            or ""
        )
        if found == color:
            return path
    return None


def _find_pgn(game_id: str, pgn_dir: str | None = None) -> str | None:
    base = pgn_dir or PGN_DIR
    for name in (f"{game_id}.clocks.pgn", f"{game_id}.pgn"):
        path = os.path.join(base, name)
        if os.path.isfile(path):
            return path
    return None


def _utc_now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _batch_move_notes(doc: dict[str, Any]) -> list[dict[str, Any]]:
    notes: list[dict[str, Any]] = []
    for item in doc.get("move_notes") or []:
        if not isinstance(item, dict):
            continue
        ply = item.get("ply")
        if isinstance(ply, bool) or not isinstance(ply, int):
            continue
        if not str(item.get("text") or "").strip():
            continue
        notes.append(item)
    notes.sort(key=lambda item: int(item["ply"]))
    return notes


def _accumulate_usage(totals: dict[str, Any], token_log: Any) -> None:
    if not isinstance(token_log, dict):
        return
    for key in ("prompt_tokens", "completion_tokens", "total_tokens", "latency_s"):
        value = token_log.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            totals[key] = totals.get(key, 0) + value
    cost = token_log.get("cost_usd")
    if isinstance(cost, (int, float)) and not isinstance(cost, bool):
        totals["cost_usd_sum"] = totals.get("cost_usd_sum", 0.0) + float(cost)
        basis = token_log.get("cost_basis")
        if isinstance(basis, str) and basis:
            totals.setdefault("_bases", set()).add(basis)
    else:
        totals["cost_missing_requests"] = totals.get("cost_missing_requests", 0) + 1


def _usage_summary(totals: dict[str, Any]) -> dict[str, Any]:
    return {
        "prompt_tokens": totals.get("prompt_tokens", 0),
        "completion_tokens": totals.get("completion_tokens", 0),
        "total_tokens": totals.get("total_tokens", 0),
        "latency_s": round(float(totals.get("latency_s", 0.0)), 4),
        "cost_usd_sum": round(float(totals.get("cost_usd_sum", 0.0)), 6),
        "cost_basis_values": sorted(totals.get("_bases", set())),
        "cost_missing_requests": totals.get("cost_missing_requests", 0),
    }


def _batch_report_flags(reports_dir: str, game_id: str, color: str) -> dict[int, dict[str, Any]]:
    from lichess_analyzer_mcp.services.human_feedback_retrieval import (  # noqa: PLC0415
        _split_report,
        flags_from_report,
    )

    path = _find_report(game_id, color, reports_dir)
    if not path:
        return {}
    try:
        with open(path, encoding="utf-8") as fh:
            doc = json.load(fh)
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(doc, dict):
        return {}
    compact, detailed = _split_report(doc, color)
    try:
        return flags_from_report(compact, detailed)
    except (TypeError, ValueError):
        return {}


def _run_batch(args: argparse.Namespace) -> int:
    started = time.monotonic()
    data_dir = os.environ.get("LICHESS_DATA_DIR", "").strip() or DATA_DIR
    notes_dir = os.path.join(data_dir, "human_notes")
    reports_dir = os.path.join(data_dir, "reports")
    pgn_dir = os.path.join(data_dir, "pgn_cache")
    skipped_games: list[dict[str, str]] = []
    errors: list[dict[str, str]] = []
    docs: dict[str, dict[str, Any]] = {}
    if args.game_ids.strip():
        raw_ids = [part.strip() for part in args.game_ids.split(",") if part.strip()]
        if not raw_ids or any(not GAME_ID_RE.fullmatch(gid) for gid in raw_ids):
            print("error: --game-ids must be comma-separated 8-character alphanumeric ids")
            return 2
        selected = sorted(set(raw_ids))
    else:
        candidates: list[str] = []
        if os.path.isdir(notes_dir):
            for name in sorted(os.listdir(notes_dir)):
                if not name.endswith(".json"):
                    continue
                gid = name[:-5]
                if not GAME_ID_RE.fullmatch(gid):
                    continue
                try:
                    with open(os.path.join(notes_dir, name), encoding="utf-8") as fh:
                        doc = json.load(fh)
                except (OSError, json.JSONDecodeError) as exc:
                    errors.append(
                        {"game_id": gid, "error": f"notes_unreadable:{type(exc).__name__}"}
                    )
                    continue
                if isinstance(doc, dict) and _batch_move_notes(doc):
                    docs[gid] = doc
                    candidates.append(gid)
        selected = sorted(set(candidates))
    if args.limit_games is not None:
        if args.limit_games <= 0:
            print("error: --limit-games must be a positive integer")
            return 2
        selected = selected[: args.limit_games]

    games_total = len(selected)
    games_processed = 0
    notes_total = 0
    cache_hits = 0
    llm_coded_this_run = 0
    failed_notes = 0
    api_requests = 0
    usage_totals: dict[str, Any] = {}
    prompt_chars_system = 0
    prompt_chars_user = 0
    notes_to_code = 0

    for gid in selected:
        if gid not in docs:
            notes_path = os.path.join(notes_dir, f"{gid}.json")
            if not os.path.isfile(notes_path):
                skipped_games.append({"game_id": gid, "reason": "missing_notes_file"})
                continue
            try:
                with open(notes_path, encoding="utf-8") as fh:
                    loaded = json.load(fh)
            except (OSError, json.JSONDecodeError) as exc:
                errors.append({"game_id": gid, "error": f"notes_unreadable:{type(exc).__name__}"})
                continue
            docs[gid] = loaded if isinstance(loaded, dict) else {}
        doc = docs[gid]
        notes = _batch_move_notes(doc)
        if not notes:
            skipped_games.append({"game_id": gid, "reason": "no_move_notes"})
            continue
        cache_doc, cache_error = load_cache_doc(data_dir, gid)
        if cache_doc is None or cache_error:
            errors.append({"game_id": gid, "error": cache_error or "cache_unreadable"})
            continue
        color = str(doc.get("color") or "")
        report_flags = _batch_report_flags(reports_dir, gid, color)
        pgn_path = _find_pgn(gid, pgn_dir)
        pgn_text = ""
        if pgn_path:
            try:
                with open(pgn_path, encoding="utf-8", errors="replace") as fh:
                    pgn_text = fh.read()
            except OSError:
                pgn_text = ""
        plies = parse_pgn(pgn_text) if pgn_text else {}
        games_processed += 1
        failures_dirty = False
        for note in notes:
            ply = int(note["ply"])
            text = str(note.get("text") or "")
            notes_total += 1
            key = cache_key(
                gid,
                ply,
                text,
                codebook_version="v1",
                prompt_version=LLM_PROMPT_VERSION,
                model=args.model,
            )
            existing = cache_doc["entries"].get(key)
            is_fresh = entry_is_fresh(
                existing,
                ply=ply,
                text=text,
                codebook_version="v1",
                prompt_version=LLM_PROMPT_VERSION,
                model=args.model,
            )
            if args.dry_run:
                if is_fresh:
                    cache_hits += 1
                    continue
                snapshot_raw = note.get("engine_snapshot")
                snapshot = snapshot_raw if isinstance(snapshot_raw, dict) else {}
                flag = report_flags.get(ply) or {}
                pgn_row = plies.get(ply) or {}
                system, user = build_note_prompt_v1(
                    text=text,
                    ply=ply,
                    san=str(note.get("san") or flag.get("san") or pgn_row.get("san") or ""),
                    fen_before=pgn_row.get("fen_before"),
                    engine_context={
                        "classification": snapshot.get("classification")
                        or flag.get("classification"),
                        "best_move_san": snapshot.get("best_move_san") or flag.get("best_move_san"),
                    },
                    cause_codes=CAUSE_CODES,
                    claim_types=CLAIM_TYPES,
                )
                prompt_chars_system += len(system)
                prompt_chars_user += len(user)
                notes_to_code += 1
                continue
            if args.resume and is_fresh:
                cache_hits += 1
                continue
            snapshot_raw = note.get("engine_snapshot")
            snapshot = snapshot_raw if isinstance(snapshot_raw, dict) else {}
            flag = report_flags.get(ply) or {}
            pgn_row = plies.get(ply) or {}
            system, user = build_note_prompt_v1(
                text=text,
                ply=ply,
                san=str(note.get("san") or flag.get("san") or pgn_row.get("san") or ""),
                fen_before=pgn_row.get("fen_before"),
                engine_context={
                    "classification": snapshot.get("classification") or flag.get("classification"),
                    "best_move_san": snapshot.get("best_move_san") or flag.get("best_move_san"),
                },
                cause_codes=CAUSE_CODES,
                claim_types=CLAIM_TYPES,
            )
            attempts_used = 0
            last_error = ""
            clean: dict[str, Any] | None = None
            content_log: dict[str, Any] = {}
            while attempts_used < 3:
                attempts_used += 1
                user_prompt = user
                if attempts_used >= 2:
                    time.sleep(2.0)
                    user_prompt = (
                        user
                        + "\n\n[RETRY FEEDBACK] Attempt "
                        + str(attempts_used - 1)
                        + " failed: "
                        + last_error[:300]
                        + "\nReturn ONLY one valid JSON object matching the schema."
                    )
                content, token_log = _call_llm_messages(
                    system, user_prompt, args.provider, args.model, args.timeout
                )
                api_requests += 1
                _accumulate_usage(usage_totals, token_log)
                log_dict = token_log if isinstance(token_log, dict) else {}
                if content is None or log_dict.get("error"):
                    last_error = str(log_dict.get("error") or "empty_llm_content")
                    continue
                try:
                    parsed = json.loads(_strip_fences(str(content)))
                    clean = validate_note_coding_v1(parsed, ply=ply, text=text)
                except ValueError as exc:
                    last_error = str(exc) or type(exc).__name__
                    clean = None
                    continue
                content_log = log_dict
                break
            if clean is None:
                failed_notes += 1
                failures = cache_doc.setdefault("failures", {})
                failures[key] = {
                    "attempts": attempts_used,
                    "last_error": last_error[:300],
                    "updated_at": _utc_now(),
                }
                failures_dirty = True
                continue
            entry = make_entry(
                clean,
                text,
                codebook_version="v1",
                prompt_version=LLM_PROMPT_VERSION,
                model=args.model,
                provider=str(content_log.get("provider") or args.provider),
                verifier_version=None,
                usage=build_usage(content_log),
                created_at=_utc_now(),
                attempts=attempts_used,
            )
            cache_doc["entries"][key] = entry
            cache_doc.setdefault("failures", {}).pop(key, None)
            save_cache_doc(data_dir, gid, cache_doc)
            failures_dirty = False
            llm_coded_this_run += 1
        if failures_dirty:
            save_cache_doc(data_dir, gid, cache_doc)

    if args.dry_run:
        print(
            json.dumps(
                {
                    "dry_run": True,
                    "games": games_processed,
                    "notes_total": notes_total,
                    "cache_hits": cache_hits,
                    "notes_to_code": notes_to_code,
                    "prompt_chars_system": prompt_chars_system,
                    "prompt_chars_user": prompt_chars_user,
                    "estimated_prompt_tokens": (prompt_chars_system + prompt_chars_user) // 4,
                    "assumed_completion_tokens_per_note": 150,
                    "estimated_completion_tokens": notes_to_code * 150,
                    "token_estimate_basis": "heuristic_chars_div_4",
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0
    summary: dict[str, Any] = {
        "games_total": games_total,
        "games_processed": games_processed,
        "notes_total": notes_total,
        "cache_hits": cache_hits,
        "llm_coded_this_run": llm_coded_this_run,
        "failed_notes": failed_notes,
        "skipped_games": skipped_games,
        "api_requests": api_requests,
        "usage_this_run": _usage_summary(usage_totals),
        "wall_time_s": round(time.monotonic() - started, 3),
    }
    if errors:
        summary["errors"] = errors
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


def _call_llm_messages(system: str, user: str, provider_name: str, model: str, timeout_s: float):
    from lichess_analyzer_mcp.services import llm_client

    providers = llm_client.PROVIDERS
    wanted = (provider_name or "").strip().lower()
    config = next((item for item in providers if str(item.get("name", "")).lower() == wanted), None)
    if config is None:
        raise ValueError(f"unknown_provider:{provider_name}")
    content, log = llm_client._call_llm(  # noqa: SLF001 - script-side provider call
        system,
        user,
        config,
        timeout_s=timeout_s,
        model_override=model or None,
    )
    return content, log


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Human review of player notes (S-layer, offline).")
    parser.add_argument("--game-id", default="", help="8-character Lichess game id")
    parser.add_argument("--notes", default="", help="path to human_notes_v1 JSON")
    parser.add_argument("--report", default="", help="path to report JSON (default: newest)")
    parser.add_argument("--pgn", default="", help="path to PGN (default: data/pgn_cache)")
    parser.add_argument("--out", default="", help="output path (default: data/human_review)")
    parser.add_argument("--color", default="", choices=["", "white", "black"])
    parser.add_argument("--llm", action="store_true", help="add validated LLM semantic coding")
    parser.add_argument("--provider", default="OpenRouter")
    parser.add_argument("--model", default="")
    parser.add_argument("--timeout", type=float, default=90.0)
    parser.add_argument(
        "--all-notes", action="store_true", help="batch-code all live human_notes games"
    )
    parser.add_argument("--game-ids", default="", help="comma-separated 8-char game ids (batch)")
    parser.add_argument(
        "--limit-games", type=int, default=None, help="limit batch games after sorting"
    )
    parser.add_argument("--resume", action="store_true", help="skip notes with a fresh cache entry")
    parser.add_argument(
        "--dry-run", action="store_true", help="report counts; 0 API calls, 0 writes"
    )
    parser.add_argument("--codebook", default="v1", help="codebook version (CP1: v1 only)")
    args = parser.parse_args(argv)

    if args.codebook != "v1":
        raise SystemExit(f"codebook_not_implemented: {args.codebook} (CP3)")
    if args.all_notes or args.game_ids.strip():
        return _run_batch(args)

    game_id = args.game_id.strip()
    if not game_id and args.notes:
        game_id = os.path.splitext(os.path.basename(args.notes))[0]
    if not GAME_ID_RE.fullmatch(game_id):
        print("error: --game-id must be 8 alphanumerics (or derive from --notes filename)")
        return 2

    notes_path = args.notes or os.path.join(NOTES_DIR, f"{game_id}.json")
    if not os.path.isfile(notes_path):
        print(f"error: notes not found: {notes_path}")
        return 2
    report_path = args.report or _find_report(game_id, args.color)
    if not report_path or not os.path.isfile(report_path):
        print(f"error: report not found for {game_id} (color={args.color or 'any'})")
        return 2
    pgn_path = args.pgn or _find_pgn(game_id) or ""

    with open(notes_path, encoding="utf-8") as fh:
        notes_doc = json.load(fh)
    with open(report_path, encoding="utf-8") as fh:
        report_doc = json.load(fh)
    pgn_text = ""
    if pgn_path and os.path.isfile(pgn_path):
        with open(pgn_path, encoding="utf-8", errors="replace") as fh:
            pgn_text = fh.read()

    review = build_human_review(
        notes_doc,
        report_doc,
        pgn_text,
        color=args.color,
        notes_source=os.path.basename(notes_path),
        report_source=os.path.basename(report_path),
        pgn_source=os.path.basename(pgn_path) if pgn_path else "",
        generated=datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
    )
    exit_code = 0
    if args.llm:
        _load_env()
        system, user = build_llm_messages(review)
        try:
            content, log = _call_llm_messages(system, user, args.provider, args.model, args.timeout)
            if not content or not content.strip():
                raise RuntimeError(f"empty_llm_content: {log.get('error') or 'no content'}")
            coding = parse_llm_coding(content, review)
            apply_llm_coding(
                review,
                coding,
                provider=str(log.get("provider") or args.provider),
                model=str(log.get("model") or args.model or ""),
            )
        except Exception as exc:  # noqa: BLE001 - keep the deterministic review
            review["llm_error"] = f"{type(exc).__name__}: {exc}"
            exit_code = 1

    out_path = args.out or os.path.join(
        OUT_DIR,
        f"{game_id}_{review.get('color') or 'game'}_{datetime.now(UTC).strftime('%Y%m%d')}.json",
    )
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(review, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    _sync_archive_best_effort(out_path)

    summary = review["engine_summary"]
    print(
        f"human review: {game_id} | notes={summary['notes_total']} "
        f"(anchored ok={summary['notes_identity_ok']}/{summary['notes_total']}) | "
        f"flagged={summary['flagged_total']} commented={len(summary['commented_flags'])} "
        f"coverage={summary['comment_coverage']} | "
        f"mention_tokens={summary['tokens_total']} | status={review['status']}"
    )
    if review.get("llm_error"):
        print("llm_error:", review["llm_error"])
    print("out:", out_path)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
