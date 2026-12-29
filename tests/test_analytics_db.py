"""Bridge-side analytics store (D52/D53)."""

from __future__ import annotations

import json
import sqlite3

from scripts.analytics_db import (
    game_detail,
    get_narrative,
    human_archive_summary,
    ingest_report,
    narrative_identity_hash,
    narrative_identity_matches,
    opening_summary,
    phase_summary,
    put_narrative,
    rebuild,
    recent_games,
    summary,
    sync_human_feedback,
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


def test_flags_archive_keeps_clocks_eval_and_all_patterns(tmp_path):
    db = str(tmp_path / "analytics.db")
    compact = {
        "v": "3.0",
        "game": {
            "id": "arch0001",
            "color": "white",
            "result": "1-0",
            "tc": "180+2",
            "date": "2026-12-28",
            "depth": 14,
        },
        "summary": {"src": "d14n150k_h64_live", "acpl": 20.0, "acc": 95.0},
        "flags": [
            {
                "ply": 9,
                "move": "Bg5",
                "class": "mistake",
                "cp": 140,
                "best": "Be2",
                "wp_loss": 0.21,
                "clock_remaining_s": 140.0,
                "time_spent_s": 12.5,
                "game_impact": "equal_to_losing",
                "prev_move": "Nf6",
                "patterns": ["U", "T"],
            }
        ],
        "patterns": [
            {"id": "U", "nm": "unseen_threat", "conf": 0.8, "sev": "high"},
            {"id": "T", "nm": "tactical_shape", "conf": 0.6, "sev": "medium"},
        ],
        "patterns_meta": {"detector_version": "DBCL-20261117-dev"},
    }
    detailed = {
        "game": {"opening_eco": "C42"},
        "flagged_moves": [
            {
                "ply": 9,
                "san": "Bg5",
                "classification": "mistake",
                "cp_loss": 140.0,
                "phase": "middlegame",
                "wp_loss": 0.21,
                "clock_remaining_s": 140.0,
                "time_spent_s": 12.5,
                "eval_before_mover_cp": 35.0,
                "eval_after_mover_cp": -105.0,
                "played_rank": 2,
                "prev_move": "Nf6",
                "motif": "fork",
                "unclassified_reason": None,
            }
        ],
    }
    path = tmp_path / "single_game_arch0001_20261228_120000.json"
    path.write_text(json.dumps({"compact": compact, "detailed": detailed}), encoding="utf-8")
    ingest_report(db, str(path))
    with sqlite3.connect(db) as conn:
        conn.row_factory = sqlite3.Row
        row = dict(conn.execute("SELECT * FROM flags WHERE game_id='arch0001'").fetchone())
    assert row["pattern_id"] == "U"
    assert json.loads(row["patterns_json"]) == ["U", "T"]
    assert row["clock_remaining_s"] == 140.0
    assert row["time_spent_s"] == 12.5
    assert row["wp_loss"] == 0.21
    assert row["motif"] == "fork"
    assert row["eval_before_mover_cp"] == 35.0
    assert row["eval_after_mover_cp"] == -105.0
    assert row["played_rank"] == 2
    assert row["prev_move"] == "Nf6"
    assert row["phase"] == "middlegame"


def _archive_report(directory, game_id, color, report_name, flags, detailed_flags):
    doc = {
        "compact": {
            "v": "3.0",
            "game": {
                "id": game_id,
                "color": color,
                "result": "1-0" if color == "white" else "0-1",
                "opening": "Test Opening",
                "termination": "normal",
                "date": "2026-12-28",
                "tc": "180+2",
                "depth": 12,
            },
            "flags": flags,
            "patterns": [],
        },
        "detailed": {
            "schema_version": "1.2",
            "color": color,
            "flagged_moves": detailed_flags,
        },
    }
    (directory / "reports" / report_name).write_text(json.dumps(doc), encoding="utf-8")


def _archive_fixture(tmp_path):
    data = tmp_path / "data"
    for sub in ("reports", "human_review", "human_notes", "pgn_cache"):
        (data / sub).mkdir(parents=True)
    report_name = "single_game_GameA001_20261228_120000.json"
    _archive_report(
        data,
        "GameA001",
        "white",
        report_name,
        [
            {
                "ply": 3,
                "move": "Nf3",
                "class": "inaccuracy",
                "cp": 60,
                "best": "Bc4",
                "wp_loss": 0.1,
                "time_spent_s": 10.0,
                "clock_remaining_s": 170.0,
                "patterns": ["T"],
            }
        ],
        [
            {
                "ply": 3,
                "san": "Nf3",
                "uci": "g1f3",
                "classification": "inaccuracy",
                "cp_loss": 60.0,
                "best_move_san": "Bc4",
                "phase": "opening",
                "clock_remaining_s": 170.0,
                "time_spent_s": 10.0,
                "wp_loss": 0.1,
                "eval_before_mover_cp": 20.0,
                "eval_after_mover_cp": -40.0,
                "played_rank": 2,
                "motif": "capture",
                "prev_move": "e5",
            }
        ],
    )
    _archive_report(data, "GameB002", "black", "single_game_GameB002_20261228_140000.json", [], [])
    (data / "pgn_cache" / "GameA001.clocks.pgn").write_text(
        "1. e4 { [%clk 0:03:00] } 1... e5 { [%clk 0:03:00] } "
        "2. Nf3 { [%clk 0:02:50] } 2... Nc6 { [%clk 0:02:55] }\n",
        encoding="utf-8",
    )
    notes_a = {
        "schema": "human_notes_v1",
        "game_id": "GameA001",
        "updated": "2026-12-28T13:30:00Z",
        "move_notes": [
            {
                "ply": 3,
                "san": "Nf3",
                "uci": "g1f3",
                "text": "test note",
                "created": "2026-12-28T13:20:00Z",
                "updated": "2026-12-28T13:20:00Z",
                "written_after_analysis": True,
                "engine_snapshot": {
                    "color": "white",
                    "depth": 12,
                    "classification": "inaccuracy",
                    "cp_loss": 60.0,
                    "best_move_san": "Bc4",
                    "eval_before_mover_cp": 20.0,
                    "eval_after_mover_cp": -40.0,
                    "source_report": report_name,
                },
            },
            {
                "ply": 1,
                "san": "e4",
                "uci": "e2e4",
                "text": "opening note",
                "created": "2026-12-28T13:21:00Z",
                "updated": "2026-12-28T13:21:00Z",
                "written_after_analysis": True,
                "engine_snapshot": {},
            },
        ],
        "game_notes": [
            {
                "id": "game",
                "text": "game note",
                "created": "2026-12-28T13:25:00Z",
                "updated": "2026-12-28T13:25:00Z",
                "written_after_analysis": True,
            }
        ],
    }
    (data / "human_notes" / "GameA001.json").write_text(
        json.dumps(notes_a, ensure_ascii=False), encoding="utf-8"
    )
    notes_b = {
        "schema": "human_notes_v1",
        "game_id": "GameB002",
        "updated": "2026-12-28T14:00:00Z",
        "move_notes": [],
        "game_notes": [
            {
                "id": "game",
                "text": "unreviewed game note",
                "created": "2026-12-28T14:00:00Z",
                "updated": "2026-12-28T14:00:00Z",
                "written_after_analysis": True,
            }
        ],
    }
    (data / "human_notes" / "GameB002.json").write_text(
        json.dumps(notes_b, ensure_ascii=False), encoding="utf-8"
    )
    review = {
        "schema": "human_review_v1",
        "version": "1.0",
        "generated": "2026-12-28T13:36:07Z",
        "status": "deterministic_only",
        "game_id": "GameA001",
        "color": "white",
        "source": {
            "notes": "GameA001.json",
            "report": report_name,
            "pgn": "GameA001.clocks.pgn",
            "notes_updated": "2026-12-28T13:30:00Z",
            "depth": None,
        },
        "engine_summary": {
            "notes_total": 2,
            "game_notes_total": 1,
            "flagged_total": 1,
            "commented_flags": [3],
            "uncommented_flagged_plies": [],
            "comment_coverage": 1.0,
            "commented_any_share": 1.0,
            "pgn_plies": 4,
            "tokens_total": 0,
            "token_status_counts": {},
            "identity_mismatch_plies": [],
            "notes_identity_ok": 2,
            "written_before_analysis": [],
        },
        "notes": [
            {
                "ply": 3,
                "san": "Nf3",
                "uci": "g1f3",
                "comment": "test note",
                "created": "2026-12-28T13:20:00Z",
                "updated": "2026-12-28T13:20:00Z",
                "written_after_analysis": True,
                "engine": {
                    "classification": "inaccuracy",
                    "cp_loss": 60.0,
                    "wp_loss": 0.1,
                    "best_move_san": "Bc4",
                    "eval_before_mover_cp": 20,
                    "eval_after_mover_cp": -40,
                    "phase": "opening",
                    "engine_best_pv": ["Bc4"],
                },
                "engine_snapshot": {
                    "color": "white",
                    "depth": 12,
                    "classification": "inaccuracy",
                    "cp_loss": 60.0,
                    "wp_loss": 0.1,
                    "best_move_san": "Bc4",
                    "eval_before_mover_cp": 20.0,
                    "eval_after_mover_cp": -40.0,
                    "run_id": "run-test",
                    "eval_source": "test",
                    "source_report": report_name,
                },
                "snapshot_matches_report": True,
                "identity": {
                    "san_match": True,
                    "uci_match": True,
                    "played_san": "Nf3",
                    "in_report_flags": True,
                },
                "tokens": [],
                "llm": {"cause_codes": ["calculation_narrowing"]},
            }
        ],
        "game_notes": [
            {
                "id": "game",
                "text": "game note",
                "created": "2026-12-28T13:25:00Z",
                "updated": "2026-12-28T13:25:00Z",
                "written_after_analysis": True,
            }
        ],
        "llm": {
            "provider": "Test",
            "model": "m1",
            "codebook_version": "v1",
            "prompt_version": "hr-v1",
            "summary": "test",
        },
    }
    (data / "human_review" / "GameA001_white_20261228.json").write_text(
        json.dumps(review), encoding="utf-8"
    )
    return data


def test_sync_human_feedback_builds_correlation_tables(tmp_path):
    data = _archive_fixture(tmp_path)
    db = str(tmp_path / "analytics.db")
    ingest_report(db, str(data / "reports" / "single_game_GameA001_20261228_120000.json"))
    ingest_report(db, str(data / "reports" / "single_game_GameB002_20261228_140000.json"))

    first = sync_human_feedback(db, str(data))
    assert first["human_notes"] == 4
    assert first["human_games"] == 2
    # CP1: GameA001:3 flag, GameA001:1 note_only + one game_note card per game.
    assert first["human_events"] == 4
    assert first["unreviewed_games"] == ["GameB002"]
    assert first["stale_reviews"] == ["GameB002"]
    assert first["warnings"] == []
    assert first["noop"] is False
    assert first["notes_sha256"]

    with sqlite3.connect(db) as conn:
        conn.row_factory = sqlite3.Row
        notes = {
            row["note_id"]: dict(row)
            for row in conn.execute("SELECT * FROM human_notes").fetchall()
        }
        events = {
            row["event_id"]: dict(row)
            for row in conn.execute("SELECT * FROM human_events").fetchall()
        }
        games = {
            row["game_id"]: dict(row)
            for row in conn.execute("SELECT * FROM human_games").fetchall()
        }
    assert notes["GameA001:move:3"]["color"] == "white"
    assert notes["GameA001:move:3"]["text"] == "test note"
    assert notes["GameA001:move:3"]["snapshot_classification"] == "inaccuracy"
    assert notes["GameA001:move:1"]["text"] == "opening note"
    assert notes["GameA001:game:game"]["kind"] == "game"
    assert notes["GameB002:game:game"]["color"] == "black"
    assert notes["GameB002:game:game"]["text"] == "unreviewed game note"

    event = events["GameA001:3"]
    assert event["is_flag"] == 1 and event["has_note"] == 1
    assert event["classification"] == "inaccuracy"
    assert event["cp_loss"] == 60.0
    assert event["wp_loss"] == 0.1
    assert event["best_move_san"] == "Bc4"
    assert event["clock_remaining_s"] == 170.0
    assert event["time_spent_s"] == 10.0
    assert event["author_text"] == "test note"
    assert event["written_after_analysis"] == 1
    assert json.loads(event["cause_codes_json"]) == ["calculation_narrowing"]
    assert json.loads(event["patterns_json"]) == ["T"]
    assert event["source_review"] == "GameA001_white_20261228.json"
    assert event["dataset_sha256"]

    assert games["GameA001"]["stale_review"] == 0
    assert games["GameA001"]["flagged_total"] == 1
    assert games["GameA001"]["commented_count"] == 1
    assert games["GameA001"]["comment_coverage"] == 1.0
    assert games["GameA001"]["game_note_text"] == "game note"
    assert games["GameB002"]["stale_review"] == 1
    assert games["GameB002"]["stale_reason"] == "review_missing"
    assert games["GameB002"]["game_note_text"] == "unreviewed game note"

    archive = human_archive_summary(db)
    assert archive["schema_version"] == "2"
    assert archive["synced_ts"] and archive["dataset_sha256"]
    assert archive["notes"]["total"] == 4
    assert archive["notes"]["move_notes"] == 2
    assert archive["notes"]["game_notes"] == 2
    assert archive["events"] == {"total": 4, "flags": 1, "noted": 4, "noted_flags": 1}
    assert archive["games"] == {"total": 2, "stale": 1}
    assert archive["flag_comment_coverage"] == 1.0
    assert archive["unreviewed_games"] == ["GameB002"]
    assert archive["stale_reviews"] == {"GameB002": "review_missing"}

    # P103: unchanged inputs -> 0 writes (tables, meta and timestamp preserved).
    with sqlite3.connect(db) as conn:
        synced_before = conn.execute(
            "SELECT value FROM store_meta WHERE key='human_feedback_synced_ts'"
        ).fetchone()[0]
        meta_before = dict(conn.execute("SELECT key, value FROM store_meta").fetchall())
    second = sync_human_feedback(db, str(data))
    assert second["noop"] is True
    assert second["human_notes"] == first["human_notes"]
    assert second["human_events"] == first["human_events"]
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT COUNT(*) FROM human_notes").fetchone()[0] == 4
        assert conn.execute("SELECT COUNT(*) FROM human_events").fetchone()[0] == 4
        assert (
            conn.execute(
                "SELECT value FROM store_meta WHERE key='human_feedback_synced_ts'"
            ).fetchone()[0]
            == synced_before
        )
        assert dict(conn.execute("SELECT key, value FROM store_meta").fetchall()) == meta_before
        assert meta_before["human_feedback_notes_sha256"] == first["notes_sha256"]
        # Tampered row counts disable the no-op shortcut (self-healing sync).
        conn.execute("DELETE FROM human_notes WHERE game_id='GameA001'")
        conn.commit()
    healed = sync_human_feedback(db, str(data))
    assert healed["noop"] is False and healed["human_notes"] == 4

    # Freshness guard: a note edit newer than the review marks the review stale.
    path = data / "human_notes" / "GameA001.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["updated"] = "2026-12-28T15:00:00Z"
    path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    third = sync_human_feedback(db, str(data))
    assert third["noop"] is False
    assert sorted(third["stale_reviews"]) == ["GameA001", "GameB002"]
    with sqlite3.connect(db) as conn:
        row = conn.execute(
            "SELECT stale_review, stale_reason FROM human_games WHERE game_id='GameA001'"
        ).fetchone()
    assert row == (1, "notes_newer_than_review")


def test_sync_human_feedback_survives_duplicate_raw_note(tmp_path):
    data = _archive_fixture(tmp_path)
    db = str(tmp_path / "analytics.db")
    ingest_report(db, str(data / "reports" / "single_game_GameA001_20261228_120000.json"))
    path = data / "human_notes" / "GameA001.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["move_notes"].append(dict(doc["move_notes"][0], text="second wins"))
    path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    result = sync_human_feedback(db, str(data))
    assert result["human_notes"] == 4
    with sqlite3.connect(db) as conn:
        text = conn.execute(
            "SELECT text FROM human_notes WHERE note_id='GameA001:move:3'"
        ).fetchone()[0]
    assert text == "second wins"


def test_sync_human_feedback_empty_data_dir_does_not_wipe_tables(tmp_path):
    data = _archive_fixture(tmp_path)
    db = str(tmp_path / "analytics.db")
    sync_human_feedback(db, str(data))
    empty = tmp_path / "empty"
    empty.mkdir()
    result = sync_human_feedback(db, str(empty))
    assert result["ok"] is False
    assert result["skipped"] is True
    assert result["reason"] == "no_source_data"
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT COUNT(*) FROM human_notes").fetchone()[0] == 4
        assert conn.execute("SELECT COUNT(*) FROM human_events").fetchone()[0] == 4
