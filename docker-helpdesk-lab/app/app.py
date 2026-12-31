"""Tiny ticket status board used to practise container operations.

Standard library only, so the image stays small and there is nothing to
pip-install at build time. State is in memory on purpose: this is a lab for
image / container / Compose mechanics, not a ticketing system.
"""
import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer

TICKETS = [
    {"id": "INC-1001", "title": "VPN drops on hotel Wi-Fi", "status": "open", "priority": "P3"},
    {"id": "INC-1002", "title": "Outlook profile rebuild", "status": "in_progress", "priority": "P4"},
    {"id": "INC-1003", "title": "New-hire laptop imaging", "status": "open", "priority": "P4"},
]


def health_payload():
    return {"status": "ok", "tickets": len(TICKETS)}


def tickets_payload(status=None):
    rows = [t for t in TICKETS if status is None or t["status"] == status]
    return {"count": len(rows), "tickets": rows}


class Handler(BaseHTTPRequestHandler):
    def _send(self, payload, code=200):
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802 - http.server naming
        path, _, query = self.path.partition("?")
        if path == "/health":
            self._send(health_payload())
        elif path == "/tickets":
            status = None
            for pair in query.split("&"):
                if pair.startswith("status="):
                    status = pair.split("=", 1)[1] or None
            self._send(tickets_payload(status))
        else:
            self._send({"error": "not found", "routes": ["/health", "/tickets"]}, 404)

    def log_message(self, fmt, *args):  # keep container logs one line per request
        print(f"{self.address_string()} {fmt % args}", flush=True)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8080"))
    print(f"ticket board listening on 0.0.0.0:{port}", flush=True)
    HTTPServer(("0.0.0.0", port), Handler).serve_forever()
