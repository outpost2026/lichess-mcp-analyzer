# Narrative and browser extension audit ledger

Date: 2026-12-21
Repository: `lichess-analyzer-mcp`
Audited commit: `0cea379104c9d1641bb60ac1369fc6b5af32f5ba`
Branch: `main`
Scope: source-level verification of the audit snapshot
Status: code and tests reviewed; no live browser, LLM provider, or real-engine run

## 1. Evidence policy

Each verdict below names its evidence type. `CODE` means inspected at the audited
commit; `TEST` means a test or gate was run in this session; `HISTORICAL` means
the claim is copied from dated project documentation and was not reproduced;
`EXTERNAL` means public-source context, not evidence about this repository.
Confidence is qualitative and scoped to the claim. A source-level confirmation
does not establish real-browser behaviour.

The local subrepository was clean at the start, on `main` at `0cea379`.
The master `_github` repository had unrelated dirty/untracked changes; they were
left untouched. Secrets and ignored generated indexes were not read.

## 2. Verification matrix

| ID | Claim / finding | Verdict | Evidence and provenance | Confidence / boundary |
|---|---|---|---|---|
| A01 | MV3 layers separate page DOM, extension bridge requests, local orchestration, deterministic analysis, narrative generation, and rendering. | CONFIRMED | `extension/content.js`, `extension/background.js`, `scripts/bridge.py`, `src/lichess_analyzer_mcp/tools/coaching_single_game.py`, `services/narrative_v2.py`, `extension/report.js`. | High for code responsibilities; not a claim that every end-to-end path was browser-tested. |
| A02 | Long analysis is job-based with a bridge queue and a worker loop. | CONFIRMED | `scripts/bridge.py`: `JobStore`, `worker_loop`, `BridgeServer`; `tests/test_bridge.py` job and queue tests. | High for implemented bridge path. |
| A03 | Narrative facts are assembled deterministically before the provider call. | CONFIRMED WITH LIMIT | `coaching_single_game.py::build_response()` builds fact pack v2; `narrative_v2.py::build_fact_pack_v2()`. LLM remains a text interpreter; the validators do not prove all generated claims true. | High for architecture; do not describe the current validator as a truth guarantee. |
| A04 | Engine candidate PV is measured before the played move but part of the fact pack calls it a line “after” that move. | CONFIRMED, P0 | `game_analyzer.py`: save `fen_before` before processing the move (around line 696), call `analyze_position_ex(fen_before, ...)` for engine lines (around 887); `piece_reads.py::reads_for_flag()` starts from that FEN; `narrative_v2.py` emits “Motorová varianta po {label}” (around 301). | High; direct call-path evidence. |
| A05 | PV-derived squares may not refer to the displayed static board. | CONFIRMED, P0 | `piece_reads.py` parses PV SANs and pushes each move on its board (lines 37-77); `timeline.py::_ply_entry()` carries reads; `report.js::select()` draws `fen_before` (around 1517), while `renderBoard()` draws a ring on `read.target` (around 286-310). | High; target coordinates belong to the sequential PV branch. A stateful PV replay or non-overlay presentation is needed. |
| A06 | Compact `piece_reads` is limited to one read per game. | FALSE / DOC DRIFT | `compact_serializer.py` collects candidates with `cp > FEN_CP_THRESHOLD`, sorts them by `cp`, and emits up to three flags; `reads_for_flag()` emits up to two reads. `timeline.py` and `game_full_v1.0.json` allow optional per-ply arrays of up to two reads. | High. Runtime guide corrected in this audit; no schema bump. |
| A07 | `refresh=1` guarantees narrative regeneration. | FALSE, P0 | `bridge.py` route skips only its first DB lookup; it may still return `find_narrative()`. If generation is reached, `generate_narrative()` starts with `get_narrative()` and can return the DB row. The existing bridge test covers timeline refresh, not narrative provider-call counts. | High for code path; no live provider call was made. |
| A08 | Explicit color is respected when falling back to an existing report narrative. | FALSE, P1 | `find_narrative(reports_dir, game_id)` has no color argument and takes the detailed block or white block first; the route calls it without the requested color. | High for fallback path. The exact user-visible frequency depends on available files and DB rows. |
| A09 | Requested job depth is shared with timeline and narrative. | FALSE, P1 | `worker_loop()` passes request depth to `run_pipeline()`; `run_timeline()` invokes `coach.py --format game-full` without `--depth`; `generate_narrative()` invokes detailed mode without `--depth`. | High for call construction. Implication: potentially distinct runs/metrics; GT-072/P57 says different depths are not comparable without K0 correction. |
| A10 | Opening a report can trigger a new LLM call regardless of the export checkbox. | CONFIRMED, P1 | `report.js` render path loads narrative; bridge narrative route generates on a cache miss; `generate_narrative()` launches `coach.py` without `--no-llm`. The export `llm` request flag belongs to the job path. | High for source path; whether a provider request succeeds is runtime-dependent. |
| A11 | Narrative cache entries carry prompt, fact-pack, validator, or analysis-run identity. | FALSE, P1 | `analytics_db.py` `narratives` columns are `game_id`, `color`, `report`, `provider`, `model`, `chars`, `ts`; retrieval is keyed by game/color. | High. GT-074/P58 supports cache-version governance as a general rule, but its incident concerns engine cache, not this narrative table. |
| A12 | Active validation closes factual semantics. | FALSE / PARTIAL, P1 | `coaching_single_game.py::build_response()` runs format, specificity, and outcome validators. It does not establish PV temporal attribution, full causality, or every phase/mechanism claim; soft violations include `too_long`, `ungrounded_number`, and `generic`. | High; prompt instructions are not a validator. |
| A13 | `specificity_score` is a claim-level support rate or valid SNR metric. | FALSE | `narrative_v2.py::specificity_score()` counts a sentence anchored if it contains any move ref or any number found anywhere in the pack; it does not bind that number to the sentence claim. | High. Do not use it to pick `base` versus `rich`. |
| A14 | Pattern strength or one-game recurrence establishes calibrated personal behaviour. | FALSE | Compact guide states `detection_strength` is ordinal and `behavioral_confidence` is null/not calibrated; fact pack calls patterns hypotheses from one game. | High for published contract. Do not calibrate from game-outcome association alone. |
| A15 | `content.js` polling always cleans up state when UI disappears and labels all errors accurately. | CONFIRMED DEFECT, P2 | `content.js::poll()` has an early `if (!ui) return` before the later busy/auto-running cleanup; request failures can flow into a generic timeout message. | High for inspected path; no browser reproduction was run. |
| A16 | Bridge accepts only JSON booleans for cost/behaviour switches. | FALSE, P2 | `scripts/bridge.py` uses `bool(body.get("llm", False))` and `bool(body.get("force", False))`; a non-empty string such as `"false"` is truthy in Python. | High. Strict type checking is recommended; not changed here. |
| A17 | Extension Origin is pinned to one exact extension ID. | FALSE / LIMITED, P2 | `bridge.py::_origin_allowed()` accepts configured web origins or any string starting with `chrome-extension://`; token authentication remains separately required. | High. This is an allowlist precision issue, not evidence of an unauthenticated exploit. |
| A18 | Manifest version `0.3.0` is stale and proves a release-policy defect. | VERSION CONFIRMED; POLICY JUDGMENT | `extension/manifest.json` reports `0.3.0`; audited code contains later UI/features. No release policy was found proving what version should be assigned. | High for literal value; judgment remains open. |
| A19 | Browser E2E coverage is absent. | NARROWED | No full automated content-script/popup/report-on-Lichess E2E suite was found in the tracked tests searched; unit/bridge tests exist. | Medium. This does not prove no manual browser tests exist. |
| A20 | Existing docs reflect the audited HEAD and current `piece_reads` contract. | FALSE / DOC DRIFT | Handoff named `d36f288` as latest code; `COMPACT_JSON_FOR_LLM.md` said at most one read per game although serializer emits up to three eligible flags. | High. Handoff and compact guide updated; browser plan remains a dated specification, not a current-state authority. |
| A21 | Historical model timing/A-B results were reproduced on this audit. | FALSE | Timings and A/B results in `docs/05_LLM_NARRATIVE_COACHING.md` are dated 2026-12-20 and describe N=3; no provider was called in this audit. | High. Treat as documentary historical evidence only. |
| A22 | Historical A/B evidence establishes `rich` superiority or an SNR gain. | FALSE | N=3; the reported `specificity_score` is not claim-level support and results are mixed. | High. `base` stays provisional default; `rich` stays opt-in. |
| A23 | All validation gates currently pass. | FALSE | This session reran tests and gates; pytest, Ruff, and docs gate passed, but mypy reported one error at `narrative_v2.py:354`. | High for this run; do not claim a green mypy gate. |
| A24 | Positive architecture claims (DOM text rendering, local bridge token boundary, localhost binding) are supported by code. | MOSTLY CONFIRMED | `report.js` renders text via DOM text nodes; bridge binds localhost and checks a token; `background.js` owns extension requests. Origin acceptance remains broader than a pinned ID (A17). | High for cited source; browser/runtime verification not performed. |

