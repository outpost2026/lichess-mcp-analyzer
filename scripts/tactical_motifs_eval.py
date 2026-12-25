"""D65 orientational evaluation of the Tier-A tactical motif predicates.

Reads the curated gold fixture and the local game cache; calls no engine and
makes no network requests. Outputs JSON metrics and a deterministic audit
sample with ASCII boards under ``data/`` (gitignored):

    $env:PYTHONIOENCODING='utf-8'; .\\.venv\\Scripts\\python.exe -X utf8 scripts\\tactical_motifs_eval.py
"""

from __future__ import annotations

import argparse
import json
import math
import random
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import chess

from lichess_analyzer_mcp.services import tactical_motifs as tm

ROOT = Path(__file__).resolve().parent.parent
CACHE_NAME = re.compile(
    r"^(?P<game>[A-Za-z0-9]+)_(?P<color>white|black)_d(?P<depth>\d+)n(?P<nodes>\d+)\.json$"
)
FLAGGED = frozenset({"inaccuracy", "mistake", "blunder"})
MOTIFS = (
    "fork",
    "pin",
    "skewer",
    "discovered_attack",
    "discovered_check",
    "double_check",
    "hanging_piece",
    "back_rank_mate",
)
DEFAULT_GOLD = ROOT / "tests" / "fixtures" / "tactical_motifs_gold.json"
DEFAULT_CACHE = ROOT / "data" / "game_cache"
DEFAULT_OUT = ROOT / "data" / "tactical_motifs_eval_2026-12-25.json"
DEFAULT_AUDIT = ROOT / "data" / "tactical_motifs_audit_2026-12-25.txt"


def wilson(k: int, n: int, z: float = 1.96) -> list[float] | None:
    if n <= 0:
        return None
    p = k / n
    denom = 1.0 + z * z / n
    centre = (p + z * z / (2.0 * n)) / denom
    margin = z * math.sqrt(p * (1.0 - p) / n + z * z / (4.0 * n * n)) / denom
    return [round(max(0.0, centre - margin), 4), round(min(1.0, centre + margin), 4)]


def ratio(k: int, n: int) -> float | None:
    return round(k / n, 4) if n > 0 else None


def evaluate_gold(gold_path: Path) -> dict[str, Any]:
    data = json.loads(gold_path.read_text(encoding="utf-8"))
    per_motif: dict[str, dict[str, Any]] = {}
    for motif in MOTIFS:
        entries = [entry for entry in data["entries"] if entry["motif"] == motif]
        tp = fp = fn = tn = 0
        fp_ids: list[str] = []
        fn_ids: list[str] = []
        for entry in entries:
            board = chess.Board(entry["fen"])
            move = chess.Move.from_uci(entry["move"])
            claimed = any(hit["motif"] == motif for hit in tm.motifs_after_move(board, move))
            positive = entry["label"] == "positive"
            if positive and claimed:
                tp += 1
            elif positive and not claimed:
                fn += 1
                fn_ids.append(entry["id"])
            elif not positive and claimed:
                fp += 1
                fp_ids.append(entry["id"])
            else:
                tn += 1
        precision_n = tp + fp
        recall_n = tp + fn
        neg_n = fp + tn
        per_motif[motif] = {
            "positives": tp + fn,
            "negatives": fp + tn,
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "tn": tn,
            "precision": ratio(tp, precision_n),
            "precision_wilson_95": wilson(tp, precision_n),
            "recall": ratio(tp, recall_n),
            "recall_wilson_95": wilson(tp, recall_n),
            "false_positive_rate": ratio(fp, neg_n),
            "fp_ids": fp_ids,
            "fn_ids": fn_ids,
        }
    totals = {
        key: sum(block[key] for block in per_motif.values()) for key in ("tp", "fp", "fn", "tn")
    }
    total_precision_n = totals["tp"] + totals["fp"]
    total_recall_n = totals["tp"] + totals["fn"]
    total_neg_n = totals["fp"] + totals["tn"]
    overall = {
        **totals,
        "precision": ratio(totals["tp"], total_precision_n),
        "precision_wilson_95": wilson(totals["tp"], total_precision_n),
        "recall": ratio(totals["tp"], total_recall_n),
        "recall_wilson_95": wilson(totals["tp"], total_recall_n),
        "false_positive_rate": ratio(totals["fp"], total_neg_n),
        "entries": len(data["entries"]),
    }
    return {
        "fixture": str(gold_path.relative_to(ROOT)).replace("\\", "/"),
        "authorship": data.get("authorship", ""),
        "note": (
            "Orientational only: agent-curated, non-blind fixture, below the proposed "
            ">=30 positives per motif gate. Gold negatives are hand-picked near misses, "
            "not a random sample of real positions."
        ),
        "overall": overall,
        "per_motif": per_motif,
    }


