"""LLM reasoning layer for coaching report generation.

Transforms deterministic pipeline output (PatternMatch[], WeaknessReport)
into human-readable coaching analysis. Never invents evidence — only
interprets existing data. Falls back to raw data dump when LLM unavailable.

Supports multiple LLM providers with cascade fallback.
Cascade order can be pinned with LLM_PROVIDER; otherwise the default is
OpenRouter when OPENROUTER_API_KEY is set, else OpenCode Go (the OpenCode
API mix) when OPENCODE_API_KEY is set. With no configured key the pipeline
falls back to the deterministic report (no keyless provider).
Token usage is tracked per call.
"""

import math
import os
import time
import uuid
from typing import Any, Optional

# ── Provider cascade configuration ────────────────────────────────────────
# Order matters: first provider with valid API key is tried first.

PROVIDERS: list[dict[str, Any]] = [
    {
        "name": "OpenRouter",
        "api_key_var": "OPENROUTER_API_KEY",
        "model_var": "OPENROUTER_MODEL",
        # Selected in the 2026-12-22 OpenRouter golden-set probe (16 narrations,
        # gold-v1): 16/16 valid, 14/16 deterministic gate (2x too_few_move_refs),
        # 134 supported claims, 0 unsupported, avg 14.8 s (max 20.9 s),
        # avg $0.00109/report. Haiku 5.5 also 14/16 gate but hallucinated
        # 2 moves and cost $0.00151; gpt-oss-120b was cheap ($0.00060) but
        # only 8/16 gate. Override with OPENROUTER_MODEL=<provider/model>.
        "default_model": "openai/gpt-6-luna",
        "base_url": "https://openrouter.ai/api/v1",
        "extra_headers": {"X-Title": "lichess-analyzer-mcp"},
        # Prefer OpenAI's native endpoint; other providers remain as fallback.
        "provider_routing": {"order": ["OpenAI"], "allow_fallbacks": True},
    },
    {
        "name": "OpenCode Go",
        "api_key_var": "OPENCODE_API_KEY",
        "model_var": "OPENCODE_GO_MODEL",
        # Measured on a real narrative (2026-12-20): glm-5.3-flash 17-18 s,
        # deepseek-v4.1-flash 13-33 s (often over the 25 s fast budget).
        # Override with OPENCODE_GO_MODEL=deepseek-v4.1-flash if preferred.
        "default_model": "glm-5.3-flash",
        "base_url": "https://opencode.ai/inference/go/openai/v1",
        # Go rejects generic library User-Agents and expects a stable session
        # id per conversation for routing / prompt-cache reuse.
        "user_agent": "lichess-analyzer-mcp/1.0",
        "session_header": "x-opencode-session",
        # DeepSeek defaults to a long reasoning budget (>25 s on a narrative);
        # low effort keeps the call inside the bridge's 28 s ceiling.
        "reasoning_effort": "low",
    },
    {
        "name": "OpenCode Zen",
        "api_key_var": "OPENCODE_API_KEY",
        "model_var": "OPENCODE_ZEN_MODEL",
        # Free-only models such as Big Pickle are on the OpenCode inference
        # catalog, not the Go catalog (Go returns only its 42 paid models).
        # The endpoint shares the OpenCode key with OpenCode Go; no separate
        # secret is stored. Model availability/limits live at OpenCode.
        "default_model": "big-pickle",
        "base_url": "https://opencode.ai/inference/openai/v1",
        "user_agent": "lichess-analyzer-mcp/1.0",
        "session_header": "x-opencode-session",
        # No reasoning_effort: Big Pickle advertises reasoning but no effort
        # levels, so an explicit low/high value is not part of its contract.
    },
    {
        "name": "Groq",
        "api_key_var": "GROQ_API_KEY",
        "model_var": "GROQ_MODEL",
        "default_model": "openai/gpt-oss-120b",
        "base_url": "https://api.groq.com/openai/v1",
    },
    {
        "name": "Gemini",
        "api_key_var": "GEMINI_API_KEY",
        "model_var": "GEMINI_MODEL",
        "default_model": "gemini-3.5-flash-lite",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
    },
    {
        "name": "DeepSeek V4 Flash",
        "api_key_var": "DEEPSEEK_API_KEY",
        "model_var": "DEEPSEEK_V4_MODEL",
        "default_model": "deepseek-v4-flash",
        "base_url": "https://api.deepseek.com/v1",
    },
]


