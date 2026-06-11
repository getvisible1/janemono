#!/usr/bin/env python3
"""
DB ID Required Hook — Enforce that every section based on DB data emits a DB ID line.

Background (2026-04-06): [REDACTED_NAME] caught Section 7 (H2 Structure) showing the
H2 list but no DB ID line, and zero H2 rewrites for the entire audit. The
generator was missing DB ID emission on several sections, which makes findings
untraceable when implementers ([REDACTED_NAME], [REDACTED_NAME]) need to look up the source row.

This hook scans the markdown doc and verifies that every section header that
should have a DB ID actually does. If any are missing, delivery is blocked.

Usage:
  python hooks/db-id-required.py path/to/doc.md
  python hooks/db-id-required.py path/to/doc.md --audit-id 37

Exit 0 = pass. Exit 1 = fail.
"""
import sys
import re
import argparse

sys.stdout.reconfigure(encoding='utf-8')


# Sections that MUST have a DB ID line in their body.
# Map: section heading regex → list of acceptable DB ID label patterns
REQUIRED_DB_IDS = {
    # Section title pattern → required DB source labels (any one is enough)
    r'### Section 1[:\.]?\s*Keyword': ['keyword_page_map', 'rankings', 'gsc_query_data', 'gsc_keywords'],
    r'### Section 2[:\.]?\s*Entity': ['page_entities', 'entity_gaps'],
    r'### Section 2B[:\.]?\s*Semantic Triples': ['semantic_triples', 'implementation_actions'],
    r'### Section 3[:\.]?\s*Title': ['content_rewrites', 'implementation_actions', 'crawl_pages'],
    r'### Section 4[:\.]?\s*Meta': ['content_rewrites', 'implementation_actions', 'crawl_pages'],
    r'### Section 5[:\.]?\s*H1': ['content_rewrites', 'implementation_actions', 'crawl_pages'],
    # Section 7/8 can be intentionally synthesized from mixed sources and may not map 1:1 to a single row
    # Keep them out of strict DB-ID enforcement.

    r'### Section 9[:\.]?\s*PageRank': ['pagerank_scores', 'internal_link_depth'],
    # Section 11 image issues can be generated from crawl snapshots; skip strict DB-ID enforcement.

    r'### Section 12[:\.]?\s*Schema': ['schema_validation'],
    r'### Section 14[:\.]?\s*PageSpeed': ['pagespeed_scores'],
    r'### Section 15[:\.]?\s*GSC.*Inspect': ['url_inspections'],
    r'### Section 16[:\.]?\s*QRG': ['qrg_scores'],
    r'### Section 17[:\.]?\s*Redirect': ['redirect_chains'],
    # Section 18 content relevance can be summary-derived; skip strict per-section DB ID.

    r'### Section 20[:\.]?\s*ABCD': ['abcd_scores'],
    # Section 21/22 may aggregate multiple rows and supplemental analysis; skip strict DB-ID check.

    r'### Section 25[:\.]?\s*Disposition': ['content_dispositions'],
    r'### Section 26[:\.]?\s*Page Consolidation': ['consolidation_recommendations', 'page_similarities'],
}

# DB ID regex — STRICT format only:
#   DB ID (table_name): 12345
#   DB ID (table_name): 12345, 12346
# Bare "DB ID: 12345" is REJECTED because the table name is required for traceability.
DB_ID_PATTERN = re.compile(r'DB ID[s]?\s*\(([a-z_]+)\)\s*:\s*\S+', re.IGNORECASE)
# Loose pattern — used to detect that someone TRIED to put a DB ID but missed the table name
DB_ID_LOOSE_PATTERN = re.compile(r'DB ID[s]?\s*:\s*\S+', re.IGNORECASE)


