"""Human review (S-layer): deterministic join of player notes with engine facts.

Input: a ``human_notes_v1`` capture document, one report JSON and the game PGN.
Output: ``human_review_v1`` - per-note engine facts, deterministic verification
of move tokens mentioned in the free text, and game-level coverage numbers.

The deterministic part never needs an LLM. Optional LLM semantic coding
(``validate_llm_coding`` / ``build_llm_messages``) is strictly validated:

- every quote must be a verbatim substring of the corresponding note text,
- cause codes must come from the versioned codebook,
- no player-trait claims and no "pattern" wording from a single game.

The review is a coaching / candidate-generation artifact. It is NOT a pattern,
never enters deterministic detection and never changes the narrative fact pack.
"""

from __future__ import annotations

import io
import re
from typing import Any

SCHEMA = "human_review_v1"
VERSION = "1.0"
CODEBOOK_VERSION = "v1"
LLM_PROMPT_VERSION = "hr-v1"

CAUSE_CODES: dict[str, str] = {
    "tactical_oversight": "přehlédnutý taktický prostředek soupeře nebo vlastní (šach, braní, vidlička, mat)",
    "calculation_narrowing": "zúžení kalkulace / attention tunneling: přehlédnuté alternativy, překomplikovaná taktika, pseudoútok, ztráta plánu při výpočtu (bez nutně afektivní složky)",
    "no_plan_default": "chybějící plán / výchozí nebo reaktivní tah v klidné pozici",
    "threat_avoidance": "tah motivovaný obavou z hrozby (i když hrozba nemusí být reálná)",
    "affect_emotional": "emoce, spěch, nervozita, zbrklost, únava podle slov hráče (oddělené od calculation_narrowing)",
    "time_pressure": "časová tíseň výslovně zmíněná hráčem",
    "opening_knowledge_gap": "neznalost nebo nejistota v zahájení podle slov hráče",
    "auto_script": "automatický/šablonový režim bez kalkulace: šablonovitý vývoj, skript z jiné struktury, automatická výměna (AUTO_SCRIPT / P10)",
    "engine_understanding": "autor nerozumí engine verdiktu nebo nevidí refutaci (např. „nevím, proč je to tak hrubá chyba“)",
    "other": "jiná příčina, která se nehodí do žádné z výše uvedených kategorií",
}
CLAIM_TYPES = ("chess_mechanism", "move_identity", "self_report", "causal_attribution", "other")

_MOVE_TOKEN_RE = re.compile(
    r"(?<![A-Za-z0-9])(\d{1,3})(\.{1,3}|\u2026)\s*"
    r"((?:O-O(?:-O)?|[KQRBN]?[a-h]?[1-8]?x?[a-h][1-8](?:=[QRBN])?)[+#]?)"
)
_SUFFIX_RE = re.compile(r"[+#?!]+$")


def _norm_san(san: str) -> str:
    return _SUFFIX_RE.sub("", str(san or "").strip())


def extract_move_tokens(text: str) -> list[dict[str, Any]]:
    """Move tokens in Czech prose: "12. Rg1", "12... Qxf2+", "12\u2026 Qxf2+"."""
    tokens: list[dict[str, Any]] = []
    for match in _MOVE_TOKEN_RE.finditer(str(text or "")):
        number = int(match.group(1))
        marker = match.group(2)
        black = len(marker) > 1 or marker == "\u2026"
        tokens.append(
            {
                "token": match.group(0).strip(),
                "move_no": number,
                "side": "black" if black else "white",
                "ply": number * 2 if black else number * 2 - 1,
                "san": match.group(3),
                "start": match.start(),
                "end": match.end(),
            }
        )
    return tokens


def parse_pgn(pgn_text: str) -> dict[int, dict[str, Any]]:
    """Plies of the main line: board before, played SAN/UCI, resulting FEN."""
    import chess.pgn

    game = chess.pgn.read_game(io.StringIO(pgn_text or ""))
    if game is None:
        return {}
    board = game.board()
    out: dict[int, dict[str, Any]] = {}
    for index, move in enumerate(game.mainline_moves(), start=1):
        fen_before = board.fen()
        san = board.san(move)
        board.push(move)
        out[index] = {
            "ply": index,
            "san": san,
            "uci": move.uci(),
            "fen_before": fen_before,
            "fen_after": board.fen(),
        }
    return out


def _as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _as_int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        try:
            return int(value)
        except ValueError:
            return None
    return None


