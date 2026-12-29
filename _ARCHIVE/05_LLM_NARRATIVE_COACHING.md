> SUPERSEDED: 2026-12-29 - konsolidace roadmap do ROADMAP_HUMAN_CZ.md a ROADMAP_AGENT_LIVE.md v docs/
# LLM narativní coaching — aktuální kánon

**Datum:** 2026-12-27 · **Status:** AKTIVNÍ kánon pro LLM narativní coaching (verze viz `SESSION_HANDOFF_2026-12-27.md` §0)  
**Rozsah:** single-game LLM narativ, volba modelu/hloubky a derived per-pozice analýza v lokalním bridge/extension.  
**Kontrakty:** `docs/COMPACT_JSON_FOR_LLM.md` (compact 3.0 / detailed 1.2) a `docs/00_DOCS_CONTRACT.md`; tato vrstva nemění jejich schémata.

Historický audit z 2026-12-21 (E01–E16, měření tří her, rešerše a staré rozhodovací tabulky) je přesunut do `_ARCHIVE`; slouží jako důkazní ledger, ne jako popis aktuálního provozu.

---

## 1. Kontrakt a hranice

- **Zdroj pravdy** je deterministický výsledek analýzy: `compact 3.0`, `detailed 1.2`, `game_full 1.0`. Narace ani per-pozice deep-dive nevytvářejí nový plnohodnotný report kontrakt.
- **Fact pack** je verzovaná derived projekce `narrative_fact_vector` **v0.4** (`src/lichess_analyzer_mcp/services/narrative_vector.py`; fact pack **3.4**, prompt **3.2**, validátor **3.0**, claim audit **0.3** dle `services/narrative_v2.py` / `narrative_claims.py`; snapshot viz `SESSION_HANDOFF_2026-12-27.md` §0):
  - výsledek hráče, zahájení, tempo, ukončení partie (`game.termination`; `time_forfeit` apod. se ve fact packu zmíní), ACPL / varování k ACPL + mate-aware `acpl_capped`/`accuracy_capped` (cap ±1000; raw ACPL zůstává);
  - profil fází (ACPL, tahy, chyby), `phases_capped` (`phase_profile.<fáze>.acpl_capped`) a fáze bez zaznamenané chyby; render použije capped ACPL, jen když se liší od raw;
  - taktické motivy D65 z `flagged_moves[].tactical_motifs` (role `executed`/`missed`/`allowed`, české věty s figurou, polem a cílem; `missed` = správné pokračování, `allowed` = jen engine varianta); staré `motif_type` se jako motiv nepresentuje;
  - `Tvoje tahy` (počty nejlepších/dobrých/nepřesností/chyb/hrubých chyb z `analysis.moves`) s `quality_share` z deterministického `quality` profilu;
  - `Soupeřovy tahy (odvozeno z okolních šancí)` — odvozený win-prob profil soupeře z `opponent_moves[]` (bez engine klasifikace soupeře; `best` se netvrdí);
  - zlomové tahy (win-prob před→po, fáze, klasifikace, best move, rank, PV, případně `prev_move`/`prev_move_label` předchozího soupeřova tahu), rozhodující tahy, případné piece reads, pattern hypotézy; technické štítky se renderují do přirozené češtiny (`otevřený sloupec`, `volný pěšec`, bez „bez matu i šachu“ defaultně). `prev_move_label` je číslovaný (např. `10... Qxe4`) a groundinguje citace předchozích tahů v claim auditu.
