"""Bridge-side analytics store for the Lichess coaching add-on.

D52/D53: this is a *derived projection* of existing report JSON files. It never
changes compact/detailed/game_full schemas and is rebuildable from
`data/reports/`. Only already-detected pattern IDs are recorded; no new
pattern detector and no fabricated statistics.

High-SNR projection only: the extra columns answer a concrete question that
otherwise requires opening the JSON (sample size, mate-clean ACPL, played/best
move, phase, mate role, pattern frequency/plies, phase profile, mitigation in
a 7-row catalog). Per-move evaluations, PVs and prompts stay in the JSON/cache.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sqlite3
import statistics
import sys
import time
from collections.abc import Iterable, Mapping
from glob import glob
from typing import Any

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
from scripts.acpl_metrics import (  # noqa: E402
    PHASE_KEYS,
    clean_acpl,
    clean_phases,
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS games (
    game_id TEXT NOT NULL,
    color TEXT NOT NULL,
    file TEXT NOT NULL,
    result TEXT,
    opening TEXT,
    eco TEXT,
    tc TEXT,
    speed TEXT,
    date TEXT,
    acpl REAL,
    accuracy REAL,
    warning TEXT,
    engine_policy TEXT,
    detector TEXT,
    depth INTEGER,
    mate_flags INTEGER NOT NULL DEFAULT 0,
    moves_analyzed INTEGER,
    acpl_clean REAL,
    acpl_clean_excluded INTEGER NOT NULL DEFAULT 0,
    url TEXT,
    ts INTEGER NOT NULL,
    PRIMARY KEY (game_id, color)
);
CREATE TABLE IF NOT EXISTS flags (
    game_id TEXT NOT NULL,
    color TEXT NOT NULL,
    ply INTEGER NOT NULL,
    class TEXT,
    cp_loss REAL,
    game_impact TEXT,
    pattern_id TEXT,
    why TEXT,
    move TEXT,
    best TEXT,
    phase TEXT,
    mate_role TEXT,
    PRIMARY KEY (game_id, color, ply)
);
CREATE TABLE IF NOT EXISTS patterns (
    game_id TEXT NOT NULL,
    color TEXT NOT NULL,
    pattern_id TEXT NOT NULL,
    name TEXT,
    conf REAL,
    sev TEXT,
    detector TEXT,
    freq INTEGER,
    plies TEXT,
    PRIMARY KEY (game_id, color, pattern_id)
);
CREATE INDEX IF NOT EXISTS idx_games_speed ON games(speed);
CREATE INDEX IF NOT EXISTS idx_patterns_id ON patterns(pattern_id);
CREATE TABLE IF NOT EXISTS phases (
    game_id TEXT NOT NULL,
    color TEXT NOT NULL,
    phase TEXT NOT NULL,
    acpl REAL,
    move_count INTEGER,
    flagged INTEGER,
    acpl_clean REAL,
    PRIMARY KEY (game_id, color, phase)
);
/* No secondary index on phases(phase): 1k rows, grouped scans are trivial. */
CREATE TABLE IF NOT EXISTS pattern_catalog (
    pattern_id TEXT PRIMARY KEY,
    name TEXT,
    mitigation TEXT
);
CREATE TABLE IF NOT EXISTS narratives (
    game_id TEXT NOT NULL,
    color TEXT NOT NULL,
    report TEXT NOT NULL,
    provider TEXT,
    model TEXT,
    chars INTEGER NOT NULL,
    ts INTEGER NOT NULL,
    contract TEXT,
    prompt_version TEXT,
    prompt_hash TEXT,
    fact_pack_version TEXT,
    fact_pack_variant TEXT,
    fact_pack_hash TEXT,
    validator_version TEXT,
    analysis_run_id TEXT,
    engine_policy TEXT,
    depth INTEGER,
    input_facts_hash TEXT,
    narrative_depth TEXT,
    narrative_profile TEXT,
    cache_identity TEXT,
    cost_usd REAL,
    PRIMARY KEY (game_id, color)
);
"""

# N1: the narrative cache is only reusable for the exact contract and analysis
# policy that produced it. These columns are additive (ALTER TABLE on older DBs).
NARRATIVE_IDENTITY_COLUMNS = (
    "contract",
    "prompt_version",
    "prompt_hash",
    "fact_pack_version",
    "fact_pack_variant",
    "fact_pack_hash",
    "validator_version",
    "analysis_run_id",
    "engine_policy",
    "depth",
    "input_facts_hash",
    "narrative_depth",
    "narrative_profile",
)


