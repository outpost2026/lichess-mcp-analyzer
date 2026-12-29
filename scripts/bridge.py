#!/usr/bin/env python3
"""Local HTTP bridge between the browser add-on and the coaching pipeline.

The browser cannot start Python, so an MV3 extension talks to this process over
127.0.0.1 instead. The bridge owns the queue, the timeout and the subprocess;
the extension owns nothing but presentation.

Design notes (see docs/04_BROWSER_ADDON_PLAN.md):

* Job-based, never synchronous. One pipeline run measured 32 s, which is past
  the 30 s `fetch` limit of an MV3 service worker.
* Bind 127.0.0.1 only. Authentication is a 32-byte token; the Origin allowlist
  is defence in depth, not the boundary.
* One worker, FIFO. Two clicks must never start two Stockfish processes.
* The pipeline writes into data/reports/, the extension only downloads.

Examples
--------
    .venv\\Scripts\\python.exe -X utf8 scripts\\bridge.py --print-token
    .venv\\Scripts\\python.exe -X utf8 scripts\\bridge.py --port 8765
"""

from __future__ import annotations

import argparse
import json
import os
import queue
import re
import secrets
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable
from urllib.parse import parse_qs, urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
from scripts.analytics_db import (  # noqa: E402  (ROOT must be on sys.path)
    default_db_path,
    game_detail,
    get_narrative,
    human_archive_summary,
    ingest_report,
    narrative_identity_matches,
    opening_summary,
    phase_summary,
    player_history,
    put_narrative,
    recent_games,
    summary as analytics_summary,
    sync_human_feedback,
    top_patterns,
)
from scripts.acpl_metrics import (  # noqa: E402  (ROOT must be on sys.path)
    clean_acpl as _acpl_without_mate_outliers,
    clean_phases as _phases_without_mate_outliers,
)

from lichess_analyzer_mcp.services.game_analyzer import (  # noqa: E402
    clock_timeline_for_game,
)
from lichess_analyzer_mcp.services.human_notes import (  # noqa: E402
    NotesError,
    apply_note as _apply_human_note,
    empty_notes as _empty_notes,
    validate_notes as _validate_human_notes,
)

DATA_DIR = os.path.join(ROOT, "data")
REPORTS_DIR = os.path.join(DATA_DIR, "reports")
HUMAN_NOTES_DIR = os.path.join(DATA_DIR, "human_notes")
TOKEN_PATH = os.path.join(DATA_DIR, "bridge_token")
COACH = os.path.join(ROOT, "scripts", "coach_single.py")
COACH_FULL = os.path.join(ROOT, "scripts", "coach.py")
POSITION_SCRIPT = os.path.join(ROOT, "scripts", "analyze_position.py")

VERSION = "0.9.4"
# Narrative generation always runs as an async /jobs task in the extension.
# Both depths use the deep coach budget (120 s total, 85 s engine) so a cold
# long-game analysis can complete and be cached instead of leaving only a few
# seconds for the LLM. Subprocess ceiling 150 s; frontend job deadline 240 s.
NARRATIVE_TIMEOUT_S = 180.0
NARRATIVE_DEEP_TIMEOUT_S = 180.0
POSITION_TIMEOUT_S = 240.0  # single-position MultiPV deep-dive (d20-d24)
POSITION_DEPTHS = (16, 18, 20, 22, 24)
DEFAULT_NARRATIVE_DEPTH = "compact"
DEFAULT_NARRATIVE_PROFILE = "default"
NARRATIVE_COLORS = ("white", "black")
GAME_ID_RE = re.compile(r"^[A-Za-z0-9]{8}$")
FILE_RE = re.compile(r"^[A-Za-z0-9._-]+\.json$")
COLORS = ("white", "black", "both")
DEPTHS = (8, 10, 12, 14, 16, 18, 20)
ALLOWED_ORIGINS = ("https://lichess.org", "https://www.lichess.org")
EXTENSION_ORIGIN_PREFIX = "chrome-extension://"
MAX_QUEUE = 20
JOB_TIMEOUT_S = 900
TIMELINE_TIMEOUT_S = 240
TIMELINE_TTL_S = 300
MAX_BODY_BYTES = 4096
# A human note may be up to 4000 characters, so the notes route gets its own
# body ceiling while every other route keeps the strict 4 KB limit.
NOTES_MAX_BODY_BYTES = 16384


class PipelineError(RuntimeError):
    """The pipeline failed; the message is shown to the user verbatim."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


# --------------------------------------------------------------------------- #
# token
# --------------------------------------------------------------------------- #


def load_or_create_token(path: str = TOKEN_PATH) -> str:
    """Read the bridge token, creating it on first run."""
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as fh:
            token = fh.read().strip()
        if token:
            return token
    token = secrets.token_hex(32)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(token)
    return token


# --------------------------------------------------------------------------- #
# jobs
# --------------------------------------------------------------------------- #


class JobStore:
    """In-memory job table plus a bounded FIFO of pending jobs."""

    def __init__(self, max_queue: int = MAX_QUEUE) -> None:
        self.max_queue = max_queue
        self._lock = threading.Lock()
        self._jobs: dict[str, dict[str, Any]] = {}
        self._queue: queue.Queue[str] = queue.Queue()

    def submit(self, request: dict[str, Any]) -> dict[str, Any] | None:
        """Create a job, or return None when the queue is full."""
        with self._lock:
            pending = sum(1 for j in self._jobs.values() if j["state"] == "queued")
            if pending >= self.max_queue:
                return None
            job_id = uuid.uuid4().hex
            job = {
                "job_id": job_id,
                "state": "queued",
                "request": request,
                "result": None,
                "error": None,
                "created": time.time(),
            }
            self._jobs[job_id] = job
            self._queue.put(job_id)
            return job

    def get(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return dict(job) if job else None

    def set_state(self, job_id: str, state: str, **fields: Any) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return
            job["state"] = state
            job.update(fields)

    def next_job(self) -> dict[str, Any]:
        job_id = self._queue.get()
        with self._lock:
            return dict(self._jobs[job_id])

    def pending(self) -> int:
        with self._lock:
            return sum(1 for j in self._jobs.values() if j["state"] == "queued")

    def running(self) -> int:
        with self._lock:
            return sum(1 for j in self._jobs.values() if j["state"] == "running")


def report_filename(game_id: str) -> str:
    """Canonical pipeline name: single_game_<id>_<YYYYMMDD_HHMMSS>.json."""
    stamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    return f"single_game_{game_id}_{stamp}.json"


def find_existing(
    reports_dir: str,
    game_id: str,
    color: str = "white",
    llm: bool = False,
    depth: int | None = None,
) -> str | None:
    """Newest existing report that actually covers the request."""
    if not os.path.isdir(reports_dir):
        return None
    prefix = f"single_game_{game_id}_"
    hits = [
        os.path.join(reports_dir, name)
        for name in os.listdir(reports_dir)
        if name.startswith(prefix) and name.endswith(".json")
    ]
    hits = [path for path in hits if covers_request(path, color, llm, depth)]
    if not hits:
        return None
    return max(hits, key=os.path.getmtime)


def _detailed_block(doc: dict[str, Any], color: str = "") -> tuple[dict[str, Any], str]:
    """Return `(detailed, color)` for one report, or `({}, "")` if it does not fit.

    A dual-perspective report keeps `white`/`black` blocks; asking for black
    must never return the white block. Legacy single-block payloads without a
    colour are accepted as before.
    """
    wanted = color if color in NARRATIVE_COLORS else ""
    if isinstance(doc.get("white"), dict) or isinstance(doc.get("black"), dict):
        candidates = [wanted] if wanted else list(NARRATIVE_COLORS)
        for candidate in candidates:
            block = doc.get(candidate)
            if not isinstance(block, dict):
                continue
            detailed = block.get("detailed")
            if isinstance(detailed, dict):
                return detailed, candidate
        return {}, ""
    detailed = doc.get("detailed")
    if isinstance(detailed, dict):
        found = str(((doc.get("compact") or {}).get("game") or {}).get("color") or "")
        if not found:
            found = str(detailed.get("color") or "")
        if wanted and found and found != wanted:
            return {}, found
        return detailed, found
    if "compact" in doc:
        found = str(((doc.get("compact") or {}).get("game") or {}).get("color") or "")
        if wanted and found and found != wanted:
            return {}, found
        return doc, found
    found = str(doc.get("color") or "")
    if wanted and found and found != wanted:
        return {}, found
    return doc, found


def _compact_block(doc: dict[str, Any], color: str = "") -> dict[str, Any]:
    """Return compact 3.0 for one perspective, or {} when it does not fit."""
    wanted = color if color in NARRATIVE_COLORS else ""
    if isinstance(doc.get("white"), dict) or isinstance(doc.get("black"), dict):
        if not wanted:
            return {}
        block = doc.get(wanted)
        if not isinstance(block, dict):
            return {}
        compact = block.get("compact")
        return compact if isinstance(compact, dict) else {}
    compact = doc.get("compact")
    if not isinstance(compact, dict):
        return {}
    found = str(((compact.get("game") or {}).get("color") or "")).strip()
    if wanted and found and found != wanted:
        return {}
    return compact


def _latest_compact_report(
    reports_dir: str,
    game_id: str,
    color: str,
    *,
    depth: int | None = None,
) -> dict[str, Any] | None:
    """Newest report's compact block for one perspective (optional depth)."""
    if not os.path.isdir(reports_dir):
        return None
    prefix = f"single_game_{game_id}_"
    hits = [
        os.path.join(reports_dir, name)
        for name in os.listdir(reports_dir)
        if name.startswith(prefix) and name.endswith(".json")
    ]
    for path in sorted(hits, key=os.path.getmtime, reverse=True):
        try:
            with open(path, encoding="utf-8") as fh:
                doc = json.load(fh)
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(doc, dict):
            continue
        if depth is not None and _doc_depth(doc) != depth:
            continue
        compact = _compact_block(doc, color)
        if compact:
            return compact
    return None


def _snapshot_number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _latest_flag_snapshot(
    reports_dir: str,
    game_id: str,
    ply: int,
    color: str = "",
    depth: int | None = None,
) -> dict[str, Any] | None:
    """Engine facts of one flagged ply from the newest matching report.

    The snapshot is attached to a human note at save time so the pairing
    survives later reanalysis. Only measured report fields are copied; a move
    that is not flagged in any report yields ``None`` (the note is still saved,
    with ``engine_snapshot: null``).
    """
    if not os.path.isdir(reports_dir):
        return None
    prefix = f"single_game_{game_id}_"
    hits = sorted(
        (
            os.path.join(reports_dir, name)
            for name in os.listdir(reports_dir)
            if name.startswith(prefix) and name.endswith(".json")
        ),
        key=os.path.getmtime,
        reverse=True,
    )
    wanted_color = color if color in NARRATIVE_COLORS else ""
    for path in hits:
        try:
            with open(path, encoding="utf-8") as fh:
                doc = json.load(fh)
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(doc, dict):
            continue
        if depth is not None and _doc_depth(doc) != depth:
            continue
        detailed, found_color = _detailed_block(doc, wanted_color)
        if wanted_color and found_color and found_color != wanted_color:
            continue
        compact = _compact_block(doc, wanted_color or found_color)
        flag: dict[str, Any] | None = None
        if isinstance(detailed, dict):
            for item in detailed.get("flagged_moves") or []:
                if not isinstance(item, dict):
                    continue
                try:
                    item_ply = int(item.get("ply"))
                except (TypeError, ValueError):
                    continue
                if item_ply == ply:
                    flag = item
                    break
        cflag: dict[str, Any] | None = None
        if compact:
            for item in compact.get("flags") or []:
                if not isinstance(item, dict):
                    continue
                try:
                    item_ply = int(item.get("ply"))
                except (TypeError, ValueError):
                    continue
                if item_ply == ply:
                    cflag = item
                    break
        if flag is None and cflag is None:
            continue
        analysis = detailed.get("analysis") if isinstance(detailed, dict) else None
        snapshot = {
            "color": found_color or wanted_color or None,
            "depth": _doc_depth(doc),
            "classification": (flag or {}).get("classification")
            or (cflag or {}).get("class")
            or None,
            "cp_loss": _snapshot_number((flag or {}).get("cp_loss", (cflag or {}).get("cp"))),
            "wp_loss": _snapshot_number((flag or {}).get("wp_loss", (cflag or {}).get("wp_loss"))),
            "best_move_san": (flag or {}).get("best_move_san") or (cflag or {}).get("best") or None,
            "eval_before_mover_cp": _snapshot_number((flag or {}).get("eval_before_mover_cp")),
            "eval_after_mover_cp": _snapshot_number(
                (flag or {}).get("eval_after_mover_cp", (cflag or {}).get("eval_after_mover_cp"))
            ),
            "run_id": (analysis or {}).get("run_id") if isinstance(analysis, dict) else None,
            "eval_source": (flag or {}).get("eval_source") or None,
            "source_report": os.path.basename(path),
        }
        return {
            "snapshot": snapshot,
            "san": str((flag or {}).get("san") or (cflag or {}).get("move") or ""),
            "uci": str((flag or {}).get("uci") or ""),
        }
    return None


