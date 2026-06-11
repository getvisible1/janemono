#!/usr/bin/env python3
"""
Hook: casey-defaults-required.py

Block doc generation unless Casey-style semantic briefs are the default source of
truth for key rewrite families on priority pages.

Rules:
1. Priority pages must have semantic_rewrite_briefs rows.
2. If a semantic brief suggests a changed title/meta/H1, there must be a
   semantic-source implementation_action for that family.
3. If a semantic brief has H2 targets, there must be a semantic-source
   h2_rewrite action.
4. If a semantic brief expects opening guidance, there must be a semantic-source
   opening_paragraph_rewrite action.
5. If a semantic brief has planned triples, there must be at least one
   semantic-source semantic_triple_add action.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys

sys.stdout.reconfigure(encoding='utf-8')

PRIORITY_TYPES = ('service', 'service_page', 'service_location', 'geo_service_page', 'home', 'homepage')


def normalize_url(url: str | None) -> str:
    value = (url or '').strip().lower()
    value = value.replace('http://', 'https://')
    value = value.replace('https://www.', 'https://')
    return value.rstrip('/')


def sanitize_text(value: str | None) -> str:
    return ' '.join(str(value or '').replace('\n', ' ').split()).strip().strip('"')


def is_noop(current_text: str | None, suggested_text: str | None) -> bool:
    return bool(sanitize_text(current_text) and sanitize_text(current_text).lower() == sanitize_text(suggested_text).lower())


def parse_json(value, default):
    if not value:
        return default
    if isinstance(value, (dict, list)):
        return value
    try:
        return json.loads(value)
    except Exception:
        return default


def semantic_h2_targets(brief_row) -> list[str]:
    items = parse_json(brief_row['h2_sections_json'], [])
    cleaned: list[str] = []
    seen: set[str] = set()
    weak_prefixes = ('unlock ', 'request ', 'contact ', 'call ', 'schedule ', 'book ', 'discover ', 'learn ', 'why choose ')
    weak_fragments = {'unlock your future', 'request a consultation', 'contact us', 'call today', 'free consultation', 'featured in', 'why choose us', 'learn more'}
    for item in items:
        text = sanitize_text(item)
        lower = text.lower()
        if not text:
            continue
        if any(lower.startswith(prefix) for prefix in weak_prefixes):
            continue
        if any(fragment in lower for fragment in weak_fragments):
            continue
        if lower in seen:
            continue
        seen.add(lower)
        cleaned.append(text)
    return cleaned


def brief_requires_opening(brief_row) -> bool:
    for key in ('opening_brand_triple_json', 'planned_triples_json'):
        raw = brief_row[key] or ''
        if raw and raw not in ('[]', '{}'):
            return True
    return False


def brief_has_planned_triples(brief_row) -> bool:
    items = parse_json(brief_row['planned_triples_json'], [])
    for item in items:
        if not isinstance(item, dict):
            continue
        if any(sanitize_text(item.get(key)) for key in ('subject', 'predicate', 'object', 'sample_text')):
            return True
    return False


def action_uses_semantic_source(row) -> bool:
    source_tools = parse_json(row['source_tools_json'], {})
    if isinstance(source_tools, dict):
        if 'semantic_rewrite_briefs' in source_tools:
            return True
        if str(source_tools.get('planner') or '').strip().lower() == 'semantic_rewrite_planner':
            return True
    if isinstance(source_tools, list):
        lowered = {str(v).strip().lower() for v in source_tools if v is not None}
        if 'semantic_rewrite_briefs' in lowered or 'semantic_rewrite_planner' in lowered:
            return True
    raw = str(row['source_tools_json'] or '').lower()
    return 'semantic_rewrite_briefs' in raw or 'semantic_rewrite_planner' in raw


def renderable_action(rows, require_before=False, allow_placement=False) -> bool:
    for row in rows:
        if not action_uses_semantic_source(row):
            continue
        after = sanitize_text(row['suggested_text'] or row['replace_text'])
        before = sanitize_text(row['current_text'] or row['find_text'])
        placement = sanitize_text(row['placement'])
        if after and (not require_before or before or (allow_placement and placement)):
            return True
    return False


def main() -> int:
    parser = argparse.ArgumentParser(description='Require Casey-style semantic defaults before doc generation')
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--db', default='data/rankings.db')
    args = parser.parse_args()

    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    cur.execute(
        f"""
        SELECT DISTINCT url
        FROM page_classifications
        WHERE audit_id = ?
          AND page_type IN ({','.join('?' for _ in PRIORITY_TYPES)})
        ORDER BY url
        """,
        (args.audit_id, *PRIORITY_TYPES),
    )
    priority_urls = [normalize_url(r['url']) for r in cur.fetchall() if normalize_url(r['url'])]

    print(f'Casey Defaults Required Hook — Audit #{args.audit_id}')
    print('=' * 60)
    print(f'Priority pages: {len(priority_urls)}')

    if not priority_urls:
        print('[WARN] No priority pages found')
        return 0

    failures: list[str] = []
    checked_pages = 0

    for page_url in priority_urls:
        brief = cur.execute(
            'SELECT * FROM semantic_rewrite_briefs WHERE audit_id = ? AND page_url IN (?, ?, ?)',
            (args.audit_id, page_url, page_url + '/', page_url.rstrip('/')),
        ).fetchone()
        if not brief:
            failures.append(f'Missing semantic_rewrite_briefs row for priority page: {page_url}')
            continue

        checked_pages += 1
        crawl = cur.execute(
            'SELECT title, meta_description, h1, h2s FROM crawl_pages WHERE audit_id = ? AND url IN (?, ?, ?) LIMIT 1',
            (args.audit_id, page_url, page_url + '/', page_url.rstrip('/')),
        ).fetchone()
        if not crawl:
            failures.append(f'Missing crawl_pages row for priority page: {page_url}')
            continue

        actions = cur.execute(
            '''
            SELECT action_family, suggested_text, replace_text, current_text, find_text, placement, source_tools_json
            FROM implementation_actions
            WHERE audit_id = ? AND page_url IN (?, ?, ?)
            ''',
            (args.audit_id, page_url, page_url + '/', page_url.rstrip('/')),
        ).fetchall()
        by_family: dict[str, list[sqlite3.Row]] = {}
        for row in actions:
            by_family.setdefault((row['action_family'] or '').strip().lower(), []).append(row)

        expectation_map = [
            ('title', brief['title_suggestion'], crawl['title'], 'title_rewrite'),
            ('meta description', brief['meta_suggestion'], crawl['meta_description'], 'meta_rewrite'),
            ('H1', brief['h1_suggestion'], crawl['h1'], 'h1_rewrite'),
        ]
        for label, suggested, current, family in expectation_map:
            if sanitize_text(suggested) and not is_noop(current, suggested):
                if not renderable_action(by_family.get(family, [])):
                    failures.append(f'{page_url}: semantic brief has a changed {label} suggestion but no semantic-source {family} action')

        if semantic_h2_targets(brief) and not renderable_action(by_family.get('h2_rewrite', []), require_before=False):
            failures.append(f'{page_url}: semantic brief has H2 targets but no semantic-source h2_rewrite action')

        if brief_requires_opening(brief) and not renderable_action(by_family.get('opening_paragraph_rewrite', []), require_before=True, allow_placement=True):
            failures.append(f'{page_url}: semantic brief requires an opening paragraph action but no semantic-source opening_paragraph_rewrite payload was found')

        if brief_has_planned_triples(brief) and not renderable_action(by_family.get('semantic_triple_add', []), require_before=False):
            failures.append(f'{page_url}: semantic brief planned triples exist but no semantic-source semantic_triple_add action was found')

    print(f'Semantic brief rows checked: {checked_pages}/{len(priority_urls)}')

    if failures:
        print(f'FAIL: {len(failures)} Casey-default issues found')
        for item in failures[:20]:
            print(f'  - {item}')
        if len(failures) > 20:
            print(f'  ... and {len(failures) - 20} more')
        conn.close()
        return 1

    print('PASS: Casey-style semantic briefs are the default source for priority-page rewrite families and planned triples')
    conn.close()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
