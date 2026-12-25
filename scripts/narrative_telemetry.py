"""JSON-first narrative telemetry (N8 / D54, P6).

Aggregates per-configuration latency, per-stage latency (p50/p95/max), usage
and cost, gate results, claim-audit totals, critical reasons and versions from
submission JSON files and/or evaluation report JSON files. It is read-only over
JSON artifacts: no production ``analytics.db`` table is written and no LLM or
network call is made.

Stage ``elapsed_s`` produced by ``run_narrative_pipeline`` is cumulative from
pipeline start, so per-stage duration is derived as the difference between
consecutive stage elapsed values.

Usage:
    python -X utf8 scripts/narrative_telemetry.py \
        --submissions data/narrative_gold_submissions_p4_deep_glm_luna.json \
        --evaluations data/narrative_eval_p4_deep_glm_luna.json \
        --out data/narrative_telemetry_p4.json
"""

from __future__ import annotations

import argparse
import glob
import json
import math
import os
import sys
from collections.abc import Iterable, Mapping
from typing import Any

TELEMETRY_SCHEMA = "narrative_telemetry"
TELEMETRY_VERSION = "0.1"
CLAIM_STATUSES = ("supported", "contradicted", "unsupported", "unverifiable")


def _round(value: float, digits: int = 3) -> float:
    return round(float(value), digits)


def _stats(values: Iterable[float]) -> dict[str, Any]:
    ordered = sorted(
        float(v) for v in values if isinstance(v, (int, float)) and not isinstance(v, bool)
    )
    if not ordered:
        return {"n": 0, "p50": None, "p95": None, "max": None, "avg": None}

    def percentile(p: float) -> float:
        index = max(0, min(len(ordered) - 1, math.ceil(p * len(ordered)) - 1))
        return _round(ordered[index])

    return {
        "n": len(ordered),
        "p50": percentile(0.5),
        "p95": percentile(0.95),
        "max": _round(ordered[-1]),
        "avg": _round(sum(ordered) / len(ordered)),
    }


def _stage_durations(stages: Any) -> dict[str, list[float]]:
    out: dict[str, list[float]] = {}
    if not isinstance(stages, list):
        return out
    previous = 0.0
    for stage in stages:
        if not isinstance(stage, Mapping):
            continue
        name = str(stage.get("stage") or "").strip()
        elapsed = stage.get("elapsed_s")
        if not name or isinstance(elapsed, bool) or not isinstance(elapsed, (int, float)):
            continue
        elapsed_f = float(elapsed)
        duration = elapsed_f - previous
        if duration < 0:
            duration = elapsed_f
        previous = max(previous, elapsed_f)
        out.setdefault(name, []).append(round(max(0.0, duration), 3))
    return out


def _key(game_id: Any, color: Any, provider: Any, model: Any) -> tuple[str, str, str, str]:
    return (
        str(game_id or "").strip(),
        str(color or "").strip(),
        str(provider or "").strip(),
        str(model or "").strip(),
    )


