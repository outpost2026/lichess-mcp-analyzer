"""Deterministic claim-level audit of a narrative against a fact vector (N3).

This is intentionally narrower than a semantic judge. It extracts claims that
can be checked against atomic vector facts: outcome, move references, explicit
best-move mentions, numeric claims and simple phase-distribution claims. Every
claim carries a status and evidence fact ids; unsupported/contradicted claims
are not silently averaged away.
"""

from __future__ import annotations

import re
from typing import Any, Mapping

from lichess_analyzer_mcp.services.narrative_v2 import (
    MOVE_RE,
    RANK_ORDINAL_RE,
    _OUTCOME_DRAW_RE,
    _OUTCOME_LOSS_RE,
    _OUTCOME_WIN_RE,
    _norm_ref,
    player_outcome,
)

NARRATIVE_CLAIM_AUDIT_VERSION = "0.3"
CLAIM_STATUSES = ("supported", "contradicted", "unsupported", "unverifiable")

_BEST_MOVE_RE = re.compile(
    r"správně\s+bylo\s+(?!\d)"
    r"([KQRBN]?[a-h]?[1-8]?x?[a-h][1-8](?:=[QRBN])?[+#]?|O-O(?:-O)?)",
    re.IGNORECASE,
)
_PHASE_PATTERNS = {
    "opening": re.compile(r"\bzahájení\b", re.IGNORECASE),
    "middlegame": re.compile(r"\bstřední\s+h[řr]\w*\b", re.IGNORECASE),
    "endgame": re.compile(r"\bkoncov\w*\b", re.IGNORECASE),
}
_PHASE_LABELS = {"opening": "zahájení", "middlegame": "střední hra", "endgame": "koncovka"}
_OUTCOME_FROM_FACT = {"VÝHRA": "win", "PROHRA": "loss", "REMÍZA": "draw", "NEZNÁMÝ": "unknown"}
_RANK_RE = re.compile(r"\d+(?:[.,]\d+)?")
_POLICY_DURATION_RE = re.compile(r"\b\d+\s*(?:minut\w*|min\b)", re.IGNORECASE)
_SQUARE_RE = re.compile(
    r"\b(?:[KQRBN]?[a-h][1-8](?:=[QRBN])?[+#]?|O-O(?:-O)?)\b",
    re.IGNORECASE,
)
_PHASE_UNIVERSAL_RE = re.compile(r"všech\w*\s+chyb", re.IGNORECASE)
# Only "most errors" is checkable; "nejvíc tě bolel tah" is not a count claim.
_MOST_ERRORS_RE = re.compile(r"nejvíce?\s+(?:\w+\s+){0,2}chyb|chyb\w*\s+(?:\w+\s+){0,2}nejvíce?")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|\n+")


def _facts(
    vector: Mapping[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, dict[str, dict[str, Any]]]]:
    facts: list[dict[str, Any]] = []
    by_entity: dict[str, dict[str, dict[str, Any]]] = {}
    raw = vector.get("facts", [])
    if not isinstance(raw, list):
        return facts, by_entity
    for item in raw:
        if not isinstance(item, dict):
            continue
        facts.append(item)
        entity = item.get("entity")
        claim = item.get("claim")
        if isinstance(entity, str) and isinstance(claim, str):
            by_entity.setdefault(entity, {})[claim] = item
    return facts, by_entity


def _sentences(text: str) -> list[str]:
    safe = MOVE_RE.sub(lambda match: match.group(0).replace(".", "@"), text or "")
    result: list[str] = []
    for chunk in _SENTENCE_SPLIT_RE.split(safe):
        sentence = chunk.strip().replace("@", ".")
        if sentence and not sentence.startswith("##"):
            result.append(sentence)
    return result