def _resolve_pinned_provider() -> str:
    """Explicit LLM_PROVIDER wins; otherwise prefer OpenRouter, then Go.

    Empty string means no pin: the cascade uses whatever provider has a key;
    with no keys the deterministic report is the fallback.
    """
    raw = os.environ.get("LLM_PROVIDER")
    if raw is not None:
        return raw.strip()
    if os.environ.get("OPENROUTER_API_KEY", "").strip():
        return "OpenRouter"
    if os.environ.get("OPENCODE_API_KEY", "").strip():
        return "OpenCode Go"
    return ""


PINNED_PROVIDER = _resolve_pinned_provider()

# D69 live test (2026-12-26): deepseek-v4.1-flash spent the whole 5000-token
# cap on reasoning on 3 of 6 realistic narratives (empty content, 30 s wasted,
# deterministic fallback). 12000 gives the reasoning model room to finish; the
# cap is not a target for models that answer normally.
LLM_MAX_TOKENS = int(os.environ.get("LLM_MAX_TOKENS", "12000"))
LLM_TEMPERATURE = float(os.environ.get("LLM_TEMPERATURE", "0.0"))
LLM_TIMEOUT = float(os.environ.get("LLM_TIMEOUT", "60.0"))
# N4: one short retry on 5xx (within the same call timeout) and explicit
# finish_reason=length rejection. Both configurable for tests / operators.
LLM_RETRY_5XX = int(os.environ.get("LLM_RETRY_5XX", "1"))
LLM_RETRY_BACKOFF_S = float(os.environ.get("LLM_RETRY_BACKOFF_S", "0.5"))


def latency_summary(entries: list[dict]) -> dict[str, Any]:
    """p50/p95/max latency over token-log entries that carry `latency_s`."""
    values = sorted(
        float(entry["latency_s"])
        for entry in entries
        if isinstance(entry, dict)
        and isinstance(entry.get("latency_s"), (int, float))
        and not isinstance(entry.get("latency_s"), bool)
    )
    if not values:
        return {"n": 0, "p50": None, "p95": None, "max": None}

    def pct(p: float) -> float:
        index = max(0, min(len(values) - 1, math.ceil(p * len(values)) - 1))
        return round(values[index], 3)

    return {"n": len(values), "p50": pct(0.5), "p95": pct(0.95), "max": round(values[-1], 3)}


def list_available_providers() -> list[dict]:
    available = []
    for prov in PROVIDERS:
        key = os.environ.get(prov["api_key_var"], "")
        if key:
            model = os.environ.get(prov["model_var"], prov["default_model"])
            available.append(
                {
                    "provider": prov["name"],
                    "model": model,
                    "key_set": True,
                }
            )
    return available


# Provider pricing (USD per 1M tokens) for cost estimation
PROVIDER_PRICING = {
    "OpenRouter": {"input": 0.10, "output": 0.50},  # openai/gpt-6-luna, 2026-12-22
    "OpenCode Go": {"input": 0.15, "output": 0.50},  # glm-5.3-flash, 2026-12-20
    "OpenCode Zen": {"input": 0.0, "output": 0.0},  # free models (big-pickle), 2026-12-25
    "Groq": {"input": 0.33, "output": 0.71},  # docs 2026-12-11, not free
    "Gemini": {"input": 0.0, "output": 0.0},  # free tier, verify per account
    "DeepSeek Chat": {"input": 0.27, "output": 1.10},
    "DeepSeek V4 Flash": {"input": 0.14, "output": 0.28},
}


def _estimate_cost(provider_name: str, prompt_tokens: int, completion_tokens: int) -> float:
    pricing = PROVIDER_PRICING.get(provider_name, {"input": 0, "output": 0})
    return (prompt_tokens * pricing["input"] + completion_tokens * pricing["output"]) / 1_000_000


# ── LLM call with token tracking ──────────────────────────────────────────

_GO_SESSION_ID: Optional[str] = None


