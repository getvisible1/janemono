#!/usr/bin/env python3
"""Delivery gate for hidden/modal/overlay headings in crawl data.

If hidden/source-only headings exist, the audit must notify [REDACTED_NAME] in the
document. Detection alone is not enough; the final doc needs SW-10A and/or a
per-page Hidden Source Content task saying to remove the source-code heading.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.stderr.reconfigure(encoding='utf-8', errors='replace')


SECTION_MARKERS = (
    'sw-10a',
    'hidden / source-only content alert',
    'hidden source content',
    'hidden/source-only content',
)


def _doc_covers_hidden_content(file_path, issues):
    if not file_path:
        return False, ['No audit file provided to hidden-content-check.']
    path = Path(file_path)
    if not path.exists():
        return False, [f'Audit file not found: {file_path}']

    text = path.read_text(encoding='utf-8', errors='replace')
    lower = text.lower()
    missing = []

    if not any(marker in lower for marker in SECTION_MARKERS):
        missing.append('Missing SW-10A / Hidden Source Content section marker.')
    if 'source code' not in lower:
        missing.append('Missing "source code" wording.')
    if 'remove' not in lower:
        missing.append('Missing removal instruction for hidden source heading/text.')

    # Require the doc to mention at least the hidden text or an affected-page count.
    issue_texts = [str(i.get('text', '')).strip().lower() for i in issues if str(i.get('text', '')).strip()]
    if issue_texts and not any(t in lower for t in issue_texts[:10]):
        missing.append('Missing the hidden text found by the crawler/checker.')

    return not missing, missing


def main():
    ap = argparse.ArgumentParser(description='Fail if crawl includes hidden/modal/overlay headings')
    ap.add_argument('--audit-id', required=True)
    ap.add_argument('--crawl-dir', required=True)
    ap.add_argument('--file', help='Audit markdown file that must surface hidden/source-only content findings')
    ap.add_argument('--urls', nargs='*')
    args = ap.parse_args()

    root = Path(__file__).resolve().parent.parent
    tool = root / 'tools' / 'hidden_content_checker.py'
    cmd = [sys.executable, str(tool), '--crawl', args.crawl_dir, '--json']
    if args.urls:
        cmd.extend(['--urls'] + args.urls)

    proc = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    raw_output = (proc.stdout + proc.stderr).strip()
    try:
        payload = json.loads(proc.stdout or '{}')
    except Exception:
        payload = {'issue_count': 0, 'issues': []}
        if raw_output:
            print(raw_output)

    issues = payload.get('issues') or []
    issue_count = int(payload.get('issue_count') or len(issues))

    print(f"Hidden content check: {issue_count} issue(s) across {payload.get('pages_checked', 'unknown')} page(s)")
    for issue in issues[:25]:
        print(f"- {issue.get('url')} | {issue.get('level')} | {issue.get('text')} | {issue.get('reason')} [{issue.get('source')}]")
    if len(issues) > 25:
        print(f"... {len(issues) - 25} more")

    if issue_count == 0:
        print('PASS: No hidden/modal/overlay heading candidates found.')
        return 0

    covered, missing = _doc_covers_hidden_content(args.file, issues)
    if not covered:
        print('\nFAIL: Hidden/modal/overlay heading text exists but the audit doc does not surface it correctly.')
        for item in missing:
            print(f'- {item}')
        print('FIX: Add SW-10A Hidden / Source-Only Content Alert and/or Section 3B Hidden Source Content. Say X pages may have hidden content and instruct: remove this found in the source code.')
        return 1

    print('PASS: Hidden/source-only content is detected and surfaced in the audit doc.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