def _record_from_submission(narrative: Mapping[str, Any]) -> dict[str, Any]:
    usage_raw = narrative.get("usage")
    usage: dict[str, Any] = dict(usage_raw) if isinstance(usage_raw, Mapping) else {}
    stages = narrative.get("stages")
    stage_durations = _stage_durations(stages)
    elapsed_values = []
    if isinstance(stages, list):
        for stage in stages:
            if isinstance(stage, Mapping) and isinstance(stage.get("elapsed_s"), (int, float)):
                elapsed_values.append(float(stage["elapsed_s"]))
    latency = narrative.get("latency_s")
    if isinstance(latency, bool) or not isinstance(latency, (int, float)):
        latency = max(elapsed_values) if elapsed_values else None
    cost = usage.get("cost_usd")
    if isinstance(cost, bool) or not isinstance(cost, (int, float)):
        cost = 0.0
        if isinstance(stages, list):
            for stage in stages:
                if isinstance(stage, Mapping) and isinstance(stage.get("cost_usd"), (int, float)):
                    cost += float(stage["cost_usd"])
    prompt_tokens = usage.get("prompt_tokens")
    completion_tokens = usage.get("completion_tokens")
    reasoning_tokens = usage.get("reasoning_tokens")
    chars = narrative.get("chars")
    claim_summary = narrative.get("claim_summary")
    gate = narrative.get("gate_passed")
    return {
        "game_id": str(narrative.get("game_id") or ""),
        "color": str(narrative.get("color") or ""),
        "provider": str(narrative.get("provider") or ""),
        "model": str(narrative.get("model") or ""),
        "depth": str(
            narrative.get("pipeline_depth") or narrative.get("contract_depth") or "compact"
        ),
        "prompt_version": str(narrative.get("prompt_version") or ""),
        "fact_version": str(narrative.get("fact_version") or ""),
        "latency_s": float(latency)
        if isinstance(latency, (int, float)) and not isinstance(latency, bool)
        else None,
        "stage_durations": stage_durations,
        "chars": int(chars)
        if isinstance(chars, (int, float)) and not isinstance(chars, bool)
        else None,
        "tokens": {
            "prompt_tokens": int(prompt_tokens)
            if isinstance(prompt_tokens, (int, float)) and not isinstance(prompt_tokens, bool)
            else 0,
            "completion_tokens": int(completion_tokens)
            if isinstance(completion_tokens, (int, float))
            and not isinstance(completion_tokens, bool)
            else 0,
            "reasoning_tokens": int(reasoning_tokens)
            if isinstance(reasoning_tokens, (int, float)) and not isinstance(reasoning_tokens, bool)
            else 0,
        },
        "cost_usd": float(cost)
        if isinstance(cost, (int, float)) and not isinstance(cost, bool)
        else 0.0,
        "gate_passed": gate if isinstance(gate, bool) else None,
        "gate_reasons": [],
        "claim_summary": dict(claim_summary) if isinstance(claim_summary, Mapping) else None,
        "critical": [],
        "vector_facts": narrative.get("vector_facts"),
        "vector_gaps": narrative.get("vector_gaps"),
        "history_used": narrative.get("history_used")
        if isinstance(narrative.get("history_used"), bool)
        else None,
    }


def _overlay_from_evaluation(result: Mapping[str, Any], record: dict[str, Any]) -> None:
    submission = result.get("submission") if isinstance(result.get("submission"), Mapping) else {}
    chars = submission.get("chars")
    if (
        record.get("chars") is None
        and isinstance(chars, (int, float))
        and not isinstance(chars, bool)
    ):
        record["chars"] = int(chars)
    if not record.get("provider"):
        record["provider"] = str(submission.get("provider") or "")
    if not record.get("model"):
        record["model"] = str(submission.get("model") or "")
    automated = result.get("automated") if isinstance(result.get("automated"), Mapping) else {}
    gate = (
        automated.get("deterministic_gate")
        if isinstance(automated.get("deterministic_gate"), Mapping)
        else {}
    )
    if isinstance(gate.get("passed"), bool):
        record["gate_passed"] = gate["passed"]
    reasons = gate.get("reasons")
    if isinstance(reasons, list):
        record["gate_reasons"] = [str(reason) for reason in reasons]
    audit = (
        automated.get("claim_audit") if isinstance(automated.get("claim_audit"), Mapping) else {}
    )
    summary = audit.get("summary")
    if isinstance(summary, Mapping):
        record["claim_summary"] = {str(k): int(v or 0) for k, v in summary.items()}
    critical_groups = automated.get("critical_claim_claims")
    critical: list[str] = []
    if isinstance(critical_groups, Mapping):
        for group, items in critical_groups.items():
            if isinstance(items, list) and items:
                critical.append(f"claim_{group}")
    if critical:
        record["critical"] = critical
    elif isinstance(reasons, list):
        record["critical"] = [str(reason) for reason in reasons if str(reason).startswith("claim_")]
    contract_depth = result.get("contract_depth")
    if not record.get("depth") or record.get("depth") == "compact":
        if isinstance(contract_depth, str) and contract_depth:
            record["depth"] = contract_depth
    fact_version = result.get("fact_version")
    if isinstance(fact_version, str) and fact_version and not record.get("fact_version"):
        record["fact_version"] = fact_version


