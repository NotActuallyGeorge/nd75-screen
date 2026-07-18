#!/usr/bin/env python3
"""Serves state.json on 127.0.0.1:8765 with CORS for the ND75 status page.

The page (nd75-status.html, "Auto" checkbox) polls http://localhost:8765/state.json
every 5s; Claude Code or Codex hooks write the file via set_state.sh. Exits
silently if the port is already taken (cron keepalive calls this every minute).
"""
import errno
import http.server
import json
import os
import sys
import time
from urllib.parse import urlsplit

ROOT = os.path.dirname(os.path.abspath(__file__))
PORT = 8765
IDLE_BORED_S = 20 * 60  # done/waiting older than this is served as bored


def allowed_origin(origin):
    if not origin:
        return None
    if origin == 'null':  # file:// page
        return origin
    parsed = urlsplit(origin)
    if parsed.scheme in {'http', 'https'} and parsed.hostname in {'localhost', '127.0.0.1', '::1'}:
        return origin
    return None


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.split('?')[0] != '/state.json':
            self.send_response(404)
            self.end_headers()
            return
        origin = self.headers.get('Origin')
        cors_origin = allowed_origin(origin)
        if origin and not cors_origin:
            self.send_response(403)
            self.end_headers()
            return
        path = os.path.join(ROOT, 'state.json')
        try:
            with open(path, 'rb') as f:
                body = f.read()
            # A finished/waiting state left sitting for a while means nobody is
            # driving Claude — age it into bored so the screen says so.
            data = json.loads(body)
            idle = time.time() - os.path.getmtime(path)
            if data.get('state') in {'done', 'waiting'} and idle > IDLE_BORED_S:
                body = b'{"state":"bored","task":""}'
        except (OSError, ValueError):
            body = b'{"state":"bored","task":""}'
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        if cors_origin:
            self.send_header('Access-Control-Allow-Origin', cors_origin)
            self.send_header('Vary', 'Origin')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


if __name__ == '__main__':
    try:
        server = http.server.HTTPServer(('127.0.0.1', PORT), Handler)
    except OSError as exc:
        if exc.errno == errno.EADDRINUSE:
            sys.exit(0)   # already running
        raise
    server.serve_forever()
