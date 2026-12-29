"""Human review (S-layer): deterministic join, token verification, LLM guard."""

from __future__ import annotations

import json
import os
import sqlite3
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from lichess_analyzer_mcp.services import human_notes as hn  # noqa: E402
from lichess_analyzer_mcp.services import human_review as hr  # noqa: E402
from scripts import human_review as hr_script  # noqa: E402

GAME = "abcd1234"
PGN = """[Event "Test"]
[White "A"]
[Black "B"]
[Result "0-1"]

1. e4 e5 2. Nf3 Nc6 3. Bc4 Nf6 4. O-O Be7 5. Re1 d6 *
"""


def _report() -> dict:
    return {
        "compact": {
            "v": "3.0",
            "game": {"id": GAME, "color": "black", "result": "0-1", "depth": 16},
            "flags": [
                {
                    "ply": 8,
                    "move": "Be7",
                    "class": "inaccuracy",
                    "cp": 75,
                    "best": "Nxe4",
                    "wp_loss": 0.126,
                },
                {
                    "ply": 10,
                    "move": "d6",
                    "class": "inaccuracy",
                    "cp": 61,
                    "best": "Nxe4",
                    "wp_loss": 0.1017,
                },
            ],
        },
        "detailed": {
            "schema_version": "1.2",
            "color": "black",
            "depth": {"depth": 16},
            "analysis": {"run_id": "run-x"},
            "flagged_moves": [
                {
                    "ply": 8,
                    "san": "Be7",
                    "uci": "f8e7",
                    "classification": "inaccuracy",
                    "cp_loss": 75.0,
                    "best_move_san": "Nxe4",
                    "wp_loss": 0.126,
                    "eval_before_mover_cp": 41.0,
                    "eval_after_mover_cp": -47.0,
                    "eval_source": "sf_test",
                    "game_impact": "equal_to_equal",
                    "phase": "opening",
                    "engine_lines": [
                        {"rank": 1, "san": "Nxe4", "eval_cp": 28, "pv": ["Nxe4", "Bd5"]}
                    ],
                },
                {
                    "ply": 10,
                    "san": "d6",
                    "uci": "d7d6",
                    "classification": "inaccuracy",
                    "cp_loss": 61.0,
                    "best_move_san": "Nxe4",
                    "wp_loss": 0.1017,
                    "eval_before_mover_cp": 26.0,
                    "eval_after_mover_cp": -45.0,
                    "eval_source": "sf_test",
                    "game_impact": "equal_to_equal",
                    "phase": "opening",
                    "engine_lines": [
                        {"rank": 1, "san": "Nxe4", "eval_cp": 16, "pv": ["Nxe4", "Rxe4", "d5"]}
                    ],
                },
            ],
        },
    }


def _notes() -> dict:
    doc = hn.empty_notes(GAME)
    now = "2026-12-28T10:00:00Z"
    doc = hn.apply_note(
        doc,
        {
            "kind": "move",
            "ply": 8,
            "san": "Be7",
            "uci": "f8e7",
            "text": "4... Be7: bál jsem se Nxe4 a pokračování 4... Nxe4 s Re1. 4... Qh5 nejde.",
        },
        engine_snapshot={
            "color": "black",
            "depth": 16,
            "classification": "inaccuracy",
            "cp_loss": 75.0,
            "best_move_san": "Nxe4",
        },
        now=now,
    )
    doc = hn.apply_note(
        doc,
        {
            "kind": "move",
            "ply": 10,
            "san": "d6",
            "uci": "d7d6",
            "text": "5... d6: nevšiml jsem si 5... Nxe4 a d5. Hrál jsem 5... d6. 9... Qh5 mimo.",
        },
        # Deliberately wrong snapshot best to test mismatch detection.
        engine_snapshot={
            "color": "black",
            "depth": 16,
            "classification": "inaccuracy",
            "cp_loss": 61.0,
            "best_move_san": "Nc6",
        },
        now=now,
    )
    doc = hn.apply_note(
        doc,
        {
            "kind": "move",
            "ply": 9,
            "san": "Qh5",
            "uci": "d1h5",
            "text": "5. Re1 je podle mě správně.",
        },
        now=now,
    )
    doc = hn.apply_note(
        doc,
        {"kind": "game", "id": "game", "text": "Chtěl jsem hrát aktivně, ale přišel jsem o plán."},
        now=now,
    )
    return doc


