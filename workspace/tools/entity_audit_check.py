#!/usr/bin/env python3
"""
Entity Audit Check — Lean entity gap analysis for SEO audits.

Compares top entities on your page vs top 3 SERP competitors.
Uses Google Cloud NLP only (FREE). No LLM, no GFM, no hierarchy.

Output: Simple gap table showing what you have, what you're missing,
and what you're over-indexing on.

Usage:
    python tools/entity_audit_check.py --url URL --competitors URL1 URL2 URL3
    python tools/entity_audit_check.py --url URL --keyword "crawl space insulation"
"""

import argparse
import json
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')
import urllib3
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests
from bs4 import BeautifulSoup

urllib3.disable_warnings()

# ── Config ──────────────────────────────────────────────────────────────────

STOP_ENTITIES = {
    'the', 'this', 'that', 'these', 'those', 'it', 'we', 'you', 'our', 'your',
    'they', 'them', 'their', 'he', 'she', 'his', 'her', 'i', 'me', 'my',
    'what', 'which', 'who', 'whom', 'how', 'when', 'where', 'why',
    'all', 'some', 'any', 'each', 'every', 'both', 'few', 'more', 'most',
    'other', 'another', 'such', 'no', 'not', 'only', 'same', 'so', 'than',
    'too', 'very', 'just', 'also', 'now', 'here', 'there', 'then',
    'one', 'two', 'three', 'many', 'much', 'well', 'back', 'even', 'still',
    'way', 'thing', 'things', 'time', 'year', 'years', 'today', 'day',
    'nothing', 'something', 'anything', 'everything',
    'nice', 'good', 'great', 'best', 'right', 'sure', 'bit',
    'lot', 'kind', 'kinds', 'area', 'areas', 'part', 'parts',
    'need', 'needs', 'want', 'wants', 'help', 'use', 'make',
    'cookie', 'cookies', 'privacy', 'privacy policy', 'terms',
    'website', 'browser', 'http', 'https', 'www', 'click', 'page',
    'google', 'facebook', 'instagram', 'twitter', 'yelp', 'youtube',
    'phone', 'email', 'message', 'zip code', 'field', 'fields',
    'some', 'any', 'heart', 'fundamentals',
}

NAV_JUNK = re.compile(
    r'(cookie|gdpr|privacy|consent|nav|menu|footer|header|sidebar|widget|form|submit|button)',
    re.I
)

# Phone number / numeric junk pattern
PHONE_JUNK = re.compile(r'^[\d\s\(\)\-\+\.]+$')  # Pure numbers/phone fragments
REVIEW_JUNK = re.compile(r'(GOOGLE REVIEW|YELP REVIEW|Less\s|Stars?\s)', re.I)


def load_credentials():
    """Load API keys from .credentials file."""
    creds_path = Path(__file__).parent.parent / '.credentials'
    creds = creds_path.read_text()
    gcp_key = None
    for line in creds.splitlines():
        if line.strip().startswith('GCP_API_KEY='):
            gcp_key = line.strip().split('=', 1)[1]
    return gcp_key


def fetch_page_text(url):
    """Fetch and extract clean body text from URL."""
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
    }
    r = requests.get(url, headers=headers, timeout=30, verify=False)
    soup = BeautifulSoup(r.text, 'html.parser')
    
    # Remove script, style, nav, footer, header
    for tag in soup.find_all(['script', 'style', 'nav', 'footer', 'header', 'noscript']):
        tag.decompose()
    
    text = soup.get_text(separator=' ', strip=True)
    word_count = len(text.split())
    return text, word_count


