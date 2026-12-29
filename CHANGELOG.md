# Changelog

Všechny změny formátu a pipeline. Verze odpovídají kontraktu compact JSON /
single-game pipeline, ne balíčku `0.1.0` (ten zůstává beze změny).

> **Poznámka k historickým odkazům (2026-11-18):** cesty v položkách před `[DOCS]`
> platily v době daného release. Soubory později přesunuté do `_ARCHIVE/` mají
> svůj obsah v git historii a unikátní fakta v `docs/01_EVIDENCE_DIGEST.md`.
> Historické záznamy se mají číst jako dobové, nikoli jako živé odkazy.

## [CP1-LIVE-NOTES-RETRIEVAL] 2026-12-29: živé poznámky v indexu, per-note LLM cache, batch CLI a status počty

- **Retrieval (`human_feedback_retrieval.py`):** `_build_events_and_games` čte živé `human_notes` (union s her s review; review-only fallback jen bez souboru `human_notes`); `notes_by_ply` z živých `move_notes` (`text`), `author_text` jen text poznámky (bez `game_notes`/`fact_text`), `practice_attempt_ids` tolerantně propagovány; `san`/`uci` fallback `flag -> note -> PGN -> clock`, `parse_pgn` pro `fen_before`/`san`; `note_ply_out_of_range` warning; `game_note` karty (`event_id=<gid>:game:<id>`, `ply=0`, `fact_text=""`, `author_text` jen text); `search_events` a `evaluate_retrieval` mají keyword-only `include_game_notes=False` (výchozí dotazy `game_note` karty vyřadí); `_priority_label`/`PRIORITY_LABELS` přejmenovány `blind_spot` -> `pattern_bt_priority`; `game` karty aditivně `has_review`, `live_move_notes_count`, `review_matches_live_notes`, `source.notes`. LLM kódy: čerstvá cache -> review fallback jen při shodě textu a `review.llm.codebook_version == "v1"` (jinak `None`; `deterministic_only` kód nevyrábí).
- **Nový modul `services/human_llm_cache.py`:** kanonický klíč (game_id, ply, text, codebook_version, prompt_version, model), `human_llm_cache/<game_id>.json` (`human_llm_cache_v1`), atomický zápis (tmp + fsync + replace), poškozený soubor se nikdy nepřepíše prázdným, `find_fresh_entry`/`entry_is_fresh` (text_sha256 + codebook + neprazdné `cause_codes` + ply; pro CLI i model), `validate_note_coding_v1` přes stávající `validate_llm_coding` (fail-closed, `empty_claims`), `build_note_prompt_v1`.
- **CLI `scripts/human_review.py` (zpětně kompatibilní):** nové `--all-notes`, `--game-ids`, `--limit-games`, `--resume`, `--dry-run`, `--codebook` (CP1 jen `v1`, jiné -> `SystemExit codebook_not_implemented`); batch retry max 3 pokusy/poznámku s `[RETRY FEEDBACK]`, `time.sleep(2)` mezi pokusy, chyby jen `ValueError` (žádné holé `except:`), `usage_this_run` (tokeny, `cost_usd_sum`, `cost_basis_values`, `cost_missing_requests`), JSON souhrn na stdout; `--dry-run` = 0 API callů, 0 zápisů, 0 adresářů; single-game režim beze změny.
- **Status a sync (`human_feedback.py`):** původní klíče `counts` zachovány (`reviewed_games` = hry s review), aditivně `live_move_notes`(175), `live_games_with_move_notes`(27), `live_game_notes`(20), `reviewed_current_games`(14), `live_notes_covered_by_current_review`(107), `stale_llm_excluded`, `llm_coded_notes_fresh`, `llm_coded_games`; `status` čte jen disk (0 API, bez vytváření adresářů); `feedback_sync` bez review odmítne (`no_reviewed_games`) a stav zůstává `needs_review`.
- **`scripts/analytics_db.py` (nutná minimální oprava):** unreviewed hry s živými poznámkami jsou nyní v `games`; první smyčka `human_games` je přeskakuje, aby je nepřidala dvakrát (jednou z `games`, jednou z `raw_docs`).
- **Dokumentace:** `PATTERN_DISCOVERY_METHODOLOGY.md` v1.9 (§5.7 počty `captured` 27/175, `reviewed_current` 14/107, `llm_coded` 0; `pattern_bt_priority`), `00_DOCS_CONTRACT.md` v1.9, `SESSION_HANDOFF_2026-12-27.md` §3 bod 4 (CP1 hotovo), `ROADMAP_AGENT_LIVE.md` CP1 `done` + poznámka.
- **Ověřeno:** pytest **1104 passed / 18 deselected** (+14 nových testů v `test_human_feedback_live_notes.py` a `test_human_llm_cache.py`; upraveny existující human/analytics testy na CP1 semantiku); ruff PASS; mypy PASS (94 souborů); read-only korpus gate **175/175** živých poznámek v indexu (27 her, 32 her v `games`, 18 s review; 255 eventů: 197 flag, 32 time_budget, 20 game_note, 6 note_only; 0 duplicit, unikátní `event_id`, 0 úniků `game_notes`, 0 warnings); `verify_docs_trimming.py` PASS (11 souborů / 314 305 B, rezerva 20 695 B); `verify_bridge_version.py --base HEAD` PASS bez bumpu (bridge 0.9.4 / extension 0.9.7).

## [CP0-SRS-REMOVAL] 2026-12-29: odstranění SM-2 SRS z jádra (git rm), úklid README/pyproject

- **Smazáno (`git rm` po P84 echo-back):** `src/lichess_analyzer_mcp/services/srs_engine.py` a `src/lichess_analyzer_mcp/models/srs_card.py` (SM-2 prototyp, `SRSCard`/`FSRSState`; `srs_engine.py` sám uváděl, že FSRS neimplementuje). `data/srs_cards.json` (gitignored) zůstává nedotčeno; historie `CHANGELOG.md` se nepřepisuje.
- **Úpravy:** `src/lichess_analyzer_mcp/models/__init__.py` bez importu/`__all__` SRS; `tests/test_review_fixes_2026_11_18.py` (odebrán `test_srs_retention_rate_survives_reload`, 9 -> 8 testů) a `tests/test_services.py` (odebrán `TestModels::test_srs_card`, 17 -> 16); `README.md` + `README_en.md` bez SM-2/FSRS textů a nepravdivého `py-fsrs` řádku (místo toho věta, že intervalové opakování řeší externě Anki (FSRS) nebo Lichess Study); `pyproject.toml` description bez "spaced repetition" (dependencies beze změny, `py-fsrs`/`torch` se nepřidávají).
- **Ověřeno:** `pytest -q` **1090 passed / 18 deselected** (1108 collected, `collected_after == collected_before - 2`, exit 0); `ruff check src/ tests/` PASS; `mypy src --ignore-missing-imports` PASS (93 souborů); grep `srs_engine|srs_card|SRSCard|FSRSState|SRSEngine|py-fsrs` v `src/`, `scripts/`, `tests/`, `README.md`, `README_en.md`, `pyproject.toml` = **0 shod**; `verify_docs_trimming.py` PASS (11 souborů / 312 321 B, rezerva 22 679 B); `verify_bridge_version.py --base HEAD` PASS bez změny (bridge 0.9.4 / extension 0.9.7); A/B strukturální kontrola PASS. P87 snapshot před: `docs/` 11 / 312 068 B, `_ARCHIVE/` 127 / 1 705 187 B.

## [DOCS-ROADMAP-REVIEW] 2026-12-29: zapracování nezávislé revize A/B (Haiku 5.5, effort high)

- **Sjednocení čísel (snapshot 2026-12-29):** A, B i `SESSION_HANDOFF_2026-12-27.md` §3 nyní shodně: 27 her / 175 živých `move_notes`, 20 `game_notes` (5 her jen s `game_notes`), 27/27 report + PGN `{gid}.clocks.pgn`, review v1 pokrývá 14 her / 107 poznámek, 13 her / 68 poznámek bez aktuálního review, všech 107 review `llm=None`; A dostala datum snapshotu.
- **CP5a engine (ověřeno):** `_analysis_lock` v `engine_client.py` je jen `threading.Lock` v jednom procesu a `scripts/bridge.py` spouští reportovou analýzu v podprocesech (`subprocess.run`); practice proto nesmí volat `get_engine(hash_mb,threads)` s jinými parametry ani měnit sdílený engine - založí vlastní samostatný Stockfish proces (pinovaná binárka, pevný malý Hash, `Threads=1`, `quit()` v `finally`), test hlídá beze změny `get_current_hash()`/`get_current_threads()`; `Mate(0)` v POV strany na tahu = `-20000`; report a practice mohou běžet souběžně (CPU/RAM benchmark). Opraveno v B i v A.
- **Definice:** `dokončená session` = session v `practice_attempts.jsonl` s >=5 pozicemi s `attempt_verdict` (ne jen `attempt_cdm`); `is_control` pozice = baseline pro kalibraci `confidence` a falešnou pozitivitu, vyhodnocuje se až v CP6.
- **CP0:** zpřesněno baseline 1092 vs po CP0 1090 (`test_review_fixes_2026_11_18.py` 9 testů z toho 1 SRS, `test_services.py` 1 SRS); poznámka recenzenta "6 testů" neplatí, 9 ověřeno `--collect-only`.
- **CP1:** k přejmenování `blind_spot` -> `pattern_bt_priority` doplněny `PRIORITY_LABELS` L37, `_priority_label` L689-L695 a test `tests/test_human_feedback_retrieval.py` L404; referenční počty `27/175`, `14/107`, `0` a podíl pokrytí CP2 `>=45 z 175 (>=25,7 %)`.
- **CP3/CP4:** gold se dělí na vývoj (~2/3, max 2 revize promptu) a test (~1/3); kappa s 95% bootstrap CI (cluster po `game_id`); plný běh až po vyhodnocení 14denního okna CP5b (>=5 dokončených sessions) a s předem schváleným stropem USD (parametr `--max-cost-usd`, při dosažení zastavit); Track S v CP4 až po CP3 gate a 14denním okně, Track F lze po CP1; CP6 přidává přenosovou metriku (mistake+blunder na 10 nových partií před/po okně, jen počty, rating nikdy).
- **Pomocná kontrola A/B:** popsána jako read-only skript v `.session` mimo repo; pravidla zůstávají v B 2.2.
- **Ověřeno:** `verify_docs_trimming.py` PASS (11 souborů / **312 068 B**, rezerva **22 932 B**; `_ARCHIVE/` 127 souborů / 1 705 187 B); `check_ab.py` PASS (A 7 633 B, B 69 375 B); `verify_bridge_version.py` PASS bez změny (0.9.4 / 0.9.7).

## [DOCS-ROADMAP-CONSOLIDATION] 2026-12-29: kanonické roadmapy A+B, archivace 3 plánů (docs gate PASS, 11 aktivních docs)

- **Nová kanonická roadmapa:** `docs/ROADMAP_HUMAN_CZ.md` (lidský přehled, 7 237 B) a `docs/ROADMAP_AGENT_LIVE.md` (live operační specifikace pro LLM agenty: protokol, karty CP se statusy, gate prahy, anti-Goodhart, pravidla údržby a trimu).
- **Archivace Balíčku 1 (P84/P86/P87, `git mv` do kořene `_ARCHIVE/` + ASCII `SUPERSEDED` banner na 1. řádku):** dřívější aspirační roadmapa, plán prohlížečového rozšíření a plán LLM narativy (3 soubory, 100 247 B).
- **`scripts/verify_docs_trimming.py`:** `ACTIVE` 12 -> 11 (přidány A a B, odebrány 3 archivované), label/literál/docstring sjednoceny; `DIGEST_FILES` a limit `db < 335_000` beze změny.
- **Navigace:** `00_DOCS_CONTRACT.md` (read order, autorita, P5, Archiv; sjednocena verze PATTERN metodologie v1.8), `SESSION_HANDOFF_2026-12-27.md` §2/§3 (mapa docs, reálné počty S-vrstvy: 25 her / 158 živých `move_notes`, review pokrývá 14 her / 107), `README.md`, `AUDIT_INTEGRATION_2026-11-13.md` (odkazy na archivované plány popisně), `insight_cards.py` docstring; `scripts/bridge.py` needitován. Historie v `CHANGELOG.md` ponechána.
- **Výsledek:** `verify_docs_trimming.py` `RESULT: PASS` (11 souborů / **308 845 B**, rezerva **26 155 B**; `_ARCHIVE/` 127 souborů / 1 705 187 B); pytest **1092 passed / 18 deselected**, ruff a mypy PASS; bez změny bridge/extension (verze 0.9.4 / 0.9.7).

## [REPORT-RAIL-UX-QUALITY] 2026-12-29: resizable rail, opening+kvalita v hlavičce, 6 KPI a severity hrany (extension 0.9.7)

- **Resizable pravý rail:** `#rail-resize` na levé hraně `.detail-col` (jen >=1160 px v třísloupcovém stage) mění šířku `--rail-w` tažením, dvojklikem vrátí výchozí vyváženou šířku, klávesy `←/→` (Shift = 40 px), `Home/End` min/max; šířka se persistuje do `chrome.storage.local.railWidth`; `detail`/`moment-card` jsou `width:100%`, takže žádná karta nezůstává v užším fixním bloku.
- **Hlavička Vývoje hry:** pryč je `osa Y: pravděpodobnost výhry…`; místo ní `#flow-summary` ukazuje ECO + název otevírání + kvalitu tahů hráče (`best+good / měřené tahy`, stejná definice jako toast, bez gambit book tahů).
- **Hero + Statistiky:** 6 KPI místo 4: přidána `kvalita tahů · tato hra` a `kvalita tahů · dlouhodobě`; dlouhodobá hodnota = aritmetický průměr `quality_share` přes hry s dostupnou kvalitou (každá hra stejná váha), subřádek nese n a trend posledních 5 vs předchozích 5.
- **Kritické zlomy (swing karty):** vrácen subtilní severity signál `border-left` podle třídy tahu (cyan/orange/red) + třída v textu `moje · bílý · chyba`; hover už levý border nepřepisuje.
- **Ověřeno:** nový statický guard; `node --check`; plný fast gate 1092 passed; docs/version gates.

## [REPORT-RAIL-REGRESSION] 2026-12-29: pravý panel vrací plnou šířku (extension 0.9.6)

- **Regrese z 0.9.5:** `report-modern.css` dělil `.detail-col` na 2 sloupce ve všech šířkách >=820 px, včetně třísloupcového desktopového stage >=1160 px. Pravý rail se tak zúžil na ~230 px: HUD metriky se složily pod sebe, navigace „předchozí/další“ se láme po znacích, textarea komentáře je úzká a je vidět jen ~1,5 řádku.
- **Fix:** `@media (min-width: 1160px)` vrací `.detail-col` na `display:flex; flex-direction:column; gap:10px` (HUD full width, pod ním engine line full width); 2sloupcový detail zůstává jen v 820–1159 px, kdy je detail celoplošný pod board+chart.
- **Ověřeno:** statický guard na reset `@media (min-width:1160px)`; `node --check`; plný fast gate.

## [DESIGN-AUDIT-KIMI-HAIKU] 2026-12-29: levný multi-model design audit + P1 layout/a11y řez (extension 0.9.5)

- **Workflow:** místo vyčerpaného webového Sonnetu 5.6 běžel design audit v OpenCode Go: Kimi K3.2 Flash (max) dodal vizuální směr a tokeny, Claude Haiku 5.5 (high) kritiku a finální P1 řez, DeepSeek V4.1 Flash aplikoval změny. Artefakty: `.session/design_kimi_2026-12-29.md`, `.session/design_haiku_critique_2026-12-29.md`, orchestrace v `.session/opencode_extension_audit_00_ORCHESTRATION_2026-12-29.md`.
- **Tokeny a karty:** `tokens.css` rozšířen jen o `--lcb-*` custom properties (input border, inset/hover, severity, book, fs/lh, radius pill, shadow bar, duration/ease); `card.css` tokenizován s fallbacky, `.lcb-k`/`.lcb-acc`/`.lcb-side`/`.lcb-chip` min. 11 px, karta 2 sloupce s verdict přes obě.
- **Popup:** tlačítka přesunuta nad kartu (žádný layout shift), `.opts` 2-sloupcový grid + `.opts-checks`, tokenové barvy/border/disabled/focus, `setStatus` mapuje `ok` na `data-kind="done"`, `aria-busy` na `#card`, polling nehlásí každou sekundu.
- **Toast/panel na lichess.org:** flex sloupec `max-height:min(72vh,680px)`, scroll jen v kartě s `overscroll-behavior:contain`, řádek 2×2 (barva celá), tečka titulku jen `done` (running/queued accent), ploché tokenové CTA, `#lcb-panel .lcb-metrics` bez `aria-live`, `poll` v `try/finally` + owner guard (zavření panelu během běhu už nezablokuje další běh), elapsed čas jen v `title`.
- **Report:** `.game-flow` na mobilu/stacku `board → chart → detail`, 820–1159 px `board | chart` + detail 2 sloupce, ≥1160 px inline třísloupcový layout zůstává; `#detail` bez `aria-live`; fokus se po rebuildu moment panelu obnoví (`captureMomentFocus`/`restoreMomentFocus`); `paintNoteStatus` nemění DOM při stejném textu/stavu; šipky nerespektují ovládací prvky (`onControl`) a `revealDetail` respektuje `prefers-reduced-motion`; aktivní stavy akcentní, `.pv-mode-toggle` viditelný, print blok na konci `report-modern.css` (tmavý text, křivka/deska s `print-color-adjust:exact`).
- **Options:** `#status` a `#llm-status` jsou `role="status" aria-live="polite"`, tokenové formuláře, sticky savebar, `aria-invalid` + focus pro port/složky/prázdný klíč, `#llm-clear-key` vizuálně danger.
- **Ověřeno:** cílené i plné fast pytest, node --check, ruff, mypy, docs/version gates.

## [REPORT-SAN-REGRESSION] 2026-12-29: oprava kolize `cellName` v plném report.js (extension 0.9.4)

- **Regrese z 0.9.3:** nový `cellName(file, rank)` kolidoval s původní top-level `cellName(index)` na řádku 681; JS hoisting nechal vyhrát pozdější definici, takže SAN→UCI fallback a PV replay v plném skriptu počítaly souřadnice jako index. Přejmenováno na `squareName(file, rank)`; přidán statický test `test_report_js_has_no_duplicate_top_level_function_names` (žádné duplicitní top-level funkce v `report.js`).
- **Ověřeno:** Node harness nad živými cache znovu 45 556 best + 124 368 PV = 0 neshod; `pytest tests/test_extension_background.py` 17 passed; plný fast gate 1090 passed / 18 deselected.

## [REPORT-BOARD-GAMBIT-REPLAY] 2026-12-29: legální šipky, gambit v HTML, přesný průběh hry (extension 0.9.3)

- **Šipka best tahu (GT-075/P59, GT-071/P56, GT-134/P120):** `sanToUci` v `extension/report.js` už nebere prvního pseudo-legálního kandidáta; každý kandidát simuluje a ověřuje, že vlastní král není v šachu (včetně pinů, dvojice jezdců, rošády, en passant a promoce). Nejednoznačný vstup vrací `null`, ne odhad. `renderBoard` řeší `best` SAN proti `ply.fen_before` (ne proti zobrazené pozici po tahu), preferuje přesné `best_uci` z timeline; `game_full` doplňuje `best_uci` a dopočítá kanonické `best` SAN z legálního `best_move_uci` pro legacy cache, kde SAN chyběl (2028/12322 flagovaných tahů v živých cache). Ověřeno na 45 556 best a 124 368 PV krocích: 0 neshod (před opravou 87 + 238).
- **Gambit v HTML (GT-134/P120):** `game_full` nese aditivní `game.repertoire_matches` pro obě strany (deterministický `gambit_matcher`, exact UCI prefix / ECO fallback); report zobrazí gambitovou linii v hlavičce hry, označí gambitový tah jako „gambit (kniha)“ (zlatá šipka/marker, HUD, detail), vyřadí ho z flag listu a ze swingů a v chartu mu dá knihový marker. Ostatní chyby zůstávají; timeline data zůstávají surová.
- **Přesný průběh hry:** do panelu vedle výchozího „Linie enginu“ přibylo subtilní tlačítko „Průběh hry“ (`GAME_REPLAY_MODE`): šipky `←/→` krokují všechny odehrané tahy, `Home/End` start/konec, mezerník přehrává; na flagovaných tazích se ukáže zelená šipka best tahu + text měřené PV, na gambitových tazích knihový stav. Tlačítko „Přehrát linii“ přepne zpět na engine line. Výchozí zůstává „Linie enginu“.
- **Ověřeno:** cílené pytesty (game_full + gambit + extension static), Node `--check` report.js, Node harness proti živým cache (0 chyb), JSON schema `game_full_v1.0` s novými aditivními poli.

## [GT-AUDIT-ARCHIVE] 2026-12-29: GT postmortem audit MCP toolu + SQLite archivu (bridge 0.9.4, extension 0.9.2)

- **GT retrieval check (P25/P29/P53/P55/P58/P62/P103/P104/P50/P4/P73/P96/P127-P128):** audit `lichess_human_feedback` + `analytics.db` S-layer proti GT katalogu (148 entries / 125 rules, dataset `a0a45dde…`). Bez porušení: P29 sync `main()`, P62 side-effect importy s `noqa: F401`, P25 logger = FileHandler only, P73 testy jen tmp_path, P104 dispatch mapa + `elapsed_ms`, P127/P128 docs gate PASS.
- **P58 / GT-139 (identita derived cache):** `notes_sources_sha256()` (content hash raw `human_notes/*.json`) je nově součástí `store_meta` (`human_feedback_notes_sha256`) i `feedback_status` freshness; `human_notes` řádky se mění obsahem raw notes, i když `dataset_sha256` (review-derived events) zůstává stejný. `status` rozlišuje `notes_changed_since_sync`, `notes_hash_missing`, `dataset_changed_since_sync`.
- **P103 / GT-112 (idempotentní sync):** `sync_human_feedback` při shodě dataset+notes hashe a intaktních počtech řádků vrací `noop=True` bez zápisu (ověřeno: `synced_ts`, `store_meta` i mtime souborů beze změny); `feedback_sync` přepisuje jen stale cíl (P0 vs eval vs SQLite) a při beze změny vrací `noop=True`, `written={}`. `sync` předává přednačtený event store (`events`/`games`) → jeden build místo dvou.
- **GT-029 / cwd-independent import (anomálie nalezena při auditu):** `feedback_sync` importoval `scripts.analytics_db`, ale instalovaný venv má na `sys.path` jen `<repo>/src` (ne repo root) → mimo repo cwd `ModuleNotFoundError` a `status=partial`. Fix: explicitní repo root na `sys.path` před importem (`human_feedback.py`, `deep_history.py` — tam dříve tichý pád → prázdná historie). Ověřeno subprocess testem z cwd mimo repo + live během z `%TEMP%`.
- **P55 / P67 (žádný silent except):** bridge `_record_analytics_failure()` zapisuje selhání `ingest_report` / `sync_human_feedback` do `data/analytics_failures.jsonl`; `human_review.py` warning na stderr; `deep_history` log warning při nedostupné historii; `feedback_sync` vrací `partial` + `sqlite.ok=false` s chybou.
- **P50 (clamp signalizace):** `search` clamp `top_k` 1–50 hlásí `clamped={top_k:{requested,applied}}` + warning log; P4: `store_meta` JSON parsing přes `_meta_json` fallback.
- **Ověřeno:** 1084 testů (nové: P103 noop/zero-write, raw-note content drift bez timestampu, clamp, cwd-independent subprocess sync, notes hash identita, bridge failure sidecar); live `%TEMP%` běh: `status` stale(`notes_hash_missing`) → `sync` ok (SQLite 130/21/139, P0 beze změny) → `status` fresh/needs_review → druhý `sync` `noop=true`; `deep_history_facts` z `%TEMP%` nyní vrací reálná data (prior_games 871, T 605).

## [HUMAN-FEEDBACK-TOOL] 2026-12-29: MCP tool `lichess_human_feedback` (status / sync / search / gaps), 19. tool (bridge 0.9.3, extension 0.9.2)

- **Nový MCP tool `lichess_human_feedback` (`services/human_feedback.py`, `tools/human_feedback.py`):** jeden tenký, LLM-free povrch nad S-vrstvou (žádný nový pattern engine): `status` (read-only freshness + coverage vůči živým zdrojům, P0 `dataset_meta.json` a SQLite `store_meta` přes `dataset_sha256`; živě detekuje `review_missing` / `notes_newer_than_review`; vrací `next_actions`), `sync` (přepíše jen odvozené artefakty: P0 JSONL/JSON + SQLite `human_*` tabulky; odmítne zápis při nulovém počtu reviewovaných her; existující `eval_report.json` automaticky obnoví, `include_eval=true` ho vytvoří i bez něj), `search` (BM25 + filtry + RRF + abstence nad živými event cards, žádný stale index), `gaps` (read-only gap report). `status`/`search`/`gaps` jsou striktně read-only (nevytvoří DB soubor ani výstupní adresář).
- **Freshness kontrakty:** `evaluate_retrieval` nese `dataset_sha256` (starý `eval_report` už nelze zaměnit za aktuální); `reviews_as_list`/`dataset_meta.sources` nesou `notes_updated` (živé párování s `human_notes.updated`); `sync_human_feedback` při prázdném data dir nic nemaže (`ok=false`, `skipped=true`, `reason=no_source_data`); `human_archive_summary` vrací `schema_version` i pro dosud nesynchronizovanou DB (`synced=false`).
- **Bridge 0.9.3:** `data_dir` se odvozuje od umístění `analytics.db` (ne od rodiče `reports_dir`) — sync S-vrstvy nemůže minout správný data root při custom `reports_dir`; thready volají sync nad `dirname(analytics_path)`.
- **Dokumentace:** README, `docs/CLI_USAGE.md`, `docs/00_DOCS_CONTRACT.md`, snapshot v `docs/SESSION_HANDOFF_2026-12-27.md` aktualizovány na 19 toolů; test `test_workspace_info_uses_live_registry` 19.
- **Ověřeno:** 1078 testů (nové `tests/test_human_feedback_tool.py` — read-only status, prázdný sync guard, stale artefakty + auto-refresh eval, note drift, legacy DB bez S-layer tabulek, BM25/filtry/abstence, gaps, dispatch + registrace toolu); live `action=sync` obnovil P0 eval report (24/22, hits@5 0.8636, MRR 0.8182) a SQLite (130 notes / 21 games / 139 events); `action=status` → `state=needs_review`, `stale_targets=[]` (3 hry bez review: `LD0Mleag`, `a0jzGwl3`, `fvYd1s4j`).

## [SQLITE-ARCHIVE v2] 2026-12-29: SQLite archiv jako perzistentní výzkumná vrstva (bridge 0.9.2, extension 0.9.2)

- **`data/analytics.db` Archive v2 (`scripts/analytics_db.py`, `ARCHIVE_SCHEMA_VERSION = "2"`):** stávající engine projekce (`games`, `flags`, `patterns`, `phases`, `narratives`, `pattern_catalog`) rozšířená o clock/eval pole ve `flags`: `wp_loss`, `clock_remaining_s`, `time_spent_s`, `motif`, `eval_before_mover_cp`, `eval_after_mover_cp`, `played_rank`, `prev_move`, `patterns_json` (všechny patterny tahu; `pattern_id` zůstává první), `unclassified_reason`; indexy `idx_flags_class`, `idx_flags_pattern`.
- **S-vrstva v SQLite (`human_notes`, `human_games`, `human_events`, `store_meta`):** tenká joinovatelná projekce `data/human_notes/` + `data/human_review/` + P0 event store; klíč `(game_id, color, ply)`, `dataset_sha256` shodný s P0 `dataset_meta.json`; `stale_review` / `stale_reason` freshness guard (`review_missing`, `notes_newer_than_review`); `store_meta` nese `archive_schema_version`, čas syncu, počty a seznamy stale/unreviewed. Full report JSON zůstává na disku jako source of truth.
- **Automatický sync (`sync_human_feedback`):** bridge po dokončení jobu, `/analytics/ingest`, dedup cesta i `POST /games/{id}/notes` (best-effort, nikdy neshodí request); `scripts/human_review.py` po zápisu review do `<data>/human_review/`; CLI `scripts/analytics_db.py --sync-human` / `--rebuild --sync-human`. Nový read-only endpoint `GET /analytics/human` (`human_archive_summary`).
- **Ověřeno:** 1068 testů (enriched flags, sync archive, idempotence, stale review, duplicate raw note, notes POST → DB, review CLI → DB, `/analytics/human`); live DB: 909 game rows, 6641 flags, 130 human_notes (116 move + 14 game, 21 her), 139 human_events (117 flagů, 103 s poznámkou), 3 unreviewed.

## [UX-T1B + CODEBOOK v1] 2026-12-28: top time-spend tahy v dashboardu, kódovník AUTO_SCRIPT / ENGINE_UNDERSTANDING / CALCULATION_NARROWING (bridge 0.9.1, extension 0.9.2)

- **Bridge 0.9.1 (`/games/{id}/clocks`, `clock_timeline_for_game`):** read-only measured clock timeline z `data/pgn_cache/<id>.clocks.pgn` (SAN, mover_color, `time_spent_s`, `clock_remaining_s`); žádné dopočítané hodnoty, chybějící clock = `clock_data_unavailable` / vynechaný řádek.
- **Extension 0.9.2 (dashboard):** `background.js` `clocksGet`; `report.js` načte clocks (`loadGameClocks`) a v panelu „Moje poznámky ke hře“ zobrazí sbalitelný blok **Top časové investice** (top 3 tahy hráče dle `time_spent_s`, label `6...Be6 · 41 s · unflagged · bez poznámky`); klik = `select(ply)` + focus do editoru. Pure helper `buildTimeBudget` v `notes-tier1.js`; `top spend` tahy jsou nyní v dashboardu identifikovatelné a anotovatelné.
- **Codebook LLM v1 (`services/human_review.py`):** přidán `calculation_narrowing` (oddělený od `affect_emotional`), `auto_script` (AUTO_SCRIPT / P10), `engine_understanding` (autor nechápe engine verdikt/refutaci, např. `mhvhm 18 9...Bd5`); `CODEBOOK_VERSION = "v1"`. Handoff kódovník 0.2 aktualizován (CALCULATION_NARROWING vs AFFECT, AUTO_SCRIPT, ENGINE_UNDERSTANDING).
- **Ověřeno:** nové testy clock timeline, `/clocks` route, codebook v1, buildTimeBudget; plná fast pytest sada.

## [UX-T1A + RETRIEVAL-P0] 2026-12-28: persistentní draft, coverage/gap navigace, export notes; read-only human-feedback retrieval P0 (bridge 0.9.0, extension 0.9.1)

- **Extension 0.9.1 (UX Tier 1A, `extension/notes-tier1.js`, `report.js`, `report.html`, `report-modern.css`):**
  - persistentní drafty v `chrome.storage.local` (`lcb.noteDraft.v1:<gameId>`, debounce 400 ms, flush na `pagehide`/`visibilitychange`, restore po reloadu, race guard při uložení; draft se nikdy neukládá do `human_notes_v1` na server);
  - coverage badge `Poznámky: X/Y flagů (%) · herní ✓/–` počítaný stejně jako `human_review` (flagy hráče dle POV; poznámky na neflagových tazích se do flag coverage nepočítají);
  - sbalitelný seznam chybějících flagů (priority: mistake/blunder → B/T → ostatní), klik = `select(ply)` + focus do editoru, tlačítko „Další neanotovaný“ + klávesa `n` mimo inputy;
  - export aktuálního `human_notes_v1` do JSON (`jsonDir`) a čitelného Markdown (`mdDir`) přes existující download složky; PGN export odložen (nemá kompletní PGN v report datech);
  - minimální HTML delta (jeden toolbar + `<details>` blok), dynamické řádky jen přes `createElement`/`textContent`, žádné LLM volání v authoring surface.
- **P0 read-only retrieval (`services/human_feedback_retrieval.py`, `scripts/human_feedback_retrieval.py`):**
  - event store z `human_review × reports × pgn_cache` (fakta / tvrzení autora / interpretace odděleně; flagy, non-flag poznámky i top-spend unflagged `time_budget` karty);
  - BM25 nad autorským textem + deterministickými faktickými tagy, strukturované filtry, RRF, abstention (`no_token_overlap`/`empty_query`/`no_filter_match`), case-card výstup;
  - read-only `gap_report.json` (56 flagů / 47 komentovaných / 9 mezer na 7 hrách) a leave-one-game-out `eval_report.json` s proxy labely + negativními abstention kontrolami; `events.jsonl`, `games.jsonl`, `dataset_meta.json` v `data/human_retrieval/`;
  - bez zásahu do deterministické pipeline, narrative kontraktu a bez trénování modelů.
- **Ověřeno:** nové testy `tests/test_human_feedback_retrieval.py` + `tests/test_notes_tier1.py`; `node --check` na `notes-tier1.js`/`report.js`; plná fast pytest sada.

## [HUMAN-NOTES] 2026-12-28: S-vrstva (lidský komentář) — capture, human review, PATTERN v1.8 (bridge 0.9.0, extension 0.9.0)

