"""Multi-stage narrative LLM pipeline and explicit provider/model selection.

`compact` is the historical single-call path (one provider call).
`deep` uses the same grounded facts; after the draft a deterministic
claim/quality/format/specificity gate decides whether a strict factual editor
is needed. A clean draft is returned directly (`editor_skipped=true`); only a
draft that fails the gate is rewritten by an editor that may only keep or
delete claims supported by the fact pack. No stage invents new chess facts;
final output is still validated by the same narrative contract and
deterministic gate.

Provider/model selection is explicit and allowlisted by provider name; keys
remain in the process environment (`.env`), never in prompts or responses.
"""

from __future__ import annotations

import re
import time
from collections.abc import Callable, Mapping
from typing import Any

NARRATIVE_DEPTHS = ("compact", "deep")
DEFAULT_NARRATIVE_DEPTH = "compact"
DEFAULT_PROFILE = "default"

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
    "custom": {
        "label": "Vlastní provider a model",
        "provider": "",
        "model": "",
    },
}
_MODEL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/@+-]{0,95}$")

NARRATIVE_EDITOR_SYSTEM_PROMPT = """Jsi přísný faktický redaktor českého šachového
trenérského rozboru. Dostaneš OVĚŘENÁ FAKTA a NÁVRH ROZBORU. Uprav NÁVRH tak,
aby obstál před hráčem i před kontrolou vůči faktům:

1. Zachovej přesně strukturu ## Co se stalo, ## Klíčový moment, ## Co se
   povedlo, ## Do další hry, český jazyk, tykání a limit znaků ze zadání.
2. Zachovej kauzální tok návrhu (stav → protože/tudíž následek → ale zlom →
   tudíž výsledek); nepřeváděj ho na chronologický výčet přes „a potom“.
3. Každý konkrétní tah, číslo, procento, fáze, motiv, figura a tvrzení o příčině
   musí být přímo ve faktech. Co ve faktech není (obecná šachová pravda,
   psychologie, úmysl, mechanismus, „co hráč přehlédl“), smaž nebo nahraď
   konkrétní oporou z faktů; nepiš omluvné věty o chybějících údajích.
   Nevymýšlej nové tahy ani čísla.
4. Zachovej užitečný koučovský obsah návrhu, pokud se opírá o fakta: výběr
   klíčového tahu, pozitivní fakta (Tvoje tahy, čisté fáze), přenositelnou
   kontrolní otázku a cvičení. Obecné rady bez opory ve faktech odstraň.
5. Věta v „Do další hry“ musí začínat „Když “ a obsahovat „, tak “ a nesmí
   obsahovat konkrétní pole ani názvy tahů z partie; cvičení ve tvaru
   „Cvičení (10 minut): …“ musí být proveditelné bez motoru a bez odkazování
   na data, která hráč během hry nemá. Žádné počítání po hře, sledovací tabulky
   ani administrativní zápisky.
6. Vrať pouze finální text rozboru, žádný komentář, vysvětlení ani markdown blok.
Motivy: zachovej, komu patří (tvůj tah / správný tah / možnost soupeře po tvém
tahu), a nikdy z hrozby nedělej zisk materiálu. Tahy piš v notaci z faktů.
"""

