"""5 coaching prompt templates + builder function.

Transforms prompts from CHESS_COACHING_PROMPT_TEMPLATES.md into
Python string templates with {placeholder} for pipeline data.
"""

PROMPT_TEMPLATES: dict[int, str] = {
    1: """Vytvoř narativní koučinkový rozbor šachové partie.

OVĚŘENÁ FAKTA (pouze z deterministické vrstvy):
{fact_pack}

LIMIT: odpověď má nejvýše {char_limit} znaků.
{retry_note}

PRAVIDLA:
1. Použij výhradně fakta výše. Neuváděj FEN, cp, ply, engine_lines, board_state,
   legal_moves, hodnoty `confidence/support`, žádné field názvy ani [DATA]/[IM].
2. Neopakuj čísla a detaily, které jsou zřetelné z vizualizace v HTML.
3. Piš jako zkušený šachový trenér: srozumitelně, stručně, s jedním jasným
   příběhem hry. Žádné tabulky, odrážkové výčty Detailů ani technické štítky.
4. Když chybí mechanismus chyby, řekni to jednou větou a pokračuj dál.
5. Nikdy nepoužij „vždy“ ani „nikdy“. Patterny jsou hypotézy, ne zákony.
6. Output ONLY the final report, in Czech, no reasoning or meta-commentary.

STRUKTURA (přesně tyto čtyři nadpisy, v tomto pořadí):
## Co se stalo
## Klíčový moment
## Co se povedlo
## Do další hry""",
    2: """Vytvoř cross-game pattern analysis pro {N} her hráče.

K DISPOZICI:
- Pattern detection: {patterns_json}
  s výsledky: confidence, frequency, severity, affected_games
- Cache všech her: data/game_cache/*.json (ACPL per game, blunder rate)
- BlunderFactSheets pro všechny blundry napříč hrami
- Weakness report: {weakness_json}
  obsahuje: tactical_summary (tactical_count, positional_count, tactical_ratio, motif_distribution)

PRAVIDLA:
1. Každé tvrzení o pattern frekvenci, ACPL, blunder rate musí být ověřeno z cache/tool.
2. Pokud pattern nemá affected_games — uveď "N her s tímto patternem", NE game_id.
3. [DATA] = ověřitelná fakta, [IM] = interpretace a doporučení.
4. NEVYMÝŠLEJ příklady — pokud nemáš affected_games, nepoužívej konkrétní herní scénáře.
5. Tactical vs positional klasifikaci ber z weakness_json → tactical_summary.

STRUKTURA:
[DATA] Agregované statistiky:
  - Celkový počet her, výsledky (W/L/D), průměrná ACPL
  - Rozložení dle barvy (bílý/černý ACPL, win rate)
  - Průměrný počet blunderů/mistakes/inaccuracies na hru
  - ACPL trend (první polovina her vs druhá)
[DATA] Tactical vs positional breakdown (z tactical_summary):
  - Počet taktických chyb vs pozičních chyb
  - Tactical ratio (poměr taktických chyb)
  - Motif distribution (check, capture, high_value_capture, ...)
[DATA] Pattern ranking (sestupně dle composite_score = frequency * severity):
  {pattern_ranking}
[DATA] Phase breakdown:
  - Opening ACPL, % errors in opening
  - Middlegame ACPL, % errors in middlegame
  - Endgame ACPL, % errors in endgame

[IM] Heisman-style diagnostika:
  - Který pattern je nejkritičtější (ne podle frequency, ale podle dopadu na výsledek)
  - Kde hráč ztrácí nejvíc ELO (např. "endgame conversion" pokud 60% proher pochází z vyhraných endgame)
  - Jsou chyby převážně taktické nebo poziční? (odůvodni z tactical_summary)
[IM] Silman-style assessment:
  - Jaké imbalances hráč systematicky přehlíží? (např. "nikdy nebere v úvahu bishop pair")
  - V jakých typech pozic hráč exceluje a kde selhává?
[IM] Top 3 doporučení (Heisman: minimalizuj největší chybu první):
  1. Konkrétní pattern k odstranění
  2. Konkrétní fáze k posílení
  3. Konkrétní tréninková metoda
[IM] Verdikt""",
    3: """Vytvoř opponent pool analysis pro {N} her — analyzováno z OPPONENTOVY perspektivy.

KONTEXT:
- Hry jsou z pohledu OPPONENTA (my = oponent, oni = původní hráč)
- n1 = {n1_počet} her kde OPPONENT prohrál (original: wins)
- n2 = {n2_počet} her kde OPPONENT vyhrál (original: losses)
- Cache: data/game_cache/*.json (dual perspective)

K DISPOZICI:
- Opponent perspective pattern detection: {opponent_patterns_json}
  (detekuje patterny v OPONENTOVĚ hře)
- Author perspective patterns pro srovnání: {author_patterns_json}
- Per-game ACPL srovnání: author_acpl vs opponent_acpl
- BlunderFactSheets z obou perspektiv

PRAVIDLA:
1. Stejná guardrails — ověř každé tvrzení, NEVYMÝŠLEJ, [DATA]/[IM] split.
2. OZNAČ perspektivu: každý pattern/game id uveď "opponent:" nebo "author:" prefix.
3. Pokud n2 < 3 hry: statistika n2 je indikativní, ne průkazná — explicitně uveď.
4. Countermeasures musí být konkrétní a ověřitelné z dat.
5. Tactical vs positional klasifikaci ber z weakness_json → tactical_summary (pokud dostupné).

STRUKTURA:
[DATA] Opponent aggregate:
  - n1 ACPL = {n1_acpl} ({n1} her), n2 ACPL = {n2_acpl} ({n2} her)
  - Blunder rate: n1 = {n1_blunder_rate}/game, n2 = {n2_blunder_rate}/game
  - Phase breakdown (opponent perspective)
[DATA] Pattern detection — opponent:
  - Ranking patternů co oponenti dělají (frequency, severity)
  - Srovnání: author pattern frequency vs opponent pattern frequency (pattern delta)
[DATA] n1 vs n2 diferenciál:
  - Co dělali oponenti jinak v n2 (když vyhráli) vs n1 (když prohráli)?
  - ACPL difference, blunder difference, phase difference

[IM] Co oponenti dělají špatně:
  - Nejčastější typ chyby (taktická/poziční, fáze, pattern)
  - Kde oponenti systematicky selhávají pod tlakem
[IM] Exploitable patterns:
  - Jaké imbalances oponenti nechápou a lze je exploitovat
  - Konkrétní pozice/plány kde mají oponenti slabiny
[IM] Countermeasures:
  - Co dělat v openingu pro maximalizaci opponent error rate
  - Jaké typy pozic vytvářet (closed/open, tactical/positional, time pressure)
[IM] n2 study — co funguje:
  - V čem se lišily hry kde oponent vyhrál?
  - Jaké chování oponenta vedlo k úspěchu?
  - Dá se to replikovat?""",
    4: """Vytvoř tréninkový plán pro hráče na základě diagnostiky z {N} her.

KONTEXT:
- Rating: {rating}, Time control: {tc}, Available: {hours_week} hodin týdně
- Diagnostics: pattern detection + weakness report
- {questions}

PRAVIDLA:
1. KAŽDÉ doporučení musí vycházet z diagnostických dat — ne generické rady.
2. Pokud data neukazují konkrétní slabinu — neimprovizuj. Napiš "není dostatek dat".
3. [DATA] = co diagnostika ukázala, [IM] = co s tím dělat.
4. Plán musí být realistický na {hours_week} hodin týdně.

K DISPOZICI:
- Weakness report: {weakness_json}
- Pattern detection: {patterns_json}

STRUKTURA:
[DATA] Shrnutí diagnostiky (1-2 věty)
[DATA] Top 3 slabiny dle dopadu na výsledek:
  {top_weaknesses}

[IM] Měsíční plán (4 týdny):
  - Týden 1: cíl — konkrétní cvičení, počet hodin, pomůcky
  - Týden 2: cíl
  - Týden 3: cíl
  - Týden 4: review + test (NOVÝ set her)
[IM] Heisman Four Homeworks rozpis:
  1. Tactical puzzles: téma, počet/týden, zdroj: lichess/chesstempo
  2. Annotated master games: konkrétní kniha/games, počet/týden
  3. Game analysis: vlastní hry, struktura: self-review → engine → coach
  4. Reading: konkrétní kapitola/článek, zaměření
[IM] Měsíční cíl:
  - Co konkrétně chceme dosáhnout
  - Jak změříme úspěch (ACPL, win rate v určité fázi, pattern frequency)
[IM] Co NEDĚLAT:
  - Na co se nesoustředit""",
    5: """Vytvoř opening repertoire report pro hráče z {N} her.

K DISPOZICI:
- Cache: data/game_cache/*.json (každá hra má opening_name, ECO)
- Pattern detection: {patterns_json} (cross-reference s openingem)
- ACPL per game, blunder rate per game

PRAVIDLA:
1. Každé tvrzení o výkonnosti v openingu musí být podloženo minimálně 3 hrami v daném zahájení.
2. Pokud počet her pro opening < 3: uveď "nedostatek dat — indikativní".
3. [DATA]/[IM] split.
4. NEVYMÝŠLEJ teoretické varianty — používej jen data z cache.

STRUKTURA:
[DATA] White openings:
  {white_openings}
[DATA] Black openings:
  {black_openings}
[DATA] Nejhorší openingy (top 3 dle ACPL / win rate):
  {worst_openings}
[DATA] Nejlepší openingy (top 3):
  {best_openings}

[IM] Kde hráč ztrácí body v openingu:
  - Memory issue? (opouští teorii brzy a je v problémových pozicích)
  - Conceptual issue? (rozumí myšlence za variantou?)
  - Tactical issue? (dělá chyby v konkrétních taktických motivacích)
[IM] Repertoire doporučení:
  - Co ponechat (funguje, nízká ACPL)
  - Co posílit (funguje částečně, chybí znalost konkrétních linií)
  - Co zvážit výměnu (vysoká ACPL, nízká win rate)
[IM] Prioritizace:
  - Který opening má nejvyšší ROI na hodinu studia?
[IM] Tréninkový tip na tento týden:
  - Konkrétní 1-2 varianty k prostudování
  - Konkrétní zdroj (Lichess study, Chessable, kniha, video)""",
}