def _go_session_id() -> str:
    """Stable per-process session id sent to OpenCode Go."""
    global _GO_SESSION_ID
    if _GO_SESSION_ID is None:
        _GO_SESSION_ID = "ses_" + uuid.uuid4().hex[:24]
    return _GO_SESSION_ID


def _build_headers(provider_config: dict, api_key: str) -> dict[str, str]:
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    user_agent = provider_config.get("user_agent")
    if user_agent:
        headers["User-Agent"] = str(user_agent)
    session_header = provider_config.get("session_header")
    if session_header:
        headers[str(session_header)] = _go_session_id()
    extra_headers = provider_config.get("extra_headers")
    if isinstance(extra_headers, dict):
        for key, value in extra_headers.items():
            headers[str(key)] = str(value)
    return headers


def _call_llm(
    system_prompt: str,
    user_prompt: str,
    provider_config: dict,
    timeout_s: float | None = None,
    model_override: str | None = None,
) -> tuple[Optional[str], dict]:
    import httpx

    api_key = os.environ.get(provider_config["api_key_var"], "")
    model = (
        str(model_override).strip()
        if model_override
        else os.environ.get(provider_config["model_var"], provider_config["default_model"])
    )
    base_url = provider_config["base_url"]
    provider_name = provider_config["name"]
    effective_timeout = LLM_TIMEOUT if timeout_s is None else max(0.5, float(timeout_s))

    token_log = {
        "provider": provider_name,
        "model": model,
        "input_chars": len(user_prompt) + len(system_prompt),
        "error": None,
        "latency_s": 0.0,
    }
    started = time.perf_counter()

    if not api_key:
        token_log["error"] = "No API key configured"
        return None, token_log

    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "max_tokens": LLM_MAX_TOKENS,
        "temperature": LLM_TEMPERATURE,
    }
    reasoning_effort = provider_config.get("reasoning_effort")
    if reasoning_effort:
        payload["reasoning_effort"] = reasoning_effort
    provider_routing = provider_config.get("provider_routing")
    if isinstance(provider_routing, dict):
        payload["provider"] = provider_routing

    headers = _build_headers(provider_config, api_key)

    estimated_input_tokens = len((system_prompt + user_prompt).encode()) // 4
    token_log["estimated_input_tokens"] = estimated_input_tokens

    try:
        attempt = 0
        while True:
            attempt += 1
            token_log["attempts"] = attempt
            resp = httpx.post(
                f"{base_url}/chat/completions",
                headers=headers,
                json=payload,
                timeout=effective_timeout,
            )
            token_log["http_status"] = resp.status_code
            # N4: one short backoff/retry for transient 5xx; never retry 4xx.
            if resp.status_code >= 500 and attempt <= LLM_RETRY_5XX:
                remaining = effective_timeout - (time.perf_counter() - started)
                if LLM_RETRY_BACKOFF_S + 1.0 <= remaining:
                    token_log.setdefault("retry_statuses", []).append(resp.status_code)
                    if LLM_RETRY_BACKOFF_S > 0:
                        time.sleep(LLM_RETRY_BACKOFF_S)
                    continue
            break

        if resp.status_code == 401:
            token_log["error"] = f"Unauthorized (401) — check API key for {provider_name}"
            return None, token_log
        if resp.status_code == 402:
            token_log["error"] = f"Payment required (402) — {provider_name} credits exhausted"
            return None, token_log
        if resp.status_code == 429:
            token_log["error"] = f"Rate limited (429) — {provider_name} quota exceeded"
            return None, token_log
        if resp.status_code >= 500:
            token_log["error"] = f"Server error ({resp.status_code}) — {provider_name}"
            return None, token_log

        resp.raise_for_status()
        data = resp.json()
        response_id = data.get("id")
        if isinstance(response_id, str) and response_id.strip():
            token_log["generation_id"] = response_id.strip()

        usage = data.get("usage", {})
        if usage:
            token_log["prompt_tokens"] = usage.get("prompt_tokens", 0)
            token_log["completion_tokens"] = usage.get("completion_tokens", 0)
            token_log["total_tokens"] = usage.get("total_tokens", 0)
            details = usage.get("completion_tokens_details", {}) or {}
            reasoning_tokens = details.get("reasoning_tokens", 0) or 0
            if reasoning_tokens:
                token_log["reasoning_tokens"] = reasoning_tokens
            opencode_usage = usage.get("opencode")
            if isinstance(opencode_usage, dict):
                token_log["opencode"] = {
                    "billing_source": opencode_usage.get("billing_source"),
                    "allowance": opencode_usage.get("allowance"),
                    "list_cost": opencode_usage.get("list_cost"),
                }

        provider_route = data.get("provider")
        if isinstance(provider_route, str) and provider_route:
            token_log["provider_route"] = provider_route

        content = None
        finish_reason = None
        if "choices" in data and len(data["choices"]) > 0:
            choice = data["choices"][0]
            finish_reason = choice.get("finish_reason")
            if finish_reason is not None:
                token_log["finish_reason"] = finish_reason
            msg = choice["message"]
            # Never use 'reasoning' as report content (chain-of-thought leak).
            content = msg.get("content")
            if not (content and content.strip()) and token_log.get("reasoning_tokens"):
                token_log["reasoning_exhausted"] = True
                token_log["error"] = "Reasoning budget exhausted — empty content"
        elif "content" in data and len(data.get("content", [])) > 0:
            content = data["content"][0]["text"]
        else:
            content = str(data)

        # N4: a length-truncated answer is never a valid coaching report; reject
        # it explicitly instead of letting a partial text look like success.
        if finish_reason in ("length", "max_tokens"):
            token_log["truncated"] = True
            token_log["error"] = "Output truncated (finish_reason=length)"
            return None, token_log

        if content and content.strip():
            token_log["output_chars"] = len(content)
            if not token_log.get("completion_tokens"):
                token_log["completion_tokens"] = len(content) // 4
                token_log["total_tokens"] = (
                    token_log.get("estimated_input_tokens", 0) + token_log["completion_tokens"]
                )

        # Cost estimate (prefer provider-reported cost when present, e.g. OpenRouter).
        # OpenCode Go reports usage.cost=0 because calls draw from the subscription
        # allowance, but returns opencode.list_cost (API list price) and allowance;
        # use list_cost as the comparable API cost and keep allowance separately.
        pt = token_log.get("prompt_tokens", token_log.get("estimated_input_tokens", 0))
        ct = token_log.get("completion_tokens", 0)
        reported_cost = usage.get("cost") if isinstance(usage, dict) else None
        reported_num = (
            float(reported_cost)
            if isinstance(reported_cost, (int, float)) and not isinstance(reported_cost, bool)
            else None
        )
        opencode_usage = usage.get("opencode") if isinstance(usage, dict) else None
        list_cost = opencode_usage.get("list_cost") if isinstance(opencode_usage, dict) else None
        list_num = (
            float(list_cost)
            if isinstance(list_cost, (int, float)) and not isinstance(list_cost, bool)
            else None
        )
        allowance = opencode_usage.get("allowance") if isinstance(opencode_usage, dict) else None
        if isinstance(allowance, (int, float)) and not isinstance(allowance, bool):
            token_log["allowance_usd"] = round(float(allowance), 8)
        if list_num is not None:
            token_log["list_cost_usd"] = round(list_num, 8)
        if reported_num is not None and (reported_num > 0 or list_num is None):
            token_log["reported_cost_usd"] = round(reported_num, 8)
            token_log["cost_usd"] = round(reported_num, 6)
            token_log["cost_basis"] = "provider_reported"
        elif list_num is not None:
            token_log["cost_usd"] = round(list_num, 6)
            token_log["cost_basis"] = "opencode_list_cost"
        elif reported_num is not None:
            token_log["reported_cost_usd"] = round(reported_num, 8)
            token_log["cost_usd"] = round(reported_num, 6)
            token_log["cost_basis"] = "provider_reported"
        else:
            token_log["cost_usd"] = round(_estimate_cost(provider_name, pt, ct), 6)
            token_log["cost_basis"] = "provider_estimate"

        return content, token_log

    except httpx.TimeoutException as e:
        token_log["error"] = f"Timeout: {e}"
        return None, token_log
    except Exception as e:
        token_log["error"] = f"{type(e).__name__}: {e}"
        return None, token_log
    finally:
        token_log["latency_s"] = round(time.perf_counter() - started, 3)


