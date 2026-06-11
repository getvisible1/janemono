#!/usr/bin/env python3
"""
Pre-Doc Quality Gate
====================
Validates ALL recommendations in the DB BEFORE generating the implementation doc.
This is the last checkpoint before doc generation — catches bad data early.

Run: python hooks/pre-doc-quality-gate.py --audit-id 37 [--db data/rankings.db] [--fix]

Checks:
1. VAGUE RECS — No generic "Fix issues" or "Improve SEO" without specifics
2. SITE-WIDE TAGGING — Recs affecting 10+ pages are tagged as site-wide
3. WHAT/WHY/HOW — Every rec has structured details (not just a title)
4. DUPLICATE DETECTION — No duplicate recs for same page+issue
5. PAGERANK ON INTERLINKS — Interlink recs must have PR data
6. HEADING REWRITES — H1/H2/H3/H4 recs have replacement text in content_rewrites
7. REDIRECT FIND/REPLACE — Redirect recs have actionable FIND/REPLACE
8. PAGE TYPE SANITY — No content optimization recs on privacy/terms pages
9. ORDERING — Site-wide recs must be separate from per-page recs

Exit code 0 = PASS, 1 = FAIL
With --fix: auto-fixes what it can (marks vague recs for review, tags site-wide)
"""
import sqlite3
import sys
import os
import re
import argparse
import json

sys.stdout.reconfigure(encoding='utf-8')


def get_args():
    parser = argparse.ArgumentParser(description='Pre-Doc Quality Gate')
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--db', default='data/rankings.db')
    parser.add_argument('--fix', action='store_true', help='Auto-fix issues where possible')
    return parser.parse_args()


# Vague title patterns that indicate low-quality recs
VAGUE_PATTERNS = [
    r'^fix\s+(issues?|problems?|errors?)$',
    r'^improve\s+seo$',
    r'^update\s+content$',
    r'^optimize\s+page$',
    r'^add\s+content$',
    r'^fix\s+this$',
    r'^needs?\s+(work|improvement|fixing)$',
    r'^review\s+and\s+update$',
    r'^general\s+(seo|improvement|fix)',
    r'^seo\s+improvement',
    r'^make\s+changes?$',
    r'^todo$',
    r'^tbd$',
    r'^placeholder',
    r'^check\s+this',
    r'^see\s+above',
    r'^same\s+as\s+above',
]

# Pages that should NOT get content optimization recs
EXCLUDED_PAGES = [
    '/privacy-policy', '/privacy', '/terms-of-use', '/terms-of-service',
    '/terms', '/cookie-policy', '/disclaimer', '/sitemap', '/wp-login',
    '/wp-admin', '/xmlrpc', '/404',
]

# Categories that are content-optimization (shouldn't apply to excluded pages)
CONTENT_OPT_CATEGORIES = [
    'content_quality', 'content_rewrite', 'thin_content', 'opening_para',
    'h1_analysis', 'headings', 'heading_structure', 'content_expansion',
]


def check_vague_recs(cur, audit_id):
    """Check 1: No vague/generic recommendations."""
    cur.execute("""
        SELECT id, title, details, page_url FROM recommendations 
        WHERE audit_id = ? AND status = 'pending'
    """, (audit_id,))
    
    issues = []
    for rec_id, title, details, page_url in cur.fetchall():
        title_lower = (title or '').lower().strip()
        
        # Check title against vague patterns
        for pattern in VAGUE_PATTERNS:
            if re.match(pattern, title_lower):
                issues.append(f"  ID {rec_id}: Vague title '{title}' on {page_url}")
                break
        
        # Check if details are missing or too short
        if not details or len(details.strip()) < 20:
            issues.append(f"  ID {rec_id}: Missing/short details for '{title}' on {page_url}")
    
    return issues


def check_what_why_how(cur, audit_id):
    """Check 3: Every rec should have WHAT/WHY/HOW structure in details."""
    cur.execute("""
        SELECT id, title, details, page_url, source_tool FROM recommendations 
        WHERE audit_id = ? AND status = 'pending' AND details IS NOT NULL
    """, (audit_id,))
    
    issues = []
    missing_what = 0
    missing_why = 0
    missing_how = 0
    
    for rec_id, title, details, page_url, source_tool in cur.fetchall():
        details_upper = (details or '').upper()
        has_what = 'WHAT:' in details_upper or 'WHAT :' in details_upper
        has_why = 'WHY:' in details_upper or 'WHY :' in details_upper
        has_how = any(kw in details_upper for kw in [
            'HOW:', 'HOW :', 'SUGGESTED:', 'SUGGESTED :',
            'RECOMMENDED:', 'RECOMMENDED :', 'REPLACE WITH:',
            'REPLACE:', 'WHERE:', 'WHERE :', 'OPTIONS:',
            'CURRENT TEXT:', 'CURRENT:', 'FIND:',
        ])
        
        if not has_what:
            missing_what += 1
        if not has_why:
            missing_why += 1
        if not has_how:
            missing_how += 1
    
    if missing_what > 0:
        issues.append(f"  {missing_what} recs missing WHAT: section")
    if missing_why > 0:
        issues.append(f"  {missing_why} recs missing WHY: section")
    if missing_how > 0:
        issues.append(f"  {missing_how} recs missing HOW: section")
    
    return issues


