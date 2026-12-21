"""Tests for the bridge/extension version bump gate."""

from __future__ import annotations

import importlib.util
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "verify_bridge_version", ROOT / "scripts" / "verify_bridge_version.py"
)
assert SPEC and SPEC.loader
mod = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mod)


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True)


def _write(repo: Path, rel: str, content: str) -> None:
    path = repo / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _repo(tmp_path: Path, *, bridge: str = "0.4.0", ext: str = "0.4.0") -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init")
    _write(
        repo,
        "scripts/bridge.py",
        f'VERSION = "{bridge}"\n',
    )
    _write(repo, "extension/manifest.json", f'{{"version": "{ext}"}}\n')
    _write(repo, "extension/report.js", "console.log('v1');\n")
    _write(
        repo,
        "CHANGELOG.md",
        f"# Changelog\n\n## [TEST] - 2026-12-21\n\nBridge {bridge}, Extension {ext}.\n",
    )
    _git(repo, "add", ".")
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-m", "init")
    return repo


def test_parse_helpers():
    assert mod.parse_bridge_version('VERSION = "0.4.0"\n') == "0.4.0"
    assert mod.parse_bridge_version("") is None
    assert mod.parse_manifest_version('{"version": "0.4.0"}') == "0.4.0"
    assert mod.parse_manifest_version("not json") is None


def test_no_change_passes(tmp_path):
    repo = _repo(tmp_path)
    _ok, errors = mod.check(str(repo), "HEAD")
    assert errors == []


def test_bridge_change_requires_version_bump(tmp_path):
    repo = _repo(tmp_path)
    _write(repo, "scripts/bridge.py", 'VERSION = "0.4.0"\nprint("x")\n')
    _ok, errors = mod.check(str(repo), "HEAD")
    assert any("VERSION was not bumped" in e for e in errors)

    _write(repo, "scripts/bridge.py", 'VERSION = "0.4.1"\nprint("x")\n')
    _write(repo, "CHANGELOG.md", "# Changelog\n\n## [TEST] - 2026-12-22\n\nBridge 0.4.1.\n")
    _ok, errors = mod.check(str(repo), "HEAD")
    assert errors == []


def test_bridge_bump_without_changelog_fails(tmp_path):
    repo = _repo(tmp_path)
    _write(repo, "scripts/bridge.py", 'VERSION = "0.4.1"\nprint("x")\n')
    _ok, errors = mod.check(str(repo), "HEAD")
    assert any("not mentioned at top" in e for e in errors)


def test_extension_change_requires_manifest_bump(tmp_path):
    repo = _repo(tmp_path)
    _write(repo, "extension/report.js", "console.log('v2');\n")
    _ok, errors = mod.check(str(repo), "HEAD")
    assert any("manifest version was not bumped" in e for e in errors)

    _write(repo, "extension/manifest.json", '{"version": "0.4.1"}\n')
    _write(repo, "CHANGELOG.md", "# Changelog\n\n## [TEST] - 2026-12-22\n\nExtension 0.4.1.\n")
    _ok, errors = mod.check(str(repo), "HEAD")
    assert errors == []


def test_extension_change_does_not_require_bridge_bump(tmp_path):
    repo = _repo(tmp_path)
    _write(repo, "extension/report.js", "console.log('v2');\n")
    _write(repo, "extension/manifest.json", '{"version": "0.4.1"}\n')
    _write(repo, "CHANGELOG.md", "# Changelog\n\n## [TEST] - 2026-12-22\n\nExtension 0.4.1.\n")
    _ok, errors = mod.check(str(repo), "HEAD")
    assert errors == []


def test_invalid_semver_fails(tmp_path):
    repo = _repo(tmp_path)
    _write(repo, "scripts/bridge.py", 'VERSION = "1.0"\nprint("x")\n')
    _write(repo, "CHANGELOG.md", "# Changelog\n\n## [TEST]\n\nVersion 1.0.\n")
    _ok, errors = mod.check(str(repo), "HEAD")
    assert any("invalid VERSION" in e for e in errors)
