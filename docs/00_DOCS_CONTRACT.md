# 00 Docs Contract — navigace a autorita dokumentace

**Datum:** 2026-12-21 | **Autor:** LLM agent (opencode), W3 trimmingu; aktualizace 2026-12-27 (D71 sync, P127/P128 gate, archivace 2026-12-23); 2026-12-29 (konsolidace roadmap: ROADMAP_HUMAN_CZ + ROADMAP_AGENT_LIVE, archivace 3 plánů) | **Status:** AKTIVNÍ
**Účel:** Jediný vstupní bod pro orientaci v dokumentaci. Definuje, který soubor je pro co zdroj pravdy, v jakém pořadí číst a co považovat za historii.

---

## 1. Read order (nová session)

1. `README.md` (root) — rychlý přehled, proč a jak, 19 toolů, CLI příklady.
2. `docs/ROADMAP_HUMAN_CZ.md` — **lidský přehled roadmapy**: kam a proč, pořadí kroků, čas a peníze, co se vědomě nedělá.
3. `docs/ROADMAP_AGENT_LIVE.md` — **živá operační specifikace pro LLM agenty**: závazný protokol, karty CP se statusy, gate prahy, anti-Goodhart, pravidla údržby a trimu. Jediný zdroj stavu úkolů.
4. `docs/SESSION_HANDOFF_2026-12-27.md` — **current state + jediný verzový snapshot** (P127/P128): kontrakty, příkazy, poslední ověření, otevřené položky, pravidla pro agenta.
5. `docs/COMPACT_JSON_FOR_LLM.md` — **runtime kontrakt** compact 3.0 + Appendix A (`game_full` 1.0). Číst vždy před prací s payloadem.
6. `docs/CLI_USAGE.md` — konkrétní volání 19 MCP toolů, PowerShell quoting, exit codes.
7. `docs/AUDIT_INTEGRATION_2026-11-13.md` — **závazná rozhodnutí D1–D71** (§16 = D42+; při rozhodování o změně kontraktu nebo plánu).
8. `docs/PATTERN_DISCOVERY_METHODOLOGY.md` — **závazná metodologie v1.8** (při práci s patterny).
9. `docs/01_EVIDENCE_DIGEST.md` — historická evidence, root causes a decision provenance. **Číst jen pro pochopení, proč věci jsou jak jsou** — nikdy jako aktuální kontrakt.
10. `docs/02_COACHING_EXEMPLARS.md` — reprezentativní výstupy a katalog nálezů.
11. `docs/HALUCINACE_ROOT_CAUSE_ANALYSIS.md` — historická antifabrikační root-cause analýza (kontext k DATA-FABRICATION-001).

Aktivní sada má 11 souborů (`ACTIVE` v `scripts/verify_docs_trimming.py`). Superseded datované handoffy (`SESSION_HANDOFF_2026-11-17.md`, `SESSION_HANDOFF_2026-12-21.md`, `SESSION_HANDOFF_2026-12-23.md`), archivované plány (dřívější aspirační roadmapa, plán prohlížečového rozšíření, plán LLM narativy), historický audit LLM narativu 2026-12-21 a `.session/` snapshoty jsou přesunuty do `_ARCHIVE/` (P4: kanon = poslední datum; obsah zůstává v git historii). Needitovat, jen číst jako historii.

`CHANGELOG.md` (root) = autoritativní historie releasů a rozhodnutí; `docs/SESSION_HANDOFF_2026-12-27.md` je jediný CURRENT STATE artefakt. Verze kontraktů se neopakují v jednotlivých docs, ale čtou z jeho snapshotu (P128 / GT-144).

---

## 2. Autorita (zdroj pravdy)

| Oblast | Kanonický zdroj | Poznámka |
|---|---|---|
| Current stav projektu + verze kontraktů | `SESSION_HANDOFF_2026-12-27.md` | Jediný „CURRENT STATE" artefakt a verzový snapshot (P127/P128); starší handoffy jsou v `_ARCHIVE/` |
| LLM narativní coaching (prompt, fact pack, validace, provider, chyby) | `SESSION_HANDOFF_2026-12-27.md` §0 + runtime kód (`services/narrative_v2.py`, `narrative_vector.py`, `deep_facts.py`, `narrative_claims.py`) | Verze a kontrakty viz current-state snapshot; archivovaný plán LLM narativy je v `_ARCHIVE/` |
| Roadmapa projektu (co a proč, pořadí, stav úkolů) | `ROADMAP_HUMAN_CZ.md` (člověk) + `ROADMAP_AGENT_LIVE.md` (agenti, jediný live status) | Kanonické roadmapy; rozhodnutí D42-D71 drží `AUDIT_INTEGRATION` §16; žádné runtime tvrzení |
| Bridge + MV3 extension | `scripts/bridge.py`, `extension/` + `SESSION_HANDOFF_2026-12-27.md` §0 | Runtime kód a snapshot; historický plán prohlížečového rozšíření je v `_ARCHIVE/` |
| Kontrakt compact 3.0 / game_full 1.0 | `COMPACT_JSON_FOR_LLM.md` + `schemas/` | `schemas/single_game_v2_compact_3.0.json`, `game_full_v1.0.json` (2.9/2.8/2.7/2.6 legacy read) |
| Kontrakt detailed 1.2 | `schemas/single_game_v1.2.json` | kód: `coaching_single_game.py` |
| Cross-game 1.4 | inline v `src/lichess_analyzer_mcp/kb/schemas.py` | žádný samostatný schema soubor |
| Depth policy | `src/lichess_analyzer_mcp/config/depth.py` | runtime; `DEPTH_POLICY.md` je v `_ARCHIVE/` |
| Engine identity | `config/engine_identity.json` | pin pro CI |
| Prompt text | `src/lichess_analyzer_mcp/services/prompt_builder.py` | `CHESS_COACHING_PROMPT_TEMPLATES.md` v archivu |
| Závazná rozhodnutí | `AUDIT_INTEGRATION_2026-11-13.md` | aktuální D1–D71 |
| Metodologie patternů | `PATTERN_DISCOVERY_METHODOLOGY.md` | v1.8 |
| Antifabrikace | `_github/AGENTS.md` §6 (DATA-FABRICATION-001) | deterministická data > narace |
| Root causes / měření (historická) | `01_EVIDENCE_DIGEST.md` | vždy s bannerem „dated evidence" |
| Coaching data | `data/reports/*.json`, `data/game_cache/` | gitignored, deterministická vrstva |

