#!/usr/bin/env python3
"""
Block delivery if rewrite payloads contain no-op title/meta/H1 rows where the
suggested text is identical to the current text.

This catches the exact failure mode where fake rewrite payloads satisfy coverage
hooks but render as CURRENT == AFTER in the implementation guide.
"""

import argparse
import sqlite3
import sys

sys.stdout.reconfigure(encoding='utf-8')


def norm(value):
    return ' '.join(str(value or '').split()).strip().lower()


def parse_args():
    p = argparse.ArgumentParser(description='Fail on no-op rewrite payload rows')
    p.add_argument('--audit-id', type=int, required=True)
    p.add_argument('--db', default='data/rankings.db')
    return p.parse_args()


def main():
    args = parse_args()
    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row

    failures = []

    for row in conn.execute(
        '''
        SELECT id, page_url, element_type, current_content AS current_text, suggested_content AS suggested_text
        FROM content_rewrites
        WHERE audit_id = ?
          AND element_type IN ('title_tag', 'meta_description', 'h1')
        ''',
        (args.audit_id,),
    ):
        current = norm(row['current_text'])
        suggested = norm(row['suggested_text'])
        if current and suggested and current == suggested:
            failures.append(
                f"content_rewrites #{row['id']} | {row['element_type']} | {row['page_url']}"
            )

    for row in conn.execute(
        '''
        SELECT id, page_url, action_family, current_text, suggested_text
        FROM implementation_actions
        WHERE audit_id = ?
          AND action_family IN ('title_rewrite', 'meta_rewrite', 'h1_rewrite')
          AND COALESCE(status, 'planned') NOT IN ('done', 'superseded', 'rejected', 'quarantined', 'needs_human_review')
        ''',
        (args.audit_id,),
    ):
        current = norm(row['current_text'])
        suggested = norm(row['suggested_text'])
        if current and suggested and current == suggested:
            failures.append(
                f"implementation_actions #{row['id']} | {row['action_family']} | {row['page_url']}"
            )

    if failures:
        print(f"[NOOP-REWRITE-CHECK] Audit {args.audit_id}")
        print(f"  Found {len(failures)} no-op rewrite payload rows:")
        for item in failures[:25]:
            print(f"    FAIL: {item}")
        if len(failures) > 25:
            print(f"    ... and {len(failures) - 25} more")
        print("\n  FIX: Remove or regenerate any rewrite row where current text equals suggested text.")
        sys.exit(1)

    print(f"[NOOP-REWRITE-CHECK] Audit {args.audit_id} — PASS")


if __name__ == '__main__':
    main()