def _allowed_moves(
    by_entity: Mapping[str, Mapping[str, dict[str, Any]]],
    facts: list[dict[str, Any]],
) -> dict[str, set[str]]:
    allowed: dict[str, set[str]] = {}

    def add(ref: str, fact_id: Any) -> None:
        if ref and isinstance(fact_id, str):
            allowed.setdefault(ref, set()).add(fact_id)

    for claims in by_entity.values():
        label = claims.get("move_label")
        if label and isinstance(label.get("value"), str):
            add(str(label["value"]), label.get("id"))
        best = claims.get("best_move_san")
        if label and best and isinstance(best.get("value"), str):
            prefix = str(label.get("value", "")).split(" ", 1)[0]
            if prefix:
                add(f"{prefix} {best['value']}", best.get("id"))
        prev = claims.get("prev_move")
        prev_label = claims.get("prev_move_label")
        if prev_label and isinstance(prev_label.get("value"), str):
            add(str(prev_label["value"]), prev_label.get("id"))
        elif label and prev and isinstance(prev.get("value"), str):
            match = MOVE_RE.match(str(label.get("value", "")))
            if match:
                num = int(match.group(1))
                dots = match.group(2)
                if len(dots) == 1:
                    prev_num, prev_dots = num - 1, "..."
                else:
                    prev_num, prev_dots = num, "."
                if prev_num > 0:
                    add(_norm_ref(str(prev_num), prev_dots, str(prev["value"])), prev.get("id"))
        for label_key, san_key in (
            ("opponent_move_label", None),
            ("reply_move_label", "reply_best_move_san"),
        ):
            label_fact = claims.get(label_key)
            if not label_fact or not isinstance(label_fact.get("value"), str):
                continue
            add(str(label_fact["value"]), label_fact.get("id"))
            if san_key:
                best_fact = claims.get(san_key)
                if best_fact and isinstance(best_fact.get("value"), str):
                    prefix = str(label_fact["value"]).split(" ", 1)[0]
                    if prefix:
                        add(f"{prefix} {best_fact['value']}", best_fact.get("id"))
    # PV/motif/mechanism fact text can legally contain numbered moves; parse
    # them as grounded references with the owning fact id.
    for fact in facts:
        value = fact.get("value")
        if not isinstance(value, str):
            continue
        for match in MOVE_RE.finditer(value):
            add(_norm_ref(*match.groups()), fact.get("id"))
    return allowed


def _number_variants(value: Any, claim: str = "") -> set[str]:
    variants: set[str] = set()
    if isinstance(value, bool):
        return variants
    if isinstance(value, int):
        variants.add(str(value))
        if value < 0:
            # The claim audit extracts unsigned tokens (\d+); a rendered
            # negative value such as material -3 in pawns must ground "3".
            variants.add(str(abs(value)))
    elif isinstance(value, float):
        variants.add(str(value))
        if value.is_integer():
            variants.add(str(int(value)))
        if value < 0:
            variants.add(str(abs(value)))
            if value.is_integer():
                variants.add(str(int(abs(value))))
        # narrative_vector renders quality_share (0-1) as a percentage with one
        # decimal; the rendered form is grounded even though the raw fact is 0-1.
        if claim.endswith("_share") and 0.0 <= value <= 1.0:
            pct = round(value * 100.0, 1)
            variants.add(f"{pct:.1f}")
            if pct.is_integer():
                variants.add(str(int(pct)))
    elif isinstance(value, str):
        for match in _RANK_RE.finditer(value):
            variants.add(match.group(0).replace(",", "."))
    return variants


def _allowed_numbers(facts: list[dict[str, Any]]) -> dict[str, set[str]]:
    allowed: dict[str, set[str]] = {}
    for fact in facts:
        fact_id = fact.get("id")
        if not isinstance(fact_id, str):
            continue
        claim = str(fact.get("claim") or "")
        for number in _number_variants(fact.get("value"), claim):
            allowed.setdefault(number, set()).add(fact_id)
    return allowed


