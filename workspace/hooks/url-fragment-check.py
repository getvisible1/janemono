#!/usr/bin/env python3
"""
URL Fragment Check Hook \u2014 Blocks delivery if any DB table contains URLs
with # fragments. Fragments are client-side anchors, never separate pages,
and they cause false positives in cannibalization, page consolidation,
internal linking, and ranking analysis.

History (2026-04-06): [REDACTED_NAME] audit 37 V9 doc reported 3-way cannibalization
between #Elements_of_the_Crime, #Defenses, and #CALIFORNIA_VEHICLE_CODE on the
same page. Caused by GSC reporting anchor variants and the cannibalization
detector grouping by raw URL instead of fragment-stripped URL.

This hook scans all URL columns across the audit data and fails if any
contain '#'. The fix is always: strip the fragment in the upstream tool.

Usage:
    python hooks/url-fragment-check.py --audit-id 37
"""
import sys
import sqlite3
import argparse

sys.stdout.reconfigure(encoding='utf-8')

# Tables and columns to scan. Add new ones as the schema grows.
URL_COLUMNS = [
    ('url_cannibalization', 'urls'),
    ('url_cannibalization', 'query'),
    ('crawl_pages', 'url'),
    ('pagerank_scores', 'url'),
    ('internal_link_depth', 'url'),
    ('semantic_triples', 'url'),
    ('content_rewrites', 'page_url'),
    ('content_relevance', 'page_url'),
    ('schema_validation', 'url'),
    ('qrg_scores', 'url'),
    ('abcd_scores', 'url'),
    ('page_classifications', 'url'),
    ('recommendations', 'page_url'),
    ('recommendations', 'source_url'),
    ('recommendations', 'target_url'),
    ('page_consolidation', 'primary_url'),
    ('page_similarities', 'url_a'),
    ('page_similarities', 'url_b'),
]


def check(audit_id, db_path='data/rankings.db'):
    conn = sqlite3.connect(db_path)
    
    print(f"URL Fragment Check Hook \u2014 Audit #{audit_id}")
    print("=" * 60)
    
    failures = []
    for table, col in URL_COLUMNS:
        try:
            cols = [r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]
            if not cols or col not in cols:
                continue
            
            has_audit = 'audit_id' in cols
            if has_audit:
                q = f"SELECT COUNT(*) FROM {table} WHERE audit_id=? AND {col} LIKE '%#%'"
                params = (audit_id,)
            else:
                q = f"SELECT COUNT(*) FROM {table} WHERE {col} LIKE '%#%'"
                params = ()
            
            count = conn.execute(q, params).fetchone()[0]
            if count > 0:
                failures.append((table, col, count))
        except sqlite3.OperationalError:
            pass
    
    if not failures:
        print(f"  [OK] PASS \u2014 No URL fragments found in any audit data")
        conn.close()
        return True
    
    print(f"\n  [FAIL] {len(failures)} table(s)/column(s) contain URL fragments:\n")
    for table, col, count in failures:
        print(f"    {table}.{col}: {count} rows with '#'")
        # Show 2 sample rows
        try:
            cols = [r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]
            has_audit = 'audit_id' in cols
            if has_audit:
                rows = conn.execute(f"SELECT {col} FROM {table} WHERE audit_id=? AND {col} LIKE '%#%' LIMIT 2", (audit_id,)).fetchall()
            else:
                rows = conn.execute(f"SELECT {col} FROM {table} WHERE {col} LIKE '%#%' LIMIT 2").fetchall()
            for r in rows:
                val = (r[0] or '')[:160]
                print(f"      \u2192 {val}")
        except Exception:
            pass
    
    print("\n  FIX: The upstream tool needs to strip URL fragments before grouping.")
    print("  Use urllib.parse.urlsplit + urlunsplit with empty fragment, OR url.split('#')[0]")
    conn.close()
    return False


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--db', default='data/rankings.db')
    args = parser.parse_args()
    sys.exit(0 if check(args.audit_id, args.db) else 1)
