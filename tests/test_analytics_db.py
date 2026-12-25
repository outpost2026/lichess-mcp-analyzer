"""Bridge-side analytics store (D52/D53)."""

from __future__ import annotations

import json
import sqlite3

from scripts.analytics_db import (
    game_detail,
    get_narrative,
    ingest_report,
    narrative_identity_hash,
    narrative_identity_matches,
    opening_summary,
    phase_summary,
    put_narrative,
    rebuild,
    recent_games,
    summary,
    top_patterns,
)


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


def _rich_report(tmp_path):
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
            "acpl": 500.0,
            "acc": 90.0,
            "acc_warning": "contains_mate_level_outlier",
            "phases": {"opening": [1000.0, 1]},
        },
        "flags": [
            {
                "ply": 70,
                "move": "Qh8",
                "class": "blunder",
                "cp": 9300,
                "best": "Ke7",
                "game_impact": "losing_to_mate",
                "mate_after": "against",
                "patterns": ["U"],
            },
            {
                "ply": 10,
                "move": "a4",
                "class": "inaccuracy",
                "cp": 80,
                "best": "b5",
                "game_impact": "equal_to_equal",
            },
        ],
        "patterns": [
            {
                "id": "U",
                "nm": "unseen_threat",
                "conf": 0.95,
                "sev": "high",
                "freq": 1,
                "plie": [70],
                "mit": "Pred braním zkontroluj protihru",
            }
        ],
        "patterns_meta": {"detector_version": "DBCL-20261117-dev"},
    }
    detailed = {
        "game": {"opening_eco": "C42", "url": "https://lichess.org/game/abcd1234"},
        "analysis": {
            "moves_analyzed": 20,
            "phase_stats": {
                "opening": {"acpl": 1000.0, "move_count": 10, "flagged": 1},
                "middlegame": {"acpl": 30.0, "move_count": 6, "flagged": 1},
            },
        },
        "flagged_moves": [
            {"ply": 70, "phase": "opening", "cp_loss": 9300.0, "mate_after": "against"},
            {"ply": 10, "phase": "opening", "cp_loss": 80.0},
        ],
    }
    path = tmp_path / "single_game_abcd1234_20261205_120000.json"
    path.write_text(json.dumps({"compact": compact, "detailed": detailed}), encoding="utf-8")
    return str(path)


def test_high_signal_projection_without_bloat(tmp_path):
    db = str(tmp_path / "analytics.db")
    ingest_report(db, _rich_report(tmp_path))
    game = recent_games(db)[0]
    assert game["moves_analyzed"] == 20
    assert game["acpl"] == 500.0
    assert game["acpl_clean"] == 36.8
    assert game["acpl_clean_excluded"] == 1
    assert game["url"] == "https://lichess.org/game/abcd1234"

    detail = game_detail(db, "abcd1234", "white")
    assert detail is not None
    assert [f["ply"] for f in detail["flags"]] == [10, 70]
    assert detail["flags"][0]["move"] == "a4"
    assert detail["flags"][1]["best"] == "Ke7"
    assert detail["flags"][1]["phase"] == "opening"
    assert detail["flags"][1]["mate_role"] == "after"
    assert detail["patterns"][0]["freq"] == 1
    assert json.loads(detail["patterns"][0]["plies"]) == [70]
    assert [p["phase"] for p in detail["phases"]] == ["middlegame", "opening"]
    opening = next(p for p in detail["phases"] if p["phase"] == "opening")
    assert opening["acpl_clean"] == 77.8
    middle = next(p for p in detail["phases"] if p["phase"] == "middlegame")
    assert middle["acpl_clean"] == 30.0
    assert top_patterns(db)[0]["mitigation"] == "Pred braním zkontroluj protihru"
    assert phase_summary(db)[0]["phase"] == "middlegame"


def test_openings_are_persistent_and_exclude_mate_games(tmp_path):
    db = str(tmp_path / "analytics.db")
    ingest_report(db, _report(tmp_path))
    rows = opening_summary(db)
    assert len(rows) == 1
    assert rows[0]["eco"] == "C42"
    assert rows[0]["name"] == "Petrov's Defense"
    assert rows[0]["color"] == "white"
    assert (rows[0]["win"], rows[0]["loss"], rows[0]["draw"]) == (1, 0, 0)
    assert rows[0]["median_acpl"] == 24.5
    assert opening_summary(db, speed="bullet") == []

    mate_db = str(tmp_path / "mate.db")
    ingest_report(mate_db, _rich_report(tmp_path))
    mate_rows = opening_summary(mate_db)
    assert mate_rows[0]["median_acpl"] is None
    assert mate_rows[0]["win"] == 1


