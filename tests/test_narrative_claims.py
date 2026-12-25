"""Deterministic claim-level audit over the narrative fact vector."""

from __future__ import annotations

from lichess_analyzer_mcp.services.narrative_claims import (
    audit_narrative_claims,
    claim_violations,
    critical_claim_claims,
)
from lichess_analyzer_mcp.services.narrative_vector import build_narrative_vector_v2

META = {
    "result": "0-1",
    "color": "white",
    "opening": "Vienna Game",
    "time_control": "180+2",
    "acpl": 41.1,
    "pattern_hypotheses": [{"pattern_id": "B"}],
    "pattern_coverage": {"flagged": 2, "matched": 1},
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
        "motif": "hanging_piece",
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
        "motif": "hanging_piece",
    },
]


def _by_type(claims):
    out = {}
    for claim in claims:
        out.setdefault(claim["type"], []).append(claim)
    return out


def test_outcome_claim_is_supported_or_contradicted_by_vector_fact():
    vector = build_narrative_vector_v2(META, MOVES)
    supported = audit_narrative_claims("## Co se stalo\nProhráls jako bílý podle faktů.", vector)
    outcome = _by_type(supported["claims"])["outcome"][0]
    assert outcome["status"] == "supported"
    assert "game.player_result" in outcome["evidence_fact_ids"]

    contradicted = audit_narrative_claims("## Co se stalo\nVyhráls jako bílý.", vector)
    bad = _by_type(contradicted["claims"])["outcome"][0]
    assert bad["status"] == "contradicted"
    assert "game.player_result" in bad["evidence_fact_ids"]


def test_move_refs_best_moves_and_numbers_have_evidence():
    vector = build_narrative_vector_v2(META, MOVES)
    text = (
        "## Klíčový moment\n"
        "23. Qxb7 byla chyba, správně bylo 23. Qd2 a správně bylo Qd2. "
        "Šance klesla na 20 % a byla 73 %. "
        "Vymyšlený tah 40. Rxh7 není ve faktech. "
        "Cvičení (10 minut): kontrola figur."
    )
    audit = audit_narrative_claims(text, vector)
    claims = _by_type(audit["claims"])

    move_claims = {claim["text"]: claim for claim in claims["move_reference"]}
    assert move_claims["23. Qxb7"]["status"] == "supported"
    assert "turning.45.move_label" in move_claims["23. Qxb7"]["evidence_fact_ids"]
    assert move_claims["23. Qd2"]["status"] == "supported"
    assert "turning.45.best_move_san" in move_claims["23. Qd2"]["evidence_fact_ids"]
    assert move_claims["40. Rxh7"]["status"] == "unsupported"

    best = {claim["text"]: claim for claim in claims["best_move"]}
    assert best["správně bylo Qd2"]["status"] == "supported"

    numbers = {claim["text"]: claim for claim in claims["number"]}
    assert numbers["20"]["status"] == "supported"
    assert "turning.45.win_prob_after_pct" in numbers["20"]["evidence_fact_ids"]
    assert numbers["73"]["status"] == "unsupported"
    assert "10" not in numbers

    ids = [claim["claim_id"] for claim in audit["claims"]]
    assert len(ids) == len(set(ids))
    assert audit["summary"]["supported"] > 0
    assert audit["summary"]["unsupported"] > 0
    assert audit["vector_hash"] == vector["hash"]


def test_pv_moves_are_supported_and_squares_are_not_numeric_claims():
    moves = [
        dict(
            MOVES[0],
            engine_lines=[{"rank": 1, "san": "Qd2", "pv": ["Qd2", "Nf3", "Qd6"]}],
            pv_played=["Nf3", "Qe4"],
        )
    ]
    vector = build_narrative_vector_v2(META, moves, include_pv=True)
    audit = audit_narrative_claims(
        "## Klíčový moment\nPo 23. Qxb7 motor ukazuje 23. Qd2 23... Nf3. "
        "Střelec na c8 a dáma na b7 jsou na desce. "
        "Koncovka je nejsilnější fáze – nejnižší ztráty ze všech fází.",
        vector,
    )
    claims = _by_type(audit["claims"])
    moves = {claim["text"]: claim for claim in claims.get("move_reference", [])}
    assert moves["23. Qd2"]["status"] == "supported"
    assert moves["23... Nf3"]["status"] == "supported"
    assert any(
        claim["evidence_fact_ids"] and "turning.45.engine_lines_pv" in claim["evidence_fact_ids"]
        for claim in [moves["23. Qd2"], moves["23... Nf3"]]
    )
    numbers = claims.get("number", [])
    assert all(claim["text"] not in {"8", "7"} for claim in numbers)
    assert "phase_distribution" not in claims


