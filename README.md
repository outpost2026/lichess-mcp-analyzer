[![](https://flagcdn.com/24x18/gb.png "EN")](./README_en.md)[ English ](./README_en.md)

# Lichess MCP Analyzer

**MCP server pro analýzu šachových partií, detekci vzorových chyb (pattern library jako kompresní model dle T. Mikolova) a spaced repetition trénink (SM-2-like; FSRS zatím neimplementován).**

> **Nová session:** začni v `docs/SESSION_HANDOFF_2026-12-23.md` (current stav, příkazy, otevřené položky). LLM narativní coaching (kánon, fact pack, pipeline, volba modelu): `docs/05_LLM_NARRATIVE_COACHING.md`.

> **Standing goal (dev notes 2026-12-21):** vytvořit custom originální coaching a analytický nástroj pro zlepšení a pochopení šachové hry. Každá iterace zvyšuje SNR (deterministický fakt → narativ → board), ne objem dat.

Verze: `0.1.0` (balíček) | Bridge **`0.8.0`** | Extension **`0.8.0`** | Stav (2026-12-25; všech 7 Gemini ISSUE-1..7 hotových, P1/P3/P4 deep plánu: single-user historie, `recommend_deep`, deep PV/snapshot fakta + historická fakta s `include_history`, claims audit v deep pipeline (draft+finále, tvrdý retry/gate), deep blueprint 1.0 (5 sekcí, max 3200 znaků, vlastní draft/editor prompt), bakeoff editorů (doporučen Luna), N8 JSON-first telemetrie, handoff v3 (D60-D63: `board_phase` queenless fix, gambit repertoire KB, aditivní `comeback_turning_points`, deep-only `pv_played` probe), D64 kalibrovaná přesnost (Lichess-style `lichess_winprob_exp` 94,5→87,5 % na `mzIxzQ0q`; UI staví kvalitu tahů, přesnost s metodou), kandidátní profily modelů, skutečné ceny API volání): **single-game pipeline [3.0]** (compact 3.0 default, detailed 1.2) + LLM narativní coaching přes OpenRouter (`openai/gpt-6-luna`) s fallbackem OpenCode Go (`glm-5.3-flash`) | Testy: **911 passed / 18 deselected** (fast gate; 18 real-engine testů je deselected, spustí se přes `pytest -m real_engine`) | mypy: **PASS** (87 souborů) | Nástrojů: **18** | Schémata: compact 3.0 (2.9/2.8/2.7/2.6 legacy) / detailed 1.2 / cross-game 1.4 / game_full 1.0


## Proč?

Tento repozitář vzniká se **dvojím účelem**:

1. **Šachový analyzátor** — personalizovaný tréninkový nástroj, který stáhne tvoje partie z Lichess, analyzuje každý tah Stockfishem, detekuje 17 vzorových patternů (A–S + U/V) z herní historie, diagnostikuje fázové slabiny a pomáhá se z nich učit pomocí spaced repetition.

2. **MCP stavebnice** — demonstrační projekt, na kterém se ověřují principy tvorby MCP serverů v praxi. Každá komponenta (Lichess API, Stockfish engine, pattern detection engine, SRS, B2B-Knowledge-Base persistence) je samostatně použitelná a přenositelná do jiné domény.

> "Build tools for yourself first. If they solve a real problem, they solve a general one."


## Jak to funguje?

```
Tvoje otázka (v opencode)
       |
       v JSON-RPC 2.0 (stdio)
       |
lichess-analyzer-mcp (Python FastMCP)
       |
       +--- Lichess API (berserk) --------- lichess.org
       +--- Stockfish 18 (UCI) ------------ lokální binary
       +--- Pattern detector -------------- kompresní model (Mikolov)
       +--- BlunderFactSheet -------------- DBCL Phase 2 (context window, engine_lines, pattern_matches)
       +--- Narrative validator ----------- LLM hallucination guard (5 claim categories)
       +--- LLM reasoning ----------------- OpenRouter (default openai/gpt-6-luna; fallback OpenCode Go glm-5.3-flash)
       +--- SM-2-like engine -------------- spaced repetition
       +--- KB writer --------------------- B2B-Knowledge-Base
       +--- MD reporter ------------------- data/reports/ (gitignored)
```


## Pattern detection jako kompresní model

> "Reprezentace reality minimalizující komplexitu, predikční chybu a výpočetní náklady."

### Lossy Compression Principle (T. Mikolov / CPM)

Pattern detection = **lossy compression**. Cílem je najít vzory, které popíšou realitu s maximální entropickou hodnotou na minimum tokenů. Šachový pattern artifact je kompresní model hráče: minimalizuje komplexitu (14 patternů místo 1000+ tahů), predikční chybu (Stockfish cp_loss jako ground truth) a výpočetní náklady (2s cached runtime).

### Validace (MSE)

- MSE zprava: predikce tahů na základě patternů vs realita (Stockfish hodnocení)
- Pokud **MSE(pattern) < MSE(průměr)**, model je validní
- Pokud **MSE(pattern) ≈ MSE(průměr)**, pattern je noise

### Ztrátová komprese

Pattern library ignoruje jednotlivé tahy (šum) a extrahuje behaviorální vzory (signál). Ztrátová komprese = ztratit detaily (přesná hodnota cp_loss) kvůli zachycení vzoru (hráč preferuje X).

**Pravidlo:** Pattern je dobrý, pokud:
- zachycuje chování (signál)
- odstraňuje jednotlivé chyby (šum)
- neodstraňuje strukturu (trendy, fázové slabiny)

### Occamova břitva

Kompresní poměr (`compression_ratio` = raw_cost / pattern_cost) je měřítko Occamovy břitvy. Ze dvou patternů, které stejně dobře vysvětlují data, je ten s **vyšším kompresním poměrem správnější**.

### Confidence vzorec (Mikolov)

```
final_confidence = 0.5 × compression_score + 0.3 × entropy_score + 0.2 × sample_score
```

Řeší **small-N authority problem**: pattern je validní i při N < 25, pokud dobře komprimuje (compression_ratio > 1.5 = signal, > 10 = silný signal, < 1.0 = noise).

### Sémantická integrita — lekce z pattern O

**CR = N / (C_impl + C_udrz) dává smysl POUZE pokud N = počet instancí téže věci.**

Pattern O byl původně pojmenován "Repetition avoidance greed", ale kód detekoval *flat eval plateau → blunder*, nikoliv *repetition refusal*. Výsledek: CR=47.8 měřilo noise, ne signal. **Oprava:** rename na "Stagnační panika" (Option A) — popis nyní odpovídá kódu. Viz `docs/01_EVIDENCE_DIGEST.md` §4 (historický záznam).

**Pravidlo:** Každý pattern musí projít sémantickým auditem (AUD fáze): shoduje se jméno, mechanismus, hypotéza s kódem? Pokud ne — opravit popis nebo opravit kód.


## Nástroje (18 MCP toolů)

| Tool | Popis |
|------|-------|
| `lichess_fetch_games` | Stáhne recentní partie hráče z Lichess (max 999, berserk pagination fix) |
| `lichess_games_index` | Vrátí cache index her dle resultu (win/loss/draw) |
| `lichess_analyze_game` | Analyzuje jednu partii Stockfishem (depth 8-24, per-move cp_loss, BlunderFactSheet) |
| `lichess_analyze_position` | Analyzuje FEN pozici (depth 8-24, multipv 3, cloud eval optional) |
| `lichess_opening_explorer` | Prozkoumá zahájení v Lichess / Masters databázi |
| `lichess_player_profile` | Vrátí profil, ratingy a statistiky hráče |
| `lichess_diagnose_player` | Diagnostikuje slabiny přes více partii (fáze, openings, ACPL) |
| `lichess_match_patterns` | Detekuje vzorové chyby A–S + podpora game_ids pro anonymní hry |
| `lichess_analyze_pending` | Batch analýza nezpracovaných her (pending detection consistency) |
| `lichess_analyze_anonymous_session` | Dávková analýza anonymních her (URL/ID/txt, label support, agregace) |
| `lichess_import_pgn` | Importuje PGN z libovolného zdroje do analyzy |
| `lichess_coaching_single_game` | Coaching report jedné hry (contract v1.2, deterministický fallback) |
| `lichess_coaching_cross_game` | Cross-game coaching přes více partií |
| `lichess_coaching_opening_report` | Report zahájení z více partií |
| `lichess_coaching_opponent_pool` | Analýza poolu soupeřů z game_ids |
| `lichess_coaching_training_plan` | Tréninkový plán podle slabin a dostupného času |
| `lichess_persist_report` | Generuje a ukládá report na disk (docs / KB) |
| `lichess_workspace_info` | Vrátí kontext pracovního prostoru |

### Compact JSON 3.0

Kanonický runtime kontrakt (pole, null/omission politika, alias collisions, prompt
a příklad) je v `docs/COMPACT_JSON_FOR_LLM.md`. Schema: `schemas/single_game_v2_compact_3.0.json`.

## DBCL Phase 2 — Implementovaný stav

### BlunderFactSheet (`models/analysis.py`)

Per-blunder struktura s:
- `fen_before`, `board_state` (was_in_check, checking_pieces, capture/king check)
- `legal_moves` (captures/king_moves/blocks/checks)
- `engine_lines` (rank, move_san, eval_cp, win_prob, PV)
- `played_move_rank`, `pattern_matches` (pattern_id, name, confidence, evidence)
- `context_window` (3 tahy před/po s eval + win_prob)
- `detector_version`: `DBCL-20261117-dev`

### Narrative validator (`services/narrative_validator.py`)

5 claim categories pro LLM hallucination guard: piece-on-square, check, capture, eval-number, king-move. Každá kategorie má vlastní validační funkci.

### Engine lines silent fail — root cause fixed

30% BFS mělo 0 engine_lines kvůli `board.san(m)` AssertionError při multi-move PV. **Fix:** sequential `board.copy()` + try/except. RUN_005: 0% failure (ze 70/70 BFS). Viz `docs/01_EVIDENCE_DIGEST.md` §3.

### Pattern N — x-ray pin detection

Detekován v `_per_blunder_patterns()`: centipawn_loss ≥ 200 + phase=endgame + was_in_check. Testy v `tests/test_dbcl.py`.

### Pattern I → concept

Pattern I (Bait trap) přesunut na `manual_only`, auto-detekční kód sloučen do I2 (Gift exploitation). AUD-03/11 RESOLVED.


## LLM Reasoning Pipeline

Deterministický výstup (patterny + weakness report) je transformován do přirozeného tréninkového reportu pomocí kaskády LLM providerů.

### Architektura

```
Pipeline data (patterns + weakness)
       |
       v build_coaching_prompt()
       |
       v LLM cascade (první úspěšný vyhrává)
       |
       +--- OpenRouter ...... openai/gpt-6-luna (výchozí při OPENROUTER_API_KEY)
       +--- OpenCode Go ..... OpenCode API mix (fallback; glm-5.3-flash)
       +--- Groq ............ openai/gpt-oss-120b (volitelný fallback)
       +--- Gemini .......... gemini-3.5-flash-lite (volitelný fallback)
       +--- DeepSeek V4 ..... deepseek-v4-flash (volitelný fallback)
       |
       v generate_md_report()
       |
       v data/reports/coaching_report_{user}_{ts}.md (gitignored)
```

`LLM_PROVIDER` pinuje výběr: pokud není nastavený a existuje
`OPENROUTER_API_KEY`, výchozí je `OpenRouter` (`openai/gpt-6-luna`),
jinak `OpenCode Go` (OpenCode API mix) při `OPENCODE_API_KEY`; bez klíče běží
deterministický fallback (žádný keyless provider). Legacy přímé providery
Cerebras, NVIDIA a Pollinations byly vyřazeny i s jejich API voláními.
Chcete-li kaskádu, nastavte `LLM_PROVIDER=""`.
První provider dostane celý
časový budget (ne `timeout / počet providerů`); vyčerpaný budget je v
`cascade_log` označen jako `budget_exhausted`. Modely s reasoningem, které
vrátí prázdné `content`, jsou označeny `reasoning_exhausted` a chain-of-thought
se nikdy nepoužije jako narativ.

### Pipeline mode

`run_coaching_pipeline(mode="auto")` volí architekturu dle golden rules:

| Mode | Kdy | Co dělá |
|------|-----|---------|
| `auto` | default | N≤30 → monolit, N>30 → inkrementální |
| `mono` | rychlá analýza | 1 LLM call, raw data v promptu |
| `incremental` | stovky her, PGN import | per-game LLM cache + agregace se sumárii |

### Provider matice

Výchozí kanál je **OpenRouter / `openai/gpt-6-luna`** (při
`OPENROUTER_API_KEY`), s fallbackem **OpenCode Go / OpenCode API mix**
(`glm-5.3-flash`; opt-in `deepseek-v4.1-flash`). Přímé providery Cerebras,
NVIDIA a Pollinations byly jako legacy vyřazeny (2026-12-22). Ostatní
volitelné fallbacky jsou Groq, Gemini a DeepSeek V4 Flash.

Měření na zlaté sadě 16 partií (`gold-v1`, 2026-12-22, sekvenční běh po
modelech): OpenRouter `openai/gpt-6-luna` 16/16 validních, 14/16
deterministická brána, 0 nepodložených tvrzení, Ø 14,8 s (max 20,9 s),
Ø $0,00109/narace; `anthropic/claude-haiku-5.5` 14/16 brána, ale 2 vymyšlené
tahy a Ø $0,00151; `openai/gpt-oss-120b` jen 8/16 brána při Ø $0,00060;
`deepseek/deepseek-v4-flash` jen 1/16 brána při Ø $0,00028. OpenRouter vrací
skutečnou cenu v `usage.cost` (loguje se jako `reported_cost_usd` a přepisuje
odhad `cost_usd`).

Reasoning-only modely (`lightning`, `nano-omni`, `super-vl`, `minimax`, `inkling-mini`)
vracejí prázdné `content`; pipeline je označí `reasoning_exhausted`.

### Narativní kontrakt

Single-game report už není výpis dat. LLM dostává malý **fact pack** (výsledek,
barva, zahájení, normalizovaná ACPL, 3 klíčové momenty s lepším tahem, nejpevnější
fáze, max 2 pattern hypotézy, jeden drill) a vrací přesně čtyři krátké sekce:
**Co se stalo / Klíčový moment / Co se povedlo / Do další hry**. Bez FEN, cp, ply,
engine lines, `[DATA]`/`[IM]` a bez opakování čísel z HTML dashboardu. Limit je
1 600 znaků; `validate_narrative_format` kontroluje kontrakt a při porušení
následuje jeden kratší retry.

Od verze 0.3.0 (nyní bridge 0.7.0 a extension 0.7.0) je výchozí **narativ v2** (`NARRATIVE_V2=1` v
`scripts/coach.py`): fact pack obsahuje zlomové tahy řazené podle poklesu šance
na výhru, mechanismus, motiv, `played_rank` a přehlédnutý mat; výstup musí
citovat 2–4 tahy z faktů a obsahovat jeden návyk „Když …, tak …“. Limit je
1 600 znaků pro obě varianty. `NARRATIVE_V2=0` je kill switch zpět na v1. Když fact pack neobsahuje žádný tah, kontrola konkrétnosti se
přeskočí místo vynuceného retry; když neobsahuje zlom se změnou šance >= 10 %,
zlomový tah se nevymýšlí.

Od 2026-12-22 je zdrojem textového fact packu interní deterministický
`narrative_fact_vector` (v0.2): atomické fakty s `id`, `source`, `status`
(`measured`/`derived`/`hypothesis`) a odděleným `hash` obsahu faktů. V0.2
přidává pozitivní profil hráče (`Tvoje tahy` z klasifikací `analysis.moves`),
řádek `Fáze bez zaznamenané chyby` a od 2026-12-25 (`fact_pack_version 2.5`)
také `Soupeřovy tahy (odvozeno z okolních šancí)` z `opponent_moves[]` (win-prob
proxy bez nových engine callů; `best` soupeře se netvrdí). Stejný `quality`
blok je v compact 3.0 i detailed 1.2 `analysis.quality`; produkční vektor i gold
reference vector je počítají ze stejného deterministického zdroje.
`build_fact_pack_v2()` je jeho renderer; report JSON nese v `llm.narrative_vector`
jen metadata (schema/version/hash/počty), nikoli nový veřejný kontrakt.
`scripts/prepare_gold_narratives.py` podporuje varianty `gold-v1`, `gold-v2`,
`gold-v3` a `base-v2` pro A/B na zlaté sadě; při opakovaném `--generate` znovu
použije jen texty se stejným `prompt_hash`. Navazující `scripts/build_narrative_gold_set.py` vybírá
deterministicky 16 kandidátů (vyvážené barvy, výsledky, fáze, PV a rozhodující
momenty) s referenčním vektorem a prázdným lidským review template; výběr je
schválený a vyřazuje předčasně ukončené partie (`Termination != Normal`, méně
než 10 tahů hráče / 20 půltahů). `services/narrative_claims.py` nad ním spouští deterministický
claim-level audit (`supported` / `contradicted` / `unsupported` / `unverifiable`)
s `evidence_fact_ids`. `scripts/evaluate_narrative_gold.py` přes ně spouští
offline evaluaci schválené sady (validátory, claim audit, prázdná lidská
rubrika, deterministická brána) a vydává lokální JSON report. Prompt `gold-v1`
(`services/narrative_gold.py`) přidává k v2 pravidlům poznatky z rešerše
šachové pedagogiky; `gold-v2` k němu doplňuje tvrdá pravidla z měření (zákaz
řadicích tvrzení a připsané kauzality, přesná atribuce PV a druhu tahu, ACPL
varování, dva ukotvené tahy); `gold-v3` přidává pravidla pro čisté partie bez
flagovaných tahů, povinné využití pozitivních faktů v „Co se povedlo“ a přesnou
šablonu „Když …, tak …“. `scripts/prepare_gold_narratives.py` připraví
requesty a explicitně přes `--generate` vygeneruje submission soubor pro
harness. `services/narrative_pipeline.py` nabízí vícestupňovou pipeline:
`compact` (jeden call) nebo `deep` (draft + faktický redaktor, explicitní
opt-in s delším časem) a allowlist profilů provider/model (`default`, `luna`,
`haiku`, `glm`) nebo explicitní `--narrative-provider`/`--narrative-model`
(v `coach.py` i `prepare_gold_narratives.py`); klíče zůstávají jen v env.
`scripts/render_narrative_review_pack.py` z lokálních artefaktů staví
lidskou čtecí vrstvu se **plnými texty** všech variant, fact packem, gate a LLM
recenzemi (`samples/narrative_review_gold.md`, commitovaný vzorek; pro rychlé
čtení jedné partie `--fixture gold-02`).

Extension si narativ vyžádá přes `GET /games/{id}/narrative?color=<pov>`; výchozí
volání vrací jen uloženou naraci z `data/analytics.db` nebo z reportu. Při cache miss
se LLM **nezavolá** — bridge vrátí `status=not_generated` (`opt_in_required=true`);
tlačítko „Vygenerovat rozbor“ pošle `generate=1` (jednorázově spustí `coach.py` s LLM
na existující cache bez nové analýzy) a „Vygenerovat znovu“ posílá `refresh=1`.
Deterministický souhrn z `--no-llm` zůstává v JSON, ale HTML zobrazuje LLM narativ.
N1 cache identita (bridge 0.4.1): `narratives` ukládá contract/prompt/fact-pack
variant+hash/validator verzi, `analysis_run_id`, `engine_policy` a `depth`; starý
nebo nekonzistentní řádek (i report fallback bez identity) se odmítne a narace se
vygeneruje znovu až po explicitním opt-inu. `refresh=1` zůstává force refresh.
Bridge 0.4.7 přidává do identity `input_facts_hash` (otisk faktů partie), takže
starý text se po změně faktů nevrátí. Bridge/extension 0.5.0 přidávají poradní
`recommend_deep` (`GET /games/{id}/deep-recommendation`): deterministicky spojí
signály aktuální partie s vlastní single-user historií z `data/analytics.db`
(žádný username, anonymní hry se počítají, aktuální hra a dual-perspective
legacy hry se vylučují). UI zobrazí důvody, drží volbu compact/deep na uživateli
a historii lze vypnout; doporučení nikdy nespustí LLM samo.
V nastavení extension lze zvolit relativní složky ve Stahování pro JSON reporty
(`jsonDir`) i MD reporty LLM rozboru (`mdDir`, výchozí `chess`). LLM rozbor se
**neukládá automaticky** — stažení `.md` do `mdDir` spustí až tlačítko
„Uložit .md“ v panelu rozboru. Volby modelu nabízejí OpenCode Go DeepSeek V4.1
Flash 1214, OpenCode Zen Big Pickle (free), OpenRouter Claude Sonnet 5.6,
Xiaomi MiMo-V2.6-Flash a Mistral Large 3 2512 vedle stávajících Luna/Haiku/GLM.
Skutečná cena API volání se ukládá do `llm.cost_usd` / `narratives.cost_usd` a
zobrazí v meta řádku rozboru; OpenCode Go používá `list_cost`, OpenRouter
`usage.cost`. CSV z OpenRouter aktivity lze sanitizovat přes
`python -X utf8 scripts/import_openrouter_costs.py --csv <soubor>` do
`data/llm_cost_summary.json`.

**Verzování bridge a extension:** každá změna `scripts/bridge.py` musí zvýšit
`VERSION` v bridge a každá změna `extension/**` musí zvýšit `version` v
`extension/manifest.json`; obě verze musí být uvedené na začátku `CHANGELOG.md`.
Kontrola před commitem: `python -X utf8 scripts/verify_bridge_version.py --base origin/main`
(bez `--base` kontroluje necommitnuté změny proti `HEAD`).

### API klíče (volitelné)

Klíče se čtou výhradně z prostředí; `.env` se v pipeline nečte (kromě `LICHESS_TOKEN`
v lichess_clientu):
```
GROQ_API_KEY=gsk_...
GEMINI_API_KEY=...
DEEPSEEK_API_KEY=sk-...
OPENROUTER_API_KEY=sk-or-v1-...  # OpenRouter (výchozí při tomto klíči)
OPENROUTER_MODEL=openai/gpt-6-luna  # volitelné; např. anthropic/claude-haiku-5.5
OPENCODE_API_KEY=oc_sk_...    # OpenCode Go subscription (Console -> API keys)
OPENCODE_GO_MODEL=glm-5.3-flash  # volitelné; deepseek-v4.1-flash je pomalejší
LLM_PROVIDER=OpenRouter        # nebo OpenCode Go / Groq / Gemini / DeepSeek
LLM_MAX_TOKENS=5000
```
Bez klíče žádného provideru běží deterministický fallback. Výchozí provider je
OpenRouter (`openai/gpt-6-luna`), při absenci jeho klíče OpenCode Go (OpenCode
API mix). Legacy `NVIDIA_API_KEY`, `CEREBRAS_API_KEY` a `POLLINATIONS_API_KEY`
se už nečtou.
OpenRouter volá `https://openrouter.ai/api/v1/chat/completions` s hlavičkou
`X-Title: lichess-analyzer-mcp` a routingem přednostně na OpenAI (s fallbackem);
cena se bere z `usage.cost`. Pozor: `max_tokens` zahrnuje reasoning tokeny, takže
u reasoning modelů může být 5 000 tokenů málo (prázdný `content` = validace
`reasoning_exhausted`, ne text). OpenCode Go volá
`https://opencode.ai/inference/go/openai/v1/chat/completions` s hlavičkami
`x-opencode-session` a vlastním `User-Agent`; výchozí model je `glm-5.3-flash`
(17–18 s, vejde se do 25s budgetu a 28s limitu bridge), alternativně
`OPENCODE_GO_MODEL=deepseek-v4.1-flash` (silnější, ale 13–33 s s rizikem
timeoutu fast režimu).

Experimentální varianta fact packu: `NARRATIVE_FACT_VARIANT=rich` přidá k
zlomovým tahům ověřené pokračování (`Pokračování nejlepšího tahu`, `Po zahrání`
z `engine_lines` / `pv_played`) a prompt z něj nechá model vysvětlit mechanismus.
Výchozí je `base` (bez PV). Narativ v2 také obsahuje explicitní
`Výsledek pro hráče` (VÝHRA/PROHRA/REMÍZA), české pattern hypotézy a
`validate_outcome_claim` blokuje záměnu výsledku (např. `0-1` za černého =
výhra); bridge odmítne jen tvrdá porušení kontraktu, drobné (stray číslo,
mírné překročení limitu) propustí s `format_warning`.


## Rychlý start

### 1. Stáhnout repo

```
git clone https://github.com/outpost2026/lichess-mcp-analyzer.git
cd lichess-mcp-analyzer
```

### 2. Stáhnout Stockfish

```
powershell -File scripts\setup_stockfish.ps1
```

Nebo stáhni ručně z [official-stockfish/Stockfish](https://github.com/official-stockfish/Stockfish/releases) a vlož `stockfish.exe` do `stockfish/` adresáře.

### 3. Nastavit LICHESS_TOKEN

Vytvoř `.env` soubor v repo root:

```
LICHESS_TOKEN=lip_xxx
```

Token vytvoříš na [lichess.org/settings/oauth](https://lichess.org/settings/oauth).

### 4. Spustit MCP server

```
uv sync
uv run python -m lichess_analyzer_mcp.server
```

Server se připojí přes stdio. Pro opencode ho registruj v `opencode.jsonc`:

```json
"lichess-analyzer": {
    "type": "local",
    "command": ["cesta\\k\\repo\\.venv\\Scripts\\python.exe", "-X", "utf8", "-m", "lichess_analyzer_mcp.server"],
    "enabled": true,
    "timeout": 60000
}
```

### 5. Nebo použít CLI pipeline

```
# Jedna hra -> compact JSON 3.0 (výchozí, offline)
uv run python scripts\coach.py --game-id FVhqtv1S --username systeq --no-llm --out data\reports\FVhqtv1S.json

# Explicitně schema 1.2, nebo oba tvary
uv run python scripts\coach.py --game-id lxO3gwd3 --format detailed
uv run python scripts\coach.py --game-id lxO3gwd3 --format both --out both.json

# Posledních N her hráče (compact array / NDJSON)
uv run python scripts\coach.py --username systeq --batch 3 --no-llm --out data\runs\batch.json

# Batch pipeline přes celý profil (starší, cross-game)
uv run python scripts\run_pipeline.py outpost2026 --games 20 --depth 12
```


## Ukázka použití

### "Co je za hráče?"

```
> lichess_player_profile("outpost2026")

{
  "username": "outpost2026",
  "ratings": {
    "blitz": {"rating": 1950, "games": 342},
    "rapid": {"rating": 1880, "games": 156}
  },
  "total_games": 523
}
```

### "Analýza poslední partie"

```
> lichess_analyze_game("abc12345")

{
  "game": {"opening": "Sicilian Defense", "result": "1-0"},
  "stats": {"total_acpl": 45.2, "blunders": 1, "total_moves": 42},
  "blunders": ["Move 28: Nxe5 (loss 450cp)"]
}
```

### "Diagnóza slabin"

```
> lichess_diagnose_player("outpost2026", max_games=15)

{
  "total_acpl": 62.3,
  "phase_weaknesses": {
    "middlegame": {"acpl": 78.1, "blunders": 4},
    "endgame": {"acpl": 45.0, "blunders": 1}
  },
  "top_weaknesses": [
    "Tactical awareness in middlegame transitions",
    "Opening preparation: Sicilian Defense"
  ]
}
```

### "Najdi vzorové chyby"

```
> lichess_match_patterns("outpost2026")

{
  "patterns_detected": [
    {
      "pattern_id": "B",
      "pattern_name": "Automatic grab",
      "confidence": 85,
      "severity": "high",
      "mitigation": "3-sec pause + 'A CO ON?' before every capture"
    }
  ]
}
```


## Struktura repozitáře

```
lichess-analyzer-mcp/
├── stockfish/               ← Stockfish 18 binary (necommitováno)
├── src/
│   └── lichess_analyzer_mcp/
│       ├── app.py               ← FastMCP instance
│       ├── server.py            ← Entry point + .env load + tool registrace
│       ├── models/              ← Datové modely (dataclasses)
│       │   ├── game.py          ← GameSummary, MoveAnalysis, GameAnalysis
│       │   ├── analysis.py      ← BlunderFactSheet, PositionAnalysis, WeaknessReport
│       │   ├── pattern.py       ← PatternDef, PatternMatch, PatternLibrary
│       │   ├── srs_card.py      ← SRSCard, FSRSState
│       │   └── player_profile.py ← PlayerProfile, OpeningStats
│       ├── services/
│       │   ├── lichess_client.py    ← berserk wrapper (fetch, index, cache)
│       │   ├── engine_client.py     ← Stockfish UCI wrapper (depth limit, PV SAN fix)
│       │   ├── game_analyzer.py     ← per-move eval + BlunderFactSheet + per-blunder patterns
│       │   ├── pv_recovery.py       ← retry PV pro blundery/mistaky bez engine_lines (FIX-014)
│       │   ├── compact_serializer.py ← schema 2.7 (default) + validace + null politika
│       │   ├── game_llm_cache.py    ← per-game LLM cache
│       │   ├── llm_client.py        ← multi-provider LLM cascade
│       │   ├── narrative_validator.py ← LLM hallucination guard (5 claims)
│       │   ├── pattern_detector.py  ← 16 detektorů (A–S + U/V; I manual_only)
│       │   ├── diagnostician.py     ← cross-game weakness report
│       │   ├── srs_engine.py        ← SM-2 spaced repetition
│       │   ├── compressibility_validator.py ← compression ratio validation
│       │   └── pattern_artifact_validator.py ← pattern semantic contract
│       ├── tools/               ← 18 MCP toolů
│       ├── resources/           ← L2 Resources (analysis, patterns)
│       ├── kb/
│       │   ├── writer.py        ← KB persistence layer
│       │   ├── md_reporter.py   ← MD report generování
│       │   └── schemas.py       ← KB schema definitions
│       └── patterns/
├── scripts/
│   ├── coach.py                 ← Jednotný CLI: hra / PGN / batch, compact 3.0 default
│   ├── run_pipeline.py          ← CLI batch pipeline
│   ├── coach_single.py          ← Starší CLI single-game (deprecated)
│   ├── mcp_call.py              ← CLI runner pro všech 18 MCP toolů
│   ├── pgn_to_compact.py        ← Deprecated shim nad coach.py
│   ├── setup_stockfish.ps1      ← Automatické stažení Stockfish
│   └── ...                      ← 20+ pomocných scriptů
├── tests/                       ← 556 fast + 18 real-engine (2026-11-18; marker real_engine)
│   ├── test_services.py         ← modely, komprese, validace
│   ├── test_prompt_contract.py  ← schema a mapování promptů
│   ├── test_engine_client.py    ← Stockfish (sdílený engine; real-engine = marker real_engine)
│   ├── test_board_facts.py      ← P0-1: centrální predikáty S, A1 regrese, ekvivalence BFS/single-game
│   ├── test_pattern_unification.py ← P0-2: BFS = single-game patterny (B/J/R/S/C/T), shoda confidence
│   ├── test_phase_p03.py        ← P0-3: phase_method/chess_phase, oba režimy R, 14-figur test
│   ├── test_pattern_semantic_contract.py ← semantic contract + min_games
│   ├── test_dbcl.py             ← win_prob, BFS round-trip, narrative validator, N
│   ├── test_depth_policy.py     ← depth a časová politika
│   ├── test_determinism.py      ← determinismus výstupů
│   ├── test_deterministic_report.py ← deterministický report, slabé/čisté fáze
│   ├── test_compact_serializer.py ← schema 2.7, null politika, eval okno, PV fallback, mate_in
│   ├── test_compact_tool.py     ← default compact, detailed, full alias, both
│   ├── test_coach_cli.py        ← jednotný CLI (argumenty, exit kódy, agregace)
│   ├── test_single_game_contract.py ← kontrakt 1.2 single-game
│   ├── test_pattern_coverage.py ← P0-7: matched/unclassified + důvody (D4)
│   ├── test_fix_batch1.py       ← CR-B100/B98/B121/B31 regresní testy
│   ├── test_fix_batch2.py       ← druhá dávka fixů
│   ├── test_mate_score.py       ← FIX-027 mate_in
│   ├── test_eval_consistency.py ← FIX-023 cp/eval invariant
│   └── test_cache_refresh.py    ← FIX-028 refresh cache a overhead
├── docs/                        ← 9 aktivních souborů (trim 2026-11-18)
│   ├── 00_DOCS_CONTRACT.md      ← Read order, autorita, pravidla
│   ├── SESSION_HANDOFF_*.md     ← Aktuální stav, příkazy, otevřené položky
│   ├── COMPACT_JSON_FOR_LLM.md  ← Runtime kontrakt 2.7 + game_full Appendix A
│   ├── CLI_USAGE.md             ← CLI + 18 MCP tool volání
│   ├── AUDIT_INTEGRATION_*.md   ← Závazná rozhodnutí D1–D40
│   ├── PATTERN_DISCOVERY_*.md   ← Závazná metodologie v1.7
│   ├── HALUCINACE_ROOT_CAUSE_ANALYSIS.md ← Anti-fabrikace
│   ├── 01_EVIDENCE_DIGEST.md    ← Historická evidence a decision provenance
│   └── 02_COACHING_EXEMPLARS.md ← Reprezentativní reporty + findings
├── _ARCHIVE/                    ← 113 historických artefaktů (git historie, ne aktivní navigace)
├── data/
│   ├── game_cache/              ← Cache analýz (JSON, Stockfish + LLM)
│   ├── pgn_cache/               ← PGN import cache
│   ├── resource_store/          ← L2 Resource persistence
│   └── runs/                    ← RUN_003–RUN_005 reporty
├── lichess-mcp.bat              ← Cross-shell launcher (Windows)
├── .env                         ← LICHESS_TOKEN (necommitovat)
├── README.md                    ← Tento soubor (CZ)
├── README_en.md                 ← Anglicka verze
├── pyproject.toml               ← Project config, dependencies
└── LICENSE                      ← MIT
```


## Stack

| Vrstva | Technologie |
|--------|-------------|
| Runtime | Python 3.12+, uv |
| Framework | FastMCP (mcp>=1.0.0) |
| Lichess API | berserk>=0.14.0 |
| Šachový engine | chess>=1.11.0 (python-chess) + Stockfish 18 BMI2 |
| Spaced repetition | SM-2-like (FSRS vyžaduje samostatnou implementaci a migraci stavu) |
| HTTP / LLM API | httpx>=0.28.0 |
| LLM providers | OpenRouter (výchozí; openai/gpt-6-luna) / OpenCode Go (záložní; OpenCode API mix) / Groq / Gemini / DeepSeek |
| Dokuments | python-docx>=1.2.0 |
| Persistence | B2B-Knowledge-Base (JSON + Markdown) |
| Testování | pytest 8+, pytest-cov, mypy |
| Lint | ruff (CI: E4/E7/E9/F; širší sada I/UP/N/S/E501 = tech debt) |


## Stav projektu

Aktuální kontrakty, validační vzorek, otevřené položky a pravidla pro agenta:
`docs/SESSION_HANDOFF_2026-12-23.md`. Historie releasů: `CHANGELOG.md`.
Root causes a datovaná měření z dřívějších iterací: `docs/01_EVIDENCE_DIGEST.md`.
Reprezentativní coaching výstupy: `docs/02_COACHING_EXEMPLARS.md`.

## Dokumentace

Čtecí pořadí, autorita souborů a pravidlo jednoho zdroje pravdy:
`docs/00_DOCS_CONTRACT.md`. Veškeré historické artefakty jsou v `_ARCHIVE/`.

## Inspirace a zdroje

Tento projekt není fork — je vlastní architekturou, ale cenná inspirace a infrastrukturní komponenty pocházejí z následujících open-source projektů.

### Primární zdroje (knihovny)

| Projekt | Autor | Použití |
|---------|-------|---------|
| [berserk](https://github.com/lichess-org/berserk) | lichess-org / Matt Harrison | Lichess API Python client |
| [python-chess](https://github.com/niklasf/python-chess) | Niklas Fiekas | PGN/FEN parsing, UCI wrapper |
| [Stockfish](https://github.com/official-stockfish/Stockfish) | The Stockfish team | Lokální šachový engine |
| [fastmcp](https://github.com/jlowin/fastmcp) | Jeremiah Lowin | FastMCP framework |
| [py-fsrs](https://github.com/open-spaced-repetition/py-fsrs) | Open Spaced Repetition | FSRS algoritmus |

### Sesterské MCP servery v portfoliu

| Server | Toolů | Klíčový pattern |
|--------|-------|-----------------|
| [cnc-tools](https://github.com/outpost2026/mcp-local-server) | 20 | Session state, caching, audit log |
| [linkedin-analyzer](https://github.com/outpost2026/linkedin-mcp-custom) | 8 | FastMCP, KB write-back, EROI scoring |
| [mcp-jobs](https://github.com/outpost2026/MCP-Jobs) | 5 | Boolean AST match, multi-portal scraping |

### Stavba a debug engine integrace

Během vývoje byly identifikovány a opraveny dvě kritické chyby v `engine_client.py`:
- **Inverze perspektivy** — cp_loss počítán z opačné strany
- **Best-move porovnání** — cp_loss počítán jako delta before/after, nikoliv best/actual

Po opravě: ACPL MAE 3.9 oproti Lichess referenci (depth 18-22). Viz `docs/01_EVIDENCE_DIGEST.md` §4 (historický experiment).

Později opraven **engine_lines silent fail**: 30% → 0% failure rate (sequential board.copy + try/except). Viz `docs/01_EVIDENCE_DIGEST.md` §3.


## License

MIT © 2026 Ondrej Sousek (outpost2026)
