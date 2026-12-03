#!/usr/bin/env python3
"""Local HTTP bridge between the browser add-on and the coaching pipeline.

The browser cannot start Python, so an MV3 extension talks to this process over
127.0.0.1 instead. The bridge owns the queue, the timeout and the subprocess;
the extension owns nothing but presentation.

Design notes (see docs/04_BROWSER_ADDON_PLAN.md):

* Job-based, never synchronous. One pipeline run measured 32 s, which is past
  the 30 s `fetch` limit of an MV3 service worker.
* Bind 127.0.0.1 only. Authentication is a 32-byte token; the Origin allowlist
  is defence in depth, not the boundary.
* One worker, FIFO. Two clicks must never start two Stockfish processes.
* The pipeline writes into data/reports/, the extension only downloads.

Examples
--------
    .venv\\Scripts\\python.exe -X utf8 scripts\\bridge.py --print-token
    .venv\\Scripts\\python.exe -X utf8 scripts\\bridge.py --port 8765
"""

from __future__ import annotations

import argparse
import json
import os
import queue
import re
import secrets
import subprocess
import sys
import threading
import time
import uuid
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable
from urllib.parse import parse_qs, urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT, "data")
REPORTS_DIR = os.path.join(DATA_DIR, "reports")
TOKEN_PATH = os.path.join(DATA_DIR, "bridge_token")
COACH = os.path.join(ROOT, "scripts", "coach_single.py")

VERSION = "0.1.0"
GAME_ID_RE = re.compile(r"^[A-Za-z0-9]{8}$")
FILE_RE = re.compile(r"^[A-Za-z0-9._-]+\.json$")
COLORS = ("white", "black", "both")
ALLOWED_ORIGINS = ("https://lichess.org", "https://www.lichess.org")
EXTENSION_ORIGIN_PREFIX = "chrome-extension://"
MAX_QUEUE = 20
JOB_TIMEOUT_S = 900
MAX_BODY_BYTES = 4096