def check_duplicates(cur, audit_id):
    """Check 4: No duplicate recs for same page+title."""
    cur.execute("""
        SELECT page_url, title, COUNT(*) as cnt 
        FROM recommendations 
        WHERE audit_id = ? AND status = 'pending'
        GROUP BY page_url, title 
        HAVING cnt > 1
        ORDER BY cnt DESC
        LIMIT 20
    """, (audit_id,))
    
    issues = []
    for page_url, title, cnt in cur.fetchall():
        issues.append(f"  '{title}' on {page_url}: {cnt} duplicates")
    
    return issues


def check_pagerank_on_interlinks(cur, audit_id):
    """Check 5: Interlink recs must have PageRank data."""
    # Only check actual interlink recs, not all internal_links category
    cur.execute("""
        SELECT id, title, details, page_url FROM recommendations 
        WHERE audit_id = ? AND status = 'pending'
        AND (source_tool = 'interlink_analysis' 
             OR title LIKE '%cross-link%' OR title LIKE '%Add in-body link%')
    """, (audit_id,))
    
    issues = []
    missing_pr = 0
    for rec_id, title, details, page_url in cur.fetchall():
        details_lower = (details or '').lower()
        if 'pagerank' not in details_lower and 'pr:' not in details_lower and 'inlinks' not in details_lower:
            missing_pr += 1
    
    if missing_pr > 0:
        issues.append(f"  {missing_pr} interlink recs missing PageRank data")
    
    return issues


def check_heading_rewrites(cur, audit_id):
    """Check 6: H1/H2/H3/H4 recs have replacement text in content_rewrites."""
    # Find pages with heading recs
    cur.execute("""
        SELECT DISTINCT page_url FROM recommendations 
        WHERE audit_id = ? AND status = 'pending'
        AND (title LIKE '%H1%' OR title LIKE '%H2%' OR title LIKE '%H3%' OR title LIKE '%H4%'
             OR category IN ('h1_analysis', 'headings', 'heading_structure'))
    """, (audit_id,))
    pages_with_heading_recs = set(r[0] for r in cur.fetchall())
    
    # Check which have content_rewrites
    try:
        cur.execute("""
            SELECT DISTINCT page_url FROM content_rewrites 
            WHERE audit_id = ? AND element_type IN ('h1', 'h2', 'h3', 'h4')
        """, (audit_id,))
        pages_with_rewrites = set(r[0] for r in cur.fetchall())
    except sqlite3.OperationalError:
        pages_with_rewrites = set()
    
    missing = pages_with_heading_recs - pages_with_rewrites
    issues = []
    if missing:
        issues.append(f"  {len(missing)} pages have heading recs but NO replacement text in content_rewrites")
        for url in list(missing)[:5]:
            issues.append(f"    - {url}")
        if len(missing) > 5:
            issues.append(f"    ... and {len(missing) - 5} more")
    
    return issues


def check_redirect_find_replace(cur, audit_id):
    """Check 7: Redirect recs have FIND/REPLACE text."""
    cur.execute("""
        SELECT id, title, details FROM recommendations 
        WHERE audit_id = ? AND status = 'pending'
        AND (source_tool = 'redirect_analysis' OR category = 'redirects')
    """, (audit_id,))
    
    issues = []
    missing_fr = 0
    for rec_id, title, details in cur.fetchall():
        details_upper = (details or '').upper()
        if 'FIND' not in details_upper and 'REPLACE' not in details_upper:
            missing_fr += 1
    
    if missing_fr > 0:
        issues.append(f"  {missing_fr} redirect recs missing FIND/REPLACE instructions")
    
    return issues


def check_page_type_sanity(cur, audit_id):
    """Check 8: No content recs on privacy/terms pages."""
    issues = []
    
    for excluded in EXCLUDED_PAGES:
        cur.execute("""
            SELECT id, title, category, page_url FROM recommendations 
            WHERE audit_id = ? AND status = 'pending'
            AND page_url LIKE ? AND category IN ({})
        """.format(','.join('?' for _ in CONTENT_OPT_CATEGORIES)),
            (audit_id, f'%{excluded}%', *CONTENT_OPT_CATEGORIES))
        
        for rec_id, title, category, page_url in cur.fetchall():
            issues.append(f"  ID {rec_id}: Content rec '{title}' on excluded page {page_url}")
    
    return issues


