#!/usr/bin/env python3
"""
Link Suggestions Coverage Hook — Fail delivery if low-PR service pages
don't have specific link-from suggestions.

Background (2026-04-06): [REDACTED_NAME] audit 37 had ZERO pages with
internal_link_depth.link_from_suggestions populated. Root cause: the priority
logic in internal_link_depth_checker.py only flagged pages with
'has_keyword_target' as HIGH/MEDIUM, but only 7 pages in the audit had
keyword data. Service pages with very low PageRank were ignored, so no link
suggestions ever fired.

This hook verifies that any service page with low PageRank has at least one
specific 'link-from' suggestion in the DB. If not, delivery is blocked because
the doc will have no actionable internal-link recs.

Usage:
  python hooks/link-suggestions-coverage.py --audit-id 37
"""
import sqlite3
import sys
import argparse
import re

sys.stdout.reconfigure(encoding='utf-8')

LOW_PR_THRESHOLD = 0.001


def normalize_url(url):
    value = (url or '').strip().lower()
    value = re.sub(r'^http://', 'https://', value)
    value = value.replace('://www.', '://')
    return value.rstrip('/')


def compute_low_pr_threshold(rows):
    values = sorted(float((r[1] or 0)) for r in rows if float((r[1] or 0)) > 0)
    if not values:
        return LOW_PR_THRESHOLD
    median_pr = values[len(values) // 2]
    return max(median_pr * 1.2, LOW_PR_THRESHOLD)


def check(audit_id, db_path='data/rankings.db'):
    conn = sqlite3.connect(db_path)
    
    # Match the generator's support-needed logic: low relative PR, or very weak inbound coverage.
    all_rows = conn.execute("""
        SELECT p.url,
               COALESCE(p.pagerank, p.pagerank_score, 0) AS pagerank,
               COALESCE(i.internal_links_in, 0) AS internal_links_in,
               COALESCE(i.is_orphan, 0) AS is_orphan
        FROM pagerank_scores p
        JOIN page_classifications pc ON pc.audit_id=p.audit_id AND pc.url=p.url
        LEFT JOIN internal_link_depth i ON i.audit_id=p.audit_id AND i.url=p.url
        WHERE p.audit_id=?
          AND pc.page_type IN ('service','service_page','service_location','geo_service_page','homepage')
    """, (audit_id,)).fetchall()
    threshold = compute_low_pr_threshold(all_rows)

    rows = conn.execute("""
        SELECT p.url,
               COALESCE(p.pagerank, p.pagerank_score, 0) AS pagerank
        FROM pagerank_scores p
        JOIN page_classifications pc ON pc.audit_id=p.audit_id AND pc.url=p.url
        LEFT JOIN internal_link_depth i ON i.audit_id=p.audit_id AND i.url=p.url
        WHERE p.audit_id=?
          AND pc.page_type IN ('service','service_page','service_location','geo_service_page')
          AND (
                COALESCE(i.is_orphan, 0) = 1
             OR COALESCE(i.internal_links_in, 0) <= 1
             OR COALESCE(p.pagerank, p.pagerank_score, 0) < ?
          )
    """, (audit_id, threshold)).fetchall()
    
    low_pr_pages = {normalize_url(r[0]): (r[0], r[1]) for r in rows}
    
    if not low_pr_pages:
        print(f"Link Suggestions Coverage Hook \u2014 Audit #{audit_id}")
        print(f"  [OK] PASS \u2014 No service pages currently require PageRank-support link suggestions")
        conn.close()
        return True
    
    # Of those, how many have link_from_suggestions populated?
    rows = conn.execute(f"""
        SELECT url, link_from_suggestions
        FROM internal_link_depth
        WHERE audit_id=?
    """, (audit_id,)).fetchall()
    
    with_sug = {
        normalize_url(r[0]) for r in rows
        if normalize_url(r[0]) in low_pr_pages and r[1] and r[1] != '[]' and r[1].strip()
    }
    missing = set(low_pr_pages.keys()) - with_sug
    
    print(f"Link Suggestions Coverage Hook \u2014 Audit #{audit_id}")
    print("=" * 60)
    print(f"  Service pages needing support (PR < {threshold:.6f} or low-link/orphan): {len(low_pr_pages)}")
    print(f"  With link_from_suggestions: {len(with_sug)}")
    print(f"  Missing suggestions: {len(missing)}")
    
    if missing:
        # Allow up to 10% to be missing (some pages may legitimately have no candidates)
        coverage = len(with_sug) / len(low_pr_pages)
        if coverage < 0.90:
            print(f"\n  [FAIL] Only {coverage:.0%} coverage. Need >= 90%.")
            print(f"\n  Sample missing pages (low PR + no link suggestions):")
            for u in sorted(missing)[:8]:
                raw_url, pr = low_pr_pages[u]
                print(f"    - {raw_url} (PR {pr:.6f})")
            print(f"\n  FIX: Rerun `python tools/internal_link_depth_checker.py --audit-id {audit_id}`")
            print(f"  The priority logic now flags low-PR service pages so suggestions get generated.")
            conn.close()
            return False
        else:
            print(f"\n  [WARN] {coverage:.0%} coverage \u2014 acceptable but not perfect")
    
    print(f"\n  [OK] PASS")
    conn.close()
    return True


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--db', default='data/rankings.db')
    args = parser.parse_args()
    sys.exit(0 if check(args.audit_id, args.db) else 1)