def get_nlp_entities(text, gcp_key):
    """Call Google Cloud NLP analyzeEntities."""
    url = f"[URL_REDACTED]"
    
    # Cap at 50K chars (Google limit)
    if len(text) > 50000:
        text = text[:50000]
    
    payload = {
        "document": {"type": "PLAIN_TEXT", "content": text},
        "encodingType": "UTF8"
    }
    
    r = requests.post(url, json=payload, timeout=60)
    if r.status_code != 200:
        print(f"  [ERROR] NLP API: {r.status_code}", file=sys.stderr)
        return []
    
    data = r.json()
    entities = []
    
    for e in data.get('entities', []):
        name = e.get('name', '').strip()
        name_lower = name.lower()
        
        # Filter junk
        if name_lower in STOP_ENTITIES:
            continue
        if len(name) < 2 or len(name) > 80:
            continue
        if NAV_JUNK.search(name):
            continue
        if PHONE_JUNK.match(name):
            continue
        if REVIEW_JUNK.search(name):
            continue
        # Skip single digits and years
        if name.isdigit():
            continue
        
        # Count mentions
        mentions = e.get('mentions', [])
        count = len(mentions) if mentions else 1
        
        salience = e.get('salience', 0)
        etype = e.get('type', 'UNKNOWN')
        wiki_url = e.get('metadata', {}).get('wikipedia_url', '')
        
        entities.append({
            'name': name,
            'count': count,
            'salience': salience,
            'type': etype,
            'wikipedia_url': wiki_url,
        })
    
    return entities


def consolidate_entities(entities):
    """Simple consolidation: group by lowercase name, sum counts."""
    grouped = defaultdict(lambda: {'count': 0, 'salience': 0, 'type': '', 'wikipedia_url': '', 'variants': set()})
    
    for e in entities:
        # Normalize: lowercase, strip possessives, strip trailing s for plurals
        key = re.sub(r"'s$", '', e['name'].lower()).strip()
        key = re.sub(r'^(the|a|an)\s+', '', key).strip()
        # Merge common plurals: "crawl spaces" → "crawl space", "services" → "service"
        key = re.sub(r'(\w)s$', r'\1', key) if len(key) > 4 else key
        # Normalize whitespace
        key = re.sub(r'\s+', ' ', key).strip()
        
        g = grouped[key]
        g['count'] += e['count']
        g['salience'] = max(g['salience'], e['salience'])
        g['variants'].add(e['name'])
        if not g['type'] or e['type'] != 'UNKNOWN':
            g['type'] = e['type']
        if e['wikipedia_url'] and not g['wikipedia_url']:
            g['wikipedia_url'] = e['wikipedia_url']
    
    result = []
    for key, g in grouped.items():
        # Pick the best variant name (longest, likely most specific)
        best_name = max(g['variants'], key=len)
        result.append({
            'name': best_name,
            'count': g['count'],
            'salience': g['salience'],
            'type': g['type'],
            'wikipedia_url': g['wikipedia_url'],
        })
    
    # Sort by count desc, then salience desc
    result.sort(key=lambda x: (-x['count'], -x['salience']))
    return result


def analyze_url(url, gcp_key):
    """Full analysis pipeline for one URL."""
    print(f"  Fetching: {url}", file=sys.stderr)
    text, word_count = fetch_page_text(url)
    
    print(f"  NLP analyzing ({word_count} words)...", file=sys.stderr)
    raw_entities = get_nlp_entities(text, gcp_key)
    
    entities = consolidate_entities(raw_entities)
    
    return {
        'url': url,
        'word_count': word_count,
        'entity_count': len(entities),
        'entities': entities,
    }


def extract_brand_names(analysis):
    """Extract likely brand names from a page's top entities (high salience ORGANIZATION type)."""
    brands = set()
    for e in analysis['entities'][:10]:
        if e['type'] == 'ORGANIZATION' and e['salience'] > 0.01:
            brands.add(e['name'].lower())
    return brands


