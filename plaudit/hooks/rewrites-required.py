#!/usr/bin/env python3
"""
Rewrites Required Hook \u2014 BLOCKS doc generation if the audit is missing
required content rewrites in the DB.

Rule (April 6, 2026): Before ANY implementation doc ships, every priority
(service) page must have rewrites for ALL of these element types:
  - title
  - meta_description
  - h1
  - h2 (at least one)
  - body (opening paragraph or full rewrite)

ABCD scores, linguistic context, semantic triples, and link suggestions are
covered by other hooks. This hook specifically enforces that the LLM-generated
rewrites exist before delivery.

Usage:
    python hooks/rewrites-required.py --audit-id 37
    python hooks/rewrites-required.py --audit-id 37 --url-filter "/practice-areas/"
"""
import sys
import sqlite3
import argparse

sys.stdout.reconfigure(encoding='utf-8')


def normalize_url(url):
    u = (url or '').strip()
    u = u.replace('https://www.', 'https://').replace('http://www.', 'http://')
    return u.rstrip('/')

REQUIRED_ELEMENTS = ['title', 'meta_description', 'h1', 'h2', 'body']
ACTION_FAMILY_MAP = {
    'title_rewrite': 'title',
    'meta_rewrite': 'meta_description',
    'h1_rewrite': 'h1',
    'h2_rewrite': 'h2',
    'opening_paragraph_rewrite': 'body',
    'body_rewrite': 'body',
    'section_rewrite': 'body',
}
MIN_COVERAGE = 0.90  # 90% of priority pages must have all required rewrites


def check(audit_id, url_filter=None, db_path='data/rankings.db'):
    conn = sqlite3.connect(db_path)
    
    print(f"Rewrites Required Hook \u2014 Audit #{audit_id}")
    print("=" * 60)
    
    # Get priority pages (service + service_location + geo_service + homepage)
    q = """
        SELECT DISTINCT pc.url
        FROM page_classifications pc
        WHERE pc.audit_id=?
          AND pc.page_type IN ('service','service_page','service_location','geo_service_page','home','homepage')
    """
    params = [audit_id]
    if url_filter:
        q += " AND pc.url LIKE ?"
        params.append(f'%{url_filter}%')
    
    priority_pages = {normalize_url(r[0]) for r in conn.execute(q, params).fetchall()}
    if not priority_pages:
        print(f"  [WARN] No priority pages found for audit {audit_id}")
        conn.close()
        return True
    
    print(f"  Priority pages: {len(priority_pages)}")
    print(f"  Required elements: {', '.join(REQUIRED_ELEMENTS)}")
    
    coverage = {}  # url -> set of element_types present

    # Legacy path: content_rewrites
    rewrite_rows = conn.execute(
        "SELECT page_url, element_type FROM content_rewrites WHERE audit_id=?",
        (audit_id,)
    ).fetchall()
    for page_url, element_type in rewrite_rows:
        normalized_page_url = normalize_url(page_url)
        if normalized_page_url in priority_pages:
            coverage.setdefault(normalized_page_url, set()).add((element_type or '').lower())

    # New framework path: implementation_actions action families
    action_rows = conn.execute(
        """
        SELECT page_url, action_family
        FROM implementation_actions
        WHERE audit_id=?
          AND action_family IN ('title_rewrite','meta_rewrite','h1_rewrite','h2_rewrite','opening_paragraph_rewrite','body_rewrite','section_rewrite')
        """,
        (audit_id,)
    ).fetchall()
    for page_url, action_family in action_rows:
        mapped = ACTION_FAMILY_MAP.get((action_family or '').lower())
        normalized_page_url = normalize_url(page_url)
        if normalized_page_url in priority_pages and mapped:
            coverage.setdefault(normalized_page_url, set()).add(mapped)
    
    # Check each priority page has all required elements
    fully_covered = []
    partial = []
    missing = []
    for url in priority_pages:
        have = coverage.get(url, set())
        need = set(REQUIRED_ELEMENTS)
        missing_elements = need - have
        if not missing_elements:
            fully_covered.append(url)
        elif have:
            partial.append((url, sorted(missing_elements)))
        else:
            missing.append(url)
    
    total = len(priority_pages)
    fully = len(fully_covered)
    pct = fully / total if total else 0
    
    print(f"\n  Fully covered (all 5 elements): {fully}/{total} ({pct:.0%})")
    print(f"  Partially covered: {len(partial)}")
    print(f"  No rewrites at all: {len(missing)}")
    
    if pct >= MIN_COVERAGE:
        print(f"\n  [OK] PASS \u2014 \u2265{MIN_COVERAGE:.0%} priority pages have all required rewrites")
        conn.close()
        return True
    
    print(f"\n  [FAIL] Only {pct:.0%} coverage. Required: {MIN_COVERAGE:.0%}")
    
    if missing[:5]:
        print(f"\n  Sample pages with ZERO rewrites:")
        for u in sorted(missing)[:5]:
            print(f"    - {u}")
    
    if partial[:5]:
        print(f"\n  Sample pages with partial rewrites:")
        for u, miss in sorted(partial)[:5]:
            print(f"    - {u}")
            print(f"        missing: {', '.join(miss)}")
    
    print(f"\n  FIX: Run `python tools/content_rewriter.py --audit-id {audit_id} --crawl <path> --brand '<name>' --fresh`")
    print(f"  The content_rewriter.py tool generates all 5 element types per page via LLM.")
    conn.close()
    return False


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--url-filter', default=None)
    parser.add_argument('--db', default='data/rankings.db')
    args = parser.parse_args()
    sys.exit(0 if check(args.audit_id, args.url_filter, args.db) else 1)
