"""AUD-P1-1/P1-2: deterministic report is built from structured facts, not prompt labels."""

from lichess_analyzer_mcp.services.ide_fallback import (
    generate_structured_report,
)

PHASES = {
    "opening": {"acpl": 84.6, "move_count": 10, "flagged": 6},
    "middlegame": {"acpl": 689.2, "move_count": 14, "flagged": 6},
    "endgame": {"acpl": None, "move_count": 0, "flagged": 0},
}


def _flag(
    *,
    ply=44,
    san="hxg6",
    classification="blunder",
    cp_loss=9117.0,
    game_impact="winning_to_winning",
    mate_missed=3,
    mate_via="Nf6+",
    best_move_san="Qxe1#",
    played_rank=None,
    phase="middlegame",
):
    return {
        "ply": ply,
        "san": san,
        "classification": classification,
        "cp_loss": cp_loss,
        "game_impact": game_impact,
        "mate_missed": mate_missed,
        "mate_via": mate_via,
        "best_move_san": best_move_san,
        "played_rank": played_rank,
        "phase": phase,
    }


def _data(**overrides):
    data = {
        "result": "0-1",
        "color": "black",
        "opening": "C20 Center Game",
        "time_control": "180+2",
        "acpl": 437.3,
        "accuracy_warning": "contains_mate_level_outlier",
        "phase_stats": PHASES,
        "flags": [_flag()],
        "clock_text": "ply 1 0:02:00 -> ply 50 0:01:00 (50 měřených plies)",
    }
    data.update(overrides)
    return data


def test_structured_report_uses_game_acpl_not_phase_acpl():
    report, _ = generate_structured_report(_data())
    assert "Hra 0-1, C20 Center Game, ACPL 437.3." in report
    # opening ACPL must appear only in the phase line, never in the headline
    headline = next(line for line in report.splitlines() if line.startswith("Hra "))
    assert "84.6" not in headline


def test_structured_report_with_blunder_never_claims_no_blunder_or_no_errors():
    report, _ = generate_structured_report(_data())
    assert "Žádný blunder" not in report
    assert (
        "Kritický moment: ply 44 hxg6 9117cp [winning_to_winning, mate missed: 3 via Nf6+]"
        in report
    )
    assert "Blunderů celkem: 1." in report
    assert "Konkrétní drill nelze odvodit" not in report
    assert "Fázový drill: middlegame: ACPL 689.2, 6 chyb" in report


def test_structured_report_clean_phase_is_not_called_weakest():
    phases = {
        "opening": {"acpl": 20.0, "move_count": 10, "flagged": 1},
        "middlegame": {"acpl": 5.0, "move_count": 12, "flagged": 0},
    }
    flags = [_flag(classification="inaccuracy", cp_loss=60.0, mate_missed=None, mate_via=None)]
    report, _ = generate_structured_report(_data(phase_stats=phases, flags=flags))
    weak_line = next(line for line in report.splitlines() if line.startswith("- Fázově nejslabší:"))
    assert "opening: ACPL 20.0, 1 chyb" in weak_line
    assert "middlegame" not in weak_line.split(" | ")[0]
    assert "čisté fáze: middlegame" in weak_line
    assert "- Čisté fáze: middlegame (0 chyb v datech)." in report


def test_structured_report_without_flags_is_honest_and_bounded():
    report, _ = generate_structured_report(
        _data(flags=[], phase_stats={"opening": {"acpl": 0.0, "move_count": 30, "flagged": 0}})
    )
    assert "Hra 0-1, C20 Center Game, ACPL 437.3." in report
    assert "- Žádný blunder — v naměřených datech nejsou žádné chyby." in report
    assert "- Žádná slabá fáze — všechny fáze bez chyb." in report
    assert "Žádné flagované tahy" in report
    assert len(report) < 1600


def test_structured_report_trims_trailing_dots_from_result_and_opening():
    report, _ = generate_structured_report(_data(result="0-1.", opening="Center Game."))
    assert "Hra 0-1, Center Game, ACPL 437.3." in report
    assert ".." not in report