## 3. Current validation record

Commands were run from the subrepository with `$env:PYTHONIOENCODING='utf-8'`
and Python `-X utf8`:

| Gate | Result |
|---|---|
| `python -X utf8 -m pytest -q` | 679 passed, 18 deselected, 2 deprecation warnings, 9.98 s |
| `python -X utf8 -m ruff check src/ tests/` | PASS |
| `python -X utf8 -m mypy src/` | FAIL: 1 error, `narrative_v2.py:354`, incompatible assignment `str | None` to `str`; 76 source files checked |
| `python -X utf8 scripts/verify_docs_trimming.py` | PASS after documentation edits: 13 active docs, 307555 B of 320000 B budget, no dangling references or archived-filename references |

The 18 deselected tests are real-engine tests. No browser, live Lichess page,
Stockfish, or external LLM provider was exercised.

## 4. GT and external evidence

Relevant Ground Truth retrieval:

- **GT-075 / P59 — “PV jsou sekvenční variace.”** Apply PV moves sequentially
  to a board copy; do not validate later PV moves against the root board. This
  supports PV state handling, while the application's `fen_before` origin and
  misleading label are established by current source code.
- **GT-072 / P57 — “K0 noise channel.”** Different engine depths are not
  comparable without K0 correction; runs should carry engine/depth/resource
  provenance.
