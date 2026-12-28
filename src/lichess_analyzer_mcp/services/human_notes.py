"""Human-feedback capture (S-layer): per-game notes anchored to plies.

The note document is the *capture* format only (``human_notes_v1``). It stores
what the player wrote, when, and a server-side snapshot of the engine facts at
that moment. It is deliberately NOT a pattern and it never enters the
deterministic detection path or the narrative fact pack. See
``docs/PATTERN_DISCOVERY_METHODOLOGY.md`` (S-layer) for the evidence rules.

The functions here are pure: the bridge owns locking, timestamps and disk IO.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

SCHEMA = "human_notes_v1"
NOTE_TEXT_MAX = 4000
MOVE_NOTES_MAX = 400
GAME_NOTES_MAX = 10
GAME_ID_RE = re.compile(r"^[A-Za-z0-9]{8}$")
GAME_NOTE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,24}$")
SAN_RE = re.compile(r"^(?:O-O(?:-O)?|[KQRBN]?[a-h]?[1-8]?x?[a-h][1-8](?:=[QRBN])?)[+#]?$")
UCI_RE = re.compile(r"^[a-h][1-8][a-h][1-8][qrbn]?$")

SNAPSHOT_KEYS = (
    "color",
    "depth",
    "classification",
    "cp_loss",
    "wp_loss",
    "best_move_san",
    "eval_before_mover_cp",
    "eval_after_mover_cp",
    "run_id",
    "eval_source",
    "source_report",
)
_SNAPSHOT_TEXT = {
    "color",
    "classification",
    "best_move_san",
    "run_id",
    "eval_source",
    "source_report",
}
_SNAPSHOT_NUM = {"depth", "cp_loss", "wp_loss", "eval_before_mover_cp", "eval_after_mover_cp"}

_MOVE_ALLOWED = {"kind", "ply", "san", "uci", "text", "written_after_analysis"}
_GAME_ALLOWED = {"kind", "id", "text", "written_after_analysis"}


class NotesError(ValueError):
    """Validation or storage error with a stable machine code."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(code if not detail else f"{code}: {detail}")
        self.code = code
        self.detail = detail


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def empty_notes(game_id: str) -> dict[str, Any]:
    if not isinstance(game_id, str) or not GAME_ID_RE.fullmatch(game_id):
        raise NotesError("invalid_game_id", "expected 8 alphanumerics")
    return {
        "schema": SCHEMA,
        "game_id": game_id,
        "updated": "",
        "game_notes": [],
        "move_notes": [],
    }


def _clean_text(value: Any) -> str:
    if not isinstance(value, str):
        raise NotesError("invalid_text", "text must be a string")
    text = value.replace("\r\n", "\n").replace("\r", "\n").strip()
    if len(text) > NOTE_TEXT_MAX:
        raise NotesError("note_too_long", f"max {NOTE_TEXT_MAX} characters")
    return text


def _clean_bool(value: Any) -> bool:
    if not isinstance(value, bool):
        raise NotesError("invalid_boolean", "written_after_analysis must be a JSON boolean")
    return value


def _clean_san(value: Any) -> str:
    if value is None or value == "":
        return ""
    if not isinstance(value, str):
        raise NotesError("invalid_san")
    san = value.strip()
    if len(san) > 16 or not SAN_RE.fullmatch(san):
        raise NotesError("invalid_san", san[:24])
    return san


def _clean_uci(value: Any) -> str:
    if value is None or value == "":
        return ""
    if not isinstance(value, str):
        raise NotesError("invalid_uci")
    uci = value.strip().lower()
    if not UCI_RE.fullmatch(uci):
        raise NotesError("invalid_uci", uci[:16])
    return uci


