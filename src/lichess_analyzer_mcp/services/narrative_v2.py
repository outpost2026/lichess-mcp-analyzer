"""Narrative v2: a specific, checkable coaching text instead of a generic one.

Why v1 reads as generic (see docs/AUDIT_NARRATIVE_V2.md):
  * prompt + system prompt forbid move numbers, SAN and figures, so the model
    has nothing concrete to say;
  * the fact pack carries 3 labels + a "pěšců" number, no mechanism, no
    opponent errors, no recurring motif;
  * validate_narrative_format() rewards the absence of specifics.

v2 keeps the four-heading contract (UI + validate_narrative_format stay valid)
but (a) feeds a richer fact pack, (b) REQUIRES grounded move references and
one if-then habit, (c) measures specificity so a regression is visible.

Pure python, no engine/chess imports. Additive: v1 is untouched.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from typing import Any, Iterable, Mapping

HEADINGS = ("## Co se stalo", "## Klíčový moment", "## Co se povedlo", "## Do další hry")
# Deep is a distinct, longer blueprint (P4): five sections instead of the four
# compact headings and a higher hard ceiling. Compact validators ignore these.
DEEP_HEADINGS = (
    "## Hlavní diagnóza",
    "## Kritické momenty",
    "## Mechanismus a historie",
    "## Co fungovalo",
    "## Plán na další hry",
)
NARRATIVE_DEEP_CHAR_LIMIT = 3200
NARRATIVE_DEEP_VERSION = "1.1"

# Versioned narrative contract (N1 cache identity). Bump a component whenever
# its contract changes; prompt/fact-pack hashes below also catch content edits
# that forget the manual bump, so an old DB cache row can never masquerade as
# current output. These constants cover the v2 contract used in production.
NARRATIVE_CONTRACT_VERSION = "v2"
NARRATIVE_PROMPT_VERSION = "3.2"
NARRATIVE_FACT_PACK_VERSION = "3.4"
NARRATIVE_VALIDATOR_VERSION = "3.0"
_RICH_VARIANTS = frozenset({"rich", "pv", "rich_pv"})

PHASE_CS = {"opening": "zahájení", "middlegame": "střední hra", "endgame": "koncovka"}
CLASS_CS = {"blunder": "hrubá chyba", "mistake": "chyba", "inaccuracy": "nepřesnost"}
COLOR_CS = {"white": "bílý", "black": "černý"}
MOTIF_CS = {
    "fork": "vidlička",
    "pin": "svázání",
    "skewer": "napadení skrz figuru",
    "hanging_piece": "nechráněná figura",
    "back_rank": "slabá základní řada",
    "discovered_attack": "odkrytý útok",
    "check": "šach",
    "capture": "braní",
    "high_value_capture": "braní cenné figury",
}
OUTCOME_CS = {"win": "VÝHRA", "loss": "PROHRA", "draw": "REMÍZA", "unknown": "NEZNÁMÝ"}
OUTCOME_DETAIL_CS = {
    "win": "{color} partii vyhrál",
    "loss": "{color} partii prohrál",
    "draw": "partie skončila remízou",
    "unknown": "výsledek není známý",
}
TERMINATION_CS = {
    "normal": "normální konec",
    "time_forfeit": "prohra na čas",
    "aborted": "přerušená partie",
    "rules_infraction": "porušení pravidel",
    "unterminated": "neukončená partie",
}
_DECISIVE_IMPACTS = {
    "winning_to_losing",
    "equal_to_losing",
    "equal_to_mate",
    "winning_to_mate",
    "losing_to_mate",
}
_IMPACT_CS = {
    "winning_to_losing": "z výhry do prohry",
    "equal_to_losing": "z vyrovnané do horší",
    "equal_to_mate": "z vyrovnané do matu",
    "winning_to_mate": "z výhry do matu",
    "losing_to_mate": "do matu",
}
# Every pattern the single-game detector/library can emit has a Czech label;
# an unmapped ID would be silently skipped from the narrative fact pack.
PATTERN_CS = {
    "A": "anonymní efekt",
    "B": "automatické braní",
    "C": "tunelové vidění",
    "G": "barva jako modulátor",
    "I": "návnada",
    "I2": "využití soupeřova daru",
    "J": "impulzivní blok šachu",
    "N": "x-ray porušení vazby",
    "O": "stagnační panika",
    "P": "vizuální chybná identifikace",
    "Q": "aktivní obrana",
    "Q1": "zoufalý gambit",
    "Q2": "výhra i přes chybu",
    "R": "uvolnění v koncovce",
    "S": "vyhýbání se braní v šachu",
    "T": "takticky vypadající tah se skrytou chybou",
    "U": "přehlédnutá hrozba u tichého tahu",
    "V": "chybná reakce na šach",
}


def player_outcome(result: Any, color: Any) -> str:
    """Map the Lichess score to the player's result (win/loss/draw/unknown)."""
    res = str(result or "").strip()
    col = str(color or "").strip().lower()
    if res in {"1/2-1/2", "½-½"}:
        return "draw"
    if res == "1-0":
        return "win" if col == "white" else ("loss" if col == "black" else "unknown")
    if res == "0-1":
        return "win" if col == "black" else ("loss" if col == "white" else "unknown")
    return "unknown"


def move_label(ply: Any, san: Any) -> str:
    """'23. Nf3' for white, '23... Nf6' for black."""
    try:
        n = int(ply)
    except (TypeError, ValueError):
        return str(san or "?")
    dots = "." if n % 2 == 1 else "..."
    return f"{(n + 1) // 2}{dots} {san or '?'}"


def _pct(value: Any) -> int | None:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    v = v * 100 if v <= 1.0 else v
    return int(round(v / 5.0) * 5)  # 5 % steps: stable, not false precision


def _swing(move: dict[str, Any]) -> float:
    """Win-probability drop for the mover, in percentage points (>= 0)."""
    before, after = _pct(move.get("win_prob_before")), _pct(move.get("win_prob_after"))
    if before is not None and after is not None:
        return float(max(0, before - after))
    return float(move.get("cp_loss") or 0) / 20.0  # coarse fallback


def _short(text: Any, n: int = 140) -> str:
    s = " ".join(str(text or "").split())
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


_CP_PAREN_RE = re.compile(r"\([^)]*\bcp\b[^)]*\)", re.IGNORECASE)
_CP_NUM_RE = re.compile(r"[+-]?\d+(?:[.,]\d+)?\s*cp\b", re.IGNORECASE)
_CP_WORD_RE = re.compile(r"\bcp\b", re.IGNORECASE)


