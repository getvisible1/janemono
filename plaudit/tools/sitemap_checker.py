#!/usr/bin/env python3
"""
Sitemap Checker Tool
Compares sitemap URLs against crawl data to identify mismatches.
"""

import json
import requests
import sqlite3
import argparse
import sys

sys.stdout.reconfigure(encoding='utf-8')
from urllib.parse import urljoin, urlparse
import xml.etree.ElementTree as ET
from datetime import datetime

def get_domain_from_crawl(crawl_path):
    """Extract domain from crawl JSON file"""
    try:
        with open(crawl_path, 'r', encoding='utf-8') as f:
            crawl_data = json.load(f)
        return crawl_data.get('domain', '').strip()
    except Exception as e:
        print(f"Error reading crawl file: {e}")
        return None

def fetch_robots_txt(domain):
    """Fetch robots.txt and extract sitemap URLs"""
    robots_url = f"https://{domain}/robots.txt"
    sitemaps = []
    
    try:
        response = requests.get(robots_url, timeout=10)
        if response.status_code == 200:
            print(f"Found robots.txt at {robots_url}")
            for line in response.text.split('\n'):
                line = line.strip()
                if line.lower().startswith('sitemap:'):
                    sitemap_url = line.split(':', 1)[1].strip()
                    sitemaps.append(sitemap_url)
                    print(f"  Found sitemap directive: {sitemap_url}")
        else:
            print(f"robots.txt not found (status {response.status_code})")
    except Exception as e:
        print(f"Error fetching robots.txt: {e}")
    
    return sitemaps

def try_common_sitemap_locations(domain):
    """Try common sitemap locations if none found in robots.txt"""
    common_locations = [
        f"https://{domain}/sitemap.xml",
        f"https://{domain}/sitemap_index.xml", 
        f"https://{domain}/wp-sitemap.xml"
    ]
    
    found_sitemaps = []
    
    for url in common_locations:
        try:
            response = requests.get(url, timeout=10)
            if response.status_code == 200:
                found_sitemaps.append(url)
                print(f"SUCCESS: Found sitemap at common location: {url}")
        except:
            pass
    
    return found_sitemaps

def is_sitemap_file(url):
    """Check if URL is a sitemap file (not a page URL)."""
    if url.lower().endswith('.xml'):
        return True
    if url.lower().endswith('.xml.gz'):
        return True
    if 'sitemap' in url.lower() and (url.lower().endswith('.xml') or url.lower().endswith('.xml.gz')):
        return True
    return False

def parse_sitemap_xml(sitemap_url):
    """Parse sitemap XML and extract all URLs"""
    urls = []
    
    try:
        response = requests.get(sitemap_url, timeout=10)
        if response.status_code != 200:
            print(f"ERROR: Could not fetch sitemap: {sitemap_url} (status {response.status_code})")
            return []
        
        print(f"SUCCESS: Fetching sitemap: {sitemap_url}")
        
        # Parse XML
        root = ET.fromstring(response.content)
        
        # Handle sitemap index files (containing other sitemaps)
        if 'sitemapindex' in root.tag.lower():
            print(f"  This is a sitemap index with sub-sitemaps")
            for sitemap in root.findall('.//{[URL_REDACTED]'):
                loc = sitemap.find('{[URL_REDACTED]')
                if loc is not None:
                    sub_sitemap_url = loc.text
                    print(f"  Processing sub-sitemap: {sub_sitemap_url}")
                    urls.extend(parse_sitemap_xml(sub_sitemap_url))
        
        # Handle regular sitemap files (containing URLs)
        else:
            raw_count = 0
            filtered_count = 0
            for url_elem in root.findall('.//{[URL_REDACTED]'):
                loc = url_elem.find('{[URL_REDACTED]')
                if loc is not None:
                    raw_count += 1
                    url_text = loc.text
                    # Filter out sitemap XML files
                    if not is_sitemap_file(url_text):
                        urls.append(url_text)
                        filtered_count += 1
            print(f"  Found {raw_count} total URLs, {filtered_count} page URLs (filtered out {raw_count - filtered_count} sitemap files)")
    
    except Exception as e:
        print(f"ERROR: Error parsing sitemap {sitemap_url}: {e}")
    
    return urls

