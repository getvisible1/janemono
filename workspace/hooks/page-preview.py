"""
Page Preview Gate — Shows how a page would look AFTER all recs are applied.
Catches ugly changes before they go into the implementation doc.

Usage:
  python hooks/page-preview.py --audit-id 38 --crawl path/to/crawl.json --url [URL_REDACTED]
  python hooks/page-preview.py --audit-id 38 --crawl path/to/crawl.json  # all pages
"""

import sqlite3, json, sys, argparse, re
from urllib.parse import urlparse

sys.stdout.reconfigure(encoding='utf-8')

def normalize_url(url):
    """Normalize for matching."""
    url = url.lower().rstrip('/')
    url = url.replace('://www.', '://')
    return url

def load_crawl_page(crawl_data, target_url):
    """Find page in crawl data."""
    target_norm = normalize_url(target_url)
    for p in crawl_data.get('pages', []):
        if normalize_url(p['url']) == target_norm:
            return p
    return None

def apply_find_replace(text, find_str, replace_str):
    """Apply a FIND/REPLACE to text, return (new_text, applied)."""
    if not find_str or not replace_str:
        return text, False
    # Try exact match first
    if find_str in text:
        return text.replace(find_str, replace_str, 1), True
    # Try case-insensitive
    idx = text.lower().find(find_str.lower())
    if idx >= 0:
        return text[:idx] + replace_str + text[idx+len(find_str):], True
    return text, False

def extract_find_replace(details):
    """Extract FIND/REPLACE pairs from rec details."""
    pairs = []
    if not details:
        return pairs
    
    # Look for FIND: ... REPLACE: ... patterns
    find_match = re.search(r'FIND:\s*(.+?)(?=REPLACE:|$)', details, re.DOTALL | re.IGNORECASE)
    replace_match = re.search(r'REPLACE:\s*(.+?)(?=\n[A-Z]+:|$)', details, re.DOTALL | re.IGNORECASE)
    
    if find_match and replace_match:
        find_text = find_match.group(1).strip().rstrip('...')
        replace_text = replace_match.group(1).strip()
        if find_text and replace_text:
            pairs.append((find_text, replace_text))
    
    return pairs

