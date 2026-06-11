#!/usr/bin/env python3
"""Pre-generation gate — blocks doc generation if rules aren't followed.

Run BEFORE generate_implementation_guide.py. Exit 0 = pass, Exit 1 = fail.

Usage:
    python hooks/pre-generate.py --audit-id 37 --domain [REDACTED_NAME]law.com
    python hooks/pre-generate.py --audit-id 37 --domain [REDACTED_NAME]law.com --all --sheet-output path/to/sheet.xlsx
"""

import argparse
import sqlite3
import sys
import os

DB_PATH = os.path.join(os.path.dirname(__file__), '..', 'data', 'rankings.db')


def check_audit_exists(cur, audit_id, domain):
    cur.execute("SELECT domain FROM audits WHERE id = ?", (audit_id,))
    row = cur.fetchone()
    if not row:
        print(f"❌ FAIL: Audit {audit_id} does not exist in DB.")
        return False
    db_domain = row[0] or ''
    if domain.replace('www.', '') not in db_domain.replace('www.', ''):
        print(f"❌ FAIL: Audit {audit_id} domain is '{db_domain}', expected '{domain}'.")
        return False
    print(f"✅ Audit {audit_id} exists, domain matches '{domain}'.")
    return True


def check_pipeline_completeness(cur, audit_id):
    cur.execute("SELECT COUNT(DISTINCT tool_name) FROM tool_runs WHERE audit_id = ?", (audit_id,))
    row = cur.fetchone()
    tool_count = row[0] if row else 0
    if tool_count < 30:
        print(f"❌ FAIL: Only {tool_count}/30+ tools have data. Run pipeline-completeness.py first.")
        return False
    print(f"✅ Pipeline: {tool_count} tools with data.")
    return True


def check_no_foreign_urls(cur, audit_id, domain):
    clean_domain = domain.replace('www.', '')
    cur.execute("""
        SELECT DISTINCT page_url FROM recommendations 
        WHERE audit_id = ? AND page_url NOT LIKE ? AND page_url NOT LIKE ?
        LIMIT 10
    """, (audit_id, f'%{clean_domain}%', f'%{clean_domain.replace(".", "")}%'))
    foreign = cur.fetchall()
    if foreign:
        print(f"❌ FAIL: Found {len(foreign)} foreign URLs in recommendations:")
        for f_url in foreign[:5]:
            print(f"   - {f_url[0]}")
        return False
    print(f"✅ No foreign URLs found in recommendations.")
    return True


def check_three_tier(use_all, sheet_output):
    if use_all and not sheet_output:
        print("❌ FAIL: --all requires --sheet-output. Non-service pages MUST go to a Google Sheet.")
        print("   Phase 1 doc = service pages only. Everything else = backlog sheet.")
        print("   Use: --all --sheet-output path/to/backlog.xlsx")
        return False
    if use_all and sheet_output:
        print(f"✅ Three-tier: Full generation with sheet output to '{sheet_output}'.")
    else:
        print("✅ Three-tier: Service pages only (default). Correct for Phase 1 doc.")
    return True


def main():
    parser = argparse.ArgumentParser(description='Pre-generation gate')
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--domain', required=True)
    parser.add_argument('--all', action='store_true', default=False,
                        help='Generating for ALL pages (requires --sheet-output)')
    parser.add_argument('--sheet-output', help='Path for backlog sheet (required with --all)')
    args = parser.parse_args()

    print("=" * 60)
    print("PRE-GENERATION GATE")
    print("=" * 60)

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    checks = [
        check_audit_exists(cur, args.audit_id, args.domain),
        check_pipeline_completeness(cur, args.audit_id),
        check_no_foreign_urls(cur, args.audit_id, args.domain),
        check_three_tier(args.all, args.sheet_output),
    ]

    conn.close()

    print("=" * 60)
    passed = all(checks)
    if passed:
        print("✅ ALL CHECKS PASSED — safe to generate.")
        sys.exit(0)
    else:
        failed = sum(1 for c in checks if not c)
        print(f"❌ {failed} CHECK(S) FAILED — fix before generating.")
        sys.exit(1)


if __name__ == '__main__':
    main()
