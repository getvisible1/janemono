#!/usr/bin/env python3
"""
Hook: sitewide-task-check.py
Blocks delivery if site-wide tasks are incorrectly assigned to individual pages.

Site-wide tasks are identified by patterns like:
- "across N pages" / "on N pages" / "found on N pages"
- "site-wide" / "sitewide" / "all pages"
- Redirect cleanup referencing many pages
- Bulk find-and-replace patterns

These MUST appear under a "Site-wide" section, NOT under "Page: /something"
"""

import sys
import re
import json

def check_sitewide_tasks(doc_path):
    """Check that site-wide tasks aren't assigned to individual pages."""
    
    with open(doc_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # Patterns that indicate a site-wide task
    sitewide_patterns = [
        r'across\s+\d+\s+pages',
        r'on\s+\d{2,}\s+pages',          # "on 187 pages" (10+ pages = site-wide)
        r'found\s+on\s+\d+\s+pages',
        r'affects?\s+\d{2,}\s+pages',
        r'update\s+\d{2,}\s+(?:internal\s+)?links',
        r'(?:find|search)\s+and\s+replace',
        r'all\s+pages?\s+(?:link|reference|point)',
        r'sitewide|site-wide',
        r'global\s+(?:header|footer|nav|schema|change)',
        r'every\s+page',
    ]
    
    compiled_patterns = [re.compile(p, re.IGNORECASE) for p in sitewide_patterns]
    
    # Split into page sections
    # Look for "Page: " or "## Page:" or "### Page:" headers
    page_section_pattern = re.compile(r'^#{1,4}\s*Page:\s*(.+)$', re.MULTILINE)
    
    violations = []
    
    for match in page_section_pattern.finditer(content):
        page_url = match.group(1).strip()
        section_start = match.start()
        
        # Find end of this section (next page header or end of doc)
        next_section = page_section_pattern.search(content, section_start + 1)
        section_end = next_section.start() if next_section else len(content)
        
        section_text = content[section_start:section_end]
        
        # Check if any site-wide patterns appear in this page section
        for pattern in compiled_patterns:
            found = pattern.search(section_text)
            if found:
                violations.append({
                    'page': page_url,
                    'pattern': found.group(),
                    'context': section_text[max(0, found.start()-50):found.end()+50].strip()
                })
    
    return violations


def check_sitewide_section_exists(doc_path):
    """Check if a Site-wide section exists when site-wide tasks are present."""
    
    with open(doc_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    has_sitewide_section = bool(re.search(r'^#{1,4}\s*Site-?[Ww]ide', content, re.MULTILINE))
    return has_sitewide_section


def main():
    if len(sys.argv) < 2:
        print("Usage: python sitewide-task-check.py <doc_path>")
        sys.exit(1)
    
    doc_path = sys.argv[1]
    
    violations = check_sitewide_tasks(doc_path)
    has_sitewide_section = check_sitewide_section_exists(doc_path)
    
    if violations:
        print("FAIL: Site-wide tasks found under individual page sections:")
        print()
        for v in violations:
            print(f"  Page: {v['page']}")
            print(f"  Matched: \"{v['pattern']}\"")
            print(f"  Context: ...{v['context']}...")
            print()
        print(f"Total violations: {len(violations)}")
        print()
        print("FIX: Move these to a 'Site-wide Tasks' section at the top of the document.")
        print("Site-wide tasks must NOT be assigned to individual pages.")
        sys.exit(1)
    
    if not has_sitewide_section:
        # Not necessarily a failure — doc might not have any site-wide tasks
        print("WARNING: No 'Site-wide' section found. If there are bulk tasks, they need their own section.")
    
    print("PASS: No site-wide tasks misplaced under individual pages.")
    sys.exit(0)


if __name__ == '__main__':
    main()
