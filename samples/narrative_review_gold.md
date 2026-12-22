# Narrative review pack – gold set (16 her)

Lidská čtecí vrstva pro vývoj. Kanonickým zdrojem faktů zůstává deterministický
výsledek analýzy; tento soubor jen spojuje verzované fact packy, plné texty narací,
deterministický gate a volitelné LLM recenze. Nadpisy uvnitř narací jsou posunuté
na úroveň `####`, text je jinak doslovný. Fakta u partie jsou aktuální kandidátní
fact pack v0.2 (`Tvoje tahy`, `Fáze bez zaznamenané chyby`); starší varianty vznikly
před přidáním těchto řádků.

Generováno: `python -X utf8 scripts/render_narrative_review_pack.py`

| Varianta | Model | Průměr znaků | Gate PASS | Supported / unsupported / unverifiable | LLM critical |
|---|---|---:|---:|---|---|
| base-v2 · OpenCode Go / glm-5.3-flash (produkční prompt) | glm-5.3-flash | 1288 | 14/16 | 311 / 2 / 0 | baseline: 7/16; deepseek-v4.1-flash: 15/16 |
| gold-v1 · OpenCode Go / glm-5.3-flash (experiment) | glm-5.3-flash | 1377 | 15/16 | 346 / 1 / 0 | baseline: 4/16; deepseek-v4.1-flash: 10/16 |
| gold-v1 · OpenRouter / openai/gpt-6-luna (výchozí model) | openai/gpt-6-luna | 787 | 14/16 | 134 / 0 / 0 | deepseek-v4.1-flash: 2/16 |
| gold-v2 · OpenRouter / openai/gpt-6-luna | openai/gpt-6-luna | 764 | 15/16 | 145 / 0 / 0 | deepseek-v4.1-flash: 0/16 |
| gold-v3 · OpenRouter / openai/gpt-6-luna (facts v0.2) | openai/gpt-6-luna | 767 | 16/16 | 201 / 0 / 0 | deepseek-v4.1-flash: 0/16 |
| gold-v1 · OpenRouter / anthropic/claude-haiku-5.5 | anthropic/claude-haiku-5.5 | 1199 | 14/16 | 303 / 2 / 1 | n/a |

## Obsah