- `build_fact_pack_v2()` je jediný renderer faktů; LLM nikdy nedostává raw compact/detailed JSON. Produkční default fact packu je `base` (`NARRATIVE_FACT_VARIANT=rich` přidává PV; gold sada referenční vektory počítá s `include_pv=True`).
- **D68–D71 (0.8.1; prompt 3.2 / fact pack 3.4 / validátor 2.9 / blueprint 1.1):** async jobs, kanonická cache identita; kauzální storytelling bez negativních výčtů; sanitizovaný fact pack; validátor chytá `jargon` a `kontrola:`; editor gate jen na tvrdé chyby (`soft_warning_only`), editor nesmí přidat novou tvrdou chybu; `best_phase` z capped ACPL; epistemic disclaimer banned; `generic` jen bez anchoru; `output_diagnostics`; explicitní provider mimo soft negative cache; deep 150 s/bridge 180 s/editor 90 s; JSONL log selhání; D71 outcome gate, role motivů, česká notace, invalidace v2 narrative cache.
- **Výchozí narace:** krátký `compact` (jeden LLM call, limit 1 600 znaků, soft 1 480), `temperature=0.0`, `max_tokens=12000`.
- **Výchozí prompt:** produkční `base-v2` (`services/narrative_v2.py`). Prompt `gold-v3` (`services/narrative_gold.py`, facts v0.2) je experimentální kandidát; `gold-v1` a `gold-v2` zůstávají verzované pro reprodukci.
- **Validace:** `validate_narrative_format` + `validate_specificity` + `validate_outcome_claim`; navíc `narrative_quality_violations` (boilerplate/terminologie/self-logging fráze jako `materiál na horizontu`, `bez matu i šachu`, `otevřený soubor`, `zapiš`, `poznamenej`, `po hře spočítej`). Tvrdá porušení blokuje bridge, soft porušení (`too_long`, `ungrounded_number:*`, `generic:*`) propouští s warningem. Jediná publikační predicate `narrative_publication()` / `narrative_is_publishable()` (`narrative_v2.py`) platí pro explicitní generování, DB cache, report-file fallback, UI i export: `format_valid=false` s hard violations není publikovatelné (zůstává diagnostika), soft-only warningy projdou. Při neznámém výsledku (`result='*'`) `validate_outcome_claim` blokuje tvrzení o výhře/prohře/remíze (`outcome_unknown:result_not_known`), hmotná tvrzení („vyhrál jsi věž“) zůstávají. Claim-level audit `services/narrative_claims.py` (0.3) je deterministická vrstva: v deep pipeline (`run_narrative_pipeline(..., vector=...)`) audituje draft i finále, kritické skupiny (outcome včetně `unverifiable`, moves, numbers, phases, motifs) jdou do tvrdého kontraktu = retry a bridge blokace (`claim_*` tokeny); role-aware motif audit (`executed`/`missed`/`allowed` + hrozba≠hotový zisk) je `motif_role` / `motif_threat`; renderované procento z `quality_share` je groundované. `llm.narrative_pipeline.claim_audit` nese summary přijatého běhu, `claim_audit_attempts` všech pokusů; `editor_skipped` říká, zda čistý draft přeskočil editor. `llm.narrative_pipeline.validation_profile` je `compact_textual` (compact, bez claim auditu) vs `deep_claim_audited` (deep s claim auditem) — UI ho zobrazuje v meta řádku.
- **Cache identita (P58 / GT-139):** deep narrative identita nese `deep_facts_hash` = hash přesného deep-fact snapshotu (PV/snapshot flagged tahů + historie z `analytics.db` dle profilu `hist=1/0` + `NARRATIVE_DEEP_FACT_VERSION`), v DB sloupci `input_facts_hash`; bridge ho při lookupu přepočte z aktuálního reportu a aktuální historie (`services/deep_history.py`). Změna historie, deep PV/snapshotu nebo `deep_facts.py` (je v `_contract_source_hash`) = cache miss. Compact dál porovnává hash reportového vektoru.
- **Fáze:** kanonický `phase_method` / `summary.phases` / detektory zůstávají `ply_segment` (cache a ACPL beze změny). Druhý čitelný pohled je `flags[].board_phase` (materiál + dámy + prvních 10 tahů) a v detailed `analysis.board_phase_stats`; report upozorní, když se `board_phase` liší od řezu `ply_segment`.
- **Bezpečnost:** klíče providerů nejsou v prohlížeči, promptech, reportech ani logech. Extension posílá klíč jednou lokálnímu bridge; bridge jej ukládá do lokálního ignored souboru v `data/` (práva 0600, API jej nikdy nevrací) a subprocessu je předává jen přes env. Klíče v `.env` jsou čteny pouze v Python procesu a mají přednost.

---

## 2. Architektura a tok dat (stav 2026-12-27, D71 + audit-fix)

Bridge **0.9.0**, extension **0.9.0** (verze viz `SESSION_HANDOFF_2026-12-27.md` §0).

