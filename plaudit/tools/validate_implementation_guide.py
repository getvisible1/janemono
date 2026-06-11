"""
MANDATORY VALIDATION SCRIPT
Run this BEFORE delivering ANY implementation guide.
If ANY check fails, the guide is NOT ready.
"""
import sys

sys.stdout.reconfigure(encoding='utf-8')
import json
import re
import os

def validate_guide(guide_path, crawl_dir=None):
    """Validate an implementation guide against all structural rules."""
    
    with open(guide_path, encoding='utf-8') as f:
        content = f.read()
    
    errors = []
    warnings = []
    
    # ===== STRUCTURE CHECKS =====
    
    # 1. Organized by PAGE (not by task type)
    # Check: page sections should appear before any "all H2s" or "all meta" sections
    if re.search(r'## (All |Bulk )(H2|Meta|Schema|Internal Link)', content, re.IGNORECASE):
        errors.append("STRUCTURE: Found bulk task-type sections. Guide must be organized by PAGE, not by task type.")
    
    # 2. Every task has a DB ID
    tasks_without_id = []
    task_lines = [line for line in content.split('\n') if line.strip().startswith('**☐') or line.strip().startswith('☐')]
    for line in task_lines:
        if not re.search(r'#\d{3,}', line):
            tasks_without_id.append(line.strip()[:80])
    if tasks_without_id:
        errors.append(f"DB IDS: {len(tasks_without_id)} tasks missing DB IDs: {tasks_without_id[0]}")
    
    # 3. Every FIND text is present (non-empty)
    find_blocks = re.findall(r'(?:FIND THIS TEXT|DELETE THIS|FIND THIS H2)[:\s]*\n>\s*"?([^"]*)"?', content)
    empty_finds = [f for f in find_blocks if len(f.strip()) < 10]
    if empty_finds:
        errors.append(f"FIND TEXT: {len(empty_finds)} FIND blocks are too short/empty")
    
    # 4. No placeholder text
    placeholders = re.findall(r'\[(?:FILL IN|VARIABLE|TBD|TODO|PLACEHOLDER|Opus rewrite|rewrite needed)\]', content, re.IGNORECASE)
    if placeholders:
        errors.append(f"PLACEHOLDERS: Found {len(placeholders)} placeholder texts: {placeholders[:3]}")
    
    # 5. No instruction-style link text (the "Link with anchor" mistake)
    instruction_links = re.findall(r'Link with anchor|Add link:|Add a link to|\[Link:', content, re.IGNORECASE)
    if instruction_links:
        errors.append(f"LINK FORMAT: Found {len(instruction_links)} instruction-style link references instead of paste-ready HTML")
    
    # 6. "Learn more about our" template pattern
    learn_more = re.findall(r'Learn more about our|If you\'re in .+?, learn about', content)
    if learn_more:
        errors.append(f"TEMPLATE LINKS: Found {len(learn_more)} 'Learn more about our...' template sentences")
    
    # 7. Every duplicate reference has a specific URL
    duplicate_refs = re.findall(r'duplicate of (?:the |a )?(generic|another|the) (?:\w+ )?page', content, re.IGNORECASE)
    if duplicate_refs:
        errors.append(f"DUPLICATE REFS: {len(duplicate_refs)} duplicate references without specific URLs. Must say 'duplicate of [exact URL]'")
    
    # 8. Every "ADD" instruction says WHERE
    add_blocks = re.findall(r'ADD (?:THIS|THESE)(?:.*?)(?:\n(?:>.*\n)*)', content)
    for block in add_blocks:
        if not re.search(r'after|before|under|below|above|between|replace|end of|beginning of|<head>', block, re.IGNORECASE):
            warnings.append(f"ADD LOCATION: An ADD instruction doesn't specify WHERE: {block[:80]}")
    
    # 9. Content rewrite sections are IN the page section (not separate)
    content_rewrite_section = bool(re.search(r'## .*Content (Uniqueness|Rewrite)', content))
    page_sections = re.findall(r'### PAGE \d+:', content)
    if content_rewrite_section and page_sections:
        # Check if content rewrites are INSIDE page sections or separate
        cr_pos = re.search(r'## .*Content (Uniqueness|Rewrite)', content).start()
        first_page = re.search(r'### PAGE \d+:', content)
        if first_page and cr_pos < first_page.start():
            errors.append("STRUCTURE: Content rewrite section is SEPARATE from page sections. Must be INSIDE each page's section.")
    
    # 10. No raw markdown tables if this will be uploaded to Google Docs
    table_rows = re.findall(r'\|.*\|.*\|.*\|', content)
    if len(table_rows) > 5:
        warnings.append(f"TABLES: {len(table_rows)} markdown table rows found. These won't render in Google Docs. Use lists or FIND/REPLACE format.")
    
    # 11. Every page section has ALL task types together
    # Parse page sections and check for cross-references to other sections
    cross_refs = re.findall(r'fulfilled by.*(?:above|below|content rewrite section)', content, re.IGNORECASE)
    if cross_refs:
        errors.append(f"CROSS-REFS: {len(cross_refs)} tasks reference other sections. All tasks must be self-contained in their page section.")
    
    # 12. WHY is present for each task
    tasks_total = len(task_lines)
    why_count = len(re.findall(r'\*\*WHY:\*\*', content))
    if tasks_total > 0 and why_count < tasks_total * 0.8:
        warnings.append(f"WHY MISSING: Only {why_count}/{tasks_total} tasks have WHY explanations")
    
    # 13. Opening paragraphs are unique (not templates)
    paste_blocks = re.findall(r'PASTE THIS:\*\*\n>\s*"?(.+?)(?:"\n|\n\n)', content, re.DOTALL)
    if len(paste_blocks) > 1:
        # Check for similarity
        from difflib import SequenceMatcher
        for i in range(len(paste_blocks)):
            for j in range(i+1, len(paste_blocks)):
                sim = SequenceMatcher(None, paste_blocks[i][:200], paste_blocks[j][:200]).ratio()
                if sim > 0.7:
                    errors.append(f"TEMPLATE COPY: Two opening paragraphs are {sim:.0%} similar. Each must be unique.")
                    break
    
    # ===== CRAWL VERIFICATION =====
    if crawl_dir and os.path.exists(crawl_dir):
        # Load crawl data
        crawl_pages = {}
        for fn in os.listdir(crawl_dir):
            fp = os.path.join(crawl_dir, fn)
            try:
                with open(fp, encoding='utf-8') as f:
                    data = json.load(f)
                for p in data.get('pages', []):
                    crawl_pages[p['url']] = p
            except:
                pass
        
        # Verify FIND texts exist in crawl data
        find_pairs = re.findall(r'(?:URL|url):\*?\*?\s*(https://[^\s\n]+).*?FIND THIS TEXT[:\s]*\n>\s*"?([^"\n]+)', content, re.DOTALL)
        verified = 0
        failed = 0
        for url, find_text in find_pairs:
            url = url.rstrip('*').strip()
            page = crawl_pages.get(url)
            if page:
                page_text = ' '.join(page.get('paragraphs', []))
                h2s = ' '.join(page.get('h2s', []))
                all_text = page_text + ' ' + h2s
                if find_text[:50] in all_text:
                    verified += 1
                else:
                    failed += 1
                    errors.append(f"FIND VERIFY: Text not found on {url.split('/')[-2]}: '{find_text[:60]}'")
            else:
                warnings.append(f"CRAWL MISSING: No crawl data for {url}")
    
    # ===== REPORT =====
    print("=" * 60)
    print("IMPLEMENTATION GUIDE VALIDATION REPORT")
    print("=" * 60)
    print(f"\nFile: {guide_path}")
    print(f"Size: {len(content)//1024}KB, {len(content.split(chr(10)))} lines")
    print(f"Tasks found: {tasks_total}")
    
    if errors:
        print(f"\n🔴 ERRORS ({len(errors)}) — MUST FIX BEFORE DELIVERY:")
        for e in errors:
            print(f"  [FAIL] {e}")
    
    if warnings:
        print(f"\n🟡 WARNINGS ({len(warnings)}) — Should fix:")
        for w in warnings:
            print(f"  [WARN] {w}")
    
    if not errors and not warnings:
        print("\n[OK] ALL CHECKS PASSED")
    
    print(f"\nResult: {'FAIL' if errors else 'PASS' if not warnings else 'PASS WITH WARNINGS'}")
    return len(errors) == 0

if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("Usage: python validate_implementation_guide.py <guide.md> [crawl_dir]")
        sys.exit(1)
    
    guide = sys.argv[1]
    crawl = sys.argv[2] if len(sys.argv) > 2 else None
    passed = validate_guide(guide, crawl)
    sys.exit(0 if passed else 1)
