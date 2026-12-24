"""N2: opponent move swings derived from adjacent measured player win probs."""

from lichess_analyzer_mcp.models.game import GameAnalysis, GameSummary, MoveAnalysis
from lichess_analyzer_mcp.services.game_analyzer import _derive_opponent_moves
from lichess_analyzer_mcp.services.narrative_vector import (
    build_narrative_vector_v2,
    render_fact_pack_v2,
)


def _summary():
    return GameSummary(
        id="opp1",
        platform="lichess",
        opening="Test",
        opening_eco="C20",
        color="white",
        result="1-0",
    )


def _move(ply, win_before, win_after, san="Nf3", analyzed=True):
    return MoveAnalysis(
        ply=ply,
        move_uci="g1f3",
        move_san=san,
        eval_before=20.0,
        eval_after=10.0,
        win_prob_before=win_before,
        win_prob_after=win_after,
        centipawn_loss=60.0,
        classification="inaccuracy",
        best_move_uci="",
        best_move_san="",
        is_tactical_motif=False,
        motif_type=None,
        phase="opening",
        analyzed=analyzed,
    )


def test_derive_opponent_moves_uses_adjacent_player_win_probs():
    # Player m1 after=.60; player m2 before=.75 (opponent gave +15 points),
    # player reply after=.55 (player lost 20 points).
    analysis = GameAnalysis(game=_summary(), moves=[_move(1, 0.50, 0.60), _move(3, 0.75, 0.55)])
    got = _derive_opponent_moves(analysis, {2: "e5"})
    assert got == [
        {
            "ply": 2,
            "san": "e5",
            "win_prob_before": 0.4,
            "win_prob_after": 0.25,
            "swing_pp": 15.0,
            "source": "derived_adjacent_player_evals",
        }
    ]


def test_derive_opponent_moves_skips_unanalyzed_and_gaps():
    two = [_move(1, 0.50, 0.60), _move(3, 0.75, 0.55)]
    two[1].analyzed = False
    assert _derive_opponent_moves(GameAnalysis(game=_summary(), moves=two), {2: "e5"}) == []

    gap = GameAnalysis(game=_summary(), moves=[_move(1, 0.50, 0.60), _move(5, 0.75, 0.55)])
    assert _derive_opponent_moves(gap, {2: "e5"}) == []
    # missing SAN or missing win prob never guesses
    ok = GameAnalysis(game=_summary(), moves=[_move(1, 0.50, 0.60), _move(3, 0.75, 0.55)])
    assert _derive_opponent_moves(ok, {}) == []


def test_derived_opponent_moves_reach_v2_fact_pack():
    analysis = GameAnalysis(game=_summary(), moves=[_move(1, 0.50, 0.60), _move(3, 0.75, 0.55)])
    opponent_moves = _derive_opponent_moves(analysis, {2: "e5"})
    reply = {
        "ply": 3,
        "san": "Nf3",
        "classification": "inaccuracy",
        "cp_loss": 60.0,
        "win_prob_before": 0.75,
        "win_prob_after": 0.55,
        "phase": "opening",
    }
    meta = {
        "result": "1-0",
        "color": "white",
        "opening": "Test",
        "time_control": "180+2",
        "acpl": 40.0,
        "phase_stats": {"opening": {"acpl": 40.0, "move_count": 2, "flagged": 1}},
    }
    vector = build_narrative_vector_v2(meta, [reply], opponent_moves)
    facts = {fact["id"]: fact for fact in vector["facts"]}
    assert facts["missed.2.3.opponent_san"]["value"] == "e5"
    assert facts["missed.2.3.reply_move_label"]["value"] == "2. Nf3"
    assert facts["missed.2.3.reply_san"]["source"] == "flagged_moves[ply=3].san"
    pack = render_fact_pack_v2(vector)
    assert "Soupeřovy chyby, které hráč nevyužil:" in pack
    assert "soupeř 1... e5 (chyba), hráč odpověděl 2. Nf3" in pack


def test_game_analysis_roundtrip_preserves_opponent_moves():
    analysis = GameAnalysis(game=_summary())
    analysis.opponent_moves = [
        {
            "ply": 2,
            "san": "e5",
            "win_prob_before": 0.4,
            "win_prob_after": 0.25,
            "swing_pp": 15.0,
            "source": "derived_adjacent_player_evals",
        }
    ]
    restored = GameAnalysis.from_dict(analysis.to_dict())
    assert restored.opponent_moves == analysis.opponent_moves
    legacy = GameAnalysis.from_dict({**analysis.to_dict(), "opponent_moves": None})
    assert legacy.opponent_moves == []
