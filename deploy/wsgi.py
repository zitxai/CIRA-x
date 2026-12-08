"""WSGI entry point for hosts that only accept a WSGI callable.

The application in app.py is a stdlib BaseHTTPRequestHandler served by ThreadingHTTPServer,
which is what runs locally and in the container. A shared host such as PythonAnywhere cannot
run that server: it imports a WSGI callable and calls it. This module adapts one to the other
without touching app.py or changing a single route, header or response body.

Every attribute the handler touches is supplied here: path, headers, rfile, wfile,
client_address, send_response, send_header, end_headers, send_error. The handler's own methods
are called as plain functions with this adapter as self.
"""

from __future__ import annotations

import io
import os
import sys
import traceback
from http.client import responses
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# The incident record is the one artefact that has to survive a restart, so it gets an absolute
# path rather than one relative to whatever directory the host happens to run from.
os.environ.setdefault("CIRAXAI_INCIDENTS_DB", str(ROOT / "data" / "incidents.db"))

import app as ciraxai  # noqa: E402  (import after sys.path is set)


class _Headers:
    """The slice of the header interface the handler uses: .get(name, default)."""

    def __init__(self, environ: dict) -> None:
        self._environ = environ

    def get(self, name: str, default: str = "") -> str:
        key = name.upper().replace("-", "_")
        if key == "CONTENT_LENGTH":
            return self._environ.get("CONTENT_LENGTH") or default
        if key == "CONTENT_TYPE":
            return self._environ.get("CONTENT_TYPE") or default
        return self._environ.get("HTTP_" + key, default)


class _Exchange:
    """One request/response, in the shape BaseHTTPRequestHandler would have presented."""

    def __init__(self, environ: dict, body: bytes) -> None:
        query = environ.get("QUERY_STRING", "")
        self.path = environ.get("PATH_INFO", "/") + (("?" + query) if query else "")
        self.headers = _Headers(environ)
        self.rfile = io.BytesIO(body)
        self.wfile = io.BytesIO()
        self.client_address = (environ.get("REMOTE_ADDR", "127.0.0.1"), 0)
        self.status = 200
        self.headers_out: list[tuple[str, str]] = []

    def send_response(self, code: int, message: str | None = None) -> None:
        self.status = int(code)

    def send_header(self, key: str, value: str) -> None:
        self.headers_out.append((str(key), str(value)))

    def end_headers(self) -> None:
        pass

    def send_error(self, code: int, message: str | None = None, explain: str | None = None) -> None:
        self.status = int(code)
        phrase = responses.get(int(code), "Error")
        body = f"<!doctype html><meta charset=utf-8><title>{code} {phrase}</title><h1>{code} {phrase}</h1>"
        self.headers_out = [("Content-Type", "text/html; charset=utf-8")]
        self.wfile.write(body.encode("utf-8"))

    def log_message(self, fmt: str, *args) -> None:
        print(f"[wsgi] {fmt % args}")


def application(environ, start_response):
    method = environ.get("REQUEST_METHOD", "GET").upper()
    try:
        length = int(environ.get("CONTENT_LENGTH") or 0)
    except ValueError:
        length = 0
    body = environ["wsgi.input"].read(length) if length > 0 else b""
    exchange = _Exchange(environ, body)
    # The handler's own helpers are reached through self; bind them to this exchange.
    exchange._post = lambda path: ciraxai.Handler._post(exchange, path)
    exchange.decide = lambda payload, decision: ciraxai.Handler.decide(exchange, payload, decision)
    try:
        if method == "POST":
            ciraxai.Handler.do_POST(exchange)
        else:
            ciraxai.Handler.do_GET(exchange)
    except Exception:  # never let a traceback reach the wire
        print("[wsgi] unhandled error")
        traceback.print_exc()
        exchange.status = 500
        exchange.headers_out = [("Content-Type", "application/json; charset=utf-8")]
        exchange.wfile = io.BytesIO(b'{"error":"internal error","simulation_only":true}')
    payload = exchange.wfile.getvalue()
    headers = list(exchange.headers_out)
    if not any(k.lower() == "content-length" for k, _ in headers):
        headers.append(("Content-Length", str(len(payload))))
    start_response(f"{exchange.status} {responses.get(exchange.status, 'Unknown')}", headers)
    if method == "HEAD":
        return [b""]
    return [payload]
