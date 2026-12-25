"""Unified single-game coaching CLI - compact JSON 2.2 by default.

One entry point for the three real workflows:

    # one Lichess game -> compact 2.7, both colours, keyed JSON
    python scripts/coach.py --game-id FVhqtv1S

    # one perspective only
    python scripts/coach.py --game-id FVhqtv1S --color white

    # explicitly schema 1.2
    python scripts/coach.py --game-id FVhqtv1S --format detailed

    # both shapes in one payload {"compact": ..., "detailed": ...}
    python scripts/coach.py --game-id FVhqtv1S --format both

    # local PGN, fully offline (no Lichess fetch, no LLM)
    python scripts/coach.py --pgn-file game.pgn --color black --no-llm

    # last N games of a player -> array of compact games
    python scripts/coach.py --username systeq --batch 5 --out batch.json

JSON goes to stdout (or --out); progress and aggregates go to stderr, so
`coach.py ... | jq` always works.

Exit codes: 0 ok, 1 validation error (bad args / invalid PGN), 2 IO error,
3 engine error (Stockfish missing or timing out), 4 network error.
"""

import argparse
import asyncio
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

# Narrative v2 is the deployed default. NARRATIVE_V2=0 remains the kill switch
# back to the v1 contract; external callers can still override the variable.
if not os.environ.get("NARRATIVE_V2"):
    os.environ["NARRATIVE_V2"] = "1"

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")

EXIT_OK = 0
EXIT_VALIDATION = 1
EXIT_IO = 2
EXIT_ENGINE = 3
EXIT_NETWORK = 4

_FORMATS = ("compact", "detailed", "both", "game-full")


def resolve_colors(color: str, username: str) -> list[str] | None:
    """CLI colour policy (D24): explicit wins, username means detect, else both.

    Returns ``None`` when the pipeline should detect the colour per game
    (``--username`` without ``--color``). An empty colour with no username
    means "the whole game": both perspectives in one payload.
    """
    value = (color or "").strip().lower()
    if value in ("white", "black"):
        return [value]
    if value == "both":
        return ["white", "black"]
    if (username or "").strip():
        return None
    return ["white", "black"]


class _Parser(argparse.ArgumentParser):
    """argparse exits 2 on bad usage; the CLI contract says 1."""

    def error(self, message):
        self.print_usage(sys.stderr)
        print(f"error: {message}", file=sys.stderr)
        raise SystemExit(EXIT_VALIDATION)


def _load_env() -> None:
    path = os.path.join(os.path.dirname(__file__), "..", ".env")
    if not os.path.isfile(path):
        return
    with open(path, encoding="utf-8-sig") as fh:
        for line in fh:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, _, value = line.partition("=")
                if key.strip() and key.strip() not in os.environ:
                    os.environ[key.strip()] = value.strip()


def _classify_exception(exc: Exception) -> int:
    """Map a failure to the documented exit code."""
    import chess.engine

    if isinstance(exc, chess.engine.EngineError):
        return EXIT_ENGINE
    try:
        import requests

        if isinstance(exc, requests.RequestException):
            return EXIT_NETWORK
    except Exception:  # requests is optional at CLI level
        pass
    if isinstance(exc, (FileNotFoundError, PermissionError, IsADirectoryError, OSError)):
        return EXIT_IO
    text = f"{type(exc).__name__}: {exc}".lower()
    if "stockfish" in text or "engine" in text:
        return EXIT_ENGINE
    if "lichess" in text or "http" in text or "network" in text or "connection" in text:
        return EXIT_NETWORK
    return EXIT_VALIDATION


def _pgn_header(pgn: str, key: str) -> str:
    match = re.search(rf'^\[{re.escape(key)}\s+"([^"]*)"\]', pgn, re.MULTILINE)
    return match.group(1) if match else ""


def _pgn_game_id(pgn: str) -> str:
    return (_pgn_header(pgn, "GameId") or _pgn_header(pgn, "Site").rstrip("/").split("/")[-1])[:8]


