"""
Hook: no-summary-tasks.py
Scans task items for bulk action patterns that should be in Executive Summary.
FAIL if any bulk tasks found in task sections.
"""
import sys
import re
import argparse

sys.stdout.reconfigure(encoding='utf-8')

BULK_PATTERNS = [
    r'fix the [\d,]+',
    r'address the [\d,]+',
    r'add schema to all',
    r'all \d+ pages',
    r'implement.*all pages',
    r'improve the quality of content on the \d+',
    r'enhance internal linking',
    r'regularly update content',
    r'ensure h1 tags are optimized for all',
    r'revise meta titles and descriptions for the top',
    r'target the identified \d+ featured snippet',
    r'improve abcd scores',
    r'increase geo readiness',
    r'boost e-e-a-t signals',
    r'all pages.*',
    r'site-wide.*',
]

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('file', nargs='?', help='Implementation guide markdown file')
    parser.add_argument('--audit-id', type=int, help='Audit ID for auto-resolve file path')
    parser.add_argument('--db', default='data/rankings.db', help='Database path')
    args = parser.parse_args()
    
    # Auto-resolve file if audit_id provided but file missing
    if args.audit_id and not args.file:
        import os as _os
        sys.path.insert(0, _os.path.dirname(__file__))
        from audit_resolver import resolve_audit_paths
        
        try:
            paths = resolve_audit_paths(args.audit_id, args.db)
            args.file = paths['guide_path']
            print(f"[AUTO-RESOLVE] Audit {args.audit_id}: file={args.file}")
        except Exception as e:
            print(f"ERROR: Could not auto-resolve paths for audit {args.audit_id}: {e}")
            sys.exit(1)
    
    if not args.file:
        parser.error("file is required (or provide --audit-id for auto-resolve)")
    
    with open(args.file, 'r', encoding='utf-8') as f:
        content = f.read()
    
    findings = []
    lines = content.split('\n')
    in_executive_summary = False
    
    for i, line in enumerate(lines, 1):
        # Track if we're in Executive Summary section
        if line.startswith('## Executive Summary'):
            in_executive_summary = True
            continue
        if line.startswith('## ') and in_executive_summary:
            in_executive_summary = False
        
        # Skip Executive Summary section - bulk items are expected there
        if in_executive_summary:
            continue
        
        # Check task lines for bulk patterns
        if 'Task #' in line or '☐' in line:
            line_lower = line.lower()
            for pattern in BULK_PATTERNS:
                if re.search(pattern, line_lower):
                    # Special handling for all pages/site-wide patterns
                    if 'all pages' in line_lower or 'site-wide' in line_lower:
                        # Only flag if NOT in a summary context
                        if not any(summary_word in line_lower for summary_word in ['summary', 'overview', 'executive']):
                            findings.append(f"Line {i}: Bulk task found: {line.strip()[:120]}")
                            break
                    else:
                        findings.append(f"Line {i}: Bulk task found: {line.strip()[:120]}")
                        break
    
    if findings:
        print(f"FAIL: {len(findings)} bulk tasks found in task sections (should be in Executive Summary)")
        for f in findings:
            print(f"  • {f}")
        sys.exit(1)
    else:
        print("PASS: No bulk tasks in task sections")
        sys.exit(0)

if __name__ == '__main__':
    main()