EDITOR_MAX_TIMEOUT_S = 90.0
DEEP_EDITOR_CHAR_MARGIN = 200
NARRATIVE_DEEP_EDITOR_SYSTEM_PROMPT = """Jsi přísný faktický redaktor českého
šachového trenérského rozboru (deep dossier). Dostaneš OVĚŘENÁ FAKTA a NÁVRH
HLUBŠÍHO ROZBORU. Uprav NÁVRH tak, aby obstál před hráčem i před kontrolou vůči
faktům:

1. Zachovej přesně těchto pět nadpisů v tomto pořadí:
   ## Hlavní diagnóza, ## Kritické momenty, ## Mechanismus a historie,
   ## Co fungovalo, ## Plán na další hry – český jazyk, tykání (nikdy nevykej)
   a limit znaků ze zadání. Výsledek piš přirozeně („partii jsi vyhrál“), nikdy
   nekopíruj technické velké nápisy výsledku z faktů.
2. Zachovej kauzální tok návrhu (stav → protože/tudíž následek → ale zlom →
   tudíž výsledek); nepřeváděj ho na chronologický výčet přes „a potom“.
3. Každý konkrétní tah, číslo, procento, fáze, motiv, materiál, figura a tvrzení
   o příčině musí být přímo ve faktech. Co ve faktech není (obecná šachová
   pravda, psychologie, úmysl, domnělý mechanismus, „co hráč přehlédl“), smaž
   nebo nahraď konkrétní oporou z faktů; nepiš omluvné věty o chybějících
   údajích. Nevymýšlej nové tahy ani čísla.
4. Varianty („lepší varianta“, „varianta po odehraném tahu“) jsou možné
   pokračování, ne odehraná hra; materiál na konci varianty je hodnota na konci
   větve, ne výsledek partie. Technické štítky faktů převeď do přirozené
   šachové češtiny; nepoužívej technické popisky materiálového rozdílu na konci
   větve ani hlášky o absenci matu a šachu. Nepiš metodické poznámky o nejistotě
   ani o kontextu versus diagnóze.
5. Historii hráče a vzorce zmiň jen krátce, když jsou ve faktech, a nikdy jako
   diagnózu, pravděpodobnost nebo vlastnost osobnosti; pokud fakta historii
   neuvádějí, nesmíš tvrdit opakování.
6. Zachovej užitečný koučovský obsah návrhu, pokud se opírá o fakta: hlavní
   diagnózu, výběr kritických momentů s variantou, konkrétní taktické motivy
   (u nejlepšího tahu co napadá nebo co je svázané), pozitivní fakta,
   pojmenování mechanismu a tréninkový plán. Obecné rady bez opory ve faktech
   odstraň.
7. V sekci ## Plán na další hry musí být obecný návyk začínající „Když “
   obsahující „, tak “ bez konkrétních polí a názvů tahů z této partie
   (konkrétní pole a tahy patří jen do cvičení) a cvičení ve tvaru
   „Cvičení (10 minut): …“ proveditelné bez motoru a bez odkazování na data,
   která hráč během hry nemá. Žádné administrativní zápisky, počítání po hře,
   sledovací tabulky ani úkoly k zapisování či počítání po hře.
8. Vrať pouze finální text rozboru, žádný komentář, vysvětlení ani markdown blok.
Motivy: zachovej, komu patří (tvůj tah / správný tah / možnost soupeře po tvém
tahu), a nikdy z hrozby nedělej zisk materiálu. Tahy piš v notaci z faktů.
"""


def _norm_provider_name(value: str) -> str:
    return re.sub(r"[\s_-]+", "", str(value or "").strip().lower())


def _known_providers() -> list[str]:
    from lichess_analyzer_mcp.services.llm_client import PROVIDERS

    return [str(item.get("name") or "") for item in PROVIDERS if item.get("name")]


def normalize_narrative_depth(value: str | None) -> str:
    raw = str(value or "").strip().lower() or DEFAULT_NARRATIVE_DEPTH
    if raw not in NARRATIVE_DEPTHS:
        raise ValueError("unknown_narrative_depth")
    return raw


def resolve_narrative_selection(
    profile: str = DEFAULT_PROFILE,
    *,
    provider: str = "",
    model: str = "",
) -> dict[str, str]:
    """Resolve an allowlisted profile and optional explicit provider/model.

    Returns a JSON-safe selection with non-empty `profile` for identity use.
    Empty provider/model follow the existing environment cascade.
    """
    profile_id = str(profile or DEFAULT_PROFILE).strip().lower()
    if profile_id not in PROFILE_DEFINITIONS:
        raise ValueError("unknown_narrative_profile")
    base = PROFILE_DEFINITIONS[profile_id]
    chosen_provider = str(provider or base["provider"] or "").strip()
    chosen_model = str(model or base["model"] or "").strip()
    if profile_id == "custom":
        if not chosen_provider:
            raise ValueError("custom_profile_requires_provider")
        if not chosen_model:
            raise ValueError("custom_profile_requires_model")
    explicit = bool(provider or model) or profile_id == "custom"
    if chosen_provider:
        canonical = next(
            (
                name
                for name in _known_providers()
                if _norm_provider_name(name) == _norm_provider_name(chosen_provider)
            ),
            None,
        )
        if canonical is None:
            raise ValueError("unknown_narrative_provider")
        chosen_provider = canonical
    elif chosen_model:
        raise ValueError("narrative_model_requires_provider")
    if chosen_model and not _MODEL_RE.match(chosen_model):
        raise ValueError("invalid_narrative_model")
    return {
        "profile": "custom" if explicit else profile_id,
        "provider": chosen_provider,
        "model": chosen_model,
    }