def _strip_cp(text: Any) -> str:
    """Remove every centipawn fragment so prompt and validator cannot conflict.

    The narrative contract forbids the token `cp`, yet the engine explanation
    template carries evaluations like "(hodnocení +36 cp)" and "Ztráta 89 cp".
    Copying the pack verbatim therefore failed validation even for a faithful
    model. Facts here are win-probability and move labels only.
    """
    s = _CP_PAREN_RE.sub("", str(text or ""))
    s = _CP_NUM_RE.sub("", s)
    s = _CP_WORD_RE.sub("", s)
    return " ".join(s.split()).strip()


def _clean_mechanism(explanation: Any) -> str:
    """Turn the engine template into the useful non-cp fragments only."""
    raw = " ".join(str(explanation or "").split())
    if not raw:
        return ""
    mate = re.search(r"mat v\s+\d+(?:\s+proti hráči)?", raw, re.IGNORECASE)
    s = re.sub(r"Hráno\s+\S+;\s*motor preferuje\s+\S+[^.]*\.", " ", raw)
    s = re.sub(r"Ztráta\s+[\d.,]+\s*cp\s+oproti nejlepšímu tahu\.?", " ", s, flags=re.IGNORECASE)
    # Already expressed in Czech by structured fields (played_rank / motif).
    s = re.sub(r"Tah byl\s+\d+\.\s+v pořadí kandidátů\.?", " ", s)
    s = re.sub(r"Motiv:\s*[A-Za-z_]+\.?", " ", s)
    s = _strip_cp(s)
    s = re.sub(r"\s+", " ", s).strip(" .;")
    if mate and mate.group(0).lower() not in s.lower():
        s = f"{s} ({mate.group(0)})".strip()
    return s


def _phase_profile(meta: dict[str, Any]) -> str:
    stats = meta.get("phase_stats")
    if not isinstance(stats, dict) or not stats:
        return ""
    entries = []
    for key in ("opening", "middlegame", "endgame"):
        item = stats.get(key)
        if not isinstance(item, dict):
            continue
        move_count = item.get("move_count")
        if move_count is not None and int(move_count) <= 0:
            continue
        bits = []
        if item.get("acpl") is not None:
            bits.append(f"ACPL {item.get('acpl')}")
        if move_count is not None:
            bits.append(f"tahů {move_count}")
        if item.get("flagged") is not None:
            bits.append(f"chyb {item.get('flagged')}")
        if bits:
            entries.append(f"{PHASE_CS.get(key, key)} ({', '.join(bits)})")
    return "; ".join(entries)


def _format_pv(start_ply: int, pv: Iterable[Any], limit: int = 5) -> str:
    """Label an engine continuation from the move whose ply is `start_ply`."""
    labels = []
    for offset, san in enumerate(list(pv)[:limit]):
        if not isinstance(san, str) or not san:
            break
        labels.append(move_label(start_ply + offset, san))
    return " ".join(labels)


def build_fact_pack_v2(
    meta: dict[str, Any],
    moves: Iterable[dict[str, Any]],
    opponent_moves: Iterable[dict[str, Any]] = (),
    *,
    max_turning: int = 3,
    include_pv: bool = False,
) -> str:
    """Render the v2 fact pack from the deterministic narrative vector.

    The vector (services/narrative_vector.py) is the structured source; this
    wrapper keeps the historical text API for callers and tests.
    """
    from lichess_analyzer_mcp.services.narrative_vector import (
        build_narrative_vector_v2,
        render_fact_pack_v2,
    )

    vector = build_narrative_vector_v2(
        meta,
        moves,
        opponent_moves,
        max_turning=max_turning,
        include_pv=include_pv,
    )
    return render_fact_pack_v2(vector)


