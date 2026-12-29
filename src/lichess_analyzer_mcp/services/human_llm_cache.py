"""Per-note LLM coding cache for the S-layer (CP1, offline).

One cache file per game lives under ``<data_dir>/human_llm_cache/<game_id>.json``.
Entries are keyed by a canonical hash over game, ply, note text, codebook
version, prompt version and model. Fetching for retrieval is read-only and
never creates the cache directory; writes are atomic (tmp + fsync + replace)
and a corrupt file is never overwritten with an empty one.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any

CACHE_SCHEMA = "human_llm_cache_v1"
_GAME_ID_RE = re.compile(r"^[A-Za-z0-9]{8}$")
_USAGE_KEYS = (
    "prompt_tokens",
    "completion_tokens",
    "total_tokens",
    "cost_usd",
    "cost_basis",
    "reported_cost_usd",
    "latency_s",
)


def validate_game_id(game_id: str) -> str:
    """Return a validated 8-character Lichess game id or raise ValueError."""
    if not isinstance(game_id, str) or not _GAME_ID_RE.fullmatch(game_id):
        raise ValueError("invalid_game_id")
    return game_id


def text_sha256(text: str) -> str:
    return hashlib.sha256(str(text).encode("utf-8")).hexdigest()


def cache_key(
    game_id: str,
    ply: int,
    text: str,
    *,
    codebook_version: str,
    prompt_version: str,
    model: str,
) -> str:
    """Canonical cache key (independent of dict insertion order)."""
    payload = {
        "game_id": game_id,
        "ply": int(ply),
        "text": str(text),
        "codebook_version": codebook_version,
        "prompt_version": prompt_version,
        "model": str(model or ""),
    }
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def cache_path(data_dir: str | Path, game_id: str) -> Path:
    validate_game_id(game_id)
    return Path(data_dir) / "human_llm_cache" / f"{game_id}.json"


def blank_cache_doc(game_id: str) -> dict[str, Any]:
    validate_game_id(game_id)
    return {"schema": CACHE_SCHEMA, "game_id": game_id, "entries": {}, "failures": {}}


def load_cache_doc(data_dir: str | Path, game_id: str) -> tuple[dict[str, Any] | None, str | None]:
    """Read the cache file read-only. Missing file => empty doc, no error.

    Corrupt or invalid file => ``(None, error)``; callers must not overwrite it.
    """
    path = cache_path(data_dir, game_id)
    if not path.is_file():
        return blank_cache_doc(game_id), None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return None, f"cache_corrupt:{type(exc).__name__}"
    if not isinstance(raw, dict):
        return None, "cache_corrupt:not_object"
    entries = raw.get("entries")
    failures = raw.get("failures")
    if not isinstance(entries, dict):
        return None, "cache_corrupt:entries_not_object"
    if failures is not None and not isinstance(failures, dict):
        return None, "cache_corrupt:failures_not_object"
    return {
        "schema": str(raw.get("schema") or CACHE_SCHEMA),
        "game_id": str(raw.get("game_id") or game_id),
        "entries": entries,
        "failures": failures or {},
    }, None


def save_cache_doc(data_dir: str | Path, game_id: str, doc: dict[str, Any]) -> Path:
    """Atomically write the cache file (tmp in the same dir, fsync, replace)."""
    path = cache_path(data_dir, game_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    payload = json.dumps(doc, ensure_ascii=False, indent=2) + "\n"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(payload)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)
    return path


def entry_is_fresh(
    entry: Any,
    *,
    ply: int,
    text: str,
    codebook_version: str,
    prompt_version: str | None = None,
    model: str | None = None,
) -> bool:
    """True when a cache entry matches the current note text and versions."""
    if not isinstance(entry, dict):
        return False
    llm = entry.get("llm")
    if not isinstance(llm, dict):
        return False
    codes = llm.get("cause_codes")
    if not isinstance(codes, list) or not codes:
        return False
    if entry.get("text_sha256") != text_sha256(text):
        return False
    if entry.get("codebook_version") != codebook_version:
        return False
    if prompt_version is not None and entry.get("prompt_version") != prompt_version:
        return False
    if model is not None and entry.get("model") != model:
        return False
    llm_ply = llm.get("ply")
    if isinstance(llm_ply, bool) or not isinstance(llm_ply, int) or llm_ply != int(ply):
        return False
    return True


def fresh_entry_from_doc(
    doc: dict[str, Any] | None,
    *,
    ply: int,
    text: str,
    codebook_version: str,
    prompt_version: str | None = None,
    model: str | None = None,
) -> dict[str, Any] | None:
    """Pick the newest fresh entry from an already loaded cache document."""
    if not isinstance(doc, dict):
        return None
    entries = doc.get("entries")
    if not isinstance(entries, dict):
        return None
    best: dict[str, Any] | None = None
    best_key: tuple[str, str] = ("", "")
    for key, entry in entries.items():
        if not entry_is_fresh(
            entry,
            ply=ply,
            text=text,
            codebook_version=codebook_version,
            prompt_version=prompt_version,
            model=model,
        ):
            continue
        created = str(entry.get("created_at") or "")
        candidate_key = (created, str(key))
        if best is None or candidate_key > best_key:
            best = entry
            best_key = candidate_key
    return best


def find_fresh_entry(
    data_dir: str | Path,
    game_id: str,
    ply: int,
    text: str,
    *,
    codebook_version: str,
    prompt_version: str | None = None,
    model: str | None = None,
) -> dict[str, Any] | None:
    """Read-only lookup of a fresh validated entry for one note."""
    try:
        doc, error = load_cache_doc(data_dir, game_id)
    except ValueError:
        return None
    if doc is None or error:
        return None
    return fresh_entry_from_doc(
        doc,
        ply=ply,
        text=text,
        codebook_version=codebook_version,
        prompt_version=prompt_version,
        model=model,
    )


def build_usage(token_log: Any) -> dict[str, Any]:
    """Extract scalar usage fields from an LLM client token log."""
    if not isinstance(token_log, dict):
        return {}
    usage: dict[str, Any] = {}
    for key in _USAGE_KEYS:
        value = token_log.get(key)
        if value is None:
            continue
        if isinstance(value, bool) or not isinstance(value, (int, float, str)):
            continue
        usage[key] = value
    return usage


def make_entry(
    llm: dict[str, Any],
    text: str,
    *,
    codebook_version: str,
    prompt_version: str,
    model: str,
    provider: str,
    verifier_version: str | None,
    usage: dict[str, Any],
    created_at: str,
    attempts: int,
) -> dict[str, Any]:
    return {
        "llm": llm,
        "text_sha256": text_sha256(text),
        "codebook_version": codebook_version,
        "prompt_version": prompt_version,
        "model": model,
        "provider": provider,
        "verifier_version": verifier_version,
        "usage": usage,
        "created_at": created_at,
        "attempts": int(attempts),
    }


def validate_note_coding_v1(parsed: Any, *, ply: int, text: str) -> dict[str, Any]:
    """Validate a single-note v1 coding using the review validator (fail-closed)."""
    from lichess_analyzer_mcp.services.human_review import validate_llm_coding  # noqa: PLC0415

    if not isinstance(parsed, dict):
        raise ValueError("llm_invalid_root")
    claims = parsed.get("claims")
    if not isinstance(claims, list) or not claims:
        raise ValueError("empty_claims")
    item: dict[str, Any] = {"ply": int(ply)}
    for key in ("cause_codes", "affect_markers", "claims"):
        if key in parsed:
            item[key] = parsed[key]
    clean = validate_llm_coding(
        {"notes": [item], "summary": "single note"},
        {"notes": [{"ply": int(ply), "comment": str(text)}]},
    )
    return clean["notes"][0]


def build_note_prompt_v1(
    *,
    text: str,
    ply: int,
    san: str = "",
    fen_before: str | None = None,
    engine_context: dict[str, Any] | None = None,
    cause_codes: dict[str, str] | None = None,
    claim_types: tuple[str, ...] | list[str] | None = None,
) -> tuple[str, str]:
    """Build (system, user) prompts for coding exactly one move note."""
    codes = cause_codes or {}
    types = list(claim_types or ())
    system = (
        "Jsi věcný kodér českých šachových komentářů k jednomu tahu. "
        "Dostaneš text jedné poznámky hráče a oddělený kontext enginu. "
        "Vrať POUZE jeden JSON objekt bez markdown bloku: "
        '{"cause_codes": ["<kód z kódovníku>"], '
        '"affect_markers": ["<doslovné slovo z textu poznámky>"], '
        '"claims": [{"quote": "<přesná část textu poznámky>", "claim": "<krátká parafráze>", '
        '"claim_type": "' + "|".join(types) + '"}]}. '
        "Pravidla: (1) quote i affect_markers musí být přesné části textu poznámky, "
        "nikdy z kontextu enginu; (2) cause_codes jen z kódovníku: "
        + "; ".join(f"{key} = {value}" for key, value in codes.items())
        + "; (3) alespoň jeden claim s neprázdným quote; (4) nic nevymýšlej, "
        "žádné trvalé rysy hráče a žádné slovo pattern."
    )
    engine = engine_context or {}
    lines = [
        "TEXT POZNÁMKY HRÁČE (jediný zdroj citací a affect_markers):",
        str(text),
        "",
        "KONTEXT TAHU (není zdroj citací):",
        f"ply: {int(ply)}",
        f"san: {san or ''}",
        f"fen_before: {fen_before if fen_before else 'null'}",
        "",
        "ENGINE KONTEXT (pomocný, není zdroj citací):",
        f"classification: {engine.get('classification')}",
        f"best_move_san: {engine.get('best_move_san')}",
    ]
    return system, "\n".join(lines)


__all__ = [
    "CACHE_SCHEMA",
    "blank_cache_doc",
    "build_note_prompt_v1",
    "build_usage",
    "cache_key",
    "cache_path",
    "entry_is_fresh",
    "find_fresh_entry",
    "fresh_entry_from_doc",
    "load_cache_doc",
    "make_entry",
    "save_cache_doc",
    "text_sha256",
    "validate_game_id",
    "validate_note_coding_v1",
]
