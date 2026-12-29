---
title: Integrace auditu 2026-11-13 — kanonická pravda pro single-game, perspektivy a timeline
date: 2026-11-14
verze: 1.1
status: ZÁVAZNÝ ROZHODOVACÍ ARTEFAKT
audit_head: 7e828b02
navaznost: PATTERN_DISCOVERY_METHODOLOGY.md (v1.7), COMPACT_JSON_FOR_LLM.md (v3.0), SESSION_HANDOFF_2026-12-27.md, 01_EVIDENCE_DIGEST.md, 00_DOCS_CONTRACT.md
změny_1_1: Tier 1-3 provedeny 2026-11-14; `game_full` 1.0 implementován a zdokumentován (`COMPACT_JSON_FOR_LLM.md` Appendix A); T3.3 (interaction events) vědomě neimplementováno do measurement spec.
účel: Zaznamenat, co z auditu 2026-11-13 platí, co bylo překlasifikováno a jak se tím mění plán. Nahrazuje dosavadní pořadí prací pro single-game větev; nemění cross-game kontrakty.
---

> **Čtecí poznámka 2026-11-18 (review):** Tento dokument je dobový záznam rozhodnutí
> ze 13.–17. 11. Níže se na některých místech objevuje „compact 2.1" jako tehdejší
> kontext D9/D24/D35. **Current kontrakt je compact 3.0** (`SESSION_HANDOFF_2026-12-27.md` §0,
> `COMPACT_JSON_FOR_LLM.md`, `SUPPORTED_VERSIONS=("2.6","2.7","2.8","2.9","3.0")`). Stejně tak zmínka
> o `interaction` v D7 (§5) je záměr: T3.3 zůstává neimplementováno (§6) a
> `game_full` 1.0 jej neobsahuje. Závazné znění D13–D35 je v §12, D38–D40 v §14.

## 0. Účel a princip

Audit z 2026-11-13 (HEAD `7e828b02`) tvrdí, že single-game pipeline analyzuje jen jednu barvu a že z toho plyne architektonická mezera. Tento dokument je **integrace auditu do kanonické pravdy**, ne jeho kopie:

- každý nález má podobu **claim → důkaz v kódu → rozhodnutí**;
- každé rozhodnutí má ID (`D6`–`D11`), aby se na něj dalo odkazovat z kódu, testů a dalších dokumentů;
- každá změna plánu je explicitní; nic se nemění „mimochodem“.

**Proč to vzniká:** dosavadní iterace (P1, P2 kroky A–C) vycházely z plánu `01_EVIDENCE_DIGEST.md` §8 a `PATTERN_DISCOVERY_METHODOLOGY.md`. Audit mění priority pro single-game větev. Bez jednoho rozhodovacího artefaktu by vznikly dvě pravdy: metodologie by dál mluvila jen o cross-game a kód by se měnil podle auditu. To je drift.

**Co tento dokument NENÍ:** není to nový audit, není to implementace a není to náhrada metodologie. Je to rozhodovací vrstva mezi auditem a kódem.

---

## 1. Ověření auditu proti kódu

Metoda: každé tvrzení ověřeno čtením zdrojáků na HEAD `7e828b02`, ne z dokumentace. Uvedené funkce jsou primární důkaz; čísla řádků jsou orientační a nesmí se na ně vázat testy.

| # | Tvrzení auditu | Verdikt | Důkaz (funkce / soubor) |
|---|---|---|---|
| 1 | `coaching_single_game` analyzuje jen jednu barvu | **potvrzeno** | `collect_single_game` volá `analyze_pgn` jednou; `_run_analyze_pgn` vyhodnocuje jen `board.turn == player_side` |
| 2 | `--color both` + username vrátí dvakrát stejnou barvu | **potvrzeno** | `scripts/coach.py:_single_game` předá `username`; `collect_single_game` jím přepíše `color` |
| 3 | `color="both"` v MCP není validováno | **potvrzeno** | `coaching_single_game` bez validace; `_run_analyze_pgn` bere „non-white = black“; `compact_serializer` normalizuje neznámou barvu na `white` |
| 4 | `detect_player_color` tiše vrací `white` | **potvrzeno** | `detect_player_color` má `return "white"` jako fallback |
| 5 | legacy vs fast cache se nepotkají | **potvrzeno** | `_policy_token`: `legacy` = prázdný suffix, `fast` = `n{nodes}`; `lichess_analyze_game` neposílá `mode` |
| 6 | context window neobsahuje tah soupeře | **potvrzeno** | plnění `context_window` iteruje `analysis.moves`, což jsou jen tahy hráče |
| 7 | LLM nedostane celou hru | **potvrzeno** | `build_response`: limit 10 chyb na typ, FEN `[:60]`, `bfs_json[:2000]`, žádné opponent ply |
| 8 | J má jiný predikát single vs cross-game | **potvrzeno** | `_detect_j` vylučuje `"K"` v SAN; `per_move_patterns` ne |
| 9 | T je strukturální, ne taktický motiv | **potvrzeno s korekcí** | `_detect_tactical_motif` = capture/check/promotion; T navíc `cp >= 50`. Audit vynechal loss threshold i vyloučení útěku z šachu |
| 10 | Eval POV je zavádějící | **věcně ano, citace ne** | `evaluate_move`: `eval_after` je negovaný relative score = stále POV hráče na tahu. Formulaci „side-to-move POV“ repo neobsahuje; `COMPACT_JSON_FOR_LLM.md` říká jen „eval swing in cp“ |
| 11 | Prompt žádá klasifikaci nad evidence | **potvrzeno** | `prompt_builder.py`, template 1: „KAŽDÝ blunder/mistake MUSÍ být klasifikován“ a „Time trouble? odhadni z time control“ |
| 12 | Chybí clock data contract | **potvrzeno** | prompt dostává jen `time_control`, žádná clock data |
| 13 | Chybí interaction model | **potvrzeno** | žádný `interaction` typ v modelech ani detektorech |

**Souhrn:** 12/13 potvrzeno, 1 věcně platný s nepřesnou citací. Audit není třeba znovu ověřovat; je třeba ho překlasifikovat.

---

## 2. Překlasifikace nálezů

Audit míchá tři kategorie do jedné prioritní tabulky. Kanonické rozdělení:

| Kategorie | Definice | Nálezy | Co s tím |
|---|---|---|---|
| **Defekt** | kód vrací jiný výstup, než deklaruje | #2, #3, #4, #8 | opravit hned, bez změny schématu (Tier 1) |
| **Produktová mezera** | kód dělá, co má, ale chybí schopnost | #1, #6, #7, #13 | návrh + nový artefakt (Tier 3) |
| **Sémantický dluh** | výstup je technicky správný, ale název/kontrakt klame | #9, #10, #11, #12 | aditivní pole + kontrakt (Tier 2) |

**Důsledek pro priority:** „P0“ smí být jen defekt, protože jen ten dnes produkuje špatná data. Produktová mezera je P1 produktové rozhodnutí, ne bug. Tím se pořadí prací mění: nejdřív čtyři malé opravy, pak kontrakty, pak timeline.

---

## 3. Korekce auditu

1. **„Schema 1.4 není schéma single-game“** — správně, ale není to vada. Je to záměrné rozdělení: cross-game statistika nemá v jedné hře co měřit. Audit to vzápětí sám říká; v tabulce to však vypadá jako nález. Kanonicky: 1.4 = cross-game, 1.2/2.1 = single-game, bez překryvu.
2. **„T označí libovolné braní / šach“** — nepřesné. T vyžaduje `cp >= 50` a vylučuje útěk z šachu. Pointa (forma tahu ≠ mechanismus) platí, popis ne.
3. **„schema 3.0“** — v navržené podobě by nahradilo existující kontrakty, což zakazuje D5. Kanonicky: nový artefakt `game_full` 1.0, staré verze beze změny.
4. **Eval POV** — citovaná formulace v repo není; riziko je reálné, ale je to **absence definice**, ne chybná definice. Oprava je doplnění, ne přepis.
5. **„P0: chybí dual perspective“** — překlasifikováno na produktovou mezeru (viz §2). P0 zůstávají jen #2, #3, #4, #8.

---

## 4. Co audit minul

| Nález | Kde | Dopad | Zařazení |
|---|---|---|---|
| `_resolve_color` u remíz vrací `white` | `anonymous_session.py` | anonymní session může analyzovat špatnou barvu | Tier 2 — hotovo (T2.5) |
| `max_time_dual: 1800` je mrtvá konfigurace | `src/lichess_analyzer_mcp/config/depth.py`; nikdo ji nečte | dual analýza běží bez stropu | Tier 3.0 — hotovo (klíč smazán, strop nemá měřené opodstatnění) |
| `unanalyzed_plies` eviduje jen plies hráče | `_run_analyze_pgn` | „partial“ kontrakt pro timeline nejde naplnit | Tier 3.4 — hotovo v `game_full` (union obou stran); single-game payload zůstává jednoperspektivní |
| `T` má hardcoded `50`, ostatní prahy jsou `THRESHOLD_*` | `pattern_detector.per_move_patterns` | nekonzistence s konvencí | Tier 2 — hotovo (`THRESHOLD_TACTICAL_SHAPED_CP`) |
| `cp_loss` není rekonstruovatelný z publikovaných polí | `engine_client.evaluate_move` vs `coaching_single_game` | čtenář dopočítá jinou ztrátu, než je publikovaná (iAIWvqPo ply 62: 948 / 161 / 697, naive 787) | Tier 3.5 — hotovo (D12, `best_eval_mover_cp`) |
| žádný test `--color both` | `tests/test_coach_cli.py` | režim není pokrytý | Tier 1 — hotovo |

---

## 5. Rozhodnutí

### D6 — Barva je jedna z `white` / `black`, nikdy `both`

- **Pravidlo:** `color` přijímá `""` (auto-detect z username), `white`, `black`. `both` je **režim**, ne barva. Neznámá hodnota = explicitní chyba `INVALID_COLOR`, nikdy tichá konverze.
- **Důvod:** dnes `color="both"` skončí jako černá analýza s `color="both"` v detailed a `color="white"` v compact. To je kontradikce kontraktu, ne kosmetika.
- **Důsledek:** `coaching_single_game` validuje vstup; `compact_serializer` neznámou barvu odmítne; `--color both` v CLI zůstává, ale je to dvě volání s explicitní barvou.

### D7 — Single-game a timeline jsou dva artefakty, ne jedna verze

