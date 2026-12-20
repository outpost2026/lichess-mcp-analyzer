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

import re
from collections import Counter
from typing import Any, Iterable

HEADINGS = ("## Co se stalo", "## Klíčový moment", "## Co se povedlo", "## Do další hry")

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


def build_fact_pack_v2(
    meta: dict[str, Any],
    moves: Iterable[dict[str, Any]],
    opponent_moves: Iterable[dict[str, Any]] = (),
    *,
    max_turning: int = 3,
) -> str:
    """Compact, retellable facts. `moves` = the player's flagged moves."""
    moves = [m for m in moves if m.get("ply") is not None]
    opp = [m for m in opponent_moves if m.get("ply") is not None]
    color_raw = str(meta.get("color", "?") or "?")
    color_cs = COLOR_CS.get(color_raw.lower(), color_raw)
    out = [
        f"Výsledek: {meta.get('result', '?')}. Hráč hraje za: {color_cs}. "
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
            line = "- " + ", ".join(parts)
            mechanism = _clean_mechanism(m.get("explanation"))
            if mechanism:
                line += f". Okolnosti: {_short(mechanism)}"
            out.append(line)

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
            phase, n = by_phase.most_common(1)[0]
            out.append(f"Nejvíc chyb ve fázi: {PHASE_CS.get(phase, phase)} ({n}).")
        for motif, n in by_motif.most_common(2):
            if n >= 2 and motif in MOTIF_CS:
                out.append(
                    f"Opakovaný motiv chyb: {MOTIF_CS[motif]} ({n}×) — hypotéza, ne potvrzený návyk."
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
   „motiv“ nebo „Okolnosti“ z faktů, pokud existuje. Pokud ve faktech není,
   přiznej to jednou větou a nedovozuj detaily o postavení (např. kde stojí
   král), které ve faktech nejsou.
4. Zakázané prázdné fráze: „je důležité“, „doporučuji se zaměřit“, „pracuj na
   taktice“, „dávej pozor“, „celkově“, „snaž se“. Každá rada musí vycházet z
   konkrétního tahu nebo motivu z faktů.
5. „## Do další hry“ = přesně JEDEN návyk ve tvaru „Když <konkrétní situace>,
   tak <konkrétní kontrola>.“ a k tomu jedno 10minutové cvičení navázané na
   motiv nebo tah z faktů, napsané jako „Cvičení (10 minut): …“.
6. Vzorce jsou hypotézy: nikdy „vždy“ / „nikdy“.
7. Struktura přesně: ## Co se stalo, ## Klíčový moment, ## Co se povedlo,
   ## Do další hry. Žádné tabulky ani odrážky. Pouze finální text.
8. Coaching: pokud se stejný typ chyby opakuje, pojmenuj ho jednou jako hlavní
   vzorec a nevyjmenovávej všechny flagované tahy. Mluv přímo k hráči a buď
   konkrétní; žádný obecný úvod ani opakování čísel z faktů bez vysvětlení."""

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
