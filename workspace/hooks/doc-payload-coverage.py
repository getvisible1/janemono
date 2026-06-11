#!/usr/bin/env python3
"""
Hook: doc-payload-coverage.py

Fail if any page included in the implementation doc lacks implementation-ready
section output.

This blocks cases where a page has some payload row in the DB, but the rendered
doc still ships with non-actionable output such as:
- generic title/meta recommendations without replacement copy
- H2 sections that only dump the full proposed list instead of per-H2 changes
- content sections that have no opening/body rewrite despite REFRESH/REWRITE need
- fallback-only sections hiding behind "payload exists"

Usage:
  python hooks/doc-payload-coverage.py --audit-id 39 --file clients/example.md --db data/rankings.db
"""

import argparse
import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / 'tools') not in sys.path:
    sys.path.insert(0, str(ROOT / 'tools'))

try:
    from implementation_package_builder import get_page_packages, normalize_url as pkg_normalize_url
    HAS_PACKAGE_BUILDER = True
except ImportError:
    HAS_PACKAGE_BUILDER = False

sys.stdout.reconfigure(encoding='utf-8')


def parse_args():
    p = argparse.ArgumentParser(description='Verify every doc page has generated payload coverage')
    p.add_argument('--audit-id', type=int, required=True)
    p.add_argument('--file', required=True)
    p.add_argument('--db', default='data/rankings.db')
    return p.parse_args()


def page_sections(doc_text: str):
    matches = list(re.finditer(r'^##\s+(/[^\n]*)$', doc_text, flags=re.M))
    sections = []
    for i, m in enumerate(matches):
        path = m.group(1).strip()
        start = m.start()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(doc_text)
        chunk = doc_text[start:end]
        url_match = re.search(r'^URL:\s+(https?://\S+)', chunk, flags=re.M)
        if url_match:
            sections.append((path, url_match.group(1).strip(), chunk))
    return sections


def url_variants(url: str):
    base = url.rstrip('/')
    variants = {url, base, base + '/'}
    if '://www.' in base:
        naked = base.replace('://www.', '://', 1)
        variants.update({naked, naked + '/'})
    else:
        www = base.replace('://', '://www.', 1)
        variants.update({www, www + '/'})
    return list(variants)


def count_rows(cur, table: str, audit_id: int, page_url: str, extra_sql: str = '', extra_params: list | None = None):
    vars = url_variants(page_url)
    placeholders = ','.join('?' for _ in vars)
    query = f'SELECT COUNT(*) FROM {table} WHERE audit_id = ? AND page_url IN ({placeholders})'
    if extra_sql:
        query += f' AND {extra_sql}'
    params = [audit_id, *vars]
    if extra_params:
        params.extend(extra_params)
    return cur.execute(query, params).fetchone()[0]


def get_section(chunk: str, heading: str, next_heading: str | None = None) -> str:
    pattern = rf'^### {re.escape(heading)}\s*(.*)'
    match = re.search(pattern, chunk, flags=re.S | re.M)
    if not match:
        return ''
    text = match.group(1)
    if next_heading:
        split_pat = rf'\n### {re.escape(next_heading)}\b'
        parts = re.split(split_pat, text, maxsplit=1, flags=re.M)
        return parts[0]
    return text


def has_any(text: str, needles: list[str]) -> bool:
    t = text or ''
    return any(n in t for n in needles)


