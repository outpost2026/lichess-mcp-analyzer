"""Deterministic report fallback (formerly "IDE fallback — Muse Spark").

This module does NOT call any LLM. It builds a structured coaching summary
from the prompt data. It is the last cascade step before a raw data dump and
must always be labelled as deterministic — never as an LLM output (P0.3).
"""

import os
import re
from typing import Any


def _strip_instructions(prompt: str) -> str:
    for m in ("=== INSTRUCTIONS ===", "PRAVIDLA:", "STRUKTURA:"):
        if m in prompt:
            prompt = prompt.split(m)[0]
    return prompt.strip()


def _extract_field(prompt: str, key: str) -> str:
    # Hledá "K DISPOZICI:" sekci — jednoduchý regex pro známé placeholdery
    m = re.search(rf"{re.escape(key)}\s*[:=]\s*(.+)", prompt)
    return m.group(1).strip() if m else ""


def _clip(text: str, limit: int = 200) -> str:
    """Trim at a field boundary so the report never ends mid-word."""
    if len(text) <= limit:
        return text
    window = text[:limit]
    for sep in ("; ", ". ", ", "):
        cut = window.rfind(sep)
        if cut >= limit // 2:
            return window[:cut]
    return window


def _critical_moments(value: str, max_items: int = 2) -> str:
    """Compact, structure-safe summary of flagged moves from the prompt.

    The prompt contains one line per move with prose and (for flagged moves)
    a JSON snippet. Slicing that text at a fixed offset produced reports that
    ended mid-array (FIX-011). Here only `ply`, SAN and cp loss are extracted,
    so the result can never contain a half-written structure.
    """
    # REVIEW-CROSS 2026-11-18: rank by game_impact transition, not raw cp_loss.
    # A 478cp move that stays winning is NOT the decisive moment when a 599cp
    # move flips winning->losing (7l9g62Eo p77 vs p79; v2xHpqXG p29 vs p39).
    decisive_impacts = {
        "winning_to_losing": 2,
        "equal_to_losing": 2,
        "equal_to_mate": 2,
        "winning_to_mate": 2,
        "losing_to_mate": 2,
    }
    weakening_impacts = {"winning_to_equal": 1}
    seen: set[int] = set()
    ranked: list[tuple[int, float, str]] = []
    for m in re.finditer(r"ply\s+(\d+)\s*:?\s*([^\s,(;]+)", value):
        ply = int(m.group(1))
        if ply in seen:
            continue
        seen.add(ply)
        san = m.group(2)
        tail = value[m.end() : m.end() + 260]
        cp_m = re.search(r"(?:loss|cp_loss)\s*[=:]?\s*([\d.]+)", tail)
        # D34: the deterministic report must carry the same verdict the JSON
        # publishes - otherwise "9027cp" reads as a catastrophe even when the
        # position stayed winning.
        impact_m = re.search(r"impact=([a-z_]+)", tail)
        missed_m = re.search(r"mate_missed=(\d+)(?:\s+via\s+([^\s,;)]+))?", tail)
        notes = []
        if impact_m:
            notes.append(impact_m.group(1))
        if missed_m:
            via = f" via {missed_m.group(2)}" if missed_m.group(2) else ""
            notes.append(f"mate missed: {missed_m.group(1)}{via}")
        suffix = f" [{', '.join(notes)}]" if notes else ""
        text = f"ply {ply} {san} {cp_m.group(1)}cp{suffix}" if cp_m else f"ply {ply} {san}{suffix}"
        impact = impact_m.group(1) if impact_m else ""
        priority = decisive_impacts.get(impact, weakening_impacts.get(impact, 0))
        cp = float(cp_m.group(1)) if cp_m else 0.0
        ranked.append((priority, cp, text))
    ranked.sort(key=lambda row: (-row[0], -row[1]))
    return "; ".join(row[2] for row in ranked[:max_items])


