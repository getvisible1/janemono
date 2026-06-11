#!/usr/bin/env python3
"""
Hook: pagerank-examples-required.py

Blocks delivery when DB-backed PageRank/internal-link actions are not visible as
implementation examples in the rendered document.

Every actionable implementation_actions.internal_link_add row must render its
own editor-ready block with:
- Link TO
- Anchor text
- FIND THIS TEXT
- REPLACE WITH
- DB ID

This is intentionally stricter than Section 10 coverage/actionability checks.
Those can pass when a document has some good link examples; this gate compares
the source-of-truth action rows against the rendered doc one by one.
"""

from __future__ import annotations

import argparse
import re
import sqlite3
import sys
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

sys.stdout.reconfigure(encoding='utf-8')

FIND_TEXT_PATTERN = re.compile(r'\*\*FIND THIS TEXT\b', flags=re.I)
REPLACE_WITH_PATTERN = re.compile(r'\*\*REPLACE WITH\b', flags=re.I)
LINK_TO_PATTERN = re.compile(r'\*\*Link TO:\*\*', flags=re.I)
ANCHOR_TEXT_PATTERN = re.compile(r'\*\*Anchor text:\*\*', flags=re.I)
ACTION_START_PATTERN = re.compile(r'(?m)^\s*\d+\.\s+\*\*(?:Link TO|Edit source page):\*\*')
ACTIONABLE_STATUSES = {'planned', 'approved', 'pending', 'ready'}
BLOCKING_STATUSES = {'done', 'superseded', 'rejected', 'quarantined', 'needs_human_review'}
PAGE_HEADING_PATTERN = re.compile(r'(?m)^##\s+([^\n]+?)\s*$')


@dataclass(frozen=True)
class LinkAction:
    id: int
    page_url: str
    target_url: str
    action_type: str
    status: str
    anchor_text: str
    find_text: str
    replace_text: str


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description='Require every DB-backed PageRank/internal-link action to render a concrete FIND/REPLACE example'
    )
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--file', required=True)
    parser.add_argument('--db', default='data/rankings.db')
    return parser.parse_args()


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


def path_from_url(url: str) -> str:
    normalized = normalize_url(url)
    if not normalized:
        return ''
    parsed = urlparse(normalized)
    return parsed.path or '/'


def load_actions(conn: sqlite3.Connection, audit_id: int) -> list[LinkAction]:
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        """
        SELECT id, page_url, target_url, action_type, status,
               anchor_text, find_text, replace_text
        FROM implementation_actions
        WHERE audit_id = ?
          AND action_family = 'internal_link_add'
          AND COALESCE(target_url, '') != ''
        ORDER BY id
        """,
        (audit_id,),
    ).fetchall()

    actions: list[LinkAction] = []
    for row in rows:
        status = (row['status'] or 'planned').strip().lower()
        if status in BLOCKING_STATUSES:
            continue
        if ACTIONABLE_STATUSES and status not in ACTIONABLE_STATUSES:
            # Unknown active statuses should not silently bypass the gate.
            status = status or 'planned'
        actions.append(
            LinkAction(
                id=int(row['id']),
                page_url=normalize_url(row['page_url']),
                target_url=normalize_url(row['target_url']),
                action_type=(row['action_type'] or '').strip(),
                status=status,
                anchor_text=(row['anchor_text'] or '').strip(),
                find_text=(row['find_text'] or '').strip(),
                replace_text=(row['replace_text'] or '').strip(),
            )
        )
    return actions


def split_rendered_action_blocks(doc_text: str) -> list[str]:
    starts = list(ACTION_START_PATTERN.finditer(doc_text))
    blocks: list[str] = []
    for index, match in enumerate(starts):
        start = match.start()
        end = starts[index + 1].start() if index + 1 < len(starts) else len(doc_text)
        next_heading = re.search(r'(?m)^\s*#{2,4}\s+', doc_text[start:end])
        if next_heading and next_heading.start() > 0:
            end = start + next_heading.start()
        blocks.append(doc_text[start:end].strip())
    return blocks


