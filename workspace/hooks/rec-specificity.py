#!/usr/bin/env python3
"""
Recommendation Specificity Gate
================================
Blocks delivery if recommendations contain vague, non-actionable tasks.
Checks that every rec has SPECIFIC details a developer can execute without guessing.

Vague patterns detected:
  - "Fix X links" without listing which links
  - "Add Y to Z pages" without listing which pages/elements
  - "Improve X" without saying what specifically to change
  - Missing image details (which images, what dimensions)
  - Placeholder counts without actual items

Enrichment:
  When crawl data is available, auto-enriches vague recs with specifics
  from the crawl JSON before blocking.

Usage:
    python hooks/rec-specificity.py --audit-id 38 [--crawl path/to/crawl.json] [--db data/rankings.db] [--fix]
    
    --fix    Auto-enrich vague recs with crawl data (updates DB in place)
    Without --fix, just reports violations and exits with code 1 if any found.

Exit codes:
    0 = All recs are specific enough
    1 = Vague recs found (blocked)
"""

import sys
import json
import sqlite3
import argparse
import re
from collections import defaultdict
from urllib.parse import urlparse

sys.stdout.reconfigure(encoding='utf-8')

# Vague patterns — (regex on details field, description, enrichment function name)
VAGUE_PATTERNS = [
    {
        'id': 'placeholder_links_no_detail',
        'title_match': r'Fix placeholder links',
        'details_missing': lambda d: 'href=' not in d and '"' not in d.split('HOW:')[-1] if 'HOW:' in d else True,
        'description': 'Placeholder link rec missing specific link details (anchor text, href, location)',
        'enricher': 'enrich_placeholder_links',
    },
    {
        'id': 'image_dimensions_no_list',
        'title_match': r'Add image dimensions',
        'details_missing': lambda d: '.jpg' not in d.lower() and '.png' not in d.lower() and '.webp' not in d.lower() and '.svg' not in d.lower() and 'alt:' not in d.lower(),
        'description': 'Image dimension rec missing specific image filenames/sources',
        'enricher': 'enrich_image_dimensions',
    },
    {
        'id': 'og_tags_no_values',
        'title_match': r'Add Open Graph tags',
        'details_missing': lambda d: 'og:title' in d and 'content="' not in d.split('HOW:')[-1] if 'HOW:' in d else True,
        'description': 'OG tag rec gives generic template instead of actual suggested values',
        'enricher': 'enrich_og_tags',
    },
    {
        'id': 'contact_links_no_number',
        'title_match': r'Add contact links',
        'details_missing': lambda d: 'tel:+' not in d and '@' not in d.split('HOW:')[-1] if 'HOW:' in d else True,
        'description': 'Contact link rec uses placeholder phone/email instead of actual business info',
        'enricher': 'enrich_contact_links',
    },
    {
        'id': 'disposition_see_details',
        'title_match': r'REFRESH|REWRITE|MERGE|PRUNE',
        'details_missing': lambda d: 'see disposition details' in d.lower() or 'see details' in d.lower(),
        'description': 'Content disposition rec has vague "see details" instead of actionable instructions',
        'enricher': None,
    },
    {
        'id': 'cannibalization_no_recommendation',
        'title_match': r'cannibalization',
        'details_missing': lambda d: 'OPTIONS:' in d and 'RECOMMENDED:' not in d,
        'description': 'Cannibalization rec lists options but no specific recommendation',
        'enricher': None,
    },
    {
        'id': 'text_ratio_vague',
        'title_match': r'Improve text-to-HTML ratio',
        'details_missing': lambda d: 'script' not in d.lower() and 'style' not in d.lower() and 'external' not in d.lower() and 'inline' not in d.lower(),
        'description': 'Text ratio rec missing specific HTML bloat sources to address',
        'enricher': 'enrich_text_ratio',
    },
]


def check_specificity(recs):
    """Check all recs for vague patterns. Returns list of violations."""
    violations = []
    for rec in recs:
        title = rec.get('title', '')
        details = (rec.get('details', '') or '').replace('\\n', '\n')
        
        for pattern in VAGUE_PATTERNS:
            if re.search(pattern['title_match'], title, re.IGNORECASE):
                if pattern['details_missing'](details):
                    violations.append({
                        'rec_id': rec.get('id'),
                        'page_url': rec.get('page_url', ''),
                        'title': title,
                        'pattern_id': pattern['id'],
                        'description': pattern['description'],
                        'enricher': pattern['enricher'],
                    })
    return violations


