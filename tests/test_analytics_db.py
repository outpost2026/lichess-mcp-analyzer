"""Bridge-side analytics store (D52/D53)."""

from __future__ import annotations

import json

from scripts.analytics_db import ingest_report, recent_games, summary, top_patterns


def _report(tmp_path, name="single_game_abcd1234_20261205_120000.json", both=False):
    compact = {
        "v": "2.9",
        "game": {
            "id": "abcd1234",
            "color": "white",
            "result": "1-0",
            "opening": "C42 Petrov's Defense",
            "tc": "180+2",
            "date": "2026-12-05",
            "depth": 14,
        },
        "summary": {
            "src": "d14n150k_h64_live",
            "acpl": 24.5,
            "acc": 96.1,
            "acc_warning": None,
        },
        "flags": [
            {
                "ply": 9,
                "class": "blunder",
                "cp": 320,
                "game_impact": "equal_to_losing",
                "patterns": ["T"],
            },
            {"ply": 15, "class": "inaccuracy", "cp": 80, "game_impact": "equal_to_equal"},
        ],
        "patterns": [{"id": "T", "nm": "Fork", "conf": 0.7, "sev": "high"}],
        "patterns_meta": {"detector_version": "DBCL-20261117-dev", "scope": "single_game"},
    }
    detailed = {
        "schema_version": "1.2",
        "game": {"opening_eco": "C42"},
        "engine": {"depth": 14, "hash_mb": 64, "threads": 4},
    }
    path = tmp_path / name
    if both:
        black = json.loads(json.dumps(compact))
        black["game"]["color"] = "black"
        path.write_text(
            json.dumps(
                {
                    "white": {"compact": compact, "detailed": detailed},
                    "black": {"compact": black, "detailed": detailed},
                }
            ),
            encoding="utf-8",
        )
    else:
        path.write_text(json.dumps({"compact": compact, "detailed": detailed}), encoding="utf-8")
    return str(path)


def test_ingest_is_idempotent_and_derives_speed(tmp_path):
    db = str(tmp_path / "analytics.db")
    path = _report(tmp_path)
    first = ingest_report(db, path)
    second = ingest_report(db, path)
    assert first == {"games": 1, "flags": 2, "patterns": 1}
    assert second == first
    rows = recent_games(db)
    assert len(rows) == 1
    assert rows[0]["speed"] == "blitz"
    assert rows[0]["eco"] == "C42"
    assert rows[0]["engine_policy"] == "d14n150k_h64_live"


def test_summary_and_pattern_vector(tmp_path):
    db = str(tmp_path / "analytics.db")
    ingest_report(db, _report(tmp_path))
    s = summary(db)
    assert s["games"] == 1
    assert s["unique_games"] == 1
    assert s["engine_policies"] == 1
    assert s["flags"]["blunder"] == 1
    assert s["flags"]["inaccuracy"] == 1
    assert s["by_speed"][0]["speed"] == "blitz"
    patterns = top_patterns(db)
    assert patterns[0]["pattern_id"] == "T"
    assert patterns[0]["games"] == 1
    assert patterns[0]["detectors"] == "DBCL-20261117-dev"


def test_both_perspective_writes_two_rows(tmp_path):
    db = str(tmp_path / "analytics.db")
    result = ingest_report(db, _report(tmp_path, both=True))
    assert result["games"] == 2
    assert summary(db)["unique_games"] == 1
