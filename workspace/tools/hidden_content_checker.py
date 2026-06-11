#!/usr/bin/env python3
"""Detect hidden/modal/overlay headings that should not be treated as page content.

Sources:
- Preferred: crawl JSON fields produced by seo-crawler (`hidden_heading_candidates`).
- Fallback: suspicious heading strings already present in older crawl JSONs.

This catches cases like age-gate overlays where Google/source sees an H2 such as
"Welcome to our Page", but the visible page content does not.
"""
import argparse
import json
import sys
from pathlib import Path
from urllib.parse import urlparse

SUSPICIOUS_HEADING_TEXT = {
    'welcome to our page',
    'please verify your age to enter',
    'age verification',
    'verify your age',
    'cookie settings',
    'privacy preferences',
}


def load_pages(crawl_path):
    path = Path(crawl_path)
    if path.is_dir():
        candidates = sorted(path.glob('*crawl*.json'), key=lambda p: p.stat().st_mtime, reverse=True)
        if not candidates:
            raise SystemExit(f'No crawl JSON found in directory: {crawl_path}')
        path = candidates[0]
    data = json.loads(path.read_text(encoding='utf-8'))
    pages = data.get('pages', data if isinstance(data, list) else [])
    if not isinstance(pages, list):
        raise SystemExit(f'Could not read pages from crawl JSON: {path}')
    return path, pages


def dedup_url(url):
    parsed = urlparse(url or '')
    return (parsed.scheme.lower(), parsed.netloc.lower().replace('www.', ''), parsed.path.rstrip('/'))


def page_in_scope(page_url, scoped_urls):
    if not scoped_urls:
        return True
    return dedup_url(page_url) in {dedup_url(u) for u in scoped_urls}


def detect_issues(pages, scoped_urls=None):
    issues = []
    for page in pages:
        url = page.get('url', '')
        if not page_in_scope(url, scoped_urls):
            continue
        for item in page.get('hidden_heading_candidates') or []:
            text = (item.get('text') or '').strip()
            if not text:
                continue
            issues.append({
                'url': url,
                'level': item.get('level', ''),
                'text': text,
                'reason': item.get('reason') or 'hidden/modal/overlay context',
                'source': 'crawler_hidden_heading_candidates',
                'ancestor_id': item.get('ancestor_id', ''),
                'ancestor_class': item.get('ancestor_class', ''),
            })

        # Backward-compatible fallback for older crawls that included overlay
        # headings but did not yet include hidden_heading_candidates.
        if not page.get('hidden_heading_candidates'):
            for heading in page.get('heading_sequence') or []:
                text = (heading.get('text') or '').strip()
                if text.lower() in SUSPICIOUS_HEADING_TEXT:
                    issues.append({
                        'url': url,
                        'level': heading.get('level', ''),
                        'text': text,
                        'reason': 'suspicious boilerplate/overlay heading in crawl output',
                        'source': 'legacy_heading_text_fallback',
                        'ancestor_id': '',
                        'ancestor_class': '',
                    })
    return issues


def main():
    ap = argparse.ArgumentParser(description='Detect hidden/modal/overlay headings in crawl output')
    ap.add_argument('--crawl', required=True, help='Crawl JSON file or directory containing crawl JSON')
    ap.add_argument('--urls', nargs='*', help='Optional URL scope')
    ap.add_argument('--json', action='store_true', help='Emit JSON')
    ap.add_argument('--max-print', type=int, default=25)
    args = ap.parse_args()

    crawl_path, pages = load_pages(args.crawl)
    issues = detect_issues(pages, args.urls)
    payload = {
        'crawl': str(crawl_path),
        'pages_checked': len([p for p in pages if page_in_scope(p.get('url', ''), args.urls)]),
        'issue_count': len(issues),
        'issues': issues,
    }

    if args.json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        print(f"Hidden content check: {payload['issue_count']} issue(s) across {payload['pages_checked']} page(s)")
        for issue in issues[:args.max_print]:
            print(f"- {issue['url']} | {issue['level']} | {issue['text']} | {issue['reason']} [{issue['source']}]")
        if len(issues) > args.max_print:
            print(f"... {len(issues) - args.max_print} more")

    return 1 if issues else 0


if __name__ == '__main__':
    sys.exit(main())