---

## 3. Pravidla

- **P1 — jeden zdroj pravdy.** Nový fakt patří do existujícího kanonického souboru, ne do nového. Kopie se nahrazuje odkazem.
- **P2 — procesní artefakty ven.** Deníky, per-iterační audity, handoffy a jednorázové plány patří do `_ARCHIVE/`, ne mezi aktivní docs. Test: „bude to smysluplné za 6 měsíců bez kontextu iterace?"
- **P3 — banner povinný.** Každé historické číslo v `01_EVIDENCE_DIGEST.md` má zdrojový anchor a označení „historické měření pro HEAD/verzi X, ne aktuální kontrakt".
- **P4 — dated snapshoty.** Nová generace ⇒ starší do `_ARCHIVE/`; kanon = poslední datum.
- **P5 — drift check.** Aktivní sada (11 souborů) musí sedět s fyzickými soubory v `docs/` a s `ACTIVE` v `scripts/verify_docs_trimming.py`. Změna → aktualizuj tento soubor, `ACTIVE` a relevantní priority v `SESSION_HANDOFF` §3. Roadmapy drží `ROADMAP_HUMAN_CZ.md` a `ROADMAP_AGENT_LIVE.md`; decisiony D42-D71 patří do `AUDIT_INTEGRATION` §16, ne do `EVIDENCE_DIGESTu`.
- **P127/P128 — current-state a verzový gate (GT-143/GT-144).** Jediný aktivní dated CURRENT STATE (`SESSION_HANDOFF_2026-12-27.md`), starší handoffy v `_ARCHIVE/` s `SUPERSEDED` bannerem; verze kontraktů se uvádějí na jednom autoritativním místě a `scripts/verify_docs_trimming.py` je porovnává s runtime kódem. Zelený strukturální gate nesmí maskovat stale navigaci.
- **P84–P89 — gate.** Žádné mazání bez echo-back (cesta + počet + souhlas); soft-delete přes `git mv`; po operaci integrity snapshot (count + bytes); selhání/lock = STOP bez nové autorizace.
- **ASCII názvy** `[A-Za-z0-9._-]` (GT-080); obsah UTF-8, bez emoji; `python -X utf8`, `$env:PYTHONIOENCODING='utf-8'`.
- **Verze v názvu souboru/seksi musí sedět s obsahem.** Zjištěné drift opraveny ve W1 (2.3→2.7, 2.1→2.7, D35 2.7→2.2, `eval_before_mover_cp` 2.7→2.6, U/V).
- **Verzování bridge/extension:** každá změna `scripts/bridge.py` vyžaduje bump `VERSION`, každá změna `extension/**` bump `version` v `extension/manifest.json`, obě s uvedením v `CHANGELOG.md`; gate `scripts/verify_bridge_version.py --base origin/main` (návod v `docs/SESSION_HANDOFF_2026-12-27.md` §4).

---

## 4. Archiv

`_ARCHIVE/` obsahuje 72+ souborů z trimmingu 2026-11-18 (původní `docs/`, `00_STRATEGIE/`, část `scripts/` a `schemas/`). Není to aktivní navigace; slouží výhradně jako git-historie a zdroj pro `01_EVIDENCE_DIGEST.md`. Odkazovat na něj lze jen jako na „původní znění před W3", nikoli jako na platný kontrakt.

Archivace provedena: checkpoint `6f2694d` → W1 `f6eaa98` → W2 `4eb9741` → W3 (tento commit).

Konsolidace 2026-12-29: do `_ARCHIVE/` byly přesunuty 3 historické dokumenty (dřívější aspirační roadmapa, plán prohlížečového rozšíření, plán LLM narativy) s bannerem `SUPERSEDED` na prvním řádku; živé roadmapy jsou `ROADMAP_HUMAN_CZ.md` (lidský přehled) a `ROADMAP_AGENT_LIVE.md` (operační specifikace pro agenty). Aktivní sada tím klesla na 11 souborů; rozhodnutí D42-D71 zůstávají v `AUDIT_INTEGRATION` §16.
