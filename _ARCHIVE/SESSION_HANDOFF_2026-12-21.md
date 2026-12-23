---
title: Session handoff — lichess-mcp-analyzer (2026-12-21)
status: SUPERSEDED (2026-12-23) — historický snapshot; ne Current State
repo: outpost2026/lichess-mcp-analyzer
branch: main
contracts: compact 2.9 | detailed 1.2 | cross-game 1.4 | game_full 1.0
bridge_version: 0.4.3
extension_version: 0.4.2
detector: DBCL-20261117-dev
last_audited_head: 0cea379
last_docs_audit: 2026-12-21
narrative_canon: docs/05_LLM_NARRATIVE_COACHING.md
---

> **SUPERSEDED (2026-12-23):** Tento soubor je historický datovaný snapshot 2026-12-21.
> Aktuální stav projektu je v `docs/SESSION_HANDOFF_2026-12-23.md` (LLM narativní
> maraton 2026-12-22: fact pack v0.2, gold-v2/v3, compact/deep pipeline, volba
> modelu/klíče, reanalýza na vyšší hloubku, per-pozice deep-dive, oprava
> `message is not defined`; bridge/extension 0.4.7). Needitovat jako current.
> Níže uvedené verze (bridge 0.4.3 / extension 0.4.2) a počty testů platí jen
> pro tento datovaný snapshot, nikoli pro aktuální kód.

# Session handoff — aktuální stav (2026-12-21)

Tento dokument je **vstupní bod pro novou session**. Nahrazuje `docs/SESSION_HANDOFF_2026-11-17.md`,
který zůstává jako historický datovaný snapshot (s bannerem SUPERSEDED). Stav kódu byl znovu
ověřen na HEAD `0cea379` dne 2026-12-21; níže uvedená providerová měření zůstávají historická
data z 2026-12-20, pokud není výslovně řečeno jinak.

> Novější stav (2026-12-22): bridge 0.4.3, 714 testů, narrative_vector v0.1,
> audit korpusu a obsahový hash v cache identity; viz `.session/2026-12-22_context.md`.

## 0. Rychlý start

```powershell
cd C:\Users\PC\Documents\Repozitar_Dev\_github\lichess-analyzer-mcp
$env:PYTHONIOENCODING='utf-8'
git status --porcelain
git rev-parse --short HEAD
git log --oneline -6

# gates (fast, bez real-engine)
.\.venv\Scripts\python.exe -X utf8 -m pytest -q
.\.venv\Scripts\python.exe -X utf8 -m ruff check src/ tests/
.\.venv\Scripts\python.exe -X utf8 scripts\verify_docs_trimming.py
.\.venv\Scripts\python.exe -X utf8 scripts\verify_bridge_version.py --base origin/main
```

Aktuální ověření po P0/P1 opravách, verzovacím bumpu, N1 cache identitě, N1b LLM
opt-inu a extension složkách reportů (2026-12-21, bridge **0.4.2**, extension
**0.4.2**): pytest **703 passed / 18 deselected**, Ruff PASS, mypy PASS (76 souborů),
`verify_docs_trimming.py` PASS, `verify_bridge_version.py` PASS. Engine testy
(`-m real_engine`), živý browser a živý LLM provider nebyly spuštěny. Historie auditu
HEAD `0cea379` (679 passed, mypy FAIL na `narrative_v2.py:354`) je v datovaném ledgeru
v `_ARCHIVE/`.

**Implementováno v P0/P1 iteraci (commit `9c7f38d`):**
- `narrative_v2.py`: PV popis `Motorová varianta z pozice před … (větev PV, ne odehraná pozice)`;
  oprava mypy chyby (`pattern_label`).
- `extension/report.js`: odstraněn kroužek z `piece_reads` na statické desce `fen_before`;
  čipy nesou označení `(PV)` a vysvětlení souřadnic větve.
- `scripts/bridge.py`: `refresh=1` obchází DB cache, report fallback i `generate_narrative`
  cache a vrací `source=generated, cache_hit=false` (chyba refresh = 503 bez stale fallbacku);
  `find_narrative` filtruje barvu i depth; timeline i narace přijímají `depth` (default 14)
  a timeline cache je klíčovaná `(game_id, depth)`; `llm`/`force`/`depth` strict JSON typy.