def _outcome_expected(
    facts: list[dict[str, Any]], by_entity: Mapping[str, Mapping[str, dict[str, Any]]]
) -> str:
    result_fact = by_entity.get("game", {}).get("result")
    color_fact = by_entity.get("game", {}).get("color")
    if result_fact and color_fact:
        expected = player_outcome(result_fact.get("value"), color_fact.get("value"))
        if expected != "unknown":
            return expected
    player = by_entity.get("game", {}).get("player_result")
    if player and isinstance(player.get("value"), str):
        return _OUTCOME_FROM_FACT.get(str(player["value"]), "unknown")
    return "unknown"


def _outcome_kind(sentence: str) -> str | None:
    kinds = []
    if _OUTCOME_LOSS_RE.search(sentence):
        kinds.append("loss")
    if _OUTCOME_WIN_RE.search(sentence):
        kinds.append("win")
    if _OUTCOME_DRAW_RE.search(sentence):
        kinds.append("draw")
    if not kinds:
        return None
    return kinds[0] if len(set(kinds)) == 1 else "ambiguous"


def audit_narrative_claims(text: str, vector: Mapping[str, Any]) -> dict[str, Any]:
    """Return a deterministic claim audit for `text` against `vector`."""
    body = text or ""
    facts, by_entity = _facts(vector)
    allowed_moves = _allowed_moves(by_entity, facts)
    allowed_numbers = _allowed_numbers(facts)
    claims: list[dict[str, Any]] = []

    def add(
        claim_type: str,
        status: str,
        text_value: str,
        evidence: list[str],
        detail: str,
        *,
        token: str | None = None,
    ) -> None:
        entry: dict[str, Any] = {
            "claim_id": f"c{len(claims) + 1:03d}",
            "type": claim_type,
            "status": status,
            "text": text_value,
            "evidence_fact_ids": sorted(set(evidence)),
            "detail": detail,
        }
        if token:
            entry["token"] = token
        claims.append(entry)

    # Outcome and phase distribution claims are sentence-scoped.
    expected_outcome = _outcome_expected(facts, by_entity)
    game = by_entity.get("game", {})
    outcome_evidence = [
        str(fact["id"])
        for key in ("player_result", "result", "color")
        if (fact := game.get(key)) and isinstance(fact.get("id"), str)
    ]
    flags_count_fact = by_entity.get("flags", {}).get("count")
    phase_facts = {
        phase: by_entity.get(f"error_profile.by_phase.{phase}", {}).get("count")
        for phase in ("opening", "middlegame", "endgame")
    }
    most_common_fact = by_entity.get("error_profile", {}).get("most_common_phase")

    for sentence in _sentences(body):
        outcome_kind = _outcome_kind(sentence)
        if outcome_kind is not None:
            if expected_outcome == "unknown":
                add("outcome", "unverifiable", sentence, outcome_evidence, "result not known")
            elif outcome_kind == "ambiguous":
                add(
                    "outcome", "contradicted", sentence, outcome_evidence, "ambiguous outcome verbs"
                )
            elif outcome_kind == expected_outcome:
                add(
                    "outcome",
                    "supported",
                    sentence,
                    outcome_evidence,
                    f"matches {expected_outcome}",
                )
            else:
                add(
                    "outcome",
                    "contradicted",
                    sentence,
                    outcome_evidence,
                    f"claimed {outcome_kind}, expected {expected_outcome}",
                )

        phase_hits = [
            phase for phase, pattern in _PHASE_PATTERNS.items() if pattern.search(sentence)
        ]
        if len(phase_hits) != 1:
            continue
        phase = phase_hits[0]
        lowered = sentence.lower()
        phase_evidence = [
            str(fact["id"])
            for fact in {
                **{p: f for p, f in phase_facts.items() if f},
                "most_common": most_common_fact,
                "flags": flags_count_fact,
            }.values()
            if isinstance(fact, Mapping) and isinstance(fact.get("id"), str)
        ]
        if _PHASE_UNIVERSAL_RE.search(lowered):
            total = flags_count_fact.get("value") if flags_count_fact else None
            counts = {
                key: int(fact.get("value") or 0)
                for key, fact in phase_facts.items()
                if isinstance(fact, Mapping) and isinstance(fact.get("value"), (int, float))
            }
            if total is None:
                add(
                    "phase_distribution",
                    "unverifiable",
                    sentence,
                    phase_evidence,
                    "missing flag count",
                )
            elif int(total) == 0:
                add(
                    "phase_distribution",
                    "contradicted",
                    sentence,
                    phase_evidence,
                    "no flagged errors",
                )
            else:
                others = sum(count for key, count in counts.items() if key != phase)
                in_phase = counts.get(phase, 0)
                if others > 0:
                    add(
                        "phase_distribution",
                        "contradicted",
                        sentence,
                        phase_evidence,
                        f"errors also in another phase: {counts}",
                    )
                elif in_phase == int(total):
                    add(
                        "phase_distribution",
                        "supported",
                        sentence,
                        phase_evidence,
                        f"all {total} flagged errors in {phase}",
                    )
                else:
                    add(
                        "phase_distribution",
                        "unverifiable",
                        sentence,
                        phase_evidence,
                        f"phase counts {counts} do not sum to {total}",
                    )
        elif _MOST_ERRORS_RE.search(lowered):
            if not isinstance(most_common_fact, Mapping):
                add(
                    "phase_distribution",
                    "unverifiable",
                    sentence,
                    phase_evidence,
                    "missing most-common phase",
                )
            else:
                value = most_common_fact.get("value")
                actual = value.get("phase") if isinstance(value, dict) else None
                if actual == phase:
                    add(
                        "phase_distribution",
                        "supported",
                        sentence,
                        phase_evidence,
                        f"matches most common phase {phase}",
                    )
                else:
                    add(
                        "phase_distribution",
                        "contradicted",
                        sentence,
                        phase_evidence,
                        f"claimed {phase}, most common is {actual}",
                    )

    # Role-aware tactical-motif claims (P124 / GT-140): a motif named in a
    # sentence with an ownership/role marker must exist for that role in the
    # vector facts. Executed (player's move), missed (best move) and allowed
    # (opponent continuation after the played move) are distinct; a threat or
    # possibility must never be asserted as a completed material gain.
    _add_motif_claims(add, _sentences(body), facts)

    # Numbered move references and explicit best-move mentions.
    for match in MOVE_RE.finditer(body):
        ref = _norm_ref(*match.groups())
        move_evidence = allowed_moves.get(ref, set())
        if move_evidence:
            add(
                "move_reference",
                "supported",
                match.group(0),
                list(move_evidence),
                f"{ref} in vector",
            )
        else:
            add("move_reference", "unsupported", match.group(0), [], f"{ref} not in vector")

    for match in _BEST_MOVE_RE.finditer(body):
        san = match.group(1)
        best_evidence = sorted(
            str(fact["id"])
            for fact in facts
            if fact.get("claim") == "best_move_san"
            and isinstance(fact.get("value"), str)
            and fact["value"].lower() == san.lower()
            and isinstance(fact.get("id"), str)
        )
        if best_evidence:
            add(
                "best_move",
                "supported",
                match.group(0),
                best_evidence,
                f"{san} is a vector best move",
            )
        else:
            add("best_move", "unsupported", match.group(0), [], f"{san} is not a vector best move")

    # Numeric claims, excluding spans already covered by move references.
    masked = MOVE_RE.sub(lambda match: " " * len(match.group(0)), body)
    masked = _BEST_MOVE_RE.sub(lambda match: " " * len(match.group(0)), masked)
    masked = _POLICY_DURATION_RE.sub(lambda match: " " * len(match.group(0)), masked)
    masked = _SQUARE_RE.sub(lambda match: " " * len(match.group(0)), masked)
    masked = RANK_ORDINAL_RE.sub(lambda match: " " * len(match.group(0)), masked)
    for match in _RANK_RE.finditer(masked):
        raw = match.group(0)
        normalized = raw.replace(",", ".")
        number_evidence = allowed_numbers.get(normalized, set())
        if number_evidence:
            add("number", "supported", raw, list(number_evidence), f"{normalized} in vector")
        else:
            add("number", "unsupported", raw, [], f"{normalized} not in vector")

    summary = {status: 0 for status in CLAIM_STATUSES}
    for claim in claims:
        summary[str(claim["status"])] += 1
    return {
        "schema": "narrative_claim_audit",
        "version": NARRATIVE_CLAIM_AUDIT_VERSION,
        "vector_hash": vector.get("hash"),
        "sentences_checked": len(_sentences(body)),
        "summary": summary,
        "claims": claims,
    }


