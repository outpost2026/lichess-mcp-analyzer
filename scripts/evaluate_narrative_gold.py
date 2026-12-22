"""Offline evaluation harness over the approved narrative gold candidates (N6/I5).

Reads a generated gold-set manifest and optional narrative submissions, runs
the deterministic validators and the N3 claim audit against each candidate's
reference vector, and emits an evaluation report with an empty human rubric.
No provider is called and no repository state is modified.

Usage:
    python -X utf8 scripts/evaluate_narrative_gold.py \
        --gold data/narrative_gold_candidates.json \
        --narratives data/narrative_outputs.json \
        --out data/narrative_eval_report.json
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from typing import Any, Mapping

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

from lichess_analyzer_mcp.services.narrative_claims import (  # noqa: E402
    audit_narrative_claims,
)
from lichess_analyzer_mcp.services.narrative_v2 import (  # noqa: E402
    grounding_ready,
    validate_outcome_claim,
    validate_specificity,
)
from lichess_analyzer_mcp.services.narrative_validator import (  # noqa: E402
    validate_narrative_format,
)
from lichess_analyzer_mcp.services.narrative_vector import (  # noqa: E402
    render_fact_pack_v2,
)

EVAL_SCHEMA = "narrative_gold_evaluation"
EVAL_VERSION = "0.1"
DEFAULT_CHAR_LIMIT = 1600
_SOFT_PREFIXES = ("too_long", "ungrounded_number:", "generic:")
_RUBRIC: dict[str, Any] = {
    "scale": "1-5; null until human review; critical_error is a separate stop flag",
    "axes": {
        "factual_accuracy": "Are concrete facts correct against the reference vector?",
        "move_pv_attribution": "Are moves, best moves and PV branches attributed correctly?",
        "causality": "Is the stated why/mechanism supported, or does the text admit a gap?",
        "coaching_value": "Does the text add a useful, concrete next action beyond the graph?",
        "readability": "Is the Czech plain, clear and suitable for a 1200-1800 Elo player?",
        "evidence_coverage": "Does it avoid unsupported claims and visibly respect gaps?",
    },
    "critical_error_types": [
        "outcome_or_pov_inversion",
        "invented_or_misattributed_move",
        "wrong_pv_time_or_board_state",
        "unsupported_number",
        "unsupported_phase_or_cause",
        "false_certainty_or_engine_worship",
    ],
}
_HUMAN_TEMPLATE: dict[str, Any] = {
    "status": "pending",
    "factual_accuracy": None,
    "move_pv_attribution": None,
    "causality": None,
    "coaching_value": None,
    "readability": None,
    "evidence_coverage": None,
    "critical_error": None,
    "critical_error_types": [],
    "notes": "",
    "adjudicated_at": None,
}


def _load_json(path: str) -> dict[str, Any]:
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"{path}: expected a JSON object")
    return data


def _key(game_id: str, color: str) -> str:
    return f"{game_id}:{color}"


def normalize_narratives(data: Any) -> dict[str, dict[str, Any]]:
    """Accept list or mapping narrative inputs and normalize to key -> record."""
    if not isinstance(data, dict) and not isinstance(data, list):
        raise ValueError("narratives must be a JSON object or list")
    items: Any = data
    if isinstance(data, dict) and "narratives" in data:
        items = data["narratives"]
    normalized: dict[str, dict[str, Any]] = {}
    if isinstance(items, list):
        for item in items:
            if not isinstance(item, dict):
                continue
            game_id = str(item.get("game_id") or "")
            color = str(item.get("color") or "")
            text = item.get("text", item.get("report", ""))
            if not game_id or color not in ("white", "black") or not isinstance(text, str):
                continue
            normalized[_key(game_id, color)] = {
                "text": text,
                "provider": item.get("provider"),
                "model": item.get("model"),
            }
        return normalized
    for key, value in items.items():
        if ":" not in key:
            continue
        game_id, color = key.split(":", 1)
        if color not in ("white", "black"):
            continue
        if isinstance(value, str):
            normalized[key] = {"text": value, "provider": None, "model": None}
        elif isinstance(value, dict) and isinstance(value.get("text", value.get("report")), str):
            normalized[key] = {
                "text": str(value.get("text", value.get("report"))),
                "provider": value.get("provider"),
                "model": value.get("model"),
            }
    return normalized


def _facts(vector: Mapping[str, Any]) -> dict[str, Any]:
    values: dict[str, Any] = {}
    raw = vector.get("facts", [])
    if isinstance(raw, list):
        for item in raw:
            if isinstance(item, dict) and isinstance(item.get("id"), str):
                values[item["id"]] = item.get("value")
    return values


def _hard(violations: list[str]) -> list[str]:
    return [item for item in violations if not item.startswith(_SOFT_PREFIXES)]


def evaluate_candidate(
    index: int,
    candidate: Mapping[str, Any],
    narrative: Mapping[str, Any] | None,
    *,
    char_limit: int = DEFAULT_CHAR_LIMIT,
) -> dict[str, Any]:
    game_id = str(candidate.get("game_id") or "")
    color = str(candidate.get("color") or "")
    vector = candidate.get("reference_vector")
    if not isinstance(vector, dict):
        raise ValueError(f"candidate {index}: missing reference_vector")
    fixture_id = f"gold-{index:02d}"
    result_base: dict[str, Any] = {
        "fixture_id": fixture_id,
        "game_id": game_id,
        "color": color,
        "split": candidate.get("split"),
        "depth": candidate.get("depth"),
        "human_review": dict(_HUMAN_TEMPLATE),
    }
    if narrative is None:
        result_base["status"] = "missing_narrative"
        return result_base

    text = str(narrative.get("text") or "")
    fact_pack = render_fact_pack_v2(vector)
    facts = _facts(vector)
    result_raw = facts.get("game.result", "?")
    format_violations = validate_narrative_format(text, char_limit)
    specificity_violations = (
        validate_specificity(text, fact_pack) if grounding_ready(fact_pack) else []
    )
    outcome_violations = validate_outcome_claim(text, result_raw, color)
    claim_audit = audit_narrative_claims(text, vector)

    validator_violations = [
        *format_violations,
        *specificity_violations,
        *(
            f"outcome_mismatch:{v}" if not str(v).startswith("outcome_mismatch") else str(v)
            for v in outcome_violations
        ),
    ]
    hard_validator = _hard(validator_violations)
    claims = claim_audit.get("claims", [])
    critical_claim_groups = {
        "outcome": [
            claim
            for claim in claims
            if claim.get("type") == "outcome" and claim.get("status") == "contradicted"
        ],
        "moves": [
            claim
            for claim in claims
            if claim.get("type") in ("move_reference", "best_move")
            and claim.get("status") == "unsupported"
        ],
        "numbers": [
            claim
            for claim in claims
            if claim.get("type") == "number" and claim.get("status") == "unsupported"
        ],
        "phases": [
            claim
            for claim in claims
            if claim.get("type") == "phase_distribution" and claim.get("status") == "contradicted"
        ],
    }
    reasons = []
    if hard_validator:
        reasons.append("hard_validator_violation")
    for group, items in critical_claim_groups.items():
        if items:
            reasons.append(f"claim_{group}")
    result_base.update(
        {
            "status": "evaluated",
            "submission": {
                "provider": narrative.get("provider"),
                "model": narrative.get("model"),
                "chars": len(text),
            },
            "automated": {
                "validator": {
                    "format_violations": format_violations,
                    "specificity_violations": specificity_violations,
                    "outcome_violations": outcome_violations,
                    "hard_violations": hard_validator,
                },
                "claim_audit": claim_audit,
                "critical_claim_claims": critical_claim_groups,
                "deterministic_gate": {
                    "passed": not reasons,
                    "reasons": reasons,
                },
            },
        }
    )
    return result_base


def evaluate_gold_set(
    gold: Mapping[str, Any],
    narratives: Any = None,
    *,
    char_limit: int = DEFAULT_CHAR_LIMIT,
) -> dict[str, Any]:
    candidates = gold.get("candidates")
    if not isinstance(candidates, list):
        raise ValueError("gold manifest has no candidates list")
    by_key = normalize_narratives(narratives) if narratives is not None else {}
    results = []
    for index, candidate in enumerate(candidates, 1):
        if not isinstance(candidate, dict):
            continue
        key = _key(str(candidate.get("game_id") or ""), str(candidate.get("color") or ""))
        results.append(
            evaluate_candidate(
                index,
                candidate,
                by_key.get(key),
                char_limit=char_limit,
            )
        )
    evaluated = [item for item in results if item.get("status") == "evaluated"]
    claim_counts: Counter[str] = Counter()
    for item in evaluated:
        counts = item["automated"]["claim_audit"].get("summary", {})
        for status, value in counts.items():
            claim_counts[str(status)] += int(value or 0)
    return {
        "schema": EVAL_SCHEMA,
        "version": EVAL_VERSION,
        "gold_schema": gold.get("schema"),
        "gold_version": gold.get("version"),
        "settings": {"char_limit": char_limit},
        "rubric": _RUBRIC,
        "summary": {
            "gold_candidates": len(results),
            "evaluated": len(evaluated),
            "missing_narrative": len(results) - len(evaluated),
            "deterministic_gate_failed": sum(
                1 for item in evaluated if not item["automated"]["deterministic_gate"]["passed"]
            ),
            "claim_status_counts": dict(claim_counts),
            "by_split": {
                split: {
                    "evaluated": sum(1 for item in evaluated if item.get("split") == split),
                    "failed": sum(
                        1
                        for item in evaluated
                        if item.get("split") == split
                        and not item["automated"]["deterministic_gate"]["passed"]
                    ),
                }
                for split in ("dev", "test")
            },
        },
        "results": results,
    }


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__ or "")
    parser.add_argument(
        "--gold",
        default=os.path.join(ROOT, "data", "narrative_gold_candidates.json"),
    )
    parser.add_argument("--narratives", default="")
    parser.add_argument("--out", default="")
    parser.add_argument("--char-limit", type=int, default=DEFAULT_CHAR_LIMIT)
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    gold = _load_json(args.gold)
    narratives = _load_json(args.narratives) if args.narratives else None
    report = evaluate_gold_set(gold, narratives, char_limit=args.char_limit)
    text = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as handle:
            handle.write(text)
    else:
        print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
