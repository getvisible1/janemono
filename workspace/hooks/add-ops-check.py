"""
Hook: add-ops-check.py
Scan DB for recs with empty find_text that are status='blocked'.
These are likely false blocks on ADD operations.
FAIL if any found.
"""
import sys
import sqlite3
import argparse

sys.stdout.reconfigure(encoding='utf-8')

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--db', default='data/rankings.db')
    args = parser.parse_args()
    
    conn = sqlite3.connect(args.db)
    c = conn.cursor()
    
    # Find blocked recs with empty/sentinel find_text
    c.execute("""
        SELECT id, category, find_text, page_url 
        FROM recommendations 
        WHERE audit_id=? AND status='blocked'
    """, (args.audit_id,))
    
    blocked = c.fetchall()
    
    # Also check for recs where find_text is a sentinel value but still blocked
    add_sentinels = {'[]', 'none', '(missing)', '(missing - no h1 tag)', ''}
    
    false_blocks = []
    for rec_id, category, find_text, page_url in blocked:
        ft = (find_text or '').strip().lower()
        if not ft or ft in add_sentinels:
            false_blocks.append(f"Rec #{rec_id} [{category}] on {page_url}: blocked with find_text='{find_text}'")
    
    conn.close()
    
    if false_blocks:
        print(f"FAIL: {len(false_blocks)} false blocks on ADD operations")
        for f in false_blocks[:20]:
            print(f"  • {f}")
        if len(false_blocks) > 20:
            print(f"  ... and {len(false_blocks)-20} more")
        sys.exit(1)
    else:
        print(f"PASS: No false blocks on ADD operations (total blocked: {len(blocked)})")
        sys.exit(0)

if __name__ == '__main__':
    main()
