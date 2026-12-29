"""CP1: per-note LLM cache and batch CLI (retry, resume, dry-run, safety)."""

from __future__ import annotations

import hashlib
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from lichess_analyzer_mcp.services import human_llm_cache as cache  # noqa: E402
from lichess_analyzer_mcp.services import human_notes as hn  # noqa: E402
from lichess_analyzer_mcp.services import human_review as hr  # noqa: E402
from scripts import human_review as hr_script  # noqa: E402

PGN = "1. e4 e5 2. Nf3 Nc6 3. Bc4 Nf6 *\n"


def _note(ply: int, san: str, uci: str, text: str) -> dict:
    return {
        "ply": ply,
        "san": san,
        "uci": uci,
        "text": text,
        "created": "2026-12-29T10:00:00Z",
        "updated": "2026-12-29T10:00:00Z",
        "written_after_analysis": True,
        "engine_snapshot": {"classification": "inaccuracy", "best_move_san": "Bc4"},
    }


def _make_data(tmp_path, games: dict[str, list[dict]]):
    data = tmp_path / "data"
    (data / "human_notes").mkdir(parents=True)
    (data / "pgn_cache").mkdir(parents=True)
    for gid, notes in games.items():
        doc = {
            "schema": "human_notes_v1",
            "game_id": gid,
            "updated": "2026-12-29T10:00:00Z",
            "move_notes": notes,
            "game_notes": [],
        }
        (data / "human_notes" / f"{gid}.json").write_text(
            json.dumps(doc, ensure_ascii=False), encoding="utf-8"
        )
        (data / "pgn_cache" / f"{gid}.clocks.pgn").write_text(PGN, encoding="utf-8")
    return data


def _coding(quote: str = "prvni", code: str = "tactical_oversight") -> str:
    return json.dumps(
        {
            "cause_codes": [code],
            "affect_markers": [quote],
            "claims": [{"quote": quote, "claim": "test", "claim_type": "self_report"}],
        },
        ensure_ascii=False,
    )


def _snapshot(root) -> dict[str, tuple[int, int, str]]:
    out: dict[str, tuple[int, int, str]] = {}
    for path in sorted(root.rglob("*")):
        if path.is_file():
            stat = path.stat()
            out[str(path.relative_to(root))] = (
                stat.st_size,
                stat.st_mtime_ns,
                hashlib.sha256(path.read_bytes()).hexdigest(),
            )
    return out


def test_cache_key_is_canonical_and_game_id_is_validated(tmp_path):
    base = dict(codebook_version="v1", prompt_version="hr-v1", model="m1")
    key = cache.cache_key("GameA001", 3, "text", **base)
    assert cache.cache_key("GameA001", 3, "text", **base) == key
    assert cache.cache_key("GameA001", 3, "iny text", **base) != key
    assert cache.cache_key("GameA001", 3, "text", **{**base, "model": "m2"}) != key
    assert cache.cache_key("GameA001", 3, "text", **{**base, "codebook_version": "v2"}) != key
    assert cache.cache_key("GameA001", 4, "text", **base) != key
    with pytest.raises(ValueError):
        cache.validate_game_id("../../evil")
    with pytest.raises(ValueError):
        cache.cache_path(tmp_path, "../evil")
    assert cache.find_fresh_entry(tmp_path, "../evil", 3, "text", codebook_version="v1") is None
    # Read-only lookup of a missing cache never creates the cache directory.
    doc, err = cache.load_cache_doc(tmp_path, "GameA001")
    assert err is None and doc == cache.blank_cache_doc("GameA001")
    assert not (tmp_path / "human_llm_cache").exists()