_TACTIC_ENTITY_RE = re.compile(r"^tactic\.(\d+)\.(executed|missed|allowed)\.([a-z_]+)$")
_OPPONENT_RE = re.compile(r"\bsoupeř|\bprotihráč", re.IGNORECASE)
_BEST_MOVE_MARKER_RE = re.compile(
    r"\bsprávn\w*\s+(?:tah|bylo|varianta|pokračování)|\bsprávně\s+bylo|\bby\s+vytvořil",
    re.IGNORECASE,
)
_EXECUTED_MARKER_RE = re.compile(
    r"\btvůj\s+tah|\btvým\s+tahem|\btvoje\s+tah|\bzahrál\s+jsi|\bodehran\w*\s+tah"
    r"|\bvytvořil\b|\bvytvořila\b",
    re.IGNORECASE,
)
_MISSED_MARKER_RE = re.compile(
    r"\bmohl\w*\s+(?:vytvořit|být)|\bby\s+vytvořil|\bsprávn\w*\s+(?:tah|bylo)",
    re.IGNORECASE,
)
_COMPLETED_GAIN_RE = re.compile(
    r"\b(?:získal\s+jsi|získala\s+jsi|získali\s+jsme|ztratil\s+jsi|ztratila\s+jsi"
    r"|přišel\s+jsi\s+o|přišla\s+jsi\s+o|sebral\s+jsi|ukradl\s+jsi"
    r"|vyhrál\s+jsi\s+(?:věž|dámu|figuru|jezdce|střelce|kvalitu|materiál))\b",
    re.IGNORECASE,
)


