# LLM narativní coaching — kánon, postmortem a výzkumný deep-dive

**Datum:** 2026-12-21 | **Status:** AKTIVNÍ (canon pro LLM narrativní coaching) | **Autor:** LLM agent (opencode), auditní session 2026-12-21
**Rozsah:** single-game LLM narativ v extension/bridge; nemění compact 2.9 / detailed 1.2 schémata. Pro runtime kontrakt je stále kanon `docs/COMPACT_JSON_FOR_LLM.md`, pro stav projektu `docs/SESSION_HANDOFF_2026-12-21.md`. Zdrojový audit na HEAD `0cea379` a provenanční matice jsou v datovaném ledgeru v `_ARCHIVE/`.

---

## 1. Executive summary

LLM narativ je **funkční řetězec s částečnou deterministickou validací**, nikoli důkaz sémantické pravdivosti. Extension si přes lokální bridge vyžádá narativ, bridge spustí `scripts/coach.py` nad cache a ten sestaví fact pack v2. Od 2026-12-22 je výchozí provider **OpenRouter** s modelem `openai/gpt-6-luna` při `OPENROUTER_API_KEY` (jinak OpenCode Go při `OPENCODE_API_KEY`, bez klíče deterministický report); výstup kontrolují formátové, tahové/číselné a výsledekové guardy, které však nezavírají časovou atribuci PV, kauzalitu ani všechna tvrzení.

Historická provozní evidence (2026-12-20/21; není znovu změřena v auditu HEAD `0cea379`):

- OpenCode Go endpoint `https://opencode.ai/inference/go/openai/v1/chat/completions` funguje s `OPENCODE_API_KEY`; autentizace, `usage.opencode.billing_source=go` a allowance jsou logované.
- Výchozí model je `glm-5.3-flash` (13,8–18,5 s v reálných bězích, validní výstup); `deepseek-v4.1-flash` je dostupný, ale v 2/3 běhů spálil celý `max_tokens` na reasoning (72–74 s, prázdný obsah) a je jen opt-in.
- Fact pack v2 je bez zakázaného `cp`, obsahuje explicitní **`Výsledek pro hráče`**, profil fází, `Chyby podle fází`, české pattern hypotézy (B/C/T/U), celkový počet flagovaných tahů a volitelné PV pokračování (`NARRATIVE_FACT_VARIANT=rich`).
- Kontrola výsledku `validate_outcome_claim()` odhalila a zablokovala inverzi výsledku na partii `FtWMkUWV` (`0-1` za černého = výhra); vadná uložená narace byla v `data/analytics.db` nahrazena opravenou (1 290 znaků, 18,5 s, `provider=OpenCode Go`, `model=glm-5.3-flash`).
- Aktuální statické/unit gates na HEAD `0cea379` (2026-12-21): pytest **679 passed / 18 deselected**, Ruff PASS a `verify_docs_trimming.py` PASS; mypy **FAIL**, jedna chyba v `narrative_v2.py:354` (`str | None` přiřazeno do `str`). Nebyl spuštěn živý browser, LLM provider ani 18 real-engine testů.

Co ještě není vyřešené (otevřené, viz §7): plná provenience `best_pv_before_move` vs `played_pv_after_move` a replay PV větve, chybějící analýza soupeřových tahů, omezená sémantická validace, latence/retry budget a lidské hodnocení `rich` varianty. **N1 cache identita je hotová (bridge 0.4.1):** `narratives` ukládá contract/prompt/fact-pack variant+hash/validator, `analysis_run_id`, `engine_policy`, `depth` a `cache_identity`; legacy nebo nekonzistentní řádky i report fallback bez identity se odmítnou. **N1b opt-in je hotový (bridge 0.4.2, extension 0.4.1):** cache miss bez `generate=1`/`refresh=1` vrací `not_generated` a LLM se nezavolá.

---

## 2. Architektura a tok dat

```
lichess.org (extension report.js)
        |  GET /games/{id}/narrative?color=...
        v
scripts/bridge.py : GET /games/{id}/narrative?color=...&depth=...
        |  1) get_narrative() z tabulky narratives (analytics.db, cache identita N1)
        |  2) find_narrative() z reportu (stejná identita) -> source=cache/report
        |  3) cache miss bez opt-inu: 200 status=not_generated, ŽÁDNÉ volání LLM
        |  4) jen generate=1 / refresh=1 (explicitní akce) -> generate_narrative()
        |       subprocess scripts/coach.py --game-id ... --color ... --mode fast
        |       --format detailed --out ... --quiet   (timeout 28 s < MV3 30 s)
        v
scripts/coach.py : _load_env() ; NARRATIVE_V2=1 (default)
        v
tools/coaching_single_game.py : build_response()
        |  - sestaví flagged moves, phase_stats, patterny (jen tahy hráče)
        |  - services/narrative_v2.py : build_fact_pack_v2(include_pv=env)
        |  - build_prompt_v2(char_limit=1600) -> soft limit 1480
        |  - coaching_base.safe_llm_call() -> services/llm_client.py
        v
OpenRouter https://openrouter.ai/api/v1 (výchozí při OPENROUTER_API_KEY; openai/gpt-6-luna)
  [fallback OpenCode Go https://opencode.ai/inference/go/openai/v1; nebo explicit PINNED_PROVIDER]
        |
        v
validace:
  1) services/narrative_validator.py : validate_narrative_format()
  2) services/narrative_v2.py : validate_specificity() + validate_outcome_claim()
  3) retry jen pro tvrdá porušení, v rámci zbývajícího LLM budgetu
        v
bridge: odmítne tvrdá porušení; soft (too_long / ungrounded_number / generic)
        propustí; uloží řádek s identity (contract/prompt/fact-pack/validator,
        analysis_run_id, engine_policy, depth, cache_identity)
```

Klíčové soubory:

| Vrstva | Soubor | Role |
|---|---|---|
| Provider | `src/lichess_analyzer_mcp/services/llm_client.py` | `PROVIDERS` včetně OpenRouter (výchozí) a OpenCode Go, `_build_headers` (`X-Title`, `x-opencode-session`, `User-Agent`), `reasoning_effort`, `provider_routing`, `_resolve_pinned_provider`, parsování `usage.opencode` a `usage.cost`, ochrana proti úniku CoT (`reasoner` obsah se nikdy nepoužije jako report) |
| Fact pack + validátory | `src/lichess_analyzer_mcp/services/narrative_v2.py` | `build_fact_pack_v2`, `_strip_cp`, `_clean_mechanism`, `_phase_profile`, `_format_pv`, `validate_specificity`, `validate_outcome_claim`, `specificity_score`, `player_outcome` |
| Formát | `src/lichess_analyzer_mcp/services/narrative_validator.py` | `FORMAT_FORBIDDEN` (např. `cp`, `FEN`, `ply`, `[DATA]`, `[IM]`), délka, nadpisy, ukončení |
| Pipeline | `src/lichess_analyzer_mcp/tools/coaching_single_game.py` | `build_response`, sestavení promptu/fact packu, `_has_hard_violations`, `_contract_retry_note`, budget retry, `llm.format_valid` / `llm.format_violations`, `_llm_attempts` včetně `model` |
| Bridge | `scripts/bridge.py` | `generate_narrative`, timeout 28 s, cache DB s identitou, `generate=1`/`refresh=1` opt-in, kontrola tvrdých porušení, fallback `model` z `cascade_log` |
| Config | `.env` (ignored) | `OPENROUTER_API_KEY`, `OPENROUTER_MODEL` (opt-in override), `OPENCODE_API_KEY`, `OPENCODE_GO_MODEL` (opt-in), Cerebras/NVIDIA/Pollinations vyřazeny; `LLM_PROVIDER` (pin; bez něj OpenRouter při klíči, jinak OpenCode Go při klíči, bez klíče deterministický report), `NARRATIVE_FACT_VARIANT=rich` (opt-in) |

