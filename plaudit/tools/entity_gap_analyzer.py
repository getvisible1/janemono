#!/usr/bin/env python3
"""
Entity Gap Analyzer — Run competitive entity analysis on audit pages
and store gaps in rankings.db for implementation guide integration.

Also includes --internal mode for analyzing a client's own pages:
primary entity detection, cannibalization checking, and page focus scoring.

Usage:
  # Competitive analysis (existing mode):
  python tools/entity_gap_analyzer.py --audit-id 4 --db data/rankings.db
  python tools/entity_gap_analyzer.py --audit-id 4 --competitor-urls [URL_REDACTED] [URL_REDACTED]

  # Internal analysis (new mode):
  python tools/entity_gap_analyzer.py --campaign 1224813 --internal
  python tools/entity_gap_analyzer.py --campaign 1224813 --internal --crawl clients/attic-projects/crawls/[REDACTED_NAME]company-com-crawl.json

  # Fallback: PageRank top 30% (no audit):
  python tools/entity_gap_analyzer.py --crawl clients/rainmaking-crawl.json --pagerank clients/rainmaking-pagerank.json --competitor-urls [URL_REDACTED]

Output: Stores entity gaps in entity_gaps table (rankings.db).
Internal mode: Stores page focus data in entity_page_focus and entity_cannibalization tables.
"""

import argparse
import json
import os
import re
import sqlite3
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path

# Add tools/ to path for entity_analyzer import
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from entity_analyzer import load_api_keys as _load_api_keys_v4, analyze_single_v4 as _analyze_single_v4, load_crawl_text_index
from refresh_priority_url_inspections import _append_top_blog_pages, _is_archive_like

WORKSPACE = Path(__file__).resolve().parent.parent
if str(WORKSPACE) not in sys.path:
    sys.path.insert(0, str(WORKSPACE))

from tools.implementation_framework.payload_enricher import _load_page_list  # noqa: E402

def load_api_keys():
    """Load API keys and return as dict for backward compat."""
    try:
        return _load_api_keys_v4()
    except SystemExit:
        return {}

load_api_key = [REDACTED]

ANALYSIS_CACHE = {}


def analyze_single(api_keys, url):
    """Wrapper: adapt old (api_key, url) signature to v4 (gcp_key, openai_key, url)."""
    cache_key = url.rstrip('/')
    if cache_key in ANALYSIS_CACHE:
        print(f"  [CACHE] Reusing V4 entity scan for {url}")
        return ANALYSIS_CACHE[cache_key]

    if isinstance(api_keys, tuple) and len(api_keys) >= 3:
        gcp_key, openai_key, textrazor_key = api_keys[:3]
    elif isinstance(api_keys, tuple) and len(api_keys) == 2:
        gcp_key, openai_key = api_keys
        textrazor_key = None
    elif isinstance(api_keys, dict):
        gcp_key = api_keys.get('gcp', api_keys.get('GCP_API_KEY', ''))
        openai_key = api_keys.get('openai', api_keys.get('OPENAI_API_KEY', ''))
        textrazor_key = api_keys.get('textrazor', api_keys.get('TEXTRAZOR_API_KEY', None))
    else:
        # If single string passed, assume it's the GCP key (old behavior)
        gcp_key = api_keys
        openai_key = ''
        textrazor_key = None
    result = _analyze_single_v4(gcp_key, openai_key, url, entity_provider='combined' if textrazor_key else 'gcp', textrazor_key=textrazor_key)
    if result:
        ANALYSIS_CACHE[cache_key] = result
    return result

def _entity_key(entity):
    """Normalize entity names for V4 competitive comparison."""
    name = (entity.get('entity') or entity.get('name') or '').strip().lower()
    name = re.sub(r'\s+', ' ', name)
    return name


def _entity_count(entity):
    try:
        return int(entity.get('count') or entity.get('mention_count') or 0)
    except Exception:
        return 0


def _entity_relevance(entity):
    value = entity.get('relevance_pct', entity.get('relevance', 0))
    if isinstance(value, str):
        value = value.replace('%', '').strip()
    try:
        return float(value or 0)
    except Exception:
        return 0.0


def _summarize_entities(result):
    summary = {}
    for entity in (result or {}).get('entities', []) or []:
        key = _entity_key(entity)
        if not key:
            continue
        existing = summary.get(key)
        row = {
            'entity': entity.get('entity') or entity.get('name') or '',
            'type': entity.get('type') or 'Thing',
            'count': _entity_count(entity),
            'relevance_pct': _entity_relevance(entity),
            'wikipedia_url': entity.get('wikipedia_url') or entity.get('wiki_url') or '',
            'related_words': entity.get('related_words') or '',
        }
        if existing:
            existing['count'] += row['count']
            existing['relevance_pct'] = max(existing['relevance_pct'], row['relevance_pct'])
            if not existing.get('wikipedia_url'):
                existing['wikipedia_url'] = row['wikipedia_url']
            if not existing.get('related_words'):
                existing['related_words'] = row['related_words']
        else:
            summary[key] = row
    return summary