def _bullet_value(prompt: str, label_prefix: str) -> str:
    """Value of a `- Label ...: value` bullet, including continuation lines.

    Template labels are not stable ("Blundry:" vs "Blundry (s detaily):"), so
    match the label prefix instead of the exact line. Matching the full line
    silently produced an empty value and the report then claimed "no blunder"
    even when blunders existed (DATA-FABRICATION-001).
    """
    lines = prompt.splitlines()
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if not stripped.startswith("- "):
            continue
        body = stripped[2:]
        if not body.lower().startswith(label_prefix.lower()):
            continue
        if ":" not in body:
            continue
        value = body.split(":", 1)[1].strip()
        parts = [value] if value else []
        for follow in lines[idx + 1 :]:
            follow_stripped = follow.strip()
            if not follow_stripped or follow_stripped.startswith("- "):
                break
            parts.append(follow_stripped)
        return " ".join(parts).strip()
    return ""


def _training_lines(moments: str, phase_line: str) -> list[str]:
    """Game-specific drills built only from fields published in the prompt."""
    lines = []
    for part in [p.strip() for p in moments.split("; ") if p.strip()][:2]:
        if part.startswith("ply "):
            lines.append(f"- Přehraj {part}: porovnej sehraný tah s `best` z flagů.")
    weak_part, _, _clean = phase_line.partition(" | čisté fáze: ")
    weak_part = weak_part.strip()
    if weak_part and weak_part.lower() != "žádná slabá fáze":
        first = weak_part.split(";")[0].strip()
        if first:
            lines.append(f"- Fázový drill: {first} (podle ACPL per fáze).")
    if not lines:
        lines.append("- Konkrétní drill nelze odvozit: v datech není dost měřených chyb.")
    return lines


def _strength_lines(phase_line: str, blunder_count: int | None) -> list[str]:
    """Player strengths from measured data; never a claim about the pipeline."""
    _weak, _, clean_part = phase_line.partition(" | čisté fáze: ")
    lines = [
        f"- Čisté fáze: {phase.strip()} (0 chyb v datech)."
        for phase in clean_part.split(",")
        if phase.strip()
    ]
    if blunder_count == 0:
        lines.append("- Bez blunderů v naměřených datech; zbylé chyby jsou nepřesnosti.")
    if not lines:
        lines.append(
            "- Z těchto dat nelze prokázat konkrétní sílu hráče; neuvádíme nepodložené hodnocení."
        )
    return lines


_IMPACT_PRIORITY = {
    "winning_to_losing": 2,
    "equal_to_losing": 2,
    "equal_to_mate": 2,
    "winning_to_mate": 2,
    "losing_to_mate": 2,
    "winning_to_equal": 1,
}
_ACC_WARNING_TEXT = {
    "contains_mate_level_outlier": "ACPL může skrývat matový výkyv (přesnost používá clamp ±1000 cp)",
    "contains_blunder": "skóre zahrnuje blunder, nečti jej jako celkovou kvalitu",
    "contains_mistake": "skóre zahrnuje mistake, nečti jej jako čistou přesnost",
}
_TERMINATION_TEXT = {
    "normal": "normální konec",
    "time_forfeit": "prohra na čas",
    "aborted": "přerušená partie",
    "rules_infraction": "porušení pravidel",
    "unterminated": "neukončená partie",
}


def _trim_dot(value) -> str:
    text = str(value if value is not None else "").strip()
    return text.rstrip(".").strip()


def _fmt_cp(value) -> str:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return "?"
    number = float(value)
    if abs(number - round(number)) < 1e-9:
        return str(int(round(number)))
    return f"{number:.1f}"


def _fmt_acpl(value) -> str:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return "?"
    return f"{float(value):.1f}"


def _fmt_share_pct(share: Any) -> str:
    if isinstance(share, bool) or not isinstance(share, (int, float)):
        return "?"
    return f"{float(share) * 100:.1f} %"