- **Pravidlo:** detailed 1.2 a compact 2.1 zůstávají **jednoperspektivní** a nemění se. Celopartiový výstup je nový artefakt `game_full` 1.0 (`timeline` + `perspectives.white` + `perspectives.black` + `interaction`).
- **Důvod:** D5 (aditivní kontrakty) a existence konzumentů. Nahrazení by rozbilo reporty i LLM prompty.
- **Důsledek:** `game_full` se validuje vlastním schématem; compact 2.1 se nikdy „nepovýší“ na 3.0.

### D8 — Dvě perspektivy nikdy nevstoupí do jednoho cohortu

- **Pravidlo:** cohort pro `detect_all` obsahuje nejvýš jednu položku na `game_id`. Perspektivy jsou **pohledy**, ne jednotky. `n_units` = počet her.
- **Důvod:** schema 1.4 a step C používají jednotku `game_id`; vložení obou pohledů by zdvojnásobilo `n_units`, `support` i split-half počty.
- **Důsledek:** `game_full` se do `detect_all` neposílá; případně guard, který duplicitní `game_id` odmítne.

### D9 — Každé eval pole nese POV ve jménu

- **Pravidlo:** cílové názvy `eval_before_mover_cp` a `eval_after_mover_cp`; timeline vždy publikuje `eval_before_white_cp` / `eval_after_white_cp`. Legacy `eval_before` / `eval_after` zůstávají jako aliasy jeden release.
- **Důvod:** `eval_after` je stále POV hráče, který táhl; čtenář to může zaměnit za POV soupeře a otočit znaménko.
- **Důsledek:** změna je aditivní; žádný konzument není nucen migrovat hned.

### D10 — LLM nesmí být nucen k závěru bez evidence

- **Pravidlo:** klasifikace chyby připouští třetí hodnotu `insufficient_evidence`. Time trouble jen z parsovaných clock dat; bez nich `clock_data_unavailable`, nikdy odhad z čísla tahu.
- **Důvod:** D4 (žádný vymyšlený mechanismus) platí i pro prompt. Současný prompt žádá klasifikaci, kterou data nepokrývají.
- **Důsledek:** prompt template 1 se mění; `time_control` zůstává kontext, ne důkaz.

### D11 — J má jeden predikát, T nesmí tvrdit motiv

- **Pravidlo:** J = blokování **figurou** pod šachem; královský ústup J nikdy nespustí. Predikát je společný pro single-game i cross-game. T se přejmenuje na `tactical_shaped_move_error`, nebo se povýší na skutečné motivy (fork/pin/skewer) — to je ale nový detektor a podléhá D4.
- **Důvod:** dva predikáty téhož ID = dva různé výstupy pro stejný tah. T dnes měří formu tahu, ne mechanismus.
- **Důsledek:** J oprava mění klasifikaci → bump `DETECTOR_VERSION` + fixture. T přejmenování je aditivní (label), dokud nevznikne skutečný detektor.

### D12 — `cp_loss` má publikovaný anchor `best_eval_mover_cp`

- **Pravidlo:** detailed `flagged_moves[]` publikuje `best_eval_mover_cp` (eval nejlepšího tahu z POV hráče, který táhl). Platí `cp_loss = max(0, best_eval_mover_cp - eval_after_mover_cp)`. Když anchor změřen nebyl (legacy cache, cloud eval), je `null` — nikdy se nedopočítává.
- **Důvod:** `cp_loss` se měří proti nejlepšímu tahu, zatímco `eval_before` je jiný root search. Bez anchoru nelze publikované číslo rekonstruovat a trojice vypadá jako kontradikce (iAIWvqPo ply 62: `eval_before=948`, `eval_after=161`, `cp_loss=697`, naive 787; ply 60: 22 vs 61).
- **Důsledek:** aditivní pole, detailed 1.2 beze změny verze (stejný precedent jako T2 pole `player_moves_total`). Compact 2.1 anchor nenese (size budget) — jeho `cp` zůstává autoritativní a vztah k eval pair je jen aproximace ±50 cp. Porušení vztahu loguje `ANOMALY_CP_LOSS_NOT_RECONSTRUCTIBLE`; `eval_invariant_holds` zůstává jako druhá, slabší kontrola.

---

## 6. Nová roadmapa

Pořadí je závazné. Tier 1 nesmí být přeskočen, protože produkuje špatná data.

### Tier 1 — defekty (bez změny schématu, 1 iterace) — **HOTOVO 2026-11-13**

| ID | Úkol | Soubory | Acceptance | Stav |
|---|---|---|---|---|
| T1.1 | Validace `color`; `both` odmítnout s `INVALID_COLOR` (D6a) | `services/color_contract.py`, `tools/coaching_single_game.py`, `services/game_analyzer.py`, `services/compact_serializer.py` | `color="both"` vrátí `INVALID_COLOR`; nikdy tichá konverze; compact neznámou barvu neopravuje na `white` | ✅ |
| T1.2 | `--color both` + `--username` | `scripts/coach.py` | dva různé výstupy; test pro white, black i bez username | ✅ |
| T1.3 | `detect_player_color` explicitně selže | `services/coaching_base.py` | neznámý username = `COLOR_UNDETECTED`, ne `white` | ✅ |
| T1.4 | J: společný predikát | `services/pattern_detector.py` (`is_piece_block`) | královský ústup nespustí J v žádné cestě; bump `DETECTOR_VERSION` na `DBCL-20261113-dev` | ✅ |
| T1.5 | Testovací mezera | `tests/test_color_contract.py`, `tests/test_coach_cli.py`, `tests/test_pattern_unification.py` | 17 nových testů; žádný není vyloučen z CI | ✅ |

**Implementační poznámky (Tier 1):**

- `services/color_contract.py` je jediné místo, kde je definováno `white | black`; `both` je odmítnuto s vysvětlením, že jde o CLI režim.
- Explicitní barva je **fallback**, když detekce z username selže; pokud není ani jedna, volání selže s `COLOR_UNDETECTED` (žádné tiché `white`).
- `compact_serializer` už neopravuje neznámou barvu na `white`; neplatná barva je chyba kontraktu.
- `both` v CLI předává `username=""`, takže detekce nemůže přepsat požadovanou stranu. Cena: oba reporty jsou bez `username`; to je poctivější než dva reporty stejného hráče.
- `DETECTOR_VERSION` = `DBCL-20261113-dev` (změna klasifikace J). Cache z předchozí verze se nesmí míchat s novou klasifikací.

### Tier 2 — sémantika a evidence (aditivní pole, 1–2 iterace) — **HOTOVO 2026-11-14**

| ID | Úkol | Acceptance | Stav |
|---|---|---|---|
| T2.1 | Eval POV názvy (D9) | `eval_before_mover_cp` / `eval_after_mover_cp` v detailed i compact; staré aliasy jeden release; dokumentace definuje POV | ✅ |
| T2.2 | `moves_total` rozdělit | `player_moves_total`, `game_plies_total`, `opponent_moves_total`; starý klíč jeden release; legacy cache bez `game_plies_total` publikuje `null`, ne odhad | ✅ |
| T2.3 | Prompt: `insufficient_evidence`, clock contract (D10) | prompt připouští třetí klasifikaci; bez `%clk` je `clock_data_unavailable`, žádný odhad z time control | ✅ |
| T2.4 | T label (D11) | `pattern_name = tactical_shaped_move_error`; ID `T` zůstává; žádný nárokovaný motiv | ✅ |
| T2.5 | `_resolve_color` u remíz | remíza/neznámý výsledek bez explicitní barvy = `COLOR_UNDETECTED`, ne `white` | ✅ |

**Implementační poznámky (Tier 2):**

- `eval_before_mover_cp` / `eval_after_mover_cp` jsou kanonické v detailed `flagged_moves[]` i compact `flags[]`; `eval_before` / `eval_after` nesou stejné hodnoty jako deprecated aliasy (D9).
- `game_plies_total` se počítá při průchodu PGN (`_run_analyze_pgn`), takže starý `moves_total` už nikdy nemůže vypadat jako délka partie. Cache z doby před tímto polem publikuje `null`; číslo se nedopočítává.
- Prompt template 1 připouští `insufficient_evidence` a time trouble jen z `%clk`. `time_control` zůstává kontext, ne důkaz (D10).
- T nese lidsky nečitelný, ale stabilní label `tactical_shaped_move_error`; důvod je v `detail` (`motif=...`). Skutečné motivy (fork/pin/skewer) by byly nový detektor pod D4.
- `_resolve_color` odmítne remízu i neznámý label; anonymní batch vypíše chybu k dané hře místo analýzy náhodné barvy.

### Tier 3 — timeline a perspektivy (2–3 iterace)

| ID | Úkol | Acceptance | Stav |
|---|---|---|---|
| T3.0 | Sjednotit cache policy a run identity | `lichess_analyze_game` a coaching sdílí `mode`; `max_time_dual` buď zapojen, nebo odstraněn | ✅ `mode` parametr + sdílený policy token; `max_time_dual` smazán |
| T3.1 | `services/timeline.py`: merge dvou `GameAnalysis` | každý ply jednou; White POV eval; deterministické proti cache | ✅ |
| T3.2 | `game_full` 1.0 + validace | schéma odmítne chybějící `mover_color` nebo nekonzistentní POV | ✅ schéma + `validate_game_full` |
| T3.3 | `interaction` events | pouze kandidátní měření s `unclassified` fallbackem; žádné nové ID bez D4 gate | ⏸ čeká na measurement spec |
| T3.4 | Partial game contract | chybějící plies obou stran; `status="partial"` | ✅ `missing_plies` + `unanalyzed_plies` + `missing_colours` |

**Poznámka k ceně:** dual cache už dnes vyhodnocuje každý ply právě jednou (bílý běh bílé tahy, černý běh černé). Timeline je proto **merge vrstva**, ne nové engine volání. To je důvod, proč Tier 3 začíná merge a ne přepisem analyzátoru.

**Implementační poznámky (Tier 3):**

- `lichess_analyze_game` má nově `mode` (`fast`/`deep`, default `fast`) a používá stejný policy token jako coaching, takže oba nástroje čtou a zapisují stejné cache soubory. Staré `_d{depth}.json` záznamy zůstávají na disku, ale nový běh je nepoužije - jsou jiná engine policy.
- `max_time_dual` byl smazán, protože ho nikdo nečetl. Dual běh nemá umělý wall-clock strop; limity jsou stage budget (`BUDGETS`) a node ceiling (`NODE_CAPS`).
- `services/timeline.py` staví `game_full` 1.0 z jedné nebo dvou analýz. Chybějící pohled není chyba, ale `status="partial"` s pojmenovanou dírou; dva různé game id, dvě analýzy stejné barvy nebo ply mimo paritu jsou `TIMELINE_MISMATCH`.
- `game_full` je CLI + souborový artefakt (`--format game-full`), ne MCP tool: kontraktní plocha zůstává malá. `--format full` zůstává deprecated alias pro `detailed`.
- T3.3 se záměrně neimplementoval. "Interakce" nemá měřenou definici ani FP kalibraci; dodat ji bez toho by znamenalo nový pattern ID mimo D4 gate. Až bude spec, jde o nový detektor, ne o rozšíření timeline.

