"""Approval Desk, the web server. Python's standard library only: nothing to install.

Run it from the repository folder:  python -m desk
Customers open http://127.0.0.1:8000
The sales manager opens http://127.0.0.1:8000/manager and types the PIN the terminal prints.
"""

import json
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .core import Desk

PAGES = {"/": "index.html", "/manager": "manager.html"}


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

    def is_manager(self):
        """True only if the request carries the manager's PIN."""
        sent = self.headers.get("X-Manager-Pin", "").encode()
        return secrets.compare_digest(sent, self.server.pin.encode())

    def do_GET(self):
        desk = self.server.desk
        if self.path in PAGES:
            body = Path(__file__).with_name(PAGES[self.path]).read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/api/state":
            self.send_json(desk.state())
        elif self.path == "/api/customers":
            self.send_json(desk.customers())
        elif self.path == "/api/manager/state":
            if self.is_manager():
                self.send_json(desk.state(manager=True))
            else:
                self.send_json({"error": "wrong or missing manager PIN"}, 403)
        else:
            self.send_json({"error": "not found"}, 404)

    def do_POST(self):
        desk = self.server.desk
        try:
            data = self.read_json()
        except ValueError:
            self.send_json({"error": "bad request"}, 400)
            return
        if self.path == "/api/chat":
            desk.chat(str(data.get("message", "")), data.get("customer_id") or None)
        elif self.path == "/api/lead":
            desk.submit_lead(str(data.get("company", "")), str(data.get("email", "")), str(data.get("notes", "")))
        elif self.path in ("/api/decide", "/api/reset"):
            if not self.is_manager():
                self.send_json({"error": "wrong or missing manager PIN"}, 403)
                return
            if self.path == "/api/decide":
                desk.decide(int(data.get("id", 0)), bool(data.get("approve")))
            else:
                desk.reset()
        else:
            self.send_json({"error": "not found"}, 404)
            return
        self.send_json(desk.state(manager=self.is_manager()))

    def log_message(self, format, *args):
        pass  # keep the terminal quiet


def make_server(port=8000, pin=None):
    """A desk server on this computer only. The manager's PIN is random unless one is given."""
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.desk = Desk()
    server.pin = pin or secrets.token_hex(3)
    return server


def main():
    server = make_server()
    print("Approval Desk is running (Ctrl+C to stop)")
    print("  Customer page: http://127.0.0.1:8000")
    print("  Manager page:  http://127.0.0.1:8000/manager")
    print(f"  Manager PIN:   {server.pin}")
    server.serve_forever()