def _motif_role_marker(sentence: str) -> str | None:
    """Asserted ownership/role of a motif named in `sentence`, if explicit."""
    opponent = bool(_OPPONENT_RE.search(sentence))
    if _BEST_MOVE_MARKER_RE.search(sentence):
        return "allowed" if opponent else "missed"
    if opponent:
        return "allowed"
    if _EXECUTED_MARKER_RE.search(sentence):
        return "executed"
    if _MISSED_MARKER_RE.search(sentence):
        return "missed"
    return None


_MOTIF_PATTERNS = {
    "fork": re.compile(r"vidličk\w*"),
    "pin": re.compile(r"svázán\w*"),
    "skewer": re.compile(r"napadení\s+skrz\w*"),
    "discovered_attack": re.compile(r"odkryt\w*\s+útok\w*"),
    "discovered_check": re.compile(r"odkryt\w*\s+šach\w*"),
    "double_check": re.compile(r"dvojí\s+šach\w*|dvojím\s+šachem"),
    "hanging_piece": re.compile(r"nechráněn\w*\s+figur\w*"),
    "back_rank_mate": re.compile(r"mat\w*\s+na\s+základní\s+řadě"),
}


def _add_motif_claims(
    add: Any,
    sentences: list[str],
    facts: list[dict[str, Any]],
) -> None:
    grounded: dict[str, dict[str, set[str]]] = {}
    for fact in facts:
        if fact.get("claim") != "summary":
            continue
        match = _TACTIC_ENTITY_RE.match(str(fact.get("entity") or ""))
        if not match:
            continue
        motif_id, role = match.group(3), match.group(2)
        if motif_id not in _MOTIF_PATTERNS or not isinstance(fact.get("id"), str):
            continue
        grounded.setdefault(motif_id, {}).setdefault(role, set()).add(str(fact["id"]))
    for sentence in sentences:
        lowered = " ".join(sentence.lower().split())
        mentioned = [mid for mid, pattern in _MOTIF_PATTERNS.items() if pattern.search(lowered)]
        if not mentioned:
            continue
        role = _motif_role_marker(sentence)
        gain_claim = bool(_COMPLETED_GAIN_RE.search(sentence))
        for motif_id in mentioned:
            roles = grounded.get(motif_id, {})
            all_evidence = sorted({fid for ids in roles.values() for fid in ids})
            if gain_claim and role in ("allowed", "missed"):
                add(
                    "motif_threat",
                    "contradicted",
                    sentence,
                    all_evidence,
                    f"motif {motif_id} ({role}) is a threat/possibility, not a completed material gain",
                    token=f"claim_motif_threat:{motif_id}",
                )
            if role is None:
                continue
            if role in roles:
                add(
                    "motif_role",
                    "supported",
                    sentence,
                    sorted(roles[role]),
                    f"motif {motif_id} role {role} grounded",
                )
            else:
                status = "contradicted" if roles else "unsupported"
                have = ",".join(sorted(roles)) or "none"
                add(
                    "motif_role",
                    status,
                    sentence,
                    all_evidence,
                    f"motif {motif_id} asserted role {role} not in vector (grounded roles: {have})",
                    token=f"claim_motif:{motif_id}:{role}",
                )


