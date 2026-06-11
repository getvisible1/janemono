#!/usr/bin/env python3
"""Block delivery when Section 8 repeats the same paragraph targeted by semantic triple additions."""

import argparse
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')


def norm(value: str) -> str:
    text = str(value or '').replace('—', '-').replace('\u2014', '-')
    text = re.sub(r'\s+', ' ', text).strip().strip('"')
    return text.lower()


def overlap(left: str, right: str) -> bool:
    left_norm = norm(left)
    right_norm = norm(right)
    if not left_norm or not right_norm:
        return False
    return left_norm == right_norm or left_norm in right_norm or right_norm in left_norm


def clean_value(line: str) -> str:
    cleaned = re.sub(r'^[>\-\s]+', '', line.strip())
    cleaned = cleaned.replace('**', '')
    if ':' not in cleaned:
        return ''
    value = cleaned.split(':', 1)[1].strip()
    return value.strip().strip('"')


def parse_semantic_items(lines: list[str]) -> list[dict]:
    items: list[dict] = []
    current: dict | None = None

    def flush() -> None:
        nonlocal current
        if not current:
            return
        if current.get('find') or current.get('replace'):
            items.append(current)
        current = None

    in_additions = False
    for raw in lines:
        line = raw.strip()
        if line == '**Semantic Triple Additions:**':
            in_additions = True
            flush()
            continue
        if not in_additions:
            continue
        if line.startswith('### Section ') or line.startswith('- Task:'):
            flush()
            break
        if '**FIND:**' in line or '**ADD:**' in line:
            flush()
            current = {'find': '', 'replace': '', 'db_id': ''}
        if current is None:
            continue

        cleaned = re.sub(r'^[>\-\s]+', '', line)
        cleaned = cleaned.replace('**', '')
        upper = cleaned.upper()
        if upper.startswith(('FIND:', 'BEFORE:')):
            current['find'] = clean_value(line)
        elif upper.startswith(('REPLACE WITH:', 'AFTER:', 'ADD:')):
            current['replace'] = clean_value(line)
        elif 'DB ID (IMPLEMENTATION_ACTIONS):' in upper:
            current['db_id'] = clean_value(line)

    flush()
    return items


def parse_section8_items(lines: list[str]) -> list[dict]:
    items: list[dict] = []
    current: dict | None = None

    def flush() -> None:
        nonlocal current
        if not current:
            return
        if current.get('find') or current.get('replace') or current.get('pairs'):
            items.append(current)
        current = None

    for raw in lines:
        line = raw.strip()
        if 'Opening Paragraph Rewrite' in line:
            flush()
            current = {'kind': 'opening', 'find': '', 'replace': '', 'db_id': '', 'pairs': []}
            continue
        if 'Content Rewrite' in line:
            flush()
            current = {'kind': 'content', 'find': '', 'replace': '', 'db_id': '', 'pairs': []}
            continue
        if current is None:
            continue

        cleaned = re.sub(r'^[>\-\s]+', '', line)
        cleaned = cleaned.replace('**', '')
        upper = cleaned.upper()
        numbered_find = re.match(r'^(FIND|BEFORE)\s*#\s*(\d+)\s*:', cleaned, flags=re.IGNORECASE)
        numbered_replace = re.match(r'^(REPLACE WITH|REPLACE|AFTER)\s*#\s*(\d+)\s*:', cleaned, flags=re.IGNORECASE)
        if numbered_find:
            current.setdefault('pairs', []).append({'num': numbered_find.group(2), 'find': clean_value(line), 'replace': ''})
        elif numbered_replace:
            value = clean_value(line)
            pair_num = numbered_replace.group(2)
            target = None
            for pair in current.setdefault('pairs', []):
                if pair.get('num') == pair_num:
                    target = pair
                    break
            if target is None:
                target = {'num': pair_num, 'find': '', 'replace': ''}
                current['pairs'].append(target)
            target['replace'] = value
        elif upper.startswith(('FIND:', 'BEFORE:')):
            current['find'] = clean_value(line)
        elif upper.startswith(('REPLACE WITH:', 'AFTER:')):
            current['replace'] = clean_value(line)
        elif upper.startswith('DB ID:'):
            current['db_id'] = clean_value(line)

    flush()
    return items


def item_pairs(item: dict) -> list[dict]:
    pairs = [p for p in (item.get('pairs') or []) if p.get('find') or p.get('replace')]
    if pairs:
        return pairs
    return [{'find': item.get('find', ''), 'replace': item.get('replace', '')}]