def _split_report(
    doc: dict[str, Any], color: str = ""
) -> tuple[dict[str, Any], dict[str, Any], str]:
    """Return (compact, detailed, found_color) for the requested perspective."""
    wanted = color if color in ("white", "black") else ""
    if isinstance(doc.get("white"), dict) or isinstance(doc.get("black"), dict):
        names = (
            [wanted] if wanted else [c for c in ("white", "black") if isinstance(doc.get(c), dict)]
        )
        for name in names:
            block = doc.get(name)
            if isinstance(block, dict):
                return (
                    _as_dict(block.get("compact")),
                    _as_dict(block.get("detailed")),
                    name,
                )
        return {}, {}, ""
    compact: dict[str, Any] = _as_dict(doc.get("compact"))
    detailed: dict[str, Any] = _as_dict(doc.get("detailed"))
    found = str(((compact.get("game") or {}).get("color")) or detailed.get("color") or "")
    if wanted and found and found != wanted:
        return {}, {}, found
    return compact, detailed, found or wanted


def _flags_by_ply(compact: dict[str, Any], detailed: dict[str, Any]) -> dict[int, dict[str, Any]]:
    """Normalised engine facts per flagged ply (detailed wins over compact)."""
    flags: dict[int, dict[str, Any]] = {}
    for item in compact.get("flags") or []:
        if not isinstance(item, dict):
            continue
        ply = _as_int(item.get("ply"))
        if ply is None:
            continue
        flags[ply] = {
            "classification": item.get("class"),
            "cp_loss": item.get("cp"),
            "wp_loss": item.get("wp_loss"),
            "best_move_san": item.get("best"),
            "eval_after_mover_cp": item.get("eval_after_mover_cp"),
            "eval_before_mover_cp": item.get("eval_before_mover_cp"),
        }
    for item in detailed.get("flagged_moves") or []:
        if not isinstance(item, dict):
            continue
        ply = _as_int(item.get("ply"))
        if ply is None:
            continue
        current = flags.get(ply, {})
        raw_lines = item.get("engine_lines")
        lines: list[Any] = raw_lines if isinstance(raw_lines, list) else []
        best_line = next(
            (line for line in lines if isinstance(line, dict) and line.get("rank") == 1), {}
        )
        flags[ply] = {
            "classification": item.get("classification", current.get("classification")),
            "cp_loss": item.get("cp_loss", current.get("cp_loss")),
            "wp_loss": item.get("wp_loss", current.get("wp_loss")),
            "best_move_san": item.get("best_move_san") or current.get("best_move_san"),
            "eval_after_mover_cp": item.get(
                "eval_after_mover_cp", current.get("eval_after_mover_cp")
            ),
            "eval_before_mover_cp": item.get(
                "eval_before_mover_cp", current.get("eval_before_mover_cp")
            ),
            "played_rank": item.get("played_rank"),
            "game_impact": item.get("game_impact"),
            "phase": item.get("phase"),
            "eval_source": item.get("eval_source"),
            "engine_best_pv": list(best_line.get("pv") or [])
            if isinstance(best_line, dict)
            else [],
        }
    return flags


def _verify_tokens(
    text: str,
    plies: dict[int, dict[str, Any]],
    flags: dict[int, dict[str, Any]],
) -> list[dict[str, Any]]:
    """Check every move token in one comment against the real game."""
    import chess

    checks: list[dict[str, Any]] = []
    for token in extract_move_tokens(text):
        tply = int(token["ply"])
        san = token["san"]
        verdict: dict[str, Any] = {
            "token": token["token"],
            "ply": tply,
            "san": san,
            "legal": False,
            "matches_played": False,
            "matches_engine_best": False,
            "status": "out_of_range",
        }
        played = plies.get(tply)
        flag = flags.get(tply)
        best = flag.get("best_move_san") if flag else None
        if best and _norm_san(best) == _norm_san(san):
            verdict["matches_engine_best"] = True
        if played is None:
            checks.append(verdict)
            continue
        try:
            board = chess.Board(played["fen_before"])
            move = board.parse_san(san)
            verdict["legal"] = True
            is_played = move.uci() == played["uci"]
            verdict["matches_played"] = is_played
            if is_played:
                verdict["status"] = "played_match"
            elif verdict["matches_engine_best"]:
                verdict["status"] = "engine_best_match"
            else:
                verdict["status"] = "legal_alternative"
        except Exception:  # noqa: BLE001 - illegal SAN in an otherwise valid text
            if verdict["matches_engine_best"]:
                verdict["status"] = "engine_best_match_illegal"
            else:
                verdict["status"] = "illegal"
        checks.append(verdict)
    return checks