def build_gap_table(target, competitors):
    """Build the entity gap comparison table."""
    # Identify competitor brand names to exclude from gap analysis
    comp_brands = set()
    for comp in competitors:
        comp_brands.update(extract_brand_names(comp))
    target_brands = extract_brand_names(target)
    # Don't exclude target's own brand
    exclude_brands = comp_brands - target_brands
    
    # Get all entity names across all pages
    all_entities = {}
    
    # Target entities
    for e in target['entities']:
        key = e['name'].lower()
        all_entities[key] = {
            'name': e['name'],
            'target_count': e['count'],
            'target_salience': e['salience'],
            'type': e['type'],
            'wikipedia_url': e['wikipedia_url'],
            'comp_counts': [0] * len(competitors),
            'comp_avg': 0,
        }
    
    # Competitor entities
    for ci, comp in enumerate(competitors):
        for e in comp['entities']:
            key = e['name'].lower()
            if key not in all_entities:
                all_entities[key] = {
                    'name': e['name'],
                    'target_count': 0,
                    'target_salience': 0,
                    'type': e['type'],
                    'wikipedia_url': e['wikipedia_url'],
                    'comp_counts': [0] * len(competitors),
                    'comp_avg': 0,
                }
            all_entities[key]['comp_counts'][ci] = e['count']
    
    # Remove competitor brand names from analysis
    for brand in exclude_brands:
        if brand in all_entities:
            del all_entities[brand]
    
    # Calculate competitor averages
    for key, data in all_entities.items():
        counts = [c for c in data['comp_counts'] if c > 0]
        data['comp_avg'] = sum(counts) / len(counts) if counts else 0
        data['comp_have'] = sum(1 for c in data['comp_counts'] if c > 0)
    
    # Classify gaps
    results = {
        'missing': [],      # Competitors have, you don't
        'weak': [],          # You have less than competitor avg
        'strong': [],        # You have more than competitor avg
        'unique': [],        # Only you have this
        'shared': [],        # Both have, roughly equal
    }
    
    for key, data in all_entities.items():
        tc = data['target_count']
        ca = data['comp_avg']
        ch = data['comp_have']
        
        if tc == 0 and ch >= 2:
            data['status'] = '🔴 MISSING'
            results['missing'].append(data)
        elif tc == 0 and ch == 1:
            data['status'] = '🟡 CONSIDER'
            results['weak'].append(data)
        elif tc > 0 and ch == 0:
            data['status'] = '🔵 UNIQUE'
            results['unique'].append(data)
        elif tc > 0 and ca > 0 and tc < ca * 0.5:
            data['status'] = '🟡 WEAK'
            results['weak'].append(data)
        elif tc > 0 and ca > 0 and tc > ca * 1.5:
            data['status'] = '🟢 STRONG'
            results['strong'].append(data)
        else:
            data['status'] = '[OK] OK'
            results['shared'].append(data)
    
    # Sort each group
    results['missing'].sort(key=lambda x: -x['comp_avg'])
    results['weak'].sort(key=lambda x: -x['comp_avg'])
    results['strong'].sort(key=lambda x: -x['target_count'])
    results['unique'].sort(key=lambda x: -x['target_count'])
    results['shared'].sort(key=lambda x: -x['target_count'])
    
    return results, all_entities


def print_gap_report(target, competitors, results, all_entities):
    """Print formatted gap report."""
    
    print(f"\n{'='*70}")
    print(f"ENTITY GAP ANALYSIS")
    print(f"{'='*70}")
    print(f"Target: {target['url']}")
    print(f"  Words: {target['word_count']}  |  Entities: {target['entity_count']}")
    for i, c in enumerate(competitors):
        print(f"Comp {i+1}: {c['url']}")
        print(f"  Words: {c['word_count']}  |  Entities: {c['entity_count']}")
    
    # Missing entities (competitors have, you don't)
    if results['missing']:
        print(f"\n{'─'*70}")
        print(f"🔴 MISSING — Competitors have, you don't ({len(results['missing'])})")
        print(f"{'─'*70}")
        print(f"  {'Entity':<35} {'Comp Avg':>8} {'#Comps':>6} {'Type':<12}")
        print(f"  {'─'*35} {'─'*8} {'─'*6} {'─'*12}")
        for e in results['missing'][:20]:
            print(f"  {e['name']:<35} {e['comp_avg']:>8.1f} {e['comp_have']:>5}/{ len(competitors)} {e['type']:<12}")
    
    # Weak entities
    if results['weak']:
        print(f"\n{'─'*70}")
        print(f"🟡 WEAK — You have less than competitors ({len(results['weak'])})")
        print(f"{'─'*70}")
        print(f"  {'Entity':<35} {'Yours':>6} {'Comp Avg':>8} {'Gap':>6}")
        print(f"  {'─'*35} {'─'*6} {'─'*8} {'─'*6}")
        for e in results['weak'][:15]:
            gap = e['comp_avg'] - e['target_count']
            print(f"  {e['name']:<35} {e['target_count']:>6} {e['comp_avg']:>8.1f} {gap:>+6.1f}")
    
    # Strong entities
    if results['strong']:
        print(f"\n{'─'*70}")
        print(f"🟢 STRONG — You're ahead of competitors ({len(results['strong'])})")
        print(f"{'─'*70}")
        print(f"  {'Entity':<35} {'Yours':>6} {'Comp Avg':>8}")
        print(f"  {'─'*35} {'─'*6} {'─'*8}")
        for e in results['strong'][:15]:
            print(f"  {e['name']:<35} {e['target_count']:>6} {e['comp_avg']:>8.1f}")
    
    # Unique to you
    if results['unique']:
        print(f"\n{'─'*70}")
        print(f"🔵 UNIQUE — Only on your page ({len(results['unique'])})")
        print(f"{'─'*70}")
        for e in results['unique'][:10]:
            print(f"  {e['name']:<35} {e['target_count']:>6}x")
    
    # Summary
    total = len(all_entities)
    print(f"\n{'='*70}")
    print(f"SUMMARY")
    print(f"{'='*70}")
    print(f"  Total entities across all pages: {total}")
    print(f"  🔴 Missing:  {len(results['missing']):>3}  — Add these to your content")
    print(f"  🟡 Weak:     {len(results['weak']):>3}  — Strengthen mentions")
    print(f"  🟢 Strong:   {len(results['strong']):>3}  — Keep doing this")
    print(f"  🔵 Unique:   {len(results['unique']):>3}  — Differentiators")
    print(f"  [OK] OK:       {len(results['shared']):>3}  — On par with competitors")


