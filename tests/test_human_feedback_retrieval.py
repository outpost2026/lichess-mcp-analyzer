"""P0 human-feedback retrieval: event store, BM25/RRF, gaps, LOGO eval."""

from __future__ import annotations

import hashlib
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from lichess_analyzer_mcp.services import human_feedback_retrieval as hfr  # noqa: E402
from scripts import human_feedback_retrieval as cli  # noqa: E402


def _pgn(white_clocks: list[tuple[str, str]], black_clocks: list[tuple[str, str]]) -> str:
    lines = [
        '[Event "Test"]',
        '[TimeControl "180+2"]',
        "",
    ]
    pairs = zip(white_clocks, black_clocks)
    out = []
    for index, (white, black) in enumerate(pairs, start=1):
        san_w, clk_w = white
        san_b, clk_b = black
        out.append(f"{index}. {san_w} {{ [%clk {clk_w}] }} {index}... {san_b} {{ [%clk {clk_b}] }}")
    lines.append(" ".join(out))
    return "\n".join(lines) + "\n"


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
        },
        "detailed": {
            "schema_version": "1.2",
            "color": color,
            "depth": {"depth": 12},
            "flagged_moves": detailed_flags,
            "patterns": [
                {
                    "pattern_id": "T",
                    "pattern_name": "tactical_shaped_move_error",
                    "evidence": [
                        {"ply": f["ply"]} for f in detailed_flags if f.get("motif") == "capture"
                    ],
                }
            ],
        },
    }


def _review(
    game_id: str,
    color: str,
    report_name: str,
    notes: list[dict],
    game_notes: list[dict],
    *,
    flagged_total: int,
    commented: list[int],
    uncommented: list[int],
    llm_root: dict | None = None,
) -> dict:
    coverage = round(len(commented) / flagged_total, 4) if flagged_total else None
    return {
        "schema": "human_review_v1",
        "version": "1.0",
        "generated": "2026-12-28T13:36:07Z",
        "status": "deterministic_only",
        "game_id": game_id,
        "color": color,
        "source": {
            "notes": f"{game_id}.json",
            "report": report_name,
            "pgn": f"{game_id}.clocks.pgn",
            "notes_updated": "2026-12-28T13:30:00Z",
            "depth": None,
        },
        "engine_summary": {
            "notes_total": len(notes),
            "game_notes_total": len(game_notes),
            "flagged_total": flagged_total,
            "commented_flags": commented,
            "uncommented_flagged_plies": uncommented,
            "comment_coverage": coverage,
            "commented_any_share": 0.1,
            "pgn_plies": 4,
            "tokens_total": 0,
            "token_status_counts": {},
            "identity_mismatch_plies": [],
            "notes_identity_ok": len(notes),
            "written_before_analysis": [],
        },
        "notes": notes,
        "game_notes": game_notes,
        "llm": llm_root,
    }


def _note(
    ply: int,
    san: str,
    uci: str,
    text: str,
    *,
    classification: str = "inaccuracy",
    best: str = "Bc4",
    cp_loss: float = 60.0,
    cause_codes: list[str] | None = None,
) -> dict:
    return {
        "ply": ply,
        "san": san,
        "uci": uci,
        "comment": text,
        "created": "2026-12-28T13:00:00Z",
        "updated": "2026-12-28T13:00:00Z",
        "written_after_analysis": True,
        "engine": {
            "classification": classification,
            "cp_loss": cp_loss,
            "wp_loss": 0.1,
            "best_move_san": best,
            "eval_before_mover_cp": 20,
            "eval_after_mover_cp": -40,
            "phase": "opening",
            "engine_best_pv": [best],
        },
        "engine_snapshot": {
            "color": "white",
            "depth": 12,
            "classification": classification,
            "cp_loss": cp_loss,
            "wp_loss": 0.1,
            "best_move_san": best,
            "eval_before_mover_cp": 20.0,
            "eval_after_mover_cp": -40.0,
            "run_id": "run-test",
            "eval_source": "test",
            "source_report": "report.json",
        },
        "snapshot_matches_report": True,
        "identity": {
            "san_match": True,
            "uci_match": True,
            "played_san": san,
            "in_report_flags": True,
        },
        "tokens": [],
        "llm": {"cause_codes": list(cause_codes or [])} if cause_codes is not None else None,
    }


