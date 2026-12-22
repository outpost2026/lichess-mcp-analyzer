"""Offline human-readable narrative review pack: full texts, gates, reviews."""

from __future__ import annotations

import json

from scripts.render_narrative_review_pack import render_pack

REQUESTS = [
    {
        "fixture_id": "gold-01",
        "game_id": "g1",
        "color": "white",
        "split": "dev",
        "depth": 14,
        "fact_pack": "Vysledek: 1-0.\n- 3. Nf3, sance 60 % -> 55 %",
    }
]
TEXTS = {
    "base": "## Co se stalo\nText base varianty.",
    "gold": "## Co se stalo\nText gold varianty.",
}


def _write(path, payload):
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def _fixture(tmp_path):
    _write(
        tmp_path / "base_subs.json",
        {
            "narratives": [
                {
                    "game_id": "g1",
                    "color": "white",
                    "text": TEXTS["base"],
                    "chars": len(TEXTS["base"]),
                    "provider": "Test",
                    "model": "m-base",
                    "prompt_version": "base-v2",
                }
            ]
        },
    )
    _write(
        tmp_path / "gold_subs.json",
        {
            "narratives": [
                {
                    "game_id": "g1",
                    "color": "white",
                    "text": TEXTS["gold"],
                    "chars": len(TEXTS["gold"]),
                    "provider": "Test",
                    "model": "m-gold",
                    "prompt_version": "gold-v1",
                }
            ]
        },
    )
    _write(
        tmp_path / "base_eval.json",
        {
            "summary": {
                "claim_status_counts": {
                    "supported": 2,
                    "unsupported": 1,
                    "contradicted": 0,
                    "unverifiable": 0,
                }
            },
            "results": [
                {
                    "fixture_id": "gold-01",
                    "automated": {
                        "deterministic_gate": {"passed": False, "reasons": ["too_few_move_refs"]}
                    },
                }
            ],
        },
    )
    _write(
        tmp_path / "review.json",
        {
            "responses": {
                "gold-01|A": {
                    "fixture_id": "gold-01",
                    "variant": "base-v2",
                    "ok": True,
                    "review": {
                        "scores": {"a": 4, "b": 3},
                        "critical_error": True,
                        "critical_error_types": ["unsupported_number"],
                    },
                },
                "gold-01|B": {
                    "fixture_id": "gold-01",
                    "variant": "gold-v1",
                    "ok": True,
                    "review": {
                        "scores": {"a": 4, "b": 4},
                        "critical_error": False,
                        "critical_error_types": [],
                    },
                },
            }
        },
    )
    return [
        {
            "key": "base",
            "label": "base-v2 · Test / m-base",
            "submissions": str(tmp_path / "base_subs.json"),
            "eval_report": str(tmp_path / "base_eval.json"),
            "reviews": [{"label": "reviewer", "path": str(tmp_path / "review.json")}],
        },
        {
            "key": "gold",
            "label": "gold-v1 · Test / m-gold",
            "submissions": str(tmp_path / "gold_subs.json"),
            "eval_report": "",
            "reviews": [{"label": "reviewer", "path": str(tmp_path / "review.json")}],
        },
    ]


def test_pack_contains_full_narrative_text_and_nested_headings(tmp_path):
    pack = render_pack(REQUESTS, _fixture(tmp_path))
    assert "Text base varianty." in pack
    assert "Text gold varianty." in pack
    assert "#### Co se stalo" in pack
    assert "\n## Co se stalo" not in pack
    assert "> **Ověřená fakta (fact pack, vstup pro LLM):**" in pack
    assert "> - 3. Nf3, sance 60 % -> 55 %" in pack


def test_pack_shows_gate_and_llm_review_flags(tmp_path):
    pack = render_pack(REQUESTS, _fixture(tmp_path))
    assert "deterministický gate: **FAIL (too_few_move_refs)**" in pack
    assert "deterministický gate: **n/a**" in pack
    assert "critical_error: **ANO (unsupported_number)**" in pack
    assert "critical_error: **ne**" in pack
    assert "2 / 1 / 0" in pack
    assert "| 0/1 |" in pack
    assert "reviewer: 1/1" in pack


def test_pack_fixture_filter_renders_only_that_fixture(tmp_path):
    requests = REQUESTS + [
        {
            "fixture_id": "gold-02",
            "game_id": "g2",
            "color": "black",
            "split": "test",
            "depth": 14,
            "fact_pack": "Vysledek: 0-1.",
        }
    ]
    pack = render_pack(requests, _fixture(tmp_path), only_fixture="gold-02")
    assert pack.startswith("## gold-02")
    assert "**černý**" in pack
    assert "gold-01" not in pack
    assert "# Narrative review pack" not in pack
