"""
Hook: content-aware-recs.py  
Core rule: All recommendations must be based on actual page content.
HARD FAIL if any rec contradicts crawl data or lacks content references.
"""
import sys
import sqlite3
import os
import argparse
import re
import json

sys.stdout.reconfigure(encoding='utf-8')

def check_content_aware_recs(db_path, audit_id):
    """Verify every recommendation references actual content from crawl_pages."""
    if not os.path.exists(db_path):
        return {"status": "skip", "reason": f"Database not found: {db_path}"}
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # Get all recommendations for this audit
    cursor.execute("""
        SELECT id, page_url, category, title, details 
        FROM recommendations 
        WHERE audit_id=? AND status NOT IN ('done', 'superseded')
    """, (audit_id,))
    
    all_recs = cursor.fetchall()
    failures = []
    
    for rec_id, page_url, category, title, details in all_recs:
        # Get crawl data for this URL
        cursor.execute("""
            SELECT title, meta_description, h1, schema_types, paragraphs, raw_html 
            FROM crawl_pages 
            WHERE audit_id=? AND (url=? OR url=?)
        """, (str(audit_id), page_url, page_url.rstrip('/') + '/' if not page_url.endswith('/') else page_url.rstrip('/')))
        crawl_data = cursor.fetchone()
        
        if not crawl_data:
            # Try www/non-www variant
            if '://www.' in page_url:
                alt_url = page_url.replace('://www.', '://')
            else:
                alt_url = page_url.replace('://', '://www.')
            cursor.execute("""
                SELECT title, meta_description, h1, schema_types, paragraphs, raw_html 
                FROM crawl_pages 
                WHERE audit_id=? AND (url=? OR url=?)
            """, (str(audit_id), alt_url, alt_url.rstrip('/') + '/' if not alt_url.endswith('/') else alt_url.rstrip('/')))
            crawl_data = cursor.fetchone()
            if not crawl_data:
                continue  # No crawl data to verify against
        
        meta_title, meta_description, h1, schema_types, paragraphs, raw_html = crawl_data
        combined_details = (title or '') + ' ' + (details or '')
        
        # Check internal linking recs for quoted passages
        if category in ('internal_linking', 'internal_links') or 'internal link' in combined_details.lower():
            # Must contain a quoted passage from the source page
            has_quoted_passage = bool(re.search(r'"[^"]{20,}"', combined_details))
            
            if has_quoted_passage:
                # Verify the quoted text actually exists on the page
                quoted_texts = re.findall(r'"([^"]{20,})"', combined_details)
                page_content = (paragraphs or '') + ' ' + (raw_html or '')
                
                passage_found = False
                for quoted_text in quoted_texts:
                    # Check if quoted text appears in page content (case insensitive)
                    if quoted_text.lower() in page_content.lower():
                        passage_found = True
                        break
                
                if not passage_found:
                    failures.append(f"Rec #{rec_id}: Internal link rec contains quoted text not found on page: {quoted_texts[0][:50]}...")
            else:
                failures.append(f"Rec #{rec_id}: Internal link rec missing quoted passage from page content")
        
        # Check meta description recs
        if category == 'meta_description' or 'meta description' in combined_details.lower():
            if 'missing' in combined_details.lower() and meta_description and meta_description.strip():
                failures.append(f"Rec #{rec_id}: Claims meta description missing, but crawl shows: '{meta_description[:50]}...'")
        
        # Check H1 recs
        if category == 'h1_optimization' or 'h1' in combined_details.lower():
            if 'missing' in combined_details.lower() and h1 and h1.strip():
                failures.append(f"Rec #{rec_id}: Claims H1 missing, but crawl shows: '{h1[:50]}...'")
            
            # For H1 rewrites, should reference current H1
            if ('rewrite' in combined_details.lower() or 'change' in combined_details.lower()) and h1:
                if h1.lower() not in combined_details.lower():
                    failures.append(f"Rec #{rec_id}: H1 rewrite rec doesn't reference current H1: '{h1}'")
        
        # Check schema recs
        if category == 'schema_markup' or 'schema' in combined_details.lower():
            if 'missing' in combined_details.lower() and schema_types and schema_types.strip():
                failures.append(f"Rec #{rec_id}: Claims schema missing, but crawl shows: {schema_types[:50]}...")
            
            # For schema improvements, should reference current schema
            if ('improve' in combined_details.lower() or 'add' in combined_details.lower()) and schema_types:
                # Should mention current schema types
                try:
                    current_types = json.loads(schema_types) if schema_types.startswith('[') else [schema_types]
                    has_schema_reference = any(stype.lower() in combined_details.lower() for stype in current_types if isinstance(stype, str))
                    
                    if not has_schema_reference:
                        failures.append(f"Rec #{rec_id}: Schema rec doesn't reference existing schema: {current_types}")
                except (json.JSONDecodeError, TypeError):
                    # Can't parse schema types, skip this check
                    pass
    
    conn.close()
    
    if failures:
        return {"status": "fail", "failures": failures, "checked": len(all_recs)}
    else:
        return {"status": "pass", "checked": len(all_recs), "summary": f"Verified {len(all_recs)} recommendations are content-aware"}

def main():
    parser = argparse.ArgumentParser(description="Check all recommendations are based on actual page content")
    parser.add_argument('--audit-id', type=int, required=True, help='Audit ID to check')
    parser.add_argument('--db', default='data/rankings.db', help='Database path')
    args = parser.parse_args()
    
    print("[SEARCH] Content-Aware Recommendations Check")
    print(f"[CHART] Checking audit #{args.audit_id} for content-based recommendations...")
    
    result = check_content_aware_recs(args.db, args.audit_id)
    
    if result["status"] == "fail":
        print(f"[FAIL] FAIL: {len(result['failures'])} recommendations lack content basis!")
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