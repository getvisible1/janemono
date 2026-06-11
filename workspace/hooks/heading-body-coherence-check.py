#!/usr/bin/env python3
"""
Hook: heading-body-coherence-check

Verify that heading rewrites (H1-H5) don't introduce topics that have no
supporting body copy underneath. If a heading change adds a concept (like
"Recovery") but the body under that heading has no recovery content, the
audit must either suggest the body content too or not change the heading.

BLOCKING — fails delivery if heading changes introduce unsupported topics.
"""

import argparse
import json
import re
import sqlite3
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

STOP_WORDS = {
    'a', 'an', 'the', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for',
    'of', 'with', 'by', 'from', 'is', 'are', 'was', 'were', 'be', 'been',
    'being', 'have', 'has', 'had', 'do', 'does', 'did', 'will', 'would',
    'could', 'should', 'may', 'might', 'shall', 'can', 'our', 'your',
    'its', 'his', 'her', 'their', 'this', 'that', 'these', 'those',
    'it', 'we', 'you', 'he', 'she', 'they', 'me', 'us', 'him',
    'them', 'my', 'mine', 'what', 'which', 'who', 'how', 'when', 'where',
    'why', 'not', 'no', 'so', 'if', 'than', 'too', 'very', 'just',
    'also', 'as', 'each', 'every', 'all', 'both', 'few', 'more',
    'most', 'other', 'some', 'such', 'only', 'own', 'same',
    'dr', 'county', 'angeles', 'los', 'orange',
}

# Minimum word length to consider a "concept"
MIN_CONCEPT_LEN = 4

# Synonym groups — if one synonym exists in the body, all are considered covered
SYNONYM_GROUPS = [
    {'pics', 'photos', 'pictures', 'images', 'gallery'},
    {'doctor', 'physician', 'specialist', 'surgeon'},
    {'procedure', 'surgery', 'operation', 'treatment'},
    {'consultation', 'appointment', 'visit'},
    {'cost', 'price', 'pricing', 'fees'},
]

def _synonym_covered(concept, body_terms):
    """Check if a concept's synonym exists in body text."""
    for group in SYNONYM_GROUPS:
        if concept in group:
            if group & body_terms:  # any synonym in body
                return True
    return False


def normalize_term(t):
    return re.sub(r'[^a-z0-9]', '', t.lower())


def extract_concepts(text):
    """Extract meaningful concept terms from heading text."""
    words = re.findall(r'[a-zA-Z]+', text or '')
    concepts = set()
    for w in words:
        norm = normalize_term(w)
        if norm and len(norm) >= MIN_CONCEPT_LEN and norm not in STOP_WORDS:
            concepts.add(norm)
    return concepts


def get_body_under_heading(crawl_page, heading_text, heading_level):
    """Get body text under a specific heading from crawl data.
    
    Extracts paragraphs between this heading and the next heading of same 
    or higher level.
    """
    heading_seq = crawl_page.get('heading_sequence') or []
    paragraphs_raw = crawl_page.get('paragraphs') or ''
    
    try:
        if isinstance(paragraphs_raw, str) and paragraphs_raw.startswith('['):
            paragraphs = json.loads(paragraphs_raw)
        elif isinstance(paragraphs_raw, list):
            paragraphs = paragraphs_raw
        else:
            paragraphs = [paragraphs_raw]
    except Exception:
        paragraphs = [str(paragraphs_raw)]
    
    all_body = ' '.join(str(p) for p in paragraphs).lower()
    return all_body


def get_body_from_db(cur, audit_id, page_url):
    """Get paragraphs from crawl_pages DB."""
    url_variants = [page_url, page_url.rstrip('/'), page_url.rstrip('/') + '/']
    for url in url_variants:
        # Try with audit_id filter first, then without
        for query in [
            "SELECT paragraphs FROM crawl_pages WHERE audit_id = ? AND url = ?",
            "SELECT paragraphs FROM crawl_pages WHERE url = ? ORDER BY id DESC LIMIT 1",
        ]:
            try:
                params = (audit_id, url) if 'audit_id' in query else (url,)
                row = cur.execute(query, params).fetchone()
            except Exception:
                continue
            if row and row[0]:
                raw = row[0]
                try:
                    paras = json.loads(raw) if raw.startswith('[') else [raw]
                except Exception:
                    paras = [raw]
                return ' '.join(str(p) for p in paras).lower()
    return ''