def _compare_entity_density(target_result, competitor_results):
    """Build legacy entity_comparison rows from V4 single-page entity scans."""
    target = _summarize_entities(target_result)
    competitor_maps = [_summarize_entities(r) for r in competitor_results if r]
    competitor_count = len(competitor_maps)
    if not competitor_count:
        return None

    all_keys = set(target)
    for cmap in competitor_maps:
        all_keys.update(cmap)

    rows = []
    for key in sorted(all_keys):
        target_row = target.get(key, {})
        comp_rows = [cmap[key] for cmap in competitor_maps if key in cmap]
        found_in = len(comp_rows)
        comp_avg_count = sum(r['count'] for r in comp_rows) / competitor_count
        comp_max_count = max((r['count'] for r in comp_rows), default=0)
        comp_avg_rel = sum(r['relevance_pct'] for r in comp_rows) / competitor_count
        target_count = target_row.get('count', 0)
        target_rel = target_row.get('relevance_pct', 0.0)

        consensus_needed = 2 if competitor_count >= 3 else 1
        if target_count > 0 and found_in == 0:
            gap_type = 'target_unique'
        elif target_count == 0 and found_in and found_in < consensus_needed:
            gap_type = 'competitor_unique'
        elif target_count == 0 and found_in:
            gap_type = 'missing'
        elif found_in >= consensus_needed and target_count < comp_avg_count * 0.6:
            gap_type = 'under'
        elif found_in and target_count > max(comp_avg_count * 1.75, comp_max_count + 1):
            gap_type = 'over'
        else:
            gap_type = 'even'

        source_row = target_row or (comp_rows[0] if comp_rows else {})
        rows.append({
            'entity': source_row.get('entity') or key.title(),
            'type': source_row.get('type') or 'Thing',
            'gap_type': gap_type,
            'target_count': target_count,
            'competitor_avg_count': round(comp_avg_count, 2),
            'competitor_max_count': comp_max_count,
            'target_relevance': round(target_rel, 2),
            'competitor_avg_relevance': round(comp_avg_rel, 2),
            'delta': round(target_count - comp_avg_count, 2),
            'found_in_competitors': found_in,
            'wikipedia_url': source_row.get('wikipedia_url') or '',
            'related_words': source_row.get('related_words') or '',
        })

    priority = {'missing': 0, 'under': 1, 'over': 2, 'even': 3, 'target_unique': 4, 'competitor_unique': 5}
    rows.sort(key=lambda r: (priority.get(r['gap_type'], 9), -r['competitor_avg_count'], -r['competitor_avg_relevance'], r['entity'].lower()))
    return {
        'entity_comparison': rows,
        'summary': {
            'missing': sum(1 for r in rows if r['gap_type'] == 'missing'),
            'under': sum(1 for r in rows if r['gap_type'] == 'under'),
            'over': sum(1 for r in rows if r['gap_type'] == 'over'),
            'even': sum(1 for r in rows if r['gap_type'] == 'even'),
            'target_unique': sum(1 for r in rows if r['gap_type'] == 'target_unique'),
            'competitor_unique': sum(1 for r in rows if r['gap_type'] == 'competitor_unique'),
            'competitors_analyzed': competitor_count,
        }
    }


def analyze_competitive(api_key, target_url, competitor_urls):
    """Run V4 single-page scans for target + competitors and compare entity density."""
    print(f"  [V4] Competitive entity density scan: target + {len(competitor_urls)} competitors")
    target_result = analyze_single(api_key, target_url)
    if not target_result:
        print("  [FAIL] Target V4 entity scan returned no result")
        return None

    competitor_results = []
    for competitor_url in competitor_urls:
        try:
            result = analyze_single(api_key, competitor_url)
            if result:
                competitor_results.append(result)
                print(f"    [OK] Competitor entities: {competitor_url} ({len(result.get('entities', []) or [])})")
            else:
                print(f"    [WARN] No competitor entity result: {competitor_url}")
        except Exception as e:
            print(f"    [WARN] Competitor entity scan failed for {competitor_url}: {e}")

    return _compare_entity_density(target_result, competitor_results)

sys.stdout.reconfigure(encoding='utf-8')

# URL patterns to exclude from fallback page selection
EXCLUDE_PATTERNS = ['/blog/', '/news/', '/tag/', '/category/', '/author/', '/wp-content/', '/feed/',
                    '/cart/', '/checkout/', '/my-account/', '/wp-admin/', '/wp-json/',
                    '/privacy-policy/', '/terms', '/sitemap', '/404', '/search']

import requests as _requests
_requests.packages.urllib3.disable_warnings()


def resolve_url(url):
    """Check if a URL redirects. Returns (final_url, was_redirect).
    
    RULE (March 17, 2026): Never analyze the source URL if it redirects.
    Only analyze the final destination. This prevents duplicate analysis
    when multiple URLs (e.g. /locations/x/ and /services/x/) point to
    the same page.
    """
    try:
        r = _requests.head(url, allow_redirects=True, verify=False, timeout=10,
                          headers={'User-Agent': 'Mozilla/5.0 (compatible; [REDACTED_NAME]-SEO/1.0)'})
        final = r.url.rstrip('/')
        original = url.rstrip('/')
        was_redirect = (final != original)
        return r.url, was_redirect
    except Exception as e:
        # If HEAD fails, return original URL
        return url, False


def deduplicate_pages(pages):
    """Resolve redirects and deduplicate pages to their final destination URLs.
    
    Returns list of unique final URLs + a map of original→final for logging.
    """
    seen_finals = {}  # final_url → original_url (first one wins)
    redirect_map = {}  # original → final (only for redirected ones)
    
    for url in pages:
        final_url, was_redirect = resolve_url(url)
        final_norm = final_url.rstrip('/')
        
        if was_redirect:
            redirect_map[url] = final_url
            print(f"  [REDIRECT] {url} → {final_url}")
        
        if final_norm not in seen_finals:
            seen_finals[final_norm] = final_url
        else:
            print(f"  [DEDUP] {url} → already queued as {seen_finals[final_norm]}")
    
    return list(seen_finals.values()), redirect_map


def get_audit_pages(db_path, audit_id, include_all_pages=False, url_filter=None, top_blogs=10):
    """Get scoped audit pages: homepage + service/core pages + top blogs by default."""
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    page_rows = _load_page_list(c, audit_id, url_filter, include_all_pages)
    if not include_all_pages and not url_filter:
        page_rows = _append_top_blog_pages(c, audit_id, page_rows, top_blogs)
    conn.close()

    urls = []
    seen = set()
    for url, _ in page_rows:
        if not url or url in seen:
            continue
        if not include_all_pages and not url_filter and _is_archive_like(url):
            continue
        urls.append(url)
        seen.add(url)
    return urls