def preview_page(crawl_page, recs, rewrites):
    """Generate a preview of the page after all recs are applied."""
    
    sections = crawl_page.get('sections', [])
    h1 = crawl_page.get('h1s', [''])[0] if crawl_page.get('h1s') else ''
    title = crawl_page.get('title', '')
    meta = crawl_page.get('meta_description', '')
    h2s = crawl_page.get('h2s', [])
    
    # Apply title/meta/H1 rewrites
    changes = []
    for rw in rewrites:
        if rw.get('field') == 'title' and rw.get('suggested'):
            changes.append(f"  TITLE: '{title}' → '{rw['suggested']}'")
            title = rw['suggested']
        elif rw.get('field') == 'meta_description' and rw.get('suggested'):
            changes.append(f"  META: '{meta[:50]}...' → '{rw['suggested'][:50]}...'")
            meta = rw['suggested']
        elif rw.get('field') == 'h1' and rw.get('suggested'):
            changes.append(f"  H1: '{h1}' → '{rw['suggested']}'")
            h1 = rw['suggested']
    
    # Apply H2 rewrites from recs
    h2_map = {}
    for rec in recs:
        title_text = rec.get('title', '')
        if 'Rewrite H2:' in title_text:
            parts = title_text.split('→')
            if len(parts) == 2:
                old_h2 = parts[0].replace('Rewrite H2:', '').strip()
                new_h2 = parts[1].strip()
                h2_map[old_h2] = new_h2
                changes.append(f"  H2: '{old_h2}' → '{new_h2}'")
    
    # Apply FIND/REPLACE from recs to section content
    section_changes = []
    content_parts = []
    for sec in sections:
        h2 = sec.get('h2', '')
        paras = sec.get('paragraphs', [])
        
        # Apply H2 rename
        display_h2 = h2_map.get(h2, h2)
        
        # Apply content changes
        full_text = ' '.join(paras)
        applied_changes = []
        
        for rec in recs:
            pairs = extract_find_replace(rec.get('details', ''))
            for find_str, replace_str in pairs:
                new_text, applied = apply_find_replace(full_text, find_str, replace_str)
                if applied:
                    full_text = new_text
                    applied_changes.append(rec.get('title', '?')[:60])
        
        content_parts.append({
            'h2': display_h2,
            'content': full_text,
            'word_count': len(full_text.split()),
            'changes_applied': applied_changes
        })
    
    # Check for problems
    problems = []
    for part in content_parts:
        wc = part['word_count']
        content = part['content']
        h2 = part['h2']
        
        # Flag: section became too long relative to original
        if wc > 200 and h2.lower() in ['get your free quote', 'ready for a crystal clear pool?']:
            problems.append(f"⚠️ CTA section '{h2}' is {wc} words — should be <50 for a CTA")
        
        # Flag: brand name appears too many times (stuffing)
        brand_count = content.lower().count("t's pools") + content.lower().count("t's pool")
        if brand_count > 5 and wc < 200:
            problems.append(f"⚠️ Section '{h2}': brand mentioned {brand_count}x in {wc} words — feels stuffed")
        
        # Flag: location mentioned too many times
        phoenix_count = content.lower().count('phoenix')
        if phoenix_count > 4 and wc < 200:
            problems.append(f"⚠️ Section '{h2}': 'Phoenix' mentioned {phoenix_count}x in {wc} words — feels stuffed")
    
    return {
        'title': title,
        'meta': meta,
        'h1': h1,
        'sections': content_parts,
        'changes': changes,
        'problems': problems
    }

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--crawl', required=True)
    parser.add_argument('--url', help='Preview specific URL only')
    args = parser.parse_args()
    
    with open(args.crawl, 'r', encoding='utf-8') as f:
        crawl_data = json.load(f)
    
    conn = sqlite3.connect('data/rankings.db')
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    
    # Get all recs
    c.execute("SELECT * FROM recommendations WHERE audit_id=?", (args.audit_id,))
    all_recs = [dict(r) for r in c.fetchall()]
    
    # Get all rewrites
    rewrites = {}
    for table in ['title_rewrites', 'meta_rewrites', 'h1_rewrites']:
        try:
            c.execute(f"SELECT * FROM {table} WHERE audit_id=?", (args.audit_id,))
            for r in c.fetchall():
                url = normalize_url(r['url'])
                if url not in rewrites:
                    rewrites[url] = []
                rw = dict(r)
                rw['field'] = table.replace('_rewrites', '')
                rewrites[url].append(rw)
        except:
            pass
    
    # Get pages to preview
    JUNK = ['wp-admin', 'cdn-cgi', 'email-protection', 'sample-page', '/hub']
    pages_to_preview = []
    for p in crawl_data.get('pages', []):
        url = p['url']
        if any(j in url for j in JUNK):
            continue
        if p.get('status', 200) != 200:
            continue
        if args.url and normalize_url(url) != normalize_url(args.url):
            continue
        pages_to_preview.append(p)
    
    total_problems = 0
    
    for page in pages_to_preview:
        url = page['url']
        url_norm = normalize_url(url)
        
        # Get recs for this page
        page_recs = [r for r in all_recs if normalize_url(r.get('page_url', '')) == url_norm]
        page_rewrites = rewrites.get(url_norm, [])
        
        result = preview_page(page, page_recs, page_rewrites)
        
        print(f"\n{'='*60}")
        print(f"📄 PAGE PREVIEW: {url}")
        print(f"{'='*60}")
        print(f"Title: {result['title']}")
        print(f"H1: {result['h1']}")
        print(f"Meta: {result['meta'][:100]}...")
        
        if result['changes']:
            print(f"\n📝 CHANGES APPLIED ({len(result['changes'])}):")
            for change in result['changes']:
                print(f"  {change}")
        
        print(f"\n📋 SECTIONS:")
        for sec in result['sections']:
            h2 = sec['h2'] or '(intro)'
            wc = sec['word_count']
            changes = sec['changes_applied']
            marker = f" ← {len(changes)} changes" if changes else ""
            print(f"\n  ## {h2} ({wc} words){marker}")
            # Show first 150 chars of content
            preview = sec['content'][:150]
            print(f"  {preview}...")
            if changes:
                for ch in changes:
                    print(f"    ↳ Applied: {ch}")
        
        if result['problems']:
            print(f"\n⚠️ PROBLEMS DETECTED ({len(result['problems'])}):")
            for prob in result['problems']:
                print(f"  {prob}")
            total_problems += len(result['problems'])
        else:
            print(f"\n✅ No problems detected")
    
    print(f"\n{'='*60}")
    if total_problems > 0:
        print(f"❌ PREVIEW GATE: FAILED — {total_problems} problems found")
        sys.exit(1)
    else:
        print(f"✅ PREVIEW GATE: PASSED — all pages look clean after changes")
    
    conn.close()

if __name__ == '__main__':
    main()
