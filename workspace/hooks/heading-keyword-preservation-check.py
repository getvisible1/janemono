#!/usr/bin/env python3
"""
Hook: heading-keyword-preservation-check

Verify that heading rewrites (H1-H5) do not drop terms that have GSC search
demand. If a term in the current heading has impressions in GSC query data,
the rewritten heading must preserve it or a direct synonym.

BLOCKING — fails delivery if intentional keyword terms are silently dropped.
"""

import argparse
import json
import re
import sqlite3
import sys
from collections import defaultdict

sys.stdout.reconfigure(encoding='utf-8')

# Common stop words to ignore when checking term preservation
STOP_WORDS = {
    'a', 'an', 'the', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for',
    'of', 'with', 'by', 'from', 'is', 'are', 'was', 'were', 'be', 'been',
    'being', 'have', 'has', 'had', 'do', 'does', 'did', 'will', 'would',
    'could', 'should', 'may', 'might', 'shall', 'can', 'our', 'your',
    'its', 'his', 'her', 'their', 'this', 'that', 'these', 'those',
    'it', 'we', 'you', 'he', 'she', 'they', 'i', 'me', 'us', 'him',
    'them', 'my', 'mine', 'yours', 'ours', 'theirs', 'what', 'which',
    'who', 'whom', 'how', 'when', 'where', 'why', 'not', 'no', 'nor',
    'so', 'if', 'then', 'than', 'too', 'very', 'just', 'about',
    'up', 'out', 'off', 'over', 'under', 'again', 'further',
    'also', 'as', 'each', 'every', 'all', 'both', 'few', 'more',
    'most', 'other', 'some', 'such', 'only', 'own', 'same',
}

# Brand/generic terms to skip (too generic to be "intentional keywords")
GENERIC_SKIP = {
    'dr', 'doctor', 'clinic', 'center', 'office', 'practice',
    'page', 'home', 'about', 'contact', 'services', 'service',
}


def normalize_term(t):
    return re.sub(r'[^a-z0-9]', '', t.lower())


def extract_significant_terms(heading_text):
    """Extract meaningful terms from a heading, excluding stop words."""
    words = re.findall(r'[a-zA-Z0-9]+', heading_text or '')
    terms = set()
    for w in words:
        norm = normalize_term(w)
        if norm and len(norm) > 2 and norm not in STOP_WORDS and norm not in GENERIC_SKIP:
            terms.add(norm)
    return terms


def load_gsc_terms_for_page(cur, audit_id, page_url):
    """Load GSC query terms that have impressions for this page URL."""
    gsc_terms = defaultdict(int)  # term -> total impressions
    url_variants = [page_url]
    stripped = page_url.rstrip('/')
    url_variants.append(stripped)
    url_variants.append(stripped + '/')

    # Try both column names (url vs page_url) for compatibility
    for col in ['url', 'page_url']:
        for url in url_variants:
            try:
                rows = cur.execute(
                    f"SELECT query, impressions FROM gsc_keywords WHERE {col} = ?",
                    (url,)
                ).fetchall()
            except Exception:
                continue
            for row in rows:
                query = (row[0] or '').lower()
                impressions = row[1] or 0
                if impressions > 0:
                    for word in re.findall(r'[a-z0-9]+', query):
                        norm = normalize_term(word)
                        if norm and len(norm) > 2 and norm not in STOP_WORDS:
                            gsc_terms[norm] = max(gsc_terms[norm], impressions)
        if gsc_terms:
            break  # found data with this column name
    return gsc_terms


