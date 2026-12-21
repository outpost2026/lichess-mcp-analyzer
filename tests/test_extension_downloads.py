"""Extension download-folder helpers and wiring (JSON/MD dirs, shared sanitizer)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NODE = shutil.which("node")


def _read(rel: str) -> str:
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_download_dir_helper_sanitizes_relative_paths():
    script = r"""
const d = require("./extension/downloads.js");
const clean = ["chess", " chess\\narrative ", "../x", "C:/x", "/abs", "a//b/", "", "a<b", "a/../b", "a:b"]
  .map((v) => d.cleanDir(v));
const norm = ["", "..", "my/md", " chess "].map((v) => d.normalizeDir(v));
const join = [d.joinPath("reports", "a.md"), d.joinPath("..", "a.md")];
console.log(JSON.stringify({ def: d.DEFAULT_DIR, clean, norm, join }));
"""
    proc = subprocess.run(
        [NODE, "-e", script],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    data = json.loads(proc.stdout)
    assert data["def"] == "chess"
    assert data["clean"] == [
        "chess",
        "chess/narrative",
        None,
        None,
        None,
        "a/b",
        "",
        None,
        None,
        None,
    ]
    assert data["norm"] == ["chess", "chess", "my/md", "chess"]
    assert data["join"] == ["reports/a.md", "chess/a.md"]


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_extension_scripts_have_valid_syntax():
    for name in ("downloads.js", "background.js", "options.js", "report.js"):
        subprocess.run(
            [NODE, "--check", os.path.join("extension", name)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )


def test_extension_wires_configurable_report_dirs_and_md_autosave():
    options_html = _read("extension/options.html")
    assert 'id="json-dir"' in options_html
    assert 'id="md-dir"' in options_html
    assert options_html.index('src="downloads.js"') < options_html.index('src="options.js"')
    report_html = _read("extension/report.html")
    assert report_html.index('src="downloads.js"') < report_html.index('src="report.js"')
    background = _read("extension/background.js")
    assert 'importScripts("downloads.js")' in background
    assert "jsonDir: LcbDownloads.DEFAULT_DIR" in background
    assert "mdDir: LcbDownloads.DEFAULT_DIR" in background
    assert "joinPath(jsonDir, file)" in background
    assert "`downloaded:${file}`" in background
    assert "`downloaded:${filename}`" in background
    options = _read("extension/options.js")
    assert "jsonDir" in options and "mdDir" in options and "cleanDir" in options
    report = _read("extension/report.js")
    assert "saveNarrativeMd" in report
    assert "narrativeMd:${id}:${color}:${depth}" in report
    assert 'conflictAction: "overwrite"' in report
    assert "mdDir: LcbDownloads.DEFAULT_DIR" in report