def critical_claim_claims(audit: Mapping[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """Return the claim failures that fail the deterministic gate.

    Shared by the gold evaluator and the deep narrative pipeline so both judge
    the same critical groups: contradicted/unverifiable outcome, unsupported
    move/best-move references, unsupported numbers, contradicted phase
    distribution, and contradicted/unsupported motif role or threat claims.
    """
    claims = audit.get("claims", [])
    if not isinstance(claims, list):
        claims = []
    grouped: dict[str, list[dict[str, Any]]] = {
        "outcome": [],
        "moves": [],
        "numbers": [],
        "phases": [],
        "motifs": [],
    }
    for claim in claims:
        if not isinstance(claim, Mapping):
            continue
        claim_type = claim.get("type")
        status = claim.get("status")
        if claim_type == "outcome" and status in ("contradicted", "unverifiable"):
            # Unknown result (`*`) cannot ground a win/loss/draw assertion: it is
            # unverifiable and must block publication like a contradiction (P122).
            grouped["outcome"].append(dict(claim))
        elif claim_type in ("move_reference", "best_move") and status == "unsupported":
            grouped["moves"].append(dict(claim))
        elif claim_type == "number" and status == "unsupported":
            grouped["numbers"].append(dict(claim))
        elif claim_type == "phase_distribution" and status == "contradicted":
            grouped["phases"].append(dict(claim))
        elif claim_type in ("motif_role", "motif_threat") and status in (
            "contradicted",
            "unsupported",
        ):
            grouped["motifs"].append(dict(claim))
    return grouped


def claim_violations(audit: Mapping[str, Any]) -> list[str]:
    """Short retry/gate tokens for critical claim failures (deduplicated)."""
    grouped = critical_claim_claims(audit)
    out: list[str] = []
    for claim in grouped["outcome"]:
        out.append(
            "claim_outcome:unverifiable"
            if claim.get("status") == "unverifiable"
            else "claim_outcome:contradicted"
        )
    for claim in grouped["moves"]:
        text = str(claim.get("text") or "").strip()
        if claim.get("type") == "best_move":
            san = text.split("správně bylo", 1)[-1].strip() or text
            out.append(f"claim_best_move:{san}")
        else:
            out.append(f"claim_move:{text}")
    for claim in grouped["numbers"]:
        out.append(f"claim_number:{str(claim.get('text') or '').strip()}")
    for _claim in grouped["phases"]:
        out.append("claim_phase:contradicted")
    for claim in grouped["motifs"]:
        token = str(claim.get("token") or "").strip()
        out.append(token or f"claim_motif:{claim.get('type')}")
    return list(dict.fromkeys(out))
