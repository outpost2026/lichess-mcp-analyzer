---
title: Session handoff - lichess-mcp-analyzer (2026-12-23)
status: SUPERSEDED (2026-12-27) - historicky snapshot; ne Current State
repo: outpost2026/lichess-mcp-analyzer
branch: main
contracts: compact 3.0 | detailed 1.2 | cross-game 1.4 | game_full 1.0
bridge_version: 0.7.0
extension_version: 0.7.0
detector: DBCL-20261117-dev
last_audited_head: 328bba2
last_docs_audit: 2026-12-25
narrative_canon: docs/05_LLM_NARRATIVE_COACHING.md
---

# Session handoff — historický snapshot (2026-12-23)

> **SUPERSEDED (2026-12-27):** Tento soubor je historický datovaný snapshot s pozdějšími
> inline dodatky do D64 (viz update níže). Aktuální jediný CURRENT STATE artefakt je
> `docs/SESSION_HANDOFF_2026-12-27.md` (HEAD `d4d91a6`, D71, 1012 passed, bridge/extension 0.8.1).
> Needitovat jako current; historie releasů je v `CHANGELOG.md`.

Tento dokument byl **vstupním bodem pro novou session** do 2026-12-27.
Nahrazuje předchozí datované handoffy; jejich superseded verze jsou od 2026-12-23
přesunuty do `_ARCHIVE/` (git historie), v aktivních docs již nejsou. Stav kódu byl
znovu ověřen na HEAD `9885148` dne
2026-12-23 nezávislým auditem; níže uvedená měření LLM narací jsou data z běhů
2026-12-22 (detailní provenience v `CHANGELOG.md` a `docs/05_LLM_NARRATIVE_COACHING.md`).

> **2026-12-24 update (opravy po de novo auditu):** HEAD obsahuje fixy AUD-P1-1..P1-5 a AUD-P2-1..P2-7, včetně compact **3.0** (moves_analyzed + phase move_count; bez report/precision v compact buildu). Kanonický detail viz `CHANGELOG.md` [NARRATIVE] De novo audit fixes; tento handoff je historický snapshot 2026-12-23 (měření LLM narací z 2026-12-22).
>
> **2026-12-25 update:** všech 7 Gemini ISSUE-1..7 je hotových (termination, board_phase, capped metriky + wp_loss, prev_move/clocky, kvalita, decisive/momentum flagy, SNR cleanup), compact **3.0** zůstává aditivní. P1/P2 deep plánu: single-user historie (`scripts/analytics_db.py` `player_history()`, bez username) + deterministický `recommend_deep` (`services/deep_recommendation.py`) + bridge endpoint a UI badge/reasons + history toggle; P3a: `services/deep_facts.py` PV horizont + poziční snapshot v interním narrative vektoru, `deep_fact_version=1.0`. Bridge/extension **0.7.0**: P3b historická fakta v deep vektoru (`deep_fact_version=1.1`, `build_history_facts`, `deep.history.*`, `include_history` proplutý UI→bridge→CLI, deep cache klíč `|hist=1/0`). Dříve 0.6.x: kandidátní profily `deepseek` (Go), `big_pickle` (Zen), `sonnet`, `mimo`, `mistral` (OpenRouter); auto-save MD vypnut; skutečné ceny API volání (`llm.cost_usd`, `narratives.cost_usd`, UI meta) + sanitizovaný CSV import. P4a: deterministický claim audit v deep pipeline (`run_narrative_pipeline(..., vector=...)`, draft+finále, `llm.narrative_pipeline.claim_audit`/`claim_audit_attempts`, kritické violations → tvrdý retry/gate) + fix falešného poplachu u renderovaných procent (`quality_share`: `0.9487` → `94.9`). P4b: deep blueprint 1.0 – 5 sekcí (Hlavní diagnóza / Kritické momenty / Mechanismus a historie / Co fungovalo / Plán na další hry), max 3200 znaků, vlastní `NARRATIVE_DEEP_SYSTEM_PROMPT` a `NARRATIVE_DEEP_EDITOR_SYSTEM_PROMPT`, deep validátory (5 nadpisů, návyk v `## Plán na další hry`, min 3 tahy), cache identita hashuje i `narrative_pipeline.py`/`narrative_validator.py`. P4c: editor bakeoff na 16 gold hrách s deep fakty – GLM→Luna 16/16 gate (887 supported / 0 unsupported, Ø 28,5 s, Ø $0.002209), GLM→Haiku 15/16 (2× editor `finish_reason=length` fallback; po opravě falešných záporných materiálových čísel v claim auditu) → doporučen deep editor **Luna**; `scripts/evaluate_narrative_gold.py` auto-detekuje deep vektor (`contract_depth`/`fact_version`), `scripts/narrative_telemetry.py` (N8 JSON-first agregace). Testy **911 passed / 18 deselected**. Rozhodnutí D55-D59 a fáze P0-P5 viz `AUDIT_INTEGRATION_2026-11-13.md` §16.6 a `03_ASPIRATIONAL_ROADMAP.md` §9. Handoff v3 (D60-D63, §16.7): `board_phase` queenless endgame jen při materiálu ≤ 10/24, Gambit Repertoire KB 1.0 (`config/gambit_repertoire.json` + `services/gambit_matcher.py`: book suppression, `compact.game.repertoire_match`, `detailed.repertoire_book_moves`, KB kontext ve fact packu), aditivní `comeback_turning_points` (`services/comeback.py`), deep-only `pv_played` probe (`recover_missing_played_pv`, basis `after_move_probe`); breaking části v3.1 (`fen_before`/`confidence_dims`/`detector_version` mazání, `key_good_moves`, veřejný `deep_fact_pack`) zamítnuty. D64 (§16.8, bridge/extension 0.8.0): `internal_cp_linear` (94,5 %) nahrazen kalibrovanou Lichess-style přesností `lichess_winprob_exp` (87,5 % na `mzIxzQ0q`); UI karta staví primárně kvalitu tahů (70,8 %) a přesnost s metodou; deterministický report nehlásí „Bez blunderů“ při decisive flagu. N7 security cleanup, N6 lidská rubrika, browser E2E live a release gates zůstávají otevřené.

