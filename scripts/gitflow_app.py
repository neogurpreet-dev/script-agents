"""Gitflow desktop app: the gitflow.py workflow behind buttons, in its own window.

Run from the code/ folder:
    uv run python scripts/gitflow_app.py

How it works: a tiny web server starts on this PC only (127.0.0.1, random port),
then Edge or Chrome opens the page from scripts/gitflow_app_ui/ as an app window.
Every button runs scripts/gitflow.py in the background, so all of its safety rules
still apply. The server shuts itself down when the window closes.

Security: a random token is required on every request, the Host and Origin headers
must match this server exactly, actions come from a fixed allowlist, file names must
be ones git itself reported, and nothing is ever passed through a shell.
"""

from __future__ import annotations

import hmac
import json
import os
import secrets
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

from gitflow import looks_secret

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # hide console flashes on Windows
ACTIONS = frozenset({"status", "fetch", "check", "save", "push", "pull", "log", "sync"})
MAX_BODY = 64 * 1024
MAX_MESSAGE = 500
FIRST_CONTACT_GRACE = 90.0  # seconds to wait for the window to open
HEARTBEAT_TIMEOUT = 20.0  # seconds without a sign of life before shutting down
BYE_DELAY = 3.0  # a page reload sends "bye" too, so wait briefly before stopping


# ---------- pure helpers (tested in tests/test_gitflow_app.py) ----------


@dataclass(frozen=True)
class Change:
    """One changed file from git status."""

    code: str  # two-letter git status, e.g. " M", "??", " D"
    path: str
    orig: str = ""  # old path for a rename

    @property
    def kind(self) -> str:
        if self.code == "??" or "A" in self.code:
            return "new"
        if "D" in self.code:
            return "deleted"
        if "R" in self.code:
            return "renamed"
        return "modified"

    @property
    def secret(self) -> bool:
        return looks_secret(self.path)

    def to_json(self) -> dict[str, Any]:
        return {"path": self.path, "orig": self.orig, "kind": self.kind, "secret": self.secret}


def parse_porcelain_z(data: str) -> list[Change]:
    """Parse `git status --porcelain=v1 -z` output into Change records."""
    parts = data.split("\0")
    changes: list[Change] = []
    i = 0
    while i < len(parts):
        entry = parts[i]
        i += 1
        if len(entry) < 4:
            continue
        code, path = entry[:2], entry[3:]
        orig = ""
        if "R" in code or "C" in code:
            orig = parts[i] if i < len(parts) else ""
            i += 1
        changes.append(Change(code, path, orig))
    return changes


def find_repo(start: Path) -> Path | None:
    """Walk up from start to the folder that holds scripts/gitflow.py."""
    for folder in (start, *start.parents):
        if (folder / "scripts" / "gitflow.py").is_file():
            return folder
    return None


def gitflow_command(uv: str, args: list[str]) -> list[str]:
    """The full command that runs gitflow.py through uv, unbuffered so output is live."""
    return [uv, "run", "--quiet", "python", "-u", "scripts/gitflow.py", *args]


def line_tag(line: str) -> str:
    """Which colour a line of output gets in the console ('' for plain)."""
    text = line.strip()
    low = text.lower()
    if text.startswith("$ "):
        return "cmd"
    if text.startswith("===") or text == "Summary":
        return "head"
    if text.startswith(("FAIL", "Stopped")) or any(
        w in low for w in ("error", "rejected", "fatal", "failed")
    ):
        return "bad"
    if text.startswith(("WARNING", "note:", "Note:", "deleted")):
        return "warn"
    if text.startswith(("PASS", "Secrets: OK")) or "passed" in low:
        return "ok"
    return ""


def is_allowed_request(
    host: str | None, origin: str | None, token: str | None, expected: str, port: int
) -> bool:
    """Only this page, on this exact address, holding the secret token, may talk to us.

    The Host check blocks DNS-rebinding tricks, the Origin check blocks other websites
    open in the browser, and the token proves the request came from our own window.
    """
    address = f"127.0.0.1:{port}"
    if host != address:
        return False
    if origin is not None and origin != f"http://{address}":
        return False
    return token is not None and hmac.compare_digest(token, expected)


