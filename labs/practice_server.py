"""A tiny practice server that runs on YOUR computer, so labs need no internet.

Run it in its own terminal and leave it open:
    uv run python labs/practice_server.py

It prints every request it receives exactly as it arrived, so you can SEE
the request line, the headers and the body that Guide 01 describes.

Endpoints:
    /echo           replies with JSON describing what it received (GET or POST)
    /status/<code>  replies with that status code (try 200, 400, 401, 404, 429, 500, 503)
    /slow?s=3       waits that many seconds before answering (for timeouts)
    /flaky          fails twice with 503, then works (resets with /reset)
    /limited        allows 3 calls, then answers 429 with Retry-After: 2
                    and keeps refusing for 2 seconds
    /html           returns HTML, not JSON (for the JSONDecodeError lab)
    /reset          clears the counters
Stop it with Ctrl+C.
"""

import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlsplit

HOST, PORT = "127.0.0.1", 8765
counters: dict[str, int] = {}
blocked_until: dict[str, float] = {}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:  # silence default logging
        pass

    def _read_body(self) -> bytes:
        length = int(self.headers.get("Content-Length", 0))
        return self.rfile.read(length) if length else b""

    def _show_raw_request(self, body: bytes) -> None:
        print("\n" + "=" * 60)
        print(self.requestline)  # e.g. POST /echo HTTP/1.1
        for name, value in self.headers.items():
            print(f"{name}: {value}")
        print()
        print(body.decode("utf-8", errors="replace") or "(no body)")
        print("=" * 60, flush=True)

    def _send(self, status: int, payload: Any, content_type: str = "application/json",
              extra: dict[str, str] | None = None) -> None:
        raw = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(raw)

    def _handle(self) -> None:
        body = self._read_body()
        self._show_raw_request(body)
        url = urlsplit(self.path)
        query = parse_qs(url.query)
        path = url.path

        if path == "/echo":
            parsed: Any = None
            if body:
                try:
                    parsed = json.loads(body)
                except json.JSONDecodeError:
                    parsed = "(body was not valid JSON)"
            self._send(200, {
                "method": self.command,
                "path": path,
                "query": query,
                "headers": {k.lower(): v for k, v in self.headers.items()},
                "json": parsed,
            })
        elif path.startswith("/status/"):
            try:
                code = int(path.rsplit("/", 1)[1])
                self._send(code, {"you_asked_for": code})
            except ValueError:
                self._send(400, {"error": "use /status/<number>"})
        elif path == "/slow":
            time.sleep(float(query.get("s", ["3"])[0]))
            self._send(200, {"waited": True})
        elif path == "/flaky":
            counters["flaky"] = counters.get("flaky", 0) + 1
            if counters["flaky"] <= 2:
                self._send(503, {"error": "temporarily unavailable"})
            else:
                self._send(200, {"ok": True, "attempt": counters["flaky"]})
        elif path == "/limited":
            now = time.monotonic()
            if now < blocked_until.get("limited", 0.0):
                self._send(429, {"error": "slow down"}, extra={"Retry-After": "2"})
            else:
                counters["limited"] = counters.get("limited", 0) + 1
                if counters["limited"] > 3:
                    blocked_until["limited"] = now + 2  # blocked for 2 seconds
                    counters["limited"] = 0
                    self._send(429, {"error": "slow down"}, extra={"Retry-After": "2"})
                else:
                    self._send(200, {"ok": True, "call": counters["limited"]})
        elif path == "/html":
            self._send(200, b"<html><body>Oops, not JSON</body></html>", "text/html")
        elif path == "/reset":
            counters.clear()
            blocked_until.clear()
            self._send(200, {"reset": True})
        else:
            self._send(404, {"error": f"no such path {path}"})

    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = _handle


if __name__ == "__main__":
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"Practice server on http://{HOST}:{PORT}  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