def split_page_sections(doc_text: str) -> dict[str, str]:
    sections: dict[str, str] = {}
    matches = list(PAGE_HEADING_PATTERN.finditer(doc_text))
    for index, match in enumerate(matches):
        raw_heading = (match.group(1) or '').strip()
        if not raw_heading.startswith('/'):
            continue
        start = match.start()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(doc_text)
        block = doc_text[start:end]
        path = raw_heading.split()[0].strip().strip('`')
        if path:
            sections[path] = block
            if path != '/' and path.endswith('/'):
                sections[path[:-1]] = block
    return sections


def db_id_pattern(action_id: int) -> re.Pattern[str]:
    return re.compile(rf'\*\*DB ID(?: \(implementation_actions\))?:\*\*\s*{action_id}\b')


def block_for_action(blocks: list[str], action_id: int) -> str:
    pattern = db_id_pattern(action_id)
    for block in blocks:
        if pattern.search(block):
            return block
    return ''


def validate_action_block(action: LinkAction, block: str) -> list[str]:
    failures: list[str] = []
    label_checks = [
        (LINK_TO_PATTERN, 'Link TO'),
        (ANCHOR_TEXT_PATTERN, 'Anchor text'),
        (FIND_TEXT_PATTERN, 'FIND THIS TEXT'),
        (REPLACE_WITH_PATTERN, 'REPLACE WITH'),
    ]
    for pattern, label in label_checks:
        if not pattern.search(block):
            failures.append(f'missing {label} label')

    target_path = path_from_url(action.target_url)
    if target_path and target_path not in block and action.target_url not in block:
        failures.append(f'target URL/path not shown ({target_path})')

    if action.anchor_text and action.anchor_text.lower() not in block.lower():
        failures.append(f'anchor text not shown ({action.anchor_text})')

    return failures


def check_document(doc_text: str, actions: list[LinkAction]) -> tuple[list[str], int]:
    page_sections = split_page_sections(doc_text)
    failures: list[str] = []
    rendered = 0

    for action in actions:
        missing_payload = [
            field
            for field, value in (
                ('anchor_text', action.anchor_text),
                ('find_text', action.find_text),
                ('replace_text', action.replace_text),
            )
            if not value
        ]
        if missing_payload:
            failures.append(
                f'implementation_actions {action.id}: DB row is missing materialized payload field(s): {", ".join(missing_payload)}'
            )
            continue

        source_path = path_from_url(action.page_url)
        source_section = page_sections.get(source_path) or page_sections.get(source_path.rstrip('/'))
        if not source_section:
            failures.append(
                f'implementation_actions {action.id}: source URL section missing for PageRank/internal-link example '
                f'(source {source_path}, target {path_from_url(action.target_url)})'
            )
            continue

        blocks = split_rendered_action_blocks(source_section)
        block = block_for_action(blocks, action.id)
        if not block:
            failures.append(
                f'implementation_actions {action.id}: missing rendered PageRank/internal-link example inside source URL section '
                f'(source {path_from_url(action.page_url)}, target {path_from_url(action.target_url)})'
            )
            continue

        block_failures = validate_action_block(action, block)
        if block_failures:
            failures.append(f'implementation_actions {action.id}: ' + '; '.join(block_failures))
            continue

        rendered += 1

    return failures, rendered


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
    actions = load_actions(conn, args.audit_id)
    conn.close()

    failures, rendered = check_document(doc_text, actions)

    print(f'[PAGERANK-EXAMPLES-REQUIRED] Audit {args.audit_id}')
    print(f'  DB actionable PageRank/internal-link actions: {len(actions)}')
    print(f'  Rendered complete examples: {rendered}')
    print(f'  Missing/incomplete examples: {len(failures)}')

    if failures:
        print('\nFAILURES:')
        for failure in failures[:100]:
            print(f'  FAIL: {failure}')
        if len(failures) > 100:
            print(f'  ... {len(failures) - 100} more failures omitted')
        print(
            '\nFIX: Regenerate or repair Section 10/supplemental PageRank output so every '
            'active implementation_actions.internal_link_add row has a visible DB-ID-matched '
            'Link TO, anchor, FIND THIS TEXT, and REPLACE WITH implementation example.'
        )
        return 1

    print('\nPASS: Every DB-backed PageRank/internal-link action has a visible FIND/REPLACE example')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