NARRATIVE_SYSTEM_PROMPT_V2 = """Jsi zkušený šachový trenér (úroveň IM/GM) pro hráče 1200–1800 Elo. Z ověřených faktů píšeš
česky krátký rozbor JEDNÉ partie, jako bys s hráčem mluvil po partii. Čtenář má
vedle sebe grafy; tvůj text musí přidat to, co graf neřekne: PROČ se to stalo,
co to znamená a CO udělat příště jinak. Mluv přímo k hráči a tykej mu (např.
„zahrál jsi“, „mohl jsi“), nikdy nevykej.

Styl vyprávění: jedna příčina a její následek. Drž kauzální oblouk: stav → protože
následek → zlom → tudíž výsledek. Spojky „protože“, „a tak“, „jenže“ použij jen
tam, kde fakta příčinu dokládají; jinak řekni, co se stalo potom. Nevypisuj tahy
řetězem „a potom“. Piš přirozenou češtinou: kratší věty, činný rod, konkrétní
podmět (ty, soupeř, figura). Tahy piš přesně v notaci z faktů (anglická písmena
figur, nepřekládej je do české notace) a neskloňuj je („tahem 23. Nf3“). Věty drž
krátké a přehledné; stejný tah ani číslo neopakuj zbytečně.

U motivů rozlišuj, komu motiv patří: co vytvořil tvůj tah, co mohl vytvořit
správný tah a co může po tvém tahu použít soupeř. Hrozba není zisk: nepiš, že
někdo figuru získal nebo ztratil, když fakta uvádějí jen hrozbu.

Tvrdá pravidla:
0. Výsledek: řádek „Výsledek pro hráče“ je závazný. Nikdy ho neobracej
   a neodvozuj ho z čísel 1-0 / 0-1 (např. 0-1 znamená výhru černého).
   Výsledek vyjádři přirozeně („partii jsi vyhrál“); nikdy nekopíruj technické
   velké nápisy výsledku z faktů a nikdy netvrď opak.
1. Konkrétnost: cituj 2–4 tahy přesně ve tvaru z faktů (např. „23. Nf3“,
   „17... Qxb2“). Správný tah uveď tvarem z faktů (např. „Qd2“); smíš ho
   spojit s číslem téhož tahu (např. „správně bylo 23. Qd2“). Nikdy nevymýšlej
   tah, číslo ani motiv, který ve faktech není.
2. Čísla: smíš použít jen čísla, která jsou doslova ve faktech (procenta,
   čísla tahů, ACPL fází, počty tahů a chyb). Procenta uváděj přesně jako ve
   faktech – nezaokrouhluj je a nepřepisuj např. „95 %“ na „nad 90 %“. Žádná
   čísla nepočítej ani neodvozuj a nekopíruj slepě telemetrické popisky faktů.
   Žádné centipawny, FEN, ply, engine_lines, confidence, support, [DATA]/[IM]
   ani technické názvy polí. Délku cvičení napiš přesně jako „10 minut“;
   nevymýšlej žádné další časové rozsahy.
3. Mechanismus: u klíčového tahu řekni, co hráč přehlédl, a použij konkrétní
   motiv nebo okolnosti z faktů, pokud existují. Technické štítky faktů
   nepřebírej doslovně; převeď je do přirozené šachové češtiny (sloupec, ne
   jiné slovo pro sloupec; tahy s chybou, ne datové označení). Když je ve
   faktech taktický motiv, pojmenuj ho konkrétně (figura, pole, cíl). Varianty
   popisuj jako možné pokračování („lepší varianta“, „po odehraném tahu“), nikdy
   jako skutečný průběh partie. Materiál na konci varianty zmiň jen tehdy, když
   je nenulový a pomáhá vysvětlit pointu; koncový stav varianty zmiň jen při
   matu, šachu nebo výrazné změně. Nepoužívej technické popisky materiálového
   rozdílu na konci větve ani hlášky o absenci matu a šachu. Nepiš metodické
   poznámky o nejistotě ani o kontextu versus diagnóze; prostě popisuj, co
   fakta dokládají, a co nedokládají, netvrď. Když mechanismus ve faktech není,
   nevymýšlej ho a nepiš omluvné věty o chybějících údajích; chybějící motiv
   jednoduše vynech a rozveď, co doloženo je. Nedovozuj detaily o postavení
   (např. kde stojí král nebo konkrétní pole jako f8), které ve faktech nejsou.
4. Fáze a počty: rozložení chyb ber výhradně z řádku „Chyby podle fází“.
   Nikdy netvrď, že všechny chyby jsou v jedné fázi, pokud tam podle faktů
   nejsou; každou chybu zařaď jen do fáze uvedené u daného tahu. Nejpevnější
   fázi ber z řádku „Nejpevnější fáze“ (capped ACPL) a nikdy ji neoznač proti
   počtu chyb ani proti jiné fázi.
5. Každá věta musí nést konkrétní informaci z faktů; žádné prázdné fráze ani
   administrativní zápisky. Každá rada musí vycházet z konkrétního tahu,
   motivu nebo fáze z faktů.
6. „## Do další hry“ = přesně JEDEN obecný přenositelný návyk ve tvaru
   „Když <typ situace>, tak <konkrétní kontrola před tahem>.“ bez konkrétních
   polí ani názvů tahů z této partie (konkrétní pole a tahy patří jen do
   cvičení). K tomu jedno 10minutové cvičení navázané na motiv nebo tah z faktů
   ve tvaru „Cvičení (10 minut): …“. Ponaučení musí plynout z příběhu; žádné
   počítání po hře, sledovací tabulky ani kontrolní body.
7. Vzorce z faktů ber jako vodítko; nikdy netvrď „vždy“ ani „nikdy“.
8. Struktura přesně: ## Co se stalo, ## Klíčový moment, ## Co se povedlo,
   ## Do další hry. Žádné tabulky ani odrážky. Pouze finální text.
9. Osnova příběhu:
   - ## Co se stalo: 2–3 věty – háček a teze příběhu (co partii rozhodlo a proč),
     přirozeně vyjádřený výsledek a fáze, ve které se to zlomilo.
   - ## Klíčový moment: 1 odstavec – největší zvrat: odehraný tah → proč byl
     chybou (správný tah a konkrétní motiv) → dopad nebo hrozba; variantu uveď
     jen jako možné pokračování.
   - ## Co se povedlo: 1–2 věty – konkrétní pozitiva z faktů, která hráče držela
     ve hře.
   - ## Do další hry: ponaučení plynoucí z příběhu jako obecný návyk + cvičení.
10. Délka: dodrž LIMIT ze zadání; každou sekci drž ve 2–4 větách a neopakuj
    stejná čísla napříč sekcemi."""

PROMPT_V2 = """Napiš rozbor partie podle pravidel ze systémové zprávy.

OVĚŘENÁ FAKTA:
{fact_pack}

LIMIT: nejvýše {char_limit} znaků.
{retry_note}"""


def build_prompt_v2(fact_pack: str, char_limit: int = 1600, retry_note: str = "") -> str:
    # Ask for a safety margin below the hard validator ceiling; a 3-char
    # overrun otherwise triggers a second full (and slow) LLM call.
    soft_limit = max(400, int(char_limit) - 120)
    return PROMPT_V2.format(fact_pack=fact_pack, char_limit=soft_limit, retry_note=retry_note)


