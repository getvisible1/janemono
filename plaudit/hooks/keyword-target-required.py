#!/usr/bin/env python3
"""
Hook: keyword-target-required.py
================================
MANDATORY: Blocks delivery if keyword_page_map table has 0 rows for the audit.

Every audit must have keyword targeting data before recommendations can be delivered.
This ensures that content recommendations are aligned with specific keyword targets.

Usage:
  python hooks/keyword-target-required.py --audit-id 37

Exit code 0 = PASS, 1 = FAIL
"""
import sys
import os
import sqlite3
import argparse

sys.stdout.reconfigure(encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description='Keyword targeting required hook')
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--db', default='data/rankings.db')
    args = parser.parse_args()

    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()

    # Check if keyword_page_map table exists
    c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='keyword_page_map'")
    if not c.fetchone():
        print(f"FAIL: keyword_page_map table does not exist.")
        print("      Create the table and populate keyword targeting data before delivery.")
        conn.close()
        return 1

    # Check for keyword targeting data for this audit
    c.execute("SELECT COUNT(*) as count FROM keyword_page_map WHERE audit_id=?", (args.audit_id,))
    row = c.fetchone()
    keyword_count = row['count'] if row else 0

    # Get total pages for this audit for context
    c.execute("SELECT COUNT(*) as count FROM crawl_pages WHERE audit_id=? AND status_code=200", (args.audit_id,))
    page_row = c.fetchone()
    page_count = page_row['count'] if page_row else 0

    conn.close()

    print(f"[KEYWORD-TARGET-REQUIRED] Audit {args.audit_id}")
    print(f"  Pages in audit: {page_count}")
    print(f"  Keyword targets mapped: {keyword_count}")

    if keyword_count == 0:
        print()
        print("FAIL: No keyword targeting data found for this audit.")
        print()
        print("REQUIRED ACTION:")
        print("  1. Identify target keywords for each important page")
        print("  2. Populate keyword_page_map table with:")
        print("     - audit_id, campaign_id")
        print("     - keyword_phrase (target keyword)")
        print("     - target_url (intended landing page)")
        print("     - ranking_url (current ranking page, if different)")
        print("     - cannibalization flag if ranking_url != target_url")
        print()
        print("EXAMPLE:")
        print("  INSERT INTO keyword_page_map (audit_id, campaign_id, keyword_phrase, target_url)")
        print("  VALUES (37, 1234, 'plumbing services los angeles', '[URL_REDACTED]')")
        print()
        print("Without keyword targeting data, content recommendations cannot be properly aligned")
        print("with SEO objectives and may result in keyword cannibalization issues.")
        return 1
    else:
        print(f"PASS: Found {keyword_count} keyword targeting mappings")
        
        # Show distribution for validation
        conn = sqlite3.connect(args.db)
        c = conn.cursor()
        c.execute("""
            SELECT 
                COUNT(DISTINCT keyword_phrase) as unique_keywords,
                COUNT(DISTINCT target_url) as unique_pages,
                SUM(CASE WHEN cannibalization = 1 THEN 1 ELSE 0 END) as cannibalization_issues
            FROM keyword_page_map 
            WHERE audit_id=?
        """, (args.audit_id,))
        
        stats = c.fetchone()
        if stats:
            unique_keywords = stats[0]
            unique_pages = stats[1] 
            cannibalization_issues = stats[2]
            
            print(f"  Unique keywords: {unique_keywords}")
            print(f"  Target pages: {unique_pages}")
            
            if cannibalization_issues > 0:
                print(f"  ⚠️  Cannibalization issues detected: {cannibalization_issues}")
                print(f"     Review ranking_url != target_url cases before delivery")
            
            # Check for potential over-optimization (too many keywords per page)
            c.execute("""
                SELECT target_url, COUNT(*) as keyword_count
                FROM keyword_page_map 
                WHERE audit_id=? 
                GROUP BY target_url
                HAVING COUNT(*) > 3
                ORDER BY keyword_count DESC
                LIMIT 5
            """, (args.audit_id,))
            
            over_optimized = c.fetchall()
            if over_optimized:
                print(f"  ⚠️  Pages with many keyword targets (>3):")
                for page_url, kw_count in over_optimized:
                    short_url = page_url[-50:] if len(page_url) > 50 else page_url
                    print(f"     {short_url}: {kw_count} keywords")
        
        conn.close()
        return 0


if __name__ == '__main__':
    sys.exit(main())