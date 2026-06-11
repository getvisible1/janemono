#!/usr/bin/env python3
"""
ABCD Coverage Hook — Fail delivery if ABCD scoring missed too many pages.

Background (2026-04-06): [REDACTED_NAME] audit 37 had 302 ABCD rows but the homepage
wasn't one of them, and 50/179 service pages were missing entirely. Root cause:
operator ran abcd_scorer.py with --top-n and never went back to fill the rest.
This hook prevents that from shipping.

Usage:
  python hooks/abcd-coverage.py --audit-id 37
"""
import sqlite3
import sys
import argparse

sys.stdout.reconfigure(encoding='utf-8')


def check(audit_id, db_path='data/rankings.db', min_coverage=0.90):
    conn = sqlite3.connect(db_path)
    
    service_pages = set(r[0] for r in conn.execute("""
        SELECT DISTINCT url FROM page_classifications 
        WHERE audit_id=? 
        AND page_type IN ('service','service_page','service_location','geo_service_page','homepage')
    """, (audit_id,)).fetchall())
    
    if not service_pages:
        service_pages = set(r[0] for r in conn.execute(
            "SELECT DISTINCT url FROM crawl_pages WHERE audit_id=? AND status_code=200",
            (audit_id,)
        ).fetchall())
    
    pages_with_abcd = set(r[0] for r in conn.execute(
        "SELECT DISTINCT url FROM abcd_scores WHERE audit_id=?",
        (audit_id,)
    ).fetchall())
    
    total = len(service_pages)
    covered = len(service_pages & pages_with_abcd)
    missing = service_pages - pages_with_abcd
    coverage = covered / total if total else 0
    
    print(f"ABCD Coverage Hook — Audit #{audit_id}")
    print("=" * 60)
    print(f"  Service pages: {total}")
    print(f"  With ABCD scores: {covered}")
    print(f"  Missing: {len(missing)}")
    print(f"  Coverage: {coverage:.1%}")
    print(f"  Required: {min_coverage:.0%}")
    
    # Special check: homepage MUST have ABCD
    home_urls = {u for u in service_pages if u.rstrip('/').count('/') <= 2}
    home_missing = home_urls - pages_with_abcd
    if home_missing:
        print(f"\n  [FAIL] Homepage is missing ABCD scores:")
        for u in sorted(home_missing):
            print(f"    - {u}")
        print(f"\n  FIX: Rerun `python tools/abcd_scorer.py` for the homepage URL.")
        conn.close()
        return False
    
    if coverage < min_coverage:
        print(f"\n  [FAIL] ABCD coverage is {coverage:.1%}, below the {min_coverage:.0%} floor.")
        print(f"\n  Sample missing pages:")
        for u in sorted(missing)[:10]:
            print(f"    - {u}")
        if len(missing) > 10:
            print(f"    ... and {len(missing)-10} more")
        print(f"\n  FIX: Rerun `python tools/abcd_scorer.py` without --top-n,")
        print(f"  or pass the missing URLs explicitly.")
        conn.close()
        return False
    
    print(f"\n  [OK] PASS — ABCD coverage is {coverage:.1%}, homepage included")
    conn.close()
    return True


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--db', default='data/rankings.db')
    parser.add_argument('--min-coverage', type=float, default=0.90)
    args = parser.parse_args()
    sys.exit(0 if check(args.audit_id, args.db, args.min_coverage) else 1)
