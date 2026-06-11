#!/usr/bin/env python3
"""
Sitemap Auditor - XML sitemap audit
Writes to: sitemap_audit table
"""
import sys
import json
import sqlite3
import argparse
import requests
from pathlib import Path
from urllib.parse import urljoin, urlparse
import xml.etree.ElementTree as ET

sys.stdout.reconfigure(encoding='utf-8')

SITEMAP_HEADERS = {
    'User-Agent': (
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
        'AppleWebKit/537.36 (KHTML, like Gecko) '
        'Chrome/124.0.0.0 Safari/537.36'
    ),
    'Accept': 'application/xml,text/xml,text/html;q=0.9,*/*;q=0.8',
}

try:
    from tools.url_utils import is_redirect_page
except ImportError:
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from tools.url_utils import is_redirect_page

DB_PATH = 'data/rankings.db'

def get_args():
    parser = argparse.ArgumentParser(description='XML sitemap audit')
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--campaign-id', required=True)
    parser.add_argument('--crawl', required=True, help='Path to crawl JSON')
    parser.add_argument('--client', required=True)
    parser.add_argument('--db', default=DB_PATH)
    return parser.parse_args()

def load_crawl(path):
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)

def get_db(path):
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA journal_mode=WAL")
    return conn

def is_sitemap_file(url):
    """Check if URL is a sitemap file (not a page URL)."""
    if url.lower().endswith('.xml'):
        return True
    if url.lower().endswith('.xml.gz'):
        return True
    if 'sitemap' in url.lower() and (url.lower().endswith('.xml') or url.lower().endswith('.xml.gz')):
        return True
    return False

def same_domain(url, base_url):
    """Return True when url belongs to the audited host, ignoring www."""
    try:
        url_host = urlparse(url).netloc.lower().replace('www.', '')
        base_host = urlparse(base_url).netloc.lower().replace('www.', '')
        return bool(url_host) and url_host == base_host
    except Exception:
        return False

def fetch_sitemap_urls(domain, base_url):
    """Fetch and parse sitemap URLs from common locations."""
    sitemap_urls = set()
    sub_sitemaps_found = 0
    parsed_sitemap_files = []
    
    # Try common sitemap locations
    sitemap_locations = [
        '/sitemap.xml',
        '/sitemap_index.xml',
        '/sitemap/sitemap.xml'
    ]
    
    # First check robots.txt for sitemap directive
    try:
        robots_response = requests.get(urljoin(base_url, '/robots.txt'), headers=SITEMAP_HEADERS, timeout=10, allow_redirects=True)
        if robots_response.status_code == 200:
            for line in robots_response.text.splitlines():
                line = line.strip()
                if line.lower().startswith('sitemap:'):
                    sitemap_url = line.split(':', 1)[1].strip()
                    if sitemap_url and same_domain(sitemap_url, base_url) and sitemap_url not in sitemap_locations:
                        sitemap_locations.insert(0, sitemap_url)  # Prioritize robots.txt sitemap
    except:
        pass
    
    # Try each sitemap location
    for location in sitemap_locations:
        if location.startswith('http'):
            sitemap_url = location
        else:
            sitemap_url = urljoin(base_url, location)
        
        try:
            response = requests.get(sitemap_url, headers=SITEMAP_HEADERS, timeout=10, allow_redirects=True)
            if response.status_code == 200:
                if not same_domain(response.url, base_url):
                    continue
                try:
                    root = ET.fromstring(response.content)
                    parsed_sitemap_files.append(response.url)
                    # Handle sitemap index vs regular sitemap
                    if 'sitemapindex' in root.tag:
                        # This is a sitemap index, fetch individual sitemaps
                        for sitemap in root.findall('.//{[URL_REDACTED]'):
                            loc_elem = sitemap.find('{[URL_REDACTED]')
                            if loc_elem is not None:
                                sub_urls, sub_count, sub_files = fetch_individual_sitemap(loc_elem.text)
                                sitemap_urls.update(sub_urls)
                                sub_sitemaps_found += sub_count
                                parsed_sitemap_files.extend(sub_files)
                    else:
                        # Regular sitemap
                        for url in root.findall('.//{[URL_REDACTED]'):
                            loc_elem = url.find('{[URL_REDACTED]')
                            if loc_elem is not None:
                                url_text = loc_elem.text.strip()
                                # Filter out sitemap XML files
                                if not is_sitemap_file(url_text):
                                    sitemap_urls.add(url_text)
                    
                    if sitemap_urls:
                        return sitemap_url, sitemap_urls, sub_sitemaps_found, parsed_sitemap_files
                except ET.ParseError:
                    continue
        except:
            continue
    
    return None, set(), 0, parsed_sitemap_files

def fetch_individual_sitemap(url, seen=None, depth=0, max_depth=5):
    """Fetch URLs from an individual sitemap."""
    if seen is None:
        seen = set()
    if not url or url in seen or depth > max_depth:
        return set(), 0, []
    seen.add(url)

    urls = set()
    sitemap_files = []
    sub_count = 0
    try:
        response = requests.get(url, headers=SITEMAP_HEADERS, timeout=10, allow_redirects=True)
        if response.status_code == 200:
            sitemap_files.append(response.url)
            root = ET.fromstring(response.content)
            if 'sitemapindex' in root.tag:
                for sitemap in root.findall('.//{[URL_REDACTED]'):
                    loc_elem = sitemap.find('{[URL_REDACTED]')
                    if loc_elem is not None:
                        sub_urls, nested_count, nested_files = fetch_individual_sitemap(loc_elem.text, seen, depth + 1, max_depth)
                        urls.update(sub_urls)
                        sub_count += nested_count
                        sitemap_files.extend(nested_files)
            else:
                sub_count = 1
                for url_elem in root.findall('.//{[URL_REDACTED]'):
                    loc_elem = url_elem.find('{[URL_REDACTED]')
                    if loc_elem is not None:
                        url_text = loc_elem.text.strip()
                        # Filter out sitemap XML files
                        if not is_sitemap_file(url_text):
                            urls.add(url_text)
    except:
        pass
    return urls, sub_count, sitemap_files  # Return URLs, leaf sitemap count, and files processed

