from lichess_analyzer_mcp.services.narrative_v2 import (
    build_fact_pack_v2,
    build_prompt_v2,
    fact_pack_variant,
    grounding_ready,
    narrative_contract_identity,
    narrative_identity_hash,
    player_outcome,
    specificity_score,
    validate_outcome_claim,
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
    assert "Opakovaný motiv chyb" not in pack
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
    assert "Tahy s chybou celkem: 2" in pack
    assert "správně bylo Qd2" in pack
    assert "Pozice byla v šachu" in pack
    # Redundant / English boilerplate is not repeated in the pack.
    assert "v pořadí kandidátů" not in pack
    assert "Motiv: capture" not in pack
    # The model may attach the best move to its own move number; that is
    # grounded by the pack line, not an invented move.
    text = GOOD.replace("správně bylo Qd2", "správně bylo 23. Qd2")
    assert validate_specificity(text, pack) == []


def test_fact_pack_adds_decisive_move_piece_signal_and_pattern_caveat():
    quiet_decisive = {
        "ply": 33,
        "san": "Rc1",
        "classification": "inaccuracy",
        "cp_loss": 60,
        "phase": "middlegame",
        "win_prob_before": 0.42,
        "win_prob_after": 0.38,
        "best_move_san": "a4",
        "game_impact": "equal_to_losing",
    }
    meta = dict(
        META,
        piece_reads={
            "45": [
                {
                    "sq": "b7",
                    "pc": "q",
                    "role": "monster",
                    "th": "Qxb7",
                    "side": "black",
                    "target": "c6",
                    "victim": None,
                    "kind": "capture",
                    "semantic": "threat",
                }
            ]
        },
        pattern_coverage={"flagged": 3, "matched": 1},
    )
    pack = build_fact_pack_v2(meta, [*MOVES, quiet_decisive])
    assert "Rozhodující tah: 17. Rc1, z vyrovnané do horší, správně bylo a4" in pack
    assert "Možná hrozba z pozice před 23. Qxb7: Qxb7 z pole b7 (neodehraná hra)." in pack
    assert "Motorová varianta" not in pack
    assert "Motorová varianta po 23. Qxb7" not in pack
    assert "Vzorce z jedné partie jsou jen vodítko: 1 z 3 tahů mělo pojmenovaný vzorec." in pack
    assert validate_specificity(GOOD, pack) == []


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


def test_fact_pack_states_outcome_explicitly_for_black_win():
    pack = build_fact_pack_v2(dict(META, result="0-1", color="black"), MOVES)
    assert "Výsledek pro hráče: výhra" in pack
    assert "černý partii vyhrál" in pack
    pack_loss = build_fact_pack_v2(dict(META, result="1-0", color="black"), MOVES)
    assert "Výsledek pro hráče: prohra" in pack_loss
    pack_draw = build_fact_pack_v2(dict(META, result="1/2-1/2", color="white"), MOVES)
    assert "Výsledek pro hráče: remíza" in pack_draw
    assert player_outcome("0-1", "black") == "win"
    assert player_outcome("0-1", "white") == "loss"


def test_rich_fact_pack_adds_grounded_pv_lines():
    moves = [
        dict(
            MOVES[0],
            engine_lines=[{"rank": 1, "san": "Qd2", "pv": ["Qd2", "Nf3", "Qd6"]}],
            pv_played=["Nf3", "Qe4"],
            pv_played_unavailable=None,
        )
    ]
    base = build_fact_pack_v2(META, moves)
    rich = build_fact_pack_v2(META, moves, include_pv=True)
    assert "Pokračování nejlepšího tahu" not in base
    assert "Pokračování nejlepšího tahu: 23. Qd2 23... Nf3 24. Qd6" in rich
    assert "Po zahrání: 23... Nf3 24. Qe4" in rich


def test_narrative_contract_identity_tracks_steps_and_variant():
    base = narrative_contract_identity(use_v2=True, variant="base")
    rich = narrative_contract_identity(use_v2=True, variant="rich")
    legacy = narrative_contract_identity(use_v2=False)
    assert base["contract"] == "v2"
    assert rich["contract"] == "v2"
    for key in (
        "contract",
        "prompt_version",
        "prompt_hash",
        "fact_pack_version",
        "validator_version",
    ):
        assert base[key] == rich[key]
    assert base["fact_pack_variant"] == "base"
    assert rich["fact_pack_variant"] == "rich"
    assert base["fact_pack_hash"] != rich["fact_pack_hash"]
    assert legacy["contract"] == "v1"
    assert narrative_identity_hash(base) == narrative_identity_hash(dict(base))
    assert narrative_identity_hash(base) != narrative_identity_hash(rich)
    assert fact_pack_variant({"NARRATIVE_FACT_VARIANT": "rich"}) == "rich"
    assert fact_pack_variant({"NARRATIVE_FACT_VARIANT": "pj"}) == "base"
    assert fact_pack_variant({}) == "base"


def test_quality_gate_catches_boilerplate_terminology_and_logging():
    from lichess_analyzer_mcp.services.narrative_v2 import narrative_quality_violations

    bad = (
        "Větev 23... Nf3 má materiál na horizontu 0.0; na konci je bez matu i šachu. "
        "Otevřený soubor je silný. Po hře spočítej, kolikrát jsi to zahrál."
    )
    problems = narrative_quality_violations(bad)
    assert "boilerplate:materiál na horizontu" in problems
    assert "boilerplate:bez matu i šachu" in problems
    assert "boilerplate:otevřený soubor" in problems
    assert "self_logging:po hře spočítej" in problems
    pack = build_fact_pack_v2(META, MOVES, OPP)
    assert any(p.startswith("boilerplate:") for p in validate_specificity(bad + "\n" + GOOD, pack))
    assert narrative_quality_violations(GOOD) == []
    legalistic = (
        "Výsledek pro hráče je VÝHRA. Varianta zůstává hypotézou; to je kontext, "
        "ne kauzální diagnóza. Je to hypotetická větev, ne odehraná hra."
    )
    legal = narrative_quality_violations(legalistic)
    assert "boilerplate:uppercase_result:VÝHRA" in legal
    assert "boilerplate:zůstává hypotézou" in legal
    assert "jargon:hypoteza" in legal
    assert "boilerplate:to je kontext, ne kauzální diagnóza" in legal
    assert "boilerplate:hypotetická větev, ne odehraná hra" in legal
    jargon = "Bílý soubor byl silný; flagované tahy ukázaly cestu. Kontrola: ověř to."
    jp = narrative_quality_violations(jargon)
    assert "jargon:soubor" in jp
    assert "jargon:flagovany" in jp
    assert "self_logging:kontrola:" in jp


def test_habit_generality_rejects_concrete_coordinates_in_kdyz_tak():
    pack = build_fact_pack_v2(META, MOVES, OPP)
    specific = GOOD.replace(
        "Když bereš pěšce dámou, tak nejdřív zkontroluj únikové pole.",
        "Když soupeřova dáma vstoupí na e4, tak zkontroluj Re1 nebo Nd2.",
    )
    assert "habit_too_specific" in validate_specificity(specific, pack)
    general = GOOD.replace(
        "Když bereš pěšce dámou, tak nejdřív zkontroluj únikové pole.",
        "Když soupeř brzy vytáhne dámu do centra, tak zkontroluj, čím ji můžeš napadnout.",
    )
    assert "habit_too_specific" not in validate_specificity(general, pack)


def test_generic_filler_only_flagged_without_grounded_anchor():
    from lichess_analyzer_mcp.services.narrative_v2 import generic_phrase_violations

    pack = "Výsledek: 0-1. 23. Qxb7, správně bylo Qd2. 25 nejlepších tahů, 65.5 %."
    assert generic_phrase_violations("Celkově jsi měl 25 nejlepších tahů a 65.5 %.", pack) == []
    assert generic_phrase_violations("Celkově to bylo lepší.", pack) == ["generic:celkově"]


def test_epistemic_disclaimer_is_boilerplate():
    from lichess_analyzer_mcp.services.narrative_v2 import narrative_quality_violations

    bad = (
        "## Co se stalo\nPřesný mechanismus tohoto poklesu fakta nepopisují. "
        "Hlubší fakta neuvádějí pojmenovaný motiv."
    )
    assert "boilerplate:epistemic_disclaimer" in narrative_quality_violations(bad)


def test_outcome_black_win_accepts_natural_win_sentence():
    assert (
        validate_outcome_claim("## Co se stalo\nPartii jsi vyhrál jako černý.", "0-1", "black")
        == []
    )
    assert validate_outcome_claim(
        "## Co se stalo\nPartii jsi prohrál jako černý.", "0-1", "black"
    ) == ["outcome_mismatch:expected_win"]


def test_prompts_are_coach_language_without_logging_chore():
    from lichess_analyzer_mcp.services.narrative_v2 import (
        NARRATIVE_DEEP_SYSTEM_PROMPT,
        NARRATIVE_SYSTEM_PROMPT_V2,
    )

    for prompt in (NARRATIVE_SYSTEM_PROMPT_V2, NARRATIVE_DEEP_SYSTEM_PROMPT):
        assert "technické" in prompt.lower()
        assert "žádné" in prompt.lower()
        assert "Cvičení (10 minut)" in prompt
        assert "Styl vyprávění" in prompt
        assert "kauzální oblouk" in prompt
        assert "a potom" in prompt
        assert "Nejpevnější" in prompt
        assert "omluvné" in prompt
    assert "Lichess" in NARRATIVE_DEEP_SYSTEM_PROMPT
    assert "Kontrola: …" not in NARRATIVE_DEEP_SYSTEM_PROMPT
    assert "zapiš" not in NARRATIVE_DEEP_SYSTEM_PROMPT.lower()
    assert "materiál na horizontu" not in NARRATIVE_DEEP_SYSTEM_PROMPT.lower()
    assert "hypotéza" not in NARRATIVE_SYSTEM_PROMPT_V2.lower()
    assert "hypotéza" not in NARRATIVE_DEEP_SYSTEM_PROMPT.lower()
    assert "soubor" not in NARRATIVE_SYSTEM_PROMPT_V2.lower()
    assert "soubor" not in NARRATIVE_DEEP_SYSTEM_PROMPT.lower()


def test_outcome_inversion_guard_catches_ftwmk_issue():
    wrong = (
        "## Co se stalo\nProhráls jako černý v Falkbeerově protigambitu.\n\n"
        "## Klíčový moment\nSprávně bylo Qc6+.\n\n## Co se povedlo\nNic.\n\n"
        "## Do další hry\nKdyž ..., tak ...."
    )
    assert validate_outcome_claim(wrong, "0-1", "black") == ["outcome_mismatch:expected_win"]
    right = wrong.replace("Prohráls jako černý", "Vyhráls jako černý")
    assert validate_outcome_claim(right, "0-1", "black") == []
    assert validate_outcome_claim(right, "1-0", "black") == ["outcome_mismatch:expected_loss"]
    assert validate_outcome_claim("## Co se stalo\nProhráls.\n", "1-0", "black") == []
    assert validate_outcome_claim("## Co se stalo\nProhráls.\n", "0-1", "white") == []


def test_narrative_v2_kill_switch_helper_defaults_on():
    from lichess_analyzer_mcp.services.narrative_v2 import narrative_v2_enabled

    assert narrative_v2_enabled({}) is True
    assert narrative_v2_enabled({"NARRATIVE_V2": ""}) is True
    assert narrative_v2_enabled({"NARRATIVE_V2": "0"}) is False
    assert narrative_v2_enabled({"NARRATIVE_V2": "off"}) is True


def test_decisive_best_move_with_move_number_is_grounded():
    quiet_decisive = {
        "ply": 33,
        "san": "Rc1",
        "classification": "inaccuracy",
        "cp_loss": 60,
        "phase": "middlegame",
        "win_prob_before": 0.42,
        "win_prob_after": 0.38,
        "best_move_san": "a4",
        "game_impact": "equal_to_losing",
    }
    pack = build_fact_pack_v2(META, [*MOVES, quiet_decisive])
    text = (
        "## Co se stalo\nHra 0-1.\n\n"
        "## Klíčový moment\n17. Rc1 byla chyba, správně bylo 17. a4; 23. Qxb7 také.\n\n"
        "## Co se povedlo\nNic.\n\n"
        "## Do další hry\nKdyž přijde tichý tah, tak zkontroluj hrozby."
    )
    probs = validate_specificity(text, pack)
    assert not any(p.startswith("ungrounded_move:") for p in probs), probs


def test_number_grounding_is_token_bounded():
    pack = "- 23. Qxb7, ACPL 10.7"
    base = (
        "## Co se stalo\nŠance {num} %.\n\n"
        "## Klíčový moment\n23. Qxb7 byla chyba.\n\n"
        "## Co se povedlo\nNic.\n\n"
        "## Do další hry\nKdyž přijde tichý tah, tak zkontroluj hrozby."
    )
    bad = validate_specificity(base.format(num="10"), pack)
    assert "ungrounded_number:10" in bad, bad
    ok = validate_specificity(base.format(num="10.7"), pack)
    assert not any(p.startswith("ungrounded_number:") for p in ok), ok


def test_outcome_inversion_outside_co_se_stalo_is_caught():
    text = (
        "## Co se stalo\nHra 1-0.\n\n"
        "## Klíčový moment\nProhrál jsi v lepší pozici.\n\n"
        "## Co se povedlo\nNic.\n\n"
        "## Do další hry\nKdyž ..., tak ...."
    )
    assert validate_outcome_claim(text, "1-0", "white") == ["outcome_mismatch:expected_win"]


def test_deep_prompt_builder_asks_for_3200_with_soft_margin_and_blueprint_rules():
    from lichess_analyzer_mcp.services.narrative_v2 import (
        DEEP_HEADINGS,
        NARRATIVE_DEEP_CHAR_LIMIT,
        NARRATIVE_DEEP_SYSTEM_PROMPT,
        build_prompt_deep,
    )

    assert NARRATIVE_DEEP_CHAR_LIMIT == 3200
    prompt = build_prompt_deep("FAKTA", 3200)
    assert "LIMIT: nejvýše 3000 znaků." in prompt
    assert "FAKTA" in prompt
    assert prompt.startswith("Napiš hlubší trenérský rozbor")
    for heading in DEEP_HEADINGS:
        assert heading in NARRATIVE_DEEP_SYSTEM_PROMPT
    assert "Varianty popisuj jako možné pokračování" in NARRATIVE_DEEP_SYSTEM_PROMPT
    assert "Historie hráče" in NARRATIVE_DEEP_SYSTEM_PROMPT
    assert "tykej mu" in NARRATIVE_DEEP_SYSTEM_PROMPT
    assert "Cvičení (10 minut)" in NARRATIVE_DEEP_SYSTEM_PROMPT
    assert "příběhové beaty" in NARRATIVE_DEEP_SYSTEM_PROMPT


def test_deep_headings_and_habit_validators():
    from lichess_analyzer_mcp.services.narrative_v2 import DEEP_HEADINGS
    from lichess_analyzer_mcp.services.narrative_validator import validate_narrative_format

    pack = (
        "Výsledek pro hráče: PROHRA (bílý partii prohrál). "
        "23. Qxb7, správně bylo 23. Qd2. 31. Nd5, správně bylo 31. Bg5."
    )
    deep_text = (
        "## Hlavní diagnóza\nProhráls jako bílý.\n\n"
        "## Kritické momenty\n23. Qxb7, správně bylo 23. Qd2. "
        "31. Nd5, správně bylo 31. Bg5.\n\n"
        "## Mechanismus a historie\nMotiv rozhodl střední hru.\n\n"
        "## Co fungovalo\nNic.\n\n"
        "## Plán na další hry\nKdyž přijde šance, tak zkontroluj taktiku."
    )
    assert validate_narrative_format(deep_text, 3200, headings=DEEP_HEADINGS) == []
    assert any(v.startswith("missing:") for v in validate_narrative_format(deep_text, 3200))
    assert any(
        "too_long" in v for v in validate_narrative_format(deep_text, 50, headings=DEEP_HEADINGS)
    )
    assert (
        validate_specificity(
            deep_text,
            pack,
            headings=DEEP_HEADINGS,
            habit_heading="## Plán na další hry",
            min_move_refs=3,
        )
        == []
    )
    no_habit = deep_text.replace(
        "Když přijde šance, tak zkontroluj taktiku.", "Zkontroluj taktiku."
    )
    assert "no_if_then_habit" in validate_specificity(
        no_habit,
        pack,
        headings=DEEP_HEADINGS,
        habit_heading="## Plán na další hry",
        min_move_refs=3,
    )


def test_contract_identity_changes_when_pipeline_source_hash_changes(monkeypatch):
    from lichess_analyzer_mcp.services import narrative_v2 as nv2

    base = nv2.narrative_contract_identity(use_v2=True, variant="base")
    monkeypatch.setattr(nv2, "_contract_source_hash", lambda: "0" * 16)
    changed = nv2.narrative_contract_identity(use_v2=True, variant="base")
    assert base["fact_pack_hash"] != changed["fact_pack_hash"]
    assert base["validator_version"] == changed["validator_version"]


def test_unknown_result_blocks_outcome_assertions_but_not_material_claims():
    assert validate_outcome_claim("## Co se stalo\nPartii jsi vyhrál.", "*", "white") == [
        "outcome_unknown:result_not_known"
    ]
    assert validate_outcome_claim("## Co se stalo\nPartii jsi prohrál.", "*", "white") == [
        "outcome_unknown:result_not_known"
    ]
    assert validate_outcome_claim("## Co se stalo\nRemizoval jsi.", "*", "white") == [
        "outcome_unknown:result_not_known"
    ]
    assert validate_outcome_claim("## Co se stalo\nVyhrál jsi věž.", "*", "white") == []
    assert validate_outcome_claim("## Co se stalo\nPartii jsi vyhrál.", "1-0", "white") == []