def get_pagerank_top_pages(pr_path, top_pct=0.30):
    """Get top X% pages by PageRank score, excluding blog/utility pages."""
    with open(pr_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    pages = data.get('pages', [])
    if not pages:
        return []
    
    # Sort by pagerank descending
    pages.sort(key=lambda p: p.get('pagerank', 0), reverse=True)
    
    # Take top X%
    cutoff = max(1, int(len(pages) * top_pct))
    top_pages = pages[:cutoff]
    
    # Filter out excluded patterns
    filtered = []
    for p in top_pages:
        url = p.get('url', '')
        if not any(pat in url.lower() for pat in EXCLUDE_PATTERNS):
            filtered.append(url)
    
    return filtered


def get_serp_competitors(db_path, audit_id, page_url):
    """Get competitor/reference URLs for entity comparison.

    Priority order:
    1. Service-page-only matches from competitor_service_matcher.py.
    2. Existing/manual SERP competitor rows.

    Matched pages are suggestion-grade reference inputs, not a hard ranking signal.
    """
    try:
        conn = sqlite3.connect(db_path)
        c = conn.cursor()

        results = []
        try:
            c.execute(
                """
                SELECT competitor_url
                FROM competitor_page_matches
                WHERE audit_id=?
                  AND client_url IN (?, ?)
                  AND confidence IN ('high','medium')
                ORDER BY CASE confidence WHEN 'high' THEN 0 WHEN 'medium' THEN 1 ELSE 2 END,
                         match_score DESC,
                         source_position ASC
                LIMIT 4
                """,
                (audit_id, page_url, page_url.rstrip('/')),
            )
            results = [r[0] for r in c.fetchall() if r[0]]
            if results:
                conn.close()
                return results
        except Exception:
            # Table may not exist yet; fall back to legacy competitor sources.
            results = []

        normalized = page_url.rstrip('/')
        is_homepage = normalized.endswith('://www.unlocklegal.com') or normalized.endswith('://unlocklegal.com') or normalized.count('/') <= 2
        if is_homepage:
            c.execute(
                "SELECT competitor_url FROM competitor_serp WHERE audit_id=? AND target_keyword='MANUAL_ENTITY_GAP_COMPETITOR' ORDER BY CAST(position AS INTEGER) ASC LIMIT 4",
                (audit_id,),
            )
            manual_results = [r[0] for r in c.fetchall() if r[0]]
            if manual_results:
                conn.close()
                return manual_results

        try:
            c.execute("SELECT competitor_url FROM serp_competitors WHERE page_url=? LIMIT 4", (page_url,))
            results = [r[0] for r in c.fetchall() if r[0]]
        except Exception:
            results = []

        if not results:
            slug = page_url.rstrip('/').split('/')[-1]
            if slug:
                try:
                    c.execute("SELECT competitor_url FROM serp_competitors WHERE page_url LIKE ? LIMIT 4", (f'%{slug}%',))
                    results = [r[0] for r in c.fetchall() if r[0]]
                except Exception:
                    results = []

        conn.close()
        return results
    except Exception:
        return []


def store_page_entities(db_path, audit_id, page_url, single_result, run_id, scan_date):
    """Store the target page's own entity profile in page_entities table."""
    if not single_result or 'entities' not in single_result:
        return 0
    
    conn = sqlite3.connect(db_path)
    stored = 0
    word_count = single_result.get('word_count', 0)
    
    for entity in single_result['entities']:
        try:
            conn.execute("""
                INSERT INTO page_entities 
                (run_id, scan_date, audit_id, page_url, entity_name, entity_type,
                 mention_count, relevance_pct, wikipedia_url, mid, related_words, word_count, analyzer_version)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                run_id, scan_date, audit_id, page_url,
                entity.get('entity', ''),
                entity.get('type', 'Thing'),
                entity.get('count', 0),
                entity.get('relevance_pct', 0),
                entity.get('wikipedia_url', ''),
                entity.get('mid', ''),
                entity.get('related_words', ''),
                word_count,
                'v1'
            ))
            stored += 1
        except Exception as e:
            print(f"  [WARN] Failed to store page entity '{entity.get('entity', '')}': {e}")
    
    conn.commit()
    conn.close()
    return stored


def store_entity_gaps(db_path, audit_id, page_url, comparison_data, run_id, scan_date, competitor_urls_str):
    """Store ALL entities (missing, under, over, even) in entity_gaps table with run versioning."""
    if not comparison_data or 'entity_comparison' not in comparison_data:
        return 0
    
    conn = sqlite3.connect(db_path)
    stored = 0
    
    for entity in comparison_data['entity_comparison']:
        
        try:
            conn.execute("""
                INSERT INTO entity_gaps 
                (run_id, scan_date, audit_id, page_url, entity_name, entity_type, gap_type,
                 target_count, competitor_avg_count, competitor_max_count,
                 target_relevance, competitor_avg_relevance, delta,
                 found_in_competitors, wikipedia_url, related_words, competitor_urls)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                run_id, scan_date,
                audit_id, page_url,
                entity.get('entity', ''),
                entity.get('type', 'Thing'),
                entity.get('gap_type', 'unknown'),
                entity.get('target_count', 0),
                entity.get('competitor_avg_count', 0),
                entity.get('competitor_max_count', 0),
                entity.get('target_relevance', 0),
                entity.get('competitor_avg_relevance', 0),
                entity.get('delta', 0),
                entity.get('found_in_competitors', 0),
                entity.get('wikipedia_url', ''),
                entity.get('related_words', ''),
                competitor_urls_str
            ))
            stored += 1
        except Exception as e:
            print(f"  [WARN] Failed to store entity '{entity.get('entity', '')}': {e}")
    
    conn.commit()
    conn.close()
    return stored


