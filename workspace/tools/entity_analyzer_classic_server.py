#!/usr/bin/env python3
"""
Classic Entity Analyzer local server.

Run:
  python tools/entity_analyzer_classic_server.py

Open:
  http://localhost:8400
"""

from __future__ import annotations

import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

sys.stdout.reconfigure(encoding="utf-8")

from entity_analyzer_classic import analyze_competitive, analyze_single, find_local_entities, lookup_entity

DEFAULT_PORT = 8400
HTML_PATH = Path(__file__).parent / "entity_analyzer_classic.html"


class Handler(BaseHTTPRequestHandler):
    def _send_json(self, data: dict, status: int = 200) -> None:
        payload = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(payload)

    def _send_html(self) -> None:
        html = HTML_PATH.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(html)))
        self.end_headers()
        self.wfile.write(html)

    def do_OPTIONS(self) -> None:
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path in ("/", ""):
            self._send_html()
            return
        if parsed.path == "/api/health":
            self._send_json({"ok": True, "service": "classic-entity-analyzer"})
            return
        self.send_error(404)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        try:
            length = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(length) if length else b"{}"
            data = json.loads(body.decode("utf-8"))
        except Exception:
            self._send_json({"error": "Invalid JSON body"}, status=400)
            return

        try:
            if parsed.path == "/api/single":
                url = (data.get("url") or "").strip()
                if not url:
                    self._send_json({"error": "Missing url"}, status=400)
                    return
                result = analyze_single(url)
                if not result:
                    self._send_json({"error": "Could not fetch or analyze URL"}, status=502)
                    return
                self._send_json(result)
                return

            if parsed.path == "/api/competitive":
                target_url = (data.get("target_url") or "").strip()
                competitor_urls = [u.strip() for u in data.get("competitor_urls", []) if u and u.strip()]
                if not target_url or not competitor_urls:
                    self._send_json({"error": "Missing target_url or competitor_urls"}, status=400)
                    return
                result = analyze_competitive(target_url, competitor_urls)
                if not result:
                    self._send_json({"error": "Competitive analysis failed"}, status=502)
                    return
                self._send_json(result)
                return

            if parsed.path == "/api/local":
                city = (data.get("city") or "").strip()
                radius_miles = int(data.get("radius_miles") or 10)
                types = data.get("types") or []
                if not city:
                    self._send_json({"error": "Missing city"}, status=400)
                    return
                result = find_local_entities(city, types, radius_miles)
                if not result:
                    self._send_json({"error": "Local entity search failed"}, status=502)
                    return
                self._send_json(result)
                return

            if parsed.path == "/api/lookup":
                query = (data.get("query") or "").strip()
                if not query:
                    self._send_json({"error": "Missing query"}, status=400)
                    return
                result = lookup_entity(query, int(data.get("limit") or 10))
                if not result:
                    self._send_json({"error": "Lookup failed"}, status=502)
                    return
                self._send_json(result)
                return

            self.send_error(404)
        except Exception as exc:
            self._send_json({"error": str(exc)}, status=500)

    def log_message(self, format: str, *args) -> None:
        pass


def main() -> None:
    port = DEFAULT_PORT
    if len(sys.argv) > 1:
        try:
            port = int(sys.argv[1])
        except ValueError:
            print(f"Invalid port: {sys.argv[1]}")
            raise SystemExit(1)

    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    print(f"Classic Entity Analyzer running at http://localhost:{port}")
    print("Press Ctrl+C to stop")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping...")
        server.shutdown()


if __name__ == "__main__":
    main()
