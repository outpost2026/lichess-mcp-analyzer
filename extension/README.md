# Lichess Coach Bridge — extension

MV3 rozšíření, které zachytí ID hry na lichess.org a pošle ho lokálnímu
bridge (`scripts/bridge.py`). Funguje pro anonymní i rated hry, protože ID
čte z URL, ne ze seznamu her účtu.

## Instalace

1. Spusť bridge: `python scripts/bridge.py` (musí běžet, dokud analyzuješ).
2. Zjisti token: `python scripts/bridge.py --print-token`.
3. `chrome://extensions` → zapni *Developer mode* → *Load unpacked* → vyber
   tuto složku (`extension/`).
4. Klikni na ikonu rozšíření → vlož token → *Uložit* → *Otestovat připojení*.

## Použití

1. Hraj hru na lichess.org (anonymně i na účtu).
2. Při načtení hry se ID samo uloží — zavřením tabu už nic neztratíš.
3. Klikni na ikonu: popup ukáže ID, barvu, LLM, *Auto JSON* a hloubku d8–d20
   (výchozí d14). *Export JSON* spustí vyhodnocení; stejně ovládá panel.
4. *Auto JSON* je výchozí VYPINUTÉ; po zapnutí vyhodnotí každou skončenou hru
   na pozadí. Hloubka >14 je experimentální (časově náročná).
5. JSON se uloží do `data/reports/` a zároveň se stáhne do `Downloads/chess/`.
6. Po dokončení toast/popup ukáže **ACPL + accuracy** (ne pravděpodobnost výhry)
   a kartu s verdiktem, fázemi a nejhorším tahem.
7. *Analýza hry* otevře `report.html` — koučinkový dashboard. Panel
   *Trenérský rozbor* při otevření zobrazí jen uloženou naraci; pokud žádná
   není, LLM se sám nezavolá a rozbor se vygeneruje až po kliknutí na
   „Vygenerovat rozbor“ (odešle tahy a fakta hry externímu LLM providerovi).
   „Vygenerovat znovu“ stávající rozbor vynutí přes `refresh=1`.
   V Nastavení lze zvolit relativní složky ve Stahování pro JSON reporty a MD
   reporty LLM rozboru (výchozí `chess`). LLM rozbor se po načtení **neukládá
   automaticky**; stáhne se jako `analyza_<id>_<barva>_d<hloubka>.md` až po
   kliknutí na tlačítko „Uložit .md“.

## Karta a analýza

Karta se počítá v bridge z `compact` bloku (`result.card`) a posílá se
i u dedup odpovědi, takže se zobrazí i pro už vyhodnocenou hru.

Vyhodnocení engine se bere z `game_full` 1.0 (`GET /games/{id}/timeline`). Bridge ho
sestaví z `data/game_cache/`; pokud v cache chybí jedna perspektiva, dopočítá
ji (studený start ~30 s, teplý ~1 s). Osa Y je pravděpodobnost výhry hráče
v procentech (nahoře = vyhráváš); strana se bere z orientace desky v době
analýzy (`pov` v URL, jinak z historie `games`). Když ji nezná, řekne to
a použije bílého — nikdy nepředstírá, že ví, za koho jsi hrál.

Číselné hodnocení je naopak **vždy White POV**: `+` = výhoda bílého,
`−` = výhoda černého. Každý flagovaný tah ukazuje `stav` po tahu a ztrátu
v pěšcích; seznam jde chronologicky a tlačítky *předchozí / další*.
Segmenty *vše / moje / soupeř* filtrují vlastní a soupeřovy chyby (při
neznámé straně *bílý / černý*). Select *Typ hry* filtruje bilanci i ACPL
podle 6 Lichess kategorií (`limit + 40×increment`: ultra bullet, bullet,
blitz, rapid, klasická, korespondenční).