def main():
    args = parse_args()
    doc_path = Path(args.file)
    if not doc_path.exists():
        print(f'ERROR: file not found: {args.file}')
        return 1

    doc_text = doc_path.read_text(encoding='utf-8', errors='ignore')
    sections = page_sections(doc_text)
    conn = sqlite3.connect(args.db)
    cur = conn.cursor()

    doc_bucket_urls = None
    doc_bucket_page_count = None
    if HAS_PACKAGE_BUILDER:
        try:
            packages = get_page_packages(args.db, args.audit_id)
            doc_bucket_page_count = len(packages.get('doc_pages', []))
            doc_bucket_urls = set()
            for p in packages.get('doc_pages', []):
                if not getattr(p, 'actions', None):
                    continue
                for variant in url_variants(p.url):
                    doc_bucket_urls.add(pkg_normalize_url(variant))
        except Exception:
            doc_bucket_urls = None

    failures = []
    checked = 0
    for path, page_url, chunk in sections:
        if doc_bucket_urls is not None and pkg_normalize_url(page_url) not in doc_bucket_urls:
            continue
        checked += 1
        rewrite_count = count_rows(cur, 'content_rewrites', args.audit_id, page_url)
        action_count = count_rows(cur, 'implementation_actions', args.audit_id, page_url)

        title_sec = get_section(chunk, 'Section 4: Title Tag', 'Section 5: Meta Description')
        meta_sec = get_section(chunk, 'Section 5: Meta Description', 'Section 6: H1')
        h1_sec = get_section(chunk, 'Section 6: H1', 'Section 7: H2-H6 Suggestions') or get_section(chunk, 'Section 6: H1', 'Section 7: H2 Structure')
        h2_sec = get_section(chunk, 'Section 7: H2-H6 Suggestions', 'Section 8: Content Changes') or get_section(chunk, 'Section 7: H2 Structure', 'Section 8: Content Changes')
        content_sec = get_section(chunk, 'Section 8: Content Changes', 'Section 10: PageRank + Internal Links')

        disposition_refresh_or_rewrite = 'Content Disposition: REFRESH' in chunk or 'Content Disposition: REWRITE' in chunk

        if rewrite_count == 0 and action_count == 0:
            failures.append(f'NO PAYLOAD: {path} ({page_url}) has 0 content_rewrites and 0 implementation_actions')
            continue

        title_need = (
            count_rows(cur, 'recommendations', args.audit_id, page_url, 'category = ?', ['title_tag']) > 0
            or count_rows(cur, 'implementation_actions', args.audit_id, page_url, 'action_family = ?', ['title_tag']) > 0
            or count_rows(cur, 'content_rewrites', args.audit_id, page_url, "element_type IN ('title','title_tag')") > 0
        )
        title_ready = has_any(title_sec, ['- AFTER:', '- SUGGESTED:', '- REPLACE WITH:', '> **REPLACE WITH:**', '✅ VERIFIED LIVE:'])
        if title_need and not title_ready:
            failures.append(f'TITLE NOT IMPLEMENTATION-READY: {path} ({page_url})')

        meta_need = (
            count_rows(cur, 'recommendations', args.audit_id, page_url, 'category = ?', ['meta_description']) > 0
            or count_rows(cur, 'implementation_actions', args.audit_id, page_url, 'action_family = ?', ['meta_rewrite']) > 0
            or count_rows(cur, 'content_rewrites', args.audit_id, page_url, "element_type IN ('meta','meta_description')") > 0
        )
        meta_ready = has_any(meta_sec, ['- AFTER:', '- SUGGESTED:', '- REPLACE WITH:', '> **REPLACE WITH:**', '✅ VERIFIED LIVE:'])
        if meta_need and not meta_ready:
            failures.append(f'META NOT IMPLEMENTATION-READY: {path} ({page_url})')

        h1_need = (
            count_rows(cur, 'recommendations', args.audit_id, page_url, 'category = ?', ['h1_optimization']) > 0
            or count_rows(cur, 'implementation_actions', args.audit_id, page_url, 'action_family = ?', ['h1_rewrite']) > 0
            or count_rows(cur, 'content_rewrites', args.audit_id, page_url, "element_type = 'h1'") > 0
        )
        h1_ready = has_any(h1_sec, ['- AFTER:', '- SUGGESTED:', '- REPLACE WITH:', '> **REPLACE WITH:**', '✅ VERIFIED LIVE:', 'STATUS: Rewrite suppressed by quality gate'])
        if h1_need and not h1_ready:
            failures.append(f'H1 NOT IMPLEMENTATION-READY: {path} ({page_url})')

        h2_need = (
            count_rows(cur, 'implementation_actions', args.audit_id, page_url, 'action_family = ?', ['h2_rewrite']) > 0
            or count_rows(cur, 'content_rewrites', args.audit_id, page_url, "element_type = 'h2'") > 0
        )
        h2_ready = has_any(h2_sec, [
            'FIND THIS H2:',
            'REPLACE WITH THIS H2:',
            'ADD THIS NEW H2:',
            '**ACTION:** Remove this H2',
            '- BEFORE:',
            '- AFTER:',
            '> **FIND:**',
            '> **REPLACE WITH:**',
            '| ACTION: REWRITE',
            '**H2-H6 Suggestions (actionable heading rewrites first):**',
        ])
        h2_template_suppressed = 'No concrete H2 rewrite instructions remain after filtering template/global headings' in h2_sec
        if h2_need and not h2_ready and not h2_template_suppressed:
            failures.append(f'H2 NOT IMPLEMENTATION-READY: {path} ({page_url})')

        content_need = (
            disposition_refresh_or_rewrite
            or count_rows(cur, 'recommendations', args.audit_id, page_url, "category IN ('content_quality','content_rewrite','content_relevance','content_refresh','content_strategy')") > 0
            or count_rows(cur, 'implementation_actions', args.audit_id, page_url, "action_family IN ('opening_paragraph_rewrite','content_addition')") > 0
            or count_rows(cur, 'content_rewrites', args.audit_id, page_url, "element_type IN ('body','opening_paragraph')") > 0
        )
        content_ready = (
            count_rows(cur, 'implementation_actions', args.audit_id, page_url, "action_family IN ('opening_paragraph_rewrite','content_addition')") > 0
            or count_rows(cur, 'content_rewrites', args.audit_id, page_url, "element_type IN ('body','opening_paragraph')") > 0
            or has_any(content_sec, ['Comprehensive Content Implementation', 'Opening Paragraph Rewrite', '**Content Addition', '- FIND:', '- AFTER:', '> **FIND:**', '> **REPLACE WITH:**'])
        )
        if content_need and not content_ready:
            failures.append(f'CONTENT NOT IMPLEMENTATION-READY: {path} ({page_url})')

    print(f'[DOC-PAYLOAD-COVERAGE] Audit {args.audit_id}')
    print(f'  Pages checked: {checked}')
    if doc_bucket_urls is not None:
        print(f'  Scope: doc bucket only ({doc_bucket_page_count or 0} packaged page(s))')
    print(f'  Failures: {len(failures)}')

    if failures:
        print('\nFAILURES:')
        for f in failures:
            print(f'  FAIL: {f}')
        return 1

    print('\nPASS: Every page in the doc has generated payload coverage')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
