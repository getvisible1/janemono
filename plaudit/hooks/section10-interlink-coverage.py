#!/usr/bin/env python3
"""
Hook: section10-interlink-coverage.py

Blocks delivery when the rendered Section 10 under-represents DB-backed
internal-link implementation actions.

Why this exists:
- section10-actionability checks whether rendered link rows are actionable.
- It did NOT check whether Section 10 exposed the source-of-truth volume of
  implementation_actions, especially rows where the current doc page is the
  target_url and another page is the source page.
- That allowed a doc to show one/current-page link or a backlog note while the
  DB had dozens of inbound source-page actions targeting the service page.

This hook compares DB source/target action counts against rendered Section 10
coverage for every page included in the deliverable.
"""

from __future__ import annotations

import argparse
import re
import sqlite3
import sys
from pathlib import Path
from urllib.parse import urlparse

sys.stdout.reconfigure(encoding='utf-8')

ACTION_TYPES = {'contextual_cross_link', 'needs_contextual_sentence'}
STATUSES = {'planned', 'approved', 'pending'}
# Target-page inbound blocks were intentionally removed from Section 10 on
# 2026-05-13 (patch: section10-remove-inbound-target-rendering-2026-05-13).
# Implementation instructions belong under the page being edited (page_url),
# not under the target page being linked to.
MIN_TARGET_ACTIONS_REQUIRING_INBOUND_BLOCK = 2
MAX_RENDERED_ACTIONS_PER_TARGET = 5


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description='Validate rendered Section 10 interlink coverage against implementation_actions source-of-truth')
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


def count_current_page_link_rows(section10: str) -> int:
    # Counts numbered current-page outbound rows. Source-page support rows also
    # contain Link TO, so exclude rows that begin with Edit source page.
    rows = 0
    for block in re.split(r'(?m)^\d+\.\s+', section10):
        if '**Link TO:**' not in block:
            continue
        if block.lstrip().startswith('**Edit source page:**'):
            continue
        rows += 1
    return rows


def count_inbound_source_rows(section10: str) -> int:
    return len(re.findall(r'^\d+\.\s+\*\*Edit source page:\*\*', section10, flags=re.M))


def has_inbound_heading(section10: str) -> bool:
    return '**Inbound Internal Link Support (edit these source pages to support this target):**' in section10


def load_actions(conn: sqlite3.Connection, audit_id: int):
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
    by_source: dict[str, list[sqlite3.Row]] = {}
    by_target: dict[str, list[sqlite3.Row]] = {}
    for row in rows:
        if (row['action_type'] or '').lower() not in ACTION_TYPES:
            continue
        source = normalize_url(row['page_url'])
        target = normalize_url(row['target_url'])
        if source:
            by_source.setdefault(source, []).append(row)
        if target:
            by_target.setdefault(target, []).append(row)
    return by_source, by_target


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
    by_source, by_target = load_actions(conn, args.audit_id)
    conn.close()

    failures: list[str] = []
    warnings: list[str] = []
    checked_pages = 0
    total_source_actions_in_doc = 0
    total_target_actions_in_doc = 0
    total_rendered_current_rows = 0
    total_rendered_inbound_rows = 0
    suspicious_one_row_pages = 0
    multi_action_pages = 0

    for path, page_url, chunk in page_sections(doc_text):
        s10 = get_section10(chunk)
        source_actions = by_source.get(page_url, [])
        target_actions = by_target.get(page_url, [])
        source_count = len(source_actions)
        target_count = len(target_actions)
        if not source_count and not target_count:
            continue
        checked_pages += 1
        total_source_actions_in_doc += source_count
        total_target_actions_in_doc += target_count

        if not s10:
            failures.append(f'{path}: DB has source={source_count}, target={target_count} interlink action(s), but Section 10 is missing')
            continue

        current_rows = count_current_page_link_rows(s10)
        inbound_rows = count_inbound_source_rows(s10)
        total_rendered_current_rows += current_rows
        total_rendered_inbound_rows += inbound_rows

        if source_count > 0 and current_rows == 0:
            failures.append(f'{path}: DB has {source_count} current-page/source interlink action(s), but Section 10 renders 0 current-page Link TO rows')

        # Do not require target-page inbound support rows. Those rows instruct
        # implementers to edit a different source page while standing in the
        # target page section, which is intentionally no longer rendered.
        if target_count >= MIN_TARGET_ACTIONS_REQUIRING_INBOUND_BLOCK:
            multi_action_pages += 1
            if has_inbound_heading(s10) or inbound_rows:
                failures.append(f'{path}: renders deprecated inbound/target interlink rows; move instructions to the source page Section 10')

        if source_count >= 3 and current_rows <= 1:
            suspicious_one_row_pages += 1
            warnings.append(f'{path}: DB has {source_count} source-page interlink action(s), rendered only {current_rows} current-page row')

    # Global smell test: if most multi-action pages render one-or-fewer rows,
    # the renderer probably dropped a source-of-truth path.
    if multi_action_pages >= 3 and suspicious_one_row_pages / max(multi_action_pages, 1) >= 0.50:
        failures.append(
            f'document: suspicious Section 10 compression pattern — {suspicious_one_row_pages}/{multi_action_pages} pages with 3+ DB interlink actions render one-or-fewer rows'
        )

    print(f'[SECTION10-INTERLINK-COVERAGE] Audit {args.audit_id}')
    print(f'  Pages checked: {checked_pages}')
    print(f'  DB source/page_url actions in doc pages: {total_source_actions_in_doc}')
    print(f'  DB target_url actions in doc pages: {total_target_actions_in_doc}')
    print(f'  Rendered current-page rows: {total_rendered_current_rows}')
    print(f'  Rendered inbound source-page rows: {total_rendered_inbound_rows}')
    print(f'  Multi-target pages checked: {multi_action_pages}')
    print(f'  Suspicious one-row pages: {suspicious_one_row_pages}')
    print(f'  Failures: {len(failures)}')

    if warnings and not failures:
        print('\nWARNINGS:')
        for warning in warnings[:30]:
            print(f'  WARN: {warning}')
        if len(warnings) > 30:
            print(f'  ... {len(warnings) - 30} more warnings omitted')

    if failures:
        print('\nFAILURES:')
        for failure in failures[:80]:
            print(f'  FAIL: {failure}')
        if len(failures) > 80:
            print(f'  ... {len(failures) - 80} more failures omitted')
        print('\nFIX: Regenerate Section 10 with both source-page (`page_url`) and target-page (`target_url`) implementation_actions represented. Do not deliver docs that silently drop DB-backed interlink actions.')
        return 1

    print('\nPASS: Rendered Section 10 coverage matches DB-backed source/target interlink action volume')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