Popup drží bilanci W/L/D v `chrome.storage.local` (klíč `games`, max 200).
Kumulativní bilance počítá unikátní hry (podle ID, ne podle souboru) a jde
resetovat tlačítkem *Reset počítadla* — od té chvíle se zobrazuje i datum
zahájení (`cumulativeStart`). Session se zapíná a vypíná v `report.html`;
její začátek (`sessionStart`) přežije zavření tabu a zobrazuje se datum i čas.
Karta *ACPL dlouhodobě* ukazuje medián, trend posledních 5 vs předchozích 5
a sparkline — **jen pokud mají hry stejnou engine politiku a detektor**. Při
rozdílu napíše „ne porovnatelné“ a trend neukáže. Hry s matovými sentinely
(výstraha `contains_mate_level_outlier`) jsou z agregace vyčleněné zvlášť.
Dva panely pod statistikami ukazují *Fázový profil* (ACPL vážený počtem tahů,
včetně fází bez chyb) a *Otevírání podle ECO* (bilance a medián ACPL, min. 2
hry). Oba respektují filtr typu hry a kumulativní okno.
Panel *Rozdíl chyb* porovnává počty hrubek, chyb a nepřesností moje vs soupeř,
ale jen u her, kde byly analyzovány obě barvy (N<5 je označeno jako orientační).
Panel *Kritické zlomy* ukazuje největší skoky pravděpodobnosti výhry (práh 10
procentních bodů) se směrem vůči hráči; je to hypotéza (D43) a `game_full` 1.0
neobsahuje `mate_missed`, takže se u jednotlivých tahů nevykazuje.
V panelu *Vývoj hry* je vedle křivky šachovnice s legálním ověřením tahů
(modrá = odehraný tah, zelená = nejlepší tah enginu, zlatá = gambit z knihy) a
svislý eval bar; číslo evalu zůstává White POV, deska se jen otáčí podle hráče.
Detekovaná gambitová linie (`game.repertoire_matches`) je označená v hlavičce
hry a její gambitový tah se nepočítá mezi chyby. V panelu pod detailem je
výchozí *Linie enginu*; tlačítko *Průběh hry* přepne na přesný průběh partie
(šipky vlevo/vpravo krokují všechny tahy, na flagovaných tazích se ukáže
zelená šipka best tahu a měřená PV).
Bridge navíc udržuje `data/analytics.db` (`/analytics/ingest`, `/analytics/summary`,
`/analytics/patterns`, `/analytics/games`, `/analytics/openings`, `/analytics/phases`,
`/analytics/game`) jako dlouhodobou analytickou vrstvu nad odvozenými metrikami,
výskyty existujících pattern ID a fázovým profilem (D52/D53). Sekce *Otevírání
podle ECO* zobrazuje vedle aktuálního okna i perzistentní statistiky z DB, které
přežijí novou session i reset her.
 Hry bez známé strany se do bilance nepočítají a jsou vidět jako
samostatné číslo. Počítadlo je jen o analyzovaných hrách, ne o všech
odehraných — anonymní hry nejde dohledat zpětně.

Po prvním načtení rozšíření (nebo po jeho reloadu) nemá už otevřený tab
content script. Popup ho do tabu sám vstříkne, takže obnovení stránky není
nutné — pokud se panel přesto neobjeví, zmáčkni F5.

## Přijímané tvary URL

| URL | ID |
|---|---|
| `lichess.org/VS5sTzCF` | `VS5sTzCF` |
| `lichess.org/game/VS5sTzCF` | `VS5sTzCF` |
| `lichess.org/VS5sTzCF/white` | `VS5sTzCF` |
| `lichess.org/game/VS5sTzCFMUin` | `VS5sTzCF` (prvních 8) |

Lichess ID hry má přesně 8 znaků. Pokud adresa nese znaků víc, bere se
prvních osm; rezervované routy (`/training`, `/analysis`, …) se ignorují.

## Volby

| Volba | Význam |
|---|---|
| Perspektiva | `Bílý` / `Černý` / `Obě` — obě znamená dvě analýzy, tedy 2× čas |
| LLM | Zapne narativ od provider cascade; default vypnuto |
| Port | Musí sedět s `--port` bridge (default 8765) |

## Řešení problémů

| Příznak | Příčina |
|---|---|
| „Bridge neběží" | nespustil jsi `scripts/bridge.py`, nebo jiný port |
| „Chybí token" | token není uložený v nastavení rozšíření |
| „Barvu nelze přečíst" | deska nemá orientaci; vyber perspektivu ručně |
| Panel se neobjeví | klikni na ikonu rozšíření (popup vstříkne obsah), nebo F5 |
| Popup píše „tato stránka není hra" | adresa není `lichess.org/<8 znaků>` |
| Analýza píše „Timeline se nepodařilo načíst" | starý bridge bez `/games/{id}/timeline` — restartuj `scripts/bridge.py` |
| Analýza visí u „Počítám timeline…" | studená cache: bridge dopočítává druhou perspektivu (až ~30 s) |

## Omezení

- Chrome na Androidu rozšíření nespustí.
- Safari vyžaduje konverzi přes `safari-web-extension-converter`.
- Token je v `data/bridge_token` (gitignored) a nikdy se neposílá do repa.