```
html report (extension/report.html + report.js)
  |-- timeline / engine data: GET /games/{id}/timeline?color=&depth=
  |-- narace (D68: compact i deep pres async jobs):
  |     compact: POST /jobs {kind:narrative, ...} -> GET /jobs/{id} (budget 95 s, frontend poll 240 s)
  |     deep:    POST /jobs {kind:narrative, ...} -> GET /jobs/{id} (budget 150 s, bridge 180 s)
  |     UI přímo v sekci Trenérský rozbor: depth (compact|deep), profile, editor profile
  |-- přepočet hry: POST /jobs {kind:analysis, depth:16|18|20, force:true}
  |-- jedna pozice: POST /jobs {kind:position, fen, depth:20|22|24, multipv:3}
  v
scripts/bridge.py
  |-- /llm/status, /llm/config  (profily, hloubka, uložení/mazání klíče; redacted)
  |-- generate_narrative() -> subprocess scripts/coach.py --format detailed
  |-- run_pipeline() -> scripts/coach_single.py (depth >= 16 používá --mode deep)
  |-- run_position() -> scripts/analyze_position.py (fresh Stockfish proces)
  v
services/narrative_pipeline.py
  |-- compact: jeden call
  |-- deep: draft (provider/model) -> claim+quality gate -> clean draft vrací bez editoru
  |         nebo draft -> faktický editor (provider/model)
  v
services/coaching_base.safe_llm_call -> services/llm_client.py
  |-- OpenRouter (výchozí při OPENROUTER_API_KEY; openai/gpt-6-luna)
  |-- OpenCode Go (fallback / profil glm-5.3-flash, deepseek-v4.1-flash)
  |-- OpenCode Zen (free big-pickle; sdílí OPENCODE_API_KEY s OpenCode Go)
  |-- explicitní profily: default, luna, haiku, glm, deepseek, big_pickle,
      sonnet, mimo, mistral, custom (provider + model)
  |-- OpenRouter overflow (ext 0.8.6, katalog services/narrative_profiles.py, mimo
      _contract_source_hash): glm_or, glm_free, gemini_flash, gemini_lite,
      qwen_flash, kimi_flash, mistral_flash, grok (katalog 2026-12-27, bez live smoke)
```

### Cache identita narace

`narratives` v `data/analytics.db` obsahuje `contract`, `prompt_version`, `prompt_hash`, `fact_pack_version`, `fact_pack_variant`, `fact_pack_hash`, `validator_version`, `analysis_run_id`, `engine_policy`, `depth`, `input_facts_hash`, **`narrative_depth`**, **`narrative_profile`** a `cache_identity`. Starší řádky bez nových sloupců jsou záměrně stale; přepnutí modelu/hloubky nevrátí starou naraci. `generate=1` je explicitní opt-in při cache miss; `refresh=1` force regenerace.

### Testovací a lidská vrstva

- `scripts/build_narrative_gold_set.py`: schválená zlatá sada 16 partií (stejný výběr při rebuild z facts02; bez předčasně ukončených partií).
- `scripts/prepare_gold_narratives.py`: příprava requestů a resumable generace submission JSON (ukládá `usage`, `latency_s`, `pipeline_depth`). Resume ověřuje celou **run identity** (D54: prompt hash, char limit, gold verzi, hloubku, draft/editor selection, commit runneru → `run_id` v payloadu i v každém záznamu; legacy záznamy jen při shodě provider/model). Fact-pack identita je per-request (`reference_vector_hash`). Výchozí výstupní soubor rozlišuje prompt variantu, hloubku i profily (`narrative_gold_submissions{variant}_{depth}_{draft}[_ed{editor}].json`), takže různé konfigurace nesdílejí jeden soubor.
- `scripts/evaluate_narrative_gold.py`: deterministické validátory + claim audit + prázdná lidská rubrika; z `reference_vector.deep_fact_version` automaticky přepne na deep kontrakt (5 nadpisů, `## Plán na další hry`, min 3 tahy) a nese `contract_depth`/`fact_version`.
- `scripts/narrative_telemetry.py` (N8): JSON-first agregace submission JSON + evaluation reportů (latence a stage p50/p95/max, tokeny/cena, gate, claim totals, critical counts, verze faktů); read-only, bez zápisu do `analytics.db`.
- `scripts/render_narrative_review_pack.py` → `samples/narrative_review_gold.md`: commitovaný lidský pack **plných textů** 16 partií × 6 variant (base-v2/glm, gold-v1/glm, gold-v1/luna, gold-v2/luna, gold-v3/luna, gold-v1/haiku) s fact packem, gate a LLM recenzemi. Pro jednu partii: `--fixture gold-02`.
- Slepá LLM recenze: `scripts` mimo produkční kontrakt; lokální runnery v ignored `data/` (baseline, DeepSeek). Lidská rubrika zůstává pending.
- **Lidský komentář (S-vrstva, 2026-12-28):** `human_notes_v1` (volné poznámky hráče ukotvené k ply + server-side engine snapshot) → `human_review_v1` (`scripts/human_review.py`, deterministický join + validace tahů, volitelný `--llm` s validátorem citací a kódovníku). Není součástí narrative fact packu, promptu ani kontraktu v2; LLM kódování je jen offline (viz `PATTERN_DISCOVERY_METHODOLOGY.md` §1.1.2, §5.6).

