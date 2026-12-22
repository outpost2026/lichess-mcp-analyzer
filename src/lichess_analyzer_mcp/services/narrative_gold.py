"""Research-informed gold-set narrative prompt (experimental, versioned).

This does not replace the production v2 prompt. It extends the existing v2
system contract with clear coaching-pedagogy and grounded-generation rules for
the approved gold-set evaluation.
"""

from __future__ import annotations

import hashlib
from typing import Any

from lichess_analyzer_mcp.services.narrative_v2 import (
    NARRATIVE_PROMPT_VERSION,
    NARRATIVE_SYSTEM_PROMPT_V2,
    build_prompt_v2,
)

GOLD_NARRATIVE_PROMPT_VERSION = "gold-v1"
GOLD_V2_PROMPT_VERSION = "gold-v2"
GOLD_V3_PROMPT_VERSION = "gold-v3"
BASE_NARRATIVE_PROMPT_VERSION = "base-v2"
PROMPT_VARIANTS = (
    GOLD_NARRATIVE_PROMPT_VERSION,
    GOLD_V2_PROMPT_VERSION,
    GOLD_V3_PROMPT_VERSION,
    BASE_NARRATIVE_PROMPT_VERSION,
)

GOLD_RESEARCH_ADDENDUM = """DOPLŇUJÍCÍ PRAVIDLA PRO HODNOCENÍ GOLD SETU (gold-v1):
A. Hlavní mechanismus: vyber jeden nejdůležitější vzorec nebo rozhodnutí.
   V „Klíčovém momentu“ vysvětli nejvýše dva konkrétní tahy, které spolu
   souvisí. Ostatní flagy vynech, pokud nepodporují hlavní bod.
B. Pozorovatelné chování: v „Co se povedlo“ chval konkrétní rozhodnutí nebo
   postup, který lze na partii ukázat. Nehodnoť osobnost, talent ani obecnou
   úroveň hráče.
C. Přenos do hry: v „Do další hry“ dej jednu rozpoznatelnou spouštěcí
   situaci, jednu kontrolní otázku při tahu a jedno opakovatelné cvičení
   (10 minut) s okamžitou možností ověřit správnost. Nestačí „hraj víc“ ani
   obecné povzbuzení.
D. Důkazní kázeň: každý konkrétní tah, číslo, fáze, motiv nebo tvrzení o příčině
   musí být přímo ve faktech. Nevytvářej nová pole, figury, hrozby, motivy,
   procenta ani kauzální řetězce. Když mechanismus ve faktech není, přiznej
   mezeru jednou větou a pokračuj.
E. Hypotéza vs. fakt: pattern a opakovaný motiv jsou hypotézy z jedné partie,
   ne potvrzený návyk. Nepoužívej „vždy“, „nikdy“, „určitě“ ani osobní diagnózu.
F. PV vs. partie: „Pokračování nejlepšího tahu“ a „Po zahrání“ jsou motorové
   větve, ne skutečný průběh partie. Nepřipisuj je soupeři jako odehrané tahy.
G. Klidný coaching: krátké věty, aktivní rod, žádné osobnostní soudy, žádné
   nadšení bez důvodu a žádná falešná jistota. Piš česky pro hráče 1200–1800 Elo.
H. Pokud fakta obsahují varování k ACPL nebo chybějící data, respektuj ho a
   nestav na něm hodnocení výkonu."""

GOLD_NARRATIVE_SYSTEM_PROMPT = NARRATIVE_SYSTEM_PROMPT_V2 + "\n\n" + GOLD_RESEARCH_ADDENDUM