# ── Coaching prompt ────────────────────────────────────────────────────────

DBCL_GUARD = """=== GUARD: DBCL v1.1 ===
You are a chess narrator. You MUST NOT make chess claims (check, block, capture, eval)
that are not explicitly present in the BlunderFactSheet or pattern data fields below.
If a claim type is not in the fact sheet, do NOT narrate it.
Every eval number must match eval_before/eval_after/engine_lines[].eval_cp within +-20cp.
Patterns are hypotheses with evidence, not facts.
Unknown = silence, not assumption.
If you encounter a fact not present in the supplied data, write [UNSUPPORTED CLAIM: <fact>]
and do not continue narration past that point.
=== END GUARD ===

"""

COACHING_SYSTEM_PROMPT = (
    DBCL_GUARD
    + """You are a chess coach analyzing a player's game data.
You are given DETERMINISTIC data from Stockfish analysis + pattern detection.
Your task is to produce a human-readable coaching report.

RULES (strict -- never violate these):
1. DO NOT invent any evidence, patterns, or statistics not present in the data
2. DO NOT claim findings not supported by the data -- use hedging language
3. You MAY group related patterns, prioritize by severity, and suggest training focus
4. Always structure output as: summary -> prioritized findings -> actionable recommendations
5. If data is ambiguous or insufficient, say so explicitly
6. Use plain language suitable for a club-level chess player (1200-1800 Elo)
7. NEVER say "you always" or "you never" -- patterns are tendencies, not absolutes
8. Output ONLY the final coaching report. Do NOT include any reasoning, planning,
   meta-commentary, or narration of your thinking process -- reply directly with
   the report itself.

Write in Czech."""
)


