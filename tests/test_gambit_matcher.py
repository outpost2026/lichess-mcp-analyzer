"""Deterministic Gambit Repertoire KB (v3 audit BUG-05)."""

from __future__ import annotations

import chess

from lichess_analyzer_mcp.services.gambit_matcher import (
    REPERTOIRE_VERSION,
    compact_repertoire_match,
    find_gambit_match,
    load_gambit_repertoire,
    match_gambit_repertoire,
    moves_uci_from_pgn,
    public_repertoire_match,
)


def test_repertoire_config_loads_legal_unique_gambit_entries():
    entries = load_gambit_repertoire()
    assert len(entries) >= 11
    assert REPERTOIRE_VERSION == "1.0"
    ids = [entry["id"] for entry in entries]
    assert len(ids) == len(set(ids))
    required = {
        "kings_gambit",
        "evans_gambit",
        "queens_gambit",
        "vienna_gambit",
        "smith_morra_gambit",
        "danish_gambit",
        "benko_gambit",
        "albin_countergambit",
        "budapest_gambit",
        "stafford_gambit",
        "englund_gambit",
    }
    assert required <= set(ids)
    for entry in entries:
        assert entry["name_cs"]
        assert entry["strategic_idea_cs"]
        assert entry["common_pitfall_cs"]
        assert entry["key_squares"]
        assert entry["typical_motifs"]
        assert entry["eco_prefixes"]
        assert entry["side"] in ("white", "black")
        trigger = entry["trigger_moves_uci"]
        assert 1 <= entry["gambit_ply"] <= len(trigger)
        # Every trigger sequence must be legal from the starting position.
        board = chess.Board()
        for uci in trigger:
            move = chess.Move.from_uci(uci)
            assert board.is_legal(move), (entry["id"], uci)
            board.push(move)
        # The gambit ply is the last trigger move on the entry's side.
        parity = 1 if entry["side"] == "white" else 0
        assert entry["gambit_ply"] % 2 == parity


def test_kings_gambit_matches_white_exact_uci_prefix():
    moves = ["e2e4", "e7e5", "f2f4"]
    match = match_gambit_repertoire(moves, "white", eco="C30")
    assert match is not None
    assert match["id"] == "kings_gambit"
    assert match["name_cs"] == "Královský gambit"
    assert match["gambit_ply"] == 3
    assert match["matched_by"] == "uci_prefix"
    assert "open_f_file" in match["typical_motifs"]
    assert match_gambit_repertoire(moves, "black", eco="C30") is None


def test_black_gambit_matches_only_its_side_and_longer_trigger_wins():
    benko = ["d2d4", "g8f6", "c2c4", "c7c5", "d4d5", "b7b5"]
    match = match_gambit_repertoire(benko, "black", eco="A57")
    assert match is not None
    assert match["id"] == "benko_gambit"
    assert match["gambit_ply"] == 6
    assert match["matched_by"] == "uci_prefix"
    assert match_gambit_repertoire(benko, "white", eco="A57") is None
    englund = match_gambit_repertoire(["d2d4", "e7e5"], "black", eco="A40")
    assert englund is not None and englund["id"] == "englund_gambit"
    assert englund["gambit_ply"] == 2


def test_eco_transposition_fallback_is_conservative():
    # Same black Benko moves at plies 2/4/6 and ECO A57, but white's 3rd move
    # differs from the exact trigger prefix -> transposition fallback.
    transposed = ["d2d4", "g8f6", "c2c4", "c7c5", "g1f3", "b7b5"]
    match = match_gambit_repertoire(transposed, "black", eco="A57")
    assert match is not None
    assert match["id"] == "benko_gambit"
    assert match["gambit_ply"] == 6
    assert match["matched_by"] == "eco_transposition"
    # No ECO match -> no fallback.
    assert match_gambit_repertoire(transposed, "black", eco="D30") is None
    # Gambit move missing at gambit_ply -> no fallback.
    broken = ["d2d4", "g8f6", "c2c4", "c7c5", "g1f3", "e7e6"]
    assert match_gambit_repertoire(broken, "black", eco="A57") is None
    # ECO fallback is limited to the first six plies: an Evans-like line
    # (gambit_ply 7) with a differing black move and ECO C51 does not match.
    late = ["e2e4", "e7e5", "g1f3", "g8f6", "f1c4", "f8c5", "b2b4"]
    assert match_gambit_repertoire(late, "white", eco="C51") is None
    # Queens gambit via a transposed ECO D30 line within the first plies does.
    transposed_qg = ["d2d4", "g8f6", "c2c4", "e7e6", "g1f3", "d7d5"]
    qg = match_gambit_repertoire(transposed_qg, "white", eco="D30")
    assert qg is not None and qg["id"] == "queens_gambit"
    assert qg["gambit_ply"] == 3
    assert qg["matched_by"] == "eco_transposition"


def test_pgn_helper_and_public_views():
    pgn = "1. e4 e5 2. f4 exf4 *"
    moves = moves_uci_from_pgn(pgn)
    assert moves == ["e2e4", "e7e5", "f2f4", "e5f4"]
    assert moves_uci_from_pgn("") == []
    assert moves_uci_from_pgn("not a pgn") == []
    match = find_gambit_match(pgn, side="white", eco="C33")
    assert match is not None and match["id"] == "kings_gambit"
    assert (
        find_gambit_match("", side="white", moves_uci=["e2e4", "e7e5", "f2f4"])["id"]
        == "kings_gambit"
    )
    assert compact_repertoire_match(match) == {
        "id": "kings_gambit",
        "name_cs": "Královský gambit",
        "gambit_ply": 3,
    }
    public = public_repertoire_match(match)
    assert public is not None
    assert public["matched_by"] == "uci_prefix"
    assert public["common_pitfall_cs"]
    assert compact_repertoire_match(None) is None
    assert public_repertoire_match(None) is None