def _quality_text(profile: dict, *, include_best: bool) -> str:
    total = int(profile.get("total") or 0)
    best = int(profile.get("best") or 0)
    good = int(profile.get("good") or 0)
    inaccuracy = int(profile.get("inaccuracy") or 0)
    mistake = int(profile.get("mistake") or 0)
    blunder = int(profile.get("blunder") or 0)
    quality_count = (best + good) if include_best else good
    classes = []
    if include_best:
        classes.append(f"nejlepších {best}")
    classes.extend(
        [
            f"dobrých {good}",
            f"nepřesností {inaccuracy}",
            f"chyb {mistake}",
            f"hrubých chyb {blunder}",
        ]
    )
    return (
        f"kvalitních {quality_count} z {total} ({_fmt_share_pct(profile.get('quality_share'))})"
        " — " + ", ".join(classes)
    )


def _moment_text(flag: dict) -> str:
    notes = []
    impact = flag.get("game_impact")
    if impact:
        notes.append(str(impact))
    missed = flag.get("mate_missed")
    if missed:
        via = flag.get("mate_via")
        notes.append(f"mate missed: {missed}" + (f" via {via}" if via else ""))
    suffix = f" [{', '.join(notes)}]" if notes else ""
    san = flag.get("san") or "?"
    return f"ply {flag.get('ply')} {san} {_fmt_cp(flag.get('cp_loss'))}cp{suffix}"


def _ranked_moments(flags: list[dict], limit: int = 2) -> list[dict]:
    def key(flag: dict) -> tuple[int, float]:
        impact = str(flag.get("game_impact") or "")
        cp = flag.get("cp_loss")
        value = float(cp) if isinstance(cp, (int, float)) else 0.0
        return (-_IMPACT_PRIORITY.get(impact, 0), -value)

    return sorted([f for f in flags if isinstance(f, dict)], key=key)[:limit]


def _phase_rows(phase_stats: dict) -> tuple[list[dict], list[str]]:
    weak: list[dict] = []
    clean: list[str] = []
    for phase in ("opening", "middlegame", "endgame"):
        item = phase_stats.get(phase) if isinstance(phase_stats, dict) else None
        if not isinstance(item, dict):
            continue
        flagged = int(item.get("flagged") or 0)
        if (item.get("move_count") or 0) <= 0 and flagged == 0 and item.get("acpl") is None:
            continue
        if flagged > 0:
            weak.append({"phase": phase, "acpl": item.get("acpl"), "flagged": flagged})
        else:
            clean.append(phase)
    weak.sort(
        key=lambda row: (
            row["acpl"] if isinstance(row["acpl"], (int, float)) else -1.0,
            row["flagged"],
        ),
        reverse=True,
    )
    return weak, clean


def _phase_text(row: dict) -> str:
    return f"{row['phase']}: ACPL {_fmt_acpl(row['acpl'])}, {row['flagged']} chyb"


def _structured_token_log(content: str, input_chars: int) -> dict:
    return {
        "provider": "Deterministic report",
        "model": "structured-v1",
        "input_chars": int(input_chars),
        "output_chars": len(content),
        "estimated_input_tokens": int(input_chars) // 4,
        "completion_tokens": len(content) // 4,
        "total_tokens": int(input_chars) // 4 + len(content) // 4,
        "cost_usd": 0.0,
        "error": None,
        "fallback": True,
        "source": "deterministic",
        "degraded": True,
    }


_REPORT_DECISIVE_IMPACTS = {
    "winning_to_losing",
    "equal_to_losing",
    "equal_to_mate",
    "winning_to_mate",
    "losing_to_mate",
}


def _report_decisive_flags(flags: list[dict]) -> list[dict]:
    out: list[dict] = []
    for flag in flags:
        impact = str(flag.get("game_impact") or "")
        if impact in _REPORT_DECISIVE_IMPACTS:
            out.append(flag)
            continue
        if impact == "winning_to_winning":
            continue
        cp = flag.get("cp_loss")
        if not isinstance(cp, (int, float)) or isinstance(cp, bool):
            cp = flag.get("cp")
        wp = flag.get("wp_loss")
        if isinstance(cp, (int, float)) and not isinstance(cp, bool) and cp >= 250:
            out.append(flag)
        elif isinstance(wp, (int, float)) and not isinstance(wp, bool) and wp >= 0.15:
            out.append(flag)
    return out