def test_cli_batch_retry_resume_and_usage(tmp_path, monkeypatch, capsys):
    data = _make_data(
        tmp_path,
        {
            "GameC001": [
                _note(3, "Nf3", "g1f3", "prvni poznamka o tahu"),
                _note(4, "Nc6", "b8c6", "druha poznamka o tahu"),
            ]
        },
    )
    monkeypatch.setenv("LICHESS_DATA_DIR", str(data))
    monkeypatch.setattr(hr_script.time, "sleep", lambda *_a, **_k: None)
    calls: list[tuple[str, str]] = []
    state = {"a": 0, "b": 0}

    def fake(system, user, provider, model, timeout):
        kind = "a" if "prvni" in user else "b"
        calls.append((kind, user))
        if kind == "a":
            state["a"] += 1
            if state["a"] == 1:
                return None, {"error": "Timeout"}
            if state["a"] == 2:
                return "not json", {}
            return _coding("prvni"), {
                "provider": "Test",
                "prompt_tokens": 100,
                "completion_tokens": 20,
                "total_tokens": 120,
                "cost_usd": 0.001,
                "cost_basis": "provider_estimate",
                "latency_s": 0.5,
            }
        state["b"] += 1
        return None, {"error": "HTTP 500"}

    monkeypatch.setattr(hr_script, "_call_llm_messages", fake)
    code = hr_script.main(["--all-notes", "--llm"])
    assert code == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["games_total"] == 1 and summary["games_processed"] == 1
    assert summary["notes_total"] == 2
    assert summary["cache_hits"] == 0
    assert summary["llm_coded_this_run"] == 1
    assert summary["failed_notes"] == 1
    assert summary["api_requests"] == 6
    usage = summary["usage_this_run"]
    assert usage["prompt_tokens"] == 100
    assert usage["completion_tokens"] == 20
    assert usage["total_tokens"] == 120
    assert usage["cost_usd_sum"] == pytest.approx(0.001)
    assert usage["cost_basis_values"] == ["provider_estimate"]
    assert usage["cost_missing_requests"] == 5
    assert [kind for kind, _ in calls].count("a") == 3
    assert [kind for kind, _ in calls].count("b") == 3
    a_calls = [user for kind, user in calls if kind == "a"]
    assert "RETRY FEEDBACK" not in a_calls[0]
    assert "RETRY FEEDBACK" in a_calls[1] and "RETRY FEEDBACK" in a_calls[2]
    b_calls = [user for kind, user in calls if kind == "b"]
    assert "RETRY FEEDBACK" in b_calls[1] and "RETRY FEEDBACK" in b_calls[2]

    cache_doc = json.loads((data / "human_llm_cache" / "GameC001.json").read_text("utf-8"))
    entries = list(cache_doc["entries"].values())
    assert len(entries) == 1
    assert entries[0]["attempts"] == 3
    assert entries[0]["llm"]["cause_codes"] == ["tactical_oversight"]
    assert entries[0]["usage"]["prompt_tokens"] == 100
    assert len(cache_doc["failures"]) == 1

    # --resume: A is served from cache (0 API calls), B is retried (max 3).
    calls.clear()
    state["b"] = 0
    code2 = hr_script.main(["--all-notes", "--llm", "--resume"])
    assert code2 == 0
    summary2 = json.loads(capsys.readouterr().out)
    assert summary2["cache_hits"] == 1
    assert summary2["failed_notes"] == 1
    assert summary2["api_requests"] == 3
    assert [kind for kind, _ in calls].count("a") == 0
    assert [kind for kind, _ in calls].count("b") == 3


def test_cli_quote_must_be_verbatim_triggers_retry(tmp_path, monkeypatch, capsys):
    data = _make_data(tmp_path, {"GameQ001": [_note(3, "Nf3", "g1f3", "tah je dobry")]})
    monkeypatch.setenv("LICHESS_DATA_DIR", str(data))
    monkeypatch.setattr(hr_script.time, "sleep", lambda *_a, **_k: None)
    calls: list[str] = []

    def fake(system, user, provider, model, timeout):
        calls.append(user)
        if len(calls) == 1:
            bad = {
                "cause_codes": ["tactical_oversight"],
                "affect_markers": ["tah"],
                "claims": [{"quote": "neco jineho", "claim": "test", "claim_type": "self_report"}],
            }
            return json.dumps(bad, ensure_ascii=False), {}
        return _coding("tah"), {}

    monkeypatch.setattr(hr_script, "_call_llm_messages", fake)
    assert hr_script.main(["--all-notes", "--llm"]) == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["api_requests"] == 2 and summary["llm_coded_this_run"] == 1
    assert "RETRY FEEDBACK" in calls[1]
    assert "llm_quote_not_verbatim" in calls[1]
    cache_doc = json.loads((data / "human_llm_cache" / "GameQ001.json").read_text("utf-8"))
    assert list(cache_doc["entries"].values())[0]["attempts"] == 2


