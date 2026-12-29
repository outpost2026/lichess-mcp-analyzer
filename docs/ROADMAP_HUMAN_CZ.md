# Roadmapa pro autora (český přehled)

**Účel:** lidský přehled cílů, pořadí práce, tvých kroků a hranic. Jediná živá specifikace pro agenty se stavy úkolů, soubory a testy je `ROADMAP_AGENT_LIVE.md`.

## 1. Kam míříme a proč

V datech máš (stav 2026-12-29) 27 her se 175 poznámkami k tahům (plus 5 her jen s celkovou poznámkou), ale vyhledávání čte jen starší review soubory: 14 her a 107 poznámek. Zbytek je pasivní tabulka chyb: přečteš, co jsi ztratil, a příště zahraješ stejně.

Cíl je **blind-first trénink**: nejdřív sám zahraješ tah naslepo, zapíšeš kandidáty a úvahy, teprve pak uvidíš verdikt enginu. Staví se dvě stopy:

- **Stopa A - trénink (CP5a -> CP5b -> CP6):** lokální cvičení přímo v reportu prohlížeče přes bridge na 127.0.0.1 s python-chess a tvým pinovaným Stockfishem, pak export do Lichess Study a měření účinnosti.
- **Stopa B - korpus (CP1 -> CP2 -> CP3 -> CP4):** čtení všech živých poznámek, strojové ověření tvrzení na desce a sémantické vyhledávání až po prokázané shodě popisků příčin s tebou.

Pořadí pro jednoho implementátora: **CP0 -> CP1 -> CP5a -> CP5b -> CP2 -> CP3 -> CP4 -> CP6**. Nezačíná se drahým LLM během, ale úklidem, opravou čtení poznámek a spuštěním tréninku. Jeho 14denní test běží souběžně s CP2 a tvým gold vzorkem; CP3 a Track S v CP4 na datech se rozjíždějí až po vyhodnocení toho okna.

## 2. Co se dělá hned a v jakém pořadí

1. **CP0 - Úklid mrtvého SRS.** Z jádra mizí vlastní SM-2 logika, její model, dva testy a zavádějící odkazy v README (včetně neexistující závislosti). Commit až na tvůj pokyn, návrat přes `git revert`.
2. **CP1 - Živé poznámky do vyhledávání.** Index čte přímo živé poznámky (všech 27 her / 175 poznámek místo 14 her / 107), oddělí tahové od celkových a přidá per-note LLM cache a poctivé počty v `status`. Ukládání poznámky v prohlížeči zůstává okamžité, bez LLM.
3. **CP5a - Cvičební režim za `?practice=1` (default vypnuto).** Čtyřfázový automat: pozice připravena -> pokus a záznam před odhalením -> odhalení s verdiktem -> další pozice. Klikací deska bez knihoven, dvouúrovňový hint s pamětí na serveru, zápis pokusu na disk **před** během enginu. Text poznámek se nepřepisuje a `written_after_analysis` se nefalšuje. Nejdřív benchmark Stockfishe na tvém procesoru.
4. **CP5b - Render-first kontrola a 14denní test.** Screenshoty a geometrie na 6 šířkách okna (18 konfigurací), za černého i při pomalé odpovědi, bez úniku best tahu a beze změny reportu bez přepínače. Pak 14 dní hraješ a výsledek rozhodne o rozvoji.
5. **CP2 - Ověření tvrzení na desce.** python-chess posoudí legalitu tahu, šach, braní, vazbu, otevření linie a braní zpět. Verdikty: ověřeno, vyvráceno (jen při přesné pozici a tahu nebo vyčerpání větví), neurčeno. Pocity a motivy ("neviděl jsem to") nikdy nejsou vyvrácená fakta.
6. **CP3 - Popisky příčin `cause_axes_v2`.** Teprve po tvém slepém vzorku: nový codebook vedle starého, pilot na 3 hrách (včetně jedné nezreviewované) a shoda s tebou. Prompt nedostane výsledek partie, vidí hodiny a tvůj tah, citace musí být doslovné. Plný běh až po gate a tvém souhlasu.
7. **CP4 - Poctivé vyhledávání.** Track F řeší přesné filtry podle štítků, Track S podobnost příčin výhradně z textu tvé poznámky (bez engine popisků ve skóre). Měří se mimo vlastní partii (leave-one-game-out) proti náhodě a hard negativům (stejná chyba, jiná příčina).
8. **CP6 - Export a účinnost mimo jádro.** Primárně PGN pro Lichess Study (pozice jako kapitoly, mechanismus v komentáři), sekundárně Anki TSV se SVG jen při používání. Lokálně jen jednoduchá priorita, žádný scheduler. Účinnost se měří retesty po 3-14 dnech, ne výsledkem partie.