def parse_all_section8_find_replace(lines: list[str]) -> list[dict]:
    """Parse rendered Section 8 FIND/REPLACE pairs regardless of subsection label.

    The older guard only compared explicit Semantic Triple Additions against
    legacy content rows. New comprehensive Section 8 plans can put several
    Support Items in one block, so we also need to catch same-FIND rows inside
    that single block.
    """
    pairs: list[dict] = []
    current_find = ''
    current_label = ''
    for raw in lines:
        line = raw.strip()
        if line.startswith('> **Support Item') or line.startswith('> **Opening Foundation'):
            current_label = re.sub(r'^[>\s*]+|[:*]+$', '', line).strip()
        cleaned = re.sub(r'^[>\-\s]+', '', line).replace('**', '')
        upper = cleaned.upper()
        if upper.startswith(('FIND:', 'OPENING FIND:', 'BEFORE:')):
            current_find = clean_value(line)
        elif upper.startswith(('REPLACE WITH:', 'OPENING REPLACE WITH:', 'AFTER:')) and current_find:
            pairs.append({'label': current_label or 'Section 8 item', 'find': current_find, 'replace': clean_value(line)})
            current_find = ''
    return pairs


def find_failures(text: str) -> list[str]:
    failures: list[str] = []
    lines = text.splitlines()
    page_sections: list[tuple[str, int, int]] = []
    current_path = None
    start_idx = None

    for idx, line in enumerate(lines):
        if line.startswith('## /'):
            if current_path is not None and start_idx is not None:
                page_sections.append((current_path, start_idx, idx))
            current_path = line[3:].strip()
            start_idx = idx + 1
    if current_path is not None and start_idx is not None:
        page_sections.append((current_path, start_idx, len(lines)))

    for path, start, end in page_sections:
        page_lines = lines[start:end]
        semantic_items = parse_semantic_items(page_lines)

        section8_start = None
        section8_end = len(page_lines)
        for idx, line in enumerate(page_lines):
            if line.strip() == '### Section 8: Content Changes':
                section8_start = idx + 1
                continue
            if section8_start is not None and line.startswith('### Section 9:'):
                section8_end = idx
                break
        if section8_start is None:
            continue

        page_failed = False
        section8_items = parse_section8_items(page_lines[section8_start:section8_end])
        all_pairs = parse_all_section8_find_replace(page_lines[section8_start:section8_end])
        by_find: dict[str, list[dict]] = {}
        for pair in all_pairs:
            find_key = norm(pair.get('find', ''))
            if find_key:
                by_find.setdefault(find_key, []).append(pair)
        for find_key, rows in by_find.items():
            replacements = {norm(row.get('replace', '')) for row in rows if norm(row.get('replace', ''))}
            if len(rows) > 1 and len(replacements) > 1:
                failures.append(
                    f"{path}: Section 8 has {len(rows)} non-cumulative FIND/REPLACE rows targeting the same paragraph; merge them into one replacement before rendering"
                )
                page_failed = True
                break
        if page_failed or not semantic_items:
            continue
        for semantic in semantic_items:
            for triple_pair in item_pairs(semantic):
                for section8_item in section8_items:
                    for item_pair in item_pairs(section8_item):
                        same_find = overlap(triple_pair.get('find', ''), item_pair.get('find', ''))
                        same_replace = overlap(triple_pair.get('replace', ''), item_pair.get('replace', ''))
                        if same_find or same_replace:
                            failures.append(
                                f"{path}: semantic triple DB {semantic.get('db_id') or '?'} is duplicated as {section8_item.get('kind') or 'section8'} rewrite DB {section8_item.get('db_id') or '?'} in Section 8"
                            )
                            page_failed = True
                            break
                    if page_failed:
                        break
                if page_failed:
                    break
            if page_failed:
                break

    return failures


def main() -> int:
    parser = argparse.ArgumentParser(description='Check rendered docs for semantic triple/content rewrite collisions')
    parser.add_argument('--audit-file', required=True)
    parser.add_argument('--audit-id', default='unknown')
    args = parser.parse_args()

    audit_path = Path(args.audit_file)
    if not audit_path.exists():
        print(f'FAIL semantic-content-collision-check for audit {args.audit_id}')
        print(f'- Audit file not found: {audit_path}')
        return 1

    failures = find_failures(audit_path.read_text(encoding='utf-8'))
    if failures:
        print(f'FAIL semantic-content-collision-check for audit {args.audit_id}')
        for failure in failures:
            print(f'- {failure}')
        return 1

    print(f'PASS semantic-content-collision-check for audit {args.audit_id}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
