"""Render a human-readable Markdown pack of full gold-set test narratives.

The production contract keeps deterministic analysis as the source of truth.
This offline tool is only a reading layer for development: it joins the
versioned requests, local submissions, deterministic evaluation reports and
optional LLM reviews so a human can read complete narratives per fixture.

Usage:
    python -X utf8 scripts/render_narrative_review_pack.py
    python -X utf8 scripts/render_narrative_review_pack.py --fixture gold-02
    python -X utf8 scripts/render_narrative_review_pack.py --sources base-v2-glm,gold-v1-glm

Default output is `samples/narrative_review_gold.md`. `--fixture` prints one
fixture (facts + all requested variants) to stdout instead of writing the pack.
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
from collections.abc import Iterable
from typing import Any

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_REQUESTS = os.path.join(ROOT, "data", "narrative_gold_requests_gold_v2_facts02.json")
DEFAULT_OUT = os.path.join(ROOT, "samples", "narrative_review_gold.md")

# Local-only artifacts live in gitignored data/. Order = reading order in pack.
DEFAULT_SOURCES: list[dict[str, Any]] = [
    {
        "key": "base-v2-glm",
        "label": "base-v2 · OpenCode Go / glm-5.3-flash (produkční prompt)",
        "submissions": "data/narrative_gold_submissions_base_v2.json",
        "eval_report": "data/narrative_eval_report_base_v2.json",
        "reviews": [
            {"label": "baseline (subq-savant-1.4-free)", "path": "data/narrative_llm_review.json"},
            {
                "label": "deepseek-v4.1-flash",
                "path": "data/narrative_llm_review_deepseek_v4_1_flash.json",
            },
        ],
    },
    {
        "key": "gold-v1-glm",
        "label": "gold-v1 · OpenCode Go / glm-5.3-flash (experiment)",
        "submissions": "data/narrative_gold_submissions.json",
        "eval_report": "data/narrative_eval_report.json",
        "reviews": [
            {"label": "baseline (subq-savant-1.4-free)", "path": "data/narrative_llm_review.json"},
            {
                "label": "deepseek-v4.1-flash",
                "path": "data/narrative_llm_review_deepseek_v4_1_flash.json",
            },
        ],
    },
    {
        "key": "gold-v1-luna",
        "label": "gold-v1 · OpenRouter / openai/gpt-6-luna (výchozí model)",
        "submissions": "data/narrative_gold_submissions_openrouter_seq_openai_gpt_6_luna.json",
        "eval_report": "data/narrative_eval_report_openrouter_seq_openai_gpt_6_luna.json",
        "reviews": [
            {
                "label": "deepseek-v4.1-flash (vs gold-v2)",
                "path": "data/narrative_llm_review_gold_v1_vs_gold_v2.json",
            }
        ],
    },
    {
        "key": "gold-v2-luna",
        "label": "gold-v2 · OpenRouter / openai/gpt-6-luna",
        "submissions": "data/narrative_gold_submissions_gold_v2.json",
        "eval_report": "data/narrative_eval_report_gold_v2.json",
        "reviews": [
            {
                "label": "deepseek-v4.1-flash (vs gold-v1)",
                "path": "data/narrative_llm_review_gold_v1_vs_gold_v2.json",
            }
        ],
    },
    {
        "key": "gold-v3-facts02-luna",
        "label": "gold-v3 · OpenRouter / openai/gpt-6-luna (facts v0.2)",
        "submissions": "data/narrative_gold_submissions_gold_v3_facts02.json",
        "eval_report": "data/narrative_eval_report_gold_v3_facts02.json",
        "reviews": [
            {
                "label": "deepseek-v4.1-flash (vs gold-v2/facts02)",
                "path": "data/narrative_llm_review_gold_v2_vs_gold_v3_facts02.json",
            }
        ],
        "review_variant": "gold-v3-facts02",
    },
    {
        "key": "gold-v1-haiku",
        "label": "gold-v1 · OpenRouter / anthropic/claude-haiku-5.5",
        "submissions": "data/narrative_gold_submissions_openrouter_seq_anthropic_claude_haiku_5_5.json",
        "eval_report": "data/narrative_eval_report_openrouter_seq_anthropic_claude_haiku_5_5.json",
        "reviews": [],
    },
]


def _abs(path: str) -> str:
    return path if os.path.isabs(path) else os.path.join(ROOT, path)


def _load_json(path: str) -> dict[str, Any]:
    with open(_abs(path), encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"{path}: expected a JSON object")
    return data


def _key(game_id: Any, color: Any) -> str:
    return f"{game_id}:{color}"


def load_requests(path: str) -> list[dict[str, Any]]:
    data = _load_json(path)
    requests = data.get("requests")
    if not isinstance(requests, list):
        raise ValueError(f"{path}: missing requests list")
    return [item for item in requests if isinstance(item, dict)]


def load_submissions(path: str) -> dict[str, dict[str, Any]]:
    data = _load_json(path)
    narratives = data.get("narratives")
    if not isinstance(narratives, list):
        return {}
    return {
        _key(item.get("game_id"), item.get("color")): item
        for item in narratives
        if isinstance(item, dict)
    }


def load_eval_index(path: str) -> dict[str, dict[str, Any]]:
    if not path:
        return {}
    data = _load_json(path)
    results = data.get("results")
    if not isinstance(results, list):
        return {}
    index: dict[str, dict[str, Any]] = {}
    for item in results:
        if not isinstance(item, dict):
            continue
        fixture = str(item.get("fixture_id") or "")
        if fixture:
            index[fixture] = item
    return index


def load_review_index(path: str) -> dict[str, list[dict[str, Any]]]:
    """Return fixture_id -> list of review responses (A and B labels)."""
    if not path or not os.path.isfile(_abs(path)):
        return {}
    data = _load_json(path)
    responses = data.get("responses")
    if not isinstance(responses, dict):
        return {}
    index: dict[str, list[dict[str, Any]]] = {}
    for response in responses.values():
        if not isinstance(response, dict):
            continue
        fixture = str(response.get("fixture_id") or "")
        if fixture:
            index.setdefault(fixture, []).append(response)
    return index


def _gate(eval_index: dict[str, dict[str, Any]], fixture: str) -> tuple[bool | None, str]:
    item = eval_index.get(fixture)
    if not item:
        return None, ""
    gate = (item.get("automated") or {}).get("deterministic_gate") or {}
    passed = gate.get("passed")
    if passed is None:
        return None, ""
    reasons = [str(reason) for reason in gate.get("reasons") or []]
    return bool(passed), "; ".join(reasons)


def _review_for(
    review_index: dict[str, list[dict[str, Any]]],
    fixture: str,
    variant: str,
) -> dict[str, Any] | None:
    for response in review_index.get(fixture, []):
        if response.get("variant") == variant and response.get("ok"):
            review = response.get("review")
            if isinstance(review, dict):
                return review
    return None


def _review_line(review: dict[str, Any]) -> str:
    scores = review.get("scores") or {}
    values = [float(v) for v in scores.values() if isinstance(v, (int, float))]
    avg = f"{statistics.mean(values):.2f}" if values else "?"
    critical = bool(review.get("critical_error"))
    types = [str(t) for t in review.get("critical_error_types") or []]
    if critical:
        crit_text = "ANO" + (f" ({', '.join(types)})" if types else "")
    else:
        crit_text = "ne"
    return f"critical_error: **{crit_text}** · průměr 6 os: {avg}"


def _format_narrative(text: str) -> str:
    """Keep narrative text verbatim but nest its `##` headings one level down."""
    lines = []
    for line in str(text or "").splitlines():
        if line.startswith("## "):
            line = "#### " + line[3:]
        elif line.startswith("### "):
            line = "##### " + line[4:]
        lines.append(line)
    return "\n".join(lines).strip()


def _format_facts(fact_pack: str) -> str:
    return "\n".join(("> " + line) if line else ">" for line in str(fact_pack or "").splitlines())


def _review_labels(spec: dict[str, Any]) -> list[tuple[str, dict[str, list[dict[str, Any]]]]]:
    labels: list[tuple[str, dict[str, list[dict[str, Any]]]]] = []
    for item in spec.get("reviews") or []:
        if not isinstance(item, dict):
            continue
        path = str(item.get("path") or "")
        if path and os.path.isfile(_abs(path)):
            labels.append((str(item.get("label") or "LLM review"), load_review_index(path)))
    return labels


def _available_sources(specs: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    available = []
    for spec in specs:
        submissions = str(spec.get("submissions") or "")
        if submissions and os.path.isfile(_abs(submissions)):
            available.append(spec)
    return available


COLOR_CS = {"white": "bílý", "black": "černý"}


def render_fixture(
    fixture: str,
    request: dict[str, Any],
    sources: list[dict[str, Any]],
) -> list[str]:
    lines = [f"## {fixture}", ""]
    color_raw = str(request.get("color") or "?")
    color_label = COLOR_CS.get(color_raw.lower(), color_raw)
    meta = (
        f"`{request.get('game_id', '?')}` · hráč za **{color_label}** · "
        f"split {request.get('split', '?')} · depth {request.get('depth', '?')}"
    )
    lines.extend([meta, ""])
    lines.extend(
        [
            "> **Ověřená fakta (fact pack, vstup pro LLM):**",
            ">",
            _format_facts(str(request.get("fact_pack") or "")),
            "",
        ]
    )

    for spec in sources:
        submissions = load_submissions(str(spec["submissions"]))
        entry = submissions.get(_key(request.get("game_id"), request.get("color")))
        if not entry or not entry.get("text"):
            continue
        eval_index = load_eval_index(str(spec.get("eval_report") or ""))
        passed, reasons = _gate(eval_index, fixture)
        if passed is None:
            gate_text = "n/a"
        elif passed:
            gate_text = "PASS"
        else:
            gate_text = "FAIL" + (f" ({reasons})" if reasons else "")

        lines.extend([f"### {spec['label']}", ""])
        chars = entry.get("chars")
        if not isinstance(chars, int):
            chars = len(str(entry.get("text") or ""))
        model = entry.get("model") or "?"
        provider = entry.get("provider") or "?"
        lines.append(
            f"Model `{model}` ({provider}) · prompt `{entry.get('prompt_version') or '?'}` · "
            f"{chars} znaků · deterministický gate: **{gate_text}**"
        )
        lines.append("")
        prompt_version = str(entry.get("prompt_version") or spec.get("prompt") or "")
        review_variant = str(spec.get("review_variant") or prompt_version)
        for review_label, review_index in _review_labels(spec):
            review = _review_for(review_index, fixture, review_variant)
            if review:
                lines.append(f"- LLM recenze, {review_label}: {_review_line(review)}")
        if any(
            _review_for(review_index, fixture, review_variant)
            for _label, review_index in _review_labels(spec)
        ):
            lines.append("")
        lines.extend([_format_narrative(str(entry.get("text") or "")), ""])
        lines.extend(["---", ""])
    return lines


def render_summary(
    requests: list[dict[str, Any]],
    sources: list[dict[str, Any]],
    eval_indexes: dict[str, dict[str, dict[str, Any]]],
) -> list[str]:
    lines = [
        "| Varianta | Model | Průměr znaků | Gate PASS | Supported / unsupported / unverifiable | LLM critical |",
        "|---|---|---:|---:|---|---|",
    ]
    for spec in sources:
        key = str(spec["key"])
        submissions = load_submissions(str(spec["submissions"]))
        entries = [
            submissions[_key(req.get("game_id"), req.get("color"))]
            for req in requests
            if _key(req.get("game_id"), req.get("color")) in submissions
        ]
        chars = [len(str(e.get("text") or "")) for e in entries]
        avg_chars = f"{statistics.mean(chars):.0f}" if chars else "?"
        models = sorted({str(e.get("model") or "?") for e in entries})
        eval_index = eval_indexes.get(key, {})
        gate_pass = 0
        evaluated = 0
        for request in requests:
            passed, _reasons = _gate(eval_index, str(request.get("fixture_id") or ""))
            if passed is not None:
                evaluated += 1
                gate_pass += int(passed)
        gate_text = f"{gate_pass}/{evaluated}" if evaluated else "n/a"

        counts: dict[str, int] = {}
        claims_text = "n/a"
        if eval_index:
            report = _load_json(str(spec.get("eval_report") or ""))
            counts = dict((report.get("summary") or {}).get("claim_status_counts") or {})
            claims_text = (
                f"{counts.get('supported', 0)} / {counts.get('unsupported', 0)} / "
                f"{counts.get('unverifiable', 0)}"
            )
        review_bits = []
        variant = str(spec.get("review_variant") or "") or next(
            (str(e.get("prompt_version")) for e in entries if e.get("prompt_version")),
            "",
        )
        for review_label, review_index in _review_labels(spec):
            crit = 0
            total = 0
            for request in requests:
                fixture = str(request.get("fixture_id") or "")
                review = _review_for(review_index, fixture, variant)
                if review is not None:
                    total += 1
                    crit += int(bool(review.get("critical_error")))
            if total:
                short = review_label.split(" (", 1)[0]
                review_bits.append(f"{short}: {crit}/{total}")
        lines.append(
            f"| {spec['label']} | {', '.join(models)} | {avg_chars} | {gate_text} | "
            f"{claims_text} | {'; '.join(review_bits) if review_bits else 'n/a'} |"
        )
    return lines


def render_pack(
    requests: list[dict[str, Any]],
    specs: list[dict[str, Any]],
    *,
    only_fixture: str = "",
) -> str:
    sources = _available_sources(specs)
    if not sources:
        raise SystemExit("No narrative sources are available in data/.")
    missing = [str(spec["key"]) for spec in specs if spec not in sources]
    selected = [
        req for req in requests if not only_fixture or req.get("fixture_id") == only_fixture
    ]
    if not selected:
        raise SystemExit(f"No fixture matched {only_fixture!r}.")
    eval_indexes = {
        str(spec["key"]): load_eval_index(str(spec.get("eval_report") or "")) for spec in sources
    }

    if only_fixture:
        lines: list[str] = []
        for request in selected:
            lines.extend(render_fixture(str(request.get("fixture_id") or ""), request, sources))
        return "\n".join(lines).rstrip() + "\n"

    lines = [
        "# Narrative review pack – gold set (16 her)",
        "",
        "Lidská čtecí vrstva pro vývoj. Kanonickým zdrojem faktů zůstává deterministický",
        "výsledek analýzy; tento soubor jen spojuje verzované fact packy, plné texty narací,",
        "deterministický gate a volitelné LLM recenze. Nadpisy uvnitř narací jsou posunuté",
        "na úroveň `####`, text je jinak doslovný. Fakta u partie jsou aktuální kandidátní",
        "fact pack v0.2 (`Tvoje tahy`, `Fáze bez zaznamenané chyby`); starší varianty vznikly",
        "před přidáním těchto řádků.",
        "",
        "Generováno: `python -X utf8 scripts/render_narrative_review_pack.py`",
        "",
    ]
    if missing:
        lines.extend([f"Chybějící lokální zdroje (přeskočeno): {', '.join(missing)}", ""])
    lines.extend(render_summary(selected, sources, eval_indexes))
    lines.extend(["", "## Obsah", ""])
    lines.extend(
        f"- [{req.get('fixture_id')}](#{req.get('fixture_id')}) – `{req.get('game_id')}` "
        f"({req.get('color')}, {req.get('split')})"
        for req in selected
    )
    lines.extend(["", "---", ""])
    for request in selected:
        lines.extend(render_fixture(str(request.get("fixture_id") or ""), request, sources))
    return "\n".join(lines).rstrip() + "\n"


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__ or "")
    parser.add_argument("--requests", default=DEFAULT_REQUESTS)
    parser.add_argument("--out", default=DEFAULT_OUT)
    parser.add_argument("--fixture", default="")
    parser.add_argument("--sources", default="", help="Comma-separated source keys.")
    parser.add_argument("--list-sources", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    if args.list_sources:
        for spec in DEFAULT_SOURCES:
            available = os.path.isfile(_abs(str(spec.get("submissions") or "")))
            print(f"{spec['key']}: {spec['label']} [{'ok' if available else 'missing'}]")
        return 0
    specs = DEFAULT_SOURCES
    if args.sources:
        wanted = {part.strip() for part in args.sources.split(",") if part.strip()}
        known = {str(spec["key"]) for spec in DEFAULT_SOURCES}
        unknown = sorted(wanted - known)
        if unknown:
            raise SystemExit(f"Unknown source keys: {', '.join(unknown)}")
        specs = [spec for spec in DEFAULT_SOURCES if str(spec["key"]) in wanted]
    requests = load_requests(args.requests)
    text = render_pack(requests, specs, only_fixture=args.fixture.strip())
    if args.fixture.strip():
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        print(text, end="")
        return 0
    out = _abs(args.out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    print(f"wrote {out} ({len(text)} chars)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
