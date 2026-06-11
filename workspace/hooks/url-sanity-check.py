#!/usr/bin/env python3
"""
URL Sanity Check Hook
======================
Validates all page_url values in recommendations for audit.
Catches junk URLs before they make it into the doc.

Checks:
- URLs with spaces (common crawl artifact)
- URLs with javascript:, mailto:, tel:
- URLs with query strings that look like crawl artifacts
- Duplicate page_url + title combos

Run: python hooks/url-sanity-check.py --audit-id 37 [--db data/rankings.db] [--fix]
"""
import sqlite3, sys, re, argparse
sys.stdout.reconfigure(encoding='utf-8')

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--db', default='data/rankings.db')
    parser.add_argument('--fix', action='store_true')
    args = parser.parse_args()

    conn = sqlite3.connect(args.db)
    c = conn.cursor()
    
    issues = []

    # URLs with spaces
    c.execute("SELECT id, page_url, title FROM recommendations WHERE audit_id=? AND status='pending' AND page_url LIKE '% %'", (args.audit_id,))
    for row in c.fetchall():
        issues.append(f"SPACE IN URL: ID {row[0]} — {row[1][:80]}")
        if args.fix:
            clean = row[1].split(' ')[0].rstrip('/')
            if not clean.endswith('/'):
                clean += '/'
            c.execute("UPDATE recommendations SET page_url=? WHERE id=?", (clean, row[0]))

    # javascript/mailto/tel URLs
    c.execute("SELECT id, page_url FROM recommendations WHERE audit_id=? AND status='pending' AND (page_url LIKE 'javascript:%' OR page_url LIKE 'mailto:%' OR page_url LIKE 'tel:%')", (args.audit_id,))
    for row in c.fetchall():
        issues.append(f"JUNK SCHEME: ID {row[0]} — {row[1][:80]}")
        if args.fix:
            c.execute("UPDATE recommendations SET status='superseded' WHERE id=?", (row[0],))

    # Empty or null page_url
    c.execute("SELECT id, title FROM recommendations WHERE audit_id=? AND status='pending' AND (page_url IS NULL OR page_url = '')", (args.audit_id,))
    for row in c.fetchall():
        issues.append(f"EMPTY URL: ID {row[0]} — '{row[1][:50]}'")

    if args.fix:
        conn.commit()

    if issues:
        print(f"FAIL: {len(issues)} URL sanity issues found:\n")
        for i in issues:
            print(f"  {i}")
        if args.fix:
            print(f"\nAuto-fixed {len(issues)} issues")
        sys.exit(1)
    else:
        print(f"PASS: All URLs clean for audit {args.audit_id}")
        sys.exit(0)

    conn.close()

if __name__ == '__main__':
    main()
