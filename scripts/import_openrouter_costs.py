"""Import a fresh OpenRouter activity CSV into a sanitized local cost summary.

Only model/provider/token/cost aggregates are written; account identity, geo,
key names, session/user-agent and generation ids are discarded. The raw CSV
stays in the user's Downloads folder (never copied into the repository).

Usage:
    python -X utf8 scripts/import_openrouter_costs.py --csv <path> --out data/llm_cost_summary.json
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from collections import defaultdict
from typing import Any

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _num(value: Any, kind: type = float) -> float | int:
    try:
        return kind(float(value))
    except (TypeError, ValueError):
        return kind(0)


def summarize(path: str) -> dict[str, Any]:
    by_model: dict[str, dict[str, Any]] = defaultdict(
        lambda: {
            "calls": 0,
            "successful_calls": 0,
            "total_cost_usd": 0.0,
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "reasoning_tokens": 0,
            "cached_tokens": 0,
            "providers": set(),
        }
    )
    total_cost = 0.0
    total_calls = 0
    first: str | None = None
    last: str | None = None
    with open(path, encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            model = str(row.get("model_permaslug") or "").strip()
            if not model:
                continue
            entry = by_model[model]
            cost = _num(row.get("cost_total"))
            tokens = {
                "prompt_tokens": _num(row.get("tokens_prompt"), int),
                "completion_tokens": _num(row.get("tokens_completion"), int),
                "reasoning_tokens": _num(row.get("tokens_reasoning"), int),
                "cached_tokens": _num(row.get("tokens_cached"), int),
            }
            entry["calls"] += 1
            entry["total_cost_usd"] += cost
            for key, value in tokens.items():
                entry[key] += value
            if str(row.get("finish_reason_normalized") or "").strip() == "stop":
                entry["successful_calls"] += 1
            provider = str(row.get("provider_name") or "").strip()
            if provider:
                entry["providers"].add(provider)
            created = str(row.get("created_at") or "").strip()
            if created:
                first = created if first is None or created < first else first
                last = created if last is None or created > last else last
            total_cost += cost
            total_calls += 1
    models: dict[str, Any] = {}
    for model in sorted(by_model):
        entry = by_model[model]
        calls = int(entry["calls"])
        models[model] = {
            "calls": calls,
            "successful_calls": int(entry["successful_calls"]),
            "total_cost_usd": round(entry["total_cost_usd"], 8),
            "avg_cost_usd": round(entry["total_cost_usd"] / calls, 8) if calls else None,
            "prompt_tokens": int(entry["prompt_tokens"]),
            "completion_tokens": int(entry["completion_tokens"]),
            "reasoning_tokens": int(entry["reasoning_tokens"]),
            "cached_tokens": int(entry["cached_tokens"]),
            "providers": sorted(entry["providers"]),
        }
    return {
        "schema": "openrouter_cost_summary",
        "version": "0.1",
        "source": "OpenRouter activity CSV (sanitized)",
        "first_call_at": first,
        "last_call_at": last,
        "calls": total_calls,
        "total_cost_usd": round(total_cost, 8),
        "models": models,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--csv", required=True)
    parser.add_argument("--out", default=os.path.join(ROOT, "data", "llm_cost_summary.json"))
    args = parser.parse_args(argv)
    summary = summarize(args.csv)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    print(
        json.dumps(
            {
                "out": args.out,
                "calls": summary["calls"],
                "total_cost_usd": summary["total_cost_usd"],
                "models": len(summary["models"]),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
