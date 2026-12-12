"""Bridge-side analytics store for the Lichess coaching add-on.

D52/D53: this is a *derived projection* of existing report JSON files. It never
changes compact/detailed/game_full schemas and is rebuildable from
`data/reports/`. Only already-detected pattern IDs are recorded; no new
pattern detector and no fabricated statistics.
"""

from __future__ import annotations

import json
import os
import sqlite3
import time
from typing import Any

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
    PRIMARY KEY (game_id, color, pattern_id)
);
CREATE INDEX IF NOT EXISTS idx_games_speed ON games(speed);
CREATE INDEX IF NOT EXISTS idx_patterns_id ON patterns(pattern_id);
CREATE TABLE IF NOT EXISTS narratives (
    game_id TEXT NOT NULL,
    color TEXT NOT NULL,
    report TEXT NOT NULL,
    provider TEXT,
    model TEXT,
    chars INTEGER NOT NULL,
    ts INTEGER NOT NULL,
    PRIMARY KEY (game_id, color)
);
"""


def _connect(db_path: str) -> sqlite3.Connection:
    parent = os.path.dirname(os.path.abspath(db_path))
    os.makedirs(parent, exist_ok=True)
    conn = sqlite3.connect(db_path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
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
    """Upsert one report file. Returns inserted/updated counts."""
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
            game_id = str(game.get("id") or "")
            if not game_id:
                continue
            conn.execute(
                """INSERT INTO games
                   (game_id, color, file, result, opening, eco, tc, speed, date,
                    acpl, accuracy, warning, engine_policy, detector, depth,
                    mate_flags, ts)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(game_id, color) DO UPDATE SET
                     file=excluded.file, result=excluded.result,
                     opening=excluded.opening, eco=excluded.eco,
                     tc=excluded.tc, speed=excluded.speed, date=excluded.date,
                     acpl=excluded.acpl, accuracy=excluded.accuracy,
                     warning=excluded.warning, engine_policy=excluded.engine_policy,
                     detector=excluded.detector, depth=excluded.depth,
                     mate_flags=excluded.mate_flags, ts=excluded.ts""",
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
                        for flag in (compact.get("flags") or [])
                        if float(flag.get("cp") or 0) >= 9000
                        or flag.get("mate_after")
                        or flag.get("mate_in")
                        or flag.get("mate_via")
                    ),
                    ts,
                ),
            )
            counts["games"] += 1
            for flag in compact.get("flags") or []:
                patterns = flag.get("patterns") or []
                conn.execute(
                    """INSERT INTO flags
                       (game_id, color, ply, class, cp_loss, game_impact, pattern_id, why)
                       VALUES (?,?,?,?,?,?,?,?)
                       ON CONFLICT(game_id, color, ply) DO UPDATE SET
                         class=excluded.class, cp_loss=excluded.cp_loss,
                         game_impact=excluded.game_impact,
                         pattern_id=excluded.pattern_id, why=excluded.why""",
                    (
                        game_id,
                        color,
                        flag.get("ply"),
                        flag.get("class"),
                        flag.get("cp"),
                        flag.get("game_impact"),
                        patterns[0] if patterns else None,
                        flag.get("why"),
                    ),
                )
                counts["flags"] += 1
            for pattern in compact.get("patterns") or []:
                conn.execute(
                    """INSERT INTO patterns
                       (game_id, color, pattern_id, name, conf, sev, detector)
                       VALUES (?,?,?,?,?,?,?)
                       ON CONFLICT(game_id, color, pattern_id) DO UPDATE SET
                         name=excluded.name, conf=excluded.conf,
                         sev=excluded.sev, detector=excluded.detector""",
                    (
                        game_id,
                        color,
                        pattern.get("id"),
                        pattern.get("nm"),
                        pattern.get("conf"),
                        pattern.get("sev"),
                        patterns_meta.get("detector_version"),
                    ),
                )
                counts["patterns"] += 1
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
                "SELECT pattern_id, name, COUNT(DISTINCT game_id) AS games, "
                "GROUP_CONCAT(DISTINCT detector) AS detectors "
                "FROM patterns GROUP BY pattern_id, name "
                "ORDER BY games DESC, pattern_id LIMIT ?",
                (max(1, min(limit, 100)),),
            ).fetchall()
        ]


def recent_games(db_path: str, limit: int = 20) -> list[dict[str, Any]]:
    with _connect(db_path) as conn:
        return [
            dict(item)
            for item in conn.execute(
                "SELECT game_id, color, result, speed, eco, acpl, date, engine_policy, ts "
                "FROM games ORDER BY ts DESC LIMIT ?",
                (max(1, min(limit, 100)),),
            ).fetchall()
        ]


def get_narrative(db_path: str, game_id: str, color: str) -> dict[str, Any] | None:
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT game_id, color, report, provider, model, chars, ts "
            "FROM narratives WHERE game_id=? AND color=?",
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
) -> dict[str, Any]:
    entry = {
        "game_id": game_id,
        "color": color,
        "report": report,
        "provider": provider,
        "model": model,
        "chars": len(report),
        "ts": int(time.time() * 1000),
    }
    with _connect(db_path) as conn:
        conn.execute(
            """INSERT INTO narratives (game_id, color, report, provider, model, chars, ts)
               VALUES (?,?,?,?,?,?,?)
               ON CONFLICT(game_id, color) DO UPDATE SET
                 report=excluded.report, provider=excluded.provider,
                 model=excluded.model, chars=excluded.chars, ts=excluded.ts""",
            (
                game_id,
                color,
                report,
                provider,
                model,
                entry["chars"],
                entry["ts"],
            ),
        )
    return entry
