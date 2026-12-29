---
title: Session handoff - lichess-mcp-analyzer (2026-12-27)
status: CURRENT STATE / PREDAVACI ARTIFAKT
repo: outpost2026/lichess-mcp-analyzer
branch: main
audited_head: dbfa6b8 + GT-AUDIT-ARCHIVE + REPORT-BOARD-GAMBIT-REPLAY + REPORT-SAN-REGRESSION + DESIGN-AUDIT-KIMI-HAIKU + REPORT-RAIL-REGRESSION + REPORT-RAIL-UX-QUALITY (2026-12-29; bridge 0.9.4 / extension 0.9.7)
audited_date: 2026-12-29
contracts: compact 3.0 | detailed 1.2 | cross-game 1.4 | game_full 1.0
bridge_version: 0.9.4
extension_version: 0.9.7
narrative: v2 / prompt 3.2 / fact pack 3.4 / validator 3.0 / vector 0.4 / deep blueprint 1.1 / claim audit 0.3
detector: DBCL-20261117-dev
tests: 1092 passed / 18 deselected
changelog: CHANGELOG.md ([REPORT-RAIL-UX-QUALITY] 2026-12-29)
---

# Session handoff — aktuální stav (2026-12-27)

**Jediný CURRENT STATE artefakt** (P127 / GT-143; verzový snapshot dle P128 / GT-144).
Nahrazuje předchozí datovaný handoff z 2026-12-23 (přesunut do `_ARCHIVE/` se
`SUPERSEDED` bannerem); starší datované handoffy a `.session/` snapshoty jsou rovněž v `_ARCHIVE/`.
Autoritativní historie releasů a rozhodnutí D1–D71: `CHANGELOG.md` a
`docs/AUDIT_INTEGRATION_2026-11-13.md`. Tento soubor je **jediné místo s běžnými
verzemi kontraktů**; ostatní aktivní docs na něj odkazují, ne duplikují čísla.

## 0. Autoritativní verzový snapshot (ověřeno proti kódu: `d4d91a6` + audit-fix + EXT-MOMENT 0.8.6 + HUMAN-NOTES 0.9.0, 2026-12-28)

| Vrstva | Aktuální hodnota | Zdroj v kódu |
|---|---|---|
| Balíček / nástroje | `0.1.0` / 19 MCP toolů | `pyproject.toml`, `src/lichess_analyzer_mcp/server.py` |
| Bridge / extension | **0.9.4 / 0.9.7** | `scripts/bridge.py:84`, `extension/manifest.json` |
| S-layer MCP | `lichess_human_feedback` (`status` / `sync` / `search` / `gaps`, bez LLM) | `services/human_feedback.py`, `tools/human_feedback.py` |
| S-vrstva (lidský komentář) | `human_notes_v1` (`schemas/human_notes_v1.json`, `data/human_notes/`) → `human_review_v1` (offline `scripts/human_review.py`); PATTERN metodologie **v1.8** | `services/human_notes.py`, `services/human_review.py` |
| Report kontrakty | compact **3.0** (legacy read 2.6–2.9) / detailed **1.2** / cross-game **1.4** / `game_full` **1.0** | `services/compact_serializer.py:140`, `schemas/` |
| Detektor | `DBCL-20261117-dev` | `models/analysis.py:6` |
| Narace | contract `v2`, prompt **3.2**, fact pack **3.4**, validátor **3.0**, vector **0.4**, deep blueprint/deep/deep facts **1.1**, claim audit **0.3** | `services/narrative_v2.py:43-45`, `narrative_vector.py:44`, `deep_facts.py:24`, `narrative_claims.py:25` |
| Znalostní báze | taktické motivy KB **1.1** (Tier-A), gambit repertoire **1.0**, pattern library `v1` | `services/tactical_motifs.py:30`, `services/gambit_matcher.py:23`, `config/` |
| Poslední release | **[REPORT-RAIL-UX-QUALITY] 2026-12-29** (bridge 0.9.4, ext 0.9.7): resizable pravý rail, opening+kvalita v hlavičce Vývoje hry, 6 KPI (kvalita tahů hra i dlouhodobě), severity border na swing kartách | `CHANGELOG.md` |