def get_campaign_pages(db_path, campaign_id):
    """Get all pages for a campaign from rankings table (filtering out non-service URLs)."""
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    # Get distinct page URLs from rankings table for this campaign
    c.execute("""
        SELECT DISTINCT r.google_url 
        FROM rankings r
        JOIN keywords k ON r.keyword_id = k.id
        WHERE k.campaign_id=? AND r.google_url IS NOT NULL AND r.google_url != ''
    """, (campaign_id,))
    
    urls = []
    for row in c.fetchall():
        url = row[0]
        # Filter out excluded patterns (same as existing logic)
        if not any(pat in url.lower() for pat in EXCLUDE_PATTERNS):
            urls.append(url)
    
    conn.close()
    return urls


def get_page_entities_from_db(db_path, page_urls):
    """Get existing entity data from page_entities table."""
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    
    # Create placeholder for IN query
    placeholders = ','.join(['?' for _ in page_urls])
    query = f"""
        SELECT page_url, entity_name, entity_type, relevance_pct
        FROM page_entities 
        WHERE page_url IN ({placeholders})
        ORDER BY page_url, relevance_pct DESC
    """
    
    c.execute(query, page_urls)
    results = c.fetchall()
    conn.close()
    
    # Group by page URL
    page_entities = {}
    for url, entity, entity_type, relevance in results:
        if url not in page_entities:
            page_entities[url] = []
        page_entities[url].append({
            'entity': entity,
            'type': entity_type,
            'relevance_pct': relevance
        })
    
    return page_entities


def get_page_text_from_crawl(crawl_path, url):
    """Extract page text content from crawl JSON."""
    if not crawl_path or not os.path.exists(crawl_path):
        return ""
    
    with open(crawl_path, 'r', encoding='utf-8') as f:
        crawl_data = json.load(f)
    
    # Find the page in crawl data
    for page in crawl_data.get('pages', []):
        page_url = page.get('url', '')
        final_url = page.get('final_url', '')
        
        # Match either URL or final URL (accounting for redirects)
        if (page_url.rstrip('/') == url.rstrip('/') or 
            final_url.rstrip('/') == url.rstrip('/') or
            page_url == url or final_url == url):
            
            text_parts = []
            
            # Get direct paragraphs (list of strings)
            for para in page.get('paragraphs', []):
                if isinstance(para, str) and para.strip():
                    text_parts.append(para.strip())
            
            # Get sections (list of dicts with h2 + paragraphs)
            for section in page.get('sections', []):
                if isinstance(section, dict):
                    # Add section heading
                    if section.get('h2') and section['h2'] != '__intro__':
                        text_parts.append(section['h2'])
                    
                    # Add section paragraphs
                    for para in section.get('paragraphs', []):
                        if isinstance(para, str) and para.strip():
                            text_parts.append(para.strip())
            
            return ' '.join(text_parts)
    
    return ""


def detect_primary_entity(entities):
    """Detect primary entity from entity list (highest salience SERVICE entity)."""
    service_entities = []
    location_entities = []
    
    # Location types that should be considered location modifiers
    location_types = ['LOCATION', 'OTHER', 'ADDRESS']
    generic_terms = {'home', 'cost', 'company', 'service', 'work', 'business', 'page', 'website', 'site'}
    
    for entity in entities:
        entity_name = entity['entity'].lower()
        entity_type = entity.get('type', 'OTHER')
        relevance = entity.get('relevance_pct', 0)
        
        # Skip very generic terms
        if entity_name in generic_terms:
            continue
            
        if entity_type in location_types:
            location_entities.append(entity)
        else:
            service_entities.append(entity)
    
    # Find primary entity (highest salience service entity)
    primary_entity = None
    if service_entities:
        primary_entity = max(service_entities, key=lambda x: x.get('relevance_pct', 0))
    
    # Find location modifier (highest salience location entity)
    location_modifier = None
    if location_entities:
        location_modifier = max(location_entities, key=lambda x: x.get('relevance_pct', 0))
    
    return primary_entity, location_modifier


def extract_location_from_url(url):
    """Extract location from URL path (e.g., /orange-county/, /seattle/)."""
    # Common location patterns in URLs
    location_patterns = [
        r'/([a-z-]+(?:county|city|beach|valley|hills|heights))[/-]',
        r'/([a-z-]+(?:angeles|diego|francisco|antonio|jose))[/-]',
        r'/(seattle|everett|kent|tacoma|bellevue|spokane)[/-]',
        r'/(orange-county|los-angeles|san-diego|san-francisco)[/-]',
        r'/([a-z]{2,15})[/-]'  # Generic city-like patterns
    ]
    
    url_lower = url.lower()
    for pattern in location_patterns:
        match = re.search(pattern, url_lower)
        if match:
            location = match.group(1).replace('-', ' ').title()
            return location
    
    return None


def calculate_focus_score(entities):
    """Calculate page focus score based on entity salience distribution."""
    if not entities:
        return 1, 'diluted'
    
    # Sort by relevance descending
    sorted_entities = sorted(entities, key=lambda x: x.get('relevance_pct', 0), reverse=True)
    
    top_relevance = sorted_entities[0].get('relevance_pct', 0) / 100.0  # Convert to decimal
    second_relevance = sorted_entities[1].get('relevance_pct', 0) / 100.0 if len(sorted_entities) > 1 else 0
    
    # Count entities above 15% salience
    high_salience_count = len([e for e in sorted_entities if e.get('relevance_pct', 0) / 100.0 > 0.15])
    
    # Determine focus level
    if top_relevance > 0.3 and second_relevance < 0.15:
        return 3, 'focused'
    elif top_relevance > 0.2 and second_relevance <= 0.15:
        return 3, 'focused'
    elif top_relevance > 0.2 and high_salience_count <= 2:
        return 2, 'moderate'
    elif high_salience_count >= 3:
        return 1, 'diluted'
    else:
        return 2, 'moderate'


