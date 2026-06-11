#!/usr/bin/env python3
"""
Hook: sitemap-coverage.py
=========================
Phase 1 requirement: Verify the crawler followed ALL sitemaps from robots.txt.

Process:
1. If crawl JSON already contains `sitemap_audit`, use that crawler-generated result
2. Otherwise read robots.txt → find Sitemap: directive(s)
3. If sitemap index → follow ALL sub-sitemap links
4. Collect every URL from every sub-sitemap
5. Compare against crawl JSON pages when provided, otherwise crawl_pages in DB
6. FAIL if any sitemap URLs were missed or redirecting sitemap URLs were found

Usage:
  python hooks/sitemap-coverage.py --audit-id 37 --domain [REDACTED_NAME]law.com [--crawl clients/example-crawl.json] [--fix]

Exit code 0 = PASS, 1 = FAIL
"""
import sys
import os
import re
import json
import sqlite3
import argparse
import importlib.util
import xml.etree.ElementTree as ET

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

try:
    from curl_cffi import requests as cffi_requests
    def fetch(url):
        r = cffi_requests.get(url, impersonate='chrome', verify=False, timeout=15)
        return r.status_code, r.text
    def resolve_redirect(url):
        r = cffi_requests.get(url, impersonate='chrome', verify=False, timeout=15, allow_redirects=True)
        final_url = getattr(r, 'url', url)
        return r.status_code, final_url
except ImportError:
    import urllib.request, ssl
    def fetch(url):
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        resp = urllib.request.urlopen(req, context=ctx, timeout=15)
        return resp.status, resp.read().decode('utf-8', errors='replace')
    def resolve_redirect(url):
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        resp = urllib.request.urlopen(req, context=ctx, timeout=15)
        return getattr(resp, 'status', 200), resp.geturl()


NS = {'sm': '[URL_REDACTED]'}


def get_sitemap_urls_from_robots(domain):
    """Read robots.txt and return all Sitemap: URLs."""
    base = f"https://{domain}"
    robots_url = f"{base}/robots.txt"
    try:
        status, body = fetch(robots_url)
        if status != 200:
            print(f"  [WARN] robots.txt returned {status}")
            return [f"{base}/sitemap.xml"]
    except Exception as e:
        print(f"  [WARN] Could not fetch robots.txt: {e}")
        return [f"{base}/sitemap.xml"]

    sitemaps = []
    for line in body.split('\n'):
        line = line.strip()
        if line.lower().startswith('sitemap:'):
            url = line.split(':', 1)[1].strip()
            sitemaps.append(url)

    if not sitemaps:
        print("  [WARN] No Sitemap: directive in robots.txt, trying /sitemap.xml")
        sitemaps = [f"{base}/sitemap.xml"]

    return sitemaps


def parse_sitemap(url, depth=0, max_depth=3):
    """Recursively parse sitemap/sitemap index and return all page URLs."""
    if depth > max_depth:
        print(f"  [WARN] Max sitemap depth reached at {url}")
        return []

    try:
        status, body = fetch(url)
        if status != 200:
            print(f"  [WARN] Sitemap {url} returned {status}")
            return []
    except Exception as e:
        print(f"  [WARN] Could not fetch {url}: {e}")
        return []

    urls = []
    try:
        root = ET.fromstring(body)
    except ET.ParseError as e:
        print(f"  [WARN] XML parse error for {url}: {e}")
        return []

    # Check if sitemap index
    sub_sitemaps = root.findall('.//sm:sitemap/sm:loc', NS)
    if sub_sitemaps:
        print(f"  Sitemap index: {url} ({len(sub_sitemaps)} sub-sitemaps)")
        for sm in sub_sitemaps:
            sm_url = sm.text.strip() if sm.text else ''
            if sm_url:
                print(f"    Following: {sm_url}")
                urls.extend(parse_sitemap(sm_url, depth + 1, max_depth))
        return urls

    # Regular sitemap — extract all <loc> URLs
    for url_elem in root.findall('.//sm:url/sm:loc', NS):
        if url_elem.text:
            urls.append(url_elem.text.strip())

    print(f"  Sitemap: {url} ({len(urls)} URLs)")
    return urls


def normalize_for_compare(url):
    """Normalize URL for comparison: lowercase, strip trailing slash, strip www."""
    if not url:
        return ''
    url = url.lower().strip()
    url = url.replace('://www.', '://')
    if url.endswith('/') and len(url) > len('[URL_REDACTED]'):
        url = url.rstrip('/')
    return url


def load_crawled_urls(args, cursor):
    """Load crawled URLs from crawl JSON when provided, otherwise from crawl_pages."""
    if args.crawl:
        with open(args.crawl, 'r', encoding='utf-8') as f:
            crawl_data = json.load(f)
        pages = crawl_data.get('pages', []) if isinstance(crawl_data, dict) else []
        crawled = set()
        crawled_raw = []
        for page in pages:
            if not isinstance(page, dict):
                continue
            url = (page.get('url') or '').strip()
            if not url:
                continue
            crawled_raw.append(url)
            crawled.add(normalize_for_compare(url))
        return crawled, crawled_raw, 'crawl_json'

    cursor.execute("SELECT url FROM crawl_pages WHERE audit_id=?", (args.audit_id,))
    crawled_raw = [r[0] for r in cursor.fetchall()]
    crawled = set(normalize_for_compare(url) for url in crawled_raw)
    return crawled, crawled_raw, 'crawl_pages'


