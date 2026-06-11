#!/usr/bin/env python3
"""
Hook: section10-contract.py

Block delivery when Section 10 drifts away from the baked-in internal-link contract:
- actionable link blocks must use exact FIND THIS TEXT / REPLACE WITH labels
- old ADD THIS NEW SENTENCE / Decision wording must not appear
- every internal-link implementation block must be framed as a source-page edit:
  edit the current page's body copy, using text that exists on that current/source
  page. The linked page is only the destination.
- target-page inbound/support blocks and supplemental source-page appendices are
  blocked because they ask the implementer to edit a page outside the section.
"""

from __future__ import annotations

import argparse
import re
import sqlite3
import sys
from pathlib import Path
from urllib.parse import urlparse

sys.stdout.reconfigure(encoding='utf-8')

LOW_PR_THRESHOLD = 0.001


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description='Validate baked-in Section 10 contract')
    p.add_argument('--audit-id', type=int, required=True)
    p.add_argument('--file', required=True)
    p.add_argument('--db', default='data/rankings.db')
    return p.parse_args()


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
    return m.group(1) if m else ''


def normalize_url(url: str) -> str:
    if not url:
        return ''
    parsed = urlparse(url.strip())
    scheme = parsed.scheme or 'https'
    netloc = parsed.netloc.lower().replace('www.', '')
    path = parsed.path or '/'
    if path != '/' and path.endswith('/'):
        path = path[:-1]
    return f'{scheme}://{netloc}{path}'


def load_page_state(conn: sqlite3.Connection, audit_id: int) -> dict[str, dict]:
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        """
        SELECT p.url,
               COALESCE(p.pagerank, p.pagerank_score, 0) AS pagerank,
               COALESCE(i.internal_links_in, 0) AS links_in,
               COALESCE(i.is_orphan, 0) AS is_orphan
        FROM pagerank_scores p
        LEFT JOIN internal_link_depth i
          ON i.audit_id = p.audit_id AND (i.url = p.url OR REPLACE(REPLACE(i.url, 'https://www.', 'https://'), 'http://www.', 'http://') = REPLACE(REPLACE(p.url, 'https://www.', 'https://'), 'http://www.', 'http://'))
        WHERE p.audit_id = ?
        """,
        (audit_id,),
    ).fetchall()
    state: dict[str, dict] = {}
    for row in rows:
        state[normalize_url(row['url'])] = {
            'pagerank': float(row['pagerank'] or 0),
            'links_in': int(row['links_in'] or 0),
            'is_orphan': int(row['is_orphan'] or 0),
        }
    return state


def is_weak_page(path: str, meta: dict | None) -> bool:
    if not meta:
        return False
    if path == '/':
        return False
    return bool(meta['pagerank'] < LOW_PR_THRESHOLD or meta['is_orphan'] or meta['links_in'] <= 1)


def main() -> int:
    args = parse_args()
    doc_path = Path(args.file)
    if not doc_path.exists():
        print(f'ERROR: file not found: {args.file}')
        return 1

    doc_text = doc_path.read_text(encoding='utf-8', errors='ignore')
    sections = page_sections(doc_text)
    conn = sqlite3.connect(args.db)
    page_state = load_page_state(conn, args.audit_id)
    conn.close()

    failures: list[str] = []
    if '## Supplemental Internal Link Equity Plan' in doc_text:
        failures.append('document: supplemental internal-link equity appendix must not appear in the final implementation doc')

    actionable_sections = 0
    weak_sections_checked = 0

    for path, page_url, chunk in sections:
        s10 = get_section10(chunk)
        if not s10:
            continue
        has_action = '**Link TO:**' in s10
        if not has_action:
            continue
        actionable_sections += 1

        has_current_page_find = '**FIND THIS TEXT (search for this exact text on the page):**' in s10
        has_source_page_find = '**FIND THIS TEXT (search for this exact text on the source page):**' in s10
        has_exact_find = has_current_page_find or has_source_page_find
        has_exact_replace = '**REPLACE WITH (paste this exactly):**' in s10
        is_source_page_support_block = '**To strengthen this page, make these inbound internal-link edits on other relevant source pages:**' in s10
        is_inbound_support_block = '**Inbound Internal Link Support (edit these source pages to support this target):**' in s10
        is_current_page_block = '**SOURCE PAGE EDIT (`' in s10
        has_legacy_current_page_frame = '**On this page (`' in s10

        if not has_exact_find:
            failures.append(f'{path}: missing exact FIND THIS TEXT label in Section 10 actionable block')
        if not has_exact_replace:
            failures.append(f'{path}: missing exact REPLACE WITH label in Section 10 actionable block')
        if has_legacy_current_page_frame:
            failures.append(f'{path}: Section 10 uses ambiguous "On this page" wording; use SOURCE PAGE EDIT and make clear the target is only the link destination')

        banned_literals = [
            '**FIND:**',
            '**REPLACE WITH:**',
            '**ADD THIS NEW SENTENCE:**',
            '**Decision:**',
        ]
        for literal in banned_literals:
            if literal in s10:
                failures.append(f'{path}: contains banned legacy Section 10 wording {literal}')

        if '**EDIT THIS OTHER PAGE:**' in s10:
            failures.append(f'{path}: Section 10 must not tell the editor to leave the current page and edit another page')
        if '**Source page URL:**' in s10:
            failures.append(f'{path}: Section 10 must not render source-page-only target-mode labels')
        if '**TARGET PAGE TO STRENGTHEN (this current page section):**' in s10:
            failures.append(f'{path}: Section 10 must not render target-page strengthening labels in the implementation doc')
        if is_source_page_support_block:
            failures.append(f'{path}: Section 10 must not render source-page support mode in the implementation doc')

        meta = page_state.get(normalize_url(page_url))
        if is_weak_page(path, meta):
            weak_sections_checked += 1
        if has_action and not is_current_page_block:
            failures.append(f'{path}: actionable Section 10 block must be framed as a SOURCE PAGE EDIT using copy from the current/source page')

    print(f'[SECTION10-CONTRACT] Audit {args.audit_id}')
    print(f'  Actionable Section 10 blocks checked: {actionable_sections}')
    print(f'  Weak-page Section 10 blocks checked: {weak_sections_checked}')
    print(f'  Failures: {len(failures)}')

    if failures:
        print('\nFAILURES:')
        for item in failures:
            print(f'  FAIL: {item}')
        return 1

    print('\nPASS: Section 10 matches the baked-in actionable FIND/REPLACE contract')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