def test_extract_move_tokens_handles_dots_ellipsis_and_plain_san():
    tokens = hr.extract_move_tokens(
        "Po 12. Rg1 přišlo 12... Qxf2+ a správně bylo 12\u2026 Bxf2+. Nxe4 bez čísla se nepočítá."
    )
    assert [(t["ply"], t["side"], t["san"]) for t in tokens] == [
        (23, "white", "Rg1"),
        (24, "black", "Qxf2+"),
        (24, "black", "Bxf2+"),
    ]


def test_build_human_review_joins_engine_facts_and_verifies_tokens():
    review = hr.build_human_review(
        _notes(),
        _report(),
        PGN,
        notes_source="n.json",
        report_source="r.json",
        pgn_source="p.pgn",
        generated="2026-12-28T12:00:00Z",
    )
    assert review["schema"] == "human_review_v1" and review["status"] == "deterministic_only"
    assert review["color"] == "black"
    summary = review["engine_summary"]
    assert summary["flagged_total"] == 2
    assert summary["notes_total"] == 3 and summary["game_notes_total"] == 1
    assert summary["commented_flags"] == [8, 10]
    assert summary["comment_coverage"] == 1.0
    assert summary["commented_any_share"] == 0.3
    assert summary["uncommented_flagged_plies"] == []
    assert summary["identity_mismatch_plies"] == [9]
    assert summary["notes_identity_ok"] == 2
    # Comment text needs no move number: the note is paired by its ply anchor;
    # tokens_* only count extra numbered move mentions inside the prose.
    assert "ply/san/uci" in summary["tokens_scope"]

    by_ply = {n["ply"]: n for n in review["notes"]}
    n8 = by_ply[8]
    assert n8["identity"]["san_match"] is True and n8["identity"]["uci_match"] is True
    assert n8["engine"]["classification"] == "inaccuracy"
    assert n8["engine"]["cp_loss"] == 75.0
    assert n8["engine"]["best_move_san"] == "Nxe4"
    assert n8["engine"]["engine_best_pv"] == ["Nxe4", "Bd5"]
    assert n8["snapshot_matches_report"] is True
    statuses8 = {t["token"]: t["status"] for t in n8["tokens"]}
    assert statuses8["4... Be7"] == "played_match"
    assert statuses8["4... Nxe4"] == "engine_best_match"
    assert statuses8["4... Qh5"] == "illegal"

    n10 = by_ply[10]
    assert n10["snapshot_matches_report"] is False  # snapshot best Nc6 vs report Nxe4
    statuses10 = {t["token"]: t["status"] for t in n10["tokens"]}
    assert statuses10["5... Nxe4"] == "engine_best_match"
    assert statuses10["5... d6"] == "played_match"
    assert statuses10["9... Qh5"] == "out_of_range"

    n9 = by_ply[9]
    assert n9["identity"]["san_match"] is False and n9["identity"]["uci_match"] is False
    assert n9["identity"]["played_san"] == "Re1"
    assert n9["engine"] is None and n9["snapshot_matches_report"] is None
    assert n9["tokens"][0]["status"] == "played_match"
    assert review["game_notes"][0]["id"] == "game"


