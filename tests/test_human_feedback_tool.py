"""MCP tool lichess_human_feedback: status/sync/search/gaps over the S-layer."""

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from lichess_analyzer_mcp.services import human_feedback as hf  # noqa: E402


def _report(game_id: str, color: str, flags: list[dict], detailed_flags: list[dict]) -> dict:
    return {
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
            "patterns": [
                {"id": "T", "nm": "tactical_shape", "conf": 0.7, "sev": "high", "plie": [3]},
                {"id": "U", "nm": "unseen_threat", "conf": 0.6, "sev": "medium", "plie": [5]},
            ],
            "patterns_meta": {"detector_version": "DBCL-20261117-dev"},
        },
        "detailed": {
            "schema_version": "1.2",
            "color": color,
            "flagged_moves": detailed_flags,
        },
    }


def _note(
    ply: int,
    san: str,
    uci: str,
    text: str,
    *,
    cause_codes: list[str] | None = None,
) -> dict:
    return {
        "ply": ply,
        "san": san,
        "uci": uci,
        "comment": text,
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
            "best_move_san": "Bc4",
            "eval_before_mover_cp": 20.0,
            "eval_after_mover_cp": -40.0,
        },
        "snapshot_matches_report": True,
        "identity": {"san_match": True, "uci_match": True, "in_report_flags": True},
        "tokens": [],
        "llm": {"cause_codes": list(cause_codes)} if cause_codes is not None else None,
    }


