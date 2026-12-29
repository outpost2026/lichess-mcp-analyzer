"""MCP tool: lichess_human_feedback (thin S-layer human feedback surface).

One thin tool, four deterministic actions (no LLM, no new pattern engine):

* ``status`` - freshness + coverage of P0 retrieval and SQLite S-layer archive;
* ``sync``   - rebuild stale derived artifacts; unchanged inputs = 0 writes;
* ``search`` - BM25 + structured filters + RRF with abstention over live cards;
* ``gaps``   - annotation gap report (missing flag notes, game notes, top time).

Source of truth stays on disk; ``status``/``search``/``gaps`` are read-only.
"""

from __future__ import annotations

import time
from typing import Any

from lichess_analyzer_mcp.app import app
from lichess_analyzer_mcp.services import human_feedback as hf
from lichess_analyzer_mcp.services.audit import auditable
from lichess_analyzer_mcp.services.logger import get_logger

log = get_logger("human_feedback")


def _run_status(**_kwargs: Any) -> dict[str, Any]:
    return hf.feedback_status()


def _run_sync(*, include_eval: bool = False, **_kwargs: Any) -> dict[str, Any]:
    return hf.feedback_sync(include_eval=include_eval)


def _run_gaps(**_kwargs: Any) -> dict[str, Any]:
    return hf.feedback_gaps()


def _run_search(
    *, query: str = "", top_k: int = 5, filters: dict[str, Any] | None = None, **_kwargs: Any
) -> dict[str, Any]:
    return hf.feedback_search(query, top_k=top_k, filters=filters)


# P104: one dispatch map, one response shape family (action/status/schema/elapsed_ms).
_ACTION_HANDLERS = {
    "status": _run_status,
    "sync": _run_sync,
    "search": _run_search,
    "gaps": _run_gaps,
}
VALID_ACTIONS = tuple(_ACTION_HANDLERS)


@app.tool("lichess_human_feedback")
@auditable
async def lichess_human_feedback(
    action: str = "status",
    query: str = "",
    top_k: int = 5,
    game_id: str = "",
    color: str = "",
    classification: str = "",
    phase: str = "",
    motif: str = "",
    pattern: str = "",
    has_note: bool | None = None,
    is_flag: bool | None = None,
    kind: str = "",
    include_eval: bool = False,
):
    """Read/sync/search human-annotated chess feedback (S-layer), LLM-free.

    Actions:
      - "status": read-only freshness + coverage. Compares live sources with
        P0 artifacts (``data/human_retrieval/dataset_meta.json``) and the
        SQLite S-layer archive (``store_meta``) via ``dataset_sha256`` +
        ``notes_sha256`` (raw human_notes content); also reports reviews that
        lag behind raw notes (``review_missing`` / ``notes_newer_than_review``)
        and ``next_actions`` ("sync", "review").
      - "sync": rebuild only stale derived artifacts - P0 ``events.jsonl``,
        ``games.jsonl``, ``gap_report.json``, ``dataset_meta.json`` and/or the
        SQLite ``human_notes``/``human_games``/``human_events``/``store_meta``
        tables. Never edits notes/reviews/reports and never calls an LLM.
        Refuses to write when no reviewed games exist. Unchanged inputs
        perform zero writes and return ``noop=true``. A pre-existing
        ``eval_report.json`` is refreshed automatically; ``include_eval=true``
        generates it even when absent.
      - "search": BM25 (author claims + engine facts) + structured filters +
        RRF over live event cards with abstention (``matched=false`` +
        ``reason`` when there is no overlap/filter match). No stale index.
        ``top_k`` is clamped to 1-50 and the clamp is reported in ``clamped``.
      - "gaps": read-only annotation gap report per reviewed game.

    Use no action arguments for a quick health check; use ``action="sync"``
    after notes/review changes when ``status.next_actions`` asks for it.
    ``has_note``/``is_flag`` are tri-state (omit = no filter).

    Args:
        action: "status" | "sync" | "search" | "gaps"
        query: free-text query for action="search" (Czech or English tokens)
        top_k: number of results for search (clamped to 1-50, clamp is reported)
        game_id: filter events by 8-char Lichess game id
        color: filter by analysed colour ('white' | 'black')
        classification: filter by 'inaccuracy' | 'mistake' | 'blunder'
        phase: filter by 'opening' | 'middlegame' | 'endgame'
        motif: filter by engine motif label (e.g. 'fork')
        pattern: filter by pattern id (e.g. 'T', 'U', 'B')
        has_note: true = annotated only, false = unannotated only
        is_flag: true = engine flags only, false = non-flag events only
        kind: filter by event kind ('flag' | 'note_only' | 'time_budget')
        include_eval: action="sync" only - also build eval_report.json
    """
    act = str(action or "status").strip().lower()
    handler = _ACTION_HANDLERS.get(act)
    if handler is None:
        return {
            "status": "error",
            "reason": "invalid_action",
            "action": act,
            "allowed_actions": list(VALID_ACTIONS),
        }
    started = time.perf_counter()
    try:
        filters = {
            "game_id": game_id,
            "color": color,
            "classification": classification,
            "phase": phase,
            "motif": motif,
            "pattern": pattern,
            "has_note": has_note,
            "is_flag": is_flag,
            "kind": kind,
        }
        result = handler(
            query=query,
            top_k=top_k,
            include_eval=bool(include_eval),
            filters=filters,
        )
    except Exception as exc:  # noqa: BLE001 - MCP tools return error envelope
        log.exception("human_feedback %s failed", act)
        return {
            "status": "error",
            "action": act,
            "reason": "internal_error",
            "error": f"{type(exc).__name__}: {exc}",
            "elapsed_ms": round((time.perf_counter() - started) * 1000, 1),
        }
    result["elapsed_ms"] = round((time.perf_counter() - started) * 1000, 1)
    return result