def test_cli_failure_never_overwrites_valid_cache_and_corrupt_file_untouched(
    tmp_path, monkeypatch, capsys
):
    data = _make_data(tmp_path, {"GameD001": [_note(3, "Nf3", "g1f3", "text v1")]})
    monkeypatch.setenv("LICHESS_DATA_DIR", str(data))
    monkeypatch.setattr(hr_script.time, "sleep", lambda *_a, **_k: None)

    def fake_ok(system, user, provider, model, timeout):
        return _coding("text"), {"provider": "Test"}

    monkeypatch.setattr(hr_script, "_call_llm_messages", fake_ok)
    assert hr_script.main(["--all-notes", "--llm"]) == 0
    capsys.readouterr()
    cache_file = data / "human_llm_cache" / "GameD001.json"
    original = json.loads(cache_file.read_text("utf-8"))
    assert len(original["entries"]) == 1

    notes_path = data / "human_notes" / "GameD001.json"
    doc = json.loads(notes_path.read_text("utf-8"))
    doc["move_notes"][0]["text"] = "text v2"
    notes_path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")

    fail_calls: list[str] = []

    def fake_fail(system, user, provider, model, timeout):
        fail_calls.append(user)
        return None, {"error": "HTTP 500"}

    monkeypatch.setattr(hr_script, "_call_llm_messages", fake_fail)
    assert hr_script.main(["--all-notes", "--llm"]) == 0
    summary = json.loads(capsys.readouterr().out)
    assert len(fail_calls) == 3
    assert summary["failed_notes"] == 1 and summary["llm_coded_this_run"] == 0
    after = json.loads(cache_file.read_text("utf-8"))
    assert after["entries"] == original["entries"]
    assert len(after["failures"]) == 1

    doc["move_notes"][0]["text"] = "text v1"
    notes_path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")

    def fake_must_not_call(*_a, **_k):
        raise AssertionError("cache hit should not call the LLM")

    monkeypatch.setattr(hr_script, "_call_llm_messages", fake_must_not_call)
    assert hr_script.main(["--all-notes", "--llm", "--resume"]) == 0
    summary_hit = json.loads(capsys.readouterr().out)
    assert summary_hit["cache_hits"] == 1 and summary_hit["api_requests"] == 0

    # Corrupt cache file: game is skipped with an error and the file stays byte-identical.
    data2 = _make_data(tmp_path / "sub", {"GameD002": [_note(3, "Nf3", "g1f3", "text")]})
    monkeypatch.setenv("LICHESS_DATA_DIR", str(data2))
    corrupt_path = data2 / "human_llm_cache" / "GameD002.json"
    corrupt_path.parent.mkdir(parents=True, exist_ok=True)
    corrupt_bytes = b"{not-json"
    corrupt_path.write_bytes(corrupt_bytes)
    code = hr_script.main(["--all-notes", "--llm"])
    assert code == 0
    out = json.loads(capsys.readouterr().out)
    assert out["errors"] and out["errors"][0]["game_id"] == "GameD002"
    assert out["api_requests"] == 0
    assert corrupt_path.read_bytes() == corrupt_bytes


def test_cli_dry_run_makes_zero_calls_and_zero_writes(tmp_path, monkeypatch, capsys):
    data = _make_data(
        tmp_path,
        {
            "GameE001": [
                _note(3, "Nf3", "g1f3", "prvni poznamka o tahu"),
                _note(4, "Nc6", "b8c6", "druha poznamka o tahu"),
            ]
        },
    )
    monkeypatch.setenv("LICHESS_DATA_DIR", str(data))

    def fake_must_not_call(*_a, **_k):
        raise AssertionError("dry-run must not call the LLM")

    monkeypatch.setattr(hr_script, "_call_llm_messages", fake_must_not_call)
    before = _snapshot(tmp_path)
    code = hr_script.main(["--all-notes", "--llm", "--dry-run"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["dry_run"] is True
    assert payload["games"] == 1
    assert payload["notes_total"] == 2
    assert payload["cache_hits"] == 0
    assert payload["notes_to_code"] == 2
    chars = payload["prompt_chars_system"] + payload["prompt_chars_user"]
    assert payload["prompt_chars_system"] > 0 and payload["prompt_chars_user"] > 0
    assert payload["estimated_prompt_tokens"] == chars // 4
    assert payload["assumed_completion_tokens_per_note"] == 150
    assert payload["estimated_completion_tokens"] == 300
    assert payload["token_estimate_basis"] == "heuristic_chars_div_4"
    assert _snapshot(tmp_path) == before
    assert not (data / "human_llm_cache").exists()


def test_single_game_cli_regression_without_llm(tmp_path):
    gid = "abcd1234"
    notes = hn.empty_notes(gid)
    notes = hn.apply_note(
        notes,
        {"kind": "move", "ply": 1, "san": "e4", "uci": "e2e4", "text": "dobry tah"},
        engine_snapshot={},
        now="2026-12-29T10:00:00Z",
    )
    notes_path = tmp_path / "notes.json"
    report_path = tmp_path / "report.json"
    pgn_path = tmp_path / "game.pgn"
    out_path = tmp_path / "review.json"
    notes_path.write_text(json.dumps(notes, ensure_ascii=False), encoding="utf-8")
    report = {
        "compact": {
            "v": "3.0",
            "game": {"id": gid, "color": "white", "depth": 8},
            "flags": [],
        },
        "detailed": {
            "schema_version": "1.2",
            "color": "white",
            "depth": {"depth": 8},
            "flagged_moves": [],
        },
    }
    report_path.write_text(json.dumps(report), encoding="utf-8")
    pgn_path.write_text("1. e4 e5 2. Nf3 Nc6 *\n", encoding="utf-8")
    code = hr_script.main(
        [
            "--game-id",
            gid,
            "--notes",
            str(notes_path),
            "--report",
            str(report_path),
            "--pgn",
            str(pgn_path),
            "--out",
            str(out_path),
        ]
    )
    assert code == 0
    out = json.loads(out_path.read_text("utf-8"))
    assert out["schema"] == hr.SCHEMA
    assert out["status"] == "deterministic_only"
    assert len(out["notes"]) == 1 and out["notes"][0]["ply"] == 1


def test_cli_rejects_unknown_codebook(tmp_path, monkeypatch):
    monkeypatch.setenv("LICHESS_DATA_DIR", str(tmp_path))
    with pytest.raises(SystemExit) as exc:
        hr_script.main(["--all-notes", "--codebook", "cause_axes_v2"])
    assert "codebook_not_implemented" in str(exc.value)
