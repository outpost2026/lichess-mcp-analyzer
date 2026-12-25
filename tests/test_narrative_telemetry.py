"""JSON-first narrative telemetry aggregation (N8)."""

from __future__ import annotations

import json

from scripts.narrative_telemetry import aggregate_documents, aggregate_files, main


def _submission_doc():
    return {
        "schema": "narrative_gold_submissions",
        "narratives": [
            {
                "game_id": "g1",
                "color": "white",
                "provider": "OpenRouter",
                "model": "glm-5.3-flash -> openai/gpt-6-luna",
                "pipeline_depth": "deep",
                "prompt_version": "deep-1.0",
                "chars": 2000,
                "latency_s": 20.0,
                "stages": [
                    {"stage": "draft", "elapsed_s": 8.0, "cost_usd": 0.0005},
                    {"stage": "editor", "elapsed_s": 20.0, "cost_usd": 0.001},
                ],
                "usage": {
                    "prompt_tokens": 100,
                    "completion_tokens": 50,
                    "reasoning_tokens": 10,
                    "cost_usd": 0.0015,
                },
                "vector_facts": 120,
                "vector_gaps": 3,
                "history_used": True,
            },
            {
                "game_id": "g2",
                "color": "black",
                "provider": "OpenRouter",
                "model": "glm-5.3-flash -> openai/gpt-6-luna",
                "pipeline_depth": "deep",
                "prompt_version": "deep-1.0",
                "chars": 2400,
                "latency_s": 30.0,
                "stages": [
                    {"stage": "draft", "elapsed_s": 10.0, "cost_usd": 0.0006},
                    {"stage": "editor", "elapsed_s": 30.0, "cost_usd": 0.0014},
                ],
                "usage": {
                    "prompt_tokens": 200,
                    "completion_tokens": 80,
                    "reasoning_tokens": 20,
                    "cost_usd": 0.002,
                },
                "vector_facts": 80,
                "vector_gaps": 1,
                "history_used": False,
            },
        ],
    }


def _evaluation_doc():
    return {
        "schema": "narrative_gold_evaluation",
        "results": [
            {
                "fixture_id": "gold-01",
                "game_id": "g1",
                "color": "white",
                "status": "evaluated",
                "contract_depth": "deep",
                "fact_version": "1.1",
                "submission": {
                    "provider": "OpenRouter",
                    "model": "glm-5.3-flash -> openai/gpt-6-luna",
                    "chars": 2000,
                },
                "automated": {
                    "validator": {
                        "format_violations": [],
                        "specificity_violations": [],
                        "outcome_violations": [],
                    },
                    "claim_audit": {
                        "summary": {
                            "supported": 50,
                            "contradicted": 0,
                            "unsupported": 0,
                            "unverifiable": 0,
                        }
                    },
                    "critical_claim_claims": {
                        "outcome": [],
                        "moves": [],
                        "numbers": [],
                        "phases": [],
                    },
                    "deterministic_gate": {"passed": True, "reasons": []},
                },
            },
            {
                "fixture_id": "gold-02",
                "game_id": "g2",
                "color": "black",
                "status": "evaluated",
                "contract_depth": "deep",
                "fact_version": "1.1",
                "submission": {
                    "provider": "OpenRouter",
                    "model": "glm-5.3-flash -> openai/gpt-6-luna",
                    "chars": 2400,
                },
                "automated": {
                    "validator": {"format_violations": ["too_long:3228"]},
                    "claim_audit": {
                        "summary": {
                            "supported": 30,
                            "contradicted": 0,
                            "unsupported": 1,
                            "unverifiable": 0,
                        }
                    },
                    "critical_claim_claims": {
                        "outcome": [],
                        "moves": [],
                        "numbers": [{"claim_id": "c001"}],
                        "phases": [],
                    },
                    "deterministic_gate": {"passed": False, "reasons": ["claim_numbers"]},
                },
            },
        ],
    }


def test_aggregate_merges_submission_latency_with_evaluation_gate():
    report = aggregate_documents([_submission_doc()], [_evaluation_doc()])
    assert report["schema"] == "narrative_telemetry"
    assert report["records"] == 2
    assert len(report["groups"]) == 1
    group = report["groups"][0]
    assert group["config"] == {
        "depth": "deep",
        "provider": "OpenRouter",
        "model": "glm-5.3-flash -> openai/gpt-6-luna",
        "prompt_version": "deep-1.0",
    }
    assert group["n"] == 2
    assert group["latency"] == {
        "n": 2,
        "p50": 20.0,
        "p95": 30.0,
        "max": 30.0,
        "avg": 25.0,
    }
    assert group["stages"]["draft"] == {
        "n": 2,
        "p50": 8.0,
        "p95": 10.0,
        "max": 10.0,
        "avg": 9.0,
    }
    assert group["stages"]["editor"] == {
        "n": 2,
        "p50": 12.0,
        "p95": 20.0,
        "max": 20.0,
        "avg": 16.0,
    }
    assert group["usage"]["cost_total_usd"] == 0.0035
    assert group["usage"]["prompt_tokens"] == 300
    assert group["gate"] == {
        "evaluated": 2,
        "passed": 1,
        "failed": 1,
        "pass_rate": 0.5,
    }
    assert group["claim_audit"] == {
        "supported": 80,
        "contradicted": 0,
        "unsupported": 1,
        "unverifiable": 0,
    }
    assert group["critical_counts"] == {"claim_numbers": 1}
    assert group["chars"] == {"avg": 2200.0, "min": 2000, "max": 2400}
    assert group["vector_facts"] == {"avg": 100.0, "min": 80, "max": 120}
    assert group["fact_versions"] == ["1.1"]
    assert group["history_used"] == 1


def test_evaluation_only_documents_aggregate_gate_and_claims():
    report = aggregate_documents([], [_evaluation_doc()])
    assert report["records"] == 2
    group = report["groups"][0]
    assert group["config"]["depth"] == "deep"
    assert group["config"]["prompt_version"] == ""
    assert group["latency"]["n"] == 0
    assert group["gate"]["passed"] == 1
    assert group["gate"]["failed"] == 1
    assert group["claim_audit"]["unsupported"] == 1
    assert group["fact_versions"] == ["1.1"]


def test_aggregate_files_and_cli_output(tmp_path):
    sub = tmp_path / "submissions.json"
    sub.write_text(json.dumps(_submission_doc()), encoding="utf-8")
    ev = tmp_path / "eval.json"
    ev.write_text(json.dumps(_evaluation_doc()), encoding="utf-8")
    globbed = aggregate_files([str(tmp_path / "sub*.json")], [str(tmp_path / "eval*.json")])
    assert globbed["records"] == 2
    out = tmp_path / "telemetry.json"
    rc = main(["--submissions", str(sub), "--evaluations", str(ev), "--out", str(out)])
    assert rc == 0
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert doc["records"] == 2
    assert doc["sources"] == {"submissions": 1, "evaluations": 1}
    assert doc["groups"][0]["gate"]["passed"] == 1
