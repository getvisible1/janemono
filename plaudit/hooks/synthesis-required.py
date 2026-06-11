"""
Hook: synthesis-required.py
Verifies audit synthesis pass has run before delivery.
FAIL if audit_synthesis table has 0 rows for the audit_id.
"""
import sys
import sqlite3
import argparse

sys.stdout.reconfigure(encoding='utf-8')

def main():
    parser = argparse.ArgumentParser(description='Synthesis Required Check')
    parser.add_argument('file', help='Implementation guide markdown file (unused)')
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--db', default='data/rankings.db')
    args = parser.parse_args()

    conn = sqlite3.connect(args.db)

    try:
        count = conn.execute(
            "SELECT COUNT(*) FROM audit_synthesis WHERE audit_id=?", 
            (args.audit_id,)
        ).fetchone()[0]
        
        if count == 0:
            print("FAIL: Synthesis pass has not run. Run tools/audit_synthesis.py first.")
            sys.exit(1)
        else:
            print(f"PASS: Synthesis pass completed ({count} synthesis entries)")
            sys.exit(0)
            
    except Exception as e:
        print(f"FAIL: Cannot check audit_synthesis table: {e}")
        sys.exit(1)
    finally:
        conn.close()

if __name__ == '__main__':
    main()