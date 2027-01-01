import json
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from traceproof.web import evaluate_text


class handler(BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get("content-length", "0"))
        if length > 5_000_000:
            self._send({"status": "error", "reason": "request body too large"}, 413)
            return
        try:
            text = self.rfile.read(length).decode("utf-8-sig")
            self._send(evaluate_text(text), 200)
        except Exception as exc:
            self._send({"status": "error", "reason": str(exc)}, 400)

    def do_GET(self):
        self._send({"status": "ok", "service": "traceproof"}, 200)

    def _send(self, data, status):
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
