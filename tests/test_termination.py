"""ISSUE-1: normalized game termination from PGN headers."""

import json

import pytest

from lichess_analyzer_mcp.models.game import GameSummary, normalize_termination
from lichess_analyzer_mcp.services import game_analyzer as ga
from lichess_analyzer_mcp.services.compact_serializer import to_compact_v2, validate_compact
from lichess_analyzer_mcp.services.narrative_vector import (
    build_narrative_vector_v2,
    render_fact_pack_v2,
)


def test_normalize_termination_maps_lichess_values_and_keeps_unknown_slug():
    assert normalize_termination("Normal") == "normal"
    assert normalize_termination("Time forfeit") == "time_forfeit"
    assert normalize_termination("time-forfeit") == "time_forfeit"
    assert normalize_termination("Aborted") == "aborted"
    assert normalize_termination("Rules infraction") == "rules_infraction"
    assert normalize_termination("Unterminated") == "unterminated"
    assert normalize_termination("Adjudication") == "adjudication"
    assert normalize_termination("") == ""
    assert normalize_termination(None) == ""


def test_game_summary_roundtrip_preserves_termination():
    summary = GameSummary(
        id="abcd1234",
        platform="lichess",
        opening="Test",
        opening_eco="C20",
        color="black",
        result="0-1",
        termination="time_forfeit",
    )
    restored = GameSummary.from_dict(summary.to_dict())
    assert restored.termination == "time_forfeit"


def test_analyze_pgn_cache_hit_enriches_legacy_termination(monkeypatch):
    cached = ga.GameAnalysis(
        game=GameSummary(
            id="x7MknHBz",
            platform="lichess",
            opening="Test",
            opening_eco="A00",
            color="black",
            result="0-1",
        )
    )
    monkeypatch.setattr(ga, "_load_cached_analysis", lambda *a, **k: cached)
    pgn = '[Event "x"]\n[Result "0-1"]\n[Termination "Time forfeit"]\n\n1. e4 e5 0-1\n'
    got = ga.analyze_pgn(
        pgn, "black", depth=14, game_id="x7MknHBz", use_cache=True, strict_depth=True
    )
    assert got.game.termination == "time_forfeit"
    assert got._cache_hit is True


def test_compact_serializer_termination_additive_and_legacy_free():
    jsonschema = pytest.importorskip("jsonschema")
    import os

    from tests.test_compact_serializer import FULL, GAME_META

    full = json.loads(json.dumps(FULL))
    meta = dict(GAME_META, termination="time_forfeit")
    out = to_compact_v2(full, game_meta=meta)
    validate_compact(out)
    assert out["game"]["termination"] == "time_forfeit"
    schema = json.load(
        open(
            os.path.join(
                os.path.dirname(__file__), "..", "schemas", "single_game_v2_compact_3.0.json"
            ),
            encoding="utf-8",
        )
    )
    jsonschema.validate(out, schema)
    bad = json.loads(json.dumps(out))
    bad["game"]["termination"] = ""
    with pytest.raises(ValueError):
        validate_compact(bad)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(bad, schema)


def test_fact_pack_renders_non_normal_termination():
    meta = {
        "result": "0-1",
        "color": "black",
        "opening": "Hungarian Opening",
        "time_control": "300+3",
        "termination": "time_forfeit",
        "acpl": 59.0,
        "phase_stats": {},
    }
    vector = build_narrative_vector_v2(meta, [])
    facts = {fact["id"]: fact for fact in vector["facts"]}
    assert facts["game.termination"]["value"] == "time_forfeit"
    assert "Ukončení: prohra na čas (time_forfeit)." in render_fact_pack_v2(vector)
    normal_meta = dict(meta, termination="normal")
    normal_pack = render_fact_pack_v2(build_narrative_vector_v2(normal_meta, []))
    assert "Ukončení:" not in normal_pack
