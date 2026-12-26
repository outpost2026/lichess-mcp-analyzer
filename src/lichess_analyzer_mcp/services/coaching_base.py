"""Shared data collectors + safe LLM wrapper for coaching MCP tools.

Each collector:
1. Resolves depth from DEPTH_DEFAULTS if caller passes 0
2. Fetches/caches pipeline data
3. Returns structured dict consumable by prompt_builder.build_prompt()
"""

import os
import time

from lichess_analyzer_mcp.config.depth import DEPTH_DEFAULTS
from lichess_analyzer_mcp.services.color_contract import (
    ColorUndetectedError,
    InvalidColorError,
    normalize_color,
)
from lichess_analyzer_mcp.services.game_analyzer import analyze_pgn
from lichess_analyzer_mcp.services.lichess_client import fetch_game_pgn
from lichess_analyzer_mcp.services.logger import get_logger

log = get_logger("coaching_base")


def detect_player_color(game_id: str, username: str) -> str | None:
    """Detect player color from game metadata or PGN headers.

    Priority:
    1. Game metadata via Lichess API (fetch_game_by_id)
    2. PGN headers ([White]/[Black])

    Returns ``None`` when the player cannot be identified. The caller decides:
    use an explicit colour if it was given, otherwise raise
    ``ColorUndetectedError``. Never assume white (D6a).
    """
    if not username:
        return None

    # 0) A cached clock-aware PGN is local and free. If its headers name the
    #    user, no API call is needed (read-only/offline runs never hit network).
    try:
        import io

        import chess.pgn

        from lichess_analyzer_mcp.services.lichess_client import _load_pgn_cache

        cached_pgn = _load_pgn_cache(game_id, clocks=True)
        if cached_pgn:
            game_node = chess.pgn.read_game(io.StringIO(cached_pgn))
            if game_node is not None:
                white_name = game_node.headers.get("White", "").lower()
                black_name = game_node.headers.get("Black", "").lower()
                if username.lower() == black_name:
                    return "black"
                if username.lower() == white_name:
                    return "white"
    except Exception:
        pass

    # 1) API metadata (most reliable)
    try:
        from lichess_analyzer_mcp.services.lichess_client import fetch_game_by_id

        raw = fetch_game_by_id(game_id)
        if isinstance(raw, dict):
            players = raw.get("players", {})
            for color_key in ("white", "black"):
                player_name = players.get(color_key, {}).get("user", {}).get("name", "").lower()
                if player_name == username.lower():
                    return color_key
    except Exception:
        pass

    # 2) Fallback: parse PGN headers
    try:
        import io
        import chess.pgn

        from lichess_analyzer_mcp.services.lichess_client import fetch_game_pgn

        pgn = fetch_game_pgn(game_id)
        game_node = chess.pgn.read_game(io.StringIO(pgn))
        if game_node is not None:
            white_name = game_node.headers.get("White", "").lower()
            black_name = game_node.headers.get("Black", "").lower()
            if username.lower() == black_name:
                return "black"
            if username.lower() == white_name:
                return "white"
    except Exception:
        pass

    return None


