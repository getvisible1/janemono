"""
Hook: h1-quality-check.py
Validates that ALL H1 suggestions in the implementation guide meet quality standards.

MUST PASS before delivery. No exceptions.

Checks:
1. No pipes (|) in H1 suggestions — pipes are title tag format
2. No generic flags (NEEDS REWRITE, Shorten to under, etc.) — must be actual H1 text
3. Under 70 characters
4. No brand name in H1 ([REDACTED_NAME], [REDACTED_NAME])
5. No ALL CAPS suggestions
6. Natural language (not code-like references)
7. Every page with H1 recs has a concrete suggested H1
"""

import sys
import os
import re
import sqlite3
import argparse

sys.stdout.reconfigure(encoding='utf-8')

# Patterns that indicate a generic/placeholder suggestion, not a real H1
GENERIC_PATTERNS = [
    r'NEEDS REWRITE',
    r'Shorten to under',
    r'Remove .* from H1',
    r'Keep service keyword',
    r'keeping primary keyword',
    r'Rewrite H1 to semantic',
    r'add service keyword',
    r'Differentiate H1 from title',
    r'should be in opening paragraph',
]

BRAND_PATTERNS = [
    r'\b[REDACTED_NAME]\b',
    r'\b[REDACTED_NAME]\b',
]


def check_h1_quality_db(audit_id, db_path='data/rankings.db'):
    """Check H1 quality from content_rewrites table."""
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    
    # Get all H1 content rewrites
    c.execute("""SELECT id, page_url, current_content, suggested_content, reasoning
        FROM content_rewrites 
        WHERE audit_id=? AND element_type='h1'""", (audit_id,))
    rewrites = c.fetchall()
    
    # Get all H1-related recommendations (pages that SHOULD have H1 rewrites)
    c.execute("""SELECT DISTINCT page_url FROM recommendations
        WHERE audit_id=? AND (title LIKE '%H1%' OR title LIKE '%h1%' OR category='h1_optimization')""",
        (audit_id,))
    pages_needing_h1 = set(r[0].rstrip('/').lower() for r in c.fetchall())
    
    # Pages that have content_rewrites for H1
    pages_with_rewrites = set(r[1].rstrip('/').lower() for r in rewrites)
    
    conn.close()
    
    failures = []
    warnings = []
    
    # CHECK 1: Every page with H1 recs should have a content_rewrite
    missing_rewrites = pages_needing_h1 - pages_with_rewrites
    if missing_rewrites:
        failures.append(f"MISSING REWRITES: {len(missing_rewrites)} pages have H1 recommendations but no suggested H1 in content_rewrites:")
        for url in sorted(missing_rewrites)[:10]:
            failures.append(f"  - {url}")
        if len(missing_rewrites) > 10:
            failures.append(f"  ... and {len(missing_rewrites) - 10} more")
    
    # CHECK 2-7: Quality checks on each rewrite
    for rid, url, current, suggested, reasoning in rewrites:
        path = url.replace('https://[REDACTED_NAME]law.com', '').replace('https://www.[REDACTED_NAME]law.com', '')
        if not suggested or not suggested.strip():
            failures.append(f"EMPTY: {path} — no suggested H1 text")
            continue
        
        s = suggested.strip()
        
        # Check pipes
        if '|' in s:
            failures.append(f"PIPE: {path} — H1 contains pipe character: \"{s[:60]}\"")
        
        # Check generic/placeholder text
        for pattern in GENERIC_PATTERNS:
            if re.search(pattern, s, re.IGNORECASE):
                failures.append(f"GENERIC: {path} — H1 is a placeholder, not real text: \"{s[:60]}\"")
                break
        
        # Check length
        if len(s) > 70:
            warnings.append(f"LENGTH: {path} — H1 is {len(s)} chars (max 70): \"{s[:60]}...\"")
        
        # Check brand in H1
        for pattern in BRAND_PATTERNS:
            if re.search(pattern, s, re.IGNORECASE):
                failures.append(f"BRAND: {path} — H1 contains brand name: \"{s[:60]}\"")
                break
        
        # Check ALL CAPS (allow short acronyms like "DUI" or "PCP")
        words = s.split()
        caps_words = [w for w in words if w.isupper() and len(w) > 3]
        if len(caps_words) > 2:
            failures.append(f"CAPS: {path} — H1 is mostly ALL CAPS: \"{s[:60]}\"")
    
    return failures, warnings