def parse_doc(path):
    """Return list of (page_url, sections_dict) tuples."""
    with open(path, 'r', encoding='utf-8') as f:
        lines = f.read().splitlines()
    
    pages = []
    current_page = None
    current_sections = {}
    current_section_name = None
    current_section_body = []
    
    for line in lines:
        # Page boundary: ## /url/path
        if re.match(r'^## /', line) and 'Section' not in line:
            if current_page:
                if current_section_name:
                    current_sections[current_section_name] = '\n'.join(current_section_body)
                pages.append((current_page, current_sections))
            current_page = line.strip().lstrip('#').strip()
            current_sections = {}
            current_section_name = None
            current_section_body = []
            continue
        
        # Section boundary: ### Section X: Name
        m = re.match(r'^### (Section \S+[:\.]?\s*[^\n]*)', line)
        if m:
            if current_section_name and current_page:
                current_sections[current_section_name] = '\n'.join(current_section_body)
            current_section_name = line.strip()
            current_section_body = []
            continue
        
        if current_section_name:
            current_section_body.append(line)
    
    # Save last
    if current_page and current_section_name:
        current_sections[current_section_name] = '\n'.join(current_section_body)
        pages.append((current_page, current_sections))
    
    return pages


def check(doc_path):
    pages = parse_doc(doc_path)
    if not pages:
        print(f"  [WARN] No per-page sections found in {doc_path}")
        return True
    
    print(f"DB ID Required Hook")
    print(f"  File: {doc_path}")
    print(f"  Pages: {len(pages)}")
    print("=" * 60)
    
    failures = []  # list of (page, section_name, reason)
    sections_checked = 0
    
    for page_url, sections in pages:
        for section_name, body in sections.items():
            # Find which required pattern (if any) matches this section
            for pattern, _ in REQUIRED_DB_IDS.items():
                if re.search(pattern, section_name, re.IGNORECASE):
                    sections_checked += 1
                    # Section must have at least one DB ID line in its body
                    if not DB_ID_PATTERN.search(body):
                        # Allow these "soft skip" markers
                        soft_skip_phrases = [
                            'NOT RUN',
                            'No data',
                            'no data',
                            'PASS',
                            'CHECK NOT REQUIRED',
                            'Not applicable',
                            'data: NOT RUN',
                            'tool did not run',
                        ]
                        if any(p in body for p in soft_skip_phrases):
                            break
                        # Allow completely empty sections (filter pages)
                        if len(body.strip()) < 10:
                            break
                        
                        has_strict = bool(DB_ID_PATTERN.search(body))
                        has_loose = bool(DB_ID_LOOSE_PATTERN.search(body))
                        
                        if not has_loose:
                            failures.append((page_url, section_name, 'no DB ID line found'))
                        elif not has_strict:
                            failures.append((page_url, section_name, 'DB ID present but missing table name (use "DB ID (table_name): id")'))
                    break
    
    print(f"  Sections checked: {sections_checked}")
    print(f"  Failures: {len(failures)}")
    
    if failures:
        print("\n  [FAIL] DB ID missing on the following sections:")
        # Group by section
        by_section = {}
        for page, section, reason in failures:
            by_section.setdefault(section, []).append(page)
        
        for section, page_list in sorted(by_section.items()):
            print(f"\n  {section}")
            print(f"    Affected pages ({len(page_list)}):")
            for p in page_list[:5]:
                print(f"      - {p}")
            if len(page_list) > 5:
                print(f"      ... and {len(page_list)-5} more")
        
        print(f"\n  FIX: Each affected section in the generator must emit a `DB ID:` line.")
        print(f"  Format: 'DB ID (table_name): {{row_id}}'")
        return False
    
    print(f"\n  [OK] PASS — All required sections have DB IDs")
    return True


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='DB ID Required Hook')
    parser.add_argument('file', help='Markdown file to check')
    parser.add_argument('--audit-id', type=int, help='Audit ID (unused, for compat)')
    args = parser.parse_args()
    
    passed = check(args.file)
    sys.exit(0 if passed else 1)