- `extension/background.js` + `report.js`: předávají depth z uložené historie do timeline
  i narace, takže obě používají stejný depth.
- Testy: `tests/test_bridge.py` (force refresh, refresh failure, color/depth fallback,
  depth cache, strict bool), `tests/test_narrative_v2.py` (PV formulace).
- Verzovací bump (commit `2e53615`): bridge `0.3.4` -> `0.4.0`, extension `0.3.0` -> `0.4.0`,
  nový gate `scripts/verify_bridge_version.py` + testy `tests/test_verify_bridge_version.py`
  a pravidlo v §6 (každá změna bridge/extension = bump verze + CHANGELOG).

**Implementováno v N1 iteraci (bridge `0.4.1`):**
- `narrative_v2.py`: verzovaný kontrakt (`NARRATIVE_CONTRACT_VERSION`/prompt/fact-pack/
  validator verze), `fact_pack_variant()` (`base`/`rich`) a `narrative_contract_identity()`
  (prompt hash, fact-pack variant/hash včetně zdrojového hashe, validator verze).
- `analytics_db.py`: aditivní sloupce `narratives` (`prompt_version`, `prompt_hash`,
  `fact_pack_version`, `fact_pack_variant`, `fact_pack_hash`, `validator_version`,
  `analysis_run_id`, `engine_policy`, `depth`, `cache_identity`), migrace starších DB,
  `narrative_identity_matches()` odmítne legacy/neúplné/nekonzistentní řádky.
- `bridge.py`: generátor ukládá identitu (analysis run, engine policy, depth, kontrakt);
  DB cache i report fallback se ověřují proti aktuálnímu kontraktu a deterministickému
  `run_id`; staré/odmítnuté se regenerují, `refresh=1` zůstává force refresh.
- `coaching_single_game.py`: detailed `llm.narrative_identity` je aditivní provenience.
- Testy: migrace, roundtrip identity, stale cache, variant switch, report fallback,
  uložení identity z generátoru (`699 passed / 18 deselected`).

**Implementováno v N1b iteraci (bridge `0.4.2`, extension `0.4.1`):**
- `bridge.py`: `GET /games/{id}/narrative` bez parametrů jen čte aktuální DB cache nebo
  report fallback; při miss vrací `200 status=not_generated, source=none, cache_hit=false,
  opt_in_required=true` a provider se nezavolá. Explicitní opt-in je `generate=1`
  (generuje jen při miss, platnou cache reuse) nebo `refresh=1` (force refresh).
- `extension/background.js` + `report.js` + `report.html`: narrative zpráva předává
  `generate=1`; otevření reportu načítá jen uloženou naraci. Při `not_generated` UI
  vysvětlí externí LLM volání a vyžádá klik na „Vygenerovat rozbor“; „Vygenerovat znovu“
  posílá `refresh=1`; export `.md` je skrytý, dokud narace neexistuje.
- Testy: cache miss bez opt-in nevolá generátor; `generate=1` generuje/reuse cache;
  stale DB řádek i legacy report se bez opt-in jen odmítnou (`700 passed / 18 deselected`).

**Implementováno v extension `0.4.2`:**
- `extension/downloads.js`: sdílený sanitizer relativní složky ve Stahování (bez `..`,
  absolutních cest a neplatných znaků; výchozí `chess`).
- `options.html/js`: volby `jsonDir` a `mdDir` v `chrome.storage.local`; `background.js`
  stahuje JSON reporty do `jsonDir`, `report.js` po načtení vždy automaticky uloží LLM
  rozbor `.md` do `mdDir` (`analyza_<id>_<barva>_d<hloubka>.md`, overwrite, identický
  obsah se neopakuje; „Uložit .md“ vynutí uložení) a cestu ukáže v meta řádku.
- Testy: `tests/test_extension_downloads.py` (sanitizer, syntaxe skriptů, zapojení).

## 1. Co je nového od 2026-11-19 (LLM narativní coaching)