def _ensure_columns(conn: sqlite3.Connection, table: str, columns: dict[str, str]) -> None:
    """Idempotent additive migration for DBs created by the older schema."""
    existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
    for name, declaration in columns.items():
        if name not in existing:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {declaration}")


def _connect(db_path: str) -> sqlite3.Connection:
    parent = os.path.dirname(os.path.abspath(db_path))
    os.makedirs(parent, exist_ok=True)
    conn = sqlite3.connect(db_path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    # CREATE TABLE IF NOT EXISTS cannot add columns to an existing table.
    _ensure_columns(
        conn,
        "games",
        {
            "moves_analyzed": "INTEGER",
            "acpl_clean": "REAL",
            "acpl_clean_excluded": "INTEGER NOT NULL DEFAULT 0",
            "url": "TEXT",
        },
    )
    _ensure_columns(
        conn,
        "flags",
        {"move": "TEXT", "best": "TEXT", "phase": "TEXT", "mate_role": "TEXT"},
    )
    _ensure_columns(conn, "patterns", {"freq": "INTEGER", "plies": "TEXT"})
    _ensure_columns(
        conn,
        "narratives",
        {
            **{name: "TEXT" for name in NARRATIVE_IDENTITY_COLUMNS if name != "depth"},
            "depth": "INTEGER",
            "cache_identity": "TEXT",
            "cost_usd": "REAL",
        },
    )
    return conn


def default_db_path(reports_dir: str) -> str:
    """`data/reports/` -> `data/analytics.db`."""
    return os.path.join(os.path.dirname(os.path.abspath(reports_dir)), "analytics.db")


def _speed(tc: Any) -> str | None:
    """Same six Lichess buckets as bridge._speed_from_tc (E0)."""
    import re

    if not isinstance(tc, str):
        return None
    match = re.match(r"^(\d+)\s*\+\s*(\d+)$", tc.strip())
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


def ingest_report(db_path: str, path: str) -> dict[str, int]:
    """Upsert one report file. Count keys stay unchanged for existing callers."""
    with open(path, encoding="utf-8") as fh:
        doc = json.load(fh)
    if not isinstance(doc, dict):
        return {"games": 0, "flags": 0, "patterns": 0}
    if "compact" in doc:
        blocks = [(str(doc.get("compact", {}).get("game", {}).get("color") or "white"), doc)]
    else:
        blocks = [
            (color, doc[color]) for color in ("white", "black") if isinstance(doc.get(color), dict)
        ]
    ts = int(os.path.getmtime(path) * 1000)
    counts = {"games": 0, "flags": 0, "patterns": 0}
    with _connect(db_path) as conn:
        for color, block in blocks:
            compact = block.get("compact") or {}
            detailed = block.get("detailed") or {}
            game = compact.get("game") or {}
            summary = compact.get("summary") or {}
            patterns_meta = compact.get("patterns_meta") or {}
            game_meta = detailed.get("game") or {}
            analysis = detailed.get("analysis") or {}
            phase_stats = analysis.get("phase_stats") or {}
            flags = compact.get("flags") or []
            detailed_flags = detailed.get("flagged_moves") or []
            game_id = str(game.get("id") or "")
            if not game_id:
                continue
            phase_by_ply: dict[int, str] = {}
            for item in detailed_flags:
                try:
                    ply = int(item["ply"])
                except (KeyError, TypeError, ValueError):
                    continue
                if item.get("phase"):
                    phase_by_ply[ply] = str(item["phase"])
            clean, excluded, _ = clean_acpl(summary, analysis, flags, phase_stats)
            clean_by_phase = clean_phases(phase_stats, detailed_flags) if excluded else {}
            moves_analyzed = analysis.get("moves_analyzed")
            if isinstance(moves_analyzed, bool) or not isinstance(moves_analyzed, int):
                moves_analyzed = None
            conn.execute(
                """INSERT INTO games
                   (game_id, color, file, result, opening, eco, tc, speed, date,
                    acpl, accuracy, warning, engine_policy, detector, depth,
                    mate_flags, moves_analyzed, acpl_clean, acpl_clean_excluded, url, ts)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(game_id, color) DO UPDATE SET
                     file=excluded.file, result=excluded.result,
                     opening=excluded.opening, eco=excluded.eco,
                     tc=excluded.tc, speed=excluded.speed, date=excluded.date,
                     acpl=excluded.acpl, accuracy=excluded.accuracy,
                     warning=excluded.warning, engine_policy=excluded.engine_policy,
                     detector=excluded.detector, depth=excluded.depth,
                     mate_flags=excluded.mate_flags,
                     moves_analyzed=excluded.moves_analyzed,
                     acpl_clean=excluded.acpl_clean,
                     acpl_clean_excluded=excluded.acpl_clean_excluded,
                     url=excluded.url, ts=excluded.ts""",
                (
                    game_id,
                    color,
                    os.path.basename(path),
                    game.get("result"),
                    game.get("opening"),
                    game_meta.get("opening_eco"),
                    game.get("tc"),
                    _speed(game.get("tc")),
                    game.get("date"),
                    summary.get("acpl"),
                    summary.get("acc"),
                    summary.get("acc_warning"),
                    summary.get("src"),
                    patterns_meta.get("detector_version"),
                    game.get("depth"),
                    sum(
                        1
                        for flag in flags
                        if float(flag.get("cp") or 0) >= 9000
                        or flag.get("mate_after")
                        or flag.get("mate_in")
                        or flag.get("mate_via")
                    ),
                    moves_analyzed,
                    clean,
                    int(excluded),
                    game_meta.get("url"),
                    ts,
                ),
            )
            counts["games"] += 1
            for flag in flags:
                patterns = flag.get("patterns") or []
                role = next(
                    (
                        name
                        for name, key in (
                            ("missed", "mate_missed"),
                            ("after", "mate_after"),
                            ("in", "mate_in"),
                            ("via", "mate_via"),
                        )
                        if flag.get(key)
                    ),
                    None,
                )
                try:
                    ply_key = int(flag.get("ply"))
                except (TypeError, ValueError):
                    ply_key = None
                conn.execute(
                    """INSERT INTO flags
                       (game_id, color, ply, class, cp_loss, game_impact, pattern_id,
                        why, move, best, phase, mate_role)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
                       ON CONFLICT(game_id, color, ply) DO UPDATE SET
                         class=excluded.class, cp_loss=excluded.cp_loss,
                         game_impact=excluded.game_impact,
                         pattern_id=excluded.pattern_id, why=excluded.why,
                         move=excluded.move, best=excluded.best,
                         phase=excluded.phase, mate_role=excluded.mate_role""",
                    (
                        game_id,
                        color,
                        flag.get("ply"),
                        flag.get("class"),
                        flag.get("cp"),
                        flag.get("game_impact"),
                        patterns[0] if patterns else None,
                        flag.get("why"),
                        flag.get("move"),
                        flag.get("best"),
                        phase_by_ply.get(ply_key) if ply_key is not None else None,
                        role,
                    ),
                )
                counts["flags"] += 1
            for pattern in compact.get("patterns") or []:
                freq = pattern.get("freq")
                if isinstance(freq, bool) or not isinstance(freq, (int, float)):
                    freq = None
                else:
                    freq = int(freq)
                plies = pattern.get("plie")
                plies_text = (
                    json.dumps(plies, separators=(",", ":")) if isinstance(plies, list) else None
                )
                conn.execute(
                    """INSERT INTO patterns
                       (game_id, color, pattern_id, name, conf, sev, detector, freq, plies)
                       VALUES (?,?,?,?,?,?,?,?,?)
                       ON CONFLICT(game_id, color, pattern_id) DO UPDATE SET
                         name=excluded.name, conf=excluded.conf,
                         sev=excluded.sev, detector=excluded.detector,
                         freq=excluded.freq, plies=excluded.plies""",
                    (
                        game_id,
                        color,
                        pattern.get("id"),
                        pattern.get("nm"),
                        pattern.get("conf"),
                        pattern.get("sev"),
                        patterns_meta.get("detector_version"),
                        freq,
                        plies_text,
                    ),
                )
                conn.execute(
                    """INSERT INTO pattern_catalog (pattern_id, name, mitigation)
                       VALUES (?,?,?)
                       ON CONFLICT(pattern_id) DO UPDATE SET
                         name=excluded.name, mitigation=excluded.mitigation""",
                    (pattern.get("id"), pattern.get("nm"), pattern.get("mit")),
                )
                counts["patterns"] += 1
            for key in PHASE_KEYS:
                stats = phase_stats.get(key)
                if not isinstance(stats, dict) or stats.get("acpl") is None:
                    continue
                conn.execute(
                    """INSERT INTO phases
                       (game_id, color, phase, acpl, move_count, flagged, acpl_clean)
                       VALUES (?,?,?,?,?,?,?)
                       ON CONFLICT(game_id, color, phase) DO UPDATE SET
                         acpl=excluded.acpl, move_count=excluded.move_count,
                         flagged=excluded.flagged, acpl_clean=excluded.acpl_clean""",
                    (
                        game_id,
                        color,
                        key,
                        stats.get("acpl"),
                        stats.get("move_count"),
                        stats.get("flagged"),
                        clean_by_phase.get(key, [stats.get("acpl")])[0],
                    ),
                )
    return counts


def summary(db_path: str, speed: str | None = None) -> dict[str, Any]:
    with _connect(db_path) as conn:
        where = " WHERE speed = ?" if speed else ""
        args = (speed,) if speed else ()
        row = conn.execute(
            "SELECT COUNT(*) AS games, COUNT(DISTINCT game_id) AS unique_games, "
            "COUNT(DISTINCT engine_policy) AS policies FROM games" + where,
            args,
        ).fetchone()
        by_speed = [
            dict(item)
            for item in conn.execute(
                "SELECT speed, COUNT(*) AS blocks, ROUND(AVG(acpl), 1) AS mean_acpl "
                "FROM games GROUP BY speed ORDER BY blocks DESC"
            ).fetchall()
        ]
        flags = dict(
            conn.execute(
                "SELECT COUNT(*) AS total, "
                "COALESCE(SUM(CASE WHEN class='blunder' THEN 1 ELSE 0 END), 0) AS blunder, "
                "COALESCE(SUM(CASE WHEN class='mistake' THEN 1 ELSE 0 END), 0) AS mistake, "
                "COALESCE(SUM(CASE WHEN class='inaccuracy' THEN 1 ELSE 0 END), 0) AS inaccuracy "
                "FROM flags"
            ).fetchone()
        )
        mate = conn.execute("SELECT COUNT(*) AS n FROM games WHERE mate_flags > 0").fetchone()["n"]
        return {
            "games": row["games"],
            "unique_games": row["unique_games"],
            "engine_policies": row["policies"],
            "by_speed": by_speed,
            "flags": flags,
            "mate_blocks": mate,
        }


def top_patterns(db_path: str, limit: int = 20) -> list[dict[str, Any]]:
    with _connect(db_path) as conn:
        return [
            dict(item)
            for item in conn.execute(
                "SELECT p.pattern_id, p.name, COUNT(DISTINCT p.game_id) AS games, "
                "GROUP_CONCAT(DISTINCT p.detector) AS detectors, "
                "MAX(c.mitigation) AS mitigation "
                "FROM patterns p LEFT JOIN pattern_catalog c ON c.pattern_id=p.pattern_id "
                "GROUP BY p.pattern_id, p.name "
                "ORDER BY games DESC, p.pattern_id LIMIT ?",
                (max(1, min(limit, 100)),),
            ).fetchall()
        ]


def recent_games(db_path: str, limit: int = 20) -> list[dict[str, Any]]:
    with _connect(db_path) as conn:
        return [
            dict(item)
            for item in conn.execute(
                "SELECT game_id, color, result, speed, eco, acpl, acpl_clean, "
                "acpl_clean_excluded, moves_analyzed, date, engine_policy, url, ts "
                "FROM games ORDER BY ts DESC LIMIT ?",
                (max(1, min(limit, 100)),),
            ).fetchall()
        ]


HISTORY_MIN_PRIOR_GAMES = 3
_HISTORY_PHASE_ORDER = ("opening", "middlegame", "endgame")


def _ambiguous_perspective_game_ids(conn: sqlite3.Connection) -> set[str]:
    """Game ids stored in both colours (cannot be one player's perspective)."""
    return {
        str(row["game_id"])
        for row in conn.execute(
            "SELECT game_id FROM games GROUP BY game_id HAVING COUNT(*) > 1"
        ).fetchall()
    }


def _history_plies(value: Any) -> list[int]:
    if not isinstance(value, str) or not value:
        return []
    try:
        parsed = json.loads(value)
    except (TypeError, ValueError):
        return []
    if not isinstance(parsed, list):
        return []
    return [int(ply) for ply in parsed if isinstance(ply, int) and not isinstance(ply, bool)]


def _history_dominant_phase(counts: Mapping[str, int]) -> str | None:
    valid = {
        phase: count
        for phase, count in counts.items()
        if phase in _HISTORY_PHASE_ORDER and count > 0
    }
    if not valid:
        return None
    return min(
        valid,
        key=lambda phase: (-valid[phase], _HISTORY_PHASE_ORDER.index(phase)),
    )


def player_history(
    db_path: str,
    *,
    current_game_id: str | None = None,
    pattern_ids: Iterable[str] | None = None,
    detector_version: str | None = None,
) -> dict[str, Any]:
    """Read-only single-user history from the local analytics projection.

    Lichess anonymous mode has no usernames. The analytics DB is the analysed
    perspective of the one local player against a pool of opponents, so no
    identity column is needed or invented. Ambiguous game ids stored in both
    colours (legacy opponent-side/test rows) are excluded from history. The
    current game can be excluded so DB ingest timing cannot self-count.
    """
    current = str(current_game_id or "").strip() or None
    wanted = None
    if pattern_ids is not None:
        wanted = {str(pid) for pid in pattern_ids if isinstance(pid, str) and pid}
    detector = str(detector_version or "").strip() or None
    with _connect(db_path) as conn:
        ambiguous = _ambiguous_perspective_game_ids(conn)
        valid_games = {
            str(row["game_id"])
            for row in conn.execute("SELECT DISTINCT game_id FROM games").fetchall()
        }
        prior_games = {
            game_id for game_id in valid_games if game_id not in ambiguous and game_id != current
        }
        phase_by_ply = {
            (str(row["game_id"]), str(row["color"]), int(row["ply"])): str(row["phase"])
            for row in conn.execute(
                "SELECT game_id, color, ply, phase FROM flags WHERE phase IS NOT NULL"
            ).fetchall()
        }
        rows = conn.execute(
            "SELECT p.game_id, p.color, p.pattern_id, p.detector, p.plies, g.date "
            "FROM patterns p JOIN games g ON g.game_id=p.game_id AND g.color=p.color"
        ).fetchall()
        grouped: dict[str, dict[str, Any]] = {}
        for row in rows:
            game_id = str(row["game_id"])
            if game_id not in prior_games:
                continue
            pattern_id = str(row["pattern_id"] or "")
            if not pattern_id:
                continue
            if wanted is not None and pattern_id not in wanted:
                continue
            row_detector = str(row["detector"] or "")
            if detector is not None and row_detector != detector:
                continue
            entry = grouped.setdefault(
                pattern_id,
                {
                    "games": set(),
                    "detectors": set(),
                    "dates": set(),
                    "phases": {},
                },
            )
            entry["games"].add(game_id)
            if row_detector:
                entry["detectors"].add(row_detector)
            date = str(row["date"] or "").strip()
            if date:
                entry["dates"].add(date)
            for ply in _history_plies(row["plies"]):
                phase = phase_by_ply.get((game_id, str(row["color"]), ply))
                if phase in _HISTORY_PHASE_ORDER:
                    entry["phases"][phase] = entry["phases"].get(phase, 0) + 1
        patterns: dict[str, dict[str, Any]] = {}
        for pattern_id in sorted(grouped):
            entry = grouped[pattern_id]
            games_count = len(entry["games"])
            patterns[pattern_id] = {
                "pattern_id": pattern_id,
                "prior_games": games_count,
                "min_n_met": games_count >= HISTORY_MIN_PRIOR_GAMES,
                "dominant_phase": _history_dominant_phase(entry["phases"]),
                "last_seen_date": max(entry["dates"]) if entry["dates"] else None,
                "detector_versions": sorted(entry["detectors"]),
            }
    return {
        "scope": "single_user_local_history",
        "available": len(prior_games) > 0,
        "prior_games": len(prior_games),
        "excluded_ambiguous_games": len(ambiguous),
        "current_game_id": current,
        "detector_version": detector,
        "same_detector_only": detector is not None,
        "patterns": patterns,
    }


def narrative_identity_hash(identity: Mapping[str, Any]) -> str:
    """Canonical fingerprint of the N1 narrative cache identity fields."""
    fields = {name: identity.get(name) for name in NARRATIVE_IDENTITY_COLUMNS}
    blob = json.dumps(fields, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


def narrative_identity_matches(entry: Mapping[str, Any], expected: Mapping[str, Any]) -> bool:
    """True only when a cached row was produced by the current contract/run.

    Legacy rows (NULL identity columns) are stale by definition. `expected` may
    omit `engine_policy` when no report file is available to derive it, but the
    stored row must still carry a non-empty value and a matching fingerprint.
    """
    stored = {name: entry.get(name) for name in NARRATIVE_IDENTITY_COLUMNS}
    if any(value is None or value == "" for value in stored.values()):
        return False
    for name in NARRATIVE_IDENTITY_COLUMNS:
        if name in expected and expected[name] is not None:
            if stored[name] != expected[name]:
                return False
    return entry.get("cache_identity") == narrative_identity_hash(stored)


def get_narrative(db_path: str, game_id: str, color: str) -> dict[str, Any] | None:
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT game_id, color, report, provider, model, chars, ts, "
            + ", ".join(NARRATIVE_IDENTITY_COLUMNS)
            + ", cache_identity, cost_usd FROM narratives WHERE game_id=? AND color=?",
            (game_id, color),
        ).fetchone()
        return dict(row) if row else None


def put_narrative(
    db_path: str,
    game_id: str,
    color: str,
    report: str,
    provider: str | None,
    model: str | None = None,
    *,
    identity: Mapping[str, Any] | None = None,
    cost_usd: float | None = None,
) -> dict[str, Any]:
    complete = bool(identity) and all(
        (identity or {}).get(name) not in (None, "") for name in NARRATIVE_IDENTITY_COLUMNS
    )
    fields: dict[str, Any] = {name: None for name in NARRATIVE_IDENTITY_COLUMNS}
    if complete and identity is not None:
        fields = {name: identity.get(name) for name in NARRATIVE_IDENTITY_COLUMNS}
        try:
            fields["depth"] = int(fields["depth"])
        except (TypeError, ValueError):
            fields["depth"] = None
            complete = False
    cache_identity = narrative_identity_hash(fields) if complete else None
    entry: dict[str, Any] = {
        "game_id": game_id,
        "color": color,
        "report": report,
        "provider": provider,
        "model": model,
        "chars": len(report),
        "ts": int(time.time() * 1000),
        **fields,
        "cache_identity": cache_identity,
        "cost_usd": (
            round(float(cost_usd), 6)
            if isinstance(cost_usd, (int, float)) and not isinstance(cost_usd, bool)
            else None
        ),
    }
    columns = (
        "game_id",
        "color",
        "report",
        "provider",
        "model",
        "chars",
        "ts",
        *NARRATIVE_IDENTITY_COLUMNS,
        "cache_identity",
        "cost_usd",
    )
    updates = ", ".join(f"{column}=excluded.{column}" for column in columns[3:])
    placeholders = ",".join("?" for _ in columns)
    with _connect(db_path) as conn:
        conn.execute(
            f"""INSERT INTO narratives ({", ".join(columns)})
                VALUES ({placeholders})
                ON CONFLICT(game_id, color) DO UPDATE SET {updates}""",
            tuple(entry[column] for column in columns),
        )
    return entry


def game_detail(db_path: str, game_id: str, color: str) -> dict[str, Any] | None:
    """Everything the DB knows about one perspective, for extension/coaching use."""
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM games WHERE game_id=? AND color=?", (game_id, color)
        ).fetchone()
        if not row:
            return None
        result: dict[str, Any] = {"game": dict(row)}
        for key, table, order in (
            ("flags", "flags", "ply"),
            ("phases", "phases", "phase"),
            ("patterns", "patterns", "conf DESC"),
        ):
            result[key] = [
                dict(item)
                for item in conn.execute(
                    f"SELECT * FROM {table} WHERE game_id=? AND color=? ORDER BY {order}",
                    (game_id, color),
                ).fetchall()
            ]
    narrative = get_narrative(db_path, game_id, color)
    if narrative:
        result["narrative"] = narrative
    return result