def _clean_ply(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise NotesError("invalid_ply", "ply must be an integer")
    if not 1 <= value <= 400:
        raise NotesError("invalid_ply", "ply must be within 1..400")
    return value


def sanitize_snapshot(value: Any) -> dict[str, Any] | None:
    """Keep only known snapshot fields with safe scalar types."""
    if not isinstance(value, dict):
        return None
    out: dict[str, Any] = {}
    for key in SNAPSHOT_KEYS:
        raw = value.get(key)
        if key in _SNAPSHOT_TEXT:
            out[key] = raw.strip()[:200] if isinstance(raw, str) and raw.strip() else None
        elif key in _SNAPSHOT_NUM:
            if isinstance(raw, bool) or not isinstance(raw, (int, float)):
                out[key] = None
            else:
                out[key] = int(raw) if key == "depth" else float(raw)
    if out.get("color") not in ("white", "black"):
        out["color"] = None
    if out.get("depth") is not None and out["depth"] < 0:
        out["depth"] = None
    return out


def _validate_existing_note(note: Any, *, kind: str) -> None:
    if not isinstance(note, dict):
        raise NotesError("notes_store_corrupt", f"{kind} note is not an object")
    if kind == "move":
        required = {
            "ply",
            "san",
            "uci",
            "text",
            "created",
            "updated",
            "written_after_analysis",
            "engine_snapshot",
        }
    else:
        required = {"id", "text", "created", "updated", "written_after_analysis"}
    if not required <= set(note):
        raise NotesError("notes_store_corrupt", f"{kind} note misses fields")
    if not isinstance(note.get("text"), str) or not note["text"].strip():
        raise NotesError("notes_store_corrupt", f"{kind} note has no text")
    if not isinstance(note.get("written_after_analysis"), bool):
        raise NotesError("notes_store_corrupt", f"{kind} note flag is not boolean")
    if kind == "move":
        _clean_ply(note.get("ply"))
        if note.get("engine_snapshot") is not None and not isinstance(
            note["engine_snapshot"], dict
        ):
            raise NotesError("notes_store_corrupt", "engine_snapshot must be an object or null")
    else:
        if not isinstance(note.get("id"), str) or not GAME_NOTE_ID_RE.fullmatch(note["id"]):
            raise NotesError("notes_store_corrupt", "invalid game note id")


def validate_notes(doc: Any) -> None:
    """Raise NotesError('notes_store_corrupt') when the document shape is broken."""
    if not isinstance(doc, dict):
        raise NotesError("notes_store_corrupt", "document is not an object")
    if doc.get("schema") != SCHEMA:
        raise NotesError("notes_store_corrupt", "unknown schema")
    game_id = doc.get("game_id")
    if not isinstance(game_id, str) or not GAME_ID_RE.fullmatch(game_id):
        raise NotesError("notes_store_corrupt", "invalid game_id")
    if not isinstance(doc.get("updated"), str):
        raise NotesError("notes_store_corrupt", "updated must be a string")
    game_notes = doc.get("game_notes")
    move_notes = doc.get("move_notes")
    if not isinstance(game_notes, list) or not isinstance(move_notes, list):
        raise NotesError("notes_store_corrupt", "note lists must be arrays")
    if len(game_notes) > GAME_NOTES_MAX or len(move_notes) > MOVE_NOTES_MAX:
        raise NotesError("notes_store_corrupt", "too many notes")
    seen_ids: set[str] = set()
    for note in game_notes:
        _validate_existing_note(note, kind="game")
        if note["id"] in seen_ids:
            raise NotesError("notes_store_corrupt", "duplicate game note id")
        seen_ids.add(note["id"])
    seen_plies: set[int] = set()
    for note in move_notes:
        _validate_existing_note(note, kind="move")
        if note["ply"] in seen_plies:
            raise NotesError("notes_store_corrupt", "duplicate move note ply")
        seen_plies.add(note["ply"])


def apply_note(
    doc: dict[str, Any],
    payload: Any,
    *,
    engine_snapshot: dict[str, Any] | None = None,
    flag_san: str = "",
    flag_uci: str = "",
    now: str | None = None,
) -> dict[str, Any]:
    """Upsert (or delete, when text is empty) one note and return the document.

    ``engine_snapshot`` is filled by the bridge from the report that owns the
    ply. Existing snapshots are never silently replaced by ``None``.
    """
    validate_notes(doc)
    if not isinstance(payload, dict):
        raise NotesError("invalid_payload", "body must be a JSON object")
    kind = payload.get("kind")
    if kind not in ("move", "game"):
        raise NotesError("invalid_note_kind", "kind must be move or game")
    allowed = _MOVE_ALLOWED if kind == "move" else _GAME_ALLOWED
    unknown = sorted(set(payload) - allowed)
    if unknown:
        raise NotesError("unknown_note_field", ",".join(unknown))
    text = _clean_text(payload.get("text"))
    written_after = _clean_bool(payload.get("written_after_analysis", True))
    stamp = now or utc_now()

    if kind == "game":
        note_id = payload.get("id") or "game"
        if not isinstance(note_id, str) or not GAME_NOTE_ID_RE.fullmatch(note_id):
            raise NotesError("invalid_game_note_id")
        notes = doc["game_notes"]
        index = next((i for i, item in enumerate(notes) if item.get("id") == note_id), -1)
        if not text:
            if index >= 0:
                notes.pop(index)
                doc["updated"] = stamp
            return doc
        if index >= 0:
            notes[index] = {
                **notes[index],
                "text": text,
                "updated": stamp,
                "written_after_analysis": written_after,
            }
        else:
            if len(notes) >= GAME_NOTES_MAX:
                raise NotesError("too_many_notes", f"max {GAME_NOTES_MAX} game notes")
            notes.append(
                {
                    "id": note_id,
                    "text": text,
                    "created": stamp,
                    "updated": stamp,
                    "written_after_analysis": written_after,
                }
            )
        doc["updated"] = stamp
        return doc

    ply = _clean_ply(payload.get("ply"))
    san = _clean_san(payload.get("san") or flag_san)
    uci = _clean_uci(payload.get("uci") or flag_uci)
    notes = doc["move_notes"]
    index = next((i for i, item in enumerate(notes) if item.get("ply") == ply), -1)
    if not text:
        if index >= 0:
            notes.pop(index)
            doc["updated"] = stamp
        return doc
    existing = notes[index] if index >= 0 else None
    if existing is not None:
        created = existing.get("created") or stamp
        snapshot = (
            sanitize_snapshot(engine_snapshot)
            if engine_snapshot is not None
            else existing.get("engine_snapshot")
        )
        note = {
            "ply": ply,
            "san": san or existing.get("san") or "",
            "uci": uci or existing.get("uci") or "",
            "text": text,
            "created": created,
            "updated": stamp,
            "written_after_analysis": written_after,
            "engine_snapshot": snapshot,
        }
        notes[index] = note
    else:
        if len(notes) >= MOVE_NOTES_MAX:
            raise NotesError("too_many_notes", f"max {MOVE_NOTES_MAX} move notes")
        notes.append(
            {
                "ply": ply,
                "san": san,
                "uci": uci,
                "text": text,
                "created": stamp,
                "updated": stamp,
                "written_after_analysis": written_after,
                "engine_snapshot": sanitize_snapshot(engine_snapshot),
            }
        )
    notes.sort(key=lambda item: item["ply"])
    doc["updated"] = stamp
    return doc
