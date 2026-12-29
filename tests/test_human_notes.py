"""Human-feedback capture: human_notes_v1 service + bridge notes endpoints."""

from __future__ import annotations

import json
import os
import sqlite3
import sys
import threading
import urllib.error
import urllib.request

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from lichess_analyzer_mcp.services import human_notes as hn  # noqa: E402
from scripts.bridge import BridgeServer  # noqa: E402

TOKEN = "test-token"
GAME = "WiRmSpup"


def _report(game_id: str = GAME, color: str = "black", depth: int = 16) -> dict:
    return {
        "compact": {
            "v": "3.0",
            "game": {"id": game_id, "color": color, "result": "1-0", "depth": depth},
            "summary": {"acpl": 332.0, "acc": 75.8, "src": "d16n400000_h256_live"},
            "flags": [
                {
                    "ply": 44,
                    "move": "Ne5",
                    "class": "blunder",
                    "cp": 644,
                    "best": "Bc7",
                    "wp_loss": 0.621,
                    "eval_after_mover_cp": -506,
                    "game_impact": "winning_to_losing",
                }
            ],
            "patterns": [],
            "patterns_meta": {"detector_version": "DBCL-20261117-dev"},
            "llm": {"status": "degraded", "provider": "deterministic"},
        },
        "detailed": {
            "schema_version": "1.2",
            "color": color,
            "depth": {"depth": depth},
            "engine": {"depth": depth, "hash_mb": 256, "threads": 1},
            "analysis": {"run_id": "run-abc-123", "phase_stats": {}},
            "flagged_moves": [
                {
                    "ply": 44,
                    "san": "Ne5",
                    "uci": "g6e5",
                    "classification": "blunder",
                    "cp_loss": 644.0,
                    "eval_before_mover_cp": 125.0,
                    "eval_after_mover_cp": -506.0,
                    "best_move_san": "Bc7",
                    "wp_loss": 0.621,
                    "game_impact": "winning_to_losing",
                    "phase": "middlegame",
                    "eval_source": "stockfish_d16_test",
                    "engine_lines": [
                        {"rank": 1, "san": "Bc7", "eval_cp": 138, "pv": ["Bc7", "Rae1"]}
                    ],
                }
            ],
            "game": {"opening_eco": "C55"},
        },
    }


def _call(base: str, path: str, method: str = "GET", body=None, token: str | None = TOKEN):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(base + path, data=data, method=method)
    if data is not None:
        request.add_header("Content-Type", "application/json")
    if token:
        request.add_header("X-Bridge-Token", token)
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        try:
            return exc.code, json.loads(raw)
        except json.JSONDecodeError:
            return exc.code, raw


@pytest.fixture
def notes_bridge(tmp_path):
    reports = tmp_path / "reports"
    reports.mkdir()
    (reports / f"single_game_{GAME}_20261228_100834.json").write_text(
        json.dumps(_report(), ensure_ascii=False), encoding="utf-8"
    )
    notes_dir = tmp_path / "human_notes"
    server = BridgeServer(
        ("127.0.0.1", 0),
        token=TOKEN,
        reports_dir=str(reports),
        runner=lambda *a, **k: {},
        timeline_runner=lambda *a, **k: {},
        analytics_path=str(tmp_path / "analytics.db"),
        notes_dir=str(notes_dir),
    )
    thread = threading.Thread(
        target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True
    )
    thread.start()
    host, port = server.server_address[:2]
    yield {
        "base": f"http://{host}:{port}",
        "notes_dir": notes_dir,
        "server": server,
    }
    server.shutdown()
    server.server_close()


def test_apply_note_upsert_update_delete_and_validation():
    doc = hn.empty_notes(GAME)
    now = "2026-12-28T10:00:00Z"
    snap = {"color": "black", "depth": 16, "classification": "blunder", "cp_loss": 644.0}
    doc = hn.apply_note(
        doc,
        {
            "kind": "move",
            "ply": 44,
            "san": "Ne5",
            "uci": "g6e5",
            "text": "  chyba  ",
            "written_after_analysis": True,
        },
        engine_snapshot=snap,
        now=now,
    )
    note = doc["move_notes"][0]
    assert note["text"] == "chyba" and note["created"] == now
    assert note["engine_snapshot"]["cp_loss"] == 644.0
    # Update keeps created and preserves the snapshot when none is supplied.
    doc = hn.apply_note(
        doc,
        {"kind": "move", "ply": 44, "text": "opraveno"},
        engine_snapshot=None,
        now="2026-12-28T10:05:00Z",
    )
    assert len(doc["move_notes"]) == 1
    assert doc["move_notes"][0]["created"] == now
    assert doc["move_notes"][0]["updated"] == "2026-12-28T10:05:00Z"
    assert doc["move_notes"][0]["engine_snapshot"]["cp_loss"] == 644.0
    # Empty text deletes.
    doc = hn.apply_note(doc, {"kind": "move", "ply": 44, "text": "   "}, now=now)
    assert doc["move_notes"] == []
    # Game note roundtrip.
    doc = hn.apply_note(doc, {"kind": "game", "id": "game", "text": "pocity"}, now=now)
    assert doc["game_notes"][0]["id"] == "game"
    doc = hn.apply_note(doc, {"kind": "game", "id": "game", "text": ""}, now=now)
    assert doc["game_notes"] == []


