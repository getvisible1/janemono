# Tool Interface Standard — v1.0 (March 23, 2026)

_Every audit tool MUST follow this spec. No exceptions._

## Required Arguments (ALL tools)

```
--audit-id N        # Audit ID (integer, required)
--campaign-id N     # Campaign ID (string, required)  
--crawl PATH        # Path to crawl JSON (required for crawl-dependent tools)
--client NAME       # Client slug (e.g. "cloud-maven")
--db PATH           # Database path (default: data/rankings.db)
```

Tools MAY accept additional arguments specific to their function.

## Required Output

### 1. DB Write (MANDATORY)
Every tool writes to its assigned DB table in `data/rankings.db`.
- Every row MUST include `audit_id`
- Use `INSERT OR IGNORE` to prevent duplicates on rerun
- If the tool finds nothing (e.g., zero schema on all pages), INSERT that finding — "no data found" IS data

### 2. JSON Summary (MANDATORY)
Last line of stdout MUST be a valid JSON object:
```json
{"tool": "technical_seo_check", "audit_id": 34, "rows_inserted": 1674, "status": "ok"}
```

If the tool fails:
```json
{"tool": "technical_seo_check", "audit_id": 34, "rows_inserted": 0, "status": "error", "error": "description"}
```

### 3. Exit Code
- Exit 0 = success (rows_inserted > 0)
- Exit 1 = failure (rows_inserted == 0 OR error)

### 4. Output Files (OPTIONAL, supplementary)
Tools MAY also write JSON/MD files to `clients/<client>/audit-data/`.
But the DB is the source of truth — files are supplementary.

## DB Table Requirements

Every tool's target table MUST have:
- `id` INTEGER PRIMARY KEY AUTOINCREMENT
- `audit_id` INTEGER NOT NULL
- `created_at` TEXT DEFAULT (datetime('now'))

Other columns per tool's needs.

## Standard Boilerplate

Every tool should start with:
```python
#!/usr/bin/env python3
"""
<Tool Name> — <one line description>
Writes to: <db_table> table
"""
import sys
import json
import sqlite3
import argparse
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

DB_PATH = 'data/rankings.db'

def get_args():
    parser = argparse.ArgumentParser(description='<description>')
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--campaign-id', required=True)
    parser.add_argument('--crawl', required=True, help='Path to crawl JSON')
    parser.add_argument('--client', required=True)
    parser.add_argument('--db', default=DB_PATH)
    # ... tool-specific args
    return parser.parse_args()

def load_crawl(path):
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)

def get_db(path):
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA journal_mode=WAL")
    return conn

def emit_summary(tool_name, audit_id, rows, status='ok', error=None):
    """Print JSON summary as last line — runner reads this."""
    summary = {
        'tool': tool_name,
        'audit_id': audit_id,
        'rows_inserted': rows,
        'status': status
    }
    if error:
        summary['error'] = error
    print(json.dumps(summary))

def main():
    args = get_args()
    crawl = load_crawl(args.crawl)
    conn = get_db(args.db)
    
    rows = 0
    try:
        # ... tool logic ...
        # INSERT into DB ...
        conn.commit()
        emit_summary('tool_name', args.audit_id, rows)
    except Exception as e:
        emit_summary('tool_name', args.audit_id, 0, 'error', str(e))
        sys.exit(1)
    finally:
        conn.close()

if __name__ == '__main__':
    main()
```

## Runner Integration

The audit runner reads the last line of stdout after each step:
1. Parse JSON summary
2. If `rows_inserted == 0` or `status == "error"` → mark step as FAILED
3. Log to `audit_runs` table with actual row count
4. Continue to next step (don't abort)

## Verification

After all 36 steps, runner prints checkpoint table:
```
# | Check                  | DB Table           | Rows | Status
1 | Full site crawl        | crawl_pages        | 280  | OK
2 | GSC data pull          | gsc_query_data     | 1050 | OK
...
```

ALL rows must be OK or CANNOT_COLLECT (with reason). 
FAILED or NOT_IN_DB blocks deliverable generation.

## Tool-to-Table Mapping

See `audit_registry.json` for the authoritative mapping of:
- tool name → DB table
- tool name → command
- tool name → phase

## Migration Checklist

For each of the 36 tools:
- [ ] Add --audit-id, --campaign-id, --crawl, --client args
- [ ] Add DB write with audit_id
- [ ] Add JSON summary output as last line
- [ ] Add exit code 1 on failure
- [ ] Test against CloudMaven crawl data
- [ ] Verify rows in DB after run
- [ ] Update audit_registry.json command if needed