def get_crawled_urls(crawl_path):
    """Extract all crawled URLs from crawl JSON"""
    crawled_urls = set()
    
    try:
        with open(crawl_path, 'r', encoding='utf-8') as f:
            crawl_data = json.load(f)
        
        # Get URLs from pages array
        pages = crawl_data.get('pages', [])
        for page in pages:
            url = page.get('url', '')
            if url:
                crawled_urls.add(url)
        
        print(f"SUCCESS: Found {len(crawled_urls)} URLs in crawl data")
        
    except Exception as e:
        print(f"ERROR: Error reading crawl data: {e}")
    
    return crawled_urls

def get_important_pages(campaign_id, audit_id, db_path):
    """Get important pages (those with keyword targets or GSC impressions)"""
    important_urls = set()
    
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        # Check if keyword_page_map table exists
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='keyword_page_map'")
        if cursor.fetchone():
            # Get pages with keyword targets
            cursor.execute("""
                SELECT DISTINCT target_url 
                FROM keyword_page_map 
                WHERE campaign_id = ?
            """, (campaign_id,))
            
            for row in cursor.fetchall():
                if row[0]:
                    important_urls.add(row[0])
        
        conn.close()
        print(f"SUCCESS: Found {len(important_urls)} important pages with keyword targets")
        
    except Exception as e:
        print(f"ERROR: Error querying important pages: {e}")
    
    return important_urls

def create_sitemap_analysis_table(db_path):
    """Create sitemap_analysis table if it doesn't exist"""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS sitemap_analysis (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            audit_id INTEGER,
            campaign_id INTEGER,
            domain TEXT NOT NULL,
            sitemap_found INTEGER NOT NULL,
            sitemap_urls TEXT,  -- JSON array of sitemap URLs found
            total_sitemap_urls INTEGER,
            urls_in_sitemap_not_crawled TEXT,  -- JSON array
            important_crawled_not_in_sitemap TEXT,  -- JSON array  
            analysis_date TEXT DEFAULT CURRENT_TIMESTAMP,
            notes TEXT
        )
    """)
    
    conn.commit()
    conn.close()
    print("SUCCESS: sitemap_analysis table ready")

def store_analysis_results(db_path, audit_id, campaign_id, domain, sitemap_found, sitemap_urls, 
                          total_sitemap_urls, missing_from_crawl, missing_from_sitemap):
    """Store analysis results in database"""
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    cursor.execute("""
        INSERT INTO sitemap_analysis 
        (audit_id, campaign_id, domain, sitemap_found, sitemap_urls, total_sitemap_urls,
         urls_in_sitemap_not_crawled, important_crawled_not_in_sitemap, notes)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        audit_id,
        campaign_id, 
        domain,
        1 if sitemap_found else 0,
        json.dumps(sitemap_urls),
        total_sitemap_urls,
        json.dumps(list(missing_from_crawl)),
        json.dumps(list(missing_from_sitemap)),
        f"Analysis completed on {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
    ))
    
    conn.commit()
    conn.close()
    print("SUCCESS: Analysis results stored in database")

