"""Deep-only local single-user history facts (shared by coach + bridge cache identity).

The history projection reads the mutable local `analytics.db`. Keeping this
helper in a service module lets the bridge recompute the *current* history
snapshot when checking a deep narrative cache row (GT-139 / P58).
"""

from __future__ import annotations

import os
from typing import Any

_EMPTY_HISTORY: dict[str, Any] = {"available": False, "prior_games": 0, "patterns": {}}


def _default_db_path() -> str:
    db_path = os.environ.get("LICHESS_ANALYTICS_DB", "").strip()
    if db_path:
        return db_path
    project_root = os.path.dirname(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    )
    return os.path.join(project_root, "data", "analytics.db")


def deep_history_facts(
    game_id: str,
    patterns: Any,
    detector_version: str,
    *,
    db_path: str | None = None,
) -> dict[str, Any]:
    """Build deep-only history facts from the local single-user DB.

    History is optional context; a missing DB/table yields an explicit gap,
    never guessed statistics. The caller decides whether the user allowed
    history. `db_path=""` means no local DB is available; `None` resolves the
    environment/default project path (coach subprocess behaviour).
    """
    from lichess_analyzer_mcp.services.deep_facts import build_history_facts

    path = _default_db_path() if db_path is None else str(db_path).strip()
    if not path or not os.path.isfile(path):
        return build_history_facts(patterns, _EMPTY_HISTORY)
    pattern_ids = [
        str(pattern.get("pattern_id"))
        for pattern in (patterns or [])
        if isinstance(pattern, dict) and pattern.get("pattern_id")
    ]
    try:
        from scripts.analytics_db import player_history

        history = player_history(
            path,
            current_game_id=game_id,
            pattern_ids=pattern_ids,
            detector_version=detector_version or None,
        )
    except Exception:  # noqa: BLE001 - optional local context must not fail analysis
        history = _EMPTY_HISTORY
    return build_history_facts(patterns, history)
