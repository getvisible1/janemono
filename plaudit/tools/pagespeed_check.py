#!/usr/bin/env python3
"""
PageSpeed Insights API Checker — Google PageSpeed data for SEO audits
Calls Google PageSpeed Insights API, extracts Core Web Vitals + recommendations.
Groups site-wide opportunities, flags critical pages, stores in DB.

Usage: 
  python tools/pagespeed_check.py --crawl <crawl.json> --audit-id N --service-pages-only
  python tools/pagespeed_check.py --crawl <crawl.json> --top 30 --audit-id N --output <client>-pagespeed.json
  python tools/pagespeed_check.py --crawl <crawl.json> --all --audit-id N
  python tools/pagespeed_check.py --crawl <crawl.json> --exact-crawl-list --output tmp/exact-pagespeed.json
  python tools/pagespeed_check.py --url <single-url> --audit-id N

IMPORTANT: Default behavior is --service-pages-only. Blog posts, location pages,
and other non-service pages are EXCLUDED unless --all is explicitly passed.
This prevents wasting API quota on pages that don't matter for the audit.

Version History:
  V1.0  2026-03-23  Initial implementation — PageSpeed Insights API integration
"""

import sys
import json
import argparse
import sqlite3
import os
import time
from datetime import datetime
from pathlib import Path
from collections import defaultdict, Counter
from urllib.parse import urlparse
import requests

# Windows UTF-8 compatibility
sys.stdout.reconfigure(encoding='utf-8')

def load_credentials():
    """Load API credentials from .credentials file"""
    gcp_api_key = None
    cred_path = Path(".credentials")
    
    if cred_path.exists():
        try:
            with open(cred_path, 'r', encoding='utf-8') as f:
                for line in f:
                    if line.strip().startswith('GCP_API_KEY='):
                        gcp_api_key = line.split('=', 1)[1].strip()
                        break
        except Exception as e:
            print(f"[WARN]  Warning: Could not read .credentials file: {e}")
    
    if not gcp_api_key:
        print("[WARN]  Warning: No GCP_API_KEY found in .credentials - using free tier (slower)")
    
    return gcp_api_key