def analyze_content_completeness(text_content):
    """Analyze Who/What/When/Why/How content completeness."""
    text_lower = text_content.lower()
    
    completeness = {
        'who': 0, 'what': 0, 'when': 0, 'why': 0, 'how': 0
    }
    
    # WHO: brand, company, team, credentials patterns
    who_patterns = [
        r'\b(our team|we |company|licensed|certified|credentials|experience)\b',
        r'\b(years of|established|founded|serving|family owned)\b'
    ]
    for pattern in who_patterns:
        if re.search(pattern, text_lower):
            completeness['who'] = 1
            break
    
    # WHAT: service description, includes, provides
    what_patterns = [
        r'\b(includes|provides|services|what you get|we offer)\b',
        r'\b(installation|repair|maintenance|inspection|cleaning)\b'
    ]
    for pattern in what_patterns:
        if re.search(pattern, text_lower):
            completeness['what'] = 1
            break
    
    # WHEN: timing signals, symptoms, signs
    when_patterns = [
        r'\b(signs|symptoms|if you notice|schedule|timing|seasonal)\b',
        r'\b(how often|when to|time for|emergency)\b'
    ]
    for pattern in when_patterns:
        if re.search(pattern, text_lower):
            completeness['when'] = 1
            break
    
    # WHY: benefits, risks, important, matters
    why_patterns = [
        r'\b(benefits|risks|important|matters|prevent|save money|roi)\b',
        r'\b(health|safety|efficiency|energy|protect)\b'
    ]
    for pattern in why_patterns:
        if re.search(pattern, text_lower):
            completeness['why'] = 1
            break
    
    # HOW: process, steps, methodology
    how_patterns = [
        r'\b(process|steps|how it works|methodology|what to expect)\b',
        r'\b(first we|then we|next|finally|step by step)\b'
    ]
    for pattern in how_patterns:
        if re.search(pattern, text_lower):
            completeness['how'] = 1
            break
    
    total_score = sum(completeness.values())
    return completeness, total_score


def store_page_focus_data(db_path, campaign_id, page_data, scan_date):
    """Store page focus analysis in entity_page_focus table."""
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    
    for data in page_data:
        try:
            c.execute("""
                INSERT INTO entity_page_focus 
                (campaign_id, url, primary_entity, primary_salience, location_modifier,
                 focus_score, focus_label, content_who, content_what, content_when,
                 content_why, content_how, content_completeness, scan_date)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                campaign_id, data['url'], data.get('primary_entity'),
                data.get('primary_salience', 0), data.get('location_modifier'),
                data.get('focus_score', 1), data.get('focus_label', 'diluted'),
                data.get('content_who', 0), data.get('content_what', 0), 
                data.get('content_when', 0), data.get('content_why', 0),
                data.get('content_how', 0), data.get('content_completeness', 0),
                scan_date
            ))
        except Exception as e:
            print(f"  [WARN] Failed to store page focus data for {data['url']}: {e}", flush=True)
    
    conn.commit()
    conn.close()


def detect_cannibalization(page_data):
    """Detect entity cannibalization between pages."""
    cannibalization_issues = []
    
    # Group pages by primary entity
    entity_groups = {}
    for page in page_data:
        primary_entity = page.get('primary_entity')
        if not primary_entity:
            continue
        
        if primary_entity not in entity_groups:
            entity_groups[primary_entity] = []
        entity_groups[primary_entity].append(page)
    
    # Check each group for cannibalization
    for entity_name, pages in entity_groups.items():
        if len(pages) < 2:
            continue
        
        # Check all pairs within this entity group
        for i, page_a in enumerate(pages):
            for page_b in pages[i+1:]:
                location_a = page_a.get('location_modifier') or page_a.get('url_location')
                location_b = page_b.get('location_modifier') or page_b.get('url_location')
                
                # Determine cannibalization type
                cannibalization_type = None
                severity = None
                recommendation = None
                
                if location_a == location_b and location_a is not None:
                    # Same location = cannibalization
                    cannibalization_type = 'same_location'
                    severity = 'critical'
                    recommendation = f"Consolidate or differentiate pages - both target {entity_name} + {location_a}"
                elif location_a is None and location_b is None:
                    # No location on either = cannibalization  
                    cannibalization_type = 'no_location'
                    severity = 'critical'
                    recommendation = f"Add location qualifiers or consolidate - both target generic {entity_name}"
                elif (location_a is None and location_b is not None) or (location_a is not None and location_b is None):
                    # Mixed location targeting = potential issue
                    cannibalization_type = 'cross_location'
                    severity = 'warning'
                    recommendation = f"Add location to generic page or consolidate with location-specific page"
                
                if cannibalization_type:
                    cannibalization_issues.append({
                        'primary_entity': entity_name,
                        'page_a_url': page_a['url'],
                        'page_a_salience': page_a.get('primary_salience', 0),
                        'page_b_url': page_b['url'], 
                        'page_b_salience': page_b.get('primary_salience', 0),
                        'location': location_a or location_b or 'None',
                        'cannibalization_type': cannibalization_type,
                        'severity': severity,
                        'recommendation': recommendation
                    })
    
    return cannibalization_issues


def store_cannibalization_data(db_path, campaign_id, cannibalization_issues, scan_date):
    """Store cannibalization issues in entity_cannibalization table."""
    if not cannibalization_issues:
        return
        
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    
    for issue in cannibalization_issues:
        try:
            c.execute("""
                INSERT INTO entity_cannibalization
                (campaign_id, primary_entity, page_a_url, page_a_salience,
                 page_b_url, page_b_salience, location, cannibalization_type,
                 severity, recommendation, scan_date)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                campaign_id, issue['primary_entity'], issue['page_a_url'],
                issue['page_a_salience'], issue['page_b_url'], issue['page_b_salience'],
                issue['location'], issue['cannibalization_type'], issue['severity'],
                issue['recommendation'], scan_date
            ))
        except Exception as e:
            print(f"  [WARN] Failed to store cannibalization issue: {e}", flush=True)
    
    conn.commit()
    conn.close()


