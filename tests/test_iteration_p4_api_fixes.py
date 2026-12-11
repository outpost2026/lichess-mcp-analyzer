"""Iteration 4: API-verified fixes (momentum semantics, anchor divergence)."""

from lichess_analyzer_mcp.services.ide_fallback import generate_deterministic_report
from lichess_analyzer_mcp.services.prompt_builder import PROMPT_TEMPLATES

BASE = """K DISPOZICI:
- Výsledek: 0-1, barva: black, zahájení: Test
- Celková ACPL: 300.0
- Accuracy warning: none
- Rank unavailable: 5 z flagů
- Anchor divergence: 2 z flagů
- Počet chyb: 2 blunderů, 1 chyb, 0 nepřesností
- Blundry (s detaily): ply 66 Rxh1+ (loss 9241cp, impact=winning_to_winning, mate_missed=3)
- Fázový breakdown: endgame: ACPL 510.0, 2 chyb
"""


def test_prompt_carries_anchor_divergence():
    # D48 disclosure stays in the deterministic JSON, not in the LLM narrative.
    assert "{fact_pack}" in PROMPT_TEMPLATES[1]
    assert "anchor_divergence" not in PROMPT_TEMPLATES[1]


def test_report_discloses_anchor_divergence():
    report, _ = generate_deterministic_report(BASE)
    assert "Best/engine rozpor: 2 flagů" in report
    assert "starší cache bez P0-3 alignment" in report


def test_report_stays_silent_when_no_divergence():
    report, _ = generate_deterministic_report(
        BASE.replace("Anchor divergence: 2", "Anchor divergence: 0")
    )
    assert "Best/engine rozpor" not in report
