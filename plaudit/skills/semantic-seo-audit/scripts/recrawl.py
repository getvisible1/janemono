"""
Recrawl target pages with full content extraction for semantic SEO analysis.
Usage: python recrawl.py <url_list_file> [--output clients/output.json]

url_list_file: text file with one URL per line
Output: JSON with H1, H2s, meta desc, word count, body content, internal links, schema
"""
import urllib.request
import ssl
import json
import re
import sys
import io
import time
import argparse

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace', line_buffering=True)

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE

def crawl_page(url):
    req = urllib.request.Request(url, headers={
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
    })
    resp = urllib.request.urlopen(req, context=ctx, timeout=15)
    html = resp.read().decode('utf-8', errors='replace')

    # Meta description (both attribute orders)
    meta_match = re.search(r'<meta\s+name=["\']description["\']\s+content=["\']([^"\']*)["\']', html, re.I)
    if not meta_match:
        meta_match = re.search(r'<meta\s+content=["\']([^"\']*?)["\']\s+name=["\']description["\']', html, re.I)
    meta_desc = meta_match.group(1) if meta_match else None

    # Title
    title_match = re.search(r'<title[^>]*>(.*?)</title>', html, re.DOTALL | re.I)
    title = re.sub(r'<[^>]+>', '', title_match.group(1)).strip() if title_match else None

    # H1s, H2s
    h1s = [re.sub(r'<[^>]+>', '', h).strip() for h in re.findall(r'<h1[^>]*>(.*?)</h1>', html, re.DOTALL | re.I)]
    h2s = [re.sub(r'<[^>]+>', '', h).strip() for h in re.findall(r'<h2[^>]*>(.*?)</h2>', html, re.DOTALL | re.I) if re.sub(r'<[^>]+>', '', h).strip()]

    # Body text
    body_match = re.search(r'<body[^>]*>(.*)</body>', html, re.DOTALL | re.I)
    body_text = ''
    word_count = 0
    if body_match:
        body = body_match.group(1)
        for tag in ['script', 'style', 'nav', 'header', 'footer']:
            body = re.sub(rf'<{tag}[^>]*>.*?</{tag}>', '', body, flags=re.DOTALL | re.I)
        body_text = re.sub(r'<[^>]+>', ' ', body)
        body_text = re.sub(r'\s+', ' ', body_text).strip()
        word_count = len(body_text.split())

    # Schema
    ld_matches = re.findall(r'<script\s+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', html, re.DOTALL | re.I)
    schema_types = []
    for ld in ld_matches:
        try:
            data = json.loads(ld)
            if isinstance(data, list):
                for item in data:
                    if isinstance(item, dict) and '@type' in item:
                        t = item['@type']
                        schema_types.extend(t if isinstance(t, list) else [t])
            elif isinstance(data, dict):
                if '@graph' in data:
                    for item in data['@graph']:
                        if isinstance(item, dict) and '@type' in item:
                            t = item['@type']
                            schema_types.extend(t if isinstance(t, list) else [t])
                elif '@type' in data:
                    t = data['@type']
                    schema_types.extend(t if isinstance(t, list) else [t])
        except:
            pass

    # FAQ check
    has_faq = bool(re.search(r'FAQ|Frequently Asked|Common Questions', html, re.I))

    # Internal links in content area
    main_match = re.search(r'<main[^>]*>(.*?)</main>', html, re.DOTALL | re.I)
    content_area = main_match.group(1) if main_match else (body_match.group(1) if body_match else '')
    for tag in ['nav', 'header', 'footer']:
        content_area = re.sub(rf'<{tag}[^>]*>.*?</{tag}>', '', content_area, flags=re.DOTALL | re.I)

    internal_links = []
    base_domain = re.search(r'https?://([^/]+)', url).group(1) if re.search(r'https?://([^/]+)', url) else ''
    for href, anchor in re.findall(r'<a\s+[^>]*href=["\']([^"\']*)["\'][^>]*>(.*?)</a>', content_area, re.DOTALL | re.I):
        anchor_clean = re.sub(r'<[^>]+>', '', anchor).strip()
        if (base_domain in href or href.startswith('/')) and anchor_clean and len(anchor_clean) > 1:
            internal_links.append({'href': href[:100], 'anchor': anchor_clean[:80]})

    return {
        'url': url,
        'title': title,
        'meta_description': meta_desc,
        'h1s': h1s,
        'h2s': h2s[:20],
        'word_count': word_count,
        'has_schema': len(schema_types) > 0,
        'schema_types': list(set(schema_types)),
        'has_faq': has_faq,
        'body_content': body_text[:3000],
        'internal_links_in_content': internal_links[:30],
        'html_length': len(html),
    }

def main():
    parser = argparse.ArgumentParser(description='Recrawl pages for semantic SEO analysis')
    parser.add_argument('url_file', help='Text file with one URL per line')
    parser.add_argument('--output', '-o', default='recrawl-output.json', help='Output JSON file')
    args = parser.parse_args()

    with open(args.url_file, 'r') as f:
        urls = [line.strip() for line in f if line.strip() and not line.startswith('#')]

    results = []
    for url in urls:
        try:
            data = crawl_page(url)
            results.append(data)
            meta = 'YES' if data['meta_description'] else 'NO'
            schema = 'YES' if data['has_schema'] else 'NO'
            print(f"{url[:70]:70s} | {data['word_count']:5d}w | Meta:{meta:3s} | Schema:{schema:3s}")
        except Exception as e:
            print(f"{url[:70]:70s} | ERROR: {e}")
            results.append({'url': url, 'error': str(e)})
        time.sleep(0.3)

    output = {'crawl_date': time.strftime('%Y-%m-%d'), 'total_pages': len(results), 'pages': results}
    with open(args.output, 'w', encoding='utf-8') as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    has_meta = sum(1 for r in results if r.get('meta_description'))
    has_schema = sum(1 for r in results if r.get('has_schema'))
    avg_words = sum(r.get('word_count', 0) for r in results) / len(results) if results else 0
    print(f"\nSaved {len(results)} pages to {args.output}")
    print(f"Meta: {has_meta}/{len(results)} | Schema: {has_schema}/{len(results)} | Avg words: {avg_words:.0f}")

if __name__ == '__main__':
    main()
