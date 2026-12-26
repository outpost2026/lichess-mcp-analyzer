"""D65 tests: tactical-motif KB validation, SEE, Tier-A predicates, roles and integration."""

from __future__ import annotations

import copy
import json
import random
from pathlib import Path

import chess
import pytest

from lichess_analyzer_mcp.services import tactical_motifs as tm


def _claims(fen: str, uci: str) -> set[str]:
    board = chess.Board(fen)
    move = chess.Move.from_uci(uci)
    assert board.is_legal(move), f"illegal test move {uci} in {fen}"
    return {hit["motif"] for hit in tm.motifs_after_move(board, move)}


def _hit(fen: str, uci: str, motif: str) -> dict:
    board = chess.Board(fen)
    move = chess.Move.from_uci(uci)
    assert board.is_legal(move)
    hits = [hit for hit in tm.motifs_after_move(board, move) if hit["motif"] == motif]
    assert hits, f"expected {motif} in {fen} {uci}"
    return hits[0]


# --------------------------------------------------------------------------- KB


def test_kb_loads_and_matches_implemented_predicates() -> None:
    kb = tm.load_kb()
    assert kb["schema"] == tm.KB_SCHEMA
    assert kb["kb_version"] == tm.KB_VERSION == "1.1"
    assert tm.load_kb() is kb
    assert tm.validate_kb(kb) == []
    tier_a = [entry for entry in kb["motifs"] if entry["tier"] == "A"]
    assert [entry["id"] for entry in tier_a] == [
        "fork",
        "pin",
        "skewer",
        "discovered_attack",
        "discovered_check",
        "double_check",
        "hanging_piece",
        "back_rank_mate",
    ]
    assert {entry["predicate_id"] for entry in tier_a} == set(tm.implemented_predicate_ids())
    planned = [entry for entry in kb["motifs"] if entry["tier"] in ("B", "C")]
    assert planned and all(entry["status"] == "planned" for entry in planned)
    assert all(entry["predicate_id"] is None for entry in planned)


def test_kb_validator_rejects_bad_entries() -> None:
    kb = tm.load_kb()
    bad = copy.deepcopy(kb)
    bad["motifs"][0]["predicate_id"] = "does_not_exist_v9"
    assert any("predicate_id" in error for error in tm.validate_kb(bad))

    bad = copy.deepcopy(kb)
    bad["motifs"][0]["witness_required"] = []
    assert any("witness_required" in error for error in tm.validate_kb(bad))

    bad = copy.deepcopy(kb)
    planned = next(entry for entry in bad["motifs"] if entry["tier"] == "B")
    planned["predicate_id"] = "fork_v1"
    assert any("planned motif has no predicate" in error for error in tm.validate_kb(bad))

    bad = copy.deepcopy(kb)
    bad["motifs"][0]["rule_code"] = "print('no rules in JSON')"
    assert any("unknown keys" in error for error in tm.validate_kb(bad))

    bad = copy.deepcopy(kb)
    bad["motifs"][0]["aliases"] = ["intermezzo"]
    assert any("already belongs" in error for error in tm.validate_kb(bad))

    bad = copy.deepcopy(kb)
    bad["motifs"][0]["related_ids"] = ["missing_motif"]
    assert any("related_ids" in error for error in tm.validate_kb(bad))

    assert tm.validate_kb([]) == ["kb: expected an object"]
    assert any("kb_version" in error for error in tm.validate_kb({**kb, "kb_version": "2.0"}))


def test_kb_loader_fails_loudly_on_invalid_file(tmp_path: Path) -> None:
    bad_path = tmp_path / "bad_kb.json"
    bad_path.write_text(json.dumps({"schema": "tactical_motifs"}), encoding="utf-8")
    with pytest.raises(tm.TacticalMotifKBError):
        tm.load_kb(str(bad_path))


# -------------------------------------------------------------------------- SEE


