---
title: Session handoff - lichess-mcp-analyzer (2026-12-27)
status: CURRENT STATE / PREDAVACI ARTIFAKT
repo: outpost2026/lichess-mcp-analyzer
branch: main
audited_head: d4d91a6 + audit-fix 2026-12-27 (bridge/extension 0.8.2)
audited_date: 2026-12-27
contracts: compact 3.0 | detailed 1.2 | cross-game 1.4 | game_full 1.0
bridge_version: 0.8.2
extension_version: 0.8.2
narrative: v2 / prompt 3.2 / fact pack 3.4 / validator 3.0 / vector 0.4 / deep blueprint 1.1 / claim audit 0.3
detector: DBCL-20261117-dev
tests: 1024 passed / 18 deselected
changelog: CHANGELOG.md ([AUDIT-FIX] 2026-12-27)
---

# Session handoff — aktuální stav (2026-12-27)

**Jediný CURRENT STATE artefakt** (P127 / GT-143; verzový snapshot dle P128 / GT-144).
Nahrazuje předchozí datovaný handoff z 2026-12-23 (přesunut do `_ARCHIVE/` se
`SUPERSEDED` bannerem); starší datované handoffy a `.session/` snapshoty jsou rovněž v `_ARCHIVE/`.
Autoritativní historie releasů a rozhodnutí D1–D71: `CHANGELOG.md` a
`docs/AUDIT_INTEGRATION_2026-11-13.md`. Tento soubor je **jediné místo s běžnými
verzemi kontraktů**; ostatní aktivní docs na něj odkazují, ne duplikují čísla.

## 0. Autoritativní verzový snapshot (ověřeno proti kódu: `d4d91a6` + audit-fix 2026-12-27)

| Vrstva | Aktuální hodnota | Zdroj v kódu |
|---|---|---|
| Balíček / nástroje | `0.1.0` / 18 MCP toolů | `pyproject.toml`, `src/lichess_analyzer_mcp/server.py` |
| Bridge / extension | **0.8.2 / 0.8.2** | `scripts/bridge.py:71`, `extension/manifest.json` |
| Report kontrakty | compact **3.0** (legacy read 2.6–2.9) / detailed **1.2** / cross-game **1.4** / `game_full` **1.0** | `services/compact_serializer.py:140`, `schemas/` |
| Detektor | `DBCL-20261117-dev` | `models/analysis.py:6` |
| Narace | contract `v2`, prompt **3.2**, fact pack **3.4**, validátor **3.0**, vector **0.4**, deep blueprint **1.1**, deep **1.1**, deep facts **1.1**, claim audit **0.3** | `services/narrative_v2.py:43-45`, `narrative_vector.py:44`, `deep_facts.py:24`, `narrative_claims.py:25` |
| Znalostní báze | taktické motivy KB **1.1** (Tier-A), gambit repertoire **1.0**, pattern library `v1` | `services/tactical_motifs.py:30`, `services/gambit_matcher.py:23`, `config/` |
| Poslední release | **[AUDIT-FIX] 2026-12-27** (na D71): publication gate, deep cache freshness, unknown outcome, motif claim audit; validátor 3.0 + claim audit 0.3 invalidují staré narration cache řádky | `CHANGELOG.md` |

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

**Ověřeno 2026-12-27 (kódový základ `d4d91a6` + audit-fix; `main` je před push ahead, working tree po commitu clean):**

| Gate | Výsledek |
|---|---|
| pytest | **1024 passed / 18 deselected** (`pytest -m real_engine` pro real-engine sadu) |
| ruff / mypy | PASS / PASS (0 errors, 89 source files) |
| `verify_docs_trimming.py` | PASS (12 aktivních docs < 322 kB; P127/P128 kontroly včetně snapshotu 0.8.2 / validátor 3.0) |
| `verify_bridge_version.py` | PASS (bridge/extension 0.8.1 → 0.8.2, CHANGELOG zaznamenán) |
| Node syntaxe | PASS (`report.js`, `background.js`, `options.js`) |
| Runtime | MCP server `lichess_analyzer_mcp.server` běží; lokální bridge `127.0.0.1:8765` healthy, queue 0 (proces spuštěný před bumpem hlásí 0.8.1 — po restartu 0.8.2) |

D69–D71 živá verifikace (3 hry × compact/deep, OpenCode Go / `deepseek-v4.1-flash`, 6/6 OK,
`format_valid: true`, `claim_violations: []`, deep `editor_skipped: true` 3/3, Ø wall 45,3 s):
`CHANGELOG.md` [NARRATIVE-REVIEW] D71; lokální gold `data/narrative_gold_submissions_d69_20261226.json`,
`data/narrative_gold_submissions_d70_20261226.json`,
`data/narrative_gold_submissions_d71_20261226.json` a `data/gold_d71_20261226/` (gitignored).

## 2. Mapa aktivní dokumentace

