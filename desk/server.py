"""Approval Desk, the web server. Python's standard library only: nothing to install.

Run it from the repository folder:  .\.venv\Scripts\python -m desk
Then open http://127.0.0.1:8000 in your browser.
"""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .core import Desk

PAGE = Path(__file__).with_name("index.html")
desk = Desk()


class Handler(BaseHTTPRequestHandler):
    def send_json(self, data, status=200):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def read_json(self):
        length = int(self.headers.get("Content-Length", 0))
        return json.loads(self.rfile.read(length) or b"{}")

    def do_GET(self):
        if self.path == "/":
            body = PAGE.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/api/state":
            self.send_json(desk.state())
        elif self.path == "/api/customers":
            self.send_json(desk.customers())
        else:
            self.send_json({"error": "not found"}, 404)

    def do_POST(self):
        data = self.read_json()
        if self.path == "/api/chat":
            desk.chat(str(data.get("message", "")), data.get("customer_id") or None)
        elif self.path == "/api/decide":
            desk.decide(int(data.get("id", 0)), bool(data.get("approve")))
        elif self.path == "/api/reset":
            desk.reset()
        else:
            self.send_json({"error": "not found"}, 404)
            return
        self.send_json(desk.state())

    def log_message(self, format, *args):
        pass  # keep the terminal quiet


def main():
    server = ThreadingHTTPServer(("127.0.0.1", 8000), Handler)
    print("Approval Desk is running at http://127.0.0.1:8000  (Ctrl+C to stop)")
    server.serve_forever()