def test_see_known_exchange_values() -> None:
    # Rook takes an undefended rook: +5.
    board = chess.Board("4k3/8/8/8/8/8/4r3/4R1K1 w - - 0 1")
    assert tm.static_exchange(board, chess.Move.from_uci("e1e2")) == 5

    # Rxe7+ Kxe7 is an equal trade: 0.
    board = chess.Board("4k3/4r3/8/8/8/8/8/4R1K1 w - - 0 1")
    assert tm.static_exchange(board, chess.Move.from_uci("e1e7")) == 0

    # Bxe7 wins the knight: the king cannot recapture because Re1 defends e7.
    board = chess.Board("4k3/4n3/8/8/1B6/8/8/4R1K1 w - - 0 1")
    assert tm.static_exchange(board, chess.Move.from_uci("b4e7")) == 3

    # Rxh6 wins the rook: Bg7 is pinned to Kh8 and cannot recapture off the pin ray.
    board = chess.Board("7k/6b1/7r/8/8/8/1B6/K6R w - - 0 1")
    assert tm.static_exchange(board, chess.Move.from_uci("h1h6")) == 5
    # Sanity: with no pin, Bxh6 recaptures the rook and the trade is equal.
    board = chess.Board("7k/6b1/7r/8/8/8/8/K6R w - - 0 1")
    assert tm.static_exchange(board, chess.Move.from_uci("h1h6")) == 0


def test_see_pinned_capture_is_allowed_along_the_pin_ray() -> None:
    board = chess.Board("4r2k/8/8/8/4R3/8/8/4K3 w - - 0 1")
    assert tm.static_exchange(board, chess.Move.from_uci("e4e8")) == 5


def test_king_recapture_uses_vacated_origin_for_xray() -> None:
    # After Ke8 moves to d8, Rh8 attacks d8 through the vacated e8 square.
    board = chess.Board("4k2R/3N4/8/8/8/8/8/6K1 w - - 0 1")
    occupied = board.occupied & ~chess.BB_SQUARES[chess.E8] & ~chess.BB_SQUARES[chess.D8]
    assert tm._may_capture(board, chess.BLACK, chess.E8, chess.D8, occupied, chess.KING) is False


def test_see_en_passant_approximation() -> None:
    board = chess.Board("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1")
    move = chess.Move.from_uci("e5d6")
    assert board.is_en_passant(move)
    assert tm.static_exchange(board, move) == 1


# -------------------------------------------------------------------- predicates


def test_fork_v1_positive_and_witness() -> None:
    fen = "r3k3/8/8/1N6/8/8/8/7K w - - 0 1"
    assert "fork" in _claims(fen, "b5c7")
    hit = _hit(fen, "b5c7", "fork")
    witness = hit["witness"]
    assert hit["rule_id"] == "fork_v1"
    assert witness["attacker"]["square"] == "c7"
    assert witness["attacker"]["piece"] == "N"
    assert {target["square"] for target in witness["targets"]} == {"a8", "e8"}
    assert witness["check"] is True
    assert any(target["kind"] == "threat" and target["see"] == 5 for target in witness["targets"])


def test_fork_v1_non_check_two_winning_targets() -> None:
    hits = tm.motifs_after_move(
        chess.Board("3r1r1k/8/8/8/3N4/8/3P1P2/7K w - - 0 1"),
        chess.Move.from_uci("d4e6"),
    )
    forks = [hit for hit in hits if hit["motif"] == "fork"]
    assert len(forks) == 1 and forks[0]["witness"]["check"] is False


def test_fork_v1_negative_cases() -> None:
    # Non-forced: Qc1+ leaves the fork with tempo and the queen escapes.
    assert "fork" not in _claims("7k/5r2/2q5/8/8/3N4/8/6K1 w - - 0 1", "d3e5")
    # Only pawn + rook attacked: pawn is below MATERIAL_MIN_VALUE.
    assert "fork" not in _claims("7k/5r2/2p5/8/8/3N4/8/7K w - - 0 1", "d3e5")
    # The forker can be captured for free.
    assert "fork" not in _claims("1b5k/5r2/2q5/8/8/3N4/8/6K1 w - - 0 1", "d3e5")
    # Pawn fork is refuted by a checking escape Re1+.
    assert "fork" not in _claims("6k1/8/2n1r3/8/3P4/8/8/7K w - - 0 1", "d4d5")