@pytest.mark.parametrize(
    ("payload", "code"),
    [
        ({"kind": "nope", "text": "x"}, "invalid_note_kind"),
        ({"kind": "move", "ply": 44, "text": "x", "extra": 1}, "unknown_note_field"),
        ({"kind": "move", "ply": 0, "text": "x"}, "invalid_ply"),
        ({"kind": "move", "ply": True, "text": "x"}, "invalid_ply"),
        ({"kind": "move", "ply": 44, "text": 5}, "invalid_text"),
        ({"kind": "move", "ply": 44, "text": "x" * (hn.NOTE_TEXT_MAX + 1)}, "note_too_long"),
        ({"kind": "move", "ply": 44, "text": "x", "san": "not-a-move"}, "invalid_san"),
        ({"kind": "move", "ply": 44, "text": "x", "uci": "zz99"}, "invalid_uci"),
        (
            {"kind": "move", "ply": 44, "text": "x", "written_after_analysis": "yes"},
            "invalid_boolean",
        ),
        ({"kind": "game", "id": "bad id!", "text": "x"}, "invalid_game_note_id"),
    ],
)
def test_apply_note_rejects_bad_payloads(payload, code):
    doc = hn.empty_notes(GAME)
    with pytest.raises(hn.NotesError) as exc:
        hn.apply_note(doc, payload)
    assert exc.value.code == code


def test_bridge_notes_roundtrip_snapshot_schema_and_delete(notes_bridge):
    base = notes_bridge["base"]
    status, doc = _call(base, f"/games/{GAME}/notes")
    assert status == 200
    assert doc == {
        "schema": "human_notes_v1",
        "game_id": GAME,
        "updated": "",
        "game_notes": [],
        "move_notes": [],
    }

    status, doc = _call(
        base,
        f"/games/{GAME}/notes?color=black&depth=16",
        method="POST",
        body={
            "kind": "move",
            "ply": 44,
            "san": "Ne5",
            "uci": "g6e5",
            "text": "Chtěl jsem tempo na dámu, přehlédl jsem Qxd5+.",
            "written_after_analysis": True,
        },
    )
    assert status == 200
    assert len(doc["move_notes"]) == 1
    note = doc["move_notes"][0]
    assert note["ply"] == 44 and note["san"] == "Ne5" and note["uci"] == "g6e5"
    snap = note["engine_snapshot"]
    assert snap["classification"] == "blunder"
    assert snap["cp_loss"] == 644.0
    assert snap["best_move_san"] == "Bc7"
    assert snap["wp_loss"] == 0.621
    assert snap["eval_before_mover_cp"] == 125.0
    assert snap["eval_after_mover_cp"] == -506.0
    assert snap["color"] == "black" and snap["depth"] == 16
    assert snap["run_id"] == "run-abc-123"
    assert snap["eval_source"] == "stockfish_d16_test"
    assert snap["source_report"] == f"single_game_{GAME}_20261228_100834.json"
    assert doc["updated"].endswith("Z")

    stored = json.loads((notes_bridge["notes_dir"] / f"{GAME}.json").read_text(encoding="utf-8"))
    assert stored == doc
    jsonschema = pytest.importorskip("jsonschema")
    schema = json.load(open(os.path.join(ROOT, "schemas", "human_notes_v1.json"), encoding="utf-8"))
    jsonschema.validate(doc, schema)

    # Upsert the same ply with a color that does not match the report: no new
    # snapshot is invented, the existing one is preserved.
    created = note["created"]
    status, doc = _call(
        base,
        f"/games/{GAME}/notes?color=white",
        method="POST",
        body={"kind": "move", "ply": 44, "text": "Upravený komentář."},
    )
    assert status == 200 and len(doc["move_notes"]) == 1
    assert doc["move_notes"][0]["text"] == "Upravený komentář."
    assert doc["move_notes"][0]["created"] == created
    assert doc["move_notes"][0]["engine_snapshot"]["cp_loss"] == 644.0
    assert doc["move_notes"][0]["san"] == "Ne5"  # preserved from existing note

    # Note on a game without a report: saved, snapshot null.
    status, doc = _call(
        base,
        "/games/ZZZZZZZZ/notes",
        method="POST",
        body={"kind": "move", "ply": 12, "san": "Ng8", "uci": "f6g8", "text": "test"},
    )
    assert status == 200 and doc["move_notes"][0]["engine_snapshot"] is None

    # Game note upsert + delete.
    status, doc = _call(
        base,
        f"/games/{GAME}/notes",
        method="POST",
        body={"kind": "game", "id": "game", "text": "Co si odnáším: plán."},
    )
    assert status == 200 and doc["game_notes"][0]["text"] == "Co si odnáším: plán."
    assert doc["game_notes"][0]["written_after_analysis"] is True
    jsonschema.validate(doc, schema)
    status, doc = _call(
        base,
        f"/games/{GAME}/notes",
        method="POST",
        body={"kind": "game", "id": "game", "text": ""},
    )
    assert status == 200 and doc["game_notes"] == []
    status, doc = _call(
        base,
        f"/games/{GAME}/notes",
        method="POST",
        body={"kind": "move", "ply": 44, "text": ""},
    )
    assert status == 200 and doc["move_notes"] == []


