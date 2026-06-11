#!/usr/bin/env python3
"""
PageSpeed Dedup Check — catches duplicate PageSpeed recs per page.
Root cause: URL normalization (trailing slash) creating dupes.
Run: python hooks/pagespeed-dedup-check.py --audit-id 37 [--db data/rankings.db] [--fix]
"""
import sqlite3, sys, argparse
sys.stdout.reconfigure(encoding='utf-8')

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--db', default='data/rankings.db')
    parser.add_argument('--fix', action='store_true')
    args = parser.parse_args()

    conn = sqlite3.connect(args.db)
    c = conn.cursor()
    
    # Check for dupes by normalized URL
    # Normalize: strip trailing slash, lowercase, always add / back
    c.execute("""
        SELECT REPLACE(RTRIM(LOWER(page_url), '/'), 'http://', 'https://') || '/' as norm_url, 
               GROUP_CONCAT(id) as ids, COUNT(*) as cnt
        FROM recommendations WHERE audit_id=? AND status='pending' AND source_tool='pagespeed_analysis'
        GROUP BY norm_url HAVING cnt > 1
    """, (args.audit_id,))
    
    dupes = c.fetchall()
    if not dupes:
        print(f"PASS: No duplicate PageSpeed recs for audit {args.audit_id}")
        sys.exit(0)
    
    total = 0
    for norm_url, ids_str, cnt in dupes:
        ids = sorted([int(i) for i in ids_str.split(',')])
        print(f"  {cnt}x: {norm_url[:60]} — keeping {ids[0]}, dupes: {ids[1:]}")
        if args.fix:
            for rid in ids[1:]:
                c.execute("UPDATE recommendations SET status='superseded' WHERE id=?", (rid,))
        total += cnt - 1
    
    if args.fix:
        conn.commit()
        print(f"\nAuto-fixed: superseded {total} duplicates")
    
    print(f"\nFAIL: {total} duplicate PageSpeed recs found")
    conn.close()
    sys.exit(1)

if __name__ == '__main__':
    main()