def collect_single_game(
    game_id: str,
    color: str = "",
    depth: int = 0,
    username: str = "",
    deadline_s: float | None = None,
    mode: str = "fast",
    include_obj: bool = False,
) -> dict:
    import time

    if depth == 0:
        depth = DEPTH_DEFAULTS["standard"]["single_game"]

    # Colour contract (D6/D6a): explicit colour wins when detection fails;
    # no explicit colour and no detection is an error, never a silent white.
    explicit = normalize_color(color, allow_empty=True)
    if username:
        detected = detect_player_color(game_id, username)
        if detected:
            color = detected
        elif explicit:
            log.warning(
                "colour not detected | game=%s user=%s fallback=%s",
                game_id,
                username,
                explicit,
            )
            color = explicit
        else:
            raise ColorUndetectedError(game_id, username)
    else:
        if not explicit:
            raise InvalidColorError(color)
        color = explicit

    t_io = time.perf_counter()
    pgn = fetch_game_pgn(game_id)
    io_s = time.perf_counter() - t_io

    analysis = analyze_pgn(
        pgn,
        color,
        depth,
        game_id,
        strict_depth=True,
        deadline_s=deadline_s,
        mode=mode,
    )
    analysis_dict = analysis.to_dict() if analysis else {}
    # D23/T-16: clock facts come from PGN comments only. This lives in the
    # internal coaching result, not in the serialized detailed 1.2 payload.
    try:
        from lichess_analyzer_mcp.services.game_analyzer import parse_clock_data

        analysis_dict["clock_data"] = parse_clock_data(pgn)
    except Exception:
        analysis_dict["clock_data"] = {"status": "clock_data_unavailable"}
    result = {
        "game_id": game_id,
        "analysis": analysis_dict,
        "depth": depth,
        "color": color,
        "pgn": pgn,
        "timings": {"io_s": round(io_s, 3)},
        "mode": mode,
        "deadline_s": deadline_s,
    }
    if include_obj:
        result["analysis_obj"] = analysis
    return result


def collect_patterns_for_games(analyses: list, username: str) -> list[dict]:
    from lichess_analyzer_mcp.services.pattern_detector import PatternDetector

    detector = PatternDetector()
    metadata = {"username": username, "total_games": len(analyses)}
    matches = detector.detect_all(analyses, metadata)

    result = []
    for m in matches:
        entry = {
            "pattern_id": m.pattern_id,
            "pattern_name": m.pattern_name,
            # P1: `strength` je ordinální síla (0-100), ne pravděpodobnost.
            # `confidence` zůstává jako kompatibilní alias pro 1.2 konzumenty.
            "strength": round(m.strength * 100, 0),
            "confidence": round(m.strength * 100, 0),
            "support": m.support,
            "frequency": m.frequency,
            "severity": m.severity,
            "evidence": m.evidence,
            "affected_games": list(m.game_ids),
        }
        entry.update(m.stats_dict())
        if m.coverage_score is not None:
            entry["coverage_score"] = m.coverage_score
        if m.hypothesis_confidence is not None:
            entry["hypothesis_confidence"] = m.hypothesis_confidence
        if m.hypothesis:
            entry["hypothesis"] = m.hypothesis
        if m.provenance:
            entry["provenance"] = m.provenance
        mitigation = detector.library.patterns.get(m.pattern_id)
        if mitigation:
            entry["mitigation"] = mitigation.mitigation
        result.append(entry)
    result.sort(key=lambda x: (x["severity"] == "critical", x["confidence"]), reverse=True)
    return result


def collect_weakness_report(analyses: list, username: str) -> dict | None:
    from lichess_analyzer_mcp.services.diagnostician import diagnose

    if not analyses:
        return None
    wr = diagnose(analyses, username)
    result = _weakness_to_dict(wr)

    # Aggregate tactical motif data from per-move analysis
    tactical_count = 0
    positional_count = 0
    motif_counts: dict[str, int] = {}
    for a in analyses:
        moves = a.get("moves", []) if isinstance(a, dict) else getattr(a, "moves", [])
        for m in moves:
            if isinstance(m, dict):
                is_tac = m.get("is_tactical_motif", False)
                motif = m.get("motif_type")
                cl = m.get("classification", "")
            else:
                is_tac = getattr(m, "is_tactical_motif", False)
                motif = getattr(m, "motif_type", None)
                cl = getattr(m, "classification", "")
            if cl in ("blunder", "mistake", "inaccuracy"):
                if is_tac:
                    tactical_count += 1
                    if motif:
                        motif_counts[motif] = motif_counts.get(motif, 0) + 1
                else:
                    positional_count += 1

    total_classified = tactical_count + positional_count
    result["tactical_summary"] = {
        "tactical_count": tactical_count,
        "positional_count": positional_count,
        "tactical_ratio": round(tactical_count / total_classified, 2) if total_classified else 0,
        "motif_distribution": motif_counts,
    }
    return result


