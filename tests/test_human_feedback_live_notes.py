"""CP1: live human_notes in retrieval, event semantics and status counts."""

from __future__ import annotations

import json
import os
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from lichess_analyzer_mcp.services import human_feedback as hf  # noqa: E402
from lichess_analyzer_mcp.services import human_feedback_retrieval as hfr  # noqa: E402
from lichess_analyzer_mcp.services import human_llm_cache as cache  # noqa: E402
from lichess_analyzer_mcp.services import human_review as hr  # noqa: E402
from scripts.analytics_db import sync_human_feedback  # noqa: E402

PGN = (
    '[Event "Test"]\n'
    '[TimeControl "180+2"]\n\n'
    "1. e4 { [%clk 0:03:00] } 1... e5 { [%clk 0:03:00] } "
    "2. Nf3 { [%clk 0:02:55] } 2... Nc6 { [%clk 0:02:55] } "
    "3. Bc4 { [%clk 0:02:50] } 3... Nf6 { [%clk 0:02:50] } *\n"
)


def _dirs(data):
    for name in ("reports", "human_notes", "pgn_cache", "human_review"):
        (data / name).mkdir(parents=True, exist_ok=True)


def _mv(ply, san, uci, text, *, snapshot=None, extra=None):
    note = {
        "ply": ply,
        "san": san,
        "uci": uci,
        "text": text,
        "created": "2026-12-29T10:00:00Z",
        "updated": "2026-12-29T10:00:00Z",
        "written_after_analysis": True,
        "engine_snapshot": snapshot if snapshot is not None else {},
    }
    if extra:
        note.update(extra)
    return note


def _write_live(data, gid, move_notes, game_notes=None, *, color=None):
    doc = {
        "schema": "human_notes_v1",
        "game_id": gid,
        "updated": "2026-12-29T10:00:00Z",
        "move_notes": move_notes,
        "game_notes": game_notes or [],
    }
    if color:
        doc["color"] = color
    (data / "human_notes" / f"{gid}.json").write_text(
        json.dumps(doc, ensure_ascii=False), encoding="utf-8"
    )


def _flag(ply, san, *, classification="inaccuracy", best="Bc4", patterns=None):
    return {
        "ply": ply,
        "move": san,
        "class": classification,
        "cp": 60,
        "best": best,
        "wp_loss": 0.1,
        "time_spent_s": 7.0,
        "clock_remaining_s": 170.0,
        "patterns": list(patterns or []),
    }


def _write_report_pgn(data, gid, *, color="white", flags=None):
    flags = flags or []
    report = {
        "compact": {
            "v": "3.0",
            "game": {
                "id": gid,
                "color": color,
                "result": "1-0",
                "opening": "Test Opening",
                "termination": "normal",
                "date": "2026-12-29",
                "tc": "180+2",
                "depth": 12,
            },
            "flags": flags,
        },
        "detailed": {
            "schema_version": "1.2",
            "color": color,
            "depth": {"depth": 12},
            "flagged_moves": [
                {
                    "ply": item["ply"],
                    "san": item.get("move", ""),
                    "classification": item.get("class"),
                    "cp_loss": item.get("cp", 0),
                    "best_move_san": item.get("best"),
                    "phase": "opening",
                    "engine_lines": [],
                }
                for item in flags
            ],
        },
    }
    (data / "reports" / f"single_game_{gid}_20261229_100000.json").write_text(
        json.dumps(report, ensure_ascii=False), encoding="utf-8"
    )
    (data / "pgn_cache" / f"{gid}.clocks.pgn").write_text(PGN, encoding="utf-8")


def _write_review(data, gid, *, color="white", notes, llm=None, report_name=None):
    review = {
        "schema": "human_review_v1",
        "version": "1.0",
        "generated": f"2026-12-29T10:0{len(notes)}:00Z",
        "status": "deterministic_only",
        "game_id": gid,
        "color": color,
        "source": {
            "notes": f"{gid}.json",
            "report": report_name or f"single_game_{gid}_20261229_100000.json",
            "pgn": f"{gid}.clocks.pgn",
            "notes_updated": "2026-12-29T10:00:00Z",
            "depth": None,
        },
        "engine_summary": {},
        "notes": notes,
        "game_notes": [],
        "llm": llm,
    }
    (data / "human_review" / f"{gid}_review.json").write_text(
        json.dumps(review, ensure_ascii=False), encoding="utf-8"
    )