def _query_bool(query: dict[str, list[str]], key: str, *, default: bool) -> bool:
    raw = (query.get(key) or [None])[0]
    if raw is None or str(raw).strip() == "":
        return default
    return str(raw).strip().lower() not in ("0", "false", "no", "off")


def _body_bool(value: Any, *, default: bool = True) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() not in ("0", "false", "no", "off", "")


def _cache_profile_key(profile_key: str, narrative_depth: str, include_history: bool = True) -> str:
    """Deep cache identity includes the history-context switch (shared key)."""
    from lichess_analyzer_mcp.services.narrative_pipeline import narrative_profile_cache_key

    return narrative_profile_cache_key(narrative_depth, profile_key, include_history)


def _doc_depth(doc: dict[str, Any]) -> int | None:
    """Engine depth recorded in a report document, if available."""
    if isinstance(doc.get("white"), dict) or isinstance(doc.get("black"), dict):
        blocks: list[Any] = [
            doc.get(color) for color in NARRATIVE_COLORS if isinstance(doc.get(color), dict)
        ]
    else:
        blocks = [doc]
    for block in blocks:
        if not isinstance(block, dict):
            continue
        compact_depth = ((block.get("compact") or {}).get("game") or {}).get("depth")
        candidates = [
            compact_depth,
            block.get("depth"),
            (block.get("engine") or {}).get("depth"),
        ]
        detailed = block.get("detailed")
        if isinstance(detailed, dict):
            candidates.append(detailed.get("depth"))
            candidates.append((detailed.get("engine") or {}).get("depth"))
        for value in candidates:
            if value is not None:
                try:
                    return int(value)
                except (TypeError, ValueError):
                    continue
    return None


def _policy_label_from_detailed(detailed: dict[str, Any]) -> str:
    """Same compact label as compact_serializer._summary_src, from detailed JSON."""
    analysis = detailed.get("analysis") or {}
    sources = (analysis.get("eval_provenance") or {}).get("eval_source") or {}
    key = next(iter(sources), "") if isinstance(sources, dict) else ""
    if not key:
        return ""
    label = str(key).removeprefix("stockfish_").replace("n150000", "n150k")
    label = re.sub(r"^(d\d+)_", r"\1", label)
    return re.sub(r"_cache_run_[0-9a-f]+$", "_cache", label)


def _doc_engine_policy(doc: dict[str, Any], color: str = "") -> str:
    detailed, found = _detailed_block(doc, color)
    block: dict[str, Any] = doc
    if isinstance(doc.get("white"), dict) or isinstance(doc.get("black"), dict):
        candidate = doc.get(found) if found else None
        block = candidate if isinstance(candidate, dict) else {}
    compact_raw = block.get("compact")
    compact = compact_raw if isinstance(compact_raw, dict) else {}
    policy = str(((compact.get("summary") or {}).get("src") or "")).strip()
    if policy:
        return policy
    return _policy_label_from_detailed(detailed) if detailed else ""


def _doc_analysis_run_id(doc: dict[str, Any], color: str = "") -> str:
    detailed, _found = _detailed_block(doc, color)
    if not detailed:
        return ""
    return str(((detailed.get("analysis") or {}).get("run_id") or "")).strip()


def _analysis_run_id_for_mode(depth: int, mode: str) -> str:
    from lichess_analyzer_mcp.config.depth import ENGINE_THREADS, NODE_CAPS
    from lichess_analyzer_mcp.models.analysis import DETECTOR_VERSION
    from lichess_analyzer_mcp.services.eval_provenance import run_id as policy_run_id

    return policy_run_id(
        depth=int(depth),
        mode=str(mode),
        nodes_cap=int(NODE_CAPS.get(int(depth)) or 0),
        threads=ENGINE_THREADS,
        detector_version=DETECTOR_VERSION,
        schema_version="1.2",
    )


def _expected_analysis_run_id(depth: int) -> str:
    """Policy fingerprint for the `coach.py --mode fast --format detailed` run."""
    return _analysis_run_id_for_mode(depth, "fast")


def _expected_analysis_run_ids(depth: int) -> tuple[str, ...]:
    """Accepted analysis policy fingerprints for one depth (fast and deep modes)."""
    return tuple(
        dict.fromkeys(
            (
                _analysis_run_id_for_mode(depth, "fast"),
                _analysis_run_id_for_mode(depth, "deep"),
            )
        )
    )


def _report_analysis_run_id(reports_dir: str, game_id: str, color: str, depth: int) -> str:
    """Analysis run_id of the newest current report for this perspective/depth."""
    if not os.path.isdir(reports_dir):
        return ""
    prefix = f"single_game_{game_id}_"
    hits = [
        os.path.join(reports_dir, name)
        for name in os.listdir(reports_dir)
        if name.startswith(prefix) and name.endswith(".json")
    ]
    accepted = _expected_analysis_run_ids(depth)
    for path in sorted(hits, key=os.path.getmtime, reverse=True):
        try:
            with open(path, encoding="utf-8") as fh:
                doc = json.load(fh)
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(doc, dict) or _doc_depth(doc) != depth:
            continue
        detailed, _found = _detailed_block(doc, color)
        if not detailed:
            continue
        run_id = str(((detailed.get("analysis") or {}).get("run_id") or "")).strip()
        if run_id in accepted:
            return run_id
    return ""


def _narrative_contract() -> dict[str, str]:
    from lichess_analyzer_mcp.services.narrative_v2 import narrative_contract_identity

    return narrative_contract_identity()


_NARRATIVE_HASH_RE = re.compile(r"^[0-9a-f]{16}$")


def _llm_narrative_facts_hash(llm: Any) -> str | None:
    """Actual fact-vector hash embedded in a report or generator output."""
    if not isinstance(llm, dict):
        return None
    vector = llm.get("narrative_vector")
    vector_hash = str(vector.get("hash") or "").strip() if isinstance(vector, dict) else ""
    produced = llm.get("narrative_identity")
    produced_hash = (
        str(produced.get("input_facts_hash") or "").strip() if isinstance(produced, dict) else ""
    )
    if vector_hash and produced_hash and vector_hash != produced_hash:
        return None
    digest = vector_hash or produced_hash
    return digest if _NARRATIVE_HASH_RE.fullmatch(digest) else None


def _doc_cost_usd(doc: dict[str, Any]) -> float | None:
    """Actual/list API cost recorded for a generated narrative document."""
    llm = doc.get("llm")
    if isinstance(llm, dict):
        direct = llm.get("cost_usd")
        if isinstance(direct, (int, float)) and not isinstance(direct, bool):
            return round(float(direct), 6)
    total = 0.0
    seen = False
    for entry in doc.get("cascade_log") or []:
        if not isinstance(entry, dict) or entry.get("skipped"):
            continue
        cost = entry.get("cost_usd")
        if isinstance(cost, (int, float)) and not isinstance(cost, bool):
            total += float(cost)
            seen = True
    return round(total, 6) if seen else None


def _report_input_facts_hash(reports_dir: str, game_id: str, color: str, depth: int) -> str:
    """Fact-vector hash of the newest current report for this perspective."""
    if not os.path.isdir(reports_dir):
        return ""
    prefix = f"single_game_{game_id}_"
    hits = [
        os.path.join(reports_dir, name)
        for name in os.listdir(reports_dir)
        if name.startswith(prefix) and name.endswith(".json")
    ]
    for path in sorted(hits, key=os.path.getmtime, reverse=True):
        try:
            with open(path, encoding="utf-8") as fh:
                doc = json.load(fh)
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(doc, dict) or _doc_depth(doc) != depth:
            continue
        detailed, _found = _detailed_block(doc, color)
        if not detailed:
            continue
        run_id = str(((detailed.get("analysis") or {}).get("run_id") or "")).strip()
        if run_id and run_id not in _expected_analysis_run_ids(depth):
            continue
        digest = _llm_narrative_facts_hash(detailed.get("llm"))
        if digest:
            return digest
    return ""


def _current_report_detailed(
    reports_dir: str, game_id: str, color: str, depth: int
) -> tuple[dict[str, Any], str]:
    """Newest current-policy report detailed block for this perspective/depth."""
    if not os.path.isdir(reports_dir):
        return {}, ""
    prefix = f"single_game_{game_id}_"
    hits = [
        os.path.join(reports_dir, name)
        for name in os.listdir(reports_dir)
        if name.startswith(prefix) and name.endswith(".json")
    ]
    for path in sorted(hits, key=os.path.getmtime, reverse=True):
        try:
            with open(path, encoding="utf-8") as fh:
                doc = json.load(fh)
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(doc, dict) or _doc_depth(doc) != depth:
            continue
        detailed, found = _detailed_block(doc, color)
        if not detailed:
            continue
        run_id = str(((detailed.get("analysis") or {}).get("run_id") or "")).strip()
        if run_id and run_id not in _expected_analysis_run_ids(depth):
            continue
        return detailed, found or color
    return {}, ""


def _expected_deep_facts_hash(
    reports_dir: str,
    game_id: str,
    color: str,
    depth: int,
    narrative_profile: str,
    *,
    db_path: str = "",
) -> str:
    """Hash of the *current* deep-fact snapshot for a deep cache lookup.

    Recomputes deep PV/snapshot facts from the current report and, when the
    profile includes history, the current local single-user history from
    `analytics.db`; `NARRATIVE_DEEP_FACT_VERSION` is part of the hashed dict.
    Empty string (nothing to match) means a deep cache row cannot hit
    (GT-139 / P58).
    """
    from lichess_analyzer_mcp.services.deep_facts import build_deep_facts, deep_facts_hash
    from lichess_analyzer_mcp.services.deep_history import deep_history_facts

    detailed, found_color = _current_report_detailed(reports_dir, game_id, color, depth)
    if not detailed:
        return ""
    resolved_color = str(detailed.get("color") or found_color or color)
    flagged = detailed.get("flagged_moves")
    deep_facts = build_deep_facts(
        flagged if isinstance(flagged, list) else [], color=resolved_color
    )
    if str(narrative_profile).endswith("|hist=1"):
        patterns = detailed.get("patterns")
        patterns = patterns if isinstance(patterns, list) else []
        detector = str((detailed.get("patterns_meta") or {}).get("detector_version") or "")
        deep_facts["history"] = deep_history_facts(game_id, patterns, detector, db_path=db_path)
    return deep_facts_hash(deep_facts)


def _report_engine_policy(reports_dir: str, game_id: str, color: str, depth: int) -> str:
    if not os.path.isdir(reports_dir):
        return ""
    prefix = f"single_game_{game_id}_"
    hits = [
        os.path.join(reports_dir, name)
        for name in os.listdir(reports_dir)
        if name.startswith(prefix) and name.endswith(".json")
    ]
    for path in sorted(hits, key=os.path.getmtime, reverse=True):
        try:
            with open(path, encoding="utf-8") as fh:
                doc = json.load(fh)
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(doc, dict) or _doc_depth(doc) != depth:
            continue
        detailed, found = _detailed_block(doc, color)
        if not detailed:
            continue
        run_id = str(((detailed.get("analysis") or {}).get("run_id") or "")).strip()
        if run_id and run_id not in _expected_analysis_run_ids(depth):
            # Report from an older analysis policy: its engine_policy must not
            # make the freshly generated narrative cache miss forever.
            continue
        policy = _doc_engine_policy(doc, found or color)
        if policy:
            return policy
    return ""