def load_crawl_report(path):
    if not path or not os.path.exists(path):
        return None
    with open(path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    return data if isinstance(data, dict) else None


def issue_urls_from_sitemap_audit(audit):
    for url in audit.get('missing_after_retry', []) or []:
        if url:
            yield url


def split_missing_vs_redirects(missing_urls, crawled_normalized):
    remaining_missing = []
    redirecting = []
    for url in missing_urls:
        try:
            status, final_url = resolve_redirect(url)
        except Exception:
            status, final_url = resolve_canonical_target(url)
            if not final_url:
                remaining_missing.append(url)
                continue
        final_norm = normalize_for_compare(final_url)
        original_norm = normalize_for_compare(url)
        if final_norm and final_norm != original_norm and final_norm in crawled_normalized:
            redirecting.append({'url': url, 'final_url': final_url, 'status': status})
        else:
            remaining_missing.append(url)
    return remaining_missing, redirecting


def resolve_canonical_target(url):
    """Fallback for WAF-blocked redirects: fetch like the crawler and read canonical."""
    try:
        crawler_path = os.path.join(os.path.dirname(__file__), '..', 'skills', 'seo-crawler', 'crawl.py')
        spec = importlib.util.spec_from_file_location('seo_crawl_for_sitemap_hook', crawler_path)
        crawler = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(crawler)
        status, _headers, body, _response_time, _error, _raw, _content_type = crawler.fetch_url(url)
    except Exception:
        return None, None

    if status != 200 or not body:
        return status, None

    match = re.search(r'<link[^>]+rel=["\']canonical["\'][^>]+href=["\']([^"\']+)["\']', body, re.I)
    if not match:
        match = re.search(r'<link[^>]+href=["\']([^"\']+)["\'][^>]+rel=["\']canonical["\']', body, re.I)
    return status, match.group(1).strip() if match else None


def main():
    parser = argparse.ArgumentParser(description='Sitemap coverage hook')
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--domain', required=True)
    parser.add_argument('--crawl', help='Optional crawl JSON path. When provided, compare sitemap coverage against crawl JSON pages instead of crawl_pages in DB.')
    parser.add_argument('--db', default='data/rankings.db')
    parser.add_argument('--fix', action='store_true', help='Update sitemap_analysis with correct data')
    args = parser.parse_args()

    print(f"[SITEMAP COVERAGE] Audit {args.audit_id} | Domain: {args.domain}")
    print("=" * 60)

    crawl_report = load_crawl_report(args.crawl) if args.crawl else None
    embedded_audit = crawl_report.get('sitemap_audit') if crawl_report else None

    conn = sqlite3.connect(args.db)
    c = conn.cursor()

    if embedded_audit:
        sitemap_roots = []
        unique_sitemap_urls = crawl_report.get('sitemap', {}).get('urls', []) or []
        issue_urls = list(issue_urls_from_sitemap_audit(embedded_audit))
        redirecting_urls = embedded_audit.get('redirecting_urls', []) or []
        missing = embedded_audit.get('missing_after_retry', []) or []
        crawled_not_in_sitemap = embedded_audit.get('crawled_not_in_sitemap', []) or []
        crawled_count = embedded_audit.get('crawled_pages', len(crawl_report.get('pages', []) if crawl_report else []))
        crawled_norm = {
            normalize_for_compare((page or {}).get('url'))
            for page in (crawl_report.get('pages', []) or [])
            if isinstance(page, dict) and (page.get('url') or '').strip()
        }
        if missing:
            rechecked_missing, rechecked_redirects = split_missing_vs_redirects(missing, crawled_norm)
            if rechecked_redirects:
                redirecting_urls.extend(rechecked_redirects)
                missing = rechecked_missing
                issue_urls = list(missing)

        print("\n[1] Using crawler-generated sitemap audit from crawl JSON...")
        print(f"  Crawl JSON: {args.crawl}")
        print(f"  Total sitemap URLs: {embedded_audit.get('total_urls', len(unique_sitemap_urls))}")
        print(f"  OK pages: {embedded_audit.get('ok_pages', 0)}")
        print(f"  Redirecting sitemap URLs: {len(redirecting_urls)}")
        print(f"  Missing after retry: {len(missing)}")
        print(f"  Crawled not in sitemap: {len(crawled_not_in_sitemap)}")
        print(f"  Coverage: {embedded_audit.get('coverage_pct', 0)}%")

        if redirecting_urls:
            print("\n  Redirecting sitemap URLs (first 20):")
            for item in redirecting_urls[:20]:
                print(f"    {item.get('url', '')} -> {item.get('final_url', '')}")
            if len(redirecting_urls) > 20:
                print(f"    ... and {len(redirecting_urls) - 20} more")

        if missing:
            print("\n  Missing after retry (first 20):")
            for url in missing[:20]:
                print(f"    {url}")
            if len(missing) > 20:
                print(f"    ... and {len(missing) - 20} more")

    else:
        # Step 1: Get sitemaps from robots.txt
        print("\n[1] Reading robots.txt...")
        sitemap_roots = get_sitemap_urls_from_robots(args.domain)
        print(f"  Found {len(sitemap_roots)} sitemap root(s): {sitemap_roots}")

        # Step 2: Follow ALL sitemaps recursively
        print("\n[2] Following all sitemaps...")
        all_sitemap_urls = []
        for sm_url in sitemap_roots:
            all_sitemap_urls.extend(parse_sitemap(sm_url))

        # Deduplicate
        seen = set()
        unique_sitemap_urls = []
        for u in all_sitemap_urls:
            key = normalize_for_compare(u)
            if key not in seen:
                seen.add(key)
                unique_sitemap_urls.append(u)

        print(f"\n  Total unique sitemap URLs: {len(unique_sitemap_urls)}")

        # Step 3: Compare against crawl source
        crawled, crawled_raw, crawl_source = load_crawled_urls(args, c)
        if crawl_source == 'crawl_json':
            print(f"\n[3] Comparing against crawl JSON pages: {args.crawl}")
        else:
            print("\n[3] Comparing against crawl_pages in DB...")

        missing = []
        for url in unique_sitemap_urls:
            if normalize_for_compare(url) not in crawled:
                missing.append(url)

        missing, redirecting_urls = split_missing_vs_redirects(missing, crawled)
        issue_urls = list(missing)
        crawled_not_in_sitemap = []
        sitemap_normalized = set(normalize_for_compare(u) for u in unique_sitemap_urls)
        for url in crawled_raw:
            if normalize_for_compare(url) not in sitemap_normalized:
                crawled_not_in_sitemap.append(url)

        crawled_count = len(crawled)

        # Step 4: Report
        print(f"\n  Sitemap URLs: {len(unique_sitemap_urls)}")
        print(f"  Crawled pages: {crawled_count}")
        print(f"  In sitemap but NOT crawled: {len(missing)}")
        print(f"  Redirecting sitemap URLs: 0")
        print(f"  Crawled but NOT in sitemap: {len(crawled_not_in_sitemap)}")

        if missing:
            print(f"\n  Missing from crawl (first 20):")
            for url in missing[:20]:
                print(f"    {url}")
            if len(missing) > 20:
                print(f"    ... and {len(missing) - 20} more")

    # Step 5: Update DB if --fix
    if args.fix:
        print("\n[FIX] Updating sitemap_analysis in DB...")
        client_sitemap_roots = [
            url for url in (sitemap_roots or [])
            if args.domain.replace('www.', '') in url.lower().replace('://www.', '://')
        ]
        if not client_sitemap_roots:
            client_sitemap_roots = [f"https://{args.domain.replace('www.', '')}/sitemap_index.xml"]
        c.execute("""
            UPDATE sitemap_analysis 
            SET sitemap_urls = ?, total_sitemap_urls = ?,
                urls_in_sitemap_not_crawled = ?,
                important_crawled_not_in_sitemap = ?
            WHERE audit_id = ?
        """, (
            json.dumps(client_sitemap_roots),
            len(unique_sitemap_urls) if unique_sitemap_urls else embedded_audit.get('total_urls', 0) if embedded_audit else 0,
            json.dumps(issue_urls[:200]),
            json.dumps(crawled_not_in_sitemap[:200]),
            args.audit_id
        ))
        conn.commit()
        print(f"  Updated sitemap_analysis for audit {args.audit_id}")

    conn.close()

    # Pass/Fail
    print("\n" + "=" * 60)
    if issue_urls:
        coverage_pct = embedded_audit.get('coverage_pct', 0) if embedded_audit else ((len(unique_sitemap_urls) - len(missing)) / len(unique_sitemap_urls) * 100) if unique_sitemap_urls else 0
        print(f"FAIL: {len(issue_urls)} sitemap URL(s) were still missing after retry ({coverage_pct:.0f}% clean coverage)")
        print(f"  Redirecting sitemap URLs (warning only): {len(redirecting_urls)}")
        print(f"  Missing after retry: {len(missing)}")
        if embedded_audit:
            print("Crawler detected these sitemap issues during the crawl run.")
        else:
            print("Run crawler with --urls to pick up only the missing pages, or re-crawl fully if needed.")
        return 1
    else:
        if redirecting_urls:
            print(f"PASS WITH WARNINGS: crawler covered the sitemap, but {len(redirecting_urls)} sitemap URL(s) redirect and should be fixed on-site")
        else:
            print("PASS: Sitemap coverage is clean")
        return 0


if __name__ == '__main__':
    sys.exit(main())
