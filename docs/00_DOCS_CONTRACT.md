# 00 Docs Contract — navigace a autorita dokumentace

**Datum:** 2026-12-21 | **Autor:** LLM agent (opencode), W3 trimmingu; aktualizace 2026-12-27 (D71 sync, P127/P128 gate, archivace 2026-12-23) | **Status:** AKTIVNÍ
**Účel:** Jediný vstupní bod pro orientaci v dokumentaci. Definuje, který soubor je pro co zdroj pravdy, v jakém pořadí číst a co považovat za historii.

---

## 1. Read order (nová session)

1. `README.md` (root) — rychlý přehled, proč a jak, 19 toolů, CLI příklady.
2. `docs/SESSION_HANDOFF_2026-12-27.md` — **current state + jediný verzový snapshot** (P127/P128): kontrakty, příkazy, poslední ověření, otevřené položky, pravidla pro agenta.
3. `docs/05_LLM_NARRATIVE_COACHING.md` — **kánon LLM narativního coachingu**: kontrakt a hranice, fact pack `narrative_fact_vector`, compact/deep pipeline, volba provideru/modelu a klíčů, cache identita, reanalýza na vyšší hloubku a per-pozice deep-dive. Číst před prací na promptu, fact packu, validátoru, providerovi nebo pozicové analýze.
4. `docs/03_ASPIRATIONAL_ROADMAP.md` — **forward-looking**: aspirační záměry, komparace původních roadmap, hranice a decisiony D42-D71. Číst před jakýmkoliv novým záměrem.
5. `docs/COMPACT_JSON_FOR_LLM.md` — **runtime kontrakt** compact 3.0 + Appendix A (`game_full` 1.0). Číst vždy před prací s payloadem.
6. `docs/CLI_USAGE.md` — konkrétní volání 19 MCP toolů, PowerShell quoting, exit codes.
7. `docs/AUDIT_INTEGRATION_2026-11-13.md` — **závazná rozhodnutí D1–D71** (§16 = D42+; při rozhodování o změně kontraktu nebo plánu).
8. `docs/PATTERN_DISCOVERY_METHODOLOGY.md` — **závazná metodologie v1.7** (při práci s patterny).
9. `docs/01_EVIDENCE_DIGEST.md` — historická evidence, root causes a decision provenance. **Číst jen pro pochopení, proč věci jsou jak jsou** — nikdy jako aktuální kontrakt.
10. `docs/02_COACHING_EXEMPLARS.md` — reprezentativní výstupy a katalog nálezů.
11. `docs/04_BROWSER_ADDON_PLAN.md` — **specifikace rozhraní**: bridge + MV3 extension, fáze 0–2, ověření a rešerše. Číst před prací na browser add-onu.
12. `docs/HALUCINACE_ROOT_CAUSE_ANALYSIS.md` — historická antifabrikační root-cause analýza (kontext k DATA-FABRICATION-001).
13. Superseded datované handoffy (`SESSION_HANDOFF_2026-11-17.md`, `SESSION_HANDOFF_2026-12-21.md`, `SESSION_HANDOFF_2026-12-23.md`) a `.session/` snapshoty jsou přesunuty do `_ARCHIVE/` (P4: kanon = poslední datum; obsah zůstává v git historii). Historický audit LLM narativu 2026-12-21 je rovněž v `_ARCHIVE/`. Needitovat, jen číst jako historii.

`CHANGELOG.md` (root) = autoritativní historie releasů a rozhodnutí; `docs/SESSION_HANDOFF_2026-12-27.md` je jediný CURRENT STATE artefakt. Verze kontraktů se neopakují v jednotlivých docs, ale čtou z jeho snapshotu (P128 / GT-144).

---

## 2. Autorita (zdroj pravdy)

