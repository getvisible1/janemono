# Entity Analyzer Web UI

## Canonical backend
Single Page and Competitive Analysis now use the audit source of truth:

`tools/entity_analyzer.py`

The web app itself is only a wrapper:
- `tools/entity_analyzer_web.py` = Flask UI/API server
- `tools/entity_analyzer_classic.py` = thin adapter/formatting layer
- `tools/entity_analyzer_classic.html` = classic 4-tab UI

## What changed
- Restored the classic UI experience instead of the separate Discover/Scan/Compare-only rebuild.
- Removed the separate web-only backend path for Single and Competitive.
- Routed Single Page and Competitive Analysis through the same audit engine functions used in audit workflows.

## Exact source path now used
For audit-backed analysis, the effective path is:

- `tools/entity_analyzer.py`
  - `discover_domain_graph(...)`
  - `scan_page(...)`
  - supporting fetch/NLP/mapping logic in that same file

`tools/entity_analyzer_classic.py` does not re-implement entity extraction. It only:
- calls the audit engine
- formats responses for the classic UI
- keeps Local Entities and Machine ID Lookup available

## Run
From workspace root:

```bash
python tools/entity_analyzer_web.py
```

## URL
`http://localhost:8400`

## Notes
- Requires valid GCP and OpenAI keys in `.credentials`.
- Single Page uses the audit engine on a one-page graph.
- Competitive Analysis uses one shared audit graph across the target and competitor URLs, then compares audit scan output.
- Local Entities and Machine ID Lookup remain available, but they are not part of the audit engine path.