def narrative_profile_key(selection: Mapping[str, str] | None) -> str:
    """Stable non-secret cache key for one resolved provider/model selection."""
    if not selection:
        return DEFAULT_PROFILE
    profile = str(selection.get("profile") or "").strip()
    provider = str(selection.get("provider") or "").strip()
    model = str(selection.get("model") or "").strip()
    if profile and profile != "custom" and not provider and not model:
        return profile
    if provider or model:
        return f"custom:{provider}/{model}"
    return profile or DEFAULT_PROFILE


def narrative_identity_signature(
    depth: str,
    draft_selection: Mapping[str, str] | None = None,
    editor_selection: Mapping[str, str] | None = None,
) -> str:
    """Cache-identity value for narrative depth + selected model profile."""
    resolved_depth = normalize_narrative_depth(depth)
    draft_key = narrative_profile_key(draft_selection)
    if resolved_depth != "deep":
        return draft_key
    editor_key = narrative_profile_key(editor_selection or draft_selection)
    return f"{draft_key}>{editor_key}"


def narrative_profile_cache_key(
    depth: str,
    profile_key: str,
    include_history: bool = True,
) -> str:
    """Single source for the cache identity of a narrative profile.

    Deep facts may include local history; the history switch is part of the
    profile key on both sides (produced row and bridge expected identity).
    GT-113/P104: two implementations of the same key were a permanent miss.
    """
    if normalize_narrative_depth(depth) == "deep":
        return f"{profile_key}|hist={1 if include_history else 0}"
    return str(profile_key)


def narrative_engine_policy_key(depth: int, nodes_cap: int | None = None) -> str:
    """Canonical engine-policy identity token, independent of provenance labels.

    The report keeps display labels like `d14n150k_h128_live`, while a cached
    re-analysis produces `d14n150k_hash_unknown_cache`; using that label as a
    cache key made every narrative cache lookup miss (GT-114/P106).
    """
    from lichess_analyzer_mcp.config.depth import NODE_CAPS

    resolved_depth = int(depth)
    nodes = int(nodes_cap if nodes_cap is not None else (NODE_CAPS.get(resolved_depth) or 0))
    nodes_label = f"{nodes // 1000}k" if nodes >= 1000 and nodes % 1000 == 0 else str(nodes)
    return f"d{resolved_depth}n{nodes_label}"


def narrative_profile_options() -> list[dict[str, Any]]:
    """Profiles for UI selection; reveals only provider/model availability."""
    from lichess_analyzer_mcp.services.llm_client import list_available_providers

    available = {item["provider"] for item in list_available_providers()}
    result: list[dict[str, Any]] = []
    for profile_id, item in PROFILE_DEFINITIONS.items():
        provider = item["provider"]
        result.append(
            {
                "id": profile_id,
                "label": item["label"],
                "provider": provider,
                "model": item["model"],
                "available": (not provider) or provider in available,
            }
        )
    return result


def build_editor_prompt(
    fact_pack: str,
    draft: str,
    char_limit: int = 1600,
    *,
    margin: int = 120,
    problems: list[str] | None = None,
) -> str:
    from lichess_analyzer_mcp.services.narrative_v2 import violation_hints

    soft_limit = max(400, int(char_limit) - int(margin))
    hints = violation_hints(problems or [], soft_limit)[:6]
    found = "OPRAV PŘEDEVŠÍM: " + "; ".join(hints) + ".\n\n" if hints else ""
    return (
        "OVĚŘENÁ FAKTA:\n"
        f"{fact_pack}\n\n"
        "NÁVRH ROZBORU (uprav podle systémových pravidel):\n"
        f"{draft}\n\n"
        f"{found}"
        f"LIMIT: nejvýše {soft_limit} znaků. Vrať pouze finální text rozboru."
    )


StageCall = Callable[
    [str, str, Mapping[str, str] | None, float | None],
    tuple[str | None, list[dict[Any, Any]], bool, str],
]


def _log_cost_usd(log: object) -> float:
    total = 0.0
    if isinstance(log, list):
        for entry in log:
            if not isinstance(entry, dict) or entry.get("skipped"):
                continue
            value = entry.get("cost_usd")
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                total += float(value)
    return round(total, 6)