def test_live_notes_game_without_review_is_indexed(tmp_path):
    data = tmp_path / "data"
    _dirs(data)
    _write_live(
        data,
        "GameL001",
        [_mv(3, "Nf3", "g1f3", "prvni poznamka"), _mv(5, "Bc4", "f1c4", "druha poznamka")],
        color="white",
    )
    _write_live(
        data,
        "GameL002",
        [_mv(1, "e4", "e2e4", "treti poznamka"), _mv(5, "Bc4", "f1c4", "ctvrta poznamka")],
        color="white",
    )
    _write_report_pgn(data, "GameL001", flags=[_flag(3, "Nf3", patterns=["T"])])
    _write_report_pgn(data, "GameL002", flags=[])
    _write_review(
        data,
        "GameL001",
        notes=[{"ply": 3, "comment": "prvni poznamka", "llm": None}],
    )

    events, games, sources, warnings = hfr.build_event_store(data)
    assert len(sources) == 1
    assert {g["game_id"] for g in games} == {"GameL001", "GameL002"}
    g2 = next(g for g in games if g["game_id"] == "GameL002")
    assert g2["has_review"] is False
    assert g2["source"]["review"] is None
    g1 = next(g for g in games if g["game_id"] == "GameL001")
    assert g1["has_review"] is True
    move_events = [e for e in events if e["kind"] != "game_note" and e["has_note"]]
    assert {(e["game_id"], e["ply"]) for e in move_events} == {
        ("GameL001", 3),
        ("GameL001", 5),
        ("GameL002", 1),
        ("GameL002", 5),
    }


def _texts_fixture(data, gid="GameT001"):
    _write_live(
        data,
        gid,
        [_mv(3, "Nf3", "g1f3", "MOVE_NOTE_AAA")],
        game_notes=[
            {
                "id": "game",
                "text": "GAME_NOTE_ZZZ",
                "created": "2026-12-29T10:00:00Z",
                "updated": "2026-12-29T10:00:00Z",
                "written_after_analysis": True,
            }
        ],
        color="white",
    )
    _write_report_pgn(data, gid, flags=[_flag(3, "Nf3", best="Bc4"), _flag(5, "Bc4", best="Nc3")])


def test_author_text_is_note_only_and_event_ids_unique(tmp_path):
    data = tmp_path / "data"
    _dirs(data)
    _texts_fixture(data)

    events, _games, _sources, _warnings = hfr.build_event_store(data)
    flag3 = next(e for e in events if e["event_id"] == "GameT001:3")
    assert flag3["author_text"] == "MOVE_NOTE_AAA"
    assert "GAME_NOTE_ZZZ" not in flag3["author_text"]
    assert flag3["author_claim"]["text"] == "MOVE_NOTE_AAA"
    assert "GAME_NOTE_ZZZ" not in flag3["author_claim"]["text"]
    assert flag3["author_claim"]["game_note"] == "GAME_NOTE_ZZZ"
    flag5 = next(e for e in events if e["event_id"] == "GameT001:5")
    assert flag5["has_note"] is False
    assert flag5["author_text"] == ""

    ids = [e["event_id"] for e in events]
    assert len(ids) == len(set(ids))
    move_plies = [e["ply"] for e in events if e["kind"] != "game_note"]
    assert len(move_plies) == len(set(move_plies))