def test_pin_v1_absolute_and_relative() -> None:
    fen_abs = "4k3/4n3/8/8/1B6/8/8/R5K1 w - - 0 1"
    hit = _hit(fen_abs, "a1e1", "pin")
    assert hit["rule_id"] == "pin_v1"
    assert hit["witness"]["subtype"] == "absolute"
    assert hit["witness"]["front"]["square"] == "e7"
    assert hit["witness"]["back"]["piece"] == "K"
    assert hit["witness"]["checked_replies"] == 0
    assert hit["witness"]["threat"]["see"] == 3

    fen_rel = "3q3k/6p1/5n2/4P3/8/8/3B4/7K w - - 0 1"
    hit = _hit(fen_rel, "d2g5", "pin")
    assert hit["witness"]["subtype"] == "relative"
    assert hit["witness"]["front"]["piece"] == "N"
    assert hit["witness"]["back"]["piece"] == "Q"
    assert hit["witness"]["checked_replies"] > 0
    assert hit["witness"]["threat"]["see"] > 0


def test_pin_v1_negative_cases() -> None:
    # Pinned rook can capture the pinner with an equal trade: not a pin.
    assert "pin" not in _claims("4k3/8/8/4r3/1B6/8/8/R5K1 w - - 0 1", "a1e1")
    # The front knight is defended; capturing it does not win material.
    assert "pin" not in _claims("4k3/3rn3/8/8/1B6/8/8/R5K1 w - - 0 1", "a1e1")
    # Ordinary move creates no alignment.
    assert "pin" not in _claims("4k3/8/8/8/8/8/8/4K3 w - - 0 1", "e1d1")


def test_skewer_v1_positive_and_negative() -> None:
    fen = "k7/8/4Q3/8/3r4/5r2/K5n1/8 w - - 0 1"
    hit = _hit(fen, "e6c6", "skewer")
    assert hit["rule_id"] == "skewer_v1"
    witness = hit["witness"]
    assert witness["slider"]["square"] == "c6"
    assert witness["front"]["square"] == "f3" and witness["front"]["piece"] == "R"
    assert witness["back"]["square"] == "g2" and witness["back"]["piece"] == "N"
    assert witness["subtype"] == "value"
    assert witness["threat"]["see"] > 0

    fen2 = "3Q4/8/8/P3r3/8/r1n5/8/2K2k2 w - - 0 1"
    assert "skewer" in _claims(fen2, "d8f6")

    # Front rook Rc5 saves itself and defends the back bishop.
    assert "skewer" not in _claims("8/7k/8/4b3/8/B1r5/8/6K1 w - - 0 1", "a3b2")
    # Front queen Qb8 defends the back rook; no material win.
    assert "skewer" not in _claims("4r2k/6pp/8/4q3/1B6/8/6PP/R6K w - - 0 1", "a1e1")
    # King-front skewers are intentionally not claimed in R1.
    assert "skewer" not in _claims("4k3/8/8/8/8/8/4q3/4R1K1 w - - 0 1", "e1e2")