Poznámka k autentizaci: OpenRouter volá `https://openrouter.ai/api/v1/chat/completions` s `Authorization: Bearer` a `X-Title: lichess-analyzer-mcp`; routing preferuje OpenAI s `allow_fallbacks: true` a skutečnou cenu vrací `usage.cost` (`reported_cost_usd`, přepisuje odhad `cost_usd`). Go vyžaduje vlastní `User-Agent` (ne generický HTTP klient) a stabilní `x-opencode-session` pro routing/prompt cache; session ID je per-proces stabilní (`ses_` + UUID). Volání s neplatným klíčem vrací 401 `Invalid credential`, bez Go nároku 403; upstream může vrátit i 503 (pozorováno 2026-12-20, po chvíli znovu 200).

---

## 3. Co bylo dosaženo (2026-12-19 až 2026-12-21)

| Krok | Commit / důkaz | Výsledek |
|---|---|---|
| Audit Go API a providerů |měření 2026-12-20 (temp probe) | Ověřen endpoint, hlavičky, cena/allowance; vyřazeni `hy4-flash`, `minimax-m3.1-flash` (0 content, spálený reasoning budget), DeepSeek přeřazen na opt-in |
| Napojení OpenCode Go | `6e044bb` | Nový provider v `PROVIDERS`; auto-výběr při `OPENCODE_API_KEY`; `reasoning_effort=low`; logování `billing_source`/`allowance`; cena v `PROVIDER_PRICING` |
| Fact pack v2 kvalita | `6e044bb` | Odstraněn `cp` konflikt, české barvy/motivy, profil fází, `Chyby podle fází`, celkový počet flagů, oprava falešného `ungrounded_move` u správného tahu s číslem |
| Retry a délka | `6e044bb` + `d36f288` | Soft limit 1480 (hard 1600), retry jen tvrdá porušení, retry budget = zbývající čas z 25 s; bridge propustí soft-only s warningem |
| Kritický bug `FtWMkUWV` | `d36f288` | Explicitní `Výsledek pro hráče`, prompt pravidlo 0, `validate_outcome_claim`, oprava fáze; DB narace nahrazena správnou |
| Patterny a kontext | `d36f288` | České mapování B/C/T/U, `in_check_before`, `pattern_hypotheses`; volitelná PV pokračování (`rich`) |
| Dokumentace a context | tato session | Nový kánon (tento soubor), nový handoff, aktualizovaný docs contract, verify script, `.ai_state.json`, `.session` kontext |

Měřené hodnoty, na které se lze odvolávat (všechny jsou dated evidence pro HEAD `d36f288`, ne univerzální garance):

| Scénář | Provider/model | Čas | Výsledek |
|---|---|---:|---|
| `8YrryOy0` white 1-0, cache, `--mode fast --format detailed` | OpenCode Go / `glm-5.3-flash` | 18,0 s celkem (LLM 18,0 s) | `llm.status=ok`, `format_valid=true`, 1 503 znaků, allowance 0,00038 $ |
| `FtWMkUWV` black 0-1 (bridge `generate_narrative`) | OpenCode Go / `glm-5.3-flash` | 18,5 s | 1 290 znaků, `model=glm-5.3-flash` v DB, správně „Vyhrál jsi s černým“ |
| Varianta A base GLM (3 partie) | OpenCode Go / `glm-5.3-flash` | 13,8–16,9 s | 3/3 validní |
| Varianta B rich GLM (3 partie) | OpenCode Go / `glm-5.3-flash` | 15,9–17,9 s | 3/3 validní; SNR 0,85 vs 0,75 na `Wx4YWqTx`, ale 0,46 vs 0,75 na `8YrryOy0` |
| Varianta C base DeepSeek (3 partie) | OpenCode Go / `deepseek-v4.1-flash` | 14,4 s / 74,5 s / 72,5 s | 1/3 validní; 2× `finish=length`, 0 znaků, 12 tisíc reasoning znaků |
| Historický test run před auditní dokumentací | fast pytest | 10,2 s | 672 passed, 18 deselected (real-engine), ruff clean; nejde o stav HEAD `0cea379` |
| Po P0/P1 opravách (necommitnuto) | všechny gates | 21,9 s pytest | pytest 684 passed / 18 deselected; ruff PASS; mypy PASS (76 souborů); docs gate PASS |

---

## 4. Katalog chyb, omylů a mylných předpokladů

Tato sekce je záměrně nejdelší část dokumentu. Většina defektů nebyla „model je hloupý“, ale **rozpor mezi faktem, promptem, validátorem a časovým/akčním rámcem**, který se ukázal až na reálných hrách nebo zpětné vazbě uživatele. Katalog E01–E16 zahrnuje i procesní omyly (cache, mypy gate, stale kontext).

### 4.1 Přehledová tabulka