---

## 3. Aktuální výsledky a rozhodnutí

### Modely a providery

- OpenRouter `openai/gpt-6-luna` je výchozí (14/16 gate na `gold-v1`, 0 unsupported, Ø 14,8 s, Ø $0,00109/narace při původním probe).
- `anthropic/claude-haiku-5.5` je opt-in: 14/16 gate na `gold-v1`, 2 vymyšlené tahy, Ø 12,4 s, Ø $0,00151.
- OpenCode Go `glm-5.3-flash` zůstává fallback; reasoning modely (`deepseek-v4.1-flash*`, `qwen3.8-flash`, `glm-5.3-flash` přes OpenRouter) v probe spálily `max_tokens` na reasoning a nejsou výchozí.
- **Kandidátní profily (0.6.0, smoke 2026-12-25 na hře 27MInwwc):** přidán OpenCode Go `deepseek-v4.1-flash` (1214; 712 znaků, 22,7 s, valid), OpenCode Zen `big-pickle` (free endpoint `https://opencode.ai/inference/openai/v1`; katalog 200, aktuální klíč dostal 429 `FreeUsageLimitError`), OpenRouter `anthropic/claude-sonnet-5.6` (11,1 s, valid), `xiaomi/mimo-v2.6-flash` (11,3 s) a `mistralai/mistral-large-2512` (6,0 s). OpenRouter `deepseek/deepseek-v4.1-flash-1214` je v katalogu, ale při 5000 `max_tokens` je trasa závislá na providerovi (část tras spálí celý rozpočet reasoningem) — přidán je proto jen OpenCode Go endpoint; `z-ai/glm-5.4`, `google/gemini-4-neon`, `qwen3.8-max`, `minimax-m4`, `mistral-large-4-0` a `kimi-k3.1-pro` vypadly z přidání (reasoning vyčerpal 5000 tokenů nebo latence > 60 s).
- Dnešní UI ukládá volby do bridge, ne do `chrome.storage.local`; v HTML reportu jsou volby per-request (model/hloubka/editor se nemusí shodovat s globálním nastavením).

### Sémantická evidence (2026-12-22)

- **Luna v `compact` je vysoce faktická, ale low-SNR:** v gold-v3 232 vět, 19 meta-hedge vět, 0 critical, ale většina textu přeříkává HTML křivku/seznam chyb nebo konstatuje mezeru; skutečně přenositelných heuristik je odhadem jen 4–5/16. Je užitečná jako bezpečná čitelná vrstva, ne jako plná náhrada kouče.
- **GLM `base-v2` je sémanticky bohatší, ale platí to nepodloženou kauzalitou:** starší slepá recenze ukazovala 7/16 (baseline) až 15/16 (DeepSeek) critical textů. Vyšší vnímaný SNR není totéž jako grounded SNR.
- **`gold-v2` + facts v0.2 (Luna):** gate 15/16, 145 supported / 0 unsupported, Ø 764 znaků; slepá recenze proti `gold-v1` Luna: critical 0/16 vs 2/16, Ø 4,58 vs 4,46; coaching_value 3,75 vs 3,88.
- **`gold-v3` + facts v0.2 (Luna):** gate **16/16**, 201 supported / 0 unsupported, Ø 767 znaků, Ø $0,001325, Ø 15,9 s; kritická zátěž 0/16.
- **Deep = GLM draft → Luna editor (gold-v3, facts02):** gate **16/16**, 343 supported / 0 unsupported, Ø 894 znaků, Ø latence 24,3 s; slepá recenze DeepSeek proti `gold-v3` Luna compact: Ø 4,68 vs 4,66, **coaching_value 4,38 vs 3,94**, evidence 4,94 vs 4,88, critical 0/16 vs 0/16, páry 5/6/5. Je to nejlepší dnes měřený kompromis kvalita/grounding, ale dražší (2 volání) a pomalejší.
- Izolovaný pozitivní facts v0.2 (bez změny promptu) byl neutrální (Ø 4,62 vs 4,65; coaching_value 3,75 vs 3,69), takže samotná čísla nestačí — rozhoduje struktura promptu a schopnost modelu dodat přenositelný význam.
- Aktuální stav (D71 + [AUDIT-FIX] 2026-12-27): produkční default zůstává `base-v2` + `compact`; `gold-v3` a `deep` jsou experimentální/opt-in. Testy **1024 passed / 18 deselected**, mypy PASS (89 souborů), bridge/extension **0.8.2**, validátor 3.0 / claim audit 0.3; D71 live 6/6 OK (D72 audit-fix je statický gate + testy, bez nového live LLM běhu).