| Oblast | Kanonický zdroj | Poznámka |
|---|---|---|
| Current stav projektu + verze kontraktů | `SESSION_HANDOFF_2026-12-27.md` | Jediný „CURRENT STATE" artefakt a verzový snapshot (P127/P128); starší handoffy jsou v `_ARCHIVE/` |
| LLM narativní coaching (prompt, fact pack, validace, provider, chyby) | `05_LLM_NARRATIVE_COACHING.md` | Kánon (fact pack, compact/deep, profily, reanalýza, deep-dive); verze viz current-state snapshot; runtime kontrakty nemění |
| Aspirační roadmapa / plánovací decisiony D42-D71 | `03_ASPIRATIONAL_ROADMAP.md` + `AUDIT_INTEGRATION` §16 / §16.1–§16.13 | Forward-looking záměry, komparace roadmap, hranice; žádné runtime tvrzení |
| Browser add-on (bridge + extension) | `04_BROWSER_ADDON_PLAN.md` | Specifikace rozhraní; nemění runtime kontrakt ani schéma |
| Kontrakt compact 3.0 / game_full 1.0 | `COMPACT_JSON_FOR_LLM.md` + `schemas/` | `schemas/single_game_v2_compact_3.0.json`, `game_full_v1.0.json` (2.9/2.8/2.7/2.6 legacy read) |
| Kontrakt detailed 1.2 | `schemas/single_game_v1.2.json` | kód: `coaching_single_game.py` |
| Cross-game 1.4 | inline v `src/lichess_analyzer_mcp/kb/schemas.py` | žádný samostatný schema soubor |
| Depth policy | `src/lichess_analyzer_mcp/config/depth.py` | runtime; `DEPTH_POLICY.md` je v `_ARCHIVE/` |
| Engine identity | `config/engine_identity.json` | pin pro CI |
| Prompt text | `src/lichess_analyzer_mcp/services/prompt_builder.py` | `CHESS_COACHING_PROMPT_TEMPLATES.md` v archivu |
| Závazná rozhodnutí | `AUDIT_INTEGRATION_2026-11-13.md` | aktuální D1–D71 |
| Metodologie patternů | `PATTERN_DISCOVERY_METHODOLOGY.md` | v1.7 |
| Antifabrikace | `_github/AGENTS.md` §6 (DATA-FABRICATION-001) | deterministická data > narace |
| Root causes / měření (historická) | `01_EVIDENCE_DIGEST.md` | vždy s bannerem „dated evidence" |
| Coaching data | `data/reports/*.json`, `data/game_cache/` | gitignored, deterministická vrstva |

---

## 3. Pravidla

- **P1 — jeden zdroj pravdy.** Nový fakt patří do existujícího kanonického souboru, ne do nového. Kopie se nahrazuje odkazem.
- **P2 — procesní artefakty ven.** Deníky, per-iterační audity, handoffy a jednorázové plány patří do `_ARCHIVE/`, ne mezi aktivní docs. Test: „bude to smysluplné za 6 měsíců bez kontextu iterace?"
- **P3 — banner povinný.** Každé historické číslo v `01_EVIDENCE_DIGEST.md` má zdrojový anchor a označení „historické měření pro HEAD/verzi X, ne aktuální kontrakt".
- **P4 — dated snapshoty.** Nová generace ⇒ starší do `_ARCHIVE/`; kanon = poslední datum.
- **P5 — drift check.** Seznam aktivních souborů výše musí sedět s `git ls-files docs`. Změna → aktualizuj tento soubor a relevantní priority v `SESSION_HANDOFF` §3. Aspirační soubor (`03_ASPIRATIONAL_ROADMAP.md`) je součástí aktivní sady; jeho decisiony patří do `AUDIT_INTEGRATION` §16, ne do `EVIDENCE_DIGESTu`.
- **P127/P128 — current-state a verzový gate (GT-143/GT-144).** Jediný aktivní dated CURRENT STATE (`SESSION_HANDOFF_2026-12-27.md`), starší handoffy v `_ARCHIVE/` s `SUPERSEDED` bannerem; verze kontraktů se uvádějí na jednom autoritativním místě a `scripts/verify_docs_trimming.py` je porovnává s runtime kódem. Zelený strukturální gate nesmí maskovat stale navigaci.
- **P84–P89 — gate.** Žádné mazání bez echo-back (cesta + počet + souhlas); soft-delete přes `git mv`; po operaci integrity snapshot (count + bytes); selhání/lock = STOP bez nové autorizace.
- **ASCII názvy** `[A-Za-z0-9._-]` (GT-080); obsah UTF-8, bez emoji; `python -X utf8`, `$env:PYTHONIOENCODING='utf-8'`.
- **Verze v názvu souboru/seksi musí sedět s obsahem.** Zjištěné drift opraveny ve W1 (2.3→2.7, 2.1→2.7, D35 2.7→2.2, `eval_before_mover_cp` 2.7→2.6, U/V).
- **Verzování bridge/extension:** každá změna `scripts/bridge.py` vyžaduje bump `VERSION`, každá změna `extension/**` bump `version` v `extension/manifest.json`, obě s uvedením v `CHANGELOG.md`; gate `scripts/verify_bridge_version.py --base origin/main` (návod v `docs/SESSION_HANDOFF_2026-12-27.md` §4).

---

## 4. Archiv

`_ARCHIVE/` obsahuje 72+ souborů z trimmingu 2026-11-18 (původní `docs/`, `00_STRATEGIE/`, část `scripts/` a `schemas/`). Není to aktivní navigace; slouží výhradně jako git-historie a zdroj pro `01_EVIDENCE_DIGEST.md`. Odkazovat na něj lze jen jako na „původní znění před W3", nikoli jako na platný kontrakt.

Archivace provedena: checkpoint `6f2694d` → W1 `f6eaa98` → W2 `4eb9741` → W3 (tento commit).

`docs/03_ASPIRATIONAL_ROADMAP.md` je **living forward-looking artefakt**, nikoli
deník ani jednorázový plán: drží decisiony D42-D54, hranice mezi tracky a review
triggery. Patří proto do aktivní sady (P2 test trvalosti).