## 0. Rychlý start

```powershell
cd C:\Users\PC\Documents\Repozitar_Dev\_github\lichess-analyzer-mcp
$env:PYTHONIOENCODING='utf-8'
git status --porcelain
git rev-parse --short HEAD
git log --oneline -6

# gates (fast, bez real-engine)
.\.venv\Scripts\python.exe -X utf8 -m pytest -q
.\.venv\Scripts\ruff.exe check src/ tests/
.\.venv\Scripts\python.exe -X utf8 -m mypy src --ignore-missing-imports
.\.venv\Scripts\python.exe -X utf8 scripts\verify_docs_trimming.py
.\.venv\Scripts\python.exe -X utf8 scripts\verify_bridge_version.py
node --check extension\report.js; node --check extension\background.js; node --check extension\options.js
```

**Ověřený stav (2026-12-23, audit na HEAD `9885148`):**

| Položka | Hodnota |
|---|---|
| Branch / remote | `main`, **ahead 23** oproti `origin/main` (`baec5e3`); push pouze na explicitní vyžádání |
| Working tree | čistý |
| Bridge / extension | **0.7.0 / 0.7.0** |
| Testy | **911 passed / 18 deselected** (fast gate; 18 real-engine testů je deselected, poslední plné ověření real-engine sady viz CHANGELOG) |
| Ruff / mypy | PASS / PASS (84 souborů) |
| Docs | 12 aktivních docs, budget < 322 kB (`scripts/verify_docs_trimming.py` PASS); `_ARCHIVE` není aktivní navigace |
| Verzovací gate | `scripts/verify_bridge_version.py` PASS |
| Node syntaxe | `report.js`, `background.js`, `options.js` PASS |
| Kontrakty | compact 3.0 (aditivní) / detailed 1.2 / cross-game 1.4 / game_full 1.0 |

## 1. Co je nového od 2026-12-21 (LLM narativní maraton)

Ve zkratce (detaily v `CHANGELOG.md`, kánon v `docs/05_LLM_NARRATIVE_COACHING.md`):

- **Fact pack `narrative_fact_vector` v0.2** (`services/narrative_vector.py`):
  pozitivní profil — `Tvoje tahy` (klasifikace z `analysis.moves`) a
  `Fáze bez zaznamenané chyby`. LLM nikdy nedostává raw report JSON, jen
  allowlistovanou projekci.
- **Prompty:** produkční default zůstává **`base-v2` + `compact`**. Experimentální
  kandidáty: `gold-v2`, `gold-v3` (hash verzované, `services/narrative_gold.py`).
  Zlatá sada 16 schválených partií + commitovaný review pack
  `samples/narrative_review_gold.md` (96 plných textů, 16 × 6 variant).
