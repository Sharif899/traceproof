"""Local judge interface server using only the Python standard library."""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .futureagi import build_evaluation_payload, futureagi_state
from .loader import run_from_data
from .verdict import judge

ROOT = Path(__file__).resolve().parents[2]
MAX_BODY_BYTES = 5_000_000


def evaluate_data(data) -> dict:
    run = run_from_data(data)
    verdict = judge(run)
    output = verdict.to_dict()
    output["source_shape"] = run.source_shape
    output["run"] = run.to_dict()
    output["futureagi"] = futureagi_state()
    output["futureagi_payload"] = build_evaluation_payload(run, verdict)
    return output


def evaluate_text(text: str) -> dict:
    text = text.strip()
    try:
        return evaluate_data(json.loads(text))
    except json.JSONDecodeError:
        rows = [json.loads(line) for line in text.splitlines() if line.strip()]
        if rows and isinstance(rows[0], dict) and any(
            isinstance(rows[0].get(key), list)
            for key in ("steps", "spans", "events", "messages", "trajectory")
        ):
            if len(rows) > 1:
                raise ValueError("JSON lines contains multiple runs")
            return evaluate_data(rows[0])
        return evaluate_data(rows)


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.path in {"/", "/index.html"}:
            body = (ROOT / "web" / "index.html").read_bytes()
            self.send_response(200)
            self.send_header("content-type", "text/html; charset=utf-8")
            self.send_header("content-length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path == "/health":
            self._json({"status": "ok", "service": "traceproof"})
            return
        self._json({"status": "error", "reason": "not found"}, 404)

    def do_POST(self) -> None:
        if self.path != "/api/evaluate":
            self._json({"status": "error", "reason": "not found"}, 404)
            return
        length = int(self.headers.get("content-length", "0"))
        if length > MAX_BODY_BYTES:
            self._json({"status": "error", "reason": "request body too large"}, 413)
            return
        try:
            text = self.rfile.read(length).decode("utf-8-sig")
            self._json(evaluate_text(text))
        except (ValueError, json.JSONDecodeError, RecursionError) as exc:
            self._json({"status": "error", "reason": str(exc)}, 400)

    def _json(self, data: dict, status: int = 200) -> None:
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args) -> None:
        return


def serve(port: int = 8765) -> None:
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"TraceProof interface http://127.0.0.1:{port}")
    server.serve_forever()
