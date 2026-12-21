"""Version gate: each change to bridge.py or extension/** must bump its version.

Bridge and extension are versioned independently:
  * bridge    -> ``VERSION = "x.y.z"`` in ``scripts/bridge.py``
  * extension -> ``"version": "x.y.z"`` in ``extension/manifest.json``

Run before commit (working tree vs HEAD):
    python -X utf8 scripts/verify_bridge_version.py
Run before push (whole branch vs origin/main):
    python -X utf8 scripts/verify_bridge_version.py --base origin/main

The check fails when a relevant file changed but the matching version did not,
when the new version is not semver, or when ``CHANGELOG.md`` does not mention
the new version near the top. Exit code 0 = PASS, 1 = FAIL.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BRIDGE_REL = "scripts/bridge.py"
MANIFEST_REL = "extension/manifest.json"
CHANGELOG_REL = "CHANGELOG.md"
VERSION_RE = re.compile(r'^VERSION\s*=\s*"([^"]+)"', re.MULTILINE)
SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+$")
# New release notes live at the top; do not accept a historical mention.
CHANGELOG_TOP_CHARS = 5000


def parse_bridge_version(text: str) -> str | None:
    match = VERSION_RE.search(text or "")
    return match.group(1) if match else None


def parse_manifest_version(text: str) -> str | None:
    try:
        doc = json.loads(text or "")
    except (TypeError, ValueError):
        return None
    value = doc.get("version") if isinstance(doc, dict) else None
    return str(value) if value is not None else None


def _git(root: str, *args: str) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    return proc.stdout if proc.returncode == 0 else ""


def _show(root: str, ref: str, rel: str) -> str:
    return _git(root, "show", f"{ref}:{rel}")


def _read(root: str, rel: str) -> str:
    path = os.path.join(root, rel)
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return ""


def _changed_paths(root: str, base: str) -> list[str]:
    out = _git(root, "diff", "--name-only", base, "--", BRIDGE_REL, "extension")
    paths = {line.strip() for line in out.splitlines() if line.strip()}
    extra = _git(root, "ls-files", "--others", "--exclude-standard", "--", BRIDGE_REL, "extension")
    paths.update(line.strip() for line in extra.splitlines() if line.strip())
    return sorted(paths)


def check(root: str, base: str) -> tuple[list[str], list[str]]:
    """Return `(ok_lines, errors)` for the comparison between base and working tree."""
    ok: list[str] = []
    errors: list[str] = []
    changed = _changed_paths(root, base)
    bridge_changed = BRIDGE_REL in changed
    ext_changed = any(path.startswith("extension/") for path in changed)

    old_bridge = parse_bridge_version(_show(root, base, BRIDGE_REL))
    new_bridge = parse_bridge_version(_read(root, BRIDGE_REL))
    if new_bridge is None or not SEMVER_RE.match(new_bridge):
        errors.append(f"{BRIDGE_REL}: missing or invalid VERSION ({new_bridge!r})")
    if bridge_changed:
        if old_bridge == new_bridge:
            errors.append(f"{BRIDGE_REL} changed but VERSION was not bumped (still {new_bridge})")
        else:
            ok.append(f"bridge changed: {old_bridge or 'new'} -> {new_bridge}")
    else:
        ok.append(f"bridge unchanged (VERSION {new_bridge})")

    old_manifest = parse_manifest_version(_show(root, base, MANIFEST_REL))
    new_manifest = parse_manifest_version(_read(root, MANIFEST_REL))
    if new_manifest is None or not SEMVER_RE.match(new_manifest):
        errors.append(f"{MANIFEST_REL}: missing or invalid version ({new_manifest!r})")
    if ext_changed:
        if old_manifest == new_manifest:
            errors.append(
                f"extension changed but manifest version was not bumped (still {new_manifest})"
            )
        else:
            ok.append(f"extension changed: {old_manifest or 'new'} -> {new_manifest}")
    else:
        ok.append(f"extension unchanged (version {new_manifest})")

    changelog_top = _read(root, CHANGELOG_REL)[:CHANGELOG_TOP_CHARS]
    if bridge_changed and new_bridge and new_bridge not in changelog_top:
        errors.append(f"{CHANGELOG_REL}: new bridge version {new_bridge} not mentioned at top")
    if ext_changed and new_manifest and new_manifest not in changelog_top:
        errors.append(f"{CHANGELOG_REL}: new extension version {new_manifest} not mentioned at top")
    if not errors:
        ok.append("CHANGELOG records the bumped version(s)")
    return ok, errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--base",
        default="HEAD",
        help="git ref to compare against (HEAD = uncommitted changes; origin/main = whole branch)",
    )
    parser.add_argument("--root", default=ROOT, help="repository root (default: script parent)")
    args = parser.parse_args(argv)

    ok, errors = check(os.path.abspath(args.root), args.base)
    for line in ok:
        print(f"[OK] {line}")
    for line in errors:
        print(f"[FAIL] {line}")
    print(f"RESULT: {'FAIL' if errors else 'PASS'} (base={args.base})")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