- **GT-074 / P58 — “Cache version governance.”** Cache identity should carry
  code/version provenance and stale cache should not silently survive changes.
  Its recorded incident is an engine-cache incident, so it is a governance
  analogy rather than direct evidence about narrative caching.

GT-058/P43 was returned for a general pipeline-mode/cache query and does not
address the `refresh` bug; it is not cited as evidence for that finding.

External references were checked for reachability/context: Hattie & Timperley,
Digital.gov plain-language guidance, selected arXiv NLG/grounding papers
(2402.08496, 2202.03629, 2305.14251, 2307.03172, 2309.11495, 2210.06774,
2212.10077), Anthropic and Google prompting documentation, and chess-learning
pages from Heisman, Chess.com, Lichess, and DevelopChess. Some fetches returned
only excerpts or truncated content. They are qualitative design context, not
proof of repository behaviour, coaching efficacy, or the historical timing
numbers.

## 5. Calibration and development plan

Do not add narrative richness or switch defaults before the following gates:

### Gate 0 — factual position and time closure (P0)

1. Give best PV before the move and played continuation after the move distinct
   fields/labels. Bind each to game, color, ply, `fen_before`/`fen_after`, and
   engine run/depth/policy.
2. Keep `sq` and `target` semantics explicit as sequential PV-branch squares.
   The UI must replay the PV state before drawing branch coordinates, or avoid
   drawing them on the static `fen_before` board.
3. Acceptance: a fixed-FEN regression proves (a) the PV root, (b) each
   sequential board state and square, (c) no “after played move” wording from
   a before-move PV, and (d) rendered overlay agrees with the displayed board.
4. Keep schema `game_full` 1.0 additive unless the wire contract truly changes;
   update serializers, validators, consumers, tests, and docs together.

### Gate 1 — cache, perspective, and analysis-run consistency (P0/P1)

1. Make force regeneration bypass DB cache, JSON/report-file fallback, and any
   generator-level cache. Acceptance: repeated force requests increment a
   stubbed provider call counter and return `source=generated`, `cache_hit=false`.
2. Add narrative cache identity for analysis run, engine policy/depth, fact-pack
   variant/hash, prompt version, and validator version. Revalidate or reject
   stale entries; preserve additive SQLite migration behaviour.
3. Filter report-file narrative fallback by the requested color. Acceptance:
   white, black, and both-perspective files never cross-return a different POV.
4. Use one explicit run/depth/policy for export, timeline, and narrative, or
   visibly disclose distinct runs. Test matching and mismatching provenance.
5. Separate cached display from provider generation. A cache miss must not
   incur an LLM request without the user's explicit opt-in/action.

### Gate 2 — factual acceptance and evaluation (P1)

1. Hard-block wrong result/POV, invalid or misattributed moves, wrong PV time or
   board state, unsupported numbers, and unsupported causal/phase claims.
   Editorial warnings must not be reported as fully valid factual output.
2. Build a versioned set of 10–20 privacy-safe games covering both colors,
   outcomes, phases, PV availability, decisive and non-decisive moments, and
   cases where best and played moves differ. Each expected fact must cite its
   deterministic input field.