def run_internal_analysis(campaign_id, crawl_path, db_path, api_key):
    """Run internal entity analysis on campaign pages."""
    scan_date = datetime.now().strftime('%Y-%m-%d')
    print(f"=== INTERNAL ENTITY ANALYSIS ===", flush=True)
    print(f"Campaign: {campaign_id} | Scan Date: {scan_date}", flush=True)
    
    # Get pages for this campaign
    print(f"\nGetting pages for campaign {campaign_id}...", flush=True)
    page_urls = get_campaign_pages(db_path, campaign_id)
    print(f"Found {len(page_urls)} pages from rankings table", flush=True)
    
    # Fallback: if few pages found and crawl data available, use crawl URLs
    if len(page_urls) < 10 and crawl_path:
        print(f"  Few pages from rankings — falling back to crawl data...", flush=True)
        try:
            import json as _json
            with open(crawl_path, 'r', encoding='utf-8') as _f:
                crawl_data = _json.load(_f)
            crawl_urls = []
            for page in crawl_data.get('pages', []):
                url = page.get('url', '')
                if url and not any(pat in url.lower() for pat in EXCLUDE_PATTERNS):
                    # Only include pages with meaningful content (skip thin pages)
                    if page.get('word_count', 0) > 100:
                        crawl_urls.append(url)
            # Merge: keep ranking URLs + add crawl URLs not already present
            existing = set(page_urls)
            for u in crawl_urls:
                if u not in existing:
                    page_urls.append(u)
                    existing.add(u)
            print(f"  After crawl fallback: {len(page_urls)} pages", flush=True)
        except Exception as e:
            print(f"  Crawl fallback failed: {e}", flush=True)
    
    if not page_urls:
        print("ERROR: No pages found for this campaign", flush=True)
        return
    
    # Check if we have existing entity data
    print(f"\nChecking for existing entity data...", flush=True)
    existing_entities = get_page_entities_from_db(db_path, page_urls)
    
    page_data = []
    needs_api_analysis = []
    
    for url in page_urls:
        if url in existing_entities:
            print(f"  Using existing data for: {url}", flush=True)
            entities = existing_entities[url]
        else:
            print(f"  Need fresh analysis for: {url}", flush=True)
            needs_api_analysis.append(url)
            continue
        
        # Analyze this page
        primary_entity, location_modifier = detect_primary_entity(entities)
        url_location = extract_location_from_url(url)
        focus_score, focus_label = calculate_focus_score(entities)
        
        # Get page text for content analysis
        page_text = get_page_text_from_crawl(crawl_path, url)
        content_analysis, content_completeness = analyze_content_completeness(page_text)
        
        page_info = {
            'url': url,
            'primary_entity': primary_entity['entity'] if primary_entity else None,
            'primary_salience': primary_entity['relevance_pct'] / 100.0 if primary_entity else 0,
            'location_modifier': location_modifier['entity'] if location_modifier else None,
            'url_location': url_location,
            'focus_score': focus_score,
            'focus_label': focus_label,
            'content_who': content_analysis['who'],
            'content_what': content_analysis['what'],
            'content_when': content_analysis['when'],
            'content_why': content_analysis['why'],
            'content_how': content_analysis['how'],
            'content_completeness': content_completeness
        }
        page_data.append(page_info)
    
    # Run fresh analysis if needed
    if needs_api_analysis:
        print(f"\nRunning fresh entity analysis for {len(needs_api_analysis)} pages...", flush=True)
        for i, url in enumerate(needs_api_analysis):
            print(f"[{i+1}/{len(needs_api_analysis)}] Analyzing: {url}", flush=True)
            
            try:
                # Get entities via API
                result = analyze_single(api_key, url)
                if result and 'entities' in result:
                    entities = result['entities']
                    
                    # Convert to our format
                    entity_list = []
                    for entity in entities:
                        entity_list.append({
                            'entity': entity.get('entity', ''),
                            'type': entity.get('type', 'OTHER'),
                            'relevance_pct': entity.get('relevance_pct', 0)
                        })
                    
                    # Analyze this page 
                    primary_entity, location_modifier = detect_primary_entity(entity_list)
                    url_location = extract_location_from_url(url)
                    focus_score, focus_label = calculate_focus_score(entity_list)
                    
                    # Get page text for content analysis
                    page_text = get_page_text_from_crawl(crawl_path, url)
                    content_analysis, content_completeness = analyze_content_completeness(page_text)
                    
                    page_info = {
                        'url': url,
                        'primary_entity': primary_entity['entity'] if primary_entity else None,
                        'primary_salience': primary_entity['relevance_pct'] / 100.0 if primary_entity else 0,
                        'location_modifier': location_modifier['entity'] if location_modifier else None,
                        'url_location': url_location,
                        'focus_score': focus_score,
                        'focus_label': focus_label,
                        'content_who': content_analysis['who'],
                        'content_what': content_analysis['what'], 
                        'content_when': content_analysis['when'],
                        'content_why': content_analysis['why'],
                        'content_how': content_analysis['how'],
                        'content_completeness': content_completeness
                    }
                    page_data.append(page_info)
                else:
                    print(f"  [WARN] No entity data returned for {url}", flush=True)
                    
            except Exception as e:
                print(f"  [ERROR] Failed to analyze {url}: {e}", flush=True)
            
            # Rate limit
            if i < len(needs_api_analysis) - 1:
                time.sleep(2)
    
    if not page_data:
        print("ERROR: No page data available for analysis", flush=True)
        return
    
    # Store page focus data
    print(f"\nStoring page focus data for {len(page_data)} pages...", flush=True)
    store_page_focus_data(db_path, campaign_id, page_data, scan_date)
    
    # Detect cannibalization
    print(f"\nDetecting entity cannibalization...", flush=True)
    cannibalization_issues = detect_cannibalization(page_data)
    
    if cannibalization_issues:
        print(f"Found {len(cannibalization_issues)} cannibalization issues", flush=True)
        store_cannibalization_data(db_path, campaign_id, cannibalization_issues, scan_date)
    else:
        print("No cannibalization issues detected", flush=True)
    
    # Print report
    print_internal_analysis_report(page_data, cannibalization_issues)


