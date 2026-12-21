# 04 Browser Add-on — plán, ověření a rešerše

**Datum:** 2026-12-04 | **Status:** implementováno (fáze 1–2), D49 registrovaná | **Typ:** specifikace nového rozhraní, nikoli deník
**Rozsah:** lichess.org, anonymní i rated hry, desktop
**Kontrakt:** beze změny — compact `2.9`, detailed `1.2`, `game_full 1.0`

---

## 1. Problém

Anonymní hra na lichess.org nemá žádný trvalý záznam: není v seznamu her účtu,
nelze ji zpětně dohledat. Jediný klíč je ID v URL, a ten zmizí zavřením tabu.
Lichess u anonymních her nenabízí analýzu.

Současný workflow: zkopírovat ID z adresního řádku, vložit do CLI, čekat na JSON,
rozhodnout compact vs full, injektovat do LLM. Ruční krok je jediné místo, kde
se data ztrácejí (zavřený tab = nevratná ztráta hry).

**Cíl:** ID se zachytí samo, analýza se spustí tlačítkem, výstup skončí
v `data/reports/` a je ke stažení v prohlížeči.

---

## 2. Fáze 0 — ověření (provedeno 2026-12-03)

Vše níže je měřeno na této stanici, ne odhad.

| # | Test | Výsledek |
|---|---|---|
| 1 | `GET https://lichess.org/game/export/<id>` bez přihlášení | **200**, `application/x-chess-pgn`, 2 913 B, obsah začíná `[Event` |
| 2 | `coach_single.py <id> --color white --no-llm` | exit 0, **32,3 s**, 33 727 B JSON |
| 3 | `--color both` (dvě perspektivy) | exit 0, **65,8 s**, 120 946 B JSON |
| 4 | `--format both` (compact + detailed) | +0 s — jedna analýza, dvě serializace |
| 5 | Payload tvar (jedna barva) | `{"compact": {"v": "2.9", ...}, "detailed": {"schema_version": "1.2", ...}}` |

**Závěry, které mění návrh:**

- Export PGN podle ID funguje bez autentizace. Anonymní hra je tedy dosažitelná
  stejnou cestou, kterou pipeline už používá — nepotřebuje nový fetch kód.
- 32,3 s na jednu perspektivu **překračuje 30s limit na `fetch()` response**
  v MV3 service workeru. Synchronní request z extension je tedy nemožný;
  bridge musí být job-based (viz §4).
- `--format both` je zdarma, `--color both` je 2×. Volba formátu se přesouvá
  až do injektáže, volba barvy zůstává rozhodnutím před spuštěním.

---

## 3. Architektura

```
[lichess.org/<id>]              content.js  (staging ID, panel, toggle LLM)
        |  runtime.sendMessage
        v
[background.js]                 service worker (POST + polling, downloads)
        |  HTTP 127.0.0.1:8765
        v
[bridge.py]                     Python, stdlib, token + Origin, FIFO fronta
        |  subprocess
        v
[coach_single.py]  ->  data/reports/single_game_<id>_<ts>.json
        |
        +-- GET /files/<name> --> downloads.download() do prohlížeče
```

Tři vrstvy, tři odpovědnosti:

| Vrstva | Co dělá | Co nedělá |
|---|---|---|
| content script | čte ID a stav hry z DOM, zobrazuje panel | nesahá na síť, nezná token |
| service worker | drží token, volá bridge, stahuje výsledek | nečte DOM, nepočítá |
| bridge | spouští pipeline, hlídá frontu a timeout | nezná prohlížeč, neposílá notifikace |

**Proč ne native messaging:** vyžaduje zápis do registru
(`HKCU\Software\Google\Chrome\NativeMessagingHosts\...`), manifest s absolutní
cestou na každé platformě zvlášť, a při přesunu venv se rozbije. Localhost HTTP
je stejně bezpečný při správném tokenu a Origin kontrole, ale instaluje se
kopírováním souboru.

**Proč ne rovnou MCP over HTTP:** FastMCP umí `streamable-http`, ale přináší
session handshake a stavový protokol, který prohlížeč nepotřebuje. Bridge
zůstává tenký, aby se dal později přepointovat na MCP HTTP bez změny extension.

---

## 4. Bridge — API kontrakt

Všechny endpointy na `127.0.0.1:8765`, `Content-Type: application/json`.
Autorizace: hlavička `X-Bridge-Token`. Origin musí být v allowlistu.

### `GET /health`

```json
{"ok": true, "version": "0.2.0", "busy": false, "queue": 0, "engine": "ok"}
```

Používá extension při startu panelu. `engine: "missing"` znamená, že Stockfish
není k nalezení — panel to zobrazí místo obecné chyby.

### `POST /jobs`

```json
{"game_id": "abcd1234", "color": "white", "llm": false, "force": false}
```

| Pole | Povolené hodnoty | Default |
|---|---|---|
| `game_id` | `^[A-Za-z0-9]{8}$` | povinné |
| `color` | `white` \| `black` \| `both` | `white` |
| `llm` | bool | `false` |
| `force` | bool | `false` |

Odpovědi:

- `202` → `{"job_id": "...", "state": "queued", "dedup": null}`
- `202` s `"dedup": "<název souboru>"` → hra už má report, nic se nespouští
- `400` neplatné ID nebo barva
- `401` chybný token
- `403` cizí Origin
- `409` fronta plná (max 20)

### `GET /jobs/{job_id}`