def test_discovered_attack_v2() -> None:
    fen = "r3q2k/8/8/8/4N3/8/8/4RK2 w - - 0 1"
    hit = _hit(fen, "e4g5", "discovered_attack")
    assert hit["rule_id"] == "discovered_attack_v2"
    witness = hit["witness"]
    assert witness["slider"]["square"] == "e1"
    assert witness["target"]["square"] == "e8" and witness["target"]["piece"] == "Q"
    assert witness["moved"]["from"] == "e4" and witness["moved"]["to"] == "g5"
    assert witness["see"] == 4

    # White king a1 defends Bb2, so ...Qxb2 loses the queen; attacker is safe.
    fen_bishop = "7k/8/5q2/8/3N4/8/1B6/K7 w - - 0 1"
    hit = _hit(fen_bishop, "d4c6", "discovered_attack")
    assert hit["witness"]["slider"]["square"] == "b2"
    assert hit["witness"]["target"]["square"] == "f6"

    # Undefended Bb2: Qxb2 simply wins the discovering slider; no threat.
    assert "discovered_attack" not in _claims("7k/8/5q2/8/3N4/8/1B6/7K w - - 0 1", "d4c6")
    assert "hanging_piece" not in _claims("7k/8/5q2/8/3N4/8/1B6/7K w - - 0 1", "d4c6")
    # Target is a pawn: below MATERIAL_MIN_VALUE.
    assert "discovered_attack" not in _claims("r3k3/4p3/8/8/4N3/8/8/4RK2 w - - 0 1", "e4g5")
    # Quiet king move uncovers nothing.
    assert "discovered_attack" not in _claims("r3q2k/8/8/8/4N3/8/8/4RK2 w - - 0 1", "f1g1")


def test_discovered_check_and_double_check() -> None:
    fen = "4k3/8/8/8/4N3/8/8/4R1K1 w - - 0 1"
    double = _claims(fen, "e4d6")
    assert {"discovered_check", "double_check"} <= double
    hit = _hit(fen, "e4d6", "double_check")
    assert hit["rule_id"] == "double_check_v1"
    assert len(hit["witness"]["checkers"]) == 2
    assert hit["witness"]["moved_is_checker"] is True

    single = _claims(fen, "e4c5")
    assert "discovered_check" in single and "double_check" not in single

    bishop = "7k/8/8/4N3/8/8/1B6/7K w - - 0 1"
    hits = _claims(bishop, "e5g6")
    assert {"discovered_check", "double_check"} <= hits

    # Direct rook check is not a discovered check.
    assert "discovered_check" not in _claims("7k/8/8/8/8/8/8/R5K1 w - - 0 1", "a1a8")
    assert "double_check" not in _claims("7k/8/8/8/8/8/8/R5K1 w - - 0 1", "a1a8")
    assert "discovered_check" not in _claims("r3q2k/8/8/8/4N3/8/8/4RK2 w - - 0 1", "e4g5")


def test_hanging_piece_v2() -> None:
    fen = "7k/8/8/3q4/8/8/8/1N4K1 w - - 0 1"
    hit = _hit(fen, "b1c3", "hanging_piece")
    assert hit["rule_id"] == "hanging_piece_v2"
    assert hit["witness"]["target"]["square"] == "d5"
    assert hit["witness"]["attacker"]["square"] == "c3"
    assert hit["witness"]["see"] == 9

    # Discovered attack on a queen also makes it newly capturable for a profit.
    discovered = _hit("r3q2k/8/8/8/4N3/8/8/4RK2 w - - 0 1", "e4g5", "hanging_piece")
    assert discovered["witness"]["target"]["square"] == "e8"

    # Defended knight: capturing it trades equal material (SEE == 0).
    assert "hanging_piece" not in _claims("7k/8/2p5/3n4/8/8/8/1N4K1 w - - 0 1", "b1c3")
    # Pawn target is below MATERIAL_MIN_VALUE.
    assert "hanging_piece" not in _claims("r3k3/4p3/8/8/4N3/8/8/4RK2 w - - 0 1", "e4g5")
    # Quiet move creates no new threat.
    assert "hanging_piece" not in _claims("7k/8/8/3q4/8/8/8/1N4K1 w - - 0 1", "g1h2")
    # M5CINItO 13...Nxf2: Kxf2 wins the knight (SEE +3), so the fork-like threats
    # Qd1/Rh1 are not real hanging-piece motifs.
    assert "hanging_piece" not in _claims(
        "r3kb1r/p1p2ppp/2q5/4P3/2p3n1/2Nb1N1P/PP1P1PP1/R1BQK2R b KQkq - 2 13", "g4f2"
    )