def _make_fixture(root) -> None:
    reports = root / "reports"
    reviews = root / "human_review"
    pgns = root / "pgn_cache"
    reports.mkdir(parents=True)
    reviews.mkdir(parents=True)
    pgns.mkdir(parents=True)

    pgn1 = _pgn(
        [("e4", "0:03:00"), ("Nf3", "0:02:55")],
        [("e5", "0:03:00"), ("Nc6", "0:02:50")],
    )
    pgn2 = _pgn(
        [("d4", "0:03:00"), ("Nf3", "0:02:52")],
        [("d5", "0:03:00"), ("Nf6", "0:02:48")],
    )
    pgn3 = _pgn(
        [("c4", "0:03:00"), ("Nf3", "0:02:50")],
        [("c5", "0:03:00"), ("Nc6", "0:02:47")],
    )
    for game_id, text in (("GameA001", pgn1), ("GameB002", pgn2), ("GameC003", pgn3)):
        (pgns / f"{game_id}.clocks.pgn").write_text(text, encoding="utf-8")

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
                "time_spent_s": 7.0,
                "clock_remaining_s": 175.0,
                "patterns": ["T"],
            }
        ],
        [
            {
                "ply": 3,
                "san": "Nf3",
                "classification": "inaccuracy",
                "cp_loss": 60.0,
                "best_move_san": "Bc4",
                "phase": "opening",
                "motif": "capture",
                "engine_lines": [{"rank": 1, "pv": ["Bc4", "Nf6"]}],
            }
        ],
    )
    report_b = _report(
        "GameB002",
        "white",
        [
            {
                "ply": 3,
                "move": "Nf3",
                "class": "inaccuracy",
                "cp": 70,
                "best": "Nc3",
                "wp_loss": 0.11,
                "time_spent_s": 10.0,
                "clock_remaining_s": 172.0,
                "patterns": ["T"],
            }
        ],
        [
            {
                "ply": 3,
                "san": "Nf3",
                "classification": "inaccuracy",
                "cp_loss": 70.0,
                "best_move_san": "Nc3",
                "phase": "middlegame",
                "engine_lines": [],
            }
        ],
    )
    report_c = _report(
        "GameC003",
        "white",
        [
            {
                "ply": 1,
                "move": "c4",
                "class": "inaccuracy",
                "cp": 55,
                "best": "e4",
                "wp_loss": 0.08,
                "patterns": ["B"],
            },
            {
                "ply": 3,
                "move": "Nf3",
                "class": "mistake",
                "cp": 210,
                "best": "Nc3",
                "wp_loss": 0.25,
                "patterns": [],
            },
        ],
        [
            {
                "ply": 3,
                "san": "Nf3",
                "classification": "mistake",
                "cp_loss": 210.0,
                "best_move_san": "Nc3",
                "phase": "opening",
                "engine_lines": [],
            }
        ],
    )
    for name, doc in (
        ("single_game_GameA001_20261228_100000.json", report_a),
        ("single_game_GameB002_20261228_100000.json", report_b),
        ("single_game_GameC003_20261228_100000.json", report_c),
    ):
        (reports / name).write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")

    review_a = _review(
        "GameA001",
        "white",
        "single_game_GameA001_20261228_100000.json",
        [
            _note(
                3,
                "Nf3",
                "g1f3",
                "bál jsem se a hrál jsem opatrně",
                cause_codes=["threat_avoidance"],
            ),
            _note(4, "Nc6", "b8c6", "soupeř hrál rychle", classification="inaccuracy"),
        ],
        [{"id": "game", "text": "herní poznámka A", "written_after_analysis": True}],
        flagged_total=1,
        commented=[3],
        uncommented=[],
        llm_root={
            "provider": "Test",
            "model": "m1",
            "codebook_version": "v1",
            "prompt_version": "hr-v1",
            "summary": "test",
        },
    )
    review_b = _review(
        "GameB002",
        "white",
        "single_game_GameB002_20261228_100000.json",
        [_note(3, "Nf3", "g1f3", "hrál jsem automaticky podle skriptu", best="Nc3")],
        [{"id": "game", "text": "prohra na čas", "written_after_analysis": True}],
        flagged_total=1,
        commented=[3],
        uncommented=[],
    )
    review_c = _review(
        "GameC003",
        "white",
        "single_game_GameC003_20261228_100000.json",
        [],
        [],
        flagged_total=2,
        commented=[],
        uncommented=[1, 3],
    )
    for name, doc in (
        ("GameA001_white_20261228.json", review_a),
        ("GameB002_white_20261228.json", review_b),
        ("GameC003_white_20261228.json", review_c),
    ):
        (reviews / name).write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")