def generate_structured_report(data: dict, *, input_chars: int = 0) -> tuple[str, dict]:
    """Deterministic report built directly from structured facts, never from prompt regexes.

    `data` keys: result, color, opening, time_control, termination, acpl, accuracy_warning,
    phase_stats (effective_phase: acpl/move_count/flagged), flags (full flagged
    move dicts from `_flagged_moves`), quality (deterministic move-quality
    distribution for player/opponent, ISSUE-4), clock_text. Every sentence is
    derived from those fields, so the report can never contradict the JSON.
    """
    result = _trim_dot(data.get("result")) or "?"
    opening = _trim_dot(data.get("opening")) or "?"
    acpl = data.get("acpl")
    acpl_text = _fmt_acpl(acpl) if isinstance(acpl, (int, float)) else "?"
    flags = [f for f in (data.get("flags") or []) if isinstance(f, dict)]
    blunders = [f for f in flags if f.get("classification") == "blunder"]
    blunder_count = len(blunders)
    raw_phase_stats = data.get("phase_stats")
    phase_stats: dict = raw_phase_stats if isinstance(raw_phase_stats, dict) else {}
    raw_phases_capped = data.get("phases_capped")
    phases_capped: dict = raw_phases_capped if isinstance(raw_phases_capped, dict) else {}
    display_phase_stats: dict = {}
    capped_used = False
    for key, value in phase_stats.items():
        if not isinstance(value, dict):
            continue
        row = dict(value)
        raw_acpl = value.get("acpl")
        capped_acpl = phases_capped.get(key)
        if isinstance(capped_acpl, (int, float)) and not isinstance(capped_acpl, bool):
            if raw_acpl is None or abs(float(capped_acpl) - float(raw_acpl)) >= 0.05:
                capped_used = True
            row["acpl"] = capped_acpl
        display_phase_stats[key] = row
    weak, clean = _phase_rows(display_phase_stats)
    moments = _ranked_moments(blunders, limit=2)
    raw_quality = data.get("quality")
    quality: dict = raw_quality if isinstance(raw_quality, dict) else {}
    player_quality = quality.get("player") if isinstance(quality.get("player"), dict) else None
    opponent_quality = (
        quality.get("opponent") if isinstance(quality.get("opponent"), dict) else None
    )

    termination = str(data.get("termination") or "").strip()
    lines = [
        "# Coaching Report (deterministický souhrn)",
        "",
        "_Tento report sestavila pipeline deterministicky z dat. Nebyl generován jazykovým modelem — externí poskytovatel nebyl dostupný. Deterministická data níže jsou autoritativní._",
        "",
        "## Summary",
        f"Hra {result}, {opening}, ACPL {acpl_text}.",
    ]
    if player_quality and int(player_quality.get("total") or 0) > 0:
        q_total_all = int(player_quality.get("total") or 0)
        q_good_all = int(player_quality.get("best") or 0) + int(player_quality.get("good") or 0)
        q_share_all = _fmt_share_pct(player_quality.get("quality_share"))
        q_errors = (
            int(player_quality.get("inaccuracy") or 0)
            + int(player_quality.get("mistake") or 0)
            + int(player_quality.get("blunder") or 0)
        )
        lines.append(
            f"Kvalitní tahy hráče: {q_good_all} z {q_total_all} ({q_share_all}); "
            f"chybové tahy: {q_errors}."
        )
    if termination and termination != "normal":
        lines.append(
            f"Ukončení: {termination} — {_TERMINATION_TEXT.get(termination, 'konec partie')}."
        )
    capped_acpl = data.get("acpl_capped")
    capped_acc = data.get("accuracy_capped")
    if isinstance(capped_acpl, (int, float)) and not isinstance(capped_acpl, bool):
        raw_acpl = acpl if isinstance(acpl, (int, float)) and not isinstance(acpl, bool) else None
        if raw_acpl is None or abs(float(capped_acpl) - float(raw_acpl)) >= 0.1:
            capped_bits = [f"{float(capped_acpl):.1f}"]
            if isinstance(capped_acc, (int, float)) and not isinstance(capped_acc, bool):
                capped_bits.append(f"accuracy {float(capped_acc):.1f} %")
            if raw_acpl is not None:
                capped_bits.append(f"raw ACPL {float(raw_acpl):.1f}")
            lines.append("ACPL s capem ±1000: " + "; ".join(capped_bits) + ".")
    lines += ["", "## Priority Issues (z dat)"]
    decisive_flags = _report_decisive_flags(flags)
    if blunders:
        for flag in moments:
            lines.append(f"- Kritický moment: {_moment_text(flag)}")
        lines.append(f"- Blunderů celkem: {blunder_count}.")
    elif flags and decisive_flags:
        top_decisive = max(decisive_flags, key=lambda f: float(f.get("cp_loss") or 0))
        n_dec = len(decisive_flags)
        dec_word = (
            "rozhodující chyba"
            if n_dec == 1
            else ("rozhodující chyby" if n_dec <= 4 else "rozhodujících chyb")
        )
        n_inc = sum(1 for f in flags if f.get("classification") == "inaccuracy")
        n_mis = sum(1 for f in flags if f.get("classification") == "mistake")
        lines.append(f"- Rozhodující chyba: {_moment_text(top_decisive)}.")
        lines.append(
            f"- Bez cp-blunderu (cp_loss < 300), ale {n_dec} {dec_word}; "
            f"celkem {len(flags)} chyb ({n_inc} nepřesností, {n_mis} chyb)."
        )
    elif flags:
        lines.append("- Žádný blunder — chyby jsou nepřesnosti/mistakes, viz ACPL per fáze.")
    else:
        lines.append("- Žádný blunder — v naměřených datech nejsou žádné chyby.")

    clock = _trim_dot(data.get("clock_text"))
    if clock:
        lines.append(f"- Časová data: {clock}")
    warning = str(data.get("accuracy_warning") or "").strip()
    if warning and warning.lower() != "none":
        explanation = _ACC_WARNING_TEXT.get(warning.lower(), "výstraha z dat; výklad neodvozuj")
        lines.append(f"- Accuracy warning: {warning} — {explanation}.")
    rank_unknown = sum(1 for flag in flags if not flag.get("played_rank"))
    if rank_unknown:
        lines.append(
            f"- Rank nezměřen: {rank_unknown} z flagů (best znám, pořadí sehraného tahu ne)."
        )
    if weak:
        phase_line = "; ".join(_phase_text(row) for row in weak)
        if clean:
            phase_line += f" | čisté fáze: {', '.join(clean)}"
        suffix = " (fázové ACPL s capem ±1000)" if capped_used else ""
        lines.append(f"- Fázově nejslabší: {phase_line}{suffix}")
    elif clean:
        lines.append("- Žádná slabá fáze — všechny fáze bez chyb.")
    phase_mismatch = [
        f
        for f in flags
        if isinstance(f.get("board_phase"), str)
        and f.get("board_phase")
        and f.get("board_phase") != f.get("phase")
    ]
    if phase_mismatch:
        lines.append(
            f"- Pozn.: fázové ACPL/flagged používají ply_segment; desková fáze se liší "
            f"u {len(phase_mismatch)} z {len(flags)} flagů (flags[].board_phase)."
        )

    lines += ["", "## Training Recommendations (deterministické)"]
    training: list[str] = []
    for flag in moments:
        best = flag.get("best_move_san")
        best_note = f" (lepší {best})" if best else ""
        training.append(
            f"- Přehraj {_moment_text(flag)}: porovnej sehraný tah s `best`{best_note}."
        )
    if weak:
        training.append(f"- Fázový drill: {_phase_text(weak[0])} (podle ACPL per fáze).")
    if not training:
        training.append("- Konkrétní drill nelze odvodit: žádné flagované tahy.")
    lines += training

    if player_quality or opponent_quality:
        lines += ["", "## Kvalita tahů (distribuce klasifikací)"]
        if player_quality and player_quality.get("total"):
            lines.append("- Hráč: " + _quality_text(player_quality, include_best=True) + ".")
        if opponent_quality and opponent_quality.get("total"):
            lines.append(
                "- Soupeř (odvozeno z okolních šancí, bez engine klasifikace): "
                + _quality_text(opponent_quality, include_best=False)
                + "."
            )

    lines += ["", "## Strengths"]
    strengths: list[str] = []
    if clean:
        strengths.append(f"- Čisté fáze: {', '.join(clean)} (0 chyb v datech).")
    if blunder_count == 0 and not decisive_flags:
        if flags:
            strengths.append(
                "- Bez blunderů v naměřených datech; zbylé chyby jsou nepřesnosti/mistakes."
            )
        else:
            strengths.append("- Bez blunderů v naměřených datech.")
    if player_quality and player_quality.get("total"):
        q_total = int(player_quality.get("total") or 0)
        q_best = int(player_quality.get("best") or 0)
        q_good = int(player_quality.get("good") or 0)
        q_count = q_best + q_good
        if q_total > 0 and q_count > 0:
            strengths.append(
                f"- Kvalitní tahy hráče: {q_count} z {q_total} "
                f"({_fmt_share_pct(player_quality.get('quality_share'))}; "
                f"nejlepších {q_best}, dobrých {q_good})."
            )
    if not strengths:
        strengths.append(
            "- Z těchto dat nelze prokázat konkrétní sílu hráče; neuvádíme nepodložené hodnocení."
        )
    lines += strengths

    lines += ["", "## Next Session Focus"]
    if moments:
        lines.append(f"- {_moment_text(moments[0])}")
    elif flags:
        top_mistakes = _ranked_moments(
            [f for f in flags if f.get("classification") == "mistake"], limit=1
        )
        top_flags = top_mistakes or _ranked_moments(flags, limit=1)
        lines.append(f"- {_moment_text(top_flags[0])}" if top_flags else "- Žádné flagované tahy.")
    else:
        lines.append("- Žádné flagované tahy — zopakuj partii s engine kontrolou.")

    lines += [
        "",
        "---",
        "",
        "_Plná data (flagged moves, engine lines, FEN) jsou ve strukturovaném JSON, ne v tomto textu._",
    ]
    content = "\n".join(lines)
    return content, _structured_token_log(content, input_chars)