| ID | Závažnost | Příznak / důkaz | Kořenová příčina (mylný předpoklad) | Fix | Prevence / test |
|---|---|---|---|---|---|
| E01 | Vysoká | Narativ padal na deterministický fallback / byl slabý i s nakonfigurovanými klíči | `PINNED_PROVIDER = os.environ.get("LLM_PROVIDER", "Pollinations")`; cascade nebyla výchozí, přestože klíče existovaly. Předpoklad „máme cascade → použije se“ | `_resolve_pinned_provider`: explicitní `LLM_PROVIDER` vyhrává; jinak OpenRouter při `OPENROUTER_API_KEY`, pak OpenCode Go při `OPENCODE_API_KEY`, jinak bez pinu (žádný keyless provider; deterministický fallback) | Test auto-výběru; vždy zkontrolovat efektivní default, ne jen existenci kódu |
| E02 | Vysoká | DeepSeek i GLM: `forbidden:cp`; validní text byl zahozen a spuštěn retry | Fact pack přebíral engine boilerplate `(+15 cp)`, `Ztráta 70 cp`; prompt centipawny zakazoval a `FORMAT_FORBIDDEN` obsahoval `cp`. Předpoklad „model cp nevypíše, když mu to zakážeme“ | `_strip_cp` + `_clean_mechanism` mažou cp a redundantní boilerplate z packu; test bez `cp` tokenu | Validovat vstupní fakta proti výstupnímu kontraktu; nesnažit se modelu zakázat data, která mu posíláme |
| E03 | Střední | `ungrounded_move:19... Bxc5` i když pack říkal `správně bylo Bxc5` pro `19... Qd5` | Validátor chtěl doslovný plný ref v packu; model správně doplnil číslo půltahu. Předpoklad „každý správný přepis musí být doslova v packu“ | `_pack_best_refs` mapuje label řádku + `správně bylo SAN` na plný ref; `specificity_score` ho počítá jako anchor | Validátor musí přijímat rozumné paraphrase; testy z reálných výstupů |
| E04 | Vysoká | Bridge běh 29–32 s místo <28 s; retry po 1. callu (18 s) neměl čas | `retry timeout = llm_timeout/2` neodečítal už spotřebovaný čas; budget byl per-call, ne kumulativní; každá drobnost spouštěla retry | `retry_budget = llm_timeout - elapsed`; retry jen tvrdá porušení; soft-only vrací 1. odpověď hned | Deadline je end-to-end (extension 30 s → bridge 28 s → coach 25 s LLM); test budgetu |
| E05 | Střední | 1 603 znaků > 1 600 → zbytečný retry; později 1 734 znaků uloženo | Prompt žádal přesně 1 600 bez rezervy (model nepočítá znaky); bridge ignoroval `format_valid=false`; po selhání retry zůstal první text | Soft limit 1480 (`char_limit - 120`), hard 1600; bridge kontroluje tvrdá porušení; retry note nese skutečnou/cílovou délku | Margin v promptu + vynucení na hranici (bridge), ne jen příznak ve JSONu |
| E06 | Kritická | `FtWMkUWV` 0-1, černý vyhrál; narace „Prohráls jako černý“; 1 734 znaků; „všechny chyby v zahájení“ místo 2+1 | Fact pack měl jen `Výsledek: 0-1. Hráč hraje za: černý.` → model obrátil výsledek; chyběl outcome guard; phase distribuce byla jen „nejvíc chyb“; bridge uložil i `format_valid=false` | Explicitní `Výsledek pro hráče: VÝHRA (černý partii vyhrál)`, prompt pravidlo 0, `validate_outcome_claim`, `Chyby podle fází` + prompt pravidlo 4, bridge tvrdé odmítnutí; DB refresh | Regresní test přímo na větě z incidentu; každý kritický invariant musí mít deterministický guard, ne jen prompt |
| E07 | Vysoká | DeepSeek 13–33 s, v `coach.py` 2× timeout 25 s; později 2/3 variant 72–74 s prázdný obsah; jeden HTTP 503 | Volba modelu podle ceny/jména místo distribuce latence v produkčním budgetu; reasoning modely žerou `max_tokens`; `reasoning_effort=low` není záruka; upstream 503 je přechodný | Výchozí `glm-5.3-flash` (13,8–18,5 s, ~15 reasoning tokenů); DeepSeek opt-in; logování `opencode` allowance; `finish_reason` kontrola | Vybírat model podle p50/p95 v produkčním promptu a budgetu, ne podle jednoho úspěchu; fallback/503 retry řešit zvlášť |
| E08 | Střední | `hy4-flash` 40,8 s / `minimax-m3.1-flash` 24,8 s: HTTP 200, 0 znaků, `finish=length`, 11,5–15,5 tis. reasoning znaků | Default reasoning budget sežral celý výstup; HTTP 200 vypadá jako úspěch; model se nevešel do 28 s | Vyřazeni z výchozí kaskády; zůstávají kandidáti jen po testu effort/budget; prázdný obsah = validace `empty` | Kontrolovat `content` + `finish_reason` + reasoning tokeny, ne jen HTTP status |
| E09 | Nízká/Střední | V DB `narratives.model` prázdné, `provider` jen OpenCode Go | `_llm_attempts` neobsahoval `model`; bridge hledal model jen v `attempts`, i když `cascade_log` ho měl | `_llm_attempts` doplňuje `model`; bridge fallback z `cascade_log` | Provenance testovat end-to-end v DB řádku, ne jen v odpovědi API |
| E10 | Střední | Mix angličtiny v packu (`Hráč: black`, `Motiv: capture`), boilerplate „Hráno X; motor preferuje Y“; dočasně rozjetý promptní příklad „správně bylo 23. Qd2“ vs pack bez čísla | Fact pack je produktová plocha, ale přebíral surové engine/pattern stringy; prompt a pack se upravovaly odděleně | České mapování barev/motivů/patternů (B/C/T/U), sanitizace boilerplate, testy konzistence pack↔validátor | Každou změnu promptu testovat proti skutečnému packu; neznámé anglické pattern názvy raději vynechat |
| E11 | Vysoká (latentní) | Retry mohl být vybrán, i když měl více factual chyb, protože se validoval jen formát | Větvení `retry_violations = validate_narrative_format(...)` nevolalo `validate_specificity` ani outcome guard; porovnávalo počet formátových chyb proti původnímu seznamu | Retry validuje formát + specificitu + outcome; stejné kontroly jako první pokus | Retry musí projít stejným acceptance kritériem jako první odpověď |
| E12 | Vysoká (oper.) | Po opravě kódu by uživatel stále viděl starou chybnou naraci `FtWMkUWV` | `narratives` v DB je cache bez verze promptu/fact packu/validátoru; bridge vrací cached řádek bez revalidace; oprava kódu cache neinvaliduje | Dnes manuální refresh řádku (`delete` + `generate_narrative`), záloha staré narace v tempu; systémové řešení je v §7 | Cache klíčovat/verzovat (`prompt_version`, `fact_pack_variant`, hash); při deployi invalidovat nebo revalidovat při čtení |
| E13 | Střední | Fact pack má „Soupeřovy chyby, které hráč nevyužil“, ale v produkci je vždy prázdné | `analysis.moves` obsahuje jen tahy hráče (perspektiva), `opponent_moves` v `build_fact_pack_v2` je jen volitelný parametr, který `coaching_single_game` nepředává; „podpora v kódu“ ≠ data v pipeline | Zatím jen dokumentováno jako známé omezení (nepředstírat, že soupeř chyboval); budoucí rozšíření analyzátoru je v §7 | Testovat skutečný payload, ne jen existenci parametru; odlišit „nepřítomné“ od „nula“ |
| E14 | Střední (rozhodovací) | Varianta `rich` s PV vypadá konkrétněji, ale SNR na `8YrryOy0` kleslo 0,75 → 0,46 a text je delší; místy model popisuje variantu, ne hru | Předpoklad „více faktů = lepší coaching“; PV zvyšuje počet kotev a může svádět k engine worship; SNR je jen orientační | `rich` je opt-in (`NARRATIVE_FACT_VARIANT=rich`), výchozí zůstává `base`; rozhodnutí až po lidském hodnocení | A/B s pevným rubrikou a více hrami; sledovat jak grounded přesnost, tak čitelnost a délku |
| E15 | Střední (proces) | Kontextové artefakty byly stale: `.ai_state.json` (HEAD `fa23898`, pytest 571, odkazy na staré kontrakty), `SESSION_HANDOFF` z 17. 11. bez narrative update, docs budget 249 976/250 000 B; lokální ignored `index_lichess-analyzer-mcp.md` (2026-11-08) je stale a obsahuje starý API klíč | „Dokumentace se udržuje sama“ / historické snapshoty se nepřeznačily; trimming budget se naplnil starými artefakty; generovaný index se nedetekuje v `.gitignore` | Tento audit: nový kánon + nový datovaný handoff + banner na starém + aktualizovaný contract/verify/.ai_state; budget navýšen na 320 kB s odůvodněním v CHANGELOG; doporučena rotace klíče a odstranění ignored indexu | Při každém uzavření session ověřit `verify_docs_trimming.py`, `git ls-files`, `.ai_state.json`, `.session`; nikdy nedávat tajné klíče do generovaných indexů |
| E16 | Nízká (proces) | Historická chyba mypy `Need type annotation for "best_pv"` (1 error / 76 souborů) po přidání `rich` varianty | Předpoklad „zelené testy = zelené gates“ | `best_pv: list[Any] = []` (commit `[TYPING]`) odstranilo tuto tehdejší chybu; na HEAD `0cea379` byla jiná chyba na `narrative_v2.py:354`, opravená přejmenováním na `pattern_label` (mypy PASS 76 souborů). | Před tvrzením hotovo pouštět všechny gates: pytest + ruff + mypy + `verify_docs_trimming.py` |