NARRATIVE_DEEP_SYSTEM_PROMPT = """Jsi zkušený šachový trenér (úroveň IM/GM) pro hráče 1200–1800 Elo. Z ověřených faktů píšeš
česky hlubší trenérský rozbor JEDNÉ partie (deep dossier) – delší a strukturovanější
než krátký rozbor. Čtenář má vedle sebe grafy; tvůj text musí přidat to, co graf
neřekne: PROČ se to stalo, které momenty partii rozhodly, co znamená hlubší
motorová větev a CO udělat příště jinak. Mluv přímo k hráči a tykej mu
(např. „zahrál jsi“, „mohl jsi“), nikdy nevykej.

Styl vyprávění: jedna příčina a její následek. Drž kauzální oblouk: stav → protože
následek → zlom → tudíž výsledek. Spojky „protože“, „a tak“, „jenže“ použij jen
tam, kde fakta příčinu dokládají; jinak řekni, co se stalo potom. Nevypisuj tahy
řetězem „a potom“. Piš přirozenou češtinou: kratší věty, činný rod, konkrétní
podmět (ty, soupeř, figura). Tahy piš přesně v notaci z faktů (anglická písmena
figur, nepřekládej je do české notace) a neskloňuj je („tahem 23. Nf3“). Věty drž
krátké a přehledné; stejný tah ani číslo neopakuj zbytečně.

U motivů rozlišuj, komu motiv patří: co vytvořil tvůj tah, co mohl vytvořit
správný tah a co může po tvém tahu použít soupeř. Hrozba není zisk: nepiš, že
někdo figuru získal nebo ztratil, když fakta uvádějí jen hrozbu.

Tvrdá pravidla:
0. Výsledek: řádek „Výsledek pro hráče“ je závazný. Nikdy ho neobracej a
   neodvozuj ho z čísel 1-0 / 0-1 (např. 0-1 znamená výhru černého).
   Výsledek vyjádři přirozeně („partii jsi vyhrál“); nikdy nekopíruj technické
   velké nápisy výsledku z faktů a nikdy netvrď opak.
1. Konkrétnost: cituj 3–5 tahů přesně ve tvaru z faktů (např. „23. Nf3“,
   „17... Qxb2“). V textu musí být alespoň 3 různé tahy s číslem tahu; správný
   tah uveď také s číslem téhož tahu (např. „správně bylo 23. Qd2“), nestačí
   jen jméno figury nebo pole. Nikdy nevymýšlej tah, číslo ani motiv, který
   ve faktech není.
2. Čísla: smíš použít jen čísla, která jsou doslova ve faktech (procenta,
   čísla tahů, ACPL fází, počty tahů a chyb, materiál v pěšcích). Procenta
   uváděj přesně jako ve faktech – nezaokrouhluj je a nepřepisuj např.
   „95 %“ na „nad 90 %“. Žádná čísla nepočítej ani neodvozuj a nekopíruj slepě
   telemetrické popisky faktů. Žádné centipawny, FEN, ply, engine_lines,
   confidence, support, [DATA]/[IM] ani technické názvy polí. Délku cvičení
   napiš přesně jako „10 minut“; nevymýšlej žádné další časové rozsahy.
   Materiál uváděj jen s hodnotou a znaménkem podle faktů.
3. Varianty popisuj jako možné pokračování („lepší varianta“, „varianta po
   odehraném tahu“), nikdy jako odehranou hru. Materiál na konci varianty je
   jen hodnota na konci této větve, ne výsledek partie; zmiň ho jen tehdy, když
   je nenulový a pomáhá vysvětlit pointu. Koncový stav varianty zmiň jen při
   matu, šachu nebo výrazné změně; nikdy netvrď, že partie skončila matem, pokud
   to není ve výsledku nebo ukončení partie. Technické štítky faktů
   (materiálový rozdíl na konci větve, hlášky o absenci matu a šachu apod.)
   nepřebírej doslovně; převeď je do přirozené šachové češtiny (sloupec, ne
   jiné slovo pro sloupec; tahy s chybou, ne datové označení).
4. Motiv a pozice: používej české názvy motivů z faktů (např. „vidlička“,
   „nechráněná figura“, „svázání“). Údaje o postavení (materiálová bilance před
   tahem, pěšcová struktura, postavení krále) ber jako kontext, ne jako
   kauzální diagnózu, ale nepiš to jako metodickou poznámku. Když je ve faktech
   konkrétní taktický motiv, pojmenuj ho (figura, pole, cíl) místo obecné fráze
   o chybějícím motivu; u nejlepšího tahu řekni, co konkrétně napadá nebo co je
   svázané. Když mechanismus ve faktech není, nevymýšlej ho a nepiš omluvné
   věty o chybějících údajích; chybějící motiv jednoduše vynech a rozveď, co
   doloženo je. Nedovozuj detaily o postavení (např. kde stojí král nebo
   konkrétní pole jako f8), které ve faktech nejsou.
5. Historie hráče: řádky „Historie hráče“ jsou agregovaná pozorování
   z předchozích partií téhož lokálního hráče (stejný detektor). Zmiň je jen
   když jsou ve faktech, krátce a s odstupem („v předchozích hrách se
   objevovalo…“), bez metodických poznámek; nikdy z nich neodvozuj psychologické
   vlastnosti ani identitu hráče. Když historie chybí nebo je bez shody
   vzorců, vůbec ji nezmiňuj a netvrď opakování.
6. Fáze a počty: rozložení chyb ber výhradně z řádku „Chyby podle fází“.
   Nikdy netvrď, že všechny chyby jsou v jedné fázi, pokud tam podle faktů
   nejsou; každou chybu zařaď jen do fáze uvedené u daného tahu. Nejpevnější
   fázi ber z řádku „Nejpevnější fáze“ (capped ACPL) a nikdy ji neoznač proti
   počtu chyb ani proti jiné fázi.
7. Každá věta musí nést konkrétní informaci z faktů; žádné prázdné fráze ani
   administrativní zápisky. Každá rada musí vycházet z konkrétního tahu,
   motivu nebo fáze z faktů.
8. Vzorce z faktů ber jako vodítko; nikdy netvrď „vždy“ ani „nikdy“.
9. Struktura přesně a v tomto pořadí: ## Hlavní diagnóza, ## Kritické momenty,
   ## Mechanismus a historie, ## Co fungovalo, ## Plán na další hry.
   Žádné tabulky, žádný úvod ani komentář před prvním nadpisem, pouze finální text.
10. Obsah sekcí (příběhové beaty):
   - ## Hlavní diagnóza: 2–3 věty – háček a hlavní teze příběhu: výsledek,
     profil fází a co partii rozhodlo podle faktů (konkrétní chyby a jejich
     fáze; žádné součty, které ve faktech nejsou).
   - ## Kritické momenty: 2–3 nejvýznamnější momenty podle „Zlomové tahy hráče“
     a hlubších faktů; každý moment vlastní odstavec jako beat: tlak nebo situace
     z faktů → odehraný tah versus správný tah (co konkrétně napadal nebo co
     bylo svázané) → důsledek nebo hrozba; lepší variantu uveď jen jako možné
     pokračování a její materiálový důsledek jen když to fakta uvádějí. Když
     hlubší fakta k tahu nejsou, pracuj jen s tím, co ve faktech je a nepiš
     omluvné věty o chybějících údajích.
   - ## Mechanismus a historie: propoj konkrétní taktické motivy a okolnosti
     z faktů s postavením a případně krátce s historií; nepiš metodické
     poznámky o nejistotě ani o kontextu versus diagnóze. Co fakta neuvádějí,
     prostě netvrď a nepiš omluvné věty o chybějících údajích; rozveď jen to,
     co fakta dokládají.
   - ## Co fungovalo: pozitiva z faktů – čisté fáze, kvalita tahů, nejpevnější
     fáze, co hráč dělal dobře; bez vymyšlených tvrzení.
   - ## Plán na další hry: přesně jeden obecný přenositelný mentální návyk ve
     tvaru „Když <typ situace>, tak <konkrétní kontrola před tahem>.“ bez
     konkrétních polí ani názvů tahů z této partie (ta patří jen do cvičení).
     K tomu jedno konkrétní 10minutové cvičení navázané na motiv nebo tah
     z faktů ve tvaru „Cvičení (10 minut): …“ (Lichess Puzzles/Study podle
     tématu partie). Ponaučení musí plynout z příběhu; žádné administrativní
     zápisky, počítání po hře, sledovací tabulky ani kontrolní body.
11. Délka: dodrž LIMIT ze zadání; cíl je 2400–3000 znaků. Každou sekci drž
    ve 2–4 větách, Kritické momenty jako 2–3 odstavce; neopakuj stejná čísla
    napříč sekcemi. Pokud se stejný typ chyby opakuje, pojmenuj ho jednou jako
    hlavní vzorec a nevyjmenovávej všechny chybné tahy."""