### Reanalýza a per-pozice deep-dive

- **Celoherní reanalýza na vyšším depth:** v HTML je akce „Přepočítat hru“ (d16/d18/d20) přes async `/jobs` s `force:true`, `llm:false`; výsledkem je nový report (původní JSON zůstává), `depth >= 16` běží v `--mode deep`. Bezpečný reuse starší engine cache mezi depth není: cache je vázaná na `(game_id,color,depth,nodes)`, `strict_depth=True` a `clear_hash()` chrání top-level determinismus; čísla různých depth nejsou srovnatelná.
- **Per-pozice deep-dive:** tlačítko „Prozkoumat pozici hlouběji“ u vybraného tahu (d20/d22/d24, MultiPV 3) posílá `kind=position` do `/jobs`; Stockfish běží v čerstvém procesu (`scripts/analyze_position.py`) a výsledek se zobrazí jako **derived anotace** se stranou na tahu a hodnocením z její perspektivy. Nemění ACPL, klasifikaci ani game cache. Výsledky jsou v `position_analysis` v0.1.

---

## 4. Otevřené problémy a priority

| ID | Oblast | Stav / další krok |
|---|---|---|
| P1 | Soupeřova data (N2) | **Vyřešeno 2026-12-24:** `GameAnalysis.opponent_moves` + `_derive_opponent_moves()` odvozují swing soupeřova tahu z přilehlých měřených win_prob hráče (bez nových engine callů, `source=derived_adjacent_player_evals`); `build_response` je předává do `build_narrative_vector_v2` -> fact pack `Soupeřovy chyby, které hráč nevyužil`. |
| P2 | Sémantická validace (N3) | Deterministický claim audit existuje, ale fázovou záměnu, kauzalitu a „engine worship“ zachytí jen lidská/LLM rubrika. Zvážit atomický support audit pro vybraná tvrzení. |
| P3 | Další růst SNR | Další hodnota není v dalším opisování čísel; potřebuje deterministická fakta o klíčové pozici (co hrozilo, co nejlepší tah řeší, dostupná braní/šachy) nebo řízeně označenou obecnou šachovou zásadu. |
| P4 | Editor model u deep | **Hotovo 2026-12-25:** bakeoff GLM→Haiku vs GLM→Luna na 16 gold hrách s deep fakty; doporučen **Luna** (16/16 gate, 0 unsupported, Ø 28,5 s, Ø $0.002209), Haiku 15/16 a 2× editor truncation fallback. |
| P5 | Latence a retry (N4) | **Částečně 2026-12-24:** `latency_s` v token logu + `latency_summary` (p50/p95/max), jeden krátký 5xx backoff/retry (LLM_RETRY_BACKOFF_S), `finish_reason=length` se odmítne jako truncated. Live smoke OpenRouter 10.535 s (`finish_reason=stop`); delší p50/p95 sběr z produkčních běhů zbývá. |
| P6 | Telemetrie (N8) | **Hotovo 2026-12-25:** `scripts/narrative_telemetry.py` agreguje submission JSON + evaluation reporty (latence/stage p50/p95, usage/cena, gate, claims, verze) bez zápisu do `analytics.db`; archivní SQLite jen po konkrétním reader/query kontraktu. |
| P7 | Reanalýza a srovnávání | Celoherní reanalýza a per-pozice deep-dive fungují; reanalysis UI už varuje, že nový engine běh na jiné hloubce není srovnatelný s původním reportem. Zbývá případné srovnání dvou reportů různých depth s explicitním varováním nesrovnatelnosti (release backlog). |
| P8 | Dokumentační kázeň | Historie je v `_ARCHIVE`, tento kánon držet stručný; při změně kontaktu/fact packu/validátoru aktualizovat `CHANGELOG.md`, `README.md` a tento soubor. |
| P9 | Testovací data | Zlatá sada a review pack existují; dokončit lidskou rubriku na sporných párech (anonymizace, náhodné prořazení) a udržet review pack v synchronizaci s aktuálními submissions. LLM recenze nenahrazuje lidské skóre. |
| P10 | Identita experimentu (D54) | **Hotovo 2026-12-23:** resume identita v `prepare_gold_narratives.py` zahrnuje prompt hash, char limit, hloubku, draft/editor selection (`run_id` v payloadu i záznamu); výstupy odděleny podle konfigurace. Zbývá lidská rubrika a bakeoff GLM→Haiku vs GLM→Luna. |
| P11 | Handoff v3 (D60-D63) | **Hotovo 2026-12-25:** `board_phase` queenless endgame jen při materiálu ≤ 10/24; Gambit Repertoire KB 1.0 (`config/gambit_repertoire.json`, `services/gambit_matcher.py`, book suppression + `game.repertoire_match` / `repertoire_book_moves` audit + KB kontext ve fact packu); `services/comeback.py` + aditivní `comeback_turning_points`; deep-only `recover_missing_played_pv` s `pv_played_basis=after_move_probe`. Zamítnuté breaking části v3.1 (mazání `fen_before`/`confidence_dims`/`detector_version`, `key_good_moves`, veřejný `deep_fact_pack 1.0`, změna `summary.phases` proti D41) neimplementovány. |

