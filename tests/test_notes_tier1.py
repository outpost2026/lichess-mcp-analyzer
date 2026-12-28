"""UX Tier 1A: permanent drafts, coverage, gap queue and notes export."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_notes_tier1_helpers_are_valid_and_work():
    subprocess.run(
        [NODE, "--check", str(ROOT / "extension" / "notes-tier1.js")],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    script = r"""
const n = require("./extension/notes-tier1.js");
const drafts = n.parseDrafts(JSON.stringify({
  "m:7": { text: "rozpracované", updatedAt: "2026-12-28T13:00:00Z" },
  "g:game": { text: "", updatedAt: "" },
  bad: { text: 123 },
  worse: "x",
}));
const serialized = n.serializeDrafts(new Map([
  ["m:7", "rozpracované"],
  ["g:game", { text: "herní", updatedAt: "t" }],
]));
const plies = [
  { ply: 7, class: "inaccuracy", san: "f4", mover_color: "white", patterns: ["T"] },
  { ply: 8, class: "blunder", san: "e5", mover_color: "black", patterns: [] },
  { ply: 11, class: "inaccuracy", san: "d3", mover_color: "white", patterns: [] },
  { ply: 25, class: "inaccuracy", san: "f5", mover_color: "white", patterns: ["B"] },
  { ply: 39, class: "mistake", san: "Qb3", mover_color: "white", patterns: ["U"] },
  { ply: 59, class: "blunder", san: "N3e4", mover_color: "white", patterns: [] },
  { ply: 62, class: null, san: "Kh6", mover_color: "black", patterns: [] },
];
const notes = {
  schema: "human_notes_v1",
  game_id: "VjBUGkGs",
  updated: "2026-12-28T13:35:44Z",
  game_notes: [{ id: "game", text: "hrál jsem pomalu", written_after_analysis: true }],
  move_notes: [
    { ply: 7, san: "f4", uci: "f2f4", text: "upřednostnil jsem rozvoj", written_after_analysis: true,
      engine_snapshot: { classification: "inaccuracy", cp_loss: 71, best_move_san: "Bxc6",
        eval_before_mover_cp: 28, eval_after_mover_cp: -38, depth: 12 } },
    { ply: 39, san: "Qb3", uci: "d1b3", text: "poznámka k chybě", written_after_analysis: true,
      engine_snapshot: null },
    { ply: 62, san: "Kh6", uci: "g7h6", text: "oponentův tah", written_after_analysis: true,
      engine_snapshot: null },
  ],
};
const covAll = n.buildCoverage({ plies, notes, pov: "white" });
const covBlack = n.buildCoverage({ plies, notes, pov: "black" });
const covEmpty = n.buildCoverage({ plies: [], notes: { move_notes: [], game_notes: [] }, pov: "white" });
const queue = n.buildGapQueue(plies, notes, "white");
const jsonText = n.exportJsonText({ ...notes, move_notes: notes.move_notes.slice().reverse(), extra: "drop" });
const md = n.buildNotesMarkdown(notes, {
  gameId: "VjBUGkGs",
  game: { opening: "Sicilian", result: "0-1", termination: "time_forfeit" },
});
const clocks = { status: "ok", plies: [
  { ply: 2, san: "e5", mover_color: "black", time_spent_s: 41, clock_remaining_s: 107 },
  { ply: 7, san: "f4", mover_color: "white", time_spent_s: 3, clock_remaining_s: 179 },
  { ply: 18, san: "Bd5", mover_color: "black", time_spent_s: 9, clock_remaining_s: 94 },
  { ply: 35, san: "fxg6", mover_color: "white", time_spent_s: 67, clock_remaining_s: 74 },
  { ply: 39, san: "Qb3", mover_color: "white", time_spent_s: 30, clock_remaining_s: 32 },
  { ply: 5, san: "Bb5", mover_color: "white", time_spent_s: null, clock_remaining_s: 180 },
]};
const timeWhite = n.buildTimeBudget(plies, clocks, notes, "white", 3);
const timeBlack = n.buildTimeBudget(plies, clocks, notes, "black", 3);
console.log(JSON.stringify({
  timeWhite,
  timeBlack,
  draftKey: n.draftStorageKey("VjBUGkGs"),
  key: n.noteKey("move", 7),
  drafts,
  serialized,
  dirty1: n.isDraftDirty(" nové ", "staré"),
  dirty2: n.isDraftDirty("stejné ", "stejné"),
  covAll,
  covBlack,
  covEmpty,
  queue,
  nextFrom7: n.nextGapAfter(queue, 7),
  nextNull: n.nextGapAfter(queue, null),
  nextWrap: n.nextGapAfter(queue, 11),
  jsonDoc: JSON.parse(jsonText),
  jsonText,
  md,
}));
"""
    proc = subprocess.run(
        [NODE, "-e", script],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    data = json.loads(proc.stdout)
    assert data["draftKey"] == "lcb.noteDraft.v1:VjBUGkGs"
    assert data["key"] == "m:7"
    assert data["drafts"] == {
        "m:7": {"text": "rozpracované", "updatedAt": "2026-12-28T13:00:00Z"},
        "g:game": {"text": "", "updatedAt": ""},
    }
    assert data["serialized"]["m:7"]["text"] == "rozpracované"
    assert data["serialized"]["g:game"]["text"] == "herní"
    assert data["dirty1"] is True and data["dirty2"] is False

    cov = data["covAll"]
    # White flags: 7, 11, 25, 39, 59; black flags/notes are not in POV coverage.
    assert cov["flaggedTotal"] == 5
    assert cov["commentedCount"] == 2
    assert cov["missingCount"] == 3
    assert cov["coverage"] == pytest.approx(0.4)
    assert cov["gameNotePresent"] is True
    assert cov["noteOnly"] == [62]
    assert cov["summary"] == "Poznámky: 2/5 flagů (40 %) · herní ✓"
    # Missing order: high (blunder 59), decline by class? 11 inaccuracy normal,
    # then B/T blind spot 25 before normal 11 according to priority group.
    assert [g["ply"] for g in data["queue"]] == [59, 25, 11]
    assert [g["priority"] for g in data["queue"]] == [0, 1, 2]
    assert data["nextFrom7"]["ply"] == 59
    assert data["nextNull"]["ply"] == 59
    assert data["nextWrap"]["ply"] == 59

    # Top time spends respect POV and ignore missing measurement (null).
    assert [row["ply"] for row in data["timeWhite"]] == [35, 39, 7]
    assert data["timeWhite"][0]["label"] == "18. fxg6"
    assert data["timeWhite"][0]["time_spent_s"] == 67
    assert data["timeWhite"][0]["is_flag"] is False
    assert data["timeWhite"][0]["has_note"] is False
    assert data["timeWhite"][1]["is_flag"] is True
    assert data["timeWhite"][1]["has_note"] is True
    assert [row["ply"] for row in data["timeBlack"]] == [2, 18]
    assert data["timeBlack"][0]["time_spent_s"] == 41

    # Black POV: only black flags, none commented -> 1/0 coverage.
    assert data["covBlack"]["flaggedTotal"] == 1
    assert data["covBlack"]["commentedCount"] == 0
    assert data["covBlack"]["coverage"] == 0.0
    assert data["covBlack"]["summary"] == "Poznámky: 0/1 flagů (0 %) · herní ✓"
    assert data["covEmpty"]["summary"] == "Poznámky: 0/0 flagů · bez flagů · herní –"

    json_doc = data["jsonDoc"]
    assert json_doc["schema"] == "human_notes_v1"
    assert "extra" not in json_doc
    assert [note["ply"] for note in json_doc["move_notes"]] == [7, 39, 62]
    assert data["jsonText"].endswith("\n")
    md = data["md"]
    assert "# Poznámky ke hře VjBUGkGs" in md
    assert "- Zahájení: Sicilian" in md
    assert "## Herní poznámka" in md
    assert "> hrál jsem pomalu" in md
    assert "### 4. f4 (ply 7)" in md
    assert "class: inaccuracy" in md
    assert "cp_loss: 71" in md
    assert "best: Bxc6" in md
    assert "> upřednostnil jsem rozvoj" in md
    assert "> oponentův tah" in md


def test_notes_tier1_wiring_and_minimal_html():
    html = _read("extension/report.html")
    report = _read("extension/report.js")
    css = _read("extension/report-modern.css")
    tier1 = _read("extension/notes-tier1.js")

    assert html.index('src="notes-tier1.js"') < html.index('src="report.js"')
    for node_id in (
        "note-coverage",
        "note-next-gap",
        "note-export-json",
        "note-export-md",
        "note-export-status",
        "note-gaps",
        "note-gaps-summary",
        "note-gap-list",
        "note-time-budget",
        "note-time-summary",
        "note-time-list",
    ):
        assert f'id="{node_id}"' in html
    assert '<details id="note-gaps"' in html
    # Keep the page readable: only a couple of static wrappers, generated rows in JS.
    assert html.count('id="note-gap-list"') == 1
    assert "innerHTML" not in tier1
    assert "innerHTML" not in _read("extension/notes-tier1.js")

    for needle in (
        "loadPersistedNoteDrafts",
        "persistNoteDraftsNow",
        "setNoteDraft",
        "clearNoteDraftIfSaved",
        "renderNoteCoverage",
        "goToNextNoteGap",
        "exportNotesJson",
        "exportNotesMd",
        "loadGameClocks",
        "clocksGet",
        "LcbNotesTier1.buildCoverage",
        "LcbNotesTier1.buildGapQueue",
        "LcbNotesTier1.buildTimeBudget",
        "note-time-budget",
        "note-time-list",
        'key === "n"',
    ):
        assert needle in report
    background = _read("extension/background.js")
    assert "async function clocksGet({ gameId })" in background
    assert "clocksGet: () => clocksGet(message)" in background
    assert "/clocks" in background
    assert "lcb.noteDraft.v1:" in tier1
    assert "chrome.storage.local.get(key)" in report
    assert "chrome.storage.local.set({ [key]: currentNoteDraftsPayload() })" in report
    assert "pagehide" in report and "visibilitychange" in report
    assert 'conflictAction: "overwrite"' in report
    assert "notes_${reportGameId()}.json" in report
    assert "notes_${reportGameId()}.md" in report
    # Notes capture stays self-report only: no LLM calls in the notes helper.
    assert "Llm" not in tier1 and "fetch(" not in tier1
    notes_block = report[
        report.index("function normalizeHumanNotes") : report.index("function select(ply")
    ]
    assert "narrative" not in notes_block.lower()
    assert "pattern" not in notes_block.lower()
    assert "innerHTML" not in notes_block
    assert "await loadPersistedNoteDrafts();" in notes_block
    assert "renderNoteCoverage();" in notes_block
    assert "setNoteDraft(" in notes_block

    for cls in (".note-toolbar", ".note-coverage", ".note-gaps", ".note-gap-list", ".note-gap"):
        assert cls in css
