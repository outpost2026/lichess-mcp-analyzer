"""Tests for the local browser bridge (phase 1 of the add-on plan).

The pipeline runner is injected, so these tests never start Stockfish.
"""

from __future__ import annotations

import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from scripts import bridge as bridge_module  # noqa: E402
from lichess_analyzer_mcp.services.narrative_v2 import (  # noqa: E402
    narrative_contract_identity,
)
from scripts.bridge import (  # noqa: E402  (sys.path must be set first)
    BridgeServer,
    JobStore,
    _card_from_compact,
    _speed_from_tc,
    find_existing,
    report_filename,
)

TOKEN = "test-token"


def _block(game_id, color, llm):
    return {
        "compact": {
            "v": "2.9",
            "game": {
                "id": game_id,
                "color": color,
                "result": "1-0",
                "opening": "Test Opening",
                "tc": "180+2",
                "date": "2026-12-03",
                "depth": 14,
            },
            "summary": {
                "acpl": 20.0,
                "acc": 97.0,
                "src": "d14n150k_h64_live",
                "acc_warning": "contains_blunder",
                "phases": {
                    "opening": [10.0, 5],
                    "middlegame": [30.0, 5],
                    "endgame": [None, 0],
                },
            },
            "flags": [
                {
                    "ply": 9,
                    "move": "d4",
                    "class": "inaccuracy",
                    "cp": 60,
                    "best": "Ne5",
                    "game_impact": "equal_to_equal",
                },
                {
                    "ply": 15,
                    "move": "h3",
                    "class": "blunder",
                    "cp": 400,
                    "best": "Qd2",
                    "game_impact": "equal_to_losing",
                },
            ],
            "patterns": [],
            "patterns_meta": {"detector_version": "DBCL-20261117-dev"},
            "llm": {
                "status": "ok" if llm else "degraded",
                "provider": "test" if llm else "deterministic",
                "reason": None if llm else "llm_disabled",
            },
        },
        "detailed": {
            "schema_version": "1.2",
            "pipeline": {
                "analysis": "complete",
                "coaching": "llm" if llm else "deterministic_fallback",
            },
            "engine": {"depth": 14, "hash_mb": 64, "threads": 4},
            "timings": {"engine_timeouts": 0},
            "analysis": {
                "run_id": "134de57d58c889ad",
                "evaluation_errors": 0,
                "phase_stats": {
                    "opening": {"acpl": 10.0, "move_count": 10, "flagged": 5},
                    "middlegame": {"acpl": 30.0, "move_count": 8, "flagged": 5},
                    "endgame": {"acpl": None, "move_count": 4, "flagged": 0},
                },
            },
            "game": {"opening_eco": "C42"},
        },
    }


def _payload(game_id, color, llm):
    if color == "both":
        return {
            "white": _block(game_id, "white", llm),
            "black": _block(game_id, "black", llm),
        }
    return _block(game_id, color, llm)


def _write_report(directory, game_id, color="white", llm=False, stamp="20260101_000000"):
    name = f"single_game_{game_id}_{stamp}.json"
    with open(os.path.join(str(directory), name), "w", encoding="utf-8") as fh:
        json.dump(_payload(game_id, color, llm), fh)
    return name


def _write_recommendation_report(
    directory,
    game_id,
    *,
    color="white",
    pattern_id="T",
    sev="high",
    detector="DBCL-20261117-dev",
    moves_analyzed=10,
    flags=None,
    stamp="20260101_000000",
):
    block = _block(game_id, color, False)
    compact = block["compact"]
    compact["v"] = "3.0"
    compact["summary"]["moves_analyzed"] = moves_analyzed
    compact["summary"]["phases"] = {
        "opening": [10.0, 0, 10],
        "middlegame": [30.0, 0, 5],
        "endgame": [None, 0, 0],
    }
    compact["flags"] = flags or []
    compact["patterns"] = [
        {
            "id": pattern_id,
            "nm": "unseen_threat",
            "mit": "check",
            "conf": 0.8,
            "freq": 1,
            "sev": sev,
            "plie": [12],
            "support": 1.0,
            "pv_coverage": 0.0,
        }
    ]
    compact["patterns_meta"] = {"detector_version": detector}
    name = f"single_game_{game_id}_{stamp}.json"
    with open(os.path.join(str(directory), name), "w", encoding="utf-8") as fh:
        json.dump(block, fh)
    return name


def _fake_runner(game_id, color, llm, out_path, depth=14):
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(_payload(game_id, color, llm), fh)
    return {
        "file": os.path.basename(out_path),
        "bytes": os.path.getsize(out_path),
        "partial": False,
    }


def _fake_timeline(game_id, depth=14):
    return {
        "schema": "game_full",
        "v": "1.0",
        "pov": "white",
        "game": {"id": game_id},
        "status": "complete",
        "plies": [],
    }


@pytest.fixture
def bridge(tmp_path):
    calls: list[tuple[str, int]] = []

    def timeline_runner(game_id, depth=14):
        calls.append((game_id, int(depth)))
        return _fake_timeline(game_id, depth)

    server = BridgeServer(
        ("127.0.0.1", 0),
        token=TOKEN,
        reports_dir=str(tmp_path),
        runner=_fake_runner,
        timeline_runner=timeline_runner,
        analytics_path=str(tmp_path / "analytics.db"),
    )
    thread = threading.Thread(
        target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True
    )
    thread.start()
    host, port = server.server_address[:2]
    yield {
        "base": f"http://{host}:{port}",
        "dir": str(tmp_path),
        "server": server,
        "timeline_calls": calls,
    }
    server.shutdown()
    server.server_close()


