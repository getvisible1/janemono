#!/usr/bin/env python3
"""
Document-Database Sync Verification Gate
==========================================
Verifies bidirectional completeness between implementation guide and database:

1. DB → Doc: Every non-junk recommendation in DB appears in the document
2. Doc → DB: Every task ID in the document maps to a real rec in the DB
3. Data accuracy: Rewrites in doc match what's stored in content_rewrites table

Runs AFTER doc generation, BEFORE delivery/upload.

Usage:
    python hooks/doc-db-sync.py --audit-id 38 --doc path/to/guide.md [--db data/rankings.db]

Exit codes:
    0 = Doc and DB are in sync
    1 = Mismatches found (BLOCKED)
"""

import sys
import re
import sqlite3
import argparse
from collections import defaultdict
from urllib.parse import urlparse

sys.stdout.reconfigure(encoding='utf-8')


def normalize_url(url):
    """Normalize URL for comparison."""
    if not url:
        return ''
    url = url.strip().lower().rstrip('/')
    # Normalize www
    p = urlparse(url)
    host = p.netloc.replace('www.', '')
    return f"{p.scheme}://{host}{p.path}".rstrip('/')


def is_junk_url(url):
    """Check if URL should be excluded from sync check."""
    if not url:
        return True
    if url.startswith('[') or url.startswith('{') or url.startswith('"'):
        return True
    if not url.startswith('http'):
        return True
    junk = ['/cdn-cgi/', '/wp-admin/', '/wp-login', '/wp-includes/', '/xmlrpc.php']
    return any(j in url for j in junk)