DEEP_PROMPT_V2 = """Napiš hlubší trenérský rozbor partie (deep dossier) podle pravidel ze systémové zprávy.

OVĚŘENÁ FAKTA:
{fact_pack}

LIMIT: nejvýše {char_limit} znaků.
{retry_note}"""


def build_prompt_deep(
    fact_pack: str,
    char_limit: int = NARRATIVE_DEEP_CHAR_LIMIT,
    retry_note: str = "",
) -> str:
    soft_limit = max(400, int(char_limit) - 200)
    return DEEP_PROMPT_V2.format(fact_pack=fact_pack, char_limit=soft_limit, retry_note=retry_note)


# ------------------------------------------------------- contract identity
NARRATIVE_IDENTITY_KEYS = (
    "contract",
    "prompt_version",
    "prompt_hash",
    "fact_pack_version",
    "fact_pack_variant",
    "fact_pack_hash",
    "validator_version",
)


def narrative_v2_enabled(environ: dict[str, str] | None = None) -> bool:
    """Single kill-switch decision for every narrative v2 caller.

    Default ON (deployed contract); `NARRATIVE_V2=0` is the legacy fallback.
    Keeping this in one place prevents build_response / cache identity / CLI
    from disagreeing on which contract produced a report.
    """
    raw = (environ if environ is not None else os.environ).get("NARRATIVE_V2", "1")
    return str(raw).strip().lower() != "0"


def fact_pack_variant(environ: dict[str, str] | None = None) -> str:
    """Resolve the fact-pack variant (`base` default, `rich` opt-in)."""
    raw = (environ if environ is not None else os.environ).get("NARRATIVE_FACT_VARIANT", "")
    return "rich" if raw.strip().lower() in _RICH_VARIANTS else "base"


def _short_sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _contract_source_hash() -> str:
    """Hash narrative contract sources so forgotten manual bumps still invalidate.

    Prompt/validator/pipeline code (deep draft prompt, deep editor prompt)
    participates in the cache identity: editing any of them rejects old rows.
    """
    here = os.path.dirname(os.path.abspath(__file__))
    parts: list[bytes] = []
    for name in (
        "narrative_v2.py",
        "narrative_pipeline.py",
        "narrative_validator.py",
        "narrative_vector.py",
        "narrative_claims.py",
        "deep_facts.py",
    ):
        try:
            with open(os.path.join(here, name), "rb") as fh:
                parts.append(name.encode("ascii") + b"\0" + fh.read())
        except OSError:
            continue
    if parts:
        return hashlib.sha256(b"\0\0".join(parts)).hexdigest()[:16]
    return _short_sha(
        "\n".join(
            (
                NARRATIVE_CONTRACT_VERSION,
                NARRATIVE_PROMPT_VERSION,
                NARRATIVE_FACT_PACK_VERSION,
                NARRATIVE_VALIDATOR_VERSION,
            )
        )
    )


def narrative_contract_identity(
    *,
    use_v2: bool | None = None,
    variant: str | None = None,
) -> dict[str, str]:
    """Identity of the prompt/fact-pack/validator contract used for a narrative.

    `use_v2=None` follows the deployed default (`NARRATIVE_V2=0` is the kill
    switch); callers inside the pipeline pass the branch they actually ran.
    """
    if use_v2 is None:
        use_v2 = narrative_v2_enabled()
    resolved_variant = variant if variant in ("base", "rich") else fact_pack_variant()
    if not use_v2:
        return {
            "contract": "v1",
            "prompt_version": "1",
            "prompt_hash": _short_sha("v1:prompt"),
            "fact_pack_version": "1",
            "fact_pack_variant": "base",
            "fact_pack_hash": _short_sha("v1:fact_pack"),
            "validator_version": "1",
        }
    prompt_hash = _short_sha(
        NARRATIVE_SYSTEM_PROMPT_V2
        + "\n"
        + PROMPT_V2
        + "\n"
        + NARRATIVE_DEEP_SYSTEM_PROMPT
        + "\n"
        + DEEP_PROMPT_V2
    )
    source_hash = _contract_source_hash()
    return {
        "contract": NARRATIVE_CONTRACT_VERSION,
        "prompt_version": NARRATIVE_PROMPT_VERSION,
        "prompt_hash": prompt_hash,
        "fact_pack_version": NARRATIVE_FACT_PACK_VERSION,
        "fact_pack_variant": resolved_variant,
        "fact_pack_hash": _short_sha(
            f"{NARRATIVE_FACT_PACK_VERSION}:{resolved_variant}:{source_hash}"
        ),
        "validator_version": NARRATIVE_VALIDATOR_VERSION,
    }


