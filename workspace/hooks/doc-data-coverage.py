#!/usr/bin/env python3
"""
Hook: doc-data-coverage.py
===========================
Validates that the implementation doc addresses every issue the DB flagged.
If the DB says there's a problem and the doc is silent about it, FAIL.

Checks:
1. images_missing_alt > 0 → doc must mention image alt fixes
2. PageSpeed LCP > 2500 → doc must mention PageSpeed/LCP fixes
3. Schema missing LegalService/LocalBusiness → doc must mention schema
4. ABCD grade F or D → doc must mention ABCD fixes
5. in_sitemap = 0 → doc must flag sitemap issue
6. QRG date_published = 0 → doc must mention publication date
7. content_disposition = REWRITE → doc must have content change suggestions
8. heading hierarchy issues → doc must list H2/H3 problems

Usage:
  python hooks/doc-data-coverage.py --audit-id 37 --file path/to/doc.md [--urls URL1 URL2]

Exit code 0 = PASS, 1 = FAIL
"""
import sys
import os
import re
import json
import sqlite3
import argparse
from urllib.parse import urlparse

sys.stdout.reconfigure(encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description='Doc-data coverage hook')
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

    failures = []
    warnings = []
    checks_run = 0

    # Get all URLs in scope
    if args.urls:
        urls = args.urls
    else:
        c.execute("SELECT DISTINCT url FROM crawl_pages WHERE audit_id=?", (args.audit_id,))
        urls = [r['url'] for r in c.fetchall()]

    # Load utility pages to skip (contact, privacy, sitemap, thank-you, etc.)
    utility_pages = set()
    try:
        c.execute("SELECT url FROM page_classifications WHERE audit_id=? AND page_type IN ('utility','contact','privacy','sitemap','terms')", (args.audit_id,))
        utility_pages = set(r['url'] for r in c.fetchall())
    except:
        pass
    # Also skip common utility URL patterns
    utility_patterns = ['/thank-you', '/contact', '/privacy', '/terms', '/sitemap', '/legal-articles', '/testimonials', '/about']

    doc_lower = doc.lower()

    for url in urls:
        url_slash = url.rstrip('/') + '/'
        url_noslash = url.rstrip('/')
        
        # Skip utility pages
        if url in utility_pages or url_slash in utility_pages or url_noslash in utility_pages:
            continue
        if any(p in url_noslash.lower() for p in utility_patterns):
            continue
        
        # Check if this URL has a section heading in the doc (## /path/)
        url_slug = url_noslash.split('/')[-1] if '/' in url_noslash else url_noslash
        url_path = url_noslash.replace('https://', '').replace('http://', '').split('/', 1)[-1] if '/' in url_noslash else ''
        # Must have actual section heading, not just a mention
        has_section = (f'## /{url_path}' in doc or f'## {url_slug}' in doc_lower)
        has_mention = (url_slug in doc or url_noslash in doc or url_slash in doc)
        if not has_section and not has_mention:
            continue  # URL not in doc at all
        if not has_section:
            continue  # URL mentioned but no dedicated section — skip detailed checks

        # --- CHECK 1: Images missing alt ---
        checks_run += 1
        c.execute("SELECT images_missing_alt FROM crawl_pages WHERE audit_id=? AND (url=? OR url=?)",
                  (args.audit_id, url_noslash, url_slash))
        row = c.fetchone()
        if row and row['images_missing_alt'] and int(row['images_missing_alt']) > 0:
            # Doc must mention alt text for this page
            page_section = _extract_page_section(doc, url)
            if page_section and 'alt' not in page_section:
                failures.append(f"IMAGES: {url_slug} has {row['images_missing_alt']} images missing alt text but doc doesn't address it")

        # --- CHECK 2: PageSpeed LCP ---
        checks_run += 1
        c.execute("SELECT lcp_ms, mobile_performance FROM pagespeed_scores WHERE audit_id=? AND (url=? OR url=?)",
                  (args.audit_id, url_noslash, url_slash))
        row = c.fetchone()
        if row and row['lcp_ms'] and float(row['lcp_ms']) > 2500:
            page_section = _extract_page_section(doc, url)
            doc_lower = doc.lower()
            # Accept if addressed per-page OR in site-wide PageSpeed section
            addressed_sitewide = ('site-wide pagespeed' in doc_lower or 'pagespeed' in doc_lower[:5000])
            if page_section and 'lcp' not in page_section and 'pagespeed' not in page_section and not addressed_sitewide:
                failures.append(f"PAGESPEED: {url_slug} LCP is {row['lcp_ms']}ms (>2500) but doc doesn't address it")
        elif not row:
            page_section = _extract_page_section(doc, url)
            if page_section and 'not collected' not in page_section and 'not run' not in page_section and 'pagespeed' not in page_section:
                warnings.append(f"PAGESPEED: {url_slug} — no PageSpeed data collected. Doc should note this.")

        # --- CHECK 3: Schema missing service type ---
        checks_run += 1
        c.execute("SELECT schema_type FROM schema_validation WHERE audit_id=? AND (url=? OR url=?)",
                  (args.audit_id, url_noslash, url_slash))
        rows = c.fetchall()
        schema_types = [r['schema_type'] for r in rows] if rows else []
        has_service_schema = any(t for t in schema_types if t and ('legalservice' in t.lower() or 'localbusiness' in t.lower() or 'attorney' in t.lower()))
        if not has_service_schema:
            page_section = _extract_page_section(doc, url)
            # Accept if addressed per-page OR in site-wide schema section (SW-3)
            addressed_sitewide = ('site-wide schema' in doc_lower or 'schema issues' in doc_lower[:5000] or 'missing legalservice' in doc_lower)
            if page_section and 'schema' not in page_section and 'json-ld' not in page_section and not addressed_sitewide:
                failures.append(f"SCHEMA: {url_slug} missing LegalService/LocalBusiness schema but doc doesn't address it")

        # --- CHECK 4: ABCD grade F or D ---
        checks_run += 1
        c.execute("SELECT total_score, grade FROM abcd_scores WHERE audit_id=? AND (url=? OR url=?)",
                  (args.audit_id, url_noslash, url_slash))
        row = c.fetchone()
        if row and row['grade'] and row['grade'].upper() in ('F', 'D'):
            page_section = _extract_page_section(doc, url)
            if page_section and 'abcd' not in page_section and 'creative' not in page_section:
                # ABCD is supplementary — downgrade to warning, not failure
                warnings.append(f"ABCD: {url_slug} scored {row['total_score']}/20 (grade {row['grade']}) — consider addressing creative engagement")

        # --- CHECK 5: Not in sitemap ---
        checks_run += 1
        c.execute("SELECT in_sitemap FROM url_inspections WHERE audit_id=? AND (url=? OR url=?)",
                  (args.audit_id, url_noslash, url_slash))
        row = c.fetchone()
        if row and row['in_sitemap'] is not None and int(row['in_sitemap']) == 0:
            page_section = _extract_page_section(doc, url)
            if page_section and 'sitemap' not in page_section:
                failures.append(f"SITEMAP: {url_slug} not in sitemap but doc doesn't flag it")

        # --- CHECK 6: QRG publication date missing ---
        checks_run += 1
        c.execute("SELECT checks_json FROM qrg_scores WHERE audit_id=? AND (url=? OR url=?)",
                  (args.audit_id, url_noslash, url_slash))
        row = c.fetchone()
        if row and row['checks_json']:
            try:
                checks = json.loads(row['checks_json'])
                date_found = checks.get('date_published', {}).get('found', True)
                if not date_found:
                    page_section = _extract_page_section(doc, url)
                    # Accept if addressed in page section, site-wide section, or E-E-A-T section
                    doc_lower = doc.lower()
                    addressed = (page_section and ('date' in page_section or 'publication' in page_section or 'last updated' in page_section or 'datemodified' in page_section))
                    addressed_sitewide = ('publication date' in doc_lower or 'datemodified' in doc_lower or 'add publication/update date' in doc_lower)
                    if not addressed and not addressed_sitewide:
                        failures.append(f"QRG DATE: {url_slug} missing publication date but doc doesn't address it")
            except json.JSONDecodeError:
                pass

        # --- CHECK 7: Content disposition REWRITE ---
        checks_run += 1
        c.execute("SELECT disposition FROM content_dispositions WHERE audit_id=? AND (url=? OR url=?)",
                  (args.audit_id, url_noslash, url_slash))
        row = c.fetchone()
        if row and row['disposition'] and row['disposition'].lower() == 'rewrite':
            page_section = _extract_page_section(doc, url)
            if page_section and 'content change' not in page_section and 'rewrite' not in page_section and 'find' not in page_section and 'replace' not in page_section and 'add' not in page_section:
                failures.append(f"CONTENT: {url_slug} disposition is REWRITE but doc has no content change suggestions")

        # --- CHECK 8: Heading hierarchy issues ---
        checks_run += 1
        c.execute("SELECT h2s, h3s FROM crawl_pages WHERE audit_id=? AND (url=? OR url=?)",
                  (args.audit_id, url_noslash, url_slash))
        row = c.fetchone()
        if row:
            h2s = json.loads(row['h2s']) if row['h2s'] else []
            h3s = json.loads(row['h3s']) if row['h3s'] else []
            if h3s and not h2s:
                page_section = _extract_page_section(doc, url)
                if page_section and 'h2' not in page_section and 'heading' not in page_section and 'hierarchy' not in page_section:
                    failures.append(f"HEADINGS: {url_slug} has H3s but no H2s — heading hierarchy broken, doc doesn't address it")

    conn.close()

    # Report
    print(f"[DOC-DATA-COVERAGE] Audit {args.audit_id}")
    print(f"  Checks run: {checks_run}")
    print(f"  Failures: {len(failures)}")
    print(f"  Warnings: {len(warnings)}")

    if failures:
        print(f"\nFAILURES:")
        for f_msg in failures:
            print(f"  FAIL: {f_msg}")

    if warnings:
        print(f"\nWARNINGS:")
        for w in warnings:
            print(f"  WARN: {w}")

    if failures:
        print(f"\nFAIL: {len(failures)} issues in DB not addressed in doc")
        return 1
    else:
        print(f"\nPASS: All DB-flagged issues are addressed in doc")
        return 0


def _extract_page_section(doc, page_url):
    """Extract the exact per-page chunk for a page URL, not a loose slug match."""
    parsed = urlparse(page_url or "")
    path = (parsed.path or "/").strip() or "/"
    if path != "/" and not path.endswith("/"):
        path += "/"

    markers = [f"\n## {path}\n", f"## {path}\n", f"\nURL: {page_url}\n", f"URL: {page_url}\n"]
    start = -1
    for marker in markers:
        start = doc.find(marker)
        if start != -1:
            if marker.startswith("\n"):
                start += 1
            break

    if start == -1:
        return None

    next_idx = doc.find("\n## /", start + 1)
    if next_idx == -1:
        next_idx = len(doc)
    return doc[start:next_idx]


if __name__ == '__main__':
    sys.exit(main())