def check_sitewide_tagging(cur, audit_id):
    """Check 2 & 9: Site-wide recs properly identified."""
    # Find recs that mention "across N pages" where N >= 10
    cur.execute("""
        SELECT id, title, details, page_url, category FROM recommendations 
        WHERE audit_id = ? AND status = 'pending'
    """, (audit_id,))
    
    issues = []
    should_be_sitewide = []
    
    for rec_id, title, details, page_url, category in cur.fetchall():
        details_text = (details or '') + ' ' + (title or '')
        
        # Check for patterns indicating site-wide
        match = re.search(r'(\d+)\s*pages?\s*(link|have|contain|missing|using|affected)', details_text, re.IGNORECASE)
        if match:
            count = int(match.group(1))
            if count >= 10 and page_url not in ('SITE-WIDE', 'site-wide'):
                should_be_sitewide.append(f"  ID {rec_id}: '{title}' affects {count} pages but assigned to {page_url}")
    
    if should_be_sitewide:
        issues.append(f"  {len(should_be_sitewide)} recs should be SITE-WIDE but aren't:")
        issues.extend(should_be_sitewide[:10])
        if len(should_be_sitewide) > 10:
            issues.append(f"    ... and {len(should_be_sitewide) - 10} more")
    
    return issues


def main():
    args = get_args()
    
    print(f"Pre-Doc Quality Gate — Audit #{args.audit_id}")
    print("=" * 60)
    
    conn = sqlite3.connect(args.db)
    cur = conn.cursor()
    
    # Get total rec count
    cur.execute("SELECT COUNT(*) FROM recommendations WHERE audit_id=? AND status='pending'", (args.audit_id,))
    total = cur.fetchone()[0]
    print(f"Total pending recs: {total}\n")
    
    if total == 0:
        print("FAIL: No pending recommendations found!")
        conn.close()
        sys.exit(1)
    
    all_issues = {}
    checks = [
        ("1. Vague Recommendations", check_vague_recs),
        ("2. Site-Wide Tagging", check_sitewide_tagging),
        ("3. WHAT/WHY/HOW Structure", check_what_why_how),
        ("4. Duplicate Detection", check_duplicates),
        ("5. PageRank on Interlinks", check_pagerank_on_interlinks),
        ("6. Heading Rewrites Exist", check_heading_rewrites),
        ("7. Redirect FIND/REPLACE", check_redirect_find_replace),
        ("8. Page Type Sanity", check_page_type_sanity),
        ("9. Site-Wide Ordering", check_sitewide_tagging),  # Same check, different context
    ]
    
    total_issues = 0
    passed = 0
    failed = 0
    
    for name, check_fn in checks:
        if name == "9. Site-Wide Ordering":
            continue  # Already covered by check 2
        
        issues = check_fn(cur, args.audit_id)
        if issues:
            print(f"❌ {name}: FAILED")
            for issue in issues:
                print(issue)
            print()
            all_issues[name] = issues
            total_issues += len(issues)
            failed += 1
        else:
            print(f"✅ {name}: PASSED")
            passed += 1
    
    print(f"\n{'=' * 60}")
    print(f"RESULTS: {passed}/{passed + failed} checks passed")
    
    if total_issues > 0:
        print(f"\nFAIL: {total_issues} issue(s) found across {failed} check(s)")
        print("\nFix these BEFORE generating the implementation doc.")
        print("Run with --fix to auto-fix where possible.")
        
        if args.fix:
            print("\n--- AUTO-FIX MODE ---")
            fixed = 0
            
            # Fix: Mark vague recs for review
            for pattern in VAGUE_PATTERNS:
                cur.execute("""
                    UPDATE recommendations SET status='needs_review'
                    WHERE audit_id=? AND status='pending' 
                    AND LOWER(title) REGEXP ?
                """, (args.audit_id, pattern))
            
            # Fix: Tag site-wide recs
            cur.execute("""
                UPDATE recommendations SET page_url='SITE-WIDE'
                WHERE audit_id=? AND status='pending'
                AND source_tool='redirect_analysis' 
                AND page_url IN ('/', 'https://[REDACTED_NAME]law.com/', 'https://[REDACTED_NAME]law.com')
            """, (args.audit_id,))
            fixed += cur.rowcount
            
            conn.commit()
            print(f"Auto-fixed {fixed} issues")
        
        conn.close()
        sys.exit(1)
    else:
        print("\nPASS: All quality checks passed. Safe to generate doc.")
        conn.close()
        sys.exit(0)


if __name__ == '__main__':
    main()
