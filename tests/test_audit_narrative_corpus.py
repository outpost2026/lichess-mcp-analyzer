"""Corpus audit manifest: counts, linkage, privacy and DB identity summary."""

from __future__ import annotations

import json
import sqlite3

from scripts.audit_narrative_corpus import audit_corpus


def _write_report(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "compact": {
            "v": "2.9",
            "game": {"id": "abcd1234", "color": "white", "depth": 14},
            "summary": {"src": "d14n150k_h128_live"},
            "pipeline": {"coaching": "llm"},
            "flags": [{"ply": 10}, {"ply": 20}],
            "patterns": [],
        },
        "detailed": {
            "schema_version": "1.2",
            "game_id": "abcd1234",
            "color": "white",
            "depth": 14,
            "analysis": {"run_id": "a" * 16},
            "report_meta": {"source": "llm", "chars": 17},
            "llm": {
                "provider": "test-provider",
                "narrative_identity": {"contract": "v2"},
                "narrative_vector": {"hash": "b" * 16},
            },
            "flagged_moves": [{"ply": 10}, {"ply": 20}],
            "patterns": [],
            "report": "SECRET_REPORT_TEXT",
        },
    }
    path.write_text(json.dumps(payload), encoding="utf-8")


def _write_cache(path, game_id="abcd1234", color="white"):
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "game": {"id": game_id, "color": color, "player_name": "SECRET_PLAYER"},
        "moves": [
            {"ply": 10, "analyzed": True, "classification": "blunder"},
            {"ply": 20, "analyzed": True, "classification": "inaccuracy"},
            {"ply": 30, "analyzed": True, "classification": "good"},
        ],
        "evaluation_errors": 0,
        "policy_run_id": "c" * 16,
        "nodes_cap": 150000,
        "engine_hash_mb": 128,
    }
    path.write_text(json.dumps(payload), encoding="utf-8")


def test_audit_corpus_links_files_and_keeps_privacy(tmp_path):
    reports = tmp_path / "reports"
    cache = tmp_path / "game_cache"
    _write_report(reports / "single_game_abcd1234_20261222_000000.json")
    (reports / "broken.json").write_text("{", encoding="utf-8")
    _write_cache(cache / "abcd1234_white_d14n150000.json")
    _write_cache(cache / "efgh5678_black_d14n150000.json", "efgh5678", "black")
    manifest = audit_corpus(str(reports), str(cache), str(tmp_path / "missing.db"))

    assert manifest["counts"]["report_files"] == 2
    assert manifest["counts"]["report_files_valid_json"] == 1
    assert manifest["counts"]["report_files_invalid_json"] == 1
    assert manifest["counts"]["cache_files"] == 2
    assert manifest["counts"]["linked_keys"] == 1
    assert manifest["counts"]["report_only_keys"] == 0
    assert manifest["counts"]["cache_only_keys"] == 1
    assert manifest["reports"]["compact_versions"] == {"2.9": 1}
    assert manifest["reports"]["detailed_versions"] == {"1.2": 1}
    assert manifest["reports"]["sources"] == {"llm": 1}
    assert manifest["reports"]["with_narrative_identity"] == 1
    assert manifest["reports"]["with_narrative_vector"] == 1
    assert manifest["cache"]["depth_counts"] == {"14": 2}
    assert manifest["cache"]["files_with_policy_run_id"] == 2
    assert manifest["candidates"] == [
        {
            "game_id": "abcd1234",
            "color": "white",
            "depths": [14],
            "report_files": 1,
            "cache_files": 1,
            "report_sources": ["llm"],
            "has_llm_report": True,
            "has_narrative_identity": True,
            "has_narrative_vector": True,
            "cache_flags": 2,
        }
    ]
    blob = json.dumps(manifest, ensure_ascii=False)
    assert "SECRET_REPORT_TEXT" not in blob
    assert "SECRET_PLAYER" not in blob
    assert "player_name" not in blob


def test_audit_corpus_reports_db_identity_completeness(tmp_path):
    db = tmp_path / "analytics.db"
    columns = (
        "contract",
        "prompt_version",
        "prompt_hash",
        "fact_pack_version",
        "fact_pack_variant",
        "fact_pack_hash",
        "validator_version",
        "analysis_run_id",
        "engine_policy",
        "depth",
        "input_facts_hash",
        "cache_identity",
    )
    with sqlite3.connect(db) as conn:
        conn.execute(
            "CREATE TABLE narratives ("
            "game_id TEXT, color TEXT, report TEXT, provider TEXT, model TEXT, "
            + ", ".join(f"{column} TEXT" for column in columns)
            + ")"
        )
        conn.execute(
            "INSERT INTO narratives (game_id, color, report, provider, model, "
            + ", ".join(columns)
            + ") VALUES (?,?,?,?,?,"
            + ",".join("?" for _ in columns)
            + ")",
            ("abcd1234", "white", "SECRET_REPORT_TEXT", "test", "m", *["v"] * len(columns)),
        )
        conn.execute(
            "INSERT INTO narratives (game_id, color, report, provider, model) VALUES (?,?,?,?,?)",
            ("legacy12", "black", "old", "Pollinations", "old"),
        )
    manifest = audit_corpus(str(tmp_path / "none"), str(tmp_path / "none"), str(db))
    assert manifest["db"]["present"] is True
    assert manifest["db"]["narrative_rows"] == 2
    assert manifest["db"]["narratives_with_complete_identity"] == 1
    assert manifest["db"]["narratives_legacy_or_incomplete"] == 1
    assert "SECRET_REPORT_TEXT" not in json.dumps(manifest)
