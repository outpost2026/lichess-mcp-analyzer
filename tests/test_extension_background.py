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
CONTENT = (ROOT / "extension" / "content.js").read_text(encoding="utf-8")
POPUP_HTML = (ROOT / "extension" / "popup.html").read_text(encoding="utf-8")
POPUP = (ROOT / "extension" / "popup.js").read_text(encoding="utf-8")
PANEL_CSS = (ROOT / "extension" / "panel.css").read_text(encoding="utf-8")
CARD_CSS = (ROOT / "extension" / "card.css").read_text(encoding="utf-8")
TOKENS = (ROOT / "extension" / "tokens.css").read_text(encoding="utf-8")
REPORT_MODERN = (ROOT / "extension" / "report-modern.css").read_text(encoding="utf-8")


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
    assert 'const head = momentHead("Linie enginu");' in REPORT
    assert "head.append(gameReplayToggle());" in REPORT
    assert "card.append(head);" in REPORT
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


def test_report_js_has_no_duplicate_top_level_function_names():
    # Function declarations hoist: a duplicate name silently overrides the
    # earlier definition in the full script (caught with cellName/cellName).
    names = re.findall(r"^function (\w+)\(", REPORT, flags=re.M)
    duplicates = sorted({name for name in names if names.count(name) > 1})
    assert not duplicates, f"duplicate top-level functions: {duplicates}"
    assert "function squareName(file, rank)" in REPORT
    assert "const name = squareName;" in REPORT


def test_design_audit_p1_regressions_are_guarded():
    # Toast/panel: bounded height, 2x2 row, metrics not a second live region,
    # and a closed panel cannot leave busy/autoRunning stuck.
    assert "max-height: min(72vh, 680px);" in PANEL_CSS
    assert "grid-area: 1 / 1;" in PANEL_CSS and "grid-area: 2 / 2;" in PANEL_CSS
    assert 'metrics.setAttribute("aria-live", "polite");' not in CONTENT
    assert "const owner = ui;" in CONTENT and "try {" in CONTENT and "} finally {" in CONTENT
    assert "ui.status.title = `Běží ${elapsed} s`;" in CONTENT
    assert 'setStatus(`${prefix}Export běží…`, "running");' in CONTENT
    # Popup: buttons above the dynamic card, kind data attr, min 11px labels.
    assert POPUP_HTML.index('id="run"') < POPUP_HTML.index('id="card"')
    assert 'id="status" role="status" aria-live="polite"' in POPUP_HTML
    assert "el.dataset.kind = dataKind;" in POPUP
    assert "font-size: var(--lcb-fs-xs, 11px);" in CARD_CSS
    # Options: live status and format-only invalid state.
    assert 'id="status" role="status" aria-live="polite"' in OPTIONS_HTML
    assert 'el.dataset.kind = nextKind === "ok" ? "done" : nextKind || "idle";' in OPTIONS_JS
    assert 'markInvalid("port"' in OPTIONS_JS and 'clearInvalid("llm-key")' in OPTIONS_JS
    # Report: single live region, focus restore, control guard, print block.
    detail_block = REPORT_HTML[REPORT_HTML.index('id="detail"') : REPORT_HTML.index('id="moment"')]
    assert "aria-live" not in detail_block
    assert "captureMomentFocus" in REPORT and "restoreMomentFocus" in REPORT
    assert "prefers-reduced-motion: reduce" in REPORT
    assert "if (onControl && !chartMarker) return;" in REPORT
    assert "@media print" in REPORT_MODERN
    assert "print-color-adjust: exact;" in REPORT_MODERN
    assert "grid-template-areas:" in REPORT_MODERN
    # >=1160px right rail must stay stacked (HUD/comment/nav full width).
    rail_reset = REPORT_MODERN[
        REPORT_MODERN.index("@media (min-width: 1160px)") : REPORT_MODERN.index("@media print")
    ]
    assert "display: flex;" in rail_reset and "flex-direction: column;" in rail_reset
    assert "gap: 10px;" in rail_reset
    # tokens.css is injected into lichess.org: only custom properties in :root.
    assert TOKENS.lstrip().startswith("/*") and ":root {" in TOKENS
    assert "color-scheme" not in TOKENS and "body" not in TOKENS


def test_report_quality_kpi_resizable_rail_and_swing_severity():
    # Hero and stats carry six KPIs including game and long-term move quality.
    assert 'id="hero-quality-game"' in REPORT_HTML
    assert 'id="hero-quality-agg"' in REPORT_HTML
    assert 'id="quality-game"' in REPORT_HTML
    assert 'id="quality-agg"' in REPORT_HTML
    assert REPORT_HTML.count("repeat(6, minmax(0, 1fr))") >= 2
    assert "function qualityCountsForPov(" in REPORT
    assert "function qualityAggregate(" in REPORT
    assert "function renderQualityForGame(" in REPORT
    assert "function renderQualityAggregate(" in REPORT
    assert "aritmetický průměr" in REPORT
    assert "posledních 5 vs předchozích 5" in REPORT
    # Flow header replaces the stray axis note with opening + quality.
    assert "osa Y: pravděpodobnost výhry" not in REPORT_HTML
    assert 'id="flow-summary"' in REPORT_HTML
    assert "function renderFlowSummary(" in REPORT
    assert "pov-name" not in REPORT and "pov-name" not in REPORT_HTML
    # Resizable right rail: handle + persisted width + full-width cards.
    assert 'id="rail-resize"' in REPORT_HTML
    assert "minmax(280px, var(--rail-w))" in REPORT_MODERN
    assert "function initRailResize(" in REPORT
    assert "function applyRailWidth(" in REPORT
    assert "railWidth: px" in REPORT
    assert "width: 100%;" in REPORT_MODERN
    # Swing cards carry a subtle severity left border (plus the class label).
    assert 'card.dataset.class = ply.class || "";' in REPORT
    assert '.swing-card[data-class="inaccuracy"]' in REPORT_HTML
    assert '.swing-card[data-class="mistake"]' in REPORT_HTML
    assert '.swing-card[data-class="blunder"]' in REPORT_HTML