def build_action_args(action: str, payload: dict[str, Any], known: set[str]) -> list[str]:
    """Turn a request from the page into gitflow.py arguments, or raise ValueError.

    `known` is the set of paths git status reported just now; any other path is refused.
    The message travels as one argv item (--message=...), never through a shell.
    """
    if action not in ACTIONS:
        raise ValueError(f"unknown action {action!r}")
    if action == "fetch":
        return ["status", "--fetch"]
    if action not in ("save", "sync"):
        return [action]
    message = payload.get("message")
    if not isinstance(message, str) or not message.strip():
        raise ValueError("a commit message is required")
    message = message.strip()
    if len(message) > MAX_MESSAGE or "\0" in message:
        raise ValueError("the commit message is too long or has invalid characters")
    only = payload.get("only")
    if not isinstance(only, list) or not only or not all(isinstance(p, str) for p in only):
        raise ValueError("choose at least one file")
    for path in only:
        if path not in known:
            raise ValueError(f"{path!r} is not one of the changed files")
        if path.startswith("-") or looks_secret(path):
            raise ValueError(f"{path!r} cannot be committed")
    args = [action, f"--message={message}", "--yes"]
    if payload.get("skip_checks") is True:
        args.append("--skip-checks")
    return [*args, "--only", *only]


# ---------- running gitflow.py ----------


@dataclass
class Job:
    action: str
    lines: list[dict[str, str]] = field(default_factory=list)
    running: bool = True
    code: int | None = None
    proc: subprocess.Popen[str] | None = None


class Backend:
    """Holds the repo, the current job and the heartbeat clock."""

    def __init__(self, repo: Path, uv: str | None) -> None:
        self.repo, self.uv = repo, uv
        self.lock = threading.Lock()
        self.job: Job | None = None
        self.jobs_started = 0
        self.started = time.monotonic()
        self.last_seen: float | None = None
        self.bye_at: float | None = None

    def git(self, *args: str) -> str:
        try:
            proc = subprocess.run(
                ["git", *args], cwd=self.repo, capture_output=True, text=True, check=False,
                encoding="utf-8", errors="replace", timeout=15, creationflags=NO_WINDOW,
            )
        except (OSError, subprocess.TimeoutExpired):
            return ""
        return proc.stdout if proc.returncode == 0 else ""

    def changes(self) -> list[Change]:
        return parse_porcelain_z(self.git("status", "--porcelain=v1", "-z", "-uall"))

    def info(self) -> dict[str, Any]:
        counts = self.git("rev-list", "--left-right", "--count", "@{u}...HEAD").split()
        ahead = behind = None
        if len(counts) == 2:
            behind, ahead = int(counts[0]), int(counts[1])
        return {
            "repo": str(self.repo),
            "branch": self.git("branch", "--show-current").strip() or "detached",
            "ahead": ahead,
            "behind": behind,
            "uv": self.uv is not None,
        }

    def start(self, action: str, payload: dict[str, Any]) -> dict[str, Any]:
        if self.uv is None:
            raise ValueError("'uv' was not found on this PC")
        known: set[str] = set()
        if action in ("save", "sync"):
            for change in self.changes():
                known.update(p for p in (change.path, change.orig) if p)
        args = build_action_args(action, payload, known)
        with self.lock:
            if self.job is not None and self.job.running:
                raise RuntimeError("another command is still running")
            job = Job(action)
            shown = " ".join(a if " " not in a else f'"{a}"' for a in args)
            job.lines.append({"text": f"$ gitflow {shown}", "tag": "cmd"})
            env = dict(os.environ, PYTHONIOENCODING="utf-8", GIT_TERMINAL_PROMPT="0")
            job.proc = subprocess.Popen(
                gitflow_command(self.uv, args), cwd=self.repo, stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                encoding="utf-8", errors="replace", creationflags=NO_WINDOW, env=env,
            )
            self.job = job
            self.jobs_started += 1
            threading.Thread(target=self._read, args=(job,), daemon=True).start()
            return {"job": self.jobs_started}

    def _read(self, job: Job) -> None:
        assert job.proc is not None and job.proc.stdout is not None
        for raw in job.proc.stdout:
            line = raw.rstrip("\r\n")
            with self.lock:
                job.lines.append({"text": line, "tag": line_tag(line)})
        code = job.proc.wait()
        with self.lock:
            job.code, job.running = code, False

    def poll(self, since: int) -> dict[str, Any]:
        with self.lock:
            job = self.job
            if job is None:
                return {"job": 0, "lines": [], "next": 0, "running": False, "code": None}
            return {
                "job": self.jobs_started,
                "action": job.action,
                "lines": job.lines[since:],
                "next": len(job.lines),
                "running": job.running,
                "code": job.code,
            }

    def stop(self) -> None:
        with self.lock:
            if self.job is not None and self.job.running and self.job.proc is not None:
                self.job.proc.terminate()
                self.job.lines.append({"text": "Stopped by you.", "tag": "bad"})

    def busy(self) -> bool:
        with self.lock:
            return self.job is not None and self.job.running

    def seen(self) -> None:
        self.last_seen = time.monotonic()
        self.bye_at = None

    def should_exit(self) -> bool:
        now = time.monotonic()
        if self.busy():
            return False  # never cut a commit or push off halfway
        if self.bye_at is not None and now - self.bye_at > BYE_DELAY:
            return True
        if self.last_seen is None:
            return now - self.started > FIRST_CONTACT_GRACE
        return now - self.last_seen > HEARTBEAT_TIMEOUT