def _expected_narrative_identity(
    reports_dir: str,
    game_id: str,
    color: str,
    depth: int,
    *,
    narrative_depth: str = DEFAULT_NARRATIVE_DEPTH,
    narrative_profile: str = DEFAULT_NARRATIVE_PROFILE,
    db_path: str = "",
) -> dict[str, Any]:
    """Identity a cached narrative must have to be served for this request."""
    from lichess_analyzer_mcp.services.narrative_pipeline import narrative_engine_policy_key

    identity: dict[str, Any] = dict(_narrative_contract())
    identity["analysis_run_id"] = _report_analysis_run_id(
        reports_dir, game_id, color, depth
    ) or _expected_analysis_run_id(depth)
    identity["engine_policy"] = narrative_engine_policy_key(depth)
    identity["depth"] = int(depth)
    identity["narrative_depth"] = str(narrative_depth)
    identity["narrative_profile"] = str(narrative_profile)
    if narrative_depth != "deep":
        facts_hash = _report_input_facts_hash(reports_dir, game_id, color, depth)
        if facts_hash:
            identity["input_facts_hash"] = facts_hash
    else:
        # Deep identities carry the hash of the exact *current* deep-fact
        # snapshot (PV/snapshot facts + history + deep_fact_version). An empty
        # value fails closed: no stored row can match a missing snapshot
        # (GT-139 / P58).
        identity["input_facts_hash"] = _expected_deep_facts_hash(
            reports_dir,
            game_id,
            color,
            int(depth),
            str(narrative_profile),
            db_path=db_path,
        )
    return identity


def _generated_narrative_identity(
    doc: dict[str, Any],
    color: str,
    depth: int | None,
    *,
    narrative_depth: str = DEFAULT_NARRATIVE_DEPTH,
    narrative_profile: str = DEFAULT_NARRATIVE_PROFILE,
    deep_facts_hash: str = "",
) -> dict[str, Any]:
    """Identity of the narrative the subprocess just produced."""
    base = _narrative_contract()
    llm = doc.get("llm") or {}
    produced = llm.get("narrative_identity") if isinstance(llm, dict) else None
    identity: dict[str, Any] = dict(base)
    if isinstance(produced, dict):
        for key in base:
            if produced.get(key) not in (None, ""):
                identity[key] = produced[key]
        identity["narrative_depth"] = str(produced.get("narrative_depth") or narrative_depth)
        identity["narrative_profile"] = str(produced.get("narrative_profile") or narrative_profile)
    else:
        identity["narrative_depth"] = str(narrative_depth)
        identity["narrative_profile"] = str(narrative_profile)
    doc_depth = _doc_depth(doc)
    actual_depth = doc_depth if doc_depth is not None else (int(depth) if depth is not None else 14)
    run_id = _doc_analysis_run_id(doc, color) or _expected_analysis_run_id(actual_depth)
    from lichess_analyzer_mcp.services.narrative_pipeline import narrative_engine_policy_key

    policy = narrative_engine_policy_key(actual_depth)
    identity.update(
        {
            "analysis_run_id": run_id,
            "engine_policy": policy,
            "depth": int(actual_depth),
        }
    )
    if str(identity.get("narrative_depth") or narrative_depth) == "deep":
        # Deep narrative identity is the content hash of the exact deep-fact
        # snapshot, never the report vector hash that omits deep/history facts.
        snap = str(deep_facts_hash or "").strip()
        if not snap and isinstance(produced, dict):
            snap = str(produced.get("deep_facts_hash") or "").strip()
        if snap:
            identity["input_facts_hash"] = snap
    else:
        facts_hash = _llm_narrative_facts_hash(llm)
        if facts_hash:
            identity["input_facts_hash"] = facts_hash
    return identity


def _report_narrative_identity(
    doc: dict[str, Any], color: str, depth: int | None
) -> dict[str, Any] | None:
    """Identity embedded in a report file, or None for legacy/unversioned files."""
    detailed, found = _detailed_block(doc, color)
    if not detailed:
        return None
    llm = detailed.get("llm") or {}
    produced = llm.get("narrative_identity") if isinstance(llm, dict) else None
    if not isinstance(produced, dict):
        return None
    base = _narrative_contract()
    if any(produced.get(key) != value for key, value in base.items()):
        return None
    doc_depth = _doc_depth(doc)
    if doc_depth is None or (depth is not None and doc_depth != depth):
        return None
    run_id = _doc_analysis_run_id(doc, found or color)
    from lichess_analyzer_mcp.services.narrative_pipeline import narrative_engine_policy_key

    policy = narrative_engine_policy_key(doc_depth)
    produced_depth = str(produced.get("narrative_depth") or DEFAULT_NARRATIVE_DEPTH)
    if produced_depth == "deep":
        facts_hash = str(produced.get("deep_facts_hash") or "").strip()
        if not _NARRATIVE_HASH_RE.fullmatch(facts_hash):
            return None
    else:
        facts_hash = _llm_narrative_facts_hash(llm)
    if not run_id or not policy or not facts_hash:
        return None
    return {
        **base,
        "analysis_run_id": run_id,
        "engine_policy": policy,
        "depth": int(doc_depth),
        "input_facts_hash": facts_hash,
        "narrative_depth": produced_depth,
        "narrative_profile": str(produced.get("narrative_profile") or DEFAULT_NARRATIVE_PROFILE),
    }


def _identity_matches_expected(candidate: dict[str, Any], expected: dict[str, Any]) -> bool:
    for key, value in expected.items():
        if key == "cache_identity":
            continue
        if candidate.get(key) != value:
            return False
    return True


def find_narrative(
    reports_dir: str,
    game_id: str,
    color: str = "",
    depth: int | None = None,
    *,
    narrative_depth: str = DEFAULT_NARRATIVE_DEPTH,
    narrative_profile: str = DEFAULT_NARRATIVE_PROFILE,
    db_path: str = "",
) -> dict[str, Any] | None:
    """Newest current-contract narrative report for perspective and optional depth."""
    if not os.path.isdir(reports_dir):
        return None
    prefix = f"single_game_{game_id}_"
    hits = [
        os.path.join(reports_dir, name)
        for name in os.listdir(reports_dir)
        if name.startswith(prefix) and name.endswith(".json")
    ]
    for path in sorted(hits, key=os.path.getmtime, reverse=True):
        try:
            with open(path, encoding="utf-8") as fh:
                doc = json.load(fh)
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(doc, dict):
            continue
        if depth is not None and _doc_depth(doc) != depth:
            continue
        detailed, _found_color = _detailed_block(doc, color)
        if not detailed:
            continue
        text = (detailed.get("report") or "").strip()
        if not text:
            continue
        llm = detailed.get("llm") or {}
        report_depth = _doc_depth(doc)
        if report_depth is None:
            continue
        expected = _expected_narrative_identity(
            reports_dir,
            game_id,
            color,
            report_depth,
            narrative_depth=narrative_depth,
            narrative_profile=narrative_profile,
            db_path=db_path,
        )
        candidate = _report_narrative_identity(doc, color, report_depth)
        if candidate is None or not _identity_matches_expected(candidate, expected):
            continue
        from lichess_analyzer_mcp.services.narrative_v2 import narrative_publication

        publication = narrative_publication(llm, text)
        if not publication["publishable"]:
            # Same publication policy as explicit generation: a report with
            # remaining hard violations is diagnostic material, not a cached
            # narrative (P123 / GT-138).
            continue
        found = {
            "file": os.path.basename(path),
            "report": text,
            "chars": len(text),
            "provider": llm.get("provider"),
            "status": llm.get("status"),
            "source": "report",
            "cache_hit": True,
            "publishable": True,
            "validation_profile": _validation_profile(llm, narrative_depth),
        }
        cost_usd = _doc_cost_usd(doc)
        if cost_usd is not None:
            found["cost_usd"] = cost_usd
        return found
    return None


def narrative_color(reports_dir: str, game_id: str, preferred: str = "") -> str:
    if preferred in NARRATIVE_COLORS:
        return preferred
    if not os.path.isdir(reports_dir):
        return "white"
    prefix = f"single_game_{game_id}_"
    for name in sorted(os.listdir(reports_dir), reverse=True):
        if not (name.startswith(prefix) and name.endswith(".json")):
            continue
        try:
            with open(os.path.join(reports_dir, name), encoding="utf-8") as fh:
                doc = json.load(fh)
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(doc, dict):
            continue
        if "compact" in doc:
            color = str((doc["compact"].get("game") or {}).get("color") or "")
            if color in NARRATIVE_COLORS:
                return color
        for color in NARRATIVE_COLORS:
            block = doc.get(color)
            if isinstance(block, dict) and (block.get("compact") or {}).get("game"):
                return color
    return "white"


def _validation_profile(llm: Any, narrative_depth: Any) -> str:
    """Assurance label: compact is textual, deep includes the claim audit."""
    if isinstance(llm, dict):
        pipeline = llm.get("narrative_pipeline")
        if isinstance(pipeline, dict) and pipeline.get("validation_profile"):
            return str(pipeline["validation_profile"])
    return "deep_claim_audited" if str(narrative_depth or "") == "deep" else "compact_textual"


