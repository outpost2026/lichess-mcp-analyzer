"""Iteration 1 (P0): prompt/report field honesty, clock cache fallback, I1 visibility."""

from lichess_analyzer_mcp.services import game_analyzer, ide_fallback, prompt_builder
from lichess_analyzer_mcp.services.insight_cards import fit_short_section

PGN_WITH_CLOCK = """[TimeControl "600+0"]

1. e4 e5 {[%clk 0:09:55]} 2. Nf3 {[%clk 0:09:50]} Nc6 {[%clk 0:09:45]} *"""


def test_prompt_does_not_reference_unpublished_win_prob():
    template = prompt_builder.PROMPT_TEMPLATES[1]
    assert "win_prob_delta" not in template
    assert "{fact_pack}" in template and "## Klíčový moment" in template


def test_deterministic_report_does_not_reference_unpublished_win_prob():
    prompt = (
        "Výsledek: 1-0\nZahájení: Test Opening\nACPL: 120.0\n"
        "Počet chyb: 1 blunder\n- Blundry: ply 9 d3 338cp\n"
    )
    report, _ = ide_fallback.generate_ide_report(prompt)
    assert "win_prob_delta" not in report
    assert "game_impact" in report


def test_clock_data_for_game_reads_clock_aware_cache(tmp_path, monkeypatch):
    game_cache = tmp_path / "game_cache"
    pgn_cache = tmp_path / "pgn_cache"
    pgn_cache.mkdir()
    (pgn_cache / "testgame.clocks.pgn").write_text(PGN_WITH_CLOCK, encoding="utf-8")
    monkeypatch.setattr(game_analyzer, "CACHE_DIR", str(game_cache))

    got = game_analyzer.clock_data_for_game("testgame")
    assert got["status"] == "ok"
    assert got["plies"][2] == "0:09:55"
    assert got["plies"][3] == "0:09:50"


def test_clock_data_for_game_is_honest_when_no_pgn(tmp_path, monkeypatch):
    monkeypatch.setattr(game_analyzer, "CACHE_DIR", str(tmp_path / "game_cache"))
    assert game_analyzer.clock_data_for_game("missing") == {"status": "clock_data_unavailable"}


def test_fit_short_section_attaches_within_budget():
    base = "## Summary\nA sentence. Another sentence.\n\n## Details\nMore text here."
    short = "### Insight cards\n- Issue: Decisive moves (n=5)."
    fitted = fit_short_section(base, short, 200)
    assert fitted is not None
    assert fitted.endswith("- Issue: Decisive moves (n=5).")
    assert len(fitted) <= 200


def test_fit_short_section_clips_at_boundary_and_never_breaks_structure():
    base = ("A" * 90 + ". ") * 4
    short = "### Insight cards\n- Issue: Decisive moves (n=5)."
    fitted = fit_short_section(base, short, 240)
    assert fitted is not None
    assert len(fitted) <= 240
    assert fitted.endswith(".")
    assert "### Insight cards" in fitted


def test_fit_short_section_refuses_when_no_safe_boundary():
    assert fit_short_section("x" * 500, "### Insight\n- n=1.", 80) is None