def _pgn_color(pgn: str, username: str) -> str:
    if username:
        if _pgn_header(pgn, "White").lower() == username.lower():
            return "white"
        if _pgn_header(pgn, "Black").lower() == username.lower():
            return "black"
    return ""


def _read_pgn(path: str) -> str:
    with open(path, encoding="utf-8-sig") as fh:
        return fh.read()


def _clear_cache(game_id: str, color: str, depth: int, mode: str) -> None:
    from lichess_analyzer_mcp.services.game_analyzer import _cache_path, _policy_token

    path = _cache_path(game_id, depth, color, _policy_token(depth, mode))
    if os.path.isfile(path):
        os.remove(path)


async def _single_game(
    game_id: str,
    *,
    username: str,
    color: str,
    depth: int,
    mode: str,
    fmt: str,
    use_llm: bool,
    no_cache: bool,
    narrative_depth: str = "compact",
    narrative_provider: str = "",
    narrative_model: str = "",
    narrative_editor_provider: str = "",
    narrative_editor_model: str = "",
    narrative_include_history: bool = True,
) -> dict:
    from lichess_analyzer_mcp.tools.coaching_single_game import (
        lichess_coaching_single_game,
    )

    sides = resolve_colors(color, username)
    if sides is None:
        # D24: `--username` without `--color` means "detect the side". The
        # collector does that, so exactly one perspective comes back.
        if no_cache:
            for side in ("white", "black"):
                _clear_cache(game_id, side, depth, mode)
        return await lichess_coaching_single_game(
            game_id,
            username=username,
            color="",
            depth=depth,
            mode=mode,
            output_format=fmt,
            use_llm=use_llm,
            narrative_depth=narrative_depth,
            narrative_provider=narrative_provider,
            narrative_model=narrative_model,
            narrative_editor_provider=narrative_editor_provider,
            narrative_editor_model=narrative_editor_model,
            narrative_include_history=narrative_include_history,
        )

    # D6a: two explicit-colour calls. Passing `username` would make the
    # collector re-detect the colour and overwrite the requested side, so the
    # two reports would describe the same player twice.
    reports: dict[str, dict] = {}
    for side in sides:
        if no_cache:
            _clear_cache(game_id, side, depth, mode)
        report = await lichess_coaching_single_game(
            game_id,
            username="",
            color=side,
            depth=depth,
            mode=mode,
            output_format=fmt,
            use_llm=use_llm,
            narrative_depth=narrative_depth,
            narrative_provider=narrative_provider,
            narrative_model=narrative_model,
            narrative_editor_provider=narrative_editor_provider,
            narrative_editor_model=narrative_editor_model,
            narrative_include_history=narrative_include_history,
        )
        if report.get("status") == "error":
            # Same game, same failure: a second perspective only doubles the
            # error. Return it bare so the caller reports one clear message.
            return report
        reports[side] = report
    # Both colours are keyed, so the caller never has to guess which array
    # element is which perspective.
    return reports[sides[0]] if len(sides) == 1 else reports


