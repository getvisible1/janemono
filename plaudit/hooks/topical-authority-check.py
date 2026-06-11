#!/usr/bin/env python3
"""
Topical Authority Assignment Check
====================================
Ensures topical authority recs are assigned to pillar pages, not homepage.

Run: python hooks/topical-authority-check.py --audit-id 37 [--db data/rankings.db]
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

    # Find topical authority recs assigned to homepage
    c.execute("""
        SELECT id, title, page_url, details FROM recommendations 
        WHERE audit_id=? AND status='pending' AND source_tool='topical_authority_analysis'
        AND (page_url = '/' OR page_url LIKE '%://%/' OR LENGTH(page_url) - LENGTH(REPLACE(page_url, '/', '')) <= 3)
    """, (args.audit_id,))
    
    issues = []
    for rec_id, title, page_url, details in c.fetchall():
        # Try to extract a practice area URL from details
        pa_match = re.search(r'https?://[^\s"]+/practice-areas/[^\s"]+', details or '')
        if pa_match:
            suggested = pa_match.group(0)
        else:
            suggested = 'SITE-WIDE'
        
        issues.append(f"ID {rec_id}: '{title[:50]}' assigned to '{page_url}', should be '{suggested[:60]}'")
        
        if args.fix:
            c.execute("UPDATE recommendations SET page_url=? WHERE id=?", (suggested, rec_id))
    
    if args.fix:
        conn.commit()

    if issues:
        print(f"FAIL: {len(issues)} topical authority recs mis-assigned:\n")
        for i in issues:
            print(f"  {i}")
        if args.fix:
            print(f"\nAuto-fixed {len(issues)} recs")
        sys.exit(1)
    else:
        print(f"PASS: All topical authority recs properly assigned")
        sys.exit(0)

    conn.close()

if __name__ == '__main__':
    main()