### 4.1 Doporučení hloubky a single-user historie (2026-12-25)

- **Historie = implicitní single-user historie.** Lichess anonymní režim nedává username; `analytics.db` je perspektiva jednoho lokálního hráče proti poolu soupeřů. Žádný username sloupec se nedoplňuje. `player_history()` v `scripts/analytics_db.py` je read-only: vyloučí aktuální hru, počítá `DISTINCT game_id`, filtruje stejnou `detector_version`, minimum N=3 předchozí hry a vylučuje legacy hry uložené ve dvou barvách (ambiguous perspective).
- **`recommend_deep` je pouze poradní.** `services/deep_recommendation.py` kombinuje signály partie (`moves_analyzed >= 20`, numerický `max(wp_loss) >= 0.18`, `decisive`, `momentum` s `mate_missed > 0`) a historie (opakovaný pattern stejného detektoru v >= 3 předchozích hrách, aktuální `sev` high/critical; hypotéza, ne pravděpodobnost). Není součástí compact 3.0; bridge endpoint `GET /games/{id}/deep-recommendation` vrací `recommended`, `reasons`, `game_signals`, `history_signals`, `disclaimer`.
- **UI volba:** extension 0.5.0 zobrazí badge s důvody, checkbox „Zohlednit historii hráče“ (výchozí zapnuto, lze vypnout) a ponechá `compact/deep` na uživateli. Doporučení nikdy nespustí LLM; deep generování je vždy explicitní akce. Od 0.6.0 se LLM rozbor **neukládá automaticky** do `mdDir`; stažení `.md` spustí až tlačítko „Uložit .md“. Od 0.6.1 nese každý attempt/stage `cost_usd` a celkové `llm.cost_usd`; OpenRouter používá skutečný `usage.cost`, OpenCode Go `opencode.list_cost` (allowance zvlášť), cena se ukládá do `narratives.cost_usd` a zobrazí v meta řádku rozboru. Čerstvé CSV OpenRouter aktivity se sanitizuje přes `scripts/import_openrouter_costs.py` do `data/llm_cost_summary.json` (bez identit/geo/klíčů).
- **Deep blueprint 1.0 bakeoff (2026-12-25, 16 gold her s deep fakty, historie 16/16):** GLM→**Luna** gate **16/16**, 887 supported / 0 unsupported, Ø 2416 znaků, Ø 28,5 s, Ø $0.002209. GLM→**Haiku 5.5** první běh 14/16 (2× editor `finish_reason=length` → fallback na draft; gold-15 rerun prošel, gold-08 znovu truncated), po opravě falešných materiálových čísel 15/16 (fail jen draft gold-08 s dopočítaným `30`). **Doporučený deep editor: Luna**; Haiku zůstává volitelný. Čísla: `data/narrative_telemetry_p4.json` (lokální, ignored).
- **Deep blueprint 1.1 (P4b, upraveno D70):** opt-in `deep` není přepis compactu: 5 sekcí (`DEEP_HEADINGS`), limit 3200 znaků (soft 3000), vlastní draft/editor prompt a validátory (`validate_narrative_format`, `validate_specificity` s `habit_heading="## Plán na další hry"`, `min_move_refs=3`). Pravidla: tykání, varianty jako možná pokračování, motivy D65 z faktů, historie jen krátce, plán = obecný návyk „Když …, tak …“ + „Cvičení (10 minut)“ bez administrativních zápisů. Editor se volá jen při tvrdé chybě draftu (cap 90 s); čistý draft vrací `editor_skipped=true`, `editor_skip_reason`, `editor_gate_violations`. `blueprint_version="1.1"`; `_contract_source_hash` zahrnuje pipeline/validator/vector/claims. Compact 3.0 beze změny.
- **Deep plán:** opt-in deep je rozšířením interního `narrative_fact_vector` (PV horizont, poziční snapshot, historická fakta, D65 taktické motivy), ne novým veřejným JSON kontraktem; `deep_fact_version=1.1` vstupuje do cache identity, deep cache klíč nese `|hist=1/0`. Historická fakta jsou jen agregáty (`prior_games`, dominantní fáze, stejný detektor) a vždy hypotéza; checkbox „Zohlednit historii hráče“ je proplutý až do CLI (`--no-narrative-history`). D65 Tier-A `tactical_motifs` jsou mapované do faktů (role executed/missed/allowed); Tier B/C, R2/R3 a české labely `MOTIF_CS` zůstávají gated. Podrobnosti a fáze P3-P5: `03_ASPIRATIONAL_ROADMAP.md` §9 a `AUDIT_INTEGRATION_2026-11-13.md` §16.6/§16.9/§16.10.
- **D64 Kalibrovaná přesnost (2026-12-25, 0.8.0):** `internal_cp_linear` (`mean(max(0,100-0.15*cp_loss))`) je jako publishovaná `accuracy`/`acc` nahrazen `lichess_winprob_exp` (Lichess Win% logistic s clamp ±1000 cp + exp accuracy formule + `(volatility-weighted mean + harmonic mean)/2`, `services/accuracy.py`); `mzIxzQ0q` 94,5 → 87,5 %. Staré cache s `internal_cp_linear` se při načtení přepočítají z uložených evalů bez engine callu; `accuracy_capped` používá stejnou kalibraci. Přesnost už není dominantní číslo: UI karta (0.8.0) staví primárně **kvalitu tahů** `(best+good)/total` (mz: 70,8 %) a přesnost dává do meta řádku s tooltipem podle `acc_method`; deterministický report přidá „Kvalitní tahy hráče“ a při `decisive` flagu bez cp-blunderu hlásí „Rozhodující chyba“ místo „Žádný blunder/Bez blunderů“; Insight Cards nesou label „Accuracy (Lichess-style)“.
- **Handoff v3 / D60-D63 (2026-12-25):** `board_phase` queenless endgame jen při materiálu ≤ 10/24 (~26 standardních bodů; `MnCDwxUK` už není 30 tahů „endgame“); **Gambit Repertoire KB 1.0** (`config/gambit_repertoire.json` + `services/gambit_matcher.py`, 11 gambitů, UCI prefix + ECO fallback ≤ 6 půltahů): book `gambit_ply` se vyřadí z aktivních flagů/ACPL/quality/patterns a nese `compact.game.repertoire_match` (lean) + `detailed.repertoire_match`/`repertoire_book_moves` (audit); **`comeback_turning_points`** (max 2) se přidá jen při rozporu výsledku s post-blunder stavem (primární blunder winning→losing, top pozitivní skoky hráče včetně derived opponent errors); **deep-only `pv_played` probe** (`recover_missing_played_pv`, max 3 sondy, 5 půltahů, basis `after_move_probe`, nepersistuje se) pro mistake/blunder mimo top-3 MultiPV. Odmítnuto: compact v3.1 přejmenování/mazání (`fen_before`, `detector_version`, `confidence_dims`), `key_good_moves`, veřejný `deep_fact_pack 1.0`, `deep_etl_enricher.py` (duplikace) a změna `summary.phases` proti D41. Lokální ověření: `5yLwkQat` 2.f4 pryč z flagů (ACPL 21.0, accuracy 96.8 %), `iSxFtWzS` comeback 36... Ng6 (+34.8 p.b.) a 34... Ne5 (+15.6 p.b.) po 25. Bxd6, `MnCDwxUK` board_phase_stats opening 10 / middlegame 24 / endgame 0.

