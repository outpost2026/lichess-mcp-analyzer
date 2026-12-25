"""I1/I4/I5: report-only Insight cards over compact 2.9."""

import json

from lichess_analyzer_mcp.services.insight_cards import (
    MIN_FLAG_OBSERVATIONS,
    build_insight_cards,
    render_compact_insight_section,
    render_insight_section,
)


def _compact() -> dict:
    return {
        "v": "2.9",
        "game": {
            "id": "test1234",
            "color": "white",
            "result": "1-0",
            "opening": "Test",
            "depth": 14,
        },
        "summary": {
            "src": "test",
            "acpl": 100.0,
            "acc": 85.0,
            "phases": {
                "opening": [40.0, 2],
                "middlegame": [300.0, 4],
                "endgame": [None, 0],
            },
        },
        "phase_method": "ply_segment",
        "flags": [
            {
                "ply": 9,
                "move": "d3",
                "class": "blunder",
                "cp": 338.0,
                "game_impact": "equal_to_losing",
            },
            {
                "ply": 23,
                "move": "Rxf6",
                "class": "blunder",
                "cp": 448.0,
                "game_impact": "winning_to_losing",
            },
            {
                "ply": 41,
                "move": "Nxd6+",
                "class": "blunder",
                "cp": 60.0,
                "game_impact": "winning_to_winning",
            },
            {
                "ply": 49,
                "move": "Qe4",
                "class": "mistake",
                "cp": 90.0,
                "game_impact": "winning_to_winning",
            },
            {
                "ply": 55,
                "move": "Kf2",
                "class": "inaccuracy",
                "cp": 20.0,
                "game_impact": "winning_to_winning",
            },
        ],
        "decisive_moves": [
            {"ply": 23, "move": "Rxf6", "cp": 448.0, "game_impact": "winning_to_losing"}
        ],
        "momentum_moves": [
            {"ply": 41, "move": "Nxd6+", "cp": 60.0, "game_impact": "winning_to_winning"}
        ],
        "piece_reads": {
            "23": [{"role": "queen", "sq": "h4"}],
            "41": [{"role": "knight", "sq": "d6"}],
            "49": [{"role": "queen", "sq": "e4"}],
        },
        "patterns": [],
        "patterns_meta": {},
        "confidence_dims": {},
        "pipeline": {},
        "precision": {"basis": "not_calibrated"},
    }


def test_n_is_honest_when_denominator_absent():
    insights = build_insight_cards(_compact())
    global_cards = {c["id"]: c for c in insights["cards"] if c["id"].startswith("global_")}
    assert global_cards["global_acpl"]["n"] is None
    assert global_cards["global_acpl"]["value"] == 100.0
    assert global_cards["global_acpl"]["sufficient"] is False
    assert {i["id"] for i in insights["insufficient"]} >= {"global_acpl", "global_accuracy"}


def test_global_n_uses_measured_moves():
    insights = build_insight_cards(_compact(), moves_analyzed=37)
    acpl = next(c for c in insights["cards"] if c["id"] == "global_acpl")
    assert acpl["n"] == 37
    assert acpl["sufficient"] is True
    assert acpl["direction"] == "info"  # no cohort baseline (D42)


def test_drill_down_uses_exact_ply_from_compact():
    insights = build_insight_cards(_compact(), moves_analyzed=37)
    decisive = next(c for c in insights["cards"] if c["id"] == "decisive_moves")
    momentum = next(c for c in insights["cards"] if c["id"] == "momentum_moves")
    assert decisive["example"] == {"ply": 23, "move": "Rxf6", "cp": 448.0, "scope": "exact"}
    assert momentum["example"]["move"] == "Nxd6+"


def test_phase_self_baseline_direction():
    insights = build_insight_cards(_compact(), moves_analyzed=37)
    phases = {c["id"]: c for c in insights["cards"] if c["dimension"] == "phase"}
    assert phases["phase_middlegame"]["direction"] == "issue"
    assert phases["phase_middlegame"]["value"] == 300.0
    assert phases["phase_opening"]["direction"] == "strength"
    assert phases["phase_middlegame"]["example"]["ply"] is None  # no fabricated phase ply
    assert "phase_endgame" not in phases  # 0 flags -> not published


def test_highlights_are_balanced_and_deduplicated():
    insights = build_insight_cards(_compact(), moves_analyzed=37)
    highlights = insights["highlights"]
    assert set(highlights) == {"strengths", "issues"}
    assert highlights["strengths"] and highlights["issues"]
    for side in highlights.values():
        dims = [c["dimension"] for c in side]
        assert len(dims) == len(set(dims))
        assert all(c["n"] is not None and c["n"] >= 1 for c in side)


def test_decisive_and_momentum_cards_read_flag_booleans_in_3_0():
    payload = _compact()
    payload.pop("decisive_moves", None)
    payload.pop("momentum_moves", None)
    payload["flags"][0]["decisive"] = True
    payload["flags"][2]["momentum"] = True
    payload["flags"][2]["mate_missed"] = 2
    insights = build_insight_cards(payload, moves_analyzed=37)
    decisive = next(c for c in insights["cards"] if c["id"] == "decisive_moves")
    momentum = next(c for c in insights["cards"] if c["id"] == "momentum_moves")
    assert decisive["value"] == 1.0
    assert decisive["label"] == "Decisive moves"
    assert momentum["value"] == 1.0
    assert momentum["label"] == "Missed mate swings"
    assert momentum["direction"] == "issue"