## 1. Rychlý start a gates

```powershell
cd C:\Users\PC\Documents\Repozitar_Dev\_github\lichess-analyzer-mcp
$env:PYTHONIOENCODING='utf-8'
git status --porcelain
git rev-parse --short HEAD
git log --oneline -6

# fast gates (bez real-engine)
.\.venv\Scripts\python.exe -X utf8 -m pytest -q
.\.venv\Scripts\ruff.exe check src/ tests/
.\.venv\Scripts\python.exe -X utf8 -m mypy src --ignore-missing-imports
.\.venv\Scripts\python.exe -X utf8 scripts\verify_docs_trimming.py
.\.venv\Scripts\python.exe -X utf8 scripts\verify_bridge_version.py --base origin/main
node --check extension\report.js; node --check extension\background.js; node --check extension\options.js
```

**Ověřeno 2026-12-28 (HUMAN-NOTES 0.9.0; `main` je před push ahead, working tree clean):**

| Gate | Výsledek |
|---|---|
| pytest | **1052 passed / 18 deselected** (`pytest -m real_engine` pro real-engine sadu) |
| ruff / mypy | PASS / PASS (0 errors, 92 source files) |
| `verify_docs_trimming.py` | PASS (12 aktivních docs < 335 kB; P127/P128 včetně snapshotu 0.9.0 / validátor 3.0) |
| `verify_bridge_version.py` | PASS (bridge 0.8.2 → 0.9.0, extension 0.8.6 → 0.9.0, CHANGELOG zaznamenán) |
| Node syntaxe | PASS (`report.js`, `background.js`, `options.js`) |
| Runtime | Bridge 0.9.0 po restartu: `/games/{id}/notes` + `data/human_notes/`; extension 0.9.0 po reloadu: pole „Můj komentář k tahu“ + panel „Moje poznámky ke hře“; živé E2E neproběhlo (headless harness s mock `chrome.*` ověřil preload/save/status) |

HUMAN-NOTES 2026-12-28 (bridge 0.9.0, ext 0.9.0): S1 capture — `human_notes_v1` (`schemas/human_notes_v1.json`, `services/human_notes.py`, `data/human_notes/{gameId}.json`; bridge `GET/POST /games/{id}/notes`, token/origin/limit 16 kB/atomický zápis; server-side `engine_snapshot` z reportu; `written_after_analysis`; extension `notesGet`/`notesSave`, per-move editor v `#detail`, panel „Moje poznámky ke hře“, drafty, stavy Uloženo/Neuloženo/chyba). S2 human review — `services/human_review.py` + `scripts/human_review.py` (deterministický join notes × report × PGN, validace číslovaných tahů `python-chess`, identita tahu, snapshot match, coverage; volitelný `--llm` s validátorem citací/kódovníku/žádné „pattern“). S-vrstva není pattern: bez `good_moves_control` → `lift = null` (`no_human_control`), mimo runtime detekci i narrative fact pack. PATTERN metodologie v1.8 (§1.1.2, §2.1–2.5, §3, §4.4, §5.6, §6, §11.8, §12 S1–S4); docs budget 322 → 335 kB. n=1 pilot WiRmSpup: 6/9 flagů, 13 potvrzeno / 1 vyvráceno / 1 oprava / 6 self-report; `U` = 44+66. Ověřeno: 1052 testů, headless harness (preload + save `Uloženo`), reálný `human_review.py` na WiRmSpup (6 not, coverage 0,667). Stav S-dat: `VcPwVCKW` (capture 14/16, 0,875) + `WiRmSpup` (import 6/9 z demo JSON, bez herní poznámky, čas = import); komentář se páruje ukotvením ply/san/uci, čísla tahů v textu nejsou potřeba; blind-first zamítnut (engine je v reportu vždy viditelný), `written_after_analysis` zůstává příznak.

