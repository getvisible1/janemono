#!/usr/bin/env python3
"""Hook: llm-readability-check.py

Per-page LLM readability gate inspired by limeygent/llm-audit concepts:
1. Section self-containment — flag H2 sections with unresolved pronouns/missing
   entity re-anchoring that break when retrieved as standalone chunks.
2. Grounding coverage estimation — flag pages too long for their intent complexity.
3. Anchorable statement detection — flag pages lacking self-contained quotable sentences.
4. DRY check — flag repeated claims across sections within the same page.

Usage:
  python hooks/llm-readability-check.py --audit-id 48 --file output.md [--db data/rankings.db]
"""

import argparse
import json
import re
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# Pronouns/phrases that signal a chunk can't stand alone
UNRESOLVED_PRONOUNS = re.compile(
    r'\b(?:it|this|that|these|those|they|them|their|its|he|she|we|our|us)\b',
    re.I,
)
# Phrases that explicitly reference other sections
CROSS_REFERENCES = re.compile(
    r'(?:as (?:mentioned|discussed|noted|described|explained|shown|outlined) (?:above|below|earlier|previously|in the .+? section))',
    re.I,
)
# Generic entity placeholders that show missing re-anchoring
GENERIC_ENTITY_REFS = re.compile(
    r'\b(?:our (?:team|staff|clinic|office|practice|firm|company|experts?|specialists?|professionals?)|the (?:team|staff|clinic|office|practice|firm|company))\b',
    re.I,
)

# Grounding coverage estimates (chars → approximate % grounded)
GROUNDING_COVERAGE = [
    (5000, 66),
    (10000, 42),
    (20000, 25),
    (50000, 12),
    (999999999, 8),
]

# Minimum anchorable statements per page
MIN_ANCHORABLE_PER_PAGE = 2

# DRY: minimum claim length to consider for repetition
DRY_MIN_CLAIM_LENGTH = 40
# DRY: minimum occurrences to flag
DRY_MIN_OCCURRENCES = 3


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def estimate_grounding_coverage(char_count: int) -> int:
    for threshold, pct in GROUNDING_COVERAGE:
        if char_count <= threshold:
            return pct
    return 8


def extract_h2_sections(page_text: str) -> list[dict]:
    """Split page text into H2 sections."""
    sections = []
    parts = re.split(r'^###\s+Section\s+\d+:', page_text, flags=re.M)
    for i, part in enumerate(parts):
        if i == 0:
            continue
        header_match = re.match(r'\s*(.+?)(?:\n|$)', part)
        header = header_match.group(1).strip() if header_match else f'Section {i}'
        body = part[header_match.end():] if header_match else part
        body_clean = re.sub(r'^[>\s\-]+', '', body, flags=re.M).strip()
        if len(body_clean) > 50:
            sections.append({'header': header, 'body': body_clean, 'index': i})
    return sections


def check_self_containment(section: dict, brand: str = '') -> list[str]:
    """Check if a section chunk works in isolation."""
    issues = []
    body = section['body']
    header = section['header']

    # Skip meta/technical sections
    skip_headers = {'Content Disposition', 'Data Coverage', 'PageRank', 'Internal Links',
                    'GEO Score', 'Thin Content', 'LLM Readability', 'Schema',
                    'Redirect', 'Technical SEO', 'Sitemap', 'Robots'}
    if any(skip in header for skip in skip_headers):
        return issues

    # Check for cross-references to other sections
    cross_refs = CROSS_REFERENCES.findall(body)
    if cross_refs:
        issues.append(f'Cross-reference: "{cross_refs[0]}" — this section depends on context from another section')

    # Check for generic entity refs without naming the brand/practice
    if brand:
        # Count sentences with generic refs but no brand mention
        sentences = re.split(r'[.!?]+', body)
        generic_only_sentences = 0
        for sent in sentences:
            sent_clean = sent.strip()
            if len(sent_clean) < 20:
                continue
            has_generic = bool(GENERIC_ENTITY_REFS.search(sent_clean))
            has_brand = brand.lower() in sent_clean.lower()
            if has_generic and not has_brand:
                generic_only_sentences += 1
        if generic_only_sentences >= 2:
            issues.append(f'{generic_only_sentences} sentences use "our team/clinic/practice" without naming {brand}')

    return issues


def count_anchorable_statements(page_text: str, brand: str = '') -> int:
    """Count self-contained, directly quotable sentences."""
    count = 0
    sentences = re.split(r'(?<=[.!?])\s+', page_text)
    for sent in sentences:
        sent_clean = sent.strip().strip('> -"*')
        if len(sent_clean) < 30 or len(sent_clean) > 300:
            continue
        # Must contain a named entity (brand, person name, or specific noun)
        has_entity = bool(re.search(r'[A-Z][a-z]+(?:\s+[A-Z][a-z]+)+', sent_clean))
        if brand:
            has_entity = has_entity or brand.lower() in sent_clean.lower()
        # Must not start with a pronoun
        starts_with_pronoun = bool(re.match(r'^(?:It|This|That|These|Those|They|We|Our|He|She)\b', sent_clean))
        # Must contain a concrete claim (number, specific noun, or named thing)
        has_concrete = bool(re.search(r'\d+|(?:years?|percent|%|patients?|procedures?|cases?|clients?|locations?)', sent_clean, re.I))
        if has_entity and not starts_with_pronoun and has_concrete:
            count += 1
    return count