async def _single_pgn(
    path: str,
    *,
    username: str,
    color: str,
    depth: int,
    mode: str,
    fmt: str,
    use_llm: bool,
    no_cache: bool,
    narrative_depth: str = "compact",
    narrative_provider: str = "",
    narrative_model: str = "",
    narrative_editor_provider: str = "",
    narrative_editor_model: str = "",
    narrative_include_history: bool = True,
) -> dict:
    from lichess_analyzer_mcp.services.budget import budget_for_mode
    from lichess_analyzer_mcp.services.game_analyzer import analyze_pgn
    from lichess_analyzer_mcp.tools.coaching_single_game import build_response

    pgn = _read_pgn(path)
    game_id = _pgn_game_id(pgn) or os.path.splitext(os.path.basename(path))[0]
    detected = _pgn_color(pgn, username)
    explicit = (color or "").strip().lower()
    # D24 for PGN: an explicit `--color` wins, then the PGN header decides,
    # and only a PGN that cannot name the player falls back to both sides.
    if explicit == "both":
        sides = ["white", "black"]
    elif explicit in ("white", "black"):
        sides = [explicit]
    elif detected:
        sides = [detected]
    elif username:
        # Never silently analyse the wrong side: the old fallback turned a
        # typo in `--username` into a black-perspective report.
        raise ValueError(
            f"username {username!r} is not in the PGN headers; pass --color white|black|both"
        )
    else:
        sides = ["white", "black"]
    username_for_call = username if len(sides) == 1 else ""
    deadline_s = float(budget_for_mode(mode)["total_s"])

    reports: dict[str, dict] = {}
    for current in sides:
        started = time.perf_counter()
        analysis = analyze_pgn(
            pgn,
            current,
            depth,
            game_id or None,
            use_cache=not no_cache,
            strict_depth=True,
            mode=mode,
        )
        if not analysis.moves:
            raise ValueError("analysis produced no moves (invalid PGN?)")
        reports[current] = await build_response(
            game_id=game_id,
            username=username_for_call,
            detected_color=current,
            depth=depth,
            mode=mode,
            deadline_s=deadline_s,
            call_started=started,
            analysis_obj=analysis,
            pgn=pgn,
            io_s=0.0,
            use_llm=use_llm,
            ctx=None,
            output_format=fmt,
            narrative_depth=narrative_depth,
            narrative_provider=narrative_provider,
            narrative_model=narrative_model,
            narrative_editor_provider=narrative_editor_provider,
            narrative_editor_model=narrative_editor_model,
            narrative_include_history=narrative_include_history,
        )
    return reports[sides[0]] if len(sides) == 1 else reports


def _full_game(
    game_id: str,
    *,
    pgn_path: str,
    depth: int,
    mode: str,
    no_cache: bool,
) -> dict:
    """`game_full` 1.0: merge the white and black analyses into one timeline.

    No LLM and no new engine work: the two single-perspective caches already
    measured every ply once. The merge is deterministic and validated before
    it is printed, so a broken POV invariant can never reach a consumer.
    """
    from lichess_analyzer_mcp.services.game_analyzer import analyze_pgn
    from lichess_analyzer_mcp.services.lichess_client import fetch_game_pgn
    from lichess_analyzer_mcp.services.timeline import merge_cached

    pgn = fetch_game_pgn(game_id) if game_id else _read_pgn(pgn_path)
    resolved_id = game_id or _pgn_game_id(pgn)

    analyses = []
    for side in ("white", "black"):
        analysis = analyze_pgn(
            pgn,
            side,
            depth,
            resolved_id or None,
            use_cache=not no_cache,
            strict_depth=True,
            mode=mode,
        )
        if not analysis.moves:
            raise ValueError(f"analysis produced no moves for {side} (invalid PGN?)")
        analyses.append(analysis)
    return merge_cached(analyses)


def _pattern_frequency(results: list[dict]) -> dict[str, int]:
    frequency: dict[str, int] = {}
    for result in results:
        for pattern in result.get("patterns") or []:
            pattern_id = pattern.get("id") or pattern.get("pattern_id")
            if pattern_id:
                frequency[pattern_id] = frequency.get(pattern_id, 0) + 1
    return dict(sorted(frequency.items()))


def aggregate(results: list[dict]) -> dict:
    """Session-level stats; computed from the compact payloads only."""
    acpls = [
        r["summary"]["acpl"]
        for r in results
        if isinstance((r.get("summary") or {}).get("acpl"), (int, float))
    ]
    classes = {"blunder": 0, "mistake": 0, "inaccuracy": 0}
    for result in results:
        for flag in result.get("flags") or []:
            if flag.get("class") in classes:
                classes[flag["class"]] += 1
    return {
        "games": len(results),
        "mean_acpl": round(sum(acpls) / len(acpls), 1) if acpls else None,
        "flags": classes,
        "patterns": _pattern_frequency(results),
    }


