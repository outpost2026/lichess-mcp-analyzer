"""Iteration 2 (P1): game-specific training and honest strengths."""

from lichess_analyzer_mcp.services.ide_fallback import generate_deterministic_report
from lichess_analyzer_mcp.services.prompt_builder import PROMPT_TEMPLATES

BASE = """K DISPOZICI:
- Výsledek: 1-0, barva: white, zahájení: Test Opening
- Celková ACPL: 282.3
- Accuracy warning: contains_mate_level_outlier
- Rank unavailable: 7 z flagů
- Počet chyb: 2 blunderů, 3 chyb, 4 nepřesností
- Blundry (s detaily): ply 81 Kxh5 (loss 9998cp, impact=equal_to_mate)
- Fázový breakdown: endgame: ACPL 657.6, 4 chyb; opening: ACPL 50.1, 5 chyb
"""


def test_prompt_carries_warning_and_rank_denominator():
    from lichess_analyzer_mcp.services.prompt_builder import build_narrative_fact_pack

    pack = build_narrative_fact_pack(
        {
            "result": "1-0",
            "color": "white",
            "opening": "Test",
            "time_control": "180+2",
            "acpl": 282.3,
            "accuracy_warning": "contains_mate_level_outlier",
        }
    )
    assert "matovou odchylkou" in pack
    assert "{fact_pack}" in PROMPT_TEMPLATES[1]
    assert "{char_limit}" in PROMPT_TEMPLATES[1]


def test_report_uses_measured_warning_and_rank_denominator():
    report, _ = generate_deterministic_report(BASE)
    assert "Accuracy warning: contains_mate_level_outlier" in report
    assert "Rank nezměřen: 7 z flagů" in report
    assert "win_prob_delta" not in report


def test_warning_explanation_matches_warning_type():
    blunder_report, _ = generate_deterministic_report(BASE)
    assert "contains_mate_level_outlier" in blunder_report
    assert "matový výkyv" in blunder_report

    blunder_prompt = BASE.replace("contains_mate_level_outlier", "contains_blunder")
    report, _ = generate_deterministic_report(blunder_prompt)
    assert "contains_blunder" in report
    assert "matový výkyv" not in report
    assert "zahrnuje blunder" in report


def test_training_recommendations_are_game_specific():
    report, _ = generate_deterministic_report(BASE)
    assert "ply 81 Kxh5" in report
    assert "Opakuj fázový breakdown" not in report
    assert "centipawn_loss >100" not in report
    assert "Repertoire: zkontroluj" not in report


def test_strengths_are_player_facts_not_pipeline_meta():
    report, _ = generate_deterministic_report(BASE)
    assert "Report postaven na Stockfish" not in report
    assert "Endgame/Opening ACPL lze porovnat" not in report
    assert "nelze prokázat konkrétní sílu hráče" in report


def test_clean_phase_is_reported_as_strength():
    prompt = BASE.replace(
        "endgame: ACPL 657.6, 4 chyb; opening: ACPL 50.1, 5 chyb",
        "endgame: ACPL 657.6, 4 chyb | čisté fáze: opening",
    )
    report, _ = generate_deterministic_report(prompt)
    assert "- Čisté fáze: opening" in report
    assert "nelze prokázat konkrétní sílu hráče" not in report


def test_no_blunder_is_a_strength():
    prompt = BASE.replace("2 blunderů", "0 blunderů")
    report, _ = generate_deterministic_report(prompt)
    assert "Bez blunderů v naměřených datech" in report