def test_parse_pgn_clocks_white_and_black(tmp_path):
    _make_fixture(tmp_path)
    text = (tmp_path / "pgn_cache" / "GameA001.clocks.pgn").read_text(encoding="utf-8")
    clocks = hfr.parse_pgn_clocks(text)
    assert set(clocks) == {1, 2, 3, 4}
    assert clocks[1]["mover_color"] == "white"
    assert clocks[2]["mover_color"] == "black"
    assert clocks[3]["san"] == "Nf3"
    assert clocks[3]["clock_remaining_s"] == 175.0
    assert clocks[3]["time_spent_s"] == 7.0
    assert clocks[4]["mover_color"] == "black"
    assert clocks[4]["clock_remaining_s"] == 170.0
    assert clocks[4]["time_spent_s"] == 12.0
    assert hfr.parse_pgn_clocks("") == {}


def test_event_store_keeps_fact_claim_interpretation_separate(tmp_path):
    _make_fixture(tmp_path)
    events, games, _sources, warnings = hfr.build_event_store(tmp_path)
    assert warnings == []
    assert [g["game_id"] for g in games] == ["GameA001", "GameB002", "GameC003"]

    by_id = {event["event_id"]: event for event in events}
    flag = by_id["GameA001:3"]
    assert flag["is_flag"] is True and flag["has_note"] is True
    assert flag["engine_fact"]["classification"] == "inaccuracy"
    assert flag["engine_fact"]["best_move_san"] == "Bc4"
    assert flag["engine_fact"]["patterns"] == ["T"]
    assert flag["engine_fact"]["time_spent_s"] == 7.0
    assert flag["engine_fact"]["clock_remaining_s"] == 175.0
    assert flag["author_claim"]["text"] == "bál jsem se a hrál jsem opatrně"
    assert flag["author_claim"]["written_after_analysis"] is True
    assert flag["analyst_interpretation"]["cause_codes"] == ["threat_avoidance"]
    # Non-flag opponent note is kept separately, never counted as a flag.
    assert by_id["GameA001:4"]["kind"] == "note_only"
    assert by_id["GameA001:4"]["is_flag"] is False
    assert by_id["GameA001:4"]["has_note"] is True
    # Top unflagged player time spend becomes a deterministic time_budget card.
    assert by_id["GameA001:1"]["kind"] == "time_budget"
    assert by_id["GameA001:1"]["engine_fact"]["time_spent_s"] == 2.0
    assert by_id["GameA001:1"]["engine_fact"]["clock_remaining_s"] == 180.0
    # Unflagged top spend never duplicates a flag or a note_only event.
    # GameA001 also carries one game_note card (kind="game_note").
    assert len([e for e in events if e["game_id"] == "GameA001"]) == 4
    assert len([e for e in events if e["is_flag"]]) == 4
    assert [e["kind"] for e in events if e["game_id"] == "GameA001" and e["ply"] == 0] == [
        "game_note"
    ]