### 4.2 Kritické případové studie

#### A. `FtWMkUWV`: inverze výsledku (0-1 za černého)

- Realita v datech: `color=black`, `result=0-1`, PGN `1. e4 e5 ... 14... Rxe3+ 0-1` (bílý se vzdal, černý vyhrál); flagované tahy: `3... e4` (opening), `7... e3` (opening), `12... Re8` (middlegame); ACPL 22,4; fáze: zahájení 2 chyby, střední hra 1 chyba.
- Co ukázala narace: „Prohráls jako černý ve Falkbeerově protigambitu… tři nepřesnosti, všechny v zahájení… s 40% šancí držel partii při zemi“. Byl to **dvojitý důsledek**: (1) model obrátil `0-1` proti hráči za černého; (2) model ignoroval rozložení chyb podle fází a přisoudil všechny do zahájení, protože pack měl jen „Nejvíc chyb ve fázi: zahájení (2)“ bez explicitního výčtu ostatních fází.
- Řetěz příčin: chyběl explicitní lidský výsledek v packu → chyběl promptní zákaz inverze → chyběl deterministický outcome guard → `format_valid` nebyl v bridge vynucen → retry se do 25 s nevešel → starý špatný text zůstal v DB cache. Jediný bod selhání by nestačil; chyběla **obrana do hloubky**.
- Oprava: explicitní `Výsledek pro hráče: VÝHRA (černý partii vyhrál)`; prompt pravidlo 0 (nikdy neodvozovat z 1-0/0-1); `validate_outcome_claim()` kontroluje sekci „Co se stalo“ a vrací `outcome_mismatch:expected_win`; `Chyby podle fází` obsahuje všechny fáze; prompt pravidlo 4; bridge tvrdá porušení odmítne. Regresní test používá přímo větu „Prohráls jako černý…“ proti `result=0-1, color=black`.
- Ověřeno: `refresh_narrative_bridge.py` (dočasný skript) přes `bridge.generate_narrative` → 18,5 s, 1 290 znaků, „Vyhrál jsi s černým…“, `provider=OpenCode Go`, `model=glm-5.3-flash`; DB řádek `FtWMkUWV/black` přepsán. Stará narace zálohována mimo repo.

#### B. Kontradikce `cp` a falešně nepodložený správný tah

- DeepSeek i GLM vracely `forbidden:cp` a `ungrounded_move:19... Bxc5`, přestože obsahově odpovídaly faktům. Nebyla to chyba modelu: fact pack obsahoval `+15 cp` / `Ztráta 70 cp` a systémový prompt + validátor `cp` zakazovaly; fact pack měl `správně bylo Bxc5` bez čísla tahu, model správně napsal `19... Bxc5` (tah 19... je černého, stejný půltah jako `19... Qd5`).
- Oprava: sanitizace packu (`_strip_cp`, `_clean_mechanism`) + `_pack_best_refs` umožňuje `label + správně bylo SAN` jako groundovaný ref (a `specificity_score` ho počítá jako anchor), aniž by zvýšil minimální počet refů pro krátké hry (test `test_one_ref_pack_does_not_force_a_second_move` při pokusu s plným labelem v packu selhal — to byl užitečný regresní signál).
- Ponaučení: **validátor je součást promptu**; když model odměníme za dodržení faktů a pak ho potrestáme, opravujeme validátor, ne model. Vše testovat na skutečných výstupech.

#### C. Latence, retry a rozpočet 25/28/30 s

- Tři různé stropy: extension MV3 fetch ~30 s, bridge subprocess `NARRATIVE_TIMEOUT_S=28 s`, `coach.py --mode fast` LLM budget 25 s. První verze retry počítala `llm_timeout/2` bez odečtu času prvního callu → celkové LLM 29,9 s, bridge by byl zabit. Po fixu zbývající budget retry zkrátí, ale GLM call trvá ~16 s, takže po prvním callu už retry často nemá šanci dokončit.
- Proto jsme oddělili **tvrdá** porušení (empty, missing headings, truncated, forbidden, outcome mismatch, ungrounded move, too few refs, no if-then) od **soft** (too_long, ungrounded_number, generic): soft-only se vrací hned a bridge ho přijme s warningem; tvrdé spustí retry jen v rámci zbytku budgetu. Stray číslo `6` v jednom běhu `FtWMkUWV` tak nezablokovalo jinak dobrý text, ale skutečná inverze výsledku nebo vymyšlený tah ano.
- Ponaučení: deadline je vlastnost celého řetězce; retry je feature jen když se vejde; klasifikace závažnosti porušení je produktové rozhodnutí, ne detail validátoru.

### 4.3 Mylné předpoklady k zapamatování