- **S1 capture (`human_notes_v1`):** nová služba `services/human_notes.py` + `schemas/human_notes_v1.json`; bridge `GET/POST /games/{id}/notes` (token, origin, `GAME_ID_RE`, limit 16 kB, atomický zápis `data/human_notes/{gameId}.json`); poznámka ukotvená k `ply + san + uci`, `written_after_analysis`, server-side `engine_snapshot` z aktuálního reportu (class, cp_loss, wp_loss, best, eval before/after, run_id, source_report) — párování přežije reanalýzu. Upsert dle ply/id, prázdný text = smazání, validace a `notes_store_corrupt` bez tichého přepisu.
- **Extension 0.9.0:** `background.js` `notesGet`/`notesSave`; `report.js` per-move pole „Můj komentář k tahu“ v `#detail` (textarea, Uložit / Ctrl+Enter, stavy Uloženo/Neuloženo/Ukládám/chyba, drafty při přepínání tahů) + panel „Moje poznámky ke hře“; `notesGet` při otevření reportu, bez LLM volání, bez `innerHTML`.
- **S2 human review (`human_review_v1`, offline):** `services/human_review.py` + `scripts/human_review.py` — deterministický join notes × report × PGN, validace číslovaných tahů v textu (`python-chess`: legalita, shoda s odehraným / engine best), identita tahu (san/uci vs PGN), shoda snapshotu s reportem, metriky `comment_coverage`, `commented_any_share`, `uncommented_flagged_plies`; volitelný `--llm` s fail-closed validátorem (verbatim citace, kódovník `v0`, žádné „pattern“, každý komentovaný tah právě jednou; při selhání zůstane deterministický výstup + `llm_error`).
- **PATTERN metodologie v1.8:** S-vrstva (self-report) jako paralelní stream: univerzum `commented_moves` bez liftu (`no_human_control`), S-levels S0–S3, human seed v discovery loopu, protokol §5.6, §11.8 riziko self-reportu, roadmapa S1–S4 (S1/S2 hotové). Docs budget 322 → 335 kB (`verify_docs_trimming.py`). Aktualizovány `05_LLM_NARRATIVE_COACHING.md`, `04_BROWSER_ADDON_PLAN.md` (§13.19), `COMPACT_JSON_FOR_LLM.md`, handoff, README/README_en.
- **Ověřeno:** `pytest` 1052 passed / 18 deselected (nové `tests/test_human_notes.py` 13, `tests/test_human_review.py` 4, +1 extension static), ruff/mypy PASS (92 souborů), docs trimming PASS, bridge-version PASS (0.8.2/0.8.6 → 0.9.0/0.9.0), node --check PASS, headless harness (preload + save note „Uloženo“, game note), reálný `human_review.py` na WiRmSpup (6 notes, coverage 0,6667, 6 tokenů `played_match`). Žádné live LLM volání; nové bridge endpointy vyžadují restart bridge, extension reload.

## [EXT-MOMENT-4] 2026-12-27: rychlost animace v nastavení, průsvitné šipky, OpenRouter overflow modely, komentář tahu, prio navigace (bridge 0.8.2, extension 0.8.6)