D69–D71 živá verifikace (3 hry × compact/deep, OpenCode Go / `deepseek-v4.1-flash`, 6/6 OK, Ø wall 45,3 s): `CHANGELOG.md` [NARRATIVE-REVIEW] D71; gold submissions D69–D71 a `gold_d71` v gitignored `data/`.

EXT-MOMENT 2026-12-27 (ext 0.8.3–0.8.6): `game_full` aditivně `best_pv`/`played_pv` (z `engine_lines`, bez dopočtu); `#moment` = „Komentář tahu" (odstavec rozboru přiřazený k flagu) + přehrávač linie s reálným slide (WAAPI, FEN diff, rošáda, `,` `.` `0` mezerník); flag view = pozice po tahu + šipka závažnosti + zelená best; šipky round-cap + trojúhelník, `ARROW_OPACITY` 0.6; `animSpeed` (slow/normal 210/1100/fast); quick-nav `nav-key` (Kritické zlomy, Rozbor); katalog profilů `services/narrative_profiles.py` mimo `_contract_source_hash` + 8 OpenRouter overflow profilů (katalog 2026-12-27, bez live smoke). Ověřeno headless harnessem; PNG snapshoty na ploše. Pozn.: přesun katalogu jednorázově změnil source hash `narrative_pipeline.py` → staré narration cache se přegenerují.

## 2. Mapa aktivní dokumentace

| Soubor | Účel |
|---|---|
| `docs/00_DOCS_CONTRACT.md` | **Start** — read order, autorita, pravidla P1–P5, P84–P89, P127–P128 |
| `docs/SESSION_HANDOFF_2026-12-27.md` | **Tento dokument** — current state + verzový snapshot |
| `docs/ROADMAP_HUMAN_CZ.md` | Lidský přehled roadmapy — co a proč, pořadí kroků, co se nedělá |
| `docs/ROADMAP_AGENT_LIVE.md` | Živá operační specifikace pro LLM agenty — protokol, CP karty se statusy, gate prahy, trim |
| `CHANGELOG.md` | Autoritativní historie releasů a rozhodnutí D1–D71 |
| `README.md` / `README_en.md` | Rychlý přehled (CZ / EN); odkazují na tento handoff |
| `docs/COMPACT_JSON_FOR_LLM.md` | Runtime kontrakt compact 3.0 + Appendix A (`game_full` 1.0) |
| `docs/CLI_USAGE.md` | CLI a MCP tool volání |
| `docs/AUDIT_INTEGRATION_2026-11-13.md` | Závazná rozhodnutí D1–D71 |
| `docs/PATTERN_DISCOVERY_METHODOLOGY.md` | Metodologie patternů v1.8 (S-vrstva, §5.6, S1–S4) |
| `docs/01_EVIDENCE_DIGEST.md` | Historická evidence, root causes, provenance |
| `docs/02_COACHING_EXEMPLARS.md` | Reprezentativní výstupy + katalog nálezů |
| `docs/HALUCINACE_ROOT_CAUSE_ANALYSIS.md` | Historická antifabrikační analýza |
| `_ARCHIVE/` | Superseded handoffy, archivované plány (aspirační roadmapa, plán prohlížeče, plán LLM narativy), `.session/` snapshoty, starý `.ai_state.json`, historický audit; **není aktivní navigace** |

Klíčový kód: `scripts/bridge.py` (jobs, narrative/llm endpoints, cache identita),
`services/narrative_pipeline.py`, `services/narrative_vector.py`, `services/narrative_v2.py`,
`services/llm_client.py`, `scripts/analyze_position.py`, `extension/background.js` + `report.js`,
`scripts/analytics_db.py`.

## 3. Reálně otevřené položky