def dedup_cache(
    cache_dir: Path,
) -> tuple[list[Path], dict[tuple[str, str], tuple[tuple[int, int], Path]]]:
    files = sorted(cache_dir.glob("*.json"))
    best: dict[tuple[str, str], tuple[tuple[int, int], Path]] = {}
    for path in files:
        match = CACHE_NAME.match(path.name)
        if not match:
            continue
        key = (match.group("game"), match.group("color"))
        rank = (int(match.group("depth")), int(match.group("nodes")))
        if key not in best or rank > best[key][0]:
            best[key] = (rank, path)
    return files, best


def best_move_board(fen: str, uci: str) -> tuple[chess.Board, chess.Move] | None:
    try:
        board = chess.Board(fen)
    except ValueError:
        return None
    if not board.is_valid() or not uci:
        return None
    try:
        move = chess.Move.from_uci(uci)
    except ValueError:
        return None
    if not board.is_legal(move):
        return None
    return board, move


def _record(
    group: str,
    motif: str,
    role: str,
    hit: dict[str, Any],
    game: str,
    color: str,
    move: dict[str, Any],
    move_uci: str,
    move_san: str,
) -> dict[str, Any]:
    return {
        "group": group,
        "motif": motif,
        "role": role,
        "rule_id": hit["rule_id"],
        "basis": hit["basis"],
        "game": game,
        "color": color,
        "ply": move.get("ply"),
        "classification": move.get("classification"),
        "move_uci": move_uci,
        "move_san": move_san,
        "fen": move.get("fen"),
        "witness": hit["witness"],
    }