def normalize_url(url):
    """Normalize URL for comparison — strip trailing slash, www, force https, lowercase."""
    url = url.strip().lower()
    # Force https
    if url.startswith('http://'):
        url = 'https://' + url[7:]
    # Strip www
    url = url.replace('://www.', '://')
    # Strip trailing slash (keep root as just domain)
    url = url.rstrip('/')
    # Strip fragments and query params for comparison
    url = url.split('#')[0].split('?')[0]
    return url

def emit_summary(tool_name, audit_id, rows, status='ok', error=None):
    """Print JSON summary as last line — runner reads this."""
    summary = {
        'tool': tool_name,
        'audit_id': audit_id,
        'rows_inserted': rows,
        'status': status
    }
    if error:
        summary['error'] = error
    print(json.dumps(summary))

def main():
    args = get_args()
    crawl = load_crawl(args.crawl)
    conn = get_db(args.db)
    
    rows = 0
    try:
        # Delete existing data
        conn.execute("DELETE FROM sitemap_analysis WHERE audit_id = ?", (args.audit_id,))
        
        domain = crawl['domain']
        base_url = crawl['base_url']
        
        # Get crawled URLs (skip redirect stubs and malformed URLs)
        crawled_urls = set()
        for page in crawl['pages']:
            if is_redirect_page(page):
                continue

            url = page['url']
            # Skip malformed URLs with spaces, backslashes, or encoded junk
            if ' ' in url or '\\' in url or '%20' in url.split('/')[-1]:
                continue
            crawled_urls.add(normalize_url(url))
        
        # Fetch sitemap URLs
        sitemap_url, sitemap_urls, sub_sitemaps_found, parsed_sitemap_files = fetch_sitemap_urls(domain, base_url)
        
        # Normalize sitemap URLs
        normalized_sitemap_urls = {normalize_url(url) for url in sitemap_urls}
        
        # Calculate metrics
        total_sitemap_urls = len(sitemap_urls)
        valid_urls = 0
        four_xx_urls = 0
        not_in_crawl = 0
        not_in_sitemap = 0
        
        # URLs in sitemap but not crawled (potential 4xx or not found)
        in_sitemap_not_crawled = normalized_sitemap_urls - crawled_urls
        not_in_crawl = len(in_sitemap_not_crawled)
        
        # Check status of URLs not found in crawl
        for url in list(in_sitemap_not_crawled)[:20]:  # Check first 20 to avoid excessive requests
            try:
                response = requests.head(url, timeout=5, allow_redirects=True)
                if 400 <= response.status_code < 500:
                    four_xx_urls += 1
            except:
                four_xx_urls += 1
        
        # URLs crawled but not in sitemap
        in_crawl_not_sitemap = crawled_urls - normalized_sitemap_urls
        not_in_sitemap = len(in_crawl_not_sitemap)
        
        # Valid URLs (in both sitemap and crawl)
        valid_urls = len(normalized_sitemap_urls & crawled_urls)
        
        # Calculate bloat score (percentage of sitemap URLs that don't exist)
        bloat_score = (four_xx_urls / total_sitemap_urls * 100) if total_sitemap_urls > 0 else 0.0
        
        # Add sub_sitemaps_found column if it doesn't exist
        try:
            conn.execute("ALTER TABLE sitemap_analysis ADD COLUMN sub_sitemaps_found INTEGER DEFAULT 0")
        except sqlite3.OperationalError:
            # Column already exists
            pass
        
        # Insert results
        conn.execute("""
            INSERT INTO sitemap_analysis (
                audit_id, campaign_id, domain, sitemap_found, sitemap_urls, 
                total_sitemap_urls, urls_in_sitemap_not_crawled, 
                important_crawled_not_in_sitemap, sub_sitemaps_found
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            args.audit_id, 
            args.campaign_id, 
            domain,
            1 if sitemap_url else 0,  # sitemap_found
            json.dumps([u for u in (parsed_sitemap_files or ([sitemap_url] if sitemap_url else [])) if domain.replace('www.', '') in urlparse(u).netloc.replace('www.', '')]),
            total_sitemap_urls,
            json.dumps(list(in_sitemap_not_crawled)[:50]),  # First 50 URLs
            json.dumps(list(in_crawl_not_sitemap)[:50]),  # First 50 URLs
            sub_sitemaps_found
        ))
        
        rows = 1
        conn.commit()
        
        print(f"Sitemap audit completed:")
        print(f"  Sitemap URL: {sitemap_url}")
        print(f"  Sub-sitemaps found: {sub_sitemaps_found}")
        print(f"  Total URLs in sitemap: {total_sitemap_urls}")
        print(f"  Valid URLs (in both): {valid_urls}")
        print(f"  4xx URLs: {four_xx_urls}")
        print(f"  Not in crawl: {not_in_crawl}")
        print(f"  Not in sitemap: {not_in_sitemap}")
        print(f"  Bloat score: {bloat_score:.1f}%")
        
        emit_summary('sitemap_auditor', args.audit_id, rows)
        
    except Exception as e:
        emit_summary('sitemap_auditor', args.audit_id, 0, 'error', str(e))
        sys.exit(1)
    finally:
        conn.close()

if __name__ == '__main__':
    main()