```json
{"state": "queued|running|done|error",
 "result": {"game_id": "...", "file": "single_game_abcd1234_20261203_101500.json",
            "bytes": 33727, "elapsed_s": 32.3, "color": "white", "llm": false,
            "card": {"white": {"game_id": "abcd1234", "color": "white",
                               "result": "1-0", "acpl": 74.1, "accuracy": 90.2,
                               "phases": {"opening": [34.7, 2]},
                               "flags": {"total": 8, "blunder": 1, "mistake": 2,
                                         "inaccuracy": 5},
                               "top_error": {"ply": 31, "move": "O-O-O",
                                             "class": "blunder", "cp_loss": 900,
                                             "best": "Qxf7+"}}}},
 "error": null}
```

`card` je odvozený z `compact` (žádné nové schéma) a posílá se i u dedup
odpovědi, aby se karta zobrazila i pro už analyzovanou hru. Klíč je barva;
u `both` jsou v kartě dvě položky.

Polling každé 2 s. `done` je terminální, `error` nese `code` + `message`.

### `GET /games/{game_id}/timeline`

Sestaví `game_full` 1.0 z `data/game_cache/` a vrátí ho celý. Nic se
neukládá do `data/reports/` a schéma se nemění. Teplá cache = jen merge
(měřeno 1,15 s včetně startu subprocessu); druhé volání v rámci 300 s jde
z paměti bridge (měřeno 0,046 s). Studená cache dopočítá chybějící
perspektivu normální analýzou.

| Parametr | Význam |
|---|---|
| `?refresh=1` | obejde paměťovou cache bridge a merge zopakuje |
| token | `X-Bridge-Token` nebo `?token=` (stejný jako u ostatních endpointů) |

`400` neplatné ID, `401` token, `502` pipeline selhala (timeout / žádný JSON).

### `GET /files/{name}`

`200 application/json`, `Content-Disposition: attachment`. Slouží pouze ke
stažení; soubor už leží v `data/reports/`. `404` mimo tento adresář.

### Chování fronty

- Jeden worker, FIFO, jeden Stockfish. Dvě kliknutí = dva joby za sebou,
  nikdy paralelně.
- Subprocess timeout 900 s; překročení = `error: {"code": "timeout"}`.
- Dedup: report se použije jen tehdy, když skutečně odpovídá dotazu — musí
  obsahovat požadovanou perspektivu (`white`/`black`/`both`) a při `llm: true`
  nesmí být deterministický fallback. Jinak se spustí nová analýza. `force`
  dedup vypne úplně.

---

## 5. Extension

```
extension/
  manifest.json     MV3, pinned key (stabilní ID)
  background.js     token, POST, polling, downloads, resume po restartu SW
  content.js        staging ID, panel, detekce konce hry
  card.js           renderer karty (panel i popup)
  card.css
  panel.css
  popup.html/js     rychlé spuštění, karta, W/L/D, odkaz na křivku
  report.html/js    křivka hry z `game_full` 1.0
  options.html/js   vložení tokenu, volba default barvy
  icons/
```

**Oprávnění:** `storage`, `downloads`; `host_permissions` pouze
`http://127.0.0.1:8765/*`; `content_scripts` pouze `https://lichess.org/*`.

**Toky:**

1. **Staging (při načtení hry).** URL `/<8 znaků>` → `{id, ts, phase:"live"}`
   do `chrome.storage.local`, kruhový buffer 50 položek. ID je zachyceno dřív
   než hra skončí, takže zavřený tab už nic neztratí.
2. **Konec hry.** Detekce z DOM (result/status element) → `phase:"finished"`,
   badge + panel s tlačítkem.
3. **Analýza.** Panel → zpráva SW → `POST /jobs` → polling → `done` →
   `downloads.download({url, filename: "chess/<name>"})`.
4. **Resume.** `job_id` se ukládá do `chrome.storage`; po probuzení SW se
   polling obnoví. SW může kdykoli zemřít, fronta žije v bridge.
5. **Bridge neběží.** `fetch` selže → panel zobrazí přesný příkaz pro start,
   ne obecné „chyba".
6. **Karta.** `done` i `dedup` nesou `result.card`; panel i popup ho vykreslí
   (`card.js`) — verdikt, accuracy, ACPL, fáze, počty chyb, nejhorší tah.
7. **Křivka.** Popup/panel pošle `openReport` → nový tab s `report.html`,
   ten si vyžádá `GET /games/{id}/timeline` přes service worker a vykreslí
   SVG (markery chyb, seznam chyb, detail s FEN). Payload je White POV;
   stránka ho převádí do perspektivy hráče (viz §5.1).
8. **Počítadlo.** Po každém `done` se do `chrome.storage.local` (`games`,
   max 200) zapíše řádek z karty. Klíčem je ID hry, ne soubor: druhá
   analýza stejné hry řádek aktualizuje, ne duplikuje. Strana se ukládá
   z orientace desky v době analýzy; hry bez známé strany se do W/L/D
   nepočítají a jsou vidět jako samostatné číslo.

**Volba formátu:** panel nenabízí compact/full. Vždy `--format both`, rozhodnutí
až při injektáži — je zdarma (§2, řádek 4).

**Volba barvy:** z orientace šachovnice v DOM; pokud ji nelze přečíst, panel
nabídne dvě tlačítka. `both` je až poslední fallback, protože zdvojnásobí čas.

**LLM:** checkbox v panelu, default vypnuto. Zapnuto = `llm: true` v jobu.

### 5.1 Křivka a bilance — pravidla (v0.2.2)

Křivka i seznam chyb jsou UX vrstva extensionu; schéma `game_full` 1.0 ani
`compact` 2.9 se nemění. Pravidla, která nejsou vidět z kódu:

| Prvek | Pravidlo | Fallback |
|---|---|---|
| Perspektiva | Strana z orientace desky při analýze (`pov` v URL reportu) | `games.side` z historie → jediná dostupná analýza → bílý s explicitní poznámkou |
| Osa Y | Pravděpodobnost výhry **hráče** v % (0 = prohráváš, 100 = vyhráváš); legenda to říká slovy | hodnota z payloadu je White POV, `black` se převrací `1 − p` |
| Číselné hodnocení | **Vždy White POV**: `+` = výhoda bílého, `−` = výhoda černého. Nikdy se nepřevrací podle hráče. | `–`, když měření chybí |
| Ztráta tahu | `cp_loss` v pěšcích (bez znaménka, jde o velikost ztráty) | `mat` u mate sentinelu |
| Pořadí chyb | Chronologicky podle `ply`; tlačítka *předchozí / další* procházejí jen flagované tahy | prázdný stav vypíše „Žádná flagovaná chyba“ |
| Filtr strany | Segmenty *vše / moje / soupeř* (při neznámé straně *bílý / černý*); v grafu se druhá strana ztlumí | bez strany se zobrazí barvy |
| Kumulativní bilance | Unikátní hry podle ID; tlačítko *Reset počítadla* nastaví `cumulativeStart` a zobrazí datum | hry bez strany se počítají zvlášť |
| Session | `sessionStart` v `chrome.storage.local`; *Nová session* / *Ukončit*; zobrazuje datum i čas | bez session se zobrazí „neběží“ |
| ACPL dlouhodobě | Medián ACPL her se známou stranou, **jen při stejné engine politice/detektoru** (E1); trend = medián posledních 5 vs předchozích 5; matové hry zvlášť (E2) | rozdílná provenance → „ne porovnatelné“; méně než 4 hry → „málo dat“ |
| Typ hry | Bridge odvodí `speed` z `tc` podle 6 Lichess kategorií (E0: `limit + 40×increment`, hranice 30/180/480/1500/21600 s) | neznámý `tc` → bez filtru; `speed` není time-trouble metrika |
| Fázový profil | `phases_full{acpl, moves, flagged}` z `detailed.analysis.phase_stats`; ACPL vážený `moves`, ne jen flagované fáze (E5) | fáze bez flagu se zobrazí; při neporovnatelné provenanci jen počty |
| Otevírání ECO | `card.eco` z `detailed.game.opening_eco`, skupiny dle ECO s `n`, bilancí a mediánem ACPL (E6) | min. 2 hry na skupinu, max 6 skupin; bez ratingu/peerů |
| Rozdíl chyb | `flags_by_color` z karet obou barev, počty blunder/mistake/inaccuracy „moje vs soupeř“ (E3) | jen hry s analyzovanými oběma barvami; N<5 → „orientační“ |
| Kritické zlomy | Z timeline `win_prob_white_before/after`, práh 10 procentních bodů, top 5 (E4) | D43 hypotéza; `mate_missed` není v `game_full` 1.0 |
| Mini deska + eval bar | Statický DOM+SVG replay z `fen_before`, orientace POV, clamp ±1000 (E11) | žádné legální tahy, žlutá šipka = odehraný tah |
| Bridge SQLite | `data/analytics.db` + `/analytics/*` (E13, D52/D53) | metriky + výskyty existujících pattern ID, rebuildovatelné z reportů |

**Proč ne datová změna:** `game_full` už nese `eval_before/after_white_cp`,
`mover_color` a `cp_loss`; perspektivu hráče i White POV lze dopočítat.
`speed` je odvozené pole v `result.card`, ne nová verze schématu.