def _engine_facts(
    flag: dict[str, Any] | None, snapshot: dict[str, Any] | None
) -> dict[str, Any] | None:
    snap = snapshot if isinstance(snapshot, dict) else {}
    if not flag and not snap:
        return None
    source = flag or {}
    return {
        "classification": source.get("classification", snap.get("classification")),
        "cp_loss": source.get("cp_loss", snap.get("cp_loss")),
        "wp_loss": source.get("wp_loss", snap.get("wp_loss")),
        "best_move_san": source.get("best_move_san", snap.get("best_move_san")),
        "eval_before_mover_cp": source.get(
            "eval_before_mover_cp", snap.get("eval_before_mover_cp")
        ),
        "eval_after_mover_cp": source.get("eval_after_mover_cp", snap.get("eval_after_mover_cp")),
        "played_rank": source.get("played_rank"),
        "game_impact": source.get("game_impact"),
        "phase": source.get("phase"),
        "engine_best_pv": list(source.get("engine_best_pv") or []),
        "eval_source": source.get("eval_source") or snap.get("eval_source"),
        "from_snapshot": not bool(flag),
    }


def _snapshot_matches(flag: dict[str, Any] | None, snapshot: dict[str, Any] | None) -> bool | None:
    if not flag or not isinstance(snapshot, dict):
        return None
    pairs = (
        ("classification", "classification"),
        ("cp_loss", "cp_loss"),
        ("best_move_san", "best_move_san"),
    )
    known = 0
    for flag_key, snap_key in pairs:
        left, right = flag.get(flag_key), snapshot.get(snap_key)
        if left is None or right is None:
            continue
        known += 1
        if isinstance(left, (int, float)) and isinstance(right, (int, float)):
            if abs(float(left) - float(right)) > 1e-6:
                return False
        elif str(left) != str(right):
            return False
    return True if known else None