Plný kánon, postmortem chyb a rešerše: **`docs/05_LLM_NARRATIVE_COACHING.md`**. Ve zkratce:

- **OpenCode Go provider** (`src/lichess_analyzer_mcp/services/llm_client.py`):
  `OPENCODE_API_KEY`, base URL `https://opencode.ai/inference/go/openai/v1`,
  hlavičky `x-opencode-session` + `User-Agent: lichess-analyzer-mcp/1.0`,
  `reasoning_effort: low`, logging `usage.opencode` (allowance/billing_source).
  Výchozí model `glm-5.3-flash`; `deepseek-v4.1-flash` je opt-in přes
  `OPENCODE_GO_MODEL` (v produkčním 25s budgetu nespolehlivý, 2/3 běhů prázdný).
- **Výběr providera:** explicitní `LLM_PROVIDER` vyhrává; bez něj OpenCode Go při
  `OPENCODE_API_KEY`, jinak keyless Pollinations. `_resolve_pinned_provider()`.
- **Fact pack v2** (`src/lichess_analyzer_mcp/services/narrative_v2.py`): bez `cp`
  boilerplate, explicitní `Výsledek pro hráče: VÝHRA/PROHRA/REMÍZA`, profil fází,
  `Chyby podle fází`, české barvy/motivy, pattern hypotézy B/C/T/U, `in_check_before`,
  volitelný `NARRATIVE_FACT_VARIANT=rich` (PV pokračování z `engine_lines`/`pv_played`).
- **Validace:** `validate_narrative_format` + `validate_specificity` + `validate_outcome_claim`;
  tvrdá porušení (empty, missing, truncated, forbidden, outcome mismatch, ungrounded move,
  too few refs, no if-then) blokují publikaci / spouští retry v rámci zbývajícího budgetu;
  soft (too_long, ungrounded_number, generic) vrací první odpověď a bridge ji propustí.
- **Bridge** (`scripts/bridge.py`): `generate_narrative` odmítne tvrdá porušení; `model`
  bere z `llm.attempts` nebo fallbackem z `cascade_log`; timeout 28 s pod MV3 limitem.
- **Kritický bug `FtWMkUWV`**: `0-1` za černého = výhra, původní narace tvrdila prohru
  a chyby dávala všechny do zahájení. Opraveno explicitním outcome v packu, prompt pravidlem 0,
  guardem `validate_outcome_claim()` a fázovou distribucí; uložená narace v `data/analytics.db`
  byla přepsána správnou verzí (1 290 znaků, `OpenCode Go / glm-5.3-flash`).
- **Varianty (historická měření, 3 partie, 2026-12-20):** `base` zůstává provizorní default a `rich` opt-in; A base GLM 3/3 validní (13,8–16,9 s); B rich GLM 3/3
  validní (15,9–17,9 s, SNR 0,85 vs 0,75 na `Wx4YWqTx`, ale 0,46 vs 0,75 na `8YrryOy0`);
  C base DeepSeek 1/3 (dvě 72–74 s prázdné). Tato SNR čísla nejsou claim-level evidence.

## 2. Stále platné kontrakty

- **Compact 2.9** (`schemas/single_game_v2_compact_2.9.json`) current; starší 2.6–2.8 frozen/read.
- **Detailed 1.2** (`schemas/single_game_v1.2.json`), **cross-game 1.4** inline v `kb/schemas.py`,
  **game_full 1.0** (`schemas/game_full_v1.0.json`). LLM narativní změny neměnily tato schémata.
- Detektor `DBCL-20261117-dev`; clock `%clk` data D23; Q4 experiment za flagem (D4 gate otevřen).
- `data/` je gitignored (cachovaná analýza, `analytics.db` včetně tabulky `narratives`).

## 3. Artifact index (aktivní docs)

