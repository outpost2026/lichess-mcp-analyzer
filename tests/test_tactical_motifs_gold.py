"""D65 gold-set regression: every curated fixture entry must match its label."""

from __future__ import annotations

import json
from pathlib import Path

import chess
import pytest

from lichess_analyzer_mcp.services import tactical_motifs as tm

FIXTURE = Path(__file__).parent / "fixtures" / "tactical_motifs_gold.json"
MOTIFS = {
    "fork",
    "pin",
    "skewer",
    "discovered_attack",
    "discovered_check",
    "double_check",
    "hanging_piece",
    "back_rank_mate",
}


def _entries() -> list[dict]:
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    return data["entries"]


def test_gold_fixture_shape_and_coverage() -> None:
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert data["schema"] == "tactical_motifs_gold"
    entries = data["entries"]
    ids = [entry["id"] for entry in entries]
    assert len(ids) == len(set(ids))
    for motif in MOTIFS:
        labels = {entry["label"] for entry in entries if entry["motif"] == motif}
        assert labels == {"positive", "negative"}, f"motif {motif} needs both labels"
    assert all(entry["label"] in ("positive", "negative") for entry in entries)
    assert all(entry["motif"] in MOTIFS for entry in entries)


def test_gold_fixture_positions_are_legal() -> None:
    for entry in _entries():
        board = chess.Board(entry["fen"])
        assert board.is_valid(), entry["id"]
        move = chess.Move.from_uci(entry["move"])
        assert board.is_legal(move), entry["id"]


@pytest.mark.parametrize("entry", _entries(), ids=lambda entry: entry["id"])
def test_gold_entry_matches_label(entry: dict) -> None:
    board = chess.Board(entry["fen"])
    move = chess.Move.from_uci(entry["move"])
    claims = {hit["motif"] for hit in tm.motifs_after_move(board, move)}
    claimed = entry["motif"] in claims
    if entry["label"] == "positive":
        assert claimed, f"{entry['id']}: expected {entry['motif']}, got {sorted(claims)}"
    else:
        assert not claimed, f"{entry['id']}: unexpected {entry['motif']} in {sorted(claims)}"
