#!/usr/bin/env python3
"""
Blocking hook: fail if an audit contains cross-industry contamination or raw internal process notes.

Checks generated data in:
- recommendations
- content_rewrites
- implementation_actions
- optional rendered doc file
"""

from __future__ import annotations

import argparse
import os
import sqlite3
import sys
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parent.parent
TOOLS_DIR = WORKSPACE / 'tools'
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from industry_validator import resolve_industry_for_audit, validate_content_mismatch


TABLE_FIELD_MAP = {
    'recommendations': ['title', 'details', 'find_text', 'replace_text'],
    'content_rewrites': ['suggested_content', 'reasoning'],
    'implementation_actions': ['title', 'reason_why', 'suggested_text', 'find_text', 'replace_text', 'placement'],
}


def scan_table(conn: sqlite3.Connection, table: str, audit_id: int, industry: str) -> list[str]:
    cursor = conn.cursor()
    try:
        cursor.execute(f"PRAGMA table_info({table})")
        columns = {row[1] for row in cursor.fetchall()}
    except Exception:
        return []

    fields = [field for field in TABLE_FIELD_MAP.get(table, []) if field in columns]
    if not fields:
        return []

    context_fields = [
        field for field in ['page_url', 'source_url', 'target_url', 'page_type', 'action_type']
        if field in columns and field not in fields
    ]

    status_filter = ""
    if "status" in columns:
        status_filter = """
          AND COALESCE(status, 'planned') NOT IN (
            'qa_suppressed', 'quarantined', 'rejected', 'superseded', 'archived'
          )
        """

    select_fields = ', '.join(['id'] + fields + context_fields)
    violations: list[str] = []
    cursor.execute(f"SELECT {select_fields} FROM {table} WHERE audit_id = ? {status_filter}", (audit_id,))
    for row in cursor.fetchall():
        row_id = row[0]
        row_values = list(row)
        field_values = row_values[1:1 + len(fields)]
        context_values = row_values[1 + len(fields):]
        context_blob = ' '.join(str(value or '') for value in context_values)
        for field, value in zip(fields, field_values):
            value = value or ''
            ok, field_violations = validate_content_mismatch(f"{value} {context_blob}".strip(), industry)
            if ok:
                continue
            sample = ' | '.join(field_violations[:3])
            violations.append(f"{table}#{row_id}.{field}: {sample}")
            if len(violations) >= 20:
                return violations
    return violations


def scan_file(file_path: str, industry: str) -> list[str]:
    if not file_path or not os.path.exists(file_path):
        return []
    try:
        text = Path(file_path).read_text(encoding='utf-8', errors='ignore')
    except Exception as e:
        return [f"file_read_error: {e}"]
    ok, violations = validate_content_mismatch(text, industry)
    if ok:
        return []
    return [f"rendered_doc: {' | '.join(violations[:5])}"]


def main() -> int:
    parser = argparse.ArgumentParser(description='Fail on cross-industry contamination or internal note leakage')
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--db', default='data/rankings.db')
    parser.add_argument('--crawl', default='')
    parser.add_argument('--file', default='')
    args = parser.parse_args()

    industry = resolve_industry_for_audit(args.db, args.audit_id, crawl_path=args.crawl or None)
    print(f"Resolved industry: {industry}")

    conn = sqlite3.connect(args.db)
    try:
        violations: list[str] = []
        for table in TABLE_FIELD_MAP:
            violations.extend(scan_table(conn, table, args.audit_id, industry))
            if len(violations) >= 20:
                break
        violations.extend(scan_file(args.file, industry))
    finally:
        conn.close()

    if violations:
        print('INDUSTRY CONSISTENCY CHECK FAILED')
        for violation in violations[:20]:
            print(f'  - {violation}')
        return 1

    print('Industry consistency check passed.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