- **Rychlost animace figur (options):** `animSpeed` v `chrome.storage.local`, select „Rychlost animace figur (slide v reportu)": `slow` = − (380 ms slide / 1600 ms krok), `normal` = výchozí (210 / 1100 = původní), `fast` = + (110 / 720). `options.js` DEFAULTS + load + save; `report.js` `ANIM_SPEED` + `applyAnimSpeed()` (čte se při načtení reportu vedle `boardSize`), škáluje slide i tempo automatického přehrávání. Harness: `slide:f2@210` / `@380` / `@110`.
- **Šipky průsvitné:** `ARROW_OPACITY = 0.6` (dřív 0.9) pro tělo, hlavu i krátké šipky; jemnější drop-shadow. Figury pod šipkami jsou čitelné.
- **OpenRouter overflow (vyčerpaný OpenCode Go):** katalog profilů přesunut z `narrative_pipeline.py` do nového `services/narrative_profiles.py` (re-export zachován, `PROFILE_DEFINITIONS` je stejný objekt) a **není v `_contract_source_hash`** – přidání modelu už neinvaliduje narace. Přidáno 8 OpenRouter profilů (ID ověřena v `openrouter.ai/api/v1/models`, 2026-12-27): `glm_or` (z-ai/glm-5.3-flash), `glm_free` (z-ai/glm-5.3:free), `gemini_flash` (google/gemini-3.8-flash), `gemini_lite` (google/gemini-3.1-flash-lite), `qwen_flash` (qwen/qwen3.8-flash), `kimi_flash` (moonshotai/kimi-k3.2-flash), `mistral_flash` (mistralai/mistral-5-flash), `grok` (x-ai/grok-4.3). `deepseek/deepseek-v4.1-flash-1214` přes OpenRouter záměrně ne (docs/05: trasa spálí 5000 tokenů reasoningem). Nové profily jsou katalogově ověřené, bez live smoke. **Důsledek přesunu:** source hash `narrative_pipeline.py` se jednorázově změnil → staré narration cache řádky se přegenerují (jako D71); další změny katalogu už cache neinvalidují.
- **Text:** „Narace k momentu" → **„Komentář tahu"** (aria-label „Komentář k tomuto tahu").
- **Quick-nav:** `Kritické zlomy` a `Rozbor` mají `class="nav-key"` – akcentní pilulka (tečka, rámeček, podklad, tučné) v klidu i při aktivním `aria-current`.
- **Beze změny:** `game_full` 1.0, bridge 0.8.2, prompt/fact pack/validátor.
- **Testy:** `tests/test_narrative_pipeline.py` +1 (8 overflow profilů, katalog mimo contract hash), `tests/test_extension_background.py` +2 a rozšířené testy (anim speed options+report, prio nav, průsvitné šipky, text Komentář tahu). 1034 passed / 18 deselected; ruff/mypy PASS (90 souborů).

## [EXT-MOMENT-3] 2026-12-27: flag = pozice po tahu + reálný slide (bez ducha) (bridge 0.8.2, extension 0.8.5)

- **Duch odehraného tahu odstraněn** (`ghostMovePreview`, `GHOST_MS`, `.board-ghost`): DEV NOTES ho zamítly jako duplicitu šipky. Žádná poloprůhledná figura se už nepřidává.
- **Flag používá stejný pohyb jako linie:** po výběru flagovaného tahu (i tahu bez PV) se deska překreslí na pozici **po odehraném tahu** a figura sjede z `fen_before` na cíl stejným `animateBoardTransition` jako krok linie; šipka odehraného tahu (barva závažnosti) i zelená šipka nejlepšího tahu zůstávají, oba čtverce tahu mají rámeček barvy flagu. Hlavička desky: `pozice po tahu · 12… Qxf2+` (`#board-mode`).
- **Stav hráče `index = -1` = flag view (`flagFen`), `0` = „před tahem" (`fen_before`), `1..n` = kroky linie.** `před tahem` token / `Na začátek` / `0` vrátí figuru zpět na `fen_before` (slide vzad); odtud `.`/`Další` spustí linii (u prohry přijde královna zpět na g2 a střelec bere f2 – dvě figury najednou přes FEN diff). `Přehrát` z konce začne od flag view → „před tahem" → kroky; `Předchozí` je zakázané na `-1` i `0` (`stepPv(delta)`).
- **Poznámka pod grafem** (`renderNote`) aktualizována: deska už není „statický replay z fen_before".
- **Beze změny:** `game_full` 1.0, bridge 0.8.2, barvy/šipky z 0.8.4, panel Kritické zlomy.
- **Ověřeno (headless Chrome harness):** `data-anim-select` = `slide:f2` (flag slide), `step 0` → `slide:g2` (návrat), `step 1` → `slide:f2,slide:g2` (střelec d4→f2 + královna f2→g2), `ply 57` bez PV → `slide:e1`; hlavička `pozice po tahu` / `pozice před tahem` / `linie`; screenshoty `r4_flag*.png`, `r4_step1.png`, `r4_before.png`. Testy: `tests/test_extension_background.py` upraven (ghost odstraněn, flag view + `stepPv` + `board-mode`).

## [EXT-MOMENT-2] 2026-12-27: barvy chyb, polish šipek, pohyb figur, úklid metatextu (bridge 0.8.2, extension 0.8.4)

- **Barva odehraného tahu podle závažnosti (`report.js`):** `CLASS_ARROW_COLOR` (sdílí paletu s legendou grafu) – nepřesnost tyrkysová, chyba oranžová, hrubá chyba červená; modrá jen pro tah bez chyby, zelená zůstává nejlepší tah enginu. Rámeček posledního tahu (`--sq-last-color`) má stejnou barvu. Legenda pod deskou přepsána.
- **Polish šipek:** šipka je nyní round-capped tělo + trojúhelníková hlava (polygon) dle Chessgroundu (`svg.ts`: `<line>` + marker se špičkou na cíli), bez kroužku přes cílovou figuru; jemný `drop-shadow`. Kratší (knight) tahy mají fallback linku.
- **Pohyb figur (Lichess-style slide, Web Animations API):**
  - přehrávač linie: mezi kroky se posune figura, která se pohnula (`animateBoardTransition(prevFen, nextFen)` – FEN diff, páruje zmizelé/vzniklé figury stejného druhu; rošáda = král + věž, braní = jen braný tahající kámen, vzad i reset = rewinding přesunu);
  - výběr flagovaného tahu: na statické desce `fen_before` přejede poloprůhledný duch odehraného tahu (`ghostMovePreview`) a na cíli zmizí (pozice i šipky zůstávají čitelné); úvodní načtení stránky je bez animace;
  - `prefers-reduced-motion: reduce` animace vypne (`boardAnimationsAllowed()`); bez WAAPI se nic nespustí.
- **Úklid metatextu u „Linie enginu":** pryč je „Nejlepší linie" v hlavičce, počítadlo „krok 0 z 5", věta „Narace k tomuto tahu není k dispozici…" i „Rozbor tento tah samostatně nezmiňuje…". Hlavička = jen „Linie enginu"; stav pro čtečky je `sr-only` (`aria-live`), viditelný text zůstává jen u zkrácené linie (`Sestaveno x z y tahů linie`) a u chybějící PV (`PV není v datech timeline`).
- **Beze změny:** `game_full` 1.0 ani bridge (žádná data navíc); animace v minideskách panelu Kritické zlomy byla zamítnuta.
- **Testy:** `tests/test_extension_background.py` +2 statické regresní testy (barvy + hlava šipky + sq-last-color; pohyb figur + ghost + reduced-motion), upravený test odstraněného metatextu. Headless Chrome harness v temp: `slide:` animace ověřeny pro pěšce, krále, rošádu (`slide:f8,slide:g8`) i ghost (`data-anim-select="ghost"`), screenshoty ve fázi letu.

## [EXT-MOMENT] 2026-12-27: kritické zlomy jako přehratelná linie + narace k tahu (bridge 0.8.2, extension 0.8.3)

- **Nová pole `game_full` 1.0 (aditivní, volitelná):** `plies[].best_pv` (naměřená rank-1 linie z `engine_lines`, SAN od nejlepšího tahu) a `plies[].played_pv` (linie odehraného tahu, jen když byl v MultiPV okně). Prázdná/chybějící linie se vynechá, nikdy se nedopočítává (`services/timeline.py:_engine_pv_fields`); validace 1..12 neprázdných SAN, `schemas/game_full_v1.0.json` doplněno. Ze starých cache se PV nevyrobí.
- **Extension 0.8.3 (`report.js` + `report.html`):** pod kartou flagovaného tahu je nový blok `#moment` ve volném místě pravého sloupce: (1) narace k právě vybranému tahu (odstavec z LLM rozboru přiřazený k flagovanému tahu, který popisuje; fallback = nejlepší linie enginu s poznámkou), (2) přehrávač linie na hlavní desce: tahy PV se aplikují sekvenčně z `fen_before` (GT-075/P59), šipka + rámeček posledního tahu, tokeny, přepínání Nejlepší/Odehraná linie, Přehrát/Pauza. Klávesy `,` `.` krok, `mezerník` přehrát, `0` začátek; `←/→/Home/End` dál přepínají flagované tahy.
- **Kritické zlomy:** karta minidesky nese náhled `best_pv` a tlačítko „Přehrát linii“ (zobrazí tah a spustí přehrání). Klik na kartu dál jen vybere tah (beze změny chování).
- **Rozbor (sekce Trenérský rozbor):** parsování tahů zvládá i typografickou elipsu (`12… Qxf2+`); text se nemění.
- **Bez LLM volání:** narace se čte jen z již existujícího rozboru nebo bridge cache; nic se nedogenerovává. Struktura promptu, fact pack, validátor ani cache identita beze změny.
- **Testy:** `tests/test_game_full.py` (+4: projekce `best_pv`/`played_pv`, absence mimo MultiPV, prázdná linie, validace + JSON schema), `tests/test_extension_background.py` (+1 statický regresní test přehrávače). Headless Chrome harness v temp (mimo repo) ověřil krok 0/2/5, přepnutí linie, klávesy i fallback bez narace.

## [AUDIT-FIX] 2026-12-27: publication gate, deep cache freshness, unknown outcome, motif claim audit (prompt 3.2, fact pack 3.4, validátor 3.0, claim audit 0.3, bridge 0.8.2, extension 0.8.2)

- **P1 publication gate (GT-138 / P123):** jedna sdílená `narrative_publication()` / `narrative_is_publishable()` v `services/narrative_v2.py`; `find_narrative()` (report-file fallback) i `generate_narrative()` ji používají stejně. Report s `format_valid=false` a hard violations se jako cached narrative nevydá (zůstává diagnostickým artefaktem); soft-only warningy zůstávají publikovatelné. DB cache řádky vznikají jen přes `generate_narrative` gate.
- **P1 deep cache freshness (GT-139 / P58):** `deep_facts_hash()` (hash přesného deep-fact snapshotu včetně historie a `NARRATIVE_DEEP_FACT_VERSION`) je v `llm.narrative_identity.deep_facts_hash`; bridge pro deep očekává přepočtený *aktuální* hash (report flagged_moves/PV + `analytics.db` historie dle profilu `hist=1/0`, sdílený `services/deep_history.py`). Změna historie, deep PV/snapshotu nebo `NARRATIVE_DEEP_FACT_VERSION` = cache miss. `deep_facts.py` je v `_contract_source_hash`; source hash změna invaliduje staré identity.
- **P2 unknown outcome (GT-137 / P122):** `validate_outcome_claim()` při `result='*'`/neznámém výsledku blokuje tvrzení o výhře/prohře/remíze (`outcome_unknown:result_not_known`), hmotná tvrzení („vyhrál jsi věž“) zůstávají povolená. `critical_claim_claims()` bere `unverifiable` outcome jako kritické (`claim_outcome:unverifiable`).
- **P2 motif ownership (GT-140 / P124):** `narrative_claims` nově auditoval roli vlastníka motivu (`executed`/`missed`/`allowed`) proti faktům `tactic.<ply>.<role>.<motif>`; swapped role je `contradicted`/`unsupported` (`claim_motif:<motif>:<role>`), hrozba/možnost jako hotový zisk je `claim_motif_threat:<motif>`. `NARRATIVE_CLAIM_AUDIT_VERSION` 0.3.
- **P2 assurance level:** `llm.narrative_pipeline.validation_profile` = `compact_textual` (compact) / `deep_claim_audited` (deep včetně claim auditu); bridge ho vrací u cached/generated/report odpovědí, extension ho zobrazí v meta řádku a `data.publishable === false` nikdy nezobrazí jako hotový rozbor ani nenabídne export.
- **Testy:** 1024 passed / 18 deselected; nové regresní testy: publication gate fallback + soft-only, deep cache miss při změně historie / PV snapshotu / deep fact version + deep report fallback, unknown outcome validátor+claim gate, motif role swapy a threat→gain, extension publishability/assurance. Validátor 3.0 → všechny staré narration cache řádky invalidovány (contract identity).

## [DOCS-TRIM] 2026-12-27: current-state sync, archive stale snapshots, P127/P128 gate

- Nový jediný CURRENT STATE + autoritativní verzový snapshot: `docs/SESSION_HANDOFF_2026-12-27.md` (HEAD `d4d91a6`, D71, 1012 passed / 18 deselected, ruff/mypy PASS 88 files, bridge/extension 0.8.1, compact 3.0 / detailed 1.2 / cross-game 1.4 / `game_full` 1.0, prompt 3.2 / fact pack 3.4 / validátor 2.9 / vector 0.4 / deep 1.1 / blueprint 1.1 / claim audit 0.2, KB 1.1).
- Archivace bez mazání (`git mv` / `Move-Item`, integrity snapshot count+bytes, P84–P89, P4): `docs/SESSION_HANDOFF_2026-12-23.md` → `_ARCHIVE/` se `SUPERSEDED` bannerem; 4 `.session/` snapshoty → `_ARCHIVE/.session/`; lokální ignored `.ai_state.json` (D64 snapshot) → `_ARCHIVE/.ai_state.json` a nový čistý `.ai_state.json` na D71.
- Oprava stale navigace a verzí v `00_DOCS_CONTRACT`, `01_EVIDENCE_DIGEST`, `03_ASPIRATIONAL_ROADMAP`, `05_LLM_NARRATIVE_COACHING`, `AUDIT_INTEGRATION`, `CLI_USAGE`, `PATTERN_DISCOVERY_METHODOLOGY`, `README.md`, `README_en.md` (P128 / GT-144: jedno číslo na jednom místě, ostatní odkazují).
- `scripts/verify_docs_trimming.py` rozšířen o mechanický P127/P128 gate: jediný aktivní dated handoff, nejnovější datum vs `_ARCHIVE/`, `SUPERSEDED` banner, navigační ukazatele a porovnání verzového snapshotu s runtime konstantami (`VERSION`, `manifest.json`, `NARRATIVE_PROMPT_VERSION`, `NARRATIVE_FACT_PACK_VERSION`, `NARRATIVE_VALIDATOR_VERSION`, `NARRATIVE_VECTOR_VERSION`).

## [NARRATIVE-REVIEW] D71: outcome gate, motif roles, clean fact pack (prompt 3.2, fact pack 3.4, validator 2.9)

- Fixed: inverted result in natural word order ("partii jsi prohrál") passed the gate; "vyhrál jsi věž" was read as a game result.
- Fixed: fact pack carried tokens the validator rejects (Flagované, Hypotetická, uppercase result); typo "figurře"; tie shown as "most errors".
- Fixed: motif lines now carry role and numbered move; fork lists only check/winning targets; defended target is not "nechráněná"; max 6 motif lines.
- Fixed: editor output is rejected when it adds hard violations; retry compares (hard, total) and keeps the full limit unless too_long.
- Added: Czech piece notation gate, violation hints for the editor, vector/claims in the contract source hash.
- Cache: all v2 narrative cache rows are invalidated by the version bump.
- Integration follow-up: empty `best_move_san` no longer produces „Správný tah správný tah“; editor is accepted only when its hard-violation set is a subset of the draft's (cannot swap one hard error for another); `pyproject.toml` pins `mcp>=1.0.0,<2`; D71 docs trimmed to keep docs budget PASS.
- Live D71 verification (same 3 games × compact/deep, OpenCode Go / deepseek-v4.1-flash, deep 150 s, max_tokens 12000): **6/6 OK**, all `format_valid: true`, `claim_violations: []`, deep `editor_skipped: true` 3/3, Ø wall 45,3 s. First run exposed one fCC deep reasoning exhaustion (12 000 reasoning tokens, empty content, twice); prompt rule "nejvýše jeden tah a jedno číslo na větu" was too rigid and was relaxed to short clear sentences without needless repetition, after which fCC deep passed in 34,3 s. Outputs: `*_d71_20261226.md` in LLM-analytics, `data/narrative_gold_submissions_d71_20261226.json` + `data/gold_d71_20261226/`; D66/D69/D70 artifacts untouched.

## [STORYTELLING-PATCH] - 2026-12-26

D70 handoff patch po D69 evaluaci (navazuje na live fix commit `9ab9cf6`): prompt **3.1**, fact pack **3.3**, validátor **2.8**, blueprint 1.1, vector 0.4; bridge/extension 0.8.1. Bez změny deterministických dat, engine, compact 3.0, UI kontraktu.

- **Ověření handoffu:** tvrzený `result_perspective_mismatch` u fCCfpmUi (0-1, black) je **false positive** — 0-1 znamená výhru černého, `player_outcome("0-1","black")=="win"`, `validate_outcome_claim` vrací `[]`, narace „Partii jsi vyhrál“ je správně; přidán regresní test. Skutečná chyba byla `what_worked`/`Nejpevnější fáze`: počítalo se z raw ACPL s matovým outlierem (fCC: endgame raw 1802 → capped 7.2; opening 28.7), takže fCC označil zahájení. Nový `best_phase_key(phase_stats, phases_capped)` v `narrative_vector.py` použit i v `coaching_single_game.py`; prompt 3.1 vyžaduje shodu s řádkem „Nejpevnější fáze“ (capped ACPL) a počtem chyb. fCC nyní endgame, l0jW opening, 62Qb middlegame.
- **Epistemic vaty / generic:** `narrative_v2.py` validátor 2.8 chytá `fakta nepopisují/neuvádějí/neobsahují/neříkají/nedokládají...` jako `boilerplate:epistemic_disclaimer`; prompty compact/deep/editorů 3.1 zakazují omluvné věty o chybějících údajích (a deep vyžaduje alespoň 3 různé tahy s číslem tahu). `generic:*` se flaguje jen ve větě bez ukotveného čísla/tahu (D69 l0jW „Celkově jsi měl 25…“ už ne). Soft-only draft má `editor_skip_reason="soft_warning_only"` místo `clean_draft`.
- **Diagnostika a čas:** `llm.output_diagnostics` loguje `output_tokens`, `reasoning_tokens`, `report_chars`, `output_tokens_per_char`; explicitně vybraný provider obejde soft negative cache (hard 4xx/402/410 zůstávají), aby timeout neshodil následující hru; deep budget 120→150 s, bridge timeout 150→180 s, editor cap 60→90 s (fCC deep potřeboval ~60 s draft + ~60 s editor/retry).
- **D70 rerun:** 3 hry × compact/deep **6/6 OK**, `format_valid: true` všude, `claim_violations: []`, epistemic vaty 0, deep editor skip 3/3 (`clean_draft`). D69→D70 Ø wall 43,1→36,2 s (62Qb compact 78,8→51,5 s, fCC deep 48,8→22,2 s; l0jW deep 25,6→52,0 s, l0jW compact 14,7→26,9 s). Jeden přechodný timeout providera u l0jW deep při prvním D70 běhu (87 s) → dobeh 52 s OK. MD `*_d70_20261226.md` v LLM-analytics (D66/D69 netknuté), gold `data/narrative_gold_submissions_d70_20261226.json` + `data/gold_d70_20261226/` (6 per-run, raw, self_corrections D70-1..7).
- **Testy/gates:** `test_narrative_v2.py`, `test_narrative_vector.py`, `test_narrative_pipeline.py`, `test_compact_tool.py`, `test_bridge.py`, `test_provider_health.py`, `test_evaluate_narrative_gold.py` upraveny/rozšířeny; **995 passed / 18 deselected**; ruff/mypy/docs budget/bridge-version PASS.

## [LIVE-D69-TEST] - 2026-12-26

D70 živý test D69 narací na 3 nových Lichess hrách (`fCCfpmUi` black, `l0jWCLVt` white, `62QbFGNH` white) × compact/deep; během běhu odhalené bugy opraveny (bridge/extension zůstává 0.8.1, prompt 3.0 / fact pack 3.2 / validátor 2.7 beze změny).

- **Výsledek:** **6/6 OK** (formát, claim audit deep bez violations; `l0jWCLVt` deep jen soft `generic:celkově` → `format_warning`, bridge publikuje). Časy LLM 14,7–78,8 s (62QbFGNH compact reasoning 9 314 output tokenů), 5/6 bez editoru (`editor_skipped=true`), celý test ~4 min. Nové MD v `C:\\Users\\PC\\Downloads\\chess\\LLM-analytics\\*_d69_20261226.md` (metadata), gold `data/narrative_gold_submissions_d69_20261226.json` + `data/gold_d69_20261226/*.gold.json` (self_corrections SC-1..SC-6). Staré D66 soubory netknuté.
- **SC-1 reasoning:** `deepseek-v4.1-flash` spálil `max_tokens=5000` na reasoning (3/6 prázdný obsah, 30 s wasted) → default `LLM_MAX_TOKENS` **12000** (`llm_client.py`).
- **SC-2 cold cache:** `l0jWCLVt` (110 půltahů) v `--mode fast` engine 40 s partial (necachuje se), pak narace znovu engine 40–57 s a bez LLM budgetu → bridge narativní subprocess vždy `--mode deep` (120 s/85 s engine), timeout **150 s** pro oba; kompletní analýza sezacachuje.
- **SC-3 negative cache:** timeout v compact retry zablokoval deep na 60 s (`negative_cache`) → `SOFT_TTL_S` 60 → **15 s** (hard 4xx/402/410 beze změny).
- **SC-4 budget:** retry timeout se půlil (`llm_timeout/2`) a deep draft měl jen 50 % → retry čerpá celý zbývající budget, deep draft **60 %** zbývajícího času.
- **SC-5 metadata:** `timings.deadline_s` bral cached analysis deadline (75) místo požadovaného (120) → používá předané `deadline_s`.
- **SC-6 harness:** runner po DONE visel kvůli persistent engine vláknům → `close_engine()` v `finally`/atexit.
- **Artefakty:** `data/narrative_gold_submissions_d69_20261226.json` (schema `narrative_gold_submissions`, 6 narratives, `self_corrections`), 6× `data/gold_d69_20261226/d69-0X_{game}_{color}_{depth}.gold.json`, raw snapshoty `data/gold_d69_20261226/raw/`; runner `data/run_d69_3games_2026-12-26.py` (gitignored).
- **Testy/gates:** upraveny `test_bridge.py` (150 s/deep mode oba), `test_provider_health.py` (soft TTL ≤15 s); **991 passed / 18 deselected**; ruff/mypy/docs budget/bridge-version PASS.

## [STORYTELLING] - 2026-12-26

D69 implementace storytelling handoffu po ověření proti kódu (část nálezů byla z D66 už opravena D67/D68): kauzální vyprávění v promptu **3.0**, fact pack **3.2**, validátor **2.7**, deep blueprint **1.1**; vector **0.4**, bridge/extension **0.8.1** beze změny.

- **Prompt 3.0 (`narrative_v2.py` + editor prompty):** compact i deep vedou k příběhu o jedné příčině (kauzální oblouk stav → protože/tudíž následek → ale komplikace/zlom → tudíž výsledek), zakazují chronologický výčet přes „a potom“ a obsahují stylový vzor bez konkrétních tahů. Zachovány grounding limity, nadpisy, tykání, obecný návyk Když/tak + Cvičení (10 minut). Z promptů odstraněny negativní výčty zakázaných frází a slova „hypotéza“/„Kontrola:“ (priming); deep blueprint 1.0 → 1.1.
- **Fact pack 3.2 (`narrative_vector.py`):** historie bez „hypotéza, ne diagnóza“, vzorce bez „hypotézy“ a „flagovaných tahů“ („nepotvrzené z jedné partie“, „tahů mělo pojmenovaný vzorec“); „sloupec“ už D66.
- **Validátor 2.7:** `jargon:soubor`, `jargon:flagovany`, `jargon:hypoteza`, `self_logging:kontrola:`; retry hint pro jargon.
- **Editor gate (`narrative_pipeline.py`):** editor jen na tvrdé chyby (claim audit, formát, boilerplate/jargon, specificita, habit); měkké `too_long`, `ungrounded_number`, `generic` editor nespouští.
- **Testy/gates:** `test_narrative_v2.py`, `test_narrative_vector.py`, `test_narrative_pipeline.py`, `test_compact_tool.py` rozšířeny; **991 passed / 18 deselected**; ruff/mypy/docs budget/bridge-version PASS. Live LLM běh nespouštěn (ověřit na 1 compact + 1 deep).

## [EXT-NARRATIVE-FIX] - 2026-12-26

D68 oprava narativní generace v extension (bridge/extension **0.8.1**); kontrakt prompt/validátor zůstává 2.6, vector 0.4, fact pack 3.1. GT analogie: GT-114/P106 (identita přes popisek), GT-113/P104 (dvě pravdy), GT-074/P58, GT-049/P34, GT-087/P13, GT-005/P5, GT-002/P2.

- **Příčina „funguje jen někdy“ (root cause):** cache identita se nikdy neshodovala. `engine_policy` v DB byl vždy `d14n150k_hash_unknown_cache` (cache-loaded coach výstup), kdežto expected z reportu `d14n150k_h128_live`; deep navíc `narrative_profile` bez `|hist=1` a `input_facts_hash` z deep faktů vs reportového vektoru; pro depth ≥16 `analysis_run_id` počítal `mode=fast` proti reportu z `mode=deep`. Generování tedy mohlo uspět, ale po reloadu GET vrátil `not_generated` a další kliknutí platilo nové LLM volání.
- **Fix identity (jeden zdroj):** `narrative_engine_policy_key` → kanonický token `d14n150k` (bez provenance labelu); `narrative_profile_cache_key` (`|hist=` pro deep) používají bridge i `coaching_single_game`; deep expected neporovnává `input_facts_hash` (deep facts/history v reportu nejsou); `analysis_run_id` bere run_id reportu a přijímá fast/deep policy.
- **Compact async + budgety:** extension routuje **compact i deep** přes `/jobs` (žádný synchronní fetch s 28 s limitem); bridge subprocess timeouty 95 s (compact) / 150 s (deep), frontend poll 240 s; deep coach `--mode deep` (deadline 120 s), compact LLM budget = zbytek deadline místo 25 s (retry se vejde); editor cap 60 s zůstává. DB před opravou: od promptu 2.5/2.6 nula compact narací, jen 3 deep.
- **Diagnostika:** `background.js api()` přenáší `detail`; degraded coach hlásí `reason` + provider errors; selhané pokusy (worker i GET) se zapisují do JSONL sidecaru `narrative_failures.jsonl` vedle `analytics.db`; README chyby v UI ukáže důvod; `_narrative_locks` je per-game místo globálního; GET compact dostává `env_extra` i pro default profil.
- **Testy/gates:** `tests/test_bridge.py`, `test_narrative_pipeline.py`, `test_extension_background.py` rozšířeny (roundtrip identity compact/deep, timeouty, chybový detail, JSONL log); **990 passed / 18 deselected**; ruff/mypy/docs budget/bridge-version PASS.

## [NARRATIVE-PERF] - 2026-12-26

D67 po analýze 3 D66 výstupů: opraven falešný claim audit `prev_move`, editor timeout/retry a prompt **2.6**; vector **0.4**, fact pack **3.1**, validátor **2.6**. Compact 3.0, UI ani bridge/extension 0.8.0 se nemění.

- **Příčina falešných retry (potvrzeno):** `narrative_claims` whitelistoval `move_label`/`best_move_san`, ale ne číslovaný `prev_move`; deep 1L5q27yW hlásil `claim_move:10... Qxe4`, `claim_move:11... Be7`. To spustilo druhá LLM volání (compact 84,8 s / 12 247 out tokens), editor a timeout (deep 181,2 s). Fix: `turning.<ply>.prev_move_label` (`10... Qxe4`), render a `_allowed_moves` fallback; ověřeno, že `10... Qxe4`, `11... Be7`, `13... bxc3` už nepadají.
- **Nákladové guardy:** `EDITOR_MAX_TIMEOUT_S = 60`; `run_narrative_pipeline` vrací `editor_skipped`, `editor_skip_reason`, `editor_gate_violations`; coaching je publikuje v `llm.narrative_pipeline` a po přijatém retry ukládá stages z retry pokusu. Tokenové extrémy byly součtem opakovaných volání, ne jednoho callu (jednorázový QIhFaptE: compact 2 663 tokenů/21 s, deep 4 601/35,6 s). `max_tokens=12000` byl one-off override starého srovnávacího běhu (default 5 000); OpenCode Go už posílá `reasoning_effort: "low"`. Plošné snižování max_tokens ani numerický effort se nezavádí.
- **Prompt 2.6 / validátor 2.6:** výsledek přirozeně bez uppercase `VÝHRA/PROHRA/REMÍZA`; bez metodických frází („zůstává hypotézou“, „to je kontext, ne kauzální diagnóza“, „hypotetická větev, ne odehraná hra“); plán = obecný návyk bez konkrétních polí a názvů tahů (`habit_too_specific`); u nejlepšího tahu pojmenovat konkrétní taktický motiv. D65 fakt phráze: „— motiv …“ místo „vytvořilo motiv“, `hanging_piece`/`discovered_attack` bez číselného „zisk cca 9 pěšců“ („hrozba braní, ne vynucený zisk“).
- **Zamítnuto:** sign bug QIhFaptE `-1.0` není bug (černý +1 pěšec → 0 po `18...Ra4…Bxb3`, POV hráče = −1,0); numerické reasoning effort 10–35 nemá oporu v kódu/API.
- **Docs/tests/gates:** `AUDIT_INTEGRATION_2026-11-13.md` §16.11 D67, `05_LLM_NARRATIVE_COACHING.md`; **984 passed / 18 deselected**; ruff/mypy/docs budget/bridge-version PASS. Live LLM re-run po D67 se záměrně nespouštěl.

## [NARRATIVE-REPAIR] - 2026-12-26

D66 oprava narativní pipeline po lokálně ověřeném auditu Gemini: fact vector **0.3**, fact pack **3.0**, prompt **2.5**, validátor **2.5**; D65 KB **1.1**. Compact 3.0, UI ani bridge/extension 0.8.0 se nemění.

- **D65 KB 1.1 (`config/tactical_motifs.json`, `services/tactical_motifs.py`):** `hanging_piece_v2` a `discovered_attack_v2` vyžadují, aby soupeř na tahu nemohl útočníka okamžitě vzít s SEE ≥ 0. Opraven potvrzený FP M5CINItO 13…Nxf2 (`Kxf2` legální, SEE bílého +3); gold fixture aktualizován (2 nové negativy, pozitivní objevený útok s bráněným střelcem).
- **Fact vector 0.3 / renderer 3.0 (`services/narrative_vector.py`):** `phases_capped` → `phase_profile.<fáze>.acpl_capped`; render použije capped ACPL jen při rozdílu od raw (kCOR9miT koncovka 114.0 místo 1399.4; raw zůstává v auditním vektoru). D65 `tactical_motifs` (executed/missed/allowed) se mapují na české věty s figurou, polem a cílem; `missed` = „Správné pokračování … by vytvořilo…“, `allowed` = „V engine variantě…“. Staré `motif_type` se jako motiv nepresentuje, `repeated_motif` se nerenderuje. Terminologie: `otevřený/polootevřený sloupec`, `volný pěšec`, `zdvojené pěšce`, `král v centru`; král oddělen od pěšcové struktury. „bez matu i šachu“ se defaultně nerenderuje, „materiál na horizontu“ nahrazen lidskou větou jen při nenulovém rozdílu.
- **Prompty 2.5 / validátor 2.5 (`narrative_v2.py`, `narrative_pipeline.py`, `narrative_validator.py`):** compact, deep i deep editor přirozeně česky bez doslovných technických štítků; plán = jeden mentální návyk „Když …, tak …“ + 10minutové cvičení na motiv/studium, bez povinného „Kontrola:“ a bez administrativního zapisování. `narrative_quality_violations` (boilerplate/terminologie/self-logging) je součástí `validate_specificity` i `validate_narrative_format`.
- **Podmíněný editor:** `run_narrative_pipeline` pustí editor jen když draft neprojde claim auditem + quality/format/specificity gate; čistý draft vrací `editor_skipped=true` a jediný LLM call (staré logy: kCOR9miT 86.5 s, 1L5q27yW 62.2 s, QIhFaptE 147.7 s/4 pokusy). Číselný reasoning effort se nemění; OpenCode Go už má `reasoning_effort: "low"`.
- **Odmítnuto / beze změny:** NAR-07 compact (`fen_before`, phase alias, standard-mode `pv_played` probe) odporuje D41/D56/D63; sign „bug“ QIhFaptE `-1.0` nebyl bug (`_mover_balance_cp` už POV hráče; černý +1 pěšec → 0). `motif_type`/`is_tactical_motif` beze změny.
- **Ověření:** offline fact pack všech 3 artefaktů nemá zakázané fráze, `1399.4` se nevyskytuje, kCOR9miT capped koncovka 114.0 a deterministický report ji použije s poznámkou; D65 věty pro kCOR9miT 26.Kb3/Nb4, 1L5q27yW 11.Re1/Qe4, QIhFaptE 18…Ra4/Bc4. Live LLM re-run zůstává acceptance krok. Testy: **983 passed / 18 deselected**; ruff/mypy/docs budget/bridge-version PASS.

## [TACTICAL-MOTIFS] - 2026-12-25

D65 R0+R1: verzovaná KB taktických motivů + Tier-A deterministické predikáty se SEE, důkazy a rolemi z cache; bez nového engine callu a bez změny `motif_type`/compactu/UI.

- **KB (`config/tactical_motifs.json`, schema `tactical_motifs`, `kb_version` 1.0):** metadata only – rodiny, aliasy, `predicate_id`, `witness_required`, tier; 8 Tier-A `implemented` (fork, pin, skewer, discovered_attack, discovered_check, double_check, hanging_piece, back_rank_mate), Tier B/C jen `planned` bez predikátu. Validátor `TacticalMotifKBError`/`validate_kb`/`load_kb` (lru_cache) selhává hlasitě. Žádné nové pattern ID (D4 se nespouští).
- **Predikáty (`services/tactical_motifs.py`):** `motifs_after_move` + `tactical_motifs_for_move`; SEE swap-list (`values[0] − f(1)`), pinned obránce jen na pin paprsku, král nebere bráněné pole (vacated origin), x-ray; zjednodušení: bez promocí uvnitř výměny, statické piny, en passant aproximace. `fork_v1` vyžaduje hrozby SEE > 0 a přežití po každé právní odpovědi (braní vidličkující figurky s SEE ≥ 0 ruší); `pin_v1`/`skewer_v1` kontrolují materiálový zisk a úniky přední figury + volné braní slideru; `discovered_attack`/`hanging_piece` jsou threat-based (SEE > 0, hodnota ≥ 3); `back_rank_mate` jen terminální mat na vlastní základní řadě. Král v popředí skeweru se v R1 nehlásí.
- **Role a integrace:** `executed`/`missed`/`allowed` (allowed = odpověď z engine linie, `basis=engine_line_reply`, nikdy skutečná odpověď soupeře) + explicitní `unavailable` důvody; `_flagged_moves` přidává aditivní `tactical_motifs` jen do detailed/deep (`schemas/single_game_v1.2.json` volitelná vlastnost); compact serializer čte explicitní klíče a zůstává beze změny; `motif_type`/`is_tactical_motif` beze změny.
- **Měření (orientační):** gold fixture 35 entries (17 pos / 18 neg, všech 8 motivů obojí; agentem kurátorované, non-blind, pod gate ≥30 positives/motiv): TP 17, FP 0, FN 0, TN 18, overall Wilson 95 % CI [0.8157, 1.0]. Cache: 1 363 souborů, 1 078 game-color analýz, 29 900 tahů, 8 240 flagovaných; executed 6 083 tahů (na flagged 1 792), missed 2 720, allowed 558; `hanging_piece` 6 150 executed (dominantná threat-based rodina). Best-move controls: 6 410/29 900 (21,44 %) best move vytvoří motiv – prevalence, ne FP rate. Audit 32 claims: 32/32 definition-consistent, 0 jasných FP (2 slabé/low-value piny pěšce). Výstupy v gitignored `data/tactical_motifs_eval_2026-12-25.json`, `data/tactical_motifs_audit_2026-12-25.txt`, `data/tactical_motifs_audit_review_2026-12-25.md`.
- **Záměrně mimo R1:** beze změny `MOTIF_CS`/narrative vector (dál chybí české labely pro `discovered_check_capture` 152 a `promotion` 6 flagovaných tahů; změna by vyžadovala `NARRATIVE_FACT_PACK_VERSION` 2.9), compact/UI, R2/R3, Tier B/C; otevřené rozhodnutí: práh zobrazení labelů (návrh precision ≥0.90 + FP ceiling po manual gold ≥30 positives/motiv) a případné aditivní compact pole.
- **Docs/tests/gates:** `docs/AUDIT_INTEGRATION_2026-11-13.md` §16.9 D65, `03_ASPIRATIONAL_ROADMAP.md` (A3/P3/P8), `scripts/tactical_motifs_eval.py`, `tests/test_tactical_motifs.py` (24) + `tests/test_tactical_motifs_gold.py` (37) = 61 nových testů; **972 passed / 18 deselected**; ruff PASS; mypy PASS (88 souborů); docs budget PASS; bridge-version PASS (bridge/extension 0.8.0 beze změny).

## [ACCURACY-CAL] - 2026-12-25

Bridge/extension **0.8.0**: D64 – kalibrovaná přesnost podle Lichess win-probability formule nahrazuje `internal_cp_linear` jako publishovanou `acc`/`accuracy`; UI přestává stavět přesnost jako dominantní metriku.

- Motivace (audit `mzIxzQ0q`): staré lineární skóre `mean(max(0,100-0.15*cp_loss))` dalo **94,5 %** za prohranou 0-1 partii se 7 chybovými tahy (6 inaccuracy + 1 mistake, 1 decisive, middlegame ACPL 49,5); low-SNR metrika byla dominantní v kartě/Toastu a odporovala herní realitě.
- `services/accuracy.py` (D64): `lichess_winprob_exp` – Lichess Win% `100/(1+exp(-0.00368208*clamp(cp,±1000)))`, per-move `winDiff = max(0, wp_before - wp_after)`, `103.1668100711649*exp(-0.04354415386753951*winDiff) - 3.166924740191411 + 1` clamp 0–100; game accuracy = `(volatility-weighted mean + harmonic mean)/2` (lila `AccuracyPercent.scala` recept, zdroj ověřen 2026-12-25). `mzIxzQ0q`: **94,5 % → 87,5 %** (věrný vektor v `tests/test_accuracy.py`).
- `models/game.py`: `accuracy`/`internal_accuracy_score` nově kalibrovaná hodnota, `accuracy_method="lichess_winprob_exp"`; `phase_stats[].accuracy` a `auto_annotate()` používají novou formuli; `from_dict()` u legacy cache s `internal_cp_linear` přepočítá přesnost z uložených evalů bez engine callu (cache soubor beze změny); `internal_linear_accuracy` zůstává jen diagnosticky v `services/accuracy.py`.
- `eval_metrics.capped_metrics`: `accuracy_capped` nově kalibrovaná (±1000 clamp) místo lineární; `acpl_capped`/`phases_capped` beze změny.
- `tools/coaching_single_game.py`: `analysis.accuracy`/`accuracy_method`/`internal_accuracy_score` = kalibrované (i pro staré cache), `segment_stats`/`chess_phase_stats`/`board_phase_stats` přepočtené s novou accuracy; bez dopadu na ACPL/klasifikace/patterns.
- Deterministický report: Summary nově přidá „Kvalitní tahy hráče: 17 z 24 (70.8 %); chybové tahy: 7.“; bez cp-blunderu s `decisive` flagem už netvrdí „Žádný blunder“/„Bez blunderů“ jako strengths, místo toho „Rozhodující chyba: ply 25 Ne2 75cp [equal_to_losing]…“.
- Insight Cards: `global_accuracy` label „Accuracy (Lichess-style)“ (legacy „Accuracy (legacy linear)“).
- Bridge/extension 0.8.0: `_card_from_compact` nese `quality_share`; background ho merguje; `card.js` dělá primární dlaždici **kvalita tahů** `(best+good)/total` (70,8 %), přesnost přesouvá do meta řádku s tooltipem podle `acc_method` (Lichess-style vs staré lineární skóre); toast/popup řádek: `ACPL · kvalita · přesnost`; `card.css` `.lcb-acc`.
- Testy: `tests/test_accuracy.py` (formule, clamp, mz vektor 87.5 vs legacy 94.5, monotonicita, fáze, legacy cache refresh), aktualizované `test_eval_metrics`, `test_single_game_contract`, `test_structured_report`, `test_bridge`, `test_extension_background`, `test_compact_tool`; **911 passed / 18 deselected**; ruff/mypy PASS (87 souborů)/docs/bridge-version/node PASS.

## [GAMBIT-COMEBACK] - 2026-12-25

Handoff v3 audit (D60-D63): aditivní opravy v rámci compact 3.0 – gambit repertoire KB, comeback_turning_points, board_phase threshold a deep-only pv_played probe. Zamítnuté breaking části v3.1 se neimplementují.

- **Audit verdict:** `BUG-01` (`fen_before` v compactu) není bug – je to dokumentované pole compact 3.0 pro `cp > 100` (D56); `BUG-06` (`summary.phases` vs `board_phase_stats`) není bug – `summary.phases` sleduje `phase_method` (`ply_segment`, D41) a `board_phase_stats` je druhý pohled; `BUG-04` je reálná empirická chyba pravidla, `BUG-02`/`BUG-03` reálné mezery, `BUG-05` nová znalostní vrstva. Zamítnuto: compact v3.1 přejmenování/mazání, `key_good_moves`, veřejný `deep_fact_pack 1.0`, `deep_etl_enricher.py` (duplikace) a změna `summary.phases` proti D41.
- **D60 `board_phase`:** queenless endgame jen když `queens == 0 AND value <= 10/24` (~26 standardních bodů) kromě `value <= 6`; `services/board_facts.py`, testy, `COMPACT_JSON_FOR_LLM.md`. Live `MnCDwxUK`: `board_phase_stats` opening 10 / middlegame 24 / endgame 0 (dříve 30 tahů endgame).
- **D61 Gambit Repertoire KB 1.0:** `config/gambit_repertoire.json` (11 gambitů), `services/gambit_matcher.py` (přesná UCI prefix shoda na straně hráče + konzervativní ECO fallback do 6 půltahů). `collect_single_game` vrací `pgn`, `coaching_single_game.build_response(..., pgn=...)` páruje KB; matched `gambit_ply` je book a vyřadí se z aktivních flagů, ACPL/accuracy/quality/patterns. `compact.game.repertoire_match` = `{id, name_cs, gambit_ply}` (schema+validator), detailed nese plný `repertoire_match` + `repertoire_book_moves` audit (`book_by_repertoire`, `suppression_reason`, `repertoire_id`); narrative vektor přidá `repertoire.*` fakta a renderer sekci „Repertoár (teorie zahájení z gambit KB; kontext, ne omluva jiných chyb)“. Live `5yLwkQat`: 2. f4 inaccuracy pryč z flagů, opening ACPL 19.3 → 9.7, celkové ACPL 21.0, accuracy 96.8 %, `moves_analyzed=26`; `validate_compact` + JSON schema PASS.
- **D62 `comeback_turning_points`:** `services/comeback.py` – aktivuje se jen když primární blunder (`classification=blunder`, wp_before >= 0.60, wp_after <= 0.40) otočí stav a výsledek (win/draw) odporuje post-blunder stavu (wp_after <= 0.40); top 1-2 kladné skoky hráčovy win probability po blunderu (vlastní tah nebo derived opponent error), práh >= 10 p.b. Aditivní compact top-level pole + schema/validator, detailed pole, narrative vektor `comeback.*` fakta + renderer „Cesta zpět po primárním blunderu“. Live `iSxFtWzS`: 36... Ng6 (+34.8 p.b., 62.5 → 97.3 %) a 34... Ne5 (+15.6, 45.7 → 61.3 %) po 25. Bxd6.
- **D63 deep-only `pv_played` probe:** `services/pv_recovery.py::recover_missing_played_pv` (max 3 sondy, timeout 8 s, max 5 půltahů, jen deep + LLM + recover + v2, pro mistake/blunder s `played_rank` mimo top-3 MultiPV); výsledek je v paměti, nepersistuje se do cache ani do compactu: `flagged_moves[].pv_played_basis="after_move_probe"`, `deep_facts.pv_horizon(..., pv_played_basis=...)` přidá `played.basis`; vektor/`renderer` označí „zdroj: sonda pozice po tahu (samostatný dotaz)“. Live `MnCDwxUK` ply 49 Bc3: sonda 1,47 s, 1 engine call, PV `['g4','Bxg4','Nxg4','fxg4','Ne4']`; bez sondy zůstává `rank_not_in_engine_lines`.
- Docs: `AUDIT_INTEGRATION_2026-11-13.md` §16.7 (D60-D63), `COMPACT_JSON_FOR_LLM.md` řádky `game.repertoire_match` a `comeback_turning_points`, `05_LLM_NARRATIVE_COACHING.md`, `03_ASPIRATIONAL_ROADMAP.md` P6, handoff/README. Testy +20 → **904 passed / 18 deselected**; ruff/mypy PASS (86 souborů).

## [DEEP-BAKEOFF] - 2026-12-25

P4c/P5a: editor bakeoff GLM→Haiku vs GLM→Luna na 16 gold hrách s deep fakty, rozhodnutí doporučeného editoru, deep podpora oficiální evaluace + N8 JSON-first telemetrie.

- Negative-material claim fix: `services/narrative_claims.py` `_number_variants` přijímá u záporných čísel i variantu absolutní hodnoty (`-3.0` → `3.0`, `3`), protože audit parsuje tokeny bez znaménka a deep renderer tiskne materiál v pěšcích (`-3.0`). Odstranilo falešné `claim_number` u Haiku (gold-12 `4.0`/`5.0`, gold-08 `2.0`); skutečný nález `30` (65−35, dopočítané modelem) zůstal.
- Bakeoff (stejné deep fact packy z lokálního `data/narrative_gold_candidates_deep.json`: 16 her, historie 16/16, deep facts 1.1, 5sekční blueprint 1.0):
  - **GLM→Luna:** gate **16/16**, claim audit 887 supported / 0 unsupported / 0 contradicted, Ø 2416 znaků, latence Ø 28,5 s (p50 29,8 / p95 35,1), cena celkem $0.035349 (Ø $0.002209/narace).
  - **GLM→Haiku (5.5):** první běh gate **14/16**; editor 2× unusable `finish_reason=length` (gold-08 5000 completion / 3806 reasoning, gold-15; fallback na draft), rerun gold-15 uspěl, gold-08 znovu truncated. Když Haiku editoval: 14/14 gate + úspěšný rerun gold-15 = 15/15; po opravě falešných materiálových čísel oficiální evaluace **15/16** (jediný fail gold-08 draft s `claim_number:30`). Náklady prvního běhu $0.043944 (Ø $0.002746), Ø latence 28,24 s.
  - **Rozhodnutí:** doporučený editor pro deep je **Luna** (`openai/gpt-6-luna`); Haiku profil zůstává volitelný, ale pro deep je dražší/pomalejší a truncuje na 5000 completion tokenech. Compact default `base-v2 + compact` beze změny; deep zůstává opt-in.
- `scripts/evaluate_narrative_gold.py`: deep kontrakt se detekuje z `reference_vector.deep_fact_version` (5 nadpisů, `## Plán na další hry`, min 3 tahy; limit 3200 přes `--char-limit`); nová pole `contract_depth`, `fact_version`.
- `scripts/narrative_telemetry.py` (N8): JSON-first agregace submission JSON + evaluation reportů: per-config latency a per-stage p50/p95/max (`elapsed_s` je kumulativní → rozdíly), tokeny/cena, gate pass rate, claim totals, critical counts, chars, vector facts/gaps, history_used, fact_versions; žádný zápis do produkčního `analytics.db`.
- Lokální data (ignored): `data/narrative_gold_candidates_deep.json`, `data/narrative_gold_submissions_p4_deep_glm_{haiku,luna}.json`, `data/narrative_eval_p4_deep_glm_{haiku,luna}.json`, `data/narrative_telemetry_p4.json`. Testy +5 → **884 passed / 18 deselected**; ruff/mypy PASS.

## [DEEP-BLUEPRINT] - 2026-12-25

P4b: skutečný druhý deep stupeň – pětisekční dossier (max 3200 znaků), vlastní draft i editor prompt a deep validátory; cache identita zahrnuje pipeline zdroje.

- `services/narrative_v2.py`: `DEEP_HEADINGS` (Hlavní diagnóza / Kritické momenty / Mechanismus a historie / Co fungovalo / Plán na další hry), `NARRATIVE_DEEP_CHAR_LIMIT=3200` (soft prompt limit 3000), `NARRATIVE_DEEP_VERSION="1.0"`, `NARRATIVE_DEEP_SYSTEM_PROMPT` (tykání, PV větve jako hypotéza, lokalizovaný terminální stav, české názvy motivů, historie jen jako hypotéza, zákaz prázdných frází, jeden „Když…tak…“ návyk + „Cvičení (10 minut)“ + „Kontrola:“), `DEEP_PROMPT_V2`/`build_prompt_deep`; `validate_specificity` bere `headings`, `habit_heading`, `min_move_refs`.
- `services/narrative_v2.py` cache identita: `_contract_source_hash` nově hashuje `narrative_v2.py` + `narrative_pipeline.py` + `narrative_validator.py` (změna promptu/editoru/validátoru zneplatní staré řádky) a `prompt_hash` zahrnuje i deep prompty.
- `services/narrative_pipeline.py`: `NARRATIVE_DEEP_EDITOR_SYSTEM_PROMPT` (5 sekcí, PV/historie jen hypotéza, tykání, plán s návykem/cvičením/kontrolou), `DEEP_EDITOR_CHAR_MARGIN=200`, `run_narrative_pipeline(..., editor_system_prompt=..., editor_char_margin=...)`.
- `services/narrative_validator.py`: `validate_narrative_format(..., headings=...)` (default compact 4 nadpisy beze změny).
- `tools/coaching_single_game.py`: deep + v2 používá 3200 limit (env `NARRATIVE_DEEP_CHAR_LIMIT`, fallback `NARRATIVE_CHAR_LIMIT`), `NARRATIVE_DEEP_SYSTEM_PROMPT`, `build_prompt_deep`, deep editor prompt, validaci 5 sekcí a `min_move_refs=3`; `llm.narrative_pipeline.blueprint_version="1.0"`. Compact 3.0 cesta beze změny.
- Live `27MInwwc` deep GLM→GLM: draft 3176 / editor 2998 znaků, 5 sekcí, 63 supported claims / 0 unsupported, jen soft `generic:celkově`, celkem ~27,5 s, cena ~$0.00266; výstup cituje PV větve, materiál na horizontu, snapshot i historii jako hypotézu. Testy +6 → **879 passed / 18 deselected**; ruff/mypy PASS.

## [CLAIM-AUDIT] - 2026-12-25

P4a: deterministický claim audit v deep pipeline + oprava falešného poplachu u zobrazených procent (`quality_share`).

- `services/narrative_claims.py` (verze **0.2**): `_number_variants` u `*_share` faktů v [0, 1] přijímá i renderované procento (`0.9487` → `94.9` i `95`), takže „94,9 %“ z fact packu už není nepodložené číslo. `critical_claim_claims()` a `claim_violations()` sdílejí kritické skupiny (outcome, moves, numbers, phases) s gold evaluací.
- `services/narrative_pipeline.py`: `run_narrative_pipeline(..., vector=...)` v deep audituje draft i finální text; výsledek nese `claim_audit` (verze, `vector_hash`, summary draft/final, `violations`); compact se neaudituje (`claim_audit=None`).
- `tools/coaching_single_game.py`: kritické claim violations vstupují do tvrdého kontraktu (spustí retry a bridge je blokuje jako `claim_*` tokeny), `_contract_retry_note` na ně dává české hinty; `llm.narrative_pipeline` nese `claim_audit` (přijatý běh) a `claim_audit_attempts` (všechny pokusy).
- `scripts/evaluate_narrative_gold.py`: používá sdílené `critical_claim_claims()` (stejné skupiny a reason kódy).
- Live `27MInwwc` deep GLM (133 facts, historie): draft 21 supported / final 45 supported, 0 unsupported/contradicted; `format_valid=false` jen soft `too_long:1658`; text „94,9 %“ prošel bez falešného `claim_number`. Testy +6 → **873 passed / 18 deselected**; ruff/mypy PASS.

## [DEEP-HISTORY] - 2026-12-25

Bridge/extension **0.7.0**: P3b – historická fakta v deep narrative vektoru + proplutí `include_history`.

- `services/deep_facts.py`: `NARRATIVE_DEEP_FACT_VERSION` 1.0 → **1.1**; `build_history_facts(patterns, history)` filtruje historii jen na aktuálně matched patterny, řadí podle počtu předchozích her (max 3), nese `prior_games`, `dominant_phase`, `min_n_met`, `last_seen_date`, `detector_versions`; `None` = historie vypnutá (žádné facts/gap), nedostupná DB = `used=True, available=False` (gap).
- `services/narrative_vector.py`: `deep_facts.history` → atomické `deep.history.*` facts (`prior_games`, `pattern_label`, `prior_games`, `dominant_phase_label`) a gap `deep.history.unavailable`; renderer přidá sekci „Historie hráče (jen pozorování z předchozích her; hypotéza, ne diagnóza)“. History entity se nemíchají s deep flag entitami.
- `tools/coaching_single_game.py`: při deep + `use_llm` + `narrative_include_history` čte `player_history()` z `LICHESS_ANALYTICS_DB` (fallback `data/analytics.db`), stejný detektor; `llm.narrative_vector.history_used`. `--no-narrative-history` / `narrative_include_history=False` historii vynechá.
- `scripts/coach.py`, `scripts/bridge.py`, `extension/background.js`, `extension/report.js`: `include_history` proplutý z UI checkboxu přes narrative job/GET do CLI; deep cache profile key rozlišuje `|hist=1` / `|hist=0`; bridge nastaví subprocessu `LICHESS_ANALYTICS_DB`.
- Live `27MInwwc` deep GLM: historie zapnuta → vector `facts=133` (vs 123 bez historie), `history_used=true`, `deep_fact_version="1.1"`, report cituje historický pattern jako hypotézu; `--no-narrative-history` → `facts=123`, `history_used=false`. Testy: +3 (deep facts, vector history render, bridge cache key) → **867 passed / 18 deselected**; ruff/mypy PASS.

## [LLM-COST] - 2026-12-25

Bridge/extension **0.6.1**: reálné ceny API volání v metadatech, DB a UI + sanitizovaný import OpenRouter CSV.

- `services/llm_client.py`: `generation_id` z odpovědi, `cost_basis` (`provider_reported` / `opencode_list_cost` / `provider_estimate`), `list_cost_usd`, `allowance_usd`. OpenCode Go už není `cost_usd=0`: používá `opencode.list_cost` jako srovnatelnou cenu API volání (allowance zůstává zvlášť); OpenRouter dál používá skutečný `usage.cost` (ověřeno proti CSV).
- `services/narrative_pipeline.py`: každý stage nese `cost_usd`; pipeline vrací celkový `cost_usd`.
- `tools/coaching_single_game.py`: `llm.attempts[].cost_usd` a celkové `llm.cost_usd`.
- `scripts/analytics_db.py`: `narratives.cost_usd` (aditivní migrace), `put_narrative(cost_usd=...)`; `scripts/bridge.py` ukládá a vrací cenu v `/narrative` (cache hit i generated, i report fallback).
- `extension/report.js`: meta řádek LLM rozboru zobrazí cenu (`$0.001187`) pokud je dostupná; žádné automatické ukládání MD beze změny.
- `scripts/import_openrouter_costs.py`: čte čerstvé OpenRouter activity CSV, zahodí identitu/geo/klíč/session a uloží jen sanitizovaný souhrn do `data/llm_cost_summary.json`. Ověřeno na `openrouter_activity_2026-12-25.csv`: 22 volání, 13 modelů, celkem **$0.27809467**; např. Sonnet 5.6 $0.01975, MiMo $0.000671, Mistral Large 2512 $0.001674, GPT-6 Luna $0.001187, DeepSeek 1214 10 volání celkem $0.009088.
- Testy: `tests/test_llm_pipeline_fix.py` (cost_basis/list_cost), `test_analytics_db.py` (cost_usd roundtrip), `test_extension_background.py` (cost display) -> **864 passed / 18 deselected**; ruff/mypy PASS.

## [MODEL-OPTIONS] - 2026-12-25

Bridge/extension **0.6.0**: kandidátní LLM profily pro OpenRouter/OpenCode a uložení LLM narace jen na vyžádání.

- `services/narrative_pipeline.py`: nové allowlist profily `deepseek` (OpenCode Go · `deepseek-v4.1-flash`, 1214), `big_pickle` (OpenCode Zen · `big-pickle`, free), `sonnet` (OpenRouter · `anthropic/claude-sonnet-5.6`), `mimo` (OpenRouter · `xiaomi/mimo-v2.6-flash`), `mistral` (OpenRouter · `mistralai/mistral-large-2512`); stávající `luna`, `haiku`, `glm`, `custom` beze změny.
- `services/llm_client.py`: nový provider **OpenCode Zen** (`https://opencode.ai/inference/openai/v1`, sdílí `OPENCODE_API_KEY` s OpenCode Go; katalog 2026-12-25 obsahuje `big-pickle` a free DeepSeek 1214, Go katalog `big-pickle` neobsahuje). Pricing 0/0.
- `scripts/bridge.py`: sdílený klíčový slot pro OpenCode Go/Zen (`_provider_available`, `llm_status`, `environment_overrides` bez přepisování klíčů mezi providery); bez změn v `.env`/ulištných klíčích.
- `extension/report.js`: **vypnuto automatické ukládání** LLM narace do `mdDir`; `.md` se stahuje pouze po kliknutí na „Uložit .md“ (stejná cesta/jméno, ruční stažení zůstává).
- Ověřeno na živé hře `27MInwwc` (white, d12): OpenCode Go `deepseek-v4.1-flash` 712 znaků/22,7 s valid; OpenRouter kandidáti smoke: `sonnet` 11,1 s valid, `mimo` 11,3 s, `mistral-large-2512` 6,0 s. OpenRouter `deepseek/deepseek-v4.1-flash-1214` je závislý na trase (část tras spálí 5000 `max_tokens` reasoningem), proto není tato trasa přidaná jako profil; `glm-5.4`, `gemini-4-neon`, `qwen3.8-max`, `minimax-m4`, `mistral-large-4-0`, `kimi-k3.1-pro` vyřazeny (reasoning limit nebo latence > 60 s). `big-pickle` je v katalogu, ale aktuální OpenCode klíč dostal na free endpointu 429 `FreeUsageLimitError`.
- Testy: `tests/test_narrative_pipeline.py` (+1), `tests/test_extension_background.py` (+1), `tests/test_bridge.py` (+1), úprava `test_llm_pipeline_fix.py` (OpenCode Go + Zen sdílí klíč) -> **864 passed / 18 deselected**; ruff/mypy PASS (84 souborů).

## [DEEP-FACTS] - 2026-12-25

P3a: deep-only deterministická fakta (PV horizont + poziční snapshot) v interním narrative vektoru.

- `services/deep_facts.py`: `pv_horizon()` aplikuje přes python-chess nejlepší PV (max 5 půltahů) a odehraný tah + pokračování (celkem max 5 půltahů); vrací materiálový rozdíl z původní pozice z pohledu hráče, materiál na horizontu, terminální stav (`mate_for_mover`, `mate_against`, `check`, `draw`, `none`), částečný/invalidní důvod. Nikdy netvrdí skutečný průběh partie, pouze stav na horizontu PV větve.
- `position_snapshot()`: materiálová bilance POV hráče + konzervativní pěšcové tagy (izolovaný, zdvojené, prošlý, otevřený/semi-otevřený soubor POV hráče, král ve středu s jasnou definicí) z `fen_before`; nevalidní FEN vrací None.
- `build_deep_facts()` vybere max 4 flagy podle `cp_loss` a vrací deterministic strukturu s `version = "1.0"`; používá se jen při `narrative_depth=deep`, compact 3.0 se nemění.
- `narrative_vector.py`: volitelné `deep_facts` / `deep_fact_version`; přidává atomické deep fakty (`deep.<ply>.*`) a gapy (`played_horizon_unavailable`, partial) se source/status; `deep_fact_version` vstupuje do vektorového hashe jen když je přítomný (compact hash beze změny). Renderer přidá sekci „Hlubší deterministická fakta…“ s výslovnou poznámkou, že PV horizont je jen větev.
- `coaching_single_game.py`: při deep narrative sestaví deep facts z existujících flagged dat (žádné nové engine cally) a předá je do vektoru; `llm.narrative_vector.deep_fact_version`.
- Testy: `tests/test_deep_facts.py` (+7), `tests/test_narrative_vector.py` (+2) -> **861 passed / 18 deselected**; ruff/mypy PASS. Zbývá P3b (historická fakta + plumbit `include_history`) a P4 (claims audit/editor/prompt).

## [DEEP-REC] - 2026-12-25

Bridge/extension **0.5.0**: `recommend_deep` jako poradní doporučení z aktuální partie + vlastní historie hráče; historie je single-user bez username.

- `scripts/analytics_db.py`: read-only `player_history()` nad lokální projekcí (žádný username sloupec, anonymní hry se počítají); vylučuje aktuální hru, počítá distinct `game_id`, filtruje stejný `detector_version` a vylučuje legacy hry uložené ve dvou barvách (dual-perspective ambiguous rows). Minimum N=3 předchozí hry pro pattern signál; dominantní fáze deterministicky z `flags.phase`.
- `services/deep_recommendation.py`: čistý deterministický `build_deep_recommendation(compact, history, history_used=...)`. Herní pravidla: `moves_analyzed >= 20`, numerický `max(wp_loss) >= 0.18` (chybějící se ignoruje), `decisive == true` nebo `momentum == true` s `mate_missed > 0`. Historické pravidlo: stejný pattern (stejný detektor) v >= 3 předchozích hrách a aktuální `sev` high/critical; vždy hypotéza, nikdy pravděpodobnost.
- Bridge `GET /games/{id}/deep-recommendation?color=&depth=&include_history=0|1`: vrací `recommended` (`deep|compact`), `reasons` (scope game/history + code + text), `game_signals`, `history_signals`, `disclaimer`; nikdy nespouští LLM a neukládá se do compact 3.0 (ten zůstává deterministický single-game kontrakt).
- UI (`extension/report.js` + `report.html`): badge doporučení s důvody, checkbox „Zohlednit historii hráče“ (výchozí zapnuto, lze vypnout), `compact/deep` selector zůstává plně na uživateli; deep generování je stále jen explicitní akce.
- Testy: `tests/test_player_history.py` (+5), `tests/test_deep_recommendation.py` (+6), bridge endpoint test, extension static guard; gates zelené.

## [SNR-DEDUPE] - 2026-12-25

ISSUE-5 + ISSUE-7: `decisive`/`momentum` jako příznaky flagů místo duplicitních seznamů; `pstatus` z compactu pryč; pattern C mitigation bez softwarového debug textu.

- 3.0 compact: odstraněn top-level `decisive_moves` a `momentum_moves`; každý flag nese
  volitelný boolean `decisive: true` / `momentum: true` (false se neemituje).
  - `decisive` = `game_impact` v `winning/equal_to_losing`, `equal/winning/losing_to_mate`
    NEBO non-`winning_to_winning` flag s `cp >= 250` nebo `wp_loss >= 0.15` (chytí
    např. `losing_to_losing` `Qxe5` 622 cp; missed maty ve `winning_to_winning` ne).
  - `momentum` = `winning_to_winning` s `mate_missed > 0` nebo `cp > 500`; množiny jsou
    disjunktní.
- 3.0 compact flags: odstraněn `pstatus` (derivovatelný: `patterns` present = matched,
  `why` present = unclassified); validator/schema vynucují invariant přes `patterns`/`why`;
  2.x legacy zůstává `pstatus` + top-level seznamy (downgrade helper je rekonstruuje).
- `insight_cards`: rozhodující/momentum karty čtou v 3.0 boolean příznaky flagů
  (legacy 2.9 fallback na top-level seznamy zůstává).
- `models/pattern.py`: pattern C mitigation `"Set 15-min timer during debugging..."` →
  šachový cue `"Po první chybě se na chvíli zastav a zkontroluj, zda stejný taktický motiv
  nehrozí i jinde na desce."` (compact už dřív maskoval krátkým českým `mit`).
- Testy: `tests/test_decisive_momentum.py` (+2) + compact validator test (+1) + insight
  cards test (+1) -> **839 passed / 18 deselected**; live cache re-run `3E7f9UcC`:
  decisive only ply 20 Nbd7, momentum plies 46/48/56/58; `x7MknHBz`: decisive 7 včetně
  ply 60 Qxe5 (losing_to_losing 622 cp), žádné `decisive_moves`/`momentum_moves`/`pstatus`.
- Docs: `COMPACT_JSON_FOR_LLM.md`.

## [BOARD-PHASE] - 2026-12-25

ISSUE-2: druhý čitelný pohled na fázi (deska/materiál) bez přepočtu kanonických detektorů a ACPL.

- `board_facts.board_phase(fen, ply)`: `endgame` když zmizely obě dámy nebo je non-pawn
  materiál <= 6/24 (~15 standardních bodů); `opening` pro prvních 10 tahů (ply <= 20), pokud
  už není endgame; jinak `middlegame`. Kanonický `chess_phase`/`phase_method` (`ply_segment`)
  zůstávají beze změny, cache zůstává platná.
- `coaching_single_game._board_phase_of_move` + `_flagged_moves`: `board_phase` u flagů
  (detailed `flagged_moves[].board_phase` i `compact.flags[].board_phase`); detailed
  `analysis.board_phase_stats` (ACPL/accuracy/move_count/errors podle deskové fáze);
  schema/validator + legacy downgrade.
- Deterministický report: poznámka `Pozn.: fázové ACPL/flagged používají ply_segment;
  desková fáze se liší u X z Y flagů (flags[].board_phase).`, když nastane rozdíl.
- V2 fact pack: `turning.<ply>.board_phase/board_phase_label` a render fáze podle desky
  (s poznámkou `(deska; řez …)` při rozdílu); `NARRATIVE_FACT_PACK_VERSION` 2.8 → 2.9.
- Testy: `tests/test_board_phase.py` (+2) + structured report test (+1) -> **835 passed /
  18 deselected**; live cache re-run `3E7f9UcC` ply 52/56/58 `endgame`→`middlegame`
  (board stats opening 10 / middlegame 19) a `x7MknHBz` ply 60/62 `endgame`→`middlegame`
  (board stats opening 10 / middlegame 23 / endgame 9 místo starých 29/4/9).
- Docs: `COMPACT_JSON_FOR_LLM.md`, `05_LLM_NARRATIVE_COACHING.md`.

## [MATE-METRICS] - 2026-12-25

ISSUE-3: dvě pravdy vedle sebe — kanonický `cp_loss` zůstává pro detektory, přibývá mate-aware ACPL a `wp_loss`.

- Nový `services/eval_metrics.py`: `capped_cp_loss` = `max(0, cap(best_eval) - cap(eval_after))`
  s `cap = ±1000 cp`; `acpl_capped`, `accuracy_capped` (stejná `internal_cp_linear` formule),
  `phases_capped` podle efektivní fáze; `win_prob_loss = max(0, before - after)` (0-1).
  Legacy bez `best_eval` rekonstruuje anchor jen když `best_eval = eval_after + cp_loss`; bez evalů
  vrací `None`.
- `summary.acpl_capped`, `summary.accuracy_capped`, `summary.phases_capped` + `detailed.analysis`
  stejná pole (mirror); `flags[].wp_loss` + `detailed.flagged_moves[].wp_loss`; schema/validator;
  2.x downgrade pole odstraní; audit `capped_mirror`.
- Deterministický report: `ACPL s capem ±1000: 33.6; accuracy 95.0 %; raw ACPL 1273.2.`
  jen když se capped liší od raw; V2 fact pack `game.acpl_capped`/`accuracy_capped` + řádek
  `ACPL s capem ±1000: ...`; `NARRATIVE_FACT_PACK_VERSION` 2.7 → 2.8.
- Testy: `tests/test_eval_metrics.py` (+3) + compact/structured/narrative testy (+3)
  -> **832 passed / 18 deselected**; live cache re-run `3E7f9UcC`: `acpl 1273.2` vs
  `acpl_capped 33.6` / `accuracy_capped 95.0` / `phases_capped endgame 33.5` (raw 4532.2);
  `x7MknHBz`: raw = capped 59.0 (žádný mate outlier), `Qxe5 wp_loss=0.2131`;
  `3E7f9UcC Qc3+ wp_loss=0.0074` + `mate_missed=6` zůstávají vidět.
- Docs: `COMPACT_JSON_FOR_LLM.md`, `05_LLM_NARRATIVE_COACHING.md`.

## [PREV-CLOCKS] - 2026-12-25

ISSUE-6: `prev_move` (předchozí tah soupeře) a clock kontext u flagů, bez nových engine callů a bez vymyšlených hodnot.

- `MoveAnalysis.prev_move_san` + `game_analyzer`: při analýze se u každého tahu hráče uloží SAN
  bezprostředně předcházejícího soupeřova tahu (ply-1); cache hit legacy caches doplní
  `prev_move_san` ze PGN bez engine re-analýzy.
- `compact.flags[].prev_move`, `time_spent_s`, `clock_remaining_s` + stejná pole v detailed
  `flagged_moves[]`; schema/validator; 2.x downgrade pole odstraní; `audit_single_game_output.py`
  kontroluje `flag_context_mirror`.
- Clock pole se berou z PGN `[%clk]` (`parse_clock_data` / `clock_data_for_game`):
  `clock_remaining_s` = zbytek po tahu; `time_spent_s` = předchozí clock stejné strany
  + inkrement z time_control − aktuální clock; první měřený tah strany / chybějící clock
  = pole se vynechá (žádné hádání). `clock_text` v reportu nyní míchá jen clocky hráče
  (ne první bílý + poslední černý) a počítá jen jeho měřené půltahy.
- V2 fact pack: `turning.<ply>.prev_move` + render `po předchozím tahu soupeře ...`;
  `NARRATIVE_FACT_PACK_VERSION` 2.6 → 2.7.
- Testy: `tests/test_clocks.py` (+3) + compact tool/report test (+1) + fact pack test (+1)
  -> **826 passed / 18 deselected**; live cache re-run `x7MknHBz` (např. 30... Qxe5:
  `prev_move=Qxd4`, `time_spent_s=2.0`, `clock_remaining_s=229.0`, termination=time_forfeit)
  a `3E7f9UcC`.
- Docs: `COMPACT_JSON_FOR_LLM.md`, `05_LLM_NARRATIVE_COACHING.md`.

## [TERMINATION] - 2026-12-25

ISSUE-1: normalizované ukončení partie z PGN `[Termination]` v JSON, reportu i fact packu.

- `models/game.py`: `GameSummary.termination` + `normalize_termination()` (`Normal`→`normal`,
  `Time forfeit`→`time_forfeit`, `Aborted`→`aborted`, `Rules infraction`→`rules_infraction`,
  `Unterminated`→`unterminated`; neznámé neprázdné hodnoty lower_snake slug; chybějící = prázdné).
- `game_analyzer`: nová analýza čte hlavičku PGN; cache hit doplní termination z PGN bez engine
  re-analýzy (staré cache tak fungují bez migrace).
- `compact.game.termination` (3.0 additive) + `detailed.game.termination`; schema/validator;
  2.x downgrade pole odstraní. `audit_single_game_output.py` nově kontroluje `termination_mirror`.
- Deterministický report: `Ukončení: time_forfeit — prohra na čas.` jen pro non-normal;
  V2 fact pack `game.termination` + řádek `Ukončení: …` (normal se neopakuje);
  `NARRATIVE_FACT_PACK_VERSION` 2.5 → 2.6; report adapter čte termination z detailed/compact.
- Testy: `tests/test_termination.py` (+5) + report test -> **821 passed / 18 deselected**;
  cache-hit enrichment ověřen na `x7MknHBz` (`Termination: Time forfeit` -> `time_forfeit`).
- Docs: `COMPACT_JSON_FOR_LLM.md`, `05_LLM_NARRATIVE_COACHING.md`.

## [QUALITY-PROFILE] - 2026-12-25

ISSUE-4: deterministická kvalita hry z distribuce klasifikací tahů (hráč přesně, soupeř odvozeně bez nových engine callů).

- Nový `services/move_quality.py`: `player` = počty `best/good/inaccuracy/mistake/blunder`
  z `analysis.moves[]` (bez `unanalyzed`/neznámých); `opponent` = buckety z existujících
  N2 `opponent_moves[].swing_pp` (žádný engine call; `best` se netvrdí; hranice
  7.15/20.34/34.90 pp odpovídají 50/150/300 cp na rovné pozici). `quality_share` =
  (best+good)/total u hráče, good/total u soupeře; `source` nese původ.
- `compact.quality` (3.0 additive) = `detailed.analysis.quality` (1.2) 1:1; JSON
  schema + `validate_compact`; 2.x quality nemá; `audit_single_game_output.py`
  hlídá `quality_mirror`.
- Deterministický report: nová sekce `## Kvalita tahů (distribuce klasifikací)`
  (hráč přesně, soupeř odvozeně) a `Strengths` místo falešného „nelze prokázat
  konkrétní sílu“ uvádí `Kvalitní tahy hráče: X z N (share %; best/good)`.
- V2 fact pack: `positive.quality_share`, `opponent_quality.*`, render
  `Tvoje tahy ... (kvalitních X %)` a `Soupeřovy tahy (odvozeno z okolních šancí): ...`;
  `NARRATIVE_FACT_PACK_VERSION` 2.4 -> 2.5; `build_narrative_vector_from_report`
  čte quality z detailed/compact.
- Insight card `move_quality` ("Quality moves", % + n).
- Testy: `test_move_quality.py` (+3) + rozšířené serializer/tool/cards/narrative/report
  testy -> **815 passed / 18 deselected**; live cached re-run `3E7f9UcC` a `x7MknHBz`
  (compact 4,789 -> 5,093 / 5,698 -> 6,003 znaků; quality blok ~285 znaků).
- Docs: `COMPACT_JSON_FOR_LLM.md`, `05_LLM_NARRATIVE_COACHING.md`, `README.md`.

## [COMPACT-CALIBRATION-3] - 2026-12-24

3.0 R8 no null noise: `flags[].rank` a `flags[].mate_after` se vynechají, když nejsou měřené / není matový přechod.

- `_flag` / `to_compact_v2` (3.0): `rank` klíč chybí, pokud rank nebyl měřen (2.x dál `rank: null`);
  `mate_after` je přítomný přesně při `game_impact` končícím `_to_mate` (hodnota for/against),
  jinak klíč chybí (2.x dál mandatory nullable null).
- `schemas/single_game_v2_compact_3.0.json` + `validate_compact` (version-scoped): 3.0 flags
  required bez rank/mate_after, `rank` integer >= 1, `mate_after` enum for/against a conditional
  allOf vyžaduje mate_after právě při `_to_mate`; 2.9/2.8/2.7/2.6 beze změny.
- Testy: `test_compact_serializer.py` (upraveny fixture/validator testy + nový schema test)
  -> **806 passed / 18 deselected**.
- Korpus 160 řádků: avg 3,724.8 -> 3,533.9 znaků (-190.9, -5.1 %), median 3,472 -> 3,274,
  p95 7,565 -> 7,067, max 10,916 -> 10,112, >4500 51 -> 41, >6000 17 -> 16.
- `docs/COMPACT_JSON_FOR_LLM.md`: rank/mate_after 3.0 pravidla + budget.

## [COMPACT-CALIBRATION-2] - 2026-12-24

Lean `piece_reads` v compact 3.0: jen `{sq, pc, th, semantic}` (10.3 % -> 4.7 % objemu).

- `to_compact_v2` / `_compact_piece_reads` (3.0): zahazuje konstantní `role="monster"`, odvozené
  `side` (z case `pc`) a `kind` (ze SAN `th`), dále `target` a `victim` (zůstávají v
  detailed/game_full/timeline); 2.x plný tvar zůstává. `pc` = FEN symbol (velká = bílý,
  malá = černý), `th` = SAN, `semantic` = threat/recapture/check.
- `schemas/single_game_v2_compact_3.0.json` + `validate_compact`: 3.0 vyžaduje přesně
  `{sq, pc, th, semantic}`; 2.9 full tvar (`role`, `side`, `target`, `victim`, `kind`,
  `semantic`) beze změny.
- `insight_cards._piece_read_role`: kompatibilní čtení role (starý `role`, 3.0 fallback
  `monster`) - karta `piece_focus` funguje bez role.
- Testy: `test_compact_serializer.py` (+1 test, +lean asertace), `test_insight_cards.py`
  (+1), `test_narrative_vector.py` (+1) -> **805 passed / 18 deselected**.
- Korpus 160 řádků: avg 3,954.8 -> 3,724.8 znaků (-230.0, -5.8 %), median 3,803 -> 3,472,
  p95 7,942 -> 7,565, max 11,217 -> 10,916, >4500 58 -> 51, >6000 22 -> 17.
- `docs/COMPACT_JSON_FOR_LLM.md`: version-scoped popis `piece_reads` + aktualizovaný budget.

## [COMPACT-CALIBRATION] - 2026-12-24

SNR kalibrace compact 3.0: `patterns_meta` bez konstant a s krátkými důvody.

- `_patterns_meta` (3.0): vypouští `scope: "single_game"` a `cross_game_suppressed: true`
  (compact je single-game kontrakt) a místo přepisu dlouhého detailed reason používá krátké
  fixní tvary podle measured coverage: `per-move evidence only; cross-game detectors suppressed`
  (patterns), `no flagged move met a single-game pattern threshold; cross-game detectors
  suppressed` (flags, žádný match), `no flagged moves; cross-game detectors suppressed`.
  2.9/2.8/2.7/2.6 zůstávají beze změny (scope + cross_game_suppressed + původní reason).
- `schemas/single_game_v2_compact_3.0.json`: `patterns_meta` required jen `reason` + `coverage`,
  `detector_version` optional, `scope`/`cross_game_suppressed` odstraněny; `validate_compact`
  verzově scope-uje nový tvar 3.0 vs starší verze.
- `docs/COMPACT_JSON_FOR_LLM.md`: aktualizován popis `patterns_meta` a měřený budget
  (160 perspektivních řádků z 157 souborů, current 3.0 serializer nad uloženými detailed payloady):
  avg 3,955 znaků, median 3,803, p95 7,942, max 11,217; 58/160 > 4,500, 22/160 > 6,000;
  detailed avg 16,111 (4.07x compact). Proti předchozímu 3.0 serializéru na stejném korpusu
  avg 4,068.6 -> 3,954.8 (-113.8 znaků, -2.8 %).
- Testy: `tests/test_compact_serializer.py` (+1 nový zero-flags reason test, upraveny 2)
  -> **802 passed / 18 deselected**; ruff/mypy PASS.

## [LLM-RETRY] - 2026-12-24

N4: latence v token logu, krátký 5xx retry/backoff a explicitní odmítnutí `finish_reason=length`.

- `llm_client._call_llm`: `latency_s` v každém token logu (i chybovém), `attempts`, `retry_statuses`;
  transientní 5xx jednou retry s `LLM_RETRY_BACKOFF_S` (default 0.5 s, jen pokud zbývá čas v timeoutu;
  4xx se neretryuje), persistentní 5xx = `Server error (5xx)`.
- `finish_reason` se ukládá; `length`/`max_tokens` = `truncated=True`, obsah se odmítne (žádný partial
  report jako úspěch); `latency_summary(entries)` počítá n/50/95/max.
- Testy `test_llm_pipeline_fix.py` (+4) -> **801 passed / 18 deselected**; live OpenRouter smoke
  `ApJRRIFW`: `finish_reason=stop`, `attempts=1`, `latency_s=10.535`, `format_valid=true`.

## [NARRATIVE-OPPONENT] - 2026-12-24

N2: soupeřovy tahy a nevyužité příležitosti ve V2 fact packu bez nových engine callů.

- `GameAnalysis.opponent_moves` (cache round-trip): `_derive_opponent_moves()` počítá pro
  každý soupeřův tah mezi dvěma měřenými tahy hráče změnu šance na výhru z pohledu soupeře
  (`1 - prev.win_prob_after -> 1 - next.win_prob_before`), `source:
  derived_adjacent_player_evals`, `swing_pp`; bez vymyšleného `cp_loss`.
- `build_response` předává `opponent_moves` do `build_narrative_vector_v2`; fact pack pak
  vydává `Soupeřovy chyby, které hráč nevyužil` (jen když soupeřův swing >= 15 a odpověď
  hráče >= 10 bodů). Legacy cache / příliš krátké partie = prázdné, žádný odhad.
- Testy: `tests/test_opponent_moves.py` (+4) + integrace v `tests/test_compact_tool.py`
  (+1) -> **797 passed / 18 deselected**; live random Lichess hra `KMFYYnBP`: 44 tahů
  hráče, 43 odvozených soupeřových tahů, fact pack obsahuje `soupeř 16... Qh4 (chyba)...`.

## [NARRATIVE] De novo audit fixes - 2026-12-24

Opravy nálezů AUD-P1-1..P1-5 a AUD-P2-1..P2-7 z read-only auditu (HEAD baec5e3).

- Deterministický report: nový `generate_structured_report()` staví report ze strukturovaných dat
  (žádné regex parsování promptu); V2 hlavička = `summary.acpl` bez duplicit Opening/Tempo;
  falešná tvrzení (Žádný blunder / není dost měřených chyb) odstraněna. `format_valid` a
  `format_violations` se pro non-LLM reporty neemitují.
- MCP sampling fallback dostává aktivní narrative system prompt (V2 při use_v2). Offline ETL
  (`use_llm=False`) přeskakuje `recover_missing_pv` + `refresh_cached_analysis`; cache refresh
  jen při skutečně obnovené PV; `detect_player_color` preferuje cached PGN bez sítě.
- Compact 3.0 (`schemas/single_game_v2_compact_3.0.json`): `summary.moves_analyzed` +
  `phases = [acpl, flagged, move_count]`; insight karty self-contained; 2.9/2.8/2.7/2.6 dál
  čitelné; `precision` placeholder a `report` v compact buildu odstraněny (SNR, odhad -18 %).
- `narrative_v2_enabled()` single kill-switch (default ON, `NARRATIVE_V2=0` legacy); audit skript
  3.0; docs COMPACT měřený budget; `PATTERN_CS` všech patternů (R/V/J...); `effective_phase` pro
  flagged/moments/vector; `accuracy_warning` >= hranice; grounding validátor (decisive best refs,
  token-bounded čísla, outcome v celém textu, clock bez `ply`).
- Testy: nové regresní testy; fast gate **792 passed / 18 deselected**; ruff/mypy PASS; live
  verifikace: 5 random Lichess API her (3× V2=1 i V2=0, 2× V2=1) -> 0 falešných tvrzení.
- Zbývá (backlog): další SNR trim (`unclassified`, `rank_unknown` mapa, `confidence_dims`),
  finální lidská rubrika; průběh v lokálním ignored `.ai_state.json`.

## [DOCS-TRIM-2] - 2026-12-23

Fáze 2 hSNR trimu aktivní sady; beze změny kódu, kontraktů a decisionů.

- `docs/04_BROWSER_ADDON_PLAN.md` §13: per-iterační process narativ v0.2.0–v0.2.7
  (13.1–13.6) komprimován na jednobodové záznamy; unikátní UI pravidla karty,
  měřené hodnoty a gate čísla zachována. Detailní tabulky a deployment poznámky
  zůstávají v git historii; věcný obsah E0–E13 je v `03_ASPIRATIONAL_ROADMAP.md` §3.1.
- `docs/AUDIT_INTEGRATION_2026-11-13.md` §14: opravena stale reference „§12.3" na „§12".
- Zbytek aktivní sady audited a ponechán: AUDIT/PATTERN/COMPACT_JSON jsou závazné
  decision/metodologie, PATTERN §7–9/§13 jsou již stuby, rešerše §8 add-on plánu
  je design rationale s vysokým SNR.

## [DOCS-TRIM] - 2026-12-23

hSNR trimming aktivní sady `docs/` dle P4 (dated snapshot: kanon = poslední datum);
bez změny kódu, kontraktů ani obsahů rozhodnutí.

- **`docs/SESSION_HANDOFF_2026-11-17.md` a `docs/SESSION_HANDOFF_2026-12-21.md`**
  přesunuty `git mv` do `_ARCHIVE/` (obsah v git historii i archivu zachován).
- Navigace aktualizována: `docs/00_DOCS_CONTRACT.md` (read order), `docs/SESSION_HANDOFF_2026-12-23.md`
  (uvod + artifact index), `docs/AUDIT_INTEGRATION_2026-11-13.md` (navaznost, D41, D42-D45
  current-state odkazy), `docs/PATTERN_DISCOVERY_METHODOLOGY.md` (navaznost, D13 odkaz),
  `docs/01_EVIDENCE_DIGEST.md` (čtecí banner), `README.md` (Stav projektu).
- **`scripts/verify_docs_trimming.py`:** aktivní sada 14 → **12** souborů; budget
  322 kB zůstává. Docs ~296 kB → ~261 kB (−35 kB, hlavně dva superseded handoffy).

## [NARRATIVE-RUN-IDENTITY] - 2026-12-23

D54/P10: run identity a izolace výstupů v gold harnessu; bez změny bridge,
kontraktů ani produkčního defaultu.

- **`scripts/prepare_gold_narratives.py`:** `run_identity()` (prompt hash, char
  limit, gold verze, hloubka, draft/editor selection, commit runneru) → `run_id`
  (sha256, 16 hex). Payload nese `run_identity`; každý záznam `run_id`. Resume
  reusuje záznamy jen se shodným `run_id`; legacy záznamy bez `run_id` jen při
  shodě prompt hash + hloubka + provider/model. Výchozí výstupní soubor je
  oddělený podle prompt varianty, hloubky a profilů.
- **Testy:** `tests/test_prepare_gold_narratives.py` +3 (identity stability,
  deep-vs-compact no-reuse, legacy provider mismatch) → **762 passed / 18
  deselected**, ruff čistý, mypy PASS (80 souborů).

## [NARRATIVE-EXPERIMENT-PLAN] - 2026-12-23

Plánovací decision **D54** (JSON-first archiv narativních experimentů); bez změny
kódu, schématu, bridge ani produkčního defaultu.

- Další bakeoff použije nejprve oddělené, verzované JSON artefakty nad existující
  gold sadou (16 partií). Před generováním zahrnout celou modelovou/pipeline
  konfiguraci do run identity — současný resume kontroluje jen game/color a
  prompt hash, výchozí submissions soubor rozlišuje prompt variantu, ne model (P10).
- Prioritou zůstává lidské hodnocení existujících sporných párů (P9, N3);
  LLM recenze je verzovaný doplněk. Telemetrie (P6/N8) agreguje z JSON běhů.
- Archivní SQLite sidecar odložen do doby, kdy bude definován reader/query
  kontrakt a JSON přestane stačit; produkční `analytics.db` (D52/D53) nedotčena.
- Viz `AUDIT_INTEGRATION_2026-11-13.md` §16.5 a `03_ASPIRATIONAL_ROADMAP.md` §8.1.

## [DOCS-STATE] - 2026-12-23

Kontextový refresh po LLM narativním maratonu 2026-12-22; beze změny kódu.

- **Nový handoff:** `docs/SESSION_HANDOFF_2026-12-23.md` je jediný CURRENT STATE
  artefakt (HEAD `9885148`, bridge/extension 0.4.7, 759 passed / 18 deselected
  fast, ahead 21, otevřené smyčky: browser E2E, editor Haiku vs Luna, N2/N3/N4,
  telemetrie, N1a, N7).
- **Historizace:** `docs/SESSION_HANDOFF_2026-12-21.md` dostal banner
  SUPERSEDED (2026-12-23); zůstává jako datovaný snapshot.
- **Navigace:** `docs/00_DOCS_CONTRACT.md` (read order + autoritní tabulka +
  verzovací odkaz), `README.md` (odkaz na nový handoff; opraven misleading
  štítek testů — fast gate, 18 real-engine deselected), `README_en.md`
  (odkazy na aktuální handoff; obsahová synchronizace zůstává pending),
  `docs/03_ASPIRATIONAL_ROADMAP.md` (odkaz na current state).
- **Gate:** `scripts/verify_docs_trimming.py` aktivní sada 13 → **14** dokumentů.

## [EXT-ANALYZE-FIX] - 2026-12-22

Extension 0.4.7: oprava `ReferenceError: message is not defined` v background handleru `analyze`.

- **Příčina:** při doplnění `force` pro reanalýzu vznikl v `extension/background.js`
  v `async function analyze({ gameId, color, llm, side, depth })` řádek
  `if (message.force)`; `analyze` nemá parametr `message`, takže každé
  automatické i ruční spuštění analýzy (a tím i reanalýza na vyšší hloubku)
  selhalo s `message is not defined`. Opraveno na destructured `force`:
  `async function analyze({ ..., force })` + `if (force) payload.force = true;`.
- **Regresní test:** `tests/test_extension_background.py` kontroluje, že `analyze`
  nepoužívá `message` a předává `force`; celkem **759 passed / 18 deselected**.
- **Dopad:** opravuje automatický JSON reporting, ruční analýzu v panelu a
  reanalýzu na vyšší hloubku; bridge beze změny (0.4.7).

## [POSITION-DEEPDIVE] - 2026-12-22

Bridge 0.4.7, Extension 0.4.6: derived per-position deep-dive (d16–d24).

- **`scripts/analyze_position.py`:** samostatný CLI pro jednu FEN (Stockfish
  fresh process, MultiPV 1–5, výstup `position_analysis` v0.1: `fen`,
  `side_to_move`, `score_pov=side_to_move`, `depth_requested`, `lines` s
  `rank`/`depth`/`score_cp`/`mate`/`pv`/`pv_san`). Neukládá se do game cache
  ani nemění ACPL/klasifikaci partie.
- **`scripts/bridge.py`:** `run_position()` + `POST /jobs` `kind=position`
  (`fen`, `depth` v 16/18/20/22/24, `multipv` 1–5), worker result přes
  `GET /jobs/{id}`; timeout 240 s; async polling.
- **`extension/report.html` + `report.js` + `background.js`:** u vybrané
  pozice tlačítko „Prozkoumat pozici hlouběji“ a volba `d20/d22/d24`; výsledek
  se zobrazí jako derived anotace (strana na tahu, hodnocení z její
  perspektivy, MultiPV 3) přímo pod deskou. Při přepnutí pozice se starý
  výsledek skryje.
- **Testy:** `tests/test_analyze_position.py` (projekce řádků, invalid FEN,
  engine error), `tests/test_bridge.py` (position job + validace vstupů).
- **Debug / docs:** `docs/05_LLM_NARRATIVE_COACHING.md` přepsán na aktuální kánon;
  historický audit 2026-12-21 je v `_ARCHIVE`. Celkem
  **757 passed / 18 deselected**, mypy 80 PASS; docs budget 285 015 B.

## [REPORT-REANALYSIS] - 2026-12-22

Bridge 0.4.6, Extension 0.4.5: akce „Přepočítat hru“ na vyšší hloubce přímo v HTML reportu.

- **`extension/report.html` + `report.js`:** lišta `#reanalysis-depth` / `#reanalysis-run`
  nabízí vyšší hloubky (16/18/20) nad aktuální `GAME_DEPTH`; potvrzení upozorní,
  že jde o nový engine běh a čísla nejsou srovnatelná s původní hloubkou.
  Akce pošle `analyze` job s `llm:false`, `depth`, `force:true`, polluje `status`
  a po dokončení načte nový report (původní JSON zůstává ve Stahování).
- **`extension/background.js`:** `analyze` předává `force` do `/jobs`.
- **`scripts/bridge.py`:** `run_pipeline` pro `depth >= 16` používá `--mode deep`
  (rychlé tempo by u vyšší hloubky běžně skončilo partial reportem); `JOB_TIMEOUT_S`
  zůstává 900 s.
- **Poznámka:** jde o plný nový běh bez reuse starší engine cache; bezpečný
  reuse mezi depth neexistuje (`strict_depth`, `clear_hash`). Per-pozice
  deep-dive je navržený další krok.

## [REPORT-NARRATIVE-CONTROLS] - 2026-12-22

Bridge 0.4.5, Extension 0.4.4: volba hloubky a modelu přímo v HTML sekci Trenérský rozbor.

- **`extension/report.html` + `report.js`:** do `#narrative` přidány ovládací prvky
  `#narrative-depth` (compact/deep), `#narrative-profile` (profily z `/llm/status`)
  a `#narrative-editor-profile` (jen deep), stav v `#narrative-controls-note`;
  změna výběru znovu načte pouze cache (žádné automatické volání LLM), meta
  řádek ukazuje providera, model, `narrative_depth` a počet znaků.
- **`extension/background.js`:** `narrative` předává per-request `narrative_depth`,
  `profile`, `editor_profile` do GET i do `kind=narrative` jobu; `deep` jde dál
  přes async job.
- **`scripts/bridge.py`:** `resolve_selection_override()` pro per-request volby
  v GET `/games/{id}/narrative` i POST `/jobs` (`kind=narrative`); pro `deep`
  zůstává sync GET generování odmítnuté s `409 narrative_depth_requires_job`.
  Oprava `model` při ukládání deep narace: bere se vítězný **poslední stage**
  (editor), ne draft z prvního pokusu; `find_narrative` respektuje
  `narrative_depth`/`narrative_profile`.
- **Testy:** `tests/test_bridge.py` rozšířeno o všechny profily, custom override
  a per-request selection. Celkem **753 passed / 18 deselected**, mypy 80 PASS.

## [LLM-BRIDGE-UI] - 2026-12-22

Bridge 0.4.4, Extension 0.4.3: volba LLM modelu/hloubky a vložení klíče z options page.

- **Bridge `0.4.4`:** nové autentizované endpointy `GET /llm/status` a
  `POST /llm/config`; profily `default`/`luna`/`haiku`/`glm`/`custom`, hloubka
  `compact`/`deep`, editor profil pro `deep`. Klíče providerů přijaté z UI se
  ukládají jen do lokálního `data/llm_config.json` (práva 0600, nikdy se
  nevracejí v odpovědi ani nelogují) a předávají se subprocessu pouze v env;
  env klíče z `.env` mají přednost. Stav vrací jen `key_set` + `source`
  (`env`/`bridge`/`none`).
- **Async `deep`:** `POST /jobs` s `kind="narrative"` spustí v jednom workeru
  `generate_narrative` s vybraným draft/editor profilem (timeout 120 s) a
  `GET /jobs/{id}` vrací výsledný narrative záznam; synchronní GET při
  `generate=1` s `deep` vrací `409 narrative_depth_requires_job`. Cache identita
  `narratives` nově nese `narrative_depth` a `narrative_profile` (aditivní
  migrace, staré řádky jsou stale) — přepnutí modelu/hloubky nevrátí starou
  naraci.
- **Extension `0.4.3`:** options page má volbu hloubky narace, profilu modelu,
  editor profilu, vlastní provider/model a pole pro vložení/smazání API klíče;
  klíč se neukládá do `chrome.storage.local`, jen se jednou pošle na lokální
  bridge. Background pro `deep` používá narrative job + polling (180 s);
  `compact` zůstává synchronní GET. `report.js` beze změny.
- **Testy:** `tests/test_bridge.py` (redakce klíče, výběr profilu, validace,
  async deep job s env klíčem, 409 sync deep), `tests/test_analytics_db.py`
  (nové identity sloupce). Celkem **752 passed / 18 deselected**, mypy 80 PASS.
- **Poznámka k reanalýze na vyšším depth:** engine cache je vázaná na
  `(game_id,color,depth,nodes)` a `strict_depth=True`, takže bezpečný reuse
  mezi depth není; nabízená cesta je nový async `/jobs` run na cílovém depth
  (existující parametr `depth`) a případně později per-pozice deep-dive.

## [LLM-NARRATIVE-PIPELINE] - 2026-12-22

Vícestupňová narativní pipeline (`compact`/`deep`) a explicitní volba providera/modelu.

- **`services/narrative_pipeline.py`:** `compact` = jeden LLM call; `deep` =
  draft + faktický editor (`NARRATIVE_EDITOR_SYSTEM_PROMPT`), který smí jen
  zachovat nebo odstranit tvrzení podložená fact packem; fallback na draft při
  selhání editoru. Allowlist profilů `default`/`luna`/`haiku`/`glm` a explicitní
  `resolve_narrative_selection(provider, model)`; `narrative_profile_options()`
  vrací jen názvy provider/model a dostupnost, žádné klíče.
- **`services/llm_client.py` + `services/coaching_base.py`:** `_call_llm` a
  `safe_llm_call` přijímají `model_override` / `provider_name`+`model`; explicitní
  provider omezí kaskádu a nesáhne na jiný provider.
- **`tools/coaching_single_game.py` + `scripts/coach.py`:** nové volby
  `--narrative-depth compact|deep`, `--narrative-provider`, `--narrative-model`,
  `--narrative-editor-provider`, `--narrative-editor-model`; v `llm` bloku je
  `narrative_pipeline` metadata (stages, draft/editor provider/model). `deep`
  používá zbytek herního budgetu místo 25s single-call stropu.
- **`scripts/prepare_gold_narratives.py`:** `--pipeline-depth` a
  `--draft-profile`/`--editor-profile`; submission ukládá `pipeline_depth`.
- **Experiment `gold-v3` + facts02, deep = GLM draft → Luna editor (16 partií):**
  16/16 valid, gate **16/16**, 343 supported / 0 unsupported, Ø 894 znaků,
  Ø latence 24,3 s; zaznamenaná cena obou stage $0,01465 / 16 = $0,000916.
  Slepá recenze DeepSeek proti `gold-v3` Luna compact: avg 6 os **4,68 vs 4,66**,
  coaching_value **4,38 vs 3,94** (+0,44), evidence_coverage 4,94 vs 4,88,
  factual_accuracy 4,94 vs 5,00, critical 0/16 vs 0/16, páry 5/6/5.
  Produkční default zůstává `compact` + `base-v2`.
- **Testy:** `tests/test_narrative_pipeline.py` (deep/compact, fallback,
  profily, explicitní provider/model a izolace bez klíče). Celkem
  **748 passed / 18 deselected**, mypy 80 souborů PASS.

## [LLM-GOLD-V3-FACTS02] - 2026-12-22

Pozitivní fact pack v0.2 a prompt `gold-v3` (čisté partie + využití pozitivních faktů).

- **`services/narrative_vector.py`:** v0.2. `build_positive_profile()` počítá
  klasifikace tahů hráče z `analysis.moves`; vector nese fakta `positive.*`
  a renderer přidává `Tvoje tahy: ...` a `Fáze bez zaznamenané chyby: ...`.
  `build_narrative_vector_from_report()` přijímá volitelný `positive_profile`.
- **`tools/coaching_single_game.py` + `scripts/build_narrative_gold_set.py`:**
  produkční vektor i gold reference vector plní `positive_profile` ze stejného
  deterministického zdroje; gold sada zůstává stejných 16 partií.
- **`services/narrative_gold.py` + `scripts/prepare_gold_narratives.py`:**
  prompt `gold-v3` (hash `9a0a381b4d36882b`) nad `gold-v2`: pravidla pro
  partii bez flagovaných tahů (žádné „fakta neobsahují zápis“), povinné použití
  `Tvoje tahy`/`Fáze bez zaznamenané chyby` v „Co se povedlo“ a přesná šablona
  „Když …, tak …“.
- **Měření `gold-v2` vs `gold-v2 + facts02` (Luna, 16 partií):** samotný
  pozitivní fact pack je neutrální (Ø 6 os 4,62 vs 4,65; coaching_value 3,75 vs
  3,69; páry 4/7/5). **`gold-v3` + facts02:** gate **16/16**, 201 supported /
  0 unsupported, Ø 767 znaků, Ø $0,001325/narace, Ø 15,9 s; slepá recenze
  DeepSeek proti `gold-v2/facts02`: Ø 6 os **4,66 vs 4,54**, coaching_value
  **3,88 vs 3,62**, causality 4,50 vs 4,19, evidence_coverage 4,81 vs 4,69,
  critical 0/16 vs 0/16, páry 9/6/1 ve prospěch `gold-v3`.
- **`scripts/render_narrative_review_pack.py` + `samples/narrative_review_gold.md`:**
  pack nyní obsahuje i `gold-v3` (96 plných narací, aktuální facts v0.2 u partie);
  submission JSON ukládá `latency_s` a `usage` z `cascade_log`.
- **Testy:** `tests/test_narrative_vector.py` (positive profile, clean phases,
  v0.2), `tests/test_prepare_gold_narratives.py` (gold-v3 kontrakt). Produkční
  prompt zůstává `base-v2`.

## [LLM-GOLD-V2-REVIEW-PACK] - 2026-12-22

Prompt `gold-v2` a lidská čtecí vrstva plných textů zlaté sady.

- **`services/narrative_gold.py`:** nová verzovaná varianta `gold-v2`
  (hash `9b1f4e01e71744f4`) = `gold-v1` + pravidla z měření: zákaz řadicích
  tvrzení („největší propad“) bez opory ve faktech, přesná atribuce PV a slova
  „správně“, klasifikace tahu podle SAN (pěšec vs figura), zákaz připsané
  kauzality/psychologie, ACPL varování, koučovský standard a nejméně dva
  ukotvené tahy v plném tvaru.
- **`scripts/prepare_gold_narratives.py`:** podpora `gold-v2`; při opakovaném
  `--generate` se znovu použije jen text se shodným `prompt_hash` (jinak by
  stará narace po změně promptu tiše zůstala).
- **`scripts/render_narrative_review_pack.py` + `samples/narrative_review_gold.md`:**
  offline renderer a commitovaný vzorek se **plnými texty** všech 16 partií
  (base-v2/glm, gold-v1/glm, gold-v1/luna, gold-v2/luna, gold-v1/haiku),
  fact packem, gate a LLM recenzemi; `--fixture gold-02` vypíše jednu partii.
- **Měření `gold-v2` (OpenRouter `openai/gpt-6-luna`, 16 partií):** 16/16
  vygenerováno, gate 15/16 (1× `no_if_then_habit`, `gold-12`), claim audit
  145 supported / 0 unsupported, Ø 764 znaků. Slepá recenze
  `deepseek-v4.1-flash` (`gold-v1` vs `gold-v2`, 32/32 OK): critical 0/16 vs
  2/16, Ø 6 os 4,64 vs 4,46 (coaching_value 3,75 vs 3,88), páry 7/4/5 ve
  prospěch `gold-v2`, factual_accuracy 4,94 vs 4,81, evidence_coverage 4,88
  vs 4,19. Produkční prompt zůstává `base-v2`.
- **Testy:** `tests/test_prepare_gold_narratives.py` (gold-v2, prompt-hash
  invalidace) a `tests/test_render_narrative_review_pack.py` (plné texty,
  gate, recenze, `--fixture` filtr).

## [LLM-PROVIDERS-LEGACY-POLLINATIONS] - 2026-12-22

Pollinations (keyless `openai`) označen za legacy a odstraněn ze všech
providerů; bez nastaveného API klíče běží deterministický report.

- **`services/llm_client.py`:** `Pollinations` odstraněn z `PROVIDERS`,
  `PROVIDER_PRICING` i větve bez klíče. `_resolve_pinned_provider()` vrací
  při absenci `OPENROUTER_API_KEY` i `OPENCODE_API_KEY` prázdný řetězec
  (žádný pin); `keyless` pole a větve v `_call_llm`, `list_available_providers()`
  a `get_llm_status()` odstraněny. `POLLINATIONS_API_KEY` se nečte.
- **`tools/coaching_single_game.py`:** limit narrativu je vždy 1 600 znaků
  (1 100 bylo jen pro Pollinations); import `PINNED_PROVIDER` odstraněn.
- **Testy:** `tests/test_llm_pipeline_fix.py` ověřuje, že Pollinations není
  v `PROVIDERS`/`PROVIDER_PRICING`, že `POLLINATIONS_API_KEY` nic nezpřístupní
  a že bez klíčů je `pinned_provider` i `active_provider` `None`
  (`total_configured == 0`). pytest **732 passed / 18 deselected**.
- **Dokumentace:** `README.md`, `README_en.md`,
  `docs/05_LLM_NARRATIVE_COACHING.md` (Pollinations jako legacy odstraněn,
  bez klíče deterministický fallback). Bridge 0.4.3 a extension 0.4.2 beze
  změny.

## [LLM-PROVIDERS-OPENROUTER] - 2026-12-22

Zapojení OpenRouteru jako výchozího LLM provideru při `OPENROUTER_API_KEY`;
výchozí model `openai/gpt-6-luna` vybrán na zlaté sadě 16 partií.

- **`services/llm_client.py`:** nový provider `OpenRouter`
  (`https://openrouter.ai/api/v1/chat/completions`, hlavička
  `X-Title: lichess-analyzer-mcp`, routing přednostně na OpenAI s fallbackem,
  `OPENROUTER_MODEL` override). `_build_headers` aplikuje `extra_headers`;
  `usage.cost` se loguje jako `reported_cost_usd` a přepisuje odhad
  `cost_usd`; `provider` z odpovědi se loguje jako `provider_route`.
  `PROVIDER_PRICING["OpenRouter"]` = 0.10/0.50 USD/M tokenů (gpt-6-luna).
- **Výchozí výběr:** explicitní `LLM_PROVIDER` vyhrává; jinak OpenRouter při
  `OPENROUTER_API_KEY`, pak OpenCode Go při `OPENCODE_API_KEY`, jinak
  deterministický report (Pollinations odstraněn v následujícím entry).
  Legacy Cerebras/NVIDIA zůstávají vyřazené.
- **Měření zlaté sady (`gold-v1`, 16 partií, sekvenční probe, bez lidské
  rubriky):** `openai/gpt-6-luna` 16/16 validních, 14/16 deterministický gate
  (2× `too_few_move_refs`), 134 supported / 0 unsupported, Ø 14,8 s (max
  20,9 s), Ø $0,00109/narace; `anthropic/claude-haiku-5.5` 14/16 gate, ale
  2 vymyšlené tahy + 2 unsupported a Ø $0,00151; `openai/gpt-oss-120b` 8/16
  gate při Ø $0,00060; `deepseek/deepseek-v4-flash` 1/16 gate při Ø $0,00028;
  `google/gemini-3.1-flash-lite` 10/16 gate při Ø $0,00123. Reasoning modelům
  (`glm-5.3-flash`, `deepseek-v4.1-flash-*`, `qwen3.8-flash`, `gpt-5-nano`)
  vyčerpal `max_tokens` na reasoning (často 0 znaků). OpenCode Go
  `glm-5.3-flash` zůstává fallback.
- **Testy:** `tests/test_llm_pipeline_fix.py` ověřuje výchozí OpenRouter model
  a ceník, prioritu OpenRouter → OpenCode Go → deterministický fallback,
  hlavičky, payload routing a `reported_cost_usd`. pytest **732 passed / 18 deselected**,
  Ruff PASS, mypy PASS (79 souborů).
- **Dokumentace:** `README.md`, `README_en.md`,
  `docs/05_LLM_NARRATIVE_COACHING.md` §6.1 (tabulka měření a rozhodnutí);
  docs budget zvýšen na 322 kB (`scripts/verify_docs_trimming.py`). Bridge
  0.4.3 a extension 0.4.2 beze změny.

## [LLM-PROVIDERS-LEGACY-REMOVAL] - 2026-12-22

Vyřazení legacy přímých providerů Cerebras a NVIDIA; výchozí LLM kanál je
OpenCode Go (OpenCode API mix).

- **`services/llm_client.py`:** `PROVIDERS` a `PROVIDER_PRICING` bez Cerebras
  a NVIDIA; `DEFAULT_PROVIDER=cerebras` i NVIDIA větve kaskády odstraněny.
  Výchozí výběr zůstává OpenCode Go při `OPENCODE_API_KEY`, jinak Pollinations;
  volitelná kaskáda už legacy providery neobsahuje.
- **Testy:** `tests/test_llm_pipeline_fix.py` ověřuje výchozí OpenCode Go model,
  absenci legacy providerů v `PROVIDERS`/`PROVIDER_PRICING` a ignorování
  `NVIDIA_API_KEY`/`CEREBRAS_API_KEY`; `tests/test_provider_health.py`
  a `tests/test_output_enrichment.py` používají neutrální/OpenCode názvy.
- **Dokumentace:** `README.md`, `README_en.md`, `docs/05_LLM_NARRATIVE_COACHING.md`
  (legacy Cerebras/NVIDIA vyřazeny, default OpenCode API mix). Bridge 0.4.3
  a extension 0.4.2 beze změny.

## [NARRATIVE-PROMPT-AB] - 2026-12-22

Srovnání výzkumného promptu `gold-v1` proti stávajícímu produkčnímu promptu
`base-v2` na stejné schválené 16členné zlaté sadě, stejném modelu
(OpenCode Go / `glm-5.3-flash`), jednom běhu na variantu, bez změny produkčního
promptu.

- **`services/narrative_gold.py`:** `prompt_contract()` a
  `build_prompt_for_variant()` pro `gold-v1` a `base-v2`.
- **`scripts/prepare_gold_narratives.py`:** `--prompt-variant gold-v1|base-v2`;
  oddělené lokální soubory requestů/submissions podle varianty.
- **Lokální běhy:** oba 16/16 narací, 0 provider failures.
- **Deterministická evaluace (popisný výsledek, n=16, jeden běh, bez lidské
  rubriky):**

  | Varianta | Gate pass | Supported claimy | Unsupported | Ø znaků |
  |---|---:|---:|---:|---:|
  | `gold-v1` | **15/16** | 346 | 1 | 1376,8 |
  | `base-v2` | 14/16 | 311 | 2 | 1288,1 |

  `gold-v1` jediný nález: `GBjpFDms` `3. exd5` (známé, uživatelem přijaté).
  `base-v2` nálezy: `pzWCOnl0` `31. Rxc3` (hard validator + claim audit)
  a `GBjpFDms` číslo `20` (claim audit).
- **Testy:** přidán test baseline varianty; gates pytest **730 passed /
  18 deselected**, Ruff PASS, mypy PASS (79), docs trimming PASS, version
  gate PASS. Nejde o důkaz superiority; rozhodne lidská rubrika.

## [NARRATIVE-GOLD-PREMATURE-FILTER] - 2026-12-22

Revize zlaté sady po lidské kontrole: žádná předčasně ukončená partie nesmí
být v golden setu. Bridge ani extension se nemění.

- **`scripts/build_narrative_gold_set.py`:** čte hlavičku PGN
  `[Termination]`, vyžaduje `Normal`, minimálně 10 vlastních tahů hráče a
  20 půltahů; krátké/opuštěné partie vyřazuje. Přidán `--pgn`, count
  `excluded_premature_termination` a pravidla v `selection.rules`.
- **Lidská revize:** `gold-02` (`GBjpFDms`) potvrzen jako OK (nález `3. exd5`
  zůstává známý); `gold-13` (`vOjFS4SP`) má `Termination=Time forfeit`
  a byl vyřazen. Při kontrole měly Time forfeit i další původní kandidáti
  (`7l87b8eb`, `PyepdcKo`, `2mzYxm4e`, `DMbQsVca`, `NnuapdcN`, `w7S9qseC`)
  a krátké byly `l9ccxbxU`, `UGs1Bk9G`, `72CFbMTM`.
- **Převýběr:** 277 způsobilých párů, 141 vyřazeno pro nesplněný termination/
  minimální délku → 16 kandidátů (8 white / 8 black; 8 výher / 6 proher /
  2 remízy; 8 s endgame; 8 rozhodujících; 13 s PV; 3 čisté — nyní všechny
  plnohodnotné s více fázemi). Zachováni 4 původní (`AsSFOQVG`, `ftlD15CX`,
  `LHpgHgl7`, `GBjpFDms`), 12 nových.
- **`scripts/prepare_gold_narratives.py`:** při resume filtruje staré narace
  na aktuální request klíče, takže vyřazené partie neulpívají v submissions.
- **Dogenerování a evaluace:** 16/16 narací (`glm-5.3-flash`, 0 failures);
  harness: 346 supported / 1 unsupported / 0 contradicted / 0 unverifiable,
  deterministická brána 15/16. Jediný neúspěch je `gold-13` (`GBjpFDms`,
  dříve `gold-02`) se známým nepodloženým `3. exd5`, který uživatel označil OK.
- **Testy:** rozšířený builder test (premature termination + krátká partie
  vyřazeny) a resume filtr; gates pytest **729 passed / 18 deselected**,
  Ruff PASS, mypy PASS (79), docs trimming PASS, version gate PASS.

## [NARRATIVE-GOLD-GENERATION] - 2026-12-22

Rešerše pro přípravu narací, experimentální prompt `gold-v1` a živé vygenerování
16 narací nad schválenou zlatou sadou. Produkční prompt ani validátor se nemění.

- **Research memo:** `.session/2026-12-22_narrative_research.md` shrnuje
  šachovou expertizu (chunking/templates, deliberate practice), pedagogiku
  (Hattie & Timperley: task/process/self-regulation; worked examples a
  kognitivní zátěž), groundovanou generaci (FActScore/AIS) a aktuální chess
  commentary výzkum (ACT-Eval 2026, CCC 2025). Zdrojové URL jsou v memu.
- **`services/narrative_gold.py`:** verzovaný experimentální prompt `gold-v1`
  (hash `767441a2f9b5da4f`): rozšíření stávajícího v2 systémového promptu o
  jeden hlavní mechanismus, pozorovatelné chování místo osobnostní chvály,
  přenositelný návyk s ověřitelným cvičením, důkazní kázeň, hypotéza vs. fakt,
  PV vs. skutečná partie a respekt k ACPL varování.
- **`scripts/prepare_gold_narratives.py`:** offline bundle requestů z 16
  referenčních vektorů (`data/narrative_gold_requests.json`, ignored) a
  explicitní provider cesta `--generate` s průběžným ukládáním a resume.
- **Živé generování (OpenCode Go, `glm-5.3-flash`):** 16/16 narací, 0 failures,
  lokální `data/narrative_gold_submissions.json`; žádný secrets/texty reportů
  se necommitovaly.
- **Harness (`data/narrative_eval_report.json`):** 16 vyhodnoceno; claim audit
  355 supported / 0 contradicted / 2 unsupported / 0 unverifiable; deterministická
  brána prošla 14/16. Nálezy k lidskému posouzení: `gold-02` uvádí
  nepodložený tah `3. exd5` (hard validator + claim audit) a `gold-13` číslo
  `4` v „od 4. řekni“ mimo fakta. Žádný contradicted outcome ani falešná
  inverze výsledku.
- **Oprava claim auditu při ostrém běhu:** číslované tahy uvnitř PV faktů
  (`engine_lines_pv`, `played_pv`) jsou nyní podložené svým fact ID; pole
  šachovnice (`c8`, `b7`) se nemýlí s číselnými tvrzeními; univerzální fázové
  tvrzení vyžaduje „všechny chyby“, ne frázi „ze všech fází“.
- **Testy:** nové `tests/test_prepare_gold_narratives.py` a rozšířený
  `tests/test_narrative_claims.py`. Gates: pytest **729 passed / 18 deselected**,
  Ruff PASS, mypy PASS (79 souborů), docs trimming PASS, version gate PASS.

## [NARRATIVE-EVAL-HARNESS] - 2026-12-22

Offline evaluační harness nad schválenou zlatou sadou (N6/I5). Žádné volání
LLM providera, žádná změna bridge/extension ani produkčního validátoru.

- **`scripts/evaluate_narrative_gold.py`:** načte gold manifest a volitelné
  `--narratives` (JSON list nebo mapa `game_id:color -> text`), ke každému
  kandidátu sestaví textový fact pack z jeho `reference_vector`, spustí
  `validate_narrative_format`, `validate_specificity`, `validate_outcome_claim`
  a `audit_narrative_claims` a vydá JSON report.
- **Automatická brána:** odděluje soft porušení od tvrdých; reportuje
  `deterministic_gate.passed/reasons`, kritické claim skupiny (výsledek, tahy,
  čísla, fáze) a claim status county. Není to náhrada lidského rozhodnutí.
- **Lidská rubrika:** 6 os (`factual_accuracy`, `move_pv_attribution`,
  `causality`, `coaching_value`, `readability`, `evidence_coverage`) na škále
  1–5 + samostatný `critical_error` stop-flag a seznam kritických typů chyb;
  výchozí šablona je `pending`/`null`, bez automaticky vyplněných skóre.
- **Lokální dry-run:** `data/narrative_gold_candidates.json` (16 kandidátů) →
  `data/narrative_eval_report.json`: 16 missing_narrative, 0 evaluated (žádné
  podklady od modelu zatím nejsou). Report je lokální ignored soubor.
- **Testy:** `tests/test_evaluate_narrative_gold.py` (validní narace projde
  gate, contradicted outcome selže s viditelnou claim evidencí, chybějící
  narace je explicitní, oba vstupní formáty). Gates: pytest **724 passed /
  18 deselected**, Ruff PASS, mypy PASS (78 souborů), docs trimming PASS,
  version gate PASS.

## [NARRATIVE-CLAIM-AUDIT] - 2026-12-22

První deterministický **claim-level audit** narace proti narrative vektoru (N3).
Bridge, extension ani produkční prompt/validátor se nemění; jde o auditní vrstvu.

- **`services/narrative_claims.py`:** `audit_narrative_claims(text, vector)`
  vydává stabilní `claim_id`, typ, text, `status`
  (`supported` / `contradicted` / `unsupported` / `unverifiable`),
  `evidence_fact_ids` a `detail`. Kontroluje:
  - výsledek pro hráče (věty v `Co se stalo` i mimo něj);
  - číslované odkazy na tahy a výslovná „správně bylo <SAN>“;
  - číselné hodnoty (procenta, počty, hodnocení) proti faktům vektoru;
  - jednoduchá tvrzení o rozložení chyb podle fází (`všechny` / `nejvíce`).
- **Pravidla:** `10 minut` je povolená délka cvičení a do číselných tvrzení se
  nepočítá; `unverifiable` se používá při chybějících faktech, ne jako skryté
  „supported“. Výsledek je read-only audit; tvrdé blokování v pipeline zůstává
  na pozdější kalibraci na schválené zlaté sadě.
- **Testy:** `tests/test_narrative_claims.py` (výsledek, tahy, nejlepší tah,
  čísla, fázové distribuce, chybějící fakta a evidence ID). Gates:
  pytest **720 passed / 18 deselected**, Ruff PASS, mypy PASS (78 souborů),
  docs trimming PASS, version gate PASS.
- **Stav I2:** uživatel schválil 16 kandidátů z `data/narrative_gold_candidates.json`;
  lidská rubrika jednotlivých faktů zůstává otevřená.

## [NARRATIVE-GOLD-CANDIDATES] - 2026-12-22

Kandidátní zlatá sada pro evaluaci narací (I2) a adapter report → vektor.
Bridge ani extension se nemění.

- **`services/narrative_vector.py`:** `build_narrative_vector_from_report()`
  staví referenční `narrative_fact_vector` z uloženého compact 2.9 + detailed 1.2
  reportu (včetně PV faktů, piece_reads a pattern hypotéz) pro evaluaci bez
  použití starého LLM textu jako pravdy.
- **`scripts/build_narrative_gold_set.py`:** deterministický výběr kandidátů
  z propojených report + cache dvojic (depth 14, kategoriální vyvážení barev,
  výsledků, fází, rozhodujících momentů, PV, čistých partií a rozdílu
  nejlepšího tahu). Jedna perspektiva na `game_id`, rozdělení `dev`/`test` po
  hrách, prázdný `human_review` template; bez uživatelských jmen, textů reportů,
  PGN, tokenů a secrets.
- **Lokální výběr (`data/narrative_gold_candidates.json`, ignored):**
  458 způsobilých párů → 16 kandidátů (8 white / 8 black; 8 výher / 6 proher /
  2 remízy; 8 s endgame; 8 rozhodujících; 13 s PV; 8 s PV po odehraném tahu;
  3 čisté partie; split 11 dev / 5 test).
- **Testy:** `tests/test_narrative_vector.py` (adapter reportu) a
  `tests/test_build_narrative_gold_set.py` (eligibility, vyváženost, unikátní
  hry, split, reference vector, human review pending, privacy). Gates:
  pytest **716 passed / 18 deselected**, Ruff PASS, mypy PASS (77), docs
  trimming PASS, version gate PASS.

## [NARRATIVE-FACT-HASH-CACHE] - 2026-12-22

Bridge **`0.4.3`** (extension beze změny `0.4.2`): cache identita narací nyní
nese `input_facts_hash` — obsahový otisk skutečných faktů dané partie.

- **`tools/coaching_single_game.py`:** v2 nastavuje `input_facts_hash` na
  `narrative_vector.hash`; v1 (kill switch) na hash textového fact packu.
  Hodnota je součástí `llm.narrative_identity` v reportu.
- **`scripts/analytics_db.py`:** aditivní sloupec `input_facts_hash` v
  `narratives`; `NARRATIVE_IDENTITY_COLUMNS` a migrace ho vyžadují. Staré řádky
  bez něj mají neúplnou identitu a nejsou servírované jako aktuální cache.
- **`scripts/bridge.py`:** očekávaná identita bere `input_facts_hash` z
  aktuálního reportu (`llm.narrative_vector.hash`, případně
  `llm.narrative_identity.input_facts_hash`); report fallback bez validního
  hashe se odmítne a generování bez hashe selže místo uložení trvale
  nepoužitelné cache. Konflikt mezi vektorovým a identity hashem je neplatný.
- **Testy:** `tests/test_analytics_db.py` (roundtrip a stale mismatch nového
  sloupce), `tests/test_bridge.py` (report s vektorem, persist identity s
  `input_facts_hash`, odmítnutí DB cache po změně faktového hashe),
  `tests/test_audit_narrative_corpus.py` (DB identita včetně nového sloupce).
  Gates: pytest **714 passed / 18 deselected**, Ruff PASS, mypy PASS (77),
  docs trimming PASS, version gate PASS.

## [NARRATIVE-VECTOR-I3] - 2026-12-22

Interní deterministický `narrative_fact_vector` (v0.1) a read-only I1 audit
korpusu. Bridge ani extension se nemění, veřejné JSON kontrakty (compact 2.9 /
detailed 1.2 / game_full 1.0) zůstávají beze změny.

- **`services/narrative_vector.py`:** odvozený typovaný vektor s atomickými
  fakty (`id`, `entity`, `kind`, `claim`, `value`, `source`, `status`
  `measured`/`derived`/`hypothesis`), odděleným seznamem `gaps` a
  `narrative_vector_hash()` počítaným z obsahu faktů konkrétní partie (nejen
  z verze kódu/contractu). `render_fact_pack_v2()` je jediný textový renderer.
- **`services/narrative_v2.py`:** `build_fact_pack_v2()` deleguje na vektor;
  faktický text a vektor nemohou driftovat. `phase_profile` je zároveň v
  exportech pro render.
- **`tools/coaching_single_game.py`:** v2 pipeline staví vektor jednou a do
  `llm.narrative_vector` publikuje pouze metadata (schema, version, hash,
  počet faktů/gapů), nikoli nový veřejný report. Cache identita se tím nemění.
- **`scripts/audit_narrative_corpus.py`:** privacy-safe manifest lokálních
  reportů, game_cache a `analytics.db` narací (počty, verze, identity,
  linked/cache-only/report-only klíče, kandidáti pro gold set; bez jmen, textů
  narací, PGN, tokenů a secrets).
- **Testy:** `tests/test_narrative_vector.py` (atomicita, provenience, statusy,
  obsahový hash, PV větve, chybějící měření, render konzistence) a
  `tests/test_audit_narrative_corpus.py` (linking, invalid JSON, privacy, DB
  identity). Gates: pytest **713 passed / 18 deselected**, Ruff PASS, mypy PASS
  (77 souborů), docs trimming PASS.

## [EXT-DOWNLOAD-DIRS] - 2026-12-21

Extension **`0.4.2`** (bridge beze změny `0.4.2`): volitelné složky pro ukládání
reportů a automatické ukládání LLM rozboru.

- **`extension/downloads.js`** (nový sdílený helper): sanitizace relativní složky
  ve Stahování (`chess` výchozí, bez `..`, absolutních cest, drive písmen a znaků
  `<>:"|?*`).
- **`options.html` + `options.js`:** nové volby `jsonDir` (JSON reporty, výchozí
  `chess`) a `mdDir` (MD reporty LLM rozboru, výchozí `chess`) v
  `chrome.storage.local`; validace cesty před uložením.
- **`background.js`:** `ensureDownload()` ukládá JSON reporty do `jsonDir`
  (dedupe klíč `downloaded:<soubor>` pro výchozí `chess`, jinak `downloaded:<složka>/<soubor>`).
- **`report.js` + `report.html`:** LLM rozbor se po načtení vždy automaticky uloží
  do `mdDir` jako `analyza_<id>_<barva>_d<hloubka>.md` (`overwrite`); identický
  obsah na stejné cestě se neukládá znovu, tlačítko „Uložit .md“ uložení vynutí.
  Meta řádek zobrazí cestu k MD.
- **Testy:** `tests/test_extension_downloads.py` (Node test sanitizeru, syntaxe
  všech extension skriptů, zapojení voleb a auto-save).

## [NARRATIVE-OPTIN-N1b] - 2026-12-21

N1b: oddělení zobrazení uložené narace od volání LLM providera (bridge **`0.4.2`**,
extension **`0.4.1`**). Otevření reportu už na cache miss samo nespustí LLM.

- **`bridge.py`:** `GET /games/{id}/narrative` vrací bez parametrů jen aktuální DB
  cache nebo report fallback; při miss vrací `200` s `status=not_generated`,
  `source=none`, `cache_hit=false`, `opt_in_required=true` a prázdným `report` bez
  volání providera. Explicitní opt-in je `generate=1` (vygeneruje jen při miss) nebo
  `refresh=1` (force refresh, beze změny). `generate=1` s platnou cache cache reuse.
- **`extension/background.js` + `report.js` + `report.html`:** narrative zpráva
  předává `generate=1`; při otevření reportu se načítá jen uložená narace. Při
  `not_generated` UI vysvětlí, že generování odešle tahy a fakta externímu LLM, a
  vyžádá klik na „Vygenerovat rozbor“; tlačítko „Vygenerovat znovu“ posílá
  `refresh=1`; export `.md` je skrytý, dokud narace neexistuje.
- **Testy:** `tests/test_bridge.py` (cache miss bez opt-in nevolá generátor,
  `generate=1` generuje/reuse cache, stale cache a legacy report se bez opt-in jen
  odmítnou, refresh beze změny).

## [NARRATIVE-CACHE-N1] - 2026-12-21

N1: verze a identita narrativní cache (bridge **`0.4.1`**, extension beze změny
`0.4.0`). Staré řádky v `analytics.db` bez identity se už nepoužijí jako aktuální
narace; report fallback bez identity se odmítne a narace se vygeneruje znovu.

- **`narrative_v2.py`:** verzované kontrakty `NARRATIVE_CONTRACT_VERSION`,
  `NARRATIVE_PROMPT_VERSION`, `NARRATIVE_FACT_PACK_VERSION`,
  `NARRATIVE_VALIDATOR_VERSION`, `fact_pack_variant()` a
  `narrative_contract_identity()` (prompt hash, fact-pack variant/hash včetně
  zdrojového hashe modulu, validator verze).
- **`analytics_db.py`:** aditivní sloupce tabulky `narratives` (`contract`,
  `prompt_version`, `prompt_hash`, `fact_pack_version`, `fact_pack_variant`,
  `fact_pack_hash`, `validator_version`, `analysis_run_id`, `engine_policy`,
  `depth`, `cache_identity`), idempotentní migrace starších DB,
  `narrative_identity_matches()` odmítne staré/neúplné nebo nekonzistentní řádky.
- **`bridge.py`:** `generate_narrative()` ukládá identitu z výstupu (analysis
  `run_id`, engine policy, depth, kontrakt); cache i report fallback se ověřují
  proti aktuálnímu kontraktu a deterministickému `run_id` pro `--mode fast`,
  jinak se regenerují. `refresh=1` zůstává force refresh.
- **`coaching_single_game.py`:** detailed `llm.narrative_identity` je aditivní
  provenanční pole (schema 1.2 beze změny).
- Testy: `tests/test_analytics_db.py`, `tests/test_narrative_v2.py`,
  `tests/test_bridge.py` (migrace, roundtrip identity, stale cache, variant
  switch, report fallback, uložení identity z generátoru).

## [VERSIONING] - 2026-12-21

Skokový bump po vícenásobných nezávislých iteracích: **Bridge `0.4.0`**
(předtím `0.3.4`) a **Extension `0.4.0`** (předtím `0.3.0`). Oba byly naposledy
bumpnuty v `1abbac2`; od té doby přibyly feature commity bez verzování. Jde o
minor bump (aditivní API/UI feature a behaviorální opravy), ne o schema bump:
compact 2.9, detailed 1.2, cross-game 1.4 a `game_full` 1.0 beze změny.

- **Bridge `0.3.4` -> `0.4.0`:** analytické endpointy a DB pole (`ed714e5`,
  `0f99012`, `60f598b`), force refresh a color/depth sémantika narací, validace
  `depth`/`llm`/`force` (`9c7f38d`), card/policy změny (`d36f288`, `82158df`).
- **Extension `0.3.0` -> `0.4.0`:** report flow/HUD/grafy/quick-nav (`82158df`,
  `0f99012`, `1faa29d`), klikací tahy v narativu a ECO z DB (`60f598b`),
  `piece_reads` chip `(PV)` bez kreslení na statickou desku (`0cea379`,
  `9c7f38d`), depth plumbing do timeline/narace (`9c7f38d`).
- **Nový gate `scripts/verify_bridge_version.py`:** každá změna
  `scripts/bridge.py` vyžaduje bump `VERSION`, každá změna `extension/**`
  vyžaduje bump verze v `extension/manifest.json`; obě musí být uvedeny na
  začátku `CHANGELOG.md`. Příkaz před commitem:
  `python -X utf8 scripts/verify_bridge_version.py --base origin/main`
  (bez `--base` kontroluje necommitnuté změny proti `HEAD`). Testy v
  `tests/test_verify_bridge_version.py`. Pravidlo a příkaz jsou v
  `docs/SESSION_HANDOFF_2026-12-21.md` §6 a `docs/00_DOCS_CONTRACT.md` §3.

## [DOCS-LLM-NARRATIVE-AUDIT] - 2026-12-21

Hloubkový audit a uzavření session k LLM narativnímu coachingu (bez změny
runtime kódu; kódové commity `6e044bb` a `d36f288` jsou před tímto auditem).

- Nový aktivní kánon **`docs/05_LLM_NARRATIVE_COACHING.md`**: architektura a tok
  dat, co bylo dosaženo (OpenCode Go, fact pack v2, validace, měření), katalog
  chyb/omylů **E01–E16** (mj. `cp` konflikt, falešný `ungrounded_move`, retry
  přes 28 s bridge limit, inverze výsledku `FtWMkUWV`, chybějící model v DB,
  retry, cache bez verze, chybějící soupeřova data, mylné předpoklady
  o modelech, stale kontext, mypy regrese) a deep-dive veřejných zdrojů (Lichess blog,
  Chess.com, Dan Heisman, Hattie & Timperley, data-to-text NLG, FActScore,
  Lost in the Middle, CoVe, Re3/DOC, Anthropic/Google prompting, plain
  language) s mapováním na pipeline. Obsahuje i výsledky variant A/B/C a
  otevřené úkoly **N1–N9** (priorita: verzování/invalidace cache narací,
  latence/5xx, soupeřovy chyby, sémantická validace).
- Nový current-state handoff **`docs/SESSION_HANDOFF_2026-12-21.md`**; starý
  `docs/SESSION_HANDOFF_2026-11-17.md` označen bannerem SUPERSEDED a ponechán
  jako historický snapshot. Aktualizován `docs/00_DOCS_CONTRACT.md` (read
  order, autorita) a `README.md` (aktuální stav 672 fast testů, odkazy).
- `scripts/verify_docs_trimming.py`: aktivní sada rozšířena na 13 souborů
  (nový kánon + nový handoff); dokumentační rozpočet zvýšen z 250 kB na
  320 kB s odůvodněním (trvalý kánon + rešerše zdrojů; skutečná velikost
  ~301 kB). Gate PASS.
- Audit odhalil mypy regresi z `rich` varianty: `narrative_v2.py` `best_pv` bez
  anotace (1 error / 76 souborů) → opraveno `best_pv: list[Any]`, commit
  `[TYPING]` `db89373`; mypy green 76 souborů, pytest 672 passed / 18 deselected,
  ruff clean, `verify_docs_trimming.py` PASS.
- Kontextové artefakty: aktualizován lokální ignored `.ai_state.json`
  (session 2026-12-21, aktuální HEAD, testy 672/18, narrative sekce, docs
  odkazy, open issues včetně N1–N9 a bezpečnostní poznámky k ignored indexu),
  přidán `.session/2026-12-21_context.md`, starý `.session/2026-09-05_context.md`
  označen jako historický snapshot. Poznámka: `.ai_state.json` a generovaný
  `index_lichess-analyzer-mcp.md` jsou v `.gitignore`; index je stale (2026-11-08)
  a obsahuje starý API klíč — doporučena rotace a odstranění, necommitovat.

## [NARRATIVE-FIX + VARIANTS] - 2026-12-20

- **BUG FtWMkUWV (0-1 za černého = výhra, narace tvrdila prohru):**
  `build_fact_pack_v2` nyní uvádí explicitní `Výsledek pro hráče:
  VÝHRA/PROHRA/REMÍZA (kdo vyhrál)` místo spoléhání na číselný zápis; prompt
  má pravidlo 0 (výsledek se nikdy neobrací) a `validate_outcome_claim()`
  detekuje inverzi v sekci „Co se stalo“ jako retryable `outcome_mismatch`.
  Navíc `Chyby podle fází` (všechny fáze), české názvy pattern hypotéz
  (`B/C/T/U`), `in_check_before` a `player_outcome()` pro mapování výsledku.
- **Bridge:** `generate_narrative` už neukládá narativ, který neprošel
  validací: odmítne tvrdá porušení (`outcome_mismatch`, `ungrounded_move`,
  chybějící sekce, `forbidden`, prázdný text); drobná porušení
  (`too_long`, `ungrounded_number`, `generic`) propustí. `_llm_attempts`
  publikuje `model`, bridge ho bere i z `cascade_log` (oprava prázdného
  `model` v DB). Retry v `coaching_single_game` se spouští jen pro tvrdá
  porušení a zůstává v LLM budgetu; soft-only vrací hned první odpověď.
- **Varianta B (`NARRATIVE_FACT_VARIANT=rich`):** volitelný fact pack
  přidává ověřená pokračování `Pokračování nejlepšího tahu` / `Po zahrání`
  z `engine_lines` / `pv_played` a promptní pravidlo k jejich použití.
  Výchozí zůstává `base`; rozhodnutí po srovnání variant.
- **Srovnání variant (3 partie, přímé API, 2026-12-20):** GLM `base` 3/3
  validní (13,8–16,9 s); GLM `rich` 3/3 validní (15,9–17,9 s, vyšší SNR na
  Wx4YWqTx 0,85 vs 0,75, na 8YrryOy0 naopak nižší 0,46 vs 0,75);
  DeepSeek `base` 1/3 (dvě volání 72–74 s spálila celý `max_tokens` na
  reasoning, `finish=length`, prázdný obsah) → DeepSeek zůstává jen opt-in.
- **Ověřeno:** `refresh_narrative_bridge` na FtWMkUWV/black → OpenCode Go /
  glm-5.3-flash, 18,5 s, 1 290 znaků, správně „Vyhrál jsi s černým“,
  `model=glm-5.3-flash`; oprava uložené narace v `data/analytics.db`.
  Pytest 672 passed / 18 deselected, ruff čistý.

## [OPENCODE-GO + NARRATIVE-QUALITY] - 2026-12-20

- `services/llm_client.py`: nový provider **OpenCode Go** (`OPENCODE_API_KEY`,
  `OPENCODE_GO_MODEL`, default `glm-5.3-flash`, base URL
  `https://opencode.ai/inference/go/openai/v1`) s hlavičkami
  `x-opencode-session` (stabilní per-proces) a `User-Agent: lichess-analyzer-mcp/1.0`,
  volitelným `reasoning_effort` a logováním `usage.opencode` (billing_source,
  allowance). Když `LLM_PROVIDER` není nastavený a `OPENCODE_API_KEY` existuje,
  výchozí provider je OpenCode Go místo keyless Pollinations (bez klíče beze změny).
  `verify_api_keys()` používá stejnou hlavičkovou helper funkci.
- `services/narrative_v2.py`: fact pack v2 už neobsahuje zakázaný token `cp`
  (engine „Okolnosti“ se čistí od cp a redundantního kandidátského/motiv
  boilerplate), přidán český tvar barvy, profil fází (ACPL / tahů / chyb) a
  celkový počet flagovaných tahů. `validate_specificity` přijímá správný tah
  s číslem půltahu (`19... Bxc5`), pokud ho fact pack groundeduje jako
  `správně bylo Bxc5`; `specificity_score` počítá takový tah jako anchor.
  Prompt v2: přesná procenta bez zaokrouhlování, zákaz dopočítaných čísel,
  coachingový důraz na hlavní vzorec, bezpečnostní marže 120 znaků pod tvrdým
  limitem (proti retry za 3 znaky přes limit).
- `tools/coaching_single_game.py`: v2 fact pack dostává `phase_stats`; retry po
  porušení kontraktu je omezen zbývajícím LLM budgetem (celkový čas LLM zůstane
  <= 25 s, tedy pod 28s limitem bridge) a validuje i specificitu v2. Retry note
  je konkrétní podle typu porušení.
- Ověřeno: pytest 669 passed / 18 deselected, ruff čistý; živý běh
  `coach.py --game-id 8YrryOy0 --color white --mode fast --format detailed`
  → OpenCode Go / `glm-5.3-flash`, 18,0 s, `llm.status=ok`,
  `format_valid=true`, 1 503 znaků, `usage.opencode.billing_source=go`,
  allowance 0,00038 $.

## [NARRATIVE-V2] - 2026-12-12

Implementace Sonnet patch setu `chess\patch_sonnet\` s rozhodnutími autora.

- Backend v2 je výchozí: `scripts/coach.py` nastavuje `NARRATIVE_V2=1`, pokud
  proměnná není explicitně nastavená (`=0` = v1). Bridge 0.3.4.
- `services/narrative_v2.py`: bohatší fact pack, prompt s ukotvenými tahy,
  `validate_specificity` a `specificity_score`. Opravy proti falzifikaci:
  žádný vymyšlený zlom při absenci změny šance, relaxace počtu tahů podle
  faktů, SNR nepočítá „23.“ jako větu.
- Patch `0001` napojen na `build_response`: v2 system prompt, retry přes v2
  prompt, `NARRATIVE_CHAR_LIMIT` default 1600 i pro Pollinations ve v2.
- Extension 0.3.0: `tokens.css` (`--lcb-*`), nový glass toast s fold tlačítkem,
  renderer rozboru přes DOM bez `innerHTML`, skeleton + retry, metadata včetně
  `source`. Rozbor zůstává **pod** seznamem chyb (rozhodnutí autora).
- Harness `make_harness.py` a `make_auto_harness.py` inlineují externí CSS,
  aby PNG odpovídalo reálnému extension UI.
- Audit `AUDIT_NARRATIVE_V2.md` ponechán mimo `docs/` (rozpočet 249976/250000 B).
- Ověřeno: pytest 664 passed / 18 deselected, ruff/mypy čistý (76 souborů),
  docs verify PASS, JS syntax OK, ASCII filenames OK; v2 generation na
  `1TFvG0wG` -> Pollinations 982 znaků, 4 nadpisy, 3 tahy, if-then přítomen; PNG
  100 % i 150 % zoom a auto panel bez chyb v konzoli.

## [NARRATIVE-HTML] - 2026-12-12

LLM narativ v HTML reportu místo deterministického souhrnu.

- `GET /games/{id}/narrative?color=<pov>&refresh=` nyní vrací LLM narativ: DB
  `narratives` (game_id, color) → existující report s reálným providerem →
  jednorázové `coach.py` s LLM nad existující cache (timeout 28 s < MV3 30 s).
- Deterministický `--no-llm` report se nadále ukládá, ale HTML ho nezobrazuje;
  při selhání LLM se vrátí explicitní `status=degraded_llm`, ne tichá záměna.
- Sdílený lock brání dvojímu generování; výsledek je v DB a při dalším otevření
  se načte za ~4 ms.
- `background.js` předává barvu hráče; `report.js` ukazuje „Generuji narativ…“
  a metadata provider/znaky/source.
- Ověřeno: `generate_narrative` na `KF8OroDw` → Pollinations 607 znaků, podruhé
  4,3 ms z cache; harness panel bez chyb v konzoli; pytest 658.

## [UI-REDESIGN] - 2026-12-12

Implementace Sonnet 5.5 artifacts (`chess\files\`) po kontrole diffů.

- `report.html`: tokeny `--focus`, `--fs-*`, `--sp-*`; `--dim` #757575 → #8a8a8a
  (4,0 → 5,3:1); 10 px → 11 px u hero KPI, souřadnic, swing side a os; focus
  ring přes token; `prefers-reduced-motion`.
- `report.js`: osy a popisky grafu #8a8a8a, SVG font 11.
- `panel.css`, `popup.html`, `options.html`: focus-visible #8fb8d8, vyšší kontrast
  disabled tlačítek a close.
- Návrh `tokens.css` napříč extension **nepřijat** (vyžaduje zásah do
  manifestu a větší vizuální změnu); sdílené tokeny zůstávají v report.html.
- Ověřeno: diff 29/9, 7/7, 10/3, 7/1, 6/0; pytest 657, ruff/mypy clean,
  docs verify PASS; PNG harness 1x i 150 % zoom, 0 chyb v konzoli.

## [UI-POLISH] - 2026-12-12

Vizuální a sémantický polish analytického HTML.

- Záhlaví: zahájení jako dominantní prvek (21 px) a 4 KPI buňky
  (kumulativně / session / tato hra / ACPL napříč) přímo v headeru.
- Kritické zlomy: mini desky pro **všechny** detekované zlomy (`n` v nadpisu),
  grid `auto-fit`, každá karta označena „moje/soupeř · bílý/černý“.
- Graf: markery pevné podle barvy tahu (bílý = světlý, černý = tmavý) s barevným
  jádrem podle závažnosti; odstraněn „gap“ v ose waypointu.
- Celkový polish: gradient pozadí, stíny panelů, akcentní border headeru, hover
  karet, konzistentní typografie. Duplicitní název zahájení v board panelu odstraněn.
- Ověřeno PNG snapshoty: 4 karty zlomů v jednom řádku, 13 markerů se správnou
  barvou, KPI v hlavičce, 0 chyb v konzoli.

## [NARRATIVE] - 2026-12-11

Trimming narrativního LLM reportu. Žádná změna schémat.

- Nový `fact_pack` místo celého promptu: výsledek, barva, zahájení, normalizovaná
  ACPL, 3 klíčové momenty s lepším tahem, nejpevnější fáze, max 2 hypotézy, drill.
  Vyřazeny FEN, PV, legal moves, board_state, raw flags a insight cards.
- Nový 4sekční kontrakt (Co se stalo / Klíčový moment / Co se povedlo / Do další
  hry) a `NARRATIVE_SYSTEM_PROMPT`; limit 1 100 znaků pro Pollinations, 1 600
  pro ostatní providery.
- `validate_narrative_format` kontroluje zakázané tokeny, délku, ukončení a
  přítomnost sekcí; při porušení jeden retry s kratším limitem.
- A/B: `ctuj75b4` dříve ~4 000 znaků datového výpisu (FEN, cp, 9599 sentinel,
  `insufficient_evidence`, anglické Insight Cards, uříznuté) → nově **720 znaků**,
  `format_valid=true`, 0 zakázaných tokenů; `QEIgighE` 680 znaků, grounding
  ověřen (Qxb4 → Qxa3, opening nejpevnější).
- pytest 657, ruff clean, mypy 0/75.

## [LLM-FIX] - 2026-12-11

Oprava narrativní LLM vrstvy. Žádná změna versionovaných schémat.

- Model NVIDIA: `nemotron-3-super-120b-a12b` (410 Gone) → `nvidia/nemotron-3.5-bolt-e4b`.
- `safe_llm_call`: místo `timeout_s / len(configured)` průběžný deadline; první
  provider dostává celý zbytek budgetu, vyčerpaný = `budget_exhausted`.
- `config/depth.py`: `fast` 60/10 → 75/25 s (engine 40, io 5, reserve 5).
- Noví provideri: Groq (`openai/gpt-oss-120b`), Gemini (`gemini-3.5-flash-lite`)
  a Pollinations (keyless `openai`) jako poslední záchrana. `LLM_PROVIDER` pinuje
  výběr providera.
- `reasoning_exhausted`: prázdné `content` s reasoning tokeny se už nepřevádí
  do narativu; chain-of-thought se nikdy nevrací jako report.
- Narrativní coaching: výchozí provider **Pollinations keyless** (`LLM_PROVIDER`
  jej může přepsat); narativ se čte přes `GET /games/{id}/narrative` a zobrazuje
  v panelu *Narativ hry* s exportem `.md` (odděleně od deterministických čísel).
- Ověřeno: Pollinations keyless end-to-end na `C3McQZqb` → `status=ok`,
  `provider=Pollinations`, `pipeline.coaching=llm`, 3 526 znaků, 0 halucinací;
  keyless PONG probe 200; NVIDIA katalog obsahuje Bolt E4B, starý model chybí.
- Testy: `tests/test_llm_pipeline_fix.py` 4/4, celkem pytest 653.

## [ADDON-14] - 2026-12-11

Druhý cross audit (V1-V9, U10, U13). Extension `0.2.11`, bridge `0.3.2`.

- `LcbCard.line` sdílený: „Černý ACPL 42,8 · přesnost 81,2 (int.)“; `both`
  zobrazí obě strany; přepis metrics při změně perspektivy; status jen soubor.
- Auto JSON polluje, nastavuje `busy`, má prefix „Auto:“ a resume přes
  `activeJobs`; bez orientace přeskočí; `autoSeen` udržuje max 50 záznamů.
- E9 stín „Win% bílého (Lichess-styl)“; 16 souřadnic (spodní/levá hrana),
  dynamický `aria-label` desky; ←→ od nejbližšího flagu.
- Dashboard: jádro hry první, cross-game sekce „Napříč hrami (n=…)“ dolů.
- `POST /files/ticket` + jednorázový ticket 60 s; token už není v download URL.
- Copy: „Export JSON / Analýza hry“, „Export běží“, ARIA labely, wrap karty.
- Ověřeno: bridge ticket test, pytest 649, docs verify, 0 chyb v konzoli.

## [ADDON-13] - 2026-12-11

Reakce na cross audit 3. LLM (U1-U8) + E9 stín. Verze `0.2.10`, bridge beze změny.

- Karta: výsledek a ACPL 13 px, přesnost 11 px s popiskem „interní“ a tooltipem
  metody; „best“ → „nej.“, ztráta v `p.`, fázové pruhy neutrální.
- Eval bar používá `win_prob_white_after` jako křivka (fallback z cp); detail
  zobrazuje Lichess-styl Win% jako report-only stín (E9), kanon se nemění.
- Panel/popup: status před kartou, `aria-live`, stavy fronta/timeout a čitelné
  chyby; popup nehlásí invertovanou zprávu a resume respektuje gameId.
- Copy sweep („pod prahem“, jednotné „Obě barvy (2× čas)“), odehraný tah modře,
  `THIRD_PARTY_NOTICES.md` pro Cburnett CC BY-SA 3.0.
- Docstring `_win_prob_from_cp` opraven: vzorec je kanonický Elo-logistický,
  ne lila sigmoid. Schéma `game_full 1.0` nedotčeno.
- Ověřeno snapshoty a harnessem: verdict/ACPL 13 px vs accuracy 11 px,
  `přesnost (interní)`, aria-live=polite, status před kartou, Win% stín 48 %.

## [ADDON-12] - 2026-12-07

Validace a opravy podle ISSUES: resize desky a souřadnice a1–h8; auto JSON
funguje i při přepnutí za běhu; ACPL+accuracy jako hlavní číslo; severity barvy;
rozlišení bílých/černých flagů v grafu; „Export JSON“.

- Panel/popup ukládají `autoAnalyze` do storage, `storage.onChanged` aktualizuje
  cache, `auto:<gameId>` brání opakování po reloadu. Harness ON/OFF/přepnutí.
- `lcb-metrics` / `#metrics` zobrazují ACPL + accuracy; bez výherních procent.
- `detail-main em` barven dle class (blunder/mistake/inaccuracy); body grafu
  plné (černý) vs duté (bílý) + legenda.
- Deska: 32 souřadnicových labelů, `title` na poli, resize 240–520 px.
- Ověřeno na 50 JSONech / 52 blocích v `Downloads\chess` a 36 timeline plies.

## [ADDON-11] - 2026-12-06

Opravy dashboardu podle připojeného promptu + hloubka/auto. Žádná změna
compact/detailed/`game_full`.

- Klávesová navigace ← → / Home / End, výraznější detail tahu, KPI před desku.
- Oprava deformovaného řádku šachovnice a resize tahem myši (`boardSize`).
- Mini šachovnice u kritických zlomů, označení matových situací z `mate_plies`;
  rozdíl chyb má fallback pro single-perspective.
- Auto JSON (default OFF) a depth d8–d20 (default d14) v popupu, panelu,
  nastavení; bridge validuje a rozlišuje dedup podle depth, verze `0.3.1`.
- Toast ukazuje ACPL + accuracy; rozlišení „Vyhodnotit JSON“ vs „Analýza hry“.
- Ověřeno snapshoty (8 řádků po 39,8 px, 3 mini desky, resize 320→380 px,
  klávesa → posunula 4.Nf3→5.b4, fallback soupeř neanalyzován), pytest 648.

## [ADDON-10] - 2026-12-05

Polish koučinkového dashboardu. **Žádná změna schémat ani runtime.**

- Panel *Vývoj hry* přesunut na začátek stránky a doplněn o plný název
  zahájení, ECO, časovou kontrolu, speed, datum a výsledek.
- Šachovnice zvětšena na 320 px a používá inline SVG figurky Cburnett
  (CC BY-SA 3.0, `extension/pieces.js`) místo textových symbolů.
- Eval bar opraven: bílý sloupec = výhoda bílého, černý = výhoda černého,
  bez inverze podle POV; výchozí poměr z `win_prob_white_after`.
- *Kritické zlomy*: opravena čeština („tvá chyba / soupeřova chyba / …“)
  a jednotka `p.b.`.
- UI název „Křivka“ → „Analýza“; JSON generace nadále „vyhodnocení engine“.
- Ověřeno snapshoty + konzolí: 64 polí, 82 SVG path, orientace h1/a8,
  `+7,84` → 98,9 % bílého v obou POV.

## [ADDON-09] - 2026-12-05

E11/E12/E13 — mini deska, žlutá šipka a bridge SQLite. **Žádná změna schémat**
(compact 2.9, detailed 1.2, cross-game 1.4, `game_full 1.0`), bridge verze `0.3.0`.

- **E11/E12:** statická DOM+SVG šachovnice z `fen_before` v `report.html/js`,
  orientace POV hráče, svislý eval bar (clamp ±1000, `M<n>`), klik na chybu
  mění pozici; žlutá šipka z `uci`; `data-square` pro testy. Žádné legální tahy,
  žádná nová knihovna.
- **E13:** `scripts/analytics_db.py` + `data/analytics.db`; endpointy
  `POST /analytics/ingest`, `GET /analytics/summary|patterns|games`; ingest
  po dokončení jobu i u dedup. DB obsahuje odvozené metriky a výskyty
  existujících pattern ID s `detector_version`; rebuildovatelná z reportů.
- **Ověření:** harness `known`/`unknown` (64 polí, 32 figur, orientace a8/h1,
  eval −0,19 → +3,67), 0 chyb v konzoli; `tests/test_analytics_db.py` 3/3,
  endpoint test; pytest 647 passed / 18 deselected, ruff/mypy clean.

## [RESEARCH-OUTPREP] - 2026-12-05

Read-only průzkum šachového monorepa `_github/outprep` a aktualizace roadmapy.
**Žádná změna runtime, schémat ani detektoru v tomto kroku.**

- Do `03_ASPIRATIONAL_ROADMAP.md` §3.1 přidány E11 (mini deska + eval bar),
  E12 (best/exploit šipka + klávesová navigace), E13 (bridge SQLite +
  studijní pattern vektor).
- Nové decisiony D52/D53 v `AUDIT_INTEGRATION` §16.4: SQLite běží v bridge
  (`data/analytics.db`), obsahuje odvozené metriky a výskyty existujících
  pattern ID; je rebuildovatelná, bez nového detektoru a bez změny kontraktů.
- `04_BROWSER_ADDON_PLAN.md` §8.5 a §14: převzaté vzory (DOM+SVG deska,
  eval bar clamp ±1000, `data-ply`, seedovaný harness) a seznam vzorů,
  které se nekopyrovat (remote explorer, `Math.random`, `.env`, `rm -rf`).
- Rozhodnutí autora na dotazy: bridge-side DB, analytika + pattern výskyty,
  statický replay desky bez legal moves.

## [ADDON-08] - 2026-12-04

Třetí E-track iterace (E3, E4). **Žádná změna schémat** — `impact_counts` a
`flags_by_color` jsou odvozená pole karty a storage.

- **E3 — rozdíl chyb:** karta nese `impact_counts`; `games` ukládá
  `flags_by_color` pro oba analyzované pohledy. Panel porovnává hrubky/chyby/
  nepřesnosti „moje vs soupeř“ bez `game.result` leakage. U single-perspective
  her hlásí „Soupeř nebyl analyzován“; N<5 je orientační.
- **E4 — kritické zlomy:** panel z `win_prob_white_before/after` s prahem
  10 procentních bodů a top 5; směr převeden do POV hráče. Označeno jako
  hypotéza D43 — `game_full` 1.0 neobsahuje `mate_missed`.
- **Ověření:** harness 7 variant, 0 chyb v konzoli; E3 5 her s oběma barvami
  (+5 hrubek, +5 nepřesností), E4 4 zlomy (max 31 pp); pytest 643, bridge 46/46,
  ruff a mypy clean.

## [ADDON-07] - 2026-12-04

Druhá E-track iterace (E5, E6). **Žádná změna schémat** — `phases_full` a `eco`
jsou aditivní pole odvozené karty a lokálního storage.

- **E5 — fázový profil:** karta nese `phases_full{acpl, moves, flagged}` z
  `detailed.analysis.phase_stats`; report zobrazuje ACPL vážený počtem tahů
  a součty her/tahů/flagů. Fáze s nulovým `flagged` se už nezahazuje.
- **E6 — ECO:** karta nese `eco`; report groups hry podle ECO (min. 2, max 6)
  s bilancí a mediánem ACPL. Žádné ratingy, peery ani `ratingDiff`.
- Oba panely sdílejí D51 provenance gate — při rozdílné politice ukazují jen
  počty, ne ACPL.
- **Ověření:** harness `known` (fáze 12,0/28,0/44,0; C42 27,1; C31 49,3),
  `mixed` (bez ACPL), `mate` (matová hra oddělená); 0 chyb v konzoli;
  pytest 643 / bridge 46, ruff a mypy clean.

## [ADDON-06] - 2026-12-04

První E-track iterace extensionu (E0, E1, E2). **Žádná změna schémat**
(compact 2.9, detailed 1.2, cross-game 1.4, `game_full 1.0`) — vše jsou
aditivní pole odvozené karty a lokálního storage.

- **E0 — speed parita:** `speed` se odvozuje podle 6 kategorií `Speed.scala`
  (`limit + 40×increment`, hranice 30/180/480/1500/21600 s); select v reportu
  i metadata karty znají `ultra_bullet` a `correspondence`.
- **E1 — K0 provenance:** karta nese `engine_policy` (`summary.src`), `depth`,
  `hash_mb`, `threads`, `engine_timeouts`, `evaluation_errors`,
  `detector_version` a `acc_method`; historie `games` je ukládá. Když se
  provenance liší nebo chybí, ACPL karta napíše „ne porovnatelné“ a netrenduje.
- **E2 — mate separation:** karta nese `mate_flags`; hry s matovými sentinely
  se z mediánu/trendu vyčleňují a zobrazují se zvlášť.
- **Ověření:** bridge 46/46 (nové parametrizované testy TC + mate flags),
  pytest 643 passed / 18 deselected, ruff clean, mypy 0/75; 7 harness variant
  (known/inferred/unknown/window/mixed/missing/mate), 0 chyb v konzoli.

## [RESEARCH-UX] - 2026-12-04

Hloubkový výzkum extension UX jako vstup do další iterace. **Žádná změna
runtime, schémat, detektoru ani kontraktu**; jediná změna kódu je oprava
komentáře v `scripts/bridge.py` (`summary.phases[1]` je `flagged_count`).

- Dokumentace: E-track E0-E10 v `docs/03_ASPIRATIONAL_ROADMAP.md` §3.1;
  decisiony D49-D51 v `AUDIT_INTEGRATION` §16.3 (D49 registrace dřívějšího
  add-on návrhu, D50 report-only hranice UX analýz, D51 K0 comparability gate).
- Kalibrace: korpus v `C:\Users\PC\Downloads\chess\` má **24 souborů / 26 bloků**
  (starší 13/15 překonáno). 3 bloky s `contains_mate_level_outlier` nesou
  79,4 % všech cp_loss; 4 varianty `summary.src`; jen bullet a blitz.
- Externí konvence (lila/scalachess/API 2026-12-04): Win% logistická formule,
  klasifikace 0.3/0.2/0.1 z win chances, accuracy exp výraz, 6 speed kategorií,
  anonymně dostupné `game/export`, `cloud-eval`, `tablebase`, `explorer/masters`;
  `/lichess` a `/player` explorer 401; ongoing export zpožděn o 3 tahy.
- GT podklad: GT-072/P57 (ACPL napříč depth neporovnatelné), GT-106/P97
  (hash degradace → 0 ACPL), GT-074/P58 (stale cache bez verze).
- Aktualizovány `00_DOCS_CONTRACT.md`, `SESSION_HANDOFF` §9, `04_BROWSER_ADDON_PLAN.md`
  §5.1/§12/§13.4/§14.

## [ADDON-05] - 2026-12-03

White POV, reset bilance, filtr stran, ACPL trend a typ hry. **Žádná změna
schémat** (compact 2.9, detailed 1.2, cross-game 1.4, `game_full` 1.0);
`speed` je odvozené pole v `result.card`.

- **White POV:** `evalText()` už nepřevrací znaménko podle hráče. Každé
  číselné hodnocení je `+` = výhoda bílého, `−` = výhoda černého; křivka
  zůstává pravděpodobnost výhry hráče. `stav` u chyb a konečné hodnocení
  hry se řídí stejnou konvencí.
- **Reset bilance:** `cumulativeStart` v `chrome.storage.local`; tlačítko
  *Reset počítadla* a datum zahájení u kumulativní bilance. Session
  zobrazuje datum i čas, ne jen čas.
- **Filtr stran:** segmenty *vše / moje / soupeř* (při neznámé straně
  *bílý / černý*) s počty; v grafu se druhá strana ztlumí. Detailní
  procházení *předchozí / další* respektuje filtr.
- **ACPL dlouhodobě:** medián ACPL her se známou stranou, trend jako medián
  posledních 5 vs předchozích 5, sparkline z posledních 12 her.
- **Typ hry:** bridge odvozuje `speed` z `tc` (base + 40×increment; hranice
  3/8/25 min) a vrací ho v kartě; historie ho ukládá; select filtruje
  bilanci i ACPL. `tests/test_bridge.py` 38/38.
- **Ověření:** harness 13 flagovaných tahů (7 černý / 6 bílý), filtry
  6 řádků / 6 ztlumených bodů, reset → 0 her s datem, blitz filtr 5 her,
  0 chyb v konzoli.

## [ADDON-04] - 2026-12-03

UX vrstva křivky a bilance. **Žádná změna schémat ani runtime kontraktu**
(compact 2.9, detailed 1.2, cross-game 1.4, `game_full` 1.0).

- **Perspektiva hráče:** `report.html/js` převádí křivku, `stav` i ztrátu do
  strany, za kterou uživatel hrál. Strana se bere z `pov` v URL, jinak
  z historie `games` (uložená orientace desky), jinak z jediné dostupné
  analýzy; poslední fallback je bílý s explicitní poznámkou. Payload zůstává
  White POV.
- **Bilance:** kumulativní W/L/D z unikátních her (klíč ID, ne soubor) se
  neresetuje; session má uživatelský začátek/konec (`sessionStart`) a tlačítka
  *Nová session* / *Ukončit*. Hry bez známé strany se počítají zvlášť.
- **Pořadí chyb:** seznam je chronologický podle `ply`, detail má *předchozí /
  další* pro procházení flagovaných tahů v pořadí hry.
- **Hodnocení tahu:** každý flagovaný tah nese `stav` (`eval_after_white_cp`
  v POV hráče) a ztrátu v pěšcích; mate sentinely se zobrazují jako `M`.
- **Osa Y:** legenda říká „nahoře = vyhráváš, dole = prohráváš“ a hlavička
  panelu popisuje osu jako pravděpodobnost výhry hráče v %.
- **Karta:** strop fází 200 ACPL a varování `acc_warning` (mate sentinely);
  `KF8OroDw` má ACPL 786,6 s `contains_mate_level_outlier`.
- **Ověření:** 13 nových JSONů / 15 bloků, vše `analysis = complete`,
  `partial = false`, `unanalyzed_plies = []`; `status = degraded` pouze
  `llm_disabled`. Harness: 3 varianty perspektivy, 13 markerů, 0 chyb v konzoli.

## [DOCS-CALIBRATION] - 2026-11-20

Documentation-only vlákno: externí kalibrace (Lichess Tutor + Insights UI)
a komparace s původními roadmapami. **Žádná změna kódu, schémat, detektoru
ani runtime kontraktu.**

- Nový kanonicky zdroj `docs/03_ASPIRATIONAL_ROADMAP.md`: komparace
  `AUDIT_INTEGRATION` §6, `PATTERN_DISCOVERY` §12, `SESSION_HANDOFF` §5 a
  `EVIDENCE_DIGEST` §11 s výstupy kalibračního vlákna; záměry H1/H2/H3,
  hranice, závislosti a review triggery.
- `AUDIT_INTEGRATION` §16 registruje decide **D42-D45** (změna plánu potřebuje
  ID dle §10 pravidla 7); §12 dostává stavový banner k D23.
- `SESSION_HANDOFF` §8 zachycuje current thread; `00_DOCS_CONTRACT` rozšiřuje
  read order a autoritu; `01_EVIDENCE_DIGEST` §11 dostává current pointer.
- `scripts/verify_docs_trimming.py`: aktivní sada docs 9 -> 10 (nový aspirační
  soubor); výsledek 11/11 PASS, ASCII check master repa OK.
- Gates nezměněny (naposledy ověřeno u [2.9]: pytest 571 passed / 18 deselected,
  Ruff clean, mypy 0/74, verify 11/11).

## [ADDON-03] - 2026-12-03

Karta a křivka nad hotovou analýzou. **Žádná změna schémat** (compact 2.9,
detailed 1.2, cross-game 1.4, `game_full` 1.0) — karta je výběr polí
z `compact`, křivka je existující `game_full` 1.0.

- **Bridge `result.card`:** `_card_from_compact()` vybere verdikt, accuracy,
  ACPL, fáze, počty chyb a nejhorší tah; posílá se u `done` i u `dedup`.
  Fáze s nulovým počtem tahů se vynechává.
- **Bridge `GET /games/{id}/timeline`:** sestaví `game_full` 1.0 z
  `data/game_cache/` bez zápisu do `data/reports/`; paměťová cache 300 s,
  cold merge serializovaný zámkem. Měřeno na `hLnnZADe`: 1,15 s první volání
  (36/36 plies, 21 163 B), 0,046 s druhé.
- **Dedup podle dotazu:** report se použije jen tehdy, když obsahuje
  požadovanou perspektivu a při `llm: true` není deterministický fallback.
  Dřív bílý report odpovídal i na černý dotaz.
- **Extension `card.js`/`card.css`:** jeden renderer pro panel i popup;
  W/L/D verdikt z `game.result` + perspektivy, české plurály u počtů chyb.
- **Popup:** karta, počítadlo W/L/D z `chrome.storage.local` (`games`, max 200),
  tlačítko *Křivka*; `defaultColor: auto` se řeší z orientace desky.
- **`report.html`/`report.js`:** SVG křivka White POV, markery chyb, seznam
  chyb, detail s FEN a odkazem na Lichess; bez knihoven a bez tokenu.
- **Ověření:** bridge 38 testů; render karty i grafu v Chromiu bez chyb
  v konzoli (5 karet, 36/36 půltahů, 13 markerů). Gates: pytest 635 passed /
  18 deselected, Ruff clean, mypy 0/75.

## [ADDON-02] - 2026-12-03

Oprava prvního reálného nasazení: tlačítko v prohlížeči otevíralo jen
dialog a panel se neobjevil.

- **Popup:** `extension/popup.html` + `popup.js`; klik na ikonu ukáže ID hry,
  perspektivu, LLM a tlačítko *Analyzovat*. Dřív `onClicked` jen otevíral
  options page (odtud „dialogové okno").
- **Vstřikování:** `chrome.scripting` + `activeTab` — popup vstříkne
  `content.js`/`panel.css` do tabu, který byl otevřený před instalací
  rozšíření; reload stránky není podmínkou.
- **Detekce ID:** adresa `lichess.org/game/VS5sTzCFMUin` má 12 znaků, ID je
  prvních 8. Detektor bere prvních 8, podporuje `/game/<id>`, `/<id>/<barva>`,
  ignoruje rezervované routy (`/training`, `/analysis`, …).
- **Resume:** aktivní joby se drží v `chrome.storage` (`activeJobs`), popup po
  otevření naváže na běžící analýzu.
- Ověřeno na živém bridge: `VS5sTzCF`, obě perspektivy, done 21,2 s, 63 167 B.

## [ADDON-01] - 2026-12-03

Browser add-on pro zachycení anonymních her (plán: `docs/04_BROWSER_ADDON_PLAN.md`).
Žádná změna schématu, detektoru ani MCP toolů — jde o nové rozhraní nad
existující pipeline.

- **Fáze 0 (ověřeno):** `GET lichess.org/game/export/<id>` vrací PGN bez
  přihlášení (200, 2 913 B). `coach_single.py` jedna perspektiva 32,3 s /
  33 727 B, obě perspektivy 65,8 s / 120 946 B. `--format both` je zdarma,
  `--color both` je 2×.
- **Fáze 1:** `scripts/bridge.py` — job-based HTTP na 127.0.0.1, token
  v `data/bridge_token`, Origin allowlist, FIFO fronta (1 worker, max 20),
  timeout 900 s, dedup přes `data/reports/`. 26 testů.
  Akceptace: 202 → done 9,5 s → soubor servírován → dedup při druhém POSTu.
- **Fáze 2:** `extension/` — MV3, staging ID při načtení hry, panel
  s perspektivou a LLM přepínačem, polling jobu, stažení do
  `Downloads/chess/`, options page s testem připojení.
- Důvod job-based návrhu: 32,3 s > 30 s limit `fetch` v MV3 service workeru.
- D49 (add-on jako kanonická cesta zachycení anonymních her) je navržen,
  zatím neregistrován v `AUDIT_INTEGRATION`.

## [ITER-4-API] - 2026-11-24

Test přes přímá MCP volání `lichess_coaching_single_game` na čerstvých hrách
z Lichess API (`uW5CuaDB`, `3YWAd2qx`, `ge1GLmKx`, `oUPIGHGW`) + ověření na
stale-cache hře `mGb6sf1L`. GT podklad: GT-074/P58, GT-049/P34.

- Čerstvé hry: `best_move_san == engine_lines[0].san` (P0-3 alignment funguje),
  `cache_hit=false`, `engine_s` 10–26 s, `src=...h64/h128/h256_live`.
  Kontradikce ply 79/61 se tedy neobjevuje — je to **stale cache**, ne
  nedeterminismus Stockfishu ani halucinace.
- **D47**: `momentum_moves` s `mate_missed>0` se označují jako
  `Missed mate swings` / `issue`, ne jako `strength` (předtím compact report
  tvrdil „Strength: Momentum swings" u tří promarněných matů).
- **D48**: report vypisuje `Best/engine rozpor: N flagů`, když se anchor liší
  od multipv (`best_move_san != engine_lines[0].san`). U čerstvých her se
  nevypisuje.
- Kompaktní Insight sekce nyní ukazuje až 2 issues (decisive + missed mate).
- 4 regresní testy. Gates: pytest 586 passed / 2 warnings, Ruff clean,
  mypy 0/75. Žádný schema/detector/tool bump.

## [HANDOFF-3LLM] - 2026-11-23

Nový externí datový injekt pro 3.llm (bez přístupu k repu, pouze single-game
compact JSON). Uložen v `_ARCHIVE/HANDOFF_3LLM_DATA_INJECT_2026-11-23.json`
dle P2; odkaz v `SESSION_HANDOFF` §6 a `00_DOCS_CONTRACT` §4.

- JSON obsahuje pouze deterministická data: runtime truth s kotvami
  (`path:line`), 13 verifikovaných verdiktů nároků předchozího handoffu
  (CONFIRMED / REFUTED / NOT_VERIFIABLE) a 6 perspektiv z 3 nedávných her
  (`mGb6sf1L`, `LScOAGTq`, `cTw13sTY`) přímo z compact 2.9 JSON.
- Explicitní `consumer_constraints` a `prohibited_inferences`: žádné cross-game
  frekvence, žádné ELO, `game.result` nesmí potlačit flag, `pv_played` není
  historie partie (D32), observed count != limit.
- Žádná změna kódu, schématu nebo detektoru.

## [ITER-3-REAUDIT] - 2026-11-23

Re-audit nově přidaných compact JSON (`LScOAGTq`, `cTw13sTY`). Opraven
nový nesoulad nalezený v datech, nikoli hypotetický.

- Nová hra `LScOAGTq` (2 perspektivy): 19/20 flagů, 6/1 decisive, `rank=null`
  14/15, `llm=failed`, `precision=not_calibrated`. Všechny P0/P1 opravy v
výstupy přítomny: clock trajektorie, warning, rank note, game-specific
  drill, Insight karty, žádný `win_prob_delta`, žádný statický trénink.
- Nesoulad: u `acc_warning=contains_blunder` report tvrdil „matový výkyv".
  Výklad je nyní typově specifický (mate / blunder / mistake), žádná obecná
  fráze. 1 regresní test.
- Ověřeno přegenerováním `LScOAGTq` black z cache.
- Gates: pytest 582 passed / 2 warnings, Ruff clean, mypy 0/75, verify PASS.

## [ITER-2-P1] - 2026-11-23

Druhá iterace auditu recentních her: odstranění statického boilerplatu
a nepodložených tvrzení z deterministického reportu. Žádná změna schématu,
detektoru ani MCP toolů. GT podklad: GT-052/P38 (SNR), GT-059/P44 (kontrakt
mezi moduly).

- `Training Recommendations` jsou nyní odvozeny z publishnutých polí
  (`ply`, SAN, cp, `game_impact`, ACPL fáze); tři identické věty odstraněny.
- `Strengths` obsahuje jen naměřená fakta (čisté fáze, 0 blunderů), nebo
  explicitní „nelze prokázat" — žádné meta tvrzení o pipeline.
- Priority Issues nesou `Accuracy warning` a počet flagů s nezměřeným rankem.
- Kompaktní report zhutněn (clock trajektorie, 2 kritické momenty, 1 insight
  na stranu), aby se vešel do 900 znaků: `cTw13sTY` = 871 znaků, training
  i Insight karty přítomny; detailed report nese plnou sekci Strengths.
- 6 regresních testů (`tests/test_iteration_p1_report.py`).
- Gates: pytest 581 passed / 2 warnings, Ruff clean, mypy 0/75, verify PASS.

## [ITER-1-P0] - 2026-11-23

Iterační vývoj na základě auditu 8 recentních her (16 perspektiv). Tři P0
opravy; žádná změna schématu, detektoru ani MCP toolů. GT podklad: GT-079/P63
(prompt nesmí odkazovat na nepublikované pole), GT-049/P34 (cache schéma).

- `prompt_builder` a `ide_fallback`: odstraněn odkaz na `win_prob_delta` (v
  compactu 2.9 neexistuje, R1); nahrazen published `game_impact`/`decisive_moves`.
- `game_analyzer.clock_data_for_game()`: deterministický fallback na
  `data/pgn_cache/*.clocks.pgn`, když analýza z cache nese žádné `%clk`.
  Žádný odhad z `time_control` (D10a).
- I1 karty jsou nyní viditelné i v primárním compact reportu: `fit_short_section()`
  ořízne base report na bezpečné hranici a připojí krátkou sekci do 900 znaků.
- 7 regresních testů (`tests/test_iteration_p0_fixes.py`). Ověřeno na hře
  `cTw13sTY`: report 787 znaků, obsahuje clock data i Insight karty, končí
  tečkou, bez `win_prob_delta`.
- Gates: pytest 575 passed / 2 warnings, Ruff clean, mypy 0/75.

## [I3-I7] - 2026-11-20

Měřicí vlákno: `%clk` sémantika a uzavření Q4 experimentu. **Žádná změna kódu,
schémat, detektoru ani runtime kontraktu.**

- `scripts/measure_clock_semantics.py`: 2 clock-aware PGN (oba 600+0).
  `remaining/initial*100` reprodukuje kotvy 100 % / 0 %, ale D23 publikuje
  surový čas a inkrement nelze ověřit (žádné PGN s inkrementem) -> částečná
  parita, bez contract bumpu (`data/runs/clock_semantics_2026-11-20.json`).
- `scripts/measure_q4_experiment.py`: 99 d14 cache her, 709 flagů, 118 Q4 hitů
  v 58 hrách. Gates N>=30 a >=10 her splněny, ale lift a FP nejsou z cache
  vyhodnotitelné -> **D46: Q4 zůstává experimentem za flagem**, žádný nový
  pattern ID ani `DETECTOR_VERSION` bump (`data/runs/Q4_experiment_measurement_2026-11-20.json`).
- Oprava staršího tvrzení: forcing best není vzácnost (206/709 flagů); četnost
  sama o sobě D4 gate neuzavírá.
- Docs: `AUDIT_INTEGRATION` §16.1 (D46), `EVIDENCE_DIGEST` §11 current pointer,
  roadmapa status I3/I7, `00_DOCS_CONTRACT` autorita D1-D46.

## [I1-I5] - 2026-11-20

První implementační iterace kalibračního vlákna. **Žádná změna schématu,
detektoru, engine politiky ani MCP toolů.** Report-only vrstva nad compactem 2.9.

- Nový `services/insight_cards.py`: deterministické karty (metrika + N + dimenze
  + práh), exactly-sourced drill-down (`example_ply`/SAN/cp), vyvážené
  highlighty se 1/2 + 1/2 a dedup dimenzí. Žádné peers/ELO (D42/D44);
  jediná reference = vlastní hra (ACPL fáze vs ACPL hry).
- `n` se nikdy nedopočítává: bez `analysis.moves_analyzed` zůstává `null` a
  karta je v `insufficient`. U fází se kvůli absentujícímu per-ply phase údaji
  neuvádí žádný ply (zabráněno fabricovanému drill-downu).
- Integrace v `tools/coaching_single_game.py`: dlouhá sekce do detailed/both
  reportu; krátká varianta do compactu jen pokud se vejde do 900 znaků.
- Nový `scripts/insight_cards.py` (read-only nad cache) + 8 testů
  (`tests/test_insight_cards.py`). Ověřeno na 3 cache hrách a živém MCP běhu.
- Gates: pytest 568 passed / 2 warnings, Ruff clean (src/tests), mypy 0/75,
  `verify_docs_trimming.py` 11/11.

## [2.9] - 2026-11-19

Additive contract iteration over frozen 2.8, driven by the 3.LLM handoff and
verified claims V1–V27. **No detector, engine or ELO change.**

- `schemas/single_game_v2_compact_2.9.json`; `SCHEMA_V = "2.9"`,
  `SUPPORTED_VERSIONS = ("2.6","2.7","2.8","2.9")`; 2.8 stays frozen/readable.
- `decisive_moves[]`: every mate transition is now decisive, including
  **`winning_to_mate`** and **`losing_to_mate`** (V1/V22/V25 gap). Items carry
  optional `mate_missed`, `mate_via`, `best` so a missed mate in a still-winning
  position is no longer invisible (aFZC293b W41 `Nxd6+`, 9124 cp, mate in 3).
- New `momentum_moves[]`: `winning_to_winning` swings with `mate_missed > 0`
  or `cp > 500` (V3/V20 gap; DclcmVZy W49 646 cp).
- Deterministic report ranking uses the same extended impact set, so the
  narrative and the structured fields agree.
- Two new tests (all mate transitions, momentum rule); tests migrated 2.8→2.9.
  Gates: pytest **571 passed / 18 deselected**, Ruff clean, mypy 0/74,
  `verify_docs_trimming.py` 11/11 OK.

## [CLOCK-API] - 2026-11-19

Oprava Lichess PGN exportu pro D23 clock data (3.LLM handoff, 19.11.).

- `lichess_client.fetch_game_pgn()` nyní volá
  `client.games.export(game_id, as_pgn=True, clocks=True)` — bez `clocks=True`
  Lichess nevrací `[%clk ...]` komentáře a `parse_clock_data()` mohlo jen
  hlásit `clock_data_unavailable`. Berserk 0.14 `clocks` parametr podporuje
  (ověřeno z podpisu `Games.export`).
- Clock-aware PGN má vlastní cache jmenný prostor (`*.clocks.pgn`), aby se
  starý `.pgn` bez hodin nikdy nevracel jako clock data.
- 1 regresní test (`tests/test_clock_parser.py`): export volá `clocks=True`,
  vznikne `.clocks.pgn`, parser najde `[%clk`. Gates: pytest 569 passed,
  Ruff clean, mypy 0/74.

## [D41] - 2026-11-18

Rozhodnutí D1 (default phase mode) na základě měření, ne názoru. Žádná změna
kódu, schémat nebo `DETECTOR_VERSION`.

- Nový offline nástroj `scripts/measure_d1_phase_mode.py`: dual-run per-move
  detektorů nad 20 cache soubory `*_d14n150000.json`, Q4 experiment vypnutý.
- Výsledek (`data/runs/D1_phase_measurement_2026-11-18.json`): 162 flagů,
  81 s vyplněným `chess_phase`, 87 vs 86 patternů, **1 set-flip (0,62 %)**
  a 1 R-flip (`7l9g62Eo` ply 77 `Bxh2`: segment endgame přidává R, material
  middlegame jej odebírá).
- `AUDIT_INTEGRATION` §15: **D41 = `ply_segment` zůstává default**, `material`
  zůstává opt-in přes `phase_method`. D41a: měření nutno zopakovat po změně R
  detektoru nebo prahů.
- Roadmapa `SESSION_HANDOFF` §5 položka #7 uzavřena. Všechny položky #1–#7
  jsou nyní DONE (Q4 nadále jako experiment za flagem, D4 gate otevřený).

## [Q4-EXP] - 2026-11-18

Položka #5 roadmapy jako **experiment za flagem, ne produkční pattern**.
Žádná změna `DETECTOR_VERSION`, schémat ani výchozího chování.

- `pattern_detector.py`: `EXPERIMENTAL_Q4_ENABLED` z env
  `LICHESS_EXPERIMENTAL_Q4=1` (výchozí **vypnuto**). Kandidát
  `declined_forcing_move_at_pivot` (Q4) se emituje jen při zapnutém flagu a
  jen když `cp_loss > 50`, engine best je forcing (`x`/`+`/`#`), sehraný tah
  forcing není a hráč není v šachu.
- `scan_single_game` respektuje `cand["mitigation"]` pro experimentální
  kandidaty (produkční chování nezměněno).
- `coaching_single_game` označí flag-on payload jako
  `detector_version = DBCL-20261117-dev+Q4-exp`, aby nebyl zaměněn s produkčním
  během. **Cache je klíčována policy tokenem, ne detector verzí** — experiment
  proto musí běžet s čistou cache / `use_cache=False`, jinak Q4 neuvidí.
- 5 testu (`tests/test_experimental_q4.py`): vypnuto / zapnuto / forcing best /
  non-forcing played / cp prah. Gates: pytest 568 passed, Ruff clean, mypy 0/74.
- D4 gate zůstává otevřený: prod do kontraktu až po validaci na ≥10 hrách.

## [D23] - 2026-11-18

Položka #6 roadmapy (T-16 / D23 `%clk`). Žádná změna schémat 2.8 / 1.2.

- `services/game_analyzer.py:parse_clock_data()` parsuje `[%clk H:MM:SS]`
  komentáře z PGN na `ply -> zbývající čas`; bez měření vrací
  `{"status":"clock_data_unavailable"}` (nikdy odhad z time controlu).
- `coaching_base.collect_single_game()` vkládá clock data do **interního**
  coaching výsledku (ne do serializovaného detailed payloadu).
- `prompt_builder` šablona 1 a deterministický report nyní obsahují
  `Časová data (PGN %clk)` / `clock_data_unavailable` — LLM může mluvit o time
  trouble jen z parsovaných dat (pravidlo 7 promptu).
- 4 nové testy (`tests/test_clock_parser.py`); gates: pytest 563 passed,
  Ruff clean, mypy 0/74.

## [2.8] - 2026-11-18

Additive contract iteration over frozen 2.7 (author-approved bump). **No change
to `strength`/`confidence`, no detector or engine change.**

- New `schemas/single_game_v2_compact_2.8.json`; `SCHEMA_V = "2.8"`,
  `SUPPORTED_VERSIONS = ("2.6", "2.7", "2.8")`; 2.7 stays frozen and readable.
- `precision`: `{opening, middlegame, endgame, basis}`. All phase values are
  **null** with `basis: not_calibrated` until labeled outcomes exist — no
  fabricated accuracy (DATA-FABRICATION-001).
- `decisive_moves[]`: `{ply, move, cp, game_impact}` for flags whose impact left
  winning/equal, ranked by `cp`. Fixes the report bias toward the largest raw
  `cp` (7l9g62Eo p77 478 `winning→winning` vs p79 599 `winning→losing`;
  v2xHpqXG p29 vs p39). The deterministic report now applies the same ranking.
- `patterns[].pv_coverage`: measured share of a pattern's plies carrying a PV,
  so an LLM can tell how much of the evidence is actually observable.
- Implementation wave 1 (separate commit `cfa57a4`): decisive-first ordering in
  `services/ide_fallback.py` + `piece_reads.sq` documentation (from-square of
  the forcing SAN inside the PV, not the current board square).
- Gates: pytest **559 passed / 18 deselected**, Ruff clean, mypy 0/74,
  `verify_docs_trimming.py` 11/11 OK. Tests migrated from 2.7 to 2.8 where
  they asserted the emitted version; 2.7 backward-read paths untouched.

## [REVIEW-CROSS] - 2026-11-18

Ověřená integrace cizí analýzy (`3.LLM` pro `v2xHpqXG`) a vlastního čtení `7l9g62Eo`
do `SESSION_HANDOFF` §5. Žádná změna runtime kódu ani schémat; úrovně 0–5 a seznamy
DROP/DEFER zůstávají nezměněny.

- Roadmapa #4 rozšířena na **evidence honesty blok**: `precision`/`pv_coverage`
  + `decisive_moves[]` (priorita `game_impact` před `cp_loss`) + dokumentace
  `piece_reads.sq`. Podklad: `lpDh1fIx`, `v2xHpqXG`, `7l9g62Eo`.
- Roadmapa #5 (Wave 2): Q4 `declined_forcing_move_at_pivot` je nejsilnější kandidát,
  ale **pouze s podmínkou forcing best move** — většina z „7 případů" neprojde D4 gate.
- Zamítnuto jako interpretace: „Stafford výhra = důkaz GAMBIT vektoru" (výsledek
  vysvětluje blunder differential 2:0, použití `game.result` by bylo outcome leakage)
  a „hash 64→128 drift" (adaptivní tabulka podle ply, ověřeno 39/73 ply).
- Registr: `high_value_capture` **2 hry**, `V` **2 hry**; opraveno „B+T" → **C+T**
  u `v2xHpqXG` b34. `rank:null` znovu potvrzen jako poctivý REVIEW-FIX výstup.
- `retry_budget_exhausted` potvrzen i v `7l9g62Eo` (3+1 flagů) — není specifický
  pro extrémní hru `lpDh1fIx`.

## [REVIEW-FIX] - 2026-11-18

Autorizované opravy všech P0/P1 nálezů z `[REVIEW]` + 9 regresních testů
(`tests/test_review_fixes_2026_11_18.py`). **Žádná změna schémat ani kontraktů**
(kromě sémantického vyjasnění `llm.status` v rámci existujících hodnot).

- `report_persister.py:249` — `opponent_pool` nyní volá tool s keyword argumenty
  (`username`, `depth`); dříve nefunkční cesta `persist_report(kind="opponent_pool")`.
- `engine_client.py:59` — `get_engine()` bez argumentu **reuseuje** aktuální hash;
  odstraněno lživé `summary.src` (`h64` label vs reálných 512 MB).
- `game_analyzer.py:878`, `pv_recovery.py:108` — odstraněn fabrikovaný
  `played_rank = len(engine_lines)+1`; mimo multipv zůstává `0` → `rank:null` /
  `rank_not_in_engine_lines` (DATA-FABRICATION-001).
- `srs_engine.py:38` — `retention_rate` se obnovuje ze JSON po restartu.
- `diagnostician.py:68` — „nejhorší zahájení" se řadí podle blunderů (ne počtu her)
  a vyžaduje ≥3 hry.
- `compact_serializer.py:425` — `llm.status`: `all_providers_failed` zůstává
  `failed`, `llm_disabled`/offline ETL je `degraded` (dle 2.4 poznámek a
  `pipeline_status.py`).
- `audit.py:43` — rozpoznává `{status:"error", errors:[...]}`; selhání už není
  auditováno jako `ok`.
- `lichess-mcp.bat` — `-m lichess_analyzer_mcp.server` (dříve neexistující `-m src.server`).
- `workspace_info.py` — živý registry přes `app.list_tools()` (žádný 10-tool fallback),
  platformově resolved Stockfish z `config/engine_identity.json`.
- `verify_engine_identity.py` — neznámý binary už není důvěryhodný (`_hash_ok`).
- `anonymous_session.py:35` — `file_path` omezen na workspace, `utf-8-sig`.
- `kb/writer.py` + `tools/persist_report.py` — KB root přes `LICHESS_KB_ROOT`;
  zápis mimo repo vyžaduje `LICHESS_KB_WRITE=1`.
- Gates: pytest **556 passed / 18 deselected** (9 nových), Ruff clean, mypy 0/74,
  `verify_docs_trimming.py` 11/11 OK.

## [REVIEW] - 2026-11-18

Generální code review + sémantická/logická revize plánů po trimu. Tento záznam
identifikoval defekty a rekalibroval plány; **opravy kódu následovaly v [REVIEW-FIX]
níže** (autor odsouhlasil „vše P0+P1").

- **Decision/contract autorita obnovena:** D13–D35 mají opět závazné znění v
  `AUDIT_INTEGRATION` §12 (dříve jen odkaz do EVIDENCE_DIGEST, který odkazoval
  zpět → kruhová reference). EVIDENCE_DIGEST §8 zůstává evidencí, ne autoritou.
- `SESSION_HANDOFF` §5 rekalibrováno: 7 aktivních položek s acceptance criterion;
  vyřešené/obsoletní (`hash_mb`, `fen 100`, `ph`) odděleny; aspirace rozděleny
  na DROP (FSRS, frontend), DEFER (ELO ETL, SQLite, T3.3, MDL kalibrace) a NE.
- Opraveny rozpory v aktivních docs: test count 536 → **547**, historický „compact
  2.1" v AUDIT opatřen čtecí poznámkou (current = 2.7), `interaction` v D7 označen
  jako neimplementovaný (T3.3), `QUIET_BLUNDER_CP = 200` (ne „fen 100").
- **Hlavní review nálezy (kód, neopraveno v tomto záznamu):**
  - `report_persister.py:249` špatné poziční argumenty → `persist_report(opponent_pool)` nefunguje (P0).
  - `engine_client.py:59` + `game_analyzer.py:564,614` adaptivní hash zapsán do provenance, ale engine běžel na 512 MB → lživé `summary.src` (P1).
  - `game_analyzer.py:879` + `pv_recovery.py:109` fabrikovaný `played_rank` (DATA-FABRICATION-001, P1).
  - `srs_engine.py:38` ztracený `retention_rate` po restartu (P1); `diagnostician.py:68` „nejhorší zahájení" = nejhranější (P1).
  - `llm.status` si v `compact_serializer.py:67-68` a `:430-431` odporuje (P1).
  - `lichess-mcp.bat` volá neexistující `-m src.server`; `workspace_info.py` má zastaralý 10-tool fallback; `verify_engine_identity.py` důvěřuje neznámému binary.
  - Testy: zastaralý `DBCL-20261111-dev` fixture, tautologické engine testy, vacuous KB path testy; `srs_engine`/`llm_client` bez testů.
  - `verify_docs_trimming.py` neskenuje `src/tests/scripts` pro odkazy na archiv (P1 blind spot).

## [DOCS] - 2026-11-18

Documentation trimming and root-state synchronization. **No payload, schema,
detector, or runtime behavior change** - contract versions remain compact 2.7 /
detailed 1.2 / cross-game 1.4 / game_full 1.0 (viz SESSION_HANDOFF).

- `docs/` compressed from **81 artifacts (1 054 KB) to 9 active files (163 KB)**
  (-89 % files, -84 % bytes). 113 historical artifacts moved to `_ARCHIVE/`
  via `git mv` (git history preserved; no hard deletes of tracked content).
- New active docs: `00_DOCS_CONTRACT.md` (read order + authority),
  `01_EVIDENCE_DIGEST.md` (unique root causes, dated measurements, D1-D40
  provenance extracted from the archived era), `02_COACHING_EXEMPLARS.md`
  (4 representative techniques + findings catalogue + anti-patterns).
- `GAME_FULL_1.0.md` content merged into `COMPACT_JSON_FOR_LLM.md` Appendix A;
  historical sections of `AUDIT_INTEGRATION` (§12-12.3) and
  `PATTERN_DISCOVERY_METHODOLOGY` (§7-9, §13-14) moved to the digest/archive.
- Version drift fixed in active docs: title 2.3 -> 2.7, schema path -> 2.7,
  CLI 2.1 -> 2.7, D35 `game_impact` attributed to [2.2] (not 2.7),
  `eval_before_mover_cp` removal attributed to 2.6, U/V event and detector
  counts, stale test/detector figures in `README.md`.
- Auxiliary trimming: 22 unreferenced scripts, 4 superseded schemas (2.3 kept -
  two tests still read it), all 13 `00_STRATEGIE` and 3 old `.session` snapshots
  archived. `data/reports` locally pruned 186 -> 127 files (one newest generation
  per game_id/type); ~240 KB of gitignored local logs/cache removed.
- Root state synchronized: `README.md` and `README_en.md` reflect actual state
  (547 fast tests, 18 tools, 17 patterns, 9 active docs), `.ai_state.json`
  refreshed to HEAD `5bd81a3` with legacy sections preserved under
  `_archived_2026_11_12`.
- New `scripts/verify_docs_trimming.py` (11 assertions, mirror of the GT v2
  `assemble_verify.py` pattern). Gates: pytest **547 passed / 18 deselected**,
  Ruff clean, mypy **0 errors / 74 files**. Verification: **11/11 OK**.
- Commits: `6f2694d` (checkpoint), `f6eaa98` (W1), `4eb9741` (W2),
  `68e460e` (W3), `1af7942` (W4), `5bd81a3` (W5). Push not performed.

## [2.16] - 2026-11-17

Konsolidace pro předání do nové session. Žádná změna payloadu ani detekce.

- Nový předávací artifact `docs/SESSION_HANDOFF_2026-11-17.md`: current
  kontrakty, příkazy, validační vzorek, rozhodnutí, otevřené položky,
  artifact index a pravidla.
- `docs/REFACTOR_PLAN_2026-11-11.md` §11.1 doplněn o stav po [2.15].
- `docs/AUDIT_INTEGRATION_2026-11-13.md` §14 obsahuje rozhodnutí D38–D40.
- Historické audity (`LLM_INPUT_AUDIT`, `CODE_REVIEW_...`, `HANDOFF_V1_3`,
  `HANDOFF_2_5`, `CALIBRATION_2_6`) mají banner s odkazem na current handoff.
- Aktuální dokumenty (`GAME_FULL_1.0`, `PATTERN_DISCOVERY_METHODOLOGY`,
  `CLI_USAGE`, `COMPACT_JSON_FOR_LLM`) aktualizovány na compact 2.7.

Gates beze změny: pytest **536 passed**, Ruff clean, mypy 74 souborů.

## [2.15] - 2026-11-17

Handoff 2.7, vlna 1 (4 položky), validováno na 5 hrách × 2 barvy.
Compact **2.7**, 2.6 zůstává zmrazený a validator ho čte.

### Added

- **`summary.src`** — krátký štítek přesné engine politiky z detailed
  `eval_provenance` (`d14n150k_hash_unknown_cache`, `d14n150k_h64_live`).
- **`flags[].alts`** — jedna rank-2 SAN alternativa pro flagy s sehráno rank ≥ 4
  (bez nového engine callu, bez vymyšleného PV).
- **`piece_reads`** — maximálně jeden nejdůležitější flag s `cp > 100` dostane
  forcing figurku skutečně obsaženou v naměřeném PV (`sq`, `pc`, `role`, `th`).
  Žádné odvozené hrozby; modul `services/piece_reads.py`.
- **`pv_played_unavailable: rank_unknown`** pro `played_rank = null/0` a
  explicitní `rank_not_in_engine_lines` pro matched flagy mimo multipv.

### Verified

10 tool callů (5 her) validuje proti 2.7 + 1.2; chybějící `pv_played_unavailable`
kleslo z 10/10 her na 0. Delta compactu **+50 až +232 znaků** (limit +300).
`pytest` **536 passed**, Ruff clean, mypy **74 souborů** clean.

### Odchylky

- `piece_reads` je omezen na 1 flag a 1 alternativu `alts` kvůli size budgetu;
  plný „monster" narativ z uživatelského příkladu (Rf1 v `hJjXxxvq`) není v PV
  vždy přítomen — publikujeme jen to, co engine skutečně změřil.
- Žádný nový engine call pro rank-4 PV (`rank_not_in_engine_lines` zůstává).
- Wave 2 (Q3/Q4, paired_blunder, U1/U2), Wave 3 (konzistence) a GAMBIT
  nebyly v této iteraci implementovány — vyžadují cross-game validaci.

## [2.14] - 2026-11-17

Kalibrace compactu na 3 hrách / 6 JSONů (první vlna C-1 + C-2).
Compact **2.6**, 2.5 zůstává zmrazený a validator ho čte.

### Added / Fixed

- **C-1 aritmetika**: `flags[].bcp` = D12 anchor `best_eval_mover_cp`.
  Ne-anchor `eval_before_mover_cp` odstraněn; `cp == bcp − eval_after_mover_cp`
  platí 7/7 flagů v kalibračním vzorku (dříve mezera 1–28 cp u 10 flagů).
- **C-2 koučinkový signál**: `patterns[].nm` (krátký název) a `mit`
  (mitigace ≤50 znaků) — žádné holé IDs. Plné znění zůstává v detailed 1.2.
- Validator kontroluje `bcp` aritmetiku a délku `mit`; 2.5 payloady
  (bez `bcp`/`nm`/`mit`) jsou stále přijímány.

### Nezměněno / odloženo

C-3 (`src` v summary), C-4 (`ph`), C-5 (`pv_played` konzistence), C-6/C-7
(`username`, `llm.status`) a C-8 jdou v další vlně. N-1/N-2/N-4 zůstávají
zdokumentovány jako nálezy kalibrace.

### Verified

6 tool callů (`use_llm=false`) validuje proti 2.6 + 1.2; delta compactu
+74 až +177 znaků (limit +200). `pytest` **531 passed**, Ruff clean,
mypy **73 souborů** clean.

## [2.13] - 2026-11-17

Handoff „Schema 2.4 → 2.5“: P0 blokéry pro plnohodnotný LLM koučink.
Detailní verifikace s důkazy z 8 cold re-runů:
`docs/HANDOFF_2_5_VERIFICATION_2026-11-17.md`. Nový detector
`DBCL-20261117-dev`. Compact **2.5** (2.4 zůstává zmrazený a validator ho
čte), detailed 1.2 beze změny kontraktu.

### Fixed (P0)

- **P0-3** `engine_lines[0].eval_cp` je D12 anchor (přesun ranku, když anchor
  byl níž); `best_move_san` pojmenuje tah, ze kterého se měřil `cp_loss`.
  Když anchor == sehráno, `cp_loss = 0` a `best_eval = eval_after`. Vzorec
  `best_eval − eval_after` se nemění. 60/61 flagů má gap ≤ 10 cp.
- **P0-1** Pattern C se nyní emituje i pro celý cluster 3+ flagů
  (`strength = min(total_cp/1000,1)`, `severity high` nad 500).
- **P0-2** Nový pattern **U** (unseen-threat quiet blunder) místo kolizního
  Q1; `severity critical` nad 500 cp. Cross-game detektor `_detect_u`.
- **P0-4** `eval_source` nese přesnou politiku (`stockfish_d14_n150000_h128_live`
  apod.); `hash_mb` se při cache hitu načítá z metadat cache, už ne `null`.

### Fixed (P1)

- **P1-1** `acc_warning` rozlišuje `contains_blunder` / `contains_mistake`
  (kromě existujícího mate outlieru).
- **P1-2** Compact 2.5 odstraňuje aliasy `eval_before`/`eval_after`; validator
  přijímá i 2.4 payloady. Nový `schemas/single_game_v2_compact_2.5.json`.
- **P1-4** Nový pattern **V** (wrong check response) + cross-game detektor.
- **P1-6** Negative cache: HTTP 410 → 24 h, 402 → 1 h, 5xx → 60 s.

### Odchylky

- P1-3 `internal_accuracy_score` ponechán v detailed 1.2 (odstranění by
  vyžadovalo detailed 1.3, handoff povoluje jen bump compactu).
- P0-4 hash je existující adaptivní `h128`/`h256`, ne pevné `h512`.
- P0-3 jediný flag bez `best_move_uci` (`zOk3TnoC` white 41) nelze zarovnat;
  hodnoty zůstávají měřené, ne odhadnuté.
- P2-2 (medián ACPL) odložen jako report-only polish.

### Verified

`pytest` **531 passed**, Ruff clean, mypy **73 souborů** clean. 8 payloadů
validuje proti 2.5 + 1.2; maximální nárůst compactu +90 B (limit +200 B).

## [2.12] - 2026-11-16

P0-9: **fáze 0 uzavřena**. Rozdělení CI na `fast` a `engine`, pinnutý Stockfish
a žádné tiché preskakování testů. Žádná změna payload schémat.

### Added

- `.github/workflows/test.yml` má dva joby: `fast` (Python 3.12, Ruff, mypy,
  `pytest -m "not real_engine"` s coverage) a `engine` (pinnutý Stockfish 18,
  `pytest -m real_engine`). `--strict-markers` je i v `pyproject.toml`,
  takže neznámý marker nebo prázdný výběr znamená červený job.
- **`config/engine_identity.json`** — release `sf_18`, URL a SHA-256 archivu
  `stockfish-ubuntu-x86-64.tar` (`5c6f38b0…`), SHA-256 binárky
  (`7a44d64f…`), očekávaný UCI název `Stockfish 18` a hash lokálního
  Windows BMI2 buildu pro provenienci.
- **`scripts/verify_engine_identity.py`** — ověří UCI `id name` **a** hash
  spustitelného souboru; výstupem je jedna JSON linka do CI logu. Při driftu
  ukončí job s exit 1.
- **`tests/test_engine_identity.py`** — 3 testy konfigurace a přesného
  porovnání identity.

### Fixed

- **Visící engine job**: první CI běh sice zapsal `18 passed`, ale `uv run`
  nevrátil — Stockfish jako potomek držel zděděné stdout/stderr roury a runner
  čekal 21 minut do zrušení. `close_engine()` nyní po 2 s quit handshakeu
  a případném `close()` ověří PID a proces forcibly ukončí; v testech navíc
  session fixture zavře engine ještě před koncem pytestu. Archiv se cachuje
  podle hashu, `curl` má connect/max time a engine job má `timeout-minutes: 12`.

### Verified

Lokálně: fast **521 passed** (bez `test_engine_client.py`), real engine
**18 passed / 11 deselected za 12,8 s** (s lokálním `sf_18` binary, který prošel
verifikací), Ruff clean, mypy **73 souborů** clean. CI: fast job **532 passed /
18 deselected**, engine job **18 passed / 11 deselected**; verifikace vypsala
`stockfish-ubuntu-x86-64`, `uci_name: Stockfish 18`, `hash_ok: true`, `name_ok: true`. `pytest -m real_engine` vrací exit 5, pokud neexistuje žádný
engine test — job tedy nemůže projít „prázdným výběrem“.

## [2.11] - 2026-11-16

LLM input audit na reálných tool calls (4 hry × 2 barvy = 8 payloadů). Kompletní
evidence: `docs/LLM_INPUT_AUDIT_2026-11-16.md`. Nový read-only kontrolor:
`scripts/audit_single_game_output.py` (12 invariantů, 8/8 PASS).

### Fixed

- **Chybějící směr matu v compactu**: `WHIbVLXk` black ply 68 měl
  `game_impact=losing_to_mate`, ale `mate_after` se nepublikoval, přestože to
  dokumentace tvrdila. Compact **2.4** přidává povinné `flags[].mate_after`
  (`for`/`against`; null mimo `*_to_mate`). 2.3 zůstává zmrazený.
- **`--no-llm` vypadalo jako selhání analýzy**: nový `pipeline` blok v detailed
  1.2 i compact 2.4 odděluje `analysis` (complete/partial/failed), `coaching`
  (llm/deterministic_fallback/data_only/failed) a `llm_requested`. Sdílená
  logika v `services/pipeline_status.py`, aby se oba surface nemohly rozejít.

### Documented (beze změny schématu)

- `flags` kolize: detailed = config objekt, compact = pole flagů → v LLM guide
  nová sekce „Aliases and collisions“.
- Ponechané kompatibilní aliasy (`eval_before*`, `accuracy`/`internal_accuracy_score`,
  `strength`/`confidence`/`detection_strength`/`conf`, `cascade_log`/`llm.attempts`,
  `pstatus`/`unclassified[]`, `flags[].patterns`/`patterns[].plie`) se počítají
  jednou; `report` je shrnutí, ne zdroj faktů.

### Verified

8 MCP tool calls (`use_llm=false`, `output_format=both`), 12/12 kontrol PASS na
8/8 payloadů; obě schémata validují. `pytest` **518 passed**, `ruff` clean,
mypy **73 souborů** clean.

## [2.10] - 2026-11-16

Ověření externího generálního code review (3. LLM, `e136fee`) před P0-9.
Kompletní verifikační tabulka: `docs/CODE_REVIEW_2026-11-16_VERIFICATION.md`.
Auditní HEAD předcházel [2.9], takže jeho P0-4 a „compact 2.2 stable“ jsou
**stale** — P0-4 je hotové a current artefakt je compact 2.3.

### Fixed

- **P-03 `max_games` doc vs clamp**: 6 toolů uvádělo `5-50`, ale clamp byl
  `5..999`. Docstringy sjednoceny na skutečný hard clamp; `persist_report`
  (průchozí) zdokumentován stejně. Nový `tests/test_tool_param_contract.py`
  porovnává deklarovaný rozsah s clampem, aby se rozdíl nevrátil.
- **P-04 falešná FSRS informace**: `services/srs_engine.py` tvrdil 3parametrický
  model a gradient descent, ale `review_card()` je SM-2-like násobič. Docstring
  i README nyní říkají „SM-2-like, FSRS neimplementován“ a jmenují známé limity
  JSON prototypu. Algoritmus se nezměnil.
- **README drift**: statusní řádek má datum 2026-11-16, aktuální počty testů
  (515 fast / 11 engine), seznam schémat a žádné zastaralé `v4: 7ce7f61`;
  historická poznámka o 254 testech je označena jako snapshot z 11. 11.

### Nezměněno (záměr)

`game_full` 1.0 zůstává merge vrstva, `run_id` zůstává policy fingerprint (DB
identita až Phase 1), `status` 1.2 zůstává, žádný nový pattern ani frontend.
Auditní návrhy L-01/L-02/L-03/DB-01 patří do Phase 1–2, ne do P0-9.

### Verified

`pytest` **515 passed**, `ruff` clean, mypy **72 souborů** clean.

## [2.9] - 2026-11-16

P0-4 z originálního plánu refaktoru: **tři pojmenované dimenze confidence**
(D37, `docs/REFACTOR_PLAN_2026-11-11.md` §11). Cross-game schema 1.4, detailed
1.2 kontrakt a admission gate se nemění; změny jsou aditivní. Compact 2.2 je
zmrazený, nový artefakt je `schemas/single_game_v2_compact_2.3.json`.

### Added

- **Detailed 1.2**: každý pattern nese `detection_strength` (= `strength`),
  `evidence_support` (podíl flagovaných tahů pokrytých patternem, basis
  `flagged_moves_in_game` + jmenovatel `evidence_support_n_units`),
  `behavioral_confidence = null` s `behavioral_confidence_reason =
  "not_calibrated"` a `confidence_kind = "detection_strength"`. Plus
  `analysis.confidence_dimensions` s jedním vysvětlením pro celý payload.
- **Compact 2.3**: `patterns[].support` (nullable) a top-level
  `confidence_dims`; `conf` zůstává ordinální detection strength. `SCHEMA_V =
  "2.3"`, validátor a testy ve stejné iteraci.
- **`services/confidence_dims.py`** — sdílená čistá logika (bez engine/IO) pro
  oba formáty; support se nikdy neodhaduje, chybí-li jmenovatel.

### Záměrně nezměněno

- `strength` / `confidence` zůstávají 0–1 aliasy (D26/D27); cross-game 0–100
  zůstává nedotčené. `behavioral_confidence` se nevymýšlí — kalibrace
  mechanismů je fáze 3.
- 2.2 payloady se už negenerují, soubor schématu 2.2 se nemění.

### Verified

`pytest` **513 passed**, `ruff` clean, mypy **72 souborů** clean.

## [2.8] - 2026-11-16

P0-6 / T-02 z originálního plánu refaktoru (§4 `docs/REFACTOR_PLAN_2026-11-11.md`):
**provenance eval čísel**. Rozhodnutí D36 je zdokumentováno v §11 téhož plánu
(spolu se stavem všech P0 položek). Kompakt 2.2 a cross-game kontrakty se
nemění; detailed 1.2 dostává jen aditivní pole.

### Added

- **`analysis.run_id`** — 16 hex deterministický otisk politiky analýzy (depth,
  mode, nodes cap, threads, detector verze, schema verze). Stejná politika dává
  stejné ID; engine identita do něj nepatří, protože při cache hitu se engine
  nespustí (patří do `analysis_runs`, fáze 1).
- **`analysis.eval_provenance`** — počet měřených tahů, `anchor_coverage` a
  rozdělení podle `cp_loss_basis` / `eval_source`. N-03 (97,8 % tahů bez D12
  anchoru) je tak měřitelné **na úrovni jedné hry**, ne jen jako korpusové
  tvrzení v dokumentaci.
- **`flagged_moves[].cp_loss_basis` / `eval_source`** — `best_eval` jen při
  přítomném a rekonstruujícím anchoru, jinak `unknown`; zdroj `stockfish` /
  `cloud` / `unknown`. Basis se odvozuje z publikovaného anchoru, aby seděl
  s `eval_provenance`; zdroj odvodit nelze, proto legacy cache dostane `null`,
  ne odhad.
- **`services/eval_provenance.py`** — čistý modul (bez engine/IO) se sdílenou
  klasifikací; `engine_client` označuje zdroj už při měření, `MoveAnalysis` ho
  ukládá do cache.

### Záměrně nezměněno

- Compact 2.2: P0-6 říká, že compact zachovává potlačení nekonzistentního eval
  páru a explicitní provenance nese detailed. Žádný schema bump.
- `cp_loss` se nepřepočítává a `best_eval` se nedoplňuje do starých cache;
  chybějící data se označí, ne vyfabrikují (DATA-FABRICATION-001).

### Verified

`pytest` **505 passed**, `ruff` clean, mypy **71 souborů** clean.

## [2.7] - 2026-11-15

Integrace třetího auditu (`WHIbVLXk`, Caro-Kann B12) + **compact 2.2**.
Rozhodnutí D31–D35 v `docs/AUDIT_INTEGRATION_2026-11-13.md` §12.3. Cross-game
schema 1.4, detailed 1.2 a admission gate beze změny verze; všechny změny
payloadu jsou aditivní. `schemas/single_game_v2_compact.json` (2.1) zůstává
zmrazený, nový artefakt je `schemas/single_game_v2_compact_2.2.json`.

### Added

- **D35 compact 2.2**: `flags[].game_impact` je **povinné** (nullable) —
  autorovo „compact musí mít game_impact“. `SCHEMA_V = "2.2"`, validátor i
  testy ve stejné iteraci. 2.1 payloady se už negenerují, ale soubor schématu
  se nemění.
- **D31 `mate_missed` + `mate_via`** (detailed i compact): nejlepší linie matuje
  pro hráče v N tazích a sehráno tah ne. `WHIbVLXk` white ply 67 `Bf5+`:
  `mate_missed: 10`, `mate_via: "e6+"`, `game_impact: winning_to_winning` —
  `cp_loss 9027` je ztráta relativně k matu, ne katastrofa.
- **D32 `pv_played` / `pv_played_unavailable`** (detailed pole per flag, compact
  mapy `ply -> PV`): engine pokračování **po sehráno tahu** z téhož multipv
  search, max 3 tahy v compactu. Není to soupeřova skutečná odpověď a je to tak
  i dokumentováno. `clusters[].plies` doplňuje seznam plies k
  `{from,to,count,total_cp}`.
- **D33 `analysis.accuracy_warning` / `summary.acc_warning`**:
  `contains_mate_level_outlier`, když některý flag má `mate_missed` nebo
  `|eval_after| >= 9000`. Lineární `accuracy` se nepřepočítává.
- **D34 report a prompt používají `game_impact`**: `_move_lines` tiskne
  `impact=…` a `mate_missed=N via SAN`; `ide_fallback._critical_moments`
  je vypisuje v `- Kritický moment:`. White `WHIbVLXk` report už neříká
  „9027 cp“ bez kontextu, ale `[winning_to_winning, mate missed: 10 via e6+]`.
- **`services/game_impact.py`**: prahy a klasifikace na jednom místě pro
  detailed i compact (dřív jen v `tools/coaching_single_game.py`).

### Rejected (audit claims)

- **`mate_after: "for_missed"`**: `mate_after` popisuje mat **po** tahu
  (`for`/`against`); zmeškaný mat je jiný fakt a má vlastní pole `mate_missed`.
- **Pattern Q1 pro `quiet_positional`**: 11/17 flagů má `cp <= 149`,
  `quiet_blunder` (D13) platí až > 200 cp; behaviorální pattern bez měřitelné
  hranice porušuje D4.
- **`accuracy_excluding_outliers`**: druhý práh bez definice; warning (D33)
  je měřitelný a nemění publikovanou metriku.
- **`time_control` per move**: `%clk` se zatím neparsuje (T-16 / D23).

### Verified

`scripts/coach_single.py WHIbVLXk --no-llm --quiet` (obě barvy, 1.2 s z cache):
oba payloady validují proti 2.2 i 1.2 schématu; `mate_missed`/`mate_via` u white
ply 67 v compact i detailed; `acc_warning` na obou stranách; `pv_played_unavailable`
white `63` a black `66` = `rank_not_in_engine_lines`; clustery
white `59–63` (`plies [59,61,63]`) a black `62–68` (`plies [62,64,66,68]`).

## [2.6] - 2026-11-15

Integrace třetího auditu JSON výstupu (`S23Qm04u`, schema 2.1 + dual
perspective). Rozhodnutí D26-D30 v `docs/AUDIT_INTEGRATION_2026-11-13.md` §12.2.
Cross-game schema 1.4, compact 2.1 a admission gate beze změny; všechny změny
payloadu jsou aditivní (jediná výjimka je oprava jednotky, viz D26).

### Fixed

- **D26 `confidence` v detailed 1.2 je zpět 0-1.** `[2.5]` publikovalo 0-100,
  což porušuje `schemas/single_game_v1.2.json` (`patterns.items.confidence`
  má `minimum: 0, maximum: 1`) a rozešlo se s compact `conf: 0.48`. Detailní
  `confidence` = `strength` = 0-1; compact `conf` = 0-1 beze změny;
  cross-game (`schemas.py`) zůstává 0-100. Audit BUG-1/BUG-2 byl správný.
- **D27 `report_persister` normalizuje podle artefaktu.** `single_game`
  (0-1) se v reportu tiskne jako procenta a do KB slim jde 0-1; cross-game
  kindy (0-100) se nemění. Normalizace je `kind`-based, nikdy podle velikosti
  čísla (`1.0` by bylo ambiguous).

### Added

- **D15/T-18 `game_impact`** v detailed `flagged_moves[]`: 9 přechodů znaménka
  (`winning_to_winning` ... `losing_to_losing`) s dokumentovanou mrtvou zónou
  ±100 cp, plus 3 matové přechody (`*_to_mate`). `mate_after` (`for`/`against`)
  říká, kdo matuje. Vynucený mat po tahu se nikdy nepublikuje jako
  `losing_to_losing` (P0-3). `null` = eval neměřen. Detailed-only (D15).
- **D28 `timings.llm_skipped` + `timings.llm_skip_reason`**: `llm_s: 0.0` už
  není ambiguous. Reason je `llm_disabled`, `no_provider_configured`,
  `no_api_key`, `negative_cache`, `unknown_provider`,
  `all_providers_skipped` nebo `pipeline_error`. Deterministický fallback
  v `cascade_log` se nepočítá jako pokus o providera.
- **D13/T-19 `why=quiet_blunder`**: tichý tah (bez capture, bez šachu, ne
  v šachu) s `cp_loss > 200` a bez motivu. Prah je konstanta
  `pattern_detector.QUIET_BLUNDER_CP`. Žádný nový pattern ID.
- **D14/T-20 `why=check_escape`**: neberoucí královský tah v šachu. J zůstává
  "piece block, nikdy king move" (D11). Žádný nový pattern ID.
- **N-06** `schemas/single_game_v2_compact.json` a
  `schemas/single_game_v1.2.json` rozšiřují enum `why` / `unclassified_reason`
  o `quiet_blunder` a `check_escape`. Schema i validátor jdou spolu.

### Rejected (audit claims)

- **BUG-3** `best_eval_mover_cp` vs `engine_lines[0].eval_cp`: nejde o stejné
  měření. `best_eval` je eval **po** nejlepším tahu (post-move search),
  `engine_lines[]` pochází ze samostatného `analyze_position_ex(multipv=3)` na
  pozici **před** tahem. Srovnatelný pár je `eval_before_mover_cp` vs
  `engine_lines[0].eval_cp` (naměřeno max 36 cp). Dokumentováno, hodnota se
  nemění.
- **BUG-4** `patterns_meta.unclassified_reasons` v compact: compact už nese
  `unclassified[]` s `{ply, class, cp, why}` pro každý flag. Agregace by
  vyžadovala compact 2.2 (schema má `additionalProperties: false`).
- **BUG-6** `eval_before` == `eval_before_mover_cp`: záměrný alias 1.2 (D18),
  ne duplicita k opravě.

## [2.5] - 2026-11-15

Integrace handoffu v1.2 → v1.3 (11 her): `docs/HANDOFF_V1_3_INTEGRATION_2026-11-15.md`,
rozhodnutí D13–D25 v `docs/AUDIT_INTEGRATION_2026-11-13.md` §12. Cross-game
schema 1.4, compact 2.1 a admission gate beze změny; `game_full` 1.0 beze
změny. Všechny změny payloadu jsou aditivní.

### Added

- **D25** detailed `flagged_moves[].fen_before` — pozice, ze které byl tah
  zahrán. FEN už je v cache, takže to nestojí žádný engine call; prázdný
  string = FEN není změřen (nikdy se nedomýšlí).
- **D25** detailed `game` blok: `player_name`, `opponent_name`,
  `player_rating`, `opponent_rating`, `time_control`, `date`, `url`,
  `opening`, `opening_eco`, `result`. Anonymní placeholdery (`Anonymous`,
  `?`, `-`) se publikují jako prázdný string, neznámý rating jako `null`
  (nikdy `0`).
- **D24** CLI `--color` má default `""` = obě barvy. `scripts/coach.py` i
  `scripts/coach_single.py` vrací klíčovaný objekt `{"white": …, "black": …}`,
  takže jedna hra = jeden JSON s oběma perspektivami.
- **D24** `scripts/coach_single.py --format compact|detailed|both`
  (default `both`) a `--no-llm`.

### Changed

- **D18/N-02** `confidence` mělo mít jednu jednotku na artefakt. `[2.5]`
  publikovalo v detailed 1.2 hodnotu 0–100; to bylo **chybné** (porušovalo
  `schemas/single_game_v1.2.json`) a `[2.6]` je vrací na 0–1 (D26). `strength`
  zůstává 0–1 (ordinální síla, nikdy pravděpodobnost). Compact 2.1 `conf`
  zůstává 0–1 (zmrazená schema), cross-game `confidence` 0–100.
- **D24** `scripts/coach_single.py`: chyba pipeline je chybová zpráva na
  stderr + exit 1, **nikdy** validně vypadající prázdný JSON. Neznámý
  `--username` u PGN je chyba, ne tichý přepis na druhou barvu.
- **D24** `scripts/coach.py` dokumentace: compact 2.1, ne 2.0.

## [2.4] - 2026-11-14

Integrace auditu 2026-11-13 (Tier 1–3) + D12. Rozhodnutí a acceptance:
`docs/AUDIT_INTEGRATION_2026-11-13.md`. Cross-game schema 1.4, compact 2.1
a admission gate beze změny; všechny změny v detailed payloadu jsou aditivní.

### Added

- **D12 `best_eval_mover_cp`** v detailed `flagged_moves[]`. `cp_loss` se měří
  proti nejlepšímu tahu, ne proti `eval_before`: platí
  `cp_loss = max(0, best_eval_mover_cp - eval_after_mover_cp)`. `null` =
  neměřeno (legacy cache, cloud eval). Porušení loguje
  `ANOMALY_CP_LOSS_NOT_RECONSTRUCTIBLE`.
- **D9/T2.1** `eval_before_mover_cp` / `eval_after_mover_cp` (legacy
  `eval_before` / `eval_after` zůstávají jako aliasy).
- **T2.2** `player_moves_total`, `game_plies_total`, `opponent_moves_total`;
  `moves_total` je deprecated alias pro plies hráče.
- **T3** `game_full` 1.0: `services/timeline.py`, `schemas/game_full_v1.0.json`,
  CLI `--format game-full`.
- **T3.0** `mode` (`fast`/`deep`) v `lichess_analyze_game`, sdílená policy
  s coachingem.
- **T1** `services/color_contract.py`: `INVALID_COLOR`, `COLOR_UNDETECTED`.

### Changed

- **T2.4** T → `tactical_shaped_move_error` (jen label, pattern ID beze
  změny); `THRESHOLD_TACTICAL_SHAPED_CP`.
- **T1.4** `DETECTOR_VERSION = DBCL-20261113-dev`; J má jeden predikát
  (blokování figurou, královský ústup J nespustí).
- **T2.3** prompt: `insufficient_evidence`, `clock_data_unavailable`.

### Removed

- `max_time_dual` z `config/depth.py` (mrtvá konfigurace, nikdo ji nečetl).

## [2.3] - 2026-11-12

P0-7 (unclassified flagged moves) + P0-8 (compact schema 2.1). Bez nových
pattern ID a bez nových MCP toolů. D4: tichý blunder = explicitní
`unclassified` stav s důvodem, ne nový pattern bez kalibrace (GT-070/P54).

### Added

- **P0-7 coverage.** `pattern_detector.scan_single_game()` vrací
  `(patterns, coverage)`; `detect_single_game()` zůstává list-only wrapper.
  Každý flagged tah (blunder/mistake/inaccuracy) má právě jeden záznam
  `{pattern_status, unclassified_reason, pattern_ids}`.
- **Důvody unclassified** (`models/pattern.py`): `quiet_positional`,
  `forcing_move_unexplained`, `capture_unexplained`,
  `mechanism_not_identified`, `evidence_gap` (jen tah bez SAN textu),
  `not_classified` (jen legacy payloady). Důvod popisuje měřený tvar tahu,
  ne mechanismus.
- **Detailed kontrakt 1.2** (`schemas/single_game_v1.2.json`):
  `flagged_moves[].pattern_status` + `unclassified_reason`,
  `patterns_meta.coverage` + `unclassified_reasons`, top-level `unclassified`.
- **Compact 2.1** (`schemas/single_game_v2_compact.json`): `flags[].pstatus`
  + `why`, top-level `phase_method`, povinné `patterns_meta`
  (`scope`, `cross_game_suppressed`, `reason`, `coverage`), top-level
  `unclassified`. Validátor kontroluje aritmetiku coverage i coupling
  matched => `patterns`, unclassified => `why`.
- **Prompt** (`prompt_builder`): šablona má "Nezařazené chyby" a pravidlo
  nevymýšlet mechanismus.
- **`scripts/measure_pattern_coverage.py`**: offline měření na cache
  (dedup game_id+color, nejhlubší analýza, bez engine/sítě).

### Measured (2026-11-12, cache)

| Metrika | Hodnota |
|---|---|
| soubory / hry po dedupu | 282 / 259 |
| flagged tahy | 2137 (blunder 220, mistake 454, inaccuracy 1463) |
| matched | 375 (17,5 %) |
| unclassified | 1762 (82,5 %) |
| blunder matched | 124/220 (56,4 %) |
| mistake matched | 148/454 (32,6 %) |
| inaccuracy matched | 103/1463 (7,0 %) |
| quiet_positional | 1523 (86,4 % unclassified) |
| forcing_move_unexplained | 148 (8,4 %) |
| capture_unexplained | 91 (5,2 %) |
| flagged s best_move_san | 276/2137 (12,9 %) |

Nález: absence PV je globální vlastnost cache/payloadu (12,9 %), ne tvar tahu.
Proto `evidence_gap` není první větev klasifikace (jinak 88 % důvodů), ale
guard pro tah bez SAN; kvalita podkladu se reportuje zvlášť.

### Tests

263 passed (bez `tests/test_engine_client.py`), z toho 15 v
`tests/test_pattern_coverage.py` a 1 validace detailed payloadu proti
`schemas/single_game_v1.2.json`. `tests/test_engine_client.py` 13/13
prochází, ale proces po summary visí (REVIEW-EXIT-HANG, nesouvisí s P0-7/8).

## [2.2] — 2026-11-10

v4: tři P0 bugy blokující LLM narativ + overhead při cache hitu. Bez změny
schématu 1.1, bez nových MCP toolů, bez nových CAND-* položek.

### Fixed

- **FIX-027 — mate score.** `EngineLine.mate_in` (`models/analysis.py`),
  mapování `mate` v `_engine_lines_to_dicts` a v konstrukci `EngineLine`,
  `"mat v N"` / `"mat v N proti hráči"` v `_build_explanation`; compact
  `flags[].mate_in` jen pro bludery (`compact_serializer._flag`, validace,
  JSON Schema 2.0). Odstraněn `"?"` v explanation u matové linie.
- **FIX-023 — cp_loss vs eval invariant.** Nový
  `services/eval_consistency.py` (`CP_EVAL_TOLERANCE_CP = 50`,
  `eval_invariant_holds`, `eval_delta`). `game_analyzer` loguje
  `ANOMALY_CP_EVAL_MISMATCH` s původními hodnotami; compact vynechá
  `eval_before`/`eval_after`, pokud pár odporuje `cp`. Detailed payload
  ponechává raw hodnoty.
- **FIX-021 — weakest phase.** `coaching_single_game._phase_breakdown` dělí
  fáze na slabé a čisté (`flagged == 0` a ACPL `0.0`/`null`), slabé řadí podle
  ACPL desc (tie-break flagged desc); `ide_fallback` vypíše
  `- Čisté fáze: …`, případně `- Žádná slabá fáze — všechny fáze bez chyb.`
- **FIX-028 — cache-hit overhead.** `refresh_cached_analysis` uloží PV
  obnovenou `recover_missing_pv` do existující cache; cache hit už znovu
  nespouští engine retry.

### Verified (measured)

| Kontrola | Výsledek |
|---|---|
| `FVhqtv1S` ply 75 `engine_lines[0]` | `mate_in: 3`, `eval_cp: null` |
| `FVhqtv1S` ply 75 explanation | `mat v 3`, žádný `"?"` |
| `FVhqtv1S` compact ply 75 | `mate_in: 3` (handoff čekal 5 — viz odchylky) |
| `FVhqtv1S` ply 89 | `eval_before`/`eval_after` vynechány |
| Log FIX-023 | `ANOMALY_CP_EVAL_MISMATCH ply=89 cp_loss=237.0 eval_before=638 eval_after=682 eval_delta=-44.0` |
| `FVhqtv1S` report | endgame 438.7 první, žádná čistá fáze |
| `WpQOkpc0` report | weakest = opening 114.3; middlegame (`0.0/0`) jen v „Čisté fáze" |
| `FVhqtv1S` cache hit | `overhead_s 0.316`, `total_s 0.318` |
| `WpQOkpc0` / `bRBSphxo` cache hit | `overhead_s 0.284` / `0.443`, `total_s 0.286` / `0.445` |

### Odchylky

- **`mate_in` = 3, ne 5.** Stockfish v aktuální cache vrací `mate 3` pro
  `Qf4+` (PV `Qf4+ Qf6 Qxf6+ Kg8 Re8#` = mat na 3. tahu bílého). Hodnota
  z engine se nepřepisuje na 5 jen kvůli očekávání v handoffu.
- **`bRBSphxo` endgame závisí na perspektivě.** Hráč `systeq` hrál černého:
  endgame je čistá fáze (`ACPL 0.0`, 0 flagů), celkové ACPL 35.0. Hodnoty
  `ACPL 9565.0`, 1 flag a compact 3289 znaků pocházejí z analýzy bílého
  (`Hennessy3`, soupeř), tedy z opačné perspektivy. Handoff očekával `0,0`
  pro hráče správně; čísla 9565/3288 nejsou jeho slabina.

### Tests

- Suite: **193 passed** (`pytest tests -q --ignore=tests/test_engine_client.py`).
- Nové: `tests/test_mate_score.py`, `tests/test_eval_consistency.py`,
  `tests/test_cache_refresh.py`; rozšířené `tests/test_compact_serializer.py`
  a `tests/test_deterministic_report.py`; `test_engine_client.py::TestAnalyzePositionMate`.

## [2.1] — 2026-11-10

### Added

- **FIX-014 — PV recovery.** `services/pv_recovery.py` znovu požádá engine o
  engine lines pro blunder/mistake, kterému je deadline vyprázdnil. Retry má
  vlastní 15s timeout, 64 MB hash a max. 3 pozice. Když selže, compact JSON
  publikuje `pv_unavailable[ply]` s důvodem (`engine_timeout`, `engine_error`,
  `no_engine_lines`, `engine_lines_empty`, `retry_budget_exhausted`, `no_fen`)
  místo tichého vynechání.
- **FIX-015 — eval fields.** `flags[].eval_before` / `eval_after` se emitou pro
  `cp > 200` nebo class blunder/mistake. LLM tak nemusí odvozovat swing, který
  neměřený.
- **FIX-020 — username.** `game.username` se plní z `full.username` nebo
  `meta.player_name`; anonymní hry klíč nemají (placeholder `Anonymous` se
  nikdy nepublikuje). Neznámé PGN datum (`????.??.??`) se také vynechá.
- **CAND-E — patterns per flag.** `flags[].patterns` nese ids patternů, jejichž
  evidence obsahuje daný ply.
- **CAND-F — clusters.** Top-level `clusters` shrne ≥ 3 po sobě jdoucí vlastní
  flagy (krok 2 ply) jako `{from, to, count, total_cp}` — hypotéza časového
  tlaku, ne diagnóza.

### Changed

- **Report budget 1200 → 900 znaků** a deterministická preambule
  („Coaching Report (deterministický souhrn)…") se v compact JSON zahazuje;
  fakt, že LLM nebyl použit, už nese `llm.status`. Clip volí maximální bezpečnou
  hranici věty/odstavce, jinak report vynechá.
- **Schéma `schemas/single_game_v2_compact.json`** rozšířeno o výše uvedené
  klíče a explicitní null/omission politiku v popisech.
- **MCP tool `lichess_coaching_single_game`** nově používá stejný PV recovery
  jako CLI; `report_persister` a starší skripty volají `output_format="detailed"`,
  aby se jejich kontrakt 1.1 nezměnil.

### Verified (measured, ne odhad)

| Hra | Compact size | Flags | PV | Clusters | `pv_unavailable` |
|---|---:|---:|---:|---:|---|
| `FVhqtv1S` (white) | **4400** chars | 17 | 13 | 2 | žádné |
| `NxKgE4l8` (white) | **2292** chars | 6 | 6 | 0 | žádné |
| `lxO3gwd3` (black) | **1852** chars | 4 | 4 | 0 | žádné |

`FVhqtv1S` je primární regrese s limitem 4500 znaků. PV se podařilo obnovit pro
plies 75, 87 a 89 (blunder + 2 mistakes), které měly ve plném JSON
`engine_lines: []`. Všechny tři výstupy prošly `validate_compact` i
`jsonschema.validate` proti souboru schématu.

## [2.0] — 2026-11-10

### Changed

- **Compact JSON 2.0 je výchozí výstup** `lichess_coaching_single_game`
  (`output_format="compact"`). Schema 1.1 je opt-in jako `"detailed"`.
  `"both"` vrací `{"compact": …, "detailed": …}`. `"full"` zůstává deprecated
  alias pro `"detailed"` s warningem do logu.
- **Nový jednotný CLI `scripts/coach.py`** pro hru podle ID, lokální PGN i
  dávku posledních N her hráče. JSON jde na stdout/`--out`, progress a agregát
  na stderr. Exit kódy: 0 ok, 1 validace, 2 I/O, 3 engine, 4 síť.
  `--format compact|detailed|both`; batch podporuje jen `compact`.
- **Deprecated skripty** `pgn_to_compact.py`, `analyze_single_game.py`,
  `run_single_game_offline.py` a `coach_single.py` zůstávají funkční jako shimy
  nad `coach.py`, ale tisknou deprecation warning na stderr.

### Fixed

- FIX-016 null politika sjednocena: `rank: null` = neměřeno, `motif` se
  vynechává, eval fields mimo okno se vynechávají, ACPL fáze bez měření je
  `null`.
- FIX-017 validace `output_format`; neplatná hodnota vrací error envelope 1.1
  místo pádu pipeline.

### Tests

- Suite: **178 passed** (`pytest tests -q --ignore=tests/test_engine_client.py`).
- Nové soubory: `tests/test_coach_cli.py`, rozšířené
  `tests/test_compact_serializer.py` a `tests/test_compact_tool.py`.