- „Máme cascade providers → použije se nejlepší.“ → Výchozí `PINNED_PROVIDER` mohl být legacy keyless Pollinations a tiše přeskočit všechny klíče (od 2026-12-22 odstraněn; bez klíče deterministický fallback).
- „Když to zakážeme v promptu, model to nenapíše.“ → Model opíše, co je ve faktech (cp, `0-1`); odstranit ambiguitu z dat, ne ji jen zakazovat.
- „HTTP 200 znamená odpověď.“ → Reasoning model může vrátit prázdný `content` s `finish=length`; kontrolovat `content`, `finish_reason`, reasoning tokeny.
- „Jeden úspěšný běh modelu stačí na výběr.“ → DeepSeek 14 s vs 74 s prázdný; měřit distribuci v produkčním promptu a budgetu.
- „Oprava promptu opraví to, co uživatel vidí.“ → Extension čte cached naraci z DB; bez verze/invalidace se starý text vrací dál.
- „Validátor hlídá pravdu.“ → Hlídá jen to, na co má pravidlo (formát, tokeny, čísla, tahy, outcome); fázovou záměnu nebo jiné sémantické chyby musí chytit fact pack + prompt + lidský/LLM audit.
- „Když funkce přijímá `opponent_moves`, data tam jsou.“ → Pipeline analyzuje jen tahy hráče; soupeřovy chyby jsou zatím nedostupné.
- „Více faktů (PV) = lepší coaching.“ → `rich` je konkrétnější, ale delší a SNR může klesnout; nutné A/B a lidská rubrika.
- „Dokumentace se udrží sama.“ → Kontextové artefakty zestárnou během jednoho dne intenzivní práce; `verify_docs_trimming.py` a `.ai_state.json` je třeba aktualizovat při uzavření session.

---

## 5. Deep-dive: veřejné zdroje a co z nich plyne

Rešerše byla provedena 2026-12-21 nad veřejně dostupnými zdroji (šachové servery a blogy, výzkum NLG/LLM, oficiální promptovací příručky, plain-language guidelines). Odkazy jsou uvedeny u každého zdroje; nejde o citační povinnost v runtime, ale o oporu pro rozhodnutí o promptu, fact packu a validaci.

### 5.1 Didaktika šachu a koučink

- **Dan Heisman — Principles: Improving and Learning** (`https://danheisman.com/improvelearn.html`): „Zlepšíš se, když se naučíš nový pattern/princip nebo když identifikuješ chybu a dokážeš se jí vyhnout – ne tím, že vyhraješ partii.“ Klade důraz na odstraňování konkrétních chyb („Hall of Shame“ notebook), opakování do bezchybnosti a na to, že hráč dělá práci, trenér jen vede cestu. **Implikace:** narativ má končit jedním konkrétním návykem/cvičením navázaným na chybu z této partie, ne obecným motivačním povídáním; vzorec je hypotéza k ověření, ne osobní odsudek.
- **Dan Heisman — Gotta Get that Feedback!** (`https://chess.com/blog/danheisman/gotta-get-that-feedback`): učení složitých dovedností stojí na trojúhelníku **studium – praxe/hra – zpětná vazba**; engine je „menší, ale důležitá forma zpětné vazby“ pro identifikaci kritických chyb; po každé partii si odpověz na otázku „Kdyby proti mně soupeř zahrál stejné tahy znovu, kde bych změnil svou hru?“; každá chyba ať se stane jen jednou. **Implikace:** náš narativ je forma zpětné vazby, proto musí být konkrétní, včasná (do 28 s bridge), vázaná na další hru a nesmí být jen výpis enginu.
- **Chess.com — How To Analyze Your Games (WGM Dina Belenkaya, 2025)** (`https://www.chess.com/article/view/how-to-analyze-your-chess-games`): kritizuje „engine worship“ a pasivní scrollování eval barů; místo „co byl správný tah“ se ptej „proč jsem zvolil špatný“; zaměř se na **první chybu**, která nastartovala problém, ne jen na poslední blunder; silný lidský analytik řeší největší chyby, které skutečně rozhodují, dává kontext a konkrétní doporučení; priorita: blundery → velké chyby → opakující se patterny → promarněné šance → chyby v zahájení; analyzovat i výhry a remízy. **Implikace:** držet 4sekční kontrakt zaměřený na 1–3 zlomové tahy a hlavní vzorec, nevyjmenovávat všech 17 flagů; hodnotit i výhry (proto i `FtWMkUWV` — hráč vyhrál, ale měl 3 nepřesnosti).
- **Lichess blog — How to Analyze Your Own Chess Games (WFM Bullet_House, 2025)** (`https://lichess.org/@/Bullet_House/blog/how-to-analyze-your-own-chess-games/jOD3PmaX`): Self-Tutor metoda: nejdřív bez enginu, anotovat emoce a zlomové body; ptát se „Proč jsem to zahrál?“ a „Co soupeř sledoval?“; chyby nemazat; po enginu se ptát, **proč** je návrh lepší; chybu soupeře brát jako tréninkový moment (co měl udělat a jak ho potrestat); kategorizovat chyby do max 3 typů (taktické, poziční, psychologické) s konkrétní akcí; z analýzy udělat další studijní cíl. **Implikace:** mapování na naše sekce: „Co se stalo/Klíčový moment“ = proč, „Do další hry“ = akce; budoucí rozšíření o chyby soupeře je vysoce hodnotné, ale zatím chybí data (E13).
- **DevelopChess — Lichess Analysis guide (2026)** (`https://developchess.com/guides/lichess-analysis`): konkrétní věta „My bishop moved off the diagonal and stopped defending f2“ je lepší než „engine wanted another move“; držet se 1–2 pozic a vrátit se k nim druhý den místo vstřebávání všech nepřesností; před zapnutím enginu pojmenovat otázku; neslévat prozkoumanou variantu se skutečným průběhem partie. **Implikace:** přesně proto `rich` varianta přidává ověřená pokračování, ale prompt musí hlídat, že se nevydávají za skutečnou hru; mechanismus musí být konkrétní (motiv/PV/okolnosti), jinak radši přiznat neznalost.

### 5.2 Feedback a srozumitelný text

- **Hattie & Timperley (2007), The Power of Feedback, Review of Educational Research 77(1), 81–112** (`https://doi.org/10.3102/003465430298487`): zpětná vazba má snižovat mezeru mezi aktuálním výkonem a cílem; odpovídá na tři otázky – *Where am I going? How am I going? Where to next?*; působí na úrovni úkolu (task), procesu (process), seberegulace (self-regulation) a self; účinné je specifické, procesní a akční feedback, méně chválení osobnosti. **Implikace:** naše čtyři sekce jsou didaktický kontrakt: `Co se stalo` (kde jsem), `Klíčový moment` (proč/proces), `Co se povedlo` (konkrétní silná stránka), `Do další hry` (kam dál + 10minutové cvičení). Vyhýbat se osobním soudům a prázdným frázím (GENERIC_PHRASES).
- **Digital.gov / PlainLanguage.gov — Principles of plain language** (`https://digital.gov/guides/plain-language/principles`): piš pro konkrétní publikum, stručně a jednoduše, v aktivním rodě, s jasnou tématickou větou a logickým členěním, bez zbytečného žargonu; testuj, zda čtenář rozumí. **Implikace:** cílový čtenář 1200–1800 Elo; zákaz `cp`, FEN, `ply`, interních názvů polí a technického žargonu; krátké sekce 2–4 věty; přímé oslovení hráče; měřitelná délka 1 600 znaků (soft 1 480).

### 5.3 Data-to-text NLG, narace a grounded generace

