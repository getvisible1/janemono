#!/usr/bin/env python3
"""
Hook: docx-style-gate.py

Blocks delivery when the generated DOCX is missing the styled/highlighted
implementation-guide formatting. This catches the bad fallback-converter output
where content is present but DB IDs/action lines are not shaded.
"""

from __future__ import annotations

import argparse
import os
import sys
import zipfile
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

REQUIRED_FILLS = {
    'DDEBF7': 'DB ID blue shading',
    'EAF6EA': 'action/summary green shading',
}


def infer_docx_path(md_file: str) -> str:
    if md_file.lower().endswith('.md'):
        return md_file[:-3] + '.docx'
    return os.path.splitext(md_file)[0] + '.docx'


def inspect_docx(docx_path: str) -> tuple[bool, dict[str, int], list[str]]:
    failures: list[str] = []
    counts: dict[str, int] = {}
    path = Path(docx_path)
    if not path.exists():
        return False, counts, [f'DOCX file does not exist: {docx_path}']
    file_size = path.stat().st_size

    try:
        with zipfile.ZipFile(path) as zf:
            xml = zf.read('word/document.xml').decode('utf-8', errors='ignore')
    except Exception as exc:
        return False, counts, [f'Could not inspect DOCX XML: {exc}']

    counts['shading_tags'] = xml.count('<w:shd')
    counts['tables'] = xml.count('<w:tbl>')
    counts['raw_pipe_rows'] = xml.count('| Domain | Role |')
    counts['db_id_text'] = xml.count('DB ID')
    counts['replace_with_text'] = xml.count('REPLACE WITH')
    for fill in REQUIRED_FILLS:
        counts[f'fill_{fill}'] = xml.count(f'w:fill="{fill}"')

    if file_size < 100_000 and counts['shading_tags'] < 50 and counts['db_id_text'] < 10:
        failures.append(f'DOCX file is suspiciously small ({file_size:,} bytes); likely fallback/minimal output')
    if counts['shading_tags'] < 50:
        failures.append(f'DOCX has only {counts["shading_tags"]} shading tags; expected styled/highlighted template output')
    for fill, label in REQUIRED_FILLS.items():
        if counts[f'fill_{fill}'] < 1:
            failures.append(f'DOCX missing {label} ({fill})')
    if counts['db_id_text'] >= 1 and counts['fill_DDEBF7'] < 1:
        failures.append('DOCX contains DB IDs but no blue DB ID shading')
    if counts['replace_with_text'] >= 1 and counts['fill_EAF6EA'] < 1:
        failures.append('DOCX contains REPLACE WITH instructions but no green action shading')
    if counts['raw_pipe_rows']:
        failures.append('DOCX still contains raw markdown pipe-table rows; benchmark tables must render as real Word tables')
    if 'SEMrush organic/authority benchmark' in xml and counts['tables'] < 1:
        failures.append('DOCX contains SW-1 benchmark headings but no real Word tables')

    return not failures, counts, failures


def main() -> int:
    parser = argparse.ArgumentParser(description='Verify implementation DOCX uses styled/highlighted template output')
    parser.add_argument('--file', required=True, help='Markdown implementation guide path')
    parser.add_argument('--docx', help='DOCX path. Defaults to same basename as --file')
    parser.add_argument('--audit-id', type=int, help='Audit ID for reporting only')
    args = parser.parse_args()

    docx_path = args.docx or infer_docx_path(args.file)
    ok, counts, failures = inspect_docx(docx_path)

    print(f'[DOCX-STYLE-GATE] Audit {args.audit_id or "unknown"}')
    print(f'  DOCX: {docx_path}')
    for key in sorted(counts):
        print(f'  {key}: {counts[key]}')
    print(f'  Failures: {len(failures)}')

    if failures:
        print('\nFAILURES:')
        for failure in failures:
            print(f'  FAIL: {failure}')
        print('\nFIX: Regenerate DOCX with tools/md_to_docx.py or generate_implementation_guide.py --docx. Do not deliver fallback/minimal DOCX output.')
        return 1

    print('\nPASS: DOCX uses styled/highlighted implementation-guide template output')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