def check_dry_violations(page_text: str) -> list[dict]:
    """Find repeated claims across different sections of the same page."""
    sections = re.split(r'^###\s+', page_text, flags=re.M)
    if len(sections) < 3:
        return []

    # Extract meaningful phrases (3+ word sequences)
    phrase_locations: dict[str, list[int]] = defaultdict(list)
    for i, section in enumerate(sections):
        # Normalize and extract phrases
        clean = re.sub(r'[*>"\-]', '', section)
        clean = re.sub(r'\s+', ' ', clean).strip()
        # Look for repeated substantial phrases
        words = clean.split()
        for length in range(6, 15):
            for start in range(len(words) - length):
                phrase = ' '.join(words[start:start + length]).lower()
                if len(phrase) >= DRY_MIN_CLAIM_LENGTH:
                    phrase_locations[phrase].append(i)

    violations = []
    seen_phrases = set()
    for phrase, locations in sorted(phrase_locations.items(), key=lambda x: -len(x[1])):
        unique_sections = len(set(locations))
        if unique_sections >= DRY_MIN_OCCURRENCES:
            # Deduplicate overlapping phrases
            is_substring = False
            for seen in seen_phrases:
                if phrase in seen or seen in phrase:
                    is_substring = True
                    break
            if not is_substring:
                seen_phrases.add(phrase)
                violations.append({
                    'phrase': phrase[:120],
                    'sections': unique_sections,
                })
    return violations[:5]


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def parse_args():
    p = argparse.ArgumentParser(description='LLM readability check for audit docs')
    p.add_argument('--audit-id', type=int, required=True)
    p.add_argument('--file', required=True)
    p.add_argument('--db', default='data/rankings.db')
    return p.parse_args()


def page_sections_from_doc(doc_text: str):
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


def main():
    args = parse_args()
    doc_path = Path(args.file)
    if not doc_path.exists():
        print(f'ERROR: file not found: {args.file}')
        return 1

    doc_text = doc_path.read_text(encoding='utf-8', errors='replace')

    # Get brand from DB
    brand = ''
    try:
        conn = sqlite3.connect(args.db)
        row = conn.execute(
            'SELECT client_name FROM audits WHERE id = ?', (args.audit_id,)
        ).fetchone()
        if row:
            brand = row[0] or ''
    except Exception:
        pass

    pages = page_sections_from_doc(doc_text)
    findings: list[dict] = []
    warnings: list[str] = []

    for path, url, chunk in pages:
        page_findings: list[str] = []
        page_chars = len(chunk)

        # 1. Grounding coverage estimate
        coverage = estimate_grounding_coverage(page_chars)
        if coverage <= 25 and page_chars > 15000:
            page_findings.append(
                f'Grounding coverage: ~{coverage}% estimated ({page_chars:,} chars). '
                f'Consider tightening content to improve LLM retrieval density.'
            )

        # 2. Self-containment check per H2 section
        h2_sections = extract_h2_sections(chunk)
        containment_issues = []
        for sec in h2_sections:
            issues = check_self_containment(sec, brand)
            for issue in issues:
                containment_issues.append(f'Section "{sec["header"]}": {issue}')
        if containment_issues:
            page_findings.extend(containment_issues[:4])

        # 3. Anchorable statement count
        # Use only the content sections (skip sitewide/header)
        content_start = chunk.find('### Section 4:')
        content_text = chunk[content_start:] if content_start > 0 else chunk
        anchorable = count_anchorable_statements(content_text, brand)
        if anchorable < MIN_ANCHORABLE_PER_PAGE:
            page_findings.append(
                f'Anchorable statements: {anchorable} found (minimum {MIN_ANCHORABLE_PER_PAGE}). '
                f'Page lacks self-contained, directly quotable sentences with named entities and concrete claims.'
            )

        # 4. DRY check
        dry_violations = check_dry_violations(chunk)
        for v in dry_violations[:2]:
            page_findings.append(
                f'DRY violation: "{v["phrase"]}" repeated across {v["sections"]} sections. '
                f'Keep in opening + one relevant section; remove from the rest.'
            )

        if page_findings:
            findings.append({
                'path': path,
                'url': url,
                'issues': page_findings,
                'coverage_pct': coverage,
                'anchorable_count': anchorable,
            })

    # Output
    print(f'[LLM-READABILITY-CHECK] Audit {args.audit_id}')
    print(f'  Pages checked: {len(pages)}')
    print(f'  Pages with LLM readability issues: {len(findings)}')

    critical_count = 0
    for f in findings:
        for issue in f['issues']:
            if 'Anchorable statements: 0' in issue or 'Cross-reference' in issue:
                critical_count += 1

    if critical_count > 0:
        print(f'  Critical issues: {critical_count}')
        print()
        for f in findings:
            critical_issues = [i for i in f['issues']
                               if 'Anchorable statements: 0' in i or 'Cross-reference' in i]
            if critical_issues:
                print(f'  {f["path"]}:')
                for issue in critical_issues:
                    print(f'    - {issue}')
        print()
        print(f'FAIL: {critical_count} critical LLM readability issue(s) found')
        return 1

    if findings:
        print()
        for f in findings[:10]:
            print(f'  {f["path"]}: {len(f["issues"])} issue(s)')
            for issue in f['issues'][:3]:
                print(f'    - {issue}')

    print()
    print('PASS: No critical LLM readability issues (warnings may exist)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