def build_human_review(
    notes_doc: dict[str, Any],
    report_doc: dict[str, Any],
    pgn_text: str,
    *,
    color: str = "",
    notes_source: str = "",
    report_source: str = "",
    pgn_source: str = "",
    generated: str = "",
) -> dict[str, Any]:
    """Deterministic human review: coverage + per-note verification (no LLM)."""
    from .human_notes import validate_notes

    validate_notes(notes_doc)
    compact, detailed, found_color = _split_report(report_doc, color)
    chosen_color = color if color in ("white", "black") else found_color
    flags = _flags_by_ply(compact, detailed)
    plies = parse_pgn(pgn_text)

    move_notes = sorted(notes_doc.get("move_notes") or [], key=lambda item: int(item["ply"]))
    note_plies = [int(item["ply"]) for item in move_notes]
    commented_flags = [ply for ply in note_plies if ply in flags]
    uncommented = [ply for ply in sorted(flags) if ply not in set(note_plies)]
    coverage = round(len(commented_flags) / len(flags), 4) if flags else None
    any_share = round(len(note_plies) / len(plies), 4) if plies else None

    reviewed_notes: list[dict[str, Any]] = []
    token_counts: dict[str, int] = {}
    for note in move_notes:
        ply = int(note["ply"])
        snapshot = (
            note.get("engine_snapshot") if isinstance(note.get("engine_snapshot"), dict) else None
        )
        flag = flags.get(ply)
        played = plies.get(ply)
        tokens = _verify_tokens(str(note.get("text") or ""), plies, flags)
        for item in tokens:
            token_counts[item["status"]] = token_counts.get(item["status"], 0) + 1
        identity = {
            "san_match": bool(
                played and _norm_san(note.get("san", "")) == _norm_san(played["san"])
            ),
            "uci_match": bool(played and str(note.get("uci") or "").lower() == played["uci"]),
            "played_san": played["san"] if played else None,
            "in_report_flags": ply in flags,
        }
        reviewed_notes.append(
            {
                "ply": ply,
                "san": note.get("san", ""),
                "uci": note.get("uci", ""),
                "comment": note.get("text", ""),
                "created": note.get("created", ""),
                "updated": note.get("updated", ""),
                "written_after_analysis": bool(note.get("written_after_analysis", True)),
                "engine": _engine_facts(flag, snapshot),
                "engine_snapshot": snapshot,
                "snapshot_matches_report": _snapshot_matches(flag, snapshot),
                "identity": identity,
                "tokens": tokens,
                "llm": None,
            }
        )

    token_total = sum(token_counts.values())
    identity_mismatch = [
        n["ply"]
        for n in reviewed_notes
        if not (n["identity"]["san_match"] and n["identity"]["uci_match"])
    ]
    summary = {
        "notes_total": len(move_notes),
        "game_notes_total": len(notes_doc.get("game_notes") or []),
        "flagged_total": len(flags),
        "commented_flags": commented_flags,
        "uncommented_flagged_plies": uncommented,
        "comment_coverage": coverage,
        "commented_any_share": any_share,
        "pgn_plies": len(plies),
        "tokens_total": token_total,
        "token_status_counts": token_counts,
        "identity_mismatch_plies": identity_mismatch,
        "notes_identity_ok": len(reviewed_notes) - len(identity_mismatch),
        "written_before_analysis": [
            n["ply"] for n in reviewed_notes if not n["written_after_analysis"]
        ],
        "tokens_scope": (
            "tokens_* meri jen dalsi cislovane zminky tahu v textu komentare; "
            "poznamka sama je sparovana ukotvenim (ply/san/uci) a cislo tahu v textu nepotrebuje."
        ),
        "coverage_note": (
            "comment_coverage = komentované flagy / všechny flagy; "
            "commented_any_share = komentované tahy / všechny tahy v PGN. "
            "Self-report nema good_moves_control -> lift neni estimovatelny."
        ),
    }
    return {
        "schema": SCHEMA,
        "version": VERSION,
        "generated": generated,
        "status": "deterministic_only",
        "game_id": notes_doc.get("game_id", ""),
        "color": chosen_color,
        "source": {
            "notes": notes_source,
            "report": report_source,
            "pgn": pgn_source,
            "notes_updated": notes_doc.get("updated", ""),
            "depth": detailed.get("depth") if isinstance(detailed.get("depth"), dict) else None,
        },
        "engine_summary": summary,
        "notes": reviewed_notes,
        "game_notes": list(notes_doc.get("game_notes") or []),
        "llm": None,
    }


# --------------------------------------------------------------------------- #
# Optional LLM semantic coding (offline, on demand, validated)
# --------------------------------------------------------------------------- #


def build_llm_messages(review: dict[str, Any]) -> tuple[str, str]:
    """Return (system, user) prompts for semantic coding of the comments."""
    system = (
        "Jsi věcný kouč a kodér českých šachových komentářů. Dostaneš komentáře hráče k tahům "
        "a deterministická fakta enginu. Úkol: rozebrat slova hráče, ne hodnotit jeho osobnost. "
        "Vrať POUZE JSON objekt bez markdown bloku: "
        '{"summary": "2-4 věty česky: co komentáře říkají o průběhu hry (bez slova pattern)", '
        '"notes": [{"ply": <int>, "claims": [{"quote": "<přesná část komentáře>", '
        '"claim": "<parafráze tvrzení>", "claim_type": "chess_mechanism|move_identity|self_report|causal_attribution|other"}], '
        '"cause_codes": ["<kód z kódovníku>"], "affect_markers": ["<slovo z komentáře>"]}]}. '
        "Pravidla: (1) quote musí být přesná podsřízka komentáře; (2) cause_codes jen z kódovníku: "
        + "; ".join(f"{key} = {value}" for key, value in CAUSE_CODES.items())
        + "; (3) nepřidávej nové tahy, čísla ani fakta, která nejsou v komentáři nebo ve faktech; "
        "(4) napiš jen to, co hráč skutečně řekl - co je self-report, označ claim_type=self_report; "
        "(5) žádné tvrzení o trvalých rysech hráče a žádné slovo pattern; (6) každý komentovaný tah "
        "uveď právě jednou; (7) affect_markers jsou jen doslovná slova z komentáře."
    )
    lines: list[str] = ["KOMENTÁŘE A FAKTA:"]
    for note in review.get("notes") or []:
        engine = note.get("engine") or {}
        lines.append(
            f"\n[ply {note['ply']}] {note.get('san', '')} | "
            f"engine: {engine.get('classification')}, cp_loss={engine.get('cp_loss')}, "
            f"best={engine.get('best_move_san')}"
        )
        lines.append("komentář: " + str(note.get("comment", "")))
        if note.get("tokens"):
            lines.append(
                "tokeny: " + "; ".join(f"{t['token']} -> {t['status']}" for t in note["tokens"])
            )
    return system, "\n".join(lines)