def test_llm_coding_validation_is_fail_closed():
    review = hr.build_human_review(_notes(), _report(), PGN)
    coding = {
        "summary": "Hráč popisuje obavu z výměny a přehlédnutý taktický prostředek.",
        "notes": [
            {
                "ply": 8,
                "cause_codes": ["threat_avoidance"],
                "affect_markers": ["bál"],
                "claims": [
                    {
                        "quote": "bál jsem se Nxe4",
                        "claim": "obava z Nxe4",
                        "claim_type": "self_report",
                    }
                ],
            },
            {
                "ply": 10,
                "cause_codes": ["tactical_oversight"],
                "affect_markers": [],
                "claims": [
                    {
                        "quote": "nevšiml jsem si",
                        "claim": "přehlédnutí",
                        "claim_type": "self_report",
                    }
                ],
            },
            {"ply": 9, "cause_codes": ["other"], "affect_markers": [], "claims": []},
        ],
    }
    clean = hr.validate_llm_coding(coding, review)
    assert len(clean["notes"]) == 3
    hr.apply_llm_coding(review, coding, provider="Test", model="m1")
    assert review["status"] == "llm_coded"
    assert review["llm"]["codebook_version"] == hr.CODEBOOK_VERSION
    assert review["notes"][0]["llm"]["cause_codes"] == ["threat_avoidance"]

    def bad(mutate):
        data = json.loads(json.dumps(coding))
        mutate(data)
        with pytest.raises(ValueError):
            hr.validate_llm_coding(data, review)

    bad(lambda d: d["notes"][0]["claims"][0].update(quote="toto tam není"))
    bad(lambda d: d["notes"][0].update(cause_codes=["made_up_code"]))
    bad(lambda d: d["notes"][0].update(affect_markers=["nesmysl"]))
    bad(lambda d: d.update(summary="Toto je jasný pattern hráče."))
    bad(lambda d: d["notes"].pop())
    bad(lambda d: d["notes"][1].update(ply=8))
    bad(lambda d: d["notes"][0]["claims"][0].update(claim_type="personality"))
    assert hr.parse_llm_coding("```json\n" + json.dumps(coding) + "\n```", review)["summary"]
    with pytest.raises(ValueError):
        hr.parse_llm_coding("not json", review)


def test_codebook_v1_adds_auto_script_engine_understanding_and_calculation_split():
    assert hr.CODEBOOK_VERSION == "v1"
    for code in (
        "auto_script",
        "engine_understanding",
        "calculation_narrowing",
        "affect_emotional",
    ):
        assert code in hr.CAUSE_CODES
    review = hr.build_human_review(_notes(), _report(), PGN)
    coding = {
        "summary": "Kódy jsou přiřazené podle slov hráče.",
        "notes": [
            {
                "ply": 8,
                "cause_codes": ["auto_script", "affect_emotional"],
                "affect_markers": ["bál"],
                "claims": [
                    {
                        "quote": "bál jsem se Nxe4",
                        "claim": "obava z Nxe4",
                        "claim_type": "self_report",
                    }
                ],
            },
            {
                "ply": 10,
                "cause_codes": ["engine_understanding", "calculation_narrowing"],
                "affect_markers": [],
                "claims": [
                    {
                        "quote": "nevšiml jsem si",
                        "claim": "přehlédnutí",
                        "claim_type": "self_report",
                    }
                ],
            },
            {"ply": 9, "cause_codes": ["other"], "affect_markers": [], "claims": []},
        ],
    }
    clean = hr.validate_llm_coding(coding, review)
    by_ply = {item["ply"]: item["cause_codes"] for item in clean["notes"]}
    assert by_ply[8] == ["auto_script", "affect_emotional"]
    assert by_ply[10] == ["engine_understanding", "calculation_narrowing"]