def phase_summary(
    db_path: str, speed: str | None = None, policy: str | None = None
) -> list[dict[str, Any]]:
    """Fázový profil přímo z DB (bez otevírání report JSON)."""
    clauses, args = [], []
    if speed:
        clauses.append("g.speed=?")
        args.append(speed)
    if policy:
        clauses.append("g.engine_policy=?")
        args.append(policy)
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    with _connect(db_path) as conn:
        return [
            dict(item)
            for item in conn.execute(
                "SELECT p.phase, COUNT(*) AS games, SUM(p.move_count) AS moves, "
                "SUM(p.flagged) AS flags, ROUND(AVG(p.acpl), 1) AS mean_acpl, "
                "ROUND(AVG(p.acpl_clean), 1) AS mean_acpl_clean "
                "FROM phases p JOIN games g ON g.game_id=p.game_id AND g.color=p.color"
                + where
                + " GROUP BY p.phase ORDER BY p.phase",
                tuple(args),
            ).fetchall()
        ]


def opening_summary(
    db_path: str, speed: str | None = None, policy: str | None = None, limit: int = 80
) -> list[dict[str, Any]]:
    """Persistent ECO statistics: one row per (opening, analysed colour).

    Mate-affected blocks are excluded from median ACPL but kept in the result
    tally; `result` + `color` give the perspective outcome without inventing
    player identity (the DB stores the analysed side, not the human user).
    """
    clauses, args = ["eco IS NOT NULL", "opening IS NOT NULL"], []
    if speed:
        clauses.append("speed=?")
        args.append(speed)
    if policy:
        clauses.append("engine_policy=?")
        args.append(policy)
    grouped: dict[tuple[str, str, str], dict[str, Any]] = {}
    with _connect(db_path) as conn:
        for row in conn.execute(
            "SELECT eco, opening, color, result, acpl, mate_flags FROM games WHERE "
            + " AND ".join(clauses),
            tuple(args),
        ):
            eco = str(row["eco"]).upper()
            name = re.sub(r"^[A-Z]\d{2}\s*", "", str(row["opening"])).strip() or eco
            key = (eco, name, str(row["color"]))
            entry = grouped.setdefault(
                key,
                {
                    "eco": eco,
                    "name": name,
                    "color": key[2],
                    "games": 0,
                    "win": 0,
                    "loss": 0,
                    "draw": 0,
                    "unknown": 0,
                    "acpl": [],
                },
            )
            entry["games"] += 1
            result, color = str(row["result"] or ""), key[2]
            if result in ("1/2-1/2", "½-½", "1-1"):
                entry["draw"] += 1
            elif (color == "white" and result == "1-0") or (color == "black" and result == "0-1"):
                entry["win"] += 1
            elif result:
                entry["loss"] += 1
            else:
                entry["unknown"] += 1
            if not row["mate_flags"] and isinstance(row["acpl"], (int, float)):
                entry["acpl"].append(float(row["acpl"]))
    out = []
    for entry in grouped.values():
        values = entry.pop("acpl")
        entry["median_acpl"] = round(statistics.median(values), 1) if values else None
        out.append(entry)
    out.sort(key=lambda item: (-item["games"], item["eco"], item["color"]))
    return out[: max(1, min(limit, 200))]