---

## 7. Co se NEMĚNÍ

| Kontrakt | Stav |
|---|---|
| Cross-game artefakt schema 1.4 (`n_games`, `rate`, Wilson CI, `lift`, `stability`) | beze změny |
| Compact 2.1 a detailed 1.2 | beze změny; pouze aditivní pole (Tier 2, D12) |
| `game_full` 1.0 | nový artefakt, ne rozšíření 2.1/1.2; verze 1.0 je neměnná |
| D4 (žádné nové pattern ID bez taxonomie a FP kalibrace) | beze změny |
| D5 (aditivní kontrakty) | beze změny; `game_full` je nový artefakt |
| Admission gate `N >= 30`, `lift >= 1.4`, `>= 2` analýzy | beze změny |
| `DETECTOR_VERSION` | beze změny do T1.4 (J predikát) |
| Deterministická detekce, žádný LLM v runtime | beze změny |

---

## 8. Dopad na dokumenty

| Dokument | Nový status | Co platí |
|---|---|---|
| `PATTERN_DISCOVERY_METHODOLOGY.md` | v1.6, závazný pro discovery | doplněna hranice single/cross-game, §11.7, §12.2 |
| `01_EVIDENCE_DIGEST.md` §8 | historický pro Fázi 1+; Fáze 0 hotová | roadmapu single-game větve řídí tento dokument |
| `01_EVIDENCE_DIGEST.md` §3 | implementováno, kontrakt 1.2 zmrazen | poznámky k `moves_total` a eval POV |
| `COMPACT_JSON_FOR_LLM.md` | závazný pro compact 2.1 | doplněna definice POV a jednoperspektivnosti |
| `CLI_USAGE.md` | závazný pro CLI | opraveny verze 2.1/1.2; `both` + `username` vyřešeno v T1.2 (username se v `both` nepředává); `--format game-full` (T3.2) |
| `COMPACT_JSON_FOR_LLM.md` Appendix A | závazný pro `game_full` 1.0 | White POV, `mover_color`, partial kontrakt, co artefakt nedělá (T3.3) |
| `01_EVIDENCE_DIGEST.md` §5-§7 | závazný measurement appendix | §8.5 potvrzeno auditem; merge vrstva hotová (T3.1), plnění `context_window` je další krok |
| `services/prompt_builder.py` | design reference | runtime prompt = `prompt_builder.py`; runtime text změněn v T2.3 (design doc jen odkazuje) |
| `01_EVIDENCE_DIGEST.md` §8 | historický snapshot | nemá se aktualizovat; jen banner |
| `01_EVIDENCE_DIGEST.md` §7 | historický | — |
| `AUDIT_REPORT_lichess-analyzer-mcp_v1/v2.md` | historické audity | — |

---

## 9. Testovací matice

Audit navrhuje 14 testů. Kanonická matice je níže; poslední tři audit neměl.

| Test | Očekávaný výsledek | Tier |
|---|---|---|
| PGN s 20 půltahy | White 10 rozhodnutí, Black 10 rozhodnutí | T3.1 — hotovo |
| Union White + Black plies | přesně všech 20 půltahů | T3.1 — hotovo |
| Intersection White a Black plies | prázdná množina | T3.1 — hotovo |
| `color=both`, username White | dva různé výstupy | T1 |
| `color=both`, username Black | dva různé výstupy | T1 |
| `color=both`, bez username | dva různé výstupy | T1 |
| Neznámý username + explicit Black | Black zůstává Black, nebo jasná chyba | T1 |
| Přímé MCP `color=both` | dva pohledy, nebo validní odmítnutí | T1 |
| Cache dual analysis → coaching | stejná policy / run identity, bez přepočtu | T3.0 — hotovo (`mode` + policy token) |
| LLM joint report | obsahuje tahy obou barev a reakce | T3 — neimplementováno (LLM není v runtime) |
| Pattern C | předchozí rozhodnutí téhož hráče, ne tah soupeře | T1 |
| Pattern J | královský ústup se nezamění za blokování figurou | T1 |
| Pattern S | král mohl sebrat šachující figuru a neudělal to | existuje |
| Evaluační timeline | jednotně White POV | T3.1/T3.2 — hotovo |
| **`n_units` se nezdvojnásobí** | dvě perspektivy = jedna jednotka | T3.1 — merge neduplikuje |
| **Merged timeline = zdrojové cache** | stejné eval hodnoty, deterministicky | T3.1 — hotovo |
| **`game_full` validace** | chybějící `mover_color` / nekonzistentní POV = error | T3.2 — hotovo |
| **Partial timeline** | chybějící barva/plies = `status="partial"` + pojmenovaná díra | T3.4 — hotovo |
| **Eval POV klíče** | `eval_before_mover_cp` = `eval_before`, oba mover POV | T2.1 |
| **`game_plies_total`** | 40 plies, 20 tahů hráče → 20 opponent; legacy cache = `null` | T2.2 |
| **Remíza bez barvy** | `COLOR_UNDETECTED`, nikdy `white` | T2.5 |
| **Prompt bez evidence** | obsahuje `insufficient_evidence` a `clock_data_unavailable` | T2.3 |
| **T label** | `tactical_shaped_move_error`, žádný motiv v názvu | T2.4 |
| **`cp_loss` rekonstrukce** | `cp_loss = max(0, best_eval_mover_cp - eval_after_mover_cp)`; legacy cache a cloud eval = `null` | D12 — hotovo (`test_cp_loss_provenance.py`) |

---

## 10. Pravidla proti driftu

1. **Jeden kanonický dokument na vrstvu:** discovery = metodologie; single-game kontrakt = calibration plan; audit rozhodnutí = tento dokument; CLI = `CLI_USAGE.md`. Ostatní dokumenty odkazují, nekopírují.
2. **Capability claim vyžaduje kód + test.** Dokud feature není v kódu a v testu, dokument ji označí `plánováno (Txx)`. Žádné „umí“, pokud neumí.
3. **Verze schémat jsou neměnné.** Nový artefakt = nová verze (`game_full` 1.0), nikdy přečíslování existující.
4. **Historické dokumenty dostanou banner.** Snapshot se nepřepisuje; jinak vzniká falešná aktuálnost.
5. **Roadmapa je na jednom místě pro jeden track.** Cross-game = metodologie §12; single-game = tento dokument §6. Ostatní dokumenty jen odkazují.
6. **Změna klasifikace = bump `DETECTOR_VERSION` + fixture.** Týká se T1.4 a každého nového detektoru.
7. **Změna plánu = nové rozhodnutí s ID.** Žádná tichá editace; historii rozhodnutí drží `změny_X` v dotčených dokumentech.

---

## 11. Rozhodnutí autora (2026-11-13)

| ID | Otázka | Rozhodnutí | Dopad |
|---|---|---|---|
| **D6a** | `color="both"` v MCP | **Odmítnout s `INVALID_COLOR`.** `both` zůstává jen v CLI jako dvě volání s explicitní barvou. Dva pohledy v jednom volání přijdou až s `game_full`. | T1.1 je odmítnutí, ne dual implementace; testovací matice „Přímé MCP `color=both`“ = validní odmítnutí |
| **D7a** | Název artefaktu | **`game_full` 1.0.** | T3.2 a všechny odkazy používají `game_full`; `game_timeline` se nepoužívá |
| **D10a** | Zdroj clock dat | **Jen PGN `%clk`.** Bez `%clk` je výstup `clock_data_unavailable`, nikdy odhad. | T2.3 nečte Lichess API clock pole; determinismus zůstává |
| **D12a** | Provenance `cp_loss` | **Publikovat anchor `best_eval_mover_cp`** (možnost A). Definice `cp_loss` se nemění. | detailed 1.2 dostane aditivní pole; compact 2.1 beze změny |

Tato rozhodnutí jsou závazná a nemění se bez nového ID (`D6b` atd.).

---

## 12. Rozhodnutí D13–D35 (historické integrace 2026-11-15) — KANON

Toto je **závazné znění** decision ID D13–D35. Podrobná motivace a naměřené podklady
jsou v `docs/01_EVIDENCE_DIGEST.md` §8 a v git historii před `[DOCS] W3`. Stav D36–D40
je v §14. Žádné rozhodnutí níže není nahrazováno EVIDENCE_DIGESTem — ten je pouze
evidence, ne autorita.

| ID | Rozhodnutí |
|---|---|
| **D13** | Tichý posun + `cp>200` + bez motivu → `why=quiet_blunder` (aditivní enum), žádný nový pattern; Q1 = „Desperate Gambit Mode". |
| **D14** | King escape v šachu → `why=check_escape`; J zůstává „blok, nikdy king move" (D11); kandidát na pattern až přes D4 gate. |
| **D15** | `game_impact` aditivně v detailed 1.2, s matovými stavy a `mate_after`; práh ±100 cp. |
| **D16** | P0-4/P0-5/P1-4 zamítnuty jako stale (compact 2.0); review sample nese `generated_by_commit` + `schema_v`. |
| **D17** | Report publikuje `segment` i `chess_phase`; `phase_stats` = `effective_phase`, nikoli deprecated. |
| **D18** | P1-1/2/3 jen dokumentace aliasů; jediná změna = jednotka `confidence` (0–1 vs 0–100). |
| **D19** | Full emituje `endgame.not_reached`. |
| **D20** | P1-6 sloučen do T-10 (jeden predikát C, jeden bump). |
| **D21** | Median ACPL při `max/median > 10` (report-only). |
| **D22** | `opening_deviation` odloženo do doby měřitelné definice. |
| **D23** | Parser `%clk` + `clock` per move podle D10a (T-16); do té doby `clock_data_unavailable`. **Dosud neimplementováno.** |
| **D24** | CLI barvy: `--color` > `--username` (detekce) > obě barvy v jednom JSON; `--color both` synonymum; `--format compact\|detailed\|both`; chyba = stderr + exit 1. D6a (MCP `both` = dvě volání) zůstává. |
| **D25** | Detailed 1.2 dostává `flagged_moves[].fen_before` + blok `game` (jména, ratingy, TC, datum, URL, zahájení, výsledek); anonym = `""`, neznámý rating = `null`. |
| **D26** | BUG-1/2 přijaty: detailed 1.2 `confidence` zpět 0–1 (= `strength`); schema 1.2 je autorita, ne `kb/schemas.py`. |
| **D27** | `report_persister` normalizuje `confidence` podle `kind`, ne podle velikosti čísla. |
| **D28** | BUG-5 přijat: `timings.llm_skipped` + `timings.llm_skip_reason`; deterministický fallback není pokus o providera. |
| **D29** | `game_impact`: 9 přechodů + mrtvá zóna ±100 cp + 3 matové; střed = `equal` (ne `drawing`); `mate_after` = `for`/`against`. |
| **D30** | BUG-3/4/6 odmítnuty: srovnatelný pár je `eval_before_mover_cp` vs `engine_lines[0]`; compact už nese `unclassified[]`; `eval_before` je záměrný alias 1.2. |
| **D31** | `mate_missed` + `mate_via` v detailed 1.2 i compact 2.2; pravidlo `engine_lines[0].mate_in > 0` a `|eval_after| < 9000`. |
| **D32** | `pv_played` + `pv_played_unavailable` (engine pokračování, ne soupeřova odpověď); `clusters[].plies`. |
| **D33** | `accuracy_warning` / `summary.acc_warning` = `contains_mate_level_outlier`; lineární accuracy se nepřepočítává. |
| **D34** | Deterministický report a prompt tisknou `game_impact` + `mate_missed`. |
| **D35** | Compact **2.2** publikován; `flags[].game_impact` povinné (nullable); 2.1 zůstává zmrazený. |