def enrich_placeholder_links(rec, crawl_data):
    """Enrich placeholder link recs with actual link details from crawl."""
    page_url = rec.get('page_url', '')
    page = _find_page(crawl_data, page_url)
    if not page:
        return None
    
    details = []
    seen = set()
    for link_type in ('internal_links', 'external_links'):
        for link in page.get(link_type, []):
            href = link.get('url', '')
            anchors = link.get('anchors', [])
            anchor_text = ', '.join(a for a in anchors if a) or '(no anchor text)'
            
            is_placeholder = (
                href.endswith('#') or href == '#' or
                'javascript:void' in href or href == 'javascript:;' or
                href == '' or href == '#0'
            )
            
            if is_placeholder:
                key = (anchor_text, href)
                if key not in seen:
                    seen.add(key)
                    location = ', '.join(link.get('locations', [])) or 'unknown'
                    details.append(f'"{anchor_text}" (href="{href}", in: {location})')
    
    if not details:
        return None
    
    return "Fix these specific links:\n" + "\n".join(f"  - {d}" for d in details)


def enrich_image_dimensions(rec, crawl_data):
    """Enrich image dimension recs with actual image filenames."""
    page_url = rec.get('page_url', '')
    page = _find_page(crawl_data, page_url)
    if not page:
        return None
    
    images = page.get('images', [])
    missing = []
    for img in images:
        src = img.get('src', img.get('url', ''))
        alt = img.get('alt', '')
        has_dims = img.get('has_dimensions', img.get('width') and img.get('height'))
        if not has_dims and src:
            filename = src.split('/')[-1].split('?')[0][:60]
            missing.append(f'"{filename}" (alt: "{alt[:40]}")')
    
    if not missing:
        return None
    
    return "Add width/height to these images:\n" + "\n".join(f"  - {m}" for m in missing)


def enrich_og_tags(rec, crawl_data):
    """Enrich OG tag rec with suggested values based on page title/meta."""
    page_url = rec.get('page_url', '')
    page = _find_page(crawl_data, page_url)
    if not page:
        return None
    
    title = page.get('title', '')
    meta = page.get('meta_description', '')
    
    # Find first image on page for og:image
    images = page.get('images', [])
    first_img = images[0].get('src', images[0].get('url', '')) if images else '[ADD_IMAGE_URL]'
    
    return (
        f'Add these Open Graph tags to <head>:\n'
        f'  <meta property="og:title" content="{title}" />\n'
        f'  <meta property="og:description" content="{meta}" />\n'
        f'  <meta property="og:image" content="{first_img}" />\n'
        f'  <meta property="og:url" content="{page_url}" />\n'
        f'  <meta property="og:type" content="website" />'
    )


def enrich_contact_links(rec, crawl_data):
    """Enrich contact link recs with actual phone/email from site data."""
    # Look for phone/email across all pages
    for page in crawl_data.get('pages', []):
        for link_type in ('internal_links', 'external_links'):
            for link in page.get(link_type, []):
                href = link.get('url', '')
                if href.startswith('tel:'):
                    phone = href.replace('tel:', '')
                    return f'Add clickable phone极: <a href="tel:{phone}">{phone}</a>'
                if href.startswith('mailto:'):
                    email = href.replace('mailto:', '')
                    return f'Add clickable email link: <a href="mailto:{email}">{email}</a>'
    
    return None  # Can't enrich without finding actual contact info


def enrich_text_ratio(rec, crawl_data):
    """Enrich text ratio recs with specific HTML bloat sources."""
    page_url = rec.get('page_url', '')
    page = _find_page(crawl_data, page_url)
    if not page:
        return None
    
    # Analyze HTML structure from crawl data
    raw_html = page.get('raw_html', '')
    if not raw_html or len(raw_html) < 1000:
        return None
    
    import re
    
    # Count problematic elements
    script_count = len(re.findall(r'<script', raw_html, re.I))
    style_count = len(re.findall(r'<style', raw_html, re.I))
    div_count = len(re.findall(r'<div', raw_html, re.I))
    nav_count = len(re.findall(r'<nav', raw_html, re.I))
    
    # Find inline bloat
    inline_scripts = re.findall(r'<script[^>]*>(.*?)</script>', raw_html, re.I | re.S)
    inline_styles = re.findall(r'<style[^>]*>(.*?)</style>', raw_html, re.I | re.S)
    
    large_scripts = [s for s in inline_scripts if len(s.strip()) > 500]
    large_styles = [s for s in inline_styles if len(s.strip()) > 500]
    
    recommendations = []
    
    if script_count > 5:
        recommendations.append(f"Move {script_count} scripts to external files")
    if style_count > 3:
        recommendations.append(f"Externalize {style_count} style blocks")
    if div_count > 100:
        recommendations.append(f"Simplify {div_count} div elements (consider semantic HTML)")
    if large_scripts:
        recommendations.append(f"Externalize {len(large_scripts)} large inline scripts (>500 chars)")
    if large_styles:
        recommendations.append(f"Externalize {len(large_styles)} large inline styles (>500 chars)")
    
    if not recommendations:
        recommendations.append("Add substantive text content to increase word count")
    
    return "Improve text ratio by:\n" + "\n".join(f"  - {r}" for r in recommendations)