def _log_narrative_failure(
    analytics_path: str,
    game_id: str,
    color: str,
    depth: int | None,
    narrative_depth: str,
    error: Any,
) -> None:
    """Append failed narrative attempts to a JSONL sidecar for diagnostics (P5)."""
    try:
        target = os.path.join(
            os.path.dirname(os.path.abspath(analytics_path)), "narrative_failures.jsonl"
        )
        entry = {
            "ts": datetime.now(UTC).isoformat(),
            "game_id": game_id,
            "color": color,
            "depth": depth,
            "narrative_depth": narrative_depth,
            "error": str(error)[:500],
        }
        with open(target, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError:
        pass


def generate_narrative(
    reports_dir: str,
    db_path: str,
    game_id: str,
    color: str,
    *,
    force: bool = False,
    depth: int | None = None,
    narrative_depth: str = DEFAULT_NARRATIVE_DEPTH,
    draft_selection: dict[str, str] | None = None,
    editor_selection: dict[str, str] | None = None,
    include_history: bool = True,
    env_extra: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Run the LLM narrative on cached analysis; persist it for reuse.

    `force=True` bypasses the narrative DB cache so a refresh always calls the
    generator. The underlying chess analysis cache is still reused. Model
    provider keys supplied by the extension live only in `env_extra` for this
    subprocess (never in command-line args or persisted report files).
    """
    from lichess_analyzer_mcp.services.narrative_pipeline import (
        narrative_identity_signature,
        normalize_narrative_depth,
        resolve_narrative_selection,
    )

    nd = normalize_narrative_depth(narrative_depth)
    draft = (
        dict(draft_selection)
        if draft_selection
        else resolve_narrative_selection(DEFAULT_NARRATIVE_PROFILE)
    )
    editor = dict(editor_selection) if editor_selection else draft
    profile_key = _cache_profile_key(
        narrative_identity_signature(nd, draft, editor), nd, include_history
    )

    if not force:
        cached = get_narrative(db_path, game_id, color)
        expected = _expected_narrative_identity(
            reports_dir,
            game_id,
            color,
            int(depth) if depth is not None else 14,
            narrative_depth=nd,
            narrative_profile=profile_key,
            db_path=db_path,
        )
        if cached and narrative_identity_matches(cached, expected):
            entry = dict(cached)
            entry["source"] = entry.get("source") or "cache"
            entry["cache_hit"] = True
            entry["publishable"] = True
            entry["validation_profile"] = _validation_profile(None, nd)
            return entry

    with tempfile.TemporaryDirectory(prefix="lcb_narrative_") as tmp:
        out_path = os.path.join(tmp, f"narrative_{game_id}_{color}.json")
        cmd = [
            sys.executable,
            "-X",
            "utf8",
            COACH_FULL,
            "--game-id",
            game_id,
            "--color",
            color,
            "--mode",
            "deep",
            "--format",
            "detailed",
            "--out",
            out_path,
            "--quiet",
        ]
        if depth is not None:
            cmd.extend(["--depth", str(depth)])
        if nd != DEFAULT_NARRATIVE_DEPTH:
            cmd.extend(["--narrative-depth", nd])
        if nd == "deep" and not include_history:
            cmd.append("--no-narrative-history")
        if draft.get("provider"):
            cmd.extend(
                [
                    "--narrative-provider",
                    str(draft["provider"]),
                    "--narrative-model",
                    str(draft.get("model") or ""),
                ]
            )
        if (
            nd == "deep"
            and editor.get("provider")
            and (
                editor.get("provider") != draft.get("provider")
                or editor.get("model") != draft.get("model")
            )
        ):
            cmd.extend(
                [
                    "--narrative-editor-provider",
                    str(editor["provider"]),
                    "--narrative-editor-model",
                    str(editor.get("model") or ""),
                ]
            )
        env = dict(os.environ)
        # The narrative subprocess reads the local single-user history from the
        # same analytics projection as the bridge (not a hard-coded path).
        env["LICHESS_ANALYTICS_DB"] = db_path
        if env_extra:
            env.update({str(k): str(v) for k, v in env_extra.items()})
        proc = subprocess.run(
            cmd,
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=NARRATIVE_DEEP_TIMEOUT_S if nd == "deep" else NARRATIVE_TIMEOUT_S,
            env=env,
        )
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr.strip() or "narrative runner failed")
        with open(out_path, encoding="utf-8") as fh:
            doc = json.load(fh)

    llm = doc.get("llm") or {}
    report = str(doc.get("report") or "").strip()
    provider = str(llm.get("provider") or "")
    if not report or provider in ("", "deterministic", "data_dump", "none"):
        reason = str(llm.get("reason") or "unknown")
        provider_errors: list[str] = []
        for entry in llm.get("attempts") or []:
            if isinstance(entry, dict) and entry.get("error"):
                provider_errors.append(
                    f"{entry.get('provider') or entry.get('model') or '?'}: {entry.get('error')}"
                )
        detail = "; ".join(dict.fromkeys(provider_errors))
        suffix = f"; {detail[:240]}" if detail else ""
        raise RuntimeError(f"no LLM narrative produced (reason={reason}{suffix})")
    from lichess_analyzer_mcp.services.narrative_v2 import narrative_publication

    publication = narrative_publication(llm, report)
    if not publication["publishable"]:
        detail = ", ".join(publication["hard_violations"][:4] or publication["issues"])
        raise RuntimeError("LLM narrative failed contract validation: " + detail)
    model = ""
    # Deep runs log draft + editor attempts; the winning row is the final
    # provider/call, never the draft model from the first stage.
    attempts = [
        a
        for a in (llm.get("attempts") or [])
        if isinstance(a, dict) and a.get("model") and not a.get("skipped")
    ]
    preferred_stage = None
    pipeline_meta = llm.get("narrative_pipeline")
    if isinstance(pipeline_meta, dict):
        stages = [s for s in (pipeline_meta.get("stages") or []) if isinstance(s, dict)]
        for stage in reversed(stages):
            if stage.get("provider") and stage.get("provider") not in (
                "deterministic",
                "data_dump",
                "none",
                "",
            ):
                preferred_stage = stage
                break
    if preferred_stage is not None:
        matching = [
            a for a in reversed(attempts) if a.get("provider") == preferred_stage.get("provider")
        ]
        if matching:
            model = str(matching[0]["model"])
    if not model and attempts:
        model = str(attempts[-1]["model"])
    if not model:
        for item in reversed(doc.get("cascade_log") or []):
            if isinstance(item, dict) and item.get("model") and not item.get("error"):
                model = str(item["model"])
                break
    if not model:
        for item in reversed(doc.get("cascade_log") or []):
            if isinstance(item, dict) and item.get("model"):
                model = str(item["model"])
                break
    generated_deep_hash = ""
    if nd == "deep":
        generated_deep_hash = _expected_deep_facts_hash(
            reports_dir,
            game_id,
            color,
            _doc_depth(doc) or (int(depth) if depth is not None else 14),
            profile_key,
            db_path=db_path,
        )
    identity = _generated_narrative_identity(
        doc,
        color,
        depth,
        narrative_depth=nd,
        narrative_profile=profile_key,
        deep_facts_hash=generated_deep_hash,
    )
    if not identity.get("input_facts_hash"):
        raise RuntimeError("narrative identity missing input_facts_hash")
    cost_usd = _doc_cost_usd(doc)
    entry = put_narrative(
        db_path,
        game_id,
        color,
        report,
        provider,
        model,
        identity=identity,
        cost_usd=cost_usd,
    )
    entry["source"] = "generated"
    entry["cache_hit"] = False
    entry["publishable"] = True
    entry["validation_profile"] = _validation_profile(llm, nd)
    return entry


# --------------------------------------------------------------------------- #
# card: the handful of numbers the panel shows right after a run
# --------------------------------------------------------------------------- #

PHASE_KEYS = ("opening", "middlegame", "endgame")
CLASS_KEYS = ("blunder", "mistake", "inaccuracy")
TC_RE = re.compile(r"^(\d+)\s*\+\s*(\d+)$")


def _speed_from_tc(tc: Any) -> str | None:
    """Map a Lichess time control to its six `Speed.scala` categories.

    Estimated duration is base seconds + 40 increments; boundaries are
    30/180/480/1500/21600 seconds. Unknown controls stay unknown.
    """
    if not isinstance(tc, str):
        return None
    match = TC_RE.match(tc.strip())
    if not match:
        return None
    seconds = int(match.group(1)) + 40 * int(match.group(2))
    if seconds < 30:
        return "ultra_bullet"
    if seconds < 180:
        return "bullet"
    if seconds < 480:
        return "blitz"
    if seconds < 1500:
        return "rapid"
    if seconds < 21600:
        return "classical"
    return "correspondence"


def _card_from_compact(
    compact: dict[str, Any], detailed: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Reduce a compact payload to what the in-page card renders.

    `detailed` is optional provenance (engine, timeouts, detector version).
    It is additive: no versioned schema is changed.
    """
    game = compact.get("game") or {}
    summary = compact.get("summary") or {}
    detailed = detailed or {}
    engine = detailed.get("engine") or {}
    timings = detailed.get("timings") or {}
    analysis = detailed.get("analysis") or {}
    patterns_meta = compact.get("patterns_meta") or {}
    phases = summary.get("phases") or {}
    phase_stats = analysis.get("phase_stats") or {}
    flags = compact.get("flags") or []
    quality_block = compact.get("quality") if isinstance(compact.get("quality"), dict) else {}
    player_quality = (
        quality_block.get("player") if isinstance(quality_block.get("player"), dict) else {}
    )
    counts = dict.fromkeys(CLASS_KEYS, 0)
    for flag in flags:
        name = str(flag.get("class") or "")
        if name in counts:
            counts[name] += 1
    mate_flags = sum(
        1
        for flag in flags
        if float(flag.get("cp") or 0) >= 9000
        or flag.get("mate_after")
        or flag.get("mate_in")
        or flag.get("mate_via")
    )
    mate_plies = sorted(
        {
            int(flag["ply"])
            for flag in flags
            if float(flag.get("cp") or 0) >= 9000
            or flag.get("mate_after")
            or flag.get("mate_in")
            or flag.get("mate_via")
            if flag.get("ply") is not None
        }
    )
    impact_counts = {}
    for flag in flags:
        impact = str(flag.get("game_impact") or "")
        if impact:
            impact_counts[impact] = impact_counts.get(impact, 0) + 1
    measured_phases = {}
    for key in PHASE_KEYS:
        value = phases.get(key)
        # [acpl, flagged_count]; a phase with no flags has no rating in compact.
        # NOTE: this is NOT move_count - phase aggregation from the card is
        # conditioned on having made an error.
        if isinstance(value, (list, tuple)) and len(value) == 2 and (value[1] or 0) > 0:
            measured_phases[key] = value
    # E5: keep the unfiltered denominator from detailed.analysis.phase_stats.
    phases_full = {}
    for key in PHASE_KEYS:
        value = phase_stats.get(key)
        if isinstance(value, dict):
            phases_full[key] = {
                "acpl": value.get("acpl"),
                "moves": value.get("move_count"),
                "flagged": value.get("flagged"),
            }
    acpl_clean, acpl_clean_excluded, acpl_clean_moves = _acpl_without_mate_outliers(
        summary, analysis, flags, phase_stats
    )
    clean_phases = (
        _phases_without_mate_outliers(phase_stats, detailed.get("flagged_moves") or [])
        if acpl_clean_excluded > 0
        else {}
    )
    worst = None
    if flags:
        # compact flags carry the loss in "cp" (best_eval - eval_after)
        top = max(flags, key=lambda f: float(f.get("cp") or 0))
        worst = {
            "ply": top.get("ply"),
            "move": top.get("move"),
            "class": top.get("class"),
            "cp_loss": top.get("cp"),
            "best": top.get("best"),
        }
        if top.get("why"):
            worst["why"] = top["why"]
    return {
        "game_id": game.get("id"),
        "color": game.get("color"),
        "result": game.get("result"),
        "opening": game.get("opening"),
        "tc": game.get("tc"),
        "speed": _speed_from_tc(game.get("tc")),
        "date": game.get("date"),
        "acpl": summary.get("acpl"),
        "acpl_clean": acpl_clean,
        "acpl_clean_excluded": acpl_clean_excluded,
        "acpl_clean_moves": acpl_clean_moves,
        "accuracy": summary.get("acc"),
        "quality_share": player_quality.get("quality_share"),
        "warning": summary.get("acc_warning"),
        "mate_flags": mate_flags,
        "mate_plies": mate_plies,
        "engine_policy": summary.get("src"),
        "depth": game.get("depth"),
        "hash_mb": engine.get("hash_mb"),
        "threads": engine.get("threads"),
        "engine_timeouts": timings.get("engine_timeouts"),
        "evaluation_errors": analysis.get("evaluation_errors"),
        "detector_version": patterns_meta.get("detector_version"),
        "acc_method": summary.get("acc_method"),
        "phases": measured_phases,
        "phases_clean": clean_phases,
        "phases_full": phases_full,
        "eco": (detailed.get("game") or {}).get("opening_eco"),
        "flags": {"total": len(flags), **counts},
        "impact_counts": impact_counts,
        "top_error": worst,
        "patterns": len(compact.get("patterns") or []),
    }


def build_card(path: str) -> dict[str, Any] | None:
    """Card keyed by colour, so `both` files return two entries.

    Returns None when the file is unreadable or not a coaching payload; the
    job must still succeed because the report itself is valid.
    """
    try:
        with open(path, encoding="utf-8") as fh:
            doc = json.load(fh)
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(doc, dict):
        return None
    if "compact" in doc:
        card = _card_from_compact(doc["compact"], doc.get("detailed"))
        return {str(card.get("color") or "white"): card}
    cards = {}
    for color in ("white", "black"):
        block = doc.get(color)
        if isinstance(block, dict) and isinstance(block.get("compact"), dict):
            cards[color] = _card_from_compact(block["compact"], block.get("detailed"))
    return cards or None


def _perspectives(doc: dict[str, Any]) -> set[str] | None:
    """Which colours a report actually contains. None = unrecognised layout."""
    if "compact" in doc:
        color = (doc.get("compact") or {}).get("game", {}).get("color")
        return {str(color)} if color else None
    found = {
        color
        for color in ("white", "black")
        if isinstance(doc.get(color), dict) and "compact" in doc[color]
    }
    return found or None


def _llm_disabled(doc: dict[str, Any]) -> bool:
    if "compact" in doc:
        blocks = [doc["compact"]]
    else:
        blocks = [
            doc[color]["compact"]
            for color in ("white", "black")
            if isinstance(doc.get(color), dict) and "compact" in doc[color]
        ]
    for block in blocks:
        llm = block.get("llm") or {}
        if (
            llm.get("provider") == "deterministic"
            or llm.get("reason") == "llm_disabled"
            or llm.get("status") == "degraded"
        ):
            return True
    detailed = doc.get("detailed")
    if isinstance(detailed, dict):
        coaching = (detailed.get("pipeline") or {}).get("coaching")
        if coaching == "deterministic_fallback":
            return True
    return False


def report_depth(path: str) -> int | None:
    """Depth recorded in a report, if available."""
    try:
        with open(path, encoding="utf-8") as fh:
            doc = json.load(fh)
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(doc, dict):
        return None
    return _doc_depth(doc)


def covers_request(path: str, color: str, llm: bool, depth: int | None = None) -> bool:
    """Does this report answer the request, or is it a different perspective?

    Dedup used to match on game id alone, so asking for black after a white
    run returned the white file. The card made that visible, hence the check.
    """
    try:
        with open(path, encoding="utf-8") as fh:
            doc = json.load(fh)
    except (OSError, json.JSONDecodeError):
        return False
    if not isinstance(doc, dict):
        return False
    perspectives = _perspectives(doc)
    if perspectives is None:
        return True  # legacy payload: keep the old behaviour
    if color == "both":
        if not {"white", "black"} <= perspectives:
            return False
    elif color not in perspectives:
        return False
    if depth is not None and report_depth(path) != depth:
        return False
    return not (llm and _llm_disabled(doc))


# --------------------------------------------------------------------------- #
# pipeline runner
# --------------------------------------------------------------------------- #


def run_pipeline(
    game_id: str,
    color: str,
    llm: bool,
    out_path: str,
    depth: int = 14,
    timeout_s: int = JOB_TIMEOUT_S,
) -> dict[str, Any]:
    """Run one coaching pass and return the produced file metadata."""
    cmd = [
        sys.executable,
        "-X",
        "utf8",
        COACH,
        game_id,
        "--color",
        color,
        "--quiet",
        "--out",
        out_path,
        "--depth",
        str(depth),
    ]
    # Higher target depths need the deep budget; fast would usually return a
    # partial report and make a requested re-analysis look broken.
    if int(depth) >= 16:
        cmd.extend(["--mode", "deep"])
    if not llm:
        cmd.append("--no-llm")
    try:
        proc = subprocess.run(
            cmd,
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_s,
        )
    except subprocess.TimeoutExpired as exc:
        raise PipelineError("timeout", f"pipeline exceeded {timeout_s} s") from exc
    if proc.returncode not in (0, 2):
        tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-3:]
        raise PipelineError("pipeline_failed", " | ".join(tail) or "no output")
    if not os.path.isfile(out_path):
        raise PipelineError("no_output", "pipeline exited without writing a report")
    return {
        "file": os.path.basename(out_path),
        "bytes": os.path.getsize(out_path),
        "partial": proc.returncode == 2,
    }


def run_position(
    fen: str, depth: int = 20, multipv: int = 3, timeout_s: float = POSITION_TIMEOUT_S
) -> dict[str, Any]:
    """Analyze one FEN in a fresh process; derived data only, no game cache."""
    with tempfile.TemporaryDirectory(prefix="lcb_position_") as tmp:
        out_path = os.path.join(tmp, "position.json")
        cmd = [
            sys.executable,
            "-X",
            "utf8",
            POSITION_SCRIPT,
            "--fen",
            str(fen),
            "--depth",
            str(int(depth)),
            "--multipv",
            str(int(multipv)),
            "--timeout-s",
            str(max(1.0, float(timeout_s) - 5.0)),
            "--out",
            out_path,
        ]
        try:
            proc = subprocess.run(
                cmd,
                cwd=ROOT,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=float(timeout_s),
            )
        except subprocess.TimeoutExpired as exc:
            raise PipelineError(
                "position_timeout", f"position analysis exceeded {timeout_s} s"
            ) from exc
        if proc.returncode != 0:
            tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-3:]
            raise PipelineError("position_failed", " | ".join(tail) or "position analysis failed")
        try:
            with open(out_path, encoding="utf-8") as handle:
                payload = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            raise PipelineError("no_output", "position analysis produced no readable JSON") from exc
    if not isinstance(payload, dict) or payload.get("schema") != "position_analysis":
        raise PipelineError("no_output", "position payload is not position_analysis")
    return payload


