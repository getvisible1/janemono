#!/usr/bin/env python3
"""Block keyword-glue / semantic AI-slop in implementation docs.

This catches copy that technically targets a keyword but reads like raw slug glue,
duplicate geography, or a generic medical template. Structural hooks can pass while
copy still says things like "Hormone Replacement Therapy Orange County in Orange
County"; this hook blocks that class of failure.
"""
import argparse
import re
import sqlite3
from pathlib import Path

ACTION_TYPES = {
    'replace_title_tag', 'replace_meta_description', 'replace_h1',
    'replace_weak_h2', 'replace_opening_paragraph', 'replace_body_section',
    'content_rewrite', 'section_rewrite'
}

PATTERNS = [
    (
        'duplicate_geo_phrase',
        re.compile(r'\b([A-Za-z][A-Za-z]+(?: [A-Za-z][A-Za-z]+){0,6} Orange County)\s+in\s+Orange County\b'),
        'Do not append “in Orange County” to a phrase that already contains Orange County.'
    ),
    (
        'bare_geo_pipe_title',
        re.compile(r'\|\s*Orange County\s*(?:"|\(|$|<|\n)', re.I),
        'Do not use bare “| Orange County” as a title ending. Use brand/clinician or write the location naturally.'
    ),
    (
        'lowercase_slug_geo',
        re.compile(r'\b[a-z]+(?: [a-z]+){1,6} orange county\s+in\s+Orange County\b'),
        'Do not paste lowercase slug-style keyword phrases into implementation copy.'
    ),
    (
        'generic_medical_consultation_template',
        re.compile(r'provides [^.]{3,90} consultations for patients in Orange County and Los Angeles\. Dr\. [REDACTED_NAME] reviews goals, anatomy, symptoms, and treatment options', re.I),
        'Replace generic consultation templates with page-specific medical/entity relationships.'
    ),
    (
        'awkward_consultations_entity',
        re.compile(r'\b(before and after photos|services|new service|the ultimate vaginoplasty) consultations\b', re.I),
        'Do not turn page labels into awkward “X consultations” phrasing.'
    ),
    (
        'internal_generator_excuse',
        re.compile(r'without using the legal-only content rewriter|implementation-ready medical SEO copy', re.I),
        'Internal generator excuses must not appear in client-facing rationale.'
    ),
]


def _line_number(text: str, pos: int) -> int:
    return text.count('\n', 0, pos) + 1


def scan_text(label: str, text: str):
    failures = []
    for name, pattern, fix in PATTERNS:
        for m in pattern.finditer(text):
            snippet = re.sub(r'\s+', ' ', text[max(0, m.start()-80):m.end()+100]).strip()
            failures.append({
                'label': label,
                'pattern': name,
                'line': _line_number(text, m.start()),
                'snippet': snippet[:260],
                'fix': fix,
            })
    return failures


def scan_db(audit_id: int, db_path: str):
    failures = []
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            """
            SELECT id, page_url, action_type, suggested_text, replace_text, reason_why
            FROM implementation_actions
            WHERE audit_id=?
              AND action_type IN ({})
            """.format(','.join('?' for _ in ACTION_TYPES)),
            (audit_id, *sorted(ACTION_TYPES)),
        ).fetchall()
    except sqlite3.Error:
        rows = []
    for row in rows:
        combined = '\n'.join(str(row[k] or '') for k in ('suggested_text', 'replace_text', 'reason_why'))
        for f in scan_text(f"DB IA #{row['id']} {row['action_type']} {row['page_url']}", combined):
            failures.append(f)
    conn.close()
    return failures


def main():
    parser = argparse.ArgumentParser(description='Block keyword-glue and semantic AI-slop in audit implementation output')
    parser.add_argument('file', help='Rendered markdown implementation guide')
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--db', default='data/rankings.db')
    args = parser.parse_args()

    path = Path(args.file)
    if not path.exists():
        print(f'FAIL: file not found: {path}')
        return 1
    text = path.read_text(encoding='utf-8', errors='ignore')
    failures = scan_text(str(path), text) + scan_db(args.audit_id, args.db)

    if failures:
        print(f'FAIL: {len(failures)} keyword-glue / semantic slop issue(s) found')
        for f in failures[:80]:
            print(f"  - [{f['pattern']}] {f['label']} line {f['line']}: {f['snippet']}")
            print(f"    FIX: {f['fix']}")
        if len(failures) > 80:
            print(f'  ... {len(failures)-80} more')
        return 1
    print('PASS: No keyword-glue or semantic AI-slop patterns found')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