def _weakness_to_dict(wr) -> dict:
    return {
        "total_acpl": getattr(wr, "total_acpl", None),
        "blunder_count": getattr(wr, "blunder_count", 0),
        "mistake_count": getattr(wr, "mistake_count", 0),
        "inaccuracy_count": getattr(wr, "inaccuracy_count", 0),
        "phase_weaknesses": getattr(wr, "phase_weaknesses", {}),
        "leaky_openings": getattr(wr, "leaky_openings", []),
        "top_weaknesses": getattr(wr, "top_weaknesses", []),
    }


def _strip_instructions(prompt: str) -> str:
    """Remove instruction boilerplate from prompt for fallback display."""
    for marker in ("=== INSTRUCTIONS ===", "PRAVIDLA:", "STRUKTURA:"):
        if marker in prompt:
            prompt = prompt.split(marker)[0]
    return prompt.strip()


def _is_valid_coaching_content(content: str | None) -> bool:
    """Validate LLM output is actual coaching, not echoed instructions or empty."""
    if content is None:
        return False
    stripped = content.strip()
    if not stripped:
        return False
    if len(stripped) < 50:
        return False
    # LLM echoed back the prompt instructions instead of generating coaching
    instruction_markers = ("=== INSTRUCTIONS ===", "PRAVIDLA:", "STRUKTURA:", "K DISPOZICI:")
    for marker in instruction_markers:
        # If content contains instruction header verbatim it is likely an echo
        if marker in stripped and stripped.count(marker) >= 1:
            # Allow data quoting but reject content that IS the instruction template
            if (
                "Vytvo\u0159 coaching report pro hru" in stripped
                and "[DATA]" in stripped
                and "[IM]" in stripped
            ):
                return False
            if marker == "=== INSTRUCTIONS ===":
                return False
    return True