def run_timeline(
    game_id: str, depth: int = 14, timeout_s: int = TIMELINE_TIMEOUT_S
) -> dict[str, Any]:
    """Build `game_full` 1.0 from the cache and return it.

    A cache hit costs ~1 s because no engine runs; a cold game pays the normal
    analysis time. The caller caches the payload, this function does not.
    """
    fd, out_path = tempfile.mkstemp(prefix=f"timeline_{game_id}_", suffix=".json", dir=DATA_DIR)
    os.close(fd)
    cmd = [
        sys.executable,
        "-X",
        "utf8",
        COACH_FULL,
        "--game-id",
        game_id,
        "--format",
        "game-full",
        "--depth",
        str(depth),
        "--quiet",
        "--out",
        out_path,
    ]
    try:
        try:
            proc = subprocess.run(
                cmd,
                cwd=ROOT,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout_s,
            )
        except subprocess.TimeoutExpired as exc:
            raise PipelineError("timeout", f"timeline exceeded {timeout_s} s") from exc
        if proc.returncode not in (0, 2):
            tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-3:]
            raise PipelineError("timeline_failed", " | ".join(tail) or "no output")
        try:
            with open(out_path, encoding="utf-8") as fh:
                payload = json.load(fh)
        except (OSError, json.JSONDecodeError) as exc:
            raise PipelineError("no_output", "timeline produced no readable JSON") from exc
    finally:
        try:
            os.unlink(out_path)
        except OSError:
            pass
    if not isinstance(payload, dict):
        raise PipelineError("no_output", "timeline payload is not an object")
    return payload


