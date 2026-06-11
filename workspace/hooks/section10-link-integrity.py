#!/usr/bin/env python3
"""
Hook: section10-link-integrity.py

Blocks delivery when Section 10 internal-link output is missing concrete examples,
points a page at itself, or omits the PageRank evidence line that frames the action.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

sys.stdout.reconfigure(encoding='utf-8')

FIND_LABEL = '**FIND THIS TEXT (search for this exact text on the page):**'
REPLACE_LABEL = '**REPLACE WITH (paste this exactly):**'
ANCHOR_LABEL = '**Anchor text:**'
PAGERANK_PREFIX = '- PageRank:'
PAGERANK_SOURCE = '*Source: pagerank_scores'


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description='Validate Section 10 internal-link integrity')
    p.add_argument('--audit-id', type=int, required=True)
    p.add_argument('--file', required=True)
    return p.parse_args()


def normalize_url(url: str, *, origin: str = '') -> str:
    raw = (url or '').strip().strip('`').strip()
    if not raw:
        return ''
    if raw.startswith('/'):
        base = urlparse(origin or '[URL_REDACTED]')
        raw = f'{base.scheme or "https"}://{base.netloc or "example.com"}{raw}'
    parsed = urlparse(raw)
    scheme = parsed.scheme or 'https'
    netloc = parsed.netloc.lower().replace('www.', '')
    path = parsed.path or '/'
    if path != '/' and path.endswith('/'):
        path = path[:-1]
    return f'{scheme}://{netloc}{path}'


def page_sections(doc_text: str):
    matches = list(re.finditer(r'^##\s+(/[^\n]*)$', doc_text, flags=re.M))
    sections = []
    for i, m in enumerate(matches):
        path = m.group(1).strip()
        start = m.start()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(doc_text)
        chunk = doc_text[start:end]
        url_match = re.search(r'^URL:\s+(https?://\S+)', chunk, flags=re.M)
        if url_match:
            sections.append((path, url_match.group(1).strip(), chunk))
    return sections


def get_section10(chunk: str) -> str:
    m = re.search(r'^### Section 10: PageRank \+ Internal Links\s*(.*?)(?=^### |\Z)', chunk, flags=re.M | re.S)
    return m.group(1).strip() if m else ''


def split_action_blocks(section10: str) -> list[str]:
    starts = list(re.finditer(r'^\d+\. \*\*Link TO:\*\*', section10, flags=re.M))
    blocks: list[str] = []
    for i, match in enumerate(starts):
        start = match.start()
        end = starts[i + 1].start() if i + 1 < len(starts) else len(section10)
        blocks.append(section10[start:end].strip())
    return blocks


def line_value(block: str, label: str) -> str:
    for line in block.splitlines():
        if label in line:
            return line.split(label, 1)[1].strip()
    return ''


def block_targets(block: str, origin_url: str) -> list[str]:
    raw = line_value(block, '**Link TO:**')
    if not raw:
        return []
    targets = []
    for item in raw.split(','):
        cleaned = item.strip().strip('`').strip()
        if cleaned:
            targets.append(normalize_url(cleaned, origin=origin_url))
    return [t for t in targets if t]


def validate_section10(doc_text: str) -> list[str]:
    failures: list[str] = []

    for path, page_url, chunk in page_sections(doc_text):
        s10 = get_section10(chunk)
        if not s10:
            continue

        source_only = is_source_only_interlink_section(chunk)
        if PAGERANK_PREFIX not in s10 and not source_only:
            failures.append(f'{path}: missing PageRank summary line in Section 10')
        if PAGERANK_SOURCE not in s10 and not source_only:
            failures.append(f'{path}: missing pagerank_scores source line in Section 10')

        current_url = normalize_url(page_url)
        for block in split_action_blocks(s10):
            if not line_value(block, ANCHOR_LABEL):
                failures.append(f'{path}: actionable Section 10 block missing anchor text example')
            find_value = line_value(block, FIND_LABEL)
            if not find_value:
                failures.append(f'{path}: actionable Section 10 block missing FIND THIS TEXT example')
            replace_value = line_value(block, REPLACE_LABEL)
            if not replace_value:
                failures.append(f'{path}: actionable Section 10 block missing REPLACE WITH example')

            for target in block_targets(block, page_url):
                if target == current_url:
                    failures.append(f'{path}: Section 10 block points the page at itself ({target})')

    return failures


def is_source_only_interlink_section(chunk: str) -> bool:
    return (
        '**SOURCE PAGE EDIT (`' in chunk
        and 'URL-level implementation actions' in chunk
        and '### Section 10: PageRank + Internal Links' in chunk
        and '### Section 7: H2-H6 Suggestions' not in chunk
    )


def main() -> int:
    args = parse_args()
    doc_path = Path(args.file)
    if not doc_path.exists():
        print(f'ERROR: file not found: {args.file}')
        return 1

    doc_text = doc_path.read_text(encoding='utf-8', errors='ignore')
    failures = validate_section10(doc_text)

    print(f'[SECTION10-LINK-INTEGRITY] Audit {args.audit_id}')
    print(f'  Failures: {len(failures)}')

    if failures:
        print('\nFAILURES:')
        for failure in failures:
            print(f'  FAIL: {failure}')
        return 1

    print('\nPASS: Section 10 internal-link blocks have PageRank context, examples, and no self-links')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
