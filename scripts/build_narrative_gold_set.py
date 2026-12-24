"""Build a deterministic, privacy-safe candidate set for narrative evaluation (I2).

Selects linked compact 2.9 + detailed 1.2 report / game_cache pairs at one
engine depth, balances the sample across colour, outcome, phases, decisive
moments, PV availability and clean games, keeps all perspectives of one game
in one split, and attaches the reference narrative fact vector plus an empty
human-review template. No usernames, report text, PGNs, tokens or secrets are
written.

Usage:
    python -X utf8 scripts/build_narrative_gold_set.py --out data/narrative_gold_candidates.json
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import os
import re
import sys
from collections import Counter
from typing import Any

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

from lichess_analyzer_mcp.services.narrative_v2 import (  # noqa: E402
    _DECISIVE_IMPACTS,
    player_outcome,
)
from lichess_analyzer_mcp.services.narrative_vector import (  # noqa: E402
    build_narrative_vector_from_report,
    build_positive_profile,
)

DEFAULT_SEED = "narrative-gold-v1"
DEFAULT_SIZE = 16
DEFAULT_DEPTH = 14
MIN_PLAYER_MOVES = 10
_REPORT_SOURCES = frozenset({"deterministic", "deterministic_fallback"})
_TERMINATION_RE = re.compile(r'^\[Termination\s+"([^"]*)"\]')

# feature -> value -> target share in the selected candidate set
_FEATURE_TARGETS: dict[str, dict[Any, float]] = {
    "color": {"white": 0.5, "black": 0.5},
    "outcome": {"win": 0.5, "loss": 0.375, "draw": 0.125},
    "has_endgame": {True: 0.5, False: 0.5},
    "decisive": {True: 0.5, False: 0.5},
    "has_pv": {True: 0.75, False: 0.25},
    "has_pv_played": {True: 0.5, False: 0.5},
    "clean": {True: 0.125, False: 0.875},
    "best_diff": {True: 0.75, False: 0.25},
}
_FEATURE_WEIGHTS = {
    "color": 2.0,
    "outcome": 3.0,
    "has_endgame": 1.5,
    "decisive": 1.5,
    "has_pv": 1.0,
    "has_pv_played": 1.0,
    "clean": 1.5,
    "best_diff": 1.0,
}
_HUMAN_REVIEW_TEMPLATE: dict[str, Any] = {
    "status": "pending",
    "reviewer_notes": "",
    "factual_accuracy": None,
    "move_pv_attribution": None,
    "causality": None,
    "coaching_value": None,
    "readability": None,
    "critical_error": None,
    "adjudicated_at": None,
}


def _load_json(path: str) -> dict[str, Any] | None:
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def _report_blocks(doc: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    compact = doc.get("compact") if isinstance(doc.get("compact"), dict) else {}
    detailed = doc.get("detailed") if isinstance(doc.get("detailed"), dict) else {}
    return compact, detailed


def _features(detailed: dict[str, Any]) -> dict[str, Any]:
    analysis = detailed.get("analysis") if isinstance(detailed.get("analysis"), dict) else {}
    flagged = detailed.get("flagged_moves")
    flags: list[dict[str, Any]] = (
        [move for move in flagged if isinstance(move, dict)] if isinstance(flagged, list) else []
    )
    phase_stats = (
        analysis.get("phase_stats") if isinstance(analysis.get("phase_stats"), dict) else {}
    )
    phases = sorted(
        str(key)
        for key, value in phase_stats.items()
        if isinstance(value, dict) and (value.get("move_count") or 0) > 0
    )
    classes = Counter(
        str(move.get("classification")) for move in flags if move.get("classification")
    )
    impacts = {str(move.get("game_impact")) for move in flags if move.get("game_impact")}
    game = detailed.get("game") if isinstance(detailed.get("game"), dict) else {}
    color = str(detailed.get("color") or "")
    outcome = player_outcome(game.get("result", "?"), color)
    report_meta = (
        detailed.get("report_meta") if isinstance(detailed.get("report_meta"), dict) else {}
    )
    return {
        "color": color,
        "outcome": outcome,
        "phases": phases,
        "has_endgame": "endgame" in phases,
        "flags": len(flags),
        "blunders": int(classes.get("blunder", 0)),
        "mistakes": int(classes.get("mistake", 0)),
        "inaccuracies": int(classes.get("inaccuracy", 0)),
        "clean": len(flags) == 0,
        "decisive": bool(impacts & _DECISIVE_IMPACTS),
        "mate_missed": any(bool(move.get("mate_missed")) for move in flags),
        "has_pv": any(bool(move.get("engine_lines")) for move in flags),
        "has_pv_played": any(bool(move.get("pv_played")) for move in flags),
        "pv_unavailable": sum(1 for move in flags if move.get("pv_played_unavailable") is not None),
        "best_diff": any(
            move.get("best_move_san") and move.get("best_move_san") != move.get("san")
            for move in flags
        ),
        "pattern_statuses": dict(
            Counter(str(move.get("pattern_status")) for move in flags if move.get("pattern_status"))
        ),
        "report_source": report_meta.get("source"),
    }


def _eligible_candidate(doc: dict[str, Any], depth: int) -> dict[str, Any] | None:
    compact, detailed = _report_blocks(doc)
    if compact.get("v") not in ("2.9", "3.0") or detailed.get("schema_version") != "1.2":
        return None
    game = detailed.get("game") if isinstance(detailed.get("game"), dict) else {}
    compact_game = compact.get("game") if isinstance(compact.get("game"), dict) else {}
    game_id = str(game.get("id") or compact_game.get("id") or detailed.get("game_id") or "")
    color = str(detailed.get("color") or compact_game.get("color") or "")
    report_depth = compact_game.get("depth")
    if report_depth is None:
        report_depth = detailed.get("depth")
    if not game_id or color not in ("white", "black") or report_depth != depth:
        return None
    analysis = detailed.get("analysis") if isinstance(detailed.get("analysis"), dict) else {}
    if detailed.get("partial") is True:
        return None
    if detailed.get("unanalyzed_plies"):
        return None
    pipeline = detailed.get("pipeline") if isinstance(detailed.get("pipeline"), dict) else {}
    if pipeline.get("analysis") != "complete":
        return None
    if int(analysis.get("evaluation_errors") or 0) != 0:
        return None
    if not analysis.get("run_id"):
        return None
    player_moves = analysis.get("player_moves_total")
    game_plies = analysis.get("game_plies_total")
    if not isinstance(player_moves, int) or player_moves < MIN_PLAYER_MOVES:
        return None
    if not isinstance(game_plies, int) or game_plies < 2 * MIN_PLAYER_MOVES:
        return None
    features = _features(detailed)
    if features["outcome"] == "unknown":
        return None
    if features["report_source"] not in _REPORT_SOURCES:
        return None
    return {
        "game_id": game_id,
        "color": color,
        "depth": depth,
        "features": features,
        "run_id": str(analysis.get("run_id")),
        "opening": str(game.get("opening") or ""),
        "player_moves_total": player_moves,
        "game_plies_total": game_plies,
        "engine_policy": (
            (compact.get("summary") or {}).get("src")
            if isinstance(compact.get("summary"), dict)
            else None
        ),
    }


def _pgn_termination(pgn_dir: str, game_id: str) -> str:
    """Read only the PGN Termination header; never expose player names."""
    if not pgn_dir or not os.path.isdir(pgn_dir):
        return ""
    names = sorted(
        name
        for name in os.listdir(pgn_dir)
        if name.endswith(".pgn") and (name == f"{game_id}.pgn" or name.startswith(f"{game_id}."))
    )
    for name in names:
        path = os.path.join(pgn_dir, name)
        try:
            with open(path, encoding="utf-8", errors="replace") as handle:
                for line in handle:
                    stripped = line.strip()
                    if not stripped.startswith("["):
                        break
                    match = _TERMINATION_RE.match(stripped)
                    if match:
                        return match.group(1).strip()
        except OSError:
            continue
    return ""


def _cache_path(cache_dir: str, game_id: str, color: str, depth: int) -> str | None:
    if not os.path.isdir(cache_dir):
        return None
    prefix = f"{game_id}_{color}_d{depth}"
    hits = []
    for name in sorted(os.listdir(cache_dir)):
        if not name.endswith(".json") or not name.startswith(prefix):
            continue
        suffix = name[len(prefix) :]
        if suffix and suffix[0].isdigit():
            continue
        hits.append(os.path.join(cache_dir, name))
    for path in hits:
        data = _load_json(path)
        if data and isinstance(data.get("moves"), list) and data["moves"]:
            return path
    return None


def _selection_score(candidate: dict[str, Any], counts: dict[str, Counter], n: int) -> float:
    score = 0.0
    for feature, targets in _FEATURE_TARGETS.items():
        value = candidate["features"].get(feature)
        projected = counts[feature].copy()
        projected[value] += 1
        weight = _FEATURE_WEIGHTS[feature]
        for target_value, share in targets.items():
            score += weight * (projected.get(target_value, 0) - share * n) ** 2
    return score


def _select_candidates(
    candidates: list[dict[str, Any]], size: int, seed: str
) -> list[dict[str, Any]]:
    selected: list[dict[str, Any]] = []
    used_games: set[str] = set()
    counts = {feature: Counter() for feature in _FEATURE_TARGETS}
    while len(selected) < size:
        remaining = [item for item in candidates if item["game_id"] not in used_games]
        if not remaining:
            break
        n = len(selected) + 1
        best = min(
            remaining,
            key=lambda item: (
                _selection_score(item, counts, n),
                hashlib.sha256(
                    f"{seed}:{item['game_id']}:{item['color']}".encode("utf-8")
                ).hexdigest(),
            ),
        )
        selected.append(best)
        used_games.add(str(best["game_id"]))
        for feature in _FEATURE_TARGETS:
            counts[feature][best["features"].get(feature)] += 1
    return selected


def _split_score(test: list[dict[str, Any]], all_selected: list[dict[str, Any]]) -> float:
    total = len(all_selected)
    share = len(test) / total if total else 0.0
    total_counts = {
        feature: Counter(item["features"].get(feature) for item in all_selected)
        for feature in _FEATURE_TARGETS
    }
    test_counts = {
        feature: Counter(item["features"].get(feature) for item in test)
        for feature in _FEATURE_TARGETS
    }
    score = 0.0
    for feature in _FEATURE_TARGETS:
        for value in _FEATURE_TARGETS[feature]:
            score += (
                test_counts[feature].get(value, 0) - total_counts[feature].get(value, 0) * share
            ) ** 2
    return score


def _assign_splits(selected: list[dict[str, Any]], seed: str) -> dict[str, str]:
    ordered = sorted(
        selected,
        key=lambda item: hashlib.sha256(
            f"{seed}:split:{item['game_id']}:{item['color']}".encode("utf-8")
        ).hexdigest(),
    )
    n = len(ordered)
    if n <= 1:
        return {f"{item['game_id']}:{item['color']}": "dev" for item in ordered}
    test_count = max(1, round(n / 3))
    test_count = min(test_count, n - 1)
    best_indices: tuple[int, ...] | None = None
    best_score: float | None = None
    for combo in itertools.combinations(range(n), test_count):
        test = [ordered[index] for index in combo]
        score = _split_score(test, ordered)
        if best_score is None or score < best_score:
            best_score = score
            best_indices = combo
    test_keys = {
        f"{ordered[index]['game_id']}:{ordered[index]['color']}" for index in (best_indices or ())
    }
    return {
        f"{item['game_id']}:{item['color']}": (
            "test" if f"{item['game_id']}:{item['color']}" in test_keys else "dev"
        )
        for item in ordered
    }


def build_gold_set(
    reports_dir: str,
    cache_dir: str,
    *,
    pgn_dir: str | None = None,
    size: int = DEFAULT_SIZE,
    depth: int = DEFAULT_DEPTH,
    seed: str = DEFAULT_SEED,
) -> dict[str, Any]:
    """Scan local data and return a deterministic candidate gold-set manifest."""
    if pgn_dir is None:
        pgn_dir = os.path.join(os.path.dirname(os.path.abspath(cache_dir)), "pgn_cache")
    by_key: dict[tuple[str, str], tuple[str, dict[str, Any], dict[str, Any]]] = {}
    eligible_count = 0
    excluded_premature = 0
    if os.path.isdir(reports_dir):
        for dirpath, _dirnames, filenames in os.walk(reports_dir):
            for filename in sorted(filenames):
                if not filename.endswith(".json"):
                    continue
                path = os.path.join(dirpath, filename)
                doc = _load_json(path)
                if not doc:
                    continue
                candidate = _eligible_candidate(doc, depth)
                if candidate is None:
                    continue
                termination = _pgn_termination(pgn_dir, str(candidate["game_id"]))
                if termination != "Normal":
                    excluded_premature += 1
                    continue
                candidate["termination"] = termination
                cache_path = _cache_path(cache_dir, candidate["game_id"], candidate["color"], depth)
                if not cache_path:
                    continue
                eligible_count += 1
                key = (candidate["game_id"], candidate["color"])
                previous = by_key.get(key)
                # Deterministic preference: newest report filename, then cache path.
                record = (filename, candidate, doc)
                if previous is None or record[0] > previous[0]:
                    by_key[key] = record

    candidates: list[dict[str, Any]] = []
    for filename, candidate, doc in by_key.values():
        cache_path = _cache_path(cache_dir, candidate["game_id"], candidate["color"], depth)
        cache_doc = _load_json(cache_path) if cache_path else None
        positive_profile = build_positive_profile(
            (cache_doc or {}).get("moves", []) if isinstance(cache_doc, dict) else []
        )
        candidate = {
            **candidate,
            "report_file": filename,
            "cache_file": os.path.basename(cache_path) if cache_path else "",
            "reference_vector": build_narrative_vector_from_report(
                doc, include_pv=True, positive_profile=positive_profile
            ),
        }
        candidates.append(candidate)
    candidates.sort(key=lambda item: (item["game_id"], item["color"]))
    selected = _select_candidates(candidates, size, seed)
    splits = _assign_splits(selected, seed)
    for item in selected:
        item["split"] = splits[f"{item['game_id']}:{item['color']}"]
        item["human_review"] = dict(_HUMAN_REVIEW_TEMPLATE)
    selected.sort(key=lambda item: (item["split"], item["color"], item["game_id"]))

    def _summary(items: list[dict[str, Any]]) -> dict[str, Any]:
        return {
            "count": len(items),
            "colors": dict(Counter(item["features"]["color"] for item in items)),
            "outcomes": dict(Counter(item["features"]["outcome"] for item in items)),
            "with_endgame": sum(1 for item in items if item["features"]["has_endgame"]),
            "decisive": sum(1 for item in items if item["features"]["decisive"]),
            "pv": sum(1 for item in items if item["features"]["has_pv"]),
            "pv_played": sum(1 for item in items if item["features"]["has_pv_played"]),
            "clean": sum(1 for item in items if item["features"]["clean"]),
            "best_diff": sum(1 for item in items if item["features"]["best_diff"]),
        }

    return {
        "schema": "narrative_gold_set_candidates",
        "version": "0.1",
        "privacy": (
            "no usernames, report text, PGNs, tokens or secrets; "
            "only public game ids, metadata and deterministic facts"
        ),
        "selection": {
            "seed": seed,
            "requested_size": size,
            "selected_size": len(selected),
            "depth": depth,
            "eligible_report_cache_pairs": eligible_count,
            "excluded_premature_termination": excluded_premature,
            "unique_game_color_keys": len(candidates),
            "feature_targets": _FEATURE_TARGETS,
            "rules": (
                "compact 2.9/3.0 + detailed 1.2; complete analysis; no unanalyzed plies; "
                "zero evaluation_errors; deterministic report source; normal PGN termination; "
                f"at least {MIN_PLAYER_MOVES} player moves and {2 * MIN_PLAYER_MOVES} plies; "
                "linked game_cache; one perspective per game id; stable hash seed"
            ),
        },
        "summary": {
            "all": _summary(selected),
            "dev": _summary([item for item in selected if item["split"] == "dev"]),
            "test": _summary([item for item in selected if item["split"] == "test"]),
        },
        "candidates": selected,
    }


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__ or "")
    parser.add_argument("--reports", default=os.path.join(ROOT, "data", "reports"))
    parser.add_argument("--cache", default=os.path.join(ROOT, "data", "game_cache"))
    parser.add_argument("--pgn", default="")
    parser.add_argument(
        "--out", default=os.path.join(ROOT, "data", "narrative_gold_candidates.json")
    )
    parser.add_argument("--size", type=int, default=DEFAULT_SIZE)
    parser.add_argument("--depth", type=int, default=DEFAULT_DEPTH)
    parser.add_argument("--seed", default=DEFAULT_SEED)
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    manifest = build_gold_set(
        args.reports,
        args.cache,
        pgn_dir=args.pgn or None,
        size=args.size,
        depth=args.depth,
        seed=args.seed,
    )
    text = json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as handle:
            handle.write(text)
    else:
        print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