GOLD_V2_ADDENDUM = """DODATKOVÁ PRAVIDLA PRO gold-v2 (lekce z měření na zlaté sadě):
I. Čísla a pořadí: nikdy netvrď, že některý tah je „největší propad“, „největší
   chyba“ ani jiné pořadí, pokud to není doslova ve faktech. Zlomové tahy jsou
   ve faktech seřazené; nečti z pořadí víc, než co tam stojí. Souhrnný rozsah
   procent (např. „z 75 % na 0 %“) použij jen tehdy, když obě čísla patří ke
   stejnému tahu; jinak cituj každý tah zvlášť.
J. Přesná atribuce tahu a PV: motorová větev začíná tahem, u kterého je uvedená,
   a čísly tahů z faktů. Neposouvej první tah větve, nevynechávej mezitahy a
   nepřipojuj větvi z jednoho tahu k jinému. „Pokračování nejlepšího tahu“ patří
   k danému zlomovému tahu; „Po zahrání“ je průběh po zahraném tahu. Slovo
   „správně“ se váže jen k tahu, u kterého je ve faktech uvedené; netvrď, že
   stejná oprava platí i po jiném tahu, pokud to u něj není napsané. Když si
   nejsi jistý, větvi necituj vůbec a přiznej mezeru.
K. Klasifikace tahu: SAN nese druh figury (N jezdec, B střelec, R věž, Q dáma,
   K král; pěšcový tah písmeno nemá). Pěšcové braní (např. dxc6) nikdy neoznačuj
   jako výměnu figury ani tah figurou; nebraní (např. Ng3) nikdy neoznačuj jako
   „nejlepší braní“. Netvrď zisk, ztrátu ani návrat materiálu, pokud to není ve
   faktech.
L. Kauzalita a psychologie: nepřidávej mentální stavy, úmysly, časový stres,
   únavu ani „co hráč přehlédl“, pokud to není ve faktech výslovně jako
   hypotéza; i tehdy použij přesně slovo hypotéza. Místo vymyšlené příčiny napiš
   jednou větou, že mechanismus ve faktech není, a pokračuj.
M. Fáze a ACPL: porovnávej jen počty chyb a ACPL doslova z řádku „Profil fází“.
   „Nejpevnější fáze“ neznamená fázi bez chyb. Je-li ve faktech varování
   k ACPL, nepoužívej ACPL k hodnocení úrovně ani výkonu v žádné části včetně
   „Co se povedlo“.
N. Koučovský standard: piš jako trenér, který z jedné partie vytahuje přenositelné
   rozhodovací pravidlo. Pojmenuj rozhodovací okamžik, uveď jen fakta z packu,
   a v „Do další hry“ dej kontrolní otázku a cvičení, které hráč zvládne bez
   motoru. Nejsi komentátor partie ani autor učebnice: nevysvětluj obecné
   šachové principy, které ve faktech nejsou.
O. Před odesláním zkontroluj každou větu: každý tah, číslo, procento, fáze,
   figura a příčina musí být doslova ve faktech; co tam není, smaž nebo nahraď
   větou o mezeře. Cvičení musí používat jen pozici a tahy uvedené ve faktech.
P. Dva ukotvené tahy: v celém textu uveď alespoň dva různé tahy v plném tvaru
   s číslem tahu přesně jako ve faktech (např. „20... Kf8“); samotné „Kg7“ bez
   čísla tahu se nepočítá. Každý připomenutý tah napiš stejným tvarem jako
   ve faktech."""

GOLD_V2_SYSTEM_PROMPT = GOLD_NARRATIVE_SYSTEM_PROMPT + "\n\n" + GOLD_V2_ADDENDUM