| Soubor | Účel |
|---|---|
| `docs/00_DOCS_CONTRACT.md` | **Start** — read order, autorita, pravidla (P1–P5, P84–P89) |
| `docs/SESSION_HANDOFF_2026-12-21.md` | **Tento dokument** — current state (2026-12-21) |
| `docs/05_LLM_NARRATIVE_COACHING.md` | **Kánon LLM narativního coachingu** — co funguje, katalog chyb/omylů (E01–E16), deep-dive zdrojů, varianty, otevřené úkoly N1–N9 |
| `docs/SESSION_HANDOFF_2026-11-17.md` | Historický snapshot 2026-11-17 (SUPERSEDED banner); needitovat jako current |
| `CHANGELOG.md` | Historie releasů a rozhodnutí |
| `README.md` | Rychlý přehled, CLI, API klíče (CZ) |
| `docs/03_ASPIRATIONAL_ROADMAP.md` | Forward-looking záměry a decisiony D42–D53 |
| `docs/04_BROWSER_ADDON_PLAN.md` | Specifikace bridge + MV3 extension |
| `docs/COMPACT_JSON_FOR_LLM.md` | Runtime kontrakt compact 2.9 + Appendix A (`game_full` 1.0) |
| `docs/CLI_USAGE.md` | CLI a MCP tool volání |
| `docs/AUDIT_INTEGRATION_2026-11-13.md` | Závazná rozhodnutí D1–D48 (§16 i pozdější) |
| `docs/PATTERN_DISCOVERY_METHODOLOGY.md` | Metodologie patternů v1.7 |
| `docs/01_EVIDENCE_DIGEST.md` | Historická evidence, root causes, provenance |
| `docs/02_COACHING_EXEMPLARS.md` | Reprezentativní reporty + findings catalogue |
| `_ARCHIVE/` | Historické artefakty před trimmingem; není aktivní navigace |

Klíčový kód: `src/lichess_analyzer_mcp/services/llm_client.py` (OpenCode Go, kaskáda),
`src/lichess_analyzer_mcp/services/narrative_v2.py` (fact pack v2, validátory, kontrakt identita),
`src/lichess_analyzer_mcp/tools/coaching_single_game.py` (build_response, retry budget),
`scripts/bridge.py` (narrative endpoint, `generate=1`/`refresh=1` opt-in, timeout 28 s, cache), `scripts/analytics_db.py`
(narrative cache identita), `scripts/coach.py` (CLI vstup), `scripts/verify_docs_trimming.py` (docs gate).
Testy: `tests/test_narrative_v2.py`, `tests/test_llm_pipeline_fix.py`, `tests/test_bridge.py`,
`tests/test_prompt_d10.py`.

## 4. Otevřené smyčky a priority pro další session

Detail a acceptance kritéria jsou v `docs/05_LLM_NARRATIVE_COACHING.md` §7:

1. **P0 PV semantics + N1/N1b cache a opt-in (N1 i N1b hotovo):** formulace PV a overlay
   `piece_reads` jsou opravené; `refresh=1` je skutečný force refresh s testem; N1 cache
   identita (prompt/fact-pack/validator/analysis run/engine policy/depth) je implementovaná
   a stale řádky se odmítají; N1b odděluje čtení cache od generování (cache miss bez
   `generate=1`/`refresh=1` LLM nevolá, UI vyžádá klik „Vygenerovat rozbor“). Zbývá: plné
   oddělení `best_pv_before_move` vs `played_pv_after_move` v provenanci, případný replay
   PV větve a sdílený `analysis_run_id` mezi exportem a reportem (N1a).
   Detail a acceptance gates jsou v datovaném auditním ledgeru v `_ARCHIVE/`.
2. **N4 (P1) Latence a 5xx:** GLM 13,8–18,5 s je těsně pod 25s budgetem při retry; DeepSeek
   13–74 s; pozorován přechodný HTTP 503. Měřit p50/p95, přidat krátký backoff pro 5xx, zvážit
   asynchronní job/SSE pro delší reasoning.
3. **N2 (P1) Chyby soupeře:** `build_fact_pack_v2` umí `opponent_moves`, ale analýza obsahuje
   jen tahy hráče → nevyužité chyby soupeře chybí. Rozšířit analyzer a pak fact pack.
4. **N3 (P1) Sémantická validace:** validátor chytí tokeny/čísla/tahy/výsledek, ne fázovou
   záměnu či kauzalitu; inspirace FActScore/CoVe (atomická tvrzení, cílená oprava).