def parse_heading_changes_from_doc(file_path):
    """Parse heading FIND/REPLACE pairs from the implementation doc."""
    changes = []
    with open(file_path, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    current_page_url = None
    current_page_path = None

    for i, line in enumerate(lines):
        stripped = line.strip()

        # Page header
        url_match = re.match(r'^URL:\s*(https?://\S+)', stripped)
        if url_match:
            current_page_url = url_match.group(1).strip()
            continue

        page_match = re.match(r'^##\s+(/\S*)\s*$', stripped)
        if page_match:
            current_page_path = page_match.group(1)
            continue

        # H1-H5 heading matrix: ACTION: REWRITE lines
        # Format: - H{n} #{i} | ACTION: REWRITE  or  - H{n} #{i}| ACTION: REWRITE
        heading_rewrite = re.match(r'^\s*-\s+H([1-5])\s+#\d+\s*\|\s*ACTION:\s*REWRITE', stripped)
        if heading_rewrite and current_page_url:
            level = heading_rewrite.group(1)
            # Look ahead for CURRENT and REPLACE WITH
            current_text = None
            replace_text = None
            for j in range(i+1, min(i+6, len(lines))):
                l = lines[j].strip()
                cm = re.match(r'^\s*-\s+CURRENT:\s*"(.+)"', l)
                if cm:
                    current_text = cm.group(1)
                rm = re.match(r'^\s*-\s+REPLACE WITH:\s*"(.+)"', l)
                if rm:
                    replace_text = rm.group(1)
            if current_text and replace_text and replace_text != 'KEEP AS-IS':
                changes.append({
                    'url': current_page_url,
                    'path': current_page_path or '/',
                    'level': f'H{level}',
                    'current': current_text,
                    'replace': replace_text,
                    'line': i + 1,
                })

        # Section 4/5/6 style: > **FIND:** "..." / > **REPLACE WITH:** "..."
        # These are title/meta/H1 changes
        section_match = re.match(r'^###\s+Section\s+([456]):', stripped)
        if section_match:
            section_num = section_match.group(1)
            level_map = {'4': 'title', '5': 'meta', '6': 'H1'}
            level = level_map.get(section_num, '')
            if level in ('H1',) and current_page_url:
                find_text = None
                replace_text = None
                for j in range(i+1, min(i+12, len(lines))):
                    l = lines[j].strip()
                    if l.startswith('###'):
                        break
                    fm = re.search(r'\*\*FIND:\*\*\s*"(.+?)"', l)
                    if fm:
                        find_text = fm.group(1)
                    rm = re.search(r'\*\*REPLACE WITH:\*\*\s*"(.+?)"', l)
                    if rm:
                        replace_text = rm.group(1)
                    # Also catch non-bold format
                    fm2 = re.match(r'^-\s+CURRENT:\s*(.+?)\s*\(\d+\s*chars?\)', l)
                    if fm2:
                        find_text = fm2.group(1)
                    rm2 = re.match(r'^-\s+AFTER:\s*(.+?)\s*\(\d+\s*chars?\)', l)
                    if rm2:
                        replace_text = rm2.group(1)
                if find_text and replace_text:
                    changes.append({
                        'url': current_page_url,
                        'path': current_page_path or '/',
                        'level': level,
                        'current': find_text,
                        'replace': replace_text,
                        'line': i + 1,
                    })

    return changes


def main():
    ap = argparse.ArgumentParser(description='Check heading rewrites preserve intentional keyword terms')
    ap.add_argument('--file', required=True)
    ap.add_argument('--audit-id', type=int, required=True)
    ap.add_argument('--domain', default='')
    ap.add_argument('--db', default='data/rankings.db')
    ap.add_argument('--min-impressions', type=int, default=1,
                    help='Minimum GSC impressions for a term to be considered intentional')
    args = ap.parse_args()

    conn = sqlite3.connect(args.db)
    cur = conn.cursor()

    changes = parse_heading_changes_from_doc(args.file)
    gsc_issues = []   # GSC-backed drops (FAIL)
    warn_issues = []  # Any significant term drops (WARN)

    for change in changes:
        current_terms = extract_significant_terms(change['current'])
        replace_terms = extract_significant_terms(change['replace'])
        dropped_terms = current_terms - replace_terms

        if not dropped_terms:
            continue

        # Skip very short terms that are likely noise
        dropped_terms = {t for t in dropped_terms if len(t) >= 4}
        if not dropped_terms:
            continue

        gsc_terms = load_gsc_terms_for_page(cur, args.audit_id, change['url'])

        for term in dropped_terms:
            impressions = gsc_terms.get(term, 0)
            entry = {
                'url': change['url'],
                'path': change['path'],
                'level': change['level'],
                'line': change['line'],
                'dropped_term': term,
                'impressions': impressions,
                'current': change['current'][:120],
                'replace': change['replace'][:120],
            }
            if impressions >= args.min_impressions:
                gsc_issues.append(entry)
            else:
                # Still warn — term may be intentional even without GSC data
                warn_issues.append(entry)

    conn.close()

    print(f'[HEADING-KEYWORD-PRESERVATION] Audit {args.audit_id} | Domain: {args.domain}')
    print(f'  File: {args.file}')
    print(f'  Heading changes checked: {len(changes)}')

    if warn_issues:
        print(f'  WARN: {len(warn_issues)} heading rewrite(s) drop significant terms (no GSC data found)')
        for issue in warn_issues[:10]:
            print(f'  - {issue["path"]} {issue["level"]} (line {issue["line"]}): '
                  f'dropped "{issue["dropped_term"]}" (no GSC impressions found)')
            print(f'    CURRENT: "{issue["current"]}"')
            print(f'    REPLACE: "{issue["replace"]}"')
        if len(warn_issues) > 10:
            print(f'  ... and {len(warn_issues) - 10} more warnings')
        print()

    if gsc_issues:
        print(f'  FAIL: {len(gsc_issues)} heading rewrite(s) drop terms with GSC search demand')
        for issue in gsc_issues[:20]:
            print(f'  - {issue["path"]} {issue["level"]} (line {issue["line"]}): '
                  f'dropped "{issue["dropped_term"]}" ({issue["impressions"]} impressions)')
            print(f'    CURRENT: "{issue["current"]}"')
            print(f'    REPLACE: "{issue["replace"]}"')
        if len(gsc_issues) > 20:
            print(f'  ... and {len(gsc_issues) - 20} more')
        print()
        print('  FIX: Heading rewrites must preserve terms that have GSC search demand.')
        print('       Either keep the term in the new heading or provide explicit justification.')
        sys.exit(1)

    print('  PASS: No heading rewrites drop terms with GSC search demand.')


if __name__ == '__main__':
    main()