def test_game_note_cards_and_search_default(tmp_path):
    data = tmp_path / "data"
    _dirs(data)
    _texts_fixture(data)

    events, _games, _sources, _warnings = hfr.build_event_store(data)
    gn = [e for e in events if e["kind"] == "game_note"]
    assert len(gn) == 1
    assert gn[0]["event_id"] == "GameT001:game:game"
    assert gn[0]["ply"] == 0
    assert gn[0]["fact_text"] == ""
    assert gn[0]["author_text"] == "GAME_NOTE_ZZZ"

    default = hfr.search_events(events, "GAME_NOTE_ZZZ")
    assert all(card["event_id"] != "GameT001:game:game" for card in default.get("results") or [])

    included = hfr.search_events(events, "GAME_NOTE_ZZZ", include_game_notes=True)
    assert any(card["event_id"] == "GameT001:game:game" for card in included["results"])

    by_kind = hfr.search_events(events, "", filters={"kind": "game_note"})
    assert by_kind["matched"] is True
    assert [card["event_id"] for card in by_kind["results"]] == ["GameT001:game:game"]


def test_black_ply_parity_and_out_of_range_note(tmp_path):
    data = tmp_path / "data"
    _dirs(data)
    gid = "GameB001"
    _write_live(
        data,
        gid,
        [
            _mv(4, "Nc6", "b8c6", "druhy tah cernym"),
            _mv(999, "", "", "poznamka mimo partii"),
        ],
        color="black",
    )
    _write_report_pgn(data, gid, color="black", flags=[])

    events, _games, _sources, warnings = hfr.build_event_store(data)
    expected_san = hr.parse_pgn(PGN)[4]["san"]
    assert expected_san == "Nc6"
    ev4 = next(e for e in events if e["event_id"] == f"{gid}:4")
    assert ev4["san"] == expected_san
    assert ev4["color"] == "black"
    assert ev4["has_note"] is True
    ev999 = next(e for e in events if e["event_id"] == f"{gid}:999")
    assert ev999["has_note"] is True
    assert ev999["author_text"] == "poznamka mimo partii"
    assert f"note_ply_out_of_range:{gid}:999" in warnings


def test_practice_attempt_ids_and_sqlite_sync(tmp_path):
    data = tmp_path / "data"
    _dirs(data)
    gid = "GameS001"
    text = "pokus o tah"
    _write_live(
        data,
        gid,
        [_mv(3, "Nf3", "g1f3", text, extra={"practice_attempt_ids": ["a1", "a2"]})],
        color="white",
    )
    _write_report_pgn(data, gid, flags=[_flag(3, "Nf3", patterns=["T"])])
    key = cache.cache_key(
        gid,
        3,
        text,
        codebook_version="v1",
        prompt_version=hr.LLM_PROMPT_VERSION,
        model="",
    )
    entry = cache.make_entry(
        {"ply": 3, "cause_codes": ["threat_avoidance"], "affect_markers": [], "claims": []},
        text,
        codebook_version="v1",
        prompt_version=hr.LLM_PROMPT_VERSION,
        model="",
        provider="Test",
        verifier_version=None,
        usage={},
        created_at="2026-12-29T10:00:00Z",
        attempts=1,
    )
    cache.save_cache_doc(
        data,
        gid,
        {"schema": cache.CACHE_SCHEMA, "game_id": gid, "entries": {key: entry}, "failures": {}},
    )

    events, _games, _sources, _warnings = hfr.build_event_store(data)
    ev = next(e for e in events if e["event_id"] == f"{gid}:3")
    assert ev["practice_attempt_ids"] == ["a1", "a2"]
    assert "a1" not in ev["author_text"]
    assert ev["analyst_interpretation"]["cause_codes"] == ["threat_avoidance"]

    db = tmp_path / "analytics.db"
    first = sync_human_feedback(str(db), str(data))
    assert first["ok"] is True and first["noop"] is False
    conn = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        row = conn.execute(
            "SELECT author_text, cause_codes_json, kind, ply FROM human_events WHERE event_id=?",
            (f"{gid}:3",),
        ).fetchone()
    finally:
        conn.close()
    assert row["author_text"] == text
    assert "threat_avoidance" in row["cause_codes_json"]
    assert row["kind"] == "flag" and row["ply"] == 3

    second = sync_human_feedback(str(db), str(data))
    assert second["ok"] is True and second["noop"] is True
    assert second["human_events"] == first["human_events"]


