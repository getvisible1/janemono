"""
Pre-audit access check hook.
Verifies that access requirements were confirmed before the audit ran.
Checks for a Phase 0 access confirmation record in the DB.

Usage:
    python hooks/access-check.py --audit-id N

FAIL if no access check record exists for this audit.
"""
import sys
import sqlite3
import argparse

sys.stdout.reconfigure(encoding='utf-8')

def main():
    parser = argparse.ArgumentParser(description='Pre-audit access check verification')
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--db', default='data/rankings.db')
    args = parser.parse_args()

    conn = sqlite3.connect(args.db)

    # Check if access_checks table exists
    tables = [t[0] for t in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
    if 'access_checks' not in tables:
        # Create it
        conn.execute("""
            CREATE TABLE IF NOT EXISTS access_checks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                audit_id INTEGER NOT NULL,
                service TEXT NOT NULL,
                has_access INTEGER NOT NULL DEFAULT 0,
                notes TEXT,
                confirmed_by TEXT,
                confirmed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(audit_id, service)
            )
        """)
        conn.commit()

    # Required services to check
    required = ['gsc_url_inspection', 'ga4', 'wordpress']

    checks = conn.execute(
        "SELECT service, has_access, notes FROM access_checks WHERE audit_id=?",
        (args.audit_id,)
    ).fetchall()

    checked = {r[0]: (r[1], r[2]) for r in checks}
    missing = [s for s in required if s not in checked]

    if missing:
        print(f"FAIL: Access check not completed for audit {args.audit_id}")
        print(f"Missing access confirmation for: {', '.join(missing)}")
        print(f"\nBefore running an audit, confirm access with [REDACTED_NAME] for:")
        for s in missing:
            print(f"  - {s}")
        print(f"\nLog access with:")
        print(f"  INSERT INTO access_checks (audit_id, service, has_access, notes, confirmed_by)")
        print(f"  VALUES ({args.audit_id}, 'service_name', 1_or_0, 'notes', '[REDACTED_NAME]');")
        sys.exit(1)
    else:
        no_access = [s for s, (has, notes) in checked.items() if not has]
        if no_access:
            print(f"PASS (with documented gaps): {', '.join(no_access)} confirmed NO ACCESS")
            for s in no_access:
                print(f"  {s}: {checked[s][1]}")
        else:
            print(f"PASS: All access confirmed for audit {args.audit_id}")
        sys.exit(0)


if __name__ == '__main__':
    main()