def test_gap_report_coverage_priority_and_note_gaps(tmp_path):
    _make_fixture(tmp_path)
    events, games, _sources, _warnings = hfr.build_event_store(tmp_path)
    gap = hfr.build_gap_report(events, games)
    assert gap["schema"] == "human_feedback_gap_report_v1"
    assert gap["totals"] == {
        "flagged_total": 4,
        "commented_flags": 2,
        "missing_flags": 2,
        "comment_coverage": 0.5,
    }
    by_game = {row["game_id"]: row for row in gap["games"]}
    assert by_game["GameA001"]["missing_count"] == 0
    assert by_game["GameA001"]["game_note_present"] is True
    assert by_game["GameA001"]["note_only"][0]["ply"] == 4
    assert by_game["GameB002"]["missing_count"] == 0
    game_c = by_game["GameC003"]
    assert game_c["missing_count"] == 2
    # mistake/blunder first, then B/T pattern priority, then normal inaccuracies.
    assert [item["ply"] for item in game_c["missing_flags"]] == [3, 1]
    assert [item["priority"] for item in game_c["missing_flags"]] == [
        "high",
        "pattern_bt_priority",
    ]
    assert game_c["missing_game_note"] is True
    summary = hfr.format_gap_summary(gap)
    assert "flags=4 commented=2 missing=2 coverage=0.5" in summary
    assert "GameC003" in summary


def test_search_bm25_filters_rrf_and_abstention(tmp_path):
    _make_fixture(tmp_path)
    events, _games, _sources, _warnings = hfr.build_event_store(tmp_path)

    diacritics = hfr.search_events(events, "bal", top_k=5)
    assert diacritics["matched"] is True
    assert diacritics["results"][0]["event_id"] == "GameA001:3"

    synonym = hfr.search_events(events, "time trouble", top_k=5)
    assert synonym["matched"] is True
    assert any(card["event_id"].startswith("GameB002:") for card in synonym["results"])

    filter_only = hfr.search_events(events, "", filters={"pattern": "B"})
    assert filter_only["matched"] is True
    assert filter_only["reason"] == "filter_only"
    assert [c["event_id"] for c in filter_only["results"]] == ["GameC003:1"]

    mistaken = hfr.search_events(events, "", filters={"classification": "mistake"})
    assert [c["event_id"] for c in mistaken["results"]] == ["GameC003:3"]

    empty = hfr.search_events(events, "")
    assert empty["matched"] is False and empty["reason"] == "empty_query"
    assert empty["results"] == []

    no_overlap = hfr.search_events(events, "quantum xylophone")
    assert no_overlap["matched"] is False
    assert no_overlap["reason"] == "no_token_overlap"
    assert no_overlap["abstained"] is True and no_overlap["results"] == []

    unknown = hfr.search_events(events, "x", filters={"bogus": 1})
    assert unknown["matched"] is False and unknown["reason"] == "unknown_filter"

    # Stable ranking: top_k only truncates the same ordering.
    q = "opatrne"
    top3 = [c["event_id"] for c in hfr.search_events(events, q, top_k=3)["results"]]
    top1 = [c["event_id"] for c in hfr.search_events(events, q, top_k=10)["results"]]
    assert top1[: len(top3)] == top3

    card = hfr.search_events(events, "opatrne")["results"][0]
    assert {"engine_fact", "author_claim", "analyst_interpretation", "source"} <= set(card)
    assert "fact_text" not in card and "author_text" not in card