NARRATIVE_SYSTEM_PROMPT = (
    DBCL_GUARD
    + """You rewrite verified single-game chess facts into a short human coaching
narrative in Czech. You are a master coach, not a data reporter.

Never output fields, FEN, centipawns, ply numbers, legal moves, engine lines,
confidence/support numbers, [DATA]/[IM] labels, tables, or technical jargon.
Use at most three numbers in the whole answer; prefer plain words.
The user has the full deterministic dashboard next to this text — add story,
priority and one concrete habit, never a second data dump.
Respond with exactly four short sections in this order:
## Co se stalo
## Klíčový moment
## Co se povedlo
## Do další hry
Output ONLY the report itself, no reasoning."""
)


def build_coaching_prompt(
    username: str,
    games_analyzed: int,
    patterns: list[dict],
    weakness_report: Optional[dict] = None,
    game_summaries: Optional[list[dict]] = None,
) -> str:
    lines = [
        f"Player: {username}",
        f"Games analyzed: {games_analyzed}",
        "",
    ]

    # Per-game summaries (from Level 2 LLM cache) — lighter than raw data
    if game_summaries:
        lines.append("=== Per-Game LLM Analysis ===")
        for gs in game_summaries:
            gid = gs.get("game_id", "?")
            color = gs.get("color", "?")
            acpl = gs.get("acpl", "?")
            blunders = gs.get("blunders", "?")
            summary = gs.get("llm_summary", "")
            lines.append(f"- {gid} ({color}): ACPL={acpl}, blunders={blunders}")
            if summary:
                lines.append(f"  Analysis: {summary}")
            lines.append("")

    lines.append("=== Pattern Detection Results ===")
    if patterns:
        for p in patterns:
            s = p.get("severity", "?").upper()
            pid = p.get("pattern_id", "?")
            name = p.get("pattern_name", "?")
            conf = p.get("confidence", "?")
            freq = p.get("frequency", "?")
            lines.append(f"- [{s}] {pid}: {name} (confidence: {conf}%, frequency: {freq})")
            h = p.get("hypothesis")
            if h:
                lines.append(f"  Hypothesis: {h}")
            m = p.get("mitigation")
            if m:
                lines.append(f"  Mitigation: {m}")
            lines.append("")
    else:
        lines.append("(no patterns detected)")
        lines.append("")
    if weakness_report:
        lines.append("=== Weakness Report ===")
        wr = weakness_report
        lines.append(f"Total ACPL: {wr.get('total_acpl', '?')}")
        lines.append(f"Blunders: {wr.get('blunder_count', '?')}")
        lines.append(f"Mistakes: {wr.get('mistake_count', '?')}")
        lines.append(f"Inaccuracies: {wr.get('inaccuracy_count', '?')}")
        pw = wr.get("phase_weaknesses")
        if pw:
            lines.append("Phase breakdown:")
            for phase, stats in pw.items():
                lines.append(
                    f"  {phase}: ACPL {stats.get('acpl', '?')}, blunders {stats.get('blunders', '?')}"
                )
        leaky = wr.get("leaky_openings")
        if leaky:
            lines.append("Leaky openings:")
            for o in leaky:
                lines.append(
                    f"  {o.get('name', '?')}: {o.get('games', '?')} games, {o.get('blunders', '?')} blunders"
                )
        tw = wr.get("top_weaknesses")
        if tw:
            lines.append("Top weaknesses:")
            for w in tw:
                lines.append(f"  - {w}")
    lines.append("")
    lines.append("=== INSTRUCTIONS ===")
    lines.append("Produce a coaching report with these sections:")
    lines.append("1. **Summary** (2-3 sentences)")
    lines.append("2. **Priority Issues** (ranked by severity x frequency)")
    lines.append("3. **Training Recommendations** (concrete, actionable)")
    lines.append("4. **Strengths** (patterns that show good play)")
    lines.append("5. **Next Session Focus**")
    return "\n".join(lines)