def test_human_review_cli_deterministic_and_llm_failure(tmp_path, monkeypatch):
    # Keep repo .env keys out of the pytest process; LLM is stubbed below.
    monkeypatch.setattr(hr_script, "_load_env", lambda: None)
    notes = tmp_path / "abcd1234.json"
    report = tmp_path / "single_game_abcd1234_20261228_000000.json"
    pgn = tmp_path / "abcd1234.pgn"
    out = tmp_path / "review.json"
    notes.write_text(json.dumps(_notes(), ensure_ascii=False), encoding="utf-8")
    report.write_text(json.dumps(_report(), ensure_ascii=False), encoding="utf-8")
    pgn.write_text(PGN, encoding="utf-8")

    code = hr_script.main(
        ["--notes", str(notes), "--report", str(report), "--pgn", str(pgn), "--out", str(out)]
    )
    assert code == 0
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["status"] == "deterministic_only"
    assert data["engine_summary"]["comment_coverage"] == 1.0
    assert data["source"]["notes"] == "abcd1234.json"

    # LLM requested but unavailable: deterministic review is still written, exit 1.
    monkeypatch.setattr(
        hr_script,
        "_call_llm_messages",
        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("no key")),
    )
    out2 = tmp_path / "review_llm.json"
    code = hr_script.main(
        [
            "--notes",
            str(notes),
            "--report",
            str(report),
            "--pgn",
            str(pgn),
            "--out",
            str(out2),
            "--llm",
        ]
    )
    assert code == 1
    data2 = json.loads(out2.read_text(encoding="utf-8"))
    assert data2["status"] == "deterministic_only" and "no key" in data2["llm_error"]

    # LLM requested and returns valid JSON: status llm_coded.
    good = {
        "summary": "Hráč popisuje obavu a přehlédnutý prostředek.",
        "notes": [
            {
                "ply": 8,
                "cause_codes": ["threat_avoidance"],
                "affect_markers": ["bál"],
                "claims": [
                    {"quote": "bál jsem se Nxe4", "claim": "obava", "claim_type": "self_report"}
                ],
            },
            {"ply": 10, "cause_codes": ["tactical_oversight"], "affect_markers": [], "claims": []},
            {"ply": 9, "cause_codes": ["other"], "affect_markers": [], "claims": []},
        ],
    }
    monkeypatch.setattr(
        hr_script,
        "_call_llm_messages",
        lambda system, user, provider, model, timeout: (
            json.dumps(good),
            {"provider": provider, "model": "fake-model"},
        ),
    )
    out3 = tmp_path / "review_ok.json"
    code = hr_script.main(
        [
            "--notes",
            str(notes),
            "--report",
            str(report),
            "--pgn",
            str(pgn),
            "--out",
            str(out3),
            "--llm",
        ]
    )
    assert code == 0
    data3 = json.loads(out3.read_text(encoding="utf-8"))
    assert data3["status"] == "llm_coded" and data3["llm"]["model"] == "fake-model"


def test_human_review_cli_refreshes_sqlite_archive_when_in_data_layout(tmp_path, monkeypatch):
    monkeypatch.setattr(hr_script, "_load_env", lambda: None)
    data = tmp_path / "data"
    reports = data / "reports"
    notes_dir = data / "human_notes"
    review_dir = data / "human_review"
    pgn_dir = data / "pgn_cache"
    for folder in (reports, notes_dir, review_dir, pgn_dir):
        folder.mkdir(parents=True)
    notes = notes_dir / f"{GAME}.json"
    report = reports / f"single_game_{GAME}_20261228_000000.json"
    pgn = pgn_dir / f"{GAME}.clocks.pgn"
    out = review_dir / f"{GAME}_black_20261228.json"
    notes.write_text(json.dumps(_notes(), ensure_ascii=False), encoding="utf-8")
    report.write_text(json.dumps(_report(), ensure_ascii=False), encoding="utf-8")
    pgn.write_text(PGN, encoding="utf-8")

    code = hr_script.main(
        [
            "--notes",
            str(notes),
            "--report",
            str(report),
            "--pgn",
            str(pgn),
            "--out",
            str(out),
        ]
    )
    assert code == 0
    db = data / "analytics.db"
    assert db.is_file()
    with sqlite3.connect(str(db)) as conn:
        conn.row_factory = sqlite3.Row
        note_count = conn.execute("SELECT COUNT(*) FROM human_notes").fetchone()[0]
        game = dict(conn.execute("SELECT * FROM human_games WHERE game_id=?", (GAME,)).fetchone())
        events = dict(
            conn.execute(
                "SELECT COUNT(*) AS total, COALESCE(SUM(is_flag), 0) AS flags, "
                "COALESCE(SUM(has_note), 0) AS noted FROM human_events"
            ).fetchone()
        )
    assert note_count == 4
    assert game["color"] == "black"
    assert game["stale_review"] == 0
    assert game["review_file"] == out.name
    # CP1: live notes add a game_note card (event kind game_note, ply 0) to SQLite.
    assert events == {"total": 4, "flags": 2, "noted": 4}