def test_quality_card_uses_compact_quality_profile():
    payload = _compact()
    payload["quality"] = {
        "player": {
            "total": 10,
            "best": 6,
            "good": 2,
            "inaccuracy": 1,
            "mistake": 1,
            "blunder": 0,
            "quality_share": 0.8,
            "source": "analysis.moves[].classification",
        }
    }
    insights = build_insight_cards(payload, moves_analyzed=37)
    card = next(c for c in insights["cards"] if c["id"] == "move_quality")
    assert card["value"] == 80.0
    assert card["unit"] == "%"
    assert card["n"] == 10
    assert card["n_basis"] == "measured moves (classification)"
    assert card["sufficient"] is True
    assert card["direction"] == "info"
    assert card["note"] == "6 best, 2 good"
    assert card["example"]["ply"] is None
    payload["quality"]["player"].update(
        {
            "total": 2,
            "best": 1,
            "good": 1,
            "inaccuracy": 0,
            "mistake": 0,
            "blunder": 0,
            "quality_share": 1.0,
        }
    )
    insights_small = build_insight_cards(payload, moves_analyzed=2)
    small = next(c for c in insights_small["cards"] if c["id"] == "move_quality")
    assert small["sufficient"] is False


def test_low_n_is_not_graded():
    payload = _compact()
    payload["flags"] = payload["flags"][:2]
    payload["decisive_moves"] = []
    payload["momentum_moves"] = []
    payload["piece_reads"] = {}
    payload["summary"]["phases"]["opening"] = [40.0, 1]
    payload["summary"]["phases"]["middlegame"] = [300.0, 1]
    insights = build_insight_cards(payload, moves_analyzed=2)
    assert insights["highlights"] == {"strengths": [], "issues": []}
    assert {i["id"] for i in insights["insufficient"]} >= {"global_acpl", "phase_middlegame"}
    assert MIN_FLAG_OBSERVATIONS == 3


def test_piece_focus_accepts_lean_3_0_reads_without_role():
    payload = _compact()
    payload["decisive_moves"] = []
    payload["momentum_moves"] = []
    payload["piece_reads"] = {"51": [{"sq": "d1", "pc": "Q", "th": "Qxg5", "semantic": "threat"}]}
    insights = build_insight_cards(payload, moves_analyzed=37)
    piece = next(c for c in insights["cards"] if c["id"] == "piece_focus")
    assert piece["value"] == "monster"
    assert piece["note"] == "monster"
    assert piece["example"] == {"ply": 51, "move": "Qxg5", "cp": None, "scope": "exact"}


def test_zero_decisive_is_a_strength_and_piece_keys_are_parsed():
    payload = _compact()
    payload["decisive_moves"] = []
    payload["momentum_moves"] = []
    payload["piece_reads"] = {"51": [{"role": "monster", "pc": "q", "th": "Qxg5"}]}
    insights = build_insight_cards(payload, moves_analyzed=37)
    decisive = next(c for c in insights["cards"] if c["id"] == "decisive_moves")
    assert decisive["label"] == "No decisive collapses"
    assert decisive["direction"] == "strength"
    assert not any(c["id"] == "momentum_moves" for c in insights["cards"])
    piece = next(c for c in insights["cards"] if c["id"] == "piece_focus")
    assert piece["value"] == "monster"
    assert piece["example"] == {"ply": 51, "move": "Qxg5", "cp": None, "scope": "exact"}


def test_missed_mate_swings_are_issues_not_strengths():
    payload = _compact()
    payload["momentum_moves"] = [
        {
            "ply": 66,
            "move": "Rxh1+",
            "cp": 9241.0,
            "mate_missed": 3,
            "game_impact": "winning_to_winning",
        }
    ]
    insights = build_insight_cards(payload, moves_analyzed=37)
    card = next(c for c in insights["cards"] if c["id"] == "momentum_moves")
    assert card["label"] == "Missed mate swings"
    assert card["direction"] == "issue"
    assert any(h["id"] == "momentum_moves" for h in insights["highlights"]["issues"])
    assert not any(h["id"] == "momentum_moves" for h in insights["highlights"]["strengths"])
    compact = render_compact_insight_section(insights)
    assert "Issue: Missed mate swings" in compact


def test_compact_3_0_publishes_own_denominator_and_phase_move_count():
    payload = _compact()
    payload["v"] = "3.0"
    payload["summary"]["moves_analyzed"] = 42
    payload["summary"]["phases"] = {
        "opening": [40.0, 2, 12],
        "middlegame": [300.0, 4, 18],
        "endgame": [None, 0, 0],
    }
    insights = build_insight_cards(payload)  # no moves_analyzed side-channel
    global_cards = {c["id"]: c for c in insights["cards"] if c["id"].startswith("global_")}
    assert global_cards["global_acpl"]["n"] == 42
    assert global_cards["global_acpl"]["sufficient"] is True
    phases = {c["id"]: c for c in insights["cards"] if c["dimension"] == "phase"}
    assert phases["phase_middlegame"]["n"] == 18
    assert phases["phase_middlegame"]["n_basis"] == "measured moves in phase"
    assert phases["phase_opening"]["n"] == 12
    assert "phase_endgame" not in phases


def test_deterministic_and_json_serializable():
    payload = _compact()
    first = build_insight_cards(payload, moves_analyzed=37)
    second = build_insight_cards(payload, moves_analyzed=37)
    assert first == second
    assert json.loads(json.dumps(first)) == first
    section = render_insight_section(first)
    assert "## Insight Cards" in section
    assert "Strengths" in section and "Issues" in section
    assert all(ord(ch) < 0x2000 for ch in section)  # no emoji / supplementary symbols
