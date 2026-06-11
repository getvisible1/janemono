#!/usr/bin/env python3
"""
Hook #28: no-placeholder-text.py
Scans final markdown file for placeholder patterns.
"""

import argparse
import os
import sys
import re


def main():
    parser = argparse.ArgumentParser(description="Check for placeholder text patterns")
    parser.add_argument("--file", required=True, help="Path to markdown file")
    parser.add_argument("--audit-id", type=int, help="Audit ID (logged for context)")
    args = parser.parse_args()

    if not os.path.exists(args.file):
        print(f"[ERROR] File not found: {args.file}")
        return 1

    # Banned patterns (regex)
    banned_patterns = [
        r'\[Exact sentence not provided',
        r'\[Use OpenAI-generated',
        r'\[Add anchor in relevant',
        r'\[Insert sentence in intro',
        r'\[TBD\]',
        r'\[PLACEHOLDER\]'
    ]

    try:
        with open(args.file, 'r', encoding='utf-8') as f:
            content = f.read()
    except Exception as e:
        print(f"[ERROR] Failed to read file: {e}")
        return 1

    failures = []
    lines = content.split('\n')
    
    for pattern in banned_patterns:
        regex = re.compile(pattern, re.IGNORECASE)
        
        for line_num, line in enumerate(lines, 1):
            matches = list(regex.finditer(line))
            for match in matches:
                failures.append({
                    'line_num': line_num,
                    'pattern': pattern,
                    'match': match.group(),
                    'line_content': line.strip()
                })

    if failures:
        print("[ERROR] Found placeholder text patterns:")
        audit_context = f" (audit_id: {args.audit_id})" if args.audit_id else ""
        print(f"File: {args.file}{audit_context}")
        print()
        
        for failure in failures:
            print(f"  Line {failure['line_num']}: {failure['pattern']}")
            print(f"    Match: '{failure['match']}'")
            print(f"    Context: {failure['line_content']}")
            print()
        
        return 1
    else:
        audit_context = f" (audit_id: {args.audit_id})" if args.audit_id else ""
        print(f"[OK] No placeholder text found in {args.file}{audit_context}")
        return 0


if __name__ == "__main__":
    sys.exit(main())