def test_generate_queries_and_logo_eval(tmp_path):
    _make_fixture(tmp_path)
    events, games, _sources, _warnings = hfr.build_event_store(tmp_path)
    auto = hfr.generate_auto_queries(events, games)
    assert len(auto) <= 30
    assert [q["id"] for q in auto if q["kind"] == "negative"] == ["negative-01", "negative-02"]
    assert any(q["kind"] == "text" for q in auto)
    assert any(q["kind"] == "structured" for q in auto)

    # Synthetic larger corpus gives the advertised 20-30 starter queries.
    many = []
    for index in range(8):
        gid = f"Game{index:03d}"
        many.append(
            {
                "event_id": f"{gid}:3",
                "game_id": gid,
                "ply": 3,
                "is_flag": True,
                "has_note": True,
                "classification": "mistake" if index % 2 else "inaccuracy",
                "phase": "opening",
                "patterns": ["T"] if index % 3 == 0 else [],
                "author_claim": {"text": f"komentář {index}"},
            }
        )
        many.append(
            {
                "event_id": f"{gid}:5",
                "game_id": gid,
                "ply": 5,
                "is_flag": True,
                "has_note": False,
                "classification": "inaccuracy",
                "phase": "middlegame",
                "patterns": [],
                "author_claim": {"text": ""},
            }
        )
    many_games = [{"game_id": f"Game{i:03d}"} for i in range(8)]
    queries = hfr.generate_auto_queries(many, many_games)
    assert 20 <= len(queries) <= 30
    assert queries == hfr.generate_auto_queries(many, many_games)

    custom = [
        {
            "id": "q-inaccuracy",
            "kind": "text",
            "query": "inaccuracy",
            "filters": {},
            "holdout_game": "GameA001",
            "expected_profile": {"classification": "inaccuracy", "patterns": []},
            "label_source": "test",
        },
        {
            "id": "neg",
            "kind": "negative",
            "query": "quantum xylophone",
            "filters": {},
            "holdout_game": None,
            "expected_profile": None,
            "label_source": "abstention_control",
        },
    ]
    result = hfr.evaluate_retrieval(events, games, custom, top_k=5)
    assert result["schema"] == "human_feedback_eval_v1"
    assert result["mode"] == "leave_one_game_out"
    assert result["n_queries"] == 2
    assert result["n_evaluated"] == 1
    assert result["abstention_correct"] == 1
    assert result["hits_at_5"] == 1.0
    assert result["dataset_sha256"] == hfr.dataset_hash(events, games)
    detail = result["queries"][0]
    assert detail["holdout_game"] == "GameA001"
    assert all(not event.startswith("GameA001:") for event in detail["relevant_in_top_k"])
    assert result["queries"][1]["abstained"] is True


def test_write_outputs_cli_and_dataset_hash(tmp_path, capsys):
    _make_fixture(tmp_path)
    out_dir = tmp_path / "out"
    code = cli.main(["all", "--data-dir", str(tmp_path), "--out-dir", str(out_dir)])
    assert code == 0
    captured = capsys.readouterr().out
    assert "events=" in captured and "eval:" in captured
    for name in (
        "events.jsonl",
        "games.jsonl",
        "gap_report.json",
        "eval_report.json",
        "dataset_meta.json",
    ):
        assert (out_dir / name).is_file()
    events = hfr.load_events_jsonl(out_dir / "events.jsonl")
    assert len(events) == 9
    meta = json.loads((out_dir / "dataset_meta.json").read_text(encoding="utf-8"))
    assert meta["schema"] == "human_feedback_retrieval_v1"
    assert meta["n_events"] == 9 and meta["n_games"] == 3
    assert (
        hfr.dataset_hash(
            events,
            [
                json.loads(line)
                for line in (out_dir / "games.jsonl").read_text(encoding="utf-8").splitlines()
                if line
            ],
        )
        == meta["dataset_sha256"]
    )

    code_search = cli.main(["search", "opatrne", "--data-dir", str(tmp_path)])
    assert code_search == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["matched"] is True
    assert payload["results"][0]["event_id"] == "GameA001:3"

    code_gaps = cli.main(["gaps", "--data-dir", str(tmp_path)])
    assert code_gaps == 0
    assert "GameC003" in capsys.readouterr().out


def test_notes_sources_sha256_is_content_identity(tmp_path):
    notes = tmp_path / "human_notes"
    assert hfr.notes_sources_sha256(notes) == hashlib.sha256(b"").hexdigest()
    notes.mkdir()
    first_file = notes / "GameA001.json"
    first_file.write_text('{"text": "a"}', encoding="utf-8")
    first = hfr.notes_sources_sha256(notes)
    assert hfr.notes_sources_sha256(notes) == first
    # Byte-exact content change (same filename, same size) changes the identity.
    first_file.write_text('{"text": "b"}', encoding="utf-8")
    second = hfr.notes_sources_sha256(notes)
    assert second != first
    # Adding/removing a notes file changes the identity too.
    (notes / "GameB002.json").write_text("{}", encoding="utf-8")
    assert hfr.notes_sources_sha256(notes) != second
