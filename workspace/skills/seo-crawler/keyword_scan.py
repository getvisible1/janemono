"""
Keyword presence scanner for implementation guides.
For each practice area page:
1. Load the tracked keywords for that page
2. Scan the actual page copy (paragraphs, H1, H2s, meta desc, title)
3. Report which keywords appear naturally and where
4. Flag what's MISSING and needs to be added
5. Flag any keyword stuffing (same phrase 5+ times)
"""
import json, re
from collections import Counter

def scan_page_keywords(page_data, keywords):
    """
    Scan a crawled page for keyword presence.
    
    page_data: dict from crawler with paragraphs, h1s, h2s, title, meta_description
    keywords: list of keyword phrases to check
    
    Returns dict with presence report.
    """
    # Build full text from different page zones
    title = page_data.get('title', '')
    meta = page_data.get('meta_description', '')
    h1s = ' '.join(page_data.get('h1s', []))
    h2s = ' '.join(page_data.get('h2s', []))
    paragraphs = page_data.get('paragraphs', [])
    body = ' '.join(paragraphs)
    full_text = f"{title} {meta} {h1s} {h2s} {body}".lower()
    
    results = []
    for kw in keywords:
        kw_lower = kw.lower().strip()
        # Strip ranking info like "(B#19)" from keyword
        kw_clean = re.sub(r'\s*\([^)]*\)\s*$', '', kw_lower).strip()
        
        # Count occurrences
        count = full_text.count(kw_clean)
        
        # Check WHERE it appears
        in_title = kw_clean in title.lower()
        in_meta = kw_clean in meta.lower()
        in_h1 = kw_clean in h1s.lower()
        in_h2 = kw_clean in h2s.lower()
        in_body = kw_clean in body.lower()
        
        # Check individual words (for partial matches)
        words = kw_clean.split()
        word_presence = {}
        for w in words:
            if len(w) > 3:  # skip tiny words like "in", "for", "los"
                word_presence[w] = full_text.count(w)
        
        # Determine status
        if count == 0:
            status = 'MISSING'
        elif count >= 5:
            status = 'OVERUSED'
        elif count >= 1 and (in_title or in_h1 or in_h2):
            status = 'STRONG'
        elif count >= 1:
            status = 'PRESENT'
        else:
            status = 'WEAK'
        
        results.append({
            'keyword': kw_clean,
            'count': count,
            'status': status,
            'in_title': in_title,
            'in_meta': in_meta,
            'in_h1': in_h1,
            'in_h2': in_h2,
            'in_body': in_body,
            'word_counts': word_presence,
        })
    
    return results


def format_report(url, results):
    """Format a keyword scan report."""
    lines = []
    lines.append(f"\nPage: {url}")
    lines.append("-" * 80)
    
    missing = [r for r in results if r['status'] == 'MISSING']
    present = [r for r in results if r['status'] in ('PRESENT', 'STRONG')]
    overused = [r for r in results if r['status'] == 'OVERUSED']
    
    if overused:
        lines.append(f"  OVERUSED ({len(overused)}):")
        for r in overused:
            locs = []
            if r['in_title']: locs.append('title')
            if r['in_h1']: locs.append('H1')
            if r['in_h2']: locs.append('H2')
            if r['in_meta']: locs.append('meta')
            if r['in_body']: locs.append('body')
            lines.append(f"    \"{r['keyword']}\" x{r['count']} in: {', '.join(locs)}")
    
    if missing:
        lines.append(f"  MISSING ({len(missing)}):")
        for r in missing:
            # Show which individual words ARE present
            present_words = [f"{w}({c})" for w, c in r['word_counts'].items() if c > 0]
            if present_words:
                lines.append(f"    \"{r['keyword']}\" - words found separately: {', '.join(present_words)}")
            else:
                lines.append(f"    \"{r['keyword']}\" - completely absent")
    
    if present:
        lines.append(f"  PRESENT ({len(present)}):")
        for r in present:
            locs = []
            if r['in_title']: locs.append('title')
            if r['in_h1']: locs.append('H1')
            if r['in_h2']: locs.append('H2')
            if r['in_meta']: locs.append('meta')
            if r['in_body']: locs.append('body')
            lines.append(f"    \"{r['keyword']}\" x{r['count']} in: {', '.join(locs)}")
    
    # Coverage summary
    total = len(results)
    present_count = len([r for r in results if r['status'] != 'MISSING'])
    lines.append(f"  Coverage: {present_count}/{total} keywords ({100*present_count//total}%)")
    
    return '\n'.join(lines)


