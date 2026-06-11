#!/usr/bin/env python3
"""
ABCD Completeness Check — ensures ABCD recs have actual scores, not empty CURRENT SCORES.
Root cause: Pipeline generator used wrong column names, left scores empty.
Run: python hooks/abcd-completeness-check.py --audit-id 37 [--db data/rankings.db]
"""
import sqlite3, sys, argparse
sys.stdout.reconfigure(encoding='utf-8')

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--db', default='data/rankings.db')
    args = parser.parse_args()

    conn = sqlite3.connect(args.db)
    c = conn.cursor()
    
    # Check for ABCD recs with empty scores section
    c.execute("""
        SELECT id, page_url, details FROM recommendations 
        WHERE audit_id=? AND status='pending' AND source_tool='abcd_scoring'
    """, (args.audit_id,))
    
    empty = 0
    for rid, url, details in c.fetchall():
        if 'CURRENT SCORES:' in details:
            idx = details.index('CURRENT SCORES:')
            after = details[idx+15:idx+20].strip()
            # If immediately followed by HOW: or newline+HOW, scores are empty
            if after.startswith('HOW') or after == '' or after.startswith('\n'):
                empty += 1
                if empty <= 3:
                    print(f"  ID {rid}: Empty scores — {url[:50]}")
    
    if empty:
        print(f"\nFAIL: {empty} ABCD recs have empty CURRENT SCORES section")
        sys.exit(1)
    else:
        print(f"PASS: All {c.rowcount} ABCD recs have populated scores")
        sys.exit(0)

    conn.close()

if __name__ == '__main__':
    main()
