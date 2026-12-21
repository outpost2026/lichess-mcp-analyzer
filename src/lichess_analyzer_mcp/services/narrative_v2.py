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
from collections import Counter
from typing import Any, Iterable

HEADINGS = ("## Co se stalo", "## Klíčový moment", "## Co se povedlo", "## Do další hry")

# Versioned narrative contract (N1 cache identity). Bump a component whenever
# its contract changes; prompt/fact-pack hashes below also catch content edits
# that forget the manual bump, so an old DB cache row can never masquerade as
# current output. These constants cover the v2 contract used in production.
NARRATIVE_CONTRACT_VERSION = "v2"
NARRATIVE_PROMPT_VERSION = "2.4"
NARRATIVE_FACT_PACK_VERSION = "2.4"
NARRATIVE_VALIDATOR_VERSION = "2.4"
_RICH_VARIANTS = frozenset({"rich", "pv", "rich_pv"})

PHASE_CS = {"opening": "zahájení", "middlegame": "střední hra", "endgame": "koncovka"}
CLASS_CS = {"blunder": "hrubá chyba", "mistake": "chyba", "inaccuracy": "nepřesnost"}
COLOR_CS = {"white": "bílý", "black": "černý"}
MOTIF_CS = {
    "fork": "vidlička",
    "pin": "svázání",
    "skewer": "napadení skrz figuru",
    "hanging_piece": "nechráněná figura",
    "back_rank": "slabá první řada",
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
# Only four patterns are emitted by the single-game detector; the table is
# intentionally conservative: unknown English names are skipped instead of
# leaking detector jargon into the coaching text.
PATTERN_CS = {
    "B": "automatické braní",
    "C": "tunelové vidění",
    "T": "takticky vypadající tah se skrytou chybou",
    "U": "přehlédnutá hrozba u tichého tahu",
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
    """Compact, retellable facts. `moves` = the player's flagged moves.

    `include_pv=True` (experimental variant B / NARRATIVE_FACT_VARIANT=rich)
    adds the engine continuation after the best move and after the played
    move, so the model can explain the mechanism from concrete lines instead
    of guessing it from a motif label.
    """
    moves = [m for m in moves if m.get("ply") is not None]
    opp = [m for m in opponent_moves if m.get("ply") is not None]
    color_raw = str(meta.get("color", "?") or "?")
    color_cs = COLOR_CS.get(color_raw.lower(), color_raw)
    result_raw = meta.get("result", "?")
    outcome = player_outcome(result_raw, color_raw)
    outcome_detail = OUTCOME_DETAIL_CS[outcome].format(color=color_cs)
    out = [
        f"Výsledek: {result_raw}. Hráč hraje za: {color_cs}. "
        f"Výsledek pro hráče: {OUTCOME_CS[outcome]} ({outcome_detail}). "
        f"Zahájení: {meta.get('opening', '?')}. Tempo: {meta.get('time_control', '?')}.",
    ]
    if meta.get("accuracy_warning") and "mate" in str(meta["accuracy_warning"]):
        out.append("ACPL je zkreslená matovou odchylkou; nehodnoť podle ní úroveň hry.")
    elif meta.get("acpl") is not None:
        out.append(f"Průměrná ztráta na tah: {meta['acpl']} (míra ztrát, ne známka).")
    profile = _phase_profile(meta)
    if profile:
        out.append(f"Profil fází: {profile}.")
    if moves:
        out.append(f"Flagované tahy celkem: {len(moves)}.")

    # 1) turning points: ranked by win-probability swing, not by raw cp
    turning = sorted(moves, key=_swing, reverse=True)[:max_turning]
    # No swing >= 10 means there is no measured turning point. Fabricating one
    # from the least-bad move would violate the grounding contract (GT-079/P63).
    turning = [m for m in turning if _swing(m) >= 10]
    if turning:
        out.append("Zlomové tahy hráče (seřazeno podle dopadu na šanci na výhru):")
        for m in sorted(turning, key=lambda x: int(x["ply"])):
            b, a = _pct(m.get("win_prob_before")), _pct(m.get("win_prob_after"))
            parts = [move_label(m["ply"], m.get("san"))]
            if b is not None and a is not None:
                parts.append(f"šance na výhru {b} % → {a} %")
            parts.append(PHASE_CS.get(str(m.get("phase")), str(m.get("phase") or "?")))
            if m.get("classification") in CLASS_CS:
                parts.append(CLASS_CS[m["classification"]])
            if m.get("best_move_san"):
                parts.append(f"správně bylo {m['best_move_san']}")
            if m.get("played_rank"):
                parts.append(f"zahraný tah byl až {m['played_rank']}. nejlepší")
            motif = MOTIF_CS.get(str(m.get("motif")), "")
            if motif:
                parts.append(f"motiv: {motif}")
            if m.get("mate_missed"):
                parts.append("přehlédnutý mat")
            if m.get("in_check_before"):
                parts.append("hráč byl před tahem v šachu")
            line = "- " + ", ".join(parts)
            mechanism = _clean_mechanism(m.get("explanation"))
            if mechanism:
                line += f". Okolnosti: {_short(mechanism)}"
            if include_pv:
                ply = int(m["ply"])
                lines = m.get("engine_lines") or []
                best_pv: list[Any] = []
                if isinstance(lines, list) and lines and isinstance(lines[0], dict):
                    best_pv = lines[0].get("pv") or []
                extras = []
                if best_pv:
                    best_line = _format_pv(ply, best_pv)
                    if best_line:
                        extras.append(f"Pokračování nejlepšího tahu: {best_line}")
                played_pv = m.get("pv_played") or []
                if played_pv and m.get("pv_played_unavailable") is None:
                    played_line = _format_pv(ply + 1, played_pv)
                    if played_line:
                        extras.append(f"Po zahrání: {played_line}")
                if extras:
                    line += ". " + ". ".join(extras)
            out.append(line)

    # 1b) decisive impact that the swing filter may have dropped (2.8/2.9).
    # A 60 cp move can be the only one that left "equal"; it belongs in the
    # story even when its rounded win-probability swing is below 10 points.
    decisive = [m for m in moves if m.get("game_impact") in _DECISIVE_IMPACTS]
    turning_plies = {int(m["ply"]) for m in turning}
    for m in [x for x in decisive if int(x["ply"]) not in turning_plies][:2]:
        impact = _IMPACT_CS.get(str(m.get("game_impact")), "změna průběhu")
        parts = [move_label(m["ply"], m.get("san")), impact]
        if m.get("best_move_san"):
            parts.append(f"správně bylo {m['best_move_san']}")
        out.append("- Rozhodující tah: " + ", ".join(parts))

    # 1c) qualitative PV board facts (2.9 piece_reads). The PV starts at
    # fen_before and replaces the played move; its coordinates belong to that
    # sequential branch, never to the static board before the move.
    reads = meta.get("piece_reads")
    if isinstance(reads, dict):
        by_ply = {int(m["ply"]): m.get("san") for m in moves if m.get("ply") is not None}
        for key in sorted(reads, key=lambda k: int(k) if str(k).isdigit() else 0)[:2]:
            items = reads[key]
            if not isinstance(items, list) or not by_ply.get(int(key)):
                continue
            threat = next((r for r in items if r.get("semantic") == "threat"), None)
            if not isinstance(threat, dict) or not threat.get("th"):
                continue
            label = move_label(int(key), by_ply[int(key)])
            detail = f" z pole {threat['sq']}" if threat.get("sq") else ""
            out.append(
                f"- Motorová varianta z pozice před {label} ukazuje {threat['th']}"
                + detail
                + " (větev PV, ne odehraná pozice)."
            )

    # 2) opponent errors the player did not punish
    missed = []
    by_ply = {int(m["ply"]): m for m in moves}
    for o in sorted(opp, key=_swing, reverse=True):
        if _swing(o) < 15:
            continue
        reply = by_ply.get(int(o["ply"]) + 1)
        if reply is not None and _swing(reply) >= 10:
            missed.append((o, reply))
    if missed:
        out.append("Soupeřovy chyby, které hráč nevyužil:")
        for o, r in missed[:2]:
            out.append(
                f"- soupeř {move_label(o['ply'], o.get('san'))} (chyba), "
                f"hráč odpověděl {move_label(r['ply'], r.get('san'))}"
                + (f", lepší {r['best_move_san']}" if r.get("best_move_san") else "")
            )

    # 3) error profile: where and what kind
    if moves:
        by_class = Counter(m.get("classification") for m in moves if m.get("classification"))
        by_phase = Counter(str(m.get("phase")) for m in moves)
        by_motif = Counter(str(m["motif"]) for m in moves if m.get("motif"))
        cls = ", ".join(f"{n}× {CLASS_CS[k]}" for k, n in by_class.items() if k in CLASS_CS)
        if cls:
            out.append(f"Chyby celkem: {cls}.")
        if by_phase:
            dist = ", ".join(
                f"{PHASE_CS.get(key, key)} {by_phase[key]}"
                for key in ("opening", "middlegame", "endgame")
                if by_phase.get(key)
            )
            if dist:
                out.append(f"Chyby podle fází: {dist}.")
            phase, n = by_phase.most_common(1)[0]
            out.append(f"Nejvíc chyb ve fázi: {PHASE_CS.get(phase, phase)} ({n}).")
        for motif, n in by_motif.most_common(2):
            if n >= 2 and motif in MOTIF_CS:
                out.append(
                    f"Opakovaný motiv chyb: {MOTIF_CS[motif]} ({n}×) — hypotéza, ne potvrzený návyk."
                )

    hypotheses = meta.get("pattern_hypotheses") or []
    if isinstance(hypotheses, list):
        czech = []
        for item in hypotheses[:2]:
            if not isinstance(item, dict):
                continue
            pattern_label = PATTERN_CS.get(str(item.get("pattern_id") or ""))
            if pattern_label and pattern_label not in czech:
                czech.append(pattern_label)
        if czech:
            out.append("Možné vzorce (hypotézy, ne potvrzené návyky): " + "; ".join(czech) + ".")
    coverage = meta.get("pattern_coverage")
    if isinstance(coverage, dict) and coverage.get("flagged") and "matched" in coverage:
        out.append(
            f"Patterny jsou hypotézy z jedné partie: {coverage['matched']} z "
            f"{coverage['flagged']} flagovaných tahů mělo pojmenovaný vzorec."
        )
    if meta.get("what_worked"):
        out.append(f"Nejpevnější fáze: {PHASE_CS.get(meta['what_worked'], meta['what_worked'])}.")
    if meta.get("clock_note"):
        out.append(f"Čas: {meta['clock_note']}.")
    return "\n".join(out)


NARRATIVE_SYSTEM_PROMPT_V2 = """Jsi zkušený šachový trenér pro hráče 1200–1800 Elo. Z ověřených faktů píšeš
česky krátký rozbor JEDNÉ partie tak, jako bys s hráčem mluvil po partii.
Čtenář má vedle sebe grafy; tvůj text musí přidat to, co graf neřekne:
PROČ se to stalo, co to znamená a CO udělat příště jinak.

Tvrdá pravidla:
0. Výsledek: řádek „Výsledek pro hráče“ je závazný. Nikdy ho neobracej
   a neodvozuj ho z čísel 1-0 / 0-1 (např. 0-1 znamená výhru černého).
   Pokud je tam VÝHRA, nikdy nenapiš, že hráč prohrál, a naopak.
1. Konkrétnost: cituj 2–4 tahy přesně ve tvaru z faktů (např. „23. Nf3“,
   „17... Qxb2“). Správný tah uveď tvarem z faktů (např. „Qd2“); smíš ho
   spojit s číslem téhož tahu (např. „správně bylo 23. Qd2“). Nikdy nevymýšlej
   tah, číslo ani motiv, který ve faktech není.
2. Čísla: smíš použít jen čísla, která jsou doslova ve faktech (procenta,
   čísla tahů, ACPL fází, počty tahů a chyb). Procenta uváděj přesně jako ve
   faktech – nezaokrouhluj je a nepřepisuj např. „95 %“ na „nad 90 %“. Žádná
   čísla nepočítej ani neodvozuj. Žádné centipawny, FEN, ply, engine_lines,
   confidence, support, [DATA]/[IM] ani technické názvy polí. Délku cvičení
   napiš přesně jako „10 minut“; nevymýšlej žádné další časové rozsahy.
3. Mechanismus: u klíčového tahu řekni, co hráč přehlédl, a použij údaj
   „motiv“ nebo „Okolnosti“ z faktů, pokud existuje. Pokud je u tahu uvedeno
   „Pokračování nejlepšího tahu“ nebo „Po zahrání“, použij je k vysvětlení
   mechanismu, cituj je přesně s čísly tahů z faktů a nikdy je nevydávej za
   skutečný průběh partie. „Motorová varianta z pozice před …“ je hypotetická
   linie začínající před odehraným tahem; její pole jsou souřadnice větve PV,
   ne zobrazené desky před tahem. Pokud mechanismus ve faktech není, přiznej to jednou
   větou a nedovozuj detaily o postavení (např. kde stojí král nebo konkrétní
   pole jako f8), které ve faktech nejsou.
4. Fáze a počty: rozložení chyb ber výhradně z řádku „Chyby podle fází“.
   Nikdy netvrď, že všechny chyby jsou v jedné fázi, pokud tam podle faktů
   nejsou; každou chybu zařaď jen do fáze uvedené u daného tahu.
5. Zakázané prázdné fráze: „je důležité“, „doporučuji se zaměřit“, „pracuj na
   taktice“, „dávej pozor“, „celkově“, „snaž se“. Každá rada musí vycházet z
   konkrétního tahu nebo motivu z faktů.
6. „## Do další hry“ = přesně JEDEN návyk ve tvaru „Když <konkrétní situace>,
   tak <konkrétní kontrola>.“ a k tomu jedno 10minutové cvičení navázané na
   motiv nebo tah z faktů, napsané jako „Cvičení (10 minut): …“.
7. Vzorce jsou hypotézy: nikdy „vždy“ / „nikdy“.
8. Struktura přesně: ## Co se stalo, ## Klíčový moment, ## Co se povedlo,
   ## Do další hry. Žádné tabulky ani odrážky. Pouze finální text.
9. Coaching: pokud se stejný typ chyby opakuje, pojmenuj ho jednou jako hlavní
   vzorec a nevyjmenovávej všechny flagované tahy. Mluv přímo k hráči a buď
   konkrétní; žádný obecný úvod ani opakování čísel z faktů bez vysvětlení.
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


def fact_pack_variant(environ: dict[str, str] | None = None) -> str:
    """Resolve the fact-pack variant (`base` default, `rich` opt-in)."""
    raw = (environ if environ is not None else os.environ).get("NARRATIVE_FACT_VARIANT", "")
    return "rich" if raw.strip().lower() in _RICH_VARIANTS else "base"


def _short_sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _contract_source_hash() -> str:
    """Hash narrative_v2 source so forgotten manual bumps still invalidate."""
    try:
        with open(__file__, "rb") as fh:
            return hashlib.sha256(fh.read()).hexdigest()[:16]
    except OSError:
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
        use_v2 = os.environ.get("NARRATIVE_V2", "1") != "0"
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
    prompt_hash = _short_sha(NARRATIVE_SYSTEM_PROMPT_V2 + "\n" + PROMPT_V2)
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
MOVE_RE = re.compile(
    r"\b(\d{1,3})(\.{1,3})\s?"
    r"((?:O-O(?:-O)?|[KQRBN]?[a-h]?[1-8]?x?[a-h][1-8](?:=[QRBN])?)[+#]?)"
)
NUM_RE = re.compile(r"\d+")
IFTHEN_RE = re.compile(r"\bKdyž\b.+?,\s*tak\b", re.IGNORECASE | re.DOTALL)


def _norm_ref(num: str, dots: str, san: str) -> str:
    return f"{num}{'...' if len(dots) >= 2 else '.'} {san}"


def _pack_numbers(pack: str) -> set[str]:
    return set(NUM_RE.findall(pack))


_PACK_LINE_RE = re.compile(r"^-\s*(\d{1,3})(\.{1,3})\s+\S+")
_PACK_BEST_RE = re.compile(r"správně bylo\s+([^\s,.;()]+)")


def _pack_best_refs(fact_pack: str) -> set[str]:
    """Best moves are stored without a number; allow them with their move label.

    The pack line `- 19... Qd5, ..., správně bylo Bxc5.` grounds both
    `19... Qd5` and `19... Bxc5` (same ply), so a model that expands the
    best move with the correct move number is not falsely flagged.
    """
    refs: set[str] = set()
    for raw in fact_pack.splitlines():
        line = raw.strip()
        label = _PACK_LINE_RE.match(line)
        best = _PACK_BEST_RE.search(line)
        if label and best:
            refs.add(_norm_ref(label.group(1), label.group(2), best.group(1)))
    return refs


def grounding_ready(fact_pack: str, minimum: int = 1) -> bool:
    """True when the pack carries enough real move refs to ground the report.

    With zero refs, `validate_specificity` would reject every possible answer;
    the caller then skips the v2 editorial check instead of forcing a retry.
    """
    refs = {_norm_ref(*m.groups()) for m in MOVE_RE.finditer(fact_pack)}
    return len(refs) >= minimum


def validate_specificity(text: str, fact_pack: str) -> list[str]:
    """Editorial + grounding checks. Empty list == acceptable."""
    problems: list[str] = []
    body = text or ""
    low = body.lower()
    for h in HEADINGS:
        if h not in body:
            problems.append(f"missing:{h}")
    pack_refs = {_norm_ref(*m.groups()) for m in MOVE_RE.finditer(fact_pack)}
    allowed_refs = pack_refs | _pack_best_refs(fact_pack)
    # A short game may only carry one grounded move. Require what the facts
    # actually support instead of forcing the model to invent a second one.
    required_refs = min(2, len(pack_refs))
    refs = [_norm_ref(*m.groups()) for m in MOVE_RE.finditer(body)]
    if required_refs and len({r for r in refs}) < required_refs:
        problems.append("too_few_move_refs")
    for r in sorted(set(refs)):
        if r not in allowed_refs and r not in fact_pack:
            problems.append(f"ungrounded_move:{r}")
    covered = set()
    for m in MOVE_RE.finditer(body):
        covered.update(NUM_RE.findall(m.group(0)))
    allowed = _pack_numbers(fact_pack) | covered
    scan = re.sub(r"##[^\n]*", "", body)
    scan = re.sub(r"\b\d+\s*(?:minut\w*|min\b)", "", scan)  # drill length is allowed
    for n in sorted(set(NUM_RE.findall(scan)) - allowed):
        problems.append(f"ungrounded_number:{n}")
    for phrase in GENERIC_PHRASES:
        if phrase in low:
            problems.append(f"generic:{phrase}")
    tail = body.split("## Do další hry")[-1] if "## Do další hry" in body else ""
    if not IFTHEN_RE.search(tail):
        problems.append("no_if_then_habit")
    return problems


_OUTCOME_LOSS_RE = re.compile(
    r"\b(?:prohráls|prohrál\s+jsi|prohrála\s+jsi|prohráli\s+jsme|"
    r"prohrál\s+(?:jako|partii|v\s+této)|byl\s+jsi\s+poražen|byla\s+jsi\s+poražena|"
    r"skončilo\s+(?:to|partie)\s+prohrou)\b",
    re.IGNORECASE,
)
_OUTCOME_WIN_RE = re.compile(
    r"\b(?:vyhráls|vyhrál\s+jsi|vyhrála\s+jsi|zvítězils|zvítězil\s+jsi|zvítězila\s+jsi|"
    r"vyhráli\s+jsme|vyhrál\s+(?:jako|partii|v\s+této)|tvoje\s+výhra)\b",
    re.IGNORECASE,
)
_OUTCOME_DRAW_RE = re.compile(
    r"\b(?:remizovals|remizoval\s+jsi|remizovali\s+jsme|je\s+to\s+remíza|"
    r"skončilo\s+(?:to|partie)\s+remízou)\b",
    re.IGNORECASE,
)


def _outcome_scope(text: str) -> str:
    """The result claim belongs in 'Co se stalo'; check that section first."""
    body = text or ""
    marker = "## Co se stalo"
    idx = body.find(marker)
    if idx == -1:
        return body
    rest = body[idx + len(marker) :]
    nxt = rest.find("\n## ")
    return rest[:nxt] if nxt != -1 else rest


def validate_outcome_claim(text: str, result: Any, color: Any) -> list[str]:
    """Reject a narrative that claims the opposite result for the player.

    The LLM misread `Výsledek: 0-1. Hráč hraje za: černý.` as a loss for
    Black (game FtWMkUWV, 2026-12-20) even though 0-1 is a Black win. The
    fact pack now states the outcome verbatim and this guard makes an
    inversion a retryable contract violation.
    """
    expected = player_outcome(result, color)
    if expected == "unknown":
        return []
    scope = _outcome_scope(text)
    has_loss = bool(_OUTCOME_LOSS_RE.search(scope))
    has_win = bool(_OUTCOME_WIN_RE.search(scope))
    has_draw = bool(_OUTCOME_DRAW_RE.search(scope))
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
        has_num = any(n in nums for n in NUM_RE.findall(s))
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