def test_old_schema_is_migrated_additively(tmp_path):
    db = str(tmp_path / "analytics.db")
    with sqlite3.connect(db) as conn:
        conn.execute(
            """CREATE TABLE games (game_id TEXT NOT NULL, color TEXT NOT NULL,
               file TEXT NOT NULL, result TEXT, opening TEXT, eco TEXT, tc TEXT,
               speed TEXT, date TEXT, acpl REAL, accuracy REAL, warning TEXT,
               engine_policy TEXT, detector TEXT, depth INTEGER,
               mate_flags INTEGER NOT NULL DEFAULT 0, ts INTEGER NOT NULL,
               PRIMARY KEY (game_id, color))"""
        )
        conn.execute("CREATE INDEX idx_games_speed ON games(speed)")
    ingest_report(db, _rich_report(tmp_path))
    with sqlite3.connect(db) as conn:
        cols = {row[1] for row in conn.execute("PRAGMA table_info(games)")}
    assert {"moves_analyzed", "acpl_clean", "acpl_clean_excluded", "url"} <= cols
    assert recent_games(db)[0]["acpl_clean"] == 36.8


def test_rebuild_skips_non_compact_reports(tmp_path):
    reports = tmp_path / "reports"
    reports.mkdir()
    _rich_report(reports)
    (reports / "single_game_zzzzzzzz_20260101_000000.json").write_text(
        json.dumps({"analysis": {}, "flags": []}), encoding="utf-8"
    )
    db = str(tmp_path / "analytics.db")
    counts = rebuild(str(reports), db)
    assert counts["files"] == 1
    assert counts["skipped"] == 1
    assert counts["games"] == 1
    assert counts == rebuild(str(reports), db)


def _narrative_identity(**overrides):
    identity = {
        "contract": "v2",
        "prompt_version": "2.4",
        "prompt_hash": "a" * 16,
        "fact_pack_version": "2.4",
        "fact_pack_variant": "base",
        "fact_pack_hash": "b" * 16,
        "validator_version": "2.4",
        "analysis_run_id": "134de57d58c889ad",
        "engine_policy": "d14n150k_h128_live",
        "depth": 14,
        "input_facts_hash": "c" * 16,
        "narrative_depth": "compact",
        "narrative_profile": "default",
    }
    identity.update(overrides)
    return identity


def test_narrative_identity_roundtrip_and_stale_matching(tmp_path):
    db = str(tmp_path / "analytics.db")
    identity = _narrative_identity()
    entry = put_narrative(
        db,
        "abcd1234",
        "white",
        "## text",
        "OpenCode Go",
        "glm",
        identity=identity,
        cost_usd=0.0012345,
    )
    assert entry["cache_identity"] == narrative_identity_hash(identity)
    assert entry["cost_usd"] == 0.001234
    cached = get_narrative(db, "abcd1234", "white")
    assert cached is not None
    assert cached["cost_usd"] == 0.001234
    assert cached["prompt_version"] == "2.4"
    assert cached["fact_pack_variant"] == "base"
    assert cached["analysis_run_id"] == "134de57d58c889ad"
    assert cached["depth"] == 14
    assert narrative_identity_matches(cached, identity)
    for key, value in (
        ("prompt_version", "2.3"),
        ("fact_pack_variant", "rich"),
        ("validator_version", "2.3"),
        ("analysis_run_id", "0000000000000000"),
        ("engine_policy", "d16n400k_h128_live"),
        ("depth", 16),
        ("input_facts_hash", "d" * 16),
    ):
        expected = _narrative_identity(**{key: value})
        assert not narrative_identity_matches(cached, expected), key
    tampered_identity = dict(cached, cache_identity="0" * 16)
    assert not narrative_identity_matches(tampered_identity, identity)
    missing_field = dict(cached, prompt_version=None)
    assert not narrative_identity_matches(missing_field, identity)
    # A caller may omit engine_policy when no report file exists; the stored
    # row still has to carry a non-empty value and a valid fingerprint.
    partial_expected = {k: v for k, v in identity.items() if k != "engine_policy"}
    assert narrative_identity_matches(cached, partial_expected)


def test_legacy_narratives_table_is_migrated_additively(tmp_path):
    db = str(tmp_path / "analytics.db")
    with sqlite3.connect(db) as conn:
        conn.execute(
            """CREATE TABLE narratives (
               game_id TEXT NOT NULL, color TEXT NOT NULL, report TEXT NOT NULL,
               provider TEXT, model TEXT, chars INTEGER NOT NULL, ts INTEGER NOT NULL,
               PRIMARY KEY (game_id, color))"""
        )
        conn.execute(
            "INSERT INTO narratives VALUES (?,?,?,?,?,?,?)",
            ("abcd1234", "white", "legacy text", "Pollinations", "old", 11, 1),
        )
    legacy = get_narrative(db, "abcd1234", "white")
    assert legacy is not None and legacy["report"] == "legacy text"
    assert legacy["prompt_version"] is None
    assert legacy["cache_identity"] is None
    assert not narrative_identity_matches(legacy, _narrative_identity())
    with sqlite3.connect(db) as conn:
        cols = {row[1] for row in conn.execute("PRAGMA table_info(narratives)")}
    assert {
        "prompt_version",
        "fact_pack_variant",
        "validator_version",
        "analysis_run_id",
        "engine_policy",
        "depth",
        "input_facts_hash",
        "cache_identity",
    } <= cols