---

## 5. Co neopakovat (z historického ledgeru)

- Nedávat modelu zakázaná data: `cp` tokeny se z fact packu odstraňují, ne jen zakazují promptem.
- Nezaměňovat HTTP 200 za validní odpověď: kontrolovat obsah, `finish_reason`, reasoning tokeny.
- Validátor je součást promptu; každou změnu promptu testovat na skutečném fact packu a zlaté sadě.
- Cache identity musí obsahovat vše, co mění výstup (model/hloubka jsou nově součástí); jinak uživatel vidí starou naraci.
- Více faktů automaticky neznamená lepší coaching: měřit grounded přesnost, délku, coaching_value a cenu odděleně.

**Příští review trigger:** změna promptu/fact packu/validátoru, přechod experimentálního promptu do produkce, změna výchozího modelu nebo přidání nového typu pozicové analýzy.

## D71 (prompt 3.2 / fact pack 3.4 / validátor 2.9)

- Motivy mají roli (tvůj/správný tah/odpověď soupeře), hrozba ≠ zisk, max 6 řádků; editor jen bez nové tvrdé chyby.
- Opraven outcome gate v přirozeném slovosledu, tokeny odmítané validátorem ve fact packu a česká notace figur; veškeré v2 narrative cache řádky invalidovány verzním bumpem.
- Live 3 hry × compact/deep: 6/6 OK, `format_valid: true`, `claim_violations: []`, deep `editor_skipped: true` 3/3, Ø wall 45,3 s; gold `data/narrative_gold_submissions_d71_20261226.json` + `data/gold_d71_20261226/`.