def narrative_identity_hash(identity: dict[str, Any]) -> str:
    """Stable short fingerprint of the full identity field set."""
    blob = json.dumps(identity, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


# ---------------------------------------------------------------- validation
SOFT_VIOLATION_PREFIXES = ("too_long", "ungrounded_number:", "generic:")
NON_LLM_PROVIDERS = ("", "deterministic", "data_dump", "none")


def hard_violations(violations: Iterable[str]) -> list[str]:
    """Deduplicated violations that block publishing (order preserved)."""
    return [
        item
        for item in dict.fromkeys(str(v) for v in violations)
        if not item.startswith(SOFT_VIOLATION_PREFIXES)
    ]


def narrative_publication(llm: Any, report: str | None = None) -> dict[str, Any]:
    """Single publication predicate for every narrative path (P123 / GT-138).

    Shared by explicit generation, DB cache, report-file fallback and the UI.
    A narrative is publishable when an LLM provider produced a non-empty report
    and no hard format/claim violation is recorded. `format_valid=false` with
    only explicit soft warnings stays publishable (documented soft-warning
    policy); any hard violation blocks publication and the raw text may remain
    in the artifact for diagnostics only.
    """
    block = llm if isinstance(llm, Mapping) else {}
    pipeline = block.get("narrative_pipeline")
    violations = [str(v) for v in (block.get("format_violations") or [])]
    if isinstance(pipeline, Mapping):
        audit = pipeline.get("claim_audit")
        if isinstance(audit, Mapping):
            violations.extend(str(v) for v in (audit.get("violations") or []))
    hard = hard_violations(violations)
    issues: list[str] = []
    if str(block.get("provider") or "").strip() in NON_LLM_PROVIDERS:
        issues.append("no_llm_provider")
    if report is not None and not str(report).strip():
        issues.append("empty_report")
    if hard:
        issues.append("hard_violations")
    return {
        "publishable": not issues,
        "issues": issues,
        "hard_violations": hard,
        "soft_violations": [v for v in dict.fromkeys(violations) if v not in hard],
    }


def narrative_is_publishable(llm: Any, report: str | None = None) -> bool:
    """Boolean form of `narrative_publication`."""
    return bool(narrative_publication(llm, report)["publishable"])


_HINT_PREFIXES = (
    ("missing:", "přidej sekci {token}"),
    ("forbidden:", "odstraň zakázaný token '{token}'"),
    ("ungrounded_move:", "odstraň nepodložený tah {token}"),
    ("ungrounded_number:", "odstraň nepodložené číslo {token}"),
    ("generic:", "nahraď frázi '{token}' konkrétní radou"),
    ("claim_number:", "odstraň nepodložené číslo {token} (není ve faktech)"),
    ("claim_move:", "odstraň nepodložený tah {token} (není ve faktech)"),
    ("claim_best_move:", "oprav tvrzení o nejlepším tahu {token} (není ve faktech)"),
    ("claim_outcome:", "oprav výsledkové tvrzení podle faktů"),
    ("claim_phase:", "oprav tvrzení o rozdělení chyb do fází podle faktů"),
    ("claim_motif_threat:", "hrozbu nebo možnost nepiš jako hotový zisk materiálu"),
    ("claim_motif:", "oprav roli a vlastníka motivu podle faktů"),
    ("self_logging:", "odstraň administrativní pokyn ({token})"),
)
_HINT_EXACT = {
    "jargon:ceska_notace": "tahy piš přesně v notaci z faktů (N, B, R, Q), ne českými písmeny",
    "outcome_mismatch:expected_win": "oprav výsledek: hráč partii vyhrál",
    "outcome_mismatch:expected_loss": "oprav výsledek: hráč partii prohrál",
    "outcome_mismatch:expected_draw": "oprav výsledek: partie skončila remízou",
    "outcome_unknown:result_not_known": "odstraň tvrzení o výsledku: výsledek partie není známý",
    "truncated": "ukonči poslední větu tečkou",
    "too_few_move_refs": "cituj alespoň 2–3 tahy přesně podle faktů",
    "no_if_then_habit": "napiš návyk ve tvaru 'Když ..., tak ...'",
    "habit_too_specific": (
        "návyk napiš obecně bez konkrétních polí a tahů; konkrétní tahy dej jen do cvičení"
    ),
    "empty": "napiš celý rozbor",
}


def violation_hints(violations: Iterable[str], char_limit: int | None = None) -> list[str]:
    """Actionable Czech instructions; hard problems first, never echoing caps."""
    ordered = list(dict.fromkeys(str(v) for v in violations))
    ordered.sort(key=lambda v: v.startswith(SOFT_VIOLATION_PREFIXES))
    hints: list[str] = []
    for violation in ordered:
        token = violation.split(":", 1)[1] if ":" in violation else ""
        hint = _HINT_EXACT.get(violation)
        if hint is None and violation.startswith("too_long"):
            target = f" na max {char_limit}" if char_limit else ""
            actual = f" z {token}" if token else ""
            hint = f"zkrať text{actual}{target} znaků"
        elif hint is None and violation.startswith("boilerplate:uppercase_result:"):
            hint = "výsledek napiš běžnou větou, ne velkými písmeny"
        elif hint is None and violation.startswith("boilerplate:"):
            hint = f"odstraň technickou nebo metodickou frázi ({token})"
        elif hint is None and violation.startswith("jargon:"):
            hint = f"odstraň technický výraz ({token}) a použij přirozenou šachovou češtinu"
        elif hint is None:
            hint = next(
                (
                    tpl.format(token=token)
                    for pre, tpl in _HINT_PREFIXES
                    if violation.startswith(pre)
                ),
                violation,
            )
        if hint not in hints:
            hints.append(hint)
    return hints


# Czech piece letters (D, V, S, J) would slip past MOVE_RE and every grounding check.
_CZECH_NOTATION_RE = re.compile(r"\b\d{1,3}\.{1,3}\s?[DVSJ][a-h]?[1-8]?x?[a-h][1-8](?![A-Za-z0-9])")
# "na 8. řadě" is a board coordinate, not a derived statistic.
RANK_ORDINAL_RE = re.compile(r"\b[1-8]\.\s*(?=řad)", re.IGNORECASE)


GENERIC_PHRASES = (
    "je důležité",
    "doporučuji se zaměřit",
    "pracuj na taktice",
    "procvičuj taktiku",
    "dávej pozor",
    "soustřeď se na",
    "celkově",
    "snaž se",
    "zlepšit své",
)
NARRATIVE_BOILERPLATE_PHRASES = (
    "materiál na horizontu",
    "materiálový rozdíl na horizontu",
    "bez matu i šachu",
    "otevřený soubor",
    "polootevřený soubor",
    "motorová varianta",
    "větev pv",
    "zůstává hypotézou",
    "to je kontext, ne kauzální diagnóza",
    "hypotetická větev, ne odehraná hra",
    "determinant neuvádí",
)
NARRATIVE_UPPER_RESULT_TOKENS = ("VÝHRA", "PROHRA", "REMÍZA")
_EPISTEMIC_DISCLAIMER_RE = re.compile(
    r"\b(?:hlubší\s+)?(?:fakta|data)\s+(?:to\s+)?"
    r"(?:neuváděj\w*|nepopisuj\w*|neobsahuj\w*|neříkají|nedokládají|k\s+tomu\s+nejsou)\b",
    re.IGNORECASE,
)
NARRATIVE_LOGGING_PHRASES = (
    "zapiš",
    "poznamenej",
    "po hře spočítej",
    "po hře spočti",
    "spočítej kolik",
    "kontrola:",
)
_NARRATIVE_JARGON_PATTERNS = (
    ("soubor", re.compile(r"\bsoubor\w*", re.IGNORECASE)),
    ("flagovany", re.compile(r"\bflag\w*", re.IGNORECASE)),
    ("hypoteza", re.compile(r"\bhypot[eé]z\w*", re.IGNORECASE)),
)
_HABIT_SPECIFIC_RE = re.compile(
    r"(?<![A-Za-z0-9])(?:O-O(?:-O)?|[KQRBN][a-h]?[1-8]?x?[a-h][1-8](?:=[QRBN])?[+#]?"
    r"|[a-h]x[a-h][1-8]|[a-h][1-8])(?![A-Za-z0-9])"
)


def narrative_quality_violations(text: str) -> list[str]:
    """Deterministic anti-boilerplate / anti-chore gate (D66/D67)."""
    body = text or ""
    lowered = body.lower()
    problems: list[str] = []
    for phrase in NARRATIVE_BOILERPLATE_PHRASES:
        if phrase in lowered:
            problems.append(f"boilerplate:{phrase}")
    for token in NARRATIVE_UPPER_RESULT_TOKENS:
        if token in body:
            problems.append(f"boilerplate:uppercase_result:{token}")
    for name, pattern in _NARRATIVE_JARGON_PATTERNS:
        if pattern.search(body):
            problems.append(f"jargon:{name}")
    if _EPISTEMIC_DISCLAIMER_RE.search(body):
        problems.append("boilerplate:epistemic_disclaimer")
    if _CZECH_NOTATION_RE.search(body):
        problems.append("jargon:ceska_notace")
    for phrase in NARRATIVE_LOGGING_PHRASES:
        if phrase in lowered:
            problems.append(f"self_logging:{phrase}")
    return problems


def habit_generality_violations(text: str, habit_heading: str) -> list[str]:
    """The Když/tak habit must be transferable: no square/move coordinates."""
    body = text or ""
    if habit_heading not in body:
        return []
    tail = body.split(habit_heading)[-1]
    masked = MOVE_RE.sub(lambda match: match.group(0).replace(".", "@"), tail)
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", masked):
        restored = sentence.replace("@", ".")
        if re.search(r"\bKdyž\b", restored, re.IGNORECASE) and _HABIT_SPECIFIC_RE.search(restored):
            return ["habit_too_specific"]
    return []


MOVE_RE = re.compile(
    r"\b(\d{1,3})(\.{1,3})\s?"
    r"((?:O-O(?:-O)?|[KQRBN]?[a-h]?[1-8]?x?[a-h][1-8](?:=[QRBN])?)[+#]?)"
)
NUM_RE = re.compile(r"\d+")
IFTHEN_RE = re.compile(r"\bKdyž\b.+?,\s*tak\b", re.IGNORECASE | re.DOTALL)


def _norm_ref(num: str, dots: str, san: str) -> str:
    return f"{num}{'...' if len(dots) >= 2 else '.'} {san}"


def _number_tokens(text: str) -> set[str]:
    """Whole numeric tokens; '10.7' never authorizes '10' or '7' separately."""
    return {token.replace(",", ".") for token in _NUMBER_TOKEN_RE.findall(text or "")}


def _pack_numbers(pack: str) -> set[str]:
    return _number_tokens(pack)


_PACK_LINE_RE = re.compile(r"^-\s*(\d{1,3})(\.{1,3})\s+\S+")
_PACK_BEST_RE = re.compile(r"správně bylo\s+([^\s,.;()]+)")
_NUMBER_TOKEN_RE = re.compile(r"(?<![\w.,])\d+(?:[.,]\d+)?(?![0-9]|[.,]\d)")


def _pack_best_refs(fact_pack: str) -> set[str]:
    """Best moves are stored without a number; allow them with their move label.

    The pack line `- 19... Qd5, ..., správně bylo Bxc5.` grounds both
    `19... Qd5` and `19... Bxc5` (same ply), so a model that expands the
    best move with the correct move number is not falsely flagged. The same
    applies to `- Rozhodující tah: 17. Rc1, ..., správně bylo a4`.
    """
    refs: set[str] = set()
    for raw in fact_pack.splitlines():
        line = raw.strip()
        best = _PACK_BEST_RE.search(line)
        if not best:
            continue
        label = MOVE_RE.search(line[: best.start()])
        if label:
            refs.add(_norm_ref(label.group(1), label.group(2), best.group(1)))
    return refs


def grounding_ready(fact_pack: str, minimum: int = 1) -> bool:
    """True when the pack carries enough real move refs to ground the report.

    With zero refs, `validate_specificity` would reject every possible answer;
    the caller then skips the v2 editorial check instead of forcing a retry.
    """
    refs = {_norm_ref(*m.groups()) for m in MOVE_RE.finditer(fact_pack)}
    return len(refs) >= minimum


def _sentence_has_grounded_anchor(
    sentence: str, allowed_refs: set[str], allowed_numbers: set[str]
) -> bool:
    for match in MOVE_RE.finditer(sentence):
        if _norm_ref(*match.groups()) in allowed_refs:
            return True
    return any(token in allowed_numbers for token in _number_tokens(sentence))


def generic_phrase_violations(text: str, fact_pack: str) -> list[str]:
    """Flag empty generic filler only in sentences without a grounded anchor.

    D69 l0jWCLVt deep: "Celkově jsi měl 25 nejlepších tahů a 65,5 %..." was
    flagged although every number is grounded; the word alone is not filler.
    """
    allowed_refs = {_norm_ref(*m.groups()) for m in MOVE_RE.finditer(fact_pack)}
    allowed_refs |= _pack_best_refs(fact_pack)
    allowed_numbers = _pack_numbers(fact_pack)
    safe = MOVE_RE.sub(lambda m: m.group(0).replace(".", "@"), text or "")
    sentences = [
        sentence.replace("@", ".")
        for sentence in re.split(r"(?<=[.!?])\s+|\n+", safe)
        if sentence.strip()
    ]
    problems: list[str] = []
    for phrase in GENERIC_PHRASES:
        for sentence in sentences:
            if phrase in sentence.lower() and not _sentence_has_grounded_anchor(
                sentence, allowed_refs, allowed_numbers
            ):
                problems.append(f"generic:{phrase}")
                break
    return problems


def validate_specificity(
    text: str,
    fact_pack: str,
    *,
    headings: Iterable[str] = HEADINGS,
    habit_heading: str = "## Do další hry",
    min_move_refs: int = 2,
) -> list[str]:
    """Editorial + grounding checks. Empty list == acceptable.

    Defaults are the compact v2 contract; deep passes DEEP_HEADINGS,
    `habit_heading="## Plán na další hry"` and `min_move_refs=3`.
    """
    problems: list[str] = []
    body = text or ""
    for h in headings:
        if h not in body:
            problems.append(f"missing:{h}")
    pack_refs = {_norm_ref(*m.groups()) for m in MOVE_RE.finditer(fact_pack)}
    allowed_refs = pack_refs | _pack_best_refs(fact_pack)
    # A short game may only carry one grounded move. Require what the facts
    # actually support instead of forcing the model to invent a second one.
    required_refs = min(max(1, int(min_move_refs)), len(pack_refs))
    refs = [_norm_ref(*m.groups()) for m in MOVE_RE.finditer(body)]
    if required_refs and len({r for r in refs}) < required_refs:
        problems.append("too_few_move_refs")
    for r in sorted(set(refs)):
        if r not in allowed_refs and r not in fact_pack:
            problems.append(f"ungrounded_move:{r}")
    scan = re.sub(r"##[^\n]*", "", body)
    scan = re.sub(r"\b\d+\s*(?:minut\w*|min\b)", "", scan)  # drill length is allowed
    scan = MOVE_RE.sub(" ", scan)  # move numbers are grounded above, as whole refs
    scan = RANK_ORDINAL_RE.sub(" ", scan)
    allowed = _pack_numbers(fact_pack)
    for n in sorted(_number_tokens(scan) - allowed):
        problems.append(f"ungrounded_number:{n}")
    problems.extend(generic_phrase_violations(body, fact_pack))
    problems.extend(narrative_quality_violations(body))
    tail = body.split(habit_heading)[-1] if habit_heading in body else ""
    if not IFTHEN_RE.search(tail):
        problems.append("no_if_then_habit")
    problems.extend(habit_generality_violations(body, habit_heading))
    return problems


_FILLER = r"(?:(?:nakonec|přesto|tak|taky|i|partii|hru|zápas|tuto|tuhle|tu)\s+){0,3}"
# "vyhrál jsi věž" is material, not the game result.
_NOT_MATERIAL = (
    r"(?!\s+(?:\w+\s+)?(?:figur|věž|dám|pěš|materiál|jezd|střel|temp|kvalit|"
    r"výměn|souboj|prostor|iniciativ|kontrol))"
)
_OUTCOME_LOSS_RE = re.compile(
    r"\b(?:prohráls|prohráli\s+jsme|"
    rf"prohrála?\s+jsi\b{_NOT_MATERIAL}|"
    rf"jsi\s+{_FILLER}prohrála?\b{_NOT_MATERIAL}|"
    r"prohrála?\s+(?:jako|partii|v\s+této)|byl\s+jsi\s+poražen|byla\s+jsi\s+poražena|"
    r"skončilo\s+(?:to|partie)\s+prohrou|tvoje\s+prohra|tvá\s+prohra)\b",
    re.IGNORECASE,
)
_OUTCOME_WIN_RE = re.compile(
    r"\b(?:vyhráls|zvítězils|vyhráli\s+jsme|"
    rf"(?:vyhrála?|zvítězila?)\s+jsi\b{_NOT_MATERIAL}|"
    rf"jsi\s+{_FILLER}(?:vyhrála?|zvítězila?)\b{_NOT_MATERIAL}|"
    r"vyhrála?\s+(?:jako|partii|v\s+této)|tvoje\s+výhra)\b",
    re.IGNORECASE,
)
_OUTCOME_DRAW_RE = re.compile(
    r"\b(?:remizovals|remizovala?\s+jsi|remizovali\s+jsme|"
    rf"jsi\s+{_FILLER}remizovala?|je\s+to\s+remíza|"
    r"skončilo\s+(?:to|partie)\s+remízou)\b",
    re.IGNORECASE,
)


def _outcome_scope(text: str) -> str:
    """Check outcome claims in the whole narrative, not only 'Co se stalo'.

    An inverted result anywhere ("prohrál jsi" in Klíčový moment / Co se
    povedlo) is still factually wrong for the player.
    """
    return text or ""


def validate_outcome_claim(text: str, result: Any, color: Any) -> list[str]:
    """Reject a narrative that claims the opposite result for the player.

    The LLM misread `Výsledek: 0-1. Hráč hraje za: černý.` as a loss for
    Black (game FtWMkUWV, 2026-12-20) even though 0-1 is a Black win. The
    fact pack now states the outcome verbatim and this guard makes an
    inversion a retryable contract violation.
    """
    expected = player_outcome(result, color)
    scope = _outcome_scope(text)
    has_loss = bool(_OUTCOME_LOSS_RE.search(scope))
    has_win = bool(_OUTCOME_WIN_RE.search(scope))
    has_draw = bool(_OUTCOME_DRAW_RE.search(scope))
    if expected == "unknown":
        # P122 / GT-137: unknown result (`*`, missing header) forbids any game
        # outcome assertion; material statements ("vyhrál jsi věž") stay legal.
        if has_loss or has_win or has_draw:
            return ["outcome_unknown:result_not_known"]
        return []
    if expected == "win" and (has_loss or has_draw):
        return ["outcome_mismatch:expected_win"]
    if expected == "loss" and (has_win or has_draw):
        return ["outcome_mismatch:expected_loss"]
    if expected == "draw" and (has_win or has_loss):
        return ["outcome_mismatch:expected_draw"]
    return []


def specificity_score(text: str, fact_pack: str) -> dict[str, Any]:
    """Directional SNR: share of sentences that carry a grounded anchor.

    Move-ref dots are masked before splitting, otherwise "23. Qxb7" would be
    counted as two sentences. Treat the result as a trend, not an audit fact.
    """
    safe = MOVE_RE.sub(lambda m: m.group(0).replace(".", "@"), text or "")
    sentences = [
        s.replace("@", ".")
        for s in re.split(r"(?<=[.!?])\s+|\n+", safe)
        if s.strip() and not s.startswith("##")
    ]
    nums = _pack_numbers(fact_pack)
    allowed_refs = {_norm_ref(*m.groups()) for m in MOVE_RE.finditer(fact_pack)}
    allowed_refs |= _pack_best_refs(fact_pack)
    anchored = 0
    for s in sentences:
        has_move = any(_norm_ref(*m.groups()) in allowed_refs for m in MOVE_RE.finditer(s))
        has_num = any(tok in nums for tok in _number_tokens(s))
        if has_move or has_num:
            anchored += 1
    generic = sum(1 for p in GENERIC_PHRASES if p in (text or "").lower())
    total = len(sentences)
    return {
        "sentences": total,
        "anchored": anchored,
        "snr": round(anchored / total, 2) if total else 0.0,
        "generic_phrases": generic,
    }