async def _batch(
    username: str,
    count: int,
    *,
    depth: int,
    mode: str,
    fmt: str,
    use_llm: bool,
    quiet: bool = False,
) -> list[dict]:
    from lichess_analyzer_mcp.services.lichess_client import fetch_user_games
    from lichess_analyzer_mcp.tools.coaching_single_game import (
        lichess_coaching_single_game,
    )

    games = fetch_user_games(username, max_games=count)
    if len(games) < count:
        # The local cache may be smaller than the requested batch; only a
        # refresh against Lichess can tell whether more games exist.
        games = fetch_user_games(username, max_games=count, refresh=True)
    games = sorted(games, key=lambda g: g.get("createdAt") or "", reverse=True)[:count]
    if not games:
        raise RuntimeError(f"Lichess returned no games for {username!r}")
    results = []
    for index, game in enumerate(games, start=1):
        game_id = game.get("id") or ""
        if not game_id:
            continue
        if not quiet:
            print(f"[{index}/{len(games)}] {game_id}", file=sys.stderr)
        results.append(
            await lichess_coaching_single_game(
                game_id,
                username=username,
                depth=depth,
                mode=mode,
                output_format=fmt,
                use_llm=use_llm,
            )
        )
    return results


def _write(payload, out: str, ndjson: bool) -> None:
    if ndjson:
        text = "\n".join(
            json.dumps(item, ensure_ascii=False, separators=(",", ":")) for item in payload
        )
    else:
        text = json.dumps(payload, ensure_ascii=False, indent=2)
    if out:
        directory = os.path.dirname(os.path.abspath(out))
        os.makedirs(directory, exist_ok=True)
        with open(out, "w", encoding="utf-8") as fh:
            fh.write(text + ("\n" if not text.endswith("\n") else ""))
        print(f"json: {out}", file=sys.stderr)
    else:
        print(text)


