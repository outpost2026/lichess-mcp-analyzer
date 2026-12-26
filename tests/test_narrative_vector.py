"""Deterministic narrative fact vector: provenance, content hash, rendering."""

from __future__ import annotations

from lichess_analyzer_mcp.services.narrative_v2 import build_fact_pack_v2
from lichess_analyzer_mcp.services.narrative_vector import (
    FACT_STATUSES,
    build_narrative_vector_from_report,
    build_narrative_vector_v2,
    build_positive_profile,
    narrative_vector_hash,
    render_fact_pack_v2,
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
        "engine_lines": [{"rank": 1, "san": "Qd2", "pv": ["Qd2", "Nf3", "Qd6"]}],
        "pv_played": ["Nf3", "Qe4"],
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


def _by_id(vector):
    return {fact["id"]: fact for fact in vector["facts"]}


def _deep_facts_sample():
    return {
        "version": "1.0",
        "flags": {
            "45": {
                "ply": 45,
                "san": "Qxb7",
                "snapshot": {
                    "material_balance_mover_cp": -300,
                    "pawn_structure_tags": ["isolated_pawn", "passed_pawn"],
                    "king_in_center": False,
                },
                "pv_horizon": {
                    "best": {
                        "available": True,
                        "line": ["Qd2", "Nf3"],
                        "horizon_plies": 2,
                        "material_delta_mover_cp": -300,
                        "material_balance_mover_cp": -300,
                        "terminal": "none",
                        "partial": False,
                        "reason": None,
                    },
                    "played": {
                        "available": False,
                        "reason": "no_played_pv",
                        "line": [],
                        "horizon_plies": 0,
                        "material_delta_mover_cp": None,
                        "terminal": None,
                    },
                },
            }
        },
    }


def test_compact_vector_without_deep_facts_is_unchanged_and_has_no_deep_key():
    compact = build_narrative_vector_v2(META, MOVES)
    assert "deep_fact_version" not in compact
    assert not any(fact["id"].startswith("deep.") for fact in compact["facts"])
    assert compact["hash"] == narrative_vector_hash(compact)

    with_deep = build_narrative_vector_v2(
        META,
        MOVES,
        deep_facts=_deep_facts_sample(),
        deep_fact_version="1.0",
    )
    assert with_deep["deep_fact_version"] == "1.0"
    assert with_deep["hash"] != compact["hash"]
    changed_version = build_narrative_vector_v2(
        META,
        MOVES,
        deep_facts=_deep_facts_sample(),
        deep_fact_version="1.1",
    )
    assert changed_version["hash"] != with_deep["hash"]


def test_deep_facts_add_atomic_entries_gaps_and_render_are_grounded():
    vector = build_narrative_vector_v2(
        META,
        MOVES,
        deep_facts=_deep_facts_sample(),
        deep_fact_version="1.0",
    )
    facts = _by_id(vector)
    assert facts["deep.45.move_label"]["value"] == "23. Qxb7"
    assert facts["deep.45.material_balance_mover_pawns"]["value"] == -3.0
    assert facts["deep.45.pawn_structure_labels"]["value"] == ("izolovaný pěšec, volný pěšec")
    assert facts["deep.45.best_horizon_line"]["value"] == "23. Qd2 23... Nf3"
    assert facts["deep.45.best_material_delta_mover_pawns"]["value"] == -3.0
    assert facts["deep.45.best_terminal"]["value"] == "none"
    assert facts["deep.45.best_terminal_label"]["value"] == "bez matu i šachu na konci větve"
    assert "deep.45.played_horizon_line" not in facts
    assert any(
        gap["id"] == "deep.45.played_horizon_unavailable" and gap["reason"] == "no_played_pv"
        for gap in vector["gaps"]
    )
    # Every fact keeps unique ids and declared sources/statuses (same contract
    # as compact facts; deep facts are derived, never raw engine tokens).
    ids = [fact["id"] for fact in vector["facts"]]
    assert len(ids) == len(set(ids))
    for fact in vector["facts"]:
        if fact["kind"].startswith("deep_"):
            assert fact["status"] == "derived"
            assert fact["source"].startswith("deep_facts.") or fact["source"].startswith("derived:")

    pack = render_fact_pack_v2(vector)
    assert "Hlubší ověřená fakta k vybraným tahům" in pack
    assert "materiálová bilance hráče: -3.0 pěšců" in pack
    assert "pěšcová struktura: izolovaný pěšec, volný pěšec" in pack
    assert "lepší varianta: 23. Qd2 23... Nf3" in pack
    assert "materiál na konci varianty pro hráče: -3.0 pěšců" in pack
    assert "materiál na horizontu" not in pack
    assert "bez matu i šachu" not in pack
    assert "Po zahrání" not in pack


def test_repertoire_match_facts_and_renderer_context():
    match = {
        "id": "kings_gambit",
        "name_cs": "Královský gambit",
        "gambit_ply": 3,
        "matched_by": "uci_prefix",
        "strategic_idea_cs": "Rychlé otevření f-sloupce a tlak na f7.",
        "key_squares": ["f7", "e5"],
        "typical_motifs": ["open_f_file"],
        "common_pitfall_cs": "Předčasný postup pěšců bez vývinu.",
    }
    vector = build_narrative_vector_v2(META, MOVES, repertoire_match=match)
    facts = _by_id(vector)
    assert facts["repertoire.id"]["value"] == "kings_gambit"
    assert facts["repertoire.name_cs"]["value"] == "Královský gambit"
    assert facts["repertoire.gambit_ply"]["value"] == 3
    assert facts["repertoire.matched_by"]["value"] == "uci_prefix"
    assert facts["repertoire.key_squares_text"]["value"] == "f7, e5"
    pack = render_fact_pack_v2(vector)
    assert (
        "Repertoár (teorie zahájení z knihovny gambitů; kontext, ne omluva jiných chyb): Královský gambit"
        in pack
    )
    assert "gambitový tah na tahu 3 je kniha, ne chyba" in pack
    assert "Strategická myšlenka: Rychlé otevření f-sloupce a tlak na f7." in pack
    assert "Klíčová pole: f7, e5." in pack
    assert "Častá past: Předčasný postup pěšců bez vývinu." in pack
    assert "repertoire" not in build_narrative_vector_v2(META, MOVES)


def test_deep_history_facts_render_and_unavailable_history_is_a_gap():
    deep = _deep_facts_sample()
    deep["history"] = {
        "used": True,
        "available": True,
        "prior_games": 42,
        "excluded_ambiguous_games": 19,
        "same_detector_only": True,
        "patterns": [
            {
                "pattern_id": "T",
                "pattern_name": "tactical_shaped_move_error",
                "severity": "medium",
                "prior_games": 12,
                "min_n_met": True,
                "dominant_phase": "middlegame",
                "last_seen_date": "2026-12-20",
                "detector_versions": ["DBCL-1"],
            },
            {
                "pattern_id": "U",
                "pattern_name": "unseen_threat",
                "severity": "high",
                "prior_games": 7,
                "min_n_met": True,
                "dominant_phase": "endgame",
                "last_seen_date": "2026-12-19",
                "detector_versions": ["DBCL-1"],
            },
        ],
    }
    vector = build_narrative_vector_v2(META, MOVES, deep_facts=deep, deep_fact_version="1.1")
    facts = _by_id(vector)
    assert facts["deep.history.prior_games"]["value"] == 42
    assert (
        facts["deep.history.T.pattern_label"]["value"]
        == "takticky vypadající tah se skrytou chybou"
    )
    assert facts["deep.history.T.prior_games"]["value"] == 12
    assert facts["deep.history.T.dominant_phase_label"]["value"] == "střední hra"
    assert facts["deep.history.U.prior_games"]["value"] == 7
    assert facts["deep.history.U.dominant_phase_label"]["value"] == "koncovka"
    pack = render_fact_pack_v2(vector)
    assert "Historie hráče (jen pozorování z předchozích her):" in pack
    assert (
        "vzorec takticky vypadající tah se skrytou chybou; počet předchozích her se vzorcem: 12; nejčastěji ve fázi střední hra"
        in pack
    )
    assert "Hlubší ověřená fakta k vybraným tahům" in pack

    unavailable = _deep_facts_sample()
    unavailable["history"] = {"used": True, "available": False, "prior_games": 0, "patterns": []}
    vec2 = build_narrative_vector_v2(META, MOVES, deep_facts=unavailable)
    assert any(
        gap["id"] == "deep.history.unavailable" and gap["reason"] == "no_prior_valid_history"
        for gap in vec2["gaps"]
    )
    assert "Historie hráče (jen pozorování" not in render_fact_pack_v2(vec2)


def test_vector_is_atomic_with_source_and_status():
    vector = build_narrative_vector_v2(META, MOVES)
    assert vector["schema"] == "narrative_fact_vector"
    assert vector["version"] == "0.4"
    facts = vector["facts"]
    assert facts
    ids = [fact["id"] for fact in facts]
    assert len(ids) == len(set(ids))
    for fact in facts:
        assert fact["id"] == f"{fact['entity']}.{fact['claim']}"
        assert fact["kind"]
        assert fact["source"]
        assert fact["status"] in FACT_STATUSES
        assert "value" in fact
    assert vector["hash"] == narrative_vector_hash(vector)


def test_content_hash_tracks_facts_not_insertion_order_or_hash_field():
    first = build_narrative_vector_v2(META, MOVES)
    second = build_narrative_vector_v2(META, MOVES)
    assert first["hash"] == second["hash"]
    reordered = {
        **first,
        "facts": list(reversed(first["facts"])),
        "gaps": list(reversed(first["gaps"])),
    }
    assert narrative_vector_hash(reordered) == first["hash"]

    changed_meta = {**META, "acpl": 42.0}
    changed = build_narrative_vector_v2(changed_meta, MOVES)
    assert changed["hash"] != first["hash"]


def test_rendered_pack_is_projection_of_the_vector():
    vector = build_narrative_vector_v2(META, MOVES)
    pack = render_fact_pack_v2(vector)
    assert pack == build_fact_pack_v2(META, MOVES)
    assert "23. Qxb7" in pack
    assert "Výsledek pro hráče: prohra (bílý partii prohrál)." in pack
    assert "správně bylo Qd2" in pack
    assert "Opakovaný motiv chyb" not in pack
    assert "motiv: nechráněná figura" not in pack


def test_outcome_is_explicit_for_black_win_and_gaps_are_separate():
    moves = [dict(MOVES[0], pv_played=[], pv_played_unavailable="no_continuation")]
    vector = build_narrative_vector_v2(
        dict(META, result="0-1", color="black"), moves, include_pv=False
    )
    facts = _by_id(vector)
    assert facts["game.player_result"]["value"] == "VÝHRA"
    assert facts["game.player_result"]["status"] == "derived"
    assert facts["game.player_result_detail"]["value"] == "černý partii vyhrál"
    assert facts["game.result"]["value"] == "0-1"
    assert any(gap["id"] == "turning.45.played_pv_unavailable" for gap in vector["gaps"])
    assert "turning.45.engine_lines_pv" not in facts


def test_rich_variant_adds_pv_facts_with_branch_sources():
    vector = build_narrative_vector_v2(META, MOVES, include_pv=True)
    facts = _by_id(vector)
    assert facts["turning.45.engine_lines_pv"]["value"] == "23. Qd2 23... Nf3 24. Qd6"
    assert facts["turning.45.engine_lines_pv"]["source"].endswith("engine_lines[0].pv")
    assert facts["turning.45.played_pv"]["value"] == "23... Nf3 24. Qe4"
    assert facts["turning.45.played_pv"]["source"].endswith("pv_played")
    assert facts["turning.45.played_pv"]["status"] == "derived"
    assert "Pokračování nejlepšího tahu: 23. Qd2 23... Nf3 24. Qd6" in render_fact_pack_v2(vector)


def test_no_measured_swing_does_not_create_a_turning_fact():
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
    vector = build_narrative_vector_v2(META, quiet)
    assert not any(fact["entity"].startswith("turning.") for fact in vector["facts"])
    assert "Zlomové tahy hráče" not in render_fact_pack_v2(vector)


def test_positive_profile_lists_move_quality_and_clean_phases():
    profile = build_positive_profile(
        [
            {"classification": "best"},
            {"classification": "best"},
            {"classification": "good"},
            {"classification": "inaccuracy"},
            {"classification": "blunder"},
            {"classification": None},
        ]
    )
    assert profile == {
        "total": 5,
        "best": 2,
        "good": 1,
        "inaccuracy": 1,
        "mistake": 0,
        "blunder": 1,
    }
    assert build_positive_profile([{"classification": None}]) is None
    meta = dict(
        META,
        positive_profile=profile,
        phase_stats={
            "opening": {"acpl": 20.0, "move_count": 10, "flagged": 0},
            "middlegame": {"acpl": 41.1, "move_count": 14, "flagged": 2},
        },
    )
    vector = build_narrative_vector_v2(meta, MOVES)
    facts = _by_id(vector)
    assert facts["positive.total"]["source"] == "analysis.moves[].classification"
    assert facts["positive.best"]["value"] == 2
    assert facts["positive.blunder"]["status"] == "derived"
    pack = render_fact_pack_v2(vector)
    assert "Fáze bez zaznamenané chyby: zahájení." in pack
    assert "Tvoje tahy: celkem 5, nejlepších 2, dobrých 1, nepřesností 1, hrubých chyb 1." in pack


def test_capped_acpl_facts_render_with_mate_warning():
    meta = dict(
        META,
        accuracy_warning="contains_mate_level_outlier",
        acpl=1273.2,
        acpl_capped=33.6,
        accuracy_capped=95.0,
    )
    vector = build_narrative_vector_v2(meta, MOVES)
    facts = _by_id(vector)
    assert facts["game.acpl_capped"]["value"] == 33.6
    assert facts["game.accuracy_capped"]["value"] == 95.0
    pack = render_fact_pack_v2(vector)
    assert "ACPL je zkreslená matovou odchylkou" in pack
    assert "ACPL po omezení matových skoků: 33.6 (accuracy 95.0 %)." in pack


def test_prev_move_reaches_fact_pack_and_render():
    import copy

    from lichess_analyzer_mcp.services.narrative_claims import (
        audit_narrative_claims,
        claim_violations,
    )

    moves = copy.deepcopy(MOVES)
    target = next(m for m in moves if int(m.get("ply", 0)) == 45)
    target["prev_move"] = "Qe7"
    vector = build_narrative_vector_v2(META, moves)
    facts = _by_id(vector)
    assert facts["turning.45.prev_move"]["value"] == "Qe7"
    assert facts["turning.45.prev_move_label"]["value"] == "22... Qe7"
    pack = render_fact_pack_v2(vector)
    assert "po předchozím tahu soupeře 22... Qe7" in pack
    audit = audit_narrative_claims("Po 22... Qe7 přišel 23. Qxb7.", vector)
    assert claim_violations(audit) == []


def test_quality_meta_renders_player_and_derived_opponent_quality():
    meta = dict(
        META,
        quality={
            "player": {
                "total": 5,
                "best": 2,
                "good": 1,
                "inaccuracy": 1,
                "mistake": 0,
                "blunder": 1,
                "quality_share": 0.6,
                "source": "analysis.moves[].classification",
            },
            "opponent": {
                "total": 4,
                "good": 3,
                "inaccuracy": 1,
                "mistake": 0,
                "blunder": 0,
                "quality_share": 0.75,
                "source": "derived_adjacent_player_evals",
            },
        },
    )
    vector = build_narrative_vector_v2(meta, MOVES)
    facts = _by_id(vector)
    assert facts["positive.quality_share"]["value"] == 0.6
    assert facts["opponent_quality.total"]["value"] == 4
    assert facts["opponent_quality.quality_share"]["value"] == 0.75
    pack = render_fact_pack_v2(vector)
    assert (
        "Tvoje tahy: celkem 5, nejlepších 2, dobrých 1, nepřesností 1, hrubých chyb 1 "
        "(kvalitních 60.0 %)." in pack
    )
    assert (
        "Soupeřovy tahy (odvozeno z okolních šancí): celkem 4, dobrých 3, "
        "nepřesností 1 (kvalitních 75.0 %)." in pack
    )


def test_report_adapter_passes_quality_into_fact_pack():
    report = {
        "compact": {
            "v": "3.0",
            "game": {"id": "q1", "color": "white", "result": "1-0"},
            "quality": {
                "player": {
                    "total": 2,
                    "best": 1,
                    "good": 1,
                    "inaccuracy": 0,
                    "mistake": 0,
                    "blunder": 0,
                    "quality_share": 1.0,
                    "source": "analysis.moves[].classification",
                }
            },
        },
        "detailed": {
            "game": {"opening": "Test", "time_control": "300+3", "result": "1-0"},
            "color": "white",
            "analysis": {"acpl": 20.0, "phase_stats": {}},
            "patterns": [],
            "flagged_moves": [],
        },
    }
    vector = build_narrative_vector_from_report(report)
    facts = _by_id(vector)
    assert facts["positive.quality_share"]["value"] == 1.0
    assert (
        "Tvoje tahy: celkem 2, nejlepších 1, dobrých 1 (kvalitních 100.0 %)."
        in render_fact_pack_v2(vector)
    )


def test_patterns_are_hypotheses_and_coverage_is_measured():
    meta = dict(
        META,
        pattern_hypotheses=[{"pattern_id": "B"}, {"pattern_id": "U"}],
        pattern_coverage={"flagged": 4, "matched": 2},
    )
    vector = build_narrative_vector_v2(meta, MOVES)
    facts = _by_id(vector)
    assert facts["pattern_hypothesis.B.label"]["status"] == "hypothesis"
    assert facts["pattern_hypothesis.B.label"]["value"] == "automatické braní"
    assert facts["pattern_coverage.matched"]["status"] == "derived"
    assert facts["pattern_coverage.matched"]["source"] == "patterns_meta.coverage.matched"


def test_report_adapter_rebuilds_facts_from_persisted_blocks():
    report = {
        "compact": {
            "game": {"id": "abcd1234", "color": "white", "depth": 14},
            "piece_reads": {
                "45": [
                    {
                        "sq": "b7",
                        "pc": "q",
                        "role": "monster",
                        "th": "Qxb7",
                        "semantic": "threat",
                    }
                ]
            },
        },
        "detailed": {
            "schema_version": "1.2",
            "game": {
                "result": "0-1",
                "opening": "Vienna Game",
                "time_control": "180+2",
            },
            "color": "white",
            "analysis": {
                "acpl": 41.1,
                "phase_stats": {
                    "opening": {"acpl": 20.0, "move_count": 10, "flagged": 1},
                    "middlegame": {"acpl": 41.1, "move_count": 14, "flagged": 2},
                },
            },
            "patterns": [{"pattern_id": "B", "pattern_name": "Automatic grab"}],
            "flagged_moves": [
                {
                    "ply": 45,
                    "san": "Qxb7",
                    "classification": "blunder",
                    "phase": "middlegame",
                    "win_prob_before": 0.62,
                    "win_prob_after": 0.18,
                    "best_move_san": "Qd2",
                    "played_rank": 6,
                    "motif": "hanging_piece",
                    "explanation": "Dáma po braní nemá únik.",
                    "pattern_status": "matched",
                    "engine_lines": [{"rank": 1, "san": "Qd2", "pv": ["Qd2", "Nf3"]}],
                }
            ],
        },
    }
    vector = build_narrative_vector_from_report(report)
    facts = _by_id(vector)
    assert facts["game.player_result"]["value"] == "PROHRA"
    assert facts["turning.45.move_label"]["value"] == "23. Qxb7"
    assert facts["turning.45.engine_lines_pv"]["value"] == "23. Qd2 23... Nf3"
    assert facts["piece_read.45.threat"]["value"] == "Qxb7"
    assert facts["pattern_hypothesis.B.label"]["status"] == "hypothesis"
    assert facts["pattern_coverage.matched"]["value"] == 1
    assert facts["what_worked.phase_label"]["value"] == "zahájení"
    assert vector["hash"] == narrative_vector_hash(vector)


def test_best_phase_uses_capped_acpl_not_mate_outlier():
    from lichess_analyzer_mcp.services.narrative_vector import best_phase_key

    raw = {
        "opening": {"acpl": 28.7, "move_count": 10, "flagged": 3},
        "middlegame": {"acpl": 655.5, "move_count": 15, "flagged": 5},
        "endgame": {"acpl": 1802.0, "move_count": 10, "flagged": 2},
    }
    capped = {"opening": 28.7, "middlegame": 55.8, "endgame": 7.2}
    assert best_phase_key(raw, capped) == "endgame"
    # Without capped data the old raw rank stays deterministic for fixtures.
    assert best_phase_key(raw, None) == "opening"
    same_capped = dict(capped)
    same_capped["opening"] = 7.2
    assert best_phase_key(raw, same_capped) == "endgame"  # tie -> fewer flagged


def test_piece_read_and_missed_opportunity_keep_provenance():
    meta = dict(
        META,
        pattern_coverage={"flagged": 3, "matched": 1},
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
    )
    opp = [
        {
            "ply": 44,
            "san": "Qe7",
            "cp_loss": 300,
            "win_prob_before": 0.60,
            "win_prob_after": 0.35,
        }
    ]
    vector = build_narrative_vector_v2(meta, MOVES, opp)
    facts = _by_id(vector)
    assert facts["piece_read.45.threat"]["source"].startswith("piece_reads[ply=45]")
    assert facts["piece_read.45.square"]["value"] == "b7"
    assert facts["missed.44.45.opponent_move_label"]["value"] == "22... Qe7"
    assert facts["missed.44.45.reply_move_label"]["value"] == "23. Qxb7"
    rendered = render_fact_pack_v2(vector)
    assert "Možná hrozba z pozice před 23. Qxb7: Qxb7 z pole b7" in rendered
    assert "(neodehraná hra)" in rendered
    assert "Motorová varianta" not in rendered
    assert "Soupeřovy chyby, které hráč nevyužil:" in rendered


def test_lean_3_0_piece_read_still_yields_threat_fact():
    meta = dict(
        META,
        pattern_coverage={"flagged": 3, "matched": 1},
        piece_reads={"45": [{"sq": "b7", "pc": "q", "th": "Qxb7", "semantic": "threat"}]},
    )
    vector = build_narrative_vector_v2(meta, MOVES)
    facts = _by_id(vector)
    assert facts["piece_read.45.threat"]["value"] == "Qxb7"
    assert facts["piece_read.45.threat"]["source"].startswith("piece_reads[ply=45]")
    assert facts["piece_read.45.square"]["value"] == "b7"


def test_pattern_cs_covers_every_baseline_detector_pattern():
    from lichess_analyzer_mcp.services.narrative_v2 import PATTERN_CS
    from lichess_analyzer_mcp.services.pattern_detector import PatternLibrary

    lib = PatternLibrary().load_baseline()
    missing = set(lib.patterns) - set(PATTERN_CS)
    assert missing == set()


def test_r_v_j_pattern_hypotheses_render_czech_labels():
    meta = {
        **META,
        "pattern_hypotheses": [
            {"pattern_id": "V", "pattern_name": "Wrong check response"},
            {"pattern_id": "R", "pattern_name": "Endgame relaxation"},
            {"pattern_id": "J", "pattern_name": "Impulsive check block"},
        ],
        "pattern_coverage": {"flagged": 3, "matched": 3},
    }
    pack = build_fact_pack_v2(meta, MOVES)
    assert "Možné vzorce (nepotvrzené z jedné partie):" in pack
    assert "chybná reakce na šach" in pack
    assert "uvolnění v koncovce" in pack


def test_phase_profile_renders_capped_acpl_instead_of_mate_outlier():
    meta = dict(
        META,
        accuracy_warning="contains_mate_level_outlier",
        acpl=354.3,
        acpl_capped=73.1,
        accuracy_capped=70.2,
        phase_stats={
            "opening": {"acpl": 27.1, "move_count": 10, "flagged": 1},
            "middlegame": {"acpl": 84.7, "move_count": 15, "flagged": 6},
            "endgame": {"acpl": 1399.4, "move_count": 7, "flagged": 3},
        },
        phases_capped={"opening": 27.1, "middlegame": 84.7, "endgame": 114.0},
    )
    vector = build_narrative_vector_v2(meta, MOVES)
    facts = _by_id(vector)
    assert facts["phase_profile.endgame.acpl"]["value"] == 1399.4
    assert facts["phase_profile.endgame.acpl_capped"]["value"] == 114.0
    assert facts["phase_profile.endgame.acpl_capped"]["source"] == "analysis.phases_capped.endgame"
    pack = render_fact_pack_v2(vector)
    assert "koncovka (ACPL 114.0 po omezení matových skoků, tahů 7, chyb 3)" in pack
    assert "1399.4" not in pack
    assert "materiál na horizontu" not in pack


def test_tactical_motif_facts_are_role_aware_and_rendered():
    move = {
        **MOVES[0],
        "best_move_san": "Kb3",
        "tactical_motifs": {
            "kb_version": "1.1",
            "executed": [
                {
                    "motif": "hanging_piece",
                    "role": "executed",
                    "rule_id": "hanging_piece_v2",
                    "kb_version": "1.1",
                    "basis": "played_move",
                    "witness": {
                        "attacker": {"square": "c3", "piece": "N", "color": "white"},
                        "target": {"square": "d5", "piece": "Q", "color": "black"},
                        "see": 9,
                        "defenders": 0,
                    },
                }
            ],
            "missed": [
                {
                    "motif": "hanging_piece",
                    "role": "missed",
                    "rule_id": "hanging_piece_v2",
                    "kb_version": "1.1",
                    "basis": "best_move_uci",
                    "witness": {
                        "attacker": {"square": "b3", "piece": "K", "color": "white"},
                        "target": {"square": "b4", "piece": "N", "color": "black"},
                        "see": 3,
                        "defenders": 0,
                    },
                }
            ],
            "allowed": [
                {
                    "motif": "fork",
                    "role": "allowed",
                    "rule_id": "fork_v1",
                    "kb_version": "1.1",
                    "basis": "engine_line_reply",
                    "witness": {
                        "attacker": {"square": "c2", "piece": "N", "color": "black"},
                        "targets": [
                            {"square": "e1", "piece": "K", "color": "white", "kind": "check"},
                            {"square": "a1", "piece": "R", "color": "white", "kind": "threat"},
                        ],
                        "check": True,
                    },
                }
            ],
            "unavailable": {},
        },
    }
    vector = build_narrative_vector_v2(META, [move])
    facts = _by_id(vector)
    executed = facts["tactic.45.executed.hanging_piece.summary"]
    assert executed["value"] == (
        "Tvůj tah 23. Qxb7 vytvořil motiv nechráněná figura: bílý jezdec na c3 napadá "
        "černou dámu na d5 (hrozba braní, ne vynucený zisk)."
    )
    assert executed["source"] == (
        "flagged_moves[ply=45].tactical_motifs.executed[motif=hanging_piece]"
    )
    assert facts["tactic.45.executed.hanging_piece.rule_id"]["value"] == "hanging_piece_v2"
    assert facts["tactic.45.executed.hanging_piece.kb_version"]["value"] == "1.1"
    assert facts["tactic.45.missed.hanging_piece.summary"]["value"] == (
        "Správný tah 23. Kb3 by vytvořil motiv nechráněná figura: bílý král na b3 "
        "napadá černého jezdce na b4 (hrozba braní, ne vynucený zisk)."
    )
    allowed = facts["tactic.45.allowed.fork.summary"]["value"]
    assert allowed == (
        "Po tvém tahu 23. Qxb7 může soupeř (možné pokračování) vytvořit motiv vidlička: "
        "černý jezdec na c2 útočí současně na krále na e1 a bílou věž na a1."
    )
    pack = render_fact_pack_v2(vector)
    assert "Taktické motivy ověřené z postavení" in pack
    assert "Správný tah 23. Kb3" in pack
    assert "Po tvém tahu 23. Qxb7 může soupeř" in pack
    assert "materiál na horizontu" not in pack
    assert "Opakovaný motiv chyb" not in pack


def test_tactical_witness_phrases_cover_all_tier_a_motifs():
    from lichess_analyzer_mcp.services.narrative_vector import _tactical_witness_phrase

    piece = {"square": "e4", "piece": "N", "color": "white"}
    target = {"square": "d6", "piece": "Q", "color": "black"}
    moved = {"from": "c3", "to": "e4", "piece": "N"}
    witnesses = {
        "fork": {
            "attacker": piece,
            "targets": [
                {"square": "d6", "piece": "Q", "color": "black", "kind": "threat"},
                {"square": "e8", "piece": "K", "color": "black", "kind": "check"},
            ],
            "check": True,
        },
        "pin": {
            "slider": {"square": "b5", "piece": "B", "color": "white"},
            "front": {"square": "c6", "piece": "N", "color": "black"},
            "back": {"square": "e8", "piece": "K", "color": "black"},
            "subtype": "absolute",
        },
        "skewer": {
            "slider": {"square": "b2", "piece": "B", "color": "white"},
            "front": {"square": "c3", "piece": "R", "color": "black"},
            "back": {"square": "d4", "piece": "N", "color": "black"},
            "subtype": "value",
        },
        "discovered_attack": {
            "slider": {"square": "e1", "piece": "R", "color": "white"},
            "target": target,
            "moved": moved,
        },
        "discovered_check": {
            "slider": {"square": "e1", "piece": "R", "color": "white"},
            "target": {"square": "e8", "piece": "K", "color": "black"},
            "moved": moved,
        },
        "double_check": {"checkers": [piece, target]},
        "hanging_piece": {"attacker": piece, "target": target, "see": 9},
        "back_rank_mate": {
            "king": {"square": "g8", "piece": "K", "color": "black"},
            "mate_move": "e1e8",
        },
    }
    for motif, witness in witnesses.items():
        phrase = _tactical_witness_phrase(motif, witness)
        assert phrase and phrase.endswith("."), motif
        assert "?" not in phrase, (motif, phrase)
        assert "soubor" not in phrase
    assert "krále na e8" in _tactical_witness_phrase("fork", witnesses["fork"])
    assert "před králem na e8" in _tactical_witness_phrase("pin", witnesses["pin"])
    assert "napadá černou věž na c3" in _tactical_witness_phrase("skewer", witnesses["skewer"])
    assert "po tahu jezdce z c3 na e4" in _tactical_witness_phrase(
        "discovered_attack", witnesses["discovered_attack"]
    )


def test_king_placement_is_separate_from_pawn_structure_labels():
    deep = _deep_facts_sample()
    snapshot = deep["flags"]["45"]["snapshot"]
    snapshot["pawn_structure_tags"] = ["open_file", "king_in_center"]
    vector = build_narrative_vector_v2(META, MOVES, deep_facts=deep, deep_fact_version="1.1")
    facts = _by_id(vector)
    assert facts["deep.45.pawn_structure_labels"]["value"] == "otevřený sloupec"
    assert facts["deep.45.king_placement_label"]["value"] == "král v centru"
    pack = render_fact_pack_v2(vector)
    assert "pěšcová struktura: otevřený sloupec" in pack
    assert "postavení krále: král v centru" in pack
    assert "soubor" not in pack
    assert "bez matu i šachu" not in pack
