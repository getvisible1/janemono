#!/usr/bin/env python3
"""
Hook: rewrite-semantic-coverage.py

Blocks delivery when semantic/entity/context data exists for a rendered priority page
but the implementation guide only renders shallow rewrite output.

This prevents the [REDACTED_NAME] Audit 48 failure mode where semantic triples/entity/context
rows existed, but the doc mostly showed title/meta/H1/one H2/one opening paragraph
instead of a richer semantic rewrite implementation pack.
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from pathlib import Path
from urllib.parse import urlparse

sys.stdout.reconfigure(encoding='utf-8')


def norm(url: str) -> str:
    u = (url or '').strip()
    if not u:
        return ''
    u = u.replace('https://www.', 'https://').replace('http://www.', 'http://')
    return u.rstrip('/')


def variants(url: str):
    u = norm(url)
    if not u:
        return []
    vals = {u, u + '/'}
    if u.startswith('https://'):
        vals.add('http://' + u[len('https://'):])
    if u.startswith('http://'):
        vals.add('https://' + u[len('http://'):])
    return list(vals)


def split_page_sections(text: str):
    marker = '# PART B: PER-PAGE SECTIONS'
    if marker in text:
        text = text.split(marker, 1)[1]
    # Page sections start with ## /path or ## Page Title, followed by URL:
    chunks = re.split(r'\n##\s+', '\n' + text)
    out = []
    for chunk in chunks:
        m = re.search(r'(?m)^URL:\s*(\S+)', chunk)
        if m:
            out.append((norm(m.group(1)), chunk))
    return out


def section_block(page_text: str, section_num: str):
    pat = rf'(?ms)^### Section {re.escape(section_num)}:[^\n]*\n(.*?)(?=^### Section \d+[A-Z]?:|^##\s+|\Z)'
    m = re.search(pat, page_text)
    return m.group(1) if m else ''


def count_rows(conn, table: str, audit_id: int, url: str, url_col: str):
    try:
        total = 0
        for v in variants(url):
            total += conn.execute(
                f"SELECT COUNT(*) FROM {table} WHERE audit_id=? AND {url_col}=?",
                (audit_id, v),
            ).fetchone()[0]
        return total
    except sqlite3.Error:
        return 0


def semantic_missing_count(conn, audit_id: int, url: str):
    try:
        total = 0
        for v in variants(url):
            total += conn.execute(
                "SELECT COUNT(*) FROM semantic_triples WHERE audit_id=? AND url=? AND status='missing'",
                (audit_id, v),
            ).fetchone()[0]
        return total
    except sqlite3.Error:
        return 0


def context_score_low(conn, audit_id: int, url: str):
    try:
        rows = []
        for v in variants(url):
            rows.extend(conn.execute(
                "SELECT overall_score, grade, found, total FROM context_map_scores WHERE audit_id=? AND page_url=?",
                (audit_id, v),
            ).fetchall())
        if not rows:
            return False
        for score, grade, found, total in rows:
            try:
                if score is not None and float(score) < 70:
                    return True
            except Exception:
                pass
            if str(grade or '').upper() in {'D', 'F'}:
                return True
            try:
                if total and float(found or 0) / float(total) < 0.70:
                    return True
            except Exception:
                pass
        return False
    except sqlite3.Error:
        return False


def is_priority_page(conn, audit_id: int, url: str):
    try:
        rows = []
        for v in variants(url):
            rows.extend(conn.execute(
                "SELECT page_type FROM page_classifications WHERE audit_id=? AND url=?",
                (audit_id, v),
            ).fetchall())
        if not rows:
            # If doc rendered it and semantic data exists, treat as checkable.
            return True
        allowed = {'service', 'service_page', 'service_location', 'geo_service_page', 'home', 'homepage'}
        return any(str(r[0] or '').lower() in allowed for r in rows)
    except sqlite3.Error:
        return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--audit-id', required=True, type=int)
    ap.add_argument('--file', required=True)
    ap.add_argument('--db', default='data/rankings.db')
    args = ap.parse_args()

    file_path = Path(args.file)
    if not file_path.exists():
        print(f"[REWRITE-SEMANTIC-COVERAGE] FAIL: file not found: {args.file}")
        return 1

    text = file_path.read_text(encoding='utf-8', errors='ignore')
    pages = split_page_sections(text)
    conn = sqlite3.connect(args.db)

    failures = []
    checked = 0
    semantic_pages = 0
    header_inventory_pages = 0
    rich_section8_pages = 0

    for url, chunk in pages:
        if not url or not is_priority_page(conn, args.audit_id, url):
            continue
        missing_triples = semantic_missing_count(conn, args.audit_id, url)
        entity_rows = count_rows(conn, 'page_entities', args.audit_id, url, 'page_url')
        entity_gap_rows = count_rows(conn, 'entity_gaps', args.audit_id, url, 'page_url')
        context_low = context_score_low(conn, args.audit_id, url)
        has_semantic_source = bool(missing_triples or entity_rows or entity_gap_rows or context_low)
        checked += 1
        if not has_semantic_source:
            continue
        semantic_pages += 1

        s7 = section_block(chunk, '7')
        s8 = section_block(chunk, '8')
        heading_lines = len(re.findall(r'(?m)^- \d+\. H[1-6]:\s+\S+', s7))
        if heading_lines:
            header_inventory_pages += 1
        else:
            failures.append(f"{url}: Section 7 missing Full Heading Inventory H1-H6 rows")

        if '### Section 7: H2 Structure' in chunk:
            failures.append(f"{url}: Section 7 heading must be `H2-H6 Suggestions`, not legacy `H2 Structure`")
        if '**H2-H6 Suggestions (actionable heading rewrites first):**' not in s7:
            failures.append(f"{url}: Section 7 missing H2-H6 Suggestions actionable rewrite block")
        if '**Headers That Do Not Need Changes:**' not in s7 and 'ACTION: KEEP' in s7:
            failures.append(f"{url}: Section 7 no-change headings must be separated under Headers That Do Not Need Changes")
        if re.search(r'(?ms)^\*\*Headers That Do Not Need Changes:\*\*.*?REPLACE WITH:\s*KEEP AS-IS', s7):
            failures.append(f"{url}: Section 7 no-change heading list must not show REPLACE WITH: KEEP AS-IS")
        if '**H2 Changes:**' in s7:
            failures.append(f"{url}: Section 7 renders duplicate H2 Changes block; use H2-H6 Suggestions plus Headers That Do Not Need Changes only")
        if '**H3-H6 Recommendations:**' in s7:
            failures.append(f"{url}: Section 7 renders duplicate H3-H6 Recommendations block; use H2-H6 Suggestions plus Headers That Do Not Need Changes only")
        keep_with_why = re.findall(r'(?ms)^- H[1-6] #\d+ \| ACTION: KEEP\b(?:(?!^- H[1-6] #\d+ \| ACTION:).)*?^\s+- WHY:', s7)
        if keep_with_why:
            failures.append(f"{url}: Section 7 includes WHY on {len(keep_with_why)} KEEP AS-IS heading row(s); omit filler WHY for no-change rows")

        # If the source data says the page has semantic gaps, opening paragraph alone is not enough.
        support_items = len(re.findall(r'Support Item \d+', s8))
        semantic_support = s8.lower().count('semantic support')
        body_pairs = len(re.findall(r'FIND #\d+|REPLACE WITH #\d+', s8))
        add_lines = len(re.findall(r'(?m)^\s*- ADD:', s8))
        rich_items = support_items + semantic_support + body_pairs + add_lines
        has_opening = 'Opening foundation:' in s8 or 'Opening Foundation:' in s8
        has_comprehensive = 'Comprehensive Content Implementation' in s8
        if has_comprehensive and (rich_items >= 2 or (missing_triples <= 1 and has_opening and rich_items >= 1)):
            rich_section8_pages += 1
        else:
            reason = []
            if not has_comprehensive:
                reason.append('no Comprehensive Content Implementation block')
            if rich_items < 2 and missing_triples > 1:
                reason.append(f'only {rich_items} rendered semantic/body support item(s) for {missing_triples} missing triples')
            if has_opening and rich_items < 2:
                reason.append('opening paragraph rendered, but semantic/body support is too thin')
            failures.append(f"{url}: Section 8 semantic rewrite coverage too thin ({'; '.join(reason)})")

        instructional_adds = re.findall(
            r'(?im)^>\s*\*\*ADD:\*\*\s*"?(?:add|include|write)\s+(?:(?:a|one)\s+)?(?:sentence|copy|paragraph)\s+(?:explaining|showing|stating|about)\b',
            s8,
        )
        if instructional_adds:
            failures.append(f"{url}: Section 8 has {len(instructional_adds)} instructional ADD line(s); ADD must be exact paste-ready copy")

    print(f"[REWRITE-SEMANTIC-COVERAGE] Audit {args.audit_id}")
    print(f"  Rendered pages checked: {checked}")
    print(f"  Pages with semantic/entity/context source data: {semantic_pages}")
    print(f"  Pages with full heading inventory rendered: {header_inventory_pages}")
    print(f"  Pages with rich Section 8 semantic/body support: {rich_section8_pages}")
    print(f"  Failures: {len(failures)}")

    if failures:
        print('\nFAILURES:')
        for f in failures[:30]:
            print('  FAIL:', f)
        if len(failures) > 30:
            print(f'  ... {len(failures) - 30} more')
        return 1

    print('\nPASS: Semantic/header source data is represented by one clean heading matrix and rich Section 8 rewrite support')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