# ── Fallback ───────────────────────────────────────────────────────────────


def _fallback_report(
    username: str, games_analyzed: int, patterns: list[dict], weakness_report: Optional[dict] = None
) -> str:
    lines = [
        f"# Coaching Report: {username}",
        "",
        "_LLM coaching unavailable after cascade fallback._",
        "",
        "## Raw Pipeline Data",
        "",
        f"**Games analyzed:** {games_analyzed}",
        "",
    ]
    if patterns:
        lines.append("### Detected Patterns")
        for p in patterns:
            s = p.get("severity", "?").upper()
            pid = p.get("pattern_id", "?")
            name = p.get("pattern_name", "?")
            conf = p.get("confidence", "?")
            lines.append(f"- **[{s}] {pid}: {name}** — confidence {conf}%")
            h = p.get("hypothesis")
            if h:
                lines.append(f"  -> {h}")
        lines.append("")
    if weakness_report:
        lines.append("### Weakness Report")
        acpl = weakness_report.get("total_acpl")
        if acpl is not None:
            lines.append(f"- ACPL: {acpl}")
        lines.append("")
    lines.append("---")
    return "\n".join(lines)


# ── Public API ─────────────────────────────────────────────────────────────


def generate_coaching_report_with_logs(
    username: str,
    games_analyzed: int,
    patterns: list[dict],
    weakness_report: Optional[dict] = None,
    cascade_order: Optional[list[str]] = None,
    game_summaries: Optional[list[dict]] = None,
) -> tuple[str, list[dict]]:
    if cascade_order is None:
        default = os.environ.get("DEFAULT_PROVIDER", "").strip().lower()
        if default == "deepseek":
            cascade_order = ["DeepSeek V4 Flash", "OpenCode Go"]
        else:
            cascade_order = ["OpenCode Go", "DeepSeek V4 Flash"]

    user_prompt = build_coaching_prompt(
        username, games_analyzed, patterns, weakness_report, game_summaries
    )
    cascade_log = []

    for order_name in cascade_order:
        provider_config = next((p for p in PROVIDERS if p["name"] == order_name), None)
        if not provider_config:
            cascade_log.append(
                {"provider": order_name, "skipped": True, "error": "Unknown provider"}
            )
            continue
        api_key = os.environ.get(provider_config["api_key_var"], "")
        if not api_key:
            cascade_log.append({"provider": order_name, "skipped": True, "error": "No API key"})
            continue
        from lichess_analyzer_mcp.services import provider_health

        if not provider_health.should_attempt(order_name):
            cascade_log.append(
                {"provider": order_name, "skipped": True, "error": "Negative cache (recent 4xx)"}
            )
            continue
        content, token_log = _call_llm(COACHING_SYSTEM_PROMPT, user_prompt, provider_config)
        provider_health.record_result(
            order_name, token_log.get("http_status"), token_log.get("error")
        )
        cascade_log.append(token_log)
        # Validate: reject empty/echo responses, try next provider
        if content is not None and content.strip() and len(content.strip()) >= 50:
            if "=== INSTRUCTIONS ===" not in content:
                return content, cascade_log
            token_log["error"] = (
                token_log.get("error")
                or "Invalid LLM output (echoed instructions) — trying next provider"
            )
        elif content is not None:
            token_log["error"] = (
                token_log.get("error")
                or "Invalid LLM output (empty/too short) — trying next provider"
            )

    # ── Deterministic report — not an LLM, explicitly labelled ──
    try:
        from lichess_analyzer_mcp.services.ide_fallback import (
            generate_deterministic_report as _det_report,
        )
        from lichess_analyzer_mcp.services.ide_fallback import (
            is_ide_available as _ide_avail,
        )

        if _ide_avail():
            det_content, det_log = _det_report(user_prompt, COACHING_SYSTEM_PROMPT)
            if det_content and det_content.strip() and len(det_content.strip()) >= 50:
                if "=== INSTRUCTIONS ===" not in det_content:
                    cascade_log.append(det_log)
                    return det_content, cascade_log
    except Exception as e:
        cascade_log.append({"provider": "Deterministic report", "error": f"fallback failed: {e}"})

    fallback = _fallback_report(username, games_analyzed, patterns, weakness_report)
    return fallback, cascade_log