def _record_analytics_failure(analytics_path: str, operation: str, exc: BaseException) -> None:
    """Record a derived-archive failure to a JSONL sidecar (P5/P55: never silent)."""
    try:
        data_dir = os.path.dirname(os.path.abspath(analytics_path))
        os.makedirs(data_dir, exist_ok=True)
        target = os.path.join(data_dir, "analytics_failures.jsonl")
        entry = {
            "ts": datetime.now(UTC).isoformat(),
            "operation": operation,
            "error": f"{type(exc).__name__}: {exc}"[:500],
        }
        with open(target, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError:
        pass


def _sync_human_feedback_safe(analytics_path: str, data_dir: str) -> None:
    """Best-effort S-layer archive refresh; must never fail a bridge request/job.

    A failure is recorded in ``analytics_failures.jsonl`` next to the DB so the
    derived archive can never degrade silently.
    """
    try:
        sync_human_feedback(analytics_path, data_dir)
    except Exception as exc:  # noqa: BLE001 - analytics archive is derived, never fatal
        _record_analytics_failure(analytics_path, "sync_human_feedback", exc)


def worker_loop(
    store: JobStore,
    runner: Callable[..., dict[str, Any]],
    reports_dir: str,
    analytics_path: str | None = None,
    env_getter: Callable[[], dict[str, str]] | None = None,
    position_runner: Callable[..., dict[str, Any]] | None = None,
) -> None:
    analytics_path = analytics_path or default_db_path(reports_dir)
    while True:
        job = store.next_job()
        job_id = job["job_id"]
        request = job["request"]
        if request.get("kind") == "position":
            store.set_state(job_id, "running")
            try:
                position_result = (position_runner or run_position)(
                    str(request["fen"]),
                    int(request.get("depth") or 20),
                    int(request.get("multipv") or 3),
                )
                store.set_state(job_id, "done", result=position_result)
            except PipelineError as exc:
                store.set_state(job_id, "error", error={"code": exc.code, "message": str(exc)})
            except Exception as exc:  # noqa: BLE001 - report, never crash the worker
                store.set_state(
                    job_id,
                    "error",
                    error={"code": "position_failed", "message": f"{type(exc).__name__}: {exc}"},
                )
            continue
        if request.get("kind") == "narrative":
            game_id = str(request["game_id"])
            started = time.time()
            store.set_state(job_id, "running")
            try:
                result = generate_narrative(
                    reports_dir,
                    analytics_path,
                    game_id,
                    str(request.get("color") or "white"),
                    force=bool(request.get("force", False)),
                    depth=request.get("depth", 14),
                    narrative_depth=str(request.get("narrative_depth") or DEFAULT_NARRATIVE_DEPTH),
                    draft_selection=request.get("draft_selection"),
                    editor_selection=request.get("editor_selection"),
                    include_history=_body_bool(request.get("include_history"), default=True),
                    env_extra=env_getter() if env_getter else None,
                )
                result = dict(result)
                result["elapsed_s"] = round(time.time() - started, 1)
                store.set_state(job_id, "done", result=result)
            except Exception as exc:  # noqa: BLE001 - report, never crash the worker
                _log_narrative_failure(
                    analytics_path,
                    game_id,
                    str(request.get("color") or "white"),
                    request.get("depth"),
                    str(request.get("narrative_depth") or DEFAULT_NARRATIVE_DEPTH),
                    exc,
                )
                store.set_state(
                    job_id,
                    "error",
                    error={"code": "narrative_failed", "message": f"{type(exc).__name__}: {exc}"},
                )
            continue
        game_id = str(request["game_id"])
        out_path = os.path.join(reports_dir, report_filename(game_id))
        started = time.time()
        store.set_state(job_id, "running")
        try:
            meta = runner(
                game_id,
                request["color"],
                request["llm"],
                out_path,
                depth=request.get("depth", 14),
            )
            result = {
                "game_id": game_id,
                "color": request["color"],
                "llm": request["llm"],
                "elapsed_s": round(time.time() - started, 1),
                "card": build_card(out_path),
                **meta,
            }
            store.set_state(job_id, "done", result=result)
            try:
                ingest_report(analytics_path, out_path)
            except Exception as exc:  # noqa: BLE001 - analytics must never fail a job
                _record_analytics_failure(analytics_path, "ingest_report", exc)
            _sync_human_feedback_safe(
                analytics_path, os.path.dirname(os.path.abspath(analytics_path))
            )
        except PipelineError as exc:
            store.set_state(job_id, "error", error={"code": exc.code, "message": str(exc)})
        except Exception as exc:  # noqa: BLE001 - report, never crash the worker
            store.set_state(
                job_id,
                "error",
                error={"code": "internal", "message": f"{type(exc).__name__}: {exc}"},
            )


# --------------------------------------------------------------------------- #
# HTTP
# --------------------------------------------------------------------------- #


class BridgeServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self,
        address: tuple[str, int],
        token: str,
        reports_dir: str = REPORTS_DIR,
        runner: Callable[..., dict[str, Any]] = run_pipeline,
        timeline_runner: Callable[..., dict[str, Any]] = run_timeline,
        max_queue: int = MAX_QUEUE,
        verbose: bool = False,
        analytics_path: str | None = None,
        llm_config_path: str | None = None,
        position_runner: Callable[..., dict[str, Any]] | None = None,
        notes_dir: str | None = None,
    ) -> None:
        super().__init__(address, BridgeHandler)
        self.token = token
        self.reports_dir = reports_dir
        self.analytics_path = analytics_path or default_db_path(reports_dir)
        # Data root = directory of the DB: <data>/reports -> <data>, and a
        # custom reports_dir can never sync an unrelated parent directory.
        self.data_dir = os.path.dirname(os.path.abspath(self.analytics_path))
        self.human_notes_dir = notes_dir or os.path.join(self.data_dir, "human_notes")
        self._notes_lock = threading.Lock()
        self.position_runner = position_runner or run_position
        self.llm_config_path = llm_config_path or os.path.join(
            os.path.dirname(os.path.abspath(self.analytics_path)), "llm_config.json"
        )
        self._llm_config_lock = threading.Lock()
        self.runner = runner
        self.timeline_runner = timeline_runner
        self.store = JobStore(max_queue=max_queue)
        self.verbose = verbose
        self.started = time.time()
        self._timeline_lock = threading.Lock()
        self._timeline_run_lock = threading.Lock()
        self._timeline_cache: dict[tuple[str, int], tuple[float, dict[str, Any]]] = {}
        self._file_tickets: dict[str, tuple[str, float]] = {}
        self._narrative_locks: dict[tuple[str, str], threading.Lock] = {}
        self._narrative_locks_guard = threading.Lock()
        self._worker = threading.Thread(
            target=worker_loop,
            args=(self.store, self.runner, self.reports_dir, self.analytics_path),
            kwargs={
                "env_getter": self.environment_overrides,
                "position_runner": self._run_position_job,
            },
            daemon=True,
        )
        self._worker.start()

    def _run_position_job(self, fen: str, depth: int, multipv: int) -> dict[str, Any]:
        return self.position_runner(fen, depth, multipv)

    # -- human-feedback notes (S-layer, capture only) -------------------------

    def _notes_path(self, game_id: str) -> str:
        return os.path.join(self.human_notes_dir, f"{game_id}.json")

    def _load_notes_locked(self, game_id: str) -> dict[str, Any]:
        path = self._notes_path(game_id)
        if not os.path.isfile(path):
            return _empty_notes(game_id)
        try:
            with open(path, encoding="utf-8") as fh:
                doc = json.load(fh)
        except (OSError, json.JSONDecodeError) as exc:
            raise NotesError("notes_store_corrupt", "stored notes are unreadable") from exc
        try:
            _validate_human_notes(doc)
        except NotesError as exc:
            raise NotesError("notes_store_corrupt", exc.detail or exc.code) from exc
        if not isinstance(doc, dict) or doc.get("game_id") != game_id:
            raise NotesError("notes_store_corrupt", "stored notes belong to another game")
        return doc

    def _write_notes_locked(self, game_id: str, doc: dict[str, Any]) -> None:
        os.makedirs(self.human_notes_dir, exist_ok=True)
        path = self._notes_path(game_id)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(doc, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
        os.replace(tmp, path)

    def get_notes(self, game_id: str) -> dict[str, Any]:
        with self._notes_lock:
            return self._load_notes_locked(game_id)

    def upsert_note(
        self,
        game_id: str,
        payload: Any,
        *,
        color: str = "",
        depth: int | None = None,
    ) -> dict[str, Any]:
        """Upsert/delete one anchored note; engine facts come from the report."""
        with self._notes_lock:
            doc = self._load_notes_locked(game_id)
            snapshot: dict[str, Any] | None = None
            flag_san = ""
            flag_uci = ""
            if isinstance(payload, dict) and payload.get("kind") == "move":
                ply = payload.get("ply")
                text = payload.get("text")
                if (
                    isinstance(ply, int)
                    and not isinstance(ply, bool)
                    and 1 <= ply <= 400
                    and isinstance(text, str)
                    and text.strip()
                ):
                    found = _latest_flag_snapshot(
                        self.reports_dir, game_id, ply, color=color, depth=depth
                    )
                    if found is not None:
                        snapshot = found["snapshot"]
                        flag_san = found["san"]
                        flag_uci = found["uci"]
            updated = _apply_human_note(
                doc,
                payload,
                engine_snapshot=snapshot,
                flag_san=flag_san,
                flag_uci=flag_uci,
            )
            self._write_notes_locked(game_id, updated)
            return updated

    def narrative_lock(self, game_id: str, color: str) -> threading.Lock:
        """Per-perspective lock: one game's narrative must not block other games."""
        key = (str(game_id), str(color))
        with self._narrative_locks_guard:
            lock = self._narrative_locks.get(key)
            if lock is None:
                lock = threading.Lock()
                self._narrative_locks[key] = lock
            return lock

    # -- local LLM profile/key store (redacted from every response) ----------

    def _load_llm_config(self) -> dict[str, Any]:
        default: dict[str, Any] = {
            "profile": DEFAULT_NARRATIVE_PROFILE,
            "depth": DEFAULT_NARRATIVE_DEPTH,
            "editor_profile": "",
            "provider": "",
            "model": "",
            "keys": {},
        }
        try:
            with open(self.llm_config_path, encoding="utf-8") as fh:
                raw = json.load(fh)
        except (OSError, json.JSONDecodeError):
            return default
        if not isinstance(raw, dict):
            return default
        keys = raw.get("keys")
        clean_keys = (
            {str(k): str(v) for k, v in keys.items() if isinstance(k, str) and isinstance(v, str)}
            if isinstance(keys, dict)
            else {}
        )
        return {
            "profile": str(raw.get("profile") or DEFAULT_NARRATIVE_PROFILE),
            "depth": str(raw.get("depth") or DEFAULT_NARRATIVE_DEPTH),
            "editor_profile": str(raw.get("editor_profile") or ""),
            "provider": str(raw.get("provider") or ""),
            "model": str(raw.get("model") or ""),
            "keys": clean_keys,
        }

    def _save_llm_config(self, config: dict[str, Any]) -> None:
        path = self.llm_config_path
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(config, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
        os.replace(tmp, path)
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass

    def _provider_map(self) -> dict[str, dict[str, Any]]:
        from lichess_analyzer_mcp.services.llm_client import PROVIDERS

        return {str(p["name"]): p for p in PROVIDERS}

    def _provider_available(self, provider: str, config: dict[str, Any]) -> bool:
        providers = self._provider_map()
        p = providers.get(provider)
        if not p:
            return False
        key_var = str(p["api_key_var"])
        if os.environ.get(key_var, "").strip() or config["keys"].get(provider):
            return True
        # OpenCode Go and OpenCode Zen share OPENCODE_API_KEY; saving the key
        # under either provider makes both profile families available.
        return any(
            bool(config["keys"].get(name))
            for name, candidate in providers.items()
            if str(candidate["api_key_var"]) == key_var
        )

    def environment_overrides(self) -> dict[str, str]:
        """Env-fragment with UI-entered provider keys; never logged or returned."""
        config = self._load_llm_config()
        out: dict[str, str] = {}
        for name, p in self._provider_map().items():
            key = config["keys"].get(name)
            if key:
                # First provider owning a shared key variable wins; do not let
                # a second staged key silently overwrite it in the subprocess.
                out.setdefault(str(p["api_key_var"]), str(key))
        return out

    def narrative_selection(self) -> dict[str, Any]:
        from lichess_analyzer_mcp.services.narrative_pipeline import (
            narrative_identity_signature,
            normalize_narrative_depth,
            resolve_narrative_selection,
        )

        config = self._load_llm_config()
        depth = normalize_narrative_depth(config["depth"])
        if config["profile"] == "custom":
            draft = resolve_narrative_selection(
                "default",
                provider=config.get("provider", ""),
                model=config.get("model", ""),
            )
        else:
            draft = resolve_narrative_selection(config["profile"])
        editor_profile = config.get("editor_profile", "")
        if not editor_profile:
            editor = draft
        elif editor_profile == "custom":
            editor = draft
        else:
            editor = resolve_narrative_selection(editor_profile)
        return {
            "depth": depth,
            "draft": draft,
            "editor": editor,
            "profile_key": narrative_identity_signature(depth, draft, editor),
        }

    def resolve_selection_override(
        self,
        *,
        narrative_depth: str | None = None,
        profile: str | None = None,
        editor_profile: str | None = None,
        provider: str = "",
        model: str = "",
    ) -> dict[str, Any]:
        """Resolve saved config with optional per-request narrative UI overrides."""
        from lichess_analyzer_mcp.services.narrative_pipeline import (
            narrative_identity_signature,
            normalize_narrative_depth,
            resolve_narrative_selection,
        )

        base = self.narrative_selection()
        depth = (
            normalize_narrative_depth(narrative_depth)
            if narrative_depth not in (None, "")
            else base["depth"]
        )
        profile_override = profile not in (None, "")
        if not profile_override and not provider and not model:
            draft = base["draft"]
        elif profile == "custom" or (not profile_override and (provider or model)):
            draft = resolve_narrative_selection("default", provider=provider, model=model)
        else:
            draft = resolve_narrative_selection(str(profile))
        if editor_profile is None:
            editor = base["editor"] if not profile_override else draft
        elif editor_profile == "":
            editor = draft
        elif editor_profile == "custom":
            raise ValueError("custom_editor_profile_not_supported")
        else:
            editor = resolve_narrative_selection(str(editor_profile))
        return {
            "depth": depth,
            "draft": draft,
            "editor": editor,
            "profile_key": narrative_identity_signature(depth, draft, editor),
        }

    def llm_status(self) -> dict[str, Any]:
        from lichess_analyzer_mcp.services.narrative_pipeline import (
            NARRATIVE_DEPTHS,
            PROFILE_DEFINITIONS,
        )

        config = self._load_llm_config()
        provider_map = self._provider_map()
        providers = []
        for name, p in provider_map.items():
            key_var = str(p["api_key_var"])
            env_set = bool(os.environ.get(key_var, "").strip())
            file_set = bool(config["keys"].get(name)) or any(
                bool(config["keys"].get(other))
                for other, candidate in provider_map.items()
                if str(candidate["api_key_var"]) == key_var
            )
            providers.append(
                {
                    "provider": name,
                    "key_set": env_set or file_set,
                    "source": "env" if env_set else ("bridge" if file_set else "none"),
                }
            )
        profiles = []
        for pid, item in PROFILE_DEFINITIONS.items():
            provider = item["provider"]
            available = (
                pid == "custom" or not provider or self._provider_available(provider, config)
            )
            profiles.append(
                {
                    "id": pid,
                    "label": item["label"],
                    "provider": provider,
                    "model": item["model"],
                    "available": available,
                }
            )
        return {
            "profiles": profiles,
            "depths": list(NARRATIVE_DEPTHS),
            "providers": providers,
            "selected": {
                "profile": config["profile"],
                "depth": config["depth"],
                "editor_profile": config["editor_profile"],
                "provider": config["provider"],
                "model": config["model"],
            },
        }

    def update_llm_config(self, body: dict[str, Any]) -> dict[str, Any]:
        from lichess_analyzer_mcp.services.narrative_pipeline import (
            PROFILE_DEFINITIONS,
            normalize_narrative_depth,
            resolve_narrative_selection,
        )

        with self._llm_config_lock:
            config = self._load_llm_config()
            if "depth" in body:
                config["depth"] = normalize_narrative_depth(str(body.get("depth") or ""))
            if "profile" in body:
                profile = str(body.get("profile") or DEFAULT_NARRATIVE_PROFILE).strip().lower()
                if profile not in PROFILE_DEFINITIONS:
                    raise ValueError("unknown_narrative_profile")
                if profile == "custom":
                    selection = resolve_narrative_selection(
                        "default",
                        provider=str(body.get("provider") or ""),
                        model=str(body.get("model") or ""),
                    )
                    config["profile"] = "custom"
                    config["provider"] = selection["provider"]
                    config["model"] = selection["model"]
                elif body.get("provider") or body.get("model"):
                    raise ValueError("custom_provider_requires_custom_profile")
                else:
                    config["profile"] = profile
                    config["provider"] = ""
                    config["model"] = ""
            if "editor_profile" in body:
                editor = str(body.get("editor_profile") or "").strip().lower()
                if editor and editor != "custom" and editor not in PROFILE_DEFINITIONS:
                    raise ValueError("unknown_narrative_profile")
                config["editor_profile"] = editor
            key_provider = str(body.get("key_provider") or "").strip()
            api_key = body.get("api_key")
            clear_key = body.get("clear_key") is True
            if key_provider or api_key is not None or clear_key:
                provider_name = next(
                    (name for name in self._provider_map() if name.lower() == key_provider.lower()),
                    None,
                )
                if provider_name is None:
                    raise ValueError("unknown_narrative_provider")
                if clear_key:
                    config["keys"].pop(provider_name, None)
                else:
                    key = str(api_key or "").strip()
                    if not 8 <= len(key) <= 512 or any(ch.isspace() for ch in key):
                        raise ValueError("invalid_api_key")
                    config["keys"][provider_name] = key
            self._save_llm_config(config)
            return self.llm_status()

    def consume_ticket(self, ticket: str, name: str) -> bool:
        """One-shot, short-lived download authorisation (no token in URL)."""
        now = time.time()
        entry = self._file_tickets.pop(ticket, None)
        if entry is None:
            return False
        allowed, expires = entry
        return allowed == name and expires > now

    def issue_ticket(self, name: str) -> str:
        ticket = secrets.token_urlsafe(18)
        self._file_tickets[ticket] = (name, time.time() + 60)
        expired = [key for key, (_, until) in self._file_tickets.items() if until <= time.time()]
        for key in expired:
            self._file_tickets.pop(key, None)
        return ticket

    def get_timeline(self, game_id: str, refresh: bool = False, depth: int = 14) -> dict[str, Any]:
        """Cached `game_full` payload; a cache hit is free.

        The cache is keyed by `(game_id, depth)`: a timeline built at depth 14
        must never answer a depth 18 request. Runs outside the job queue, so
        one lock serialises cold merges: double-clicking must not start two
        analyses.
        """
        key = (game_id, int(depth))
        now = time.time()
        if not refresh:
            with self._timeline_lock:
                hit = self._timeline_cache.get(key)
            if hit and now - hit[0] < TIMELINE_TTL_S:
                return hit[1]
        with self._timeline_run_lock:
            # Another request may have finished while this one waited.
            if not refresh:
                with self._timeline_lock:
                    hit = self._timeline_cache.get(key)
                if hit and time.time() - hit[0] < TIMELINE_TTL_S:
                    return hit[1]
            payload = self.timeline_runner(game_id, depth=int(depth))
            with self._timeline_lock:
                self._timeline_cache[key] = (time.time(), payload)
            return payload


class BridgeHandler(BaseHTTPRequestHandler):
    server: BridgeServer
    server_version = f"LichessBridge/{VERSION}"
    protocol_version = "HTTP/1.1"

    # -- helpers ----------------------------------------------------------

    def log_message(self, fmt: str, *args: Any) -> None:
        if getattr(self.server, "verbose", False):
            sys.stderr.write("[bridge] " + fmt % args + "\n")

    def _origin(self) -> str:
        return (self.headers.get("Origin") or "").strip()

    def _origin_allowed(self) -> bool:
        origin = self._origin()
        if not origin:
            # Non-browser client (curl, CLI). The token is still required.
            return True
        return origin in ALLOWED_ORIGINS or origin.startswith(EXTENSION_ORIGIN_PREFIX)

    def _cors_headers(self) -> None:
        origin = self._origin()
        if origin and self._origin_allowed():
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")

    def _token_ok(self, query: dict[str, list[str]] | None = None) -> bool:
        supplied = (self.headers.get("X-Bridge-Token") or "").strip()
        if not supplied and query:
            supplied = (query.get("token") or [""])[0].strip()
        return bool(supplied) and secrets.compare_digest(supplied, self.server.token)

    def _json(
        self, code: int, payload: dict[str, Any], extra: dict[str, str] | None = None
    ) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self._cors_headers()
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def _read_body(self, max_bytes: int = MAX_BODY_BYTES) -> tuple[dict[str, Any] | None, bool]:
        """Read and drain the request body. Returns (payload, size_ok).

        Draining matters: an HTTP/1.1 keep-alive connection with unread body
        bytes corrupts the next request, and rejecting before reading makes the
        client see a reset instead of a clean 401/403.
        """
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            self.close_connection = True
            return None, False
        if length < 0 or length > max_bytes:
            self.close_connection = True
            return None, False
        raw = self.rfile.read(length) if length else b""
        try:
            parsed = json.loads(raw.decode("utf-8")) if raw else {}
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None, True
        return (parsed if isinstance(parsed, dict) else None), True

    # -- routes -----------------------------------------------------------

    def do_OPTIONS(self) -> None:  # noqa: N802 - http.server API
        self.send_response(204)
        self._cors_headers()
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Bridge-Token")
        self.send_header("Access-Control-Max-Age", "600")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self) -> None:  # noqa: N802 - http.server API
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)

        if not self._origin_allowed():
            self._json(403, {"error": "origin_forbidden", "detail": self._origin()})
            return

        if path == "/health":
            self._json(
                200,
                {
                    "ok": True,
                    "version": VERSION,
                    "busy": self.server.store.running() > 0,
                    "queue": self.server.store.pending(),
                    "uptime_s": round(time.time() - self.server.started, 1),
                },
            )
            return

        if path == "/llm/status":
            if not self._token_ok(query):
                self._json(401, {"error": "unauthorized"})
                return
            self._json(200, self.server.llm_status())
            return

        if path.startswith("/jobs/"):
            if not self._token_ok(query):
                self._json(401, {"error": "unauthorized"})
                return
            job = self.server.store.get(path[len("/jobs/") :])
            if job is None:
                self._json(404, {"error": "job_not_found"})
                return
            self._json(
                200,
                {"state": job["state"], "result": job["result"], "error": job["error"]},
            )
            return

        if path.startswith("/games/") and path.endswith("/deep-recommendation"):
            if not self._token_ok(query):
                self._json(401, {"error": "unauthorized"})
                return
            game_id = path[len("/games/") : -len("/deep-recommendation")].strip("/")
            if not GAME_ID_RE.match(game_id):
                self._json(400, {"error": "invalid_game_id", "detail": "expected 8 alphanumerics"})
                return
            color = (query.get("color") or [""])[0]
            chosen = narrative_color(self.server.reports_dir, game_id, str(color).lower())
            depth: int | None = None
            depth_raw = (query.get("depth") or [None])[0]
            if depth_raw not in (None, ""):
                try:
                    depth = int(depth_raw)
                except (TypeError, ValueError):
                    depth = -1
                if depth not in DEPTHS:
                    self._json(
                        400,
                        {"error": "invalid_depth", "allowed": list(DEPTHS)},
                    )
                    return
            include_history = _query_bool(query, "include_history", default=True)
            compact = _latest_compact_report(self.server.reports_dir, game_id, chosen, depth=depth)
            if compact is None:
                self._json(
                    404,
                    {
                        "error": "report_not_found",
                        "game_id": game_id,
                        "color": chosen,
                    },
                )
                return
            from lichess_analyzer_mcp.services.deep_recommendation import (
                build_deep_recommendation,
            )

            patterns_meta = compact.get("patterns_meta")
            detector = ""
            if isinstance(patterns_meta, dict):
                detector = str(patterns_meta.get("detector_version") or "").strip()
            pattern_ids = [
                str(pattern.get("id"))
                for pattern in (compact.get("patterns") or [])
                if isinstance(pattern, dict) and pattern.get("id")
            ]
            history = None
            if include_history:
                history = player_history(
                    self.server.analytics_path,
                    current_game_id=game_id,
                    pattern_ids=pattern_ids,
                    detector_version=detector or None,
                )
            result = build_deep_recommendation(
                compact,
                history,
                history_used=include_history,
            )
            result.update(
                {
                    "game_id": game_id,
                    "color": chosen,
                    "history_scope": "single_user_local_history",
                }
            )
            self._json(200, result)
            return

        if path.startswith("/games/") and path.endswith("/narrative"):
            if not self._token_ok(query):
                self._json(401, {"error": "unauthorized"})
                return
            game_id = path[len("/games/") : -len("/narrative")].strip("/")
            if not GAME_ID_RE.match(game_id):
                self._json(400, {"error": "invalid_game_id", "detail": "expected 8 alphanumerics"})
                return
            color = (query.get("color") or [""])[0]
            preferred = str(color).lower()
            chosen = narrative_color(self.server.reports_dir, game_id, preferred)
            refresh = (query.get("refresh") or ["0"])[0] in ("1", "true", "True")
            # N1b: `generate=1` is the explicit opt-in to call the LLM provider
            # when no current cached narrative exists. Without it (or refresh=1)
            # a cache/report miss is answered without any provider request.
            generate = (query.get("generate") or ["0"])[0] in ("1", "true", "True")
            depth_raw = (query.get("depth") or ["14"])[0]
            try:
                depth = int(depth_raw)
            except (TypeError, ValueError):
                depth = -1
            if depth not in DEPTHS:
                self._json(400, {"error": "invalid_depth", "allowed": list(DEPTHS)})
                return
            try:
                selection = self.server.resolve_selection_override(
                    narrative_depth=(query.get("narrative_depth") or [None])[0],
                    profile=(query.get("profile") or [None])[0],
                    editor_profile=(query.get("editor_profile") or [None])[0],
                )
            except ValueError as exc:
                self._json(400, {"error": str(exc)})
                return
            nd = selection["depth"]
            draft_sel = selection["draft"]
            editor_sel = selection["editor"]
            include_history = _query_bool(query, "include_history", default=True)
            profile_key = _cache_profile_key(selection["profile_key"], nd, include_history)
            non_default = nd != DEFAULT_NARRATIVE_DEPTH or profile_key != DEFAULT_NARRATIVE_PROFILE
            with self.server.narrative_lock(game_id, chosen):
                narrative: dict[str, Any] | None = None
                if not refresh:
                    cached = get_narrative(self.server.analytics_path, game_id, chosen)
                    if cached:
                        expected_identity = _expected_narrative_identity(
                            self.server.reports_dir,
                            game_id,
                            chosen,
                            depth,
                            narrative_depth=nd,
                            narrative_profile=profile_key,
                            db_path=self.server.analytics_path,
                        )
                        if narrative_identity_matches(cached, expected_identity):
                            narrative = dict(cached)
                            narrative["source"] = "cache"
                            narrative["cache_hit"] = True
                            narrative["publishable"] = True
                            narrative["validation_profile"] = _validation_profile(None, nd)
                if narrative is None and not refresh:
                    find_kwargs: dict[str, Any] = {
                        "depth": depth,
                        "db_path": self.server.analytics_path,
                    }
                    if non_default:
                        find_kwargs.update(narrative_depth=nd, narrative_profile=profile_key)
                    existing = find_narrative(
                        self.server.reports_dir, game_id, chosen, **find_kwargs
                    )
                    if existing and str(existing.get("provider") or "") not in (
                        "deterministic",
                        "data_dump",
                        "none",
                        "",
                    ):
                        narrative = existing
                if narrative is None and not refresh and not generate:
                    # Cached display only: never incur an LLM request without
                    # the user's explicit opt-in/action (N1b).
                    self._json(
                        200,
                        {
                            "game_id": game_id,
                            "color": chosen,
                            "depth": depth,
                            "status": "not_generated",
                            "source": "none",
                            "cache_hit": False,
                            "report": "",
                            "chars": 0,
                            "opt_in_required": True,
                            "detail": (
                                "No current cached narrative for this analysis contract; "
                                "request generate=1 (or refresh=1) to call the LLM provider."
                            ),
                        },
                    )
                    return
                if narrative is None:
                    if nd == "deep":
                        self._json(
                            409,
                            {
                                "error": "narrative_depth_requires_job",
                                "detail": "Deep narrative is a two-stage LLM run; "
                                "submit POST /jobs with kind=narrative and poll /jobs/{id}.",
                            },
                        )
                        return
                    try:
                        gen_kwargs: dict[str, Any] = {
                            "force": refresh,
                            "depth": depth,
                            "narrative_depth": nd,
                            "draft_selection": draft_sel,
                            "editor_selection": editor_sel,
                            "env_extra": self.server.environment_overrides(),
                        }
                        if nd == "deep":
                            gen_kwargs["include_history"] = include_history
                        narrative = generate_narrative(
                            self.server.reports_dir,
                            self.server.analytics_path,
                            game_id,
                            chosen,
                            **gen_kwargs,
                        )
                    except Exception as exc:  # noqa: BLE001 - report-only fallback
                        _log_narrative_failure(
                            self.server.analytics_path, game_id, chosen, depth, nd, exc
                        )
                        if not refresh:
                            existing = find_narrative(
                                self.server.reports_dir,
                                game_id,
                                chosen,
                                depth=depth,
                                narrative_depth=nd,
                                narrative_profile=profile_key,
                                db_path=self.server.analytics_path,
                            )
                            log_narrative = None
                            if existing:
                                log_narrative = dict(existing)
                                log_narrative["status"] = "degraded_llm"
                                log_narrative["error"] = str(exc)
                            self._json(
                                200 if log_narrative else 503,
                                log_narrative
                                or {"error": "narrative_unavailable", "detail": str(exc)},
                            )
                            return
                        self._json(
                            503,
                            {"error": "narrative_unavailable", "detail": str(exc)},
                        )
                        return
            self._json(200, narrative)
            return

        if path.startswith("/games/") and path.endswith("/notes"):
            if not self._token_ok(query):
                self._json(401, {"error": "unauthorized"})
                return
            game_id = path[len("/games/") : -len("/notes")].strip("/")
            if not GAME_ID_RE.match(game_id):
                self._json(400, {"error": "invalid_game_id", "detail": "expected 8 alphanumerics"})
                return
            try:
                notes = self.server.get_notes(game_id)
            except NotesError as exc:
                code = 500 if exc.code == "notes_store_corrupt" else 400
                self._json(code, {"error": exc.code, "detail": exc.detail})
                return
            self._json(200, notes)
            return

        if path.startswith("/games/") and path.endswith("/clocks"):
            if not self._token_ok(query):
                self._json(401, {"error": "unauthorized"})
                return
            game_id = path[len("/games/") : -len("/clocks")].strip("/")
            if not GAME_ID_RE.match(game_id):
                self._json(400, {"error": "invalid_game_id", "detail": "expected 8 alphanumerics"})
                return
            self._json(200, clock_timeline_for_game(game_id))
            return

        if path.startswith("/games/") and path.endswith("/timeline"):
            if not self._token_ok(query):
                self._json(401, {"error": "unauthorized"})
                return
            game_id = path[len("/games/") : -len("/timeline")].strip("/")
            if not GAME_ID_RE.match(game_id):
                self._json(400, {"error": "invalid_game_id", "detail": "expected 8 alphanumerics"})
                return
            refresh = (query.get("refresh") or ["0"])[0] not in ("0", "", "false", "False")
            depth_raw = (query.get("depth") or ["14"])[0]
            try:
                depth = int(depth_raw)
            except (TypeError, ValueError):
                depth = -1
            if depth not in DEPTHS:
                self._json(400, {"error": "invalid_depth", "allowed": list(DEPTHS)})
                return
            try:
                payload = self.server.get_timeline(game_id, refresh=refresh, depth=depth)
            except PipelineError as exc:
                self._json(502, {"error": exc.code, "detail": str(exc)})
                return
            self._json(200, payload)
            return

        if path.startswith("/analytics/"):
            if not self._token_ok(query):
                self._json(401, {"error": "unauthorized"})
                return
            if path == "/analytics/summary":
                speed = (query.get("speed") or [None])[0]
                self._json(200, analytics_summary(self.server.analytics_path, speed))
                return
            if path == "/analytics/human":
                self._json(200, human_archive_summary(self.server.analytics_path))
                return
            if path == "/analytics/patterns":
                try:
                    limit = int((query.get("limit") or ["20"])[0])
                except ValueError:
                    limit = 20
                self._json(200, {"patterns": top_patterns(self.server.analytics_path, limit)})
                return
            if path == "/analytics/games":
                try:
                    limit = int((query.get("limit") or ["20"])[0])
                except ValueError:
                    limit = 20
                self._json(200, {"games": recent_games(self.server.analytics_path, limit)})
                return
            if path == "/analytics/openings":
                try:
                    limit = int((query.get("limit") or ["80"])[0])
                except ValueError:
                    limit = 80
                self._json(
                    200,
                    {
                        "openings": opening_summary(
                            self.server.analytics_path,
                            (query.get("speed") or [None])[0],
                            (query.get("policy") or [None])[0],
                            limit,
                        ),
                        "source": "analytics.db",
                    },
                )
                return
            if path == "/analytics/phases":
                self._json(
                    200,
                    {
                        "phases": phase_summary(
                            self.server.analytics_path,
                            (query.get("speed") or [None])[0],
                            (query.get("policy") or [None])[0],
                        )
                    },
                )
                return
            if path == "/analytics/game":
                game_id = (query.get("game") or [""])[0]
                color = (query.get("color") or [""])[0]
                if not GAME_ID_RE.match(game_id) or color not in COLORS:
                    self._json(400, {"error": "invalid_game_or_color"})
                    return
                detail = game_detail(self.server.analytics_path, game_id, color)
                if not detail:
                    self._json(404, {"error": "game_not_found"})
                    return
                self._json(200, detail)
                return
            self._json(404, {"error": "not_found"})
            return

        if path.startswith("/files/"):
            name = path[len("/files/") :]
            ticket = (query.get("ticket") or [""])[0]
            if ticket:
                if not self.server.consume_ticket(ticket, name):
                    self._json(401, {"error": "invalid_ticket"})
                    return
            elif not self._token_ok(query):
                self._json(401, {"error": "unauthorized"})
                return
            self._serve_file(name)
            return

        self._json(404, {"error": "not_found"})

    def do_POST(self) -> None:  # noqa: N802 - http.server API
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)
        is_notes = path.startswith("/games/") and path.endswith("/notes")
        body_limit = NOTES_MAX_BODY_BYTES if is_notes else MAX_BODY_BYTES
        body, size_ok = self._read_body(body_limit)
        if not size_ok:
            self._json(413, {"error": "body_too_large", "max": body_limit})
            return
        if is_notes:
            if not self._origin_allowed():
                self._json(403, {"error": "origin_forbidden", "detail": self._origin()})
                return
            if not self._token_ok(query):
                self._json(401, {"error": "unauthorized"})
                return
            game_id = path[len("/games/") : -len("/notes")].strip("/")
            if not GAME_ID_RE.match(game_id):
                self._json(400, {"error": "invalid_game_id", "detail": "expected 8 alphanumerics"})
                return
            if body is None:
                self._json(400, {"error": "invalid_body"})
                return
            color = str((query.get("color") or [""])[0]).strip().lower()
            if color not in ("", "white", "black"):
                self._json(400, {"error": "invalid_color", "detail": list(NARRATIVE_COLORS)})
                return
            depth: int | None = None
            depth_raw = str((query.get("depth") or [""])[0]).strip()
            if depth_raw:
                try:
                    depth = int(depth_raw)
                except ValueError:
                    depth = -1
                if depth not in DEPTHS:
                    self._json(400, {"error": "invalid_depth", "allowed": list(DEPTHS)})
                    return
            try:
                notes = self.server.upsert_note(game_id, body, color=color, depth=depth)
            except NotesError as exc:
                code = 500 if exc.code == "notes_store_corrupt" else 400
                self._json(code, {"error": exc.code, "detail": exc.detail})
                return
            _sync_human_feedback_safe(self.server.analytics_path, self.server.data_dir)
            self._json(200, notes)
            return
        if path == "/llm/config":
            if not self._origin_allowed():
                self._json(403, {"error": "origin_forbidden", "detail": self._origin()})
                return
            if not self._token_ok():
                self._json(401, {"error": "unauthorized"})
                return
            if body is None:
                self._json(400, {"error": "invalid_body"})
                return
            try:
                status = self.server.update_llm_config(body)
            except ValueError as exc:
                self._json(400, {"error": str(exc)})
                return
            self._json(200, status)
            return
        if path == "/files/ticket":
            if not self._origin_allowed():
                self._json(403, {"error": "origin_forbidden", "detail": self._origin()})
                return
            if not self._token_ok():
                self._json(401, {"error": "unauthorized"})
                return
            name = str((body or {}).get("file") or "")
            if not FILE_RE.match(name):
                self._json(400, {"error": "invalid_file"})
                return
            self._json(200, {"ticket": self.server.issue_ticket(name), "ttl_s": 60})
            return
        if path == "/analytics/ingest":
            if not self._origin_allowed():
                self._json(403, {"error": "origin_forbidden", "detail": self._origin()})
                return
            if not self._token_ok():
                self._json(401, {"error": "unauthorized"})
                return
            name = str((body or {}).get("file") or "")
            if not FILE_RE.match(name):
                self._json(400, {"error": "invalid_file"})
                return
            target = os.path.realpath(os.path.join(self.server.reports_dir, name))
            if os.path.commonpath(
                [target, os.path.realpath(self.server.reports_dir)]
            ) != os.path.realpath(self.server.reports_dir):
                self._json(400, {"error": "invalid_file"})
                return
            if not os.path.isfile(target):
                self._json(404, {"error": "file_not_found"})
                return
            counts = ingest_report(self.server.analytics_path, target)
            _sync_human_feedback_safe(self.server.analytics_path, self.server.data_dir)
            self._json(200, {"ok": True, "file": name, **counts})
            return
        if path != "/jobs":
            self._json(404, {"error": "not_found"})
            return
        if not self._origin_allowed():
            self._json(403, {"error": "origin_forbidden", "detail": self._origin()})
            return
        if not self._token_ok():
            self._json(401, {"error": "unauthorized"})
            return

        if body is None:
            self._json(400, {"error": "invalid_body"})
            return

        kind = str(body.get("kind") or "analysis").strip().lower()
        if kind == "narrative":
            game_id = str(body.get("game_id") or "").strip()
            color = str(body.get("color") or "white").strip().lower()
            force_raw = body.get("force", False)
            if not isinstance(force_raw, bool):
                self._json(
                    400, {"error": "invalid_boolean", "detail": "force must be a JSON boolean"}
                )
                return
            depth_raw = body.get("depth", 14)
            if isinstance(depth_raw, bool):
                depth = -1
            else:
                try:
                    depth = int(depth_raw)
                except (TypeError, ValueError):
                    depth = -1
            if depth not in DEPTHS:
                self._json(400, {"error": "invalid_depth", "allowed": list(DEPTHS)})
                return
            if not GAME_ID_RE.match(game_id):
                self._json(400, {"error": "invalid_game_id", "detail": "expected 8 alphanumerics"})
                return
            if color not in COLORS:
                self._json(400, {"error": "invalid_color", "detail": list(COLORS)})
                return
            try:
                selection = self.server.resolve_selection_override(
                    narrative_depth=body.get("narrative_depth"),
                    profile=body.get("profile"),
                    editor_profile=body.get("editor_profile"),
                    provider=str(body.get("provider") or ""),
                    model=str(body.get("model") or ""),
                )
            except ValueError as exc:
                self._json(400, {"error": str(exc)})
                return
            job = self.server.store.submit(
                {
                    "kind": "narrative",
                    "game_id": game_id,
                    "color": color,
                    "depth": depth,
                    "force": force_raw,
                    "narrative_depth": selection["depth"],
                    "draft_selection": selection["draft"],
                    "editor_selection": selection["editor"],
                    "include_history": _body_bool(body.get("include_history"), default=True),
                }
            )
            if job is None:
                self._json(409, {"error": "queue_full", "max": self.server.store.max_queue})
                return
            self._json(
                202,
                {
                    "job_id": job["job_id"],
                    "state": job["state"],
                    "dedup": None,
                    "kind": "narrative",
                },
            )
            return
        if kind == "position":
            fen = str(body.get("fen") or "").strip()
            if not fen or len(fen) > 200:
                self._json(400, {"error": "invalid_fen"})
                return
            try:
                import chess

                chess.Board(fen)
            except Exception:  # noqa: BLE001 - optional parser dependency
                self._json(400, {"error": "invalid_fen"})
                return
            depth_raw = body.get("depth", 20)
            if isinstance(depth_raw, bool):
                position_depth = -1
            else:
                try:
                    position_depth = int(depth_raw)
                except (TypeError, ValueError):
                    position_depth = -1
            if position_depth not in POSITION_DEPTHS:
                self._json(
                    400,
                    {"error": "invalid_position_depth", "allowed": list(POSITION_DEPTHS)},
                )
                return
            multipv_raw = body.get("multipv", 3)
            if isinstance(multipv_raw, bool):
                multipv = -1
            else:
                try:
                    multipv = int(multipv_raw)
                except (TypeError, ValueError):
                    multipv = -1
            if multipv < 1 or multipv > 5:
                self._json(400, {"error": "invalid_multipv", "min": 1, "max": 5})
                return
            job = self.server.store.submit(
                {
                    "kind": "position",
                    "fen": fen,
                    "depth": position_depth,
                    "multipv": multipv,
                }
            )
            if job is None:
                self._json(409, {"error": "queue_full", "max": self.server.store.max_queue})
                return
            self._json(
                202,
                {
                    "job_id": job["job_id"],
                    "state": job["state"],
                    "dedup": None,
                    "kind": "position",
                },
            )
            return
        if kind != "analysis":
            self._json(400, {"error": "invalid_job_kind"})
            return

        game_id = str(body.get("game_id") or "").strip()
        color = str(body.get("color") or "white").strip().lower()
        llm_raw = body.get("llm", False)
        force_raw = body.get("force", False)
        if not isinstance(llm_raw, bool) or not isinstance(force_raw, bool):
            self._json(
                400,
                {"error": "invalid_boolean", "detail": "llm and force must be JSON booleans"},
            )
            return
        llm = llm_raw
        force = force_raw
        depth_raw = body.get("depth", 14)
        if isinstance(depth_raw, bool):
            depth = -1
        else:
            try:
                depth = int(depth_raw)
            except (TypeError, ValueError):
                depth = -1
        if depth not in DEPTHS:
            self._json(400, {"error": "invalid_depth", "allowed": list(DEPTHS)})
            return

        if not GAME_ID_RE.match(game_id):
            self._json(400, {"error": "invalid_game_id", "detail": "expected 8 alphanumerics"})
            return
        if color not in COLORS:
            self._json(400, {"error": "invalid_color", "detail": list(COLORS)})
            return

        existing = (
            None if force else find_existing(self.server.reports_dir, game_id, color, llm, depth)
        )
        if existing:
            try:
                ingest_report(self.server.analytics_path, existing)
            except Exception as exc:  # noqa: BLE001 - dedup must still return the file
                _record_analytics_failure(self.server.analytics_path, "ingest_report", exc)
            _sync_human_feedback_safe(self.server.analytics_path, self.server.data_dir)
            self._json(
                202,
                {
                    "job_id": None,
                    "state": "done",
                    "dedup": os.path.basename(existing),
                    "result": {
                        "file": os.path.basename(existing),
                        "bytes": os.path.getsize(existing),
                        "card": build_card(existing),
                    },
                },
            )
            return

        job = self.server.store.submit(
            {"game_id": game_id, "color": color, "llm": llm, "depth": depth}
        )
        if job is None:
            self._json(409, {"error": "queue_full", "max": self.server.store.max_queue})
            return
        self._json(202, {"job_id": job["job_id"], "state": job["state"], "dedup": None})

    # -- files ------------------------------------------------------------

    def _serve_file(self, name: str) -> None:
        if not FILE_RE.match(name):
            self._json(404, {"error": "file_not_found"})
            return
        base = os.path.realpath(self.server.reports_dir)
        target = os.path.realpath(os.path.join(base, name))
        if os.path.commonpath([base, target]) != base or not os.path.isfile(target):
            self._json(404, {"error": "file_not_found"})
            return
        with open(target, "rb") as fh:
            body = fh.read()
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Disposition", f'attachment; filename="{name}"')
        self.send_header("Cache-Control", "no-store")
        self._cors_headers()
        self.end_headers()
        self.wfile.write(body)


# --------------------------------------------------------------------------- #
# entry point
# --------------------------------------------------------------------------- #


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Local bridge for the Lichess browser add-on")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--token-file", default=TOKEN_PATH)
    parser.add_argument("--print-token", action="store_true", help="Print the token and exit")
    parser.add_argument("--verbose", action="store_true", help="Log every request to stderr")
    args = parser.parse_args(argv)

    token = load_or_create_token(args.token_file)
    if args.print_token:
        print(token)
        return 0

    server = BridgeServer(
        (args.host, args.port),
        token=token,
        reports_dir=REPORTS_DIR,
        verbose=args.verbose,
        notes_dir=HUMAN_NOTES_DIR,
    )
    host, port = server.server_address[:2]
    print(f"bridge listening on http://{host}:{port}")
    print(f"token file: {os.path.abspath(args.token_file)}")
    print("paste the token into the extension options: python scripts/bridge.py --print-token")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nbridge stopped")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