> **Poznámka k D13:** `quiet_blunder` platí až > 200 cp (`QUIET_BLUNDER_CP = 200` v kódu),
> nikoli „fen 100". **D23** zůstává otevřené (viz `docs/01_EVIDENCE_DIGEST.md` §11).
>
> **Stavový banner 2026-11-20 (nemění decide, jen jeho stav):** D23 byl
> implementován 2026-11-18 (`CHANGELOG [D23]`), export Lichess PGN byl opraven
> 2026-11-19 (`CHANGELOG [CLOCK-API]`, `clocks=True`). Původní věta výše je
> historické znění decide; aktuální stav drží `SESSION_HANDOFF` a `CHANGELOG`.
> Lichess parita `%clk` zůstává neověřena a je přiřazena k I3 v archivované
> aspirační roadmapě (`_ARCHIVE/`).

## Appendix — jak nálezy znovu ověřit

Bez závislosti na číslech řádků:

```powershell
# 1. jedna perspektiva
Select-String -Path src\lichess_analyzer_mcp\services\coaching_base.py -Pattern 'def collect_single_game|detect_player_color'
Select-String -Path src\lichess_analyzer_mcp\services\game_analyzer.py -Pattern 'player_side|board.turn == player_side'

# 2. barva v CLI
Select-String -Path scripts\coach.py -Pattern 'colors =|username=username'

# 3. validace a normalizace barvy
Select-String -Path src\lichess_analyzer_mcp\services\compact_serializer.py -Pattern '"color"'

# 4. cache policy
Select-String -Path src\lichess_analyzer_mcp\services\game_analyzer.py -Pattern 'def _policy_token|mode == "legacy"'

# 5. J predikát
Select-String -Path src\lichess_analyzer_mcp\services\pattern_detector.py -Pattern 'pattern_id="J"|"K" in m.move_san'

# 6. prompt
Select-String -Path src\lichess_analyzer_mcp\services\prompt_builder.py -Pattern 'MUSÍ být klasifikován|Time trouble'
```

---

## 14. Rozhodnutí D38–D40 (2026-11-17, compact 2.5 → 2.7)

§12 zůstává historickým záznamem rozhodnutí D31–D35 u compactu 2.2.
Následující rozhodnutí se vztahují k aktuálnímu kontraktu compact **2.7**
(detailed 1.2 zůstává beze změny).

| ID | Rozhodnutí | Dopad |
|---|---|---|
| **D38** | P0-3 zasahuje do zdroje `best_eval`, ne do vzorce: `engine_lines[0].eval_cp` se zarovná na D12 anchor; pokud je anchor == sehráno, `cp_loss = 0`. | Vzorec `cp = best_eval − eval_after` zůstává invariantem; starý BUG-3 (D30) je tak vyřešen bez změny aritmetiky. |
| **D39** | Nové pattern ID **U** (unseen-threat quiet blunder) a **V** (wrong check response), protože Q1/Q2 jsou obsazené (D13). `DETECTOR_VERSION = DBCL-20261117-dev`. | D4 podmínka splněna: měřitelná pravidla + testy + cross-game detektory. |
| **D40** | Compact verze jsou samostatné artefakty: 2.2 → 2.3 → 2.4 → 2.5 → 2.6 → 2.7. Aliasy `eval_before`/`eval_after` odstraněny v 2.5, ne-anchor `eval_before_mover_cp` v 2.6; 2.6 přidalo `bcp`/`nm`/`mit`, 2.7 `summary.src`/`alts`/`piece_reads`/`rank_unknown`. | Validator čte předchozí verzi backwards, nové payloady vždy validují proti nejnovějšímu souboru. Žádná tichá změna schématu. |

## 15. Rozhodnutí D41 (2026-11-18) — D1 default phase mode

**Podklad:** `scripts/measure_d1_phase_mode.py` → `data/runs/D1_phase_measurement_2026-11-18.json`.
Offline dual-run per-move detektorů nad 20 cache soubory `*_d14n150000.json`
(bez engine volání, Q4 experiment vypnutý): **162 měřených flagů**, z toho 81
má vyplněný `chess_phase`; celkem 87 vzorů v `ply_segment` vs 86 v `material`;
**1 pattern-set flip (0,62 %)** a **1 R-detector flip**.

Jediný rozdíl: `7l9g62Eo` ply 77 `Bxh2` — `segment=endgame` přidává R k B+T,
`material=middlegame` R odebírá. Ply 77 ze ~128 je v koncovce, ale materiál
ještě koncovku nedělá; oba výklady jsou obhajitelné.

| ID | Rozhodnutí | Dopad |
|---|---|---|
| **D41** | **Výchozí `phase_method` zůstává `ply_segment`.** `material` (`chess_phase`) zůstává dostupný opt-in přes pole `phase_method`; nemění se žádné schéma ani `DETECTOR_VERSION`. | Změna režimu by zasáhla 0,62 % flagů a v jediném případě by odebrala R právě u instruktivního kolapsu. Cena migrace (cache, testy, narativ) převyšuje přínos. Decision earned from measurement, ne z názoru. |
| **D41a** | Měření je reproducibility artefakt v gitignored `data/runs`; pokud se změní detektor R nebo prahy, je nutné jej spustit znovu. | Zabraňuje „zastaralému decisionu" bez důkazu. |

Souhrn aktuálního stavu a předávací artifact: `docs/SESSION_HANDOFF_2026-12-27.md`.

---

## 16. Rozhodnutí D42-D45 (2026-11-20) - kalibrační vlákno

Podklady: archivovaná aspirační roadmapa (`_ARCHIVE/`) §1-§2 (Lichess Tutor + Insights UI,
přímá interakce s nástrojem) a komparace s §6, `PATTERN_DISCOVERY` §12,
`SESSION_HANDOFF` §5, `EVIDENCE_DIGEST` §11. Žádné z rozhodnutí níže nemění
runtime, schémata, detektor ani admitční gate.

| ID | Rozhodnutí | Dopad |
|---|---|---|
| **D42** | Přijímáme *epistemickou formu* Tutor/Insights (metrika + N + dimenze + práh + drill-down) jako report-only vrstvu nad deterministickým cache. Sociální a kohortní vrstva (peers, ELO, `performance`, `ratingDiff`, teacher, multi-user) zůstává mimo rozsah. | Záměry I1, I4, I5, I9. Žádná nová verze schématu, žádný nový MCP tool, žádné nové pattern ID. |
| **D43** | `escape_rate` (Lichess `luck`) je **hypotéza a metrika**, ne nový pattern. Platí pro ni D4 gate a validace na >=3 hrách; bez signálu se záměr dropne. T3.3 `interaction` events zůstávají pozastaveny - I2 je odvozená veličina z `win_prob`, ne nový detektor. | Záměr I2. `DETECTOR_VERSION` se nemění, dokud nebude prokázán pattern. |
| **D44** | A2 (rolling self-baseline) **nahrazuje, neobnovuje** ELO ETL. Referencí je vlastní historie her bez identity a bez ratingu; ELO zůstává v DEFER, protože nemá ground truth. | Záměr A2. Nesmí vzniknout rating-derived pole v kompaktu ani v reportu. |
| **D45** | A3 (SRS labely) a A4 (single-game drill) jsou odděleny od cross-game P5 (lesson compiler + A/B měřený outcome). P5 zůstává ve svém tracku s jednotkou `event`; A4 pracuje s jednotkou `game` a nesmí fabrikovat obtížnost úlohy. | Záměry A3/A4. Zabraňuje dvěma pravdám o "tréninkovém loopu". |

Aktuální plán, pořadí a gates jsou v `docs/ROADMAP_AGENT_LIVE.md` (roadmapa pro agenty;
lidský přehled `docs/ROADMAP_HUMAN_CZ.md`); current state v `docs/SESSION_HANDOFF_2026-12-27.md`.

### 16.1 Rozhodnutí D46 (2026-11-20) - uzavření Q4 experimentu (I7)

**Podklad:** `scripts/measure_q4_experiment.py` ->
`data/runs/Q4_experiment_measurement_2026-11-20.json` (gitignored).
99 d14 cache her, 709 flagovaných tahů, vše s naměřeným best.

| Metrika | Hodnota | Gate |
|---|---|---|
| Q4 hits | 118 (16,64 % flagovaných tahů) | N >= 30 **splněno** |
| Hry s Q4 | 58 / 99 | >= 10 her **splněno** |
| Forcing best | 206 / 709 | kontext, ne lift |
| Lift >= 1,4 | **nevyhodnotitelné** - žádné labelované výsledky ani kontrolní kohorta | nesplněno |
| FP strop | **nevyhodnotitelné** - žádná FP ground truth | nesplněno |

| ID | Rozhodnutí | Dopad |
|---|---|---|
| **D46** | Q4 zůstává **experimentem za flagem** (`LICHESS_EXPERIMENTAL_Q4`, výchozí OFF). Gates N a počet her jsou splněny, ale D4 gate **není uzavřen**, protože lift a FP nejsou měřitelné z dostupné cache. Žádný nový pattern ID, žádný bump `DETECTOR_VERSION`, žádná změna schémat. | I7 uzavřeno jako *rozhodnutí o nepromocí*; kandidát lze znovu otevřít jen s labelovaným datasetem nebo kontrolní kohortou. |

