#!/usr/bin/env python3
"""
Hook: section10-actionability.py

Blocks delivery when DB-backed internal-link implementation actions exist but the
rendered Section 10 does not expose implementation-ready editor instructions.

This specifically prevents the failure mode where hooks are green but Section 10
only shows DB IDs / "No new internal link actions needed" / backlog language
instead of concrete current-page FIND/REPLACE link edits.
"""

from __future__ import annotations

import argparse
import re
import sqlite3
import sys
from pathlib import Path
from urllib.parse import urlparse

sys.stdout.reconfigure(encoding='utf-8')

FIND_LABEL = '**FIND THIS TEXT (search for this exact text on the page):**'
REPLACE_LABEL = '**REPLACE WITH (paste this exactly):**'
LINK_LABEL = '**Link TO:**'
ANCHOR_LABEL = '**Anchor text:**'
DB_ID_PATTERN = re.compile(r'\*\*DB ID:\*\*\s*(\d+)')
ACTION_TYPES = {
    'contextual_cross_link',
    'needs_contextual_sentence',
    'internal_link_add',
}
STATUSES = {'planned', 'approved', 'pending'}


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description='Validate Section 10 renders DB-backed internal-link actions as FIND/REPLACE edits')
    p.add_argument('--audit-id', type=int, required=True)
    p.add_argument('--file', required=True)
    p.add_argument('--db', default='data/rankings.db')
    return p.parse_args()


def normalize_url(url: str) -> str:
    raw = (url or '').strip().strip('`').strip()
    if not raw:
        return ''
    parsed = urlparse(raw)
    scheme = parsed.scheme or 'https'
    netloc = parsed.netloc.lower()
    if netloc.startswith('www.'):
        netloc = netloc[4:]
    path = parsed.path or '/'
    if path != '/' and path.endswith('/'):
        path = path[:-1]
    return f'{scheme}://{netloc}{path}'


def page_sections(doc_text: str):
    matches = list(re.finditer(r'^##\s+(/[^\n]*)$', doc_text, flags=re.M))
    for i, m in enumerate(matches):
        path = m.group(1).strip()
        start = m.start()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(doc_text)
        chunk = doc_text[start:end]
        url_match = re.search(r'^URL:\s+(https?://\S+)', chunk, flags=re.M)
        if url_match:
            yield path, normalize_url(url_match.group(1)), chunk


def get_section10(chunk: str) -> str:
    m = re.search(r'^### Section 10: PageRank \+ Internal Links\s*(.*?)(?=^### |\Z)', chunk, flags=re.M | re.S)
    return m.group(1).strip() if m else ''


def split_action_blocks(section10: str) -> list[str]:
    starts = list(re.finditer(r'^\d+\. \*\*Link TO:\*\*', section10, flags=re.M))
    blocks: list[str] = []
    for i, match in enumerate(starts):
        end = starts[i + 1].start() if i + 1 < len(starts) else len(section10)
        blocks.append(section10[match.start():end].strip())
    return blocks


def block_has_find_replace(block: str) -> bool:
    return all(label in block for label in (LINK_LABEL, ANCHOR_LABEL, FIND_LABEL, REPLACE_LABEL))


def load_actions(conn: sqlite3.Connection, audit_id: int) -> dict[str, list[sqlite3.Row]]:
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        """
        SELECT id, page_url, target_url, action_family, action_type, status,
               anchor_text, find_text, replace_text
        FROM implementation_actions
        WHERE audit_id = ?
          AND action_family = 'internal_link_add'
          AND COALESCE(status, 'planned') IN ('planned', 'approved', 'pending')
          AND COALESCE(target_url, '') != ''
        ORDER BY id
        """,
        (audit_id,),
    ).fetchall()
    by_page: dict[str, list[sqlite3.Row]] = {}
    for row in rows:
        if row['action_type'] not in ACTION_TYPES:
            continue
        by_page.setdefault(normalize_url(row['page_url']), []).append(row)
    return by_page


def main() -> int:
    args = parse_args()
    doc_path = Path(args.file)
    db_path = Path(args.db)
    if not doc_path.exists():
        print(f'ERROR: file not found: {args.file}')
        return 1
    if not db_path.exists():
        print(f'ERROR: database not found: {args.db}')
        return 1

    doc_text = doc_path.read_text(encoding='utf-8', errors='ignore')
    conn = sqlite3.connect(args.db)
    actions_by_page = load_actions(conn, args.audit_id)
    conn.close()

    doc_sections = {url: (path, get_section10(chunk)) for path, url, chunk in page_sections(doc_text)}
    failures: list[str] = []
    pages_with_actions = 0
    pages_with_rendered_actions = 0
    total_db_actions = 0

    # Only validate pages included in this rendered deliverable. A Phase 1 doc may
    # intentionally exclude blog/location/backlog pages even though the DB already
    # contains actions for them.
    for page_url, (path, s10) in sorted(doc_sections.items(), key=lambda item: item[1][0]):
        actions = actions_by_page.get(page_url, [])
        if not actions:
            continue
        total_db_actions += len(actions)
        pages_with_actions += 1
        if not s10:
            failures.append(f'{path}: has {len(actions)} DB-backed internal-link action(s), but Section 10 is missing')
            continue

        blocks = split_action_blocks(s10)
        valid_blocks = [block for block in blocks if block_has_find_replace(block)]
        if valid_blocks:
            pages_with_rendered_actions += 1
        else:
            failures.append(f'{path}: has {len(actions)} DB-backed internal-link action(s), but Section 10 has no implementation-ready Link TO + anchor + FIND THIS TEXT + REPLACE WITH block')

        if 'No new internal link actions needed on this page.' in s10 and valid_blocks:
            failures.append(f'{path}: Section 10 mixes actionable internal-link edits with "No new internal link actions needed"')
        if 'No new internal link actions needed on this page.' in s10 and not valid_blocks:
            failures.append(f'{path}: has DB-backed internal-link action(s), but Section 10 says no new actions are needed')

        for action in actions:
            missing_fields = [field for field in ('anchor_text', 'find_text', 'replace_text') if not (action[field] or '').strip()]
            if missing_fields:
                failures.append(f'{path}: implementation_actions ID {action["id"]} is missing required materialized field(s): {", ".join(missing_fields)}')

    print(f'[SECTION10-ACTIONABILITY] Audit {args.audit_id}')
    print(f'  DB-backed internal-link actions: {total_db_actions}')
    print(f'  Pages with DB-backed actions: {pages_with_actions}')
    print(f'  Pages with rendered FIND/REPLACE actions: {pages_with_rendered_actions}')
    print(f'  Failures: {len(failures)}')

    if failures:
        print('\nFAILURES:')
        for failure in failures[:80]:
            print(f'  FAIL: {failure}')
        if len(failures) > 80:
            print(f'  ... {len(failures) - 80} more failures omitted')
        print('\nFIX: Regenerate through the implementation pipeline/materializer so Section 10 renders DB-backed current-page FIND/REPLACE link edits. Do not hand-wave with backlog/no-action text when implementation_actions rows exist.')
        return 1

    print('\nPASS: Every page with DB-backed internal-link actions renders implementation-ready Section 10 FIND/REPLACE link edits')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
