#!/usr/bin/env python3
"""Block delivery when Section 8 repeats the same opening rewrite as a content rewrite."""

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


def parse_section8_pairs(lines: list[str]) -> tuple[list[dict], list[dict]]:
    openings: list[dict] = []
    contents: list[dict] = []
    current: dict | None = None
    in_comprehensive = False

    def flush() -> None:
        nonlocal current
        if not current:
            return
        if current.get('find') or current.get('replace') or current.get('pairs'):
            if current['kind'] == 'opening':
                openings.append(current)
            elif current['kind'] == 'content':
                contents.append(current)
        current = None

    for raw in lines:
        line = raw.strip()
        if 'Comprehensive Content Implementation' in line:
            flush()
            in_comprehensive = True
            continue
        if 'Opening Paragraph Rewrite' in line:
            flush()
            in_comprehensive = False
            current = {'kind': 'opening', 'find': '', 'replace': '', 'db_id': '', 'pairs': []}
            continue
        if 'Content Rewrite' in line:
            flush()
            in_comprehensive = False
            current = {'kind': 'content', 'find': '', 'replace': '', 'db_id': '', 'pairs': []}
            continue
        if in_comprehensive and 'Opening Foundation' in line:
            flush()
            current = {'kind': 'opening', 'find': '', 'replace': '', 'db_id': '', 'pairs': []}
            continue
        if in_comprehensive and re.search(r'Support Item\s+\d+', line, flags=re.IGNORECASE):
            flush()
            current = {'kind': 'content', 'find': '', 'replace': '', 'db_id': '', 'pairs': []}
            continue
        if in_comprehensive and ('Fold these supporting changes' in line or line.startswith('- Task:') or line.startswith('> - Task:')):
            flush()
            continue
        if current is None:
            continue

        cleaned = re.sub(r'^[>\-\s]+', '', line)
        cleaned = cleaned.replace('**', '')
        upper = cleaned.upper()
        numbered_find = re.match(r'^(FIND|BEFORE)\s*#\s*(\d+)\s*:', cleaned, flags=re.IGNORECASE)
        numbered_replace = re.match(r'^(REPLACE WITH|REPLACE|AFTER)\s*#\s*(\d+)\s*:', cleaned, flags=re.IGNORECASE)
        if upper.startswith(('OPENING FIND:', 'OPENING BEFORE:')):
            current['find'] = clean_value(line)
        elif upper.startswith(('OPENING REPLACE WITH:', 'OPENING AFTER:')):
            current['replace'] = clean_value(line)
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
        elif upper.startswith(('REPLACE WITH:', 'AFTER:', 'ADD:')):
            current['replace'] = clean_value(line)
        elif upper.startswith(('DB ID:', 'OPENING DB ID:')):
            current['db_id'] = clean_value(line)

    flush()
    return openings, contents


def item_pairs(item: dict) -> list[dict]:
    pairs = [p for p in (item.get('pairs') or []) if p.get('find') or p.get('replace')]
    if pairs:
        return pairs
    return [{'find': item.get('find', ''), 'replace': item.get('replace', '')}]


def find_failures(text: str) -> list[str]:
    failures: list[str] = []
    lines = text.splitlines()
    page_sections: list[tuple[str, int, int]] = []
    current_path = None
    start_idx = None

    for idx, line in enumerate(lines):
        if line.startswith('## '):
            if current_path is not None and start_idx is not None:
                page_sections.append((current_path, start_idx, idx))
            current_path = line[3:].strip()
            start_idx = idx + 1
    if current_path is not None and start_idx is not None:
        page_sections.append((current_path, start_idx, len(lines)))

    for path, start, end in page_sections:
        page_lines = lines[start:end]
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

        openings, contents = parse_section8_pairs(page_lines[section8_start:section8_end])
        page_failed = False
        for opening in openings:
            for opening_pair in item_pairs(opening):
                for content in contents:
                    for content_pair in item_pairs(content):
                        same_find = overlap(opening_pair.get('find', ''), content_pair.get('find', ''))
                        same_replace = overlap(opening_pair.get('replace', ''), content_pair.get('replace', ''))
                        if same_find or same_replace:
                            failures.append(
                                f"{path}: opening rewrite DB {opening.get('db_id') or '?'} is duplicated as content rewrite DB {content.get('db_id') or '?'} in Section 8"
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
    parser = argparse.ArgumentParser(description='Check rendered docs for duplicate opening/content rewrites in Section 8')
    parser.add_argument('--audit-file', required=True)
    parser.add_argument('--audit-id', default='unknown')
    args = parser.parse_args()

    audit_path = Path(args.audit_file)
    if not audit_path.exists():
        print(f'FAIL opening-content-collision-check for audit {args.audit_id}')
        print(f'- Audit file not found: {audit_path}')
        return 1

    failures = find_failures(audit_path.read_text(encoding='utf-8'))
    if failures:
        print(f'FAIL opening-content-collision-check for audit {args.audit_id}')
        for failure in failures:
            print(f'- {failure}')
        return 1

    print(f'PASS opening-content-collision-check for audit {args.audit_id}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
