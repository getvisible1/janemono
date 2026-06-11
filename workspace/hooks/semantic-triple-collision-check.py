#!/usr/bin/env python3
"""Block delivery when semantic triple implementation rows collide on the same paragraph."""

import argparse
import sqlite3
import sys

sys.stdout.reconfigure(encoding='utf-8')


def norm(value):
    return ' '.join(str(value or '').split()).strip().lower()


def is_opening_target(value):
    lower = norm(value)
    return 'opening paragraph' in lower or 'first 2 sentences' in lower


def texts_overlap(left, right):
    left_norm = norm(left)
    right_norm = norm(right)
    if not left_norm or not right_norm:
        return False
    return left_norm == right_norm or left_norm in right_norm or right_norm in left_norm


def main() -> int:
    parser = argparse.ArgumentParser(description='Check semantic triple paragraph collisions in implementation_actions')
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--db', default='data/rankings.db')
    args = parser.parse_args()

    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    rows = cur.execute(
        """
        SELECT id, page_url, find_text, current_text, replace_text, suggested_text, placement, dedup_hash
        FROM implementation_actions
        WHERE audit_id = ?
          AND action_family = 'semantic_triple_add'
          AND status IN ('planned', 'approved', 'pending')
        ORDER BY page_url, id
        """,
        (args.audit_id,),
    ).fetchall()
    opening_rows = cur.execute(
        """
        SELECT id, page_url, find_text, current_text, replace_text, suggested_text, placement, dedup_hash
        FROM implementation_actions
        WHERE audit_id = ?
          AND action_family = 'opening_paragraph_rewrite'
          AND status IN ('planned', 'approved', 'pending')
        ORDER BY page_url, id
        """,
        (args.audit_id,),
    ).fetchall()
    conn.close()

    paragraph_groups = {}
    exact_groups = {}
    failures = []
    opening_by_page = {}

    for row in opening_rows:
        opening_by_page.setdefault(row['page_url'] or '', []).append(row)

    for row in rows:
        page_url = row['page_url'] or ''
        find_key = norm(row['find_text'] or row['current_text'])
        replace_key = norm(row['replace_text'] or row['suggested_text'])
        placement_key = norm(row['placement'])

        if find_key:
            key = (page_url, find_key)
            bucket = paragraph_groups.setdefault(key, {'ids': [], 'replacements': set()})
            bucket['ids'].append(str(row['id']))
            if replace_key:
                bucket['replacements'].add(replace_key)

        exact_key = (page_url, find_key, replace_key, placement_key)
        exact_bucket = exact_groups.setdefault(exact_key, [])
        exact_bucket.append(str(row['id']))

        for opening in opening_by_page.get(page_url, []):
            opening_find = norm(opening['find_text'] or opening['current_text'])
            opening_replace = norm(opening['replace_text'] or opening['suggested_text'])
            opening_placement = norm(opening['placement'])
            if texts_overlap(find_key, opening_find):
                failures.append(
                    f"{page_url}: semantic triple row {row['id']} collides with opening paragraph rewrite {opening['id']} on the same paragraph target"
                )
                break
            if texts_overlap(replace_key, opening_replace):
                failures.append(
                    f"{page_url}: semantic triple row {row['id']} duplicates opening paragraph rewrite {opening['id']} replacement text"
                )
                break
            if is_opening_target(placement_key) and is_opening_target(opening_placement):
                if not find_key or not opening_find:
                    failures.append(
                        f"{page_url}: semantic triple row {row['id']} collides with opening paragraph rewrite {opening['id']} on the opening paragraph placement"
                    )
                    break

    for (page_url, _find_key), bucket in paragraph_groups.items():
        if len(bucket['replacements']) > 1:
            failures.append(
                f"{page_url}: same semantic triple paragraph target has multiple competing replacements (IDs {', '.join(bucket['ids'])})"
            )

    for (page_url, find_key, replace_key, _placement_key), ids in exact_groups.items():
        if len(ids) > 1 and (find_key or replace_key):
            failures.append(
                f"{page_url}: duplicate semantic triple implementation rows with identical paragraph payload (IDs {', '.join(ids)})"
            )

    if failures:
        print(f"FAIL semantic-triple-collision-check for audit {args.audit_id}")
        for failure in failures:
            print(f"- {failure}")
        return 1

    print(f"PASS semantic-triple-collision-check for audit {args.audit_id} ({len(rows)} semantic triple rows checked)")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