3. Score atomic claims as supported / unsupported / not verifiable. Human-rater
   rubric: factual accuracy, move/PV attribution, causality, coaching value,
   readability, and evidence coverage. Critical errors are pass/fail stop gates,
   not averaged away.
4. Compare `base` and `rich` on identical analysis runs and prompts with the
   same validators and rubric. Keep `base` provisional default and `rich`
   opt-in until evidence supports a change. Do not call `specificity_score`
   claim-level SNR or calibrate `behavioral_confidence` from game outcomes.
5. Report model/provider, prompt/fact-pack/validator versions, analysis run,
   latency, timeout/empty rate, hard factual pass rate, atomic support rate,
   critical-error rate, and human scores. Historical N=3 measurements remain
   descriptive only.

### Gate 3 — browser/bridge reliability and closure (P2)

- Put polling cleanup in a guaranteed cleanup path and distinguish network,
  job, and polling-timeout states.
- Accept only JSON booleans for `llm` and `force`; return 400 on wrong types.
- Pin extension Origin exactly where release identity permits; document dev
  origins separately. Continue requiring the bridge token.
- Add automated browser smoke coverage for staging, export, report, narrative
  opt-in, board/PV rendering, download, panel close during a job, and service
  worker restart/resume. Label manual verification separately.
- Decide manifest version according to an explicit release policy; version
  `0.3.0` alone does not establish that policy.

## 6. Documentation updates made in this audit

- `docs/COMPACT_JSON_FOR_LLM.md`: corrected the `piece_reads` cardinality and
  documented PV branch-coordinate semantics.
- `docs/05_LLM_NARRATIVE_COACHING.md`: replaced stale gate claims, separated
  historical measurements from current checks, recorded P0/P1 findings, and
  preserved the provisional `base` / opt-in `rich` decision.
- `docs/03_ASPIRATIONAL_ROADMAP.md`: added current calibration guardrails and
  acceptance gates.
- `docs/SESSION_HANDOFF_2026-12-21.md`: aligned current HEAD, gates, and next
  priorities.
- No runtime code was changed at the audit snapshot. No commit or push was made.

## 7. Implementation follow-up (uncommitted, 2026-12-21)

Changes made after the audit snapshot:

- `src/lichess_analyzer_mcp/services/narrative_v2.py`: PV fact pack now says
  "Motorova varianta z pozice pred ... (vetev PV, ne odehrana pozice)"; prompt
  rule 3 explains that PV fields are branch coordinates. Mypy fix: renamed the
  second `label` assignment to `pattern_label`.
- `extension/report.js`: removed the orange `piece_reads` ring drawn on the
  static `fen_before` board; HUD chips are marked `(PV)` and their tooltip
  states that coordinates belong to the PV branch.
- `scripts/bridge.py`: `generate_narrative(force=..., depth=...)`; `refresh=1`
  bypasses DB cache, report fallback and generator cache, returns
  `source=generated`, `cache_hit=false`, and a failed forced refresh returns 503
  instead of stale text. `find_narrative` filters requested color and depth;
  `report_depth` reads compact/detailed/top-level/engine depth; `run_timeline`
  passes `--depth`; `get_timeline` caches by `(game_id, depth)`; timeline route
  accepts validated `depth`; POST `/jobs` rejects non-boolean `llm`/`force` and
  boolean depth.
- `extension/background.js`, `extension/report.js`: depth from stored game
  history is forwarded to timeline and narrative so both requests share one
  depth; missing history falls back to the bridge default 14.
- Tests added/updated: `tests/test_bridge.py` (force refresh counter, refresh
  failure without stale fallback, color/depth fallback filtering, depth cache
  key and validation, strict boolean flags) and `tests/test_narrative_v2.py`
  (before-move PV wording, no "po" wording).

Gates after these changes (local subrepository, uncommitted):

| Gate | Result |
|---|---|
| `python -X utf8 -m pytest -q` | 684 passed, 18 deselected, 2 warnings, 21.88 s |
| `python -X utf8 -m ruff check src/ tests/ scripts/bridge.py` | PASS |
| `python -X utf8 -m mypy src/` | PASS, 76 source files |
| `python -X utf8 scripts/verify_docs_trimming.py` | PASS (rerun after final docs edits below) |

Still open: narrative cache identity/versioning (prompt/fact-pack/validator/run),
explicit LLM opt-in on report cache miss, shared `analysis_run_id` between export
and report, semantic claim validation/golden set, browser E2E, exact extension
origin pinning. No live browser, LLM provider, or real-engine test was run.
