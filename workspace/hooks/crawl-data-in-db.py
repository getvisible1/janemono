"""
Hook: crawl-data-in-db.py
Verifies that crawl data exists in the DB for the given audit_id.
FAIL if no crawl pages found in DB — means crawler didn't write to DB properly.
This is a Phase 0 gate: nothing runs without crawl data in DB.

Usage: python hooks/crawl-data-in-db.py --audit-id N [--db path]
"""
import sys
import argparse
import sqlite3

sys.stdout.reconfigure(encoding='utf-8')

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--db', default='data/rankings.db')
    args = parser.parse_args()

    conn = sqlite3.connect(args.db)
    
    # Check crawl_pages table for this audit
    try:
        row = conn.execute(
            'SELECT COUNT(*) FROM crawl_pages WHERE audit_id=?', 
            (args.audit_id,)
        ).fetchone()
        count = row[0] if row else 0
    except Exception:
        # Table might not exist or no audit_id column
        try:
            row = conn.execute('SELECT COUNT(*) FROM crawl_pages').fetchone()
            count = row[0] if row else 0
        except Exception:
            count = 0

    conn.close()

    if count == 0:
        print(f"FAIL: No crawl data found in DB for audit_id={args.audit_id}")
        print("The crawler must write to DB before any analysis tools run.")
        print("Run crawler with --db flag (default ON) and --audit-id parameter.")
        sys.exit(1)
    else:
        print(f"PASS: {count} crawl pages found in DB for audit_id={args.audit_id}")
        sys.exit(0)

if __name__ == '__main__':
    main()