def main():
    parser = argparse.ArgumentParser(description='Entity Audit Check — Lean gap analysis')
    parser.add_argument('--url', required=True, help='Your page URL')
    parser.add_argument('--competitors', nargs='+', help='Competitor URLs (1-3)')
    parser.add_argument('--output', '-o', help='Save JSON output to file')
    parser.add_argument('--top', type=int, default=30, help='Top N entities per page (default 30)')
    args = parser.parse_args()
    
    gcp_key = load_credentials()
    if not gcp_key:
        print("ERROR: GCP_API_KEY not found in .credentials", file=sys.stderr)
        sys.exit(1)
    
    # Analyze target
    print(f"\nAnalyzing target page...", file=sys.stderr)
    target = analyze_url(args.url, gcp_key)
    target['entities'] = target['entities'][:args.top]
    
    # Analyze competitors
    competitors = []
    if args.competitors:
        print(f"\nAnalyzing {len(args.competitors)} competitors...", file=sys.stderr)
        for comp_url in args.competitors:
            comp = analyze_url(comp_url, gcp_key)
            comp['entities'] = comp['entities'][:args.top]
            competitors.append(comp)
    
    if competitors:
        # Build and print gap table
        results, all_entities = build_gap_table(target, competitors)
        print_gap_report(target, competitors, results, all_entities)
        
        # Save JSON if requested
        if args.output:
            output = {
                'target': target,
                'competitors': competitors,
                'gap_analysis': {
                    'missing': results['missing'],
                    'weak': results['weak'],
                    'strong': results['strong'],
                    'unique': results['unique'],
                    'shared': results['shared'],
                }
            }
            # Clean sets for JSON serialization
            for group in output['gap_analysis'].values():
                for e in group:
                    if 'variants' in e:
                        e['variants'] = list(e['variants'])
            
            with open(args.output, 'w') as f:
                json.dump(output, f, indent=2, default=str)
            print(f"\nSaved to {args.output}", file=sys.stderr)
    else:
        # Just show target entities
        print(f"\n{'='*70}")
        print(f"TOP ENTITIES — {target['url']}")
        print(f"Words: {target['word_count']}  |  Entities: {target['entity_count']}")
        print(f"{'='*70}")
        print(f"  {'Entity':<40} {'Count':>5} {'Salience':>8} {'Type':<12}")
        print(f"  {'─'*40} {'─'*5} {'─'*8} {'─'*12}")
        for e in target['entities']:
            print(f"  {e['name']:<40} {e['count']:>5} {e['salience']:>8.4f} {e['type']:<12}")


if __name__ == '__main__':
    main()
