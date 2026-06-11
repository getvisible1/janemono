#!/usr/bin/env python3
"""Block contradictions/readability failures between cannibalization side-audits and main audit SW-2.

If a focused cannibalization/migration side-audit exists for the same audit_id and
contains real URL-swapping / same-domain / GSC multi-URL evidence, the main
implementation guide must not render a clean-bill SW-2 section and must not dump
nested JSON/Python list/dict evidence into client-facing bullets.
"""
import argparse
import json
import re
from pathlib import Path

CLEAN_BILL_PATTERNS = [
    re.compile(r'no\s+meaningful\s+keyword\s+cannibalization\s+conflicts\s+were\s+found', re.I),
    re.compile(r'no\s+keyword\s+cannibalization\s+conflicts\s+detected', re.I),
]

RAW_SIDE_AUDIT_MARKERS = [
    "[{'date'",
    '[("date"',
    "'url':",
    "'clean':",
    '"url":',
    '"clean":',
]

REQUIRED_SIDE_AUDIT_TABLE_HEADERS = [
    '| Metric | Count |',
    '| Keyword | Topic | Best Rank | Current / Observed Owner | URL History |',
]


def load_side_data(audit_id: int, root: Path):
    patterns = [
        f'clients/**/client-cannibalization-report-data-audit{audit_id}.json',
        f'clients/**/cannibalization-report-data-audit{audit_id}.json',
    ]
    matches = []
    for pattern in patterns:
        matches.extend(root.glob(pattern))
    loaded = []
    for path in sorted(set(matches)):
        try:
            data = json.loads(path.read_text(encoding='utf-8'))
        except Exception as exc:
            loaded.append((path, None, f'could not parse JSON: {exc}'))
            continue
        if int(data.get('audit_id', -1)) == int(audit_id):
            loaded.append((path, data, None))
    return loaded


def has_conflict_evidence(data: dict) -> bool:
    if not data:
        return False
    evidence_fields = [
        'true_same_domain_conflicts',
        'gsc_multi_url_queries',
        'duplicate_aa_keyword_conflicts',
        'url_swap_keywords',
    ]
    return any(int(data.get(k) or 0) > 0 for k in evidence_fields)


def extract_required_counts(data: dict):
    return {
        'true same-domain conflicts': data.get('true_same_domain_conflicts'),
        'migration/reporting-lag cases': data.get('migration_only_cases'),
        'AA URL-swapping keywords': data.get('url_swap_keywords'),
        'GSC multi-URL queries': data.get('gsc_multi_url_queries'),
        'duplicate AA keyword conflicts': data.get('duplicate_aa_keyword_conflicts'),
    }


def extract_sw2_section(text: str) -> str:
    match = re.search(r'(?ims)^##\s+SW-2:.*?(?=^##\s+SW-3:|^#\s+PART\s+B:|\Z)', text)
    return match.group(0) if match else text


def main():
    parser = argparse.ArgumentParser(description='Ensure main audit SW-2 matches cannibalization side-audit evidence and renders it readably')
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--file', required=True, help='Rendered markdown implementation guide')
    parser.add_argument('--root', default='.', help='Workspace root')
    args = parser.parse_args()

    root = Path(args.root)
    audit_file = Path(args.file)
    if not audit_file.exists():
        print(f'FAIL: audit file not found: {audit_file}')
        return 1

    text = audit_file.read_text(encoding='utf-8', errors='ignore')
    side_files = load_side_data(args.audit_id, root)
    parse_errors = [(p, err) for p, data, err in side_files if err]
    for path, err in parse_errors:
        print(f'WARN: side-audit data file skipped: {path} ({err})')

    evidence = [(p, d) for p, d, err in side_files if d and has_conflict_evidence(d)]
    if not evidence:
        print('PASS: No cannibalization side-audit conflict evidence found for this audit')
        return 0

    failures = []
    for pattern in CLEAN_BILL_PATTERNS:
        if pattern.search(text):
            failures.append('Main audit contains a clean-bill cannibalization phrase despite side-audit conflict evidence.')
            break

    sw2_text = extract_sw2_section(text)

    # Require the rendered doc to cite the most important side-audit counts. This
    # prevents vague "see side report" language from hiding the contradiction.
    missing_counts = []
    for path, data in evidence:
        for label, value in extract_required_counts(data).items():
            if value is None:
                continue
            if str(value) not in text:
                missing_counts.append(f'{label}={value}')
    if missing_counts:
        failures.append('Main audit SW-2 is missing side-audit count(s): ' + ', '.join(sorted(set(missing_counts))))

    raw_markers = [marker for marker in RAW_SIDE_AUDIT_MARKERS if marker in sw2_text]
    if raw_markers:
        failures.append('Main audit SW-2 contains raw nested side-audit JSON/Python markers instead of readable tables: ' + ', '.join(raw_markers))

    missing_table_headers = [header for header in REQUIRED_SIDE_AUDIT_TABLE_HEADERS if header not in sw2_text]
    if missing_table_headers:
        failures.append('Main audit SW-2 side-audit evidence must render as readable metrics/conflict tables; missing header(s): ' + ', '.join(missing_table_headers))

    if failures:
        print('FAIL: Cannibalization side-audit and main audit SW-2 are inconsistent')
        for path, data in evidence:
            print(f'  Side-audit data: {path}')
            print(f"  Evidence: true_same_domain={data.get('true_same_domain_conflicts')}, migration_only={data.get('migration_only_cases')}, url_swaps={data.get('url_swap_keywords')}/{data.get('aa_keywords')}, gsc_multi_url={data.get('gsc_multi_url_queries')}, duplicate_aa={data.get('duplicate_aa_keyword_conflicts')}")
        for failure in failures:
            print(f'  - {failure}')
        print('  FIX: Update SW-2 to reflect the side-audit findings, or remove/mark the side-audit data invalid with evidence.')
        return 1

    print('PASS: Main audit SW-2 reflects cannibalization side-audit evidence')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