| Soubor | Účel |
|---|---|
| `docs/00_DOCS_CONTRACT.md` | **Start** — read order, autorita, pravidla P1–P5, P84–P89, P127–P128 |
| `docs/SESSION_HANDOFF_2026-12-27.md` | **Tento dokument** — jediný current state + verzový snapshot |
| `docs/05_LLM_NARRATIVE_COACHING.md` | **Kánon LLM narativního coachingu** — kontrakt, fact pack, compact/deep pipeline, modely/klíče, cache identita, reanalýza, per-pozice deep-dive |
| `CHANGELOG.md` | Autoritativní historie releasů a rozhodnutí D1–D71 |
| `README.md` / `README_en.md` | Rychlý přehled (CZ / EN); odkazují na tento handoff |
| `docs/03_ASPIRATIONAL_ROADMAP.md` | Forward-looking záměry a decisiony (P3/P8/P11 hotovo) |
| `docs/04_BROWSER_ADDON_PLAN.md` | Specifikace bridge + MV3 extension + §13 historie implementace |
| `docs/COMPACT_JSON_FOR_LLM.md` | Runtime kontrakt compact 3.0 + Appendix A (`game_full` 1.0) |
| `docs/CLI_USAGE.md` | CLI a MCP tool volání |
| `docs/AUDIT_INTEGRATION_2026-11-13.md` | Závazná rozhodnutí D1–D71 (§16 = D42+) |
| `docs/PATTERN_DISCOVERY_METHODOLOGY.md` | Metodologie patternů v1.7 |
| `docs/01_EVIDENCE_DIGEST.md` | Historická evidence, root causes, provenance (dated) |
| `docs/02_COACHING_EXEMPLARS.md` | Reprezentativní výstupy + katalog nálezů |
| `docs/HALUCINACE_ROOT_CAUSE_ANALYSIS.md` | Historická antifabrikační analýza |
| `_ARCHIVE/` | Superseded handoffy (11-17, 12-21, 12-23), `.session/` snapshoty, `.ai_state.json` (2026-12-25), historický audit narativu; **není aktivní navigace** |

Klíčový kód: `scripts/bridge.py` (jobs, narrative/llm endpoints, cache identita),
`services/narrative_pipeline.py`, `services/narrative_vector.py`, `services/narrative_v2.py`,
`services/llm_client.py`, `scripts/analyze_position.py`, `extension/background.js` + `report.js`,
`scripts/analytics_db.py`.

## 3. Reálně otevřené položky

Vyřešené a uzavřené (neopakovat v pendings): N1a, N2 (`ff2c168`), N4 (`c604045`), N5 (`b4fb3f0`),
N8 telemetrie (`776a092`), AUD-P1/P2 (`731c0ea`..`6c57a6f`), ISSUE-1..7, D60–D71,
editor bakeoff (Luna 16/16 vs Haiku 15/16 → doporučen Luna), audit 2026-12-26 P1/P2
(GT-138/P123 publication gate, GT-139/P58 deep cache freshness, GT-137/P122 unknown outcome,
GT-140/P124 motif claim audit; [AUDIT-FIX] 2026-12-27).

1. **N6 lidská rubrika** + synchronizace `samples/narrative_review_gold.md` se submissions D69–D71 — vyžaduje autorovo rozhodnutí/adjudikaci.
2. **N7 security** — lokální ignored `index_lichess-analyzer-mcp.md` (2026-11-08) obsahuje starý API klíč; rotace/odstranění pouze s explicitním echo-back souhlasem; klíč nečíst, netisknout.
3. **Browser/extension E2E live na 0.8.2** — po restartu bridge; zbývá aktivní browser/extension session (async compact/deep, D68 cache identita, D70/D71 narace, options, chybové stavy, assurance label + publishable gate).
4. **Produktový backlog (volitelné, gated)** — reklasifikace podle `wp_loss`/`game_impact` (rekalibrace); D65 Tier B/C + R2/R3 a chybějící `MOTIF_CS` labely (`discovered_check_capture`, `promotion`); srovnání reportů napříč depth s varováním o nesrovnatelnosti.
5. **Master gitlink** `_github/lichess-analyzer-mcp` (index `6079d11` → `d4d91a6`) — snapshot master repa; push jen na explicitní vyžádání.

## 4. Pravidla pro dalšího agenta

- UTF-8 obsah, ASCII názvy souborů (GT-080), `$env:PYTHONIOENCODING='utf-8'` + `python -X utf8`.
- `data/` a `.ai_state.json` jsou gitignored; nikdy nestageovat. `.env` nečíst/necommitovat; API klíče nikdy nelogovat, netisknout, nevracet v API.
- Verzování: změna `scripts/bridge.py` ⇒ bump `VERSION`; změna `extension/**` ⇒ bump `extension/manifest.json`; oboje do `CHANGELOG.md`; gate `scripts/verify_bridge_version.py --base origin/main`.
- Při změně promptu/fact packu/validátoru: alespoň `tests/test_narrative_v2.py`, `tests/test_llm_pipeline_fix.py`, `tests/test_bridge.py`, `scripts/verify_docs_trimming.py`; změnu promptu vždy měřit na zlaté sadě a aktualizovat **tento** verzový snapshot (P128), ne přidávat nový soubor.
- Nový fakt o LLM narativu patří do `docs/05_LLM_NARRATIVE_COACHING.md` + `CHANGELOG.md`, ne do nových souborů; historie do `_ARCHIVE/` (P4, P84–P89: žádné mazání, `git mv`, integrity snapshot count+bytes).
- Produkční default (`compact`, výchozí model/editor) měnit jen po rozhodnutí autora a měření na zlaté sadě.
- Push na remote pouze na explicitní vyžádání.
