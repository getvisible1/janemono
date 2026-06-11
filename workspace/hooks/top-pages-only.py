#!/usr/bin/env python3
"""Block implementation docs that render non-top pages.

Main implementation docs should include homepage + priority service/location pages only.
Blogs, resources, tag/category/archive pages, utility pages, and unclassified normal pages
belong in backlog sheets or supporting analysis, not the client-facing top-pages DOCX.
"""
from __future__ import annotations

import argparse
import re
import sqlite3
import sys
from pathlib import Path
from urllib.parse import urlparse

sys.stdout.reconfigure(encoding='utf-8')

ALLOWED_PAGE_TYPES = {
    'home', 'homepage', 'service', 'service_page', 'service_location', 'geo_service_page',
    'practice_area', 'practice-area', 'location', 'product', 'industry', 'suite',
}
BLOCKED_PAGE_TYPES = {
    'blog', 'article', 'resource', 'news', 'category', 'tag', 'archive', 'author',
    'normal', 'utility', 'contact', 'about', 'terms_policy', 'error_page', 'support',
    'faq', 'event', 'case_study', 'login', 'search', 'filter', 'thank_you', 'admin',
}
BLOCKED_URL_PATTERNS = [
    (re.compile(p, re.I), label) for p, label in [
        (r'/tag(?:/|$)', 'tag archive'),
        (r'/tags(?:/|$)', 'tag archive'),
        (r'/category(?:/|$)', 'category archive'),
        (r'/service-category(?:/|$)', 'service category archive'),
        (r'/author(?:/|$)', 'author archive'),
        (r'/blog(?:/|$)', 'blog section/index'),
        (r'/news(?:/|$)', 'news section'),
        (r'/resources?(?:/|$)', 'resource section'),
        (r'/page/\d+(?:/|$)', 'pagination archive'),
        (r'/feed/?$', 'feed'),
        (r'/wp-(?:admin|content|includes)', 'WordPress system URL'),
        (r'/privacy|/terms|/cookie|/legal', 'policy page'),
        (r'/contact(?:/|$)', 'contact/support page'),
    ]
]


def normalize_url(url: str | None) -> str:
    if not url:
        return ''
    value = str(url).strip()
    if value.startswith('/'):
        return value.rstrip('/') or '/'
    parsed = urlparse(value)
    host = (parsed.netloc or '').lower()
    if host.startswith('www.'):
        host = host[4:]
    path = (parsed.path or '').rstrip('/') or '/'
    if not host:
        return path
    return f'{host}{path}'


def path_from_url(url: str | None) -> str:
    if not url:
        return ''
    value = str(url).strip()
    if value.startswith('/'):
        return value.rstrip('/') or '/'
    parsed = urlparse(value)
    return (parsed.path or '').rstrip('/') or '/'


def doc_pages(doc_text: str) -> list[tuple[str, str]]:
    """Return list of (heading_path, url) page sections from generated markdown."""
    pages: list[tuple[str, str]] = []
    matches = list(re.finditer(r'^##\s+([^\n]+?)\s*$', doc_text, flags=re.M))
    for idx, match in enumerate(matches):
        heading = match.group(1).strip()
        if heading.startswith('SW-') or heading.startswith('Section '):
            continue
        start = match.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(doc_text)
        chunk = doc_text[start:end]
        if is_source_only_interlink_section(chunk):
            continue
        url_match = re.search(r'^URL:\s+(https?://\S+)', chunk, flags=re.M)
        if url_match:
            pages.append((heading, url_match.group(1).strip()))
    return pages


def is_source_only_interlink_section(chunk: str) -> bool:
    """Allow URL-level source-page interlink sections promoted for PageRank actions."""
    return (
        '**SOURCE PAGE EDIT (`' in chunk
        and 'URL-level implementation actions' in chunk
        and '### Section 10: PageRank + Internal Links' in chunk
        and '### Section 7: H2-H6 Suggestions' not in chunk
    )


def main() -> int:
    parser = argparse.ArgumentParser(description='Ensure delivered implementation doc contains top pages only')
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--file', required=True)
    parser.add_argument('--db', default='data/rankings.db')
    args = parser.parse_args()

    doc_path = Path(args.file)
    if not doc_path.exists():
        print(f'ERROR: file not found: {doc_path}')
        return 2

    text = doc_path.read_text(encoding='utf-8', errors='ignore')
    pages = doc_pages(text)

    con = sqlite3.connect(args.db)
    con.row_factory = sqlite3.Row
    page_types: dict[str, str] = {}
    for row in con.execute('SELECT url, page_type FROM page_classifications WHERE audit_id=?', (args.audit_id,)):
        ptype = (row['page_type'] or '').strip().lower()
        url = row['url'] or ''
        for key in {normalize_url(url), path_from_url(url)}:
            if key:
                page_types[key] = ptype

    failures: list[str] = []
    for heading, url in pages:
        keys = [normalize_url(url), path_from_url(url), normalize_url(heading), path_from_url(heading)]
        ptype = next((page_types.get(k) for k in keys if page_types.get(k)), '')
        path = path_from_url(url) or heading

        for pattern, label in BLOCKED_URL_PATTERNS:
            if pattern.search(path):
                failures.append(f'{url} — blocked URL pattern: {label}')
                break
        else:
            if ptype in BLOCKED_PAGE_TYPES:
                failures.append(f'{url} — blocked page_type: {ptype}')
            elif ptype and ptype not in ALLOWED_PAGE_TYPES:
                failures.append(f'{url} — non-top page_type: {ptype}')
            elif not ptype and path not in ('/', ''):
                failures.append(f'{url} — missing classification; cannot prove this is a top page')

    print(f'[TOP-PAGES-ONLY] Audit {args.audit_id}')
    print(f'  Rendered page sections checked: {len(pages)}')
    print(f'  Allowed page types: {", ".join(sorted(ALLOWED_PAGE_TYPES))}')
    print(f'  Failures: {len(failures)}')

    if failures:
        print('\nFAILURES:')
        for item in failures[:80]:
            print(f'  FAIL: {item}')
        if len(failures) > 80:
            print(f'  ... {len(failures) - 80} more')
        print('\nFIX: regenerate the implementation doc without --all and with homepage + priority service/location pages only. Blog/tag/category/archive pages belong in a backlog sheet, not the main DOCX.')
        return 1

    print('\nPASS: Implementation doc contains top pages only')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
