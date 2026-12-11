#!/usr/bin/env python3
import json, os, subprocess
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

PORT = int(os.environ.get("OE_AGENT_PORT", "8089"))
TOKEN = os.environ.get("OE_TOKEN", "").strip()
BACKEND = os.environ.get("OE_BACKEND", "auto").strip().lower()
TARGET = os.environ.get("OE_TARGET", "").strip()

def _run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=15)

def _detect():
    if BACKEND in ("docker", "systemd") and TARGET:
        return BACKEND, TARGET
    if BACKEND in ("auto", "docker"):
        r = _run(["docker", "ps", "-a", "--format", "{{.Names}}"])
        if r.returncode == 0:
            for name in r.stdout.splitlines():
                if "octoeverywhere" in name.lower():
                    return "docker", name.strip()
    if BACKEND in ("auto", "systemd"):
        r = _run(["systemctl", "list-unit-files", "--type=service", "--no-legend"])
        if r.returncode == 0:
            for ln in r.stdout.splitlines():
                svc = ln.split()[0] if ln.split() else ""
                if "octoeverywhere" in svc.lower():
                    return "systemd", svc.strip()
    return None, None

def _state():
    b, t = _detect()
    if b == "docker":
        r = _run(["docker", "inspect", "-f", "{{.State.Running}}", t])
        return "on" if r.returncode == 0 and r.stdout.strip().lower() == "true" else "off"
    if b == "systemd":
        r = _run(["systemctl", "is-active", t])
        return "on" if r.returncode == 0 and r.stdout.strip() == "active" else "off"
    return "off"

def _switch(want_on):
    b, t = _detect()
    if b == "docker":
        _run(["docker", "start" if want_on else "stop", t])
    elif b == "systemd":
        _run(["systemctl", "start" if want_on else "stop", t])
    return _state()

class Handler(BaseHTTPRequestHandler):
    def _auth(self):
        if not TOKEN:
            return True
        q = parse_qs(urlparse(self.path).query)
        hdr = self.headers.get("Authorization", "")
        return (q.get("token", [""])[0] == TOKEN) or (hdr == f"Bearer {TOKEN}")

    def _send(self, code, payload):
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if not self._auth():
            return self._send(401, {"error": "unauthorized"})
        p = urlparse(self.path).path
        if p == "/status":
            return self._send(200, {"state": _state()})
        if p == "/on":
            return self._send(200, {"state": _switch(True)})
        if p == "/off":
            return self._send(200, {"state": _switch(False)})
        self._send(404, {"error": "not found"})

    def do_POST(self):
        self.do_GET()

    def log_message(self, *args):
        pass

if __name__ == "__main__":
    HTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
