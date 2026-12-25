"""ISSUE-2: readable board-phase second view (does not replace ply_segment)."""

import json

import chess

from lichess_analyzer_mcp.services.board_facts import board_phase
from lichess_analyzer_mcp.services.compact_serializer import to_compact_v2, validate_compact


def test_board_phase_uses_material_queens_and_ply_for_opening():
    start = chess.STARTING_FEN
    assert board_phase(start, ply=10) == "opening"
    assert board_phase(start, ply=52) == "middlegame"
    # Queens gone is not enough for endgame while lots of material remains
    # (v3 audit BUG-04: queenless middlegame must stay middlegame).
    no_queens = chess.Board(start)
    for sq in (chess.D1, chess.D8):
        no_queens.remove_piece_at(sq)
    assert board_phase(no_queens.fen(), ply=11) == "opening"
    assert board_phase(no_queens.fen(), ply=30) == "middlegame"
    assert board_phase(no_queens.fen(), ply=52) == "middlegame"
    # Queenless AND low non-pawn material (<= 10/24 ~ 26 standard points) is endgame.
    queenless_endgame = chess.Board("r3k2r/ppp2ppp/8/8/8/8/PPP2PPP/R3K2R w KQkq - 0 1")
    assert board_phase(queenless_endgame.fen(), ply=52) == "endgame"
    # Low non-pawn material with queens still on (edge case) -> endgame.
    low = chess.Board("4k3/8/8/8/8/8/4PPP1/4K2q w - - 0 1")
    assert board_phase(low.fen(), ply=40) == "endgame"
    assert board_phase("", ply=10) == ""
    assert board_phase("not-a-fen", ply=10) == ""


def test_compact_flag_board_phase_is_validated_and_legacy_free():
    jsonschema = __import__("pytest").importorskip("jsonschema")
    from tests.test_compact_serializer import FULL, GAME_META

    full = json.loads(json.dumps(FULL))
    full["flagged_moves"][0]["board_phase"] = "middlegame"
    out = to_compact_v2(full, game_meta=GAME_META)
    validate_compact(out)
    assert out["flags"][0]["board_phase"] == "middlegame"
    schema = json.load(open("schemas/single_game_v2_compact_3.0.json", encoding="utf-8"))
    jsonschema.validate(out, schema)
    bad = json.loads(json.dumps(out))
    bad["flags"][0]["board_phase"] = "endgame!"
    with __import__("pytest").raises(ValueError):
        validate_compact(bad)
    with __import__("pytest").raises(jsonschema.ValidationError):
        jsonschema.validate(bad, schema)