def evaluate_cache(
    cache_dir: Path, rng: random.Random
) -> tuple[dict[str, Any], dict[str, list[dict[str, Any]]]]:
    files, chosen = dedup_cache(cache_dir)
    classes: Counter[str] = Counter()
    analyzed_moves = 0
    skipped_unanalyzed = 0
    file_errors = 0
    unavailable: dict[str, Counter[str]] = {"missed": Counter(), "allowed": Counter()}
    claims_by_role: dict[str, Counter[str]] = {role: Counter() for role in tm.ROLES}
    moves_with_role: Counter[str] = Counter()
    flagged = 0
    flagged_role: dict[str, Counter[str]] = {role: Counter() for role in tm.ROLES}
    flagged_with_role: Counter[str] = Counter()
    legacy_flagged: Counter[str] = Counter()
    legacy_is_tactical_flagged = 0
    legacy_all: Counter[str] = Counter()
    best_legal = 0
    best_equals = 0
    best_differs = 0
    best_any = 0
    best_by_motif: Counter[str] = Counter()
    best_any_when_differs = 0
    played_executed_flagged_any = 0
    played_executed_all_any = 0
    records: dict[str, list[dict[str, Any]]] = {"played": [], "best": []}
    t0 = time.perf_counter()

    for (game, color), (_rank, path) in sorted(chosen.items()):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            file_errors += 1
            continue
        for move in data.get("moves") or []:
            if move.get("analyzed") is False:
                skipped_unanalyzed += 1
                continue
            analyzed_moves += 1
            classification = move.get("classification") or "none"
            classes[classification] += 1
            is_flagged = classification in FLAGGED
            if is_flagged:
                flagged += 1
                legacy = move.get("motif_type") or "none"
                legacy_flagged[legacy] += 1
                if move.get("is_tactical_motif"):
                    legacy_is_tactical_flagged += 1
            legacy_all[move.get("motif_type") or "none"] += 1

            result = tm.tactical_motifs_for_move(move)
            any_claim = False
            for role in tm.ROLES:
                hits = result[role]
                if hits:
                    moves_with_role[role] += 1
                    any_claim = True
                for hit in hits:
                    claims_by_role[role][hit["motif"]] += 1
                    if is_flagged:
                        flagged_role[role][hit["motif"]] += 1
                if is_flagged and hits:
                    flagged_with_role[role] += 1
            if is_flagged and result["executed"]:
                played_executed_flagged_any += 1
            if result["executed"]:
                played_executed_all_any += 1
            if any_claim and result["executed"]:
                for hit in result["executed"]:
                    records["played"].append(
                        _record(
                            "played_executed",
                            hit["motif"],
                            "executed",
                            hit,
                            game,
                            color,
                            move,
                            str(move.get("move_uci") or ""),
                            str(move.get("move_san") or ""),
                        )
                    )
            for key in ("missed", "allowed"):
                reason = result["unavailable"].get(key)
                if reason:
                    unavailable[key][reason] += 1

            best_uci = str(move.get("best_move_uci") or "")
            pair = best_move_board(str(move.get("fen") or ""), best_uci)
            if pair is not None:
                best_legal += 1
                if best_uci == str(move.get("move_uci") or ""):
                    best_equals += 1
                else:
                    best_differs += 1
                board, best_move = pair
                best_hits = tm.motifs_after_move(board, best_move)
                if best_hits:
                    best_any += 1
                    if best_uci != str(move.get("move_uci") or ""):
                        best_any_when_differs += 1
                for hit in best_hits:
                    best_by_motif[hit["motif"]] += 1
                    records["best"].append(
                        _record(
                            "engine_best_move",
                            hit["motif"],
                            "engine_best_move",
                            {**hit, "basis": "engine_best_move"},
                            game,
                            color,
                            move,
                            best_uci,
                            board.san(best_move),
                        )
                    )

    elapsed = time.perf_counter() - t0
    summary = {
        "cache_dir": str(cache_dir.relative_to(ROOT)).replace("\\", "/"),
        "files_total": len(files),
        "files_matched": sum(1 for path in files if CACHE_NAME.match(path.name)),
        "game_color_analyses": len(chosen),
        "file_errors": file_errors,
        "analyzed_moves": analyzed_moves,
        "skipped_analyzed_false": skipped_unanalyzed,
        "classes": dict(sorted(classes.items())),
        "flagged_total": flagged,
        "flagged_definition": sorted(FLAGGED),
        "legacy_motif_type": {
            "flagged": dict(sorted(legacy_flagged.items())),
            "flagged_is_tactical_motif": legacy_is_tactical_flagged,
            "all": dict(sorted(legacy_all.items())),
        },
        "claims": {
            "by_role_and_motif": {
                role: {motif: claims_by_role[role].get(motif, 0) for motif in MOTIFS}
                for role in tm.ROLES
            },
            "moves_with_any_role": {role: moves_with_role[role] for role in tm.ROLES},
            "moves_with_executed_any": played_executed_all_any,
            "moves_with_executed_flagged": played_executed_flagged_any,
            "flagged_by_role_and_motif": {
                role: {motif: flagged_role[role].get(motif, 0) for motif in MOTIFS}
                for role in tm.ROLES
            },
            "flagged_moves_with_role": {role: flagged_with_role[role] for role in tm.ROLES},
        },
        "unavailable": {
            "missed": dict(sorted(unavailable["missed"].items())),
            "allowed": dict(sorted(unavailable["allowed"].items())),
        },
        "engine_best_controls": {
            "note": (
                "Engine best moves are not ground-truth negatives for motifs: a best move "
                "can legitimately create a motif. These are prevalence counts (best move "
                "is the engine's first choice from the same cached position), not a "
                "labelled false-positive rate."
            ),
            "moves_with_legal_best": best_legal,
            "best_equals_played": best_equals,
            "best_differs_from_played": best_differs,
            "best_move_with_any_motif": best_any,
            "best_move_with_any_motif_when_differs": best_any_when_differs,
            "best_move_share_with_any_motif": ratio(best_any, best_legal),
            "best_move_by_motif": {motif: best_by_motif.get(motif, 0) for motif in MOTIFS},
        },
        "elapsed_seconds": round(elapsed, 2),
    }
    return summary, records


def _board_text(fen: str, move_uci: str) -> str:
    board = chess.Board(fen)
    move = chess.Move.from_uci(move_uci)
    before = str(board)
    after = ""
    if board.is_legal(move):
        board.push(move)
        after = str(board)
    parts = ["before:", before]
    if after:
        parts.extend(["after:", after])
    return "\n".join(parts)


