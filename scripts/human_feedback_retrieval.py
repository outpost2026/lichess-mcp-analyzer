#!/usr/bin/env python3
"""P0: read-only retrieval over human-annotated chess feedback (S-layer).

Builds event/game cards from ``data/human_review`` + ``data/reports`` +
``data/pgn_cache``, writes JSONL/gap/eval artifacts to ``data/human_retrieval``
and supports BM25 + structured filter + RRF search with abstention.

Nothing here modifies source notes, reviews, reports or the deterministic
pipeline. This is a separate read-only layer.

Examples
--------
    .venv\\Scripts\\python.exe -X utf8 scripts\\human_feedback_retrieval.py all
    .venv\\Scripts\\python.exe -X utf8 scripts\\human_feedback_retrieval.py gaps
    .venv\\Scripts\\python.exe -X utf8 scripts\\human_feedback_retrieval.py build
    .venv\\Scripts\\python.exe -X utf8 scripts\\human_feedback_retrieval.py eval
    .venv\\Scripts\\python.exe -X utf8 scripts\\human_feedback_retrieval.py search "časová tíseň opatrnost" --top-k 5
    .venv\\Scripts\\python.exe -X utf8 scripts\\human_feedback_retrieval.py search --pattern B --has-note false
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from lichess_analyzer_mcp.services.human_feedback_retrieval import (  # noqa: E402
    build_event_store,
    build_gap_report,
    default_data_dir,
    default_out_dir,
    evaluate_retrieval,
    format_gap_summary,
    search_events,
    write_outputs,
)


def _parse_bool(value: str) -> bool:
    lowered = str(value).strip().lower()
    if lowered in ("1", "true", "yes", "y", "ano"):
        return True
    if lowered in ("0", "false", "no", "n", "ne"):
        return False
    raise argparse.ArgumentTypeError("expected true/false")


def _build(data_dir: str):
    events, games, sources, warnings = build_event_store(data_dir)
    return events, games, sources, warnings


def _write_json(path: str, payload: dict) -> None:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="P0 read-only retrieval over human-annotated chess feedback (S-layer)."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    def add_common(cmd: argparse.ArgumentParser) -> None:
        cmd.add_argument("--data-dir", default=str(default_data_dir()))
        cmd.add_argument("--out-dir", default=str(default_out_dir()))

    p_build = sub.add_parser("build", help="build events.jsonl/games.jsonl + gap report")
    add_common(p_build)

    p_gaps = sub.add_parser("gaps", help="print/write read-only annotation gap report")
    add_common(p_gaps)
    p_gaps.add_argument("--out", default="", help="optional JSON output path")

    p_eval = sub.add_parser("eval", help="leave-one-game-out evaluation (proxy labels)")
    add_common(p_eval)
    p_eval.add_argument("--queries", default="", help="optional JSON list of custom queries")
    p_eval.add_argument("--top-k", type=int, default=5)
    p_eval.add_argument("--out", default="", help="optional JSON output path")

    p_search = sub.add_parser("search", help="BM25 + filters + RRF search (prints JSON)")
    add_common(p_search)
    p_search.add_argument("query", nargs="?", default="")
    p_search.add_argument("--top-k", type=int, default=5)
    p_search.add_argument("--game-id", default="")
    p_search.add_argument("--color", default="", choices=["", "white", "black"])
    p_search.add_argument("--classification", default="")
    p_search.add_argument("--phase", default="")
    p_search.add_argument("--motif", default="")
    p_search.add_argument("--pattern", default="")
    p_search.add_argument("--has-note", type=_parse_bool, default=None)
    p_search.add_argument("--is-flag", type=_parse_bool, default=None)
    p_search.add_argument("--kind", default="")

    p_all = sub.add_parser("all", help="build + gap + leave-one-game-out eval")
    add_common(p_all)

    args = parser.parse_args(argv)
    events, games, sources, warnings = _build(args.data_dir)

    if args.command == "search":
        filters: dict = {}
        for key, value in (
            ("game_id", args.game_id),
            ("color", args.color),
            ("classification", args.classification),
            ("phase", args.phase),
            ("motif", args.motif),
            ("pattern", args.pattern),
            ("has_note", args.has_note),
            ("is_flag", args.is_flag),
            ("kind", args.kind),
        ):
            if value is not None and value != "":
                filters[key] = value
        result = search_events(events, args.query, filters=filters, top_k=args.top_k)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    gap = build_gap_report(events, games)

    if args.command == "gaps":
        if args.out:
            _write_json(args.out, gap)
        print(format_gap_summary(gap))
        if warnings:
            for warning in warnings:
                print("warning:", warning)
        return 0

    if args.command == "eval":
        queries = None
        if args.queries:
            doc = json.loads(Path(args.queries).read_text(encoding="utf-8"))
            if isinstance(doc, dict):
                doc = doc.get("queries")
            if not isinstance(doc, list):
                print("error: --queries must be a JSON list (or object with 'queries')")
                return 2
            queries = doc
        eval_report = evaluate_retrieval(events, games, queries, top_k=args.top_k)
        out_path = args.out or str(Path(args.out_dir) / "eval_report.json")
        _write_json(out_path, eval_report)
        print(
            f"eval: queries={eval_report['n_queries']} evaluated={eval_report['n_evaluated']} "
            f"hits@5={eval_report['hits_at_5']} mrr@5={eval_report['mrr_at_5']} "
            f"recall@5={eval_report['recall_at_5']} precision@5={eval_report['precision_at_5']} "
            f"abstention={eval_report['abstention_correct']}/{eval_report['abstention_controls']}"
        )
        print("out:", out_path)
        return 0

    if args.command == "build":
        paths = write_outputs(
            args.out_dir, events, games, sources=sources, warnings=warnings, gap_report=gap
        )
        print(
            f"build: events={len(events)} games={len(games)} warnings={len(warnings)} | "
            f"gap: {format_gap_summary(gap).splitlines()[0]}"
        )
        for key, value in paths.items():
            print(f"{key}: {value}")
        for warning in warnings:
            print("warning:", warning)
        return 0

    if args.command == "all":
        eval_report = evaluate_retrieval(events, games)
        paths = write_outputs(
            args.out_dir,
            events,
            games,
            sources=sources,
            warnings=warnings,
            gap_report=gap,
            eval_report=eval_report,
        )
        print(
            f"all: events={len(events)} games={len(games)} warnings={len(warnings)} | "
            f"gap: {format_gap_summary(gap).splitlines()[0]}"
        )
        print(
            f"eval: queries={eval_report['n_queries']} evaluated={eval_report['n_evaluated']} "
            f"hits@5={eval_report['hits_at_5']} mrr@5={eval_report['mrr_at_5']} "
            f"recall@5={eval_report['recall_at_5']} precision@5={eval_report['precision_at_5']} "
            f"abstention={eval_report['abstention_correct']}/{eval_report['abstention_controls']}"
        )
        for key, value in paths.items():
            print(f"{key}: {value}")
        for warning in warnings:
            print("warning:", warning)
        return 0

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
