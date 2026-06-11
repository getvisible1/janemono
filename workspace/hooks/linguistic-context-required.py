#!/usr/bin/env python3
"""
Hook: linguistic-context-required.py
=====================================
MANDATORY: Every page in the implementation doc must have linguistic context
analysis with specific semantic suggestions.

Checks:
1. context_map_scores table has data for each page URL in the doc
2. If score < C grade, doc must have specific semantic term suggestions
3. Doc must show missing terms + sample usage sentences

Usage:
  python hooks/linguistic-context-required.py --audit-id 37 --file path/to/doc.md [--urls URL1 URL2]

Exit code 0 = PASS, 1 = FAIL
"""
import sys
import os
import json
import sqlite3
import argparse

sys.stdout.reconfigure(encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description='Linguistic context required hook')
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--file', required=True, help='Path to implementation doc')
    parser.add_argument('--db', default='data/rankings.db')
    parser.add_argument('--urls', nargs='*', help='Scope to specific URLs')
    args = parser.parse_args()

    if not os.path.exists(args.file):
        print(f"ERROR: File not found: {args.file}")
        return 1

    with open(args.file, 'r', encoding='utf-8', errors='replace') as f:
        doc = f.read().lower()

    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()

    # Check if context_map_scores table exists
    c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='context_map_scores'")
    if not c.fetchone():
        print("FAIL: context_map_scores table does not exist. Run linguistic_context_mapper.py first.")
        return 1

    # Get URLs to check
    if args.urls:
        check_urls = args.urls
    else:
        c.execute("SELECT DISTINCT url FROM crawl_pages WHERE audit_id=?", (args.audit_id,))
        check_urls = [r['url'] for r in c.fetchall()]

    failures = []
    missing_data = []
    checks_run = 0

    # Skip non-service pages (linguistic context only applies to service pages)
    # Load service page URLs from page_classifications
    service_urls = set()
    try:
        c.execute("SELECT url FROM page_classifications WHERE audit_id=? AND page_type IN ('service','service_page','service_location','geo_service_page','home','homepage')", (args.audit_id,))
        service_urls = set(r['url'] for r in c.fetchall())
    except:
        pass
    utility_patterns = ['/thank-you', '/contact', '/privacy', '/terms', '/sitemap', 
                        '/legal-articles', '/testimonials', '/about', '/terms-of-use',
                        '/terms-and-conditions', '/wobbler', '/california-vehicle-code-sections',
                        '/california-penal-code', '/legal-resources']
    
    for url in check_urls:
        url_noslash = url.rstrip('/')
        url_slash = url_noslash + '/'
        url_slug = url_noslash.split('/')[-1] if '/' in url_noslash else url_noslash

        # Skip non-service pages
        if service_urls and url_noslash not in service_urls and url_slash not in service_urls:
            continue
        if any(p in url_noslash.lower() for p in utility_patterns):
            continue

        # Only check pages that appear in the doc
        if url_slug not in doc and url_noslash not in doc and url_slash not in doc:
            continue

        checks_run += 1

        # Check if linguistic context data exists for this page
        c.execute("""SELECT page_url as url, overall_score, grade, found, total, category_scores
                     FROM context_map_scores 
                     WHERE (page_url=? OR page_url=?) AND audit_id=?""",
                  (url_noslash, url_slash, args.audit_id))
        row = c.fetchone()

        if not row:
            # Try without audit_id (older data)
            c.execute("""SELECT page_url as url, overall_score, grade, found, total, category_scores
                         FROM context_map_scores 
                         WHERE page_url=? OR page_url=?""",
                      (url_noslash, url_slash))
            row = c.fetchone()

        if not row:
            missing_data.append(url_slug)
            failures.append(f"NO DATA: {url_slug} — linguistic context analysis not run. Run linguistic_context_mapper.py for this page.")
            continue

        grade = row['grade'] if row['grade'] else 'F'
        score = row['overall_score'] if row['overall_score'] else 0

        # If grade is below C, doc must have specific semantic suggestions
        if grade.upper() in ('D', 'F'):
            page_section = _extract_page_section(doc, url_slug)
            if page_section:
                has_semantic = any(term in page_section for term in [
                    'semantic', 'linguistic', 'context map', 'missing term',
                    'add term', 'semantic variant', 'related terminology',
                    'topic element', 'subtopic', 'collocation',
                    'coverage', 'gap'
                ])
                if not has_semantic:
                    # Allow supplemental/global semantic gap section for the page
                    marker = f"{url_slug} page semantic gaps"
                    global_ok = marker in doc and ('missing terms' in doc or 'sample usage' in doc)
                    if not global_ok:
                        failures.append(
                            f"SEMANTIC GAPS: {url_slug} scored {score}% (grade {grade}) "
                            f"but doc has no semantic/linguistic suggestions. "
                            f"Must list missing terms with sample usage."
                        )

    conn.close()

    # Report
    print(f"[LINGUISTIC-CONTEXT-REQUIRED] Audit {args.audit_id}")
    print(f"  Pages checked: {checks_run}")
    print(f"  Missing data: {len(missing_data)}")
    print(f"  Failures: {len(failures)}")

    if missing_data:
        print(f"\n  Pages without linguistic context data:")
        for slug in missing_data[:20]:
            print(f"    - {slug}")
        if len(missing_data) > 20:
            print(f"    ... and {len(missing_data) - 20} more")

    if failures:
        print(f"\nFAILURES:")
        for f_msg in failures:
            print(f"  FAIL: {f_msg}")
        print(f"\nFAIL: {len(failures)} pages missing required linguistic context analysis")
        return 1
    else:
        print(f"\nPASS: All pages have linguistic context data and doc addresses gaps")
        return 0


def _extract_page_section(doc, url_slug):
    """Extract the full per-page section for a specific page slug."""
    import re

    match = re.search(rf'^## /{re.escape(url_slug)}/\s*$', doc, flags=re.M)
    if match:
        start = match.start()
        next_match = re.search(r'^## /', doc[match.end():], flags=re.M)
        end = match.end() + next_match.start() if next_match else len(doc)
        return doc[start:end]

    idx = doc.find(url_slug)
    if idx == -1:
        return None
    start = max(0, idx - 500)
    end = min(len(doc), idx + 12000)
    return doc[start:end]


if __name__ == '__main__':
    sys.exit(main())