def _find_page(crawl_data, page_url):
    """Find a page in crawl data with URL normalization."""
    pages = crawl_data.get('pages', [])
    norm = page_url.rstrip('/').replace('://www.', '://')
    
    for page in pages:
        url = page.get('url', '')
        if url == page_url or url.rstrip('/').replace('://www.', '://') == norm:
            return page
    return None


def apply_enrichments(conn, violations, crawl_data):
    """Apply enrichments to vague recs in the database."""
    enrichers = {
        'enrich_placeholder_links': enrich_placeholder_links,
        'enrich_image_dimensions': enrich_image_dimensions,
        'enrich_og_tags': enrich_og_tags,
        'enrich_contact_links': enrich_contact_links,
        'enrich_text_ratio': enrich_text_ratio,
    }
    
    cursor = conn.cursor()
    fixed = 0
    unfixable = 0
    
    for v in violations:
        enricher_name = v['enricher']
        enricher_fn = enrichers.get(enricher_name)
        if not enricher_fn:
            unfixable += 1
            continue
        
        enriched_how = enricher_fn(v, crawl_data)
        if not enriched_how:
            unfixable += 1
            print(f"  [SKIP] {v['pattern_id']} on {v['page_url'][:50]} — no crawl data to enrich")
            continue
        
        # Update the HOW section in the details field
        rec_id = v['rec_id']
        cursor.execute("SELECT details FROM recommendations WHERE id = ?", (rec_id,))
        row = cursor.fetchone()
        if not row:
            continue
        
        details = row[0] or ''
        # Replace HOW section
        if '\\nHOW:' in details:
            parts = details.split('\\nHOW:')
            new_details = parts[0] + '\\nHOW: ' + enriched_how.replace('\n', '\\n')
        elif '\nHOW:' in details:
            parts = details.split('\nHOW:')
            new_details = parts[0] + '\nHOW: ' + enriched_how
        else:
            new_details = details + '\\nHOW: ' + enriched_how.replace('\n', '\\n')
        
        cursor.execute("UPDATE recommendations SET details = ? WHERE id = ?", (new_details, rec_id))
        fixed += 1
        print(f"  [FIXED] {v['pattern_id']} on {v['page_url'][:50]}")
    
    conn.commit()
    return fixed, unfixable


def main():
    parser = argparse.ArgumentParser(description='Recommendation Specificity Gate')
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--crawl', help='Path to crawl JSON for enrichment')
    parser.add_argument('--db', default='data/rankings.db')
    parser.add_argument('--fix', action='store_true', help='Auto-enrich vague recs with crawl data')
    args = parser.parse_args()
    
    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    # Load recs
    cursor.execute("SELECT * FROM recommendations WHERE audit_id = ?", (args.audit_id,))
    recs = [dict(r) for r in cursor.fetchall()]
    
    if not recs:
        print(f"No recommendations found for audit {args.audit_id}")
        return 0
    
    print(f"Checking {len(recs)} recommendations for specificity...")
    
    violations = check_specificity(recs)
    
    if not violations:
        print("PASSED: All recommendations are specific and actionable.")
        return 0
    
    print(f"\nFOUND {len(violations)} vague recommendations:")
    for v in violations:
        print(f"  [{v['pattern_id']}] {v['title'][:50]} on {v['page_url'][:50]}")
        print(f"    Issue: {v['description']}")
    
    if args.fix and args.crawl:
        print(f"\n--fix mode: enriching from {args.crawl}...")
        with open(args.crawl, 'r', encoding='utf-8') as f:
            crawl_data = json.load(f)
        
        fixed, unfixable = apply_enrichments(conn, violations, crawl_data)
        print(f"\nEnrichment results: {fixed} fixed, {unfixable} unfixable")
        
        if unfixable > 0:
            print("BLOCKED: Some vague recs could not be enriched.")
            return 1
        else:
            print("PASSED: All vague recs enriched with specific details.")
            return 0
    
    elif args.fix and not args.crawl:
        print("\nERROR: --fix requires --crawl path to enrich from")
        return 1
    
    else:
        print(f"\nBLOCKED: {len(violations)} vague recommendations found.")
        print("Run with --fix --crawl <path> to auto-enrich.")
        return 1
    
    conn.close()


if __name__ == '__main__':
    sys.exit(main())