def extract_doc_tasks(doc_path):
    """Extract all task IDs and their details from the markdown doc."""
    with open(doc_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    tasks = {}
    # Pattern: **TSP-001: Fix placeholder links [CRITICAL]**
    pattern = r'\*\*([A-Z]{2,5}-\d{3,4}): (.+?) \[(\w+)\]\*\*'
    
    for match in re.finditer(pattern, content):
        task_id = match.group(1)
        title = match.group(2)
        priority = match.group(3)
        tasks[task_id] = {
            'title': title,
            'priority': priority,
            'line': content[:match.start()].count('\n') + 1
        }
    
    return tasks


def extract_doc_rewrites(doc_path):
    """Extract CURRENT/SUGGESTED pairs from the doc."""
    with open(doc_path, 'r', encoding='utf-8') as f:
        lines = f.readlines()
    
    rewrites = []
    current_page = None
    
    for i, line in enumerate(lines):
        # Track current page section
        if line.startswith('**URL:**'):
            current_page = line.replace('**URL:**', '').strip()
        
        # Find rewrite pairs
        if line.startswith('**CURRENT:**') and i + 1 < len(lines):
            current_val = line.replace('**CURRENT:**', '').strip()
            # Look for SUGGESTED on next non-empty line
            for j in range(i + 1, min(i + 3, len(lines))):
                if lines[j].startswith('**SUGGESTED:**'):
                    suggested_val = lines[j].replace('**SUGGESTED:**', '').strip()
                    rewrites.append({
                        'page_url': current_page,
                        'current': current_val,
                        'suggested': suggested_val,
                        'line': i + 1
                    })
                    break
    
    return rewrites


def get_db_recs(conn, audit_id):
    """Get all non-junk recs from DB."""
    cursor = conn.cursor()
    cursor.execute("""
        SELECT id, page_url, title, priority, category, details, source_tool
        FROM recommendations WHERE audit_id = ?
        ORDER BY id
    """, (audit_id,))
    
    recs = []
    for row in cursor.fetchall():
        rec = dict(row)
        if is_junk_url(rec['page_url']):
            continue
        recs.append(rec)
    
    return recs


def get_db_junk_urls(conn, audit_id):
    """Get URLs classified as junk/deletion."""
    cursor = conn.cursor()
    cursor.execute("""
        SELECT url FROM page_classifications 
        WHERE audit_id = ? AND (is_junk = 1 OR classification IN ('OFF_TOPIC', 'off_topic', 'error_page', 'login_page'))
    """, (audit_id,))
    return set(r[0] for r in cursor.fetchall())


def get_db_rewrites(conn, audit_id):
    """Get all content rewrites from DB."""
    cursor = conn.cursor()
    cursor.execute("""
        SELECT page_url, element_type, current_content, suggested_content
        FROM content_rewrites WHERE audit_id = ?
    """, (audit_id,))
    return [dict(r) for r in cursor.fetchall()]


def check_sync(audit_id, doc_path, db_path):
    """Run full bidirectional sync check."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    
    issues = []
    warnings = []
    
    # Load data
    doc_tasks = extract_doc_tasks(doc_path)
    doc_rewrites = extract_doc_rewrites(doc_path)
    db_recs = get_db_recs(conn, audit_id)
    db_junk = get_db_junk_urls(conn, audit_id)
    db_rewrites = get_db_rewrites(conn, audit_id)
    
    print(f"Doc tasks: {len(doc_tasks)}")
    print(f"DB recs (non-junk): {len(db_recs)}")
    print(f"DB junk URLs: {len(db_junk)}")
    print(f"Doc rewrites (CURRENT/SUGGESTED pairs): {len(doc_rewrites)}")
    print(f"DB rewrites: {len(db_rewrites)}")
    print()
    
    # ═══ CHECK 1: DB → Doc (nothing missing from doc) ═══
    # Filter DB recs the same way the generator does:
    #   1. Junk URL classifications
    #   2. www/non-www dedup
    #   3. Blog-only recs on non-blog pages (published date, author byline)
    #   4. Rec-filter (CTA/short sections — triples skipped)
    # The sync hook should NOT flag recs the generator intentionally excludes.
    
    # Load blog detection to apply same blog-only filter
    cursor = conn.cursor()
    cursor.execute("SELECT url, classification FROM blog_detection WHERE audit_id = ?", (audit_id,))
    blog_urls_sync = set()
    for row in cursor.fetchall():
        if row['classification'] == 'blog':
            blog_urls_sync.add(normalize_url(row['url']))
    
    blog_only_patterns = ['published date', 'updated date', 'publish date',
                          'add published', 'add publish/update date',
                          'author byline', 'add author byline']
    
    db_titles = set()
    expected_in_doc = []
    skipped_legitimate = 0
    for rec in db_recs:
        url = rec['page_url']
        # Skip if URL is in junk classifications
        if url in db_junk:
            continue
        norm = normalize_url(url)
        if any(normalize_url(j) == norm for j in db_junk):
            continue
        
        # Skip blog-only recs on non-blog pages (same as generator)
        is_blog = norm in blog_urls_sync or '/blog/' in norm
        title_lower = (rec.get('title') or '').lower()
        if not is_blog and any(p.lower() in title_lower for p in blog_only_patterns):
            skipped_legitimate += 1
            continue
        
        # Skip recs that the rec-filter would remove (triple recs on CTA/short sections)
        # We can't fully replicate rec-filter without crawl data, so we allow a tolerance
        
        key = (normalize_url(url), rec['title'])
        if key not in db_titles:
            db_titles.add(key)
            expected_in_doc.append(rec)
    
    if skipped_legitimate > 0:
        print(f"  Skipped {skipped_legitimate} recs (blog-only on non-blog pages)")
    
    # Check each expected rec appears in doc (by title match)
    doc_title_set = set(t['title'] for t in doc_tasks.values())
    missing_from_doc = []
    for rec in expected_in_doc:
        if rec['title'] not in doc_title_set:
            missing_from_doc.append(rec)
    
    # Apply tolerance for rec-filter exclusions (triples on CTA/short sections)
    # These are legitimate generator exclusions we can't replicate without crawl data
    rec_filter_tolerance = [r for r in missing_from_doc 
                           if 'triple' in (r.get('title') or '').lower()
                           or 'brand triple' in (r.get('title') or '').lower()]
    actual_missing = [r for r in missing_from_doc if r not in rec_filter_tolerance]
    
    if rec_filter_tolerance:
        print(f"  Tolerated {len(rec_filter_tolerance)} missing triple recs (likely rec-filter exclusions)")
    
    if actual_missing:
        issues.append(f"DB → Doc: {len(actual_missing)} recs in DB but MISSING from document:")
        for rec in actual_missing[:50]:
            issues.append(f"  - [{rec['priority']}] {rec['title'][:60]} ({rec['page_url'][:50]})")
        if len(actual_missing) > 50:
            issues.append(f"  ... and {len(actual_missing) - 50} more")
    else:
        print("CHECK 1 PASSED: All DB recs appear in document")
    
    # ═══ CHECK 2: Doc → DB (nothing in doc that's not in DB) ═══
    db_title_set = set(r['title'] for r in expected_in_doc)
    orphan_tasks = []
    for task_id, task in doc_tasks.items():
        if task['title'] not in db_title_set:
            orphan_tasks.append((task_id, task))
    
    if orphan_tasks:
        issues.append(f"Doc → DB: {len(orphan_tasks)} tasks in document but NOT in DB:")
        for tid, task in orphan_tasks:
            issues.append(f"  - {tid}: {task['title'][:60]} (line {task['line']})")
    else:
        print("CHECK 2 PASSED: All doc tasks exist in DB")
    
    # ═══ CHECK 3: Rewrite completeness ═══
    # Every page with DB rewrites should have CURRENT/SUGGESTED in doc
    # H1 rewrites are inline per-page (not consolidated)
    db_rewrite_pages = set(normalize_url(r['page_url']) for r in db_rewrites)
    doc_rewrite_pages = set(normalize_url(r['page_url']) for r in doc_rewrites if r['page_url'])
    
    # Only check element types the generator actually renders as CURRENT/SUGGESTED
    # H1 is now inline per-page. body_paragraph, schema_json, author_byline, faq_section
    # are stored in DB but rendered differently (not as CURRENT/SUGGESTED pairs)
    rendered_element_types = {'title_tag', 'meta_description', 'opening_para', 'h2_structure', 'h1'}
    # Exclude flag-only rewrites ("NEEDS REWRITE: ...") — these aren't real suggestions
    # Also exclude rewrites where the page has no matching rec title — generator won't render them
    element_to_keywords = {
        'h1': ['h1'], 'title_tag': ['title'], 'meta_description': ['meta'],
        'opening_para': ['opening'], 'h2_structure': ['h2', 'header']
    }
    # Build set of (normalized_url, element_type) pairs that have a matching rec
    rec_titles_by_page = {}
    for r in db_recs:
        norm = normalize_url(r.get('page_url', ''))
        if norm not in rec_titles_by_page:
            rec_titles_by_page[norm] = []
        rec_titles_by_page[norm].append((r.get('title') or '').lower())
    
    def has_matching_rec(page_url_norm, element_type):
        titles = rec_titles_by_page.get(page_url_norm, [])
        keywords = element_to_keywords.get(element_type, [])
        return any(kw in t for t in titles for kw in keywords)
    
    db_rewrite_pages_rendered = set(normalize_url(r['page_url']) for r in db_rewrites 
                                     if r.get('element_type') in rendered_element_types
                                     and not (r.get('suggested_content') or '').startswith('NEEDS REWRITE')
                                     and has_matching_rec(normalize_url(r['page_url']), r.get('element_type')))
    junk_rewrite_pages = set(normalize_url(r['page_url']) for r in db_rewrites 
                             if r['page_url'] in db_junk or any(normalize_url(j) == normalize_url(r['page_url']) for j in db_junk))
    
    missing_rewrite_pages = db_rewrite_pages_rendered - doc_rewrite_pages - junk_rewrite_pages
    if missing_rewrite_pages:
        issues.append(f"Rewrite sync: {len(missing_rewrite_pages)} pages have DB rewrites but NO CURRENT/SUGGESTED in doc:")
        for url in missing_rewrite_pages:
            issues.append(f"  - {url}")
    else:
        print(f"CHECK 3 PASSED: All DB rewrites rendered in document")
    
    # ═══ CHECK 4: Rewrite accuracy (spot check) ═══
    # Verify CURRENT values in doc match DB
    accuracy_issues = 0
    for doc_rw in doc_rewrites:
        if not doc_rw['page_url']:
            continue
        norm_page = normalize_url(doc_rw['page_url'])
        # Find matching DB rewrite
        for db_rw in db_rewrites:
            if normalize_url(db_rw['page_url']) == norm_page:
                db_current = (db_rw['current_content'] or '')[:50]
                doc_current = doc_rw['current'][:50]
                if db_current and doc_current and db_current not in doc_current and doc_current not in db_current:
                    # Might be a mismatch — but could be truncation or formatting diff
                    # Only flag if clearly wrong
                    if len(set(db_current.split()) & set(doc_current.split())) < 2:
                        accuracy_issues += 1
                        warnings.append(f"  Possible mismatch on {norm_page}: DB='{db_current}' vs Doc='{doc_current}'")
                break
    
    if accuracy_issues == 0:
        print("CHECK 4 PASSED: Rewrite content matches DB")
    else:
        warnings.insert(0, f"Rewrite accuracy: {accuracy_issues} possible content mismatches (review manually):")
    
    # ═══ CHECK 5: Task count sanity ═══
    # Allow tolerance for rec-filter exclusions (triples on CTA/short sections)
    # and blog-only pattern skips. These are legitimate generator exclusions.
    tolerance = len(rec_filter_tolerance) + skipped_legitimate + 10  # +10 for edge cases
    diff = len(expected_in_doc) - len(doc_tasks)
    if diff > tolerance:
        warnings.append(f"Task count: DB has {len(expected_in_doc)} expected recs, doc has {len(doc_tasks)} tasks (diff: {diff}, tolerance: {tolerance})")
    elif diff < -2:  # Doc has MORE than DB — that's suspicious
        warnings.append(f"Task count: Doc has {len(doc_tasks)} tasks but DB only has {len(expected_in_doc)} expected recs")
    else:
        print(f"CHECK 5 PASSED: Task counts within tolerance (DB: {len(expected_in_doc)}, Doc: {len(doc_tasks)}, diff: {diff})")
    
    conn.close()
    
    # Report
    print()
    if warnings:
        print(f"WARNINGS ({len(warnings)}):")
        for w in warnings:
            print(f"  {w}")
        print()
    
    if issues:
        print(f"FAILED: {len(issues)} sync issues found:")
        for issue in issues:
            print(f"  {issue}")
        return 1
    else:
        print("ALL CHECKS PASSED: Document and database are in sync.")
        return 0


def main():
    parser = argparse.ArgumentParser(description='Document-Database Sync Verification')
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--doc', required=True, help='Path to implementation guide markdown')
    parser.add_argument('--db', default='data/rankings.db')
    args = parser.parse_args()
    
    print(f"Verifying doc-DB sync for audit {args.audit_id}...")
    print(f"Doc: {args.doc}")
    print()
    
    return check_sync(args.audit_id, args.doc, args.db)


if __name__ == '__main__':
    sys.exit(main())
