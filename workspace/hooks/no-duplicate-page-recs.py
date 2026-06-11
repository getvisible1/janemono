"""
Hook: no-duplicate-page-recs.py
"Create page" recommendations must verify page doesn't already exist.
FAIL if rec says "create bio page" but crawl has /about/ with H1 "Meet [Name]".
"""
import sys
import sqlite3
import os
import argparse
import re

sys.stdout.reconfigure(encoding='utf-8')

PAGE_TYPE_PATTERNS = {
    'about': ['about', 'team', 'our team', 'meet', 'staff', 'who we are'],
    'bio': ['bio', 'biography', 'meet', 'about'],
    'attorney': ['attorney', 'lawyer', 'counsel', 'partner'],
    'contact': ['contact', 'reach us', 'get in touch'],
    'testimonial': ['testimonial', 'review', 'client story', 'success story'],
    'faq': ['faq', 'frequently asked', 'questions'],
    'services': ['services', 'what we do', 'practice areas'],
    'blog': ['blog', 'news', 'articles', 'insights']
}

def detect_page_type_from_rec(rec_text):
    """Detect what type of page the rec wants to create."""
    rec_lower = rec_text.lower()
    
    for page_type, keywords in PAGE_TYPE_PATTERNS.items():
        if any(keyword in rec_lower for keyword in keywords):
            return page_type
    
    return None

def find_existing_pages_of_type(cursor, page_type, audit_id):
    """Find existing pages that match the page type, scoped to this audit's crawl data."""
    # Map page types to URL and H1 patterns
    pattern_map = {
        'about': {'url': ['%about%', '%team%'], 'h1': ['%about%', '%meet%', '%our team%']},
        'bio': {'url': ['%bio%', '%about%'], 'h1': ['%meet %', '%biography%']},
        'attorney': {'url': ['%attorney%', '%lawyer%'], 'h1': ['%attorney%', '%counsel%']},
        'contact': {'url': ['%contact%'], 'h1': ['%contact%', '%reach us%']},
        'testimonial': {'url': ['%testimonial%', '%review%'], 'h1': ['%testimonial%', '%client%']},
        'faq': {'url': ['%faq%'], 'h1': ['%faq%', '%question%']},
        'services': {'url': ['%service%', '%practice%'], 'h1': ['%service%', '%what we do%']},
        'blog': {'url': ['%blog%', '%news%'], 'h1': ['%blog%', '%news%']},
    }
    
    patterns = pattern_map.get(page_type)
    if not patterns:
        return []
    
    # Build parameterized query with audit_id filter
    conditions = []
    params = [str(audit_id)]
    for p in patterns['url']:
        conditions.append("LOWER(url) LIKE ?")
        params.append(p)
    for p in patterns['h1']:
        conditions.append("LOWER(h1) LIKE ?")
        params.append(p)
    
    where_clause = " OR ".join(conditions)
    query = f"SELECT url, h1, title FROM crawl_pages WHERE audit_id=? AND ({where_clause})"
    cursor.execute(query, params)
    return cursor.fetchall()

def check_duplicate_page_recs(db_path, audit_id):
    """Check for 'create page' recs when page already exists."""
    if not os.path.exists(db_path):
        return {"status": "skip", "reason": f"Database not found: {db_path}"}
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # Find recommendations that suggest creating new pages
    cursor.execute("""
        SELECT id, page_url, category, title, details 
        FROM recommendations 
        WHERE audit_id=? AND status NOT IN ('done', 'superseded')
        AND (LOWER(title) LIKE '%create%' 
             OR LOWER(title) LIKE '%add%' 
             OR category IN ('eeat', 'new_page')
             OR LOWER(details) LIKE '%create%')
    """, (audit_id,))
    
    create_recs = cursor.fetchall()
    failures = []
    
    for rec_id, page_url, category, title, details in create_recs:
        rec_text = (title or '') + ' ' + (details or '')
        page_type = detect_page_type_from_rec(rec_text)
        
        if page_type:
            existing_pages = find_existing_pages_of_type(cursor, page_type, audit_id)
            
            if existing_pages:
                # Page already exists - this is a duplicate rec
                existing_url, existing_h1, existing_title = existing_pages[0]
                failures.append(f"Rec #{rec_id}: Wants to create {page_type} page, but page already exists at {existing_url} (H1: '{existing_h1}') - convert to MODIFY rec")
    
    conn.close()
    
    if failures:
        return {"status": "fail", "failures": failures, "checked": len(create_recs)}
    else:
        return {"status": "pass", "checked": len(create_recs), "summary": f"Verified {len(create_recs)} 'create page' recs don't duplicate existing pages"}

def main():
    parser = argparse.ArgumentParser(description="Check for duplicate page creation recommendations")
    parser.add_argument('--audit-id', type=int, required=True, help='Audit ID to check')
    parser.add_argument('--db', default='data/rankings.db', help='Database path')
    args = parser.parse_args()
    
    print("[SEARCH] No Duplicate Page Recommendations Check")
    print(f"[CHART] Checking audit #{args.audit_id} for duplicate page creation recs...")
    
    result = check_duplicate_page_recs(args.db, args.audit_id)
    
    if result["status"] == "fail":
        print(f"[FAIL] FAIL: {len(result['failures'])} recs want to create pages that already exist!")
        for failure in result['failures']:
            print(f"   • {failure}")
        sys.exit(1)
    elif result["status"] == "pass":
        print(f"[OK] PASS: {result['summary']}")
        sys.exit(0)
    else:
        print(f"⏭️  SKIPPED: {result['reason']}")
        sys.exit(0)

if __name__ == '__main__':
    main()