def test_notes_post_syncs_human_archive_tables(notes_bridge, tmp_path):
    base = notes_bridge["base"]
    status, _ = _call(
        base,
        f"/games/{GAME}/notes?color=black&depth=16",
        method="POST",
        body={
            "kind": "move",
            "ply": 44,
            "san": "Ne5",
            "uci": "g6e5",
            "text": "sync test",
            "written_after_analysis": True,
        },
    )
    assert status == 200
    status, _ = _call(
        base,
        f"/games/{GAME}/notes",
        method="POST",
        body={"kind": "game", "id": "game", "text": "game takeaway"},
    )
    assert status == 200
    with sqlite3.connect(str(tmp_path / "analytics.db")) as conn:
        conn.row_factory = sqlite3.Row
        notes = [dict(row) for row in conn.execute("SELECT * FROM human_notes").fetchall()]
        games = [dict(row) for row in conn.execute("SELECT * FROM human_games").fetchall()]
        events = conn.execute("SELECT COUNT(*) FROM human_events").fetchone()[0]
    assert len(notes) == 2
    move = next(n for n in notes if n["kind"] == "move")
    assert move["game_id"] == GAME and move["color"] == "black" and move["ply"] == 44
    assert move["text"] == "sync test"
    assert move["snapshot_classification"] == "blunder"
    assert move["snapshot_cp_loss"] == 644.0
    game_note = next(n for n in notes if n["kind"] == "game")
    assert game_note["text"] == "game takeaway"
    assert len(games) == 1
    assert games[0]["game_id"] == GAME and games[0]["color"] == "black"
    assert games[0]["stale_review"] == 1 and games[0]["stale_reason"] == "review_missing"
    assert games[0]["game_note_text"] == "game takeaway"
    # CP1: live notes produce events even without a review (move flag + game_note card).
    assert events == 2
    status, human = _call(base, "/analytics/human")
    assert status == 200
    assert human["schema_version"] == "2"
    assert human["notes"]["total"] == 2
    assert human["unreviewed_games"] == [GAME]
    assert human["stale_reviews"] == {GAME: "review_missing"}


def test_bridge_notes_auth_validation_limits_and_corruption(notes_bridge):
    base = notes_bridge["base"]
    status, body = _call(base, f"/games/{GAME}/notes", token=None)
    assert status == 401 and body["error"] == "unauthorized"
    status, body = _call(
        base,
        f"/games/{GAME}/notes",
        method="POST",
        token=None,
        body={"kind": "game", "text": "x"},
    )
    assert status == 401
    status, body = _call(base, "/games/BAD!/notes")
    assert status == 400 and body["error"] == "invalid_game_id"
    status, body = _call(
        base,
        f"/games/{GAME}/notes",
        method="POST",
        body={"kind": "move", "ply": 44, "text": "x" * 4001},
    )
    assert status == 400 and body["error"] == "note_too_long"
    status, body = _call(
        base,
        f"/games/{GAME}/notes",
        method="POST",
        body={"kind": "move", "ply": 44, "text": "x", "junk": True},
    )
    assert status == 400 and body["error"] == "unknown_note_field"
    # The notes route accepts up to 16 KB even though /jobs stays at 4 KB.
    status, body = _call(
        base,
        f"/games/{GAME}/notes",
        method="POST",
        body={"kind": "game", "text": "x" * 5000},
    )
    assert status == 400 and body["error"] == "note_too_long"
    status, body = _call(
        base,
        f"/games/{GAME}/notes",
        method="POST",
        body={"kind": "game", "text": "x" * 17000},
    )
    assert status == 413 and body["max"] == 16384
    # Corrupt store is reported, never silently overwritten.
    notes_bridge["notes_dir"].mkdir(parents=True, exist_ok=True)
    (notes_bridge["notes_dir"] / f"{GAME}.json").write_text("{bad json", encoding="utf-8")
    status, body = _call(base, f"/games/{GAME}/notes")
    assert status == 500 and body["error"] == "notes_store_corrupt"
