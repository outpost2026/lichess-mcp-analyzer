from lichess_analyzer_mcp.services.narrative_v2 import (
    build_fact_pack_v2,
    build_prompt_v2,
    grounding_ready,
    specificity_score,
    validate_specificity,
)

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
OPP = [{"ply": 30, "san": "Bxf3", "cp_loss": 300, "win_prob_before": 0.60, "win_prob_after": 0.35}]

GOOD = (
    "## Co se stalo\nPartie byla vyrovnaná do 23. Qxb7.\n\n"
    "## Klíčový moment\nU 23. Qxb7 klesla šance z 60 % na 20 %, správně bylo Qd2.\n\n"
    "## Co se povedlo\nZačátek ve Vienna Game držel.\n\n"
    "## Do další hry\nKdyž bereš pěšce dámou, tak nejdřív zkontroluj únikové pole. "
    "Cvičení: 10 minut na nechráněné figury kolem 16. Nd5."
)


def test_fact_pack_has_concrete_anchors():
    pack = build_fact_pack_v2(META, MOVES, OPP)
    assert "23. Qxb7" in pack and "správně bylo Qd2" in pack
    assert "60 % → 20 %" in pack  # 5 % steps, no false precision
    assert "Opakovaný motiv chyb: nechráněná figura (2×)" in pack
    assert "Soupeřovy chyby, které hráč nevyužil" in pack


def test_fact_pack_has_no_cp_and_full_best_move_label():
    import re

    moves = [
        dict(
            MOVES[0],
            explanation=(
                "Hráno Qxb7; motor preferuje Qd2 (hodnocení -120 cp). "
                "Tah byl 6. v pořadí kandidátů. Ztráta 420 cp oproti nejlepšímu tahu. "
                "Pozice byla v šachu."
            ),
        ),
        dict(MOVES[1]),
    ]
    meta = dict(
        META,
        phase_stats={
            "opening": {"acpl": 20.0, "move_count": 10, "flagged": 1},
            "middlegame": {"acpl": 41.1, "move_count": 14, "flagged": 2},
        },
    )
    pack = build_fact_pack_v2(meta, moves)
    assert not re.search(r"(?<![a-z0-9])cp(?![a-z0-9])", pack.lower())
    assert "Hráč hraje za: bílý" in pack
    assert "Profil fází: zahájení (ACPL 20.0, tahů 10, chyb 1)" in pack
    assert "Flagované tahy celkem: 2" in pack
    assert "správně bylo Qd2" in pack
    assert "Pozice byla v šachu" in pack
    # Redundant / English boilerplate is not repeated in the pack.
    assert "v pořadí kandidátů" not in pack
    assert "Motiv: capture" not in pack
    # The model may attach the best move to its own move number; that is
    # grounded by the pack line, not an invented move.
    text = GOOD.replace("správně bylo Qd2", "správně bylo 23. Qd2")
    assert validate_specificity(text, pack) == []


def test_generic_text_fails_and_specific_passes():
    pack = build_fact_pack_v2(META, MOVES, OPP)
    generic = (
        "## Co se stalo\nCelkově hra byla vyrovnaná.\n## Klíčový moment\nJe důležité dávat pozor.\n"
        "## Co se povedlo\nDobré zahájení.\n## Do další hry\nPracuj na taktice."
    )
    probs = validate_specificity(generic, pack)
    assert "too_few_move_refs" in probs and "no_if_then_habit" in probs
    assert any(p.startswith("generic:") for p in probs)
    assert specificity_score(generic, pack)["snr"] == 0.0


def test_ungrounded_move_is_flagged():
    pack = build_fact_pack_v2(META, MOVES, OPP)
    probs = validate_specificity(GOOD.replace("23. Qxb7", "40. Rxh7"), pack)
    assert any(p.startswith("ungrounded_move:") for p in probs)


def test_no_swing_does_not_invent_turning_point():
    quiet = [
        {
            "ply": 10,
            "san": "Nf3",
            "classification": "inaccuracy",
            "cp_loss": 10,
            "phase": "opening",
            "win_prob_before": 0.52,
            "win_prob_after": 0.50,
        }
    ]
    pack = build_fact_pack_v2(META, quiet)
    assert "Zlomové tahy hráče" not in pack


def test_one_ref_pack_does_not_force_a_second_move():
    pack = build_fact_pack_v2(META, MOVES[:1])
    assert grounding_ready(pack, 2) is False
    assert grounding_ready(pack, 1) is True
    probs = validate_specificity(GOOD, pack)
    assert "too_few_move_refs" not in probs


def test_specificity_score_keeps_move_ref_as_one_sentence():
    pack = build_fact_pack_v2(META, MOVES, OPP)
    assert specificity_score("23. Qxb7 změnila hru.", pack)["sentences"] == 1


def test_prompt_v2_asks_for_margin_below_hard_limit():
    prompt = build_prompt_v2("- 23. Qxb7, šance 60 % → 20 %", 1600)
    assert "1480" in prompt
    assert "1600" not in prompt.split("LIMIT:", 1)[1]