def test_back_rank_mate_v1() -> None:
    fen = "6k1/5ppp/8/8/8/8/8/4R1K1 w - - 0 1"
    hit = _hit(fen, "e1e8", "back_rank_mate")
    assert hit["rule_id"] == "back_rank_mate_v1"
    assert hit["witness"]["king"]["square"] == "g8"
    assert hit["witness"]["own_blockers"] == 3
    assert hit["witness"]["mate_move"] == "e1e8"

    hit2 = _hit("6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1", "a1a8", "back_rank_mate")
    assert hit2["witness"]["king"]["square"] == "g8"

    assert "back_rank_mate" not in _claims("6k1/6pp/8/8/8/8/8/4R1K1 w - - 0 1", "e1e8")
    # Mate not on the defender's home rank (Qg7# with Kh7) is not a back-rank mate.
    assert "back_rank_mate" not in _claims("7k/8/5K2/8/8/8/8/6Q1 w - - 0 1", "g1g7")


def test_predicates_do_not_mutate_board() -> None:
    cases = [
        ("r3k3/8/8/1N6/8/8/8/7K w - - 0 1", "b5c7"),
        ("3q3k/6p1/5n2/4P3/8/8/3B4/7K w - - 0 1", "d2g5"),
        ("k7/8/4Q3/8/3r4/5r2/K5n1/8 w - - 0 1", "e6c6"),
        ("4k3/8/8/8/4N3/8/8/4R1K1 w - - 0 1", "e4d6"),
        ("7k/8/5q2/8/3N4/8/1B6/7K w - - 0 1", "d4c6"),
        ("6k1/5ppp/8/8/8/8/8/4R1K1 w - - 0 1", "e1e8"),
    ]
    for fen, uci in cases:
        board = chess.Board(fen)
        move = chess.Move.from_uci(uci)
        before_fen = board.fen()
        before_stack = list(board.move_stack)
        before_pieces = dict(board.piece_map())
        tm.motifs_after_move(board, move)
        assert board.fen() == before_fen
        assert board.move_stack == before_stack
        assert board.piece_map() == before_pieces


def test_motifs_after_move_totality_on_random_positions() -> None:
    rng = random.Random(65)
    checked = 0
    for _ in range(18):
        board = chess.Board()
        for _ply in range(rng.randint(8, 28)):
            moves = list(board.legal_moves)
            if not moves or board.is_game_over():
                break
            board.push(rng.choice(moves))
        if board.is_game_over():
            continue
        moves = list(board.legal_moves)
        rng.shuffle(moves)
        for move in moves[:8]:
            hits = tm.motifs_after_move(board, move)
            assert isinstance(hits, list)
            for hit in hits:
                assert set(hit) == {"motif", "rule_id", "family", "witness"}
                assert hit["motif"] in {
                    "fork",
                    "pin",
                    "skewer",
                    "discovered_attack",
                    "discovered_check",
                    "double_check",
                    "hanging_piece",
                    "back_rank_mate",
                }
                assert isinstance(hit["witness"], dict)
            checked += 1
    assert checked >= 40


# ------------------------------------------------------------------------ roles


def _move_doc(fen: str, uci: str) -> dict:
    return {
        "fen": fen,
        "move_uci": uci,
        "move_san": "",
        "best_move_uci": uci,
        "engine_lines": [],
    }


def test_roles_executed_and_played_is_best() -> None:
    fen = "r3k3/8/8/1N6/8/8/8/7K w - - 0 1"
    result = tm.tactical_motifs_for_move(_move_doc(fen, "b5c7"))
    assert result["kb_version"] == "1.1"
    assert "fork" in {hit["motif"] for hit in result["executed"]}
    executed = next(hit for hit in result["executed"] if hit["motif"] == "fork")
    assert executed["role"] == "executed" and executed["basis"] == "played_move"
    assert executed["kb_version"] == "1.1" and executed["tier"] == "A"
    assert result["missed"] == []
    assert result["unavailable"]["missed"] == "played_is_best"
    assert result["unavailable"]["allowed"] == "no_engine_lines"


