#!/usr/bin/env python3
"""Validate source-layer PageRank/internal-link implementation actions.

This gate runs inside Lobster before doc generation. It blocks rows that only
describe the target page problem instead of giving exact source-page edit
directions.
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from urllib.parse import urlparse

sys.stdout.reconfigure(encoding='utf-8')

ACTIONABLE_STATUSES = {'planned', 'approved', 'pending', 'ready'}
IGNORED_STATUSES = {'done', 'superseded', 'rejected', 'quarantined', 'needs_human_review'}
TESTIMONIAL_REVIEW_PATTERNS = [
    r'^[\s"\u201c\u2018\']',
    r'\b(testimonial|patient review|customer review|google review|5-star|five-star)\b',
    r'\b(highly recommend|would absolutely recommend|recommend dr\.?|recommend this)\b',
    r'\b(my experience|amazing experience|nothing short of spectacular)\b',
    r'\b(made me feel|feel so comfortable|makes you feel very comfortable)\b',
    r'\b(i am so lucky|i.?m so lucky|i found a family member)\b',
    r'\b(doctor was exceptional|dr\.?\s+\w+\s+was wonderful|dr\.?\s+\w+\s+is what a doctor aspires to be)\b',
    r'\b(quality of patient care|post-op care|staff was amazing|well-informed staff)\b',
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description='Require exact source-page payloads for PageRank/internal-link actions')
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--db', default='data/rankings.db')
    return parser.parse_args()


def normalize_url(url: str | None) -> str:
    raw = (url or '').strip()
    if not raw:
        return ''
    parsed = urlparse(raw)
    scheme = parsed.scheme or 'https'
    netloc = parsed.netloc.lower()
    if netloc.startswith('www.'):
        netloc = netloc[4:]
    path = parsed.path or '/'
    if path != '/' and path.endswith('/'):
        path = path[:-1]
    return f'{scheme}://{netloc}{path}'


def path_from_url(url: str | None) -> str:
    normalized = normalize_url(url)
    if not normalized:
        return ''
    return urlparse(normalized).path or '/'


def load_actions(conn: sqlite3.Connection, audit_id: int) -> list[sqlite3.Row]:
    conn.row_factory = sqlite3.Row
    return conn.execute(
        """
        SELECT id, page_url, source_url, target_url, action_type, status,
               title, anchor_text, find_text, replace_text, placement,
               reason_why, source_signals_json
        FROM implementation_actions
        WHERE audit_id = ?
          AND action_family = 'internal_link_add'
          AND COALESCE(target_url, '') != ''
        ORDER BY id
        """,
        (audit_id,),
    ).fetchall()


def parse_signals(raw: str | None) -> dict:
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        return {}


def has_target_href(replace_text: str, target_url: str) -> bool:
    target_path = path_from_url(target_url)
    if not replace_text or not target_path:
        return False
    return target_url in replace_text or f'href="{target_url}"' in replace_text or target_path in replace_text


def looks_like_testimonial_or_review(text: str | None) -> bool:
    raw = (text or '').strip()
    if not raw:
        return False
    lowered = raw.lower()
    explicit_hit = any(re.search(pattern, lowered) for pattern in TESTIMONIAL_REVIEW_PATTERNS[1:])
    if explicit_hit:
        return True

    quote_wrapped = bool(re.search(TESTIMONIAL_REVIEW_PATTERNS[0], raw))
    score = 2 if quote_wrapped else 0
    if re.search(r'\b(i|i.?ve|i.?m|my|me|we|our)\b', lowered):
        score += 1
    if re.search(r'\b(experience|comfortable|caring|professional|wonderful|amazing|spectacular|lucky|recommend)\b', lowered):
        score += 1
    if re.search(r'\b(dr\.?|doctor|staff|office|patient care|post-op)\b', lowered):
        score += 1
    return score >= 3


def validate_action(row: sqlite3.Row) -> list[str]:
    failures: list[str] = []
    status = (row['status'] or 'planned').strip().lower()
    if status in IGNORED_STATUSES:
        return failures
    if status not in ACTIONABLE_STATUSES:
        failures.append(f'unknown active status "{status}"')

    page_url = normalize_url(row['page_url'])
    source_url = normalize_url(row['source_url'])
    target_url = normalize_url(row['target_url'])
    signals = parse_signals(row['source_signals_json'])

    if not page_url:
        failures.append('missing page_url/source edit URL')
    if source_url and source_url != page_url:
        failures.append('source_url must match page_url for source-page edits')
    if not target_url:
        failures.append('missing target_url')
    if page_url and target_url and page_url == target_url:
        failures.append('source page and target page are the same')

    for field in ('anchor_text', 'find_text', 'replace_text', 'placement', 'reason_why'):
        if not (row[field] or '').strip():
            failures.append(f'missing {field}')

    if row['find_text'] and row['replace_text'] and row['find_text'].strip() == row['replace_text'].strip():
        failures.append('find_text and replace_text are identical')
    if row['replace_text'] and target_url and not has_target_href(row['replace_text'], target_url):
        failures.append('replace_text does not include a link to target_url')
    if looks_like_testimonial_or_review(row['find_text']) or looks_like_testimonial_or_review(row['replace_text']):
        failures.append('internal-link action uses testimonial/review copy as the editable placement; protected proof/review content is not eligible for PageRank link insertion')

    combined_direction = ' '.join([
        row['title'] or '',
        row['placement'] or '',
        row['reason_why'] or '',
        signals.get('exact_direction') or '',
    ]).lower()
    if 'source page' not in combined_direction:
        failures.append('payload does not explicitly say source page')
    if 'target page' not in combined_direction and 'destination' not in combined_direction:
        failures.append('payload does not make target page/destination distinction')
    if signals.get('edit_surface') != 'source_page':
        failures.append('source_signals_json.edit_surface must be source_page')
    if normalize_url(signals.get('source_page_url')) and normalize_url(signals.get('source_page_url')) != page_url:
        failures.append('source_signals_json.source_page_url does not match page_url')
    if normalize_url(signals.get('target_page_url')) and normalize_url(signals.get('target_page_url')) != target_url:
        failures.append('source_signals_json.target_page_url does not match target_url')

    banned_target_mode = [
        'to strengthen this page',
        'edit these source pages to support this target',
        'target page to strengthen',
    ]
    if any(phrase in combined_direction for phrase in banned_target_mode):
        failures.append('payload uses target-page support framing')

    return failures


def main() -> int:
    args = parse_args()
    conn = sqlite3.connect(args.db)
    rows = load_actions(conn, args.audit_id)
    conn.close()

    failures: list[str] = []
    checked = 0
    same_find_groups: dict[tuple[str, str], list[int]] = {}
    for row in rows:
        row_failures = validate_action(row)
        status = (row['status'] or 'planned').strip().lower()
        if status not in IGNORED_STATUSES:
            checked += 1
            page_key = normalize_url(row['page_url'])
            find_key = re.sub(r'\s+', ' ', (row['find_text'] or '').strip()).lower()
            if page_key and find_key:
                same_find_groups.setdefault((page_key, find_key), []).append(int(row['id']))
        for failure in row_failures:
            failures.append(f'implementation_actions {row["id"]}: {failure}')

    for (page_url, find_text), ids in same_find_groups.items():
        if len(ids) > 1:
            failures.append(
                f'implementation_actions {", ".join(str(i) for i in ids)}: duplicate source-page FIND text on {path_from_url(page_url)}; '
                'Lobster must choose one exact replacement for a paragraph, not competing PageRank edits'
            )

    print(f'[PAGERANK-ACTION-PAYLOAD-CONTRACT] Audit {args.audit_id}')
    print(f'  Active internal-link actions checked: {checked}')
    print(f'  Failures: {len(failures)}')

    if failures:
        print('\nFAILURES:')
        for failure in failures[:100]:
            print(f'  FAIL: {failure}')
        if len(failures) > 100:
            print(f'  ... {len(failures) - 100} more failures omitted')
        print(
            '\nFIX: Rerun Lobster Phase 1 materialization. Every PageRank/internal-link action must '
            'store page_url/source_url as the page to edit, target_url as destination only, exact '
            'FIND/REPLACE copy, anchor text, and source_signals_json.edit_surface=source_page.'
        )
        return 1

    print('\nPASS: PageRank/internal-link action rows have exact source-page edit directions')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