def print_internal_analysis_report(page_data, cannibalization_issues):
    """Print the internal analysis report."""
    print(f"\n{'='*60}", flush=True)
    print(f"=== ENTITY FOCUS ANALYSIS ===", flush=True)
    print(f"{'='*60}", flush=True)
    
    for page in page_data:
        print(f"\nPage: {page['url']}", flush=True)
        
        if page['primary_entity']:
            print(f"  Primary Entity: {page['primary_entity']} (salience: {page['primary_salience']:.2f})", flush=True)
        else:
            print(f"  Primary Entity: None detected", flush=True)
            
        location = page['location_modifier'] or page['url_location'] or 'None'
        print(f"  Location: {location}", flush=True)
        
        print(f"  Focus: {page['focus_label'].upper()} ({page['focus_score']}/3)", flush=True)
        
        # Content completeness
        content_items = []
        content_items.append('Who [OK]' if page['content_who'] else 'Who [FAIL]')
        content_items.append('What [OK]' if page['content_what'] else 'What [FAIL]')
        content_items.append('When [OK]' if page['content_when'] else 'When [FAIL]')
        content_items.append('Why [OK]' if page['content_why'] else 'Why [FAIL]')
        content_items.append('How [OK]' if page['content_how'] else 'How [FAIL]')
        
        print(f"  Content: {' '.join(content_items)} ({page['content_completeness']}/5)", flush=True)
        
        # Missing elements
        missing = []
        if not page['content_who']: missing.append('Who (add team/credentials section)')
        if not page['content_what']: missing.append('What (add service description)')
        if not page['content_when']: missing.append('When (add signs/symptoms section)')
        if not page['content_why']: missing.append('Why (add benefits/risks section)')
        if not page['content_how']: missing.append('How (add process/methodology section)')
        
        if missing:
            print(f"  Missing: {', '.join(missing)}", flush=True)
    
    print(f"\n{'='*60}", flush=True)
    print(f"=== CANNIBALIZATION REPORT ===", flush=True)
    print(f"{'='*60}", flush=True)
    
    if not cannibalization_issues:
        print(f"\nNo cannibalization issues detected.", flush=True)
    else:
        for issue in cannibalization_issues:
            severity_label = issue['severity'].upper()
            print(f"\n{severity_label}: {issue['page_a_url']} and {issue['page_b_url']}", flush=True)
            print(f"  Both have primary entity \"{issue['primary_entity']}\"", flush=True)
            print(f"  Location context: {issue['location']}", flush=True)
            print(f"  Recommendation: {issue['recommendation']}", flush=True)


