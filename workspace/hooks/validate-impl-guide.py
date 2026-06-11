# HOOK MAINTENANCE RULE: When adding/modifying audit tools,
# check if this hook's checks need updating.
# Last reviewed: 2026-03-23

"""
Implementation Guide Validation Hook
======================================
Validates implementation guides before delivery.
Wraps tools/validate_implementation_guide.py for hook-style invocation.

LESSON: [REDACTED_NAME] OC went through 8 versions because guides shipped with:
- Manual FIND text that didn't match live pages
- Instruction-style links instead of paste-ready HTML
- Placeholder text
- Tasks organized by type instead of by page
- Missing DB IDs

Usage:
    python hooks/validate-impl-guide.py --guide-file path/to/guide.md [--crawl-dir clients/<client>-crawl-<date>]

Trigger: Run before delivering ANY implementation guide.
Returns exit 0 if all checks pass, exit 1 with errors listed.
"""

import sys

sys.stdout.reconfigure(encoding='utf-8')
import re
import json
import argparse
from pathlib import Path


def validate(guide_path, crawl_dir=None):
    with open(guide_path, encoding='utf-8') as f:
        content = f.read()

    errors = []
    warnings = []

    # 1. Must be organized by PAGE not by task type
    if re.search(r'## (All |Bulk )(H2|Meta|Schema|Internal Link)', content, re.IGNORECASE):
        errors.append("STRUCTURE: Guide organized by task type, not by page. Must be page-by-page.")

    # 2. Every task needs a DB ID
    task_lines = [l for l in content.split('\n') if l.strip().startswith(('**', '☐', '- ['))]
    tasks_without_id = [l.strip()[:80] for l in task_lines if not re.search(r'#\d{3,}', l)]
    if len(tasks_without_id) > 3:  # Allow a few header lines
        warnings.append(f"DB IDS: ~{len(tasks_without_id)} lines may be missing DB IDs")

    # 3. No placeholder text
    placeholders = re.findall(r'\[(?:FILL IN|VARIABLE|TBD|TODO|PLACEHOLDER|Opus rewrite|rewrite needed)\]', content, re.IGNORECASE)
    if placeholders:
        errors.append(f"PLACEHOLDERS: Found {len(placeholders)} placeholder texts")

    # 4. No instruction-style links
    instruction_links = re.findall(r'Link with anchor|Add link:|Add a link to|\[Link:', content, re.IGNORECASE)
    if instruction_links:
        errors.append(f"LINK FORMAT: {len(instruction_links)} instruction-style links found (need paste-ready HTML)")

    # 5. FIND blocks should have substantial text
    find_blocks = re.findall(r'(?:FIND THIS TEXT|DELETE THIS|FIND THIS)[:\s]*\n>\s*"?([^"\n]*)"?', content)
    empty_finds = [f for f in find_blocks if len(f.strip()) < 10]
    if empty_finds:
        errors.append(f"FIND TEXT: {len(empty_finds)} FIND blocks too short/empty")

    # 6. REPLACE blocks should contain HTML (paste-ready)
    replace_blocks = re.findall(r'REPLACE WITH[:\s]*\n(.*?)(?=\n(?:FIND|##|\*\*|$))', content, re.DOTALL)
    non_html_replaces = [r for r in replace_blocks if '<' not in r and len(r.strip()) > 50]
    if non_html_replaces:
        warnings.append(f"REPLACE FORMAT: {len(non_html_replaces)} REPLACE blocks may not be paste-ready HTML")

    # 7. Has a skills attribution section
    if not re.search(r'skills?\s+used|skills?\s+inventory|skills?\s+attribution', content, re.IGNORECASE):
        warnings.append("ATTRIBUTION: No skills attribution section found")

    # 8. Cross-reference FIND text against crawl (if crawl provided)
    if crawl_dir:
        crawl_path = Path(crawl_dir)
        crawl_text = ""
        for f in crawl_path.glob("*.json"):
            if f.name.startswith("_"):
                continue
            try:
                with open(f, "r", encoding="utf-8") as fh:
                    data = json.load(fh)
                    pages = data if isinstance(data, list) else data.get("pages", [])
                    for p in pages:
                        for field in ['body_text', 'text', 'content', 'stripped_text']:
                            val = p.get(field, '')
                            if val:
                                crawl_text += val + "\n"
                                break
            except:
                continue

        if crawl_text:
            verified = 0
            failed = 0
            for find in find_blocks:
                find_clean = find.strip().strip('"')
                if len(find_clean) < 15:
                    continue
                if find_clean.lower() in crawl_text.lower():
                    verified += 1
                else:
                    failed += 1

            if failed > 0:
                errors.append(f"FIND VERIFICATION: {failed} FIND texts NOT found in crawl data ({verified} verified)")
            elif verified > 0:
                print(f"   FIND text verification: {verified}/{verified} matched crawl data")

    # Print results
    print(f"Implementation Guide Validation")
    print(f"   File: {guide_path}")
    print(f"   Length: {len(content):,} chars")
    print(f"{'='*60}")

    if errors:
        for e in errors:
            print(f"   ERROR: {e}")
    if warnings:
        for w in warnings:
            print(f"   WARN: {w}")

    if not errors and not warnings:
        print(f"   ALL CHECKS PASSED")

    print(f"\n{'='*60}")
    print(f"   Errors: {len(errors)} | Warnings: {len(warnings)}")

    if errors:
        print(f"\n   GUIDE IS NOT READY FOR DELIVERY - fix errors first")
        return 1
    elif warnings:
        print(f"\n   GUIDE HAS WARNINGS - review before delivery")
        return 0
    else:
        print(f"\n   GUIDE READY FOR DELIVERY")
        return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Implementation guide validation hook")
    parser.add_argument("--guide-file", required=True, help="Path to implementation guide")
    parser.add_argument("--crawl-dir", help="Path to crawl data for FIND text verification (optional)")
    args = parser.parse_args()

    exit_code = validate(args.guide_file, args.crawl_dir)
    sys.exit(exit_code)