def test_structured_report_warns_when_board_phase_differs_from_slice_phase():
    flag = _flag(phase="endgame")
    flag["board_phase"] = "middlegame"
    report, _ = generate_structured_report(_data(flags=[flag]))
    assert (
        "- Pozn.: fázové ACPL/flagged používají ply_segment; desková fáze se liší "
        "u 1 z 1 flagů (flags[].board_phase)." in report
    )


def test_structured_report_renders_capped_acpl_only_when_it_differs():
    report, _ = generate_structured_report(_data(acpl_capped=33.6, accuracy_capped=95.0))
    assert "ACPL s capem ±1000: 33.6; accuracy 95.0 %; raw ACPL 437.3." in report
    same, _ = generate_structured_report(_data(acpl_capped=437.3, accuracy_capped=95.0))
    assert "ACPL s capem" not in same


def test_structured_report_renders_abnormal_termination():
    report, _ = generate_structured_report(_data(termination="time_forfeit"))
    assert "Ukončení: time_forfeit — prohra na čas." in report
    normal_report, _ = generate_structured_report(_data(termination="normal"))
    assert "Ukončení:" not in normal_report


def test_structured_report_renders_quality_profile_and_positive_strength():
    quality = {
        "player": {
            "total": 10,
            "best": 6,
            "good": 2,
            "inaccuracy": 1,
            "mistake": 1,
            "blunder": 0,
            "quality_share": 0.8,
            "source": "analysis.moves[].classification",
        },
        "opponent": {
            "total": 8,
            "good": 6,
            "inaccuracy": 1,
            "mistake": 1,
            "blunder": 0,
            "quality_share": 0.75,
            "source": "derived_adjacent_player_evals",
        },
    }
    report, _ = generate_structured_report(_data(quality=quality))
    assert "## Kvalita tahů (distribuce klasifikací)" in report
    assert (
        "- Hráč: kvalitních 8 z 10 (80.0 %) — nejlepších 6, dobrých 2, "
        "nepřesností 1, chyb 1, hrubých chyb 0." in report
    )
    assert (
        "- Soupeř (odvozeno z okolních šancí, bez engine klasifikace): "
        "kvalitních 6 z 8 (75.0 %) — dobrých 6, nepřesností 1, chyb 1, hrubých chyb 0." in report
    )
    assert "- Kvalitní tahy hráče: 8 z 10 (80.0 %; nejlepších 6, dobrých 2)." in report
    assert "Z těchto dat nelze prokázat konkrétní sílu hráče" not in report


def test_structured_report_decisive_flag_without_blunder_is_not_praised():
    flag = _flag(
        classification="inaccuracy",
        cp_loss=75.0,
        game_impact="equal_to_losing",
        mate_missed=None,
        mate_via=None,
        best_move_san="Ne4",
    )
    report, _ = generate_structured_report(_data(flags=[flag], accuracy=87.5))
    assert "Rozhodující chyba: ply 44 hxg6 75cp [equal_to_losing]" in report
    assert "Bez cp-blunderu (cp_loss < 300), ale 1 rozhodující chyba; celkem 1 chyb" in report
    assert "Žádný blunder" not in report
    assert "Bez blunderů" not in report
    assert "Kvalitní tahy hráče" not in report  # fixture has no quality profile


def test_structured_report_token_log_is_deterministic_fallback():
    report, log = generate_structured_report(_data(), input_chars=400)
    assert log["provider"] == "Deterministic report"
    assert log["source"] == "deterministic"
    assert log["fallback"] is True
    assert log["degraded"] is True
    assert log["output_chars"] == len(report)
    assert log["estimated_input_tokens"] == 100


def test_structured_report_uses_capped_phase_acpl_for_mate_outlier():
    data = _data(
        phase_stats={
            "endgame": {"acpl": 1399.4, "move_count": 7, "flagged": 3},
        },
        phases_capped={"opening": None, "middlegame": None, "endgame": 114.0},
    )
    report, _ = generate_structured_report(data)
    assert "1399.4" not in report
    assert "Fázově nejslabší: endgame: ACPL 114.0, 3 chyb (fázové ACPL s capem ±1000)" in report