def generate_coaching_report(
    username: str,
    games_analyzed: int,
    patterns: list[dict],
    weakness_report: Optional[dict] = None,
    game_summaries: Optional[list[dict]] = None,
) -> str:
    report, _ = generate_coaching_report_with_logs(
        username,
        games_analyzed,
        patterns,
        weakness_report,
        game_summaries=game_summaries,
    )
    return report


def is_llm_available() -> bool:
    """True only when a real LLM provider is configured and not in negative cache.

    The deterministic report is NOT an LLM and must never make this return True
    (P0.3).
    """
    from lichess_analyzer_mcp.services import provider_health

    return any(
        os.environ.get(p["api_key_var"], "") and provider_health.should_attempt(p["name"])
        for p in PROVIDERS
    )


def verify_api_keys() -> list[dict]:
    """Lightweight health check: verify each configured API key with a minimal API call.
    Returns list of {provider, key_set, valid, error}."""
    import httpx

    results = []
    for prov in PROVIDERS:
        key = os.environ.get(prov["api_key_var"], "")
        if not key:
            results.append(
                {"provider": prov["name"], "key_set": False, "valid": False, "error": "No key set"}
            )
            continue
        model = os.environ.get(prov["model_var"], prov["default_model"])
        try:
            resp = httpx.post(
                f"{prov['base_url']}/chat/completions",
                headers=_build_headers(prov, key),
                json={
                    "model": model,
                    "messages": [{"role": "user", "content": "ping"}],
                    "max_tokens": 1,
                },
                timeout=10.0,
            )
            if resp.status_code == 200:
                results.append(
                    {"provider": prov["name"], "key_set": True, "valid": True, "error": None}
                )
            elif resp.status_code == 401:
                results.append(
                    {
                        "provider": prov["name"],
                        "key_set": True,
                        "valid": False,
                        "error": "Invalid API key (401)",
                    }
                )
            elif resp.status_code == 402:
                results.append(
                    {
                        "provider": prov["name"],
                        "key_set": True,
                        "valid": False,
                        "error": "Insufficient credits (402)",
                    }
                )
            elif resp.status_code == 429:
                results.append(
                    {
                        "provider": prov["name"],
                        "key_set": True,
                        "valid": True,
                        "error": "Rate limited (429) — key valid but throttled",
                    }
                )
            else:
                results.append(
                    {
                        "provider": prov["name"],
                        "key_set": True,
                        "valid": False,
                        "error": f"HTTP {resp.status_code}",
                    }
                )
        except httpx.TimeoutException:
            results.append(
                {
                    "provider": prov["name"],
                    "key_set": True,
                    "valid": True,
                    "error": "Timeout — provider unreachable, key assumed valid",
                }
            )
        except Exception as e:
            results.append(
                {
                    "provider": prov["name"],
                    "key_set": True,
                    "valid": False,
                    "error": f"{type(e).__name__}: {e}",
                }
            )
    return results