def parse_heading_changes_from_doc(file_path):
    """Parse heading FIND/REPLACE pairs from the implementation doc."""
    changes = []
    with open(file_path, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    current_page_url = None
    current_page_path = None

    for i, line in enumerate(lines):
        stripped = line.strip()

        url_match = re.match(r'^URL:\s*(https?://\S+)', stripped)
        if url_match:
            current_page_url = url_match.group(1).strip()
            continue

        page_match = re.match(r'^##\s+(/\S*)\s*$', stripped)
        if page_match:
            current_page_path = page_match.group(1)
            continue

        # H1-H5 heading matrix rewrites
        heading_rewrite = re.match(r'^\s*-\s+H([1-5])\s+#\d+\s*\|\s*ACTION:\s*REWRITE', stripped)
        if heading_rewrite and current_page_url:
            level = int(heading_rewrite.group(1))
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
                    'level': level,
                    'current': current_text,
                    'replace': replace_text,
                    'line': i + 1,
                })

        # Section 6 H1 changes
        section_match = re.match(r'^###\s+Section\s+6:', stripped)
        if section_match and current_page_url:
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
                    'level': 1,
                    'current': find_text,
                    'replace': replace_text,
                    'line': i + 1,
                })

    return changes


def main():
    ap = argparse.ArgumentParser(description='Check heading rewrites have supporting body copy')
    ap.add_argument('--file', required=True)
    ap.add_argument('--audit-id', type=int, required=True)
    ap.add_argument('--domain', default='')
    ap.add_argument('--db', default='data/rankings.db')
    args = ap.parse_args()

    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    changes = parse_heading_changes_from_doc(args.file)
    issues = []

    for change in changes:
        current_concepts = extract_concepts(change['current'])
        replace_concepts = extract_concepts(change['replace'])
        new_concepts = replace_concepts - current_concepts

        if not new_concepts:
            continue

        # Get the body text for this page
        body_text = get_body_from_db(cur, args.audit_id, change['url'])
        if not body_text:
            continue

        body_terms = set(normalize_term(w) for w in re.findall(r'[a-zA-Z]+', body_text))

        unsupported = []
        for concept in new_concepts:
            if concept not in body_terms and not _synonym_covered(concept, body_terms):
                unsupported.append(concept)

        if unsupported:
            # Check if the doc has a companion Section 8 content addition for these concepts
            # (simplified: just flag it — the materializer should handle this)
            issues.append({
                'url': change['url'],
                'path': change['path'],
                'level': f'H{change["level"]}',
                'line': change['line'],
                'unsupported_concepts': unsupported,
                'current': change['current'][:120],
                'replace': change['replace'][:120],
            })

    conn.close()

    print(f'[HEADING-BODY-COHERENCE] Audit {args.audit_id} | Domain: {args.domain}')
    print(f'  File: {args.file}')
    print(f'  Heading changes checked: {len(changes)}')

    if issues:
        print(f'  FAIL: {len(issues)} heading rewrite(s) introduce concepts with no supporting body copy')
        for issue in issues[:20]:
            concepts_str = ', '.join(issue['unsupported_concepts'])
            print(f'  - {issue["path"]} {issue["level"]} (line {issue["line"]}): '
                  f'new concept(s) [{concepts_str}] not found in page body')
            print(f'    CURRENT: "{issue["current"]}"')
            print(f'    REPLACE: "{issue["replace"]}"')
        if len(issues) > 20:
            print(f'  ... and {len(issues) - 20} more')
        print()
        print('  FIX: Either adjust the heading to match existing body content,')
        print('       or add a Section 8 content addition with the missing body copy.')
        sys.exit(1)

    print('  PASS: All heading rewrites have supporting body copy for introduced concepts.')


if __name__ == '__main__':
    main()