def test_llm_codes_only_when_fresh_and_matching(tmp_path):
    data = tmp_path / "data"
    _dirs(data)
    g1 = "GameR001"
    _write_live(
        data,
        g1,
        [_mv(3, "Nf3", "g1f3", "puvodni text"), _mv(5, "Bc4", "f1c4", "novy text")],
        color="white",
    )
    _write_report_pgn(data, g1, flags=[])
    _write_review(
        data,
        g1,
        notes=[
            {
                "ply": 3,
                "comment": "puvodni text",
                "llm": {"ply": 3, "cause_codes": ["tactical_oversight"]},
            },
            {
                "ply": 5,
                "comment": "stary text",
                "llm": {"ply": 5, "cause_codes": ["time_pressure"]},
            },
        ],
        llm={
            "provider": "Test",
            "model": "m",
            "codebook_version": "v1",
            "prompt_version": "hr-v1",
            "summary": "x",
        },
    )
    g2 = "GameR002"
    _write_live(data, g2, [_mv(3, "Nf3", "g1f3", "text bez llm")], color="white")
    _write_report_pgn(data, g2, flags=[])
    _write_review(
        data,
        g2,
        notes=[
            {
                "ply": 3,
                "comment": "text bez llm",
                "llm": {"ply": 3, "cause_codes": ["other"]},
            }
        ],
        llm=None,
    )

    events, _games, _sources, _warnings = hfr.build_event_store(data)
    by_id = {e["event_id"]: e for e in events}
    assert by_id[f"{g1}:3"]["analyst_interpretation"]["cause_codes"] == ["tactical_oversight"]
    assert by_id[f"{g1}:5"]["analyst_interpretation"]["cause_codes"] == []
    assert by_id[f"{g2}:3"]["analyst_interpretation"]["cause_codes"] == []

    status = hf.feedback_status(data_dir=str(data), db_path=str(tmp_path / "nodb.db"))
    counts = status["counts"]
    assert counts["stale_llm_excluded"] == 1
    assert counts["live_move_notes"] == 3
    assert counts["live_games_with_move_notes"] == 2
    assert counts["live_notes_covered_by_current_review"] == 2
    assert counts["reviewed_current_games"] == 1
    assert counts["llm_coded_notes_fresh"] == 0


def test_status_counts_live_notes_fixture(tmp_path):
    data = tmp_path / "data"
    _dirs(data)
    _write_live(
        data,
        "GameC001",
        [
            _mv(3, "Nf3", "g1f3", "prvni"),
            _mv(5, "Bc4", "f1c4", "druha"),
            _mv(7, "", "", "   "),
        ],
        color="white",
    )
    _write_live(
        data,
        "GameC002",
        [_mv(3, "Nf3", "g1f3", "treti"), _mv(5, "Bc4", "f1c4", "ctvrta")],
        color="white",
    )
    _write_live(
        data,
        "GameC003",
        [],
        game_notes=[
            {
                "id": "game",
                "text": "jen celkova poznamka",
                "created": "2026-12-29T10:00:00Z",
                "updated": "2026-12-29T10:00:00Z",
                "written_after_analysis": True,
            }
        ],
    )
    _write_review(
        data,
        "GameC001",
        notes=[
            {"ply": 3, "comment": "prvni", "llm": None},
            {"ply": 5, "comment": "druha", "llm": None},
        ],
    )

    status = hf.feedback_status(data_dir=str(data), db_path=str(tmp_path / "nodb.db"))
    counts = status["counts"]
    for key in (
        "note_files",
        "reviewed_games",
        "events",
        "flagged_total",
        "commented_flags",
        "missing_flags",
        "comment_coverage",
        "unreviewed_games",
    ):
        assert key in counts
    assert counts["note_files"] == 3
    assert counts["reviewed_games"] == 1
    assert counts["events"] > 0
    assert counts["live_move_notes"] == 4
    assert counts["live_games_with_move_notes"] == 2
    assert counts["live_game_notes"] == 1
    assert counts["reviewed_current_games"] == 1
    assert counts["live_notes_covered_by_current_review"] == 2
    assert counts["llm_coded_notes_fresh"] == 0
    assert counts["llm_coded_games"] == 0
    assert counts["stale_llm_excluded"] == 0
    assert not (data / "human_llm_cache").exists()
