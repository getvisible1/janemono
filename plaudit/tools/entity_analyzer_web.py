#!/usr/bin/env python3
"""
Entity Analyzer Web UI.

Canonical backend path for Single Page + Competitive Analysis:
    tools/entity_analyzer.py

This web app is intentionally just a UI/API wrapper. The actual audit entity
extraction and graph logic lives in tools/entity_analyzer.py and is routed
through tools/entity_analyzer_classic.py thin adapters for response shaping.

Run:
  python tools/entity_analyzer_web.py

Open:
  http://localhost:8400
"""

from __future__ import annotations

import sys
from pathlib import Path

from flask import Flask, jsonify, request, send_file

sys.stdout.reconfigure(encoding="utf-8")

try:
    from entity_analyzer_classic import (
        analyze_competitive,
        analyze_single,
        find_local_entities,
        lookup_entity,
    )
except ModuleNotFoundError:
    from tools.entity_analyzer_classic import (
        analyze_competitive,
        analyze_single,
        find_local_entities,
        lookup_entity,
    )

APP_PORT = 8400
HTML_PATH = Path(__file__).parent / "entity_analyzer_classic.html"

app = Flask(__name__)
app.config["JSON_SORT_KEYS"] = False


@app.get("/")
def index():
    return send_file(HTML_PATH)


@app.get("/api/health")
def api_health():
    return jsonify(
        {
            "ok": True,
            "service": "entity-analyzer-web",
            "ui": "classic",
            "canonical_backend": "tools/entity_analyzer.py",
            "adapter": "tools/entity_analyzer_classic.py",
        }
    )


@app.post("/api/single")
def api_single():
    payload = request.get_json(force=True) or {}
    url = (payload.get("url") or "").strip()
    if not url:
        return jsonify({"error": "Missing url"}), 400

    result = analyze_single(url)
    if not result:
        return jsonify({"error": "Could not fetch or analyze URL"}), 502
    return jsonify(result)


@app.post("/api/competitive")
def api_competitive():
    payload = request.get_json(force=True) or {}
    target_url = (payload.get("target_url") or "").strip()
    competitor_urls = [u.strip() for u in payload.get("competitor_urls", []) if u and u.strip()]

    if not target_url or not competitor_urls:
        return jsonify({"error": "Missing target_url or competitor_urls"}), 400

    result = analyze_competitive(target_url, competitor_urls)
    if not result:
        return jsonify({"error": "Competitive analysis failed"}), 502
    return jsonify(result)


@app.post("/api/local")
def api_local():
    payload = request.get_json(force=True) or {}
    city = (payload.get("city") or "").strip()
    radius_miles = int(payload.get("radius_miles") or 10)
    types = payload.get("types") or []

    if not city:
        return jsonify({"error": "Missing city"}), 400

    result = find_local_entities(city, types, radius_miles)
    if not result:
        return jsonify({"error": "Local entity search failed"}), 502
    return jsonify(result)


@app.post("/api/lookup")
def api_lookup():
    payload = request.get_json(force=True) or {}
    query = (payload.get("query") or "").strip()
    limit = int(payload.get("limit") or 10)

    if not query:
        return jsonify({"error": "Missing query"}), 400

    result = lookup_entity(query, limit)
    if not result:
        return jsonify({"error": "Lookup failed"}), 502
    return jsonify(result)


if __name__ == "__main__":
    print("Entity Analyzer Web UI")
    print("Classic UI shell, audit-engine-backed single/competitive analysis")
    print(f"Open http://localhost:{APP_PORT}")
    app.run(host="0.0.0.0", port=APP_PORT, debug=False, threaded=True)