def aggregate_documents(
    submissions: Iterable[Mapping[str, Any]] = (),
    evaluations: Iterable[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    """Merge submission + evaluation documents into grouped telemetry."""
    submission_docs = list(submissions)
    evaluation_docs = list(evaluations)
    records: dict[tuple[str, str, str, str], dict[str, Any]] = {}
    for doc in submission_docs:
        narratives = doc.get("narratives")
        if not isinstance(narratives, list):
            continue
        for narrative in narratives:
            if not isinstance(narrative, Mapping):
                continue
            record = _record_from_submission(narrative)
            key = _key(record["game_id"], record["color"], record["provider"], record["model"])
            records.setdefault(key, record)
    for doc in evaluation_docs:
        results = doc.get("results")
        if not isinstance(results, list):
            continue
        for result in results:
            if not isinstance(result, Mapping) or result.get("status") != "evaluated":
                continue
            submission = (
                result.get("submission") if isinstance(result.get("submission"), Mapping) else {}
            )
            key = _key(
                result.get("game_id"),
                result.get("color"),
                submission.get("provider"),
                submission.get("model"),
            )
            existing = records.get(key)
            if existing is None:
                existing = {
                    "game_id": str(result.get("game_id") or ""),
                    "color": str(result.get("color") or ""),
                    "provider": str(submission.get("provider") or ""),
                    "model": str(submission.get("model") or ""),
                    "depth": str(result.get("contract_depth") or "compact"),
                    "prompt_version": str(result.get("prompt_version") or ""),
                    "fact_version": str(result.get("fact_version") or ""),
                    "latency_s": None,
                    "stage_durations": {},
                    "chars": None,
                    "tokens": {"prompt_tokens": 0, "completion_tokens": 0, "reasoning_tokens": 0},
                    "cost_usd": 0.0,
                    "gate_passed": None,
                    "gate_reasons": [],
                    "claim_summary": None,
                    "critical": [],
                    "vector_facts": None,
                    "vector_gaps": None,
                    "history_used": None,
                }
                records[key] = existing
            _overlay_from_evaluation(result, existing)

    groups: dict[tuple[str, str, str, str], list[dict[str, Any]]] = {}
    for record in records.values():
        group_key = (
            record["depth"] or "unknown",
            record["provider"] or "unknown",
            record["model"] or "unknown",
            record["prompt_version"] or "",
        )
        groups.setdefault(group_key, []).append(record)

    out_groups: list[dict[str, Any]] = []
    for group_key in sorted(groups):
        items = groups[group_key]
        depth, provider, model, prompt_version = group_key
        stage_values: dict[str, list[float]] = {}
        for item in items:
            for stage_name, durations in item["stage_durations"].items():
                stage_values.setdefault(stage_name, []).extend(durations)
        gate_evaluated = [item for item in items if item["gate_passed"] is not None]
        gate_passed = sum(1 for item in gate_evaluated if item["gate_passed"] is True)
        claim_totals = {status: 0 for status in CLAIM_STATUSES}
        for item in items:
            summary = item.get("claim_summary")
            if isinstance(summary, Mapping):
                for status in CLAIM_STATUSES:
                    claim_totals[status] += int(summary.get(status) or 0)
        critical_counts: dict[str, int] = {}
        for item in items:
            seen_in_item: set[str] = set()
            for token in list(item.get("critical") or []) + list(item.get("gate_reasons") or []):
                text = str(token)
                group_name = text if text.startswith("claim_") else text.split(":", 1)[0]
                if group_name in seen_in_item:
                    continue
                seen_in_item.add(group_name)
                critical_counts[group_name] = critical_counts.get(group_name, 0) + 1
        chars = [item["chars"] for item in items if isinstance(item["chars"], (int, float))]
        facts = [
            item["vector_facts"]
            for item in items
            if isinstance(item.get("vector_facts"), (int, float))
            and not isinstance(item.get("vector_facts"), bool)
        ]
        gaps = [
            item["vector_gaps"]
            for item in items
            if isinstance(item.get("vector_gaps"), (int, float))
            and not isinstance(item.get("vector_gaps"), bool)
        ]
        fact_versions = sorted(
            {str(item["fact_version"]) for item in items if item.get("fact_version")}
        )
        latencies = [
            item["latency_s"] for item in items if isinstance(item["latency_s"], (int, float))
        ]
        total_cost = sum(float(item.get("cost_usd") or 0.0) for item in items)
        out_groups.append(
            {
                "config": {
                    "depth": depth,
                    "provider": provider,
                    "model": model,
                    "prompt_version": prompt_version,
                },
                "n": len(items),
                "latency": _stats(latencies),
                "stages": {name: _stats(values) for name, values in sorted(stage_values.items())},
                "usage": {
                    "prompt_tokens": sum(item["tokens"]["prompt_tokens"] for item in items),
                    "completion_tokens": sum(item["tokens"]["completion_tokens"] for item in items),
                    "reasoning_tokens": sum(item["tokens"]["reasoning_tokens"] for item in items),
                    "cost_total_usd": _round(total_cost, 6),
                    "cost_avg_usd": _round(total_cost / max(1, len(items)), 6),
                },
                "gate": {
                    "evaluated": len(gate_evaluated),
                    "passed": gate_passed,
                    "failed": len(gate_evaluated) - gate_passed,
                    "pass_rate": _round(gate_passed / len(gate_evaluated), 4)
                    if gate_evaluated
                    else None,
                },
                "claim_audit": claim_totals,
                "critical_counts": dict(sorted(critical_counts.items())),
                "chars": {
                    "avg": _round(sum(chars) / len(chars), 1) if chars else None,
                    "min": min(chars) if chars else None,
                    "max": max(chars) if chars else None,
                },
                "vector_facts": {
                    "avg": _round(sum(facts) / len(facts), 1) if facts else None,
                    "min": min(facts) if facts else None,
                    "max": max(facts) if facts else None,
                },
                "vector_gaps_avg": _round(sum(gaps) / len(gaps), 1) if gaps else None,
                "history_used": sum(1 for item in items if item.get("history_used") is True),
                "fact_versions": fact_versions,
            }
        )
    return {
        "schema": TELEMETRY_SCHEMA,
        "version": TELEMETRY_VERSION,
        "sources": {"submissions": len(submission_docs), "evaluations": len(evaluation_docs)},
        "records": sum(group["n"] for group in out_groups),
        "groups": out_groups,
    }


def _expand_paths(patterns: Iterable[str]) -> list[str]:
    out: list[str] = []
    for pattern in patterns:
        matches = sorted(glob.glob(pattern))
        if not matches:
            if os.path.isfile(pattern):
                matches = [pattern]
            else:
                raise FileNotFoundError(f"no JSON file matches: {pattern}")
        out.extend(matches)
    return out


def _load_docs(paths: Iterable[str]) -> list[dict[str, Any]]:
    docs: list[dict[str, Any]] = []
    for path in paths:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            docs.append(data)
    return docs


def aggregate_files(
    submission_paths: Iterable[str] = (),
    evaluation_paths: Iterable[str] = (),
) -> dict[str, Any]:
    """Load pattern-expanded JSON files and aggregate them."""
    submissions = _load_docs(_expand_paths(submission_paths))
    evaluations = _load_docs(_expand_paths(evaluation_paths))
    return aggregate_documents(submissions, evaluations)


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="JSON-first narrative telemetry (N8).")
    parser.add_argument("--submissions", nargs="*", default=[], help="submission JSON paths/globs")
    parser.add_argument(
        "--evaluations", nargs="*", default=[], help="evaluation report JSON paths/globs"
    )
    parser.add_argument("--out", default="", help="optional output JSON path")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    report = aggregate_files(args.submissions, args.evaluations)
    text = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
