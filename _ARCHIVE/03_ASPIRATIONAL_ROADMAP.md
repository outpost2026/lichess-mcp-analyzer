> SUPERSEDED: 2026-12-29 - konsolidace roadmap do ROADMAP_HUMAN_CZ.md a ROADMAP_AGENT_LIVE.md v docs/
---
title: Aspirační roadmapa - kalibrační vlákno 2026-11-20
status: AKTIVNI (living document, ne jednorazovy plan)
repo: outpost2026/lichess-mcp-analyzer
contracts: compact 3.0 | detailed 1.2 | cross-game 1.4 | game_full 1.0
decisions: D42-D59 (autorita v AUDIT_INTEGRATION §16 / §16.1 / §16.2 / §16.3 / §16.4 / §16.5 / §16.6)
last_calibration: 2026-12-25
---

# Aspirační roadmapa - kalibrační vlákno 2026-11-20

**Účel.** Jediný kanonický zdroj pro *forward-looking* záměry, nápady a perspektivy
vzešlé z kalibračního vlákna (Tutor, Insights, hloubkový rozbor pipeline).
Žádný zdejší bod není považován za hotový bez záznamu o stavu pod tabulkou
(I1/I4/I5/I3/I7 jsou hotové, A2/A5 částečně realizované v extensionu).
Každý má gate a měřítko přijetí.

**Hranice (P1 - jeden zdroj pravdy).** Tento soubor nekopíruje:
- current state -> `SESSION_HANDOFF_2026-12-27.md` (verzový snapshot D71),
- runtime kontrakt -> `COMPACT_JSON_FOR_LLM.md` + `schemas/`,
- závazná rozhodnutí D1-D41 -> `AUDIT_INTEGRATION_2026-11-13.md`,
- cross-game discovery track -> `PATTERN_DISCOVERY_METHODOLOGY.md` §12.

**Test trvalosti (P2).** Dokument není deník ani jednorázový plán: obsahuje
*rozhodnutí o tom, co pipeline nebude dělat*, a hranice mezi dvěma tracky.
Ty zůstávají platné i po změně konkrétního pořadí iterací. Při změně směru
se přidává decide ID (AUDIT §10 pravidlo 7), ne tichá editace.

---

## 1. Vstupní kalibrace (zdroje a jistota)

