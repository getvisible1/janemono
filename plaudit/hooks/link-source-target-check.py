#!/usr/bin/env python3
"""
Hook: link-source-target-check

Verify that every internal-link action in a per-page Section 10 is an OUTBOUND
action (source = current page being edited), never an INBOUND action (target =
current page, edit happens elsewhere).

What this catches:
- "Edit source page: /some-other-page" appearing under /current-page Section 10
- "Link TO: /current-page" appearing under /current-page Section 10
- Any FIND/REPLACE text that references editing a different page

The rule: if you're reading Section 10 of /foo, every link instruction must be
"on THIS page (/foo), add a link to /bar". Never "on /bar, add a link to /foo".
"""

import argparse
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')


def normalize_path(url_or_path):
    """Strip scheme/domain, normalize to /path/ form."""
    path = (url_or_path or '').strip().strip('`').strip('"').strip("'")
    path = re.sub(r'^https?://[^/]+', '', path)
    path = path.strip().rstrip('/')
    if not path:
        path = '/'
    return path.lower()


def extract_markdown_label_value(label, line):
    """Extract the value after a markdown label such as **Link TO:** `/x`."""
    pattern = rf'{re.escape(label)}:\*\*\s*`?([^`\s]+)`?'
    match = re.search(pattern, line, re.IGNORECASE)
    if match:
        return match.group(1)
    pattern = rf'{re.escape(label)}:\s*`?([^`\s]+)`?'
    match = re.search(pattern, line, re.IGNORECASE)
    if match:
        return match.group(1)
    return ''


def parse_doc(file_path):
    """Parse the implementation doc and return per-page Section 10 link actions."""
    with open(file_path, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    current_page_path = None
    in_section10 = False
    issues = []

    for i, line in enumerate(lines, 1):
        stripped = line.strip()

        # Detect page section header: ## /path or ## /
        page_match = re.match(r'^##\s+(/\S*)\s*$', stripped)
        if page_match:
            current_page_path = normalize_path(page_match.group(1))
            in_section10 = False
            continue

        # Detect Section 10 start
        if re.match(r'^###\s+Section\s+10', stripped, re.IGNORECASE):
            in_section10 = True
            continue

        # Detect next section (exits Section 10)
        if re.match(r'^###\s+Section\s+\d', stripped) and in_section10:
            in_section10 = False
            continue

        if not in_section10 or not current_page_path:
            continue

        # Check for "Edit source page:" — this means the action is on a DIFFERENT page
        source_value = extract_markdown_label_value('Edit source page', stripped)
        if source_value:
            source_path = normalize_path(source_value)
            if source_path != current_page_path:
                issues.append({
                    'line': i,
                    'page': current_page_path,
                    'source_page': source_path,
                    'reason': f'Section 10 of {current_page_path} contains "Edit source page: {source_path}" — this is an inbound link action that belongs under {source_path}, not here.',
                    'text': stripped[:200],
                })

        # Check for "Link TO: /current-page" — means current page is the target
        target_value = extract_markdown_label_value('Link TO', stripped)
        if target_value:
            target_path = normalize_path(target_value)
            if target_path == current_page_path:
                issues.append({
                    'line': i,
                    'page': current_page_path,
                    'target': target_path,
                    'reason': f'Section 10 of {current_page_path} shows "Link TO: {target_path}" — this page is the link target, so this is an inbound action that should not be here.',
                    'text': stripped[:200],
                })

        # Check for "Inbound Internal Link Support" header
        if re.search(r'Inbound Internal Link Support', stripped, re.IGNORECASE):
            issues.append({
                'line': i,
                'page': current_page_path,
                'reason': f'Section 10 of {current_page_path} contains an "Inbound Internal Link Support" block — inbound link instructions must not appear under the target page.',
                'text': stripped[:200],
            })

    return issues


def main():
    ap = argparse.ArgumentParser(description='Check that Section 10 only contains outbound link actions, never inbound')
    ap.add_argument('--file', required=True, help='Implementation doc markdown file')
    ap.add_argument('--audit-id', type=int, default=0)
    ap.add_argument('--domain', default='')
    args = ap.parse_args()

    issues = parse_doc(args.file)

    print(f'[LINK-SOURCE-TARGET-CHECK] Audit {args.audit_id} | Domain: {args.domain}')
    print(f'  File: {args.file}')

    if issues:
        print(f'  FAIL: {len(issues)} inbound link action(s) found under target page sections')
        for issue in issues[:20]:
            print(f'  - Line {issue["line"]}: {issue["reason"]}')
        if len(issues) > 20:
            print(f'  ... and {len(issues) - 20} more')
        print()
        print('  FIX: Internal-link implementation instructions must be grouped by source page (the page being edited),')
        print('       not by target page (the page being linked TO). Move these to the source page section or remove them.')
        sys.exit(1)

    print('  PASS: All Section 10 link actions are outbound (source = current page). No inbound leaks.')


if __name__ == '__main__':
    main()