- **Osuji, Ferreira & Davis (2024), A Systematic Review of Data-to-Text NLG** (`https://arxiv.org/abs/2402.08496`): přehled pipeline (content selection → text planning → lexicalization/aggregation → referring expressions → surface realization), planning architektur, kontrolované generace a mitigace halucinací (re-ranking, data cleaning, restricted generation); důraz na evaluační metriky a lidské hodnocení. **Implikace:** fact pack je content selection, čtyři nadpisy jsou text plan, prompt je kontrolér; většina našich chyb (cp konflikt, fázová distribuce, `0-1` víceznačnost) byly chyby content selection/lexicalization, ne „špatný model“.
- **Ji et al. (2022/2024), Survey of Hallucination in Natural Language Generation** (`https://arxiv.org/abs/2202.03629`, ACM Computing Surveys): halucinace v NLG zahrnují intrinsic/extrinsic chyby, včetně **input misrepresentation** v data-to-text; přehled metrik a mitigací. **Implikace:** kontrola, zda výstup věrně reprezentuje vstup, je samostatná vrstva; naše deterministické validátory jsou první linie, ne důkaz pravdy.
- **Min et al. (2023), FActScore** (`https://arxiv.org/abs/2305.14251`): binární hodnocení dlouhého textu je nedostatečné; rozložit výstup na atomické faktické tvrzení a měřit, jaké procento je podporováno spolehlivým zdrojem; automatický odhad s LLM snižuje náklady na lidské hodnocení. **Implikace:** inspirace pro budoucí auditní rubriku (každý tah/číslo/fáze/výsledek zvlášť); dnes máme obdobu v `validate_specificity` + `validate_outcome_claim`, ale chybí atomická kontrola sémantiky (fáze, motivy).
- **Liu et al. (2023), Lost in the Middle** (`https://arxiv.org/abs/2307.03172`): výkon modelu je nejlepší, když je relevantní informace na začátku nebo na konci kontextu, a klesá uprostřed dlouhého vstupu. **Implikace:** držet fact pack krátký (~0,8–1 kB) místo raw dumpu; klíčové invarianty (`Výsledek pro hráče`, tvrdá pravidla) mají být na začátku/system promptu a limit na konci uživatelského promptu; při růstu kontextu umísťovat nejdůležitější fakta na okraje.
- **Dhuliawala et al. (2023), Chain-of-Verification (CoVe)** (`https://arxiv.org/abs/2309.11495`): draft → návrh verifikačních otázek → nezávislé odpovědi → revidovaný výstup snižuje halucinace napříč úlohami. **Implikace:** náš retry je zatím jen jeden cílený přepis; levnější a spolehlivější může být deterministické ověření (už máme) + cílená oprava jen porušených tvrzení (např. po `ungrounded_move` nebo `outcome_mismatch`) místo celého přepisu; časový budget 25 s však limituje počet LLM volání.
- **Yang et al. (2022), Re3** (`https://arxiv.org/abs/2210.06774`) a **Yang et al. (2023), DOC** (`https://arxiv.org/abs/2212.10077`): plánování a explicitní outline control zlepšují koherenci a relevanci dlouhého textu (u DOC nárůst plot coherence o 22,5 % lidsky hodnoceno). **Implikace:** čtyři pevné nadpisy + fact pack jsou náš „outline controller“; pro budoucí delší multi-game nebo interaktivní coaching použít explicitní plán (témata/priority), ne jen volný prompt.

### 5.4 Prompting a produkční LLM

- **Anthropic — Prompt engineering overview** (`https://docs.claude.com/en/docs/build-with-claude/prompt-engineering/overview`): před ladením promptu mít jasná kritéria úspěchu a způsoby empirického testování; někdy je lepší změnit model než prompt; iterativní testování. **Implikace:** naše testy validátorů + 3-herní variantní měření jsou správný směr; příští krok je zlatá sada her a lidská rubrika, ne jen další ad-hoc úpravy promptu.
- **Google — Gemini API Prompt design strategies** (`https://ai.google.dev/gemini-api/docs/prompting-strategies`): jasné a konkrétní instrukce, explicitní constraints (délka/formát), konzistentní struktura/oddělovače, few-shot příklady pro formát a tón, kontrolovaná verbosity, experimenty s parametry (teplota 0 = determinističtější), groundovací instrukce „používej jen fakta z kontextu, nedomýšlej, chybějící informaci přiznej“, kontext nejdřív a instrukce na konec. **Implikace:** přidat stručný gold-standard few-shot příklad (jen pokud se vejde do budgetu a zlepší validnost); zvážit `temperature` 0,0 vs 0,1–0,2 pro styl; doplnit groundovací klauzuli ještě explicitněji; měřit vliv na validnost a lidskou kvalitu.

### 5.5 Mapování principů na pipeline

| Princip ze zdrojů | Kde je dnes v pipeline | Mezera / další krok |
|---|---|---|
| Heisman: identifikuj chybu a neopakuj ji; hráč dostane konkrétní akci | `build_fact_pack_v2` + `Do další hry` if-then + cvičení 10 minut | Chybí dlouhodobé sledování, zda se stejná chyba vrací (cross-game nad `narrative` / patterny) |
| Chess.com: engine worship je past; „proč“ > „co“ | prompt pravidlo 3 + `Okolnosti`/motivy, zákaz cp/FEN; `rich` PV | Rozšířit mechanismy i pro netop-3 flagy a přidat srozumitelné „co hrozilo“; hlídat, aby `rich` nezněl jako výpis enginu |
| Lichess: chyba soupeře je tréninkový moment | `build_fact_pack_v2` podporuje `opponent_moves`, ale pipeline ho neplní | E13: doplnit analýzu/flagy soupeřových tahů nebo samostatný lehký průchod; teprve pak do promptu |
| DevelopChess: konkrétní věta místo „engine wanted another move“; 1–2 pozice | 4 sekce + max 3 zlomové tahy, `specificity_score` | Přidat rubriku „konkrétní mechanismus“ lidsky hodnocenou; omezit počet nových pojmů na partii |
| Hattie & Timperley: feed up/back/forward, process level | 4 sekce = kde/co/proč/kam dál; GENERIC_PHRASES | Zvážit explicitní „cíl příště“ a měřit, zda doporučení odpovídá hlavní chybě (rubrika) |
| Plain language: publikum, stručnost, aktivní rod, bez žargonu | prompt pravidla 2/5/10, `FORMAT_FORBIDDEN`, limit 1 600 | Kontrola čitelnosti (průměrná délka vět, počet cizích termínů) v lidské rubrice |
| Data-to-text pipeline: content selection rozhoduje kvalitu | fact pack + sanitizace (`_strip_cp`, mapování CZ) | E12 verzování fact packu; E13 opponent data; E14 lidské hodnocení rich |
| FActScore/CoVe: atomická factual precision + verifikace | `validate_specificity`, `validate_outcome_claim`, retry | Semantický atomický audit (fáze, motiv, kauzalita); cílená oprava místo plného retry |
| Lost in the Middle: důležité na začátku/konci, krátký kontext | krátký fact pack, systémová pravidla + limit na konci | Při přidání dalších faktů udržet prioritizaci (top 3 tahy, top 2 patterny) a měřit délku |
| Anthropic/Google: evaluace před prompt tuningem, groundovací klauzule | validátory, 3-herní variantní běh, prompt pravidla | Zlatá sada her, fixní rubrika, verzované prompty, few-shot / teplota experiment |