Vyřešené a uzavřené (neopakovat v pendings): N1a, N2 (`ff2c168`), N4 (`c604045`), N5 (`b4fb3f0`),
N8 telemetrie (`776a092`), AUD-P1/P2 (`731c0ea`..`6c57a6f`), ISSUE-1..7, D60–D71,
editor bakeoff (Luna 16/16 vs Haiku 15/16 → doporučen Luna), audit 2026-12-26 P1/P2
(GT-138/P123, GT-139/P58, GT-137/P122, GT-140/P124; [AUDIT-FIX] 2026-12-27).

1. **N6 lidská rubrika** + sync `samples/narrative_review_gold.md` se submissions D69–D71 — čeká na rozhodnutí autora.
2. **N7 security** — lokální ignored `index_lichess-analyzer-mcp.md` (2026-11-08) obsahuje starý API klíč; rotace/odstranění pouze s explicitním echo-back souhlasem; klíč nečíst, netisknout.
3. **Browser/extension E2E live na 0.9.0** — po restartu bridge (0.9.0) + reloadu extension: psaní poznámek v reportu (per-move + celoherní), reload stránky je načte, `data/human_notes/`; dále `#moment` panel, `animSpeed`, async compact/deep, assurance label + publishable gate.
4. **S-vrstva: živé poznámky a review** — k 2026-12-29 je v gitignored `data/human_notes` 27 her / 175 živých `move_notes` a 20 `game_notes` (5 her jen s `game_notes`); review v1 pokrývá shodou `ply`+textu 14 her / 107 poznámek, 13 her / 68 poznámek bez aktuálního review. **CP1 hotovo:** retrieval indexuje živé poznámky přímo (175/175 v indexu, 27 her, karty `game_note`, priorita `pattern_bt_priority`, per-note LLM cache v `human_llm_cache`; LLM kódů je zatím 0, plní se v CP3). Plán drží `ROADMAP_AGENT_LIVE.md`: CP2/CP3 (validace a kappa gate >=0.6 kvality labelů); S3/S4 až po kvalitních labelech, ne až po počtu her.
5. **OpenRouter overflow profily** (8× v `narrative_profiles.py`: `glm_or`…`grok`) — katalogově ověřené, čekají na live smoke (čeština, validita, latence); po přesunu katalogu se staré narration cache řádky jednorázově přegenerují.
6. **Produktový backlog (volitelné, gated)** — reklasifikace podle `wp_loss`/`game_impact` (rekalibrace); D65 Tier B/C + R2/R3 a chybějící `MOTIF_CS` labely (`discovered_check_capture`, `promotion`); srovnání reportů napříč depth s varováním o nesrovnatelnosti.
7. **Master gitlink** `_github/lichess-analyzer-mcp` (index `6079d11` → `main` po [SESSION-CLOSE]) — snapshot master repa; push jen na explicitní vyžádání.

## 4. Pravidla pro dalšího agenta

- UTF-8 obsah, ASCII názvy souborů (GT-080), `$env:PYTHONIOENCODING='utf-8'` + `python -X utf8`.
- `data/` a `.ai_state.json` jsou gitignored; nikdy nestageovat. `.env` nečíst/necommitovat; API klíče nikdy nelogovat, netisknout, nevracet v API.
- Verzování: změna `scripts/bridge.py` ⇒ bump `VERSION`; změna `extension/**` ⇒ bump `extension/manifest.json`; oboje do `CHANGELOG.md`; gate `scripts/verify_bridge_version.py --base origin/main`.
- Při změně promptu/fact packu/validátoru: alespoň `tests/test_narrative_v2.py`, `tests/test_llm_pipeline_fix.py`, `tests/test_bridge.py`, `scripts/verify_docs_trimming.py`; změnu promptu měřit na zlaté sadě a aktualizovat **tento** snapshot (P128), ne přidávat soubor.
- Nový fakt o LLM narativu patří do tohoto handoffu (snapshot + příslušná sekce) a `CHANGELOG.md`, ne do nových souborů; historie a archivované plány do `_ARCHIVE/` (P4, P84–P89).
- Produkční default (`compact`, výchozí model/editor) měnit jen po rozhodnutí autora a měření na zlaté sadě.
- Push na remote pouze na explicitní vyžádání.
