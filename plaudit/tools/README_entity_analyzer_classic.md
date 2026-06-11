# Classic Entity Analyzer

Restored local 4-tab toolbox matching the classic entity analyzer experience:

- Single Page
- Competitive Analysis
- Local Entities
- Machine ID Lookup

## Files

- `tools/entity_analyzer_web.py` - main Flask web server on port 8400
- `tools/entity_analyzer_classic.py` - thin adapter layer for classic UI responses
- `tools/entity_analyzer_classic.html` - classic UI
- `tools/entity_analyzer.py` - canonical audit entity engine

## Canonical backend path
Single Page and Competitive Analysis are audit-engine-backed.
They use the same source of truth as the audit workflow:

- `tools/entity_analyzer.py`
  - `discover_domain_graph(...)`
  - `scan_page(...)`
  - shared fetch/NLP/graph mapping logic in that file

`tools/entity_analyzer_classic.py` only adapts audit output for the UI. It is not a second entity engine.

## Run

From the workspace root:

```bash
python tools/entity_analyzer_web.py
```

## Open

```text
http://localhost:8400
```

## Notes

- The UI now calls local backend endpoints instead of exposing Google API calls in browser JavaScript.
- Single Page and Competitive Analysis reuse the audit-grade engine from `tools/entity_analyzer.py` under the classic UI shell.
- Single Page builds a one-page audit graph, then runs the same `discover_domain_graph` + `scan_page` flow used in audits.
- Competitive Analysis builds one shared audit graph across the target + competitors, then compares the audit scan output by graph node instead of the older weaker per-page V2 grouping.
- Local Entities uses Google Geocoding + Places.
- Machine ID Lookup uses Google Knowledge Graph Search.
- If a site blocks direct fetches, the backend can retry through the configured SOAX proxy for known/problem sites.

## API endpoints

- `GET /api/health`
- `POST /api/single`
- `POST /api/competitive`
- `POST /api/local`
- `POST /api/lookup`
