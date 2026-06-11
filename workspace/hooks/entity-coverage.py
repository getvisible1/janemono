#!/usr/bin/env python3
"""
Entity Coverage Hook — Fail the delivery gate if entity analysis didn't run
on enough service pages.

Background (2026-04-06): [REDACTED_NAME] audit 37 shipped with only 1/179 service
pages having entity data. The doc generator dutifully wrote "Entity data:
NOT RUN for this page" on 178 sections, but the pipeline treated it as
"tool ran successfully." No hook caught it. [REDACTED_NAME] found it by hand.

This hook enforces coverage thresholds:
  - Hard floor: at least 90% of service pages must have page_entities data
  - Warn: 90-95% coverage
  - Pass: 95%+ coverage

Usage:
  python hooks/entity-coverage.py --audit-id 37
  python hooks/entity-coverage.py --audit-id 37 --min-coverage 0.90

Exit 0 = pass. Exit 1 = fail.
"""
import sqlite3
import sys
import argparse
from urllib.parse import urlparse

sys.stdout.reconfigure(encoding='utf-8')


def norm(url):
    parsed = urlparse((url or '').strip())
    host = (parsed.netloc or '').lower()
    if host.startswith('www.'):
        host = host[4:]
    path = (parsed.path or '').rstrip('/')
    if not host and not path:
        return (url or '').strip().rstrip('/')
    return f"{host}{path}"


def check(audit_id, db_path='data/rankings.db', min_coverage=0.90):
    conn = sqlite3.connect(db_path)
    
    # Count service pages (the ones that matter for the audit doc)
    service_pages = set(norm(r[0]) for r in conn.execute("""
        SELECT DISTINCT url FROM page_classifications 
        WHERE audit_id=? 
        AND page_type IN ('service','service_page','service_location','geo_service_page','homepage')
    """, (audit_id,)).fetchall())
    
    if not service_pages:
        # No page classifier data yet — fall back to all crawled pages
        service_pages = set(norm(r[0]) for r in conn.execute(
            "SELECT DISTINCT url FROM crawl_pages WHERE audit_id=? AND status_code=200",
            (audit_id,)
        ).fetchall())
    
    pages_with_entities = set(norm(r[0]) for r in conn.execute(
        "SELECT DISTINCT page_url FROM page_entities WHERE audit_id=?",
        (audit_id,)
    ).fetchall())
    
    total = len(service_pages)
    covered = len(service_pages & pages_with_entities)
    missing = service_pages - pages_with_entities
    coverage = covered / total if total else 0
    
    print(f"Entity Coverage Hook — Audit #{audit_id}")
    print("=" * 60)
    print(f"  Service pages: {total}")
    print(f"  With entity data: {covered}")
    print(f"  Missing: {total - covered}")
    print(f"  Coverage: {coverage:.1%}")
    print(f"  Required: {min_coverage:.0%}")
    
    if coverage < min_coverage:
        print(f"\n  [FAIL] Entity coverage is only {coverage:.1%}, below the {min_coverage:.0%} floor.")
        print(f"  {len(missing)} pages are missing entity data.")
        print(f"\n  Sample missing pages:")
        for u in sorted(missing)[:10]:
            print(f"    - {u}")
        if len(missing) > 10:
            print(f"    ... and {len(missing)-10} more")
        print(f"\n  FIX: Rerun `python tools/entity_analyzer.py scan` on the missing URLs")
        print(f"  using the cached domain graph. Do NOT deliver the doc until coverage is green.")
        conn.close()
        return False
    elif coverage < 0.95:
        print(f"\n  [WARN] Coverage is {coverage:.1%}. Consider filling gaps before delivery.")
        print(f"  Missing pages will show 'Entity data: NOT RUN' in the doc.")
        conn.close()
        return True  # Still pass, just warn
    else:
        print(f"\n  [OK] PASS — Entity coverage is {coverage:.1%}")
        conn.close()
        return True


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Entity Coverage Hook')
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--db', default='data/rankings.db')
    parser.add_argument('--min-coverage', type=float, default=0.90,
                        help='Minimum coverage ratio (default 0.90)')
    args = parser.parse_args()
    
    passed = check(args.audit_id, args.db, args.min_coverage)
    sys.exit(0 if passed else 1)