def get_llm_status() -> dict:
    from lichess_analyzer_mcp.services import provider_health

    health = provider_health.snapshot()
    available = []
    for p in PROVIDERS:
        entry: dict[str, Any] = {
            "provider": p["name"],
            "model": os.environ.get(p["model_var"], p["default_model"]),
        }
        entry["key_set"] = bool(os.environ.get(p["api_key_var"], ""))
        entry["healthy"] = provider_health.should_attempt(p["name"])
        if p["name"] in health:
            entry["health"] = health[p["name"]]
        available.append(entry)

    active = None
    for p in PROVIDERS:
        if PINNED_PROVIDER and p["name"].lower() != PINNED_PROVIDER.lower():
            continue
        if os.environ.get(p["api_key_var"], "") and provider_health.should_attempt(p["name"]):
            active = p["name"]
            break

    mode = os.environ.get("PIPELINE_MODE", "auto")
    configured = [p for p in PROVIDERS if os.environ.get(p["api_key_var"], "")]
    return {
        "available": available,
        "total_configured": len(configured),
        "active_provider": active,
        "pinned_provider": PINNED_PROVIDER or None,
        "deterministic_fallback": True,
        "pipeline_mode": mode,
    }


# ── Pipeline orchestrator ──────────────────────────────────────────────────


def run_coaching_pipeline(
    username: str,
    game_ids: list[str],
    game_colors: Optional[list[str]] = None,
    patterns: Optional[list[dict]] = None,
    weakness_report: Optional[dict] = None,
    cascade_order: Optional[list[str]] = None,
    mode: str = "auto",
    force_llm_cache: bool = False,
) -> tuple[str, list[dict], dict]:
    """Orchestruje LLM cast pipeline dle zvoleneho rezimu.

    Mode:
      "auto"        — N≤30 → mono, N>30 → incremental
      "mono"        — jeden LLM call s raw daty (monolit)
      "incremental" — per-game LLM cache + aggregate se summaries

    Returns: (report, cascade_log, meta)
      meta = {"mode": str, "games_analyzed": int, "per_game_calls": int, "per_game_tokens": int}
    """
    from lichess_analyzer_mcp.services.game_llm_cache import (
        analyze_game_llm,
        get_all_game_summaries,
    )

    n = len(game_ids)
    env_mode = os.environ.get("PIPELINE_MODE", "").strip().lower()
    effective_mode = (
        mode if mode != "auto" else (env_mode or ("mono" if n <= 30 else "incremental"))
    )

    meta: dict[str, Any] = {
        "mode": effective_mode,
        "games_analyzed": n,
        "per_game_calls": 0,
        "per_game_tokens": 0,
    }

    if effective_mode == "mono":
        report, log = generate_coaching_report_with_logs(
            username=username,
            games_analyzed=n,
            patterns=patterns or [],
            weakness_report=weakness_report,
            cascade_order=cascade_order,
            game_summaries=None,
        )
        return report, log, meta

    # incremental
    colors = game_colors or ["white"] * n
    per_game_tokens = 0
    for i, gid in enumerate(game_ids):
        result = analyze_game_llm(gid, colors[i], force=force_llm_cache)
        if result and result.get("token_log"):
            per_game_tokens += result["token_log"].get("total_tokens", 0)
        meta["per_game_calls"] += 1

    summaries = get_all_game_summaries(game_ids)
    report, log = generate_coaching_report_with_logs(
        username=username,
        games_analyzed=n,
        patterns=patterns or [],
        weakness_report=weakness_report,
        cascade_order=cascade_order,
        game_summaries=summaries,
    )
    meta["per_game_tokens"] = per_game_tokens
    return report, log, meta
