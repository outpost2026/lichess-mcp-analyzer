"""Regression tests for the D71 narration-layer review."""

from __future__ import annotations

import pytest

from lichess_analyzer_mcp.services.narrative_claims import (
    audit_narrative_claims,
    claim_violations,
)
from lichess_analyzer_mcp.services.narrative_pipeline import build_editor_prompt
from lichess_analyzer_mcp.services.narrative_v2 import (
    hard_violations,
    narrative_quality_violations,
    validate_outcome_claim,
    violation_hints,
)
from lichess_analyzer_mcp.services.narrative_vector import (
    _tactical_witness_phrase,
    build_narrative_vector_v2,
    render_fact_pack_v2,
)

META = {"result": "1-0", "color": "white"}


def _move(ply, san, phase="middlegame", **extra):
    return {
        "ply": ply,
        "san": san,
        "phase": phase,
        "classification": "blunder",
        "win_prob_before": 0.8,
        "win_prob_after": 0.2,
        **extra,
    }


@pytest.mark.parametrize(
    "text",
    ["Partii jsi prohrál.", "Nakonec jsi prohrál.", "Partii jsi nakonec prohrál."],
)
def test_inverted_outcome_in_natural_word_order_is_caught(text):
    assert validate_outcome_claim(text, "1-0", "white") == ["outcome_mismatch:expected_win"]


def test_inverted_win_is_caught_and_material_is_not_a_result():
    assert validate_outcome_claim("Partii jsi vyhrál.", "0-1", "white")
    for text in ("Tímto tahem jsi vyhrál věž.", "Vyhrál jsi celou figuru.", "Jsi vyhrál výměnu."):
        assert validate_outcome_claim(text, "0-1", "white") == []
    assert validate_outcome_claim("Mohl jsi vyhrát.", "0-1", "white") == []
    assert validate_outcome_claim("Tady jsi prohrál dámu.", "1-0", "white") == []


def test_czech_piece_notation_is_flagged():
    assert "jargon:ceska_notace" in narrative_quality_violations("Zahrál jsi 23. Jf3.")
    assert "jargon:ceska_notace" not in narrative_quality_violations("Zahrál jsi 23. Nf3.")


def test_pack_contains_no_tokens_the_validator_rejects():
    meta = {**META, "pattern_coverage": {"flagged": 1, "matched": 0}}
    pack = render_fact_pack_v2(build_narrative_vector_v2(meta, [_move(45, "Qxb7")]))
    assert narrative_quality_violations(pack) == []


def test_tied_phase_counts_have_no_most_common_phase():
    moves = [_move(9, "d4", "opening"), _move(45, "Qxb7", "endgame")]
    vector = build_narrative_vector_v2(META, moves)
    assert "Nejvíc chyb ve fázi" not in render_fact_pack_v2(vector)
    audit = audit_narrative_claims("Zahájení tě stálo nejvíc.", vector)
    assert claim_violations(audit) == []


def test_board_rank_ordinal_is_not_a_number_claim():
    vector = build_narrative_vector_v2(META, [_move(45, "Qxb7")])
    audit = audit_narrative_claims("Mat přišel na 8. řadě.", vector)
    assert claim_violations(audit) == []


def test_fork_lists_only_checking_and_winning_targets():
    phrase = _tactical_witness_phrase(
        "fork",
        {
            "attacker": {"square": "c7", "piece": "N", "color": "white"},
            "targets": [
                {"square": "e8", "piece": "K", "color": "black", "kind": "check"},
                {"square": "a8", "piece": "R", "color": "black", "kind": "threat"},
                {"square": "a6", "piece": "P", "color": "black", "kind": "attacked"},
            ],
        },
    )
    assert "a8" in phrase and "a6" not in phrase


