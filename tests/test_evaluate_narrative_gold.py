"""Offline gold-set evaluation harness: deterministic checks and missing inputs."""

from __future__ import annotations

from scripts.evaluate_narrative_gold import evaluate_gold_set, normalize_narratives
from lichess_analyzer_mcp.services.narrative_vector import build_narrative_vector_v2

META = {
    "result": "0-1",
    "color": "white",
    "opening": "Vienna Game",
    "time_control": "180+2",
    "acpl": 41.1,
}
MOVES = [
    {
        "ply": 45,
        "san": "Qxb7",
        "classification": "blunder",
        "cp_loss": 420,
        "phase": "middlegame",
        "win_prob_before": 0.62,
        "win_prob_after": 0.18,
        "best_move_san": "Qd2",
        "played_rank": 6,
        "explanation": "Dáma po braní nemá únik.",
    },
    {
        "ply": 31,
        "san": "Nd5",
        "classification": "mistake",
        "cp_loss": 160,
        "phase": "middlegame",
        "win_prob_before": 0.55,
        "win_prob_after": 0.40,
        "best_move_san": "Bg5",
        "explanation": "Figura bez opory.",
    },
]
GOOD = (
    "## Co se stalo\nProhráls jako bílý.\n\n"
    "## Klíčový moment\n23. Qxb7 byla chyba, správně bylo Qd2. Navíc 16. Nd5.\n\n"
    "## Co se povedlo\nByl jsi aktivní.\n\n"
    "## Do další hry\nKdyž hraješ s dámou, tak zkontroluj únik. Cvičení (10 minut): kontrola figur."
)
BAD_OUTCOME = GOOD.replace("Prohráls jako bílý.", "Vyhráls jako bílý.")


def _gold():
    vector = build_narrative_vector_v2(META, MOVES)
    return {
        "schema": "narrative_gold_set_candidates",
        "version": "0.1",
        "candidates": [
            {
                "game_id": "abcd1234",
                "color": "white",
                "split": "dev",
                "depth": 14,
                "reference_vector": vector,
            }
        ],
    }


def test_evaluate_good_narrative_passes_deterministic_gate():
    report = evaluate_gold_set(
        _gold(),
        {"abcd1234:white": {"text": GOOD, "provider": "test", "model": "m"}},
    )
    assert report["schema"] == "narrative_gold_evaluation"
    assert report["summary"]["gold_candidates"] == 1
    assert report["summary"]["evaluated"] == 1
    assert report["summary"]["deterministic_gate_failed"] == 0
    result = report["results"][0]
    assert result["fixture_id"] == "gold-01"
    assert result["status"] == "evaluated"
    assert result["automated"]["deterministic_gate"]["passed"] is True
    assert result["automated"]["claim_audit"]["summary"]["contradicted"] == 0
    assert result["human_review"]["status"] == "pending"
    assert result["human_review"]["critical_error"] is None
    assert "factual_accuracy" in report["rubric"]["axes"]
    assert "outcome_or_pov_inversion" in report["rubric"]["critical_error_types"]


def test_evaluate_contradicted_outcome_fails_and_is_visible_in_claims():
    report = evaluate_gold_set(
        _gold(),
        [{"game_id": "abcd1234", "color": "white", "text": BAD_OUTCOME}],
    )
    result = report["results"][0]
    gate = result["automated"]["deterministic_gate"]
    assert gate["passed"] is False
    assert "hard_validator_violation" in gate["reasons"]
    assert "claim_outcome" in gate["reasons"]
    outcome_claims = [
        claim
        for claim in result["automated"]["claim_audit"]["claims"]
        if claim["type"] == "outcome"
    ]
    assert outcome_claims and outcome_claims[0]["status"] == "contradicted"
    assert "game.player_result" in outcome_claims[0]["evidence_fact_ids"]


def test_missing_narratives_are_explicit_not_scored():
    report = evaluate_gold_set(_gold(), None)
    assert report["summary"]["gold_candidates"] == 1
    assert report["summary"]["missing_narrative"] == 1
    assert report["results"][0]["status"] == "missing_narrative"
    assert "automated" not in report["results"][0]
    assert report["results"][0]["human_review"]["status"] == "pending"


def test_deep_reference_vector_uses_deep_headings_and_habit_section():
    vector = build_narrative_vector_v2(
        META,
        MOVES,
        deep_facts={"flags": [], "history": {"used": False}},
        deep_fact_version="1.1",
    )
    deep_gold = {
        "schema": "narrative_gold_set_candidates",
        "version": "0.1",
        "candidates": [
            {
                "game_id": "abcd1234",
                "color": "white",
                "split": "dev",
                "depth": 14,
                "reference_vector": vector,
            }
        ],
    }
    deep_text = (
        "## Hlavní diagnóza\nProhráls jako bílý.\n\n"
        "## Kritické momenty\n23. Qxb7 byla chyba, správně bylo 23. Qd2. "
        "16. Nd5 byla chyba.\n\n"
        "## Mechanismus a historie\nMotiv rozhodl střední hru.\n\n"
        "## Co fungovalo\nNic.\n\n"
        "## Plán na další hry\nKdyž přijde šance, tak zkontroluj únik. "
        "Cvičení (10 minut): přehraj 23. Qd2."
    )
    report = evaluate_gold_set(
        deep_gold,
        {"abcd1234:white": {"text": deep_text, "provider": "test", "model": "m"}},
        char_limit=3200,
    )
    result = report["results"][0]
    assert result["contract_depth"] == "deep"
    assert result["fact_version"] == "1.1"
    assert result["automated"]["claim_audit"]["summary"]["unsupported"] == 0
    assert result["automated"]["deterministic_gate"]["passed"] is True

    compact_only = evaluate_gold_set(
        deep_gold,
        {"abcd1234:white": {"text": GOOD, "provider": "test", "model": "m"}},
        char_limit=3200,
    )
    compact_result = compact_only["results"][0]
    assert compact_result["automated"]["deterministic_gate"]["passed"] is False
    violations = compact_result["automated"]["validator"]["format_violations"]
    assert "missing:## Hlavní diagnóza" in violations
    assert "missing:## Plán na další hry" in violations


def test_normalize_narratives_accepts_list_and_mapping():
    as_list = normalize_narratives(
        [{"game_id": "abcd1234", "color": "white", "text": "A", "provider": "p"}]
    )
    assert as_list["abcd1234:white"]["text"] == "A"
    assert as_list["abcd1234:white"]["provider"] == "p"
    as_map = normalize_narratives({"abcd1234:black": "B"})
    assert as_map["abcd1234:black"]["text"] == "B"