---

## 6. Varianty a experimentální výsledky

Měření 2026-12-20: přímé volání OpenCode Go API (`max_tokens=5000`, `temperature=0.0`, `reasoning_effort=low`, timeout 100 s), stejný fact pack / promptní kontrakt 1 600 znaků na 3 reálných hrách z cache (`FtWMkUWV` black 0-1, `8YrryOy0` white 1-0, `Wx4YWqTx` black 1/2). Validita = `validate_narrative_format` + `validate_specificity` + `validate_outcome_claim`; SNR = orientační `specificity_score` (podíl vět s groundovaným anchor).

| Varianta | Co mění | `FtWMkUWV` | `8YrryOy0` | `Wx4YWqTx` |
|---|---|---|---|---|
| **A base GLM** (výchozí) | `glm-5.3-flash`, fact pack `base` | 16,3 s, valid, 1 354 znaků, SNR 0,50 | 13,8 s, valid, 1 289 znaků, SNR 0,75 | 16,9 s, valid, 1 358 znaků, SNR 0,75 |
| **B rich GLM** | `glm-5.3-flash`, `include_pv=True` (Pokračování nejlepšího tahu / Po zahrání) | 15,9 s, valid, 1 334 znaků, SNR 0,44 | 16,7 s, valid, 1 411 znaků, SNR 0,46 | 17,9 s, valid, 1 447 znaků, SNR 0,85 |
| **C base DeepSeek** | `deepseek-v4.1-flash`, fact pack `base` | 74,5 s, **empty** (`finish=length`), nevalidní | 14,4 s, valid, 1 236 znaků, SNR 0,75 | 72,5 s, **empty** (`finish=length`), nevalidní |

Interpretace: A je nejstručnější a nejstabilnější; B dává konkrétnější mechaniku (např. u `Wx4YWqTx`: „s pokračováním 20. Ndf3 20... Ng4 21. Nxg4 21... Qxg4“), ale je delší, u `8YrryOy0` klesl SNR a hrozí „engine line“ styl; C má dobrý výstup, když doběhne, ale v produkčním 25s budgetu je nespolehlivý. **Rozhodnutí není uzavřené:** výchozí zůstává A/base, B je dostupná přepínačem `NARRATIVE_FACT_VARIANT=rich` v `.env`, C přepínačem `OPENCODE_GO_MODEL=deepseek-v4.1-flash` (jen s vědomím rizika timeoutu).

Reprodukce: skript variantního běhu nebyl committed (dočasný nástroj); jeho postup je popsán výše a lze ho zopakovat přes `scripts/coach.py` s příslušným `NARRATIVE_FACT_VARIANT` / `OPENCODE_GO_MODEL`, případně přímým voláním endpointu. Pro vážné rozhodnutí doporučujeme přidat do repa malý eval skript se zlatou sadou a rubrikou (otevřený úkol §7).

### 6.1 OpenRouter: výběr výchozího modelu (2026-12-22)

Stejná zlatá sada 16 partií, `gold-v1`, `max_tokens=5000`, `temperature=0.0`, bez `reasoning_effort`, sekvenční probe přes OpenRouter (ceny z `usage.cost`, bez lidské rubriky):

| Model | Validní | Gate | Supported / unsupported | Ø čas (max) | Ø cena |
|---|---:|---:|---|---:|---:|
| `openai/gpt-6-luna` (výchozí) | 16/16 | 14/16 | 134 / 0 | 14,8 s (20,9 s) | $0,00109 |
| `anthropic/claude-haiku-5.5` | 16/16 | 14/16 | 303 / 2 | 12,4 s (15,4 s) | $0,00151 |
| `openai/gpt-oss-120b` | 16/16 | 8/16 | 221 / 7 | 6,2 s (15,6 s) | $0,00060 |
| `deepseek/deepseek-v4-flash` | 16/16 | 1/16 | 147 / 21 | ~4 s | $0,00028 |
| `google/gemini-3.1-flash-lite` | 16/16 | 10/16 | 188 / 4 | 2,1 s | $0,00123 |

**Rozhodnutí:** `openai/gpt-6-luna` (14/16 gate, 0 unsupported, stabilní route OpenAI, nejlepší cena/grounding); `claude-haiku-5.5` je opt-in pro delší text s rizikem vymyšleného tahu. Reasoning modely (`glm-5.3-flash`, `deepseek-v4.1-flash-*`, `qwen3.8-flash`, `gpt-5-nano`) spálily `max_tokens` na reasoning (0 znaků) a byly zamítnuty. OpenCode Go `glm-5.3-flash` zůstává fallback.

---

## 7. Otevřené problémy, technický dluh a priority

