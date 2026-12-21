---
title: Session handoff — lichess-mcp-analyzer (2026-12-21)
status: CURRENT STATE / PŘEDÁVACÍ ARTIFACT
repo: outpost2026/lichess-mcp-analyzer
branch: main
contracts: compact 2.9 | detailed 1.2 | cross-game 1.4 | game_full 1.0
detector: DBCL-20261117-dev
last_code_commit_before_docs_audit: d36f288
last_docs_audit: 2026-12-21
narrative_canon: docs/05_LLM_NARRATIVE_COACHING.md
---

# Session handoff — aktuální stav (2026-12-21)

Tento dokument je **vstupní bod pro novou session**. Nahrazuje `docs/SESSION_HANDOFF_2026-11-17.md`,
který zůstává jako historický datovaný snapshot (s bannerem SUPERSEDED). Ověřená fakta níže jsou
stav po commitech `6e044bb` a `d36f288` + auditní dokumentaci 2026-12-21.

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
```

Poslední ověření (2026-12-21): pytest **672 passed / 18 deselected** (fast), ruff clean,
mypy green (0 errors / 76 souborů), `verify_docs_trimming.py` PASS (aktivní docs 13 souborů,
rozpočet navýšen na 320 kB). Engine testy (`-m real_engine`) nebyly v této auditní session
spouštěny.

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
- **Varianty (3 partie, 2026-12-20):** A base GLM 3/3 validní (13,8–16,9 s); B rich GLM 3/3
  validní (15,9–17,9 s, SNR 0,85 vs 0,75 na `Wx4YWqTx`, ale 0,46 vs 0,75 na `8YrryOy0`);
  C base DeepSeek 1/3 (dvě 72–74 s prázdné). Rozhodnutí base vs rich čeká na autora.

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
`src/lichess_analyzer_mcp/services/narrative_v2.py` (fact pack v2, validátory),
`src/lichess_analyzer_mcp/tools/coaching_single_game.py` (build_response, retry budget),
`scripts/bridge.py` (narrative endpoint, timeout 28 s, cache),
`scripts/coach.py` (CLI vstup), `scripts/verify_docs_trimming.py` (docs gate).
Testy: `tests/test_narrative_v2.py`, `tests/test_llm_pipeline_fix.py`, `tests/test_bridge.py`,
`tests/test_prompt_d10.py`.

## 4. Otevřené smyčky a priority pro další session

Detail a acceptance kritéria jsou v `docs/05_LLM_NARRATIVE_COACHING.md` §7:

1. **N1 (P0) Cache narací:** `narratives` nemá verzi promptu/fact packu/validátoru; po fixu se
   může vracet starý text. Zavést `prompt_version` / `fact_pack_variant` / hash a invalidaci či
   revalidaci při čtení; ověřit refresh endpointem.
2. **N4 (P1) Latence a 5xx:** GLM 13,8–18,5 s je těsně pod 25s budgetem při retry; DeepSeek
   13–74 s; pozorován přechodný HTTP 503. Měřit p50/p95, přidat krátký backoff pro 5xx, zvážit
   asynchronní job/SSE pro delší reasoning.
3. **N2 (P1) Chyby soupeře:** `build_fact_pack_v2` umí `opponent_moves`, ale analýza obsahuje
   jen tahy hráče → nevyužité chyby soupeře chybí. Rozšířit analyzer a pak fact pack.
4. **N3 (P1) Sémantická validace:** validátor chytí tokeny/čísla/tahy/výsledek, ne fázovou
   záměnu či kauzalitu; inspirace FActScore/CoVe (atomická tvrzení, cílená oprava).
5. **Autor rozhodne:** výchozí varianta `base` vs `rich` (`NARRATIVE_FACT_VARIANT=rich`),
   a zda DeepSeek zůstane jen opt-in.
6. **N5 (P2):** doplnit české mapování patternů J/R/S/V (nyní jen B/C/T/U).
7. **N6 (P2):** zlatá sada her + lidská rubrika + verzované prompty + few-shot/teplota experiment.
8. **N7 (P1 security):** lokální ignored `index_lichess-analyzer-mcp.md` (2026-11-08) je stale
   a obsahuje starý API klíč — rotovat/odstranit; negenerovat klíče do indexů.

## 5. Pravidla pro dalšího agenta

- UTF-8 obsah, ASCII názvy souborů, `$env:PYTHONIOENCODING='utf-8'` a `python -X utf8`.
- `data/` je gitignored — nikdy nestageovat. `.env` nečíst/necommitovat (obsahuje klíče).
- Při změně promptu/fact packu/validátoru vždy spustit `tests/test_narrative_v2.py`,
  `tests/test_llm_pipeline_fix.py`, `tests/test_bridge.py` a minimálně jednu živou hru
  `coach.py --game-id ... --color ... --mode fast --format detailed` (nebo bridge cestu).
- Než přepneš výchozí model nebo variantu, změř latenci a validitu na produkčním promptu;
  HTTP 200 neznamená použitelný `content` (kontroluj `finish_reason`, prázdný obsah, reasoning).
- Nový fakt o LLM narrativu patří do `docs/05_LLM_NARRATIVE_COACHING.md`, ne do nového
  jednorázového dokumentu; historické snapshoty se značí bannerem SUPERSEDED.
- Změna aktivní sady docs vyžaduje aktualizaci `docs/00_DOCS_CONTRACT.md`,
  tohoto handoffu (§3) a `scripts/verify_docs_trimming.py`; po úpravě spusť gate.
- Destruktivní git operace a mazání jen podle `_github/AGENTS.md` (P84–P89); commit po zelených
  gates, push pouze na explicitní vyžádání.
