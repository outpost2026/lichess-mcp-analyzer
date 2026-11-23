---
title: Aspirační roadmapa - kalibrační vlákno 2026-11-20
status: AKTIVNI (living document, ne jednorazovy plan)
repo: outpost2026/lichess-mcp-analyzer
contracts: compact 2.9 | detailed 1.2 | cross-game 1.4 | game_full 1.0
decisions: D42-D48 (autorita v AUDIT_INTEGRATION §16 / §16.1 / §16.2)
last_calibration: 2026-11-20
---

# Aspirační roadmapa - kalibrační vlákno 2026-11-20

**Účel.** Jediný kanonický zdroj pro *forward-looking* záměry, nápady a perspektivy
vzešlé z kalibračního vlákna (Tutor, Insights, hloubkový rozbor pipeline).
Žádný zdejší bod není implementován; každý má gate a měřítko přijetí.

**Hranice (P1 - jeden zdroj pravdy).** Tento soubor nekopíruje:
- current state -> `SESSION_HANDOFF_2026-11-17.md`,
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
| `ratingDiff/opponentStrength` | Weaker -0.15 / 41; Similar +0.29 / 845; Stronger +0.58 / 48 | P>0.8 |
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
platnosti. Jediná věcná změna je **D42-D48** (AUDIT §16 / §16.1 / §16.2).

---

## 3. Nové záměry

### H1 - okamžitá vrstva (report-only, bez změny schématu / toolů / patternů)

| ID | Co | Proč | Jak | Dopad | Složitost | ROI | Odhad | Acceptance / gate |
|---|---|---|---|---|---|---|---|---|
| I1 | Insight karty: accuracy / acpl / awareness / `%clk` / material / piece / phase / opening x `n` + práh | Číslo bez N a dimenze je šum; naše reporty N neuvedou | Jen z cache 2.9 (`summary`, `decisive_moves`, `momentum_moves`, `piece_reads`, per-move cpl, `%clk`); `n<prah -> null` / "insufficient data" | Největší SNR zisk | S-M | vysoké (P>0.8) | 1 iterace | 3 známé hry, deterministický soulad, každá metrika nese `n`; `precision` zůstává `not_calibrated` |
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
| A3 | SRS tagování stabilním slovníkem motivů (Fork, Zwischenzug, Opposition) | `srs_engine` potřebuje labely, ne novou kurikulu | M | střední | P~0.7 | Jen labely; žádný cizí obsah, žádné puzzle ratingy |
| A4 | Insight -> deterministický drill (pozice + nejlepší tah z cache) | Tutor CTA "Train with puzzles"; my máme vlastní cache | M-L | vysoké, designově náročné | P~0.4 | A1 přijato; D45: odděleno od cross-game P5 |
| A5 | Cross-game store + reader | Handoff jej má v DEFER právě proto, že neexistuje čtenář | L | střední | P~0.5 | Nejdřív read/query kontrakt |

---

## 4. Explicitní hranice

| Kategorie | Položky |
|---|---|
| DROP | FSRS, frontend/GUI, R1/R2/R3 entropy, TOT třetí stav, nové tooly `hsnr_extract`/`compare_sides`, detailed 1.3 kosmeticky, "zvýšení matched na 50 %" uvolněním prahu |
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
```

Každý bod musí projít: DATA-FABRICATION-001 (AGENTS §6), D4 gate u patternů,
měření před rozhodnutím, žádný schema bump bez nutnosti, gates pytest/Ruff/mypy/
verify, jeden kanonický dokument dle `00_DOCS_CONTRACT.md`.

**Jistota celku:** H1 P>0.8 (konvergence Tutor + Insights + kanonické docs),
H2 P~0.7, H3 P~0.5 (vědomě otevřené).

---

## 6. Review a aktualizace

- Review trigger: nová externí analýza, >=10 nových her, změna detektoru nebo
  prahů (D41a), změna runtime kontraktu, nebo nové decide ID.
- Změna směru = nové decide ID v `AUDIT_INTEGRATION` (§10 pravidlo 7), ne tichá
  editace; zápis do `CHANGELOG.md`.
- Po přijetí I1/I4/I5 se stav v `SESSION_HANDOFF` aktualizuje na "implemented"
  se odkazem na konkrétní commit a release; tento soubor zůstává zdrojem záměru.