def test_allowed_motif_names_the_numbered_reply():
    move = _move(
        45,
        "Qxb7",
        engine_lines=[{"pv": ["Qxb7", "Nc2+"]}],
        tactical_motifs={
            "allowed": [
                {
                    "motif": "double_check",
                    "witness": {
                        "checkers": [
                            {"square": "c2", "piece": "N", "color": "black"},
                            {"square": "a5", "piece": "Q", "color": "black"},
                        ]
                    },
                }
            ]
        },
    )
    pack = render_fact_pack_v2(build_narrative_vector_v2(META, [move]))
    assert "soupeř odpovědí 23... Nc2+" in pack


def test_defended_target_is_not_called_unprotected():
    hit = {
        "motif": "hanging_piece",
        "witness": {
            "attacker": {"square": "d4", "piece": "P", "color": "white"},
            "target": {"square": "e5", "piece": "N", "color": "black"},
            "defenders": 1,
        },
    }
    move = _move(45, "d4", tactical_motifs={"executed": [hit]})
    pack = render_fact_pack_v2(build_narrative_vector_v2(META, [move]))
    assert "nechráněná figura" not in pack
    assert "cíl je krytý" in pack


def test_motif_lines_are_capped():
    hit = {
        "motif": "back_rank_mate",
        "witness": {"king": {"square": "g8", "piece": "K", "color": "black"}},
    }
    moves = [_move(p, "Re8", tactical_motifs={"executed": [hit]}) for p in range(11, 31, 2)]
    pack = render_fact_pack_v2(build_narrative_vector_v2(META, moves))
    assert pack.count("vytvořil motiv") == 6


def test_hints_put_hard_problems_first_and_do_not_echo_caps():
    hints = violation_hints(["generic:celkově", "boilerplate:uppercase_result:VÝHRA"])
    assert hints[0].startswith("výsledek")
    assert "VÝHRA" not in " ".join(hints)
    assert hard_violations(["too_long:1700", "jargon:soubor", "jargon:soubor"]) == ["jargon:soubor"]


def test_editor_prompt_names_the_problems_to_fix():
    prompt = build_editor_prompt("f", "d", problems=["no_if_then_habit"])
    assert "OPRAV PŘEDEVŠÍM" in prompt
    assert "Když ..., tak ..." in prompt


def test_editor_that_breaks_the_contract_does_not_replace_the_draft():
    from lichess_analyzer_mcp.services.narrative_pipeline import run_narrative_pipeline

    vector = build_narrative_vector_v2(META, [_move(45, "Qxb7")])
    pack = render_fact_pack_v2(vector)
    draft = (
        "## Hlavní diagnóza\nTah 23. Qxb7.\n## Kritické momenty\nText.\n"
        "## Mechanismus a historie\nText.\n## Co fungovalo\nText.\n"
        "## Plán na další hry\nText."
    )
    outputs = iter([draft, "useknuto"])

    def call_stage(system, user, selection, timeout_s):
        return next(outputs), [], False, "Fake"

    result = run_narrative_pipeline(
        "p", "s", pack, 3200, depth="deep", call_stage=call_stage, vector=vector
    )
    assert result["report"] == draft
    assert result["stages"][-1]["accepted"] is False


def test_editor_cannot_swap_one_hard_violation_for_another():
    from lichess_analyzer_mcp.services.narrative_pipeline import _editor_can_replace

    draft_hard = ["boilerplate:materiál na horizontu"]
    assert _editor_can_replace([], draft_hard) is True
    assert _editor_can_replace(draft_hard, draft_hard) is True
    assert _editor_can_replace(["jargon:soubor"], draft_hard) is False


def test_missing_best_san_does_not_duplicate_phrase():
    hit = {
        "motif": "hanging_piece",
        "witness": {
            "attacker": {"square": "d4", "piece": "P", "color": "white"},
            "target": {"square": "e5", "piece": "N", "color": "black"},
        },
    }
    move = _move(45, "d4", tactical_motifs={"missed": [hit]})
    pack = render_fact_pack_v2(build_narrative_vector_v2(META, [move]))
    assert "Správný tah správný tah" not in pack
    assert "Motiv nechráněná figura by mohl vytvořit správný tah" in pack
