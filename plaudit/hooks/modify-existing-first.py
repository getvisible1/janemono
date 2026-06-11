#!/usr/bin/env python3
"""Block content actions that skip modify-existing-first without explicit justification.

This gate runs before document generation. For body-level content actions,
FIND/REPLACE is the default. Add-new is allowed only when the action row
explicitly records why no safe existing copy could be modified first.
"""

from __future__ import annotations

import argparse
import sqlite3
import sys

DB_PATH = 'data/rankings.db'
MODIFY_EXISTING_FAILED_PREFIX = 'modify_existing_failed:'
ALLOWED_ADD_NEW_REASONS = {
    'no_safe_relevant_existing_copy',
    'missing_required_section',
    'topic_not_present_on_page',
}
CONTENT_FAMILIES = (
    'opening_paragraph_rewrite',
    'content_addition',
    'semantic_triple_add',
)


def normalize(value: object) -> str:
    return ' '.join(str(value or '').split()).strip()


def parse_reason_code(reason: str) -> str:
    lower = normalize(reason).lower()
    if not lower.startswith(MODIFY_EXISTING_FAILED_PREFIX):
        return ''
    remainder = lower[len(MODIFY_EXISTING_FAILED_PREFIX):].strip()
    if not remainder:
        return ''
    return remainder.split('.', 1)[0].strip()


def main() -> int:
    parser = argparse.ArgumentParser(description='Enforce modify-existing-first on content actions')
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--db', default=DB_PATH)
    args = parser.parse_args()

    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        f"""
        SELECT id, page_url, action_family, title, current_text, suggested_text,
               find_text, replace_text, placement, reason_why
        FROM implementation_actions
        WHERE audit_id = ?
          AND action_family IN ({','.join('?' for _ in CONTENT_FAMILIES)})
          AND status IN ('planned', 'pending', 'approved')
        ORDER BY page_url, id
        """,
        (args.audit_id, *CONTENT_FAMILIES),
    ).fetchall()
    conn.close()

    failures: list[str] = []
    modify_count = 0
    justified_add_count = 0

    for row in rows:
        rid = row['id']
        family = normalize(row['action_family'])
        page_url = normalize(row['page_url'])
        current_text = normalize(row['current_text'])
        suggested_text = normalize(row['suggested_text'])
        find_text = normalize(row['find_text'])
        replace_text = normalize(row['replace_text'])
        placement = normalize(row['placement'])
        reason_why = normalize(row['reason_why'])

        has_replace_shape = bool(find_text and replace_text)
        has_current_and_suggested = bool(current_text and suggested_text)

        if has_replace_shape or has_current_and_suggested:
            modify_count += 1
            continue

        if not suggested_text:
            failures.append(
                f"Action #{rid} [{family}] on {page_url} has no suggested text and no FIND/REPLACE payload"
            )
            continue

        if not placement:
            failures.append(
                f"Action #{rid} [{family}] on {page_url} uses add-new fallback without explicit placement"
            )
            continue

        reason_code = parse_reason_code(reason_why)
        if reason_code not in ALLOWED_ADD_NEW_REASONS:
            failures.append(
                f"Action #{rid} [{family}] on {page_url} uses add-new fallback without allowed justification"
            )
            continue

        justified_add_count += 1

    if failures:
        print(f"FAIL modify-existing-first for audit {args.audit_id}")
        for item in failures:
            print(f"- {item}")
        return 1

    print(
        f"PASS modify-existing-first for audit {args.audit_id} "
        f"({modify_count} modify-existing, {justified_add_count} justified add-new)"
    )
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