def _make_fixture(root) -> None:
    """GameA001: reviewed, 2 flags, 1 commented flag, 1 game note.
    GameB002: raw notes only (no review) -> unreviewed; no events.
    """
    reports = root / "reports"
    reviews = root / "human_review"
    notes = root / "human_notes"
    pgns = root / "pgn_cache"
    for folder in (reports, reviews, notes, pgns):
        folder.mkdir(parents=True)

    report_a = _report(
        "GameA001",
        "white",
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
            },
            {
                "ply": 5,
                "move": "d3",
                "class": "mistake",
                "cp": 210,
                "best": "Nc3",
                "wp_loss": 0.25,
                "patterns": ["U"],
            },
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
                "wp_loss": 0.1,
                "eval_before_mover_cp": 20.0,
                "eval_after_mover_cp": -40.0,
                "played_rank": 2,
                "motif": "capture",
                "time_spent_s": 10.0,
                "clock_remaining_s": 170.0,
            },
            {
                "ply": 5,
                "san": "d3",
                "uci": "d2d3",
                "classification": "mistake",
                "cp_loss": 210.0,
                "best_move_san": "Nc3",
                "phase": "opening",
                "wp_loss": 0.25,
                "eval_before_mover_cp": -40.0,
                "eval_after_mover_cp": -250.0,
            },
        ],
    )
    (reports / "single_game_GameA001_20261228_120000.json").write_text(
        json.dumps(report_a), encoding="utf-8"
    )
    report_b = _report("GameB002", "black", [], [])
    (reports / "single_game_GameB002_20261228_140000.json").write_text(
        json.dumps(report_b), encoding="utf-8"
    )
    (pgns / "GameA001.clocks.pgn").write_text(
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
                "engine_snapshot": {"classification": "inaccuracy", "cp_loss": 60.0},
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
    (notes / "GameA001.json").write_text(json.dumps(notes_a, ensure_ascii=False), encoding="utf-8")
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
    (notes / "GameB002.json").write_text(json.dumps(notes_b, ensure_ascii=False), encoding="utf-8")

    review = {
        "schema": "human_review_v1",
        "version": "1.0",
        "generated": "2026-12-28T13:36:07Z",
        "status": "llm_coded",
        "game_id": "GameA001",
        "color": "white",
        "source": {
            "notes": "GameA001.json",
            "report": "single_game_GameA001_20261228_120000.json",
            "pgn": "GameA001.clocks.pgn",
            "notes_updated": "2026-12-28T13:30:00Z",
            "depth": None,
        },
        "engine_summary": {
            "notes_total": 2,
            "game_notes_total": 1,
            "flagged_total": 2,
            "commented_flags": [3],
            "uncommented_flagged_plies": [5],
            "comment_coverage": 0.5,
            "tokens_total": 0,
            "token_status_counts": {},
            "identity_mismatch_plies": [],
            "notes_identity_ok": 2,
            "written_before_analysis": [],
        },
        "notes": [_note(3, "Nf3", "g1f3", "test note", cause_codes=["calculation_narrowing"])],
        "game_notes": [
            {
                "id": "game",
                "text": "game note",
                "created": "2026-12-28T13:25:00Z",
                "updated": "2026-12-28T13:25:00Z",
                "written_after_analysis": True,
            }
        ],
        "llm": None,
    }
    (reviews / "GameA001_white_20261228.json").write_text(json.dumps(review), encoding="utf-8")


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    data = tmp_path / "data"
    _make_fixture(data)
    monkeypatch.setenv("LICHESS_DATA_DIR", str(data))
    monkeypatch.delenv("LICHESS_ANALYTICS_DB", raising=False)
    return data


def test_status_empty_data_dir_is_read_only(tmp_path, monkeypatch):
    data = tmp_path / "data"
    monkeypatch.setenv("LICHESS_DATA_DIR", str(data))
    monkeypatch.delenv("LICHESS_ANALYTICS_DB", raising=False)
    out = hf.feedback_status()
    assert out["status"] == "ok"
    assert out["state"] == "no_data"
    assert out["dataset_sha256"] is None
    assert out["counts"] == {
        "note_files": 0,
        "reviewed_games": 0,
        "events": 0,
        "flagged_total": 0,
        "commented_flags": 0,
        "missing_flags": 0,
        "comment_coverage": None,
        "unreviewed_games": [],
        "live_move_notes": 0,
        "live_games_with_move_notes": 0,
        "live_game_notes": 0,
        "reviewed_current_games": 0,
        "live_notes_covered_by_current_review": 0,
        "stale_llm_excluded": 0,
        "llm_coded_notes_fresh": 0,
        "llm_coded_games": 0,
    }
    assert out["freshness"]["p0_store"]["state"] == "missing"
    assert out["freshness"]["sqlite_archive"]["state"] == "missing"
    assert out["next_actions"] == []
    assert not (data / "human_retrieval").exists()
    assert not (data / "analytics.db").exists()


def test_sync_refuses_without_reviewed_games_and_status_flags_review(tmp_path, monkeypatch):
    data = tmp_path / "data"
    _make_fixture(data)
    for path in (data / "human_review").glob("*.json"):
        path.unlink()
    monkeypatch.setenv("LICHESS_DATA_DIR", str(data))
    monkeypatch.delenv("LICHESS_ANALYTICS_DB", raising=False)

    sync = hf.feedback_sync()
    assert sync["status"] == "error"
    assert sync["reason"] == "no_reviewed_games"
    assert sync["written"] == {}
    assert not (data / "human_retrieval").exists()
    assert not (data / "analytics.db").exists()

    status = hf.feedback_status()
    assert status["state"] == "needs_review"
    assert status["counts"]["note_files"] == 2
    assert status["counts"]["reviewed_games"] == 0
    assert status["freshness"]["reviews"]["stale_reviews"] == {
        "GameA001": "review_missing",
        "GameB002": "review_missing",
    }
    assert status["next_actions"] == ["review"]


def test_sync_builds_p0_and_sqlite_then_status_is_fresh(data_dir):
    before = hf.feedback_status()
    assert before["state"] == "not_built"
    assert before["freshness"]["stale_targets"] == ["p0", "sqlite"]
    assert before["next_actions"] == ["sync", "review"]
    assert not (data_dir / "human_retrieval").exists()
    assert not (data_dir / "analytics.db").exists()

    sync = hf.feedback_sync()
    assert sync["status"] == "ok"
    assert sync["noop"] is False
    # CP1: live notes add GameA001:1 note_only + game_note cards for both games.
    assert sync["events"] == 5 and sync["games"] == 2
    assert sync["notes_sha256"]
    assert sync["gap"] == {
        "flagged_total": 2,
        "commented_flags": 1,
        "missing_flags": 1,
        "comment_coverage": 0.5,
    }
    assert sync["eval_report"] == {"written": False, "reason": "not_requested"}
    for key in ("events", "games", "gap_report", "dataset_meta"):
        assert os.path.isfile(sync["written"][key])
    assert "eval_report" not in sync["written"]
    assert not (data_dir / "human_retrieval" / "eval_report.json").exists()
    assert sync["sqlite"]["ok"] is True
    assert sync["sqlite"]["skipped"] is False
    assert sync["sqlite"]["noop"] is False
    assert sync["sqlite"]["human_notes"] == 4
    assert sync["sqlite"]["human_games"] == 2
    assert sync["sqlite"]["human_events"] == 5
    assert sync["sqlite"]["notes_sha256"] == sync["notes_sha256"]
    assert sync["sqlite"]["unreviewed_games"] == ["GameB002"]

    meta = json.loads(
        (data_dir / "human_retrieval" / "dataset_meta.json").read_text(encoding="utf-8")
    )
    assert meta["dataset_sha256"] == sync["dataset_sha256"]
    assert meta["sources"][0]["notes_updated"] == "2026-12-28T13:30:00Z"
    assert meta["sources"][0]["file"] == "GameA001_white_20261228.json"

    after = hf.feedback_status()
    assert after["state"] == "needs_review"
    assert after["freshness"]["stale_targets"] == []
    assert after["freshness"]["p0_store"]["state"] == "fresh"
    assert after["freshness"]["sqlite_archive"]["state"] == "fresh"
    assert after["freshness"]["sqlite_archive"]["schema_version"] == "2"
    assert after["freshness"]["reviews"]["stale_reviews"] == {"GameB002": "review_missing"}
    assert after["counts"]["flagged_total"] == 2
    assert after["counts"]["commented_flags"] == 1
    assert after["counts"]["missing_flags"] == 1
    assert after["counts"]["comment_coverage"] == 0.5
    assert after["counts"]["unreviewed_games"] == ["GameB002"]
    assert after["counts"]["reviewed_games"] == 1
    assert after["counts"]["live_move_notes"] == 2
    assert after["counts"]["live_games_with_move_notes"] == 1
    assert after["counts"]["live_game_notes"] == 2
    assert after["counts"]["live_notes_covered_by_current_review"] == 1
    assert after["counts"]["reviewed_current_games"] == 0
    assert after["counts"]["llm_coded_notes_fresh"] == 0
    assert after["next_actions"] == ["review"]

    with_eval = hf.feedback_sync(include_eval=True)
    assert with_eval["status"] == "ok"
    assert with_eval["noop"] is False
    assert with_eval["eval_report"]["written"] is True
    assert with_eval["eval_report"]["dataset_sha256"] == with_eval["dataset_sha256"]
    assert list(with_eval["written"]) == ["eval_report"]
    assert with_eval["sqlite"]["ok"] is True and with_eval["sqlite"]["noop"] is True
    assert with_eval["sqlite"]["reason"] == "up_to_date"
    assert os.path.isfile(data_dir / "human_retrieval" / "eval_report.json")
    eval_doc = json.loads(
        (data_dir / "human_retrieval" / "eval_report.json").read_text(encoding="utf-8")
    )
    assert eval_doc["dataset_sha256"] == with_eval["dataset_sha256"]
    fresh = hf.feedback_status()
    assert fresh["freshness"]["p0_store"]["eval"]["state"] == "fresh"
    assert fresh["freshness"]["stale_targets"] == []


def test_status_detects_stale_artifacts_and_auto_refreshes_existing_eval(data_dir):
    assert hf.feedback_sync(include_eval=True)["status"] == "ok"
    # CP1: events are built from live human_notes, so a live note edit changes the dataset.
    notes_path = data_dir / "human_notes" / "GameA001.json"
    notes_doc = json.loads(notes_path.read_text(encoding="utf-8"))
    notes_doc["move_notes"].append(
        {
            "ply": 4,
            "san": "Nc6",
            "uci": "b8c6",
            "text": "nova poznamka po syncu",
            "created": "2026-12-28T15:00:00Z",
            "updated": "2026-12-28T15:00:00Z",
            "written_after_analysis": True,
            "engine_snapshot": {},
        }
    )
    notes_path.write_text(json.dumps(notes_doc, ensure_ascii=False), encoding="utf-8")

    stale = hf.feedback_status()
    assert stale["state"] == "stale"
    assert stale["freshness"]["p0_store"]["state"] == "stale"
    assert stale["freshness"]["p0_store"]["eval"]["state"] == "stale"
    assert stale["freshness"]["sqlite_archive"]["state"] == "stale"
    assert stale["freshness"]["stale_targets"] == ["p0", "p0.eval", "sqlite"]
    assert stale["next_actions"][0] == "sync"
    assert stale["dataset_sha256"] != stale["freshness"]["p0_store"]["dataset_sha256"]

    # Existing eval_report.json is refreshed even without include_eval.
    sync = hf.feedback_sync(include_eval=False)
    assert sync["status"] == "ok"
    assert sync["eval_report"]["written"] is True
    assert sync["eval_report"]["dataset_sha256"] == sync["dataset_sha256"]
    refreshed = hf.feedback_status()
    assert refreshed["freshness"]["stale_targets"] == []
    assert refreshed["freshness"]["p0_store"]["eval"]["state"] == "fresh"


def test_status_detects_notes_newer_than_review(data_dir):
    assert hf.feedback_sync()["status"] == "ok"
    notes_path = data_dir / "human_notes" / "GameA001.json"
    doc = json.loads(notes_path.read_text(encoding="utf-8"))
    doc["updated"] = "2026-12-28T15:00:00Z"
    notes_path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")

    status = hf.feedback_status()
    assert status["freshness"]["p0_store"]["state"] == "fresh"
    # Raw note change also changes the raw-notes content hash -> SQLite S-layer stale.
    sqlite_info = status["freshness"]["sqlite_archive"]
    assert sqlite_info["state"] == "stale"
    assert sqlite_info["reason"] == "notes_changed_since_sync"
    assert status["freshness"]["reviews"]["stale_reviews"] == {
        "GameA001": "notes_newer_than_review",
        "GameB002": "review_missing",
    }
    assert status["state"] == "stale"
    assert status["freshness"]["stale_targets"] == ["sqlite"]
    assert status["next_actions"] == ["sync", "review"]
    # After SQLite sync the raw notes are archived; the review is still pending.
    resynced = hf.feedback_sync()
    assert resynced["status"] == "ok" and resynced["sqlite"]["noop"] is False
    after_sync = hf.feedback_status()
    assert after_sync["freshness"]["sqlite_archive"]["state"] == "fresh"
    assert after_sync["freshness"]["stale_targets"] == []
    assert after_sync["state"] == "needs_review"
    assert after_sync["next_actions"] == ["review"]


def _table_names(db_path) -> list[str]:
    conn = sqlite3.connect(str(db_path))
    try:
        return sorted(
            row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
        )
    finally:
        conn.close()


def test_status_read_only_on_legacy_db_without_s_layer_tables(data_dir):
    conn = sqlite3.connect(str(data_dir / "analytics.db"))
    try:
        conn.execute(
            "CREATE TABLE games (game_id TEXT NOT NULL, color TEXT NOT NULL, "
            "file TEXT NOT NULL, ts INTEGER NOT NULL, PRIMARY KEY (game_id, color))"
        )
        conn.commit()
    finally:
        conn.close()
    before = _table_names(data_dir / "analytics.db")
    status = hf.feedback_status()
    sqlite_info = status["freshness"]["sqlite_archive"]
    assert sqlite_info["state"] == "stale"
    assert sqlite_info["reason"] == "s_layer_tables_missing"
    assert status["state"] == "stale"
    assert status["next_actions"] == ["sync", "review"]
    assert _table_names(data_dir / "analytics.db") == before  # status creates nothing


def test_search_live_bm25_filters_and_abstention(data_dir):
    out = hf.feedback_search("test")
    assert out["status"] == "ok"
    assert out["matched"] is True
    assert out["reason"] is None
    assert out["count"] == 1
    assert out["results"][0]["event_id"] == "GameA001:3"
    assert out["results"][0]["author_claim"]["text"] == "test note"
    assert out["dataset_sha256"]
    assert out["n_events"] == 5

    unnoted = hf.feedback_search("", filters={"has_note": False})
    assert unnoted["matched"] is True and unnoted["reason"] == "filter_only"
    assert [card["event_id"] for card in unnoted["results"]] == ["GameA001:5"]

    pattern_u = hf.feedback_search("", filters={"pattern": "U", "color": "white"})
    assert [card["event_id"] for card in pattern_u["results"]] == ["GameA001:5"]
    assert pattern_u["filters"] == {"pattern": "U", "color": "white"}

    black_only = hf.feedback_search("test", filters={"color": "black"})
    assert black_only["matched"] is False
    assert black_only["reason"] == "no_filter_match"

    abstain = hf.feedback_search("quantum xylophone")
    assert abstain["status"] == "ok"
    assert abstain["matched"] is False
    assert abstain["reason"] == "no_token_overlap"
    assert abstain["abstained"] is True

    empty = hf.feedback_search("")
    assert empty["matched"] is False
    assert empty["reason"] == "empty_query"
    assert empty["abstained"] is True

    bad_color = hf.feedback_search("test", filters={"color": "green"})
    assert bad_color["status"] == "error"
    assert bad_color["matched"] is False
    assert bad_color["reason"] == "invalid_filter"

    bad_bool = hf.feedback_search("test", filters={"has_note": "yes"})
    assert bad_bool["reason"] == "invalid_filter"

    unknown = hf.feedback_search("test", filters={"bogus": 1})
    assert unknown["status"] == "error"
    assert unknown["reason"] == "unknown_filter"
    assert unknown["unknown_filters"] == ["bogus"]

    no_data = hf.feedback_search("test", data_dir=str(data_dir / "missing"))
    assert no_data["matched"] is False
    assert no_data["reason"] == "no_events"
    assert no_data["n_events"] == 0
    assert not (data_dir / "missing").exists()


def test_gaps_returns_live_report_without_writing(data_dir):
    out = hf.feedback_gaps()
    assert out["status"] == "ok"
    assert out["dataset_sha256"]
    assert out["gap"]["schema"] == "human_feedback_gap_report_v1"
    assert out["gap"]["dataset_games"] == 2
    assert out["gap"]["totals"] == {
        "flagged_total": 2,
        "commented_flags": 1,
        "missing_flags": 1,
        "comment_coverage": 0.5,
    }
    game = out["gap"]["games"][0]
    assert game["game_id"] == "GameA001"
    assert [item["ply"] for item in game["missing_flags"]] == [5]
    assert game["game_note_present"] is True
    assert "flags=2" in out["summary"] and "missing=1" in out["summary"]
    assert not (data_dir / "human_retrieval").exists()
    assert not (data_dir / "analytics.db").exists()


@pytest.mark.asyncio
async def test_tool_dispatch_registry_and_audit(data_dir, monkeypatch):
    from lichess_analyzer_mcp.services import audit as audit_mod

    monkeypatch.setattr(audit_mod, "_write_entry", lambda entry: None)
    # Import the tool module directly: importing server.py would load the repo
    # .env into os.environ and leak API keys into later tests.
    from lichess_analyzer_mcp.app import app
    from lichess_analyzer_mcp.tools import human_feedback as _tool_module  # noqa: F401
    from lichess_analyzer_mcp.tools.human_feedback import lichess_human_feedback

    tools = [tool.name for tool in await app.list_tools()]
    assert "lichess_human_feedback" in tools
    schema = next(tool for tool in await app.list_tools() if tool.name == "lichess_human_feedback")
    props = schema.inputSchema["properties"]
    assert props["action"]["default"] == "status"
    assert "has_note" in props and "is_flag" in props and "include_eval" in props

    bad = await lichess_human_feedback(action="nope")
    assert bad["status"] == "error" and bad["reason"] == "invalid_action"
    assert bad["allowed_actions"] == ["status", "sync", "search", "gaps"]

    status = await lichess_human_feedback()
    assert status["action"] == "status" and status["state"] == "not_built"

    synced = await lichess_human_feedback(action="sync")
    assert synced["status"] == "ok" and synced["sqlite"]["ok"] is True
    assert (data_dir / "analytics.db").is_file()

    found = await lichess_human_feedback(
        action="search", query="test", top_k=3, has_note=True, is_flag=True
    )
    assert found["matched"] is True
    assert found["results"][0]["event_id"] == "GameA001:3"

    gaps = await lichess_human_feedback(action="gaps")
    assert gaps["status"] == "ok" and gaps["gap"]["totals"]["missing_flags"] == 1

    status_after = await lichess_human_feedback(action="STATUS")
    assert status_after["action"] == "status"
    assert status_after["freshness"]["p0_store"]["state"] == "fresh"


def test_sync_second_call_is_noop_with_zero_writes(data_dir):
    first = hf.feedback_sync(include_eval=True)
    assert first["noop"] is False
    db = data_dir / "analytics.db"
    meta_files = [
        data_dir / "human_retrieval" / name
        for name in (
            "events.jsonl",
            "games.jsonl",
            "gap_report.json",
            "dataset_meta.json",
            "eval_report.json",
        )
    ]
    before_mtimes = {path.name: path.stat().st_mtime_ns for path in meta_files}
    conn = sqlite3.connect(str(db))
    try:
        synced_ts_before = conn.execute(
            "SELECT value FROM store_meta WHERE key='human_feedback_synced_ts'"
        ).fetchone()[0]
    finally:
        conn.close()

    second = hf.feedback_sync(include_eval=True)
    assert second["status"] == "ok"
    assert second["noop"] is True
    assert second["written"] == {}
    assert second["sqlite"]["ok"] is True and second["sqlite"]["noop"] is True
    assert second["sqlite"]["reason"] == "up_to_date"
    assert second["eval_report"]["written"] is False
    assert second["eval_report"]["reason"] == "up_to_date"
    assert {path.name: path.stat().st_mtime_ns for path in meta_files} == before_mtimes
    conn = sqlite3.connect(str(db))
    try:
        synced_ts_after = conn.execute(
            "SELECT value FROM store_meta WHERE key='human_feedback_synced_ts'"
        ).fetchone()[0]
    finally:
        conn.close()
    assert synced_ts_after == synced_ts_before


def test_raw_note_edit_without_timestamp_change_marks_sqlite_stale(data_dir):
    assert hf.feedback_sync()["status"] == "ok"
    notes_path = data_dir / "human_notes" / "GameA001.json"
    doc = json.loads(notes_path.read_text(encoding="utf-8"))
    # Text edit keeps the ``updated`` timestamp: review-drift check cannot see it,
    # the content hash of raw notes must (P58 / GT-139).
    doc["move_notes"][0]["text"] = "tichá editace bez změny timestampu"
    notes_path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")

    # CP1: live note text feeds the event store, so the dataset hash changes too.
    stale = hf.feedback_status()
    assert stale["freshness"]["p0_store"]["state"] == "stale"
    sqlite_info = stale["freshness"]["sqlite_archive"]
    assert sqlite_info["state"] == "stale"
    assert sqlite_info["reason"] == "dataset_changed_since_sync"
    assert sqlite_info["matches_live"] is False
    assert sqlite_info["notes_matches_live"] is False
    assert stale["freshness"]["reviews"]["stale_reviews"] == {"GameB002": "review_missing"}
    assert stale["freshness"]["stale_targets"] == ["p0", "sqlite"]
    assert stale["state"] == "stale"
    assert stale["next_actions"] == ["sync", "review"]

    synced = hf.feedback_sync()
    assert synced["status"] == "ok" and synced["noop"] is False
    assert synced["written"]  # P0 store rebuilt with the edited live note
    assert synced["sqlite"]["noop"] is False
    conn = sqlite3.connect(str(data_dir / "analytics.db"))
    try:
        text = conn.execute(
            "SELECT text FROM human_notes WHERE note_id='GameA001:move:3'"
        ).fetchone()[0]
    finally:
        conn.close()
    assert text == "tichá editace bez změny timestampu"
    fresh = hf.feedback_status()
    assert fresh["freshness"]["sqlite_archive"]["state"] == "fresh"
    assert fresh["freshness"]["stale_targets"] == []


def test_search_top_k_clamp_is_reported(data_dir):
    high = hf.feedback_search("test", top_k=500)
    assert high["clamped"] == {"top_k": {"requested": 500, "applied": 50}}
    low = hf.feedback_search("test", top_k=0)
    assert low["clamped"] == {"top_k": {"requested": 0, "applied": 1}}
    assert len(low["results"]) <= 1
    plain = hf.feedback_search("test", top_k=3)
    assert "clamped" not in plain


def test_sync_sqlite_works_without_repo_root_on_sys_path(tmp_path):
    data = tmp_path / "data"
    _make_fixture(data)
    workdir = tmp_path / "elsewhere"
    workdir.mkdir()
    script = workdir / "run_sync.py"
    script.write_text(
        "import json\n"
        "from lichess_analyzer_mcp.services import human_feedback as hf\n"
        "r = hf.feedback_sync()\n"
        "print(json.dumps({'status': r['status'], 'sqlite': r['sqlite']}))\n",
        encoding="utf-8",
    )
    env = dict(os.environ)
    env["LICHESS_DATA_DIR"] = str(data)
    env.pop("LICHESS_ANALYTICS_DB", None)
    env["PYTHONIOENCODING"] = "utf-8"
    completed = subprocess.run(
        [sys.executable, "-X", "utf8", str(script)],
        cwd=str(workdir),
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert completed.returncode == 0, completed.stderr
    result = json.loads(completed.stdout.strip().splitlines()[-1])
    assert result["status"] == "ok"
    assert result["sqlite"]["ok"] is True
    assert result["sqlite"]["human_events"] == 5