Poznámka k opravě staršího tvrzení: dřívější handoff uváděl, že většina engine best tahů v Q4 případech je tichá. Měření na 99 hrách ukazuje forcing best u 206/709 flagů a Q4 u 118 z nich - kandidát je častý, ale to samo o sobě neprokazuje koučovací hodnotu (D4).

---

## 16.2 Rozhodnutí D47-D48 (2026-11-24) - opravy ověřené přes MCP z Lichess API

Podklad: přímé MCP volání `lichess_coaching_single_game` na čerstvých hrách
z Lichess API (`uW5CuaDB`, `3YWAd2qx`, `ge1GLmKx`, `oUPIGHGW`) a na hře
`mGb6sf1L` (stale cache). GT podklad: GT-074/P58, GT-049/P34.

| ID | Rozhodnutí | Dopad |
|---|---|---|
| **D47** | `momentum_moves` s `mate_missed>0` jsou **issue** („Missed mate swings"), ne `strength`. Pouze čisté `winning_to_winning` swingy bez missed mate zůstávají pozitivní. | Report-only změna v `insight_cards.py`; žádný schema/detector bump. Zabraňuje tomu, aby compact report prezentoval promarněné maty jako sílu hráče. |
| **D48** | Report deterministicky zveřejňuje `Best/engine rozpor: N flagů`, když `best_move_san != engine_lines[0].san`. Kontradikce vzniká ze dvou nezávislých prohledávání (D12 anchor vs multipv BFS) a u staré cache bez P0-3 alignmentu. | Nové pole promptu `anchor_divergence_count`, report-only věta. Nezměnil se kontrakt; fresh API hry mají rozpor 0 a věta se netiskne. |

Ověření: `mGb6sf1L` white divergence=2 → poznámka přítomna; black compact nyní
`Issue: Missed mate swings 3 moves (n=13)`; čerstvé hry divergence=0, žádná
poznámka, alignment P0-3 funguje. `llm.status` `degraded -> failed` je záměrná
komprese (`compact_serializer.py:494`), ne bug; top-level `username:""` zůstává
kanonicky defer.

## 16.3 Rozhodnutí D49-D51 (2026-12-04) - browser add-on a UX analýza

Podklad: archivovaný plán prohlížečového rozšíření (`_ARCHIVE/`) §5.1/§12/§13.2-13.3, kalibrace 24 souborů /
26 bloků v `C:\Users\PC\Downloads\chess\` a GT-072/P57, GT-106/P97, GT-074/P58.
D49 byl dříve návrh v archivovaném plánu prohlížečového rozšíření (§12); fáze 0-2 jsou hotové,
proto se registruje.

| ID | Rozhodnutí | Dopad |
|---|---|---|
| **D49** | Browser add-on je kanonická cesta zachycení **anonymních** her. Bridge je výhradně localhost s tokenem a Origin allowlistem; ID se stageuje při načtení hry. Add-on je rozhraní: nemění `compact 2.9`, `detailed 1.2`, cross-game 1.4 ani `game_full 1.0`, detektor ani prompt. | Registrace dřívějšího návrhu. Fáze 0-2 hotovo (§13 archivovaného plánu prohlížečového rozšíření v `_ARCHIVE/`); Dockerfile/Python frontend zůstává v DROP. |
| **D50** | Analytické nástroje extensionu jsou **report-only projekce**. Každá metrika v UI nese `n`, rozlišuje `ts` (čas analýzy) od `game.date` a White POV od POV hráče; `speed` je hrubý koš z `tc`, ne měření time-troublingu. Nesmí se publikovat `precision`, `behavioral_confidence` ani rating/peer/ ELO odvozeniny. | Žádný schema/detector bump; nové pole jen v odvozené `result.card` nebo v `chrome.storage.local`. `A1/A2/A5` zůstávají aspiration track. |
| **D51** | ACPL napříč hrami je srovnatelný **jen po K0 filtru**: shodný `summary.src`, depth, hash/engine timeouts a `detector_version`. Chybí-li provenance nebo se liší, UI napíše „ne porovnatelné" a neřadí/trenduje. Hry s `acc_warning = contains_mate_level_outlier` se zobrazují zvlášť. | Doplněk D50: GT-072 (d12 vs d14 = 171 cp), GT-106 (0 ACPL po hash degradaci), GT-074 (stale cache bez verze). Prakticky: `card` měl nést `engine_policy`/`depth`/`detector_version`; dokud ne, ACPL karta je orientační. |

**Změny 2026-12-04:** D49 registrace, D50 hranice UX analýzy, D51 K0 gate.
Žádné z rozhodnutí nemění runtime kontrakt, schéma ani detektor.

## 16.4 Rozhodnutí D52-D53 (2026-12-05) - SQLite a studijní pattern vektor

Podklad: průzkum `outprep` (šachové monorepo v `_github/outprep`), E-track
v archivované aspirační roadmapě (`_ARCHIVE/`) §3.1 a odpovědi autora na decision-gated dotazy
(bridge-side DB, analytika + pattern výskyty, statický replay desky).

| ID | Rozhodnutí | Dopad |
|---|---|---|
| **D52** | Analytická SQLite databáze běží **v bridge** (`data/analytics.db`, gitignored). Obsahuje výhradně odvozené projekce z existujících reportů: game meta/metriky, flag counts a výskyty patternů. Každý řádek nese engine politiku a `detector_version` (D51); DB je rebuildovatelná z `data/reports/` a `data/game_cache/`. Extension ji čte jen přes lokální bridge s tokenem; žádné tajemství, žádný remote kód. | Nové bridge endpointy, **žádná změna** compact/detailed/cross-game/`game_full`. `chrome.storage.local` zůstává rychlá UX vrstva (200 her), DB je dlouhodobá analytická vrstva. Destruktivní operace s DB jen po echo-back (AGENTS §2.4). |
| **D53** | Studijní pattern vektor = výskyty **již detekovaných** `compact.patterns[].id` (T/U/B/C/V/R/J) s počty, `detector_version` a zdrojovou hrou. Není to nový detektor — D4 gate zůstává nedotčen. Záznamy s `patterns_meta.scope = single_game` / `cross_game_suppressed = true` se nesmí prezentovat jako cross-game objevené patterny. | Report-only studijní dotazy nad DB; žádné nové pattern ID, žádný `DETECTOR_VERSION` bump. Min. `n` u každého výskytu; `precision` zůstává `not_calibrated`. |

**Změny 2026-12-05:** D52 (bridge-side SQLite), D53 (studijní pattern vektor).
Obě rozhodnutí jsou v souladu s D49-D51 a zachovávají deterministickou vrstvu.

## 16.5 Rozhodnutí D54 (2026-12-23) — JSON-first archiv narativních experimentů

Podklad: otevřené položky P6/P9/P10 v archivovaném plánu LLM narativy (`_ARCHIVE/`),
odložený store bez čtenáře (roadmapa §2, A5), stávající gold submissions /
evaluation report / review pack a zjištěný rozsah resume identity v
`scripts/prepare_gold_narratives.py`.

| ID | Rozhodnutí | Dopad |
|---|---|---|
| **D54** | Další narativní bakeoff nejprve použije **oddělené, verzované JSON artefakty** nad existující gold sadou (16 partií). Identita běhu musí zahrnout hash datasetu/fact packu, verzi a hash promptu, hloubku pipeline (`compact`/`deep`), draft/editor provider a model, generovací parametry, validátor a commit runneru. Resume smí převzít výstup **pouze při shodě celé identity**; jeden běh nikdy nepřevezme výsledek jiné konfigurace. | Před maticí modelů opravit run identity/resume v harnessu (P10) a zachovat minimální sanitizovaná metadata po stage/provider attempt (P32). Hotový běh je neměnný artefakt; další konfigurace = nový soubor. Hodnocení člověkem zůstává priorita; LLM judge je doplněk s verzí zaznamenanou. **Bez nového SQLite schématu**, bez bridge endpointu, bez změny runtime kontraktu a bez změny produkčního defaultu (`base-v2 + compact`). Archivní SQLite sidecar lze znovu posoudit až po definici čtenáře/query kontraktu (stejná logika jako A5) a po doložení, že JSON přestává stačit. Produkční `analytics.db` (D52/D53) zůstává oddělená. |

**Změny 2026-12-23:** D54 je plánovací rozhodnutí; neznamená implementaci ani
změnu produkčního chování. Pořadí práce viz `docs/ROADMAP_AGENT_LIVE.md` (roadmapa pro agenty).

## 16.6 Rozhodnutí D55-D59 (2026-12-25) — deep režim, single-user historie, hranice handoffů

Podklad: externí Gemini handoffy v1/v2 jsou poradní, ne autoritativní; repozitář
a jeho měření jsou jediný zdroj pravdy. `scripts/analytics_db.py` je projekce
perspektivy jednoho lokálního hráče proti poolu soupeřů; Lichess anonymní režim
username neposkytuje a žádný identity sloupec se nedoplňuje. Měření `key_good_moves`
na 1298 cache souborech (126 souborů/160 řádků, všechny `best`, 0 s PV) ukázalo
marginální přínos.

| ID | Rozhodnutí | Dopad |
|---|---|---|
| **D55** | Externí handoffy (Gemini) jsou **poradní vstupy**; každý předpoklad se ověřuje proti reálnému repu a datům. Rozhodnutí vzniká v tomto repo kanonu, ne v cizím JSON návrhu. | Žádné slepé přejímání schémat, ETL ani promptů z handoffu. |
| **D56** | `key_good_moves` se **neimplementuje** (marginální měřený přínos, chybí PV u neflagovaných tahů). Compact zůstává **3.0 aditivní**; žádné přejmenování `san`/`best_san`/`impact`/`clock_s`, žádné mazání raw ACPL, `confidence_dims`, `patterns_meta`, `fen_before`, `pv_played`, `bcp`. | Žádný schema 3.1; `quality` + čisté fáze kryjí pozitivní profil. Per-flag capped hodnoty jen interně v deep, ne v compactu. |
| **D57** | Historie je **implicitní single-user historie** lokálního hráče (perspektiva řádků `analytics.db`), bez username a bez multi-user modelu. Aktuální hra se vylučuje, počítá se `DISTINCT game_id`, stejná verze detektoru, minimum N=3 předchozí hry; legacy hry uložené ve dvou barvách jsou ambiguous a do historie se nepočítají. | `player_history()` je read-only; žádná migrace username. Nález 19 dual-perspective her v lokální DB je datová hygiena, ne nový identitní model. |
| **D58** | `recommend_deep` je deterministické **aditivní doporučení** z aktuální partie + vlastní historie; není v compact 3.0 (závisí na měnící se DB), ale v bridge endpointu. UI zobrazí důvody, drží `compact/deep` volbu na uživateli a historii lze vypnout (výchozí zapnuto). LLM se nikdy nespustí automaticky. | `services/deep_recommendation.py`, bridge 0.5.0, extension 0.5.0; herní pravidla `moves_analyzed>=20`, `max(wp_loss)>=0.18`, `decisive`/`momentum` s missed mate; historie jen hypotéza. |
| **D59** | Nový deep režim je **opt-in rozšíření interního `narrative_fact_vector`** (PV horizont, poziční snapshot, vlastní historie) + claims audit v pipeline; LLM dál dostává jen renderovaný fact pack, ne raw JSON. Žádný nový veřejný `deep_fact_pack` kontrakt; deep fact verze vstupuje do cache identity. | Compact default `base-v2 + compact` beze změny; deep zůstává experimental/opt-in do gold gate. Plný tactical motif tagger je samostatný gated research, ne součást v1. |

**Změny 2026-12-25:** D55-D59 registrují rozhodnutí z analýzy handoffu v2;
P1/P2 (historie + `recommend_deep` + UI) jsou implementované commitem
`328bba2`; P3-P5 (deep facts, claims audit/editor bakeoff, evaluace) jsou
naplánované v archivované aspirační roadmapě (`_ARCHIVE/`); aktuální pořadí a stav drží `docs/ROADMAP_AGENT_LIVE.md`.

## 16.7 Rozhodnutí D60-D63 (2026-12-25) — audit handoffu v3 (gambit KB, comeback, board_phase, deep PV probe)

Handoff v3 je poradní; ověřen proti lokálním reportům `iSxFtWzS`, `MnCDwxUK`,
`5yLwkQat`. Zamítnuté části: compact v3.1 (mazání `fen_before`,
`patterns_meta.detector_version`, `confidence_dims`), `key_good_moves`, nový
veřejný `deep_fact_pack 1.0` a `deep_etl_enricher.py` (duplikace); D41
(`ply_segment` default, `summary.phases` podle `phase_method`), D56 (aditivní
3.0) a D59 (interní deep vektor) zůstávají. `fen_before` v compactu je
dokumentované pole pro `cp > 100`; `summary.phases` odlišný od
`board_phase_stats` je důsledek D41, ne bug.

| ID | Rozhodnutí | Dopad / hranice |
|---|---|---|
| **D60** | `board_phase` endgame pravidlo: kromě `value <= 6/24` je endgame jen když `queens == 0 AND value <= 10/24` (~26 standardních bodů); queenless middlegame s materiálem zůstává `middlegame`. | `services/board_facts.py`, `COMPACT_JSON_FOR_LLM.md`, `tests/test_board_phase.py`; `MnCDwxUK`: 30 endgame tahů → 0 (opening 10, middlegame 24). `phase_method`/`summary.phases` (D41) beze změny. |
| **D61** | Gambit Repertoire KB 1.0 (`config/gambit_repertoire.json`, `services/gambit_matcher.py`): přesná UCI prefix shoda na straně hráče + konzervativní ECO fallback do 6 půltahů. Matched `gambit_ply` je book: vyřadí se z aktivních flagů, ACPL/accuracy/quality/patterns a dostane `game.repertoire_match` (compact lean) / `repertoire_match` + `repertoire_book_moves` (detailed audit). LLM fact pack nese strategickou myšlenku, klíčová pole a past jako kontext. | Additivní v compact 3.0 (schema+validator); bez KB (PGN chybí) beze změny. `5yLwkQat`: 2. f4 inaccuracy pryč, opening ACPL 19.3 → 9.7, celkové ACPL 21.0, accuracy 96.8 %. |
| **D62** | `comeback_turning_points` (aditivní compact 3.0 + detailed + narrative vector): jen když primární blunder (`classification=blunder`, wp_before >= 0.60, wp_after <= 0.40) otočí stav a výsledek (win/draw) odporuje post-blunder stavu (wp_after <= 0.40); top 1-2 kladné skoky hráčovy win probability po blunderu (vlastní tah nebo derived opponent error), práh >= 10 p.b. | `services/comeback.py`; `iSxFtWzS`: 36... Ng6 (+34.8 p.b., 62.5 → 97.3 %) a 34... Ne5 (+15.6, 45.7 → 61.3 %) po 25. Bxd6. Bez dalšího engine callu. |
| **D63** | Deep-only `pv_played` probe: při `narrative_depth=deep` + LLM + recover (a v2) se pro mistake/blunder s `played_rank` mimo top-3 MultiPV udělá až 3 Stockfish sondy pozice po zahrání (8 s timeout, max 5 půltahů PV); výsledek je v paměti (`pv_played_basis=after_move_probe`), nepersistuje se do cache ani do compactu; bez sondy zůstává `rank_not_in_engine_lines`. | `services/pv_recovery.py::recover_missing_played_pv`, `deep_facts.pv_horizon(..., basis)`, vektor/renderer značí „zdroj: sonda pozice po tahu“. Compact beze změny. |

## 16.8 Rozhodnutí D64 (2026-12-25) — kalibrovaná přesnost místo lineárního skóre

Audit `mzIxzQ0q` (0-1, 7 chybových tahů, 1 decisive, middlegame ACPL 49,5) ukázal, že
`internal_cp_linear` dával 94,5 % a byl přitom dominantní metrikou v kartě/Toastu.
D64: publishovaná `accuracy`/`acc` je **`lichess_winprob_exp`** – Lichess Win%
logistic `100/(1+exp(-0.00368208*clamp(cp,±1000)))`, per-move
`103.1668100711649*exp(-0.04354415386753951*winDiff) - 3.166924740191411 + 1`
(clamp 0–100), game `(volatility-weighted mean + harmonic mean)/2`
(`services/accuracy.py`, `lila AccuracyPercent.scala` 2026-12-25). `mzIxzQ0q`: 94,5 → **87,5 %**;
staré `internal_cp_linear` hodnoty jsou legacy (čitelné, ale mimo nové výstupy; `from_dict` je
přepočítá z cached evalů bez engine callu). Protože i kalibrovaná přesnost zůstává
průměrem přes tahy a nesmí být jediným verdiktem: UI karta staví jako primární **kvalitu tahů**
`(best+good)/total` (zde 70,8 %) a přesnost dává do meta řádku s tooltipem metody;
deterministický report přidá „Kvalitní tahy hráče“ a při `decisive` flagu bez cp-blunderu
nehlásí „Žádný blunder“/„Bez blunderů“ jako strengths, ale uvede rozhodující chybu.
Bridge/extension 0.8.0.

## 16.9 Rozhodnutí D65 (2026-12-25) — taktické motivy: verzovaná KB + Tier-A predikáty

Cílený výzkum: taxonomie Lichess (`lila/translation/source/puzzleTheme.xml`; theme mixuje
motivy, maty, fázi a původ, proto vlastní ID + rodiny + aliasy), Rematch EXP-0007 (fork
precision 0.98/recall 0.72, discovered attack 0.99/0.86, skewer 0.81, back-rank 0.61,
hanging piece 0.57; pin/deflection skryté jako nespolehlivé) a chess-review ADR 0001
(motiv jen s PV a SEE; falešné piny/objevené útoky na pěšce). Kód lila (AGPL) se
nepřebírá; použity jen definice a pravidla. Shoda: motiv je **popis geometrie a
materiálového důsledku v pozici**, ne hodnocení kvality tahu; kvalitu dál nesou
`classification` a `cp_loss`. Smíchání s `motif_type` by změnilo chování patternů T/U/V,
proto zůstává `motif_type`/`is_tactical_motif` beze změny a motivy žijí v novém namespace
`tactical_motifs`.

**Oddělení vrstev.** `config/tactical_motifs.json` = jen metadata (schema
`tactical_motifs`, `kb_version` 1.0, `decision` D65, rodiny, tier, aliasy, `predicate_id`,
`witness_required`); spustitelná pravidla nejsou v JSON. `services/tactical_motifs.py`
obsahuje čisté deterministické predikáty nad `chess.Board` (žádný engine/síť/LLM),
validátor KB (`TacticalMotifKBError`, `validate_kb`, `load_kb` s lru_cache), SEE a
`tactical_motifs_for_move(move)`. Tier A je implementovaný; Tier B (`deflection`,
`attraction`, `clearance`, `interference`, `removing_defender`, `zwischenzug`) a Tier C
(`sacrifice`, `zugzwang`, `trapped_piece`, `quiet_move`, `exposed_king`) jsou v KB jen
jako `status=planned` bez `predicate_id`. Žádné nové pattern ID se nezavádí (D4 gate na
cross-game patterny se tím nespouští; `pattern_detector` beze změny).

| ID | Tier | Rodina | Pravidlo | Podmínka (shrnutí) |
|---|---|---|---|---|
| `fork` | A | `double_attack` | `fork_v1` | Figurka (ne král) po tahu napadá ≥2 cíle hodnoty ≥3 nebo krále (šach; `kind=check`). Cíl je hrozba, jen když braní dává SEE > 0. Po **každé** právní odpovědi soupeře musí zbýt ≥1 vyhrávající hrozba; braní vidličkující figurky se soupeřovým SEE ≥ 0 fork ruší, SEE < 0 se ignoruje. Žádná odpověď (mat) = žádný fork. |
| `pin` | A | `line` | `pin_v1` | Tah vytvoří linii slideru přes soupeřovu přední figuru (ne krále) k cíli: absolutní k back králi, nebo relativní k hodnotě ≥3 a vyšší než přední figura. Přední figura musí být materiálně napadena (SEE > 0). Žádná odpověď nesmí vzít slider s SEE ≥ 0; každý tah přední figury musí stále ztrácet materiál. Žádné právní odpovědi = žádný pin. |
| `skewer` | A | `line` | `skewer_v1` | Stejná linie jako pin, ale přední figura má vyšší hodnotu než zadní (zadní ≥3); `subtype=value`. Přední figura musí být napadena (SEE > 0), slider nevolně bratelný a každý tah přední figury musí ztratit materiál. Král v popředí se v R1 nehlásí (nemodelují se jeho obrany zadní figury). |
| `discovered_attack` | A | `discovery` | `discovered_attack_v1` | Tah uvolní linii vlastního slideru na soupeřovu figuru (ne krále) hodnoty ≥3; braní cíle má SEE > 0. Hrozba je threat-based (nutně neodvratitelná), `moved.from` musí ležet na linii. |
| `discovered_check` | A | `discovery` | `discovered_check_v1` | Tah uvolní linii vlastního slideru na soupeřova krále; šach může být i od pohybující se figury (řeší `double_check`). |
| `double_check` | A | `discovery` | `double_check_v1` | Po tahu dávají šach alespoň dvě figury současně; `checkers` a `moved_is_checker`. |
| `hanging_piece` | A | `hanging` | `hanging_piece_v1` | Po tahu je nově (proti pozici před tahem) napadena soupeřova figura (ne král, ne pěšec) hodnoty ≥3 s kladným SEE braním; threat-based, `defenders` je geometrický počet obránců. |
| `back_rank_mate` | A | `mate` | `back_rank_mate_v1` | Jen terminální mat (`is_checkmate()`); poražený král na vlastní základní řadě (bílý rank 1, černý rank 8) a všechny jeho sousední pole mimo základní řadu jsou obsazena vlastními figurami. |

**Witness a role.** Každý zásah nese `{"motif", "role", "family", "rule_id",
"kb_version": "1.0", "tier": "A", "basis", "witness"}`. `witness` obsahuje figury/pole,
hodnoty a SEE (u linií `slider`, `front`, `back`, `subtype`, `threat`, `checked_replies`;
u forku `attacker`, `targets`, `check`; u objevů `slider`, `target`, `moved` + `see`
u discovered_attack). Role se počítají při čtení z cache, bez nového engine callu:
`executed` = odehraný tah vytvoří motiv (`basis=played_move`); `missed` = engine
`best_move_uci` vytvoří motiv, který odehraný tah nevytvořil (`basis=best_move_uci`);
`allowed` = odpověď soupeře z engine linie po odehraném tahu vytvoří motiv
(`basis=engine_line_reply`; je to linie enginu, **nikdy** tvrzení o skutečné odpovědi
soupeře; `pv_played` se tak nepoužívá). Chybějící důkaz je explicitní
`unavailable` důvod (`no_valid_fen`, `illegal_or_missing_move`, `no_best_move`,
`played_is_best`, `illegal_best_move`, `no_engine_lines`, `no_engine_line_for_played`,
`no_reply_in_line`, `reply_unparseable`), ne tichý výpadek.

**SEE a limity.** Swap-list rekurze `SEE = values[0] − f(1)`,
`f(i) = max(0, values[i] − f(i+1))`; útočníci se berou od nejslabšího, x-ray přes
uvolněná pole se počítá. Pinned obránce se vyloučí, pokud cíl neleží na jeho pin paprsku
(`pin_mask` v python-chess je jen absolutní pin); král nesmí brát na bráněné pole (jeho
vlastní origin se uvolní). Cenový práh je 3 (B/N/R/Q; král jen jako šach). Zjednodušení
R1: žádné promoce uvnitř výměny, žádné dynamické změny pinů mezi braními, en passant je
aproximován hodnotou pěšce 1 a cílovým polem `to_square`; SEE je jen materiálový důkaz,
ne tvrzení o nejlepším tahu. Ohrožené (threat-based) motivy `discovered_attack` a
`hanging_piece` jsou záměrně slabší než vynucené `fork`/`pin`/`skewer`; `hanging_piece`
zahrnuje i nedostatečně bráněné figury (SEE > 0), což je v datech nejčastější a
nejhlučnější rodina.

**Měření 2026-12-25 (orientační, ne gate).** Gold fixture
`tests/fixtures/tactical_motifs_gold.json`: 35 záznamů (17 positive / 18 negative, všech
8 motivů má obojí), agentem kurátorované, non-blind (fixture byla laděna proti pravidlům;
gold testy 100 % shoda). Výsledek: TP 17, FP 0, FN 0, TN 18; precision = recall = 1.0,
overall Wilson 95 % CI [0.8157, 1.0], FPR na negativech 0.0; per-motif 2–3 positives,
proto jen orientační a pod navrženým gate ≥30 positives/motiv. Cache snapshot: 1 363
souborů, 1 078 game-color analýz, 29 900 analyzovaných tahů, 8 240 flagovaných
(inaccuracy 5 319, mistake 1 701, blunder 1 220; best 17 760, good 3 900; proti seedu
handoffu +4 soubory / +107 tahů). Počty zásahů (executed / missed / allowed; executed
na flagovaných): fork 169/83/21 (17), pin 364/220/33 (103), skewer 15/20/1 (3),
discovered_attack 323/164/22 (115), discovered_check 79/10/12 (17), double_check
17/1/1 (3), hanging_piece 6 150/2 529/560 (1 812), back_rank_mate 5/5/2 (0). Tahy aspoň
s jedním executed 6 083, missed 2 720, allowed 558; flagované s executed 1 792, missed
1 568, allowed 558. `unavailable`: missed `played_is_best` 12 260; allowed `no_engine_lines`
22 437, `no_engine_line_for_played` 5 459, `no_reply_in_line` 29 (allowed je omezené
cached PV liniemi, ne skutečnou hrou). Engine best-move controls: 29 900 právních
best move, 6 410 (21,44 %) jich vytvoří aspoň jeden motiv (fork 217, pin 404, skewer 30,
discovered_attack 357, discovered_check 79, double_check 14, hanging_piece 6 431,
back_rank_mate 10); best move není negativní label (motiv v best tahu je legitimní),
takže to je prevalence, ne FP rate. Manuální audit deterministického vzorku (seed 65,
2 zásahy na motiv ve skupině; 16 played executed + 16 best-move = 32): 32/32
definition-consistent, 0 jasných FP; slabé/low-value relativní piny pěšce [19]/[20],
bráněné „hanging“ figury [14]/[29] jsou v souladu s definicí SEE > 0. Vzorek je
stratifikovaný, nikoli náhodný; kdyby byl náhodný, Wilson 95 % dolní mez 32/32 ≈ 0.893.
Výstupy jsou v gitignored `data/tactical_motifs_eval_2026-12-25.json`,
`data/tactical_motifs_audit_2026-12-25.txt` a `data/tactical_motifs_audit_review_2026-12-25.md`;
skript `scripts/tactical_motifs_eval.py` je bez engine callů a bez sítě.

**Integrace a kontrakt.** `tools/coaching_single_game.py::_flagged_moves` přidává do
detailed flagu `"tactical_motifs": tactical_motifs_for_move(m)` (aditivní klíč
`flagged_moves[].tactical_motifs`, jen detailed/deep; compact serializer čte explicitní
klíče, takže compact 3.0 je beze změny a `motif` zůstává `motif_type`).
`schemas/single_game_v1.2.json` dostal volitelnou vlastnost `tactical_motifs` (flagged
item nemá `additionalProperties: false`). `MOTIF_CS` ani `narrative_vector.py` se v R1
nemění: `discovered_check_capture` (152 flagovaných tahů v cache) a `promotion` (6) dál
nemají český label a přidání labelů by změnilo fact vektor
(`narrative_vector.py` 892–912, 1179–1190) a `repeated_motif` hypotézy, což vyžaduje
rozhodnutí o `NARRATIVE_FACT_PACK_VERSION` (2.9). Implementace: `config/tactical_motifs.json`,
`src/lichess_analyzer_mcp/services/tactical_motifs.py`,
`src/lichess_analyzer_mcp/tools/coaching_single_game.py`,
`schemas/single_game_v1.2.json`; testy `tests/test_tactical_motifs.py` (24) a
`tests/test_tactical_motifs_gold.py` (37) = 61 nových testů; plná sada 972 passed /
18 deselected; ruff PASS; mypy PASS (88 souborů); docs budget PASS; bridge-version PASS
(bridge/extension beze změny, 0.8.0).

**Otevřená rozhodnutí pro uživatele (R1 záměrně neuzavírá):**
- Czech labely v `MOTIF_CS` pro `discovered_check_capture` a `promotion` + verzování
  fact packu (`NARRATIVE_FACT_PACK_VERSION` 2.9) — změnilo by to narrative vektor.
- Přesný práh pro zobrazování labelů: návrh manual gold ≥30 positives/motiv + čisté
  negatives, precision CI a FP ceiling na controls (proposal precision ≥0.90 + limit
  FP; kalibrovat po pilotu).
- Zda R2/R3 smí přidat aditivní pole do compactu, nebo zůstat jen detailed/deep.
- R2 (narrative vector/raport z KB faktů), R3 (cross-game míry missed/allowed se
  jmenovateli, SRS tagy), R4 (Tier B/C a mate/endgame patterns) — každý jen po
  samostatném gate a rozhodnutí.

## 16.10 Rozhodnutí D66 (2026-12-26) — oprava narativní pipeline po auditu Gemini

Audit generace LLM narace (Gemini, 3 hry `QIhFaptE`, `1L5q27yW`, `kCOR9miT`)
byl ověřen proti lokálním artefaktům: JSON `single_game_*_20261226_*.json` jsou
`llm_disabled` cache s deterministickým fallbackem; skutečné LLM texty jsou
`Downloads/chess/LLM-analytics/*_{compact,deep}_deepseek-v4.1-flash.md`.
Korpus potvrdil strukturální vadu: deep texty (2420–3061 znaků) obsahují 13×
materiálovou frázi o horizontu, 12× „bez matu i šachu“, 9× „otevřený soubor“,
4× „polootevřený soubor“ a ve všech třech `zapiš/poznamenej/po hře spočítej`.
Fakt pack pro kCOR9miT deep má 4341 znaků a neobsahuje žádný D65 taktický motiv;
místo něj nesl staré `motif_type` jako „Opakovaný motiv chyb: braní (3×)“.
Příčinou není model, ale renderer + prompt + chybějící fakta.

**D66 změny:**
- **D65 KB 1.1:** `hanging_piece_v2` a `discovered_attack_v2` nově vyžadují, aby
  soupeř na tahu nemohl útočníka okamžitě vzít s SEE ≥ 0. Potvrzený false positive
  M5CINItO 13…Nxf2 (`Kxf2` je legální, SEE bílého +3) je opraven; `config/tactical_motifs.json`
  a gold fixture aktualizovány (starý objevený útok na nedefendovaného střelce je
  negativní; přidán pozitivní s bráněným střelcem a M5 negativum).
- **Fact vector 0.3 / fact pack 3.0:** `phases_capped` se ukládá jako samostatný
  fakt `phase_profile.<fáze>.acpl_capped`; render použije capped ACPL jen když se
  liší od raw (kCOR9miT: koncovka 114.0 místo 1399.4, raw zůstává v auditním
  vektoru). Přidány `tactical_motifs` fakta (role `executed`/`missed`/`allowed`,
  české věty s figurou, polem a cílem; `missed` je „Správné pokračování … by
  vytvořilo…“, `allowed` jen „V engine variantě…“). Staré `motif_type` se už
  nepresentuje jako motiv; `error_profile.repeated_motif` se nerenderuje. Opraveny
  české termíny (`otevřený/polootevřený sloupec`, `volný pěšec`, `zdvojené pěšce`,
  `král v centru`) a `king_in_center` je oddělen od pěšcové struktury. „bez matu
  i šachu“ se defaultně nerenderuje; `materiál na horizontu` nahrazen lidskou
  větou o materiálu na konci varianty jen při nenulovém rozdílu.
- **Prompty 2.5 / validátor 2.5:** compact, deep i deep editor mají přirozenou
  šachovou češtinu místo doslovných technických štítků; plán vyžaduje jeden
  přenositelný mentální návyk „Když …, tak …“ a 10minutové cvičení na motiv/studium,
  bez povinného „Kontrola:“ a bez administrativního zapisování. `narrative_quality_violations`
  je součástí `validate_specificity` i `validate_narrative_format` (boilerplate a
  logging fráze).
- **Podmíněný editor:** `run_narrative_pipeline` po draftu pustí `narrative_claims`
  audit + quality/format/specificity gate; čistý draft vrátí bez editoru
  (`editor_skipped=true`, `stages` jen `draft`), jinak editor upraví. Tím se pro
  čistý draft odstraní druhý LLM call (staré logy: kCOR9miT 86.5 s, 1L5q27yW 62.2 s,
  QIhFaptE 147.7 s/4 pokusy). Číselný `reasoning_effort` se nemění: `llm_client.py`
  už pro OpenCode Go posílá `reasoning_effort: "low"` a numerická hodnota 20–25
  nemá lokální oporu; měřit až po live re-runu.
- **Beze změny / zamítnuto:** `motif_type`/`is_tactical_motif` beze změny; compact
  3.0, `fen_before`, `chess_phase_stats` alias, standard-mode `pv_played` probe podle
  NAR-07 se nemění (D41/D56/D63). Sign „bug“ QIhFaptE `-1.0` nebyl bug: `_mover_balance_cp`
  (`deep_facts.py:65-74`) už počítá POV hráče; černý začínal +1 pěšec a po 18…Ra4
  končí 0. `deep_etl_enricher.py` v repu neexistuje.

**Ověření offline na artefaktech:** nový render fact packu pro všechny tři hry
nemá žádnou zakázanou frázi, raw 1399.4 se nevyskytuje, kCOR9miT má capped
koncovku 114.0 a deterministický report ji použije s poznámkou „fázové ACPL
s capem ±1000“; dostupné jsou věty např. u kCOR9miT „Správné pokračování Kb3 by
vytvořilo motiv nechráněná figura: bílý král na b3 napadá černého jezdce na b4“,
u 1L5q27yW „Správné pokračování Re1 … bílá věž na e1 napadá černou dámu na e4“,
u QIhFaptE „Správné pokračování Ra4 … černá věž na a4 napadá bílého střelce na c4“.
Live LLM re-run na stejných třech hrách a měření latence/boilerplate je další
acceptance krok (offline gate zde neběžel proti API).

**Verze a gate:** `NARRATIVE_VECTOR_VERSION` 0.2 → 0.3, `NARRATIVE_FACT_PACK_VERSION`
2.9 → 3.0, `NARRATIVE_PROMPT_VERSION` 2.4 → 2.5, `NARRATIVE_VALIDATOR_VERSION`
2.4 → 2.5, D65 KB 1.0 → 1.1; cache identity staré narace zneplatní. Testy:
`tests/test_narrative_vector.py`, `test_narrative_v2.py`, `test_narrative_pipeline.py`,
`test_narrative_claims.py`, `test_structured_report.py`, `test_pv_probe.py`,
`test_compact_tool.py`, `test_tactical_motifs*.py` aktualizované/rozšířené;
**983 passed / 18 deselected**. Otevřené zůstávají stejné produkční otázky jako
v D65 (české labely `discovered_check_capture`/`promotion` a `NARRATIVE_FACT_PACK_VERSION`,
práh zobrazení labelů, případné aditivní compact pole, R2/R3 a Tier B/C).

## 16.11 Rozhodnutí D67 (2026-12-26) — grounding `prev_move`, náklady na volání a prompt 2.6

Analýza tří D66 výstupů a Gemini komentářů (lokální metadata + kód) oddělila
skutečné vady od falešných poplachů:

- **Potvrzeno — falešné `claim_move` na `prev_move`:** audit deep v 1L5q27yW
  nahlásil `claim_move:10... Qxe4` a `claim_move:11... Be7`, ačkoli jsou to
  reálné předchozí tahy soupeře z `flagged_moves[].prev_move`. `narrative_claims`
  whitelistoval jen `move_label`/`best_move_san` a nenačetl číslovaný `prev_move`.
  Následek: druhé LLM volání u compactu, editor a jeho timeout/fallback u deep.
  Fix: vektor přidává `turning.<ply>.prev_move_label` (`move_label(ply-1, prev_move)`),
  render ho používá a `_allowed_moves` ho přidá do whitelistu (i fallback z
  `prev_move` + `move_label`). Ověřeno na D66 datech: `10... Qxe4`, `11... Be7`,
  `13... bxc3` už nepadají jako nepodložené.
- **Tokenová/časová exploze byla součet opakovaných volání, ne jednoho callu:**
  1L5q27yW compact 2 volání / 12 247 out tokens / 84,8 s; deep 181,2 s (draft
  28 s + editor timeout); kCOR9miT compact 42,9 s / 2 volání; kCOR9miT deep 3
  volání (editor + retry). Jednorázový QIhFaptE měl 1 call: compact 2 663
  out tokens / 21 s, deep 4 601 / 35,6 s. Fix: `prev_move` grounding, editor
  timeout cap **60 s** (`EDITOR_MAX_TIMEOUT_S`), `editor_skipped`,
  `editor_skip_reason` a `editor_gate_violations` v `llm.narrative_pipeline`
  (dříve chyběly; po retry se ukládají i stages přijatého běhu). Prompt 2.6
  navíc zakazuje konkrétní pole/tahy v návyku a metodické fráze, aby drafty
  nepadaly na style gate.
- **Zamítnuto:** sign „bug“ QIhFaptE `-1.0` není bug — černý začínal +1 pěšec
  a po `18...Ra4 ... Bxb3` končí 0 (POV hráče = −1,0; `_mover_balance_cp` už
  počítá POV hráče). `reasoning_effort: "low"` už OpenCode Go posílá
  (`llm_client.py`); číselné 10–35 nemá lokální oporu a `max_tokens: 12000`
  byl jen one-off override starého srovnávacího běhu (default je 5 000).
  Max_tokens se proto plošně nesnižuje (u reasoning modelu by hrozilo prázdné
  content); numerický effort se nezavádí.
- **Prompt 2.6 / validátor 2.6:** výsledek přirozeně bez velkých technických
  nápisů; žádné metodické poznámky o hypotézách/kontextu; plán = obecný
  přenositelný návyk bez konkrétních polí a názvů tahů (konkrétní tahy jen ve
  cvičení); u nejlepšího tahu pojmenovat konkrétní taktický motiv. Validátor
  nově chytá `VÝHRA/PROHRA/REMÍZA` uppercase, fráze „zůstává hypotézou“,
  „to je kontext, ne kauzální diagnóza“, „hypotetická větev, ne odehraná hra“
  a `habit_too_specific`. D65 fakt phráze měněna: „— motiv …“ místo „vytvořilo
  motiv“, `hanging_piece`/`discovered_attack` už netvrdí číselný „zisk cca 9
  pěšců“, ale „hrozba braní, ne vynucený zisk“.
- **Verze a gate:** `NARRATIVE_VECTOR_VERSION` 0.3 → 0.4, `NARRATIVE_FACT_PACK_VERSION`
  3.0 → 3.1, `NARRATIVE_PROMPT_VERSION` 2.5 → 2.6, `NARRATIVE_VALIDATOR_VERSION`
  2.5 → 2.6; KB D65 zůstává 1.1. Testy **984 passed / 18 deselected**; ruff/mypy/
  docs budget/bridge-version PASS. Live LLM re-run po D67 se v tomto kroku
  záměrně nespouštěl (citlivost na tokeny/čas); očekávaný přínos je hlavně
  odstranění falešných retry a timeoutů editoru.

## 16.12 Oprava D68 (2026-12-26) — cache identita, budgety, async compact

GT analogie: GT-114/P106, GT-113/P104, GT-074/P58, GT-049/P34, GT-087/P13, GT-005/P5.

- **Identita (jeden zdroj):** kanonický engine token `d14n150k`, `|hist=` na
  obou stranách, deep bez deep-facts hashe, `analysis_run_id` dle reportu.
- **Async a budgety:** compact i deep jako `/jobs`; bridge timeout 180 s,
  frontend 240 s; oba režimy `--mode deep` (150 s, LLM budget = zbytek deadline).
- **Diagnostika:** `detail` a degraded `reason` v chybě, JSONL sidecar selhání
  vedle `analytics.db`, per-game lock, `env_extra` i pro default compact GET.
  Bridge/extension 0.8.1; **990 passed**; gates PASS.

## 16.13 D69 (2026-12-26) — kauzální storytelling

Handoff třetího modelu ověřen: D66 nálezy už řešily D67/D68. Nově prompt 3.0
+ blueprint 1.1 (kauzální oblouk, stylový vzor bez tahů, bez negativních výčtů),
fact pack 3.2 bez „hypotéza/flagovaných“, validátor 2.7 (`jargon:soubor|flagovany|hypoteza`,
`kontrola:`) a editor gate jen na tvrdé chyby. **995 passed / 18 deselected**;
gates PASS. D70 patch (prompt 3.1/fact 3.3/validátor 2.8): `best_phase` z capped
ACPL (fCC endgame 7.2), epistemic disclaimer banned, `generic` jen bez anchoru,
`soft_warning_only`, `output_diagnostics`, explicit provider mimo soft cache,
deep 150 s/bridge 180 s/editor 90 s. Rerun 6/6 OK (valid, 0 epistemic,
deep skip 3/3; Ø wall 43,1→36,2 s); MD/gold D69+D70.

### D71: revize vrstvy LLM narace

Ověřeno testy a D71 rerunem (6/6 OK, valid true, claim 0, deep skip 3/3, Ø wall 45,3 s).