def test_board_san_resolution_is_legal_and_best_uses_fen_before():
    assert "function squareAttacked(" in REPORT
    assert "function applyMoveToCells(" in REPORT
    assert "board.is_legal" not in REPORT  # JS resolver, not a chess library call
    # Same-type pieces: only a legal candidate may become an arrow; ambiguous
    # pseudo-legal candidates abstain instead of picking the first piece.
    assert "squareAttacked(simulated, ownKing.file, ownKing.rank, !white)" in REPORT
    assert "return candidates.length === 1 ? candidates[0] : null;" in REPORT
    # The flag board shows the position AFTER the move, but the best move SAN
    # belongs to fen_before; resolving it against the shown FEN dropped it.
    assert "const bestFen = ply.fen_before || fen;" in REPORT
    assert "const bestUci = ply.best_uci || sanToUci(bestFen, ply.best, ply.mover_color);" in REPORT
    assert "const BEST_ARROW_COLOR" in REPORT


def test_gambit_repertoire_is_reflected_in_report():
    assert "repertoire_matches" in REPORT
    assert "function repertoireMatchForPly(" in REPORT
    assert "function isBookPly(" in REPORT
    assert "gambitMatches()" in REPORT
    assert "tah je kniha, ne chyba" in REPORT
    assert "const BOOK_ARROW_COLOR" in REPORT
    assert "if (isBookPly(ply)) return BOOK_ARROW_COLOR;" in REPORT
    # Book plies are not errors or swings; chart marker and HUD label stay book.
    assert "CLASS_COLOR[ply.class] && !isBookPly(ply)" in REPORT
    assert ".filter((ply) => !isBookPly(ply))" in REPORT
    assert '"gambit (kniha)"' in REPORT
    assert 'bookMatch ? "book" : ply.class || ""' in REPORT
    assert "gambit-info" in REPORT_HTML and "gambit-info" in REPORT
    assert ".hud-sev.book" in REPORT_HTML and ".hud-book" in REPORT_HTML
    assert "Gambitová linie" in REPORT
    assert "gambit (kniha)" in REPORT_HTML
    # ACPL displayed for the player excludes the book ply (GT-134/P120 rule).
    assert "function effectiveAcplForPov(" in REPORT
    assert "bez gambitového tahu z knihy" in REPORT
    assert '" (bez gambitu)"' in REPORT


def test_exact_game_flow_replay_toggle_and_arrow_keys():
    # Subtle toggle next to the default "Linie enginu" heading.
    assert "let GAME_REPLAY_MODE = false;" in REPORT
    assert "let GAME_REPLAY_STEPS = [];" in REPORT
    assert "function gameReplayToggle(" in REPORT
    assert "function renderGameReplayPanel(" in REPORT
    assert "function showGameReplayStep(" in REPORT
    assert "function jumpGameReplay(" in REPORT
    assert "function buildGameReplaySteps(" in REPORT
    assert 'button.textContent = GAME_REPLAY_MODE ? "Linie enginu" : "Průběh hry";' in REPORT
    assert ".pv-mode-toggle" in REPORT_HTML
    assert "Průběh hry" in REPORT and "Linie enginu" in REPORT
    # Game replay steps every played ply, and flagged plies show the engine
    # best arrow plus the measured PV text.
    assert "showBest: flagged," in REPORT
    assert 'linie enginu: ${pv.join(" ")}' in REPORT
    assert "if (!GAME_REPLAY_MODE && PV_PLAYER" in REPORT
    assert "GAME_REPLAY_MODE && GAME_REPLAY && GAME_REPLAY_STEPS.length" in REPORT
    assert 'key === "ArrowLeft"' in REPORT and 'key === "ArrowRight"' in REPORT
    assert "jumpGameReplay(0)" in REPORT and "jumpGameReplay(GAME_REPLAY_STEPS.length)" in REPORT
    assert "toggleGameReplayPlayback()" in REPORT
    assert "fromGameReplay: true" in REPORT
    # GM note: exact flow defaults off; engine line remains the default view.
    assert 'const head = momentHead("Linie enginu");' in REPORT


def test_narrative_generation_always_uses_jobs_and_surfaces_error_detail():
    params, body = _function_body(BACKGROUND, "narrative")
    assert "message" in params
    assert "if (wantsGeneration) {" in body
    assert 'wantsGeneration && narrativeDepth === "deep"' not in body
    assert "return narrativeJob({ ...message, narrativeDepth });" in body
    assert "data.detail" in BACKGROUND
    assert "throw new Error(data.detail ? `${base}: ${data.detail}` : base);" in BACKGROUND
    assert "Rozbor se nepodařilo vygenerovat: ${reason}" in REPORT