def _usable(text: str | None, provider: str | None) -> bool:
    return bool(text and str(text).strip()) and str(provider or "") not in (
        "",
        "none",
        "deterministic",
        "data_dump",
    )


def _remaining_timeout(
    started: float, total_timeout: float | None, stages_left: int
) -> float | None:
    if total_timeout is None:
        return None
    remaining = float(total_timeout) - (time.monotonic() - started)
    if remaining <= 0.5:
        return 0.5
    return max(0.5, remaining / max(1, stages_left))


def _claim_audit_entry(
    text: str | None,
    provider: str | None,
    vector: Mapping[str, Any],
) -> dict[str, Any] | None:
    """Summary + critical violations of one deep-stage output against the vector."""
    if not _usable(text, provider):
        return None
    from lichess_analyzer_mcp.services.narrative_claims import (
        audit_narrative_claims,
        claim_violations,
    )

    audit = audit_narrative_claims(str(text), vector)
    return {
        "version": audit.get("version"),
        "sentences_checked": audit.get("sentences_checked"),
        "summary": dict(audit.get("summary") or {}),
        "violations": claim_violations(audit),
    }


def _deep_gate_problems(
    text: str, fact_pack: str, char_limit: int, vector: Mapping[str, Any], provider: str
) -> list[str]:
    """Claim audit + format + specificity problems of one deep-stage text."""
    from lichess_analyzer_mcp.services.narrative_v2 import DEEP_HEADINGS, validate_specificity
    from lichess_analyzer_mcp.services.narrative_validator import validate_narrative_format

    audit = _claim_audit_entry(text, provider, vector)
    problems = list(audit["violations"]) if audit else []
    problems.extend(validate_narrative_format(text, int(char_limit), headings=DEEP_HEADINGS))
    problems.extend(
        validate_specificity(
            text,
            fact_pack,
            headings=DEEP_HEADINGS,
            habit_heading="## Plán na další hry",
            min_move_refs=3,
        )
    )
    return list(dict.fromkeys(problems))


def _editor_can_replace(edited_hard: list[str], draft_hard: list[str]) -> bool:
    """Editor must not trade a hard violation for a different one."""
    return set(edited_hard) <= set(draft_hard)


