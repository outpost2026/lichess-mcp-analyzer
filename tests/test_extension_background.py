"""Static regression guards for the extension service worker.

The browser runtime is not available in pytest; these checks catch accidental
references to undeclared handler parameters (e.g. `message` inside `analyze`)
that only fail when the extension is loaded.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKGROUND = (ROOT / "extension" / "background.js").read_text(encoding="utf-8")
CARD = (ROOT / "extension" / "card.js").read_text(encoding="utf-8")
REPORT = (ROOT / "extension" / "report.js").read_text(encoding="utf-8")
REPORT_HTML = (ROOT / "extension" / "report.html").read_text(encoding="utf-8")
OPTIONS_HTML = (ROOT / "extension" / "options.html").read_text(encoding="utf-8")
OPTIONS_JS = (ROOT / "extension" / "options.js").read_text(encoding="utf-8")


def _function_body(source: str, name: str) -> tuple[str, str]:
    match = re.search(
        rf"async function {re.escape(name)}\(([^)]*)\)\s*\{{(.*?)\n\}}",
        source,
        flags=re.S,
    )
    assert match, f"{name} not found"
    return match.group(1), match.group(2)


def test_analyze_handler_uses_destructured_force_not_message():
    params, body = _function_body(BACKGROUND, "analyze")
    assert "force" in params
    assert "message." not in body
    assert "if (force) payload.force = true;" in body
    # Reanalysis intentionally forces a fresh job; persisted auto-jobs may too.
    assert "force: true" in REPORT


def test_narrative_is_never_auto_saved_only_export_button_downloads_md():
    assert "MD se nepodařilo automaticky uložit" not in REPORT
    assert "const saved = await saveNarrativeMd(id, data);" not in REPORT
    _, load_body = _function_body(REPORT, "loadNarrative")
    # The only saveNarrativeMd call in loadNarrative is inside the export click.
    assert load_body.count("saveNarrativeMd(") == 1
    assert "exportBtn.onclick = async () =>" in load_body
    assert "await saveNarrativeMd(id, data, true)" in load_body
    assert "renderNarrative(box, data.report);" in load_body


def test_narrative_publishability_gate_and_assurance_level_are_surfaced():
    _, load_body = _function_body(REPORT, "loadNarrative")
    # Hard-invalid narrative must never render or offer export.
    assert "data.publishable === false" in load_body
    assert "data.validation_profile" in load_body
    assert "deep_claim_audited" in load_body and "compact_textual" in load_body
    # The only saveNarrativeMd call in loadNarrative stays inside the export click.
    assert load_body.count("saveNarrativeMd(") == 1


def test_deep_recommendation_handler_and_history_toggle_are_wired():
    assert "async function deepRecommendation(message)" in BACKGROUND
    assert "deepRecommendation: () => deepRecommendation(message)" in BACKGROUND
    assert 'params.set("include_history"' in BACKGROUND
    assert "deepRecommendation" in REPORT
    assert "loadDeepRecommendation" in REPORT
    assert 'id="narrative-history"' in REPORT_HTML
    assert 'id="narrative-recommendation"' in REPORT_HTML
    assert "includeHistory: NARRATIVE_CONFIG.useHistory !== false" in REPORT
    _, narrative_body = _function_body(REPORT, "loadNarrative")
    assert "includeHistory: NARRATIVE_CONFIG.useHistory !== false" in narrative_body
    assert "payload.include_history = message.includeHistory !== false;" in BACKGROUND
    assert 'params.set("include_history"' in BACKGROUND
    assert "data.cost_usd" in REPORT
    assert "costText" in REPORT
    # The hint never changes the user's selected depth automatically.
    load_body = _function_body(REPORT, "loadDeepRecommendation")[1]
    assert "narrative-depth" not in load_body


def test_card_demotes_linear_accuracy_and_shows_quality_share():
    assert "quality_share: only ? only.quality_share" in BACKGROUND
    assert "acc_method" in BACKGROUND
    assert "function accuracyTitle(card)" in CARD
    assert "lichess_winprob_exp" in CARD
    assert '"kvalita tahů"' in CARD
    assert "Podíl nejlepších a dobrých tahů" in CARD
    assert "Staré interní lineární skóre" in CARD
    # The third top tile prefers quality_share; accuracy moves to the meta row.
    assert "primaryMetric = qualityTile" in CARD
    assert 'accNote.className = "lcb-acc"' in CARD
    assert "kvalita ${num(qShare * 100, 1)} %" in CARD


def test_all_message_handlers_receive_message_in_background():
    handlers = re.search(r"const handlers = \{(.*?)\n  \};", BACKGROUND, flags=re.S)
    assert handlers
    for name, call in re.findall(r"(\w+): \(\) => ([\w.]+)\(message\)", handlers.group(1)):
        assert call == name or call in ("api",), (name, call)
    # Direct handlers that take the message object are defined with it in scope.
    for name in ("narrative", "narrativeJob", "positionDeepDive", "analyze", "status", "timeline"):
        assert f"function {name}(message" in BACKGROUND or f"function {name}({{" in BACKGROUND


def test_human_notes_capture_wiring():
    # Service worker forwards notes to the bridge; no token ever reaches the page.
    assert "async function notesGet({ gameId })" in BACKGROUND
    assert "async function notesSave({ gameId, note, color, depth })" in BACKGROUND
    assert "notesGet: () => notesGet(message)" in BACKGROUND
    assert "notesSave: () => notesSave(message)" in BACKGROUND
    assert "/notes" in BACKGROUND and 'method: "POST"' in BACKGROUND
    # Report page: per-move editor + game-level box, both persisted via bridge.
    assert 'id="my-notes"' in REPORT_HTML and 'id="game-note-text"' in REPORT_HTML
    assert 'id="game-note-save"' in REPORT_HTML
    assert "function loadHumanNotes()" in REPORT
    assert "function saveNoteRequest(note)" in REPORT
    assert "function buildMoveNoteEditor(ply)" in REPORT
    assert "function saveMoveNote(" in REPORT
    assert "function saveGameNote()" in REPORT
    assert 'label.textContent = "Můj komentář k tahu";' in REPORT
    assert "root.append(buildMoveNoteEditor(ply));" in REPORT
    assert "await loadHumanNotes();" in REPORT
    assert 'type: "notesGet"' in REPORT and 'type: "notesSave"' in REPORT
    assert "written_after_analysis: true" in REPORT
    assert "NOTE_DRAFTS" in REPORT and "MOVE_NOTE_ERRORS" in REPORT
    # Notes are captured only: no LLM or detection call from the notes code.
    notes_block = REPORT[
        REPORT.index("function normalizeHumanNotes") : REPORT.index("function select(ply")
    ]
    assert "narrative" not in notes_block.lower() and "pattern" not in notes_block.lower()
    assert "innerHTML" not in notes_block
    # Machine schema for the capture document ships with the repo.
    schema = json.loads((ROOT / "schemas" / "human_notes_v1.json").read_text(encoding="utf-8"))
    assert schema["properties"]["schema"]["const"] == "human_notes_v1"
    assert "engine_snapshot" in schema["properties"]["move_notes"]["items"]["properties"]


def test_report_replays_engine_lines_and_shows_per_move_narration():
    # game_full 1.0 additive PV fields drive the board replay.
    assert "best_pv" in REPORT and "played_pv" in REPORT
    assert "function buildPvSteps(" in REPORT
    assert "function applyUciToFen(" in REPORT
    assert "function showPvStep(" in REPORT
    assert "function renderMomentPanel(" in REPORT
    # PV moves are applied sequentially from fen_before (GT-075 / P59).
    steps_body = re.search(r"function buildPvSteps\([^)]*\)\s*\{(.*?)\n\}", REPORT, flags=re.S)
    assert steps_body and "sanToUci(fen, san, mover)" in steps_body.group(1)
    assert "applyUciToFen(fen, uci)" in steps_body.group(1)
    assert "break;" in steps_body.group(1)
    # Narrative is matched to the move a sentence is about, not just mentioned.
    assert "function buildMomentNarration(" in REPORT
    assert "MOMENT_PRIMARY_VERB" in REPORT and "MOMENT_ALT_MARKER" in REPORT
    assert "function momentNarrationFor(" in REPORT
    # The unused space under the flag card hosts narration + the line player.
    assert 'id="moment"' in REPORT_HTML
    assert "moment-col" in REPORT_HTML and "pv-player" in REPORT_HTML
    assert "swing-pv" in REPORT and "swing-play" in REPORT
    assert "startPvPlayback();" in REPORT
    # DEV NOTES 2026-12-27: no redundant metatext around "Linie enginu".
    assert "pv-counter" not in REPORT and "pv-counter" not in REPORT_HTML
    assert "zobrazena je nejlepší linie enginu" not in REPORT
    assert "Narace k tomuto tahu není k dispozici" not in REPORT
    assert "Rozbor tento tah samostatně nezmiňuje" not in REPORT
    assert "pvLineLabel" not in REPORT
    # Fallback without narrative: the best line stays visible, without a note.
    assert 'card.append(momentHead("Linie enginu"));' in REPORT
    assert "PV není v datech timeline" in REPORT
    assert "sr-only" in REPORT and ".sr-only" in REPORT_HTML
    # Human label instead of the machine-sounding "Narace k momentu".
    assert 'momentHead("Komentář tahu"' in REPORT
    assert "Narace k momentu" not in REPORT and "Narace k tomuto tahu" not in REPORT
    # Keyboard: comma/period step the line, space toggles playback, 0 resets.
    assert 'key === ","' in REPORT and 'key === "."' in REPORT
    assert 'key === "0"' in REPORT
    assert "togglePvPlayback()" in REPORT
    # Untrusted narrative and PV SAN never enter the DOM through HTML markup.
    assert "innerHTML =" not in REPORT and "innerHTML=" not in REPORT
    assert "insertAdjacentHTML" not in REPORT


def test_played_arrow_uses_severity_colour_and_polished_head():
    # Blue is neutral; flagged plies get yellow / orange / red.
    assert "const CLASS_ARROW_COLOR = {" in REPORT
    assert "function playedArrowColor(ply)" in REPORT
    for cls in ("inaccuracy:", "mistake:", "blunder:"):
        assert cls in REPORT
    assert "playedArrowColor(ply)" in REPORT
    # Polished chessground-style arrow: round shaft + triangular polygon head,
    # no ring circle drawn on the destination square.
    assert 'el("polygon", {' in REPORT
    assert "const addArrow = (uci, color, className, lineWidth, titleText) => {" in REPORT
    assert "radius, titleText" not in REPORT
    assert "{ radius }" not in REPORT
    assert "PV_PLAYED_COLOR" not in REPORT and "PV_BEST_COLOR" not in REPORT
    # Last-move square ring follows the arrow colour.
    assert "--sq-last-color" in REPORT and "sq-last-color" in REPORT_HTML
    assert "board-arrow--played" in REPORT
    # Arrows are translucent so the pieces stay readable (was opacity 0.9).
    assert "const ARROW_OPACITY = 0.6;" in REPORT
    assert REPORT.count("opacity: ARROW_OPACITY,") == 3
    assert "opacity: 0.9," not in REPORT


def test_animation_speed_setting_options_and_report():
    # Options page: select with the base + slower / faster tiers.
    assert 'id="anim-speed"' in OPTIONS_HTML
    for value in ('value="slow"', 'value="normal"', 'value="fast"'):
        assert value in OPTIONS_HTML
    assert 'animSpeed: "normal"' in OPTIONS_JS
    assert '$("anim-speed").value = ' in OPTIONS_JS
    assert 'animSpeed: $("anim-speed").value' in OPTIONS_JS
    # Report: speed table, base = original timing, applied from storage.
    assert "const ANIM_SPEED = {" in REPORT
    assert "normal: { slide: 210, step: 1100 }" in REPORT
    assert "function applyAnimSpeed(value)" in REPORT
    assert "ANIM_MS = spec.slide;" in REPORT and "PV_STEP_MS = spec.step;" in REPORT
    assert 'get({ boardSize: 320, animSpeed: "normal" })' in REPORT
    assert "applyAnimSpeed(stored.animSpeed);" in REPORT
    assert 'applyAnimSpeed("normal");' in REPORT
    assert "let ANIM_MS" in REPORT and "let PV_STEP_MS" in REPORT


def test_quick_nav_highlights_priority_sections():
    # The two most used sections are marked in the markup and styled stronger.
    assert '<a href="#swings" class="nav-key">Kritické zlomy</a>' in REPORT_HTML
    assert '<a href="#narrative" class="nav-key">Rozbor</a>' in REPORT_HTML
    assert REPORT_HTML.count('class="nav-key"') == 2
    assert ".quick-nav a.nav-key {" in REPORT_HTML
    assert ".quick-nav a.nav-key::before" in REPORT_HTML
    assert '.quick-nav a.nav-key[aria-current="true"]' in REPORT_HTML


def test_piece_motion_animates_engine_line_and_flagged_move():
    # Lichess-style slide via the Web Animations API, reduced-motion aware.
    assert "function animateBoardTransition(oldFen, newFen)" in REPORT
    assert "function diffBoardMoves(oldFen, newFen)" in REPORT
    assert "function slidePieceElement(" in REPORT
    assert "prefers-reduced-motion: reduce" in REPORT
    assert "Element.prototype.animate" in REPORT
    assert ".animate(" in REPORT
    # DEV NOTES 2026-12-27: the ghost overlay was rejected as a duplicate of
    # the arrow. The flag uses the same real-piece slide as the engine line.
    assert "ghostMovePreview" not in REPORT
    assert "GHOST_MS" not in REPORT
    assert "board-ghost" not in REPORT and "board-ghost" not in REPORT_HTML
    assert "function flagFenAfter(ply)" in REPORT
    assert "function renderFlagView(afterFen)" in REPORT
    assert "flagFen: flagFenAfter(ply)" in REPORT
    assert "minIndex = player.flagFen ? -1 : 0" in REPORT
    assert "function stepPv(delta)" in REPORT
    assert 'boardMode: "after"' in REPORT
    assert 'id="board-mode"' in REPORT_HTML
    assert "function showPvStep(index, opts = {})" in REPORT
    # Selecting a flagged ply opens the flag view (index -1 = after the played
    # move) and animates the transition from fen_before; initial load is silent.
    assert (
        "showPvStep(PV_PLAYER ? (PV_PLAYER.flagFen ? -1 : 0) : -1, { snap: opts.animate === false });"
        in REPORT
    )
    assert "if (initial) select(initial, { animate: false });" in REPORT
    # The replay transition is triggered between any two rendered positions.
    step_body = re.search(
        r"function showPvStep\(index, opts = \{\}\)\s*\{(.*?)\n\}", REPORT, flags=re.S
    )
    assert step_body
    assert (
        "if (!opts.snap && prevFen !== nextFen) animateBoardTransition(prevFen, nextFen);"
        in step_body.group(1)
    )
    assert "animateBoardTransition(ply.fen_before, after);" in step_body.group(1)


def test_narrative_generation_always_uses_jobs_and_surfaces_error_detail():
    params, body = _function_body(BACKGROUND, "narrative")
    assert "message" in params
    assert "if (wantsGeneration) {" in body
    assert 'wantsGeneration && narrativeDepth === "deep"' not in body
    assert "return narrativeJob({ ...message, narrativeDepth });" in body
    assert "data.detail" in BACKGROUND
    assert "throw new Error(data.detail ? `${base}: ${data.detail}` : base);" in BACKGROUND
    assert "Rozbor se nepodařilo vygenerovat: ${reason}" in REPORT
