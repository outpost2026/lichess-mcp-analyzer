"""Catalogue of allowlisted narrative LLM profiles (configuration, not contract).

This module is intentionally NOT part of ``narrative_v2._contract_source_hash``:
adding or removing a model choice must never invalidate cached narratives.
Only the profile -> (provider, model) mapping lives here; prompts, validators
and the pipeline stay in ``narrative_pipeline.py`` / ``narrative_v2.py``.

OpenRouter model ids below were checked against https://openrouter.ai/api/v1/models
(2026-12-27). OpenRouter is the overflow channel when the OpenCode Go limits are
exhausted: `glm_or` is the same model the OpenCode Go `glm` profile uses,
`glm_free` is its free variant, and the rest are inexpensive multilingual models
from other families. `deepseek/deepseek-v4.1-flash-1214` is intentionally NOT
listed: docs/05 records that via OpenRouter its route can spend the whole 5000
token budget on reasoning. New overflow profiles are catalogue-verified only (no
live narration smoke yet).
"""

from __future__ import annotations

PROFILE_DEFINITIONS: dict[str, dict[str, str]] = {
    "default": {
        "label": "Výchozí kanál (env/automaticky)",
        "provider": "",
        "model": "",
    },
    "luna": {
        "label": "OpenRouter · openai/gpt-6-luna",
        "provider": "OpenRouter",
        "model": "openai/gpt-6-luna",
    },
    "haiku": {
        "label": "OpenRouter · anthropic/claude-haiku-5.5",
        "provider": "OpenRouter",
        "model": "anthropic/claude-haiku-5.5",
    },
    "glm": {
        "label": "OpenCode Go · glm-5.3-flash",
        "provider": "OpenCode Go",
        "model": "glm-5.3-flash",
    },
    "deepseek": {
        "label": "OpenCode Go · deepseek-v4.1-flash (1214)",
        "provider": "OpenCode Go",
        "model": "deepseek-v4.1-flash",
    },
    "big_pickle": {
        "label": "OpenCode Zen · big-pickle (free)",
        "provider": "OpenCode Zen",
        "model": "big-pickle",
    },
    "sonnet": {
        "label": "OpenRouter · anthropic/claude-sonnet-5.6",
        "provider": "OpenRouter",
        "model": "anthropic/claude-sonnet-5.6",
    },
    "mimo": {
        "label": "OpenRouter · xiaomi/mimo-v2.6-flash",
        "provider": "OpenRouter",
        "model": "xiaomi/mimo-v2.6-flash",
    },
    "mistral": {
        "label": "OpenRouter · mistralai/mistral-large-2512",
        "provider": "OpenRouter",
        "model": "mistralai/mistral-large-2512",
    },
    # --- OpenRouter overflow models (added 2026-12-27, ext 0.8.6) ---
    "glm_or": {
        "label": "OpenRouter · z-ai/glm-5.3-flash",
        "provider": "OpenRouter",
        "model": "z-ai/glm-5.3-flash",
    },
    "glm_free": {
        "label": "OpenRouter · z-ai/glm-5.3:free (free)",
        "provider": "OpenRouter",
        "model": "z-ai/glm-5.3:free",
    },
    "gemini_flash": {
        "label": "OpenRouter · google/gemini-3.8-flash",
        "provider": "OpenRouter",
        "model": "google/gemini-3.8-flash",
    },
    "gemini_lite": {
        "label": "OpenRouter · google/gemini-3.1-flash-lite",
        "provider": "OpenRouter",
        "model": "google/gemini-3.1-flash-lite",
    },
    "qwen_flash": {
        "label": "OpenRouter · qwen/qwen3.8-flash",
        "provider": "OpenRouter",
        "model": "qwen/qwen3.8-flash",
    },
    "kimi_flash": {
        "label": "OpenRouter · moonshotai/kimi-k3.2-flash",
        "provider": "OpenRouter",
        "model": "moonshotai/kimi-k3.2-flash",
    },
    "mistral_flash": {
        "label": "OpenRouter · mistralai/mistral-5-flash",
        "provider": "OpenRouter",
        "model": "mistralai/mistral-5-flash",
    },
    "grok": {
        "label": "OpenRouter · x-ai/grok-4.3",
        "provider": "OpenRouter",
        "model": "x-ai/grok-4.3",
    },
    "custom": {
        "label": "Vlastní provider a model",
        "provider": "",
        "model": "",
    },
}