def test_roles_missed() -> None:
    fen = "r3k3/8/8/1N6/8/8/8/7K w - - 0 1"
    doc = _move_doc(fen, "h1h2")
    doc["best_move_uci"] = "b5c7"
    result = tm.tactical_motifs_for_move(doc)
    assert "fork" not in {hit["motif"] for hit in result["executed"]}
    missed = [hit for hit in result["missed"] if hit["motif"] == "fork"]
    assert len(missed) == 1
    assert missed[0]["role"] == "missed" and missed[0]["basis"] == "best_move_uci"


def test_roles_allowed_from_engine_line_reply() -> None:
    fen = "7k/8/8/8/1n6/8/7P/R3K3 w - - 0 1"
    doc = _move_doc(fen, "h2h3")
    doc["engine_lines"] = [
        {"rank": 1, "san": "h3", "pv": ["h3", "Nc2+", "Kd2", "Nxa1"]},
        {"rank": 2, "san": "Kf2", "pv": ["Kf2"]},
    ]
    result = tm.tactical_motifs_for_move(doc)
    assert result["executed"] == []
    assert result["missed"] == []
    allowed = [hit for hit in result["allowed"] if hit["motif"] == "fork"]
    assert len(allowed) == 1
    assert allowed[0]["role"] == "allowed" and allowed[0]["basis"] == "engine_line_reply"


def test_roles_unavailable_reasons() -> None:
    assert tm.tactical_motifs_for_move({"fen": "", "move_uci": "e2e4"})["unavailable"] == {
        "all": "no_valid_fen"
    }
    assert tm.tactical_motifs_for_move({"fen": "8/8/8/8/8/8/8/K6k w - - 0 1", "move_uci": "e2e4"})[
        "unavailable"
    ] == {"all": "illegal_or_missing_move"}

    fen = "r3k3/8/8/1N6/8/8/8/7K w - - 0 1"
    doc = _move_doc(fen, "h1h2")
    doc["best_move_uci"] = ""
    assert tm.tactical_motifs_for_move(doc)["unavailable"]["missed"] == "no_best_move"
    doc["best_move_uci"] = "a1a1"
    assert tm.tactical_motifs_for_move(doc)["unavailable"]["missed"] == "illegal_best_move"
    doc["best_move_uci"] = "b5c7"
    doc["engine_lines"] = [{"rank": 1, "pv": ["Kh2"]}]
    result = tm.tactical_motifs_for_move(doc)
    assert result["unavailable"]["allowed"] == "no_reply_in_line"
    doc["engine_lines"] = [{"rank": 1, "pv": ["b5c7", "Kd8"]}]
    result = tm.tactical_motifs_for_move(doc)
    assert result["unavailable"]["allowed"] == "no_engine_line_for_played"
    doc["engine_lines"] = [{"rank": 1, "pv": ["Kh2", "not_a_san"]}]
    result = tm.tactical_motifs_for_move(doc)
    assert result["unavailable"]["allowed"] == "reply_unparseable"
    doc["engine_lines"] = "not-a-list"
    result = tm.tactical_motifs_for_move(doc)
    assert result["unavailable"]["allowed"] == "no_engine_lines"


# ------------------------------------------------------------------ integration


def test_flagged_moves_adds_tactical_motifs_without_touching_motif() -> None:
    from lichess_analyzer_mcp.tools.coaching_single_game import _flagged_moves

    analysis = {
        "moves": [
            {
                "ply": 1,
                "move_san": "Nc7+",
                "move_uci": "b5c7",
                "best_move_uci": "b5c7",
                "fen": "r3k3/8/8/1N6/8/8/8/7K w - - 0 1",
                "classification": "blunder",
                "centipawn_loss": 250,
                "eval_before": 10,
                "eval_after": -240,
                "motif_type": "check",
                "engine_lines": [],
                "explanation": "test",
                "explanation_source": "deterministic",
            }
        ]
    }
    flagged = _flagged_moves(analysis)
    assert len(flagged) == 1
    move = flagged[0]
    assert move["motif"] == "check"  # motif_type semantics untouched
    assert "fork" in {hit["motif"] for hit in move["tactical_motifs"]["executed"]}
    assert move["tactical_motifs"]["kb_version"] == "1.1"
