"""P1 single-user history projection (no username; anonymous games included)."""

from __future__ import annotations

import json

from scripts.analytics_db import HISTORY_MIN_PRIOR_GAMES, ingest_report, player_history


def _write_report(
    tmp_path,
    game_id: str,
    color: str = "white",
    *,
    detector: str = "DBCL-A",
    date: str = "2026-12-01",
    pattern_id: str = "T",
    sev: str = "high",
    phases: tuple[str, ...] = ("opening",),
    name: str | None = None,
) -> str:
    plies = [1 + 2 * index for index in range(len(phases))]
    compact = {
        "v": "3.0",
        "game": {
            "id": game_id,
            "color": color,
            "result": "1-0",
            "opening": "C42 Test",
            "tc": "180+2",
            "date": date,
            "depth": 14,
        },
        "summary": {
            "src": "d14n150k_h64_live",
            "acpl": 25.0,
            "acc": 95.0,
            "moves_analyzed": 10,
        },
        "flags": [
            {
                "ply": ply,
                "move": "Nf3",
                "class": "mistake",
                "cp": 160,
                "best": "d4",
                "game_impact": "equal_to_equal",
                "patterns": [pattern_id],
                "rank": 1,
                "bcp": 160,
            }
            for ply in plies
        ],
        "patterns": [
            {
                "id": pattern_id,
                "nm": "test_pattern",
                "mit": "test mitigation",
                "conf": 0.7,
                "freq": len(plies),
                "sev": sev,
                "plie": plies,
                "support": 1.0,
                "pv_coverage": 0.0,
            }
        ],
        "patterns_meta": {
            "detector_version": detector,
            "reason": "test",
            "coverage": {
                "flagged": len(plies),
                "matched": len(plies),
                "unclassified": 0,
            },
        },
    }
    detailed = {
        "game": {"opening_eco": "C42"},
        "analysis": {"phase_stats": {}},
        "flagged_moves": [
            {"ply": ply, "phase": phase, "cp_loss": 160.0}
            for ply, phase in zip(plies, phases, strict=True)
        ],
    }
    filename = name or f"single_game_{game_id}_{color}_{len(list(tmp_path.glob('*.json')))}.json"
    path = tmp_path / filename
    path.write_text(json.dumps({"compact": compact, "detailed": detailed}), encoding="utf-8")
    return str(path)


def test_anonymous_games_form_single_user_history_and_current_game_is_excluded(tmp_path):
    db = str(tmp_path / "analytics.db")
    for index, phase in enumerate(("opening", "middlegame", "middlegame"), start=1):
        ingest_report(
            db,
            _write_report(
                tmp_path,
                f"hist000{index}",
                date=f"2026-12-0{index}",
                phases=(phase,),
            ),
        )
    current = _write_report(tmp_path, "curr0001", date="2026-12-09")
    ingest_report(db, current)

    history = player_history(
        db,
        current_game_id="curr0001",
        pattern_ids=["T"],
        detector_version="DBCL-A",
    )
    assert history["scope"] == "single_user_local_history"
    assert history["available"] is True
    assert history["prior_games"] == 3
    assert history["excluded_ambiguous_games"] == 0
    assert history["same_detector_only"] is True
    row = history["patterns"]["T"]
    assert row["prior_games"] == HISTORY_MIN_PRIOR_GAMES
    assert row["min_n_met"] is True
    assert row["dominant_phase"] == "middlegame"
    assert row["last_seen_date"] == "2026-12-03"
    assert row["detector_versions"] == ["DBCL-A"]


def test_history_excludes_dual_perspective_legacy_games(tmp_path):
    db = str(tmp_path / "analytics.db")
    for index in range(1, 4):
        ingest_report(db, _write_report(tmp_path, f"hist000{index}", date=f"2026-12-0{index}"))
    ingest_report(db, _write_report(tmp_path, "dual0001", color="white", name="dual_w.json"))
    ingest_report(db, _write_report(tmp_path, "dual0001", color="black", name="dual_b.json"))

    history = player_history(db, pattern_ids=["T"], detector_version="DBCL-A")
    assert history["prior_games"] == 3
    assert history["excluded_ambiguous_games"] == 1
    assert history["patterns"]["T"]["prior_games"] == 3


def test_history_filters_detector_version_and_min_n(tmp_path):
    db = str(tmp_path / "analytics.db")
    ingest_report(db, _write_report(tmp_path, "hist0001", detector="DBCL-A", name="a1.json"))
    ingest_report(db, _write_report(tmp_path, "hist0002", detector="DBCL-A", name="a2.json"))
    ingest_report(db, _write_report(tmp_path, "hist0003", detector="DBCL-B", name="b1.json"))
    ingest_report(db, _write_report(tmp_path, "hist0004", detector="DBCL-B", name="b2.json"))
    ingest_report(db, _write_report(tmp_path, "hist0005", detector="DBCL-B", name="b3.json"))

    same = player_history(db, pattern_ids=["T"], detector_version="DBCL-A")
    assert same["prior_games"] == 5
    assert same["patterns"]["T"]["prior_games"] == 2
    assert same["patterns"]["T"]["min_n_met"] is False
    assert same["patterns"]["T"]["detector_versions"] == ["DBCL-A"]

    mixed = player_history(db, pattern_ids=["T"])
    assert mixed["same_detector_only"] is False
    assert mixed["patterns"]["T"]["prior_games"] == 5
    assert mixed["patterns"]["T"]["detector_versions"] == ["DBCL-A", "DBCL-B"]
    assert mixed["patterns"]["T"]["min_n_met"] is True


def test_history_dominant_phase_tie_break_is_deterministic(tmp_path):
    db = str(tmp_path / "analytics.db")
    ingest_report(db, _write_report(tmp_path, "hist0001", phases=("opening",), name="e1.json"))
    ingest_report(db, _write_report(tmp_path, "hist0002", phases=("middlegame",), name="m1.json"))
    ingest_report(db, _write_report(tmp_path, "hist0003", phases=("endgame",), name="n1.json"))

    history = player_history(db, pattern_ids=["T"], detector_version="DBCL-A")
    assert history["patterns"]["T"]["dominant_phase"] == "opening"


def test_empty_history_is_reported_without_guesses(tmp_path):
    db = str(tmp_path / "analytics.db")
    history = player_history(db, pattern_ids=["T"], detector_version="DBCL-A")
    assert history["available"] is False
    assert history["prior_games"] == 0
    assert history["patterns"] == {}