- **Vícestupňová pipeline** (`services/narrative_pipeline.py`): `compact` = 1 call;
  `deep` = draft + faktický editor (async, jen explicitní opt-in). Profily
  `default`/`luna`/`haiku`/`glm`/`custom`; `deep` GLM draft → Luna editor je dosud
  nejlepší měřený kompromis (coaching_value 4,38 vs 3,94, critical 0/16, gate 16/16).
- **Volba modelu/provideru:** bridge `GET /llm/status`, `POST /llm/config`; volby i
  inline v HTML (Trenérský rozbor) a v options page. Klíče nikdy v prohlížeči:
  extension je pošle jednou lokálnímu bridge, ten je ukládá do ignored
  `data/llm_config.json` (0600, redacted, API nikdy nevrací) a subprocessu jen přes
  env; klíče z `.env` mají přednost. Nikdy netisknout ani nelogovat.
- **Cache identita narace** obsahuje `narrative_depth` a `narrative_profile`; přepnutí
  modelu/hloubky nevrátí starou naraci (staré řádky jsou záměrně stale).
- **Reanalýza hry na vyšší hloubku** (HTML d16/18/20): async `POST /jobs`
  `kind=analysis`, `force:true`, `llm:false`; `depth >= 16` používá `--mode deep`.
  Nový běh, žádný reuse engine cache mezi depth (`strict_depth=True`,
  `clear_hash()`, cache klíč `(game_id,color,depth,nodes)`); čísla různých depth
  nejsou srovnatelná. Původní report zůstává.
- **Per-pozice deep-dive** (HTML d20/22/24, MultiPV 3): `scripts/analyze_position.py`
  — čerstvý Stockfish proces, schema `position_analysis` v0.1, přes
  `POST /jobs kind=position` (timeout 240 s). Jen derived anotace; nemění ACPL,
  klasifikaci ani game cache. PV serializace UCI je opravená a testovaná.
- **Oprava `message is not defined`** (extension 0.4.7, commit `9885148`):
  `analyze({..., force})` v `extension/background.js` omylem četl `message.force`;
  chyba rozbila automatické JSON reporty, ruční analýzu i reanalýzu. Opraveno na
  destructured `force`; regresní `tests/test_extension_background.py`.

## 2. Artifact index (aktivní docs)

| Soubor | Účel |
|---|---|
| `docs/00_DOCS_CONTRACT.md` | **Start** — read order, autorita, pravidla |
| `docs/SESSION_HANDOFF_2026-12-23.md` | **Tento dokument** — current state (2026-12-23) |
| `docs/05_LLM_NARRATIVE_COACHING.md` | **Kánon LLM narativního coachingu** — kontrakt, fact pack v0.2, compact/deep pipeline, profily a klíče, reanalýza, per-pozice deep-dive, otevřené problémy |
| `CHANGELOG.md` | Historie releasů a rozhodnutí |
| `README.md` / `README_en.md` | Rychlý přehled (CZ / EN) |
| `docs/03_ASPIRATIONAL_ROADMAP.md` | Forward-looking záměry a decisiony |
| `docs/04_BROWSER_ADDON_PLAN.md` | Specifikace bridge + MV3 extension |
| `docs/COMPACT_JSON_FOR_LLM.md` | Runtime kontrakt compact 2.9 + Appendix A (`game_full` 1.0) |
| `docs/CLI_USAGE.md` | CLI a MCP tool volání |
| `docs/AUDIT_INTEGRATION_2026-11-13.md` | Závazná rozhodnutí D1–D53 |
| `docs/PATTERN_DISCOVERY_METHODOLOGY.md` | Metodologie patternů v1.7 |
| `docs/01_EVIDENCE_DIGEST.md` | Historická evidence, root causes, provenance |
| `docs/02_COACHING_EXEMPLARS.md` | Reprezentativní reporty + findings catalogue |
| `docs/HALUCINACE_ROOT_CAUSE_ANALYSIS.md` | Historická antifabrikační analýza |
| `_ARCHIVE/` | Historické artefakty včetně superseded handoffů (11-17, 12-21) a auditu narativu 2026-12-21; není aktivní navigace |

Klíčový kód: `scripts/bridge.py` (jobs, narrative/llm endpoints, cache identita),
`services/narrative_pipeline.py` (compact/deep, profily), `services/narrative_vector.py`
(fact pack v0.2), `services/llm_client.py` (OpenRouter/OpenCode Go, klíče),
`scripts/analyze_position.py` (per-pozice), `extension/background.js` + `report.js`
(jobs polling, inline volby), `scripts/analytics_db.py` (narratives identita).