def safe_llm_call(
    prompt: str,
    context: str = "",
    timeout_s: float | None = None,
    system_prompt: str | None = None,
    *,
    provider_name: str | None = None,
    model: str | None = None,
    deterministic_data: dict | None = None,
) -> tuple[str | None, list[dict], bool, str]:
    """LLM call with cascade fallback + token tracking.

    Sends pre-built prompt directly to LLM providers in cascade order.
    Falls back to a deterministic report, then to a raw data dump.
    `provider_name` / `model` restrict the cascade to one selected provider
    and model for explicit UI/pipeline selection; omitted values preserve the
    existing env-configured cascade.

    Returns:
        (report, cascade_log, cascade_exhausted, source)
        `source` is one of: provider name, "deterministic", "data_dump", "none".
        `cascade_exhausted` is True whenever no real LLM produced the text -
        including the deterministic fallback - so callers can still try MCP
        sampling (P0.3).
    """
    from lichess_analyzer_mcp.services import provider_health
    from lichess_analyzer_mcp.services.llm_client import (
        PROVIDERS,
        PINNED_PROVIDER,
        COACHING_SYSTEM_PROMPT,
        _call_llm,
    )

    active_system = system_prompt or COACHING_SYSTEM_PROMPT
    wanted_provider = str(provider_name or "").strip().lower()

    cascade_log: list[dict] = []
    deadline = time.monotonic() + float(timeout_s) if timeout_s is not None else None

    for prov_cfg in PROVIDERS:
        name = prov_cfg["name"]
        if wanted_provider:
            if name.lower().replace(" ", "_") != wanted_provider.replace(" ", "_"):
                continue
        elif PINNED_PROVIDER and name.lower() != PINNED_PROVIDER.lower():
            continue
        api_key = os.environ.get(prov_cfg["api_key_var"], "")
        if not api_key and not prov_cfg.get("keyless"):
            cascade_log.append(
                {
                    "provider": name,
                    "skipped": True,
                    "error": "No API key",
                }
            )
            continue
        if not provider_health.should_attempt(name):
            if not (wanted_provider and provider_health.is_soft_blocked(name)):
                cascade_log.append(
                    {
                        "provider": name,
                        "skipped": True,
                        "error": "Negative cache (recent 4xx)",
                        "health": provider_health.snapshot().get(name, {}),
                    }
                )
                continue
        if deadline is not None:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                cascade_log.append(
                    {
                        "provider": name,
                        "skipped": True,
                        "error": "Budget exhausted (deadline reached)",
                        "budget_exhausted": True,
                    }
                )
                continue
            provider_timeout = max(1.0, remaining)
        else:
            provider_timeout = None
        if model:
            content, token_log = _call_llm(
                active_system, prompt, prov_cfg, timeout_s=provider_timeout, model_override=model
            )
        else:
            content, token_log = _call_llm(
                active_system, prompt, prov_cfg, timeout_s=provider_timeout
            )
        if token_log.get("reasoning_exhausted"):
            token_log["error"] = "Reasoning budget exhausted (empty content)"
        provider_health.record_result(name, token_log.get("http_status"), token_log.get("error"))
        cascade_log.append(token_log)
        if _is_valid_coaching_content(content):
            return content, cascade_log, False, name
        # Invalid content (echo, empty, too short) — treat as provider failure
        if content is not None:
            token_log["error"] = (
                token_log.get("error") or "Invalid LLM output (echo/empty) — trying next provider"
            )
            # mark as not usable; continue cascade

    # ── Deterministic report — NOT an LLM, always labelled as such ──
    try:
        from lichess_analyzer_mcp.services.ide_fallback import (
            generate_deterministic_report,
            generate_structured_report,
            is_ide_available,
        )

        if is_ide_available():
            if deterministic_data is not None:
                det_content, det_log = generate_structured_report(
                    deterministic_data, input_chars=len(prompt) + len(active_system)
                )
            else:
                det_content, det_log = generate_deterministic_report(prompt, active_system)
            if _is_valid_coaching_content(det_content):
                cascade_log.append(det_log)
                # exhausted=True: a real LLM may still be available via MCP sampling
                return det_content, cascade_log, True, "deterministic"
            det_log["error"] = "Deterministic fallback returned invalid content"
            cascade_log.append(det_log)
    except Exception as e:
        cascade_log.append({"provider": "Deterministic report", "error": f"fallback failed: {e}"})

    data_part = _strip_instructions(prompt)
    fallback = (
        "# Coaching Report\n\n"
        "_LLM coaching unavailable after cascade — all providers failed or returned invalid output._\n\n"
        "## Deterministic Data (Stockfish + Pattern Detection)\n\n"
        f"{data_part}\n\n"
        "---\n\n"
        "_No LLM synthesis was performed. Review the data above or retry when a provider is available._"
    )
    return fallback, cascade_log, True, "data_dump"


def extract_game_id_color_from_analysis(analysis) -> tuple[str, str]:
    """Extract game_id + player color from a GameAnalysis object."""
    gid = getattr(analysis, "game_id", "") or ""
    color = getattr(analysis, "player_color", "white")
    return gid, color


async def mcp_sample_fallback(ctx, prompt: str, system_prompt: str = "") -> tuple[str, dict]:
    """MCP sampling fallback — uses the IDE's current LLM via ctx.sample().

    Called when all external API providers are exhausted.
    Requires MCP Context object from the tool function.
    """
    messages = []
    if system_prompt:
        messages.append({"role": "user", "content": f"System: {system_prompt}\n\n{prompt}"})
    else:
        messages.append({"role": "user", "content": prompt})

    response = await ctx.sample(messages=messages)
    content = response.text if hasattr(response, "text") else str(response)

    token_log = {
        "provider": "MCP Sampling (IDE model)",
        "model": getattr(response, "model", "unknown"),
        "input_chars": len(prompt) + len(system_prompt),
        "output_chars": len(content),
        "estimated_input_tokens": (len(prompt) + len(system_prompt)) // 4,
        "completion_tokens": len(content) // 4,
        "total_tokens": (len(prompt) + len(system_prompt)) // 4 + len(content) // 4,
        "cost_usd": 0.0,
        "error": None,
    }
    return content, token_log
