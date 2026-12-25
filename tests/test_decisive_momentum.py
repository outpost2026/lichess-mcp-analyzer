"""ISSUE-5: decisive vs momentum flag semantics (no duplicated top-level lists)."""

from lichess_analyzer_mcp.services.compact_serializer import (
    _is_decisive_flag,
    _is_momentum_flag,
)


def test_decisive_flag_selector_includes_state_change_and_big_error_but_not_winning_momentum():
    assert _is_decisive_flag({"game_impact": "equal_to_losing", "cp": 120}) is True
    assert _is_decisive_flag({"game_impact": "losing_to_mate", "cp": 9000}) is True
    assert _is_decisive_flag({"game_impact": "losing_to_losing", "cp": 622}) is True
    # big error in a lost position is still decisive (handoff ISSUE-5 Qxe5)
    assert _is_decisive_flag({"game_impact": "losing_to_losing", "cp": 250}) is True
    assert _is_decisive_flag({"game_impact": "losing_to_losing", "cp": 55}) is False
    # winning_to_winning missed mates/swings belong to momentum, never decisive
    assert _is_decisive_flag({"game_impact": "winning_to_winning", "cp": 9145}) is False
    # non-winning big error by wp_loss threshold
    assert _is_decisive_flag({"game_impact": "equal_to_equal", "cp": 100, "wp_loss": 0.15}) is True
    assert _is_decisive_flag({"game_impact": "winning_to_equal", "cp": 327}) is True
    assert (
        _is_decisive_flag({"game_impact": "winning_to_equal", "cp": 100, "wp_loss": 0.05}) is False
    )


def test_momentum_flag_selector_stays_winning_to_winning_only():
    assert _is_momentum_flag({"game_impact": "winning_to_winning", "mate_missed": 3}) is True
    assert _is_momentum_flag({"game_impact": "winning_to_winning", "cp": 500}) is False
    assert _is_momentum_flag({"game_impact": "winning_to_winning", "cp": 501}) is True
    assert _is_momentum_flag({"game_impact": "equal_to_losing", "cp": 999}) is False
    # disjoint: winning_to_winning is never decisive, momentum implies not decisive
    flag = {"game_impact": "winning_to_winning", "mate_missed": 1, "cp": 5000}
    assert _is_momentum_flag(flag) and not _is_decisive_flag(flag)