## 3. Otevřené smyčky a priority

> **Stav 2026-12-25:** N2, N4, N1a, ISSUE-1..7 a P1/P2 deep plánu jsou hotové
> (viz update nahoře). Níže uvedený seznam je historický snapshot 2026-12-23;
> aktuální forward-looking pořadí je v `03_ASPIRATIONAL_ROADMAP.md` §9:
> P3 deep facts, P4 claims audit + editor bakeoff, P5 evaluace/telemetrie/E2E;
> N7 security cleanup a browser E2E baseline zůstávají otevřené.

1. **Browser E2E (P0, nejvyšší):** extension 0.4.7 reloadnout v prohlížeči a ověřit
   naživo: automatický JSON report, ruční analýza, reanalýza d16+ (polling, stažení
   nového JSON, reload), per-pozice deep-dive d20/22/24, options (profil/klíč),
   Trenérský rozbor compact/deep včetně chybových stavů. Unit/bridge testy a
   Stockfish smoke test prošly; live běh zatím ne.
2. **Narativní bakeoff (D54):** před dalším generováním opravit resume identitu
   (P10 — současný resume kontroluje jen `(game_id, color)` + `prompt_hash`,
   výchozí soubor rozlišuje prompt variantu, ne model). Pak slepé srovnání
   GLM→Haiku (aktuální nastavení autora) vs GLM→Luna (nejlepší měřený) na stejné
   gold sadě; rozhodnout doporučený editor profil. Produkční default
   (`compact` + `base-v2`) se nemění bez samostatného rozhodnutí autora.
3. **N2 — soupeřova data:** `analysis.moves` obsahuje jen tahy hráče; doplnit
   analýzu soupeře a teprve pak `opponent_moves` do fact packu.
4. **N3 — sémantická validace:** deterministický claim audit existuje; fázová
   záměna, kauzalita a „engine worship“ zůstávají v lidské/LLM rubrice. Dokončit
   anonymní lidské hodnocení sporných párů; LLM recenze je doplněk (verzovaná).
5. **N4 — latence a retry:** měřit p50/p95 na produkčním promptu; krátký backoff
   pro 5xx; ošetřit `finish_reason=length`.
6. **Telemetrie (D54, JSON-first):** agregovat usage/latenci/validitu z oddělených,
   plně identifikovaných submission JSON běhů (P6). Nové SQLite jen po definici
   konkrétního reader/query kontraktu; produkční `analytics.db` zůstává oddělená.
7. **Srovnání reportů různých depth** s explicitním varováním nesrovnatelnosti;
   případně LLM komentář nad per-pozice deep-dive.
8. **N1a — sdílený `analysis_run_id`** (export vs report): stav neuzavřen; ověřit,
   zda je stále relevantní, a buď implementovat, nebo explicitně uzavřít.
9. **N5/N6:** české mapování patternů J/R/S/V; udržet review pack v synchronizaci
   se submissions.
10. **N7 — security (dědictí z 2026-12-21):** lokální ignored index obsahující
    starý API klíč rotovat/odstranit; klíče nikdy negenerovat do indexů a nikdy
    je netisknout. Provádět jen bezpečnou cestou (bez čtení hodnoty klíče).

## 4. Pravidla pro dalšího agenta

- UTF-8 obsah, ASCII názvy souborů, `$env:PYTHONIOENCODING='utf-8'` + `python -X utf8`.
- `data/` je gitignored — nikdy nestageovat. `.env` nečíst/necommitovat; API klíče
  nikdy nelogovat, netisknout, nevracet v API.
- Verzování: změna `scripts/bridge.py` ⇒ bump `VERSION`; změna `extension/**` ⇒ bump
  `extension/manifest.json`; oboje do `CHANGELOG.md`; gate
  `scripts/verify_bridge_version.py` před commitem.
- Při změně promptu/fact packu/validátoru spustit alespoň
  `tests/test_narrative_v2.py`, `tests/test_llm_pipeline_fix.py`, `tests/test_bridge.py`
  a `scripts/verify_docs_trimming.py`; změnu promptu vždy měřit na zlaté sadě.
- Produkční default (`base-v2` + `compact`, výchozí model) měnit jen po rozhodnutí
  autora a po měření na zlaté sadě.
- Push na remote pouze na explicitní vyžádání.
- Nový fakt o LLM narativu patří do `docs/05_LLM_NARRATIVE_COACHING.md` a
  `CHANGELOG.md`, ne do nových souborů; historie do `_ARCHIVE/`.
