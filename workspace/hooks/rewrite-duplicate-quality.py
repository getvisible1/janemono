#!/usr/bin/env python3
"""
Hook: rewrite-duplicate-quality.py

Blocks delivery when rendered Section 8 semantic/body support items are generic,
duplicated across pages, or duplicate the opening paragraph rewrite.

This prevents the [REDACTED_NAME] Audit 48 failure mode where coverage existed, but the
newly surfaced semantic support items were templated sentences like
"Brand provides X services" or repeated service-area boilerplate across many pages.
"""
from __future__ import annotations

import argparse
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')


def norm(text: str) -> str:
    text = (text or '').lower()
    text = re.sub(r'https?://\S+', '', text)
    text = re.sub(r'[^a-z0-9\s]+', ' ', text)
    text = re.sub(r'\s+', ' ', text).strip()
    return text


def split_pages(markdown: str):
    marker = '# PART B: PER-PAGE SECTIONS'
    if marker in markdown:
        markdown = markdown.split(marker, 1)[1]
    chunks = re.split(r'\n##\s+', '\n' + markdown)
    for chunk in chunks:
        m = re.search(r'(?m)^URL:\s*(\S+)', chunk)
        if m:
            yield m.group(1).rstrip('/'), chunk


def get_section(page_text: str, section_num: str):
    m = re.search(
        rf'(?ms)^### Section {re.escape(section_num)}:[^\n]*\n(.*?)(?=^### Section \d+[A-Z]?:|^##\s+|\Z)',
        page_text,
    )
    return m.group(1) if m else ''


def extract_opening_replace(section8: str):
    # Opening foundation block uses first REPLACE WITH line before support items.
    before_support = section8.split('- Fold these supporting changes', 1)[0]
    m = re.search(r'- REPLACE WITH:\s+"([^"]+)"', before_support)
    return m.group(1).strip() if m else ''


def extract_support_adds(section8: str):
    adds = []
    for m in re.finditer(r'- ADD:\s+"([^"]+)"', section8):
        adds.append(m.group(1).strip())
    return adds


GENERIC_PATTERNS = [
    re.compile(r'^[A-Z][A-Za-z0-9 &.,\'-]+ provides [A-Z]?[A-Za-z0-9 &.,\'-]+ services\.?$', re.I),
    re.compile(r'^[A-Z][A-Za-z0-9 &.,\'-]+ offers [A-Z]?[A-Za-z0-9 &.,\'-]+ services\.?$', re.I),
    re.compile(r'^[A-Z][A-Za-z0-9 &.,\'-]+ provides [A-Z]?[A-Za-z0-9 &.,\'-]+\.?$', re.I),
    re.compile(r'^[A-Z][A-Za-z0-9 &.,\'-]+ offers [A-Z]?[A-Za-z0-9 &.,\'-]+\.?$', re.I),
    re.compile(r'^[A-Z][A-Za-z0-9 &.,\'-]+ serves [A-Za-z ,.-]+\.?$', re.I),
]

GENERIC_FRAGMENTS = {
    'provides services',
    'offers services',
    'serves orange county',
    'serves los angeles',
    'serves orange county ca and los angeles ca',
}


def looks_generic(sentence: str) -> bool:
    clean = sentence.strip()
    low = norm(clean)
    if any(fragment in low for fragment in GENERIC_FRAGMENTS):
        return True
    if any(p.match(clean) for p in GENERIC_PATTERNS):
        # Allow if sentence contains at least one concrete modifier/outcome beyond the bare service label.
        outcome_terms = {
            'before', 'after', 'revision', 'recovery', 'photos', 'patient', 'patients',
            'consultation', 'medical history', 'anatomy', 'goals', 'symptoms', 'comfort',
            'confidence', 'safety', 'procedure', 'laser', 'hormone', 'repair', 'reduction',
        }
        return not any(term in low for term in outcome_terms)
    # Too-short semantic support tends to be filler unless it has a concrete clinical/process term.
    if len(low.split()) <= 7 and re.search(r'\b(provides|offers|serves|helps)\b', low):
        return True
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--file', required=True)
    ap.add_argument('--audit-id')
    ap.add_argument('--max-cross-page-repeat', type=int, default=1)
    args = ap.parse_args()

    path = Path(args.file)
    if not path.exists():
        print(f'[REWRITE-DUPLICATE-QUALITY] FAIL: file not found: {args.file}')
        return 1

    text = path.read_text(encoding='utf-8', errors='ignore')
    issues = []
    support_by_norm = defaultdict(list)
    pages_checked = 0
    support_count = 0

    for url, page in split_pages(text):
        s8 = get_section(page, '8')
        if not s8:
            continue
        pages_checked += 1
        opening = norm(extract_opening_replace(s8))
        adds = extract_support_adds(s8)
        support_count += len(adds)

        counts = Counter(norm(add) for add in adds if norm(add))
        for ntext, count in counts.items():
            if count > 1:
                issues.append(f'{url}: duplicate support sentence within page ({count}x): {ntext[:140]}')

        for add in adds:
            nadd = norm(add)
            if not nadd:
                continue
            support_by_norm[nadd].append((url, add))
            if opening and nadd in opening:
                issues.append(f'{url}: support ADD duplicates opening paragraph rewrite: "{add}"')
            if looks_generic(add):
                issues.append(f'{url}: generic/templated semantic support sentence: "{add}"')

    for ntext, rows in sorted(support_by_norm.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        if len(rows) > args.max_cross_page_repeat:
            sample_urls = ', '.join(url for url, _ in rows[:5])
            issues.append(f'CROSS_PAGE: support sentence repeated {len(rows)}x: "{rows[0][1]}" | sample URLs: {sample_urls}')

    print(f'[REWRITE-DUPLICATE-QUALITY] Audit {args.audit_id or "N/A"}')
    print(f'  Pages with Section 8 checked: {pages_checked}')
    print(f'  Support ADD lines checked: {support_count}')
    print(f'  Failures: {len(issues)}')

    if issues:
        print('\nFAILURES:')
        for issue in issues[:60]:
            print('  FAIL:', issue)
        if len(issues) > 60:
            print(f'  ... {len(issues) - 60} more')
        print('\nFIX: Regenerate Section 8 support from page-specific semantic triples/context gaps. Modify existing copy first; do not emit repeated boilerplate service-area/provider sentences.')
        return 1

    print('\nPASS: Section 8 support items are page-specific, non-duplicative, and not generic boilerplate')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