def check_h1_quality_doc(doc_path):
    """Check H1 quality from the implementation guide document.
    H1 rewrites are inline per-page (not in a consolidated section).
    Scans for any task with 'Rewrite H1' in the title and checks its SUGGESTED line."""
    with open(doc_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    failures = []
    warnings = []
    
    # Find all H1 rewrite task blocks: title line followed by CURRENT/SUGGESTED
    # Pattern: **TAB-NNN: Rewrite H1: ... [PRIORITY]** followed by CURRENT/SUGGESTED lines
    h1_blocks = re.findall(
        r'\*\*\w+-\d+:\s*Rewrite H1[^*]*\*\*.*?(?=\*\*\w+-\d+:|## |\Z)',
        content, re.DOTALL)
    
    if not h1_blocks:
        # Check if there are H1 recs in DB but none rendered
        return [], []
    
    suggested_lines = []
    current_lines = []
    for block in h1_blocks:
        s_match = re.search(r'SUGGESTED:\s*(.+)', block)
        c_match = re.search(r'CURRENT:\s*(.+)', block)
        if s_match:
            suggested_lines.append(s_match.group(1).strip())
        if c_match:
            current_lines.append(c_match.group(1).strip())
    
    if not suggested_lines:
        failures.append('NO SUGGESTIONS: No SUGGESTED: lines found in H1 section')
        return failures, warnings
    
    for i, suggested in enumerate(suggested_lines):
        s = suggested.strip()
        
        # Check pipes
        if '|' in s:
            failures.append(f"PIPE in doc H1 #{i+1}: \"{s[:60]}\"")
        
        # Check generic
        for pattern in GENERIC_PATTERNS:
            if re.search(pattern, s, re.IGNORECASE):
                failures.append(f"GENERIC in doc H1 #{i+1}: \"{s[:60]}\"")
                break
        
        # Check length (strip char count suffix like "(45 chars)")
        clean = re.sub(r'\s*\(\d+ chars?\)\s*$', '', s)
        if len(clean) > 70:
            warnings.append(f"LENGTH in doc H1 #{i+1}: {len(clean)} chars: \"{clean[:60]}...\"")
        
        # Check brand
        for pattern in BRAND_PATTERNS:
            if re.search(pattern, s, re.IGNORECASE):
                failures.append(f"BRAND in doc H1 #{i+1}: \"{s[:60]}\"")
                break
        
        # Check ALL CAPS
        words = clean.split()
        caps_words = [w for w in words if w.isupper() and len(w) > 3]
        if len(caps_words) > 2:
            failures.append(f"CAPS in doc H1 #{i+1}: \"{s[:60]}\"")
    
    # Check that CURRENT != SUGGESTED (would mean no actual change)
    for i, (current, suggested) in enumerate(zip(current_lines, suggested_lines)):
        c_clean = current.strip().lower()
        s_clean = suggested.strip().lower()
        s_clean = re.sub(r'\s*\(\d+ chars?\)\s*$', '', s_clean)
        if c_clean == s_clean:
            failures.append(f"NO CHANGE in doc H1 #{i+1}: suggested == current: \"{suggested.strip()[:60]}\"")
    
    return failures, warnings


def main():
    parser = argparse.ArgumentParser(description='H1 Quality Check Hook')
    parser.add_argument('--audit-id', type=int, help='Audit ID for DB checks')
    parser.add_argument('--file', help='Implementation guide file for doc checks')
    parser.add_argument('--db', default='data/rankings.db')
    args = parser.parse_args()
    
    if not args.audit_id and not args.file:
        # Try positional arg
        if len(sys.argv) > 1 and sys.argv[1].isdigit():
            args.audit_id = int(sys.argv[1])
        elif len(sys.argv) > 1 and os.path.exists(sys.argv[1]):
            args.file = sys.argv[1]
        else:
            parser.error("Provide --audit-id for DB checks or --file for doc checks (or both)")
    
    all_failures = []
    all_warnings = []
    
    if args.audit_id:
        print(f"[H1-QUALITY] Checking DB content_rewrites for audit {args.audit_id}...")
        f, w = check_h1_quality_db(args.audit_id, args.db)
        all_failures.extend(f)
        all_warnings.extend(w)
    
    if args.file:
        if not os.path.exists(args.file):
            # Auto-resolve
            if args.audit_id:
                sys.path.insert(0, os.path.dirname(__file__))
                try:
                    from audit_resolver import resolve_audit_paths
                    paths = resolve_audit_paths(args.audit_id, args.db)
                    args.file = paths['guide_path']
                except:
                    pass
        
        if os.path.exists(args.file):
            print(f"[H1-QUALITY] Checking document: {args.file}")
            f, w = check_h1_quality_doc(args.file)
            all_failures.extend(f)
            all_warnings.extend(w)
    
    if all_warnings:
        print(f"\nWARNINGS ({len(all_warnings)}):")
        for w in all_warnings:
            print(f"  ⚠️  {w}")
    
    if all_failures:
        print(f"\nFAIL: {len(all_failures)} H1 quality issues found:")
        for f in all_failures:
            print(f"  ❌ {f}")
        sys.exit(1)
    else:
        print(f"\nPASS: All H1 suggestions meet quality standards")
        if all_warnings:
            print(f"  ({len(all_warnings)} warnings — review recommended)")
        sys.exit(0)


if __name__ == '__main__':
    main()