def _strip_fences(text: str) -> str:
    raw = str(text or "").strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```[a-zA-Z]*\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
    return raw.strip()


def validate_llm_coding(payload: Any, review: dict[str, Any]) -> dict[str, Any]:
    """Fail-closed validation of LLM coding against the comments it quotes."""
    if not isinstance(payload, dict):
        raise ValueError("llm_invalid_root")
    notes = payload.get("notes")
    summary = payload.get("summary")
    if not isinstance(notes, list):
        raise ValueError("llm_invalid_notes")
    if not isinstance(summary, str) or not summary.strip() or len(summary) > 1500:
        raise ValueError("llm_invalid_summary")
    if re.search(r"pattern", summary, re.I):
        raise ValueError("llm_forbidden_word")
    comments = {int(n["ply"]): str(n.get("comment") or "") for n in review.get("notes") or []}
    seen: set[int] = set()
    clean_notes: list[dict[str, Any]] = []
    for item in notes:
        if not isinstance(item, dict):
            raise ValueError("llm_invalid_note")
        ply = _as_int(item.get("ply"))
        if ply is None:
            raise ValueError("llm_invalid_ply")
        if ply not in comments or ply in seen:
            raise ValueError("llm_unknown_or_duplicate_ply")
        seen.add(ply)
        text = comments[ply]
        codes = item.get("cause_codes")
        if not isinstance(codes, list) or any(
            not isinstance(c, str) or c not in CAUSE_CODES for c in codes
        ):
            raise ValueError("llm_invalid_cause_code")
        markers = item.get("affect_markers", [])
        if not isinstance(markers, list) or any(
            not isinstance(m, str) or m not in text for m in markers
        ):
            raise ValueError("llm_invalid_affect_marker")
        claims = item.get("claims", [])
        if not isinstance(claims, list):
            raise ValueError("llm_invalid_claims")
        clean_claims: list[dict[str, Any]] = []
        for claim in claims:
            if not isinstance(claim, dict):
                raise ValueError("llm_invalid_claim")
            quote = claim.get("quote")
            text_claim = claim.get("claim")
            claim_type = claim.get("claim_type", "other")
            if not isinstance(quote, str) or not quote.strip() or quote not in text:
                raise ValueError("llm_quote_not_verbatim")
            if not isinstance(text_claim, str) or not text_claim.strip():
                raise ValueError("llm_invalid_claim_text")
            if claim_type not in CLAIM_TYPES:
                raise ValueError("llm_invalid_claim_type")
            clean_claims.append(
                {"quote": quote, "claim": text_claim.strip(), "claim_type": claim_type}
            )
        clean_notes.append(
            {
                "ply": ply,
                "cause_codes": list(dict.fromkeys(codes)),
                "affect_markers": list(dict.fromkeys(markers)),
                "claims": clean_claims,
            }
        )
    missing = sorted(set(comments) - seen)
    if missing:
        raise ValueError(f"llm_missing_plies:{missing}")
    return {"summary": summary.strip(), "notes": clean_notes}


def apply_llm_coding(
    review: dict[str, Any],
    coding: dict[str, Any],
    *,
    provider: str,
    model: str,
) -> dict[str, Any]:
    """Attach validated coding to a review and switch its status."""
    clean = validate_llm_coding(coding, review)
    by_ply = {item["ply"]: item for item in clean["notes"]}
    for note in review.get("notes") or []:
        note["llm"] = by_ply.get(int(note["ply"]))
    review["llm"] = {
        "provider": provider,
        "model": model,
        "codebook_version": CODEBOOK_VERSION,
        "prompt_version": LLM_PROMPT_VERSION,
        "summary": clean["summary"],
    }
    review["status"] = "llm_coded"
    return review


def parse_llm_coding(content: str, review: dict[str, Any]) -> dict[str, Any]:
    """Parse raw LLM text and validate it (raises ValueError)."""
    import json

    try:
        payload = json.loads(_strip_fences(content))
    except json.JSONDecodeError as exc:
        raise ValueError("llm_not_json") from exc
    return validate_llm_coding(payload, review)