# ── Run scan on [REDACTED_NAME] pages ──
if __name__ == '__main__':
    with open('clients/[REDACTED_NAME]-priority-crawl/[REDACTED_NAME]law-com-crawl.json') as f:
        crawl = json.load(f)
    
    page_lookup = {p['url']: p for p in crawl['pages']}
    
    # Keywords by page
    page_keywords = {
        'https://[REDACTED_NAME]law.com/practice-areas/expungement/': [
            'expungement lawyer los angeles', 'expungement los angeles',
            'expungement attorney los angeles', 'california dui expungement attorney',
            'lawyer for expungement', 'expunge lawyer near me'
        ],
        'https://[REDACTED_NAME]law.com/practice-areas/theft-crimes/': [
            'theft crimes lawyer', 'theft crimes attorney', 'theft lawyer los angeles',
            'los angeles theft attorney', 'theft crime attorney', 'theft criminal defense lawyer',
            'lawyer for theft'
        ],
        'https://[REDACTED_NAME]law.com/practice-areas/theft-crimes/robbery/': [
            'robbery lawyer', 'robbery lawyer los angeles', 'robbery defense lawyer',
            'robbery attorney', 'robbery attorney los angeles', 'robbery defense attorney',
            'armed robbery lawyer', 'los angeles robbery attorney', 'robbery defense lawyers',
            'robbery defence lawyers', 'lawyers for robbery'
        ],
        'https://[REDACTED_NAME]law.com/practice-areas/theft-crimes/embezzlement/': [
            'embezzlement lawyer los angeles', 'embezzlement lawyer', 'embezzlement attorney',
            'embezzlement defense attorney', 'embezzlement lawyers near me',
            'embezzlement lawyer near me', 'embezzlement attorneys near me'
        ],
        'https://[REDACTED_NAME]law.com/practice-areas/theft-crimes/petty-theft/': [
            'petty theft lawyer', 'petty theft attorney', 'petty theft lawyer los angeles',
            'petty theft attorney los angeles', 'petty theft lawyer near me',
            'petty theft attorney near me', 'los angeles petty theft attorney',
            'los angeles petty theft lawyer'
        ],
        'https://[REDACTED_NAME]law.com/practice-areas/theft-crimes/grand-theft/': [
            'grand theft attorney', 'grand theft lawyer', 'grand theft attorney los angeles',
            'los angeles grand theft attorney'
        ],
        'https://[REDACTED_NAME]law.com/practice-areas/theft-crimes/auto-theft/': [
            'auto theft attorney', 'auto theft lawyer', 'car theft lawyer',
            'grand theft auto lawyer', 'grand theft auto attorney',
            'attorney for stolen car', 'lawyer for stolen car'
        ],
    }
    
    print("=" * 80)
    print("[REDACTED_NAME] LAW - KEYWORD PRESENCE SCAN")
    print("=" * 80)
    
    for url, keywords in page_keywords.items():
        page = page_lookup.get(url)
        if not page:
            print(f"\nPage not found in crawl: {url}")
            continue
        
        results = scan_page_keywords(page, keywords)
        print(format_report(url, results))
    
    print("\n" + "=" * 80)
    print("SCAN COMPLETE")
    print("=" * 80)