def main(argv: list[str] | None = None) -> int:
    parser = _Parser(description="Coach chess games: compact JSON 2.2 for both colours by default.")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--game-id", default="", help="Lichess game ID")
    source.add_argument("--pgn-file", default="", help="Path to a local PGN file")
    parser.add_argument("--username", default="", help="Lichess username (auto-detects color)")
    parser.add_argument(
        "--batch", type=int, default=0, help="Analyze the last N games of --username"
    )
    parser.add_argument(
        "--color",
        default="",
        choices=["", "white", "black", "both"],
        help="Perspective: white | black | both. Omit it to analyse both "
        "colours (keyed JSON); with --username alone the side is detected",
    )
    parser.add_argument("--depth", type=int, default=14)
    parser.add_argument("--mode", default="fast", choices=["fast", "deep"])
    parser.add_argument(
        "--format",
        dest="fmt",
        default="compact",
        choices=["compact", "detailed", "both", "full", "game-full"],
        help="compact (default) | detailed (schema 1.2) | both | game-full "
        "(merged White-POV timeline, game_full 1.0) | full (deprecated alias of detailed)",
    )
    parser.add_argument("--no-llm", action="store_true", help="Skip every LLM provider")
    parser.add_argument("--no-cache", action="store_true", help="Force a cold analysis")
    parser.add_argument(
        "--narrative-depth",
        choices=("compact", "deep"),
        default="compact",
        help="Narrative LLM pipeline: compact = one call (default); "
        "deep = draft + factual-editor pass (explicit opt-in, longer).",
    )
    parser.add_argument(
        "--narrative-provider",
        default="",
        help="Explicit LLM provider for narrative (e.g. OpenRouter, 'OpenCode Go').",
    )
    parser.add_argument(
        "--narrative-model",
        default="",
        help="Explicit model for --narrative-provider (e.g. openai/gpt-6-luna).",
    )
    parser.add_argument("--narrative-editor-provider", default="")
    parser.add_argument("--narrative-editor-model", default="")
    parser.add_argument(
        "--no-narrative-history",
        action="store_true",
        help="Deep narrative: omit single-user history facts from the fact pack.",
    )
    parser.add_argument(
        "--nodes-cap",
        type=int,
        default=0,
        help="Override the per-depth node ceiling for this process",
    )
    parser.add_argument("--out", default="", help="Output JSON path (default: stdout)")
    parser.add_argument("--ndjson", action="store_true", help="Batch only: one JSON per line")
    parser.add_argument("--quiet", action="store_true", help="Suppress progress messages")
    args = parser.parse_args(argv)

    if args.batch:
        if not args.username:
            parser.error("--batch requires --username")
        if args.game_id or args.pgn_file:
            parser.error("--batch cannot be combined with --game-id or --pgn-file")
        if args.batch < 1:
            parser.error("--batch must be >= 1")
        if args.fmt != "compact":
            parser.error("--batch supports --format compact only")
    else:
        if args.ndjson:
            parser.error("--ndjson is only valid with --batch")
        if bool(args.game_id) == bool(args.pgn_file):
            parser.error("exactly one of --game-id or --pgn-file is required")

    if args.fmt == "full":
        print("warning: --format full is deprecated; use --format detailed", file=sys.stderr)
        args.fmt = "detailed"
    _load_env()

    if args.nodes_cap:
        from lichess_analyzer_mcp.config import depth as depth_cfg

        depth_cfg.NODE_CAPS[args.depth] = int(args.nodes_cap)

    try:
        if args.fmt == "game-full":
            # D7a: a merged timeline needs both perspectives; --color and
            # --no-llm do not apply (no LLM is involved).
            payload = _full_game(
                args.game_id,
                pgn_path=args.pgn_file,
                depth=args.depth,
                mode=args.mode,
                no_cache=args.no_cache,
            )
        elif args.batch:
            payload = asyncio.run(
                _batch(
                    args.username,
                    args.batch,
                    depth=args.depth,
                    mode=args.mode,
                    fmt=args.fmt,
                    use_llm=not args.no_llm,
                    quiet=args.quiet,
                )
            )
        elif args.game_id:
            payload = asyncio.run(
                _single_game(
                    args.game_id,
                    username=args.username,
                    color=args.color,
                    depth=args.depth,
                    mode=args.mode,
                    fmt=args.fmt,
                    use_llm=not args.no_llm,
                    no_cache=args.no_cache,
                    narrative_depth=args.narrative_depth,
                    narrative_provider=args.narrative_provider,
                    narrative_model=args.narrative_model,
                    narrative_editor_provider=args.narrative_editor_provider,
                    narrative_editor_model=args.narrative_editor_model,
                    narrative_include_history=not args.no_narrative_history,
                )
            )
        else:
            payload = asyncio.run(
                _single_pgn(
                    args.pgn_file,
                    username=args.username,
                    color=args.color,
                    depth=args.depth,
                    mode=args.mode,
                    fmt=args.fmt,
                    use_llm=not args.no_llm,
                    no_cache=args.no_cache,
                    narrative_depth=args.narrative_depth,
                    narrative_provider=args.narrative_provider,
                    narrative_model=args.narrative_model,
                    narrative_editor_provider=args.narrative_editor_provider,
                    narrative_editor_model=args.narrative_editor_model,
                    narrative_include_history=not args.no_narrative_history,
                )
            )
        _write(payload, args.out, args.ndjson)
        if args.batch and not args.quiet:
            stats = aggregate(payload)
            print(f"aggregate: {json.dumps(stats, ensure_ascii=False)}", file=sys.stderr)
    except Exception as exc:
        print(f"error: {type(exc).__name__}: {exc}", file=sys.stderr)
        return _classify_exception(exc)
    finally:
        from lichess_analyzer_mcp.services.engine_client import close_engine

        close_engine()
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