def main():
    parser = argparse.ArgumentParser(description='Compare sitemap URLs against crawl data')
    parser.add_argument('--crawl', required=True, help='Path to crawl JSON file')
    parser.add_argument('--audit-id', type=int, required=True, help='Audit ID')
    parser.add_argument('--db', default='data/rankings.db', help='Database path')
    
    args = parser.parse_args()
    
    print("SITEMAP CHECKER STARTING...")
    print(f"Crawl file: {args.crawl}")
    print(f"Audit ID: {args.audit_id}")
    print(f"Database: {args.db}")
    print()
    
    # Get domain from crawl data
    domain = get_domain_from_crawl(args.crawl)
    if not domain:
        print("ERROR: Could not extract domain from crawl file")
        sys.exit(1)
    
    print(f"Domain: {domain}")
    print()
    
    # Create database table
    create_sitemap_analysis_table(args.db)
    
    # Get campaign_id for this domain
    campaign_id = None
    try:
        conn = sqlite3.connect(args.db)
        cursor = conn.cursor()
        cursor.execute("SELECT campaign_id FROM clients WHERE domain = ?", (domain,))
        result = cursor.fetchone()
        if result:
            campaign_id = result[0]
        conn.close()
    except:
        pass
    
    # Step 1: Check robots.txt for sitemap directives
    sitemap_urls = fetch_robots_txt(domain)
    
    # Step 2: Try common locations if no sitemaps found
    if not sitemap_urls:
        print("\nNo sitemap found in robots.txt, trying common locations...")
        sitemap_urls = try_common_sitemap_locations(domain)
    
    if not sitemap_urls:
        print("\nERROR: No sitemaps found")
        store_analysis_results(args.db, args.audit_id, campaign_id, domain, False, [], 0, [], [])
        return
    
    print(f"\nSUCCESS: Found {len(sitemap_urls)} sitemap(s)")
    
    # Step 3: Parse all sitemaps and collect URLs
    all_sitemap_urls = []
    for sitemap_url in sitemap_urls:
        urls = parse_sitemap_xml(sitemap_url)
        all_sitemap_urls.extend(urls)
    
    # Remove duplicates
    all_sitemap_urls = list(set(all_sitemap_urls))
    print(f"\nSUCCESS: Total unique URLs in sitemap(s): {len(all_sitemap_urls)}")
    
    # Step 4: Get crawled URLs
    print("\nAnalyzing crawl data...")
    crawled_urls = get_crawled_urls(args.crawl)
    
    # Step 5: Get important pages
    important_urls = get_important_pages(campaign_id, args.audit_id, args.db) if campaign_id else set()
    
    # Step 6: Compare sets
    print("\nComparing sitemap vs crawl data...")
    
    sitemap_set = set(all_sitemap_urls)
    crawled_set = set(crawled_urls)
    
    # URLs in sitemap but not crawled (potentially 404/redirect issues)
    in_sitemap_not_crawled = sitemap_set - crawled_set
    
    # Important crawled pages not in sitemap
    important_not_in_sitemap = important_urls - sitemap_set
    
    # Step 7: Display results
    print("\nANALYSIS RESULTS")
    print("=" * 50)
    print(f"Sitemap found: {'SUCCESS: Yes' if sitemap_urls else 'ERROR: No'}")
    print(f"Total URLs in sitemap: {len(all_sitemap_urls)}")
    print(f"Total URLs crawled: {len(crawled_urls)}")
    print(f"Important pages with keywords: {len(important_urls)}")
    print()
    
    if in_sitemap_not_crawled:
        print(f"WARNING: URLs in sitemap but NOT crawled: {len(in_sitemap_not_crawled)}")
        print("   (These may return 404 or redirect - consider removing from sitemap)")
        for url in sorted(list(in_sitemap_not_crawled)[:10]):  # Show first 10
            print(f"     - {url}")
        if len(in_sitemap_not_crawled) > 10:
            print(f"     ... and {len(in_sitemap_not_crawled) - 10} more")
        print()
    
    if important_not_in_sitemap:
        print(f"WARNING: Important crawled pages NOT in sitemap: {len(important_not_in_sitemap)}")
        print("   (These have keyword targets and should be in sitemap)")
        for url in sorted(list(important_not_in_sitemap)[:10]):  # Show first 10
            print(f"     - {url}")
        if len(important_not_in_sitemap) > 10:
            print(f"     ... and {len(important_not_in_sitemap) - 10} more")
        print()
    
    if not in_sitemap_not_crawled and not important_not_in_sitemap:
        print("SUCCESS: No sitemap mismatches found - sitemap looks good!")
    
    # Step 8: Store results in database
    store_analysis_results(
        args.db, 
        args.audit_id, 
        campaign_id, 
        domain,
        bool(sitemap_urls),
        sitemap_urls,
        len(all_sitemap_urls),
        in_sitemap_not_crawled,
        important_not_in_sitemap
    )
    
    print("\nSitemap analysis complete!")

if __name__ == "__main__":
    main()