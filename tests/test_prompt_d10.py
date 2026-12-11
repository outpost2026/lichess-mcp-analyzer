"""Narrative contract (2026-12-11): LLM is a language layer, not a data dump."""

from lichess_analyzer_mcp.services.narrative_validator import validate_narrative_format
from lichess_analyzer_mcp.services.prompt_builder import (
    PROMPT_TEMPLATES,
    build_narrative_fact_pack,
)


def test_template_1_forbids_technical_labels():
    prompt = PROMPT_TEMPLATES[1]
    assert "insufficient_evidence" not in prompt
    assert "[DATA] a [IM] oddělené" not in prompt
    assert "## Klíčový moment" in prompt
    assert "## Do další hry" in prompt


def test_fact_pack_omits_clock_unavailable_and_uses_opening_context():
    pack = build_narrative_fact_pack(
        {
            "result": "1-0",
            "color": "white",
            "opening": "Vienna Game",
            "time_control": "180+2",
            "acpl": 41.1,
            "accuracy_warning": "none",
            "clock_note": "",
        }
    )
    assert "clock_data_unavailable" not in pack
    assert "%clk" not in pack
    assert "Časová kontrola: 180+2" in pack
    assert "ACPL: 41.1" in pack


def test_format_validator_rejects_old_style_report():
    text = "[DATA] Základní info\nACPL 357,2 cp\nFEN: ...\ninsufficient_evidence"
    problems = validate_narrative_format(text)
    assert any(p.startswith("forbidden:") for p in problems)
    assert any(p.startswith("missing:") for p in problems)


def test_format_validator_accepts_contract_shape():
    text = (
        "## Co se stalo\nVýhru jsi dotáhl.\n\n"
        "## Klíčový moment\nRozhodla jedna chyba.\n\n"
        "## Co se povedlo\nStřední hra byla pevná.\n\n"
        "## Do další hry\nPřed braním figury se zastav."
    )
    assert validate_narrative_format(text) == []