## D72 ([AUDIT-FIX] 2026-12-27; prompt 3.2 / fact pack 3.4 beze změny, validátor 3.0, claim audit 0.3, bridge/extension 0.8.2)

- **Publication gate (GT-138 / P123):** `find_narrative()` (report-file fallback) používá stejnou `narrative_publication()` jako `generate_narrative()`; hard-invalid report se nevydá jako cached narrative, soft-only warningy ano; UI `publishable === false` nezobrazí a nenabídne export.
- **Deep cache freshness (GT-139 / P58):** `deep_facts_hash` v `llm.narrative_identity` + přepočet aktuálního snapshotu v bridge (report flagged/PV + historie `analytics.db`) = cache miss při změně historie, deep faktů nebo `NARRATIVE_DEEP_FACT_VERSION`; `deep_facts.py` v `_contract_source_hash`. Staré deep řádky bez hashe = miss.
- **Unknown outcome (GT-137 / P122):** `result='*'` → `outcome_unknown:result_not_known` v `validate_outcome_claim`; `critical_claim_claims` bere `unverifiable` outcome jako kritické (`claim_outcome:unverifiable`); hmotná tvrzení zůstávají.
- **Motif ownership (GT-140 / P124):** `motif_role` (executed/missed/allowed proti `tactic.<ply>.<role>.<motif>`) a `motif_threat` (hrozba → hotový zisk) jsou kritické; tokeny `claim_motif:<motif>:<role>`, `claim_motif_threat:<motif>`; prompt a renderer zůstávají.
- **Assurance level:** `validation_profile` `compact_textual` vs `deep_claim_audited` v `llm.narrative_pipeline` a v bridge odpovědích; extension meta řádek.
- **Důkaz:** 1024 passed / 18 deselected; ruff/mypy PASS; docs gate PASS; bridge-version gate PASS; bez live browser E2E (otevřená položka handoffu §3).