class PipelineError(RuntimeError):
    """The pipeline failed; the message is shown to the user verbatim."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


# --------------------------------------------------------------------------- #
# token
# --------------------------------------------------------------------------- #


def load_or_create_token(path: str = TOKEN_PATH) -> str:
    """Read the bridge token, creating it on first run."""
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as fh:
            token = fh.read().strip()
        if token:
            return token
    token = secrets.token_hex(32)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(token)
    return token


# --------------------------------------------------------------------------- #
# jobs
# --------------------------------------------------------------------------- #


class JobStore:
    """In-memory job table plus a bounded FIFO of pending jobs."""

    def __init__(self, max_queue: int = MAX_QUEUE) -> None:
        self.max_queue = max_queue
        self._lock = threading.Lock()
        self._jobs: dict[str, dict[str, Any]] = {}
        self._queue: queue.Queue[str] = queue.Queue()

    def submit(self, request: dict[str, Any]) -> dict[str, Any] | None:
        """Create a job, or return None when the queue is full."""
        with self._lock:
            pending = sum(1 for j in self._jobs.values() if j["state"] == "queued")
            if pending >= self.max_queue:
                return None
            job_id = uuid.uuid4().hex
            job = {
                "job_id": job_id,
                "state": "queued",
                "request": request,
                "result": None,
                "error": None,
                "created": time.time(),
            }
            self._jobs[job_id] = job
            self._queue.put(job_id)
            return job

    def get(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return dict(job) if job else None

    def set_state(self, job_id: str, state: str, **fields: Any) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return
            job["state"] = state
            job.update(fields)

    def next_job(self) -> dict[str, Any]:
        job_id = self._queue.get()
        with self._lock:
            return dict(self._jobs[job_id])

    def pending(self) -> int:
        with self._lock:
            return sum(1 for j in self._jobs.values() if j["state"] == "queued")

    def running(self) -> int:
        with self._lock:
            return sum(1 for j in self._jobs.values() if j["state"] == "running")


def report_filename(game_id: str) -> str:
    """Canonical pipeline name: single_game_<id>_<YYYYMMDD_HHMMSS>.json."""
    stamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    return f"single_game_{game_id}_{stamp}.json"


def find_existing(reports_dir: str, game_id: str) -> str | None:
    """Newest existing report for this game, if any."""
    if not os.path.isdir(reports_dir):
        return None
    prefix = f"single_game_{game_id}_"
    hits = [
        os.path.join(reports_dir, name)
        for name in os.listdir(reports_dir)
        if name.startswith(prefix) and name.endswith(".json")
    ]
    if not hits:
        return None
    return max(hits, key=os.path.getmtime)


# --------------------------------------------------------------------------- #
# pipeline runner
# --------------------------------------------------------------------------- #


def run_pipeline(
    game_id: str,
    color: str,
    llm: bool,
    out_path: str,
    timeout_s: int = JOB_TIMEOUT_S,
) -> dict[str, Any]:
    """Run one coaching pass and return the produced file metadata."""
    cmd = [
        sys.executable,
        "-X",
        "utf8",
        COACH,
        game_id,
        "--color",
        color,
        "--quiet",
        "--out",
        out_path,
    ]
    if not llm:
        cmd.append("--no-llm")
    try:
        proc = subprocess.run(
            cmd,
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_s,
        )
    except subprocess.TimeoutExpired as exc:
        raise PipelineError("timeout", f"pipeline exceeded {timeout_s} s") from exc
    if proc.returncode not in (0, 2):
        tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-3:]
        raise PipelineError("pipeline_failed", " | ".join(tail) or "no output")
    if not os.path.isfile(out_path):
        raise PipelineError("no_output", "pipeline exited without writing a report")
    return {
        "file": os.path.basename(out_path),
        "bytes": os.path.getsize(out_path),
        "partial": proc.returncode == 2,
    }


def worker_loop(store: JobStore, runner: Callable[..., dict[str, Any]], reports_dir: str) -> None:
    while True:
        job = store.next_job()
        job_id = job["job_id"]
        request = job["request"]
        game_id = request["game_id"]
        out_path = os.path.join(reports_dir, report_filename(game_id))
        started = time.time()
        store.set_state(job_id, "running")
        try:
            meta = runner(game_id, request["color"], request["llm"], out_path)
            store.set_state(
                job_id,
                "done",
                result={
                    "game_id": game_id,
                    "color": request["color"],
                    "llm": request["llm"],
                    "elapsed_s": round(time.time() - started, 1),
                    **meta,
                },
            )
        except PipelineError as exc:
            store.set_state(job_id, "error", error={"code": exc.code, "message": str(exc)})
        except Exception as exc:  # noqa: BLE001 - report, never crash the worker
            store.set_state(
                job_id,
                "error",
                error={"code": "internal", "message": f"{type(exc).__name__}: {exc}"},
            )


# --------------------------------------------------------------------------- #
# HTTP
# --------------------------------------------------------------------------- #


class BridgeServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self,
        address: tuple[str, int],
        token: str,
        reports_dir: str = REPORTS_DIR,
        runner: Callable[..., dict[str, Any]] = run_pipeline,
        max_queue: int = MAX_QUEUE,
        verbose: bool = False,
    ) -> None:
        super().__init__(address, BridgeHandler)
        self.token = token
        self.reports_dir = reports_dir
        self.runner = runner
        self.store = JobStore(max_queue=max_queue)
        self.verbose = verbose
        self.started = time.time()
        self._worker = threading.Thread(
            target=worker_loop,
            args=(self.store, self.runner, self.reports_dir),
            daemon=True,
        )
        self._worker.start()


class BridgeHandler(BaseHTTPRequestHandler):
    server: BridgeServer
    server_version = f"LichessBridge/{VERSION}"
    protocol_version = "HTTP/1.1"

    # -- helpers ----------------------------------------------------------

    def log_message(self, fmt: str, *args: Any) -> None:
        if getattr(self.server, "verbose", False):
            sys.stderr.write("[bridge] " + fmt % args + "\n")

    def _origin(self) -> str:
        return (self.headers.get("Origin") or "").strip()

    def _origin_allowed(self) -> bool:
        origin = self._origin()
        if not origin:
            # Non-browser client (curl, CLI). The token is still required.
            return True
        return origin in ALLOWED_ORIGINS or origin.startswith(EXTENSION_ORIGIN_PREFIX)

    def _cors_headers(self) -> None:
        origin = self._origin()
        if origin and self._origin_allowed():
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")

    def _token_ok(self, query: dict[str, list[str]] | None = None) -> bool:
        supplied = (self.headers.get("X-Bridge-Token") or "").strip()
        if not supplied and query:
            supplied = (query.get("token") or [""])[0].strip()
        return bool(supplied) and secrets.compare_digest(supplied, self.server.token)

    def _json(
        self, code: int, payload: dict[str, Any], extra: dict[str, str] | None = None
    ) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self._cors_headers()
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def _read_body(self) -> tuple[dict[str, Any] | None, bool]:
        """Read and drain the request body. Returns (payload, size_ok).

        Draining matters: an HTTP/1.1 keep-alive connection with unread body
        bytes corrupts the next request, and rejecting before reading makes the
        client see a reset instead of a clean 401/403.
        """
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            self.close_connection = True
            return None, False
        if length < 0 or length > MAX_BODY_BYTES:
            self.close_connection = True
            return None, False
        raw = self.rfile.read(length) if length else b""
        try:
            parsed = json.loads(raw.decode("utf-8")) if raw else {}
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None, True
        return (parsed if isinstance(parsed, dict) else None), True

    # -- routes -----------------------------------------------------------

    def do_OPTIONS(self) -> None:  # noqa: N802 - http.server API
        self.send_response(204)
        self._cors_headers()
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Bridge-Token")
        self.send_header("Access-Control-Max-Age", "600")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self) -> None:  # noqa: N802 - http.server API
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)

        if not self._origin_allowed():
            self._json(403, {"error": "origin_forbidden", "detail": self._origin()})
            return

        if path == "/health":
            self._json(
                200,
                {
                    "ok": True,
                    "version": VERSION,
                    "busy": self.server.store.running() > 0,
                    "queue": self.server.store.pending(),
                    "uptime_s": round(time.time() - self.server.started, 1),
                },
            )
            return

        if path.startswith("/jobs/"):
            if not self._token_ok(query):
                self._json(401, {"error": "unauthorized"})
                return
            job = self.server.store.get(path[len("/jobs/") :])
            if job is None:
                self._json(404, {"error": "job_not_found"})
                return
            self._json(
                200,
                {"state": job["state"], "result": job["result"], "error": job["error"]},
            )
            return

        if path.startswith("/files/"):
            if not self._token_ok(query):
                self._json(401, {"error": "unauthorized"})
                return
            self._serve_file(path[len("/files/") :])
            return

        self._json(404, {"error": "not_found"})

    def do_POST(self) -> None:  # noqa: N802 - http.server API
        path = urlparse(self.path).path
        body, size_ok = self._read_body()
        if not size_ok:
            self._json(413, {"error": "body_too_large", "max": MAX_BODY_BYTES})
            return
        if path != "/jobs":
            self._json(404, {"error": "not_found"})
            return
        if not self._origin_allowed():
            self._json(403, {"error": "origin_forbidden", "detail": self._origin()})
            return
        if not self._token_ok():
            self._json(401, {"error": "unauthorized"})
            return

        if body is None:
            self._json(400, {"error": "invalid_body"})
            return

        game_id = str(body.get("game_id") or "").strip()
        color = str(body.get("color") or "white").strip().lower()
        llm = bool(body.get("llm", False))
        force = bool(body.get("force", False))

        if not GAME_ID_RE.match(game_id):
            self._json(400, {"error": "invalid_game_id", "detail": "expected 8 alphanumerics"})
            return
        if color not in COLORS:
            self._json(400, {"error": "invalid_color", "detail": list(COLORS)})
            return

        existing = None if force else find_existing(self.server.reports_dir, game_id)
        if existing:
            self._json(
                202,
                {
                    "job_id": None,
                    "state": "done",
                    "dedup": os.path.basename(existing),
                    "result": {
                        "file": os.path.basename(existing),
                        "bytes": os.path.getsize(existing),
                    },
                },
            )
            return

        job = self.server.store.submit({"game_id": game_id, "color": color, "llm": llm})
        if job is None:
            self._json(409, {"error": "queue_full", "max": self.server.store.max_queue})
            return
        self._json(202, {"job_id": job["job_id"], "state": job["state"], "dedup": None})

    # -- files ------------------------------------------------------------

    def _serve_file(self, name: str) -> None:
        if not FILE_RE.match(name):
            self._json(404, {"error": "file_not_found"})
            return
        base = os.path.realpath(self.server.reports_dir)
        target = os.path.realpath(os.path.join(base, name))
        if os.path.commonpath([base, target]) != base or not os.path.isfile(target):
            self._json(404, {"error": "file_not_found"})
            return
        with open(target, "rb") as fh:
            body = fh.read()
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Disposition", f'attachment; filename="{name}"')
        self.send_header("Cache-Control", "no-store")
        self._cors_headers()
        self.end_headers()
        self.wfile.write(body)


# --------------------------------------------------------------------------- #
# entry point
# --------------------------------------------------------------------------- #


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Local bridge for the Lichess browser add-on")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--token-file", default=TOKEN_PATH)
    parser.add_argument("--print-token", action="store_true", help="Print the token and exit")
    parser.add_argument("--verbose", action="store_true", help="Log every request to stderr")
    args = parser.parse_args(argv)

    token = load_or_create_token(args.token_file)
    if args.print_token:
        print(token)
        return 0

    server = BridgeServer(
        (args.host, args.port),
        token=token,
        reports_dir=REPORTS_DIR,
        verbose=args.verbose,
    )
    host, port = server.server_address[:2]
    print(f"bridge listening on http://{host}:{port}")
    print(f"token file: {os.path.abspath(args.token_file)}")
    print("paste the token into the extension options: python scripts/bridge.py --print-token")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nbridge stopped")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