**Naměřeno na 24 JSONech** (`C:\Users\PC\Downloads\chess\`, stav 2026-12-04;
26 perspektivních bloků = 22 single + 2×2 both): všechny mají
`pipeline.analysis = complete`, `partial = false`, `unanalyzed_plies = []`
a `status = degraded` pouze kvůli `llm.reason = llm_disabled`.

**Kalibrační omezení, která mění interpretaci karet:**

- `summary.phases[phase]` je `[acpl, flagged_count]`, **ne** `[acpl, move_count]`
  (`schemas/single_game_v2_compact_2.9.json:947`). Fáze bez flagu se v kartě
  nevykreslí — agregace fází z karty je selektivní na chyby.
- Mate sentinely kontaminují 3/26 bloků: `KF8OroDw` ACPL 786,6 (95 % ztráty
  z 5 matových flagů), `UeJgjR4S` 614,1, `4Yxg9KDi` 213,6. Bez nich je ACPL
  `KF8OroDw` 36,5. 11 flagů ≥9000 cp tvoří 79,4 % všech cp_loss v korpusu.
- `summary.src` má 4 varianty (`d14n150k_h64_live` 11, `h128` 10, `h256` 3,
  `hash_unknown_cache` 2). ACPL napříč nimi není bez K0 korekce srovnatelné
  (GT-072/P57); `hash_unknown_cache` je navíc podezřelý z GT-106/P97 degradace.
- V korpusu jsou jen `120+1` (bullet, 10×) a `180+2` (blitz, 16×); rapid,
  klasická i time-trouble metriky jsou **nezkalibrované**.
- `date`, `eco`, `src`, `detector_version`, `engine_timeouts` a per-color ACPL
  se do `games` historie neukládají; trend v kartě je tedy seřazený podle
  času analýzy (`ts`), ne podle data hry.


---

## 6. Bezpečnost

| Vrstva | Opatření |
|---|---|
| Síť | bind výhradně `127.0.0.1`, žádné `0.0.0.0` |
| Autentizace | 32B token v `data/bridge_token` (gitignored), vytvořen při prvním startu |
| Origin | allowlist `https://lichess.org`, `https://www.lichess.org`, `chrome-extension://<pinned-id>`; jiné → 403 |
| Vstup | `game_id` regex, `color` enum, `force`/`llm` bool |
| Soubory | `^[A-Za-z0-9._-]+\.json$` + `realpath` musí zůstat uvnitř `data/reports/` |
| Fronta | max 1 běžící job, max 20 ve frontě, timeout 900 s |
| Tajemství | token nikdy v repu; extension ho drží jen v `chrome.storage.local` |

Chrome dokumentace výslovně varuje, že content script sdílí renderer s cizí
stránkou, a proto musí být `sender.origin` validován. Proto token drží service
worker, ne content script: stránka se k němu nedostane ani přes injektovaný skript.

---

## 7. Fáze a acceptance criteria

| Fáze | Obsah | Acceptance | Odhad |
|---|---|---|---|
| **0** | ověření exportu a CLI cesty | hotovo (§2) | — |
| **1** | `bridge.py` + `test_bridge.py` | `curl` POST → 202, GET → done, soubor servírován; chybný token 401; cizí Origin 403; neplatné ID 400; druhý request čeká ve frontě; dedup vrací existující soubor | 2–3 h |
| **2** | MV3 extension | anonymní hra: badge při konci, klik → soubor v Downloads i v `data/reports/`; bridge down → konkrétní chyba; zavřený tab po stagingu → hra zůstává analyzovatelná; restart prohlížeče → resume | 4–6 h |
| **3** | multiplatformní balení | PyInstaller + bundlovaný Stockfish, Safari konverze | samostatný projekt |

Fázi 1 lze otestovat bez prohlížeče a teprve pak pustit fázi 2. Extension
nezískává žádnou výhodu z toho, že vznikne dřív.

---

## 8. Rešerše analogických řešení

### 8.1 Dvě rodiny mostů

| Přístup | Kdo to používá | Cena |
|---|---|---|
| localhost HTTP | Zotero Connector (port 23119) | token + Origin, žádná instalace do OS |
| native messaging | KeePassXC, 1Password | registr / per-OS manifest, 1MB limit, binárka |

Zotero je přímý precedens: extension mluví s desktopovou aplikací přes lokální
HTTP server a veškerou komunikaci iniciuje connector, server nikdy nevolá
prohlížeč sám. Přesně tento tvar má i náš bridge — pasivní server, klient se ptá.

Native messaging dokumentace potvrzuje cenu, kterou nechceme platit: na Windows
registrový klíč `HKCU\Software\Google\Chrome\NativeMessagingHosts\<name>`,
na macOS a Linuxu jiné adresářové cesty, manifest s absolutní cestou k binárce,
limit 1 MB na zprávu a ruční správa `allowed_origins`. Pro nástroj, který se
má přesouvat mezi notebooky, je to trvalý zdroj poruch.

### 8.2 Proč job-based a ne jeden request

Dokumentace životního cyklu MV3 service workeru uvádí tři relevantní limity:
30 s nečinnosti, 30 s na doručení `fetch` odpovědi, 5 min na jedno zpracování
eventu. Naměřených 32,3 s leží přesně za druhým limitem — synchronní varianta
by spolehlivě padala na pomalejších hrách nebo vyšší hloubce.

Job-based návrh tyto limity obchází: `POST` se vrátí za milisekundy, každý
poll obnoví idle timer a celý cyklus zůstává pod 5min stropem. Zároveň to řeší
nezávislý problém — uživatel může zavřít tab a job v bridge doběhne.

### 8.3 Proč `downloads` a ne přímý zápis

Extension nemá přístup k souborovému systému a ani by ho mít neměla. Soubor
vzniká v bridge (kanonické místo `data/reports/`), do prohlížeče se dostane
přes `chrome.downloads.download({url, filename, conflictAction})`, které
vyžaduje jen `downloads` oprávnění. Uživatel tak má soubor na obou místech
a pipeline zůstává jediným vlastníkem dat.

### 8.4 Co v rešerši chybí

Nenašel se veřejný projekt, který by dělal přesně tohle pro anonymní Lichess
hry. Existující nástroje se soustředí na hromadnou analýzu vlastního účtu
(poller, který anonymní hru nikdy neuvidí). To je zároveň potvrzení, že mezera
je reálná, i riziko, že si okrajové chování Lichess DOM musíme ověřit sami.

### 8.5 Outprep — šachový monorepo jako UX referenční zdroj (2026-12-05)

Read-only průzkum `_github/outprep` (Next.js, `chess.js`, `react-chessboard`,
Stockfish WASM, `engine`/`fide-pipeline`/`harness`). Jen konvence a vzory,
ne kód k importu:

| Vzor | Zdroj | Adaptace pro extension |
|---|---|---|
| DOM grid + inline SVG figury + SVG vrstva šipek, bez canvasu a remote sprites | `outprep/src/components/ChessBoard.tsx:651-683`, `node_modules/react-chessboard/dist/index.esm.js:4555,5179-5205,5382-5389` | statická deska z `fen_before`, žádná nová knihovna (E11) |
| Eval bar: clamp ±1000, `whitePct = 50 + cp/1000·50`, mat `M<n>` od |cp|≥29000, převrácení dle orientace | `outprep/src/components/analysis-shared.tsx:57-98` | eval bar vedle desky; číslo zůstává White POV (D50) |
| Best (zelená) / exploit (červená) šipka, `data-ply` a klávesy ←→/Home/End | `AnalysisCard.tsx:236-262`, `GameReplay.tsx:203-245` | E12; `best` je SAN, šipku kreslíme jen z `uci` |
| FEN normalizace (drop halfmove/fullmove) a trie s `count`/`winRate` | `packages/engine/src/opening-trie.ts:9-13,25-145` | studijní dotazy nad SQLite (E13), NE pro detekci nových patternů (D53) |
| Seedovaný PRNG, `gitCommit` + resolved config v results, `NaN` místo 0 pro chybějící data | `packages/harness/src/seeded-random.ts`, `version.ts`, `metrics.ts` | auditovatelnost finálních agregací (E8) |

**Nekopyrovat:** remote explorer, `Math.random()`, globální RNG patch,
`sessionStorage`, `execSync`/`unzip`/`rm -rf`, `.env` v pipeline. Čtyři odlišné
klasifikační prahy repa nejsou konvence — vybrat jeden. E2E failure byly
způsobené chybějícím Playwright chromium binary, ne logikou.

---

## 9. Rizika

| Riziko | Dopad | Mitigace |
|---|---|---|
| ID se ztratí zavřením tabu | hra nevratně pryč | staging při načtení, ne při konci |
| Analýza > 30 s | pád synchronního requestu | job + polling (§4) |
| SW usne mezi polly | ztracený výsledek | `job_id` v `chrome.storage`, resume |
| DOM selektor pro konec hry se změní | panel se neukáže | fallback: tlačítko je vždy dostupné, jen bez auto-detekce |
| Orientace boardu přečtená špatně | report z pohledu soupeře | dvě tlačítka jako fallback, `both` jako poslední |
| Cizí web posílá POST na localhost | zneužití pipeline | token + Origin allowlist |
| Dvojí klik | dvě analýzy | fronta + dedup |
| Lichess omezí export anonymních her | celý koncept padá | ověřeno dnes (§2); při změně se rozbije jen fetch, ne bridge |

---

## 10. Multiplatformní realita

| Cíl | Stav |
|---|---|
| Windows / macOS / Linux | bridge bez změn, liší se jen cesta ke Stockfish |
| Chrome, Edge, Brave | MV3 nativně |
| Firefox 109+ | MV3, stejný kód, jiný manifest klíč |
| Safari (macOS, iOS) | konverze přes `safari-web-extension-converter` |
| Chrome na Androidu | **nelze** — extension se nespustí |

„Univerzální" tedy reálně znamená desktop ve třech OS plus Safari na iOS.
Mobilní Chrome potřebuje jinou architekturu (share-sheet do companion app),
což je mimo tento plán.

---

## 11. Mimo rozsah

- Automatická analýza bez kliknutí (privacy a zbytečné zatížení).
- Změny schémat, detektoru, promptů — add-on je pouze rozhraní.
- Cloud, synchronizace mezi zařízeními.
- Hromadná analýza rated her (tu už řeší poller / cross-game tooly).
- LLM narativ jako default.

---

## 12. Rozhodnutí (D49 registrovaná 2026-12-04)

**D49:** Browser add-on je kanonická cesta zachycení anonymních her.
Bridge je výhradně localhost, chráněný tokenem a Origin allowlistem. ID se
stageuje při načtení hry, ne při konci. Add-on nemění žádné schéma
(compact `2.9`, detailed `1.2`, `game_full 1.0`) ani chování pipeline.
Registrace: `AUDIT_INTEGRATION` §16.3.

---

## 13. Stav implementace (2026-12-03)

| Fáze | Stav | Důkaz |
|---|---|---|
| 0 | hotovo | §2, měření na této stanici |
| 1 | hotovo | `scripts/bridge.py`, 38 testů v `tests/test_bridge.py` |
| 2 | hotovo | `extension/` (manifest, background, content, card, popup, report, options) |

**Fáze 1 — akceptace end-to-end** (bridge na portu 8799, hra `y4pD79fZ`):

| Krok | Výsledek |
|---|---|
| `GET /health` | 200, `{"ok": true, "version": "0.1.0"}` |
| `POST /jobs` bez tokenu | 401 |
| `POST /jobs` s tokenem | 202, job přijat |
| dokončení | `done` za 9,5 s, 12 534 B |
| `GET /files/<name>` | 200, `compact.v = 2.9`, `detailed.schema_version = 1.2` |
| druhý `POST` stejné hry | 202, `dedup = <soubor>`, žádný nový běh |

**Fáze 2 — co je hotové:** staging ID při načtení hry (kruhový buffer 50),
panel s volbou perspektivy a LLM, polling jobu, automatické stažení do
`Downloads/chess/`, resume přes `chrome.storage` (bridge je zdroj pravdy),
options page s testem připojení, popup (`popup.html` + `popup.js`) s tlačítkem
*Analyzovat*, a vstřikování content scriptu do tabu otevřeného před instalací
(`chrome.scripting`).

**Nález z prvního nasazení (2026-12-03):** uživatel otevřel
`lichess.org/game/VS5sTzCFMUin` — adresa nese 12 znaků, platné ID je prvních
osm (`VS5sTzCF`). Detekce proto bere prvních 8 znaků, toleruje `/game/` i
`/<id>/<barva>` a ignoruje rezervované routy (`/training`, `/analysis`, …).
Analýza `VS5sTzCF` (obě perspektivy) doběhla za 21,2 s, 63 167 B.

**Co zůstává neověřené:** `downloads.download`, vstřikování do už otevřeného
tabu a DOM selektory pro konec hry lze ověřit jen v reálném prohlížeči —
unit testy je nepokryjí. První anonymní hra je zároveň jejich testem.

### 13.1 v0.2.0 — karta, timeline, křivka (2026-12-03)

| Vrstva | Co přibylo | Důkaz |
|---|---|---|
| Bridge | `result.card` z `compact`; `GET /games/{id}/timeline`; dedup podle perspektivy a LLM | `tests/test_bridge.py` 38/38 |
| Karta | `extension/card.js` + `card.css`, používá panel i popup | render ověřen v Chromiu, 0 chyb v konzoli |
| Popup | karta, W/L/D z `chrome.storage` (`games`), tlačítko *Křivka* | render ověřen, 5 karet / 3 verdikty |
| Křivka | `extension/report.html` + `report.js`, SVG z `game_full` 1.0 | 36/36 půltahů, 13 markerů, 0 chyb v konzoli |

**Naměřené hodnoty timeline** (hra `hLnnZADe`, obě perspektivy v cache):

| Volání | Čas | Výsledek |
|---|---:|---|
| první (start subprocessu + merge) | 1,15 s | 36/36 plies, `status: complete`, 21 163 B |
| druhé (paměťová cache bridge, TTL 300 s) | 0,046 s | stejný payload |

Studená cache není znovu měřená: podle §2 stojí jedna perspektiva 32,3 s,
obě 65,8 s, takže první otevření křivky u neanalyzované hry trvá v tom řádu.
`/timeline` běží mimo job frontu, ale cold merge serializuje zámek bridge —
dvojklik na *Křivku* nespustí dvě analýzy; druhé volání počká a pak už jen
přečte paměťovou cache. Fronta jobů tím ale není blokovaná.

**Karta — pravidla, která nejsou vidět z kódu:**

- Fáze s nulovým počtem tahů se nevykresluje (`endgame: [0.0, 0]` by jinak
  ukázal nulový ACPL jako reálné číslo).
- U `both` karta obsahuje obě barvy a popup je vykreslí obě; počítadlo W/L/D
  takovou hru přeskočí, protože report neříká, za kterou stranu uživatel hrál.
- Karta se posílá i u dedup odpovědi, takže druhé kliknutí není prázdné.

**Co zůstává neověřené:** skutečné načtení `report.html` jako extension stránky
(vyžaduje reload rozšíření v `chrome://extensions`) a vzhled karty v panelu na
živé lichess stránce. Obojí je statické HTML/CSS bez síťové logiky, takže riziko
je v rozvržení, ne v datech.

### 13.2 v0.2.1 — perspektiva hráče, bilance, pořadí chyb (2026-12-03)

| Vrstva | Co přibylo | Důkaz |
|---|---|---|
| Perspektiva | `report.js` převádí křivku, `stav` i ztrátu do POV hráče; strana z URL → historie → jediná analýza → explicitní default | harness: known / inferred / unknown, 0 chyb v konzoli |
| Bilance | `report.html` má kumulativní W/L/D (unikátní hry) a session s `sessionStart`; `background.js` dedupuje historii podle ID | harness: 8 her → 6–1–0, session 3–0–0 |
| Chyby | Chronologické pořadí + *předchozí / další* v detailu; `stav` u každého řádku | 13 flagovaných tahů seřazeno 4., 5., 8…, 9., … |
| Osa Y | Textová legenda „nahoře = vyhráváš, dole = prohráváš“ a popis osy v hlavičce panelu | screenshot renderu |
| Karta | Strop fází 200 ACPL + `acc_warning` (mate sentinely) | `KF8OroDw`: ACPL 786,6, warning `contains_mate_level_outlier` |

**Ověření dat:** 13 nových JSONů v `C:\Users\PC\Downloads\chess\`, 15 bloků
(11 single, 2 both), vše `compact` 2.9 / `detailed` 1.2, `analysis = complete`,
`partial = false`, `unanalyzed_plies = []`; `status = degraded` je jen
`llm_disabled`, ne chyba enginu.

**Omezení, které zůstává:** u `both` bez známé orientace desky nelze stranu
hráče určit; stránka to přizná a použije bílého. Historické záznamy bez
`side` se do W/L/D nepočítají.

### 13.3 v0.2.2 — White POV, reset, filtr stran, ACPL trend, typ hry (2026-12-03)

| Vrstva | Co přibylo | Důkaz (harness / test) |
|---|---|---|
| White POV | `evalText()` už nepřevrací znaménko; `stav` je vždy `+` bílý / `−` černý, křivka zůstává POV hráče | 4.Nf3 v `hLnnZADe`: `stav −0,19`, konečné `+7,84` |
| Reset bilance | `cumulativeStart` v `chrome.storage.local`, tlačítko *Reset počítadla*; datum zahájení u kumulativní i session | reset → `0 her · od 3. 12. 2026 20:12` |
| Filtr stran | Segmenty *vše / moje / soupeř*; při neznámé straně *bílý / černý*; v grafu se druhá strana ztlumí | `vše (13)`, `moje (7)`, `soupeř (6)`; filtr 6 řádků, 6 ztlumených bodů |
| ACPL dlouhodobě | Medián + trend (medián posledních 5 vs předchozích 5) + sparkline z historie | 7 her → medián 29,1, trend −45,9 |
| Typ hry | Bridge `speed` z `tc` (bullet/blitz/rapid/classical); select filtruje bilanci i ACPL | `180+2` → blitz; blitz filtr 5 her / 3–1–0 |
| Karta | `speed` v metadatech karty | `tests/test_bridge.py` 38/38 |

**Naměřené hodnoty (harness, syntetická data):** 13 flagovaných tahů, 7× černý
/ 6× bílý (hráč černý); kumulativně 8 her → 6–1–0, session 3–0–0; sparkline
1 path, 0 chyb v konzoli. Bridge testy 38/38. Nejde o korpus v
`C:\Users\PC\Downloads\chess\` — ten má 24 souborů / 26 bloků a je rozebraný
v §5.1.

**Deployment:** manifest `0.2.2`; bridge restart + reload extension.

### 13.4 Výzkumné kolo 2026-12-04 — vstup do E-tracku

Hloubkový research (docs, 24 JSONů / 26 bloků, veřejné Lichess repos a API)
vytvořil v `03_ASPIRATIONAL_ROADMAP.md` nový **E-track** (E0-E10) a decisiony
**D49-D51** v `AUDIT_INTEGRATION` §16.3. Pro rozhraní z toho plynou tři opravy
budoucího chování, **ne změna současného kódu**:

1. ACPL napříč hrami je třeba filtrovat podle `src`/depth/hash/detector verze
   (D51). V době výzkumu karta provenanci neukládala; E1 v §13.5 to opravuje.
2. `speed` byl hrubý 4košový odvoz; Lichess `Speed.scala` definuje 6 kategorií
   (`limit + 40×increment`, 30/180/480/1500/21600 s) — E0 v §13.5 sjednocuje.
3. Lichess klasifikace vychází z rozdílu win chances (0.3/0.2/0.1) a accuracy
   je exp výraz, ne `internal_cp_linear` — stínové metriky smí být jen vedle
   kanonických, nesmí je nahradit (E9).

### 13.5 v0.2.3 — E0/E1/E2 (2026-12-04)

| Položka | Co se změnilo | Důkaz |
|---|---|---|
| E0 | `speed` má 6 kategorií dle `Speed.scala` (`ultra_bullet`, `bullet`, `blitz`, `rapid`, `classical`, `correspondence`); select v reportu i karta | parametrizovaný test 7 TC, bridge **46/46** |
| E1 | `result.card` nese `engine_policy`, `depth`, `hash_mb`, `threads`, `engine_timeouts`, `evaluation_errors`, `detector_version`, `acc_method`; `games` je ukládá. Při rozdílné provenanci ACPL karta píše „ne porovnatelné“ a netrenduje | harness `mixed` → 2 politiky / `–`, `missing` → 1 bez provenance / `–` |
| E2 | `result.card` nese `mate_flags`; matové hry se z ACPL agregace vyčleňují | harness `mate` → medián 6 her, „1 matových odděleno“; `KF8OroDw` 5 matů |

**Gates:** pytest **643 passed** / 18 deselected; bridge 46/46; ruff čistý;
mypy 0/75; `verify_docs_trimming.py` PASS; 0 chyb v konzoli ve 7 harness
variantách. Schémata `compact 2.9`, `detailed 1.2`, `game_full 1.0` beze změny —
vše jsou aditivní pole odvozené karty a lokálního storage.

**Deployment:** manifest `0.2.3`; bridge restart + reload extension.

### 13.6 v0.2.4 — E5/E6 (2026-12-04)

| Položka | Co se změnilo | Důkaz |
|---|---|---|
| E5 | Karta nese `phases_full{acpl, moves, flagged}` z `detailed.analysis.phase_stats`; report má panel *Fázový profil* s ACPL váženým počtem tahů a součty `n her / tahů / flagů`. Fáze s 0 flagů už není zahozena. | harness `known`: zahájení 12,0 / 80 tahů / 8 flagů; střední 28,0; koncovka 44,0 / 48 tahů |
| E6 | Karta nese `eco`; report má panel *Otevírání podle ECO* s bilancí a mediánem ACPL pro skupiny s min. 2 hrami | harness: C42 4 hry / 4–0–0 / ACPL 27,1; C31 2 hry / 2–0–0 / 49,3 |
| Gate | Oba panely respektují speed filtr, kumulativní okno a D51 provenanci | `mixed`: ACPL „–“, zobrazeny jen počty; 0 chyb v konzoli |

Schéma beze změny; `phases_full` a `eco` jsou aditivní pole odvozené karty.
Gates: pytest 643 passed / 18 deselected, bridge 46/46, ruff/mypy clean.

**Deployment:** manifest `0.2.4`; bridge restart + reload extension.

### 13.7 v0.2.5 — E3/E4 (2026-12-04)

`impact_counts` a `flags_by_color` v kartě/storage; panel *Rozdíl chyb* a
*Kritické zlomy* (práh 10 pp). E3 bez `game.result` leakage, E4 jako D43
hypotéza. Ověřeno: 5 her s oběma barvami (+5 hrubek), 4 zlomy (max 31 pp).

**Deployment:** manifest `0.2.5`.

### 13.8 v0.2.6 — E11/E12/E13 (2026-12-05)

DOM+SVG deska z `fen_before`, žlutá šipka, SQLite v bridge (`/analytics/*`,
auto-ingest). D52/D53: žádná změna schémat, DB rebuildovatelná. Ověřeno
`tests/test_analytics_db.py` 3/3 a harnessem (64 polí, orientace h1/a8).

**Deployment:** manifest `0.2.6`; bridge `0.3.0`.

### 13.9 v0.2.7 — polish dashboardu (2026-12-05)

- První panel nese plný název zahájení, ECO, `tc`, speed, datum, výsledek;
  šachovnice 320 px s Cburnett figurkami (CC BY-SA 3.0, `pieces.js`).
- Eval bar: bílý = výhoda bílého, černý = černého (bez POV inverze).
- Zlomy: „tvá chyba / soupeřova chyba / …“, jednotka `p.b.`; „Křivka“ → „Analýza“.
- Snapshoty: 64 polí, h1/a8, `+7,84` → 98,9 % bílého, 0 chyb.

**Deployment:** manifest `0.2.7`; bridge restart + reload extension.

### 13.10 v0.2.8 — opravy a hloubka (2026-12-06)

- Klávesy ← →/Home/End, výraznější detail, KPI nahoře. Šachovnice: 8 řádků
  po 1fr, resize tahem (`boardSize` 240–520 px).
- Mini desky u zlomů, `mate_plies` v kartě, fallback „soupeř neanalyzován“.
- Auto JSON (OFF) + depth d8–d20 (d14); dedup dle `report_depth`. Inflexe d14:
  219× d14, 1× d12, GT-072 171 cp d12/d14; >16 experimentální.
- Toast/popup: ACPL + accuracy; „Export JSON“ vs „Analýza hry“.

**Deployment:** manifest `0.2.8`; bridge `0.3.1`; restart + reload.

### 13.11 v0.2.9 — validace extension (2026-12-07)

- 50 JSON, ACPL median 42,8.

**Deployment:** manifest `0.2.9`.

### 13.12 v0.2.10 — audit (2026-12-11)

Karta 13/11 px, „nej.“, `p.`. Eval bar = `win_prob_white_after`, E9 stín.
Status před kartou, `aria-live`, fronta/timeout, modrá šipka, NOTICE.

**Deployment:** manifest `0.2.10`.

### 13.13 v0.3.2 / 0.2.11 — druhý audit (2026-12-11)

- `LcbCard.line`: strana, ACPL, přesnost (int.), i both.
- Auto JSON = job (busy, poll, Auto:, resume); bez orientace skip.
- Win% bílého; 16 labelů; aria-label; ←→ od flagu.
- Cross-game v „Napříč hrami“ pod jádrem.
- `POST /files/ticket`: jednorázový ticket 60 s, bez tokenu v URL. Bridge `0.3.2`.

**Deployment:** reload extension `0.2.11`.

### 13.14 v0.4.0 — skokový versioning bump (2026-12-21)

Extension manifest **`0.4.0`** (předtím `0.3.0`) a bridge **`0.4.0`** (předtím
`0.3.4`), protože od `1abbac2` přibyly feature commity bez bumpu: UI report
flow/HUD/grafy (`82158df`, `0f99012`, `1faa29d`), klikací tahy v narativu a ECO
z DB (`60f598b`), `piece_reads` chip `(PV)` bez overlaye na statické desce
(`0cea379`, `9c7f38d`), depth plumbing timeline/narace (`9c7f38d`), analytické
endpointy a force refresh bridge. Minor bump bez změny schémat.

**Gate:** `scripts/verify_bridge_version.py --base origin/main` - každá změna
`scripts/bridge.py` nebo `extension/**` musí bumpnout odpovídající verzi a uvést
ji v `CHANGELOG.md`; bez `--base` kontroluje necommitnuté změny proti `HEAD`.

### 13.15 v0.4.1 - N1 identita narrativní cache (2026-12-21)

Bridge **`0.4.1`** (extension beze změny `0.4.0`): `narratives` v `analytics.db`
ukládá verzovanou identitu (contract/prompt/fact-pack variant+hash/validator,
`analysis_run_id`, `engine_policy`, `depth`, `cache_identity`); starší DB se
migrují aditivně. DB cache i report fallback bez aktuální identity se odmítnou
a narace se vygeneruje znovu; `refresh=1` zůstává force refresh. Detailed výstup
nově nese aditivní `llm.narrative_identity`.

### 13.16 v0.4.2 / ext 0.4.1 - N1b LLM opt-in při cache miss (2026-12-21)

Bridge **`0.4.2`**, extension **`0.4.1`**: otevření reportu jen zobrazí uloženou
naraci (DB cache nebo report se stejnou identitou). Při cache miss bridge vrátí
`200 status=not_generated, source=none, cache_hit=false, opt_in_required=true`
a LLM providera nezavolá. Generování je výslovná akce uživatele: `generate=1`
(vygeneruje jen při miss, platnou cache reuse) nebo `refresh=1` (force refresh);
v UI tlačítko „Vygenerovat rozbor“, resp. „Vygenerovat znovu“, s vysvětlením, že
klik odešle tahy a fakta hry externímu LLM. Export `.md` je skrytý, dokud narace
neexistuje.

### 13.17 ext v0.4.2 - složky reportů a auto-save LLM rozboru (2026-12-21)

Extension **`0.4.2`** (bridge beze změny `0.4.2`): `downloads.js` sanitizuje relativní
složku ve Stahování (`chess` výchozí). Nastavení přidává `jsonDir` a `mdDir`; JSON
reporty se stahují do `jsonDir` (dedupe podle cesty). LLM rozbor se po načtení vždy
automaticky uloží do `mdDir` jako `analyza_<id>_<barva>_d<hloubka>.md` (`overwrite`,
identický obsah se neopakuje; „Uložit .md“ vynutí uložení) a meta řádek ukáže cestu.

## 14. Zdroje

- Chrome native messaging — registr, per-OS cesty, 1MB limit, `allowed_origins`:
  https://developer.chrome.com/docs/extensions/develop/concepts/native-messaging
- Chrome service worker lifecycle — 30 s idle, 30 s fetch, 5 min request:
  https://developer.chrome.com/docs/extensions/develop/concepts/service-workers/lifecycle
- Chrome downloads API — `download`, `filename`, `conflictAction`:
  https://developer.chrome.com/docs/extensions/reference/api/downloads
- Zotero Connector — lokální HTTP server na portu 23119, komunikaci iniciuje
  výhradně connector:
  https://github.com/zotero/zotero-connectors
- Lichess export PGN podle ID (ověřeno empiricky, §2):
  https://lichess.org/game/export/{gameId}
- Lichess API spec (version 2.0.185, 2026-12-04): https://lichess.org/api
  a https://github.com/lichess-org/api/blob/master/doc/specs/lichess-api.yaml
- Lichess úroveň/klasifikace a accuracy (2026-12-04): https://lichess.org/page/accuracy
- lila — `winningChances.ts`, `Advice.scala`, `AccuracyPercent.scala`, `nodeFinder.ts`:
  https://github.com/lichess-org/lila
- scalachess — `eval.scala`, `Speed.scala`: https://github.com/lichess-org/scalachess
- LichessNeo (prior art pro „Debrief“): https://github.com/theophile-wallez/LichessNeo
- MV3 remotely hosted code (JS/WASM):
  https://developer.chrome.com/docs/extensions/develop/migrate/remote-hosted-code.md.txt
- outprep — šachové UX a harness (read-only reference, 2026-12-05):
  `C:\Users\PC\Documents\Repozitar_Dev\_github\outprep\` (README.md,
  `src/components/analysis-shared.tsx`, `packages/engine/src/opening-trie.ts`,
  `packages/harness/README.md`)