GOLD_V3_ADDENDUM = """DODATKOVÁ PRAVIDLA PRO gold-v3 (využití pozitivních faktů a čisté partie):
Q. Čistá partie: když ve faktech není žádný flagovaný tah ani zlomový tah,
   netvrď, že „fakta neobsahují zápis/průběh partie“. V „Klíčovém momentu“ napiš,
   že žádný flagovaný problém nebyl zaznamenán, a opři text o fakta, která tam
   jsou (výsledek, profil fází, fáze bez zaznamenané chyby, Tvoje tahy).
R. Pozitivní fakta: jestliže fakta uvádějí „Tvoje tahy“ nebo „Fáze bez
   zaznamenané chyby“, použij je v „Co se povedlo“ konkrétně s čísly z faktů;
   nevynechávej je a netvrď, že žádný povedený tah nelze určit, když je tam
   počet nejlepších či dobrých tahů.
S. Přesná šablona návyku: věta v „Do další hry“ musí obsahovat přesně „Když …,
   tak …“; tvary bez „, tak“ (např. „Když …, ověř si…“) jsou neplatné.
   Nepoužívej cvičení na témata, která nejsou v partie (např. zápis výsledku),
   když fakta nabízejí konkrétní tah, profil fází nebo čistou fázi."""

GOLD_V3_SYSTEM_PROMPT = GOLD_V2_SYSTEM_PROMPT + "\n\n" + GOLD_V3_ADDENDUM


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def gold_prompt_identity() -> dict[str, str]:
    """Version and hashes of the experimental gold-set prompt contract."""
    return {
        "prompt_version": GOLD_NARRATIVE_PROMPT_VERSION,
        "base_prompt_version": NARRATIVE_PROMPT_VERSION,
        "prompt_hash": _sha(GOLD_NARRATIVE_SYSTEM_PROMPT),
    }


def build_gold_prompt(fact_pack: str, char_limit: int = 1600, retry_note: str = "") -> str:
    """User prompt for the gold-set generator; same soft-limit policy as v2."""
    return build_prompt_v2(fact_pack, char_limit, retry_note)


def prompt_contract(variant: str = GOLD_NARRATIVE_PROMPT_VERSION) -> dict[str, Any]:
    """Return prompt identity + system text for a named experimental variant."""
    if variant == GOLD_NARRATIVE_PROMPT_VERSION:
        return {
            **gold_prompt_identity(),
            "system_prompt": GOLD_NARRATIVE_SYSTEM_PROMPT,
        }
    if variant == GOLD_V2_PROMPT_VERSION:
        return {
            "prompt_version": GOLD_V2_PROMPT_VERSION,
            "base_prompt_version": NARRATIVE_PROMPT_VERSION,
            "prompt_hash": _sha(GOLD_V2_SYSTEM_PROMPT),
            "system_prompt": GOLD_V2_SYSTEM_PROMPT,
        }
    if variant == GOLD_V3_PROMPT_VERSION:
        return {
            "prompt_version": GOLD_V3_PROMPT_VERSION,
            "base_prompt_version": NARRATIVE_PROMPT_VERSION,
            "prompt_hash": _sha(GOLD_V3_SYSTEM_PROMPT),
            "system_prompt": GOLD_V3_SYSTEM_PROMPT,
        }
    if variant == BASE_NARRATIVE_PROMPT_VERSION:
        return {
            "prompt_version": BASE_NARRATIVE_PROMPT_VERSION,
            "base_prompt_version": NARRATIVE_PROMPT_VERSION,
            "prompt_hash": _sha(NARRATIVE_SYSTEM_PROMPT_V2),
            "system_prompt": NARRATIVE_SYSTEM_PROMPT_V2,
        }
    raise ValueError(f"unknown prompt variant {variant!r}")


def build_prompt_for_variant(
    fact_pack: str,
    char_limit: int = 1600,
    retry_note: str = "",
    *,
    variant: str = GOLD_NARRATIVE_PROMPT_VERSION,
) -> str:
    if variant not in PROMPT_VARIANTS:
        raise ValueError(f"unknown prompt variant {variant!r}")
    return build_prompt_v2(fact_pack, char_limit, retry_note)


def gold_prompt_metadata() -> dict[str, Any]:
    """Small JSON-safe metadata block for request/submission manifests."""
    identity = gold_prompt_identity()
    return {
        **identity,
        "system_prompt": GOLD_NARRATIVE_SYSTEM_PROMPT,
        "research_addendum_chars": len(GOLD_RESEARCH_ADDENDUM),
    }