def run_narrative_pipeline(
    prompt: str,
    system_prompt: str,
    fact_pack: str,
    char_limit: int,
    *,
    depth: str = DEFAULT_NARRATIVE_DEPTH,
    call_stage: StageCall,
    draft_selection: Mapping[str, str] | None = None,
    editor_selection: Mapping[str, str] | None = None,
    timeout_s: float | None = None,
    vector: Mapping[str, Any] | None = None,
    editor_system_prompt: str = NARRATIVE_EDITOR_SYSTEM_PROMPT,
    editor_char_margin: int = 120,
) -> dict[str, Any]:
    """Run the compact single call or the deep draft + factual-editor pipeline.

    `call_stage(system_prompt, user_prompt, selection, timeout_s)` must return
    the same 4-tuple as `safe_llm_call`. The editor fallback keeps the draft
    when the second call fails or returns no usable text.

    In `deep`, when `vector` (the narrative fact vector) is supplied, both the
    draft and the final text are audited by the deterministic claim audit; the
    result carries `claim_audit` with per-stage summaries and critical
    violations. Compact runs never audit and return `claim_audit=None`.
    """
    resolved_depth = normalize_narrative_depth(depth)
    started = time.monotonic()
    if resolved_depth == "deep":
        # The draft carries most of the value and clean drafts skip the editor;
        # give it 60% of the remaining budget so a reasoning draft is not cut
        # off at half before the editor can even be considered (D69 live test).
        if timeout_s is not None:
            remaining = float(timeout_s) - (time.monotonic() - started)
            draft_timeout = max(1.0, remaining * 0.6)
        else:
            draft_timeout = None
    else:
        draft_timeout = timeout_s
    draft, draft_log, draft_exhausted, draft_provider = call_stage(
        system_prompt, prompt, draft_selection, draft_timeout
    )
    log = list(draft_log or [])
    stages: list[dict[str, Any]] = [
        {
            "stage": "draft",
            "provider": draft_provider,
            "chars": len(str(draft or "")),
            "elapsed_s": round(time.monotonic() - started, 3),
            "cost_usd": _log_cost_usd(draft_log),
        }
    ]
    report = draft
    provider = draft_provider
    exhausted = bool(draft_exhausted)
    claim_audit: dict[str, Any] | None = None
    if resolved_depth == "deep" and isinstance(vector, Mapping):
        from lichess_analyzer_mcp.services.narrative_claims import (
            NARRATIVE_CLAIM_AUDIT_VERSION,
        )

        draft_audit = _claim_audit_entry(draft, draft_provider, vector)
        claim_audit = {
            "version": NARRATIVE_CLAIM_AUDIT_VERSION,
            "vector_hash": vector.get("hash"),
            "draft": draft_audit,
            "final": draft_audit,
            "violations": list(draft_audit["violations"]) if draft_audit else [],
        }

    editor_skipped = False
    editor_skip_reason: str | None = None
    editor_gate_violations: list[str] = []
    if (
        resolved_depth == "deep"
        and fact_pack
        and _usable(draft, draft_provider)
        and float(timeout_s if timeout_s is not None else 60.0) > (time.monotonic() - started + 1.0)
    ):
        skip_clean_draft = False
        draft_problems: list[str] = []
        gated = isinstance(vector, Mapping) and isinstance(claim_audit, dict)
        if isinstance(vector, Mapping) and gated:
            from lichess_analyzer_mcp.services.narrative_v2 import hard_violations

            draft_problems = _deep_gate_problems(
                str(draft or ""), fact_pack, char_limit, vector, draft_provider
            )
            # Only hard factual/contract problems justify a second LLM pass.
            editor_gate_violations = hard_violations(draft_problems)
            skip_clean_draft = not editor_gate_violations
        if skip_clean_draft:
            editor_skipped = True
            editor_skip_reason = "soft_warning_only" if draft_problems else "clean_draft"
        else:
            editor_skip_reason = (
                "draft_gate_failed" if isinstance(vector, Mapping) else "no_vector_gate"
            )
            editor_prompt = build_editor_prompt(
                fact_pack,
                str(draft),
                char_limit,
                margin=editor_char_margin,
                problems=editor_gate_violations,
            )
            editor_timeout = _remaining_timeout(started, timeout_s, 1)
            if editor_timeout is not None:
                editor_timeout = min(editor_timeout, EDITOR_MAX_TIMEOUT_S)
            edited, editor_log, editor_exhausted, editor_provider = call_stage(
                editor_system_prompt,
                editor_prompt,
                editor_selection or draft_selection,
                editor_timeout,
            )
            log.extend(editor_log or [])
            stages.append(
                {
                    "stage": "editor",
                    "provider": editor_provider,
                    "chars": len(str(edited or "")),
                    "elapsed_s": round(time.monotonic() - started, 3),
                    "cost_usd": _log_cost_usd(editor_log),
                }
            )
            accepted = _usable(edited, editor_provider)
            if accepted and isinstance(vector, Mapping) and gated:
                from lichess_analyzer_mcp.services.narrative_v2 import hard_violations

                edited_hard = hard_violations(
                    _deep_gate_problems(str(edited), fact_pack, char_limit, vector, editor_provider)
                )
                # An editor that truncates, breaks the contract or trades one
                # hard violation for a different one must not win. The set must
                # be a subset of the draft's hard violations.
                accepted = _editor_can_replace(edited_hard, editor_gate_violations)
                stages[-1]["accepted"] = accepted
            if accepted:
                report = edited
                provider = editor_provider
                exhausted = bool(editor_exhausted) and not _usable(edited, editor_provider)

    if claim_audit is not None and isinstance(vector, Mapping):
        final_audit = _claim_audit_entry(report, provider, vector)
        claim_audit["final"] = final_audit
        claim_audit["violations"] = list(final_audit["violations"]) if final_audit else []

    return {
        "report": report,
        "cascade_log": log,
        "exhausted": exhausted if not _usable(report, provider) else False,
        "provider": provider,
        "depth": resolved_depth,
        "stages": stages,
        "elapsed_s": round(time.monotonic() - started, 3),
        "cost_usd": round(sum(float(stage.get("cost_usd") or 0) for stage in stages), 6),
        "claim_audit": claim_audit,
        "editor_skipped": editor_skipped,
        "editor_skip_reason": editor_skip_reason,
        "editor_gate_violations": editor_gate_violations,
    }