def write_audit(
    path: Path,
    records: dict[str, list[dict[str, Any]]],
    rng: random.Random,
    per_motif: int,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    lines = [
        "D65 tactical motifs - deterministic audit sample",
        "Labels: played_executed (played move) and engine_best_move (engine best-move control).",
        "All positions are from data/game_cache; ASCII boards are before/after the selected move.",
        "",
    ]
    picked: list[dict[str, Any]] = []
    counts: dict[str, int] = {"played": 0, "best": 0}
    for group, key in (("played_executed", "played"), ("engine_best_move", "best")):
        by_motif: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for record in records[key]:
            by_motif[record["motif"]].append(record)
        lines.append(f"=== {group} ===")
        for motif in MOTIFS:
            pool = sorted(
                by_motif.get(motif, []),
                key=lambda r: (str(r["game"]), str(r["color"]), int(r["ply"] or 0), r["move_uci"]),
            )
            if not pool:
                continue
            picks = rng.sample(pool, min(per_motif, len(pool)))
            for record in picks:
                counts[key] += 1
                index = len(picked) + 1
                item = {**record, "audit_index": index}
                picked.append(item)
                lines.extend(
                    [
                        f"[{index}] {record['motif']} role={record['role']} rule={record['rule_id']} "
                        f"game={record['game']} color={record['color']} ply={record['ply']} "
                        f"class={record['classification']} move={record['move_san']} ({record['move_uci']})",
                        f"FEN: {record['fen']}",
                        "witness: "
                        + json.dumps(record["witness"], ensure_ascii=False, sort_keys=True),
                    ]
                )
                try:
                    lines.append(_board_text(str(record["fen"]), str(record["move_uci"])))
                except (ValueError, AssertionError) as exc:
                    lines.append(f"board unavailable: {exc}")
                lines.append("")
    lines.append(f"total sampled: {len(picked)} (played={counts['played']}, best={counts['best']})")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return picked, counts


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gold", type=Path, default=DEFAULT_GOLD)
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--audit-out", type=Path, default=DEFAULT_AUDIT)
    parser.add_argument("--seed", type=int, default=65)
    parser.add_argument("--per-motif", type=int, default=2)
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    gold = evaluate_gold(args.gold)
    cache, records = evaluate_cache(args.cache_dir, random.Random(args.seed))
    picked, counts = write_audit(args.audit_out, records, random.Random(args.seed), args.per_motif)
    payload = {
        "schema": "tactical_motifs_eval",
        "date": "2026-12-25",
        "decision": "D65",
        "kb_version": tm.KB_VERSION,
        "gold": gold,
        "cache": cache,
        "audit": {
            "seed": args.seed,
            "per_motif": args.per_motif,
            "file": str(args.audit_out.relative_to(ROOT)).replace("\\", "/"),
            "sampled": len(picked),
            "counts": counts,
            "note": "Manual review verdicts are recorded separately in data/tactical_motifs_audit_review_2026-12-25.md.",
        },
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print("gold overall:", json.dumps(gold["overall"], ensure_ascii=False))
    for motif, block in gold["per_motif"].items():
        print(
            f"  gold {motif}: precision={block['precision']} recall={block['recall']} "
            f"tp={block['tp']} fp={block['fp']} fn={block['fn']} tn={block['tn']} "
            f"fp_ids={block['fp_ids']} fn_ids={block['fn_ids']}"
        )
    print(
        "cache: files=%s game_colors=%s moves=%s flagged=%s elapsed=%ss"
        % (
            cache["files_total"],
            cache["game_color_analyses"],
            cache["analyzed_moves"],
            cache["flagged_total"],
            cache["elapsed_seconds"],
        )
    )
    print("cache classes:", cache["classes"])
    print(
        "cache claims by role:",
        json.dumps(cache["claims"]["by_role_and_motif"], ensure_ascii=False),
    )
    print(
        "cache moves with role:",
        json.dumps(cache["claims"]["moves_with_any_role"], ensure_ascii=False),
        "flagged moves with role:",
        json.dumps(cache["claims"]["flagged_moves_with_role"], ensure_ascii=False),
    )
    print(
        "cache best-move controls:", json.dumps(cache["engine_best_controls"], ensure_ascii=False)
    )
    print("cache unavailable:", json.dumps(cache["unavailable"], ensure_ascii=False))
    print("audit sampled:", len(picked), "counts:", counts, "->", args.audit_out)
    print("wrote:", args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
