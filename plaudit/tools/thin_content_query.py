#!/usr/bin/env python3
"""
Thin Content Query Tool

Queries crawl_pages table for pages under 200 words, excludes utility pages,
deduplicates www vs non-www, and writes results to thin_content table.
"""

import sqlite3
import argparse
import re
from datetime import datetime

def deduplicate_urls(urls):
    """
    Deduplicate www vs non-www versions, preferring non-www.
    Returns list of unique URLs.
    """
    seen = {}
    for url in urls:
        # Normalize to non-www version for comparison
        normalized = re.sub(r'^https?://(www\.)?', 'https://', url)
        
        # If we haven't seen this normalized URL, or current URL is non-www version
        if normalized not in seen or not url.startswith('https://www.'):
            seen[normalized] = url
    
    return list(seen.values())

def is_excluded_page(url):
    """
    Check if URL matches exclusion patterns.
    Excludes: contact, thank-you, privacy, terms, disclaimer, policy, login, cart, checkout
    """
    exclusion_patterns = [
        'contact', 'thank-you', 'privacy', 'terms', 'disclaimer', 
        'policy', 'login', 'cart', 'checkout'
    ]
    
    url_lower = url.lower()
    return any(pattern in url_lower for pattern in exclusion_patterns)

def main():
    parser = argparse.ArgumentParser(description='Query crawl data for thin content pages')
    parser.add_argument('--audit-id', type=int, required=True, help='Audit ID to associate with results')
    parser.add_argument('--db', default='data/rankings.db', help='Database path')
    parser.add_argument('--word-threshold', type=int, default=200, help='Word count threshold for thin content')
    
    args = parser.parse_args()
    
    # Connect to database
    conn = sqlite3.connect(args.db)
    cursor = conn.cursor()
    
    # Query only crawl_pages rows for this audit. Older versions scanned the
    # whole crawl_pages table, which polluted an audit's thin_content rows with
    # unrelated client URLs.
    print(f"Querying crawl_pages for audit_id {args.audit_id} pages under {args.word_threshold} words...")
    
    cursor.execute("""
        SELECT url, word_count 
        FROM crawl_pages 
        WHERE CAST(audit_id AS TEXT) = CAST(? AS TEXT)
        AND word_count IS NOT NULL 
        AND word_count < ? 
        AND word_count > 0
        ORDER BY word_count ASC
    """, (args.audit_id, args.word_threshold,))
    
    thin_pages = cursor.fetchall()
    print(f"Found {len(thin_pages)} pages under {args.word_threshold} words")
    
    # Filter out excluded pages
    filtered_pages = []
    excluded_count = 0
    
    for url, word_count in thin_pages:
        if is_excluded_page(url):
            excluded_count += 1
            print(f"  Excluded: {url} ({word_count} words)")
        else:
            filtered_pages.append((url, word_count))
    
    print(f"Excluded {excluded_count} utility pages")
    print(f"Remaining: {len(filtered_pages)} pages")
    
    # Deduplicate www vs non-www
    if filtered_pages:
        urls_only = [url for url, _ in filtered_pages]
        deduplicated_urls = deduplicate_urls(urls_only)
        
        # Rebuild the list with deduplicated URLs
        url_wordcount_map = {url: wc for url, wc in filtered_pages}
        final_pages = [(url, url_wordcount_map[url]) for url in deduplicated_urls if url in url_wordcount_map]
        
        duplicates_removed = len(filtered_pages) - len(final_pages)
        if duplicates_removed > 0:
            print(f"Removed {duplicates_removed} www/non-www duplicates")
        
        print(f"Final count: {len(final_pages)} unique thin content pages")
        
        # Clear existing thin_content records for this audit_id
        cursor.execute("DELETE FROM thin_content WHERE audit_id = ?", (args.audit_id,))
        deleted_count = cursor.rowcount
        if deleted_count > 0:
            print(f"Cleared {deleted_count} existing thin_content records for audit_id {args.audit_id}")
        
        # Insert results into thin_content table
        current_time = datetime.now().isoformat()
        
        for url, word_count in final_pages:
            # Generate recommendation based on word count
            if word_count < 50:
                recommendation = "Consider significant content expansion or merge with related page"
            elif word_count < 100:
                recommendation = "Expand content to provide more comprehensive coverage"
            else:
                recommendation = "Add supplementary content to reach minimum 200 words"
            
            cursor.execute("""
                INSERT INTO thin_content 
                (audit_id, url, word_count, boilerplate_pct, unique_content_pct, recommendation, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (args.audit_id, url, word_count, None, None, recommendation, current_time))
        
        conn.commit()
        print(f"Inserted {len(final_pages)} records into thin_content table")
        
        # Display summary of found pages
        print(f"\nThin content pages found:")
        for url, word_count in sorted(final_pages, key=lambda x: x[1]):
            print(f"  {word_count:3d} words: {url}")
    
    else:
        print("No thin content pages found after filtering")
    
    # Get total pages checked
    cursor.execute("""
        SELECT COUNT(*) FROM crawl_pages
        WHERE CAST(audit_id AS TEXT) = CAST(? AS TEXT)
        AND word_count IS NOT NULL
        AND word_count > 0
    """, (args.audit_id,))
    total_checked = cursor.fetchone()[0]
    
    print(f"\n=== SUMMARY ===")
    print(f"Total pages checked: {total_checked}")
    print(f"Thin pages found: {len(final_pages) if filtered_pages else 0}")
    print(f"Excluded pages: {excluded_count}")
    print(f"Audit ID: {args.audit_id}")
    
    conn.close()

if __name__ == "__main__":
    main()
