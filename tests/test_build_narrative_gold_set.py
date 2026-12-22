"""Gold-set candidate builder: eligibility, balancing, splits and privacy."""

from __future__ import annotations

import json

from scripts.build_narrative_gold_set import build_gold_set


def _flag(ply=21, *, decisive=True, pv=True, best_diff=True, pv_played=True):
    return {
        "ply": ply,
        "san": "Qh5",
        "classification": "blunder",
        "phase": "middlegame",
        "win_prob_before": 0.6,
        "win_prob_after": 0.2,
        "best_move_san": "Nf3" if best_diff else "Qh5",
        "played_rank": 3,
        "motif": "hanging_piece",
        "game_impact": "equal_to_losing" if decisive else "equal_to_equal",
        "engine_lines": [{"rank": 1, "san": "Nf3", "pv": ["Nf3", "Nf6"]}] if pv else [],
        "pv_played": ["Qh5"] if pv_played else [],
        "explanation": "Deterministic engine note.",
        "pattern_status": "matched",
    }


def _report(
    game_id,
    color,
    result,
    *,
    flags=None,
    phases=None,
    compact_version="2.9",
    schema_version="1.2",
    source="deterministic",
    partial=False,
    unanalyzed=None,
    player_moves_total=15,
    game_plies_total=30,
):
    detailed = {
        "schema_version": schema_version,
        "game": {
            "id": game_id,
            "result": result,
            "opening": "Test Opening",
            "time_control": "300+0",
            "player_name": "SECRET_PLAYER",
        },
        "color": color,
        "depth": 14,
        "partial": partial,
        "unanalyzed_plies": unanalyzed or [],
        "pipeline": {"analysis": "complete", "coaching": "deterministic_fallback"},
        "analysis": {
            "acpl": 20.0,
            "accuracy_warning": None,
            "evaluation_errors": 0,
            "run_id": "a" * 16,
            "moves_analyzed": player_moves_total,
            "player_moves_total": player_moves_total,
            "game_plies_total": game_plies_total,
            "opponent_moves_total": max(0, game_plies_total - player_moves_total),
            "phase_stats": phases
            or {
                "opening": {"acpl": 10.0, "move_count": 5, "flagged": 0},
                "middlegame": {"acpl": 20.0, "move_count": 8, "flagged": 1 if flags else 0},
            },
        },
        "patterns": [],
        "flagged_moves": flags or [],
        "report_meta": {"source": source},
        "report": "SECRET_REPORT_TEXT",
    }
    compact = {
        "v": compact_version,
        "game": {"id": game_id, "color": color, "depth": 14, "result": result},
        "summary": {"src": "d14n150k"},
        "piece_reads": {},
    }
    return {"compact": compact, "detailed": detailed}


def _write(tmp_path, game_id, color, result, *, termination="Normal", **kwargs):
    reports = tmp_path / "reports"
    cache = tmp_path / "cache"
    pgn = tmp_path / "pgn_cache"
    reports.mkdir(exist_ok=True)
    cache.mkdir(exist_ok=True)
    pgn.mkdir(exist_ok=True)
    doc = _report(game_id, color, result, **kwargs)
    (reports / f"single_game_{game_id}_20261222_000000_{color}.json").write_text(
        json.dumps(doc), encoding="utf-8"
    )
    (cache / f"{game_id}_{color}_d14n150000.json").write_text(
        json.dumps(
            {
                "game": {"id": game_id, "color": color, "player_name": "SECRET_PLAYER"},
                "moves": [{"ply": 1, "analyzed": True}],
            }
        ),
        encoding="utf-8",
    )
    (pgn / f"{game_id}.clocks.pgn").write_text(
        f'[Termination "{termination}"]\n\n1. e4 *\n',
        encoding="utf-8",
    )


def test_build_gold_set_selects_balanced_unique_games_and_keeps_privacy(tmp_path):
    _write(tmp_path, "aaaaaaa1", "white", "1-0", flags=[_flag()])
    _write(tmp_path, "aaaaaaa1", "black", "1-0", flags=[_flag()])
    _write(tmp_path, "bbbbbbb2", "black", "0-1", flags=[])
    _write(tmp_path, "ccccccc3", "white", "1-0", flags=[_flag(pv=False, pv_played=False)])
    _write(tmp_path, "ddddddd4", "black", "0-1", flags=[_flag(decisive=False, pv_played=False)])
    _write(tmp_path, "eeeeeee5", "white", "1-0", flags=[_flag()], unanalyzed=[10])
    _write(tmp_path, "fffffff6", "black", "1-0", flags=[_flag()], compact_version="2.7")
    _write(tmp_path, "ggggggg7", "white", "1-0", flags=[_flag()], source="llm")
    _write(
        tmp_path,
        "hhhhhhh8",
        "white",
        "1-0",
        flags=[_flag()],
        termination="Time forfeit",
    )
    _write(
        tmp_path,
        "iiiiiii9",
        "white",
        "1-0",
        flags=[_flag()],
        player_moves_total=3,
        game_plies_total=6,
    )

    manifest = build_gold_set(str(tmp_path / "reports"), str(tmp_path / "cache"), size=4)
    assert manifest["schema"] == "narrative_gold_set_candidates"
    assert manifest["version"] == "0.1"
    assert manifest["selection"]["selected_size"] == 4
    assert manifest["selection"]["depth"] == 14
    assert manifest["selection"]["excluded_premature_termination"] >= 1
    candidates = manifest["candidates"]
    assert len(candidates) == 4
    assert len({item["game_id"] for item in candidates}) == 4
    assert {item["split"] for item in candidates} == {"dev", "test"}
    assert manifest["summary"]["dev"]["count"] + manifest["summary"]["test"]["count"] == 4
    for item in candidates:
        assert item["reference_vector"]["schema"] == "narrative_fact_vector"
        assert item["reference_vector"]["facts"]
        assert item["reference_vector"]["hash"]
        assert item["human_review"]["status"] == "pending"
        assert item["human_review"]["factual_accuracy"] is None
    blob = json.dumps(manifest, ensure_ascii=False)
    assert "SECRET_PLAYER" not in blob
    assert "SECRET_REPORT_TEXT" not in blob
    assert "eeeeeee5" not in blob
    assert "fffffff6" not in blob
    assert "ggggggg7" not in blob
    assert "hhhhhhh8" not in blob
    assert "iiiiiii9" not in blob