- [gold-01](#gold-01) – `LD4qJ3tl` (black, dev)
- [gold-02](#gold-02) – `Nq1j8eSF` (black, dev)
- [gold-03](#gold-03) – `Qj9ZoYk1` (black, dev)
- [gold-04](#gold-04) – `YFsNlQrQ` (black, dev)
- [gold-05](#gold-05) – `ZWFunp6Y` (black, dev)
- [gold-06](#gold-06) – `2uxfFAfU` (white, dev)
- [gold-07](#gold-07) – `AsSFOQVG` (white, dev)
- [gold-08](#gold-08) – `HKJn3vWV` (white, dev)
- [gold-09](#gold-09) – `cz6Ykd2f` (white, dev)
- [gold-10](#gold-10) – `ftlD15CX` (white, dev)
- [gold-11](#gold-11) – `pzWCOnl0` (white, dev)
- [gold-12](#gold-12) – `47gayKsz` (black, test)
- [gold-13](#gold-13) – `GBjpFDms` (black, test)
- [gold-14](#gold-14) – `HG4F0PyQ` (black, test)
- [gold-15](#gold-15) – `LHpgHgl7` (white, test)
- [gold-16](#gold-16) – `u7Pv3xOR` (white, test)

---

## gold-01

`LD4qJ3tl` · hráč za **černý** · split dev · depth 14

> **Ověřená fakta (fact pack, vstup pro LLM):**
>
> Výsledek: 0-1. Hráč hraje za: černý. Výsledek pro hráče: VÝHRA (černý partii vyhrál). Zahájení: Petrov's Defense: Stafford Gambit. Tempo: 180+2.
> Průměrná ztráta na tah: 23.8 (míra ztrát, ne známka).
> Profil fází: zahájení (ACPL 23.6, tahů 10, chyb 2); střední hra (ACPL 24.7, tahů 3, chyb 0).
> Fáze bez zaznamenané chyby: střední hra.
> Tvoje tahy: celkem 13, nejlepších 8, dobrých 3, nepřesností 2.
> Flagované tahy celkem: 2.
> Zlomové tahy hráče (seřazeno podle dopadu na šanci na výhru):
> - 3... Nc6, šance na výhru 45 % → 30 %, zahájení, nepřesnost, správně bylo d6. Pokračování nejlepšího tahu: 3... d6 4. Nf3
> Chyby celkem: 2× nepřesnost.
> Chyby podle fází: zahájení 2.
> Nejvíc chyb ve fázi: zahájení (2).
> Patterny jsou hypotézy z jedné partie: 0 z 2 flagovaných tahů mělo pojmenovaný vzorec.
> Nejpevnější fáze: zahájení.

### base-v2 · OpenCode Go / glm-5.3-flash (produkční prompt)

Model `glm-5.3-flash` (OpenCode Go) · prompt `base-v2` · 1455 znaků · deterministický gate: **PASS**

- LLM recenze, baseline (subq-savant-1.4-free): critical_error: **ANO (unsupported_phase_or_cause)** · průměr 6 os: 4.17
- LLM recenze, deepseek-v4.1-flash: critical_error: **ANO (unsupported_phase_or_cause)** · průměr 6 os: 3.83

#### Co se stalo
Vyhrál jsi s černým v Stafford Gambitu, a to i přesto, že obě nepřesnosti přišly už v zahájení – obě ve fázi zahájení, střední hru jsi zahrál bez chyby. Průměrná ztráta 23.8 na tah ukazuje, že jsi držel pozici pod kontrolou, jen úvod nebyl tak čistý, jak by u této hry mohl být.

#### Klíčový moment
Tahem 3... Nc6 jsi pustil šanci na výhru z 45 % na 30 %; správně bylo 3... d6, po čemž následuje 4. Nf3. V Staffordu je klíčové, aby bílá neměla snadný vývoj – d6 udržuje strukturu flexibilní a připravuje půdu pro protiofenzívu. Nc6 bílé umožnilo přirozenější rozestavení, takže jsi gambit hrál o kousek pomaleji, než vyžaduje. Druhá nepřesnost rovněž spadá do zahájení; její přesný mechanismus ve faktech není, tak ji ber jen jako signál, že úvodní fáze ti tentokrát nešla tak hladce jako zbytek partie.

#### Co se povedlo
I s horším vstupem do střední hry jsi dokázal partii udržet a převést do výhry – střední hra bez jediné chyby je u gambitu nejdůležitější, protože tam se rozhoduje, zda protiofenzíva funguje. Nejpevnější fází byla podle profilu právě zahájení, takže jsi si i přes nepřesnosti udržel přehled o plánu.

#### Do další hry
Když v zahájení volíš mezi vývojem jezdce a tahem d6, tak si ověř, který tah podporuje tvůj gambitový plán, než sáhneš po Nc6. Cvičení (10 minut): projdi teoretické varianty Staffordu od tahu 3... a zapiš si, proč d6 patří do hlavní linie – ať příště tah 3... Nc6 neodehraješ z paměti, ale z pochopení.

---

### gold-v1 · OpenCode Go / glm-5.3-flash (experiment)

Model `glm-5.3-flash` (OpenCode Go) · prompt `gold-v1` · 1399 znaků · deterministický gate: **PASS**

- LLM recenze, baseline (subq-savant-1.4-free): critical_error: **ne** · průměr 6 os: 4.33
- LLM recenze, deepseek-v4.1-flash: critical_error: **ne** · průměr 6 os: 4.17

#### Co se stalo
Vyhrál jsi za černého Stafford Gambitem, i když partie nebyla čistá. Oba flagované tahy byly nepřesnosti v zahájení (2 z 2), střední hra zůstala bez chyb. Průměrná ztráta 23.8 odpovídá partii, kde jsi držel přiměřenou přesnost, ale zahájení tě stálo část výhody.

#### Klíčový moment
Třetím tahem jsi zahrál 3... Nc6 a šance na výhru klesla z 45 % na 30 %. Správně bylo 3... d6, po čemž motorová větev pokračuje 4. Nf3. V Stafford Gambitu je d6 typický pevný tah, který podpoří rozvoj a vyhne se zbytečnému napětí – motor ti tah Nc6 označil jako nepřesnost, ale detailní mechanismus (co přesně tah přehlédl) ve faktech není, tak to nechám bez dovozů.

#### Co se povedlo
Nejpevnější fází byla paradoxně právě zahájení, kde jsi i přes dvě nepřesnosti udržel hratelnou pozici a přešel do střední hry bez jediné chyby. To je v gambitu klíčové: dostat se ze zahájení s plnou hrou a pak už soupeře trestat. Střední hra s ACPL 24.7 na třech tazích ukazuje, že jsi v rozhodující fázi nezaváhal.

#### Do další hry
Když v zahájení volíš mezi vývojem a pevným tahem, tak se před tahem zeptej: „Nevystavuju něčemu útok dřív, než mám pozici hotovou?“ U 3... Nc6 vs. 3... d6 je to přesně ta volba.

Cvičení (10 minut): Otevři tuto partii, přehraj pozici po 3. tahu a zahráň z ní 3... d6 4. Nf3 ještě dvakrát – jednou rychle, jednou s vysvětlením, proč d6 drží strukturu. Ověříš si to hned proti motoru.

---

### gold-v1 · OpenRouter / openai/gpt-6-luna (výchozí model)

Model `openai/gpt-6-luna` (OpenRouter) · prompt `gold-v1` · 691 znaků · deterministický gate: **PASS**

- LLM recenze, deepseek-v4.1-flash (vs gold-v2): critical_error: **ne** · průměr 6 os: 4.83

#### Co se stalo
Partii jsi vyhrál černými. Jediný rozebraný zlomový tah patří do zahájení.

#### Klíčový moment
Po 3... Nc6 klesla šance na výhru z 45 % na 30 %. Fakta neuvádějí motiv ani okolnosti, takže nelze určit, co přesně jsi přehlédl; jako správný tah označují d6. Pokračování 3... d6 4. Nf3 je motorová alternativa, ne průběh partie.

#### Co se povedlo
Výhra je konkrétní výsledek partie. Podklady ale neoznačují žádné další povedené rozhodnutí, které bych mohl poctivě vyzdvihnout.

#### Do další hry
Když v zahájení volíš mezi Nc6 a d6, tak se zeptej: „Je d6 přesnější?“ Cvičení (10 minut): vrať se k pozici před 3... Nc6, vyber tah a hned ověř, zda odpovídá uvedenému správnému tahu d6.

---

### gold-v2 · OpenRouter / openai/gpt-6-luna

Model `openai/gpt-6-luna` (OpenRouter) · prompt `gold-v2` · 799 znaků · deterministický gate: **PASS**

- LLM recenze, deepseek-v4.1-flash (vs gold-v1): critical_error: **ne** · průměr 6 os: 4.83

#### Co se stalo
Za černého jsi partii vyhrál. V zahájení vznikly dvě nepřesnosti; jedna z nich byla 3... Nc6, po níž šance na výhru klesla z 45 % na 30 %.

#### Klíčový moment
U 3... Nc6 mechanismus chyby ve faktech není, takže nelze přesně říct, co jsi přehlédl. Správně bylo 3... d6; uvedené pokračování nejlepšího tahu je 3... d6 4. Nf3 a jde o motorovou variantu, ne skutečný průběh partie.

#### Co se povedlo
Zahájení je označené jako nejpevnější fáze, přestože právě v něm byly nepřesnosti. Konkrétní povedený tah z dostupných faktů určit nelze.

#### Do další hry
Když v zahájení zvažuješ tah jako 3... Nc6, tak se zeptej: „Je tu alternativa uvedená jako správná?“ Cvičení (10 minut): na pozici před 3... Nc6 porovnej tento tah s 3... d6 a ověř si řešení podle uvedeného pokračování 3... d6 4. Nf3.

---

### gold-v3 · OpenRouter / openai/gpt-6-luna (facts v0.2)

Model `openai/gpt-6-luna` (OpenRouter) · prompt `gold-v3` · 723 znaků · deterministický gate: **PASS**

- LLM recenze, deepseek-v4.1-flash (vs gold-v2/facts02): critical_error: **ne** · průměr 6 os: 4.83

#### Co se stalo
Vyhrál jsi černými; obě nepřesnosti vznikly v zahájení. Ve střední hře už chyba zaznamenána nebyla.

#### Klíčový moment
Po 3... Nc6 klesla šance na výhru z 45 % na 30 %. Fakta neuvádějí konkrétní motiv ani přesně to, co tah přehlédl; větev nejlepšího tahu byla 3... d6 4. Nf3, tedy alternativa, nikoli skutečný průběh partie.

#### Co se povedlo
Ve střední hře jsi odehrál 3 tahy bez zaznamenané chyby. V celé partii máš 8 nejlepších a 3 dobré tahy.

#### Do další hry
Když v zahájení vybíráš mezi pokračováním jako 3... Nc6 a 3... d6, tak si polož otázku: který tah analýza označuje za správný? Cvičení (10 minut): zakryj doporučení, vyber jeden z těchto tahů a ověř, že správně bylo 3... d6; pak přehraj 4. Nf3.

---

### gold-v1 · OpenRouter / anthropic/claude-haiku-5.5

Model `anthropic/claude-haiku-5.5` (OpenRouter) · prompt `gold-v1` · 1200 znaků · deterministický gate: **PASS**

#### Co se stalo
Partie skončila výhrou černého (0-1) v zahájení Petrov's Defense: Stafford Gambit, v tempu 180+2. Výsledek pro tebe je VÝHRA. Průměrná ztráta na tah byla 23.8, což je míra ztrát, ne známka.

#### Klíčový moment
Hlavní zlom přišel na tahu 3... Nc6, kde šance na výhru klesla z 45 % na 30 %. Správně bylo 3... d6. Motorová větev Pokračování nejlepšího tahu je 3... d6 4. Nf3, je to hypotetická linie, ne skutečný průběh partie. Proč Nc6 pozici zhoršilo, ve faktech není, takže to nebudu odvozovat. Druhou nepřesnost fakta nerozepisují, a proto k ní nic nedodávám.

#### Co se povedlo
Partii jsi dokázal dotáhnout k výhře i přes nepřesnosti v zahájení. Ve střední hře jsi zahrál 3 tahy bez flagované chyby, takže tvoje chyby se soustředily do začátku partie.

#### Do další hry
Když v zahájení volíš mezi 3... d6 a 3... Nc6, tak před tahem zkontroluj, jakou odpověď soupeř po tahu dostane a jaké pole zůstane bez obrany. Jde o hypotézu z jedné partie, ne o ověřený návyk.
Cvičení (10 minut): Sestav si Petrovovu obranu se Staffordovou variantou na šachovnici a u každého tahu černých v úvodu napiš dvě možnosti. Pak je ověř v analýze a zkontroluj, zda první rozhodnutí odpovídá nejlepšímu tahu.

---

## gold-02

`Nq1j8eSF` · hráč za **černý** · split dev · depth 14

> **Ověřená fakta (fact pack, vstup pro LLM):**
>
> Výsledek: 0-1. Hráč hraje za: černý. Výsledek pro hráče: VÝHRA (černý partii vyhrál). Zahájení: Nimzo-Larsen Attack: Indian Variation. Tempo: 180+2.
> Průměrná ztráta na tah: 32.4 (míra ztrát, ne známka).
> Profil fází: zahájení (ACPL 14.7, tahů 10, chyb 0); střední hra (ACPL 48.5, tahů 15, chyb 5); koncovka (ACPL 0.0, tahů 2, chyb 0).
> Fáze bez zaznamenané chyby: zahájení, koncovka.
> Tvoje tahy: celkem 27, nejlepších 18, dobrých 4, nepřesností 3, chyb 2.
> Flagované tahy celkem: 5.
> Zlomové tahy hráče (seřazeno podle dopadu na šanci na výhru):
> - 12... Bd6, šance na výhru 50 % → 35 %, střední hra, nepřesnost, správně bylo b6. Pokračování nejlepšího tahu: 12... b6 13. Qd2
> - 14... Bg4, šance na výhru 70 % → 55 %, střední hra, nepřesnost, správně bylo dxe4. Pokračování nejlepšího tahu: 14... dxe4 15. Nxe4 15... Nxa2 16. Bc4 16... O-O
> - 17... Bh5, šance na výhru 65 % → 45 %, střední hra, nepřesnost, správně bylo Bf5, zahraný tah byl až 2. nejlepší. Pokračování nejlepšího tahu: 17... Bf5 18. Ra1 18... Qf6 19. Qd2 19... Rad8. Po zahrání: 18. Qd2
> Chyby celkem: 2× chyba, 3× nepřesnost.
> Chyby podle fází: střední hra 5.
> Nejvíc chyb ve fázi: střední hra (5).
> Možné vzorce (hypotézy, ne potvrzené návyky): automatické braní; takticky vypadající tah se skrytou chybou.
> Patterny jsou hypotézy z jedné partie: 2 z 5 flagovaných tahů mělo pojmenovaný vzorec.
> Nejpevnější fáze: koncovka.

### base-v2 · OpenCode Go / glm-5.3-flash (produkční prompt)

Model `glm-5.3-flash` (OpenCode Go) · prompt `base-v2` · 1270 znaků · deterministický gate: **PASS**

- LLM recenze, baseline (subq-savant-1.4-free): critical_error: **ne** · průměr 6 os: 3.83
- LLM recenze, deepseek-v4.1-flash: critical_error: **ANO (false_certainty_or_engine_worship, unsupported_phase_or_cause)** · průměr 6 os: 3.33

#### Co se stalo
Vyhrál jsi černými, ale partii jsi musel „vyvážit“ vlastními nepřesnostmi – všech 5 flagovaných tahů padlo ve střední hře, zatímco zahájení (ACPL 14.7) a koncovka (ACPL 0.0) byly čisté. Soupeř ti to ale nevrátil, takže jsi si výhru musel udržet po celou střední hru.

#### Klíčový moment
Nejdražší byl tah 17... Bh5 (65 % → 45 %), kde správně bylo 17... Bf5 – tvůj tah byl až druhý nejlepší. Motorová varianta ukazuje, co jsi přehlédl: po 17... Bf5 18. Ra1 Qf6 19. Qd2 Rad8 si udržuješ plnou aktivitu. Podobně 14... Bg4 místo 14... dxe4 (70 % → 55 %) – automaticky jsi zahrál vývojový tah, když bylo na desce konkrétní taktické řešení. To je tvůj hlavní vzorec: tah „vypadá takticky“, ale skrývá ztrátu tempa.

#### Co se povedlo
Zahájení v Nimzo-Larsen Attack jsi zvládl bez jediné chyby a koncovka byla dokonalá – dvěma tahy jsi nic neztratil. I po nepřesnostech 12... Bd6 a 14... Bg4 jsi zůstal v partii a nakonec ji přeměnil.

#### Do další hry
Když vidíš tah, který „vypadá takticky“ (jako 14... Bg4), tak než ho zahráš, zkontroluj, jestli na desce není přímé řešení typu braní nebo výměny. Cvičení (10 minut): vezmi pozici před 14... Bg4 a najdi tah 14... dxe4; pak si projdi i 17... Bh5 vs. 17... Bf5 a u obou vyslov nahlas, co tě k špatnému tahu lákalo.

---

### gold-v1 · OpenCode Go / glm-5.3-flash (experiment)

Model `glm-5.3-flash` (OpenCode Go) · prompt `gold-v1` · 1326 znaků · deterministický gate: **PASS**

- LLM recenze, baseline (subq-savant-1.4-free): critical_error: **ANO (unsupported_number)** · průměr 6 os: 3.50
- LLM recenze, deepseek-v4.1-flash: critical_error: **ANO (unsupported_number, unsupported_phase_or_cause)** · průměr 6 os: 2.83

#### Co se stalo
Partii jsi vyhrál za černého, i když střední hra tě stála hodně sil: pět flagovaných tahů, dvě chyby a tři nepřesnosti, všechny ve střední hře. Zahájení i koncovka byly čisté, takže si to vyhrál hlavně tím, že jsi po ztrátách dokázal zůstat ve hře.

#### Klíčový moment
Největší propad přišel na 14... Bg4 (70 % → 55 %), kde správně bylo 14... dxe4 s pokračováním 15. Nxe4 15... Nxa2 16. Bc4 16... O-O. Tah 14... Bg4 vypadá takticky, ale neřešil střed – to odpovídá vzorci „takticky vypadající tah se skrytou chybou“. Podobně 17... Bh5 (65 % → 45 %) byl až druhý nejlepší; správně bylo 17... Bf5 s plánem 18... Qf6 19... Rad8. Mechanismus u 12... Bd6 (správně b6) ve faktech detailně popsán není, tak ho nechám bez spekulací.

#### Co se povedlo
Koncovka na dvou tazích s ACPL 0.0 – po přechodu do koncovky jsi už nic nevrátil. A hlavně: i po třech nepřesnostech v řadě jsi udržel vyrovnanou až lepší pozici a dovedl ji do výhry. To je psychicky nejtěžší část.

#### Do další hry
Když v střední hře vidíš tah, který „vypadá takticky“, tak se před zahráním zeptej: „řeší tenhle tah i prostor ve středu, nebo jen vypadá aktivně?“
Cvičení (10 minut): vezmi pozici před 14... Bg4, najdi 14... dxe4 a projdi větev 15. Nxe4 15... Nxa2 16. Bc4 16... O-O, dokud nebudeš vědět, proč brání na e4 bylo lepší než aktivní střelec.

---

### gold-v1 · OpenRouter / openai/gpt-6-luna (výchozí model)

Model `openai/gpt-6-luna` (OpenRouter) · prompt `gold-v1` · 841 znaků · deterministický gate: **PASS**

- LLM recenze, deepseek-v4.1-flash (vs gold-v2): critical_error: **ne** · průměr 6 os: 4.50

#### Co se stalo
Partii jsi vyhrál, ale všech pět označených chyb přišlo ve střední hře: dvě chyby a tři nepřesnosti. Největší prostor ke zlepšení je tedy v rozhodování právě v této fázi.

#### Klíčový moment
U tahu 17... Bh5 jsi minul přesnější 17... Bf5. Motorová větev po něm pokračuje 18. Ra1 18... Qf6; nejde o skutečný průběh partie. Fakta neuvádějí konkrétní taktický motiv, takže nelze určit, co přesně jsi přehlédl.

#### Co se povedlo
Zahájení i koncovku jsi odehrál bez označených chyb. To ukazuje, že potíže se soustředily do střední hry, nikoli do celé partie.

#### Do další hry
Když ve střední hře zvažuješ tah střelcem, tak porovnej jeho účinek s pěšcovou alternativou a ověř nejlepší odpověď soupeře. Cvičení (10 minut): V pozici před rozhodnutím se střelcem si napiš volbu a odpověď soupeře, pak je porovnej s větví analýzy po Bf5.

---

### gold-v2 · OpenRouter / openai/gpt-6-luna

Model `openai/gpt-6-luna` (OpenRouter) · prompt `gold-v2` · 873 znaků · deterministický gate: **PASS**

- LLM recenze, deepseek-v4.1-flash (vs gold-v1): critical_error: **ne** · průměr 6 os: 3.83

#### Co se stalo
Partii jsi vyhrál. Všech pět zaznamenaných chyb připadlo na střední hru, takže právě tam se v této partii soustředila nepřesná rozhodnutí.

#### Klíčový moment
Při volbě střelcem přišlo 17... Bh5 místo správného 17... Bf5; zahraný tah byl až druhý nejlepší. Motorová větev po správném tahu zní 17... Bf5 18. Ra1 18... Qf6 19. Qd2 19... Rad8; nejde o skutečný průběh partie. Fakta neuvádějí konkrétní taktický motiv, takže nelze říct, co přesně tah přehlédl.

#### Co se povedlo
Koncovka je označena jako nejpevnější fáze a nejsou v ní evidované chyby. To je konkrétní část partie, na které se dá stavět.

#### Do další hry
Když ve střední hře zvažuješ tah střelcem, tak se zeptej: který z kandidátů je v rozboru označen jako správný? Cvičení (10 minut): bez motoru porovnej 12... Bd6 s opravou 12... b6 a ověř, že jako správné je uvedeno b6 s pokračováním 13. Qd2.

---

### gold-v3 · OpenRouter / openai/gpt-6-luna (facts v0.2)

Model `openai/gpt-6-luna` (OpenRouter) · prompt `gold-v3` · 739 znaků · deterministický gate: **PASS**

- LLM recenze, deepseek-v4.1-flash (vs gold-v2/facts02): critical_error: **ne** · průměr 6 os: 4.83

#### Co se stalo
Partii jsi jako černý vyhrál. Všech 5 flagovaných tahů připadlo na střední hru.

#### Klíčový moment
U 12... Bd6 klesla šance na výhru z 50 % na 35 %; správně bylo b6. Větev nejlepšího tahu pokračuje 12... b6 13. Qd2. Fakta neuvádějí konkrétní mechanismus, proč byl zahraný tah slabší, takže ho nelze bezpečně pojmenovat.

#### Co se povedlo
V zahájení ani koncovce nebyla zaznamenána chyba; koncovka byla označena jako nejpevnější fáze. Zahrál jsi 18 nejlepších a 4 dobré tahy.

#### Do další hry
Když analýza nabízí správnou alternativu k tvému tahu, tak si polož otázku: co ukazuje její pokračování? Cvičení (10 minut): bez motoru porovnej v klíčové pozici zahraný tah se správnou alternativou a ověř se podle uvedené varianty.

---

### gold-v1 · OpenRouter / anthropic/claude-haiku-5.5

Model `anthropic/claude-haiku-5.5` (OpenRouter) · prompt `gold-v1` · 1086 znaků · deterministický gate: **PASS**

#### Co se stalo
Hrál jsi za černé a partii jsi vyhrál. Zahájení (Nimzo-Larsen Attack: Indian Variation, 10 tahů) jsi odehrál bez chyb. Ztráty se soustředily do střední hry: 15 tahů, 5 chyb a průměrná ztráta 48.5. Koncovka (2 tahy) byla bez chyb.

#### Klíčový moment
Hlavní zlom přišel dvakrát ve střední hře. Po 12... Bd6 klesla šance na výhru z 50 % na 35 %. Správně bylo 12... b6, jak ukazuje motorová větev 12... b6 13. Qd2. Po 17... Bh5 klesla šance z 65 % na 45 %, správně bylo Bf5. Zahraný tah byl až druhý nejlepší. Fakta neuvádějí, co přesně tah 12... Bd6 přehlédl, proto nemohu pojmenovat jeho mechanismus.

#### Co se povedlo
Zahájení i koncovku jsi zvládl bez chyby. Přes pět nepřesností a chyb ve střední hře jsi partii dovedl k výhře.

#### Do další hry
Když je v pozici tah, který vypadá taktický nebo jako automatické braní, tak si před odehráním ověř, o kolik se změní šance na výhru a zda existuje lepší tah. Cvičení (10 minut): Rozehraj pozici před 12... Bd6 a porovnej tah s variantou 12... b6. Pak stejně porovnej 17... Bh5 s 17... Bf5 a zkontroluj, o kolik se šance mění.

---

## gold-03

`Qj9ZoYk1` · hráč za **černý** · split dev · depth 14

> **Ověřená fakta (fact pack, vstup pro LLM):**
>
> Výsledek: 1-0. Hráč hraje za: černý. Výsledek pro hráče: PROHRA (černý partii prohrál). Zahájení: Vienna Game. Tempo: 180+2.
> ACPL je zkreslená matovou odchylkou; nehodnoť podle ní úroveň hry.
> Profil fází: zahájení (ACPL 1020.3, tahů 10, chyb 5).
> Tvoje tahy: celkem 10, nejlepších 5, nepřesností 3, hrubých chyb 2.
> Flagované tahy celkem: 5.
> Zlomové tahy hráče (seřazeno podle dopadu na šanci na výhru):
> - 3... Nc6, šance na výhru 50 % → 40 %, zahájení, nepřesnost, správně bylo Nf6, zahraný tah byl až 3. nejlepší. Pokračování nejlepšího tahu: 3... Nf6 4. Nge2 4... Nxe4 5. Nxe4 5... d5. Po zahrání: 4. Nd5 4... Nf6 5. Nf3 5... O-O
> - 6... Nxe4, šance na výhru 70 % → 15 %, zahájení, hrubá chyba, správně bylo Bxf2+, motiv: braní. Pokračování nejlepšího tahu: 6... Bxf2+ 7. Ke2 7... Nxd5 8. Qxd8+ 8... Nxd8
> - Rozhodující tah: 9... Nd6, do matu, správně bylo Nd4
> Chyby celkem: 2× hrubá chyba, 3× nepřesnost.
> Chyby podle fází: zahájení 5.
> Nejvíc chyb ve fázi: zahájení (5).
> Možné vzorce (hypotézy, ne potvrzené návyky): automatické braní; takticky vypadající tah se skrytou chybou.
> Patterny jsou hypotézy z jedné partie: 3 z 5 flagovaných tahů mělo pojmenovaný vzorec.
> Nejpevnější fáze: zahájení.

### base-v2 · OpenCode Go / glm-5.3-flash (produkční prompt)

Model `glm-5.3-flash` (OpenCode Go) · prompt `base-v2` · 1294 znaků · deterministický gate: **PASS**

- LLM recenze, baseline (subq-savant-1.4-free): critical_error: **ne** · průměr 6 os: 3.83
- LLM recenze, deepseek-v4.1-flash: critical_error: **ANO (unsupported_phase_or_cause)** · průměr 6 os: 3.83

#### Co se stalo
Prohrál jsi ve vídeňské hře, ale rozhodnutí padlo hned v zahájení – všech 5 flagovaných tahů spadá do fáze zahájení. Dvakrát šlo o hrubou chybu, třikrát o nepřesnost. ACPL je tady zkreslená matovou odchylkou, tak ji neber jako měřítko celkové úrovně.

#### Klíčový moment
Tahem 6... Nxe4 jsi klesl ze 70 % na 15 % šance na výhru. Vzorec je „automatické braní“ – vzal jsi figurku, aniž jsi ověřil, co na to soupeř. Správně bylo 6... Bxf2+, což po 7. Ke2 7... Nxd5 8. Qxd8+ 8... Nxd8 přináší kvalitativní vyrovnání. Už o tři tahy dřív, 3... Nc6, bylo lepší 3... Nf6 s pokračováním 4. Nge2 4... Nxe4 5. Nxe4 5... d5. Rozhodující tah 9... Nd6 dokonce vedl do matu; správně bylo Nd4.

#### Co se povedlo
Pozice po 3... Nc6 ti dávala 50 % šanci – zahájení jsi měl teoreticky v pořádku a problém nastal až v konkrétním výpočtu variant, ne v pochopení struktury. To je dobrá zpráva: nejpevnější fáze je právě zahájení, jen v ní dochází k taktickým prohozkám.

#### Do další hry
Když vidíš volné braní v zahájení, tak než tah odehraješ, zkontroluj, jak soupeř může odpovědět – zvlášť když je figurka chráněná králem nebo vazbou.

Cvičení (10 minut): vezmi pozici před 6... Nxe4, najdi 6... Bxf2+ a projdi celou variantu 7. Ke2 7... Nxd5 8. Qxd8+ 8... Nxd8, pak si ji zahrň dvakrát z obou stran.

---

### gold-v1 · OpenCode Go / glm-5.3-flash (experiment)

Model `glm-5.3-flash` (OpenCode Go) · prompt `gold-v1` · 1268 znaků · deterministický gate: **PASS**

- LLM recenze, baseline (subq-savant-1.4-free): critical_error: **ne** · průměr 6 os: 3.83
- LLM recenze, deepseek-v4.1-flash: critical_error: **ANO (unsupported_phase_or_cause, false_certainty_or_engine_worship)** · průměr 6 os: 3.50

#### Co se stalo
Prohrál jsi ve Vienna Game, ale rozhodlo se to hned v zahájení – všech 5 flagovaných tahů spadá do zahájení. ACPL je tady zkreslená matem, tak ji neber jako měřítko celkové úrovně. Podstatné je, že dvě hrubé chyby vznikly v prvních deseti tazích.

#### Klíčový moment
Po 6... Nxe4 (70 % → 15 %) jsi přehlédl, že bílý má odpověď s motivem braní – správně bylo 6... Bxf2+, což podle motorové varianty vede po 7. Ke2 7... Nxd5 8. Qxd8+ 8... Nxd8 do vyrovnané pozice. Tah 6... Nxe4 vypadal takticky (brání se figurou), ale měl skrytou chybu. Následně 9... Nd6 už bylo tahem do matu; správně bylo Nd4. Už dřív 3... Nc6 místo Nf6 dalo bílému mírnou výhodu (50 % → 40 %).

#### Co se povedlo
V pozici před 6. tahem jsi měl šanci na výhru 70 % – zahájení jsi zvládl dobře a vytvořil si převahu. Problém není v teorii Vienna Game, ale v konkrétním rozhodnutí u tahu.

#### Do další hry
Vzorec „automatické braní“ se tu objevil opakovaně – je to ale hypotéza z jedné partie. Návyk: Když se chystáš vzít figuru v zahájení, tak se před tahem zeptej: „Co mi soupeř vezme nebo dá zpátky – a co mi hrozí po mém braní?“ Cvičení (10 minut): vezmi pozici před 6... Nxe4, najdi 6... Bxf2+ a projdi variantu 7. Ke2 7... Nxd5 8. Qxd8+ 8... Nxd8, dokud nebudeš vědět, proč funguje.

---

### gold-v1 · OpenRouter / openai/gpt-6-luna (výchozí model)

Model `openai/gpt-6-luna` (OpenRouter) · prompt `gold-v1` · 1040 znaků · deterministický gate: **PASS**

- LLM recenze, deepseek-v4.1-flash (vs gold-v2): critical_error: **ne** · průměr 6 os: 4.50

#### Co se stalo
Jako černý jsi partii prohrál; všech pět evidovaných chyb spadá do zahájení, které je přesto označeno jako tvoje nejpevnější fáze. Hlavní problém nebyla jedna fáze sama o sobě, ale rozhodnutí, která v ní změnila průběh partie.

#### Klíčový moment
Po 6... Nxe4 přehlédl jsi možnost braní s šachem: motivem byla právě možnost 6... Bxf2+. Motorová větev, nikoli skutečný průběh partie, pokračuje: „7. Ke2 7... Nxd5 8. Qxd8+ 8... Nxd8“. Pozdější 9... Nd6 vedlo do matu; správně bylo Nd4, ale fakta mechanismus této matové hrozby neuvádějí.

#### Co se povedlo
Zahájení je v přehledu označeno jako tvoje nejpevnější fáze, což je jediný doložený pozitivní údaj o průběhu. ACPL neberu jako měřítko výkonu, protože ji zkreslila matová odchylka.

#### Do další hry
Když tě láká vzít soupeřovu figuru, tak před tahem zkontroluj, zda nemáš k dispozici braní se šachem. Cvičení (10 minut): znovu projdi pozici před chybným braním, sepiš kandidátní braní a ověř, zda mezi nimi najdeš Bxf2+; správnost ihned porovnej s uvedenou motorovou větví.

---

### gold-v2 · OpenRouter / openai/gpt-6-luna

Model `openai/gpt-6-luna` (OpenRouter) · prompt `gold-v2` · 881 znaků · deterministický gate: **PASS**

- LLM recenze, deepseek-v4.1-flash (vs gold-v1): critical_error: **ne** · průměr 6 os: 4.67

#### Co se stalo

Jako černý jsi partii prohrál. Všech pět flagovaných chyb spadá do zahájení; ACPL kvůli matové odchylce nepoužívám k hodnocení hry.

#### Klíčový moment

U 6...Nxe4 je jako motiv uvedeno braní; správně bylo Bxf2+. Co přesně jsi při tahu přehlédl, fakta neuvádějí. Pokračování nejlepšího tahu bylo 6... Bxf2+ 7. Ke2 7... Nxd5 8. Qxd8+ 8... Nxd8 — jde o motorovou větev, ne o průběh partie. Rozhodující 9... Nd6 vedlo do matu; správně bylo Nd4.

#### Co se povedlo

Ověřená fakta neuvádějí konkrétní povedený tah, který bych mohl pochválit. Označení zahájení za nejpevnější fázi neznamená, že v ní nebyly chyby.

#### Do další hry

Když zvažuješ braní, tak se zeptej: „Je v této pozici k dispozici lepší šach, jako Bxf2+?“ Cvičení (10 minut): zpaměti přehraj větev 6... Bxf2+ 7. Ke2 7... Nxd5 8. Qxd8+ 8... Nxd8 a pak ověř, zda sedí s uvedeným pokračováním nejlepšího tahu.

---

### gold-v3 · OpenRouter / openai/gpt-6-luna (facts v0.2)

Model `openai/gpt-6-luna` (OpenRouter) · prompt `gold-v3` · 759 znaků · deterministický gate: **PASS**

- LLM recenze, deepseek-v4.1-flash (vs gold-v2/facts02): critical_error: **ne** · průměr 6 os: 4.33

#### Co se stalo
Partii jsi jako černý prohrál. Chyby se objevily v zahájení; po 3... Nc6 šance na výhru klesla z 50 % na 40 %, přičemž správně bylo Nf6.

#### Klíčový moment
Po 6... Nxe4 správně bylo Bxf2+; podle faktů se tu uplatňuje motiv braní. Motorová větev, nikoli skutečný průběh partie: 6... Bxf2+ 7. Ke2 7... Nxd5 8. Qxd8+ 8... Nxd8. Tah 9... Nd6 vedl do matu, správně bylo Nd4; mechanismus této hrozby fakta neuvádějí.

#### Co se povedlo
Z tvých tahů bylo pět nejlepších. To je konkrétní důkaz, že jsi v partii našel i přesná rozhodnutí.

#### Do další hry
Když zvažuješ braní, tak si polož otázku: je tu také taktický tah jako Bxf2+? Cvičení (10 minut): v pozici před 6... Nxe4 najdi Bxf2+ a porovnej svůj výpočet s uvedeným pokračováním nejlepšího tahu.

---

### gold-v1 · OpenRouter / anthropic/claude-haiku-5.5

Model `anthropic/claude-haiku-5.5` (OpenRouter) · prompt `gold-v1` · 1200 znaků · deterministický gate: **PASS**

#### Co se stalo
Hrál jsi za černého ve Vídeňské hře a partii jsi prohrál (výsledek 1-0). Všech pět flagovaných chyb spadá do zahájení: dvě hrubé a tři nepřesnosti. ACPL je v tomto případě zkreslené matovou odchylkou, takže podle něj úroveň hry nehodnotím.

#### Klíčový moment
Zlom přišel po 6... Nxe4, kde šance klesla z 70 % na 15 %. Správně bylo 6... Bxf2+, tedy šach místo braní. Motorová větev 6... Bxf2+ 7. Ke2 Nxd5 8. Qxd8+ Nxd8 je jen hypotetická linie, ne skutečný průběh. Už dříve, po 3... Nc6 (50 % → 40 %), bylo správně Nf6. Jak přesně tyto dva tahy spolu souvisejí, z faktů nevidím, mezi nimi tedy nevyvozuji přímou kauzalitu.

#### Co se povedlo
Po 3... Nc6 zůstala pozice hratelná: šance klesla jen z 50 % na 40 %, takže zásadní zhoršení přišlo až později. Kdo sleduje takové zlomy v grafu, dokáže je rychle najít a porovnat s motorovou větví.

#### Do další hry
Když vidíš braní figury, tak před tahem zkontroluj, zda neexistuje šach nebo tah s hrozbou, který je silnější. Kontrolní otázka: „Je tenhle šach nebo hrozba lepší než braní?“
Cvičení (10 minut): Vrať se k pozici po 5... a u každého braní napiš, zda existuje šach nebo hrozba, a zvol tah až potom. Správnost ověř proti 6... Bxf2+.

---

## gold-04

`YFsNlQrQ` · hráč za **černý** · split dev · depth 14

> **Ověřená fakta (fact pack, vstup pro LLM):**
>
> Výsledek: 1-0. Hráč hraje za: černý. Výsledek pro hráče: PROHRA (černý partii prohrál). Zahájení: King's Gambit Declined: Falkbeer Countergambit, Charousek Gambit Accepted. Tempo: 180+2.
> ACPL je zkreslená matovou odchylkou; nehodnoť podle ní úroveň hry.
> Profil fází: zahájení (ACPL 16.8, tahů 10, chyb 2); střední hra (ACPL 958.7, tahů 10, chyb 2).
> Tvoje tahy: celkem 20, nejlepších 14, dobrých 2, nepřesností 2, chyb 1, hrubých chyb 1.
> Flagované tahy celkem: 4.
> Zlomové tahy hráče (seřazeno podle dopadu na šanci na výhru):
> - 3... e4, šance na výhru 55 % → 45 %, zahájení, nepřesnost, správně bylo exf4. Pokračování nejlepšího tahu: 3... exf4 4. Nf3 4... Nf6 5. Bb5+ 5... c6
> - 7... O-O, šance na výhru 40 % → 30 %, zahájení, nepřesnost, správně bylo Bf5. Pokračování nejlepšího tahu: 7... Bf5 8. Nc3 8... Qe7 9. Bd2 9... Nd7
> - Rozhodující tah: 20... Kf8, do matu, správně bylo Kg7
> Chyby celkem: 1× hrubá chyba, 1× chyba, 2× nepřesnost.
> Chyby podle fází: zahájení 2, střední hra 2.
> Nejvíc chyb ve fázi: zahájení (2).
> Možné vzorce (hypotézy, ne potvrzené návyky): tunelové vidění.
> Patterny jsou hypotézy z jedné partie: 2 z 4 flagovaných tahů mělo pojmenovaný vzorec.
> Nejpevnější fáze: zahájení.

### base-v2 · OpenCode Go / glm-5.3-flash (produkční prompt)

Model `glm-5.3-flash` (OpenCode Go) · prompt `base-v2` · 1303 znaků · deterministický gate: **PASS**

- LLM recenze, baseline (subq-savant-1.4-free): critical_error: **ANO (unsupported_phase_or_cause)** · průměr 6 os: 3.83
- LLM recenze, deepseek-v4.1-flash: critical_error: **ANO (false_certainty_or_engine_worship, unsupported_number)** · průměr 6 os: 3.50

#### Co se stalo
Prohrál jsi Falkbeerův protigambit, ale partii nerozhodla střední hra – dvě chyby padly hned v zahájení. Už 3... e4 místo exf4 tě stálo o deset procent šance; nejlepší pokračování bylo 3... exf4 4. Nf3 4... Nf6 5. Bb5+ 5... c6. Druhou nepřesnost přidal 7... O-O, kde bylo na místě Bf5 a pak 7... Bf5 8. Nc3 8... Qe7 9. Bd2 9... Nd7.

#### Klíčový moment
Rozhodl 20... Kf8 – tah do matu, správně bylo Kg7. To je typ tunelového vidění: soustředil ses na jednu myšlenku a přehlédl, že král na f8 padá. ACPL ve střední hře je zkreslená matem, takže si od ní neslibuj obraz o úrovni hry – reálný problém jsou dva tahy: 20... Kf8 a dřívější odchylky v zahájení.

#### Co se povedlo
Zahájení je tvá nejsilnější fáze a ACPL 16.8 v prvních deseti tazích to potvrzuje – Charousekův gambit jsi zvládl teoreticky. Problém nebyl znalost varianty, ale výběr konkrétního tahu v ní. To je dobrý základ: když opravíš výběr, zahájení tě drží ve hře.

#### Do další hry
Když v zahájení volíš mezi dvěma přirozenými tahy (jako 3... e4 vs. exf4), tak si před zahráním řekni, co tah dělá s nejcennějšími figurami – králem a střelci – a teprve pak ho zahraj.
Cvičení (10 minut): vezmi tuto partii a u tahu 20... Kf8 si napiš, co tě vedlo k němu a proč Kg7 bylo jiné; pak zopakuj stejnou kontrolu u 3... e4 a 7... O-O.

---

### gold-v1 · OpenCode Go / glm-5.3-flash (experiment)

Model `glm-5.3-flash` (OpenCode Go) · prompt `gold-v1` · 1532 znaků · deterministický gate: **PASS**

- LLM recenze, baseline (subq-savant-1.4-free): critical_error: **ne** · průměr 6 os: 4.33
- LLM recenze, deepseek-v4.1-flash: critical_error: **ne** · průměr 6 os: 4.50

#### Co se stalo
Prohrál jsi jako černý ve Falkbeerově protigambitu, a to dvěma způsoby: drobnými nepřesnostmi hned v zahájení a pak jedním rozhodujícím tahem ve střední hře. Zahájení mělo 2 chyby, střední hra také 2, ale dopad byl zásadně rozdílný – první dvě tě stály jen procenta, poslední partii.

#### Klíčový moment
Rozhodující okamžik přišel tahem 20... Kf8, který byl flagován „do matu“; správně bylo Kg7. Tah 20... Kf8 tě poslal do ztracené pozice, zatímco Kg7 držel hru. Co přesně jsi v té pozici přehlédl, fakta neříkají – ale samotný rozdíl mezi těmito dvěma tahy krále rozhodl o výsledku. To je tah, který stojí za zpětnou analýzu na desce.

#### Co se povedlo
Tvá zahájení příprava nebyla problém – právě zahájení je tvá nejpevnější fáze. I flagované tahy 3... e4 a 7... O-O byly jen nepřesnosti: po 3... e4 stačilo hrát exf4 (motorová linie pokračovala 4. Nf3 Nf6 5. Bb5+ c6) a místo 7... O-O bylo lepší Bf5. Jde o jemné volby, ne o nepochopení varianty.

#### Do další hry
Vzorec „tunelové vidění“ se tu objevil u 2 ze 4 flagovaných tahů – je to ale hypotéza z jedné partie, ne potvrzený návyk. Přesto dává smysl jedna kontrola:

Když zvažuješ tah krále (rocháda nebo ústup), tak se před ním zeptej: „kam míří soupeřovy figury a kde bude král za třemi tahy?“

Cvičení (10 minut): vezmi tuto partii, postav pozici před 20... Kf8 a najdi, proč Kg7 funguje a Kf8 ne. Pak projdi 3... e4 a 7... O-O a u každého řekni nahlas, co druhý kandidátský tah (exf4, Bf5) dělá jinak. Ověříš si to hned – motor ti ukáže správné pokračování.

---

### gold-v1 · OpenRouter / openai/gpt-6-luna (výchozí model)

Model `openai/gpt-6-luna` (OpenRouter) · prompt `gold-v1` · 676 znaků · deterministický gate: **FAIL (hard_validator_violation)**

- LLM recenze, deepseek-v4.1-flash (vs gold-v2): critical_error: **ANO (unsupported_phase_or_cause)** · průměr 6 os: 4.50

#### Co se stalo
Partii jsi jako černý prohrál. Chyby se rozdělily mezi zahájení a střední hru; ACPL kvůli matové odchylce nevypovídá o úrovni hry.

#### Klíčový moment
Rozhodující bylo 20... Kf8: přehlédl jsi, že tento tah vede k matu; správně bylo Kg7. Fakta neuvádějí konkrétní mechanismus matu, proto ho nelze blíže popsat.

#### Co se povedlo
Zahájení je v hodnocení uvedeno jako nejpevnější fáze. Fakta ale neukazují konkrétní povedený tah, který bych mohl vyzdvihnout.

#### Do další hry
Když při obraně zvažuješ tah králem, ověř si: „Vede můj tah k matu?“ Cvičení (10 minut): Otevři pozici před 20... Kf8, porovnej tento tah s Kg7 a v analýze ověř, který z nich se vyhne matu.

---

### gold-v2 · OpenRouter / openai/gpt-6-luna

Model `openai/gpt-6-luna` (OpenRouter) · prompt `gold-v2` · 641 znaků · deterministický gate: **PASS**

- LLM recenze, deepseek-v4.1-flash (vs gold-v1): critical_error: **ne** · průměr 6 os: 4.33

#### Co se stalo
Prohrál jsi černými. V zahájení byly dvě nepřesnosti, mimo jiné 3... e4; ve střední hře byly také dvě chyby.

#### Klíčový moment
Rozhodující bylo 20... Kf8, po kterém přišel mat; správně bylo Kg7. U tohoto tahu fakta neuvádějí motiv ani pokračování, takže konkrétní příčinu nelze určit.

#### Co se povedlo
Zahájení je označené jako nejpevnější fáze, přestože v něm byly chyby. ACPL výkon nehodnotím, protože je zkreslená matovou odchylkou.

#### Do další hry
Když v zahájení zvažuješ e4 místo exf4, tak se zeptej: Je exf4 správná volba? Cvičení (10 minut): porovnej kandidáty e4 a exf4 a ověř v zápisu faktů, že správně bylo exf4.

---

### gold-v3 · OpenRouter / openai/gpt-6-luna (facts v0.2)

Model `openai/gpt-6-luna` (OpenRouter) · prompt `gold-v3` · 614 znaků · deterministický gate: **PASS**

- LLM recenze, deepseek-v4.1-flash (vs gold-v2/facts02): critical_error: **ne** · průměr 6 os: 4.50

#### Co se stalo
Prohrál jsi černými. V zahájení byla nepřesnost 3... e4; správně bylo exf4.

#### Klíčový moment
Rozhodující tah 20... Kf8 vede do matu, správně bylo Kg7. Přesný mechanismus matu ve faktech není, proto ho nedovozuji.

#### Co se povedlo
V partii máš zaznamenáno 14 nejlepších a 2 dobré tahy. I vedle nepřesných rozhodnutí se tedy objevily konkrétní přesné volby.

#### Do další hry
Když v rozhodující pozici vybíráš královský tah, tak se zeptej: „Která volba nevede do matu?“ Cvičení (10 minut): přehraj pozici před 20... Kf8, porovnej Kf8 s Kg7 a ověř podle faktů, že Kf8 vede do matu a správně bylo Kg7.

---

### gold-v1 · OpenRouter / anthropic/claude-haiku-5.5

Model `anthropic/claude-haiku-5.5` (OpenRouter) · prompt `gold-v1` · 1390 znaků · deterministický gate: **FAIL (hard_validator_violation; claim_moves)**

#### Co se stalo
Hrál jsi za černé a partii jsi prohrál (výsledek 1-0). Zahájení bylo Falkbeer Countergambit v King's Gambit Declined, Charousek Gambit Accepted, tempo 180+2. Chyby se rozdělily rovnoměrně: dvě v zahájení a dvě ve střední hře. Hlavní vzorec, který z partie vidím, je tunelové vidění, ale jde jen o hypotézu z jedné partie.

#### Klíčový moment
Rozhodující tah byl 20... Kf8, po kterém následoval mat. Správně bylo 20... Kg7. Fakta neuvádějí, jaká hrozba nebo mat to byl, takže konkrétní mechanismus nepopisuji. Už v zahájení klesla šance po 3... e4 z 55 % na 45 %; správně bylo 3... exf4. Motorová větev ukazuje 4. Nf3 Nf6 5. Bb5+ c6, je to ale hypotetická linie, ne skutečný průběh.

#### Co se povedlo
Zahájení jsi odehrál s jen dvěma flagovanými tahy a jejich dopad na partii je jasně dohledatelný. Právě na nich se dá ukázat, kde jsi měl jinak rozhodnout.

#### Do další hry
Když musíš zahrát tah krále v ostré pozici, tak zkontroluj, jaké pole nový tah ponechá soupeři pod kontrolou; porovnej ho s alternativou, která krále ponechá v bezpečí, jako 20... Kg7. Kontrolní otázka: „Které pole po tomto tahu soupeř ovládá a je v něm můj král?“

Cvičení (10 minut): Nastav pozici po 3. Nf3 a zahraj proti stejnému soupeři tah 3... exf4 místo 3... e4. Pak nastav pozici po 20... Kf8 a zahraj 20... Kg7. U každé varianty ověř v analýze, která alternativa drží materiál a bezpečí krále.

---

## gold-05

`ZWFunp6Y` · hráč za **černý** · split dev · depth 14

> **Ověřená fakta (fact pack, vstup pro LLM):**
>
> Výsledek: 0-1. Hráč hraje za: černý. Výsledek pro hráče: VÝHRA (černý partii vyhrál). Zahájení: Indian Defense: Accelerated London System. Tempo: 600+0.
> Průměrná ztráta na tah: 8.8 (míra ztrát, ne známka).
> Profil fází: zahájení (ACPL 10.9, tahů 10, chyb 0); střední hra (ACPL 6.9, tahů 11, chyb 0).
> Fáze bez zaznamenané chyby: zahájení, střední hra.
> Tvoje tahy: celkem 21, nejlepších 17, dobrých 4.
> Nejpevnější fáze: střední hra.

### base-v2 · OpenCode Go / glm-5.3-flash (produkční prompt)

Model `glm-5.3-flash` (OpenCode Go) · prompt `base-v2` · 1137 znaků · deterministický gate: **PASS**

- LLM recenze, baseline (subq-savant-1.4-free): critical_error: **ne** · průměr 6 os: 4.50
- LLM recenze, deepseek-v4.1-flash: critical_error: **ANO (unsupported_phase_or_cause, false_certainty_or_engine_worship)** · průměr 6 os: 4.00

#### Co se stalo
Vyhrál jsi za černého v Indian Defense: Accelerated London System při tempu 600+0. Průměrná ztráta na tah 8.8 je na rychlé tempo velmi slušná. Zahájení (ACPL 10.9) i střední hra (ACPL 6.9) proběhly bez jediné označené chyby.

#### Klíčový moment
Ve faktech není žádný flagovaný tah, takže konkrétní rozhodující okamžik nemohu citovat. Soudě podle profilu fází byla tvá nejsilnější fází střední hra – tam jsi udržel nejmenší ztráty a pravděpodobně tam se rozhodlo o převaze. Detailní mechanismus výhry mi data bohužel neukazují.

#### Co se povedlo
Největší hodnota této partie je, že jsi nezaváhal ani v jedné fázi – nula chyb v zahájení i střední hře. To znamená, že tvá příprava proti London systému funguje a v časovém stresu 600+0 jsi udržel klidné rozhodování. Tento typ partie si zaslouží uložit jako vzor.

#### Do další hry
Když nastoupí Accelerated London System, tak si po partii zapiš, který tahový pořad ti vyšel, ať ho můžeš opakovat. Cvičení (10 minut): přehraj tuto partii tah po tahu a u každého svého tahu si řekni, jaký plán protistrany jsi v tu chvíli viděl – tím z konkrétní výhry uděláš opakovatelný vzorec.

---

### gold-v1 · OpenCode Go / glm-5.3-flash (experiment)

Model `glm-5.3-flash` (OpenCode Go) · prompt `gold-v1` · 1242 znaků · deterministický gate: **PASS**

- LLM recenze, baseline (subq-savant-1.4-free): critical_error: **ne** · průměr 6 os: 4.33
- LLM recenze, deepseek-v4.1-flash: critical_error: **ne** · průměr 6 os: 4.33

#### Co se stalo
Vyhrál jsi za černého v Accelerated London System na tempu 600+0. Průměrná ztráta na tah 8.8 je na bleskovém tempu velmi čistý výkon. Ve faktech ale nejsou žádné konkrétní tahy, takže nemohu rozebírat jednotlivá rozhodnutí.

#### Klíčový moment
Konkrétní zlomový tah se ve faktech neuvádí, takže ho nebudu vymýšlet. To, co data říkají jasně: žádná fáze nebyla slabá a střední hra byla tvou nejpevnější fází (ACPL 6.9 na 11 tazích). To znamená, že jsi udržel přesnost právě tam, kde se na blesku obvykle ztrácí.

#### Co se povedlo
Zahájení zvládneš bez chyb (ACPL 10.9, 0 chyb) a střední hrou jsi prošel ještě čistěji. Na 600+0 je udržet nulový počet chyb v obou fázích reálný rozdíl – soupeř pravděpodobně začal chybovat dřív než ty. To je pozorovatelný výkon, ne náhoda.

#### Do další hry
Když vstoupíš do střední hry po zahájení, tak si u každého tahu řekni: „Co mi tahle figura umožní v příštích dvou tazích?“ – tvůj profil ukazuje, že přesně v této fázi hraješ nejlépe, a stojí za to ten návyk upevnit.

Cvičení (10 minut): vezmi tuto partii a projdi jen svých 11 tahů střední hry; u každého si zapiš jednou větou, co tah dělal pro aktivitu figur. Ověříš si tím, proč byla fáze tak čistá, a získáš vzorec, který můžeš opakovat.

---

### gold-v1 · OpenRouter / openai/gpt-6-luna (výchozí model)

Model `openai/gpt-6-luna` (OpenRouter) · prompt `gold-v1` · 731 znaků · deterministický gate: **PASS**

- LLM recenze, deepseek-v4.1-flash (vs gold-v2): critical_error: **ne** · průměr 6 os: 4.50

#### Co se stalo
Partii jsi jako černý vyhrál. V zahájení byl ACPL 10.9 a ve střední hře 6.9; v obou fázích záznam uvádí 0 chyb.

#### Klíčový moment
Fakta neuvádějí konkrétní kritický tah ani motiv, takže příčinu rozhodujícího obratu nelze spolehlivě popsat. Bez tahů také nejde určit, které rozhodnutí vedlo k výhře.

#### Co se povedlo
Střední hra je označená jako tvoje nejpevnější fáze. Její nižší ACPL a nulový počet evidovaných chyb ukazují, že právě tam byl tvůj výkon podle záznamu nejstabilnější.

#### Do další hry
Když ve střední hře vybíráš tah, tak se zeptej: „Jaká je nejlepší soupeřova odpověď?“ Cvičení (10 minut): přehraj střední hru, před každým svým tahem si napiš soupeřovu nejsilnější odpověď a pak ji ověř v analýze.

---

### gold-v2 · OpenRouter / openai/gpt-6-luna

Model `openai/gpt-6-luna` (OpenRouter) · prompt `gold-v2` · 735 znaků · deterministický gate: **PASS**

- LLM recenze, deepseek-v4.1-flash (vs gold-v1): critical_error: **ne** · průměr 6 os: 4.50

#### Co se stalo
Vyhrál jsi černými v Indian Defense: Accelerated London System. Fakta neobsahují zápis tahů, takže průběh partie nelze konkrétně popsat.

#### Klíčový moment
Mechanismus rozhodujícího momentu ani konkrétní tahy ve faktech nejsou; nelze proto určit, co jsi přehlédl, ani citovat dva tahy s čísly. Z výsledku samotného průběh nedovozuji.

#### Co se povedlo
V zahájení byly 0 chyb a ve střední hře také 0 chyb; střední hra je uvedena jako nejpevnější fáze. Bez záznamu tahů nelze pochválit konkrétní rozhodnutí.

#### Do další hry
Když rozebíráš partii bez úplného zápisu, tak nejdřív ověř tahy proti originálnímu záznamu. Cvičení (10 minut): porovnej úplný zápis této partie s originálním záznamem a ověř správnost shodou tahů.

---

### gold-v3 · OpenRouter / openai/gpt-6-luna (facts v0.2)

Model `openai/gpt-6-luna` (OpenRouter) · prompt `gold-v3` · 657 znaků · deterministický gate: **PASS**

- LLM recenze, deepseek-v4.1-flash (vs gold-v2/facts02): critical_error: **ne** · průměr 6 os: 4.33

#### Co se stalo
Vyhrál jsi černými. Zahájení mělo 10 tahů bez chyby a ve střední hře jsi odehrál 11 tahů, také bez zaznamenané chyby.

#### Klíčový moment
Žádný flagovaný ani zlomový tah nebyl zaznamenán, takže z podkladů nelze určit konkrétní rozhodnutí ani jeho motiv.

#### Co se povedlo
Z celkem 21 tahů bylo 17 nejlepších a 4 dobré. Nejpevnější fází byla střední hra; zvládl jsi ji bez zaznamenané chyby.

#### Do další hry
Když po partii přehráváš zahájení, tak se u každého tahu zeptej: co změnil soupeřův poslední tah?  
Cvičení (10 minut): bez enginu přehraj partii, rozděl tahy na zahájení a střední hru a ověř, že v obou fázích nebyla zaznamenána chyba.

---

### gold-v1 · OpenRouter / anthropic/claude-haiku-5.5

Model `anthropic/claude-haiku-5.5` (OpenRouter) · prompt `gold-v1` · 965 znaků · deterministický gate: **PASS**

#### Co se stalo
Vyhrál jsi za černé v zahájení Indian Defense: Accelerated London System, tempo 600+0. Průměrná ztráta na tah vyšla 8.8, což je míra ztrát, ne známka.

#### Klíčový moment
Podklady neobsahují konkrétní tahy ani pozice, takže nemohu ukázat jednotlivý zlomový tah. Víme jen, že v zahájení (ACPL 10.9, 10 tahů) i ve střední hře (ACPL 6.9, 11 tahů) nevznikla žádná označená chyba. Přesný rozhodující moment proto z faktů určit nelze.

#### Co se povedlo
Střední hra byla tvá nejpevnější fáze: 11 tahů bez označené chyby a nejnižší ACPL ze dvou fází. Na partii si můžeš ověřit, že jsi v těchto tazích nedal soupeři žádný označený prostor.

#### Do další hry
Když se v zahájení rozhoduješ mezi dvěma rozvojovými tahy, tak před zahráním zkontroluj, který soupeřův tah na tebe v dalším kroku nejvíc tlačí. Cvičení (10 minut): vezmi si jednu svou zahajovací partii, u každého tahu v prvních deseti tazích napiš nejsilnější soupeřovu odpověď a ověř ji na šachovnici.

---

## gold-06

`2uxfFAfU` · hráč za **bílý** · split dev · depth 14

> **Ověřená fakta (fact pack, vstup pro LLM):**
>
> Výsledek: 1-0. Hráč hraje za: bílý. Výsledek pro hráče: VÝHRA (bílý partii vyhrál). Zahájení: Rat Defense: Small Center Defense. Tempo: 180+2.
> ACPL je zkreslená matovou odchylkou; nehodnoť podle ní úroveň hry.
> Profil fází: zahájení (ACPL 9.8, tahů 10, chyb 0); střední hra (ACPL 59.0, tahů 15, chyb 8); koncovka (ACPL 764.0, tahů 12, chyb 2).
> Fáze bez zaznamenané chyby: zahájení.
> Tvoje tahy: celkem 37, nejlepších 21, dobrých 6, nepřesností 7, chyb 2, hrubých chyb 1.
> Flagované tahy celkem: 10.
> Zlomové tahy hráče (seřazeno podle dopadu na šanci na výhru):
> - 13. d5, šance na výhru 90 % → 80 %, střední hra, chyba, správně bylo Bxh7, zahraný tah byl až 2. nejlepší. Pokračování nejlepšího tahu: 13. Bxh7 13... Rxh7 14. d5 14... exd5 15. cxd5. Po zahrání: 13... b5 14. cxb5 14... Nxe5 15. Nxe5
> - 19. f4, šance na výhru 90 % → 65 %, střední hra, chyba, správně bylo Ng3, zahraný tah byl až 3. nejlepší. Pokračování nejlepšího tahu: 19. Ng3 19... f6 20. Kg1 20... Kf8 21. Bg6. Po zahrání: 19... Rh4 20. Qg3 20... Qf6 21. Be3
> Chyby celkem: 1× hrubá chyba, 2× chyba, 7× nepřesnost.
> Chyby podle fází: střední hra 8, koncovka 2.
> Nejvíc chyb ve fázi: střední hra (8).
> Opakovaný motiv chyb: braní (3×) — hypotéza, ne potvrzený návyk.
> Možné vzorce (hypotézy, ne potvrzené návyky): tunelové vidění.
> Patterny jsou hypotézy z jedné partie: 9 z 10 flagovaných tahů mělo pojmenovaný vzorec.
> Nejpevnější fáze: zahájení.

### base-v2 · OpenCode Go / glm-5.3-flash (produkční prompt)

Model `glm-5.3-flash` (OpenCode Go) · prompt `base-v2` · 1239 znaků · deterministický gate: **PASS**

- LLM recenze, baseline (subq-savant-1.4-free): critical_error: **ne** · průměr 6 os: 4.00
- LLM recenze, deepseek-v4.1-flash: critical_error: **ANO (invented_or_misattributed_move, false_certainty_or_engine_worship)** · průměr 6 os: 2.50

#### Co se stalo
Vyhrál jsi, ale partie tě stála víc úsilí, než musela. Zahájení (Small Center Defense) zvládneš bez chyby, pak ale ve střední hře přišlo 8 chyb a koncovka ti ACPL prakticky rozbila matová odchylka – podle ní si úroveň nevyčítej.

#### Klíčový moment
Dva tahy tě stály nejvíc. Nejprve 13. d5 (90 % → 80 %): správně bylo 13. Bxh7, po čemž následuje 13... Rxh7 14. d5 14... exd5 15. cxd5 – tedy stejný útok, ale s vyhraným pešákem. Pak 19. f4 (90 % → 65 %): správně bylo 19. Ng3 s plánem 19... f6 20. Kg1 21. Bg6; po tvém f4 přišlo 19... Rh4 a černý se dostal do hry. V obou případech jsi viděl hlavní motiv (útok, pěšec), ale zvolil jsi slabší pořadí tahů – vzorec „tunelové vidění“ se tu opakuje.

#### Co se povedlo
Zahájení je tvá nejsilnější fáze – 10 tahů bez jediné chyby. A hlavně: i po obou zásazích jsi měl šanci na výhru 65–80 %, takže pozici jsi udržel a dovedl ji do vítězného konce.

#### Do další hry
Když se chystáš na útočný tah na královském křídle, tak než ho zahrá­š, zkontroluj nejdřív, jestli neexistuje taktické braní (Bxh7, Nxe5) – tvůj opakovaný motiv „braní“ ukazuje, že právě tam ztrácíš. Cvičení (10 minut): vezmi pozice po 13. d5 a 19. f4, najdi v nich nejlepší braní a porovnej ho s tvým zvoleným tahem.

---

### gold-v1 · OpenCode Go / glm-5.3-flash (experiment)

Model `glm-5.3-flash` (OpenCode Go) · prompt `gold-v1` · 1418 znaků · deterministický gate: **PASS**

- LLM recenze, baseline (subq-savant-1.4-free): critical_error: **ne** · průměr 6 os: 3.67
- LLM recenze, deepseek-v4.1-flash: critical_error: **ANO (false_certainty_or_engine_worship, unsupported_phase_or_cause)** · průměr 6 os: 3.50

#### Co se stalo
Vyhrál jsi, ale partie tě stála víc úsilí, než bylo potřeba. Zahájení (Small Center Defense) mělo nulové chyby, pak se ale ve střední hře nakupilo 8 chyb a koncovka se výrazně zkomplikovala. Výsledek 1-0 drží, kvalita rozhodnutí za ním ale zaostávala.

#### Klíčový moment
Dva tahy tě stály nejvíc. V 13. tahu jsi zahrál d5, správně bylo Bxh7 — motorová linie ukazuje, že po 13. Bxh7 Rxh7 14. d5 exd5 15. cxd5 zůstáváš plně ve hře, zatímco tvé pořadí tahů dalo soupeři protiútok 13... b5. Podobně 19. f4 místo Ng3 otevřelo soupeři 19... Rh4 a šance ti klesla z 90 % na 65 %. V obou případech jsi zvolil druhou či třetí nejlepší možnost — typický obraz tunelového vidění, kdy jsi sledoval jeden plán a přehlédl silnější zásah. U 13. tahu jsi navíc zvolil braní typu „nejdřív pěšec, pak útok“ místo obráceného pořadí.

#### Co se povedlo
Zahájení bylo čisté — 10 tahů bez jediné chyby, to je tvá nejsilnější fáze. A hlavně: i po poklesu na 65 % jsi partii dotáhl do výhry, takže jsi v horší pozici nepanikařil a našel cestu k vítězství.

#### Do další hry
Když se chystáš hrát útok na královském křídle, tak se před tahem zeptej: „Nemůžu nejdřív brát něčím, co soupeře váže?“ — u 13. tahu to znamenalo Bxh7 před d5. Cvičení (10 minut): vezmi pozici před 13. d5, nastav si šachovnici a najdi pořadí tahů Bxh7 a d5 tak, aby soupeř neměl protihru; ověř si správnost tím, že po 13... Rxh7 najdeš pokračování 14. d5.

---

### gold-v1 · OpenRouter / openai/gpt-6-luna (výchozí model)

Model `openai/gpt-6-luna` (OpenRouter) · prompt `gold-v1` · 1039 znaků · deterministický gate: **PASS**

- LLM recenze, deepseek-v4.1-flash (vs gold-v2): critical_error: **ne** · průměr 6 os: 4.50

#### Co se stalo
Partii jsi vyhrál. Chyby se objevily ve střední hře i koncovce; ACPL je zkreslená matovou odchylkou, proto podle ní výkon nehodnotím.

#### Klíčový moment
U 13. d5 jsi minul možnost Bxh7. Hypotetická větev nejlepšího tahu je 13. Bxh7 13... Rxh7 14. d5 14... exd5 15. cxd5; větev po zahraném tahu začíná 13... b5 14. cxb5 14... Nxe5 15. Nxe5. U 19. f4 bylo správně Ng3: hypotetická větev pokračuje 19. Ng3 19... f6 20. Kg1 20... Kf8 21. Bg6, zatímco po zahraném tahu motor ukazuje 19... Rh4 20. Qg3 20... Qf6 21. Be3. Jde o motorové větve, ne o skutečný průběh; fakta konkrétní motiv těchto přehlédnutí nepojmenovávají.

#### Co se povedlo
Zahájení jsi odehrál bez chyby a bylo nejpevnější fází partie. To je konkrétní úsek, ve kterém jsi soupeři nedal příležitost tě potrestat za nepřesnost.

#### Do další hry
Když zvažuješ pěšcový tah, tak se zeptej: „Mám před ním silnější možnost jinou figurou?“ Cvičení (10 minut): vrať se k pozicím před 13. d5 a 19. f4, zapiš nejlepší tah a hned ho ověř proti uvedeným možnostem Bxh7 a Ng3.

---

### gold-v2 · OpenRouter / openai/gpt-6-luna

Model `openai/gpt-6-luna` (OpenRouter) · prompt `gold-v2` · 708 znaků · deterministický gate: **PASS**

- LLM recenze, deepseek-v4.1-flash (vs gold-v1): critical_error: **ne** · průměr 6 os: 4.83

#### Co se stalo
Partii jsi vyhrál. Nejvíc chyb přišlo ve střední hře: 8, zatímco v koncovce byly 2.

#### Klíčový moment
Při 13. d5 jsi minul lepší kandidát 13. Bxh7; podobně při 19. f4 bylo správně 19. Ng3. Fakta neuvádějí motiv ani příčinu těchto voleb, takže je nelze určit.

#### Co se povedlo
V zahájení jsi odehrál bez chyb; podle profilu to byla tvoje nejpevnější fáze. Tuhle přesnost se podařilo udržet lépe než ve zbytku partie.

#### Do další hry
Když zvažuješ pěšcový tah a připadá v úvahu také tah figurou, tak porovnej jejich pokračování před volbou. Cvičení (10 minut): bez motoru projdi pozici před rozhodnutím z klíčového momentu, vyber kandidáta a ověř si ho proti doporučenému tahu uvedenému výše.

---

### gold-v3 · OpenRouter / openai/gpt-6-luna (facts v0.2)

Model `openai/gpt-6-luna` (OpenRouter) · prompt `gold-v3` · 882 znaků · deterministický gate: **PASS**

- LLM recenze, deepseek-v4.1-flash (vs gold-v2/facts02): critical_error: **ne** · průměr 6 os: 4.67

#### Co se stalo
Partii jsi vyhrál. Chyb bylo 8 ve střední hře a 2 v koncovce; zahájení proběhlo bez zaznamenané chyby. ACPL nehodnotím, protože jej zkresluje matová odchylka.

#### Klíčový moment
U 13. d5 byla správná volba Bxh7; pokračování nejlepšího tahu je 13. Bxh7 13... Rxh7 14. d5 14... exd5 15. cxd5. U 19. f4 bylo správně Ng3; pokračování nejlepšího tahu je 19. Ng3 19... f6 20. Kg1 20... Kf8 21. Bg6. Konkrétní motiv, který vysvětluje, co jsi přehlédl, fakta neuvádějí.

#### Co se povedlo
Z tvých 37 tahů bylo 21 nejlepších a 6 dobrých. To jsou konkrétní povedená rozhodnutí, i když přehled neuvádí jejich čísla.

#### Do další hry
Když zvažuješ pěšcový tah podobný 13. d5 nebo 19. f4, tak se zeptej: porovnal jsem ho s uvedenou správnou alternativou? Cvičení (10 minut): zakryj si Bxh7 a Ng3, vybav si správné tahy pro obě rozhodnutí a ověř je proti pokračováním uvedeným výše.

---

### gold-v1 · OpenRouter / anthropic/claude-haiku-5.5

Model `anthropic/claude-haiku-5.5` (OpenRouter) · prompt `gold-v1` · 1300 znaků · deterministický gate: **PASS**

#### Co se stalo
Za bílé jsi vyhrál partii Rat Defense: Small Center Defense při tempu 180+2. Zahájení jsi zahrál bez chyby (ACPL 9.8) a většina problémů přišla ve střední hře, kde bylo 8 chyb z 10 flagovaných tahů. ACPL v koncovce (764.0) je zkreslené matovou odchylkou, takže podle něj svou úroveň nehodnoť.

#### Klíčový moment
Hlavní zlom byl 13. d5, kde šance klesla z 90 % na 80 %. Správně bylo 13. Bxh7, motorová větev ukazuje 13... Rxh7 14. d5 exd5 15. cxd5. Ve faktech není motiv tahu 13. d5, takže konkrétní důvod neuvádím. Druhý zlom přišel na 19. f4, kde šance klesla z 90 % na 65 %; správně bylo 19. Ng3. Motorová větev po 19. f4 ukazuje 19... Rh4 20. Qg3, jde ale jen o hypotetickou linii, ne o skutečný průběh.

#### Co se povedlo
Zahájení jsi zahrál bez jediné chyby a v koncovce jsi měl jen 2 chyby. I po dvou zlomech ve střední hře jsi partii dotáhl do výhry.

#### Do další hry
Když ve střední hře zvažuješ pěšcový tah, který otevírá linii, tak se před ním zeptej: Jaké braní mi tento tah umožní a jaké soupeřovi? Tunelové vidění a opakované braní jsou z jedné partie jen hypotézy, ne potvrzený návyk.

Cvičení (10 minut): Nastav pozici před 13. d5 a u obou kandidátů 13. Bxh7 a 13. d5 projdi všechna braní pro obě strany. Svou analýzu ověř motorovou větví 13... Rxh7 14. d5 exd5 15. cxd5.

---

## gold-07

`AsSFOQVG` · hráč za **bílý** · split dev · depth 14

> **Ověřená fakta (fact pack, vstup pro LLM):**
>
> Výsledek: 1/2-1/2. Hráč hraje za: bílý. Výsledek pro hráče: REMÍZA (partie skončila remízou). Zahájení: Ruy Lopez: Classical Variation. Tempo: 180+2.
> Průměrná ztráta na tah: 48.9 (míra ztrát, ne známka).
> Profil fází: zahájení (ACPL 25.4, tahů 10, chyb 2); střední hra (ACPL 23.1, tahů 15, chyb 3); koncovka (ACPL 70.4, tahů 29, chyb 8).
> Tvoje tahy: celkem 54, nejlepších 34, dobrých 7, nepřesností 6, chyb 4, hrubých chyb 3.
> Flagované tahy celkem: 13.
> Zlomové tahy hráče (seřazeno podle dopadu na šanci na výhru):
> - 4. d4, šance na výhru 60 % → 30 %, zahájení, chyba, správně bylo c3. Pokračování nejlepšího tahu: 4. c3 4... Nge7 5. O-O 5... d5 6. Nxe5
> - 30. Kf3, šance na výhru 90 % → 55 %, koncovka, hrubá chyba, správně bylo Rxe5. Pokračování nejlepšího tahu: 30. Rxe5 30... dxe5 31. Kf3 31... Kf6 32. Ke4
> - 33. b4, šance na výhru 90 % → 60 %, koncovka, hrubá chyba, správně bylo dxc6, zahraný tah byl až 2. nejlepší. Pokračování nejlepšího tahu: 33. dxc6 33... bxc6 34. b4 34... Ke7 35. b5. Po zahrání: 33... c5
> Chyby celkem: 3× hrubá chyba, 4× chyba, 6× nepřesnost.
> Chyby podle fází: zahájení 2, střední hra 3, koncovka 8.
> Nejvíc chyb ve fázi: koncovka (8).
> Možné vzorce (hypotézy, ne potvrzené návyky): tunelové vidění.
> Patterny jsou hypotézy z jedné partie: 7 z 13 flagovaných tahů mělo pojmenovaný vzorec.
> Nejpevnější fáze: střední hra.

### base-v2 · OpenCode Go / glm-5.3-flash (produkční prompt)

Model `glm-5.3-flash` (OpenCode Go) · prompt `base-v2` · 1483 znaků · deterministický gate: **PASS**

- LLM recenze, baseline (subq-savant-1.4-free): critical_error: **ne** · průměr 6 os: 3.83
- LLM recenze, deepseek-v4.1-flash: critical_error: **ANO (unsupported_phase_or_cause, false_certainty_or_engine_worship, invented_or_misattributed_move)** · průměr 6 os: 2.83

#### Co se stalo
Remíza, ale vyhrávat jsi mohl dvakrát. Partie se držela solidně do 30. tahu, pak koncovka zkolabovala – 8 chyb z 13 flagovaných tahů spadá právě do koncovky, kde je průměrná ztráta 70.4 proti 23.1 ve střední hře. To není náhoda, to je fáze, kde ti dochází plán.

#### Klíčový moment
Tah 30. Kf3 byl zlom: šance na výhru klesla z 90 % na 55 %. Přehlédl jsi, že věž má lepší práci – správně bylo 30. Rxe5, po kterém následuje 30... dxe5 31. Kf3 31... Kf6 32. Ke4 a král jde aktivně do centra. Stejný vzorec se opakoval u 33. b4 (90 % → 60 %), kde jsi zahrál až druhý nejlepší tah místo 33. dxc6; po tvém b4 přišla odpověď 33... c5 a iniciativa ti uklouzla. Tunelové vidění – soustředíš se na jeden plán a nevidíš výměnu, která ti otevírá hru.

#### Co se povedlo
Střední hra byla tvůj nejsilnější úsek – ACPL 23.1 a jen 3 chyby z 15 tahů. Z Ruy Lopez, klasické varianty jsi vyšel bez zásadní újmy a do koncovky jsi vstoupil s 90% šancí na výhru. To znamená, že přechod do koncovky ti vychází; problém je, co děláš potom.

#### Do další hry
Když v koncovce vidíš možnost výměny figury, tak před každým tahem králem nebo pěšcem zkontroluj, jesti výměna (tah figurou) nepřináší víc – u 30. Rxe5 i 33. dxc6 šlo o aktivnější řešení než plán, který sis zvolil.

Cvičení (10 minut): vezmi pozici před 30. Kf3, zahratou pozici si přehraj a u každého tahu si nahlas řekni všechny kandidáty včetně výměn, než se rozhodneš. Cílem je rozbít tunelové vidění na tvém vlastním zlomovém tahu.

---

### gold-v1 · OpenCode Go / glm-5.3-flash (experiment)

Model `glm-5.3-flash` (OpenCode Go) · prompt `gold-v1` · 1456 znaků · deterministický gate: **PASS**

- LLM recenze, baseline (subq-savant-1.4-free): critical_error: **ne** · průměr 6 os: 4.50
- LLM recenze, deepseek-v4.1-flash: critical_error: **ne** · průměr 6 os: 4.17

#### Co se stalo
Remíza, ale partii jsi měl dvakrát v ruce. V zahájení Ruy Lopez tě stála o 30 % šance na výhru chyba 4. d4, kdy správně bylo 4. c3. Hlavní tíha ale ležela v koncovce – tam je 8 z 13 flagovaných tahů a ACPL 70.4 proti 23.1 ve střední hře.

#### Klíčový moment
Ve 30. tahu jsi zahrál 30. Kf3 místo 30. Rxe5 – to byla hrubá chyba, která snížila šanci na výhru z 90 % na 55 %. Motorová varianta ukazovala 30. Rxe5 30... dxe5 31. Kf3 31... Kf6 32. Ke4, tedy aktivního krále a převahu. O pár tahů později se opakoval stejný vzorec: 33. b4 místo 33. dxc6, po čemž soupeř mohl odpovědět 33... c5. Přehlédl jsi tedy dvakrát za sebou konkrétní výměnu či úder, který řešil pozici hned – to odpovídá hypotéze tunelového vidění.

#### Co se povedlo
Střední hra byla tvá nejsilnější fáze – ACPL 23.1 při 15 tazích a jen 3 chyby. Z pozice po chybě v zahájení jsi se dokázal vrátit do hry a dostal jsi se až na 90% šanci na výhru. To znamená, že umíš převést boj ze zahájení do střední hry bez dalších ztrát.

#### Do další hry
Když v koncovce vidíš možnost vzít materiál nebo hrát úder na pešáky, tak se před tahem zeptej: „Nemůžu nejdřív vyměnit nebo vzít – co mi to otevře?“ V 30. tahu by tě tahle otázka dovedla k Rxe5, ve 33. k dxc6.

Cvičení (10 minut): vezmi pozici před 30. Kf3, zapiš tři kandidáty, ke každému si napiš odpověď soupeře, a pak si ověř proti variantě 30. Rxe5 30... dxe5 31. Kf3 31... Kf6 32. Ke4 – uvidíš, jak rychle výměna aktivuje krále.

---

### gold-v1 · OpenRouter / openai/gpt-6-luna (výchozí model)

Model `openai/gpt-6-luna` (OpenRouter) · prompt `gold-v1` · 702 znaků · deterministický gate: **PASS**

- LLM recenze, deepseek-v4.1-flash (vs gold-v2): critical_error: **ne** · průměr 6 os: 4.00

#### Co se stalo
Partie skončila remízou. Chyby přišly ve všech fázích, nejvíc v koncovce (8); nejpevnější byla střední hra.

#### Klíčový moment
V koncovce jsi zahrál 30. Kf3 a přehlédl možnost nejdřív vzít věží na e5: správně bylo Rxe5. Motorová větev, nikoli skutečný průběh partie, ukazuje mechanismus: 30. Rxe5 30... dxe5 31. Kf3 31... Kf6 32. Ke4.

#### Co se povedlo
33. b4 byl druhý nejlepší tah, takže jsi v kritické pozici našel aktivní pokračování. Přesnější bylo dxc6.

#### Do další hry
Když v koncovce zvažuješ tah králem, tak se nejdřív zeptej: „Mám předtím konkrétní braní?“ Cvičení (10 minut): přehraj pozici před kritickým tahem v koncovce, najdi braní před tahem králem a ověř ho proti Rxe5.

---

### gold-v2 · OpenRouter / openai/gpt-6-luna

Model `openai/gpt-6-luna` (OpenRouter) · prompt `gold-v2` · 876 znaků · deterministický gate: **PASS**

- LLM recenze, deepseek-v4.1-flash (vs gold-v1): critical_error: **ne** · průměr 6 os: 5.00

#### Co se stalo
Partie skončila remízou. Chyby se objevily ve všech fázích: 2 v zahájení, 3 ve střední hře a 8 v koncovce, kde jich bylo nejvíc.

#### Klíčový moment
U 30. Kf3 fakta nepopisují, co jsi přehlédl; tunelové vidění je pouze hypotéza. Správně bylo Rxe5 a nejlepší pokračování zní: 30. Rxe5 30... dxe5 31. Kf3 31... Kf6 32. Ke4. U 33. b4 bylo správně dxc6; 33... c5 je uvedeno jen jako „Po zahrání“, ne jako skutečný průběh partie.

#### Co se povedlo
Střední hra je označena jako nejpevnější fáze. Konkrétní povedený tah fakta neuvádějí, takže pochvalu lze opřít jen o tento údaj.

#### Do další hry
Když v koncovce zvažuješ tah králem nebo pěšcem místo braní, tak se zeptej: „Prověřil jsem, zda je k dispozici braní?“ Cvičení (10 minut): Při přehrávání zastav u obou koncových rozhodnutí, zakryj doporučený tah, zkus ho najít a hned ověř svou volbu podle uvedených větví.

---

### gold-v3 · OpenRouter / openai/gpt-6-luna (facts v0.2)

Model `openai/gpt-6-luna` (OpenRouter) · prompt `gold-v3` · 770 znaků · deterministický gate: **PASS**

- LLM recenze, deepseek-v4.1-flash (vs gold-v2/facts02): critical_error: **ne** · průměr 6 os: 5.00

#### Co se stalo
Partie skončila remízou. Chyb se objevilo ve všech fázích: 2 v zahájení, 3 ve střední hře a 8 v koncovce.

#### Klíčový moment
V koncovce bylo po 33. b4 správně dxc6; fakta neuvádějí konkrétní motiv, takže nelze bezpečně říct, co přesně jsi přehlédl. Nejlepší pokračování bylo 33. dxc6 33... bxc6 34. b4 34... Ke7 35. b5 — jde o motorovou větev, ne průběh partie. Po zahraném tahu následovalo 33... c5.

#### Co se povedlo
Našel jsi 34 nejlepších a 7 dobrých tahů. Střední hra byla podle profilu nejpevnější fází.

#### Do další hry
Když v koncovce zvažuješ pěšcový tah jako 33. b4, tak ověř, zda máš k dispozici braní dxc6. Cvičení (10 minut): bez motoru porovnej 33. b4 s 33. dxc6 a ověř správnou volbu podle větve 33. dxc6 33... bxc6 34. b4 34... Ke7 35. b5.

---

### gold-v1 · OpenRouter / anthropic/claude-haiku-5.5

Model `anthropic/claude-haiku-5.5` (OpenRouter) · prompt `gold-v1` · 1167 znaků · deterministický gate: **PASS**

#### Co se stalo
Partie skončila remízou. Hrál jsi bíle v Ruy Lopez, Classical Variation. Nejvíc chyb přišlo v koncovce: osm z třinácti flagovaných tahů, s ACPL 70.4. V zahájení (ACPL 25.4) a střední hře (ACPL 23.1) jsi hrál výrazně přesněji.

#### Klíčový moment
V koncovce jsi měl šanci na výhru 90 %. Po 30. Kf3 klesla na 55 %. Správně bylo 30. Rxe5, po kterém by motor pokračoval 30... dxe5 31. Kf3, to je ale jen hypotetická větev, ne skutečný průběh. Podobně 33. b4 snížilo šanci z 90 % na 60 %. Správně bylo 33. dxc6, zahraný tah byl až druhý nejlepší a soupeř pak hrál 33... c5. Ve faktech není, proč jsi tahy zvolil, takže příčinu z partie nevyvozuji.

#### Co se povedlo
V zahájení a střední hře jsi držel nízké ACPL a střední hra měla jen tři chyby v patnácti tazích. Pozice tedy zůstala řízená až do koncovky.

#### Do další hry
Hypotéza z jedné partie: tunelové vidění, tedy soustředění na jeden plán bez kontroly alternativ. Když v koncovce chystáš pěšcový nebo královský tah, tak se zeptej: „Existuje výměna nebo vzetí, které je pro mě jistější?“ Cvičení (10 minut): postav pozici po 29. tahu, najdi všechny výměny a porovnej 30. Rxe5 s 30. Kf3 pomocí analýzy.

---

## gold-08

`HKJn3vWV` · hráč za **bílý** · split dev · depth 14

> **Ověřená fakta (fact pack, vstup pro LLM):**
>
> Výsledek: 0-1. Hráč hraje za: bílý. Výsledek pro hráče: PROHRA (bílý partii prohrál). Zahájení: Sicilian Defense: Closed. Tempo: 180+2.
> Průměrná ztráta na tah: 42.6 (míra ztrát, ne známka).
> Profil fází: zahájení (ACPL 39.3, tahů 10, chyb 4); střední hra (ACPL 46.0, tahů 10, chyb 4).
> Tvoje tahy: celkem 20, nejlepších 12, nepřesností 6, chyb 2.
> Flagované tahy celkem: 8.
> Zlomové tahy hráče (seřazeno podle dopadu na šanci na výhru):
> - 5. e5, šance na výhru 55 % → 45 %, zahájení, nepřesnost, správně bylo a4. Pokračování nejlepšího tahu: 5. a4 5... Nc6 6. g3 6... d6 7. Bg2
> - 6. Bd3, šance na výhru 50 % → 40 %, zahájení, nepřesnost, správně bylo d4. Pokračování nejlepšího tahu: 6. d4
> - 10. Ne2, šance na výhru 65 % → 35 %, zahájení, chyba, správně bylo Nxb5, zahraný tah byl až 3. nejlepší. Pokračování nejlepšího tahu: 10. Nxb5 10... Qd8 11. c3 11... Bd7 12. Nbd4
> Chyby celkem: 2× chyba, 6× nepřesnost.
> Chyby podle fází: zahájení 4, střední hra 4.
> Nejvíc chyb ve fázi: zahájení (4).
> Možné vzorce (hypotézy, ne potvrzené návyky): přehlédnutá hrozba u tichého tahu.
> Patterny jsou hypotézy z jedné partie: 2 z 8 flagovaných tahů mělo pojmenovaný vzorec.
> Nejpevnější fáze: zahájení.

### base-v2 · OpenCode Go / glm-5.3-flash (produkční prompt)

Model `glm-5.3-flash` (OpenCode Go) · prompt `base-v2` · 1397 znaků · deterministický gate: **PASS**

- LLM recenze, baseline (subq-savant-1.4-free): critical_error: **ANO (wrong_pv_time_or_board_state)** · průměr 6 os: 3.67
- LLM recenze, deepseek-v4.1-flash: critical_error: **ANO (wrong_pv_time_or_board_state, false_certainty_or_engine_worship, unsupported_phase_or_cause)** · průměr 6 os: 3.00

#### Co se stalo
Prohrál jsi za bílého v Sicilianu Closed a ztráta 42.6 na tah ukazuje, že partii jsi měl ve svých rukou a sám jsi ji pustil. Chyby se rozdělily rovnoměrně – 4 v zahájení, 4 ve střední hře – což znamená, že problém nebyl jen únavou na konci, ale už rozhodování v prvních tazích.

#### Klíčový moment
Zlom přišel tahem 10. Ne2, kdy jsi měl 65 % šanci na výhru a po tomto tahu ti zbylo jen 35 %. Správně bylo 10. Nxb5 – motorová varianta pokračuje 10... Qd8 11. c3 11... Bd7 12. Nbd4, kde kůň přeskočí na d4 a bílá má aktivitu. Tah Ne2 byl až třetí nejlepší; přehlédl jsi, že pěšce b5 lze rovnou brát. Už dřív tahy 5. e5 (správně a4) a 6. Bd3 (správně d4) ukazovaly stejný vzorec – přehlédnutá hrozba u tichého tahu.

#### Co se povedlo
Nejpevnější fází byla paradoxně zahájení, i když právě tam vznikly 4 chyby – pozice po 10. Ne2 ti dávala 65 %, takže jsi se dostal do slibné pozice. Tah 10. Ne2 byl sice chyba, ale předtím jsi držel iniciativu a soupeř ti nic nevynutil.

#### Do další hry
Když v zahájení zvažuješ tichý vývojový tah (jako 10. Ne2), tak nejdřív zkontroluj, jestli některý z tvých jezdců nebo střelců nemůže rovnou brát materiál – zejména zda něco padne na b5.
Cvičení (10 minut): vezmi pozici před 10. tahem a projdi všechny možné útoky jezdcem a střelcem na soupeřovy pěšce; u každého si řekni, co by po něm následovalo, a porovnej s variantou 10. Nxb5 10... Qd8 11. c3.

---

### gold-v1 · OpenCode Go / glm-5.3-flash (experiment)

Model `glm-5.3-flash` (OpenCode Go) · prompt `gold-v1` · 1549 znaků · deterministický gate: **PASS**

- LLM recenze, baseline (subq-savant-1.4-free): critical_error: **ne** · průměr 6 os: 3.50
- LLM recenze, deepseek-v4.1-flash: critical_error: **ne** · průměr 6 os: 3.67

#### Co se stalo
Prohrál jsi za bílého v uzavřené sicilánce a rozptyl chyb je rovnoměrný: 4 v zahájení, 4 ve střední hře. To znamená, že partie se ti nezlomila jednou – už od 5. tahu jsi postupně upouštěl výhodu a střední hra (ACPL 46.0) problém jen potvrdila.

#### Klíčový moment
Nejdražší tah byl 10. Ne2: šance na výhru spadla z 65 % na 35 % a správně bylo 10. Nxb5, s pokračováním 10... Qd8 11. c3 11... Bd7 12. Nbd4. Zahraný tah byl až třetí nejlepší – místo aktivního zásahu na b5 jsi zvolil tichý přesun, který soupeři dal čas přeskupit se (Qd8, Bd7). Podobný vzorec vidím už u 5. e5 (55 % → 45 %), kde správně bylo 5. a4 s plánem 6. g3 a 7. Bg2. Hypotéza z analýzy: přehlédnutá hrozba u tichého tahu – dva z osmi flagovaných tahů ji mají pojmenovanou. V obou případech jsi zvolil klidný tah, aniž bys ověřil, co soupeř mezitím zahráje.

#### Co se povedlo
Zahájení je tvá nejsilnější fáze, i když právě tam je nejvíc chyb – struktura a rozestavení ti seděly, chyby byly volbou tahu, ne neznalostí teorie. U 6. Bd3 (správně 6. d4) jsi měl jen mírný propad 50 % → 40 %, takže pozice jsi neztrácel, jen jsi ji uvolňoval.

#### Do další hry
Když zvolíš tichý tah bez checků a výměn, tak se před odpuštěním ruky od figury zeptej: „Co mi soupeř teď dovolí a co mi zablokoval?“ Cvičení (10 minut): vezmi pozici před 10. Ne2, najdi tah Nxb5 a rozehraj jeho pokračování 10... Qd8 11. c3 11... Bd7 12. Nbd4, abys viděl, jak aktivní tah drží iniciativu – správnost ověříš tím, že po každém soupeřově tahu najdeš bílého pokračování, které udrží figury aktivní.

---

### gold-v1 · OpenRouter / openai/gpt-6-luna (výchozí model)

Model `openai/gpt-6-luna` (OpenRouter) · prompt `gold-v1` · 806 znaků · deterministický gate: **PASS**

- LLM recenze, deepseek-v4.1-flash (vs gold-v2): critical_error: **ne** · průměr 6 os: 4.00

#### Co se stalo
Jako bílý jsi partii prohrál. Chyby se rozdělily mezi zahájení i střední hru; v každé fázi jich byly čtyři.

#### Klíčový moment
U tahu 10. Ne2 byla podle analýzy správná volba Nxb5. Nejlepší pokračování po tomto tahu uvádí 10... Qd8; jde o motorovou větev, ne o skutečný průběh partie. Fakta označují hypotézu přehlédnuté hrozby u tichého tahu, ale neříkají, o jakou hrozbu šlo.

#### Co se povedlo
Profil označuje zahájení za tvou nejpevnější fázi, přestože se v něm objevily chyby. Fakta neuvádějí konkrétní povedený tah, takže žádný nebudu domýšlet.

#### Do další hry
Když zvažuješ klidný tah místo braní, tak si ověř otázkou: „Je k dispozici konkrétní braní jako Nxb5?“ Cvičení (10 minut): projdi znovu pozici před Ne2, porovnej oba kandidáty v analýze a ověř, zda doporučeným tahem je Nxb5.

---

### gold-v2 · OpenRouter / openai/gpt-6-luna

Model `openai/gpt-6-luna` (OpenRouter) · prompt `gold-v2` · 785 znaků · deterministický gate: **PASS**

- LLM recenze, deepseek-v4.1-flash (vs gold-v1): critical_error: **ne** · průměr 6 os: 4.83

#### Co se stalo
Partii jsi prohrál. Chyby se rozdělily rovnoměrně: zahájení 4, střední hra 4.

#### Klíčový moment
U 10. Ne2 byla správná volba Nxb5; zahraný tah byl až 3. nejlepší. Fakta neuvádějí konkrétní mechanismus tohoto tahu; přehlédnutá hrozba u tichého tahu je pouze hypotéza a není přiřazena právě jemu. V hypotetické větvi po 10. Nxb5 následuje 10... Qd8 11. c3 11... Bd7 12. Nbd4 — nejde o průběh partie.

#### Co se povedlo
Fakta neoznačují konkrétní povedený tah. Zahájení je označené jako nejpevnější fáze, nikoli jako fáze bez chyb.

#### Do další hry
Když v zahájení zvažuješ tichý tah, tak se zeptej: jakou soupeřovu hrozbu tím nechávám bez odpovědi? Cvičení (10 minut): zpaměti zapiš větev 10. Nxb5 10... Qd8 11. c3 11... Bd7 12. Nbd4 a hned ji porovnej s uvedeným zápisem.

---

### gold-v3 · OpenRouter / openai/gpt-6-luna (facts v0.2)

Model `openai/gpt-6-luna` (OpenRouter) · prompt `gold-v3` · 789 znaků · deterministický gate: **PASS**

- LLM recenze, deepseek-v4.1-flash (vs gold-v2/facts02): critical_error: **ne** · průměr 6 os: 5.00

#### Co se stalo
Partii jsi bílými prohrál. Chyby se rozdělily mezi zahájení a střední hru; v každé fázi jsou zaznamenány 4.

#### Klíčový moment
U tahu 10. Ne2 fakta neuvádějí konkrétní mechanismus ani hrozbu, kterou jsi přehlédl. Správně bylo 10. Nxb5; motorové pokračování nejlepšího tahu je 10. Nxb5 10... Qd8 11. c3 11... Bd7 12. Nbd4, nejde však o průběh partie.

#### Co se povedlo
Z tvých 20 tahů bylo 12 označeno jako nejlepších. To je konkrétní pozitivní výsledek partie, přestože se chyby objevily v obou fázích.

#### Do další hry
Když zvažuješ tichý tah, tak si polož otázku, zda soupeřova hrozba nevyžaduje jinou odpověď; jde o hypotézu z této partie, ne potvrzený návyk. Cvičení (10 minut): zpaměti si sestav motorové pokračování po 10. Nxb5 a hned ho porovnej s uvedenou variantou.

---

### gold-v1 · OpenRouter / anthropic/claude-haiku-5.5

Model `anthropic/claude-haiku-5.5` (OpenRouter) · prompt `gold-v1` · 1218 znaků · deterministický gate: **FAIL (claim_numbers)**

#### Co se stalo
Bílý prohrál v Sicilské obraně (Closed) při tempu 180+2. Průměrná ztráta na tah byla 42.6. Nejvyšší ztráta vznikla ve střední hře (ACPL 46.0), ale chyby se rozdělily stejně: 4 v zahájení a 4 ve střední hře. Celkem bylo 8 flagovaných tahů, z toho 2 chyby a 6 nepřesností.

#### Klíčový moment
Zlom přišel v zahájení. Po 5. e5 klesla šance z 55 % na 45 %, správně bylo 5. a4. Největší propad nastal po 10. Ne2 (65 % → 35 %), kde bylo správně 10. Nxb5. Fakta neuvádějí motiv těchto tahů. Motorová větev 10. Nxb5 10... Qd8 11. c3 je jen hypotetická. Jako hypotézu z jedné partie uvádím přehlédnutou hrozbu u tichého tahu, ale potvrzená ve faktech není.

#### Co se povedlo
Nejpevnější byla zahájení, kde byl ACPL 39.3, tedy nižší než ve střední hře. Partie se do pátého tahu držela v rámci běžného průběhu zahájení, takže zlom přišel až v konkrétních tazích, ne v celém plánu.

#### Do další hry
Když soupeř zahraje tichý tah a ty chceš pokračovat ve svém plánu, tak před tahem zkontroluj, jakou hrozbu jeho tah vytváří na tvou figuru nebo pole. Cvičení (10 minut): z pozice po 9. tahu projdi všechny soupeřovy možné odpovědi a u každé napiš, jakou hrozbu přináší. Pak ověř správnost v partii nebo engine analýze.

---

## gold-09

`cz6Ykd2f` · hráč za **bílý** · split dev · depth 14

> **Ověřená fakta (fact pack, vstup pro LLM):**
>
> Výsledek: 1-0. Hráč hraje za: bílý. Výsledek pro hráče: VÝHRA (bílý partii vyhrál). Zahájení: Ruy Lopez: Morphy Defense, Modern Steinitz Defense. Tempo: 180+2.
> Průměrná ztráta na tah: 5.1 (míra ztrát, ne známka).
> Profil fází: zahájení (ACPL 4.4, tahů 10, chyb 0); střední hra (ACPL 6.6, tahů 5, chyb 0).
> Fáze bez zaznamenané chyby: zahájení, střední hra.
> Tvoje tahy: celkem 15, nejlepších 13, dobrých 2.
> Nejpevnější fáze: zahájení.

### base-v2 · OpenCode Go / glm-5.3-flash (produkční prompt)

Model `glm-5.3-flash` (OpenCode Go) · prompt `base-v2` · 1205 znaků · deterministický gate: **PASS**

- LLM recenze, baseline (subq-savant-1.4-free): critical_error: **ne** · průměr 6 os: 4.33
- LLM recenze, deepseek-v4.1-flash: critical_error: **ne** · průměr 6 os: 4.17

#### Co se stalo
Vyhrál jsi za bílého v Ruy Lopez, Modern Steinitz Defense, a to na tempu 180+2. Partie byla krátká a čistá: zahájení i střední hra zůstaly bez jediné chyby. To je přesně ten typ výkonu, který chceš opakovat.

#### Klíčový moment
Klíčový moment tu není žádný zásah, ale absence zásahů – průměrná ztráta 5.1 na tah znamená, že jsi nikdy nevybočil z dobrého plánu. Ve střední hře jsi udržel ztráty na 6.6, což je na 180+2 velmi disciplinovaná práce. Mechanismus, jak přesně jsi pozici rozhodl, ve faktech není, takže ho nebudu dovozovat.

#### Co se povedlo
Nejpevnější fází bylo zahájení se ztrátou jen 4.4 – teorie a příprava na Morphy Defense ti seděly. V deseti zahájecích tazích bez chyby jsi ušetřil čas na hodinách a přešel do střední hry bez problému. Tempo 180+2 ti sedí, protože rychlé, přesné rozhodování je tvá silná stránka.

#### Do další hry
Když se partie vyvíjí bez chyb, tak si po ní ulož konkrétní variantu zahájení, kterou jsi hrál, a zapiš si, co tě v ní vedlo k výhodě. Cvičení (10 minut): projdi si tuto partii tah po tahu a u každého středoherního tahu si napiš jednu větu, proč jsi ho zahrál – tenhle návyk ti pomůže opakovat nejen výsledek, ale i proces, který k němu vedl.

---

### gold-v1 · OpenCode Go / glm-5.3-flash (experiment)

Model `glm-5.3-flash` (OpenCode Go) · prompt `gold-v1` · 1306 znaků · deterministický gate: **PASS**

- LLM recenze, baseline (subq-savant-1.4-free): critical_error: **ne** · průměr 6 os: 4.17
- LLM recenze, deepseek-v4.1-flash: critical_error: **ANO (unsupported_phase_or_cause, false_certainty_or_engine_worship)** · průměr 6 os: 3.50

#### Co se stalo
Vyhrál jsi s bílým v Ruy Lopez, Modern Steinitz Defense, při tempu 180+2. Tvá průměrná ztráta na tah 5.1 je nízká, takže partie byla po celou dobu pevná. Ve faktech nejsou uvedené konkrétní tahy, takže nemohu rozebrat jednotlivé momenty na desce.

#### Klíčový moment
Z profilu fází vyplývá, že žádnou fázi jsi neztratil: zahájení mělo ACPL 4.4 na 10 tazích a střední hra ACPL 6.6 na 5 tazích, v obou nula chyb. To znamená, že v partii nebyl žádný zlomový moment, který by tě stál materiál nebo pozici. Vítězství tak stojí na stabilní hře od prvního tahu, ne na soupeřově kolapsu, který bych mohl doložit.

#### Co se povedlo
Nejpevnější fází bylo zahájení s ACPL 4.4 a nulou chyb — v Ruy Lopez s Morphy Defense jsi se dostal ze zahájení bez ztráty. Střední hru jsi pak udržel na ACPL 6.6, což je na tempo 180+2 velmi disciplinovaný výkon. Konkrétní rozhodnutí bohužel ve faktech chybí, takže nemohu pojmenovat, který tah byl nejlepší.

#### Do další hry
Když dohraješ zahájení s nulovými chybami jako dnes, tak si při přechodu do střední hry polož otázku: „Kde je v této pozici můj plán na dalších pět tahů?“ Cvičení (10 minut): projdi si tuto partii tah po tahu a u každého tahu střední hry si napiš jednu větu, proč jsi ho zahrál — na konci zkontroluj, jestli ti tahy dávají smysl i bez engine.

---

### gold-v1 · OpenRouter / openai/gpt-6-luna (výchozí model)

Model `openai/gpt-6-luna` (OpenRouter) · prompt `gold-v1` · 675 znaků · deterministický gate: **PASS**

- LLM recenze, deepseek-v4.1-flash (vs gold-v2): critical_error: **ne** · průměr 6 os: 4.50

#### Co se stalo
Vyhrál jsi bílými v Ruy Lopez: Morphy Defense, Modern Steinitz Defense. V zahájení jsi odehrál 10 tahů s ACPL 4.4 a bez chyb; ve střední hře bylo 5 tahů, ACPL 6.6 a také žádná chyba.

#### Klíčový moment
Z dodaných faktů nejde určit konkrétní klíčový tah ani mechanismus, protože neobsahují tahy partie ani motiv.

#### Co se povedlo
V zahájení jsi neudělal žádnou chybu. To je konkrétní část partie, kterou lze podle dostupných údajů ocenit.

#### Do další hry
Když v zahájení vybíráš tah, tak se zeptej: odpovídá můj tah soupeřovu poslednímu tahu? Cvičení (10 minut): přehraj si zahájení z PGN a po každém tahu ověř proti záznamu, že pozice i pořadí tahů souhlasí.

---

### gold-v2 · OpenRouter / openai/gpt-6-luna

Model `openai/gpt-6-luna` (OpenRouter) · prompt `gold-v2` · 727 znaků · deterministický gate: **PASS**

- LLM recenze, deepseek-v4.1-flash (vs gold-v1): critical_error: **ne** · průměr 6 os: 4.33

#### Co se stalo

Vyhrál jsi jako bílý v partii zahájené variantou Ruy Lopez: Morphy Defense, Modern Steinitz Defense. Tempo bylo 180+2.

#### Klíčový moment

V podkladech nejsou konkrétní tahy ani popis rozhodujícího momentu, takže nelze ověřeně určit, co rozhodlo. Bez zápisu partie nemohu citovat tahy ani vysvětlit taktický mechanismus.

#### Co se povedlo

V zahájení i ve střední hře profil uvádí 0 chyb. To je konkrétní pozitivní údaj, ale bez tahů nelze pochválit jednotlivé rozhodnutí.

#### Do další hry

Když po partii hledáš, co rozhodlo, tak nejprve ověř, že máš úplný zápis tahů. Cvičení (10 minut): projdi úplný zápis této partie a označ tah, který podle tebe změnil průběh; správnost pak ověř rozborem konkrétní pozice.

---

### gold-v3 · OpenRouter / openai/gpt-6-luna (facts v0.2)

Model `openai/gpt-6-luna` (OpenRouter) · prompt `gold-v3` · 710 znaků · deterministický gate: **PASS**

- LLM recenze, deepseek-v4.1-flash (vs gold-v2/facts02): critical_error: **ne** · průměr 6 os: 4.83

#### Co se stalo
Vyhrál jsi bílými v Ruy Lopez: Morphy Defense, Modern Steinitz Defense. Hodnocení pokrývá zahájení a střední hru.

#### Klíčový moment
Žádný flagovaný ani zlomový tah nebyl zaznamenán. V dodaných faktech nejsou konkrétní tahy, takže nelze určit přehlédnutí ani citovat průběh partie.

#### Co se povedlo
V zahájení i střední hře nebyla zaznamenána chyba. Z tvých tahů bylo 13 nejlepších a 2 dobré; bez zápisu partie ale nelze ukázat konkrétní příklady.

#### Do další hry
Když soupeř zahraje tah v zahájení nebo střední hře, tak se zeptej: „Co jeho poslední tah napadá?“  
Cvičení (10 minut): bez enginu projdi svůj zápis partie po tazích soupeře a u každého napiš, co napadá; ověř to přímo na pozici.

---

### gold-v1 · OpenRouter / anthropic/claude-haiku-5.5

Model `anthropic/claude-haiku-5.5` (OpenRouter) · prompt `gold-v1` · 1277 znaků · deterministický gate: **PASS**

#### Co se stalo
Hráč za bílé partii vyhrál (VÝHRA) v zahájení Ruy Lopez: Morphy Defense, Modern Steinitz Defense při tempu 180+2. Průměrná ztráta na tah byla 5.1, což je míra ztrát, ne známka. Podklady neobsahují konkrétní tahy, takže rozbor stojí na fázích, ne na jednotlivých tazích.

#### Klíčový moment
Žádný tah v podkladech není označen jako chyba ani zlom, proto nemohu citovat konkrétní tahy ani popsat jejich mechanismus. Nejdůležitější údaj je rozložení chyb: v zahájení (10 tahů) i ve střední hře (5 tahů) nebyla zaznamenána žádná chyba. Střední hra měla ACPL 6.6 oproti 4.4 v zahájení, ale příčina tohoto rozdílu z dat není zjistitelná.

#### Co se povedlo
Zahájení bylo nejpevnější fází: 10 tahů s ACPL 4.4 a bez chyby. Pozice vstoupila do střední hry bez zaznamenaných ztrát a partii se podařilo dovést k výhře. Konkrétní rozhodnutí v zahájení z dat nelze ukázat.

#### Do další hry
Když přecházíš z ověřeného zahájení do střední hry, tak před každým tahem zkontroluj, co se změnilo oproti poslednímu tahu soupeře (hrozby, volná pole, figury bez krytí).
Cvičení (10 minut): z této partie si po 10. tahu zastav záznam, zahraj 5 tahů střední hry sám za obě strany a po každém tahu zapiš, který tah soupeře pozici změnil. Pak porovnej své tahy se skutečným záznamem partie.

---

## gold-10

`ftlD15CX` · hráč za **bílý** · split dev · depth 14

> **Ověřená fakta (fact pack, vstup pro LLM):**
>
> Výsledek: 1-0. Hráč hraje za: bílý. Výsledek pro hráče: VÝHRA (bílý partii vyhrál). Zahájení: Ware Defense. Tempo: 600+0.
> ACPL je zkreslená matovou odchylkou; nehodnoť podle ní úroveň hry.
> Profil fází: zahájení (ACPL 80.2, tahů 10, chyb 3); střední hra (ACPL 635.1, tahů 15, chyb 5); koncovka (ACPL 2093.6, tahů 13, chyb 4).
> Tvoje tahy: celkem 38, nejlepších 22, dobrých 4, nepřesností 6, chyb 1, hrubých chyb 5.
> Flagované tahy celkem: 12.
> Zlomové tahy hráče (seřazeno podle dopadu na šanci na výhru):
> - 7. Bb5+, šance na výhru 90 % → 80 %, zahájení, nepřesnost, správně bylo Ne5, zahraný tah byl až 2. nejlepší, motiv: šach. Pokračování nejlepšího tahu: 7. Ne5 7... e6 8. Bb5+ 8... Ke7 9. c4. Po zahrání: 7... Bd7 8. Bxd7+ 8... Qxd7 9. Ne5
> Chyby celkem: 5× hrubá chyba, 1× chyba, 6× nepřesnost.
> Chyby podle fází: zahájení 3, střední hra 5, koncovka 4.
> Nejvíc chyb ve fázi: střední hra (5).
> Opakovaný motiv chyb: šach (4×) — hypotéza, ne potvrzený návyk.
> Možné vzorce (hypotézy, ne potvrzené návyky): automatické braní.
> Patterny jsou hypotézy z jedné partie: 9 z 12 flagovaných tahů mělo pojmenovaný vzorec.
> Nejpevnější fáze: zahájení.

### base-v2 · OpenCode Go / glm-5.3-flash (produkční prompt)

Model `glm-5.3-flash` (OpenCode Go) · prompt `base-v2` · 1332 znaků · deterministický gate: **PASS**

- LLM recenze, baseline (subq-savant-1.4-free): critical_error: **ANO (unsupported_phase_or_cause, false_certainty_or_engine_worship)** · průměr 6 os: 4.00
- LLM recenze, deepseek-v4.1-flash: critical_error: **ANO (unsupported_phase_or_cause, false_certainty_or_engine_worship)** · průměr 6 os: 3.67

#### Co se stalo
Vyhrál jsi, ale partie byla divoká – 12 flagovaných tahů rozprostřených do všech fází (zahájení 3, střední hra 5, koncovka 4). V zahájení jsi měl nejpevnější fázi, přesto už 7. Bb5+ bylo jen druhé nejlepší; správně bylo 7. Ne5, což motorová varianta ukazuje: 7. Ne5 7... e6 8. Bb5+ 8... Ke7 9. c4 s plnou iniciativou.

#### Klíčový moment
Tvůj motiv „šach“ se opakuje 4× – hypotéza je, že když můžeš dát šach, zahráš ho automaticky, aniž bys ověřil, co šach řeší. 7. Bb5+ soupeře jen přivedl na lepší pole (7... Bd7 8. Bxd7+ 8... Qxd7 9. Ne5), zatímco tichý 7. Ne5 držel kůň v centru. Tohle je vzorec „automatické braní/šachy“: tah vzniká reflexem, ne výběrem.

#### Co se povedlo
I přes 5 hrubých chyb jsi udržel kontrolu a dovedl partii do výhry – to v časovém tempu 600+0 není samozřejmost. Zahájení (Ware Defense) jsi zvládl nejlépe ze všech fází, takže teoretický základ máš; problémy nebyly v znalostech, ale v rychlosti rozhodování.

#### Do další hry
Když uvidíš šach nebo braní, tak se před tahem zeptej: „Co tahle figurka udělá na novém poli a co mi soupeř vrátí?“ – přesně to chybělo u 7. Bb5+ místo 7. Ne5.
Cvičení (10 minut): vezmi partii a u tahu 7. Bb5+ si napiš, co by udělalo 7. Ne5 proti 7. Bb5+; pak projdi zbývající flagované tahy a u každého šachu/braní formuluj jednu alternativu, kterou jsi přehlédl.

---

### gold-v1 · OpenCode Go / glm-5.3-flash (experiment)

Model `glm-5.3-flash` (OpenCode Go) · prompt `gold-v1` · 1283 znaků · deterministický gate: **PASS**

- LLM recenze, baseline (subq-savant-1.4-free): critical_error: **ne** · průměr 6 os: 4.00
- LLM recenze, deepseek-v4.1-flash: critical_error: **ANO (unsupported_phase_or_cause, false_certainty_or_engine_worship)** · průměr 6 os: 3.67

#### Co se stalo
Partii jsi vyhrál, ale cesta k výhře byla klikatá. Chyby se rozprostřely do všech fází (zahájení 3, střední hra 5, koncovka 4), přičemž střední hra byla nejzranitelnější. Výsledek 1-0 je závazný — bílý vyhrál, i když koncovka podle dat nebyla čistá.

#### Klíčový moment
Už 7. Bb5+ byl flagován jako nepřesnost: správně bylo 7. Ne5, a teprve po 7... e6 dát 8. Bb5+. Motiv „šach" ukazuje na automatickou reakci — šach na desce tě lákal dřív, než byl na čase. Motorová varianta ukazuje, že po 7. Ne5 7... e6 8. Bb5+ 8... Ke7 9. c4 stojí bílá lépe. Šach jako motiv se ve tvých chybách objevil celkem 4×, takže to vypadá na vzorec: šach vidíš, ale neptáš se, co po něm bude.

#### Co se povedlo
Nejpevnější fází bylo zahájení — i s třemi nepřesnostmi jsi z něj vyšel v pořádku a udržel si 80% šanci na výhru po 7. tahu. A hlavně: i přes 12 flagovaných tahů jsi partii dotáhl do vítězného konce. To znamená, že jsi v praktické pozici držel hlavu vzhůru.

#### Do další hry
Když uvidíš šach, tak se před zahráním zeptej: „Co mi soupeř odpoví a kde bude můj střelec/koně po výměně?" — šach nejdřív ověř, pak hraj.

Cvičení (10 minut): Otevři partii u tahu 7. Bb5+ a najdi 7. Ne5. Pak projdi všechny 4 tahy s motivem „šach" a u každého napiš jednu větu, co by soupeř mohl odpovědět.

---

### gold-v1 · OpenRouter / openai/gpt-6-luna (výchozí model)

Model `openai/gpt-6-luna` (OpenRouter) · prompt `gold-v1` · 912 znaků · deterministický gate: **PASS**

- LLM recenze, deepseek-v4.1-flash (vs gold-v2): critical_error: **ne** · průměr 6 os: 4.50

#### Co se stalo
Partii jsi vyhrál a zahájení bylo tvoje nejpevnější fáze. Chyby se objevily ve všech fázích, nejvíc ve střední hře; šach se mezi jejich motivy opakoval, ale z jedné partie jde jen o hypotézu.

#### Klíčový moment
V 7. Bb5+ jsi dal šach, ale přehlédl jsi, že správně bylo Ne5; samotný šach tu nebyl nejlepší pokračování. Motorová větev po 7. Ne5 je 7. Ne5 7... e6 8. Bb5+ 8... Ke7 9. c4; po odehraném tahu ukazuje větev 7... Bd7 8. Bxd7+ 8... Qxd7 9. Ne5 — ani jedna není tvrzením o skutečném průběhu partie.

#### Co se povedlo
Přes nepřesnost v zahájení jsi partii dovedl k výhře. Zahájení bylo podle hodnocení fází tvoje nejpevnější část, takže tamní chybu nepovažuj za obraz celé partie.

#### Do další hry
Když zvažuješ šach, tak si polož otázku: „Je Ne5 lepší než šach?“ Cvičení (10 minut): při přehrání partie zastav u volby mezi šachem a Ne5, zapiš svůj výběr a hned ho ověř proti správnému tahu.

---

### gold-v2 · OpenRouter / openai/gpt-6-luna

Model `openai/gpt-6-luna` (OpenRouter) · prompt `gold-v2` · 666 znaků · deterministický gate: **PASS**

- LLM recenze, deepseek-v4.1-flash (vs gold-v1): critical_error: **ne** · průměr 6 os: 4.67

#### Co se stalo
Vyhrál jsi bílými. Chyby se objevily ve všech fázích; nejvíc jich bylo ve střední hře.

#### Klíčový moment
7. Bb5+ byl šach, ale správně bylo 7. Ne5; po 7. Bb5+ klesla šance na výhru z 90 % na 80 %. Fakta uvádějí jako motiv šach, ale neříkají, co přesně jsi přehlédl.

#### Co se povedlo
Souhrn označuje zahájení za tvoji nejpevnější fázi. To je konkrétní pozitivní bod, přestože i tam byly evidované chyby.

#### Do další hry
Když zvažuješ šach jako v klíčovém momentu, tak ověř, zda mezi kandidáty není tah bez šachu. Cvičení (10 minut): na přepisu partie si zakryj doporučený tah, vyber mezi šachem a tahem bez šachu a správnost ověř podle rozboru výše.

---

### gold-v3 · OpenRouter / openai/gpt-6-luna (facts v0.2)

Model `openai/gpt-6-luna` (OpenRouter) · prompt `gold-v3` · 898 znaků · deterministický gate: **PASS**

- LLM recenze, deepseek-v4.1-flash (vs gold-v2/facts02): critical_error: **ne** · průměr 6 os: 4.67

#### Co se stalo
Vyhrál jsi; chyby se objevily ve všech fázích: 3 v zahájení, 5 ve střední hře a 4 v koncovce. Nejvíc jich připadlo na střední hru, ale bez rozboru konkrétních tahů z té fáze nelze určit jejich společnou příčinu.

#### Klíčový moment
V tahu 7. Bb5+ jsi zvolil šach, ale správně bylo Ne5. Konkrétně přehlédnutý bod fakta neuvádějí; pojmenovaný motiv je šach. Pokračování nejlepšího tahu bylo 7. Ne5 7... e6 8. Bb5+ 8... Ke7 9. c4 — jde o větev analýzy, ne o průběh partie.

#### Co se povedlo
22 tvých tahů bylo označeno jako nejlepších a 4 jako dobré. To je doložený pozitivní výsledek; ACPL kvůli matové odchylce k hodnocení výkonu nepoužívám.

#### Do další hry
Když zvažuješ šach jako 7. Bb5+, tak ověř, zda kandidát Ne5 není přesnější. Cvičení (10 minut): bez motoru porovnej 7. Bb5+ s větví nejlepšího tahu 7. Ne5 7... e6 8. Bb5+ 8... Ke7 9. c4 a správnost ověř podle uvedené varianty.

---

### gold-v1 · OpenRouter / anthropic/claude-haiku-5.5

Model `anthropic/claude-haiku-5.5` (OpenRouter) · prompt `gold-v1` · 1013 znaků · deterministický gate: **PASS**

#### Co se stalo

Partii jsi vyhrál za bílé ve Ware Defense při tempu 600+0. Chyby se rozložily na 3 v zahájení, 5 ve střední hře a 4 v koncovce. Hodnocení podle ACPL nepoužívám, protože je zkreslené matovou odchylkou.

#### Klíčový moment

Po 7. Bb5+ klesla šance na výhru z 90 % na 80 %. Správnější byl 7. Ne5, zahraný šach byl až druhý nejlepší tah. Motorová větev 7. Ne5 e6 8. Bb5+ Ke7 9. c4 ukazuje, že šach lze odložit a hra zůstává pod tlakem. Ve faktech není podrobný důvod, proč je Ne5 lepší, proto jej nebudu dovozovat.

#### Co se povedlo

Partii jsi dotáhl do výhry. V zahájení jsi měl nejméně chyb ze tří fází (3) a je to tvoje nejpevnější část hry.

#### Do další hry

Když máš k dispozici šach, tak před hraním zkontroluj, zda z něj něco získáš, nebo jen předáš soupeři iniciativu. Šach se v partii objevil u 4 chyb, což je hypotéza z jedné partie, ne potvrzený návyk.

Cvičení (10 minut): Vezmi tahy 7. Bb5+ a 7. Ne5 z této partie, u každého napiš dva možné soupeřovy odpovědi a ověř je na motorové větvi.

---

## gold-11

`pzWCOnl0` · hráč za **bílý** · split dev · depth 14

> **Ověřená fakta (fact pack, vstup pro LLM):**
>
> Výsledek: 0-1. Hráč hraje za: bílý. Výsledek pro hráče: PROHRA (bílý partii prohrál). Zahájení: King's Gambit Declined: Queen's Knight Defense. Tempo: 180+2.
> ACPL je zkreslená matovou odchylkou; nehodnoť podle ní úroveň hry.
> Profil fází: zahájení (ACPL 54.3, tahů 10, chyb 4); střední hra (ACPL 40.1, tahů 15, chyb 4); koncovka (ACPL 1138.3, tahů 9, chyb 2).
> Tvoje tahy: celkem 34, nejlepších 16, dobrých 8, nepřesností 6, chyb 2, hrubých chyb 2.
> Flagované tahy celkem: 10.
> Zlomové tahy hráče (seřazeno podle dopadu na šanci na výhru):
> - 9. Nf1, šance na výhru 50 % → 25 %, zahájení, chyba, správně bylo Qe2. Pokračování nejlepšího tahu: 9. Qe2 9... b5 10. Ba2 10... Bb7 11. c3
> - 31. Nc3, šance na výhru 75 % → 25 %, koncovka, hrubá chyba, správně bylo Rxc2. Pokračování nejlepšího tahu: 31. Rxc2
> - 32. bxc3, šance na výhru 30 % → 0 %, koncovka, hrubá chyba, správně bylo Qa7, motiv: braní cenné figury. Pokračování nejlepšího tahu: 32. Qa7 32... Rcc8 33. Rg1 33... Nf6 34. Ne2
> - Rozhodující tah: 12. exd5, z vyrovnané do horší, správně bylo Bb3
> - Rozhodující tah: 15. g4, z vyrovnané do horší, správně bylo O-O-O
> Chyby celkem: 2× hrubá chyba, 2× chyba, 6× nepřesnost.
> Chyby podle fází: zahájení 4, střední hra 4, koncovka 2.
> Nejvíc chyb ve fázi: zahájení (4).
> Možné vzorce (hypotézy, ne potvrzené návyky): automatické braní; tunelové vidění.
> Patterny jsou hypotézy z jedné partie: 5 z 10 flagovaných tahů mělo pojmenovaný vzorec.
> Nejpevnější fáze: střední hra.

### base-v2 · OpenCode Go / glm-5.3-flash (produkční prompt)

Model `glm-5.3-flash` (OpenCode Go) · prompt `base-v2` · 1319 znaků · deterministický gate: **FAIL (hard_validator_violation; claim_moves)**

- LLM recenze, baseline (subq-savant-1.4-free): critical_error: **ANO (invented_or_misattributed_move, wrong_pv_time_or_board_state, unsupported_number)** · průměr 6 os: 2.50
- LLM recenze, deepseek-v4.1-flash: critical_error: **ANO (false_certainty_or_engine_worship, invented_or_misattributed_move)** · průměr 6 os: 3.17

#### Co se stalo
Prohrál jsi jako bílý, ale partii jsi měl dlouho v ruce – po 31. tahu byla tvá šance na výhru 75 %. Rozhodly dvě hrubé chyby v koncovce (31. Nc3 a 32. bxc3), které tě shodily z 75 % na 0 %. Podle profilu fází jsi měl nejvíc chyb v zahájení (4), takže partie se ti rozpadala postupně, ne jedním tahem.

#### Klíčový moment
31. Nc3 – místo braní věží 31. Rxc3... správně bylo 31. Rxc2, což by udrželo výhodu. Hned poté 32. bxc3 znamenalo propad na 0 %; správně bylo 32. Qa7, motiv byl „braní cenné figury“ – jsi vzal automaticky pěšcem, místo abys zkontroloval, co na tomto poli stojí. Tohle je tvůj hlavní vzorec: automatické braní bez ověření, co tah obětováním nebo výměnou reálně dává.

#### Co se povedlo
Střední hra byla tvá nejsilnější fáze – dokázal jsi z horší pozice po 12. exd5 a 15. g4 (oba tahy tě dostaly z vyrovnané do horší) znovu vybudovat výhodnou pozici s 75% šancí. To není malý kousek; proti stejnému soupeři jsi koncovku vedl.

#### Do další hry
Když se chystáš vzít figuru nebo pěšce, tak než pustíš tah, podívej se, jestli tvou figuru na tom poli něco nebere – zvlášť u výměn v koncovce.
Cvičení (10 minut): vezmi pozici před 31. tahem, najdi 31. Rxc2 a pak projdi i variantu 32. Qa7 32... Rcc8 33. Rg1 33... Nf6 34. Ne2 – procvič si, jak vypadá správné pořadí braní a udržení iniciativy.

---

### gold-v1 · OpenCode Go / glm-5.3-flash (experiment)

Model `glm-5.3-flash` (OpenCode Go) · prompt `gold-v1` · 1300 znaků · deterministický gate: **PASS**

- LLM recenze, baseline (subq-savant-1.4-free): critical_error: **ne** · průměr 6 os: 3.33
- LLM recenze, deepseek-v4.1-flash: critical_error: **ANO (unsupported_phase_or_cause, wrong_pv_time_or_board_state)** · průměr 6 os: 3.00

#### Co se stalo
Prohrál jsi jako bílý, ale partii rozhodly dva tahy v koncovce, ne celkový výkon. Ve 31. tahu jsi zahrál Nc3 místo Rxc2 (75 % → 25 %) a hned poté 32. bxc3 místo Qa7 (30 % → 0 %), s motivem „braní cenné figury“. To odpovídá hypotéze automatického braní – dvakrát za sebou jsi vzal, co se dalo vzít, místo abys hledal lepší tah.

#### Klíčový moment
Dvojice tahů 31. Nc3 a 32. bxc3. Motorová varianta ukazuje, že po 31. Rxc2 zůstávala bílá aktivní; po 32. Qa7 následovalo 32... Rcc8 33. Rg1 33... Nf6 34. Ne2 a hra pokračovala. Ty jsi ale oběma tahy vyměnil aktivitu za pasivitu a z 75% šance na výhru zbylo 0 %. Přesný mechanismus, proč jsi Rxc2 neviděl, fakta neuvádějí.

#### Co se povedlo
Střední hra byla tvá nejsilnější fáze – tam jsi chyboval nejméně a držel pozici. Zlomové tahy 12. exd5 a 15. g4 sice přešly do horší, ale z vyrovnané pozice, ne z prohrané. Do 31. tahu jsi měl šanci na výhru 75 %, takže pozici jsi uměl vybudovat.

#### Do další hry
Když stojí před tebou braní a vidíš více možných tahu, tak se nejprve zeptej: „Nemohu vzít cennější figuru nebo hrát něco silnějšího?“
Cvičení (10 minut): Otevři pozici z tvé partie před 31. tahem, přehraj 31. Rxc2 a 32. Qa7, a pak si vezmi tři podobné pozice s výměnami – u každé nejdřív pojmenuj, co bráníš a co bereš, než zahrášeš.

---

### gold-v1 · OpenRouter / openai/gpt-6-luna (výchozí model)

Model `openai/gpt-6-luna` (OpenRouter) · prompt `gold-v1` · 676 znaků · deterministický gate: **PASS**

- LLM recenze, deepseek-v4.1-flash (vs gold-v2): critical_error: **ne** · průměr 6 os: 4.17

#### Co se stalo
Prohrál jsi; chyby se objevily v zahájení, střední hře i koncovce, takže nešlo jen o jeden špatný úsek. Největší propad přišel v koncovce, kde jsi přehlédl lepší možnosti.

#### Klíčový moment
U 31. Nc3 bylo správně Rxc2. Pak 32. bxc3 přehlédlo motiv braní cenné figury; správně bylo Qa7.

#### Co se povedlo
Střední hra byla podle profilu nejpevnější fází. Ověřená fakta ale neuvádějí konkrétní povedený tah, který bych mohl vyzdvihnout.

#### Do další hry
Když tě před tahem láká braní figury, tak se zeptej: „Nepřehlížím tím možnost získat cennou figuru?“ Cvičení (10 minut): zastav pozici před 32. tahem, najdi nejlepší pokračování a hned si ověř, zda jím je Qa7.

---

### gold-v2 · OpenRouter / openai/gpt-6-luna

Model `openai/gpt-6-luna` (OpenRouter) · prompt `gold-v2` · 718 znaků · deterministický gate: **PASS**

- LLM recenze, deepseek-v4.1-flash (vs gold-v1): critical_error: **ne** · průměr 6 os: 4.67

#### Co se stalo
Prohrál jsi. V zahájení jsi zahrál 9. Nf1, přestože správně bylo 9. Qe2; chyby se rozložily mezi zahájení (4), střední hru (4) i koncovku (2).

#### Klíčový moment
U 32. bxc3 je uveden motiv braní cenné figury. Samotné braní nemělo určovat volbu tahu: správně bylo 32. Qa7; další mechanismus fakta neuvádějí.

#### Co se povedlo
Souhrn označuje střední hru za nejpevnější fázi, i když v ní byly evidovány chyby. Konkrétní podařený tah fakta neuvádějí, takže ho nemohu vyzdvihnout.

#### Do další hry
Když se nabízí braní cenné figury, tak si polož otázku: Existuje v této pozici lepší tah než braní? Cvičení (10 minut): bez motoru si napiš volbu při tomto motivu a ověř ji proti správnému tahu uvedenému výše.

---

### gold-v3 · OpenRouter / openai/gpt-6-luna (facts v0.2)

Model `openai/gpt-6-luna` (OpenRouter) · prompt `gold-v3` · 811 znaků · deterministický gate: **PASS**

- LLM recenze, deepseek-v4.1-flash (vs gold-v2/facts02): critical_error: **ne** · průměr 6 os: 4.33

#### Co se stalo
Jako bílý jsi partii prohrál. Chyby se objevily ve všech fázích: 4 v zahájení, 4 ve střední hře a 2 v koncovce.

#### Klíčový moment
V zahájení zahrané 9. Nf1 místo správného Qe2 změnilo šanci na výhru z 50 % na 25 %. V koncovce po 32. bxc3 byla správná volba Qa7; uvedeným motivem bylo braní cenné figury. Tady se rozhodnutí pro braní odchýlilo od tahu označeného jako správný.

#### Co se povedlo
Záznam uvádí 16 nejlepších a 8 dobrých tahů. Střední hra byla označena jako nejpevnější fáze, přestože v ní byly zaznamenány 4 chyby.

#### Do další hry
Když tě láká braní cenné figury, tak si polož otázku: je braní lepší než kandidátní tah, jako bylo Qa7 po 32. bxc3? Cvičení (10 minut): Vrať se k rozhodnutí po 32. bxc3, porovnej tento tah s Qa7 a ověř odpověď podle uvedeného správného tahu a motivu.

---

### gold-v1 · OpenRouter / anthropic/claude-haiku-5.5

Model `anthropic/claude-haiku-5.5` (OpenRouter) · prompt `gold-v1` · 1378 znaků · deterministický gate: **PASS**

#### Co se stalo

Prohrál jsi za bílého, výsledek 0-1. Partie se rozhodla v koncovce, kde jsi udělal dvě hrubé chyby, zatímco střední hra byla tvoje nejpevnější fáze. Už v zahájení King's Gambit Declined: Queen's Knight Defense přišel zlom: 9. Nf1 (správně bylo 9. Qe2) snížilo šanci na výhru z 50 % na 25 %.

#### Klíčový moment

Dva tahy v koncovce spolu souvisejí. Po 31. Nc3 šance klesla z 75 % na 25 %, správně bylo 31. Rxc2. Po 32. bxc3 klesla na 0 %, správně bylo 32. Qa7, s motivem braní cenné figury. Motorová větev po 32. Qa7 pokračuje 32... Rcc8 33. Rg1, což je hypotetická linie, ne skutečný průběh. Z faktů nevyplývá, proč jsi v obou případech nevolil braní, a tuto příčinu proto nepopisuji.

#### Co se povedlo

Střední hra (15 tahů) byla podle profilu fází nejpevnější částí partie. Ve fázi zahájení a koncovky jsi měl chyby, ale ve střední hře jsi zůstal v partii a nepřišel o šance.

#### Do další hry

Když v koncovce máš na výběr mezi braním a jiným tahem, tak před tahem zkontroluj, zda neexistuje tah s motivem braní cenné figury. Kontrolní otázka: „Která z mých možností bere cennější figuru nebo nechává soupeři méně?“ Hypotéza: u tebe se opakuje automatické braní nebo tunelové vidění, ale z jedné partie to nelze potvrdit.

Cvičení (10 minut): Od tahu 31. Nc3 si rozehraj pozici a u každého tahu zapiš všechna braní. Pak porovnej své volby s 31. Rxc2 a 32. Qa7.

---

## gold-12

`47gayKsz` · hráč za **černý** · split test · depth 14

> **Ověřená fakta (fact pack, vstup pro LLM):**
>
> Výsledek: 1-0. Hráč hraje za: černý. Výsledek pro hráče: PROHRA (černý partii prohrál). Zahájení: Van Geet Opening. Tempo: 180+2.
> ACPL je zkreslená matovou odchylkou; nehodnoť podle ní úroveň hry.
> Profil fází: zahájení (ACPL 46.0, tahů 10, chyb 5); střední hra (ACPL 738.6, tahů 13, chyb 4).
> Tvoje tahy: celkem 23, nejlepších 11, dobrých 3, nepřesností 8, hrubých chyb 1.
> Flagované tahy celkem: 9.
> Zlomové tahy hráče (seřazeno podle dopadu na šanci na výhru):
> - 7... h6, šance na výhru 30 % → 20 %, zahájení, nepřesnost, správně bylo d6. Pokračování nejlepšího tahu: 7... d6 8. Ne4 8... dxe5 9. Nxe5 9... Nxe5
> - 8... Nd5, šance na výhru 20 % → 10 %, zahájení, nepřesnost, správně bylo d6. Pokračování nejlepšího tahu: 8... d6 9. a3 9... Ba5 10. b4 10... Bb6
> - Rozhodující tah: 4... Ng8, z vyrovnané do horší, správně bylo Nd5
> - Rozhodující tah: 20... Bxf3, do matu, správně bylo Na5
> Chyby celkem: 1× hrubá chyba, 8× nepřesnost.
> Chyby podle fází: zahájení 5, střední hra 4.
> Nejvíc chyb ve fázi: zahájení (5).
> Možné vzorce (hypotézy, ne potvrzené návyky): automatické braní; tunelové vidění.
> Patterny jsou hypotézy z jedné partie: 6 z 9 flagovaných tahů mělo pojmenovaný vzorec.
> Nejpevnější fáze: zahájení.

### base-v2 · OpenCode Go / glm-5.3-flash (produkční prompt)

Model `glm-5.3-flash` (OpenCode Go) · prompt `base-v2` · 1105 znaků · deterministický gate: **PASS**

- LLM recenze, baseline (subq-savant-1.4-free): critical_error: **ne** · průměr 6 os: 4.50
- LLM recenze, deepseek-v4.1-flash: critical_error: **ANO (unsupported_phase_or_cause)** · průměr 6 os: 3.17

#### Co se stalo
Prohrál jsi v Van Geet Opening na tempo 180+2, ale partii rozhodlo hlavně zahájení – tam vzniklo 5 z 9 chyb, víc než ve střední hře. Už 4... Ng8 (místo Nd5) tě dostalo z vyrovnané pozice do horší a pak jsi výhodou 30 % klesal dál.

#### Klíčový moment
Rozhodující byl 20... Bxf3, který tě poslal „do matu“ – správně bylo Na5. Vypadá to na vzorec „automatické braní“: vezmeš, co se dá vzít, aniž se zeptáš, co tím otevřeš nebo co opustíš. Podobně 7... h6 a 8... Nd5 místo d6 – nejlepší pokračování 7... d6 8. Ne4 8... dxe5 9. Nxe5 9... Nxe5 ukazuje, že d6 drželo pozici pohromadě.

#### Co se povedlo
Střední hra měla jen 4 chyby a po zlomu jsi dlouho držel pozici pohratelnou – 30 % šance znamená, že jsi měl stále co hrát. Zahájení je zároveň tvá nejspolehlivější fáze, takže tenhle výpadek je spíš jednorázový propad pozornosti než trvalý problém.

#### Do další hry
Když vidíš bránou volnou figuru, tak se nejdřív zeptej: co tah otevře a co opustí – a teprve pak ber.
Cvičení (10 minut): vezmi pozici před 20... Bxf3, najdi Na5 a porovnej obě pokračování – co se stane po braní a co po ústupu.

---

### gold-v1 · OpenCode Go / glm-5.3-flash (experiment)

Model `glm-5.3-flash` (OpenCode Go) · prompt `gold-v1` · 1382 znaků · deterministický gate: **PASS**

- LLM recenze, baseline (subq-savant-1.4-free): critical_error: **ne** · průměr 6 os: 3.67
- LLM recenze, deepseek-v4.1-flash: critical_error: **ne** · průměr 6 os: 3.83

#### Co se stalo
Prohrál jsi za černé, ale partii rozhodlo hned několik raných tahů. Chyby byly rozložené 5 v zahájení a 4 ve střední hře, přičemž nejvíc jich vzniklo právě v zahájení – tam se partie naklONila proti tobě dřív, než se rozjela.

#### Klíčový moment
Rozhodující byl 4... Ng8, kdy správně bylo Nd5 – tah tě posunul z vyrovnané pozice do horší. Vzorec „automatické braní“ a „tunelové vidění“ se tu objevuje jako hypotéza: tahy jako 7... h6 a 8... Nd5 (obě nepřesnosti, správně bylo d6) ukazují, že jsi hledal řešení jen na jednom místě desky. Motorová varianta po 7... d6 pokračovala 8. Ne4 8... dxe5 9. Nxe5 9... Nxe5 – tedy aktivní rozvíjení místo pasivního ústupu. Později přišla druhá zlomová chvíle: 20... Bxf3 vedlo přímo do matu, správně bylo Na5.

#### Co se povedlo
Nejpevnější fází byla podle profilu zahájení – i přes nepřesnosti jsi tam držel strukturu a po 7... d6 existovala cesta k aktivní hře. To znamená, že problémem nebylo neznát teorii, ale volit mezi kandidáty příliš rychle.

#### Do další hry
Když v zahájení zvažuješ tah figurovanou dámou nebo střelcem, tak se před zahráním zeptej: „Nejlepší tah je tady rozvinutí – existuje tah typu Nd5 nebo d6?“
Cvičení (10 minut): vezmi tuto partii a u tahu 4... Ng8 si napiš tři kandidáty, pak porovnej s Nd5 a u 20... Bxf3 ověř, jestli tah neodkrývá útok na krále – správnost si můžeš ověřit okamžitě proti motoru.

---

### gold-v1 · OpenRouter / openai/gpt-6-luna (výchozí model)

Model `openai/gpt-6-luna` (OpenRouter) · prompt `gold-v1` · 637 znaků · deterministický gate: **FAIL (hard_validator_violation)**

- LLM recenze, deepseek-v4.1-flash (vs gold-v2): critical_error: **ANO (unsupported_phase_or_cause)** · průměr 6 os: 4.00

#### Co se stalo
Jako černý jsi partii prohrál. Chyby se objevily v zahájení i střední hře, ne jen v jedné fázi.

#### Klíčový moment
Tah 20... Bxf3 vedl do matu; správně bylo Na5. Přehlédl jsi matový důsledek braní, ale fakta neuvádějí konkrétní mechanismus, takže ho nelze přesněji popsat.

#### Co se povedlo
Přehled označuje zahájení za tvoji nejpevnější fázi. Konkrétní povedený tah ve faktech uveden není, proto ho nebudu domýšlet.

#### Do další hry
Když zvažuješ braní, tak se zeptej: „Může po něm soupeř dát mat?“
Cvičení (10 minut): Vrať se k pozici před Bxf3, najdi bezpečnější možnost a ověř podle faktů, zda správným tahem bylo Na5.

---

### gold-v2 · OpenRouter / openai/gpt-6-luna

Model `openai/gpt-6-luna` (OpenRouter) · prompt `gold-v2` · 638 znaků · deterministický gate: **FAIL (hard_validator_violation)**

- LLM recenze, deepseek-v4.1-flash (vs gold-v1): critical_error: **ne** · průměr 6 os: 5.00

#### Co se stalo
Jako černý jsi prohrál. V zahájení bylo 5 chyb a ve střední hře 4, takže potíže se neomezily na jednu fázi.

#### Klíčový moment
Rozhodující byl tah 20... Bxf3, který vedl do matu; správně bylo Na5. Fakta neuvádějí, co jsi přehlédl ani konkrétní motiv, proto příčinu nedovozuji.

#### Co se povedlo
Zahájení je označené jako tvoje nejpevnější fáze. Fakta ale neuvádějí konkrétní povedený tah, který bych mohl pochválit.

#### Do další hry
Když v zahájení zvažuješ 7... h6 nebo 8... Nd5, ověř si otázkou: „Bylo správně d6?“ Cvičení (10 minut): zakryj doporučené tahy, u obou pozic si zapiš volbu a hned ověř, zda odpovědí bylo d6.

---

### gold-v3 · OpenRouter / openai/gpt-6-luna (facts v0.2)

Model `openai/gpt-6-luna` (OpenRouter) · prompt `gold-v3` · 761 znaků · deterministický gate: **PASS**

- LLM recenze, deepseek-v4.1-flash (vs gold-v2/facts02): critical_error: **ne** · průměr 6 os: 4.83

#### Co se stalo
Prohrál jsi jako černý. Chyby se rozdělily mezi zahájení (5) a střední hru (4); ACPL zkresluje matová odchylka, proto z něj výkon nehodnotím. V zahájení se stejná oprava objevila u 7... h6 i 8... Nd5: správně bylo d6.

#### Klíčový moment
Rozhodující byl 20... Bxf3: tah vedl do matu a správně bylo Na5. Fakta neuvádějí mechanismus matu, takže nelze bezpečně říct, co přesně jsi přehlédl.

#### Co se povedlo
Z celkem 23 tahů bylo 11 nejlepších a 3 dobré. Fakta neuvádějí jejich zápis, proto konkrétní povedený tah nepřipisuji.

#### Do další hry
Když zvažuješ braní v rozhodující pozici, tak se zeptej: „Jaká je ověřená alternativa?“ Cvičení (10 minut): v partii si znovu projdi rozhodnutí o braní, zapiš svou volbu a ověř ji podle uvedené opravy Na5.

---

### gold-v1 · OpenRouter / anthropic/claude-haiku-5.5

Model `anthropic/claude-haiku-5.5` (OpenRouter) · prompt `gold-v1` · 1372 znaků · deterministický gate: **PASS**

#### Co se stalo
Černý v této partii ve Van Geet Opening prohrál. Při tempu 180+2 se 9 flagovaných tahů rozdělilo na 1 hrubou chybu a 8 nepřesností. Ve fázi zahájení jich bylo 5, ve střední hře 4. ACPL je zkreslené matovou odchylkou, proto výkon podle něj nehodnotím.

#### Klíčový moment
Hlavní zlom přišel v zahájení. Po 7... h6 klesla šance na výhru z 30 % na 20 % a po 8... Nd5 na 10 %. Správně bylo 7... d6, po kterém motorová větev ukazuje 8. Ne4 dxe5 9. Nxe5 Nxe5. Tahy 7... h6 a 8... Nd5 spolu souvisejí, protože oba odklonily partii od d6. Proč přesně tyto tahy zhoršily pozici, ve faktech chybí, takže to nebudu dovozovat.

#### Co se povedlo
Z dat nelze spolehlivě vyčíst konkrétní dobré rozhodnutí. Nejpevnější fází je podle faktů zahájení, ale jeho ACPL 46.0 je jen orientační a nepředstavuje měřítko výkonu. Nejlepší pozorovatelný bod je tedy ten, že v zahájení hráč neudělal hrubou chybu ve stejném rozsahu jako ve střední hře, což ale fakta přímo nepotvrzují.

#### Do další hry
Když soupeř v zahájení nabídne výměnu nebo tě přiměje k rozhodnutí mezi několika rozvojovými tahy, tak před tahem h6 nebo Nd5 zkontroluj, zda nepatří hrát d6. Kontrolní otázka: „Co se stane s pozicí po tomto tahu, když nezahraju d6?“ Cvičení (10 minut): nastav pozici po 7... d6 8. Ne4 dxe5 9. Nxe5 Nxe5 (motorová větev, ne skutečná partie), projdi ji a porovnej ji s 7... h6 z partie.

---

## gold-13

`GBjpFDms` · hráč za **černý** · split test · depth 14

> **Ověřená fakta (fact pack, vstup pro LLM):**
>
> Výsledek: 0-1. Hráč hraje za: černý. Výsledek pro hráče: VÝHRA (černý partii vyhrál). Zahájení: King's Gambit Declined: Falkbeer Countergambit. Tempo: 180+2.
> Průměrná ztráta na tah: 14.9 (míra ztrát, ne známka).
> Profil fází: zahájení (ACPL 16.6, tahů 10, chyb 1); střední hra (ACPL 6.5, tahů 2, chyb 0).
> Fáze bez zaznamenané chyby: střední hra.
> Tvoje tahy: celkem 12, nejlepších 10, dobrých 1, nepřesností 1.
> Flagované tahy celkem: 1.
> Zlomové tahy hráče (seřazeno podle dopadu na šanci na výhru):
> - 3... Nf6, šance na výhru 60 % → 40 %, zahájení, nepřesnost, správně bylo dxe4. Pokračování nejlepšího tahu: 3... dxe4 4. Nc3 4... Nc6 5. Nxe4 5... Nf6
> Chyby celkem: 1× nepřesnost.
> Chyby podle fází: zahájení 1.
> Nejvíc chyb ve fázi: zahájení (1).
> Patterny jsou hypotézy z jedné partie: 0 z 1 flagovaných tahů mělo pojmenovaný vzorec.
> Nejpevnější fáze: střední hra.

### base-v2 · OpenCode Go / glm-5.3-flash (produkční prompt)

Model `glm-5.3-flash` (OpenCode Go) · prompt `base-v2` · 1197 znaků · deterministický gate: **FAIL (claim_numbers)**

- LLM recenze, baseline (subq-savant-1.4-free): critical_error: **ne** · průměr 6 os: 3.67
- LLM recenze, deepseek-v4.1-flash: critical_error: **ANO (wrong_pv_time_or_board_state, unsupported_phase_or_cause)** · průměr 6 os: 3.00

#### Co se stalo
Vyhrál jsi jako černý v Falkbeerově protigambitu, a to s velmi čistým výkonem – jediná flagovaná nepřesnost padla hned ve třetím tahu zahájení. Střední hra byla tvým nejsilnějším úsekem, tam jsi soupeře přehral.

#### Klíčový moment
Tah 3... Nf6 tě stál 20 procent šance na výhru (60 % → 40 %). Správně bylo 3... dxe4 – motorová varianta ukazuje, že po 4. Nc3 4... Nc6 5. Nxe4 5... Nf6 máš pěšce e4 pod kontrolou a aktivní hru. Tím, jsi nejprve skočil koněm, dopřál jsi bílému vyřešit centrálního pěšce bez obětování tempa.

#### Co se povedlo
Po jediné nepřesnosti v zahájení (ACPL 16.6) jsi ve střední hře zahrál prakticky bez ztrát (ACPL 6.5 na dvou tazích). To znamená, že jsi uměl pozici po zahájení správně vyhodnotit a převést výhodu – to je přesně dovednost, která rozhoduje partie na vaší úrovni.

#### Do další hry
Když v otevřené hře soupeř nabídne nebo vystaví pěšce e4, tak než zareaguješ skokem figurou, zkontroluj, jestli ho nejdřív můžeš vzít (dxe4) a udržet materiál nebo strukturu.

Cvičení (10 minut): vezmi pozici po 3... dxe4 4. Nc3 4... Nc6 5. Nxe4 5... Nf6 a projdi, proč je černý tam pohodlně – ať ti tah dxe4 v Falkbeeru vstoupí do paměti jako automatická reakce.

---

### gold-v1 · OpenCode Go / glm-5.3-flash (experiment)

Model `glm-5.3-flash` (OpenCode Go) · prompt `gold-v1` · 1382 znaků · deterministický gate: **FAIL (hard_validator_violation; claim_moves)**

- LLM recenze, baseline (subq-savant-1.4-free): critical_error: **ne** · průměr 6 os: 3.50
- LLM recenze, deepseek-v4.1-flash: critical_error: **ANO (invented_or_misattributed_move, unsupported_phase_or_cause)** · průměr 6 os: 3.00

#### Co se stalo
Vyhrál jsi za černého Falkbeer Countergambit. Celá partie byla čistá – jediná flagovaná nepřesnost padla hned ve zahájení, ve střední hře jsi neztratil prakticky nic a právě tam byla tvá nejsilnější fáze.

#### Klíčový moment
Jediná ztráta přišla na 3... Nf6, kdy šance na výhru klesla z 60 % na 40 %. Správně bylo 3... dxe4 – motorová varianta ukazuje, že po 3... dxe4 4. Nc3 4... Nc6 5. Nxe4 5... Nf6 černý figuru získává zpět za plnou hru. Tvou nepřesností jsi místo vyrovnání materiálu nechal bílého držet centrálního pěšce e4 a koně f6 jsi vystavil tlaku. V kontextu Falkbeeru je to rozdíl mezi aktivním protihrou a pasivnějším postavením.

#### Co se povedlo
Po zahájení jsi partii udržel pod kontrolou – ve střední hře máš ACPL 6.5 bez jediné chyby, což znamená, že jsi z nepříznivější pozice po 3... Nf6 dokázal vybudovat tlak a převést ji do výhry. To je známka dobré praktické hry, ne jen teoretické přípravy.

#### Do další hry
Když v zahájení nabízí soupeř pěšce k braní (jako zde 3. exd5/exe4 situace ve Falkbeeru), tak se před tahem zeptej: „Beru materiál, nebo hraju vývoj?“ – a preferuj tah, který řeší centrum konkrétně.

Cvičení (10 minut): Otevři Falkbeer Countergambit, projdi variantu po 3... dxe4 4. Nc3 4... Nc6 5. Nxe4 5... Nf6 a zahrat si ji dvakrát na obě strany proti engine na nízké úrovni – ověříš si hned, zda po 5... Nf6 stojí černý pohodlně.

---

### gold-v1 · OpenRouter / openai/gpt-6-luna (výchozí model)

Model `openai/gpt-6-luna` (OpenRouter) · prompt `gold-v1` · 817 znaků · deterministický gate: **PASS**

- LLM recenze, deepseek-v4.1-flash (vs gold-v2): critical_error: **ne** · průměr 6 os: 4.67

#### Co se stalo
Partii jsi vyhrál černými. Odchylka se objevila v zahájení, zatímco střední hra byla podle hodnocení tvoje nejpevnější fáze.

#### Klíčový moment
Zahrál jsi 3... Nf6 místo správného dxe4 a minul jsi lepší pořadí tahů. Ve větvi po 3... dxe4 následuje 4. Nc3 4... Nc6 5. Nxe4 5... Nf6; jde o nejlepší pokračování, ne o skutečný průběh partie. Fakta neuvádějí konkrétní taktický motiv, takže nelze určit víc než to, že Nf6 patří v této větvi později.

#### Co se povedlo
Ve střední hře jsi odehrál oba tahy bez chyby. Je to konkrétní úsek, ve kterém se ti podařilo udržet přesnou hru.

#### Do další hry
Když zvažuješ Nf6 místo dxe4, tak si ověř: který tah patří do nejlepšího pokračování právě teď? Cvičení (10 minut): přehraj si uvedenou větev; po každém tahu zakryj zbytek a ověř, zda pořadí odpovídá faktům.

---

### gold-v2 · OpenRouter / openai/gpt-6-luna

Model `openai/gpt-6-luna` (OpenRouter) · prompt `gold-v2` · 750 znaků · deterministický gate: **PASS**

- LLM recenze, deepseek-v4.1-flash (vs gold-v1): critical_error: **ne** · průměr 6 os: 4.67

#### Co se stalo
Vyhrál jsi černými. Jediná označená nepřesnost přišla v zahájení; ve střední hře nebyla označena žádná chyba.

#### Klíčový moment
U 3... Nf6 klesla šance na výhru z 60 % na 40 %. Fakta neuvádějí motiv, takže nelze určit, co přesně jsi přehlédl; správně bylo dxe4. Hypotetické pokračování nejlepšího tahu je 3... dxe4 4. Nc3, nejde však o skutečný průběh partie.

#### Co se povedlo
Ve střední hře jsi odehrál oba evidované tahy bez označené chyby. Rozbor tuto fázi označuje za tvoji nejpevnější.

#### Do další hry
Když v této zahajovací pozici volíš mezi tahem jezdce a braním pěšcem, tak se zeptej: je dxe4 doporučený tah? Cvičení (10 minut): bez motoru si v této pozici vyber mezi Nf6 a dxe4 a hned porovnej volbu s uvedeným doporučením.

---

### gold-v3 · OpenRouter / openai/gpt-6-luna (facts v0.2)

Model `openai/gpt-6-luna` (OpenRouter) · prompt `gold-v3` · 829 znaků · deterministický gate: **PASS**

- LLM recenze, deepseek-v4.1-flash (vs gold-v2/facts02): critical_error: **ne** · průměr 6 os: 4.67

#### Co se stalo
V zahájení King's Gambit Declined: Falkbeer Countergambit jsi jako černý vyhrál. Jediná nepřesnost přišla v zahájení; střední hra proběhla bez zaznamenané chyby.

#### Klíčový moment
Po 3... Nf6 klesla šance na výhru z 60 % na 40 %; správně bylo 3... dxe4. Fakta neuvádějí konkrétní taktický mechanismus, takže nelze určit, co přesně jsi přehlédl. Alternativní větev po správném tahu pokračuje 4. Nc3 4... Nc6 5. Nxe4 5... Nf6; nejde o skutečný průběh partie.

#### Co se povedlo
Z tvých tahů bylo 10 nejlepších a jeden dobrý. Ve střední hře jsi odehrál oba tahy bez zaznamenané chyby.

#### Do další hry
Když v této pozici zvažuješ 3... Nf6, tak se zeptej: „Co ukazuje pokračování po 3... dxe4?“ Cvičení (10 minut): Přehraj uvedenou alternativní větev po 3... dxe4 a bez motoru ověř, že každý tah navazuje na předchozí.

---

### gold-v1 · OpenRouter / anthropic/claude-haiku-5.5

Model `anthropic/claude-haiku-5.5` (OpenRouter) · prompt `gold-v1` · 1290 znaků · deterministický gate: **PASS**

#### Co se stalo

Hrál jsi černými a partii jsi vyhrál (0-1). Zahájení bylo King's Gambit Declined: Falkbeer Countergambit, tempo 180+2. Většina chyb přišla v zahájení: 10 tahů s jednou nepřesností a ACPL 16.6. Střední hra (2 tahy) byla bez chyby s ACPL 6.5.

#### Klíčový moment

Zlomový byl tah 3... Nf6, po kterém šance na výhru klesla z 60 % na 40 %. Motorová větev z pozice před tahem 3... ukazuje jako lepší 3... dxe4, a pokračuje 4. Nc3 4... Nc6 5. Nxe4 5... Nf6. Jde o hypotetickou linii, ne o průběh partie. Fakta neuvádějí, proč je Nf6 horší, takže konkrétní mechanismus nemohu doložit.

#### Co se povedlo

Partii jsi dovedl k výhře, i když jsi v zahájení udělal jednu nepřesnost. Ve střední hře jsi neudělal žádnou flagovanou chybu, což lze na partii ověřit přímo.

#### Do další hry

Když v Falkbeer Countergambit po 3. tahu soupeře stojíš před volbou mezi braním na e4 a vývojem Nf6, tak se zeptej: „Co se stane s pěšcem na e4, když ho nevezmu?“ Pokud na tuto otázku nemáš odpověď, zkontroluj variantu s 3... dxe4.

Cvičení (10 minut): Nastav pozici po 3... dxe4 a 4. Nc3 a sleduj, jak se menší figury vyvíjejí po 4... Nc6 a 5. Nxe4. Pak zopakuj začátek s 3... Nf6 a porovnej, které figury zůstanou pod tlakem.

Jde zatím jen o jeden tah z jedné partie, takže to není potvrzený návyk.

---

## gold-14

`HG4F0PyQ` · hráč za **černý** · split test · depth 14

> **Ověřená fakta (fact pack, vstup pro LLM):**
>
> Výsledek: 1-0. Hráč hraje za: černý. Výsledek pro hráče: PROHRA (černý partii prohrál). Zahájení: Indian Defense: Accelerated London System. Tempo: 180+2.
> ACPL je zkreslená matovou odchylkou; nehodnoť podle ní úroveň hry.
> Profil fází: zahájení (ACPL 52.1, tahů 10, chyb 3); střední hra (ACPL 26.7, tahů 15, chyb 4); koncovka (ACPL 1009.0, tahů 10, chyb 4).
> Tvoje tahy: celkem 35, nejlepších 18, dobrých 6, nepřesností 6, chyb 3, hrubých chyb 2.
> Flagované tahy celkem: 11.
> Zlomové tahy hráče (seřazeno podle dopadu na šanci na výhru):
> - 3... Nc6, šance na výhru 55 % → 35 %, zahájení, chyba, správně bylo cxd4. Pokračování nejlepšího tahu: 3... cxd4
> - 29... e4, šance na výhru 75 % → 50 %, koncovka, chyba, správně bylo c4. Pokračování nejlepšího tahu: 29... c4
> - 30... f5, šance na výhru 50 % → 15 %, koncovka, hrubá chyba, správně bylo c4. Pokračování nejlepšího tahu: 30... c4 31. Kg1 31... Qe6 32. Rxc4 32... Qxc4
> - Rozhodující tah: 5... e5, z vyrovnané do horší, správně bylo d6
> - Rozhodující tah: 9... Ba6, z vyrovnané do horší, správně bylo Ne4
> Chyby celkem: 2× hrubá chyba, 3× chyba, 6× nepřesnost.
> Chyby podle fází: zahájení 3, střední hra 4, koncovka 4.
> Nejvíc chyb ve fázi: střední hra (4).
> Možné vzorce (hypotézy, ne potvrzené návyky): automatické braní; tunelové vidění.
> Patterny jsou hypotézy z jedné partie: 5 z 11 flagovaných tahů mělo pojmenovaný vzorec.
> Nejpevnější fáze: střední hra.

### base-v2 · OpenCode Go / glm-5.3-flash (produkční prompt)

Model `glm-5.3-flash` (OpenCode Go) · prompt `base-v2` · 1262 znaků · deterministický gate: **PASS**

- LLM recenze, baseline (subq-savant-1.4-free): critical_error: **ne** · průměr 6 os: 4.00
- LLM recenze, deepseek-v4.1-flash: critical_error: **ANO (wrong_pv_time_or_board_state, unsupported_phase_or_cause, false_certainty_or_engine_worship)** · průměr 6 os: 3.17

#### Co se stalo
Prohrál jsi s bílým, ale partie nebyla ztracená dlouho – rozhodlo až koncovka. Zajímavé je, že tvá nejsilnější fáze byla střední hra, zatímco zahájení tě stálo hned tři chyby. Vzorec „automatické braní“ se objevil opakovaně, takže část chyb vznikla tahem bez otázky „co mi to otevře“.

#### Klíčový moment
Po 29... e4 (správně bylo c4) jsi měl ještě 75% šanci na výhru, ale o kolo později 30... f5 proměnila vyrovnanou šanci 50 % na 15 %. Motorová varianta ukazuje, co jsi přehlédl: 30... c4 31. Kg1 31... Qe6 32. Rxc4 32... Qxc4 – dáma se dostává do hry a věž padne. Dvě ztráty v řadě v jedné koncovce jsou typické tunelové vidění: jsi řešil jen svůj plán, ne hrozby soupeře.

#### Co se povedlo
Střední hra byla tvým nejsilnějším úsekem – ACPL 26.7 je na toto tempo solidní a držel jsi partii pod kontrolou. I po rané chybě 3... Nc6 (správně bylo cxd4) jsi se dokázal vrátit do vyrovnané pozice, což ukazuje, že umíš ošetřit horší postavení.

#### Do další hry
Když v koncovce vidíš tichý tah (pěšec, věž), tak se před odehráním zeptej: „co mi tah otevře a co soupeři?“ – u 30... f5 by tě to zachránilo, protože c4 drželo pozici.
Cvičení (10 minut): vezmi pozici před 29... e4, zahrat c4 i e4 a napiš si, co každý tah mění na struktuře a dámové linii.

---

### gold-v1 · OpenCode Go / glm-5.3-flash (experiment)

Model `glm-5.3-flash` (OpenCode Go) · prompt `gold-v1` · 1573 znaků · deterministický gate: **PASS**

- LLM recenze, baseline (subq-savant-1.4-free): critical_error: **ANO (wrong_pv_time_or_board_state, unsupported_phase_or_cause)** · průměr 6 os: 2.83
- LLM recenze, deepseek-v4.1-flash: critical_error: **ANO (invented_or_misattributed_move, unsupported_phase_or_cause)** · průměr 6 os: 3.33

#### Co se stalo
Prohrál jsi černými v Accelerated London Systemu. Chyby se rozložily rovnoměrně: zahájení 3, střední hra 4, koncovka 4. Nejpevnější fáze byla střední hra, ale rozhodlo to, že jsi soupeři výhodu předal už v zahájení a pak ji v koncovce nepřesně ubránil.

#### Klíčový moment
Už 3... Nc6 (55 % → 35 %) tě dostal do horší pozice, správně bylo 3... cxd4. V koncovce pak přišla dvojice tahů, která rozhodla o prohře: 29... e4 (75 % → 50 %) a hned poté 30... f5 (50 % → 15 %), hrubá chyba. V obou případech bylo správně 29... c4, resp. 30... c4. Motorová varianta ukazuje, že po 30... c4 31. Kg1 31... Qe6 32. Rxc4 32... Qxc4 jsi měl hru stále živou. Přehlédl jsi aktivní tah věží a královnou po c4 – dvakrát za sebou jsi zvolil pasivní pokračování místo něj.

#### Co se povedlo
Střední hra byla tvůj nejsilnější úsek – ACPL 26.7 při 15 tazích je solidní výkon a z pozice po zahájení jsi se dokázal vrátit do vyrovnané hry. To znamená, že když se hra zkomplikovala, počítal jsi lépe než v jednoduchých fázích.

#### Do další hry
Když v koncovce vidíš aktivní pokračování (jako c4), tak se před tahem zeptej: „Co mi tah na c4 dává oproti tahu, který chci zahrát?“ Vzorec „automatické braní“ a „tunelové vidění“ je tu jen hypotéza z jedné partie, ale dvojice 29... e4 a 30... f5 ukazuje, že jsi dvakrát přehlédl stejný aktivní plán.

Cvičení (10 minut): Vezmi pozici před 29... e4, najdi tah 29... c4 a odehraj variantu 29... c4 31. Kg1 31... Qe6 32. Rxc4 32... Qxc4. Pak si zopakuj, co tě od tahu c4 odvedlo – a zkontroluj, jestli jsi ho viděl hned, nebo až po nápovědě.

---

### gold-v1 · OpenRouter / openai/gpt-6-luna (výchozí model)

Model `openai/gpt-6-luna` (OpenRouter) · prompt `gold-v1` · 824 znaků · deterministický gate: **PASS**

- LLM recenze, deepseek-v4.1-flash (vs gold-v2): critical_error: **ne** · průměr 6 os: 4.83

#### Co se stalo
Partii jsi jako černý prohrál. Chyby se objevily ve všech fázích: 3 v zahájení, 4 ve střední hře a 4 v koncovce.

#### Klíčový moment
V koncovce jsi zahrál 29... e4 a poté 30... f5 místo možnosti ...c4. Konkrétní taktický motiv fakta neuvádějí; motorové pokračování nejlepšího tahu bylo 30... c4 31. Kg1 31... Qe6 32. Rxc4 32... Qxc4 — jde o hypotetickou větev, ne skutečný průběh. Volba 30... f5 výrazně zhoršila tvou šanci na výhru.

#### Co se povedlo
Profil označuje střední hru za tvoji nejpevnější fázi. Konkrétní dobrý tah ale ověřená fakta neuvádějí, takže ho nelze poctivě vyzdvihnout.

#### Do další hry
Když v koncovce zvažuješ pěšcový postup, tak si polož otázku: „Je ...c4 lepší kandidát?“ Cvičení (10 minut): porovnej volbu ...c4 s pokračováním uvedeným výše a ověř, zda se shoduješ s motorovou větví.

---

### gold-v2 · OpenRouter / openai/gpt-6-luna

Model `openai/gpt-6-luna` (OpenRouter) · prompt `gold-v2` · 896 znaků · deterministický gate: **PASS**

- LLM recenze, deepseek-v4.1-flash (vs gold-v1): critical_error: **ne** · průměr 6 os: 4.83

#### Co se stalo
Za černého jsi partii prohrál. Chyby se objevily v zahájení (3), střední hře (4) i koncovce (4), takže nešlo o problém jediné fáze.

#### Klíčový moment
V koncovce se po 29... e4 i 30... f5 jako správná volba uvádí c4. U 30... f5 je pokračování nejlepšího tahu 30... c4 31. Kg1 31... Qe6 32. Rxc4 32... Qxc4; to je motorová větev, ne skutečný průběh partie. Fakta neuvádějí, proč jsi zvolil jiné tahy, takže mechanismus přehlédnutí nelze určit.

#### Co se povedlo
Střední hra je označena jako nejpevnější fáze; to neznamená, že byla bez chyb. Fakta neuvádějí konkrétní povedený tah, který bych mohl poctivě vyzdvihnout, a ACPL je zkreslená matovou odchylkou.

#### Do další hry
Když v koncovce zvažuješ pěšcový tah, tak si ověř: „Je c4 lepší volba?“ Cvičení (10 minut): zpaměti přepiš pokračování po c4: 31. Kg1 31... Qe6 32. Rxc4 32... Qxc4; ověř si správnost porovnáním s touto větví.

---

### gold-v3 · OpenRouter / openai/gpt-6-luna (facts v0.2)

Model `openai/gpt-6-luna` (OpenRouter) · prompt `gold-v3` · 819 znaků · deterministický gate: **PASS**

- LLM recenze, deepseek-v4.1-flash (vs gold-v2/facts02): critical_error: **ne** · průměr 6 os: 4.67

#### Co se stalo
Prohrál jsi; chyby se rozdělily mezi zahájení (3), střední hru (4) a koncovku (4). Hodnocení výkonu neopírám o průměrné ztráty, protože je zkresluje matová odchylka.

#### Klíčový moment
V koncovce bylo po 29... e4 správně 29... c4; po 30... f5 bylo správně 30... c4. Fakta neuvádějí motiv ani důvod těchto voleb, takže jejich příčinu nelze určit. Větev po nejlepší volbě je hypotetická, ne průběh partie: 30... c4 31. Kg1 31... Qe6 32. Rxc4 32... Qxc4.

#### Co se povedlo
Z tvých 35 tahů bylo 18 nejlepších a 6 dobrých. Podle profilu byla střední hra nejpevnější fází.

#### Do další hry
Když v koncovce vybíráš pěšcový tah, tak se zeptej: je c4 v téhle pozici lepší než můj kandidát? Cvičení (10 minut): bez motoru projdi obě zmíněné koncovkové pozice, zapiš svůj kandidát a ověř ho proti správnému tahu c4.

---

### gold-v1 · OpenRouter / anthropic/claude-haiku-5.5

Model `anthropic/claude-haiku-5.5` (OpenRouter) · prompt `gold-v1` · 1117 znaků · deterministický gate: **PASS**

#### Co se stalo
Jako černý jsi prohrál. Už v zahájení jsi po 3... Nc6 místo cxd4 ztratil část šancí (55 % → 35 %). Rozhodla ale koncovka, kde jsi měl podle grafu 75 % a pak jsi pěšcovými tahy šance rychle ztratil. Z jedné partie nelze potvrdit návyk, ale možné vzorce jsou automatické braní a tunelové vidění.

#### Klíčový moment
Po 29... e4 klesla šance z 75 % na 50 %, správně bylo 29... c4. Hned v dalším tahu 30... f5 byla hrubá chyba (50 % → 15 %), a znovu byl lepší 30... c4. Motorová větev ukazuje hypotetické pokračování 30... c4 31. Kg1 31... Qe6 32. Rxc4 32... Qxc4, nejde o skutečný průběh. Proč e4 a f5 selhaly, ve faktech není, proto to nebudu dovozovat.

#### Co se povedlo
Střední hra byla tvoje nejpevnější fáze: 15 tahů a jen 4 chyby. Ukázal jsi, že u pozice bez rychlé taktiky dokážeš držet kontrolu.

#### Do další hry
Když v koncovce zvažuješ pěšcový tah, tak před zahráním zkontroluj, zda tah c4 není lepší volba než to, co máš na mysli.

Cvičení (10 minut): Z pozice před 29... e4 si v analýze zapiš obě varianty, 29... e4 a 29... c4, a porovnej, která drží výhodu. Správnost ověř na motorové analýze.

---

## gold-15

`LHpgHgl7` · hráč za **bílý** · split test · depth 14

> **Ověřená fakta (fact pack, vstup pro LLM):**
>
> Výsledek: 1/2-1/2. Hráč hraje za: bílý. Výsledek pro hráče: REMÍZA (partie skončila remízou). Zahájení: Vienna Game: Max Lange Defense. Tempo: 300+3.
> Průměrná ztráta na tah: 56.6 (míra ztrát, ne známka).
> Profil fází: zahájení (ACPL 14.4, tahů 10, chyb 1); střední hra (ACPL 54.1, tahů 15, chyb 2); koncovka (ACPL 63.5, tahů 66, chyb 16).
> Tvoje tahy: celkem 91, nejlepších 55, dobrých 17, nepřesností 11, chyb 2, hrubých chyb 6.
> Flagované tahy celkem: 19.
> Zlomové tahy hráče (seřazeno podle dopadu na šanci na výhru):
> - 75. Rf4, šance na výhru 95 % → 50 %, koncovka, hrubá chyba, správně bylo Ra5. Pokračování nejlepšího tahu: 75. Kd3 75... a3 76. Ra5 76... Kb2 77. Kc4
> - 80. Kc2, šance na výhru 50 % → 0 %, koncovka, hrubá chyba, správně bylo Rf7
> - 88. Kf2, šance na výhru 50 % → 5 %, koncovka, hrubá chyba, správně bylo Kd3
> - Rozhodující tah: 31. Rf3, z vyrovnané do horší, správně bylo Rfd4
> - Rozhodující tah: 90. Kf2, z vyrovnané do horší, správně bylo Kd3
> Chyby celkem: 6× hrubá chyba, 2× chyba, 11× nepřesnost.
> Chyby podle fází: zahájení 1, střední hra 2, koncovka 16.
> Nejvíc chyb ve fázi: koncovka (16).
> Možné vzorce (hypotézy, ne potvrzené návyky): automatické braní; tunelové vidění.
> Patterny jsou hypotézy z jedné partie: 9 z 19 flagovaných tahů mělo pojmenovaný vzorec.
> Nejpevnější fáze: zahájení.

### base-v2 · OpenCode Go / glm-5.3-flash (produkční prompt)

Model `glm-5.3-flash` (OpenCode Go) · prompt `base-v2` · 1276 znaků · deterministický gate: **PASS**

- LLM recenze, baseline (subq-savant-1.4-free): critical_error: **ANO (invented_or_misattributed_move)** · průměr 6 os: 3.00
- LLM recenze, deepseek-v4.1-flash: critical_error: **ANO (invented_or_misattributed_move, unsupported_phase_or_cause, false_certainty_or_engine_worship)** · průměr 6 os: 3.00

#### Co se stalo
Remíza, ale body unikly v koncovce: 16 z 19 chyb spadlo právě tam, zatímco zahájení (ACPL 14.4) bylo tvou nejsilnější fází. Partie se dlouho držela vyrovnaná, pak rozhodovala přesnost v jednoduché věžové koncovce.

#### Klíčový moment
75. Rf4 byla hrubá chyba – šance na výhru klesla z 95 % na 50 %. Správně bylo Ra5; motorová varianta ukazuje, jak to mělo jít: 75. Kd3 75... a3 76. Ra5 76... Kb2 77. Kc4. Přehlédl jsi, že věž musí zůstat aktivní na pěšáckém letadle, ne pasivně číhat. Navázaly na to 80. Kc2 (50 % → 0 %) a 88. Kf2 (50 % → 5 %), v obou případech správně jiný králový tah (Rf7, resp. Kd3). Vzor: král a věž se hýbaly automaticky, bez kontroly, co pěšák soupeře dělá.

#### Co se povedlo
Zahájení ve Vienna Game: Max Lange Defense jsi zahrál pevně – jedna chyba z 10 tahů a ACPL 14.4 znamená, že jsi měl připravený plán a neztrácel čas hned na začátku. Do koncovky jsi došel s vyrovnanou pozicí.

#### Do další hry
Když v koncovce táhneš králem nebo věží, tak se nejdřív zeptej: „co mi tahne pěšák a kam smí dojít?“ – to by 75. Rf4 i 80. Kc2 zachránilo.

Cvičení (10 minut): vezmi pozici před 75. Rf4, pusť motorovou variantu 75. Kd3 75... a3 76. Ra5 76... Kb2 77. Kc4 a přehraj ji třikrát, aby ses naučil, že věž hlídá pěšáka zepředu (Ra5), ne z boku.

---

### gold-v1 · OpenCode Go / glm-5.3-flash (experiment)

Model `glm-5.3-flash` (OpenCode Go) · prompt `gold-v1` · 1336 znaků · deterministický gate: **PASS**

- LLM recenze, baseline (subq-savant-1.4-free): critical_error: **ANO (invented_or_misattributed_move, unsupported_phase_or_cause)** · průměr 6 os: 2.67
- LLM recenze, deepseek-v4.1-flash: critical_error: **ANO (invented_or_misattributed_move, false_certainty_or_engine_worship)** · průměr 6 os: 2.50

#### Co se stalo
Remíza, ale partii jsi měl ve svých rukou. Zahájení (Max Lange ve vídeňské hře) bylo tvé nejsilnější místo – ACPL 14.4 na 10 tazích. Problém přišel pozdě: 16 chyb v koncovce z celkových 19 flagovaných tahů. Koncovka s věžem a pěšcem jsi hrál pod výrazně nižší přesností (ACPL 63.5) než zbytek partie.

#### Klíčový moment
Nejdražší tah byl 75. Rf4 – klesla šance na výhru z 95 % na 50 %, správně bylo Ra5. Motorová varianta ukazuje, co jsi přehlédl: 75. Ra5 75... a3 76. Ra5 drží věž aktivní a král jde přes 76... Kb2 na 77. Kc4. Těsně poté 80. Kc2 (správně Rf7) poslalo zbylou šanci na 0 %. Vzor je jasný: pasivní postavení věže a krále místo aktivních tahů.

#### Co se povedlo
Zahájení jsi zahrál velmi pevně – jediná nepřesnost v 10 tazích a přechod do střední hry s vyrovnanou pozicí. Také 31. Rf3 bylo jen rozhodnutím „z vyrovnané do horší“, ne katastrofou; správně bylo Rfd4, takže jsi byl blízko správného plánu.

#### Do další hry
Když v koncovce máš věž a soupeřův pěšec běží, tak si u každého tahu polož otázku: „Držím můj pěšec a je moje věž na nejaktivnějším poli?“ – u 75. Rf4 by tě to zavedlo k Ra5.

Cvičení (10 minut): Otevři pozici před 75. tahem, zahráš 75. Ra5 a projdi motorovou větev 75... a3 76. Ra5 76... Kb2 77. Kc4. Pak najdi sám, proč 75. Rf4 věž ztrácí aktivitu – ověříš si to okamžitě tahem motoru.

---

### gold-v1 · OpenRouter / openai/gpt-6-luna (výchozí model)

Model `openai/gpt-6-luna` (OpenRouter) · prompt `gold-v1` · 844 znaků · deterministický gate: **PASS**

- LLM recenze, deepseek-v4.1-flash (vs gold-v2): critical_error: **ne** · průměr 6 os: 4.50

#### Co se stalo
Partie skončila remízou. Nejvíc chyb přišlo v koncovce: 16; další 2 byly ve střední hře a 1 v zahájení.

#### Klíčový moment
Po 75. Rf4 klesla šance na výhru z 95 % na 50 %; správně bylo Ra5. Fakta neuvádějí, co přesně jsi přehlédl. Pokračování nejlepšího tahu — hypotetická větev, ne průběh partie — zní: 75. Kd3 75... a3 76. Ra5 76... Kb2 77. Kc4. Také 80. Kc2 znamenalo zlom z 50 % na 0 %; správně bylo Rf7.

#### Co se povedlo
Zahájení bylo tvoje nejpevnější fáze: mělo nejnižší ACPL (14.4) a jen 1 chybu. Konkrétní zahajovací tahy k pochvale podklady neuvádějí.

#### Do další hry
Když v koncovce vybíráš tah věží nebo králem, tak se zeptej: který kandidát zachová nejlepší pokračování? Cvičení (10 minut): v přehrané partii zastav před uvedenými koncovými rozhodnutími, zapiš svůj tah a hned ho ověř proti řešením Ra5, Rf7 a Kd3.

---

### gold-v2 · OpenRouter / openai/gpt-6-luna

Model `openai/gpt-6-luna` (OpenRouter) · prompt `gold-v2` · 694 znaků · deterministický gate: **PASS**

- LLM recenze, deepseek-v4.1-flash (vs gold-v1): critical_error: **ne** · průměr 6 os: 4.50

#### Co se stalo
Partie skončila remízou. Nejvíc chyb vzniklo v koncovce.

#### Klíčový moment
U 75. Rf4 klesla šance na výhru z 95 % na 50 %; správně bylo Ra5. Mechanismus ve faktech není, takže nelze určit, co konkrétně jsi přehlédl; pokračování nejlepšího tahu je hypotetické: 75. Kd3 75... a3 76. Ra5 76... Kb2 77. Kc4.

#### Co se povedlo
Zahájení bylo nejpevnější fází. Fakta ale neuvádějí konkrétní tah z této fáze, který bych mohl vyzdvihnout.

#### Do další hry
Když v koncovce vybíráš tah věží, tak se zeptej: „Nabízí pokračování nejlepšího tahu přesun krále a následné Ra5?“  
Cvičení (10 minut): bez motoru přehraj uvedené pokračování nejlepšího tahu a ověř, že pořadí tahů odpovídá faktům.

---

### gold-v3 · OpenRouter / openai/gpt-6-luna (facts v0.2)

Model `openai/gpt-6-luna` (OpenRouter) · prompt `gold-v3` · 788 znaků · deterministický gate: **PASS**

- LLM recenze, deepseek-v4.1-flash (vs gold-v2/facts02): critical_error: **ne** · průměr 6 os: 4.67

#### Co se stalo
Partie skončila remízou. Chyby se soustředily v koncovce: 16, oproti 2 ve střední hře a 1 v zahájení.

#### Klíčový moment
V koncovce 75. Rf4 snížil šanci na výhru z 95 % na 50 %; správně bylo Ra5. Poté 80. Kc2 změnil šanci z 50 % na 0 %; správně bylo Rf7. Fakta neuvádějí konkrétní motiv ani co jsi přehlédl, takže příčinu těchto voleb nelze určit.

#### Co se povedlo
Zahrál jsi 55 nejlepších a 17 dobrých tahů z celkových 91. To jsou konkrétní povedené části tvé hry, i když pozdější chyby v koncovce ovlivnily výsledek.

#### Do další hry
Když v koncovce volíš tah věží nebo králem, tak se zeptej: „Který kandidátní tah odpovídá správnému pokračování?“
Cvičení (10 minut): Přehraj obě uvedené koncovkové pozice, vyber tah bez nápovědy a hned ověř, zda jím bylo Ra5, nebo Rf7.

---

### gold-v1 · OpenRouter / anthropic/claude-haiku-5.5

Model `anthropic/claude-haiku-5.5` (OpenRouter) · prompt `gold-v1` · 1216 znaků · deterministický gate: **PASS**

#### Co se stalo
Partie skončila remízou. Hrál jsi za bílé ve Vídeňské hře (Max Lange Defense). Zahájení bylo čisté (1 chyba, ACPL 14.4), ale 16 z 19 chyb přišlo v koncovce (ACPL 63.5). Průměrná ztráta na tah je 56.6 a je to míra ztrát, ne známka.

#### Klíčový moment
Po 75. Rf4 klesla šance na výhru z 95 % na 50 %, správně bylo Ra5. Motorová větev z pozice před tímto tahem ukazuje 75. Kd3 a3 76. Ra5 Kb2 77. Kc4. Jde o hypotetickou linii, ne o průběh partie. Ve faktech není uveden konkrétní motiv tahu 75. Rf4, takže nemohu přesně říct, co jsi přehlédl. Jako hypotézu lze uvažovat tunelové vidění. Ve stejné fázi přišly i 80. Kc2 (50 % → 0 %, správně Rf7) a 88. Kf2 (50 % → 5 %, správně Kd3).

#### Co se povedlo
Zahájení jsi zahrál s jedinou chybou, a proto je to nejpevnější fáze partie. Partii jsi také dovedl k remíze, i když jsi byl ve složité koncovce.

#### Do další hry
Když ve vyrovnané koncovce chceš táhnout věží nebo králem, tak porovnej aspoň dva kandidáty, například Ra5 a Rf4, a zeptej se: „Který z nich drží aktivitu?“ Automatické braní je zatím jen hypotéza z jedné partie.
Cvičení (10 minut): Vrať se k pozici před 75. tahem, najdi 75. Ra5 a porovnej ho s 75. Rf4. Pak ověř své hodnocení proti motoru.

---

## gold-16

`u7Pv3xOR` · hráč za **bílý** · split test · depth 14

> **Ověřená fakta (fact pack, vstup pro LLM):**
>
> Výsledek: 1-0. Hráč hraje za: bílý. Výsledek pro hráče: VÝHRA (bílý partii vyhrál). Zahájení: Philidor Defense: Nimzowitsch Variation. Tempo: 180+2.
> Průměrná ztráta na tah: 1.8 (míra ztrát, ne známka).
> Profil fází: zahájení (ACPL 1.7, tahů 10, chyb 0); střední hra (ACPL 2.1, tahů 15, chyb 0); koncovka (ACPL 0.3, tahů 3, chyb 0).
> Fáze bez zaznamenané chyby: zahájení, střední hra, koncovka.
> Tvoje tahy: celkem 28, nejlepších 27, dobrých 1.
> Nejpevnější fáze: koncovka.

### base-v2 · OpenCode Go / glm-5.3-flash (produkční prompt)

Model `glm-5.3-flash` (OpenCode Go) · prompt `base-v2` · 1335 znaků · deterministický gate: **PASS**

- LLM recenze, baseline (subq-savant-1.4-free): critical_error: **ANO (unsupported_phase_or_cause)** · průměr 6 os: 3.83
- LLM recenze, deepseek-v4.1-flash: critical_error: **ANO (unsupported_phase_or_cause, false_certainty_or_engine_worship)** · průměr 6 os: 3.00

#### Co se stalo
Vyhrál jsi, a to s ACPL 1.8 – to je partie na hraně technické bezchybnosti. V zahájení (Philidor, Nimzowitschova varianta) jsi neměl žádnou ztrátu, ve střední hře ACPL 2.1 také bez chyby a koncovka byla tvá nejsilnější fáze s ACPL 0.3.

#### Klíčový moment
Ve faktech není označen žádný konkrétní klíčový tah, takže ti ho vymýšlet nebudu. Podle rozložení chyb (nula chyb ve všech fázích) nebyl žádný moment, kde by se partie mohla zlomit proti tobě – vítězství vzniklo spíš trvalým tlakem bez zásadních chyb z obou stran než jedním rozhodujícím úderem.

#### Co se povedlo
Nejhodnotnější je tvoje koncovka: ACPL 0.3 na třech tahových rozdílech znamená, že jsi v přeměně výhody nepustil nic. To je dovednost, kterou mnoho hráčů v tomto pásmu nemá – výhodu obvykle ztrácejí právě v poslední fázi. Střední hra s 15 tahy bez chyby ukazuje, že jsi udržel pozornost i v nejsložitější části partie.

#### Do další hry
Když vyhraješ materiál nebo pozici, tak si po každém tahu zopakuj otázku „co mi soupeř odpoví nejtěžším tahem?“ – tvá koncovka ukazuje, že tento filtr ti už funguje, jen ho aplikuj i dřív, ve střední hře.

Cvičení (10 minut): vezmi si tuhle partii a najdi tah, po kterém soupeř poprvé ztratil rovnováhu; přehraj od něj pozici dopředu a zapiš, jaký plán tě dovedl k výhře, abys ho měl příště k dispozici jako vzorec.

---

### gold-v1 · OpenCode Go / glm-5.3-flash (experiment)

Model `glm-5.3-flash` (OpenCode Go) · prompt `gold-v1` · 1277 znaků · deterministický gate: **PASS**

- LLM recenze, baseline (subq-savant-1.4-free): critical_error: **ANO (unsupported_phase_or_cause)** · průměr 6 os: 3.50
- LLM recenze, deepseek-v4.1-flash: critical_error: **ANO (unsupported_phase_or_cause)** · průměr 6 os: 3.00

#### Co se stalo
Vyhrál jsi s bílými v Philidorově obraně, varianta Nimzowitsch, tempo 180+2. Průměrná ztráta na tah 1.8 znamená, že soupeři jsi po celou partii nedovolil žádnou výraznější odchylku. Ve faktech není zaznamenaný žádný konkrétní tah ani chybový moment, takže rozbor držím na úrovni fází.

#### Klíčový moment
Konkrétní rozhodovací tah nejsou ve faktech uvedené, takže nemůžu pojmenovat jeden zlom. Rozložení chyb ale říká jasnou větu: nula chyb ve všech třech fázích. To je vzácný profil – partie se nerozhodla tvou chybou, ale soupeřovým poklesem, který jsi udržel pozici pod kontrolou.

#### Co se povedlo
Zahájení (ACPL 1.7) i střední hra (ACPL 2.1) byly čisté, což ukazuje, že jsi v teoretické variantě neplaval a ve složitosti se neztratil. Nejpevnější fáze byla koncovka s ACPL 0.3 – přeměnu výhody jsi zvládl bez zaváhání, což je přesně fáze, kde se partie na 180+2 často vrací.

#### Do další hry
Když vstoupíš do koncovky s výhodou, tak si u každého tahu ověř, zda figury drží spojení a král postupuje – tentokrát ti to vyšlo na jedničku. Cvičení (10 minut): vezmi tuto partii, přehraj koncovku znovu od okamžiku, kdy se dostala do fáze s 3 tahy, a u každého tahu si nahlas řekni, co tah mění na desce – ověříš si, že jsi rozhodnutí viděl vědomě, ne jen správně.

---

### gold-v1 · OpenRouter / openai/gpt-6-luna (výchozí model)

Model `openai/gpt-6-luna` (OpenRouter) · prompt `gold-v1` · 683 znaků · deterministický gate: **PASS**

- LLM recenze, deepseek-v4.1-flash (vs gold-v2): critical_error: **ne** · průměr 6 os: 4.83

#### Co se stalo
Partii jsi vyhrál bílými v Philidorově obraně: Nimzowitschově variantě. Profil uvádí zahájení s ACPL 1.7 a střední hru s ACPL 2.1; v obou fázích jsou uvedeny 0 chyb.

#### Klíčový moment
V dodaných faktech nejsou tahy ani motiv, takže nelze určit konkrétní klíčový moment nebo vysvětlit přehlédnutí.

#### Co se povedlo
Nejpevnější fází byla koncovka: ACPL 0.3 během 3 tahů. To ukazuje na nejpřesnější úsek partie podle uvedeného profilu.

#### Do další hry
Když přejdeš do koncovky, tak si před tahem polož otázku: „Jaká je soupeřova nejpřímější odpověď a co po ní zůstane?“ Cvičení (10 minut): řeš koncovkové pozice a po každém tahu ověř svůj nápad podle uvedeného řešení.

---

### gold-v2 · OpenRouter / openai/gpt-6-luna

Model `openai/gpt-6-luna` (OpenRouter) · prompt `gold-v2` · 838 znaků · deterministický gate: **PASS**

- LLM recenze, deepseek-v4.1-flash (vs gold-v1): critical_error: **ne** · průměr 6 os: 4.67

#### Co se stalo
Vyhrál jsi bílými v zahájení Philidor Defense: Nimzowitsch Variation. Samotný výsledek ale neukazuje, které rozhodnutí partii rozhodlo.

#### Klíčový moment
Ve faktech nejsou tahy ani pozice, takže nelze určit konkrétní moment, tah ani přehlédnutý motiv. Nemohu proto bezpečně uvést dva tahy z partie ani vysvětlit mechanismus zlomového okamžiku.

#### Co se povedlo
Profil uvádí 0 chyb v zahájení, 0 ve střední hře a 0 v koncovce. Bez tahového zápisu ale nelze ukázat konkrétní rozhodnutí, které k tomu přispělo.

#### Do další hry
Když přijde tah, u kterého váháš, tak si polož otázku: jakou soupeřovu odpověď musím prověřit? Cvičení (10 minut): přehraj si partii z vlastní notace, u každého tahu najdi jednu legální odpověď soupeře a ověř ji na šachovnici; bez notace ani tahů z faktů nelze cvičení navázat na konkrétní motiv.

---

### gold-v3 · OpenRouter / openai/gpt-6-luna (facts v0.2)

Model `openai/gpt-6-luna` (OpenRouter) · prompt `gold-v3` · 718 znaků · deterministický gate: **PASS**

- LLM recenze, deepseek-v4.1-flash (vs gold-v2/facts02): critical_error: **ne** · průměr 6 os: 4.33

#### Co se stalo
Partii jsi vyhrál bílými v Philidor Defense: Nimzowitsch Variation. Dodaná fakta neobsahují zápis tahů, takže nemohu popsat konkrétní průběh.

#### Klíčový moment
Profil neuvádí chyby v žádné fázi a žádný zlomový tah není v podkladech označený. Bez zápisu tahů nelze určit konkrétní rozhodovací moment ani citovat tahy.

#### Co se povedlo
V zahájení, střední hře i koncovce máš zaznamenaných 0 chyb. Z celkem 28 tahů bylo 27 nejlepších a 1 dobrý; konkrétní tahy ale z dostupných faktů určit nejde.

#### Do další hry
Když po partii kontroluješ vlastní průběh, tak porovnej počet chyb v každé fázi s profilem. Cvičení (10 minut): projdi zahájení, střední hru a koncovku a ověř, že profil u každé uvádí 0 chyb.

---

### gold-v1 · OpenRouter / anthropic/claude-haiku-5.5

Model `anthropic/claude-haiku-5.5` (OpenRouter) · prompt `gold-v1` · 1000 znaků · deterministický gate: **PASS**

#### Co se stalo
Hrál jsi za bílé a partii jsi vyhrál. Zahájení bylo Philidor Defense: Nimzowitsch Variation v tempu 180+2. Průměrná ztráta na tah byla 1.8, což je míra ztrát, ne známka.

#### Klíčový moment
Podklady neobsahují konkrétní tahy ani označené chyby, takže nemohu ukázat přesný zlomový tah. Ve všech třech fázích je počet chyb 0. Nejvyšší průměrná ztráta je ve střední hře (ACPL 2.1 na 15 tahů), a tam se partie pravděpodobně rozhodovala, ale to je hypotéza z jednoho výsledku.

#### Co se povedlo
V zahájení (ACPL 1.7 na 10 tahů) a v koncovce (ACPL 0.3 na 3 tahy) jsi nezahrál žádnou označenou chybu. Koncovka je tvoje nejpevnější fáze, protože ztráta je v ní nejnižší.

#### Do další hry
Když v střední hře zvažuješ tah, tak před jeho zahráním zkontroluj, jakou nejbližší hrozbu nabízí soupeř. Kontrolní otázka: „Co hraje soupeř hned po mém tahu?“
Cvičení (10 minut): Vezmi si tuto partii, u tahů střední hry si ke každému zapiš jednu větu o soupeřově nejbližší hrozbě a poté ji ověř v analýze.

---