# ---------- the web server ----------


def ui_dir() -> Path:
    base = getattr(sys, "_MEIPASS", None)  # set inside a PyInstaller .exe
    return (Path(base) if base else Path(__file__).resolve().parent) / "gitflow_app_ui"


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, backend: Backend, token: str) -> None:
        super().__init__(("127.0.0.1", 0), Handler)
        self.backend, self.token = backend, token
        self.port = int(self.server_address[1])
        self.page = (ui_dir() / "index.html").read_text(encoding="utf-8")


class Handler(BaseHTTPRequestHandler):
    server: Server
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:
        pass  # keep the console quiet

    def _send(self, status: int, body: bytes, ctype: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, data: dict[str, Any]) -> None:
        self._send(status, json.dumps(data).encode(), "application/json")

    def _allowed(self, token: str | None) -> bool:
        return is_allowed_request(
            self.headers.get("Host"), self.headers.get("Origin"), token,
            self.server.token, self.server.port,
        )

    def do_GET(self) -> None:
        url = urlsplit(self.path)
        token = parse_qs(url.query).get("t", [None])[0]
        if url.path != "/" or not self._allowed(token):
            self._send(403, b"Forbidden", "text/plain")
            return
        page = self.server.page.replace("__GITFLOW_TOKEN__", self.server.token)
        self.send_response(200)
        body = page.encode()
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
            "connect-src 'self'; img-src data:; base-uri 'none'; form-action 'none'; "
            "frame-ancestors 'none'",
        )
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        if not self._allowed(self.headers.get("X-Gitflow-Token")):
            self._json(403, {"error": "forbidden"})
            return
        if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
            self._json(415, {"error": "JSON only"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = -1
        if not 0 <= length <= MAX_BODY:
            self._json(413, {"error": "request too large"})
            return
        try:
            payload = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            self._json(400, {"error": "bad JSON"})
            return
        if not isinstance(payload, dict):
            self._json(400, {"error": "bad JSON"})
            return
        backend = self.server.backend
        backend.seen()
        route = urlsplit(self.path).path
        try:
            if route == "/api/info":
                self._json(200, backend.info())
            elif route == "/api/changes":
                self._json(200, {"changes": [c.to_json() for c in backend.changes()]})
            elif route == "/api/run":
                action = payload.get("action")
                if not isinstance(action, str):
                    raise ValueError("missing action")
                self._json(200, backend.start(action, payload))
            elif route == "/api/poll":
                since = payload.get("since", 0)
                self._json(200, backend.poll(since if isinstance(since, int) else 0))
            elif route == "/api/stop":
                backend.stop()
                self._json(200, {"ok": True})
            elif route == "/api/bye":
                backend.bye_at = time.monotonic()
                self._json(200, {"ok": True})
            else:
                self._json(404, {"error": "not found"})
        except ValueError as exc:
            self._json(400, {"error": str(exc)})
        except RuntimeError as exc:
            self._json(409, {"error": str(exc)})

    def do_PUT(self) -> None:
        self._json(405, {"error": "method not allowed"})

    do_DELETE = do_PATCH = do_OPTIONS = do_PUT


# ---------- the window ----------


def find_app_browser() -> str | None:
    """Edge or Chrome, which can open a page as a plain app window."""
    local = os.environ.get("LOCALAPPDATA", "")
    candidates = [
        shutil.which("msedge"),
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        shutil.which("chrome"),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        str(Path(local) / "Google" / "Chrome" / "Application" / "chrome.exe"),
    ]
    return next((c for c in candidates if c and Path(c).is_file()), None)


def open_window(url: str) -> None:
    browser = find_app_browser()
    if browser is None:
        webbrowser.open(url)
        return
    profile = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Gitflow" / "window"
    profile.mkdir(parents=True, exist_ok=True)
    subprocess.Popen(
        [
            browser, f"--app={url}", f"--user-data-dir={profile}",
            "--window-size=1240,860", "--no-first-run", "--no-default-browser-check",
        ],
        creationflags=NO_WINDOW,
    )


def main() -> int:
    start = Path(sys.executable if getattr(sys, "frozen", False) else __file__)
    repo = find_repo(start.resolve().parent)
    if repo is None:
        print("Could not find scripts/gitflow.py. Keep Gitflow.exe inside the code folder.")
        return 1
    backend = Backend(repo, shutil.which("uv"))
    server = Server(backend, secrets.token_urlsafe(32))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.port}/?t={server.token}"
    print(f"Gitflow is running for {repo}. Close its window to stop it.")
    open_window(url)
    try:
        while not backend.should_exit():
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    server.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
