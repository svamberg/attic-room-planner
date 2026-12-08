#!/usr/bin/env python3
"""Local server for planner.html.

Usage:  ./serve.py [port]   (then open http://127.0.0.1:8765/planner.html)

GET  /...         static files from this directory
GET  /api/list    list of *.json variants
PUT  /<name>.json save JSON (the previous version is backed up to history/)
"""
import http.server
import json
import os
import re
import shutil
import sys
import time
import urllib.parse

ROOT = os.path.dirname(os.path.abspath(__file__))
HIST = os.path.join(ROOT, "history")
NAME = re.compile(r"^[\w\-. ]+\.json$")
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8765


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=ROOT, **k)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, fmt, *args):
        if self.command != "GET":
            super().log_message(fmt, *args)

    def _json(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.split("?")[0] == "/api/list":
            files = sorted(f for f in os.listdir(ROOT) if NAME.match(f))
            return self._json(200, files)
        return super().do_GET()

    def do_PUT(self):
        name = urllib.parse.unquote(self.path.split("?")[0].lstrip("/"))
        if "/" in name or not NAME.match(name):
            return self._json(400, {"error": "invalid file name"})
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        try:
            json.loads(body)
        except ValueError as e:
            return self._json(400, {"error": f"invalid JSON: {e}"})
        path = os.path.join(ROOT, name)
        if os.path.exists(path):
            os.makedirs(HIST, exist_ok=True)
            stamp = time.strftime("%Y%m%d-%H%M%S")
            shutil.copy2(path, os.path.join(HIST, f"{name[:-5]}-{stamp}.json"))
        tmp = path + ".tmp"
        with open(tmp, "wb") as f:
            f.write(body)
        os.replace(tmp, path)
        return self._json(200, {"ok": True, "file": name})


if __name__ == "__main__":
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"Planner: http://127.0.0.1:{PORT}/planner.html  (Ctrl+C to stop)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