## 3. Čas, peníze a tvé ruční kroky

- **Slepý gold vzorek 30-40 poznámek z 6-8 her** (stratifikovaných, uvnitř pilotních partií kvůli cache) zakóduješ bez LLM **před zobrazením jeho výstupů**. Odhad času 2-3 hodiny ve dvou sezeních (odhad, ne měření). Bez něj se CP3 nespustí.
- **14 dní reálného hraní** po CP5b (dávky 5-10 pozic). Rozhoduje o tom, jestli se do cvičení investuje dál. Dokončená session = aspoň 5 pozic s verdiktem enginu.
- **LLM běhy spouštíš nebo schvaluješ ty.** Skripty si samy načtou klíče z konfigurace, agent soubor s klíči nikdy nečte. Ty schvaluješ pilot CP3, případné opravy promptu a plný běh.
- **Ruční import do Lichess Study** jednou ověříš na lichess.org u CP6.

**Čas implementace (odhad pro jednoho implementátora):** CP0 pár hodin, CP1 a CP2 po 1-2 dnech, CP5a 2-4 dny, CP5b 1-2 dny plus 14 dní hraní, CP3 1-2 dny, CP4 2-3 dny, CP6 1-2 dny. Kalendářně řádově 3-4 týdny.

**Peníze:** spotřeba a cena plného běhu se odhadnou až z reálného pilotu na 3 hrách; plný běh smí běžet jen s předem schváleným stropem v USD a při jeho dosažení se zastaví. Cache klíč obsahuje text poznámky, verzi codebooku, prompt a model - nezměněná poznámka se neposílá znovu a neplatný výsledek nikdy nepřepíše platnou cache. U každé ceny uvedeme zdroj odhadu (poskytovatel nebo výpočet z tokenů). Při ukládání poznámky LLM nikdy neběží.

## 4. Co se vědomě nedělá a kdy co zastavit

- **Maia: `postpone`.** Model lidských chyb odložíme, dokud neověříme vlastní trénink a korpus.
- **FSRS/SM-2 v jádře ne.** Intervaly řeší externě Anki (má FSRS) nebo Lichess Study. V jádře jen deterministická priorita bez stavů obtížnosti a intervalů.
- **Stockfish WASM ne.** Engine běží lokálně v bridge na 127.0.0.1, ověřená binárka; cvičení má vlastní proces s `Threads=1` a pevným malým Hash, aby neměnilo engine reportu.
- **Žádná cizí kopie "Learn from your mistakes" ani přepínač flagů.** Vlastní clean-room režim (prahy ztráty Win% 2,5 / 6,0 / 14,0 p. b.) se samostatným automatem. V MVP bez volného stromu proti enginu: ukázat best, další pozice, zpět k partii, odkaz na Lichess.
- **Pravdivost jen neuro-symbolicky.** LLM navrhne predikát a citát, rozhoduje python-chess. `self_report` není nikdy vyvrácený.

**Fat-trimming - kdy zastavit nebo zahodit:**

- **Cvičení (CP5):** méně než 5 dokončených sessions za 14 dní -> žádné další investice (menu napříč hrami, plný strom proti enginu, další UI). Přepínač může zůstat opt-in. Rozšíření jen při alespoň 10 sessions a tvé explicitní žádosti.
- **Příčiny (CP3):** osa s Cohenovým kappa pod 0,6 proti gold vzorku (s 95% intervalem spolehlivosti; gold rozdělený na vývoj a test) -> vypnutá pro sémantické vyhledávání (`blocked_on_valid_labels`). Nejvýše 2 revize promptu (každá nový klíč cache). Kódy pod 3 % výskytu (pod 5 poznámek) sloučit nebo vyřadit. `unclear_from_note` nad 35-40 % je platný nález o limitu zpětných komentářů (argument pro zápis úvah během cvičení), ne důvod text lámat.
- **Vyhledávání (CP4):** varianta se synonyma se zahodí, pokud zlepší nDCG@5 o méně než 5 p. b. nebo interval spolehlivosti zahrnuje nulu. Horší čísla než dřívější nafouklá čísla jsou očekávaný cíl, ne neúspěch.
- **Anki větev (CP6):** nepoužíváš-li Anki, označí se `trimmed` a neimplementuje.

Přesné kontrakty, testy, prahy, příkazy bran, povolené a zakázané soubory i rollback jsou v `ROADMAP_AGENT_LIVE.md`.
