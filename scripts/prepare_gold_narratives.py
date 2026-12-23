"""Prepare research-informed gold-set narrative requests and submissions.

Default mode is offline: builds one versioned request per approved gold
candidate from its reference vector (render fact pack + gold-v1 prompt).
`--generate` is the explicit provider path; it calls the configured LLM
provider and writes a submission JSON accepted by evaluate_narrative_gold.py.

Usage:
    python -X utf8 scripts/prepare_gold_narratives.py
    python -X utf8 scripts/prepare_gold_narratives.py --generate --out data/narrative_gold_submissions.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
from collections.abc import Callable, Mapping
from typing import Any

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
if SRC not in sys.path:
    sys.path.insert(0, SRC)

from lichess_analyzer_mcp.services.narrative_gold import (  # noqa: E402
    GOLD_NARRATIVE_PROMPT_VERSION,
    build_prompt_for_variant,
    prompt_contract,
)
from lichess_analyzer_mcp.services.narrative_pipeline import (  # noqa: E402
    narrative_profile_key,
    resolve_narrative_selection,
)
from lichess_analyzer_mcp.services.narrative_vector import (  # noqa: E402
    render_fact_pack_v2,
)

REQUEST_SCHEMA = "narrative_gold_requests"
SUBMISSION_SCHEMA = "narrative_gold_submissions"
SCHEMA_VERSION = "0.1"
DEFAULT_CHAR_LIMIT = 1600


def prepare_bundle(
    gold: dict[str, Any],
    *,
    char_limit: int = DEFAULT_CHAR_LIMIT,
    prompt_variant: str = GOLD_NARRATIVE_PROMPT_VERSION,
) -> dict[str, Any]:
    """Build deterministic gold-set requests from the approved manifest."""
    candidates = gold.get("candidates")
    if not isinstance(candidates, list):
        raise ValueError("gold manifest has no candidates list")
    contract = prompt_contract(prompt_variant)
    system_prompt = str(contract.pop("system_prompt"))
    requests: list[dict[str, Any]] = []
    for index, candidate in enumerate(candidates, 1):
        if not isinstance(candidate, dict):
            continue
        vector = candidate.get("reference_vector")
        if not isinstance(vector, dict):
            raise ValueError(f"candidate {index}: missing reference_vector")
        fact_pack = render_fact_pack_v2(vector)
        requests.append(
            {
                "fixture_id": f"gold-{index:02d}",
                "game_id": str(candidate.get("game_id") or ""),
                "color": str(candidate.get("color") or ""),
                "split": candidate.get("split"),
                "depth": candidate.get("depth"),
                "char_limit": int(char_limit),
                "reference_vector_hash": vector.get("hash"),
                "prompt_version": contract["prompt_version"],
                "prompt_hash": contract["prompt_hash"],
                "fact_pack": fact_pack,
                "user_prompt": build_prompt_for_variant(
                    fact_pack,
                    int(char_limit),
                    variant=prompt_variant,
                ),
            }
        )
    return {
        "schema": REQUEST_SCHEMA,
        "version": SCHEMA_VERSION,
        "gold_schema": gold.get("schema"),
        "gold_version": gold.get("version"),
        "char_limit": int(char_limit),
        "prompt": contract,
        "system_prompt": system_prompt,
        "requests": requests,
    }


def _key(game_id: str, color: str) -> str:
    return f"{game_id}:{color}"


def _slug(value: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "_", str(value or "").strip())
    return slug.strip("._-") or "default"


def run_identity(
    bundle: dict[str, Any],
    *,
    pipeline_depth: str,
    draft_selection: Mapping[str, str] | None,
    editor_selection: Mapping[str, str] | None,
) -> dict[str, Any]:
    """D54 run identity: everything that changes the generated narrative.

    Records may be reused across runs only when this identity (or its legacy
    fallback fields) matches; otherwise the provider must be called again.
    """
    prompt_meta = bundle.get("prompt") if isinstance(bundle.get("prompt"), dict) else {}
    identity: dict[str, Any] = {
        "prompt_version": prompt_meta.get("prompt_version"),
        "prompt_hash": prompt_meta.get("prompt_hash"),
        "char_limit": int(bundle.get("char_limit") or DEFAULT_CHAR_LIMIT),
        "gold_schema": bundle.get("gold_schema"),
        "gold_version": bundle.get("gold_version"),
        "pipeline_depth": pipeline_depth,
        "draft_selection": dict(draft_selection or {}),
        "editor_selection": dict(editor_selection or {}),
        "runner_commit": _runner_commit(),
    }
    blob = json.dumps(identity, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    identity["run_id"] = hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]
    return identity


def _runner_commit() -> str | None:
    import subprocess

    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    commit = str(out.stdout or "").strip()
    return commit or None


def _legacy_reusable(item: dict[str, Any], identity: dict[str, Any]) -> bool:
    """Pre-D54 records carry no run_id; reuse only on explicit field matches."""
    if identity["prompt_hash"] and str(item.get("prompt_hash") or "") != identity["prompt_hash"]:
        return False
    if str(item.get("pipeline_depth") or "compact") != identity["pipeline_depth"]:
        return False
    provider = str(item.get("provider") or "")
    if not provider:
        return True
    stage = (
        identity["editor_selection"]
        if identity["pipeline_depth"] == "deep"
        else identity["draft_selection"]
    )
    expected_provider = str(stage.get("provider") or "")
    if expected_provider and provider != expected_provider:
        return False
    expected_model = str(stage.get("model") or "")
    if expected_model and str(item.get("model") or "") not in ("", expected_model):
        return False
    return True


def _write_json(path: str, payload: dict[str, Any]) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def _model_from_log(cascade_log: list[Any], provider: str) -> str | None:
    for entry in cascade_log:
        if not isinstance(entry, dict) or entry.get("skipped"):
            continue
        if entry.get("provider") == provider and entry.get("model"):
            return str(entry["model"])
    for entry in cascade_log:
        if isinstance(entry, dict) and entry.get("model") and not entry.get("skipped"):
            return str(entry["model"])
    return None


def _load_existing(path: str) -> dict[str, dict[str, Any]]:
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(data, dict) or not isinstance(data.get("narratives"), list):
        return {}
    return {
        _key(str(item.get("game_id") or ""), str(item.get("color") or "")): item
        for item in data["narratives"]
        if isinstance(item, dict)
    }


def _default_call(
    bundle: dict[str, Any],
    timeout_s: float,
    *,
    pipeline_depth: str = "compact",
    draft_selection: dict[str, str] | None = None,
    editor_selection: dict[str, str] | None = None,
) -> Callable[[str, str], tuple[str | None, list[dict[str, Any]], bool, str]]:
    from scripts.coach import _load_env

    _load_env()
    from lichess_analyzer_mcp.services.coaching_base import safe_llm_call
    from lichess_analyzer_mcp.services.narrative_pipeline import run_narrative_pipeline

    system_prompt = str(bundle["system_prompt"])
    char_limit = int(bundle.get("char_limit") or 1600)
    requests = bundle.get("requests") if isinstance(bundle.get("requests"), list) else []
    fact_by_context = {
        f"gold:{item.get('fixture_id')}": str(item.get("fact_pack") or "")
        for item in requests
        if isinstance(item, dict)
    }

    def call(prompt: str, context: str) -> tuple[str | None, list[dict[str, Any]], bool, str]:
        def stage(
            system: str,
            user: str,
            selection: dict[str, str] | None,
            stage_timeout: float | None,
        ) -> tuple[str | None, list[dict[str, Any]], bool, str]:
            kwargs: dict[str, Any] = {}
            if selection and selection.get("provider"):
                kwargs["provider_name"] = selection["provider"]
            if selection and selection.get("model"):
                kwargs["model"] = selection["model"]
            return safe_llm_call(
                user,
                context,
                timeout_s=stage_timeout if stage_timeout is not None else timeout_s,
                system_prompt=system,
                **kwargs,
            )

        result = run_narrative_pipeline(
            prompt,
            system_prompt,
            fact_by_context.get(context, ""),
            char_limit,
            depth=pipeline_depth,
            call_stage=stage,
            draft_selection=draft_selection,
            editor_selection=editor_selection,
            timeout_s=timeout_s,
        )
        return (
            result["report"],
            result["cascade_log"],
            result["exhausted"],
            result["provider"],
        )

    return call


def generate_submissions(
    bundle: dict[str, Any],
    out_path: str,
    *,
    timeout_s: float = 25.0,
    limit: int = 0,
    call_fn: Callable[[str, str], tuple[str | None, list[dict[str, Any]], bool, str]] | None = None,
    pipeline_depth: str = "compact",
    draft_selection: dict[str, str] | None = None,
    editor_selection: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Call the provider for missing requests and persist a submission JSON."""
    requests = bundle.get("requests")
    if not isinstance(requests, list):
        raise ValueError("request bundle has no requests list")
    requested_keys = {
        _key(str(request.get("game_id") or ""), str(request.get("color") or ""))
        for request in requests
        if isinstance(request, dict)
    }
    identity = run_identity(
        bundle,
        pipeline_depth=pipeline_depth,
        draft_selection=draft_selection,
        editor_selection=editor_selection,
    )
    existing = {
        key: value
        for key, value in _load_existing(out_path).items()
        if key in requested_keys
        and (
            (str(value.get("run_id") or "") and value.get("run_id") == identity["run_id"])
            or (not value.get("run_id") and _legacy_reusable(value, identity))
        )
    }
    failures: list[dict[str, Any]] = []
    call = call_fn or _default_call(
        bundle,
        timeout_s,
        pipeline_depth=pipeline_depth,
        draft_selection=draft_selection,
        editor_selection=editor_selection,
    )
    processed = 0
    for request in requests:
        if limit and processed >= limit:
            break
        game_id = str(request.get("game_id") or "")
        color = str(request.get("color") or "")
        key = _key(game_id, color)
        if existing.get(key, {}).get("text"):
            continue
        processed += 1
        started = time.perf_counter()
        try:
            report, cascade_log, exhausted, provider = call(
                str(request.get("user_prompt") or ""),
                f"gold:{request.get('fixture_id')}",
            )
        except Exception as exc:  # provider path must remain resumable
            failures.append(
                {
                    "game_id": game_id,
                    "color": color,
                    "fixture_id": request.get("fixture_id"),
                    "error": type(exc).__name__,
                }
            )
            continue
        if not report or provider in ("", "none", "deterministic", "data_dump"):
            failures.append(
                {
                    "game_id": game_id,
                    "color": color,
                    "fixture_id": request.get("fixture_id"),
                    "error": "no_llm_report",
                    "exhausted": bool(exhausted),
                }
            )
            continue
        model = _model_from_log(cascade_log if isinstance(cascade_log, list) else [], provider)
        usage_entry = next(
            (
                entry
                for entry in (cascade_log if isinstance(cascade_log, list) else [])
                if isinstance(entry, dict)
                and not entry.get("skipped")
                and entry.get("provider") == provider
            ),
            {},
        )
        existing[key] = {
            "game_id": game_id,
            "color": color,
            "fixture_id": request.get("fixture_id"),
            "split": request.get("split"),
            "text": report,
            "provider": provider,
            "model": model,
            "chars": len(report),
            "run_id": identity["run_id"],
            "prompt_version": request.get("prompt_version"),
            "prompt_hash": request.get("prompt_hash"),
            "reference_vector_hash": request.get("reference_vector_hash"),
            "pipeline_depth": pipeline_depth,
            "latency_s": round(time.perf_counter() - started, 2),
            "usage": {
                "prompt_tokens": usage_entry.get("prompt_tokens"),
                "completion_tokens": usage_entry.get("completion_tokens"),
                "reasoning_tokens": usage_entry.get("reasoning_tokens"),
                "cost_usd": usage_entry.get("cost_usd"),
                "provider_route": usage_entry.get("provider_route"),
            },
        }
        payload = {
            "schema": SUBMISSION_SCHEMA,
            "version": SCHEMA_VERSION,
            "prompt": bundle.get("prompt"),
            "run_identity": identity,
            "narratives": sorted(
                existing.values(),
                key=lambda item: (str(item.get("fixture_id") or ""), str(item.get("game_id"))),
            ),
            "failures": failures,
        }
        _write_json(out_path, payload)
    payload = {
        "schema": SUBMISSION_SCHEMA,
        "version": SCHEMA_VERSION,
        "prompt": bundle.get("prompt"),
        "run_identity": identity,
        "narratives": sorted(
            existing.values(),
            key=lambda item: (str(item.get("fixture_id") or ""), str(item.get("game_id"))),
        ),
        "failures": failures,
    }
    _write_json(out_path, payload)
    return payload


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__ or "")
    parser.add_argument(
        "--gold",
        default=os.path.join(ROOT, "data", "narrative_gold_candidates.json"),
    )
    parser.add_argument("--out", default="")
    parser.add_argument("--char-limit", type=int, default=DEFAULT_CHAR_LIMIT)
    parser.add_argument(
        "--prompt-variant",
        choices=("gold-v1", "gold-v2", "gold-v3", "base-v2"),
        default=GOLD_NARRATIVE_PROMPT_VERSION,
    )
    parser.add_argument("--generate", action="store_true")
    parser.add_argument("--timeout-s", type=float, default=25.0)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument(
        "--pipeline-depth",
        choices=("compact", "deep"),
        default="compact",
        help="compact = one LLM call; deep = draft + factual-editor pass",
    )
    parser.add_argument("--draft-profile", default="default")
    parser.add_argument(
        "--editor-profile",
        default="",
        help="Profile for the deep editor pass (default: same as --draft-profile).",
    )
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    with open(args.gold, encoding="utf-8") as handle:
        gold = json.load(handle)
    bundle = prepare_bundle(
        gold,
        char_limit=args.char_limit,
        prompt_variant=args.prompt_variant,
    )
    suffix = (
        ""
        if args.prompt_variant == GOLD_NARRATIVE_PROMPT_VERSION
        else f"_{args.prompt_variant.replace('-', '_')}"
    )
    draft_selection = resolve_narrative_selection(args.draft_profile)
    editor_selection = resolve_narrative_selection(args.editor_profile or args.draft_profile)
    config_suffix = f"_{args.pipeline_depth}"
    config_suffix += f"_{_slug(narrative_profile_key(draft_selection))}"
    if args.pipeline_depth == "deep":
        config_suffix += f"_ed{_slug(narrative_profile_key(editor_selection))}"
    if args.generate:
        out = args.out or os.path.join(
            ROOT, "data", f"narrative_gold_submissions{suffix}{config_suffix}.json"
        )
        result = generate_submissions(
            bundle,
            out,
            timeout_s=args.timeout_s,
            limit=args.limit,
            pipeline_depth=args.pipeline_depth,
            draft_selection=draft_selection,
            editor_selection=editor_selection,
        )
        print(
            json.dumps(
                {
                    "out": out,
                    "narratives": len(result["narratives"]),
                    "failures": len(result["failures"]),
                    "prompt_version": bundle["prompt"]["prompt_version"],
                },
                ensure_ascii=False,
            )
        )
        return 0
    out = args.out or os.path.join(ROOT, "data", f"narrative_gold_requests{suffix}.json")
    _write_json(out, bundle)
    print(
        json.dumps(
            {
                "out": out,
                "requests": len(bundle["requests"]),
                "prompt_version": bundle["prompt"]["prompt_version"],
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
