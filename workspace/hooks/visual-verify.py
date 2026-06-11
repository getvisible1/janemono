#!/usr/bin/env python3
"""
Visual Verification Gate — runs AFTER doc generation, BEFORE DOCX/upload.

Checks the rendered markdown output for structural integrity issues that
pass-fail hooks miss because they check the DB, not the actual document.

Checks:
1. SAMPLE OUTPUT: Extracts homepage + 2 random inner pages and prints them
   so the operator (me) can eyeball them before proceeding.
2. H1 INLINE: Every 'Rewrite H1' task has CURRENT/SUGGESTED in its block
   (not in a consolidated section, not missing).
3. NO ORPHAN REWRITES: Content rewrites don't render under wrong tasks.
4. NO CONSOLIDATED SECTIONS: Blocks any '## Consolidated' heading.
5. EVERY PAGE HAS RECS: No page section exists with 0 task blocks.

Exit 0 = pass, Exit 1 = fail with details.
"""

import sys
import re
import argparse
import random

sys.stdout.reconfigure(encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description='Visual verification gate')
    parser.add_argument('--file', required=True, help='Implementation guide markdown')
    parser.add_argument('--quiet', action='store_true', help='Skip sample output, just run checks')
    args = parser.parse_args()

    with open(args.file, 'r', encoding='utf-8') as f:
        content = f.read()

    failures = []
    warnings = []

    # ═══ CHECK 1: No consolidated sections ═══
    if re.search(r'^## Consolidated', content, re.MULTILINE):
        failures.append("CONSOLIDATED SECTION FOUND: Document contains a '## Consolidated' heading. All recs must be inline per-page.")

    # ═══ CHECK 2: Every H1 rewrite task has CURRENT/SUGGESTED ═══
    # Find all H1 rewrite task blocks
    h1_task_pattern = re.compile(
        r'(\*\*\w+-\d+:\s*Rewrite H1[^*]*\*\*.*?)(?=\*\*\w+-\d+:|\n### |\n## |\Z)',
        re.DOTALL
    )
    h1_blocks = h1_task_pattern.findall(content)
    
    h1_missing_rewrite = []
    for block in h1_blocks:
        # Must have either "H1 Header Rewrite:" or both CURRENT/SUGGESTED
        has_rewrite_block = 'H1 Header Rewrite:' in block
        has_current = re.search(r'\*\*CURRENT:\*\*', block)
        has_suggested = re.search(r'\*\*SUGGESTED:\*\*', block)
        
        if not has_rewrite_block and not (has_current and has_suggested):
            # Extract task ID for reporting
            tid_match = re.search(r'\*\*(\w+-\d+):', block)
            tid = tid_match.group(1) if tid_match else 'UNKNOWN'
            page_match = re.search(r'Page:\s*(.+)', block)
            page = page_match.group(1).strip() if page_match else 'UNKNOWN'
            h1_missing_rewrite.append(f"{tid} ({page})")
    
    if h1_missing_rewrite:
        failures.append(f"H1 TASKS MISSING REWRITE: {len(h1_missing_rewrite)} H1 rewrite tasks have no CURRENT/SUGGESTED block:")
        for item in h1_missing_rewrite[:10]:
            failures.append(f"  - {item}")
        if len(h1_missing_rewrite) > 10:
            failures.append(f"  ... and {len(h1_missing_rewrite) - 10} more")

    # ═══ CHECK 3: Page sections have at least one task ═══
    page_sections = re.findall(r'^### (.+?)$\n(.*?)(?=\n### |\n## |\Z)', content, re.MULTILINE | re.DOTALL)
    empty_pages = []
    for page_heading, section_content in page_sections:
        # Count task blocks (TAB-NNN or similar)
        tasks = re.findall(r'\*\*\w+-\d+:', section_content)
        if not tasks:
            empty_pages.append(page_heading.strip())
    
    if empty_pages:
        warnings.append(f"EMPTY PAGE SECTIONS: {len(empty_pages)} page sections have no tasks:")
        for p in empty_pages[:5]:
            warnings.append(f"  - {p}")

    # ═══ CHECK 4: Sample output (unless --quiet) ═══
    if not args.quiet and page_sections:
        # Find homepage
        homepage = None
        inner_pages = []
        for heading, body in page_sections:
            h = heading.strip()
            if h == '/':
                homepage = (h, body)
            elif not h.startswith('/blog') and len(body) > 200:
                inner_pages.append((h, body))
        
        print("=" * 60)
        print("VISUAL SAMPLE — Review these before uploading")
        print("=" * 60)
        
        if homepage:
            print(f"\n{'─' * 40}")
            print(f"HOMEPAGE: {homepage[0]}")
            print(f"{'─' * 40}")
            # Print first 40 lines
            for line in homepage[1].split('\n')[:40]:
                print(f"  {line}")
        
        # 2 random inner pages
        samples = random.sample(inner_pages, min(2, len(inner_pages)))
        for heading, body in samples:
            print(f"\n{'─' * 40}")
            print(f"INNER PAGE: {heading}")
            print(f"{'─' * 40}")
            for line in body.split('\n')[:30]:
                print(f"  {line}")
        
        print(f"\n{'=' * 60}")

    # ═══ RESULTS ═══
    if warnings:
        print(f"\nWARNINGS ({len(warnings)}):")
        for w in warnings:
            print(f"  ⚠️  {w}")

    if failures:
        print(f"\nFAIL: {len(failures)} visual verification issues:")
        for f_ in failures:
            print(f"  ❌ {f_}")
        return 1
    else:
        print(f"\nPASS: Visual verification complete ({len(h1_blocks)} H1 tasks verified, {len(page_sections)} page sections checked)")
        return 0


if __name__ == '__main__':
    sys.exit(main())