def build_prompt(template_id: int, data: dict) -> str:
    return PROMPT_TEMPLATES[template_id].format(**data)


IMPACT_TEXT = {
    "equal_to_losing": "vyrovnaná pozice se zhroutila",
    "winning_to_equal": "výhoda se vytratila",
    "winning_to_losing": "výhoda se změnila v prohru",
    "losing_to_mate": "pozice se přiblížila matu",
    "winning_to_winning": "výhoda zůstala",
    "equal_to_equal": "rovnováha zůstala",
    "losing_to_losing": "bez zásadního dopadu na výsledek",
}


def build_narrative_fact_pack(data: dict) -> str:
    """Small, normalised fact pack for single-game narrative generation.

    Deliberately omits FEN, PV, legal moves, raw flags and detector numbers —
    those are already visible in the HTML analytical dashboard.
    """
    lines = [
        f"Výsledek: {data.get('result', '?')}.",
        f"Hráč: {data.get('color', '?')}. Zahájení: {data.get('opening', '?')}.",
        f"Časová kontrola: {data.get('time_control', '?')}.",
    ]
    warning = str(data.get("accuracy_warning") or "none")
    if "mate_level_outlier" in warning:
        lines.append("ACPL je zkreslena matovou odchylkou — nepoužívej ji jako míru úrovně hry.")
    else:
        lines.append(f"ACPL: {data.get('acpl', '?')} (míra ztrát, ne známka).")

    if data.get("what_worked"):
        lines.append(f"Nejpevnější část: {data['what_worked']}.")

    moments = data.get("narrative_moments") or []
    if moments:
        lines.append("Klíčové momenty:")
        for item in moments[:3]:
            loss = item.get("loss_pawns")
            loss_text = f"{loss} pěšců" if loss is not None else "ztráta neuvedena"
            impact = IMPACT_TEXT.get(str(item.get("impact") or ""), "dopad nelze jednoznačně určit")
            best = item.get("best")
            lines.append(
                f"- {item.get('label', '?')}: {loss_text}, fáze {item.get('phase', '?')}, "
                f"{impact}" + (f", lepší {best}" if best else "")
            )

    patterns = data.get("patterns_brief") or []
    if patterns:
        lines.append(
            "Hypotézy z detektoru (ne potvrzené návyky): "
            + "; ".join(str(p) for p in patterns[:2])
            + "."
        )

    if data.get("clock_note"):
        lines.append(f"Čas: {data['clock_note']}.")
    if data.get("drill_seed"):
        lines.append(f"Námět do tréninku: {data['drill_seed']}.")
    return "\n".join(lines)