def rebuild(reports_dir: str, db_path: str | None = None) -> dict[str, int]:
    """Idempotently upsert every single-game report into the projection.

    Older detailed-only JSONs and non-game reports are skipped; nothing is
    deleted. Newest report file wins (file names carry a timestamp).
    """
    db_path = db_path or default_db_path(reports_dir)
    counts = {"games": 0, "flags": 0, "patterns": 0, "files": 0, "skipped": 0}
    for path in sorted(glob(os.path.join(reports_dir, "single_game_*.json"))):
        try:
            with open(path, encoding="utf-8") as fh:
                doc = json.load(fh)
        except (OSError, json.JSONDecodeError):
            counts["skipped"] += 1
            continue
        if not isinstance(doc, dict) or (
            "compact" not in doc
            and not any(isinstance(doc.get(color), dict) for color in ("white", "black"))
        ):
            counts["skipped"] += 1
            continue
        added = ingest_report(db_path, path)
        if not added["games"]:
            counts["skipped"] += 1
            continue
        counts["files"] += 1
        for key in ("games", "flags", "patterns"):
            counts[key] += added[key]
    return counts


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Lichess coach analytics DB (D52/D53)")
    default_reports = os.path.join(ROOT, "data", "reports")
    parser.add_argument("--reports", default=default_reports)
    parser.add_argument("--db", default="", help="DB path (default: data/analytics.db)")
    parser.add_argument(
        "--rebuild", action="store_true", help="upsert all data/reports/single_game_*.json"
    )
    args = parser.parse_args(argv)
    db_path = args.db or default_db_path(args.reports)
    payload: dict[str, Any] = rebuild(args.reports, db_path) if args.rebuild else summary(db_path)
    print(json.dumps(payload, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
