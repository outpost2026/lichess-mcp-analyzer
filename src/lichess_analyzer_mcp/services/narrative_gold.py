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
BASE_NARRATIVE_PROMPT_VERSION = "base-v2"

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
    if variant not in (GOLD_NARRATIVE_PROMPT_VERSION, BASE_NARRATIVE_PROMPT_VERSION):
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