def generate_ide_report(prompt: str, system_prompt: str = "") -> tuple[str, dict]:
    """Vygeneruj coaching report deterministicky — IDE fallback.

    Returns (content, token_log). Nikdy nevrací None — vždy validní coaching.
    """
    # Extrahuj klíčové metriky z promptu pro syntézu
    # Prompt pro single_game obsahuje: Výsledek, barva, zahájení, ACPL, Počet chyb, Blundry, Fázový breakdown
    acpl_m = re.search(r"ACPL[:\s]+([\d\.]+)", prompt)
    acpl = acpl_m.group(1) if acpl_m else "?"
    opening_m = re.search(r"zahájení[:\s]+([^\n]+)", prompt, re.I)
    opening = opening_m.group(1).strip() if opening_m else "?"
    result_m = re.search(r"Výsledek[:\s]+([^\n,]+)", prompt, re.I)
    result = result_m.group(1).strip() if result_m else "?"
    # Blunder line count — strip instructions to avoid leak
    blunder_section = _bullet_value(prompt, "Blundry")
    # Structure-safe: only ply/SAN/cp, never a slice of the raw JSON blob.
    moments = _critical_moments(blunder_section)
    count_m = re.search(r"Počet chyb:\s*(\d+)\s*blunder", prompt, re.I)
    blunder_count = int(count_m.group(1)) if count_m else None
    warning_m = re.search(r"Accuracy warning:\s*([^\n]+)", prompt, re.I)
    acc_warning = warning_m.group(1).strip() if warning_m else ""
    rank_m = re.search(r"Rank unavailable:\s*(\d+)", prompt, re.I)
    rank_unknown = int(rank_m.group(1)) if rank_m else 0
    anchor_m = re.search(r"Anchor divergence:\s*(\d+)", prompt, re.I)
    anchor_divergence = int(anchor_m.group(1)) if anchor_m else 0

    # Fázový breakdown
    phase_m = re.search(r"Fázový breakdown[:\s]+([^\n]+)", prompt, re.I)
    phase_line = phase_m.group(1).strip() if phase_m else ""
    # sanitizace phase_line
    phase_line = _strip_instructions(phase_line)

    # Sestav IDE syntézu — musí být >50 znaků a bez instrukčních markerů
    lines = [
        "# Coaching Report (deterministický souhrn)",
        "",
        "_Tento report sestavila pipeline deterministicky z dat. Nebyl generován jazykovým modelem — externí poskytovatel nebyl dostupný. Deterministická data níže jsou autoritativní._",
        "",
        "## Summary",
        f"Hra {result}, {opening}, ACPL {acpl}.",
        "",
        "## Priority Issues (z dat)",
    ]
    if moments:
        lines.append(f"- Kritický moment: {_clip(moments, 200)}")
    elif blunder_count:
        lines.append(f"- Blunderů: {blunder_count} — detaily v datech níže.")
    else:
        lines.append("- Žádný blunder — chyby jsou nepřesnosti/mistakes, viz ACPL per fáze.")
    clock_m = re.search(r"Časová data[^\n]*: ([^\n]+)", prompt, re.I)
    if clock_m:
        lines.append(f"- Časová data: {clock_m.group(1).strip()}")
    if acc_warning and acc_warning.lower() != "none":
        explanation = {
            "contains_mate_level_outlier": "ACPL může skrývat matový výkyv (přesnost používá clamp ±1000 cp)",
            "contains_blunder": "skóre zahrnuje blunder, nečti jej jako celkovou kvalitu",
            "contains_mistake": "skóre zahrnuje mistake, nečti jej jako čistou přesnost",
        }.get(acc_warning.lower(), "výstraha z dat; výklad neodvozuj")
        lines.append(f"- Accuracy warning: {acc_warning} — {explanation}.")
    if rank_unknown:
        lines.append(
            f"- Rank nezměřen: {rank_unknown} z flagů (best znám, pořadí sehraného tahu ne)."
        )
    if anchor_divergence:
        lines.append(
            f"- Best/engine rozpor: {anchor_divergence} flagů (starší cache bez P0-3 alignment)."
        )
    if phase_line:
        # FIX-021: a clean phase must never be presented as weakest. Clean
        # phases are reported in Strengths, not repeated here (high SNR).
        weak_part, _, _clean_part = phase_line.partition(" | čisté fáze: ")
        weak_part = weak_part.strip()
        if weak_part and weak_part.lower() != "žádná slabá fáze":
            lines.append(f"- Fázově nejslabší: {weak_part}")
        else:
            lines.append("- Žádná slabá fáze — všechny fáze bez chyb.")
    lines += ["", "## Training Recommendations (deterministické)"]
    lines += _training_lines(moments, phase_line)
    lines += ["", "## Strengths"]
    lines += _strength_lines(phase_line, blunder_count)
    lines += [
        "",
        "## Next Session Focus",
        "- 1 konkrétní chyba s největším game_impact (decisive_moves)",
        "",
        "---",
        "",
        "_Plná data (flagged moves, engine lines, FEN) jsou ve strukturovaném JSON, "
        "ne v tomto textu._",
    ]
    content = "\n".join(lines)
    token_log = {
        "provider": "Deterministic report",
        "model": "rule-based-v1",
        "input_chars": len(prompt) + len(system_prompt),
        "output_chars": len(content),
        "estimated_input_tokens": (len(prompt) + len(system_prompt)) // 4,
        "completion_tokens": len(content) // 4,
        "total_tokens": (len(prompt) + len(system_prompt)) // 4 + len(content) // 4,
        "cost_usd": 0.0,
        "error": None,
        "fallback": True,
        "source": "deterministic",
        "degraded": True,
    }
    return content, token_log


def is_ide_available() -> bool:
    """Deterministic fallback is always available unless explicitly disabled."""
    # Gating via env — umožní vypnout v CI
    if os.environ.get("IDE_FALLBACK_DISABLED", "").strip().lower() in ("1", "true", "yes"):
        return False
    return True


# Backward-compatible alias; new code should use the explicit name.
generate_deterministic_report = generate_ide_report