def call(base, path, method="GET", body=None, token=None, origin=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(base + path, data=data, method=method)
    if data is not None:
        request.add_header("Content-Type", "application/json")
    if token:
        request.add_header("X-Bridge-Token", token)
    if origin:
        request.add_header("Origin", origin)
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            raw = response.read()
            headers = dict(response.headers)
            if "application/json" in (response.headers.get("Content-Type") or ""):
                return response.status, json.loads(raw), headers
            return response.status, raw, headers
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        try:
            return exc.code, json.loads(raw), dict(exc.headers)
        except json.JSONDecodeError:
            return exc.code, raw, dict(exc.headers)


def wait_done(base, job_id, timeout=10.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        status, payload, _ = call(base, f"/jobs/{job_id}", token=TOKEN)
        assert status == 200
        if payload["state"] in ("done", "error"):
            return payload
        time.sleep(0.02)
    raise AssertionError("job did not finish in time")


# --------------------------------------------------------------------------- #
# auth and routing
# --------------------------------------------------------------------------- #


def test_health_is_open(bridge):
    status, payload, _ = call(bridge["base"], "/health")
    assert status == 200
    assert payload["ok"] is True
    assert payload["queue"] == 0


def test_post_without_token_is_401(bridge):
    status, payload, _ = call(bridge["base"], "/jobs", method="POST", body={"game_id": "abcd1234"})
    assert status == 401
    assert payload["error"] == "unauthorized"


def test_foreign_origin_is_403(bridge):
    status, payload, _ = call(
        bridge["base"],
        "/jobs",
        method="POST",
        body={"game_id": "abcd1234"},
        token=TOKEN,
        origin="https://evil.example",
    )
    assert status == 403
    assert payload["error"] == "origin_forbidden"


def test_lichess_origin_is_allowed(bridge):
    status, payload, _ = call(
        bridge["base"],
        "/jobs",
        method="POST",
        body={"game_id": "abcd1234"},
        token=TOKEN,
        origin="https://lichess.org",
    )
    assert status == 202
    assert payload["job_id"]


def test_extension_origin_is_allowed(bridge):
    status, _, _ = call(
        bridge["base"],
        "/health",
        origin="chrome-extension://abcdefghijklmnop",
    )
    assert status == 200


@pytest.mark.parametrize("game_id", ["", "abc", "abcdefghi", "abcd-123", "abcd 1234"])
def test_invalid_game_id_is_400(bridge, game_id):
    status, payload, _ = call(
        bridge["base"], "/jobs", method="POST", body={"game_id": game_id}, token=TOKEN
    )
    assert status == 400
    assert payload["error"] == "invalid_game_id"


def test_invalid_color_is_400(bridge):
    status, payload, _ = call(
        bridge["base"],
        "/jobs",
        method="POST",
        body={"game_id": "abcd1234", "color": "green"},
        token=TOKEN,
    )
    assert status == 400
    assert payload["error"] == "invalid_color"


def test_unknown_route_is_404(bridge):
    status, payload, _ = call(bridge["base"], "/nope")
    assert status == 404


# --------------------------------------------------------------------------- #
# job lifecycle
# --------------------------------------------------------------------------- #


def test_job_runs_and_file_is_served(bridge):
    status, created, _ = call(
        bridge["base"],
        "/jobs",
        method="POST",
        body={"game_id": "abcd1234", "color": "white"},
        token=TOKEN,
    )
    assert status == 202
    assert created["state"] == "queued"

    payload = wait_done(bridge["base"], created["job_id"])
    assert payload["state"] == "done"
    result = payload["result"]
    assert result["game_id"] == "abcd1234"
    assert result["color"] == "white"
    assert result["bytes"] > 0
    assert os.path.isfile(os.path.join(bridge["dir"], result["file"]))

    status, body, headers = call(bridge["base"], f"/files/{result['file']}?token={TOKEN}")
    assert status == 200
    assert body["compact"]["game"]["id"] == "abcd1234"
    assert "attachment" in headers.get("Content-Disposition", "")


def test_llm_flag_is_passed_through(bridge):
    status, created, _ = call(
        bridge["base"],
        "/jobs",
        method="POST",
        body={"game_id": "abcd1234", "color": "both", "llm": True},
        token=TOKEN,
    )
    assert status == 202
    payload = wait_done(bridge["base"], created["job_id"])
    assert payload["result"]["llm"] is True
    assert payload["result"]["color"] == "both"


def test_second_request_is_queued_not_parallel(bridge):
    created = []
    for game_id in ("abcd1234", "abcd1235"):
        status, payload, _ = call(
            bridge["base"], "/jobs", method="POST", body={"game_id": game_id}, token=TOKEN
        )
        assert status == 202
        created.append(payload["job_id"])
    for job_id in created:
        assert wait_done(bridge["base"], job_id)["state"] == "done"
    assert len([name for name in os.listdir(bridge["dir"]) if name.endswith(".json")]) == 2


def test_queue_full_is_409(tmp_path):
    server = BridgeServer(
        ("127.0.0.1", 0),
        token=TOKEN,
        reports_dir=str(tmp_path),
        runner=_fake_runner,
        max_queue=0,
    )
    thread = threading.Thread(
        target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True
    )
    thread.start()
    host, port = server.server_address[:2]
    try:
        status, payload, _ = call(
            f"http://{host}:{port}",
            "/jobs",
            method="POST",
            body={"game_id": "abcd1234"},
            token=TOKEN,
        )
        assert status == 409
        assert payload["error"] == "queue_full"
    finally:
        server.shutdown()
        server.server_close()


# --------------------------------------------------------------------------- #
# dedup and files
# --------------------------------------------------------------------------- #


def test_existing_report_is_deduped(bridge):
    name = "single_game_abcd1234_20260101_000000.json"
    path = os.path.join(bridge["dir"], name)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump({"game": "abcd1234"}, fh)

    status, payload, _ = call(
        bridge["base"], "/jobs", method="POST", body={"game_id": "abcd1234"}, token=TOKEN
    )
    assert status == 202
    assert payload["dedup"] == name
    assert payload["job_id"] is None
    assert payload["result"]["file"] == name


def test_force_bypasses_dedup(bridge):
    name = "single_game_abcd1234_20260101_000000.json"
    with open(os.path.join(bridge["dir"], name), "w", encoding="utf-8") as fh:
        json.dump({"game": "abcd1234"}, fh)

    status, payload, _ = call(
        bridge["base"],
        "/jobs",
        method="POST",
        body={"game_id": "abcd1234", "force": True},
        token=TOKEN,
    )
    assert status == 202
    assert payload["dedup"] is None
    assert payload["job_id"]


def test_dedup_respects_perspective(bridge):
    name = _write_report(bridge["dir"], "abcd1234", "white")

    status, payload, _ = call(
        bridge["base"],
        "/jobs",
        method="POST",
        body={"game_id": "abcd1234", "color": "black"},
        token=TOKEN,
    )
    assert status == 202
    assert payload["dedup"] is None, "a white report must not answer a black request"
    assert payload["job_id"]
    wait_done(bridge["base"], payload["job_id"])

    status, payload, _ = call(
        bridge["base"],
        "/jobs",
        method="POST",
        body={"game_id": "abcd1234", "color": "white"},
        token=TOKEN,
    )
    assert status == 202
    assert payload["dedup"] == name


def test_dedup_requires_both_colours(bridge):
    _write_report(bridge["dir"], "abcd1234", "white")

    status, payload, _ = call(
        bridge["base"],
        "/jobs",
        method="POST",
        body={"game_id": "abcd1234", "color": "both"},
        token=TOKEN,
    )
    assert status == 202
    assert payload["dedup"] is None


def test_dedup_respects_llm_flag(bridge):
    name = _write_report(bridge["dir"], "abcd1234", "white", llm=False)

    status, payload, _ = call(
        bridge["base"],
        "/jobs",
        method="POST",
        body={"game_id": "abcd1234", "color": "white", "llm": False},
        token=TOKEN,
    )
    assert status == 202
    assert payload["dedup"] == name

    status, payload, _ = call(
        bridge["base"],
        "/jobs",
        method="POST",
        body={"game_id": "abcd1234", "color": "white", "llm": True},
        token=TOKEN,
    )
    assert status == 202
    assert payload["dedup"] is None, "a deterministic report must not answer an LLM request"


# --------------------------------------------------------------------------- #
# card
# --------------------------------------------------------------------------- #


def test_job_result_contains_card(bridge):
    status, created, _ = call(
        bridge["base"],
        "/jobs",
        method="POST",
        body={"game_id": "abcd1234", "color": "white"},
        token=TOKEN,
    )
    assert status == 202
    result = wait_done(bridge["base"], created["job_id"])["result"]
    card = result["card"]["white"]
    assert card["game_id"] == "abcd1234"
    assert card["accuracy"] == 97.0
    assert card["acpl"] == 20.0
    assert card["acpl_clean"] == 20.0
    assert card["acpl_clean_excluded"] == 0
    assert card["phases_clean"] == {}
    assert card["phases"]["opening"] == [10.0, 5]
    assert "endgame" not in card["phases"], "a phase with zero moves has no rating"
    assert card["flags"] == {"total": 2, "blunder": 1, "mistake": 0, "inaccuracy": 1}
    assert card["impact_counts"] == {"equal_to_equal": 1, "equal_to_losing": 1}
    assert card["warning"] == "contains_blunder"
    assert card["speed"] == "blitz"
    assert card["engine_policy"] == "d14n150k_h64_live"
    assert card["detector_version"] == "DBCL-20261117-dev"
    assert card["depth"] == 14
    assert card["hash_mb"] == 64
    assert card["threads"] == 4
    assert card["engine_timeouts"] == 0
    assert card["evaluation_errors"] == 0
    assert card["mate_flags"] == 0
    assert card["eco"] == "C42"
    assert card["phases_full"]["opening"] == {"acpl": 10.0, "moves": 10, "flagged": 5}
    assert card["phases_full"]["endgame"]["moves"] == 4, "zero-flag phase must be kept"
    assert card["top_error"]["move"] == "h3"
    assert card["top_error"]["cp_loss"] == 400


def test_card_mate_flags_and_provenance():
    block = _block("abcd1234", "black", False)
    block["compact"]["summary"]["acpl"] = 500.0
    block["compact"]["summary"]["acc_warning"] = "contains_mate_level_outlier"
    block["compact"]["flags"].append(
        {"ply": 70, "move": "Qh8", "class": "blunder", "cp": 9300, "best": "Ke7"}
    )
    block["detailed"]["analysis"]["moves_analyzed"] = 20
    card = _card_from_compact(block["compact"], block["detailed"])
    assert card["mate_flags"] == 1
    assert card["mate_plies"] == [70]
    assert card["engine_policy"] == "d14n150k_h64_live"
    # Raw ACPL stays in the payload; the card also gets a mean without the
    # mate sentinel: (500 * 20 - 9300) / 19 = 36.8.
    assert card["acpl"] == 500.0
    assert card["acpl_clean"] == 36.8
    assert card["acpl_clean_excluded"] == 1
    assert card["acpl_clean_moves"] == 19


def test_card_exposes_quality_share_and_calibrated_accuracy_method():
    block = _block("abcd1234", "white", False)
    block["compact"]["summary"]["acc"] = 87.5
    block["compact"]["summary"]["acc_method"] = "lichess_winprob_exp"
    block["compact"]["quality"] = {
        "player": {
            "total": 24,
            "best": 14,
            "good": 3,
            "inaccuracy": 6,
            "mistake": 1,
            "blunder": 0,
            "quality_share": 0.7083,
        }
    }
    card = _card_from_compact(block["compact"], block["detailed"])
    assert card["accuracy"] == 87.5
    assert card["acc_method"] == "lichess_winprob_exp"
    assert card["quality_share"] == 0.7083
    assert card["flags"]["total"] == 2  # unchanged fixture flags


def test_card_clean_phases_remove_mate_outlier():
    block = _block("abcd1234", "black", False)
    block["compact"]["summary"]["acpl"] = 500.0
    block["compact"]["summary"]["acc_warning"] = "contains_mate_level_outlier"
    block["compact"]["summary"]["phases"]["opening"] = [950.0, 1]
    block["compact"]["flags"].append(
        {"ply": 70, "move": "Qh8", "class": "blunder", "cp": 9300, "best": "Ke7"}
    )
    block["detailed"]["analysis"]["moves_analyzed"] = 20
    block["detailed"]["analysis"]["phase_stats"] = {
        "opening": {"acpl": 950.0, "move_count": 10, "flagged": 1},
        "middlegame": {"acpl": 30.0, "move_count": 6, "flagged": 1},
        "endgame": {"acpl": 10.0, "move_count": 4, "flagged": 0},
    }
    block["detailed"]["flagged_moves"] = [
        {"ply": 70, "classification": "blunder", "cp_loss": 9300.0, "phase": "opening"}
    ]
    card = _card_from_compact(block["compact"], block["detailed"])
    assert card["acpl_clean"] == 36.8
    # (950 * 10 - 9300) / 9 = 22.2; other phases stay unchanged.
    assert card["phases_clean"]["opening"][0] == 22.2
    assert card["phases_clean"]["middlegame"][0] == 30.0
    assert card["phases_clean"]["endgame"][0] == 10.0
    # Compact phases keep the raw values.
    assert card["phases"]["opening"] == [950.0, 1]


@pytest.mark.parametrize(
    ("tc", "expected"),
    [
        ("20+0", "ultra_bullet"),
        ("60+0", "bullet"),
        ("180+2", "blitz"),
        ("600+0", "rapid"),
        ("1800+0", "classical"),
        ("21600+1", "correspondence"),
        ("?", None),
    ],
)
def test_speed_categories_follow_lichess(tc, expected):
    assert _speed_from_tc(tc) == expected


def test_both_card_has_two_perspectives(bridge):
    status, created, _ = call(
        bridge["base"],
        "/jobs",
        method="POST",
        body={"game_id": "abcd1234", "color": "both"},
        token=TOKEN,
    )
    assert status == 202
    card = wait_done(bridge["base"], created["job_id"])["result"]["card"]
    assert set(card) == {"white", "black"}


def test_dedup_response_contains_card(bridge):
    _write_report(bridge["dir"], "abcd1234", "white")
    status, payload, _ = call(
        bridge["base"],
        "/jobs",
        method="POST",
        body={"game_id": "abcd1234", "color": "white"},
        token=TOKEN,
    )
    assert status == 202
    assert payload["result"]["card"]["white"]["acpl"] == 20.0


# --------------------------------------------------------------------------- #
# timeline
# --------------------------------------------------------------------------- #


def test_clocks_requires_token_and_is_honest_when_unavailable(bridge):
    status, payload, _ = call(bridge["base"], "/games/abcd1234/clocks")
    assert status == 401
    status, payload, _ = call(bridge["base"], f"/games/short/clocks?token={TOKEN}")
    assert status == 400
    status, payload, _ = call(bridge["base"], f"/games/abcd1234/clocks?token={TOKEN}")
    assert status == 200
    assert payload["schema"] == "game_clocks_v1"
    assert payload["game_id"] == "abcd1234"
    assert payload["status"] == "clock_data_unavailable"
    assert payload["plies"] == []


def test_timeline_requires_token(bridge):
    status, payload, _ = call(bridge["base"], "/games/abcd1234/timeline")
    assert status == 401
    assert payload["error"] == "unauthorized"


def test_timeline_rejects_invalid_id(bridge):
    status, payload, _ = call(bridge["base"], f"/games/short/timeline?token={TOKEN}")
    assert status == 400
    assert payload["error"] == "invalid_game_id"


def test_timeline_returns_payload_and_caches(bridge):
    url = f"/games/abcd1234/timeline?token={TOKEN}"
    status, payload, _ = call(bridge["base"], url)
    assert status == 200
    assert payload["schema"] == "game_full"
    assert payload["game"]["id"] == "abcd1234"

    status, payload, _ = call(bridge["base"], url)
    assert status == 200
    assert bridge["timeline_calls"] == [("abcd1234", 14)], "second call must hit the cache"


def test_timeline_refresh_bypasses_cache(bridge):
    url = f"/games/abcd1234/timeline?token={TOKEN}"
    call(bridge["base"], url)
    call(bridge["base"], url + "&refresh=1")
    assert bridge["timeline_calls"] == [("abcd1234", 14), ("abcd1234", 14)]


def test_timeline_depth_is_validated_and_cached_per_depth(bridge):
    base_url = f"/games/abcd1234/timeline?token={TOKEN}"
    status, _, _ = call(bridge["base"], base_url + "&depth=15")
    assert status == 400
    status, _, _ = call(bridge["base"], base_url + "&depth=abc")
    assert status == 400
    call(bridge["base"], base_url + "&depth=14")
    call(bridge["base"], base_url + "&depth=16")
    call(bridge["base"], base_url + "&depth=16")
    assert bridge["timeline_calls"] == [("abcd1234", 14), ("abcd1234", 16)]


def test_timeline_cold_runs_are_serialised(tmp_path):
    calls: list[float] = []
    lock = threading.Lock()

    def slow_runner(game_id, depth=14):
        with lock:
            calls.append(time.time())
        time.sleep(0.2)
        return _fake_timeline(game_id, depth)

    server = BridgeServer(
        ("127.0.0.1", 0),
        token=TOKEN,
        reports_dir=str(tmp_path),
        runner=_fake_runner,
        timeline_runner=slow_runner,
    )
    thread = threading.Thread(
        target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True
    )
    thread.start()
    host, port = server.server_address[:2]
    base = f"http://{host}:{port}"
    url = f"{base}/games/abcd1234/timeline?token={TOKEN}"
    results: list[int] = []

    def hit():
        request = urllib.request.Request(url, headers={"X-Bridge-Token": TOKEN})
        with urllib.request.urlopen(request, timeout=10) as response:
            results.append(response.status)

    try:
        threads = [threading.Thread(target=hit) for _ in range(2)]
        for item in threads:
            item.start()
        for item in threads:
            item.join(10)
        assert results == [200, 200]
        assert len(calls) == 1, "double click must not start two cold merges"
    finally:
        server.shutdown()
        server.server_close()


def test_timeline_unknown_route_is_404(bridge):
    status, payload, _ = call(bridge["base"], f"/games/abcd1234/other?token={TOKEN}")
    assert status == 404


def test_files_requires_token(bridge):
    status, _, _ = call(bridge["base"], "/files/single_game_abcd1234_20260101_000000.json")
    assert status == 401


@pytest.mark.parametrize(
    "name",
    ["missing.json", "..%2Fsecret.json", "C%3A%5CWindows%5Cwin.ini", "evil.txt"],
)
def test_files_rejects_anything_outside_reports(bridge, name):
    status, payload, _ = call(bridge["base"], f"/files/{name}?token={TOKEN}")
    assert status == 404


# --------------------------------------------------------------------------- #
# pure helpers
# --------------------------------------------------------------------------- #


def test_report_filename_matches_pipeline_convention():
    name = report_filename("abcd1234")
    assert name.startswith("single_game_abcd1234_")
    assert name.endswith(".json")
    assert len(name.split("_")) == 5


def test_find_existing_picks_newest(tmp_path):
    old = tmp_path / "single_game_abcd1234_20260101_000000.json"
    new = tmp_path / "single_game_abcd1234_20260102_000000.json"
    old.write_text("{}", encoding="utf-8")
    new.write_text("{}", encoding="utf-8")
    os.utime(old, (1_000_000, 1_000_000))
    os.utime(new, (2_000_000, 2_000_000))
    assert find_existing(str(tmp_path), "abcd1234") == str(new)
    assert find_existing(str(tmp_path), "zzzz9999") is None


def test_job_store_capacity():
    store = JobStore(max_queue=1)
    assert store.submit({"game_id": "abcd1234"}) is not None
    assert store.submit({"game_id": "abcd1235"}) is None
    assert store.pending() == 1


def test_analytics_endpoints(bridge):
    name = _write_report(bridge["dir"], "abcd1234")
    status, body, _ = call(
        bridge["base"],
        "/analytics/ingest",
        method="POST",
        body={"file": name},
        token=TOKEN,
    )
    assert status == 200
    assert body["games"] == 1

    status, summary, _ = call(bridge["base"], "/analytics/summary", token=TOKEN)
    assert status == 200
    assert summary["games"] == 1
    assert summary["by_speed"][0]["speed"] == "blitz"

    status, patterns, _ = call(bridge["base"], "/analytics/patterns", token=TOKEN)
    assert status == 200
    assert patterns["patterns"] == []

    status, games, _ = call(bridge["base"], "/analytics/games", token=TOKEN)
    assert status == 200
    assert games["games"][0]["game_id"] == "abcd1234"

    status, detail, _ = call(
        bridge["base"], "/analytics/game?game=abcd1234&color=white", token=TOKEN
    )
    assert status == 200
    assert detail["game"]["game_id"] == "abcd1234"
    assert "flags" in detail and "phases" in detail and "patterns" in detail

    status, phases, _ = call(bridge["base"], "/analytics/phases", token=TOKEN)
    assert status == 200
    assert isinstance(phases["phases"], list)

    status, openings, _ = call(bridge["base"], "/analytics/openings", token=TOKEN)
    assert status == 200
    assert isinstance(openings["openings"], list)
    assert openings["source"] == "analytics.db"

    status, human, _ = call(bridge["base"], "/analytics/human", token=TOKEN)
    assert status == 200
    assert human["schema_version"] == "2"
    assert human["notes"]["total"] == 0
    assert human["events"]["total"] == 0
    assert human["games"]["total"] == 0

    status, _, _ = call(bridge["base"], "/analytics/game?game=zzzzzzzz&color=white", token=TOKEN)
    assert status == 404


def test_deep_recommendation_endpoint_uses_own_history_and_ui_toggle(bridge):
    for index in range(1, 4):
        name = _write_recommendation_report(bridge["dir"], f"hist000{index}")
        status, _, _ = call(
            bridge["base"],
            "/analytics/ingest",
            method="POST",
            body={"file": name},
            token=TOKEN,
        )
        assert status == 200
    current = _write_recommendation_report(bridge["dir"], "curr0001")
    status, _, _ = call(
        bridge["base"],
        "/analytics/ingest",
        method="POST",
        body={"file": current},
        token=TOKEN,
    )
    assert status == 200

    status, body, _ = call(
        bridge["base"],
        "/games/curr0001/deep-recommendation?color=white&include_history=1",
        token=TOKEN,
    )
    assert status == 200
    assert body["recommended"] == "deep"
    assert [reason["code"] for reason in body["reasons"]] == ["history_recurring_pattern"]
    assert body["history_scope"] == "single_user_local_history"
    assert body["history_signals"]["used"] is True
    assert body["history_signals"]["available"] is True
    assert body["history_signals"]["prior_games"] == 3
    pattern = body["history_signals"]["patterns"][0]
    assert pattern["pattern_id"] == "T"
    assert pattern["prior_games"] == 3
    assert pattern["triggered"] is True

    status, body, _ = call(
        bridge["base"],
        "/games/curr0001/deep-recommendation?color=white&include_history=0",
        token=TOKEN,
    )
    assert status == 200
    assert body["recommended"] == "compact"
    assert body["history_signals"]["used"] is False
    assert body["history_signals"]["patterns"] == []

    status, body, _ = call(
        bridge["base"],
        "/games/curr0001/deep-recommendation?color=white&include_history=1&depth=16",
        token=TOKEN,
    )
    assert status == 404
    assert body["error"] == "report_not_found"

    status, body, _ = call(
        bridge["base"],
        "/games/curr0001/deep-recommendation?color=white&depth=99",
        token=TOKEN,
    )
    assert status == 400
    assert body["error"] == "invalid_depth"

    # Game-only triggers work without history and missing report is explicit.
    game_name = _write_recommendation_report(
        bridge["dir"],
        "game0001",
        moves_analyzed=20,
        flags=[
            {
                "ply": 16,
                "move": "Qxe5",
                "class": "blunder",
                "cp": 300,
                "best": "Qd4",
                "game_impact": "equal_to_losing",
                "decisive": True,
                "wp_loss": 0.25,
            }
        ],
    )
    status, _, _ = call(
        bridge["base"],
        "/analytics/ingest",
        method="POST",
        body={"file": game_name},
        token=TOKEN,
    )
    assert status == 200
    status, body, _ = call(
        bridge["base"],
        "/games/game0001/deep-recommendation?color=white&include_history=0",
        token=TOKEN,
    )
    assert status == 200
    assert body["recommended"] == "deep"
    assert {"game_length", "wp_loss_swing", "decisive_transition"} <= {
        reason["code"] for reason in body["reasons"]
    }

    status, body, _ = call(
        bridge["base"],
        "/games/zzzzzzzz/deep-recommendation?color=white",
        token=TOKEN,
    )
    assert status == 404
    assert body["error"] == "report_not_found"


def test_narrative_endpoint(bridge):
    name = "single_game_abcd1234_20261211_120000.json"
    doc = _payload("abcd1234", "white", True)
    doc["detailed"]["report"] = "[DATA] Test narrative"
    doc["detailed"]["llm"] = {
        "status": "ok",
        "provider": "Pollinations",
        "narrative_identity": narrative_contract_identity(),
        "narrative_vector": {"hash": "a" * 16, "version": "0.1"},
    }
    with open(os.path.join(str(bridge["dir"]), name), "w", encoding="utf-8") as fh:
        json.dump(doc, fh)

    status, body, _ = call(bridge["base"], "/games/abcd1234/narrative", token=TOKEN)
    assert status == 200
    assert body["report"] == "[DATA] Test narrative"
    assert body["provider"] == "Pollinations"

    # A cache miss without explicit opt-in must not call the provider (N1b).
    status, body, _ = call(bridge["base"], "/games/zzzzzzzz/narrative", token=TOKEN)
    assert status == 200
    assert body["status"] == "not_generated"
    assert body["source"] == "none"
    assert body["cache_hit"] is False
    assert body["opt_in_required"] is True
    assert body["report"] == ""
    # An explicit refresh is an opt-in and reports the generation failure.
    status, body, _ = call(bridge["base"], "/games/zzzzzzzz/narrative?refresh=1", token=TOKEN)
    assert status == 503
    assert body["error"] == "narrative_unavailable"


def test_narrative_cache_miss_without_opt_in_does_not_call_provider(bridge, monkeypatch):
    name = "single_game_abcd1234_20261211_130000.json"
    doc = _payload("abcd1234", "black", False)
    doc["detailed"]["report"] = "# Coaching Report (deterministický souhrn)"
    doc["detailed"]["llm"] = {"status": "degraded", "provider": "deterministic"}
    with open(os.path.join(str(bridge["dir"]), name), "w", encoding="utf-8") as fh:
        json.dump(doc, fh)

    calls: list[str] = []

    def fake_generate(reports_dir, db_path, game_id, color, **kwargs):
        calls.append(color)
        raise AssertionError("cache miss without opt-in must not call the LLM")

    monkeypatch.setattr(bridge_module, "generate_narrative", fake_generate)
    status, body, _ = call(bridge["base"], "/games/abcd1234/narrative?color=black", token=TOKEN)
    assert status == 200
    assert body["status"] == "not_generated"
    assert body["opt_in_required"] is True
    assert body["report"] == ""
    assert body["color"] == "black"
    assert body["depth"] == 14
    assert calls == []


def test_narrative_endpoint_generates_when_only_deterministic(bridge, monkeypatch):
    name = "single_game_abcd1234_20261211_130000.json"
    doc = _payload("abcd1234", "black", False)
    doc["detailed"]["report"] = "# Coaching Report (deterministický souhrn)"
    doc["detailed"]["llm"] = {"status": "degraded", "provider": "deterministic"}
    with open(os.path.join(str(bridge["dir"]), name), "w", encoding="utf-8") as fh:
        json.dump(doc, fh)

    seen: dict = {}

    def fake_generate(reports_dir, db_path, game_id, color, **kwargs):
        seen.update(kwargs)
        return {
            "game_id": game_id,
            "color": color,
            "report": "## Co se stalo\nVygenerovaný narativ.",
            "provider": "Pollinations",
            "chars": 33,
            "status": "ok",
            "source": "generated",
            "cache_hit": False,
        }

    monkeypatch.setattr(bridge_module, "generate_narrative", fake_generate)
    status, body, _ = call(
        bridge["base"], "/games/abcd1234/narrative?color=black&generate=1", token=TOKEN
    )
    assert status == 200
    assert body["provider"] == "Pollinations"
    assert body["source"] == "generated"
    # Default-profile GET generation must still pass UI keys and the resolved
    # selection to the subprocess (previously only non-default did).
    assert "env_extra" in seen
    assert seen["draft_selection"]["profile"] == "default"
    assert seen["narrative_depth"] == "compact"


def test_narrative_refresh_forces_generation_and_skips_stale_report(bridge, monkeypatch):
    name = "single_game_abcd1234_20261211_140000.json"
    doc = _payload("abcd1234", "white", True)
    doc["detailed"]["report"] = "[DATA] Stale report narrative"
    doc["detailed"]["llm"] = {"status": "ok", "provider": "Pollinations"}
    with open(os.path.join(str(bridge["dir"]), name), "w", encoding="utf-8") as fh:
        json.dump(doc, fh)

    calls: list[dict] = []

    def fake_generate(reports_dir, db_path, game_id, color, *, force=False, depth=None, **kwargs):
        calls.append({"color": color, "force": force, "depth": depth})
        return {
            "game_id": game_id,
            "color": color,
            "report": "## Co se stalo\nNový narativ.",
            "provider": "Pollinations",
            "chars": 32,
            "status": "ok",
            "source": "generated",
            "cache_hit": False,
        }

    monkeypatch.setattr(bridge_module, "generate_narrative", fake_generate)
    url = f"/games/abcd1234/narrative?refresh=1&token={TOKEN}"
    status, first, _ = call(bridge["base"], url)
    status2, second, _ = call(bridge["base"], url)
    assert status == 200 and status2 == 200
    assert first["source"] == "generated" and first["cache_hit"] is False
    assert second["source"] == "generated"
    assert len(calls) == 2, "every refresh must bypass report fallback and regenerate"
    assert all(item["force"] is True and item["depth"] == 14 for item in calls)


def test_narrative_refresh_failure_does_not_return_stale_report(bridge, monkeypatch):
    name = "single_game_abcd1234_20261211_150000.json"
    doc = _payload("abcd1234", "white", True)
    doc["detailed"]["report"] = "[DATA] Stale report narrative"
    doc["detailed"]["llm"] = {"status": "ok", "provider": "Pollinations"}
    with open(os.path.join(str(bridge["dir"]), name), "w", encoding="utf-8") as fh:
        json.dump(doc, fh)

    def failing_generate(reports_dir, db_path, game_id, color, **kwargs):
        raise RuntimeError("provider down")

    monkeypatch.setattr(bridge_module, "generate_narrative", failing_generate)
    status, body, _ = call(bridge["base"], f"/games/abcd1234/narrative?refresh=1&token={TOKEN}")
    assert status == 503
    assert body["error"] == "narrative_unavailable"


def test_narrative_fallback_respects_color_and_depth(bridge, monkeypatch):
    name = "single_game_abcd1234_20261211_160000.json"
    white = _block("abcd1234", "white", True)
    white["detailed"]["report"] = "[DATA] White POV narrative"
    white["detailed"]["llm"] = {
        "status": "ok",
        "provider": "Pollinations",
        "narrative_identity": narrative_contract_identity(),
        "narrative_vector": {"hash": "a" * 16, "version": "0.1"},
    }
    black = _block("abcd1234", "black", False)
    black["detailed"]["report"] = "# deterministický souhrn"
    black["detailed"]["llm"] = {"status": "degraded", "provider": "deterministic"}
    doc = {"white": white, "black": black}
    with open(os.path.join(str(bridge["dir"]), name), "w", encoding="utf-8") as fh:
        json.dump(doc, fh)

    seen: list[dict] = []

    def fake_generate(reports_dir, db_path, game_id, color, *, force=False, depth=None, **kwargs):
        seen.append({"color": color, "depth": depth})
        return {
            "game_id": game_id,
            "color": color,
            "report": "## Co se stalo\nČerný narativ.",
            "provider": "Pollinations",
            "chars": 27,
            "status": "ok",
            "source": "generated",
            "cache_hit": False,
        }

    monkeypatch.setattr(bridge_module, "generate_narrative", fake_generate)
    status, white_body, _ = call(
        bridge["base"], f"/games/abcd1234/narrative?color=white&depth=14&token={TOKEN}"
    )
    assert status == 200
    assert white_body["report"] == "[DATA] White POV narrative"
    assert seen == []

    status, black_body, _ = call(
        bridge["base"], f"/games/abcd1234/narrative?color=black&depth=14&generate=1&token={TOKEN}"
    )
    assert status == 200
    assert black_body["report"] == "## Co se stalo\nČerný narativ."
    assert seen == [{"color": "black", "depth": 14}]

    status, _, _ = call(
        bridge["base"], f"/games/abcd1234/narrative?color=white&depth=16&generate=1&token={TOKEN}"
    )
    assert status == 200
    assert seen[-1] == {"color": "white", "depth": 16}


def test_jobs_reject_non_boolean_flags(bridge):
    for body in (
        {"game_id": "abcd1234", "llm": "false"},
        {"game_id": "abcd1234", "force": "yes"},
        {"game_id": "abcd1234", "depth": True},
    ):
        status, payload, _ = call(bridge["base"], "/jobs", method="POST", body=body, token=TOKEN)
        assert status == 400
        assert payload["error"] in ("invalid_boolean", "invalid_depth")


def test_download_ticket_is_one_shot(bridge):
    name = _write_report(bridge["dir"], "abcd1234")
    status, payload, _ = call(
        bridge["base"],
        "/files/ticket",
        method="POST",
        body={"file": name},
        token=TOKEN,
    )
    assert status == 200
    ticket = payload["ticket"]
    status, body, _ = call(bridge["base"], f"/files/{name}?ticket={ticket}")
    assert status == 200
    assert body["compact"]["game"]["id"] == "abcd1234"
    status, _, _ = call(bridge["base"], f"/files/{name}?ticket={ticket}")
    assert status == 401


def test_depth_validation_and_job(bridge):
    status, _, _ = call(
        bridge["base"],
        "/jobs",
        method="POST",
        body={"game_id": "abcd1234", "depth": 15},
        token=TOKEN,
    )
    assert status == 400

    status, created, _ = call(
        bridge["base"],
        "/jobs",
        method="POST",
        body={"game_id": "abcd1234", "depth": 20},
        token=TOKEN,
    )
    assert status == 202
    assert wait_done(bridge["base"], created["job_id"])["state"] == "done"


def _cache_identity(directory, game_id, color="white", depth=14):
    identity = bridge_module._expected_narrative_identity(directory, game_id, color, depth)
    identity.setdefault("input_facts_hash", "b" * 16)
    return identity


def test_narrative_endpoint_rejects_stale_db_cache_and_regenerates(bridge, monkeypatch):
    stale = _cache_identity(bridge["dir"], "abcd1234")
    stale["prompt_version"] = "0.0-stale"
    bridge_module.put_narrative(
        os.path.join(bridge["dir"], "analytics.db"),
        "abcd1234",
        "white",
        "## Stale cached narrative",
        "Pollinations",
        "old",
        identity=stale,
    )
    calls: list[dict] = []

    def fake_generate(reports_dir, db_path, game_id, color, *, force=False, depth=None, **kwargs):
        calls.append({"color": color, "force": force, "depth": depth})
        return {
            "game_id": game_id,
            "color": color,
            "report": "## Co se stalo\nFresh narrative.",
            "provider": "OpenCode Go",
            "chars": 35,
            "status": "ok",
            "source": "generated",
            "cache_hit": False,
        }

    monkeypatch.setattr(bridge_module, "generate_narrative", fake_generate)
    # A stale DB row is never served; without opt-in it only reports the miss.
    status, body, _ = call(
        bridge["base"], f"/games/abcd1234/narrative?color=white&depth=14&token={TOKEN}"
    )
    assert status == 200
    assert body["status"] == "not_generated"
    assert body["source"] == "none"
    assert calls == []
    # Explicit opt-in regenerates and replaces the stale row.
    status, body, _ = call(
        bridge["base"],
        f"/games/abcd1234/narrative?color=white&depth=14&generate=1&token={TOKEN}",
    )
    assert status == 200
    assert body["source"] == "generated"
    assert body["cache_hit"] is False
    assert calls == [{"color": "white", "force": False, "depth": 14}]


def test_narrative_endpoint_serves_current_db_cache_without_generator(bridge, monkeypatch):
    identity = _cache_identity(bridge["dir"], "abcd1234")
    bridge_module.put_narrative(
        os.path.join(bridge["dir"], "analytics.db"),
        "abcd1234",
        "white",
        "## Current cached narrative",
        "OpenCode Go",
        "glm-5.3-flash",
        identity=identity,
    )

    def boom(*args, **kwargs):
        raise AssertionError("current cache must not call the generator")

    monkeypatch.setattr(bridge_module, "generate_narrative", boom)
    status, body, _ = call(
        bridge["base"], f"/games/abcd1234/narrative?color=white&depth=14&token={TOKEN}"
    )
    assert status == 200
    assert body["source"] == "cache"
    assert body["cache_hit"] is True
    assert body["report"] == "## Current cached narrative"

    # Opting in to generation still reuses a current cached narrative.
    status, body, _ = call(
        bridge["base"],
        f"/games/abcd1234/narrative?color=white&depth=14&generate=1&token={TOKEN}",
    )
    assert status == 200
    assert body["source"] == "cache"
    assert body["cache_hit"] is True


def test_narrative_fact_pack_variant_change_invalidates_cache(bridge, monkeypatch):
    identity = _cache_identity(bridge["dir"], "abcd1234")
    bridge_module.put_narrative(
        os.path.join(bridge["dir"], "analytics.db"),
        "abcd1234",
        "white",
        "## Base variant cache",
        "OpenCode Go",
        "glm-5.3-flash",
        identity=identity,
    )
    monkeypatch.setenv("NARRATIVE_FACT_VARIANT", "rich")
    calls: list[str] = []

    def fake_generate(reports_dir, db_path, game_id, color, *, force=False, depth=None, **kwargs):
        calls.append(color)
        return {
            "game_id": game_id,
            "color": color,
            "report": "## Co se stalo\nRich variant narrative.",
            "provider": "OpenCode Go",
            "chars": 36,
            "status": "ok",
            "source": "generated",
            "cache_hit": False,
        }

    monkeypatch.setattr(bridge_module, "generate_narrative", fake_generate)
    status, body, _ = call(
        bridge["base"], f"/games/abcd1234/narrative?color=white&depth=14&token={TOKEN}"
    )
    assert status == 200
    assert body["status"] == "not_generated"
    assert calls == []
    status, body, _ = call(
        bridge["base"],
        f"/games/abcd1234/narrative?color=white&depth=14&generate=1&token={TOKEN}",
    )
    assert status == 200
    assert body["source"] == "generated"
    assert calls == ["white"]


def test_narrative_report_fallback_rejects_unversioned_stale_report(bridge, monkeypatch):
    name = "single_game_abcd1234_20261211_170000.json"
    doc = _payload("abcd1234", "white", True)
    doc["detailed"]["report"] = "[DATA] Legacy unversioned narrative"
    doc["detailed"]["llm"] = {"status": "ok", "provider": "Pollinations"}
    with open(os.path.join(str(bridge["dir"]), name), "w", encoding="utf-8") as fh:
        json.dump(doc, fh)

    calls: list[str] = []

    def fake_generate(reports_dir, db_path, game_id, color, *, force=False, depth=None, **kwargs):
        calls.append(color)
        return {
            "game_id": game_id,
            "color": color,
            "report": "## Co se stalo\nCurrent narrative.",
            "provider": "OpenCode Go",
            "chars": 35,
            "status": "ok",
            "source": "generated",
            "cache_hit": False,
        }

    monkeypatch.setattr(bridge_module, "generate_narrative", fake_generate)
    # An unversioned legacy report is stale: no server-side LLM call on open.
    status, body, _ = call(
        bridge["base"], f"/games/abcd1234/narrative?color=white&depth=14&token={TOKEN}"
    )
    assert status == 200
    assert body["status"] == "not_generated"
    assert calls == []
    # The explicit opt-in generates a fresh narrative.
    status, body, _ = call(
        bridge["base"],
        f"/games/abcd1234/narrative?color=white&depth=14&generate=1&token={TOKEN}",
    )
    assert status == 200
    assert body["source"] == "generated"
    assert calls == ["white"]


def _write_current_narrative_report(directory, *, format_valid, violations):
    name = "single_game_abcd1234_20261211_190000.json"
    doc = _payload("abcd1234", "white", True)
    doc["detailed"]["report"] = "## Co se stalo\nKandidát narace."
    doc["detailed"]["llm"] = {
        "status": "ok",
        "provider": "OpenCode Go",
        "format_valid": format_valid,
        "format_violations": violations,
        "narrative_identity": {**narrative_contract_identity(), "input_facts_hash": "a" * 16},
        "narrative_vector": {"hash": "a" * 16, "version": "0.4"},
    }
    with open(os.path.join(str(directory), name), "w", encoding="utf-8") as fh:
        json.dump(doc, fh)
    return name


def test_find_narrative_rejects_hard_invalid_report_file(bridge):
    _write_current_narrative_report(
        bridge["dir"],
        format_valid=False,
        violations=["missing:## Klíčový moment", "generic:celkově"],
    )
    assert bridge_module.find_narrative(bridge["dir"], "abcd1234", "white", 14) is None
    status, body, _ = call(
        bridge["base"], f"/games/abcd1234/narrative?color=white&depth=14&token={TOKEN}"
    )
    assert status == 200
    assert body["status"] == "not_generated"
    assert body["report"] == ""


def test_find_narrative_serves_soft_warning_report_file(bridge):
    _write_current_narrative_report(
        bridge["dir"], format_valid=False, violations=["too_long:1700", "generic:celkově"]
    )
    found = bridge_module.find_narrative(bridge["dir"], "abcd1234", "white", 14)
    assert found is not None
    assert found["report"] == "## Co se stalo\nKandidát narace."
    assert found["publishable"] is True


def test_generate_narrative_persists_identity_and_reuses_current_cache(tmp_path, monkeypatch):
    contract = narrative_contract_identity()
    doc = {
        "schema_version": "1.2",
        "game_id": "abcd1234",
        "color": "white",
        "depth": 14,
        "engine": {"depth": 14},
        "analysis": {
            "run_id": "134de57d58c889ad",
            "eval_provenance": {"eval_source": {"stockfish_d14_n150000_h128_live": 3}},
        },
        "llm": {
            "status": "ok",
            "provider": "OpenCode Go",
            "format_valid": True,
            "format_violations": [],
            "attempts": [{"model": "glm-5.3-flash"}],
            "narrative_identity": {**contract, "input_facts_hash": "c" * 16},
            "narrative_vector": {"hash": "c" * 16, "version": "0.1"},
        },
        "report": "## Co se stalo\nObsah.",
    }
    counter = {"calls": 0}

    class _Done:
        returncode = 0
        stderr = ""

    def fake_run(cmd, **kwargs):
        counter["calls"] += 1
        out_path = cmd[cmd.index("--out") + 1]
        with open(out_path, "w", encoding="utf-8") as fh:
            json.dump(doc, fh)
        return _Done()

    monkeypatch.setattr(bridge_module.subprocess, "run", fake_run)
    db = str(tmp_path / "analytics.db")
    reports = str(tmp_path / "reports")
    os.makedirs(reports, exist_ok=True)
    first = bridge_module.generate_narrative(reports, db, "abcd1234", "white", depth=14)
    assert first["source"] == "generated"
    assert first["analysis_run_id"] == "134de57d58c889ad"
    assert first["engine_policy"] == "d14n150k"
    assert first["depth"] == 14
    assert first["fact_pack_variant"] == contract["fact_pack_variant"]
    assert first["prompt_version"] == contract["prompt_version"]
    assert first["validator_version"] == contract["validator_version"]
    assert first["input_facts_hash"] == "c" * 16
    assert first["cache_identity"]
    second = bridge_module.generate_narrative(reports, db, "abcd1234", "white", depth=14)
    assert second["source"] == "cache"
    assert second["cache_hit"] is True
    assert counter["calls"] == 1


def test_narrative_db_cache_rejects_changed_fact_hash_from_current_report(bridge, monkeypatch):
    name = "single_game_abcd1234_20261211_180000.json"
    doc = _payload("abcd1234", "white", True)
    doc["detailed"]["report"] = ""
    doc["detailed"]["llm"] = {
        "status": "ok",
        "provider": "Pollinations",
        "narrative_identity": {**narrative_contract_identity(), "input_facts_hash": "a" * 16},
        "narrative_vector": {"hash": "a" * 16, "version": "0.1"},
    }
    with open(os.path.join(str(bridge["dir"]), name), "w", encoding="utf-8") as fh:
        json.dump(doc, fh)
    stale = _cache_identity(bridge["dir"], "abcd1234")
    stale["input_facts_hash"] = "b" * 16
    bridge_module.put_narrative(
        os.path.join(bridge["dir"], "analytics.db"),
        "abcd1234",
        "white",
        "## Narrative from older facts",
        "Pollinations",
        "old",
        identity=stale,
    )
    status, body, _ = call(
        bridge["base"], f"/games/abcd1234/narrative?color=white&depth=14&token={TOKEN}"
    )
    assert status == 200
    assert body["status"] == "not_generated"
    assert body["source"] == "none"


def test_deep_cache_profile_key_includes_history_switch():
    assert bridge_module._cache_profile_key("glm", "compact", False) == "glm"
    assert bridge_module._cache_profile_key("glm", "deep", True) == "glm|hist=1"
    assert bridge_module._cache_profile_key("glm", "deep", False) == "glm|hist=0"
    assert bridge_module._body_bool(False) is False
    assert bridge_module._body_bool("false") is False
    assert bridge_module._body_bool("1") is True
    assert bridge_module._body_bool(None) is True


def _write_identity_report(directory, game_id="abcd1234", color="white", depth=14, facts="c" * 16):
    doc = {
        "detailed": {
            "color": color,
            "depth": depth,
            "engine": {"depth": depth},
            "analysis": {
                "run_id": "134de57d58c889ad",
                "eval_provenance": {"eval_source": {"stockfish_d14_n150000_h128_live": 2}},
            },
            "llm": {
                "status": "degraded",
                "provider": "deterministic",
                "narrative_vector": {"hash": facts},
            },
        }
    }
    name = f"single_game_{game_id}_20261226_150000.json"
    with open(os.path.join(str(directory), name), "w", encoding="utf-8") as fh:
        json.dump(doc, fh)


def _coach_doc(
    *,
    facts="c" * 16,
    narrative_depth="compact",
    profile=None,
    eval_key="stockfish_d14_n150000_hash_unknown_cache_run_134de57d58c889ad",
):
    contract = narrative_contract_identity()
    identity = {**contract, "input_facts_hash": facts, "narrative_depth": narrative_depth}
    if profile:
        identity["narrative_profile"] = profile
    return {
        "schema_version": "1.2",
        "game_id": "abcd1234",
        "color": "white",
        "depth": 14,
        "engine": {"depth": 14},
        "analysis": {
            "run_id": "134de57d58c889ad",
            "eval_provenance": {"eval_source": {eval_key: 3}},
        },
        "llm": {
            "status": "ok",
            "provider": "OpenCode Go",
            "format_valid": True,
            "format_violations": [],
            "attempts": [{"provider": "OpenCode Go", "model": "deepseek-v4.1-flash"}],
            "narrative_identity": identity,
            "narrative_vector": {"hash": facts, "version": "0.4"},
        },
        "report": "## Hlavní diagnóza\nText.",
    }


class _FakeProc:
    returncode = 0
    stderr = ""


def _install_doc_run(monkeypatch, doc, calls):
    def fake_run(cmd, **kwargs):
        calls.append((cmd, kwargs))
        out_path = cmd[cmd.index("--out") + 1]
        with open(out_path, "w", encoding="utf-8") as fh:
            json.dump(doc, fh)
        return _FakeProc()

    monkeypatch.setattr(bridge_module.subprocess, "run", fake_run)


def test_compact_identity_roundtrips_with_cache_loaded_engine_label(tmp_path, monkeypatch):
    reports = tmp_path / "reports"
    reports.mkdir()
    db = str(tmp_path / "analytics.db")
    _write_identity_report(reports)
    calls: list = []
    _install_doc_run(monkeypatch, _coach_doc(), calls)
    first = bridge_module.generate_narrative(str(reports), db, "abcd1234", "white", depth=14)
    assert first["engine_policy"] == "d14n150k"
    expected = bridge_module._expected_narrative_identity(str(reports), "abcd1234", "white", 14)
    assert bridge_module.narrative_identity_matches(first, expected)
    second = bridge_module.generate_narrative(str(reports), db, "abcd1234", "white", depth=14)
    assert second["source"] == "cache" and second["cache_hit"] is True
    assert len(calls) == 1
    cmd, kwargs = calls[0]
    assert cmd[cmd.index("--mode") + 1] == "deep"
    assert kwargs["timeout"] == bridge_module.NARRATIVE_TIMEOUT_S == 180.0


def test_deep_identity_roundtrips_with_history_profile_and_cached_label(tmp_path, monkeypatch):
    from lichess_analyzer_mcp.services.narrative_pipeline import (
        narrative_identity_signature,
        narrative_profile_cache_key,
    )

    reports = tmp_path / "reports"
    reports.mkdir()
    db = str(tmp_path / "analytics.db")
    _write_identity_report(reports)
    draft = {
        "profile": "deepseek",
        "provider": "OpenCode Go",
        "model": "deepseek-v4.1-flash",
    }
    editor = {"profile": "big_pickle", "provider": "OpenCode Zen", "model": "big-pickle"}
    profile = narrative_profile_cache_key(
        "deep", narrative_identity_signature("deep", draft, editor), True
    )
    calls: list = []
    doc = _coach_doc(facts="d" * 16, narrative_depth="deep", profile=profile)
    _install_doc_run(monkeypatch, doc, calls)
    first = bridge_module.generate_narrative(
        str(reports),
        db,
        "abcd1234",
        "white",
        depth=14,
        narrative_depth="deep",
        draft_selection=draft,
        editor_selection=editor,
        include_history=True,
    )
    assert first["narrative_profile"] == profile and profile.endswith("|hist=1")
    expected = bridge_module._expected_narrative_identity(
        str(reports),
        "abcd1234",
        "white",
        14,
        narrative_depth="deep",
        narrative_profile=profile,
        db_path=db,
    )
    # Deep identity now carries the current deep-fact snapshot hash (GT-139).
    assert expected["input_facts_hash"] == first["input_facts_hash"]
    assert len(expected["input_facts_hash"]) == 16
    assert bridge_module.narrative_identity_matches(first, expected)
    second = bridge_module.generate_narrative(
        str(reports),
        db,
        "abcd1234",
        "white",
        depth=14,
        narrative_depth="deep",
        draft_selection=draft,
        editor_selection=editor,
        include_history=True,
    )
    assert second["source"] == "cache" and second["cache_hit"] is True
    assert len(calls) == 1
    cmd, kwargs = calls[0]
    assert cmd[cmd.index("--mode") + 1] == "deep"
    assert kwargs["timeout"] == bridge_module.NARRATIVE_DEEP_TIMEOUT_S == 180.0


def _write_deep_identity_report(reports, *, flagged=None, patterns=None, stamp="20261226_150000"):
    doc = {
        "detailed": {
            "color": "white",
            "depth": 14,
            "engine": {"depth": 14},
            "analysis": {
                "run_id": "134de57d58c889ad",
                "eval_provenance": {"eval_source": {"stockfish_d14_n150000_h128_live": 2}},
            },
            "patterns": patterns if patterns is not None else [],
            "patterns_meta": {"detector_version": "DBCL-20261117-dev"},
            "flagged_moves": flagged if flagged is not None else [],
            "llm": {
                "status": "degraded",
                "provider": "deterministic",
                "narrative_vector": {"hash": "c" * 16},
            },
        }
    }
    name = f"single_game_abcd1234_{stamp}.json"
    path = os.path.join(str(reports), name)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(doc, fh)
    return path


def _deep_profile(include_history=True):
    from lichess_analyzer_mcp.services.narrative_pipeline import (
        narrative_identity_signature,
        narrative_profile_cache_key,
    )

    draft = {"profile": "deepseek", "provider": "OpenCode Go", "model": "deepseek-v4.1-flash"}
    editor = {"profile": "big_pickle", "provider": "OpenCode Zen", "model": "big-pickle"}
    return (
        narrative_profile_cache_key(
            "deep", narrative_identity_signature("deep", draft, editor), include_history
        ),
        draft,
        editor,
    )


def _deep_generate(reports, db, profile_parts, *, include_history=True):
    profile, draft, editor = profile_parts
    return bridge_module.generate_narrative(
        str(reports),
        db,
        "abcd1234",
        "white",
        depth=14,
        narrative_depth="deep",
        draft_selection=draft,
        editor_selection=editor,
        include_history=include_history,
    )


def test_deep_cache_misses_when_history_snapshot_changes(tmp_path, monkeypatch):
    import scripts.analytics_db as analytics_db

    reports = tmp_path / "reports"
    reports.mkdir()
    db = str(tmp_path / "analytics.db")
    patterns = [{"pattern_id": "T", "pattern_name": "unseen_threat", "severity": "high"}]
    _write_deep_identity_report(reports, patterns=patterns)
    profile_parts = _deep_profile(True)
    profile = profile_parts[0]
    calls: list = []
    doc = _coach_doc(facts="d" * 16, narrative_depth="deep", profile=profile)
    _install_doc_run(monkeypatch, doc, calls)
    state = {"prior": 3}

    def fake_history(db_path, *, current_game_id=None, pattern_ids=None, detector_version=None):
        return {
            "available": True,
            "prior_games": state["prior"],
            "excluded_ambiguous_games": 0,
            "same_detector_only": True,
            "patterns": {
                "T": {
                    "prior_games": state["prior"],
                    "min_n_met": True,
                    "dominant_phase": "middlegame",
                    "last_seen_date": "2026-12-20",
                    "detector_versions": ["DBCL-20261117-dev"],
                }
            },
        }

    monkeypatch.setattr(analytics_db, "player_history", fake_history)
    first = _deep_generate(reports, db, profile_parts)
    assert first["source"] == "generated"
    second = _deep_generate(reports, db, profile_parts)
    assert second["source"] == "cache" and len(calls) == 1
    # A newly ingested prior game changes the history aggregate while the
    # current game's analysis run id and profile stay unchanged.
    state["prior"] = 5
    third = _deep_generate(reports, db, profile_parts)
    assert third["source"] == "generated" and len(calls) == 2
    assert third["input_facts_hash"] != first["input_facts_hash"]
    assert _deep_generate(reports, db, profile_parts)["source"] == "cache"
    assert len(calls) == 2


def test_deep_cache_misses_when_pv_snapshot_or_deep_fact_version_changes(tmp_path, monkeypatch):
    import lichess_analyzer_mcp.services.deep_facts as deep_facts_module

    reports = tmp_path / "reports"
    reports.mkdir()
    db = str(tmp_path / "analytics.db")
    flagged_a = [
        {
            "ply": 45,
            "san": "Qxb7",
            "cp_loss": 420,
            "fen_before": "r1bqkbnr/pppp1ppp/2n5/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4",
            "engine_lines": [{"pv": ["Bb5", "a6"], "cp": 25}],
            "uci": "b5c4",
        }
    ]
    flagged_b = [dict(flagged_a[0], engine_lines=[{"pv": ["Bxf7+", "Kxf7"], "cp": 60}])]
    _write_deep_identity_report(reports, flagged=flagged_a)
    profile_parts = _deep_profile(False)
    profile = profile_parts[0]
    calls: list = []
    doc = _coach_doc(facts="d" * 16, narrative_depth="deep", profile=profile)
    _install_doc_run(monkeypatch, doc, calls)
    first = _deep_generate(reports, db, profile_parts, include_history=False)
    assert _deep_generate(reports, db, profile_parts, include_history=False)["source"] == "cache"
    # Changed deep PV/snapshot input in the report, same analysis run id.
    _write_deep_identity_report(reports, flagged=flagged_b, stamp="20261226_150100")
    second = _deep_generate(reports, db, profile_parts, include_history=False)
    assert second["source"] == "generated" and len(calls) == 2
    assert second["input_facts_hash"] != first["input_facts_hash"]
    # Changed deep-fact version must invalidate the row as well.
    monkeypatch.setattr(deep_facts_module, "NARRATIVE_DEEP_FACT_VERSION", "1.2")
    third = _deep_generate(reports, db, profile_parts, include_history=False)
    assert third["source"] == "generated" and len(calls) == 3
    assert third["input_facts_hash"] != second["input_facts_hash"]


def test_deep_report_fallback_requires_matching_deep_facts_hash(tmp_path):
    reports = tmp_path / "reports"
    reports.mkdir()
    db = str(tmp_path / "analytics.db")
    profile = _deep_profile(True)[0]
    _write_deep_identity_report(reports)
    expected_hash = bridge_module._expected_deep_facts_hash(
        str(reports), "abcd1234", "white", 14, profile, db_path=db
    )
    assert len(expected_hash) == 16
    contract = narrative_contract_identity()
    vector_hash = "d" * 16
    doc = {
        "detailed": {
            "color": "white",
            "depth": 14,
            "engine": {"depth": 14},
            "analysis": {
                "run_id": "134de57d58c889ad",
                "eval_provenance": {"eval_source": {"stockfish_d14_n150000_h128_live": 2}},
            },
            "patterns": [],
            "patterns_meta": {"detector_version": "DBCL-20261117-dev"},
            "flagged_moves": [],
            "report": "## Hlavní diagnóza\nText.",
            "llm": {
                "status": "ok",
                "provider": "OpenCode Go",
                "format_valid": True,
                "format_violations": [],
                "narrative_vector": {"hash": vector_hash, "version": "0.4"},
                "narrative_identity": {
                    **contract,
                    "input_facts_hash": vector_hash,
                    "narrative_depth": "deep",
                    "narrative_profile": profile,
                    "deep_facts_hash": expected_hash,
                },
            },
        }
    }
    name = "single_game_abcd1234_20261226_150000.json"
    with open(os.path.join(str(reports), name), "w", encoding="utf-8") as fh:
        json.dump(doc, fh)
    found = bridge_module.find_narrative(
        str(reports),
        "abcd1234",
        "white",
        14,
        narrative_depth="deep",
        narrative_profile=profile,
        db_path=db,
    )
    assert found is not None and found["report"].startswith("## Hlavní diagnóza")
    # Stale deep facts (a changed PV/snapshot input) no longer match the
    # embedded deep-facts hash.
    doc["detailed"]["flagged_moves"] = [
        {
            "ply": 45,
            "san": "Qxb7",
            "cp_loss": 420,
            "fen_before": "r1bqkbnr/pppp1ppp/2n5/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4",
            "engine_lines": [{"pv": ["Bb5", "a6"], "cp": 25}],
        }
    ]
    with open(os.path.join(str(reports), name), "w", encoding="utf-8") as fh:
        json.dump(doc, fh)
    assert (
        bridge_module.find_narrative(
            str(reports),
            "abcd1234",
            "white",
            14,
            narrative_depth="deep",
            narrative_profile=profile,
            db_path=db,
        )
        is None
    )


def test_generate_narrative_degraded_error_keeps_reason(tmp_path, monkeypatch):
    reports = tmp_path / "reports"
    reports.mkdir()
    doc = {
        "game_id": "abcd1234",
        "color": "white",
        "depth": 14,
        "llm": {
            "status": "degraded",
            "provider": "deterministic",
            "reason": "all_providers_failed",
            "attempts": [{"provider": "OpenCode Go", "error": "read timeout"}],
        },
        "report": "# deterministic",
    }
    _install_doc_run(monkeypatch, doc, [])
    with pytest.raises(RuntimeError, match="all_providers_failed") as excinfo:
        bridge_module.generate_narrative(
            str(reports), str(tmp_path / "analytics.db"), "abcd1234", "white", depth=14
        )
    assert "OpenCode Go: read timeout" in str(excinfo.value)


def test_narrative_failure_log_is_jsonl_sidecar(tmp_path):
    analytics = str(tmp_path / "analytics.db")
    bridge_module._log_narrative_failure(analytics, "abcd1234", "white", 14, "deep", "boom")
    path = tmp_path / "narrative_failures.jsonl"
    entry = json.loads(path.read_text(encoding="utf-8").strip())
    assert entry["game_id"] == "abcd1234"
    assert entry["narrative_depth"] == "deep"
    assert entry["error"] == "boom"


def test_llm_config_redacts_key_and_stores_selection(bridge, monkeypatch):
    for var in (
        "OPENROUTER_API_KEY",
        "OPENCODE_API_KEY",
        "GROQ_API_KEY",
        "GEMINI_API_KEY",
        "DEEPSEEK_API_KEY",
    ):
        monkeypatch.delenv(var, raising=False)
    status, data, _ = call(bridge["base"], "/llm/status", token=TOKEN)
    assert status == 200
    ids = {item["id"] for item in data["profiles"]}
    assert {"default", "luna", "glm", "custom"} <= ids
    assert data["selected"]["depth"] == "compact"

    status, data, _ = call(
        bridge["base"],
        "/llm/config",
        method="POST",
        token=TOKEN,
        body={"depth": "deep", "profile": "luna", "editor_profile": "glm"},
    )
    assert status == 200
    assert data["selected"]["depth"] == "deep"
    assert data["selected"]["profile"] == "luna"
    assert data["selected"]["editor_profile"] == "glm"

    secret = "sk-test-secret-123456"
    status, data, _ = call(
        bridge["base"],
        "/llm/config",
        method="POST",
        token=TOKEN,
        body={"key_provider": "OpenRouter", "api_key": secret},
    )
    assert status == 200
    assert secret not in json.dumps(data)
    provider = next(p for p in data["providers"] if p["provider"] == "OpenRouter")
    assert provider["key_set"] is True
    assert provider["source"] == "bridge"
    assert bridge["server"].environment_overrides()["OPENROUTER_API_KEY"] == secret

    status, data, _ = call(
        bridge["base"],
        "/llm/config",
        method="POST",
        token=TOKEN,
        body={"key_provider": "OpenRouter", "clear_key": True},
    )
    assert status == 200
    provider = next(p for p in data["providers"] if p["provider"] == "OpenRouter")
    assert provider["key_set"] is False
    assert "OPENROUTER_API_KEY" not in bridge["server"].environment_overrides()


def test_opencode_zen_shares_opencode_key_and_new_profiles_are_listed(bridge, monkeypatch):
    for var in ("OPENROUTER_API_KEY", "OPENCODE_API_KEY"):
        monkeypatch.delenv(var, raising=False)
    status, data, _ = call(bridge["base"], "/llm/status", token=TOKEN)
    assert status == 200
    profiles = {item["id"]: item for item in data["profiles"]}
    assert {"deepseek", "big_pickle", "sonnet", "mimo", "mistral"} <= set(profiles)
    assert profiles["deepseek"]["provider"] == "OpenCode Go"
    assert profiles["big_pickle"]["provider"] == "OpenCode Zen"
    assert profiles["big_pickle"]["available"] is False

    secret = "oc-test-secret-123456"
    status, data, _ = call(
        bridge["base"],
        "/llm/config",
        method="POST",
        token=TOKEN,
        body={"key_provider": "OpenCode Go", "api_key": secret},
    )
    assert status == 200
    assert secret not in json.dumps(data)
    providers = {item["provider"]: item for item in data["providers"]}
    assert providers["OpenCode Go"]["key_set"] is True
    assert providers["OpenCode Zen"]["key_set"] is True
    assert providers["OpenCode Zen"]["source"] == "bridge"
    profiles = {item["id"]: item for item in data["profiles"]}
    assert profiles["deepseek"]["available"] is True
    assert profiles["big_pickle"]["available"] is True
    assert bridge["server"].environment_overrides() == {"OPENCODE_API_KEY": secret}

    status, data, _ = call(
        bridge["base"],
        "/llm/config",
        method="POST",
        token=TOKEN,
        body={"key_provider": "OpenCode Go", "clear_key": True},
    )
    assert status == 200
    providers = {item["provider"]: item for item in data["providers"]}
    assert providers["OpenCode Go"]["key_set"] is False
    assert providers["OpenCode Zen"]["key_set"] is False
    assert "OPENCODE_API_KEY" not in bridge["server"].environment_overrides()


def test_llm_config_rejects_unknown_profile_and_invalid_key(bridge):
    status, data, _ = call(
        bridge["base"], "/llm/config", method="POST", token=TOKEN, body={"profile": "nope"}
    )
    assert status == 400
    assert data["error"] == "unknown_narrative_profile"
    status, data, _ = call(
        bridge["base"],
        "/llm/config",
        method="POST",
        token=TOKEN,
        body={"key_provider": "OpenRouter", "api_key": "short"},
    )
    assert status == 400
    assert data["error"] == "invalid_api_key"
    status, data, _ = call(
        bridge["base"],
        "/llm/config",
        method="POST",
        token=TOKEN,
        body={"profile": "custom", "provider": "OpenRouter", "model": "openai/gpt-6-luna"},
    )
    assert status == 200
    assert data["selected"]["profile"] == "custom"
    assert data["selected"]["model"] == "openai/gpt-6-luna"


def test_deep_narrative_job_uses_selected_profile_and_bridge_key(bridge, monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("OPENCODE_API_KEY", raising=False)
    seen: dict = {}

    def fake_generate(reports_dir, db_path, game_id, color, **kwargs):
        seen.update(kwargs)
        seen["game_id"] = game_id
        seen["color"] = color
        return {
            "game_id": game_id,
            "color": color,
            "report": "## Co se stalo\nHotovo.",
            "provider": "OpenRouter",
            "chars": 24,
            "source": "generated",
            "cache_hit": False,
        }

    monkeypatch.setattr(bridge_module, "generate_narrative", fake_generate)
    call(
        bridge["base"],
        "/llm/config",
        method="POST",
        token=TOKEN,
        body={"depth": "deep", "profile": "luna", "editor_profile": "glm"},
    )
    call(
        bridge["base"],
        "/llm/config",
        method="POST",
        token=TOKEN,
        body={"key_provider": "OpenRouter", "api_key": "sk-test-secret-123456"},
    )
    status, created, _ = call(
        bridge["base"],
        "/jobs",
        method="POST",
        token=TOKEN,
        body={
            "kind": "narrative",
            "game_id": "abcd1234",
            "color": "white",
            "depth": 14,
            "force": True,
        },
    )
    assert status == 202
    assert created["kind"] == "narrative"
    done = wait_done(bridge["base"], created["job_id"])
    assert done["state"] == "done"
    assert done["result"]["report"].startswith("## Co se stalo")
    assert seen["narrative_depth"] == "deep"
    assert seen["draft_selection"]["provider"] == "OpenRouter"
    assert seen["draft_selection"]["model"] == "openai/gpt-6-luna"
    assert seen["editor_selection"]["provider"] == "OpenCode Go"
    assert seen["editor_selection"]["model"] == "glm-5.3-flash"
    assert seen["env_extra"]["OPENROUTER_API_KEY"] == "sk-test-secret-123456"


def test_deep_narrative_get_generation_asks_for_job(bridge):
    call(
        bridge["base"],
        "/llm/config",
        method="POST",
        token=TOKEN,
        body={"depth": "deep", "profile": "luna"},
    )
    status, data, _ = call(bridge["base"], "/games/zzzzzzzz/narrative?generate=1", token=TOKEN)
    assert status == 409
    assert data["error"] == "narrative_depth_requires_job"


def test_selection_overrides_resolve_all_profiles_and_custom(bridge):
    srv = bridge["server"]
    for profile, provider, model in (
        ("default", "", ""),
        ("luna", "OpenRouter", "openai/gpt-6-luna"),
        ("haiku", "OpenRouter", "anthropic/claude-haiku-5.5"),
        ("glm", "OpenCode Go", "glm-5.3-flash"),
    ):
        selected = srv.resolve_selection_override(profile=profile, editor_profile="")
        assert selected["draft"]["provider"] == provider
        assert selected["draft"]["model"] == model
        assert selected["editor"] == selected["draft"]
    custom = srv.resolve_selection_override(
        narrative_depth="deep",
        profile="custom",
        provider="OpenRouter",
        model="openai/gpt-6-luna",
        editor_profile="glm",
    )
    assert custom["depth"] == "deep"
    assert custom["draft"]["profile"] == "custom"
    assert custom["draft"]["provider"] == "OpenRouter"
    assert custom["editor"]["provider"] == "OpenCode Go"
    assert (
        custom["profile_key"]
        == "custom:OpenRouter/openai/gpt-6-luna>custom:OpenCode Go/glm-5.3-flash"
    )


def test_position_deep_dive_job_and_validation(bridge):
    seen = {}

    def fake_position(fen, depth, multipv):
        seen.update(fen=fen, depth=depth, multipv=multipv)
        return {
            "schema": "position_analysis",
            "version": "0.1",
            "fen": fen,
            "side_to_move": "white",
            "score_pov": "side_to_move",
            "depth_requested": depth,
            "multipv": multipv,
            "lines": [
                {
                    "rank": 1,
                    "depth": depth,
                    "score_cp": 38,
                    "mate": None,
                    "pv": ["e2e4"],
                    "pv_san": ["e4"],
                }
            ],
        }

    bridge["server"].position_runner = fake_position
    fen = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
    status, created, _ = call(
        bridge["base"],
        "/jobs",
        method="POST",
        token=TOKEN,
        body={"kind": "position", "fen": fen, "depth": 20, "multipv": 3},
    )
    assert status == 202
    assert created["kind"] == "position"
    done = wait_done(bridge["base"], created["job_id"])
    assert done["state"] == "done"
    assert done["result"]["schema"] == "position_analysis"
    assert done["result"]["lines"][0]["score_cp"] == 38
    assert seen == {"fen": fen, "depth": 20, "multipv": 3}

    for body, error in (
        ({"kind": "position", "fen": "bad", "depth": 20}, "invalid_fen"),
        ({"kind": "position", "fen": fen, "depth": 15}, "invalid_position_depth"),
        ({"kind": "position", "fen": fen, "depth": 20, "multipv": 9}, "invalid_multipv"),
    ):
        status, payload, _ = call(bridge["base"], "/jobs", method="POST", token=TOKEN, body=body)
        assert status == 400
        assert payload["error"] == error

def test_human_feedback_sync_failure_is_recorded_not_silent(tmp_path, monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("db locked")

    monkeypatch.setattr(bridge_module, "sync_human_feedback", boom)
    analytics = str(tmp_path / "analytics.db")
    bridge_module._sync_human_feedback_safe(analytics, str(tmp_path))
    failures = tmp_path / "analytics_failures.jsonl"
    assert failures.is_file()
    entry = json.loads(failures.read_text(encoding="utf-8").splitlines()[-1])
    assert entry["operation"] == "sync_human_feedback"
    assert "RuntimeError: db locked" in entry["error"]
    assert entry["ts"]
