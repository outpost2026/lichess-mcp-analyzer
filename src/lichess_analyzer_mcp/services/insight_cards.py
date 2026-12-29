"""Report-only Insight cards over compact 2.9/3.0 (I1 + I4 + I5).

Pure, deterministic, no I/O and no LLM. The module never invents an
observation count: when compact does not publish the denominator, ``n`` is
``None`` and the card is reported as insufficient instead of being graded.

Scope (original aspirational roadmap now archived in _ARCHIVE/; current
roadmap: docs/ROADMAP_HUMAN_CZ.md and docs/ROADMAP_AGENT_LIVE.md):
- I1: named metric + n + dimension + publish threshold;
- I4: deterministic drill-down (ply / SAN / cp) on every publishable card;
- I5: balanced highlights (half strengths, half issues) with dimension dedup.

The only baseline used here is the *same game* (phase ACPL vs game ACPL).
No peers, no ELO, no rating-derived field (D42, D44).
"""

from __future__ import annotations

from typing import Any

MIN_FLAG_OBSERVATIONS = 3
MIN_MOVES = 3
MIN_PHASE_FLAGS = 2
MAX_HIGHLIGHTS_PER_SIDE = 2

_PHASES = ("opening", "middlegame", "endgame")
_PHASE_LABELS = {
    "opening": "Opening",
    "middlegame": "Middlegame",
    "endgame": "Endgame",
}


