"""
Hook: no-raw-tables.py
Scan for markdown table patterns in the Summary Checklist section.
FAIL if more than 2 consecutive pipe-delimited lines found in task/checklist sections.
"""
import sys
import re
import argparse

sys.stdout.reconfigure(encoding='utf-8')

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
    
    lines = content.split('\n')
    findings = []
    consecutive_pipe_lines = 0
    in_checklist = False
    
    for i, line in enumerate(lines, 1):
        # Enter checklist section
        if 'Summary Checklist' in line and line.strip().startswith('#'):
            in_checklist = True
        # Exit checklist section when we hit the next heading
        elif in_checklist and line.strip().startswith('#') and 'Summary Checklist' not in line:
            in_checklist = False
        
        # Check for pipe-delimited table rows
        if re.match(r'^\s*\|.*\|.*\|', line):
            consecutive_pipe_lines += 1
            if consecutive_pipe_lines > 2 and in_checklist:
                findings.append(f"Line {i}: Markdown table detected in checklist section: {line.strip()[:80]}")
        else:
            consecutive_pipe_lines = 0
    
    if findings:
        print(f"FAIL: {len(findings)} markdown table lines found in checklist section")
        for f in findings[:5]:
            print(f"  • {f}")
        if len(findings) > 5:
            print(f"  ... and {len(findings)-5} more")
        sys.exit(1)
    else:
        print("PASS: No markdown tables in checklist section")
        sys.exit(0)

if __name__ == '__main__':
    main()