| ID | Oblast | Riziko / nález | Návrh | Priorita |
|---|---|---|---|---|
| N0 | PV temporal/coordinate semantics | `engine_lines[0].pv` vzniká z `fen_before`; PV se posouvá sekvenčně, zatímco report zobrazuje `fen_before`. **Částečně opraveno:** fact pack uvádí „Motorová varianta z pozice před … (větev PV, ne odehraná pozice)“ a report nekreslí kroužek na statickou desku, jen text `(PV)`. | Zbývá: explicitní provenance `best_pv_before_move` vs `played_pv_after_move`; případný replay PV větve před overlayem. Testovat pozici i text. | P0 |
| N1 | Cache narací a force refresh | **Vyřešeno (bridge 0.4.1):** `narratives` ukládá identitu contract/prompt/fact-pack variant+hash/validator, `analysis_run_id`, `engine_policy`, `depth` a `cache_identity`; starší DB se migrují aditivně. **Force refresh:** `refresh=1` obchází DB cache, report fallback i `generate_narrative` cache (`source=generated, cache_hit=false`; chyba = 503 bez stale fallbacku). | Stale/legacy řádky a report fallback bez aktuální identity se odmítnou a regenerují; identity nese i aditivní `llm.narrative_identity`. | P0 |
| N1a | Perspektiva a hloubka | **Částečně opraveno:** report-file fallback filtruje barvu i depth; bridge timeline/narace přijímají `depth`, timeline cache je klíčovaná `(game_id, depth)` a extension předává depth z uložené historie. | Zbývá: sdílený `analysis_run_id` mezi exportem a reportem nebo viditelné označení rozdílných runů (export vs timeline). | P1 |
| N1b | Opt-in narace | **Vyřešeno (bridge 0.4.2, extension 0.4.1):** otevření reportu jen čte uloženou naraci; cache miss vrací `200 status=not_generated, source=none, opt_in_required=true` bez volání LLM. Generování je explicitní akce: `generate=1` (jen při miss) nebo `refresh=1` (force), v UI tlačítko „Vygenerovat rozbor“ / „Vygenerovat znovu“. | Testy: cache miss bez opt-in nevolá generátor; `generate=1` generuje nebo reuse cache; stale řádky a legacy report se bez opt-in odmítnou. | P1 |
| N2 | Chybějící fakta o soupeři (E13) | Nevyužité chyby soupeře nejdou koučovat; `opponent_moves` je jen prázdný default | Rozšířit analýzu/flagování o soupeřovy tahy v rámci budgetu nebo druhý odlehčený průchod; teprve pak přidat do fact packu a promptu | P1 |
| N3 | Sémantická validace | Validátor chytí tokeny/čísla/tahy/výsledek, ne fázovou záměnu, kauzalitu, „engine worship“; issue `FtWMkUWV` měl i chybu „všechny v zahájení“ | Atomický fact audit (inspirace FActScore/CoVe): extrahovat tvrzení a porovnat s packem; případně strukturovaný JSON draft → render; lidská rubrika na vzorku | P1 |
| N4 | Latence / dostupnost | Historická měření GLM 13,8–18,5 s jsou blízko 25s budgetu při retry; DeepSeek 13–74 s; pozorován přechodný 503; bridge má 28s limit. | Znovu měřit p50/p95 v produkčním promptu, přidat krátký retry/backoff pro 5xx až po budget analýze; asynchronní job/SSE posuzovat zvlášť. Historická čísla nejsou aktuální benchmark. | P1 |
| N5 | Patterny v packu | `PATTERN_CS` mapuje jen B/C/T/U; per-move J/R/S/V (Impulsive check block, Endgame relaxation, Capture aversion under check, Wrong check response) se v packu tiše vynechají | Doplnit české mapování a testy; vždy fallback místo tichého vynechání | P2 |
| N6 | Hodnocení kvality | Chybí zlatá sada, fixní rubrika, lidské skóre a verzované prompty; `specificity_score` je sentence-level orientační skóre, ne claim-level SNR. | Golden set 10–20 anonymizovaných/bezpečných fixtures, atomic-claim support audit, kritické chyby jako stop-faktory; A/B base vs rich až po stejném runu a rubrice. Viz datovaný ledger v `_ARCHIVE/`. | P1 |
| N7 | Kontextová hygiena | Lokální ignored `index_lichess-analyzer-mcp.md` je stale (2026-11-08) a obsahuje starý API klíč; starý `.session` snapshot je historický | Rotovat/odstranit starý klíč, index negenerovat do trackovaných cest; při uzavření session aktualizovat `.ai_state.json`, handoff, `verify_docs_trimming.py` | P1 (security) |
| N8 | Telemetrie | `usage.opencode` a model se logují, ale není agregace úspěšnosti, latence, validit, allowance per model/partii | Lehký JSONL log nebo rozšíření `analytics.db` o `narrative_runs` (model, latency, valid, violations, allowance) | P2 |
| N9 | Dokumentační budget | Aktivní docs rostly na 249 976 B a limit 250 kB blokoval hluboký kánon; starý handoff zůstal v docs jako historický snapshot | Po auditu zvýšen limit na 320 kB (`scripts/verify_docs_trimming.py`), nový datovaný handoff + tento kánon; při dalším růstu archivovat skutečně jen procesní artefakty | P3 |

---

## 8. Rozhodnutí pro autora a uzavření session

1. **Varianta narativu:** na dosavadních třech hrách není validní důkaz převahy `rich`; `specificity_score` není claim-level SNR. `base` zůstává provizorní default a `rich` opt-in, dokud nebude verifikovaný golden set a lidská rubrika. `behavioral_confidence` nekalibrovat z pouhé asociace s výsledkem partie.
2. **DeepSeek:** ponechat jen opt-in (`OPENCODE_GO_MODEL=deepseek-v4.1-flash`); historický vzorek nestačí na nové rozhodnutí o modelu ani budgetu.
3. **Priorita další session:** N3 atomická validace a N6 eval set (zlatá sada + rubrika)
   následují před rozšiřováním obsahu. Hotové: N0 formulační/overlay část,
   N1 force refresh i cache identita (bridge 0.4.1), N1b explicitní LLM opt-in
   (bridge 0.4.2, extension 0.4.1) a aditivní `llm.narrative_identity`.
4. **Kontext:** tento soubor je kanon pro LLM narativní coaching; aktuální stav je v `docs/SESSION_HANDOFF_2026-12-21.md`. Aktuální auditní snapshot je HEAD `0cea379`; přesný ledger a acceptance gates jsou v datovaném archivu `_ARCHIVE/`.

**Datum auditu:** 2026-12-21. **Příští review trigger:** před změnou promptu/fact packu/validátoru, před přijetím rich jako defaultu, nebo při první nové hře, která ukáže sémantickou chybu, kterou validátor nezachytil.

## 9. Vstup pro LLM naraci a úrovně rozboru (rozhodnutí, 2026-12-21)

- **Zdroj faktů:** kanonický zůstává existující deterministický JSON analytiky
  (compact 2.9 / detailed 1.2 / game_full 1.0); nevzniká další plnohodnotný report.
- **Co dostává LLM:** `build_fact_pack_v2()` je verzovaná deterministická projekce
  (výsledek pro hráče, profil fází, zlomové/decisive tahy, motivy, PV větev, chyby
  podle fází, hypotézy vzorců), nikoli raw compact/detailed (obsahují `cp`, `ply`,
  FEN, engine lines a labely, které prompt/validátor zakazují a tříští pozornost).
  Variantu a hash už nese `cache_identity`.
- **Agregát hotových narací** není faktický zdroj jedné partie (stale, neověřitelný
  proti aktuálnímu runu, riziko opisování starých chyb); případně jen opt-in kontext
  pro dlouhodobé vzorce s vlastní proveniencí.
- **Doporučení:** strojově čitelný `narrative_factpack` (typovaná tvrzení + claim ID
  + odkaz na vstupní pole) jako čistá derived projekce téhož fakt packu pro N3;
  ne nový perzistovaný formát. Pro úroveň rozboru držet výchozí krátký `compact`
  (1 600 znaků, 1 LLM pass do 28 s) a `deep` (full semantic assessment) řešit až
  jako samostatný opt-in tier (vlastní prompt/validátor/verze, klíč cache `level`,
  delší výstup → async job/SSE mimo 28s limit bridge).
- **Stav (2026-12-22):** `narrative_vector.py` (`narrative_fact_vector` v0.1;
  `build_fact_pack_v2()` renderer; `llm.narrative_vector`) + `narrative_claims.py`
  (N3 claim audit). Bridge 0.4.3: `input_facts_hash` v cache identitě.
  I1: `audit_narrative_corpus.py`; I2: `build_narrative_gold_set.py` (16
  schválených partií); gold-v1 generace: 14/16 bez deterministického nálezu.