def load_crawl_data(crawl_path):
    """Load and validate crawl JSON data"""
    try:
        with open(crawl_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        if 'pages' not in data:
            raise ValueError("Invalid crawl JSON: missing 'pages' array")
        
        print(f"[OK] Loaded crawl data: {len(data['pages'])} pages")
        return data
    
    except Exception as e:
        print(f"[FAIL] Error loading crawl data: {e}")
        sys.exit(1)

# Service page URL patterns — homepage + core service/practice area pages
SERVICE_PAGE_PATTERNS = [
    '/service', '/treatment', '/procedure', '/practice-area',
    '/legal-service', '/attorney', '/lawyer', '/about',
]

# Patterns that are NOT service pages — explicitly excluded
NON_SERVICE_PATTERNS = [
    '/blog', '/news', '/article', '/post', '/insight',
    '/tag/', '/category/', '/author/', '/page/',
    '/wp-content/', '/wp-admin/', '/feed',
    '/sitemap', '/privacy', '/terms', '/cookie',
]

def is_service_page(url):
    """Determine if a URL is a service/practice-area page worth checking."""
    path = urlparse(url.lower()).path.lower()
    
    # Homepage always included
    if path in ['/', '', '/index.html', '/home']:
        return True
    
    # Explicit exclusions
    if any(term in path for term in NON_SERVICE_PATTERNS):
        return False
    
    # Explicit service page patterns
    if any(term in path for term in SERVICE_PAGE_PATTERNS):
        return True
    
    return False

def prioritize_pages(pages, top_n=None, service_only=True):
    """Prioritize pages for PageSpeed checking.
    
    Default: service_only=True — only homepage + service/practice-area pages.
    Pass service_only=False to include everything (blog, location, etc).
    """
    homepage = []
    service_pages = []
    location_pages = []
    blog_posts = []
    other_pages = []
    
    for page in pages:
        url = page['url'].lower()
        path = urlparse(url).path.lower()
        
        # Homepage detection
        if path in ['/', '', '/index.html', '/home']:
            homepage.append(page)
        # Service pages (common patterns)
        elif any(term in path for term in SERVICE_PAGE_PATTERNS):
            service_pages.append(page)
        # Location pages
        elif any(term in path for term in ['/location', '/office', '/clinic', '/branch', '/contact']):
            location_pages.append(page)
        # Blog posts
        elif any(term in path for term in NON_SERVICE_PATTERNS):
            blog_posts.append(page)
        else:
            other_pages.append(page)
    
    if service_only:
        # ONLY homepage + service pages. Nothing else.
        prioritized = homepage + service_pages
        print(f"[FILTER] Service pages only: {len(prioritized)} pages (skipped {len(location_pages)} location, {len(blog_posts)} blog, {len(other_pages)} other)")
    else:
        # Everything, prioritized
        prioritized = homepage + service_pages + location_pages + other_pages + blog_posts
    
    if top_n:
        prioritized = prioritized[:top_n]
    
    return prioritized

def prioritize_pages_for_audit(pages, audit_id, db_path, top_n=None, service_only=True):
    """Prefer DB-backed page classifications for audit runs.

    Current rule for service-only mode:
    - include homepage/home
    - include page_type=service
    - exclude blog/category/resource/about/contact/terms/utility/etc
    - preserve crawl order
    """
    if not audit_id:
        return prioritize_pages(pages, top_n=top_n, service_only=service_only)

    try:
        conn = sqlite3.connect(db_path)
        cur = conn.cursor()
        rows = cur.execute(
            "SELECT url, page_type FROM page_classifications WHERE audit_id = ?",
            (audit_id,)
        ).fetchall()
        conn.close()

        page_types = {url.lower(): (ptype or '').lower() for url, ptype in rows}
        if not page_types:
            return prioritize_pages(pages, top_n=top_n, service_only=service_only)

        homepage = []
        service_pages = []
        skipped_counts = Counter()

        for page in pages:
            url = page['url']
            page_type = page_types.get(url.lower())
            path = urlparse(url.lower()).path.lower()
            excluded_by_path = any(term in path for term in NON_SERVICE_PATTERNS)

            if page_type in {'home', 'homepage'} or path in ['/', '', '/index.html', '/home']:
                homepage.append(page)
            elif page_type == 'service' and not excluded_by_path:
                service_pages.append(page)
            else:
                reason = f"{page_type or 'unclassified'}"
                if excluded_by_path:
                    reason += '+non_service_path'
                skipped_counts[reason] += 1

        if service_only:
            prioritized = homepage + service_pages
            print(
                f"[FILTER] Service pages only (DB-backed): {len(prioritized)} pages "
                f"(skipped {sum(skipped_counts.values())} non-service)"
            )
        else:
            prioritized = homepage + service_pages + [
                p for p in pages if p not in homepage and p not in service_pages
            ]

        if top_n:
            prioritized = prioritized[:top_n]

        return prioritized

    except Exception as e:
        print(f"[WARN]  Could not use DB-backed page classifications for PageSpeed filtering: {e}")
        return prioritize_pages(pages, top_n=top_n, service_only=service_only)

def call_pagespeed_api(url, strategy='mobile', api_key=None):
    """Call Google PageSpeed Insights API for a single URL"""
    api_url = "[URL_REDACTED]"
    
    params = {
        'url': url,
        'strategy': strategy,
        'category': ['performance', 'accessibility', 'best-practices', 'seo']
    }
    
    if api_key:
        params['key'] = api_key
    
    max_retries = 3
    base_delay = 5
    
    for attempt in range(max_retries):
        try:
            print(f"  API call attempt {attempt + 1}/{max_retries} for {strategy}...")
            response = requests.get(api_url, params=params, timeout=45)
            
            if response.status_code == 200:
                print(f"  [OK] Success ({strategy})")
                return response.json()
            elif response.status_code == 429:
                delay = base_delay * (2 ** attempt)  # Exponential backoff
                print(f"  [WARN]  Rate limited ({strategy}), waiting {delay}s...")
                time.sleep(delay)
                continue
            elif response.status_code == 400:
                print(f"  [FAIL] Bad request for {url} ({strategy}): {response.text[:100]}")
                return None
            else:
                print(f"  [FAIL] API error for {url} ({strategy}): {response.status_code} - {response.text[:100]}")
                return None
                
        except requests.exceptions.Timeout:
            print(f"  [CLOCK] Timeout for {url} ({strategy}) on attempt {attempt + 1}")
            if attempt < max_retries - 1:
                time.sleep(base_delay)
                continue
        except Exception as e:
            print(f"  [FAIL] Request failed for {url} ({strategy}): {e}")
            if attempt < max_retries - 1:
                time.sleep(base_delay)
                continue
    
    print(f"  [FAIL] Failed all {max_retries} attempts for {url} ({strategy})")
    return None

def extract_pagespeed_data(api_response):
    """Extract structured data from PageSpeed Insights API response"""
    if not api_response:
        return None
    
    try:
        lighthouse = api_response['lighthouseResult']
        audits = lighthouse['audits']
        categories = lighthouse['categories']
        
        # Scores (0-1 float, multiply by 100)
        performance = categories['performance']['score'] * 100 if categories['performance']['score'] else 0
        accessibility = categories['accessibility']['score'] * 100 if categories['accessibility']['score'] else 0
        best_practices = categories['best-practices']['score'] * 100 if categories['best-practices']['score'] else 0
        seo = categories['seo']['score'] * 100 if categories['seo']['score'] else 0
        
        # Core Web Vitals from audits (values in milliseconds or ratio)
        lcp_ms = audits.get('largest-contentful-paint', {}).get('numericValue')
        fid_ms = audits.get('max-potential-fid', {}).get('numericValue')  # Fallback for FID
        inp_ms = audits.get('interaction-to-next-paint', {}).get('numericValue')  # New metric replacing FID
        cls = audits.get('cumulative-layout-shift', {}).get('numericValue')
        fcp_ms = audits.get('first-contentful-paint', {}).get('numericValue')
        ttfb_ms = audits.get('server-response-time', {}).get('numericValue')
        si_ms = audits.get('speed-index', {}).get('numericValue')
        tbt_ms = audits.get('total-blocking-time', {}).get('numericValue')
        
        # Use INP if available, otherwise FID
        interaction_delay = inp_ms if inp_ms else fid_ms
        
        # Opportunities (things to fix)
        opportunities = []
        for key, audit in audits.items():
            if audit.get('details', {}).get('type') == 'opportunity':
                savings = audit.get('details', {}).get('overallSavingsMs', 0)
                if savings > 0:
                    opportunities.append({
                        'title': audit['title'],
                        'savings_ms': savings,
                        'details': audit.get('displayValue', '')
                    })
        
        # Sort opportunities by savings potential
        opportunities.sort(key=lambda x: x['savings_ms'], reverse=True)
        
        # Diagnostics (warnings/issues)
        diagnostics = []
        for key, audit in audits.items():
            if (audit.get('details', {}).get('type') == 'diagnostic' or 
                (audit.get('score') is not None and audit['score'] < 1)):
                if audit.get('displayValue') and audit.get('title'):
                    diagnostics.append({
                        'title': audit['title'],
                        'value': audit['displayValue']
                    })
        
        return {
            'performance': round(performance),
            'accessibility': round(accessibility),
            'best_practices': round(best_practices),
            'seo': round(seo),
            'lcp_ms': lcp_ms,
            'fid_ms': interaction_delay,  # FID or INP
            'cls': cls,
            'fcp_ms': fcp_ms,
            'ttfb_ms': ttfb_ms,
            'si_ms': si_ms,
            'tbt_ms': tbt_ms,
            'opportunities': opportunities,
            'diagnostics': diagnostics
        }
        
    except Exception as e:
        print(f"[FAIL] Error extracting data from API response: {e}")
        return None

def analyze_pagespeed_data(pages_data):
    """Analyze site-wide PageSpeed patterns"""
    if not pages_data:
        return {}
    
    # Calculate averages
    mobile_scores = [p['mobile']['performance'] for p in pages_data if p['mobile']]
    desktop_scores = [p['desktop']['performance'] for p in pages_data if p['desktop']]
    
    avg_mobile_perf = sum(mobile_scores) / len(mobile_scores) if mobile_scores else 0
    avg_desktop_perf = sum(desktop_scores) / len(desktop_scores) if desktop_scores else 0
    
    # Core Web Vitals analysis
    lcp_values = [p['mobile']['lcp_ms'] for p in pages_data if p['mobile'] and p['mobile']['lcp_ms']]
    cls_values = [p['mobile']['cls'] for p in pages_data if p['mobile'] and p['mobile']['cls']]
    tbt_values = [p['mobile']['tbt_ms'] for p in pages_data if p['mobile'] and p['mobile']['tbt_ms']]
    
    avg_lcp = sum(lcp_values) / len(lcp_values) if lcp_values else 0
    avg_cls = sum(cls_values) / len(cls_values) if cls_values else 0
    avg_tbt = sum(tbt_values) / len(tbt_values) if tbt_values else 0
    
    # Core Web Vitals pass rate
    cwv_passes = 0
    for page in pages_data:
        if page['mobile']:
            m = page['mobile']
            lcp_pass = m['lcp_ms'] and m['lcp_ms'] <= 2500
            cls_pass = m['cls'] and m['cls'] <= 0.1
            # Note: FID threshold is 100ms, but we use TBT as proxy
            tbt_pass = m['tbt_ms'] and m['tbt_ms'] <= 300  # Conservative threshold
            
            if lcp_pass and cls_pass and tbt_pass:
                cwv_passes += 1
    
    cwv_pass_rate = (cwv_passes / len(pages_data)) * 100 if pages_data else 0
    
    # Critical pages (mobile performance < 50)
    critical_pages = []
    for page in pages_data:
        if page['mobile'] and page['mobile']['performance'] < 50:
            critical_pages.append({
                'url': page['url'],
                'mobile_performance': page['mobile']['performance'],
                'lcp_ms': page['mobile']['lcp_ms'],
                'cls': page['mobile']['cls']
            })
    
    # Group opportunities by frequency
    opportunity_counts = defaultdict(list)
    for page in pages_data:
        if page['mobile'] and page['mobile']['opportunities']:
            for opp in page['mobile']['opportunities']:
                opportunity_counts[opp['title']].append(opp['savings_ms'])
    
    # Site-wide opportunities (appear on >50% of pages)
    site_wide_opportunities = []
    total_pages = len(pages_data)
    
    for title, savings_list in opportunity_counts.items():
        frequency = len(savings_list)
        frequency_pct = (frequency / total_pages) * 100
        
        if frequency_pct >= 50:  # Appears on majority of pages
            avg_savings = sum(savings_list) / len(savings_list)
            site_wide_opportunities.append({
                'title': title,
                'frequency_pct': round(frequency_pct),
                'avg_savings_ms': round(avg_savings),
                'pages_affected': frequency
            })
    
    # Sort by frequency and savings
    site_wide_opportunities.sort(key=lambda x: (x['frequency_pct'], x['avg_savings_ms']), reverse=True)
    
    return {
        'pages_scanned': len(pages_data),
        'avg_mobile_performance': round(avg_mobile_perf),
        'avg_desktop_performance': round(avg_desktop_perf),
        'cwv_pass_rate_pct': round(cwv_pass_rate),
        'avg_lcp_ms': round(avg_lcp),
        'avg_cls': round(avg_cls, 2),
        'avg_tbt_ms': round(avg_tbt),
        'critical_pages': len(critical_pages),
        'critical_pages_list': critical_pages,
        'site_wide_opportunities': site_wide_opportunities,
        'worst_mobile_page': min(mobile_scores) if mobile_scores else 0,
        'best_mobile_page': max(mobile_scores) if mobile_scores else 0
    }

def save_to_database(pages_data, analysis, audit_id, db_path):
    """Save PageSpeed results to database."""
    if not audit_id:
        return True

    conn = None
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()

        print(f"[DB] Replacing PageSpeed rows for audit_id {audit_id}...")
        cursor.execute("DELETE FROM pagespeed_scores WHERE audit_id = ?", (audit_id,))

        inserted = 0
        skipped_empty = 0
        for page in pages_data:
            mobile = page.get('mobile') or {}
            desktop = page.get('desktop') or {}

            has_any_metrics = any([
                mobile.get('performance') is not None,
                desktop.get('performance') is not None,
                mobile.get('lcp_ms') is not None,
                mobile.get('cls') is not None,
                mobile.get('tbt_ms') is not None,
                bool(mobile.get('opportunities')),
            ])
            if not has_any_metrics:
                skipped_empty += 1
                continue

            cursor.execute("""
                INSERT INTO pagespeed_scores (
                    audit_id, url, mobile_performance, desktop_performance,
                    lcp_ms, cls, tbt_ms, opportunities
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                audit_id, page['url'],
                mobile.get('performance'), desktop.get('performance'),
                mobile.get('lcp_ms'), mobile.get('cls'), mobile.get('tbt_ms'),
                json.dumps(mobile.get('opportunities', []))
            ))
            inserted += 1

        conn.commit()
        print(f"[OK] PageSpeed results saved to database (audit_id: {audit_id}, rows: {inserted}, skipped_empty: {skipped_empty})")
        return True

    except Exception as e:
        if conn:
            conn.rollback()
        print(f"[FAIL] Error saving to database: {e}")
        return False

    finally:
        if conn:
            conn.close()

def print_analysis_summary(analysis, pages_data):
    """Print console summary"""
    print(f"\n[ROCKET] PAGESPEED INSIGHTS — {analysis['pages_scanned']} pages scanned")
    print()
    
    print("SITE-WIDE SCORES:")
    print(f"  Mobile Performance: avg {analysis['avg_mobile_performance']}/100 (worst: {analysis['worst_mobile_page']}, best: {analysis['best_mobile_page']})")
    print(f"  Desktop Performance: avg {analysis['avg_desktop_performance']}/100")
    print(f"  Core Web Vitals Pass Rate: {analysis['cwv_pass_rate_pct']}% ({int(analysis['cwv_pass_rate_pct']*analysis['pages_scanned']/100)}/{analysis['pages_scanned']} pages)")
    print()
    
    print("CORE WEB VITALS:")
    lcp_status = "[OK]" if analysis['avg_lcp_ms'] <= 2500 else "[WARN]"
    cls_status = "[OK]" if analysis['avg_cls'] <= 0.1 else "[WARN]"
    tbt_status = "[OK]" if analysis['avg_tbt_ms'] <= 300 else "[WARN]"
    
    print(f"  LCP: avg {analysis['avg_lcp_ms']/1000:.1f}s (threshold: 2.5s) {lcp_status}")
    print(f"  CLS: avg {analysis['avg_cls']} (threshold: 0.1) {cls_status}")
    print(f"  TBT: avg {analysis['avg_tbt_ms']}ms (threshold: 300ms) {tbt_status}")
    print()
    
    if analysis['critical_pages_list']:
        print(f"CRITICAL PAGES (mobile <50): {analysis['critical_pages']}")
        for i, page in enumerate(analysis['critical_pages_list'][:5]):  # Show top 5
            path = urlparse(page['url']).path or "/"
            lcp_info = f", LCP: {page['lcp_ms']/1000:.1f}s" if page['lcp_ms'] else ""
            cls_info = f", CLS: {page['cls']}" if page['cls'] else ""
            print(f"  {i+1}. {path}: {page['mobile_performance']}/100{lcp_info}{cls_info}")
        
        if len(analysis['critical_pages_list']) > 5:
            print(f"  ... and {len(analysis['critical_pages_list'])-5} more")
        print()
    
    if analysis['site_wide_opportunities']:
        print(f"TOP OPPORTUNITIES (site-wide):")
        for i, opp in enumerate(analysis['site_wide_opportunities'][:5]):
            savings_sec = opp['avg_savings_ms'] / 1000
            print(f"  {i+1}. {opp['title']} — found on {opp['pages_affected']}/{analysis['pages_scanned']} pages, avg savings {savings_sec:.1f}s")
        print()
    
    rec_count = len(analysis['site_wide_opportunities']) + analysis['critical_pages']
    print(f"RECOMMENDATIONS GENERATED: {len(analysis['site_wide_opportunities'])} site-wide + {analysis['critical_pages']} critical-page = {rec_count} total")

def main():
    parser = argparse.ArgumentParser(description='PageSpeed Insights API Checker for SEO audits')
    parser.add_argument('--crawl', help='Path to crawl JSON file')
    parser.add_argument('--url', help='Single URL to check')
    parser.add_argument('--top', type=int, help='Optional cap: check top N pages only')
    parser.add_argument('--all', action='store_true', help='Check ALL pages in crawl (overrides --service-pages-only)')
    parser.add_argument('--service-pages-only', action='store_true', default=True, help='Only check homepage + service/practice-area pages (DEFAULT)')
    parser.add_argument('--include-all-types', action='store_true', help='Include blog, location, and other page types')
    parser.add_argument('--exact-crawl-list', action='store_true', help='Use the URLs in the crawl file exactly as provided, without service-page filtering')
    parser.add_argument('--audit-id', type=int, help='Audit ID for database storage')
    parser.add_argument('--output', help='Output JSON file path')
    parser.add_argument('--db', default='data/rankings.db', help='Database path')
    parser.add_argument('--batch-size', type=int, default=20, help='Batch size for rate limiting (default: 20)')
    parser.add_argument('--request-delay', type=int, default=10, help='Seconds to wait between API pulls (default: 10)')
    # Audit framework args
    parser.add_argument('--campaign-id', help='Campaign ID (for audit framework compatibility)')
    parser.add_argument('--client', help='Client name (for audit framework compatibility)')
    
    args = parser.parse_args()
    
    # Validate arguments
    if not args.crawl and not args.url:
        parser.error("Must provide either --crawl or --url")
    
    print("[ROCKET] PageSpeed Insights Checker v1.0")
    print()
    
    # Load API credentials
    api_key = load_credentials()
    
    # Determine pages to check
    pages_to_check = []
    
    if args.url:
        # Single URL mode
        pages_to_check = [{'url': args.url}]
        print(f"Single URL mode: {args.url}")
    else:
        # Crawl mode
        print(f"Analyzing crawl: {args.crawl}")
        crawl_data = load_crawl_data(args.crawl)
        pages = crawl_data['pages']
        
        if args.exact_crawl_list:
            pages_to_check = pages[:args.top] if args.top else pages
            print(f"Checking exact crawl list: {len(pages_to_check)} pages")
        elif args.all:
            pages_to_check = prioritize_pages_for_audit(pages, args.audit_id, args.db, service_only=False)
            print(f"Checking ALL pages: {len(pages_to_check)}")
        elif args.include_all_types:
            pages_to_check = prioritize_pages_for_audit(pages, args.audit_id, args.db, args.top, service_only=False)
            print(f"Checking top {len(pages_to_check)} pages (all types)")
        else:
            # DEFAULT: service pages only
            pages_to_check = prioritize_pages_for_audit(pages, args.audit_id, args.db, args.top, service_only=True)
            print(f"Checking {len(pages_to_check)} service/practice-area pages (default: service-only)")
    
    # Time estimate
    total_requests = len(pages_to_check) * 2  # mobile + desktop
    total_delays = max(0, (len(pages_to_check) * 2) - 1)
    estimated_seconds = total_delays * args.request_delay
    estimated_minutes = estimated_seconds / 60
    
    print(f"[TIME]  PageSpeed check: {len(pages_to_check)} pages × 2 strategies = {total_requests} requests")
    print(f"[TIME]  Request delay: {args.request_delay}s between API pulls")
    print(f"[TIME]  Estimated time: ~{estimated_seconds}s (~{estimated_minutes:.1f} minutes) plus API response time")
    print("Running...\n")
    
    # Process pages
    pages_data = []
    start_time = time.time()
    
    for i, page in enumerate(pages_to_check, 1):
        url = page['url']
        path = urlparse(url).path or '/'
        print(f"\n[{i}/{len(pages_to_check)}] {path}")
        
        # Mobile check
        mobile_response = call_pagespeed_api(url, 'mobile', api_key)
        mobile_data = extract_pagespeed_data(mobile_response)
        
        # Rate limiting between strategy calls
        time.sleep(args.request_delay)
        
        # Desktop check  
        desktop_response = call_pagespeed_api(url, 'desktop', api_key)
        desktop_data = extract_pagespeed_data(desktop_response)
        
        page_result = {
            'url': url,
            'mobile': mobile_data,
            'desktop': desktop_data
        }
        pages_data.append(page_result)
        
        # Show progress
        mobile_score = mobile_data['performance'] if mobile_data else 'failed'
        desktop_score = desktop_data['performance'] if desktop_data else 'failed'
        print(f"  [MOBILE] Mobile: {mobile_score}/100 | 🖥️  Desktop: {desktop_score}/100")
        
        # Time estimate
        elapsed = time.time() - start_time
        avg_time_per_page = elapsed / i
        remaining_pages = len(pages_to_check) - i
        eta_seconds = remaining_pages * avg_time_per_page
        eta_minutes = eta_seconds / 60
        
        if remaining_pages > 0:
            print(f"  [TIME]  ETA: {eta_minutes:.1f} minutes ({remaining_pages} pages remaining)")
        
        # Rate limiting between pages
        time.sleep(args.request_delay)
        
        # Batch processing: pause after every batch_size pages
        if i % args.batch_size == 0 and i < len(pages_to_check):
            print(f"⏸️ Batch complete. Pausing 10s for rate limiting...")
            time.sleep(10)
    
    # Analyze results
    analysis = analyze_pagespeed_data(pages_data)
    
    # Save to database first so audit state is durable before optional file export.
    if args.audit_id:
        db_saved = save_to_database(pages_data, analysis, args.audit_id, args.db)
        if not db_saved:
            emit_summary('pagespeed_check', args.audit_id, 0, status='error', error='db_save_failed')
            raise SystemExit(1)

    # Save to JSON if specified
    if args.output:
        output_data = {
            'scan_date': datetime.now().isoformat(),
            'pages_data': pages_data,
            'analysis': analysis
        }

        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        with open(args.output, 'w', encoding='utf-8') as f:
            json.dump(output_data, f, indent=2, ensure_ascii=False)

        print(f"[OK] Results saved to: {args.output}")

    # Print summary
    print_analysis_summary(analysis, pages_data)

    # Emit audit framework summary if audit_id provided
    if args.audit_id:
        rows_inserted = len(pages_data)
        emit_summary('pagespeed_check', args.audit_id, rows_inserted)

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

if __name__ == "__main__":
    main()