| Zdroj | Zjištění | Jistota |
|---|---|---|
| Lichess Tutor UI + `lichess-org/lila` source | Metrika + N + grade + vyvážené highlighty; 5 úhlů (skills, phases, pieces, openings, time); conversion/resourcefulness; peer srovnání | P>0.8 |
| Lichess Insights UI (`/insights/Systeq/...`) | 14 metrik x 16 dimenzí; `luck` jako prvotřídní metrika; drill-down na zdrojové partie; práh N | P>0.8 |
| Named insight `accuracy/variant` | Blitz 83.7 % / 481 moves; Rapid 69.9 % / 7 046 moves | P>0.8 (přímé UI) |
| `awareness/phase` | Opening 71.2 % / 111; Middlegame 70.2 % / 440; Endgame 65.9 % / 258 | P>0.8 |
| `luck/phase` | 28.8 % / 153; 30.7 % / 446; 32.4 % / 253 | P>0.8 |
| `clockPercent/phase` | 94.42 / 67.51 / 32.6 (100 % = full clock, 0 % = flagging, se započtením incrementu) | P>0.8 |
| `acpl/openingFamily` | Sicilian 60.15 / 1 100; Scotch 76.96 / 260; Vienna 46.84 / 354 | P>0.8 |
| `ratingDiff/opponentStrength` | Weaker -0.15 / 41; Similar +0.29 / 845; Stronger +0.58 / 48; **anonymní hry uživatel-scoped endpointy nemají** | P>0.8 (přímé UI + API spec 2026-12-04) |
| Lichess konvence (lila / scalachess, 2026-12-04) | `Win% = 50 + 50·(2/(1+exp(-0.00368208·cp))−1)`, cp clamp ±1000; klasifikace z rozdílu win chances 0.3/0.2/0.1; accuracy je exp formula, **ne** `internal_cp_linear`; `renderEval` = znaménko + 1 desetina, mat `#N` | P>0.8 (https://lichess.org/page/accuracy, `lila/modules/tree/src/main/Advice.scala`, `lila/ui/lib/src/ceval/winningChances.ts`, `scalachess/.../eval.scala`) |
| Lichess `Speed` (scalachess, 2026-12-04) | `estimate = limit + 40·increment`; UltraBullet <30 s, Bullet 30–179, Blitz 180–479, Rapid 480–1499, Classical 1500–21599, Correspondence ≥21600 | P>0.8 (https://github.com/lichess-org/scalachess/blob/master/core/src/main/scala/Speed.scala) |
| Lichess API anonymně (live 2026-12-04) | `game/export/{id}?clocks&evals&accuracy` 200 bez tokenu; `cloud-eval` 200/404; `tablebase` 200; `explorer/masters` 200 anonymně; `explorer/lichess` a `/player` 401; ongoing export zpožděn o 3 tahy | P>0.8 (https://lichess.org/api, https://github.com/lichess-org/api) |
| LichessNeo (prior art) | Extension s „Debrief after every game“ (advantage graph, turning points, accuracy, per-move klasifikace); repertoire sync vyžaduje přihlášení | P>0.8 (https://github.com/theophile-wallez/LichessNeo) |
| MV3 remote code | „Remotely hosted code ... JavaScript and WASM“ zakázáno; Stockfish proto v bridge nebo bundled v balíčku, ne dynamicky z CDN | P>0.8 (https://developer.chrome.com/docs/extensions/develop/migrate/remote-hosted-code.md.txt) |
| AUDIT §6/§12/§15, HANDOFF §5, EVIDENCE §11, PATTERN §12, CHANGELOG | Původní roadmapy, decisiony a otevřené smyčky (viz §2) | P>0.8 |

**Ústřední kalibrační věta.** Lichess je account-scale statistika nad 982 rated
partiemi s ELO referencí. Naše pravda je jedna anonymní hra bez identity.
Cíl proto není "udělat Insights", ale **převzít jeho epistemickou formu
(metrika + N + dimenze + práh + drill-down) a naplnit ji vlastním deterministickým
cache**. Sociální a kohortní vrstva (peers, ELO, performance, teacher) zůstává
za hranou - D42.

---

## 2. Komparace: původní roadmapy vs nový plán

| Původní položka (kanon) | Stav | Nový záměr | Vztah | Rozhodnutí |
|---|---|---|---|---|
| AUDIT §6 Tier 1 (T1.1-T1.5), Tier 2 (T2.1-T2.5) | DONE 11-13 / 11-14 | I1, I3 | **CONTINUE** - stejná forma (aditivní pole, bez změny schématu) | Ponechat formu, změnit zdroj podnětu na externí výzkum |
| AUDIT §6 Tier 3 (T3.0-T3.2, T3.4) | DONE 11-14 | - | **BEZE ZMĚNY** | `game_full` 1.0 zůstává neměnný |
| AUDIT §6 T3.3 `interaction` events | Pozastaveno - chybí measurement spec | I2 `escape_rate` | **REFRAME** - I2 je *metrika* z `win_prob`, ne nový interaction pattern | D43: D4 gate trvá, bez nového ID |
| PATTERN §12 P2 "precision model" | Otevřeno; compact 2.8 `precision` = null / `not_calibrated` | I1 | **BOUNDARY** - I1 nesmí publikovat `precision` bez labelovaných výsledků | DATA-FABRICATION-001; P2 zůstává ve svém tracku |
| PATTERN §12 P3, P4, P6, P7 | Otevřeno, cross-game | A1-A5 | **PARALELNÍ** - jiný jmenovatel (`game` vs `event`) | Neslívat do jedné roadmapy (AUDIT §10/5) |
| PATTERN §12 P5 lesson compiler + tréninkový loop | Otevřeno | A3, A4 | **SPLIT** - A3 = labely do SRS, A4 = single-game drill; P5 zůstává cross-game A/B | D45: dvě vrstvy, jedna pravda |
| HANDOFF §5 položky #1-#7 | Vše DONE (Q4 jako experiment, D41 měření) | I7, I8 | **CLOSE** - Q4 D4 gate; D41a re-measure trigger | Otevřené smyčky se presouvají do I7/I8 |
| HANDOFF DEFER ELO ETL / bands | DEFER (ELO nemá ground truth) | A2 self-baseline | **REPLACE, ne REVIVE** | D44: A2 = vlastní historie, žádné ratingy |
| HANDOFF DEFER SQLite `analysis_runs` | DEFER (neexistuje čtenář) | A5 | **PRECONDITION** - nejdřív read/query kontrakt | Store bez čtenáře zůstává DEFER |
| HANDOFF DROP FSRS, frontend/GUI | DROP | - | **KEEP DROP** | Neotvírat |
| EVIDENCE §11 `%clk` parita | Otevřeno ("žádná Lichess parita; time trouble neměřen") | I3 | **CLOSE** - D23 implementován, parita neověřena | I3 = měřicí krok, ne nový parser |
| EVIDENCE §11 Q3/Q4, paired_blunder, U1/U2 | Otevřeno, vyžaduje >=3 her | I7, I2 | **TRANSFER** do nového plánu | Původní důkazní práh zůstává |
| CHANGELOG [2.8] decisive-first ordering | Implementováno | I6 | **EXTEND** - agregace blunder differential, ne nový pattern | Bez změny `strength`/`confidence` |

**Výsledek komparace:** žádný rozpor s kanonickými rozhodnutími. Nový plán
přidává *formu* a jednu novou metriku; veškeré staré decisiony zůstávají v
platnosti. Nové decisiony této kalibrace jsou **D42-D53**
(AUDIT §16 / §16.1 / §16.2 / §16.3).

---

## 3. Nové záměry

### H1 - okamžitá vrstva (report-only, bez změny schématu / toolů / patternů)

| ID | Co | Proč | Jak | Dopad | Složitost | ROI | Odhad | Acceptance / gate |
|---|---|---|---|---|---|---|---|---|
| I1 | Insight karty: accuracy / acpl / awareness / `%clk` / material / piece / phase / opening x `n` + práh | Číslo bez N a dimenze je šum; naše reporty N neuvedou | Jen z cache 3.0 (`summary`, `decisive_moves`, `momentum_moves`, `piece_reads`, per-move cpl, `%clk`); `n<prah -> null` / "insufficient data" | Největší SNR zisk | S-M | vysoké (P>0.8) | 1 iterace | 3 známé hry, deterministický soulad, každá metrika nese `n`; `precision` zůstává `not_calibrated` |
| I4 | Drill-down `example_ply` u karty | Insights "Some of the games used..." uzavírá smyčku metrika -> tah | Deterministický výběr ply z cache; žádné cizí game ID | Closure | S | střední | součást I1 | ply + SAN + cp z cache |
| I5 | Vyvážené highlighty (1/2 +, 1/2 -, dedup dimenzí) | Tutor `mixedBag` brání jednostrannému výkladu | Ranking karet z I1; nezmění `strength`/`confidence` | Důvěryhodnost | S | střední | součást I1 | žádná dimension se neopakuje; obě znaménka |
| I2 | `escape_rate` (luck): "soupeř nepotrestal moji chybu" | Lichess má `luck` jako prvotřídní metriku; spočítatelné z `win_prob`, anonymous-bezpečné | Moje chyba (cpl > prah) + soupeřův actual >> best -> escape; `%` + `n` | Nová osa, doplňuje `decisive_moves` | M | stredni-vysoké (P~0.6, hypoteza) | 1-2 iterace | D43: hypotéza, validace >=3 her; bez signalu DROP |
| I3 | Sémantické srovnání `%clk` s Lichess definicí (increment) | D23 implementován, ale Lichess parita neověřena (EVIDENCE §11) | Inspekce `parse_clock_data()`, měřicí skript, bez změny kontraktu | Věrohodnost existující metriky | S | střední | 0,5 iterace | Zápis rozdílu/potvrzení do evidence |

**Stav 2026-11-20:** I1 + I4 + I5 **IMPLEMENTOVÁNO** jako report-only vrstva
(`services/insight_cards.py`, `scripts/insight_cards.py`, integrace do
`tools/coaching_single_game.py`; `CHANGELOG [I1-I5]`). Ověřeno na 3 cache hrách
a živém MCP běhu (`n=21` měřených tahů v detailed reportu). Krátká compact varianta
se připojí jen pokud se vejde do 900 znaků — v aktuálním payloadu se nevejde,
takže compact zůstává beze změny; dlouhá sekce je v detailed/both.

**Pořadí H1:** I1+I4+I5 (jeden celek) -> I3 (paralelně) -> I2 (až po přijetí I1).

### H2 - měřením gated vrstva (2-4 iterace)

| ID | Co | Proč | Jak | Dopad | Složitost | ROI | Odhad | Gate |
|---|---|---|---|---|---|---|---|---|
| I6 | Blunder-differential insight | HANDOFF §5: v2x 5 vs 7 flagů ale 2 vs 0 blunderů; 7l9 19 vs 19 ale 2 vs 0 - rozhoduje rozdíl | Agregace `decisive_moves` per strana a `game_impact`; bez `game.result` (outcome leakage) | Vysoká koučovací hodnota | M | vysoké (P>0.8) | 1-2 iterace | Validace >=5 her před defaultem |
| I7 | Uzavření Q4 experimentu | D4 gate otevřen (N>=30, lift>=1.4, >=2 analýzy, FP strop) | Měření na akumulovaných hrách; default zůstává OFF | Closure smyčky | S-M | střední (rozhodovací) | 1 iterace | Explicitní promote/drop; bump `DETECTOR_VERSION` jen při promotu |
| I8 | Re-measurement D41 | Původní 20 her / 162 flagů / 1 flip (0.62 %) bylo provizorní | Stejný `scripts/measure_d1_phase_mode.py`, větší vzorek | Nízké-střední | S | nízké-střední | 0,5 iterace | D41a: znovu po změně detektoru R / prahů / clock sémantiky |
| I9 | `cplBucket` histogram | Insights jej má; levná agregace existujících cpl | Histogram v report-only vrstvě | Malý, levný | S | nízké-střední | volitelné | Bez nového schématu |

**Stav 2026-11-20:** I3 **DONE** - `scripts/measure_clock_semantics.py`, výsledek
v `data/runs/clock_semantics_2026-11-20.json` a v `EVIDENCE_DIGEST` §11. Parita
potvrzena jen pro 0 inkrement; žádná změna kontraktu. I7 **DONE jako decision
nepromocí** - `scripts/measure_q4_experiment.py`, N=118 / 58 her splněno, ale
lift a FP nevyhodnotitelné; **D46** ponechává Q4 za flagem (AUDIT §16.1).
I8 (D41 re-measurement) zůstává otevřené.

### H3 - aspirace (research, decision-gated, nezávazné)

| ID | Co | Proč | Složitost | ROI | Jistota | Gate |
|---|---|---|---|---|---|---|
| A1 | Single-game Insights surface (plná forma I1-I5) | Vrchol epistemické formy, přirozený integrační bod | L | vysoké, nejisté | P~0.5 | I1 musí prokázat hodnotu na reálných reportech |
| A2 | Rolling self-baseline (vlastní historie, bez ELO) | Jediná poctivá náhrada Tutorova peers srovnání (D44) | L | vysoké, citlivé na data model | P~0.6 | Nejdřív čtenář lokálního store (A5) |
| A3 | SRS tagování stabilním slovníkem motivů (Fork, Zwischenzug, Opposition) | `srs_engine` potřebuje labely, ne novou kurikulu | M | střední | P~0.7 | Jen labely; D65 KB 1.0 + Tier-A interní predikáty hotové (R1), SRS tagy až po samostatném gate |
| A4 | Insight -> deterministický drill (pozice + nejlepší tah z cache) | Tutor CTA "Train with puzzles"; my máme vlastní cache | M-L | vysoké, designově náročné | P~0.4 | A1 přijato; D45: odděleno od cross-game P5 |
| A5 | Cross-game store + reader | Handoff jej má v DEFER právě proto, že neexistuje čtenář | L | střední | P~0.5 | Nejdřív read/query kontrakt |

**Stav 2026-12-04:** A1 má v extensionu částečnou formu (karta + křivka), ale
nesplňuje D42 úplně — chybí `n` u každé metriky a drill-down na deterministický
ply. A2 je v extensionu částečně realizovaná (medián ACPL, trend, sparkline
z vlastní historie, bez ELO) podle D44; **A5 zůstává DEFER**, protože
`chrome.storage.local` není read/query kontrakt pro cross-game 1.4.

### 3.1 E-track: UX analýzy v extensionu (2026-12-04)

Samostatný track **interfaces/UX**, ne rozšíření detektoru ani cross-game
pattern tracku. Řídí se D49-D51 a specifikací `04_BROWSER_ADDON_PLAN.md`.
Kalibrace: 24 souborů / 26 bloků (`C:\Users\PC\Downloads\chess\`), nikoli
13/15 — starší počet v §13.3 add-on plánu byl překonán novými soubory.

| ID | Co | Zdroj dat | Změna | Gate | Složitost | ROI |
|---|---|---|---|---|---|---|
| E0 | **Speed taxonomy parity** — rozšířit 4 koše na 6 Lichess kategorií (UltraBullet <30 s, Bullet 30–179, Blitz 180–479, Rapid 480–1499, Classical 1500–21599, Correspondence ≥21600) | `compact.game.tc`, `scalachess/Speed.scala` | změna odvozeného `card.speed`, žádné schéma | korpus má jen 120+1 a 180+2, takže parita není na datech ověřená; `speed` zůstává hrubý koš | S | střední |
| E1 | **K0 provenance badge + comparability gate** — u ACPL ukázat `src`, depth, hash, `detector_version`, `engine_timeouts`; při rozdílu „ne porovnatelné" | `compact.summary.src`, `detailed.engine`, `patterns_meta.detector_version` | aditivní pole `result.card` | D51; 4 varianty `src` v korpusu, 2× `hash_unknown_cache` | M | vysoké |
| E2 | **Mate separation** — 3/26 bloků s `contains_mate_level_outlier` zobrazit zvlášť; ACPL bez nich (`KF8OroDw` 786,6 → 36,5) | `games.warning`, `flags[].cp_loss ≥9000` | aditivní `mate_flag_count` | D50/D51; 11 flagů = 79,4 % všech cp_loss | S | vysoké |
| E3 | **Blunder differential per strana** — „moje vs soupeř" rozdíl, ne počet flagů | `compact.flags[].game_impact` (209/209), `mover_color` | aditivní `flags_by_color` v kartě | I6 gate ≥5 her, bez `game.result` leakage, D8 jedna perspektiva | M | vysoké |
| E4 | **Kritické zlomy** — největší skoky `win_prob`, kdo je způsobil, `mate_missed` jako issue; Lichess Retrospect používá `|povDiff| > 0.1` nebo mate ≤3 → ne-mate, opening omlouvá masters explorer | timeline `plies[].win_prob_white_*`, `compact.decisive_moves` (39 v 19/26) | aditivní seznam v kartě nebo nový endpoint | D43 hypotéza, ≥3 her, D47 missed mate = issue; `povDiff` je report-only, nemění detektor | M | střední-vysoké |
| E5 | **Fázový profil se správným jmenovatelem** — `phase_stats{move_count, flagged, acpl}` | `detailed.analysis.phase_stats`; karta nyní zahazuje fáze s 0 flagy | aditivní `card.phases_full` | ukázat `n_moves` i `n_flags`; endgame chybí v 15/26 | M | střední |
| E6 | **ECO/otevření výkon** — skupiny dle ECO prefixu s `n`, ACPL a výsledkem | `compact.game.opening` 26/26 (ECO prefix), `detailed.game.opening_eco` | aditivní `card.eco` | min `n` na skupinu; žádné `ratingDiff` (D42) | S | střední |
| E7 | **Pattern recurrence (report-only)** — četnost ID T/U/B/C/V/R/J napříč hrami | `compact.patterns[]` 69 objektů v 20/26, `patterns_meta.detector_version` | aditivní seznam nebo nový endpoint | D4 gate; `scope=single_game`, `cross_game_suppressed=true`; `precision` nikdy jako kalibrovaná | L | nejisté (P~0.5) |
| E8 | **Auditní export** — CSV/JSON z `games` + odvozené metriky s `n_games` a `dataset_sha256` | `games` + provenance z E1 | aditivní pole/storage | PATTERN §94; bez exportu nelze nárok reprodukovat | S-M | střední (epistemická) |
| E9 | **Lichess-parity „stínové“ metriky** — ukázat Win% dle logisticé formule, klasifikaci dle 0.3/0.2/0.1 a označení `acc_method` vedle našich hodnot | Win% z `eval_*_white_cp`, `acc_method` z compact | report-only výpočet v extensionu | žádná změna detektoru ani canonical class; parity měřit na ≥3 hrách, `precision` zůstává `not_calibrated` | M | střední — **D64 2026-12-25: accuracy část hotova (`lichess_winprob_exp`, `services/accuracy.py`, `acc_method` v compactu; UI kvalita + přesnost s metodou)** |
| E10 | **Masters-explorer hint** — `masters?play=…` přes bridge + CC0 názvy, „volba mistrů“, ne „správnost“ | `explorer.lichess.org/masters` (live 200 anonymně), `lichess-org/chess-openings` CC0 | nový bridge endpoint + cache | `/lichess` a `/player` vracejí 401; elite data mohou penalizovat klubové otevření; pouze jako hint, ne pattern | L | nejisté (P~0.4) |
| E11 | **Mini šachovnice + eval bar** — statická 8×8 deska z `fen_before`, orientace POV hráče, clamp ±1000, mat `M<n>`, klik na tah mění pozici | `timeline.plies[].fen_before`, `eval_after_white_cp`, `uci`; vzor `outprep/src/components/analysis-shared.tsx:57-98`, `ChessBoard.tsx:651-683` | report-only, žádná knihovna | D50: číslo zůstává White POV, deska se jen otáčí; bez legal moves | S | **vysoké** |
| E12 | **Best/exploit šipka + klávesová navigace** — zelená šipka `uci`, text `best`, ←→/Home/End v seznamu chyb | `timeline.plies[].{uci,best}`, `outprep/AnalysisCard.tsx:236-262`, `GameReplay.tsx:203-245` | report-only SVG vrstva | `best` je SAN → pro šipku jen odehraný tah; ARIA místo `title` | M | středně-vysoké |
| E13 | **Bridge SQLite analytics + studijní pattern vektor** — `data/analytics.db`, endpoiny pro game metrics a pattern výskyty; překoná limit 200 her | `compact.patterns`, `flags`, `summary`, `detailed.engine`; `outprep/packages/harness` (version traceability) | nové bridge endpointy + modul | D52/D53; rebuildovatelné z reportů, `detector_version` v klíči, žádné nové pattern ID | M-L | **vysoké** (studium) |

**Stav 2026-12-07 (v0.2.9):** E0–E6, E11–E13 + klávesy, resize, mini desky,
auto JSON a depth implementovány a ověřeny na 50 JSONech. E7–E10 otevřené.

**Pořadí E-tracku:** E1 → E2 → E0/E5/E6 → E3 → E4 → E8 → E9 → E7 → E10.
E11 → E12 → E13 je nová větev z průzkumu `outprep` (vizualizace a studijní DB),
začíná hned po E4; E13 je závislé na D52/D53.
E1 je předpokladem pro to, aby ACPL trend vůbec směl být prezentován jako
srovnání. E9 je „stín“ — nesmí nahradit kanonickou klasifikaci pipeline.

---

## 4. Explicitní hranice

| Kategorie | Položky |
|---|---|
| DROP | FSRS, frontend/GUI **v jádru pipeline**, R1/R2/R3 entropy, TOT třetí stav, nové tooly `hsnr_extract`/`compare_sides`, detailed 1.3 kosmeticky, "zvýšení matched na 50 %" uvolněním prahu |
| HRANICE | MV3 add-on je **nové rozhraní**, ne frontend jádra: řídí se `04_BROWSER_ADDON_PLAN.md` a D49-D51. DROP frontend/GUI se na něj nevztahuje; add-on nesmí měnit schéma/detektor/prompt. |
| DEFER | ELO ETL/bands, `performance`/`ratingDiff`, peers/`opponentStrength`, account-level batch ETL, async fronta + ETA + fishnet, teacher/multi-user, castling/queen-trade dimenze (N=1 -> nízký SNR) |
| NE | Outcome leakage (`game.result` potlačuje flagy), fabrikovaný rank, nový pattern bez D4 gate, nová verze schématu bez nutnosti, publikace `precision` bez labelů |

---

## 5. Závislosti a governance

```
I1 --+-- I4 --+
     +-- I5 --+---- A1 ---- A4
     +-- I2 --+          A2 ---- A5 (reader first)
I3 (parallel)            A3 (parallel)
I6 ---- I7 ---- I8 (closure track)

E1 -> E2 -> {E5, E6} -> E3 -> E4 -> E8 -> E7   (extension UX; E1 = K0 gate)
E2 + E5 + E6 + E8 --------> A2 (self-baseline, D44); A5 stays DEFER
```

Každý bod musí projít: DATA-FABRICATION-001 (AGENTS §6), D4 gate u patternů,
měření před rozhodnutím, žádný schema bump bez nutnosti, gates pytest/Ruff/mypy/
verify, jeden kanonický dokument dle `00_DOCS_CONTRACT.md`.

**Jistota celku:** H1 P>0.8 (konvergence Tutor + Insights + kanonické docs),
H2 P~0.7, H3 P~0.5 (vědomě otevřené). E-track P~0.7 pro E0/E1/E2/E5/E6/E8, P~0.5 pro E3/E4/E9,
P~0.4 pro E7/E10 — hodnocení z kalibrace 26 bloků a veřejných zdrojů,
ne z A/B testu.

---

## 6. Review a aktualizace

- Review trigger: nová externí analýza, >=10 nových her, změna detektoru nebo
  prahů (D41a), změna runtime kontraktu, nové decide ID, **nová verze extensionu**
  nebo **růst korpusu v `C:\Users\PC\Downloads\chess\`**.
- Změna směru = nové decide ID v `AUDIT_INTEGRATION` (§10 pravidlo 7), ne tichá
  editace; zápis do `CHANGELOG.md`.
- Po přijetí I1/I4/I5 se stav v `SESSION_HANDOFF` aktualizuje na "implemented"
  se odkazem na konkrétní commit a release; tento soubor zůstává zdrojem záměru.

## 7. Změny 2026-12-04 (E-track)

- Přidán E-track (E0-E10) jako samostatná větev UX analýz extensionu; D49-D51
  registrované v `AUDIT_INTEGRATION` §16.3. Žádný schema/detector bump.
- Externí kalibrace (lila/scalachess, API, MV3 docs, LichessNeo) vložena do §1
  a promítnuta do E0 (6 speed kategorií), E4 (`povDiff` turning point),
  E9 (stínové Lichess metriky), E10 (masters explorer, CC0 názvy).
- Opraven stavový nárok v úvodu: I1/I4/I5/I3/I7 hotovo, A2 částečně v extensionu.
- Kalibrační podklad aktualizován z 13/15 na **24 souborů / 26 bloků**; starší
  počet v `04_BROWSER_ADDON_PLAN.md` §13.3 označen jako syntetický harness.
- Hranice DROP frontend/GUI doplněna o výjimku pro MV3 add-on (D49).
- Implementace E0/E1/E2 (0.2.3), E5/E6 (0.2.4), E3/E4 (0.2.5): testy 643,
  bridge 46/46, 7 harness variant; žádný schema/detector bump.
- 2026-12-05: E11/E12/E13 z průzkumu outprep implementovány (0.2.6), D52/D53 pro
  bridge SQLite a studijní pattern vektor.

## 8. Narativní kalibrace a datové guardraily (2026-12-21)

Tato aktualizace je plánovací rozhodnutí, ne tvrzení o nové implementaci. Zdrojový
ledger s kódovou provenancí, aktuálními gates, limity externích zdrojů a
testovatelnými acceptance kritérii je uložen v `_ARCHIVE/`; kanon narace zůstává
`docs/05_LLM_NARRATIVE_COACHING.md`.

1. **Pořadí práce:** nejprve opravit časovou/pozicovou sémantiku PV a
   `piece_reads`, potom uzavřít force-refresh a cache identity, pak sjednotit
   perspektivu a analysis-run/depth provenance. Teprve poté rozšiřovat naraci
   nebo kalibrovat varianty.
2. **PV kontrakt:** PV je sekvenční větev z konkrétní `fen_before`; `sq` i
   `target` jsou souřadnice v pozici po předchozích PV tazích, ne nutně ve
   statické pozici partie. Žádné „po zahraném tahu“ z PV před tahem. UI musí
   pozici přehrát, nebo jasně označit větev bez kreslení zavádějícího overlaye.
3. **Run srovnatelnost:** timeline, narace a export musí odkazovat na stejnou
   depth/engine policy, nebo explicitně zobrazit rozdílné runy. Kódový audit
   potvrzuje dnešní rozdílné call paths; GT-072/P57 zdůrazňuje, že různá depth
   nejsou bez K0 korekce srovnatelná.
4. **Narativní varianta:** `base` zůstává provizorní default, `rich` opt-in.
   Historické A/B je N=3 a `specificity_score` není claim-level support rate.
   `behavioral_confidence` zůstává nekalibrovaná; výsledek partie není validní
   náhradní label pro osobní návyk.
5. **Acceptance před kalibrací:** verzovaný golden set 10–20 bezpečných her,
   explicitní POV/run/depth, očekávaná atomická fakta a lidské hodnocení
   správnosti, atribuce, kauzality, didaktiky a čitelnosti. Kritická chyba
   (výsledek, strana, tah, PV čas, příčina nebo nepodložené číslo) blokuje
   přijetí bez ohledu na průměrné skóre.
6. **Schema:** dokumentační oprava piece_reads odpovídá aktuálnímu serializeru:
   compact vybírá až tři vhodné flagy s nejvyšším `cp`, každý s až dvěma reads;
   `game_full` publikuje volitelné reads u ply. Žádný schema bump není součástí
   této auditní změny.
7. **Stav implementace 2026-12-21 (necommitnuto):** Gate 0 formulační část
   (PV „z pozice před …“, bez kroužku na statické desce, čipy `(PV)`) a Gate 1
   body 1 a 3–4 (force refresh, color/depth filtr fallbacku, depth v timeline/naraci,
   strict JSON booly) jsou hotové a testované. Otevřené zůstávají cache identita
   (Gate 1 bod 2), opt-in LLM bez akce uživatele (Gate 1 bod 5), sémantické
   acceptance gates (Gate 2) a browser/bridge Gate 3 (E2E, přesný extension origin).

**Evidence status:** zdrojový audit a unit/static gates jsou datovány
2026-12-21; LLM latence a A/B tabulky v narativním kánonu jsou historická
měření, nikoli nově reprodukované výsledky. Pro externí principy viz §5
narativního kánonu; tyto zdroje nepodporují produktové metriky ani kódové
verdikty.

### 8.1 D54 — nejmenší archiv narativního bakeoffu (plán, 2026-12-23)

Toto je pokračování P6/P9/P10, ne nový runtime ani další produktový store.
Rozhodnutí a hranice jsou v `AUDIT_INTEGRATION_2026-11-13.md` §16.5.

1. **Nejdřív identita běhu (P10):** před opakovaným generováním doplnit run
   identity o dataset/fact-pack hash, prompt hash, depth, draft/editor
   provider/model, generovací parametry, validátor a commit runneru. Resume
   smí použít výstup pouze při shodě celé identity; výstupní JSON oddělit
   podle run ID. Test: jiná konfigurace nikdy nereusuje starý výstup.
2. **Použít stávající artefakty:** gold manifest, submissions JSON, evaluation
   report a commitovaný `samples/narrative_review_gold.md`. Ukládat minimální
   sanitizovaná metadata po stage/provider attempt (P32); žádné klíče,
   žádný reasoning. Hotový běh považovat za neměnný.
3. **Nejdřív uzavřít lidskou smyčku (P9):** dokončit rubriku nad existujícími
   spornými páry, výstupy anonymizovat a pořadí náhodně prohazovat.
   Deterministický claim audit je gate; LLM recenze je doplněk s verzí.
4. **Pak cílený modelový bakeoff:** Luna compact a GLM→Luna zůstávají
   referencemi; GLM→Haiku pokračuje podle P4. Další kandidáty vybrat z aktuálního
   OpenRouter katalogu, ale hodnotit na stejných fact packách a rubrice.
   Obecný coding/reasoning benchmark (KB kalibrační matice) není šachový
   narativní výsledek.
5. **SQLite jen po reader gate:** nezasahovat do produkčního `analytics.db`
   (D52/D53). Samostatný archivní SQLite znovu otevřít jen pokud opakované
   konkrétní dotazy nelze přiměřeně obsloužit JSON artefakty a je předem
   definovaný reader/query kontrakt (stejná logika jako A5).

**Gate:** žádný běh z jiné konfigurace se nesmí tiše reuse; všechny
porovnávané varianty sdílejí stejný dataset a vstupní hashe; kritické
nepodložené tvrzení blokuje přijetí bez ohledu na průměrné skóre. Produkční
default `base-v2 + compact` se tímto plánem nemění.

## 9. Plán 2026-12-25: deep režim a single-user historie (D55-D59)

**Řídicí rozhodnutí:** repo je zdroj pravdy, externí handoffy jsou poradní;
compact zůstává 3.0 aditivní (žádné renames, `key_good_moves` dropnuto).
Historie je implicitní perspektiva jednoho lokálního hráče v `analytics.db`
(žádný username, anonymní hry se počítají, aktuální hra a dual-perspective
legacy hry se vylučují, stejný detektor, min N=3). `recommend_deep` je
vysvětlitelné doporučení z partie + historie v bridge/UI, nikdy nespouští LLM
sám; UI nechává volbu compact/deep a přepínač historie (výchozí zapnuto).

| Fáze | Obsah | Stav / gate |
|---|---|---|
| P0 | Rozhodnutí D55-D59, sync current-state docs, N7 security cleanup, browser E2E baseline | rozpracováno (docs ano; N7/E2E baseline čeká na uživatele/prostředí) |
| P1 | `player_history()` single-user historie, vyloučení aktuální hry a dual-perspective her, stejný detektor, min N=3, dominantní fáze | **hotovo** 328bba2; bez username migrace |
| P2 | `services/deep_recommendation.py` (herní + historická pravidla), bridge `GET /games/{id}/deep-recommendation`, UI badge/reasons + history toggle, bridge/extension 0.5.0 | **hotovo** 328bba2; 852 testů |
| P3 | Deep facts v1: PV horizont (materiál na horizontu + terminální stav), poziční snapshot (pěšcové tagy), historická fakta; interní narrative vector + deep fact verze v cache identitě; bez nového veřejného JSON kontraktu | **hotovo (P3a+P3b):** PV horizont + poziční snapshot + historická fakta (`deep_fact_version=1.1`), `include_history` proplutý UI→bridge→CLI→vektor; deep cache klíč `|hist=1/0`; D65 Tier-A interní R0+R1 hotové 2026-12-25 (KB 1.0 + `flagged_moves[].tactical_motifs`, bez compactu/UI); plný motif tagger/R2+ až pozdější gate |
| P4 | Claims audit v deep pipeline, deep prompt, GLM→Haiku vs GLM→Luna bakeoff na gold sadě; podmíněný editor jen jako měřený experiment | **hotovo (P4a-P4c):** claims audit v `run_narrative_pipeline` pro deep (draft+final, `claim_audit`, kritické violations → retry/gate), fix rendered percent u `quality_share` + záporný materiál; deep blueprint 1.0 (5 sekcí, max 3200, vlastní draft/editor prompt, deep validátory, cache identita zahrnuje pipeline/validator zdroje); bakeoff 16 gold s deep fakty: GLM→Luna 16/16 gate (0 unsupported, Ø 28,5 s), GLM→Haiku 15/16 (2× editor truncation fallback) → doporučen editor Luna; deep zůstává opt-in |
| P5 | Gold evaluace + lidská rubrika N6, JSON-first telemetrie N8, browser E2E po UI změnách, depth-comparison warning, N1a closure, release gates | **částečně:** deep gold evaluace (`evaluate_narrative_gold.py` auto-detekce deep vektoru, `contract_depth`/`fact_version`) a N8 JSON-first telemetrie (`scripts/narrative_telemetry.py`) hotové; zbývá N6 lidská rubrika (pending owner), browser E2E live (blokováno doběhem bridge+extension), depth-comparison warning review (UI reanalysis varuje) a release gates |
| P6 | Handoff v3 (D60-D63): gambit repertoire KB, comeback_turning_points, board_phase threshold, deep PV probe | **hotovo 2026-12-25:** `board_phase` queenless endgame jen při materiálu ≤ 10/24; `config/gambit_repertoire.json` + `services/gambit_matcher.py` (11 gambitů, book suppression, `compact.game.repertoire_match`/`detailed.repertoire_book_moves`, KB kontext ve fact packu); `services/comeback.py` + aditivní `comeback_turning_points`; deep-only `recover_missing_played_pv` s `pv_played_basis=after_move_probe`. Zamítnuté breaking části (compact v3.1 mazání, key_good_moves, veřejný deep_fact_pack, změna summary.phases proti D41) neimplementovány. |
| P7 | D64 kalibrace přesnosti (audit `mzIxzQ0q`) | **hotovo 2026-12-25:** `internal_cp_linear` (94,5 %) → `lichess_winprob_exp` (87,5 %, Lichess Win% + exp + volatility-weighted/harmonic průměr, `services/accuracy.py`); legacy cache refresh z evalů; `accuracy_capped`/phase stats kalibrované; UI 0.8.0 staví primárně kvalitu tahů (70,8 % v `mzIxzQ0q`) a přesnost dává do meta řádku s metodou; deterministický report bez „Bez blunderů“ při decisive flagu + Summary „Kvalitní tahy hráče“; Insight Cards „Accuracy (Lichess-style)“. |
| P8 | D65 taktické motivy (R0+R1, interní): KB 1.0 + Tier-A deterministické predikáty a role z cache | **hotovo 2026-12-25 (R0+R1):** `config/tactical_motifs.json` + `services/tactical_motifs.py` (SEE, důkazy, executed/missed/allowed), `flagged_moves[].tactical_motifs` jen detailed/deep, `motif_type`/compact/UI beze změny; gold 35 entries orientačně TP17/FP0/FN0/TN18, cache 29 900 tahů, audit 32/32 definition-consistent (stratifikovaný, ne gate); R2/R3, `MOTIF_CS` labely a Tier B/C až po gate/rozhodnutí |
| P9 | D66 oprava narativní pipeline (D65 KB 1.1 + vector 0.3 / fact pack 3.0 / prompt 2.5 / validátor 2.5) | **hotovo 2026-12-26 (kód+offline ověření):** `hanging_piece_v2`/`discovered_attack_v2` attacker safety; fact vector mapuje `phases_capped` a D65 `tactical_motifs` (role-aware čeština), bez legacy „motivu“ a bez boilerplate frází; render capped ACPL (kCOR9miT 114.0 místo 1399.4), opravena terminologie (sloupec, král mimo pěšcovou strukturu); prompty/plán bez logovacích úkolů; podmíněný editor skip pro čistý draft (`editor_skipped`). 983 passed / 18 deselected; live LLM re-run a produkční rozhodnutí (R2/R3, compact pole, MOTIF_CS labely) otevřené |
| P10 | D67 nákladová oprava po 3 D66 výstupech (prev_move grounding, editor timeout, prompt 2.6) | **hotovo 2026-12-26 (kód):** `turning.<ply>.prev_move_label` + `_allowed_moves` fix (falešné `claim_move` na `10... Qxe4`/`11... Be7`/`13... bxc3` pryč), editor timeout cap 60 s, `editor_skipped`/`editor_skip_reason`/`editor_gate_violations` v `llm.narrative_pipeline`, stages z přijatého retry; prompt 2.6 bez uppercase výsledku, metodických frází a konkrétních polí v návyku (`habit_too_specific`), D65 phráze bez číselného SEE zisku. Vector 0.4 / fact pack 3.1 / validátor 2.6; 984 passed / 18 deselected; live re-run po D67 otevřený |

**Hranice deep v1:** žádný nový engine call pro neflagované tahy, žádný
`deep_fact_pack` jako veřejné schéma, žádné psychologické diagnózy z historie,
žádný automatický přechod na deep. Deep facts jsou jen rozšíření interního
`narrative_fact_vector`, renderované jediným fact-pack rendererem.