def main():
    parser = argparse.ArgumentParser(description='Entity Gap Analyzer for SEO Audits')
    parser.add_argument('--audit-id', type=int, help='Audit ID from rankings.db')
    parser.add_argument('--campaign', type=int, help='Campaign ID for internal analysis')
    parser.add_argument('--internal', action='store_true', help='Run internal entity analysis mode')
    parser.add_argument('--mode', choices=['competitive', 'single'], default='competitive',
                        help='Audit mode: competitive (default) or single-page entity-only')
    parser.add_argument('--crawl', help='Path to crawl JSON (for fallback page selection or internal text analysis)')
    parser.add_argument('--pagerank', help='Path to PageRank JSON (for fallback page selection)')
    parser.add_argument('--db', default='data/rankings.db', help='Path to rankings DB')
    parser.add_argument('--competitor-urls', nargs='*', help='Override competitor URLs (apply to ALL pages)')
    parser.add_argument('--top-n-competitors', type=int, default=4, help='Max competitors per page')
    parser.add_argument('--top-pct', type=float, default=0.30, help='Top %% of PageRank pages for fallback')
    parser.add_argument('--max-pages', type=int, default=0, help='Max pages to analyze (0=all)')
    parser.add_argument('--offset', type=int, default=0, help='Skip the first N pages after dedup (for batching)')
    parser.add_argument('--dry-run', action='store_true', help='Show pages that would be analyzed without running')
    parser.add_argument('--include-all-pages', action='store_true', help='Audit mode: analyze all doc pages, not just homepage/service pages plus top blogs')
    parser.add_argument('--url-filter', default=None, help='Optional URL substring filter for scoped audit page selection')
    parser.add_argument('--top-blogs', type=int, default=10, help='Audit mode: append this many top blog/resource pages by PageRank')
    parser.add_argument('--skip-page-entities', action='store_true', help='Do not write page_entities in audit mode; use when a dedicated v4 entity step already owns that table')
    
    args = parser.parse_args()
    
    # Handle internal mode
    if args.internal:
        if not args.campaign:
            print("ERROR: --internal mode requires --campaign ID")
            sys.exit(1)
        
        api_key = load_api_key()
        if not api_key:
            print("[SKIP] GCP_API_KEY not found in .credentials, skipping internal entity analysis")
            return 0
        
        run_internal_analysis(args.campaign, args.crawl, args.db, api_key)
        return 0
    
    # Existing competitive analysis mode
    if not args.audit_id and not args.pagerank:
        print("ERROR: Must provide --audit-id or --pagerank for page selection")
        sys.exit(1)
    
    # Load API key
    api_key = load_api_key()
    if not api_key:
        print("[SKIP] GCP_API_KEY not found in .credentials, skipping competitive entity gap analysis")
        return 0

    # Optional offline mode: use crawl JSON for text instead of live fetch
    if args.crawl:
        load_crawl_text_index(args.crawl)
    
    # Get pages to analyze
    pages = []
    if args.audit_id:
        pages = get_audit_pages(
            args.db,
            args.audit_id,
            include_all_pages=args.include_all_pages,
            url_filter=args.url_filter,
            top_blogs=args.top_blogs,
        )
        if args.include_all_pages:
            print(f"Found {len(pages)} pages from audit #{args.audit_id} (include-all-pages)")
        else:
            print(f"Found {len(pages)} scoped audit pages from audit #{args.audit_id} (homepage + service/core + top blogs)")
    
    if not pages and args.pagerank:
        pages = get_pagerank_top_pages(args.pagerank, args.top_pct)
        print(f"Fallback: {len(pages)} pages from top {int(args.top_pct*100)}% PageRank")
    
    if not pages:
        print("ERROR: No pages found to analyze")
        sys.exit(1)
    
    # Resolve redirects and deduplicate (RULE: never analyze source URL, only final destination)
    print(f"\nResolving redirects for {len(pages)} pages...")
    pages, redirect_map = deduplicate_pages(pages)

    # Apply offset + max-pages limit (batching)
    if args.offset > 0:
        pages = pages[args.offset:]
    if args.max_pages > 0:
        pages = pages[:args.max_pages]
    
    print(f"\nPages to analyze after dedup ({len(pages)}):")
    for p in pages:
        print(f"  - {p}")
    
    if args.dry_run:
        print("\n[DRY RUN] Would analyze above pages. Exiting.")
        return
    
    # Generate run_id and scan_date for this execution
    run_id = str(uuid.uuid4())[:8]
    scan_date = datetime.now().strftime('%Y-%m-%d')
    print(f"\nRun ID: {run_id} | Scan Date: {scan_date}")
    
    # Analyze each page
    total_gaps = 0
    pages_analyzed = 0
    pages_skipped = 0
    
    for i, page_url in enumerate(pages):
        print(f"\n{'='*60}")
        print(f"[{i+1}/{len(pages)}] Analyzing: {page_url}")
        
        # Step 1: Analyze our page's own entities (store full profile)
        single_result = None
        if args.skip_page_entities:
            print(f"  [SKIP] Page entity writes disabled for this run; expecting dedicated wrapper-managed v4 rows")
        else:
            try:
                print(f"  Analyzing page entities...")
                single_result = analyze_single(api_key, page_url)
                if single_result:
                    entities_stored = store_page_entities(args.db, args.audit_id, page_url, single_result, run_id, scan_date)
                    print(f"  Stored {entities_stored} page entities ({single_result.get('word_count', 0)} words)")
                    pages_analyzed += 1
                else:
                    print(f"  [WARN] Could not analyze page entities")
                    pages_skipped += 1
            except Exception as e:
                print(f"  [WARN] Page entity analysis failed: {e}")
                pages_skipped += 1

        # Single-page mode: stop after entity capture
        if args.mode == 'single':
            if i < len(pages) - 1:
                print(f"  Waiting 2s...")
                time.sleep(2)
            continue

        # Competitive mode: get competitor URLs
        if args.competitor_urls:
            competitors = args.competitor_urls[:args.top_n_competitors]
        else:
            competitors = get_serp_competitors(args.db, args.audit_id, page_url)

        if not competitors:
            print(f"  [SKIP] No competitor URLs found. Use --competitor-urls to provide them.")
            pages_skipped += 1
            continue

        print(f"  Competitors ({len(competitors)}):")
        for c in competitors:
            print(f"    - {c}")
        
        # Step 2: Run competitive entity analysis (gaps)
        try:
            result = analyze_competitive(api_key, page_url, competitors)
            if not result:
                print(f"  [FAIL] Competitive analysis returned None")
                pages_skipped += 1
                continue
            
            # Store all entity comparisons with run versioning
            competitor_urls_str = ','.join(competitors)
            gaps_stored = store_entity_gaps(args.db, args.audit_id, page_url, result, run_id, scan_date, competitor_urls_str)
            total_gaps += gaps_stored
            
            summary = result.get('summary', {})
            print(f"  Gaps: {summary.get('missing', 0)} missing, {summary.get('under', 0)} under, "
                  f"{summary.get('over', 0)} over, {summary.get('even', 0)} even, "
                  f"{summary.get('target_unique', 0)} target-unique, "
                  f"{summary.get('competitor_unique', 0)} competitor-unique")
            pages_analyzed += 1
            print(f"  Stored {gaps_stored} entity comparisons to DB")
            
        except Exception as e:
            print(f"  [ERROR] {e}")
            pages_skipped += 1
        
        # Rate limit: wait between pages
        if i < len(pages) - 1:
            print(f"  Waiting 2s...")
            time.sleep(2)
    
    # Summary
    print(f"\n{'='*60}")
    print(f"ENTITY GAP ANALYSIS COMPLETE")
    print(f"  Pages analyzed: {pages_analyzed}")
    print(f"  Pages skipped:  {pages_skipped}")
    print(f"  Total gaps stored: {total_gaps}")
    if args.audit_id:
        print(f"  Audit ID: {args.audit_id}")
    print(f"  DB: {args.db}")


if __name__ == '__main__':
    raise SystemExit(main())
