#!/usr/bin/env python3
"""
Hook: h2-h6-decision-coverage.py

Blocks delivery when rendered implementation docs inventory H2-H6 headings but do
not make a visible decision for each one.

This is stricter than semantic coverage. It applies to every rendered page, not
only pages with semantic/entity/context rows, and it catches the failure mode
where Shopify/template lower headings such as "Shop Coffee" are merely listed
as keep-as-is instead of getting demote/suppress guidance.
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

SECTION7_HEADING = '### Section 7: H2-H6 Suggestions'
INVENTORY_LABEL = '**Full Heading Inventory (H1-H6 from crawl):**'
ACTIONABLE_LABEL = '**H2-H6 Suggestions (actionable heading rewrites first):**'
KEEP_LABEL = '**Headers That Do Not Need Changes:**'

TEMPLATE_LOWER_HEADING_KEYS = {
    'shop coffee',
    'shop merch',
    'best seller',
    'your cart is empty',
    'coffee type',
    'brew method',
    'award-winning coffee',
    'dedicated to the best cup',
}


@dataclass(frozen=True)
class HeadingRow:
    index: int
    level: int
    text: str


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description='Validate every rendered H2-H6 heading has a visible Section 7 decision')
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--file', required=True)
    return parser.parse_args()


def normalize_heading_key(text: str) -> str:
    cleaned = re.sub(r'\s+', ' ', (text or '').strip().lower())
    cleaned = re.sub(r'^[#\-\s]+|[#\-\s]+$', '', cleaned)
    return cleaned


def split_page_sections(doc_text: str) -> list[tuple[str, str]]:
    marker = '# PART B: PER-PAGE SECTIONS'
    if marker in doc_text:
        doc_text = doc_text.split(marker, 1)[1]
    matches = list(re.finditer(r'(?m)^##\s+(.+)$', doc_text))
    pages: list[tuple[str, str]] = []
    for i, match in enumerate(matches):
        heading = match.group(1).strip()
        if not heading.startswith('/'):
            continue
        start = match.start()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(doc_text)
        chunk = doc_text[start:end]
        if is_source_only_interlink_section(chunk):
            continue
        if re.search(r'(?m)^URL:\s*\S+', chunk):
            pages.append((heading, chunk))
    return pages


def is_source_only_interlink_section(chunk: str) -> bool:
    return (
        '**SOURCE PAGE EDIT (`' in chunk
        and 'URL-level implementation actions' in chunk
        and '### Section 10: PageRank + Internal Links' in chunk
        and SECTION7_HEADING not in chunk
    )


def get_section7(page_chunk: str) -> str:
    match = re.search(r'(?ms)^### Section 7: H2-H6 Suggestions\s*(.*?)(?=^### Section \d+[A-Z]?:|^##\s+|\Z)', page_chunk)
    return match.group(1).strip() if match else ''


def parse_inventory(section7: str) -> list[HeadingRow]:
    rows: list[HeadingRow] = []
    for match in re.finditer(r'(?m)^-\s+(\d+)\.\s+H([1-6]):\s+(.+?)\s*$', section7):
        rows.append(
            HeadingRow(
                index=int(match.group(1)),
                level=int(match.group(2)),
                text=match.group(3).strip(),
            )
        )
    return rows


def action_for_heading(section7: str, row: HeadingRow) -> str:
    action_match = re.search(
        rf'(?m)^-\s+H{row.level}\s+#{row.index}\s+\|\s+ACTION:\s+([A-Z_ -]+)\s*$',
        section7,
    )
    if action_match:
        return action_match.group(1).strip().upper()

    for grouped_match in re.finditer(
        rf'(?m)^-\s+H{row.level}\s+(.+?)\s+\|\s+ACTION:\s+([A-Z_ -]+)\s*$',
        section7,
    ):
        refs = grouped_match.group(1)
        ref_numbers = {int(num) for num in re.findall(r'#(\d+)', refs)}
        if row.index in ref_numbers:
            return grouped_match.group(2).strip().upper()

    keep_match = re.search(
        rf'(?m)^-\s+H{row.level}\s+#{row.index}:\s+"',
        section7,
    )
    if keep_match:
        return 'KEEP'

    if row.level == 2:
        text_pattern = re.escape(row.text)
        if re.search(rf'\*\*FIND THIS H2:\*\*\s+"{text_pattern}"', section7):
            return 'H2_PLAN'
        if re.search(r'(?m)^-\s+H2 PLAN #\d+\s+\|\s+ACTION:\s+UPDATE H2 STRUCTURE', section7):
            return 'H2_PLAN'

    return ''


def validate_section7(path: str, section7: str) -> list[str]:
    failures: list[str] = []
    if not section7:
        return [f'{path}: missing Section 7 H2-H6 Suggestions']

    if INVENTORY_LABEL not in section7:
        failures.append(f'{path}: missing Full Heading Inventory block')
    if ACTIONABLE_LABEL not in section7:
        failures.append(f'{path}: missing actionable H2-H6 Suggestions decision block')
    if 'NOT FOUND - no crawl heading inventory available' in section7 or 'NOT FOUND' in section7.splitlines()[0:4]:
        failures.append(f'{path}: crawl heading inventory is missing; H2-H6 cannot be evaluated')
        return failures

    inventory = parse_inventory(section7)
    h2_h6_rows = [row for row in inventory if 2 <= row.level <= 6]
    if not inventory:
        failures.append(f'{path}: Section 7 has no parseable H1-H6 inventory rows')
    if h2_h6_rows and KEEP_LABEL not in section7 and not re.search(r'(?m)^-\s+H[2-6]\s+.*#\d+.*\|\s+ACTION:', section7):
        failures.append(f'{path}: H2-H6 headings exist, but no keep/action decision block is rendered')

    decided = 0
    for row in h2_h6_rows:
        action = action_for_heading(section7, row)
        if not action:
            failures.append(f'{path}: H{row.level} #{row.index} "{row.text}" has no rendered keep/rewrite/demote/plan decision')
            continue
        decided += 1

        key = normalize_heading_key(row.text)
        if row.level >= 3 and key in TEMPLATE_LOWER_HEADING_KEYS and action in {'KEEP', 'H2_PLAN'}:
            failures.append(
                f'{path}: H{row.level} #{row.index} "{row.text}" is a template/UI lower heading but is kept as-is; render DEMOTE/SUPPRESS guidance'
            )
        if action == 'DEMOTE' and 'DO THIS:' not in section7:
            failures.append(f'{path}: H{row.level} #{row.index} is DEMOTE but Section 7 is missing DO THIS implementation text')
        if action == 'REWRITE' and 'REPLACE WITH:' not in section7:
            failures.append(f'{path}: H{row.level} #{row.index} is REWRITE but Section 7 is missing REPLACE WITH implementation text')

    if h2_h6_rows and decided != len(h2_h6_rows):
        failures.append(f'{path}: only {decided}/{len(h2_h6_rows)} H2-H6 inventory rows have visible decisions')

    return failures


def validate_document(doc_text: str) -> tuple[list[str], int, int]:
    failures: list[str] = []
    page_count = 0
    heading_count = 0
    for path, chunk in split_page_sections(doc_text):
        page_count += 1
        section7 = get_section7(chunk)
        heading_count += len([row for row in parse_inventory(section7) if 2 <= row.level <= 6])
        failures.extend(validate_section7(path, section7))
    if page_count == 0:
        failures.append('document: no rendered per-page sections found')
    return failures, page_count, heading_count


def main() -> int:
    args = parse_args()
    doc_path = Path(args.file)
    if not doc_path.exists():
        print(f'ERROR: file not found: {args.file}')
        return 1

    failures, page_count, heading_count = validate_document(doc_path.read_text(encoding='utf-8', errors='ignore'))

    print(f'[H2-H6-DECISION-COVERAGE] Audit {args.audit_id}')
    print(f'  Rendered pages checked: {page_count}')
    print(f'  H2-H6 inventory rows checked: {heading_count}')
    print(f'  Failures: {len(failures)}')

    if failures:
        print('\nFAILURES:')
        for failure in failures[:100]:
            print(f'  FAIL: {failure}')
        if len(failures) > 100:
            print(f'  ... {len(failures) - 100} more failures omitted')
        print('\nFIX: Regenerate Section 7 so every crawled H2-H6 row has a visible KEEP, REWRITE, DEMOTE, SUPPRESS, or H2 PLAN decision. Template/UI lower headings must not be kept as SEO headings.')
        return 1

    print('\nPASS: Every rendered H2-H6 inventory row has an explicit decision, and template lower headings are not kept as-is')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