def test_phase_distribution_claims_compare_against_error_profile():
    vector = build_narrative_vector_v2(META, MOVES)
    text = (
        "## Co se stalo\n"
        "Všechny chyby byly ve střední hře. "
        "Všechny chyby byly v zahájení. "
        "Nejvíce chyb bylo ve střední hře. "
        "Nejvíce chyb bylo v koncovce."
    )
    audit = audit_narrative_claims(text, vector)
    phase = _by_type(audit["claims"])["phase_distribution"]
    statuses = [(claim["text"], claim["status"]) for claim in phase]
    assert statuses == [
        ("Všechny chyby byly ve střední hře.", "supported"),
        ("Všechny chyby byly v zahájení.", "contradicted"),
        ("Nejvíce chyb bylo ve střední hře.", "supported"),
        ("Nejvíce chyb bylo v koncovce.", "contradicted"),
    ]
    assert "error_profile.by_phase.middlegame.count" in phase[0]["evidence_fact_ids"]
    assert "error_profile.most_common_phase" in phase[2]["evidence_fact_ids"]


def test_unverifiable_when_vector_lacks_needed_fact():
    vector = build_narrative_vector_v2(
        {"result": "?", "color": "white", "opening": "?", "time_control": "?"}, []
    )
    audit = audit_narrative_claims("Prohráls jako bílý.", vector)
    outcome = _by_type(audit["claims"])["outcome"][0]
    assert outcome["status"] == "unverifiable"
    assert audit["summary"]["unverifiable"] == 1


def test_rendered_quality_percent_is_grounded_number_claim():
    meta = dict(
        META,
        quality={
            "player": {
                "total": 78,
                "best": 67,
                "good": 7,
                "inaccuracy": 3,
                "mistake": 1,
                "blunder": 0,
                "quality_share": 0.9487,
            },
            "opponent": {
                "total": 10,
                "good": 10,
                "inaccuracy": 0,
                "mistake": 0,
                "blunder": 0,
                "quality_share": 1.0,
            },
        },
    )
    vector = build_narrative_vector_v2(meta, MOVES)
    audit = audit_narrative_claims("Tvoje tahy byly kvalitní z 94,9 % a soupeř na 100 %.", vector)
    numbers = {claim["text"]: claim for claim in _by_type(audit["claims"]).get("number", [])}
    assert numbers["94,9"]["status"] == "supported"
    assert "positive.quality_share" in numbers["94,9"]["evidence_fact_ids"]
    assert numbers["100"]["status"] == "supported"
    assert "opponent_quality.quality_share" in numbers["100"]["evidence_fact_ids"]
    assert audit["summary"]["unsupported"] == 0


def test_negative_material_pawns_facts_ground_rendered_numbers():
    deep = {
        "flags": {
            "45": {
                "ply": 45,
                "san": "Qxb7",
                "snapshot": {
                    "material_balance_mover_cp": -300,
                    "pawn_structure_tags": [],
                    "king_in_center": False,
                },
            }
        }
    }
    vector = build_narrative_vector_v2(META, MOVES, deep_facts=deep, deep_fact_version="1.1")
    audit = audit_narrative_claims(
        "Materiálová bilance hráče byla −3.0 a na horizontu −3.0 v pěšcích.", vector
    )
    numbers = [claim for claim in audit["claims"] if claim["type"] == "number"]
    assert numbers
    assert all(claim["status"] == "supported" for claim in numbers)
    assert any(
        "deep.45.material_balance_mover_pawns" in claim["evidence_fact_ids"] for claim in numbers
    )


def test_critical_claim_groups_and_violation_tokens():
    vector = build_narrative_vector_v2(META, MOVES)
    text = (
        "## Co se stalo\nVyhráls jako bílý. "
        "## Klíčový moment\n40. Rxh7 nebyl ve faktech, správně bylo Qh5. "
        "Šance byla 73 %. "
        "## Co se povedlo\nVšechny chyby byly v zahájení."
    )
    audit = audit_narrative_claims(text, vector)
    groups = critical_claim_claims(audit)
    assert [claim["text"] for claim in groups["outcome"]] == ["Vyhráls jako bílý."]
    assert {claim["text"] for claim in groups["moves"]} == {
        "40. Rxh7",
        "správně bylo Qh5",
    }
    assert [claim["text"] for claim in groups["numbers"]] == ["73"]
    assert [claim["text"] for claim in groups["phases"]] == ["Všechny chyby byly v zahájení."]
    assert claim_violations(audit) == [
        "claim_outcome:contradicted",
        "claim_move:40. Rxh7",
        "claim_best_move:Qh5",
        "claim_number:73",
        "claim_phase:contradicted",
    ]
