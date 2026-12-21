"""Handoff 2.7 wave 1: piece reads come only from measured PV SANs."""

from lichess_analyzer_mcp.services.piece_reads import reads_for_flag

# After 1. e4 e5 2. Nf3 Nc6, White to move.
FEN = "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3"


def _flag(pv, fen=FEN):
    return {
        "ply": 5,
        "move_san": "Bb5",
        "fen_before": fen,
        "engine_lines": [{"rank": 1, "san": pv[0], "eval_cp": 30, "pv": pv}],
    }


def test_forcing_pv_move_becomes_a_monster_read():
    reads = reads_for_flag(_flag(["Nxe5", "Nxe5"]))
    assert reads[0]["th"] == "Nxe5"
    assert reads[0]["sq"] == "f3"
    assert reads[0]["pc"] == "N"
    assert reads[0]["role"] == "monster"
    assert reads[0]["side"] == "white"
    assert reads[0]["target"] == "e5"
    assert reads[0]["victim"] == "p"
    assert reads[0]["kind"] == "capture"
    assert reads[0]["semantic"] == "threat"


def test_recapture_is_not_labelled_as_a_threat():
    reads = reads_for_flag(_flag(["Nxe5", "Nxe5"]))
    assert len(reads) == 2
    assert reads[1]["sq"] == "c6"
    assert reads[1]["side"] == "black"
    assert reads[1]["victim"] == "N"
    assert reads[1]["semantic"] == "recapture"
    assert reads[1]["role"] == "monster"  # frozen alias stays intact


def test_check_pv_move_is_typed_as_check():
    start = "r1bqkbnr/pppp1ppp/2n5/4p3/2B1P3/8/PPPP1PPP/RNBQK1NR w KQkq - 2 3"
    reads = reads_for_flag(_flag(["Qh5", "Nf6", "Qxf7+"], start))
    assert any(
        r["th"] == "Qxf7+" and r["kind"] == "check" and r["semantic"] == "check" for r in reads
    )


def test_quiet_pv_yields_no_read_instead_of_an_inferred_threat():
    assert reads_for_flag(_flag(["d3", "Nf6"])) == []


def test_missing_fen_or_lines_yield_no_read():
    assert reads_for_flag({"fen_before": "", "engine_lines": []}) == []
    assert reads_for_flag({"fen_before": FEN, "engine_lines": []}) == []