def _as_int(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value


def _as_number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _ply_key(value: Any) -> int | None:
    """Compact keys piece_reads by ply as a JSON string (e.g. "51")."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.isdigit():
        return int(value)
    return None


def _piece_read_role(read: Any) -> str | None:
    """Role label of a piece read; 3.0 drops the constant role=monster alias."""
    if not isinstance(read, dict):
        return None
    role = read.get("role")
    if isinstance(role, str):
        return role
    if isinstance(read.get("th"), str) or isinstance(read.get("semantic"), str):
        return "monster"
    return None


def _example(flag: dict[str, Any] | None) -> dict[str, Any]:
    """Drill-down payload from a compact flag. Never fabricates a move."""
    if not isinstance(flag, dict):
        return {"ply": None, "move": None, "cp": None, "scope": "unavailable"}
    return {
        "ply": _as_int(flag.get("ply")),
        "move": flag.get("move") if isinstance(flag.get("move"), str) else None,
        "cp": _as_number(flag.get("cp")),
        "scope": "exact",
    }


def _worst_flag(flags: list[dict[str, Any]]) -> dict[str, Any] | None:
    measured = [f for f in flags if _as_number(f.get("cp")) is not None]
    if not measured:
        return None
    return max(measured, key=lambda f: _as_number(f.get("cp")) or 0.0)


def build_insight_cards(
    compact: dict[str, Any], *, moves_analyzed: int | None = None
) -> dict[str, Any]:
    """Build I1/I4/I5 cards from a compact 2.9 payload.

    ``moves_analyzed`` is optional because compact itself does not publish the
    move denominator. Without it the two global cards carry ``n: null`` and
    are excluded from highlights - never assigned a guessed count.
    """
    if not isinstance(compact, dict):
        raise TypeError("compact must be a dict")

    summary_value = compact.get("summary")
    summary: dict[str, Any] = summary_value if isinstance(summary_value, dict) else {}
    flags_value = compact.get("flags")
    flags_raw: list[Any] = flags_value if isinstance(flags_value, list) else []
    flags = [f for f in flags_raw if isinstance(f, dict)]
    decisive_value = compact.get("decisive_moves")
    decisive_raw: list[Any] = decisive_value if isinstance(decisive_value, list) else []
    momentum_value = compact.get("momentum_moves")
    momentum_raw: list[Any] = momentum_value if isinstance(momentum_value, list) else []
    # 3.0: decisive/momentum are boolean markers on flags; 2.9 legacy payloads
    # still carry the duplicated top-level lists.
    uses_flag_markers = any("decisive" in f or "momentum" in f for f in flags) or (
        "decisive_moves" not in compact and "momentum_moves" not in compact
    )
    if uses_flag_markers:
        decisive = [f for f in flags if f.get("decisive") is True]
        momentum = [f for f in flags if f.get("momentum") is True]
    else:
        decisive = [f for f in decisive_raw if isinstance(f, dict)]
        momentum = [f for f in momentum_raw if isinstance(f, dict)]
    piece_value = compact.get("piece_reads")
    piece_reads: dict[Any, Any] = piece_value if isinstance(piece_value, dict) else {}
    quality_value = compact.get("quality")
    quality: dict[str, Any] = quality_value if isinstance(quality_value, dict) else {}
    player_quality_value = quality.get("player")
    player_quality: dict[str, Any] = (
        player_quality_value if isinstance(player_quality_value, dict) else {}
    )

    game_acpl = _as_number(summary.get("acpl"))
    moves_n = _as_int(moves_analyzed)
    if moves_n is None:
        # 3.0: compact publishes its own denominator; older compact (2.9) did not.
        moves_n = _as_int(summary.get("moves_analyzed"))
    flag_n = len(flags)
    cards: list[dict[str, Any]] = []

    acc_method = summary.get("acc_method")
    acc_label = (
        "Accuracy (Lichess-style)"
        if acc_method == "lichess_winprob_exp"
        else "Accuracy (legacy linear)"
    )
    # Global cards: honest denominator or none. Direction stays "info" - a
    # single game has no cohort baseline, so a grade would be fabricated (D42).
    for card_id, label, value in (
        ("global_accuracy", acc_label, _as_number(summary.get("acc"))),
        ("global_acpl", "Average centipawn loss", game_acpl),
    ):
        sufficient = moves_n is not None and moves_n >= MIN_MOVES
        cards.append(
            {
                "id": card_id,
                "label": label,
                "dimension": "global",
                "value": value,
                "unit": "%" if card_id == "global_accuracy" else "acpl",
                "n": moves_n,
                "n_basis": "measured moves (analysis.moves_analyzed)",
                "direction": "info",
                "grade": 0.0,
                "sufficient": sufficient,
                "example": {**_example(_worst_flag(flags)), "scope": "game-wide worst flag"},
                "note": summary.get("acc_warning") if card_id == "global_accuracy" else None,
            }
        )

    # Decisive / momentum: n = flagged moves actually available in compact.
    # Zero decisive collapses is itself a publishable strength; zero momentum
    # swings carries no information and is omitted (high-SNR rule).
    decisive_defs = [
        (
            "decisive_moves",
            "Decisive moves" if decisive else "No decisive collapses",
            decisive,
            "issue" if decisive else "strength",
        )
    ]
    if momentum:
        # A winning_to_winning swing caused by a missed mate is a blunder, not
        # a strength. Only pure large swings stay positive (D47).
        missed = any((item.get("mate_missed") or 0) > 0 for item in momentum)
        decisive_defs.append(
            (
                "momentum_moves",
                "Missed mate swings" if missed else "Momentum swings",
                momentum,
                "issue" if missed else "strength",
            )
        )
    for card_id, label, items, direction in decisive_defs:
        sufficient = flag_n >= MIN_FLAG_OBSERVATIONS
        cards.append(
            {
                "id": card_id,
                "label": label,
                "dimension": "momentum" if card_id == "momentum_moves" else "decision",
                "value": float(len(items)),
                "unit": "moves",
                "n": flag_n,
                "n_basis": "flagged moves in compact",
                "direction": direction if sufficient else "info",
                "grade": 1.0 if sufficient else 0.0,
                "sufficient": sufficient,
                "example": _example(items[0] if items else None),
                "note": None,
            }
        )

    # Phase cards: self-baseline against this game's ACPL, never peers.
    phases_value = summary.get("phases")
    phases: dict[Any, Any] = phases_value if isinstance(phases_value, dict) else {}
    for phase in _PHASES:
        entry = phases.get(phase)
        if not isinstance(entry, (list, tuple)) or len(entry) < 2:
            continue
        acpl, flag_count = _as_number(entry[0]), _as_int(entry[1])
        if flag_count is None or flag_count <= 0:
            continue
        move_count = _as_int(entry[2]) if len(entry) >= 3 else None
        sufficient = flag_count >= MIN_PHASE_FLAGS and acpl is not None
        if game_acpl and game_acpl > 0 and acpl is not None:
            grade = max(-1.0, min(1.0, (game_acpl - acpl) / game_acpl))
        else:
            grade = 0.0
        direction = "strength" if grade > 0 else ("issue" if grade < 0 else "info")
        # Compact does not carry per-flag phase attribution. Attaching the
        # game-wide worst flag would imply a ply belongs to this phase - a
        # fabricated drill-down. Report the aggregate without a ply instead.
        example = {
            "ply": None,
            "move": None,
            "cp": None,
            "scope": "phase aggregate (no per-ply phase in compact 2.9)",
        }
        cards.append(
            {
                "id": f"phase_{phase}",
                "label": _PHASE_LABELS[phase],
                "dimension": "phase",
                "value": acpl,
                "unit": "acpl",
                # 3.0: the phase ACPL is averaged over measured moves; publish that
                # denominator as n. Older 2.9 compact only carries flag_count.
                "n": move_count if move_count is not None else flag_count,
                "n_basis": (
                    "measured moves in phase"
                    if move_count is not None
                    else "flagged moves in phase"
                ),
                "direction": direction if sufficient else "info",
                "grade": grade if sufficient else 0.0,
                "sufficient": bool(sufficient),
                "example": example,
                "note": f"vs game ACPL {game_acpl}" if game_acpl is not None else None,
            }
        )

    # Quality moves (ISSUE-4): aggregate share of best/good moves from the
    # deterministic quality block. Direction stays info: no cohort baseline.
    if player_quality.get("total"):
        q_total = _as_int(player_quality.get("total")) or 0
        q_share = _as_number(player_quality.get("quality_share"))
        q_best = _as_int(player_quality.get("best")) or 0
        q_good = _as_int(player_quality.get("good")) or 0
        if q_total > 0 and q_share is not None:
            cards.append(
                {
                    "id": "move_quality",
                    "label": "Quality moves",
                    "dimension": "quality",
                    "value": round(q_share * 100.0, 1),
                    "unit": "%",
                    "n": q_total,
                    "n_basis": "measured moves (classification)",
                    "direction": "info",
                    "grade": 0.0,
                    "sufficient": q_total >= MIN_MOVES,
                    "example": {
                        "ply": None,
                        "move": None,
                        "cp": None,
                        "scope": "quality aggregate (no per-ply quality in compact)",
                    },
                    "note": f"{q_best} best, {q_good} good",
                }
            )

    # Piece focus: only reported when PV-derived reads exist in compact.
    if piece_reads:
        plies = sorted(p for p in (_ply_key(key) for key in piece_reads) if p is not None)
        roles = []
        for reads in piece_reads.values():
            if isinstance(reads, list):
                for read in reads:
                    role = _piece_read_role(read)
                    if role is not None:
                        roles.append(role)
        first_reads = piece_reads.get(str(plies[0])) if plies else None
        first_role = None
        threat = None
        if isinstance(first_reads, list) and first_reads and isinstance(first_reads[0], dict):
            first_role = _piece_read_role(first_reads[0])
            threat = first_reads[0].get("th")
        cards.append(
            {
                "id": "piece_focus",
                "label": "Forcing piece focus",
                "dimension": "piece",
                "value": first_role if isinstance(first_role, str) else None,
                "unit": "role",
                "n": len(plies),
                "n_basis": "plies with PV piece reads",
                "direction": "info",
                "grade": 0.0,
                "sufficient": len(plies) >= MIN_FLAG_OBSERVATIONS,
                "example": {
                    "ply": plies[0] if plies else None,
                    "move": threat if isinstance(threat, str) else None,
                    "cp": None,
                    "scope": "exact",
                },
                "note": ", ".join(sorted(set(roles))) if roles else None,
            }
        )

    insufficient = [
        {"id": c["id"], "label": c["label"], "n": c["n"], "n_basis": c["n_basis"]}
        for c in cards
        if not c["sufficient"]
    ]

    def pick(direction: str) -> list[dict[str, Any]]:
        selected: list[dict[str, Any]] = []
        seen: set[str] = set()
        ordered = sorted(
            cards,
            key=lambda c: (not c["sufficient"], -abs(c["grade"]), -(c["n"] or 0), c["id"]),
        )
        for card in ordered:
            if card["direction"] != direction or not card["sufficient"]:
                continue
            if card["dimension"] in seen:
                continue
            seen.add(card["dimension"])
            selected.append(card)
            if len(selected) >= MAX_HIGHLIGHTS_PER_SIDE:
                break
        return selected

    highlights = {"strengths": pick("strength"), "issues": pick("issue")}
    return {"cards": cards, "highlights": highlights, "insufficient": insufficient}


def _fmt_value(card: dict[str, Any]) -> str:
    value = card["value"]
    if isinstance(value, float):
        value = round(value, 1)
        if value == int(value):
            value = int(value)
    if value is None:
        return "unavailable"
    return f"{value} {card['unit']}"


def _fmt_example(card: dict[str, Any]) -> str:
    ex = card.get("example") or {}
    ply, move, cp = ex.get("ply"), ex.get("move"), ex.get("cp")
    if ply is None or move is None:
        return "no exact ply in compact"
    cp_text = f" ({int(cp)} cp)" if isinstance(cp, (int, float)) else ""
    return f"ply {ply} {move}{cp_text}"


def render_insight_section(insights: dict[str, Any]) -> str:
    """Markdown rendering of the cards. Pure, stable, no emoji."""
    cards = insights.get("cards") or []
    if not cards:
        return ""
    lines = [
        "## Insight Cards (report-only, N-aware)",
        "",
        "Self-baseline only: phase ACPL is compared with this game's ACPL. "
        "No peers, no ELO, no rating-derived value.",
        "",
        "| Metric | Value | N | Basis | Example |",
        "|---|---|---|---|---|",
    ]
    for card in cards:
        lines.append(
            f"| {card['label']} | {_fmt_value(card)} | "
            f"{card['n'] if card['n'] is not None else 'null'} | "
            f"{card['n_basis']} | {_fmt_example(card)} |"
        )
    lines += ["", "### Highlights (balanced, deduplicated by dimension)", ""]
    for side in ("strengths", "issues"):
        picked = (insights.get("highlights") or {}).get(side) or []
        label = "Strengths" if side == "strengths" else "Issues"
        if picked:
            for card in picked:
                note = f" - {card['note']}" if card.get("note") else ""
                lines.append(
                    f"- {label}: {card['label']} {_fmt_value(card)} (n={card['n']}){note}."
                )
        else:
            lines.append(f"- {label}: none publishable at current thresholds.")
    insufficient = insights.get("insufficient") or []
    if insufficient:
        lines += ["", "### Insufficient data (not graded)", ""]
        for item in insufficient:
            n = item["n"] if item["n"] is not None else "null"
            lines.append(f"- {item['label']}: n={n} ({item['n_basis']}).")
    return "\n".join(lines)


def render_compact_insight_section(insights: dict[str, Any]) -> str:
    """Short variant for the 900-char compact report budget. No emoji."""
    lines = ["### Insight cards (N-aware)"]
    for side, limit in (("strengths", 1), ("issues", 2)):
        picked = ((insights.get("highlights") or {}).get(side) or [])[:limit]
        label = "Strength" if side == "strengths" else "Issue"
        if picked:
            for card in picked:
                lines.append(f"- {label}: {card['label']} {_fmt_value(card)} (n={card['n']}).")
        else:
            lines.append(f"- {label}: none publishable.")
    insufficient = insights.get("insufficient") or []
    if insufficient:
        names = ", ".join(item["label"] for item in insufficient[:3])
        lines.append(f"- Not graded: {names}.")
    return "\n".join(lines)


def fit_short_section(base_report: str, short_section: str, limit: int) -> str | None:
    """Attach the short Insight section inside a fixed report budget.

    Clips the existing report at a sentence/paragraph boundary; never emits a
    half-written structure and never exceeds ``limit``. Returns None when no
    safe boundary exists, so the original report stays untouched.
    """
    base = (base_report or "").rstrip()
    short = (short_section or "").strip()
    if not base or not short:
        return None
    sep = "\n\n"
    if len(base) + len(sep) + len(short) <= limit:
        return base + sep + short
    available = limit - len(sep) - len(short)
    if available < limit // 3:
        return None
    window = base[:available]
    cuts = [window.rfind(marker) for marker in (". ", ".\n", "\n\n")]
    cut = max(cuts)
    if cut < available // 2:
        return None
    return window[: cut + 1].rstrip() + sep + short