5. **Kalibrace:** `base` zůstává provizorní default a `rich` opt-in: dosavadní N=3 a
   `specificity_score` neprokazují claim-level převahu. `behavioral_confidence` nekalibrovat
   z asociace s výsledkem partie.
6. **N5 (P2):** doplnit české mapování patternů J/R/S/V (nyní jen B/C/T/U).
7. **N6 (P2):** zlatá sada her + lidská rubrika + verzované prompty + few-shot/teplota experiment.
8. **N7 (P1 security):** lokální ignored `index_lichess-analyzer-mcp.md` (2026-11-08) je stale
   a obsahuje starý API klíč — rotovat/odstranit; negenerovat klíče do indexů.

## 5. Aktuální auditní závěr (2026-12-21)

- Audit HEAD `0cea379` potvrdil: fallback narace nefiltruje barvu; export depth se nepřenáší
  do timeline/narrative CLI; otevření reportu může spustit LLM; narrative cache postrádá
  verzi/provenance; validátor kontroluje formát/tahy/čísla/výsledek jen částečně.
- Po implementaci: filtr barvy/depth a předávání depth jsou opraveny včetně testů; force
  refresh je uzavřený; N1 cache identity je uzavřená (verzovaný kontrakt + analysis run,
  legacy řádky se odmítají); N1b LLM opt-in je uzavřený (otevření reportu na cache miss
  jen vrátí `not_generated`, generování je explicitní `generate=1`/`refresh=1`); sémantická
  validace (N3) a sdílený `analysis_run_id` export/report (N1a) zůstávají otevřené.
- `piece_reads` dokumentace byla chybná: compact serializer vybírá až tři eligible flagy,
  každý s až dvěma reads; game_full pole je aditivní. Viz opravený runtime guide.
- Master `_github` working tree obsahuje mimo tento subrepo nesouvisející změny. Nedotýkat se
  jich, nestageovat je a necommitovat z master repa. V subrepo neprovádět commit, dokud
  nebude vyžádán/odsouhlasen další krok.

## 6. Pravidla pro dalšího agenta

- UTF-8 obsah, ASCII názvy souborů, `$env:PYTHONIOENCODING='utf-8'` a `python -X utf8`.
- `data/` je gitignored — nikdy nestageovat. `.env` nečíst/necommitovat (obsahuje klíče).
- Při změně promptu/fact packu/validátoru vždy spustit `tests/test_narrative_v2.py`,
  `tests/test_llm_pipeline_fix.py`, `tests/test_bridge.py` a minimálně jednu živou hru
  `coach.py --game-id ... --color ... --mode fast --format detailed` (nebo bridge cestu).
- Než přepneš výchozí model nebo variantu, změř latenci a validitu na produkčním promptu;
  HTTP 200 neznamená použitelný `content` (kontroluj `finish_reason`, prázdný obsah, reasoning).
- Nový fakt o LLM narrativu patří do `docs/05_LLM_NARRATIVE_COACHING.md`, ne do nového
  jednorázového dokumentu; historické snapshoty se značí bannerem SUPERSEDED.
- Při každé změně `scripts/bridge.py` bumpni `VERSION` v bridge; při každé změně
  `extension/**` bumpni `version` v `extension/manifest.json`; novou verzi uveď na
  začátku `CHANGELOG.md`. Před commitem spusť
  `.\.venv\Scripts\python.exe -X utf8 scripts\verify_bridge_version.py --base origin/main`
  (bez `--base` kontroluje necommitnuté změny proti `HEAD`). Bridge a extension mají
  nezávislé semver řady; feature změna = minor, oprava = patch. Gate musí být zelený.
- Změna aktivní sady docs vyžaduje aktualizaci `docs/00_DOCS_CONTRACT.md`,
  tohoto handoffu (§3) a `scripts/verify_docs_trimming.py`; po úpravě spusť gate.
- Destruktivní git operace a mazání jen podle `_github/AGENTS.md` (P84–P89); commit po zelených
  gates, push pouze na explicitní vyžádání.
