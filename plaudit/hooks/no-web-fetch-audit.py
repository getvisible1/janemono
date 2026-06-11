"""
Hook: no-web-fetch-audit.py
Blocks any audit recommendation that references web_fetch data instead of crawler data.
FAIL if web_fetch is detected as a data source in any recommendation.

Rule: web_fetch is for quick lookups ONLY. All audit analysis must use crawler JSON.
Reason: web_fetch readability parser flattened H1 to H2 on apcwheelstops.com (March 25, 2026).
"""
import sys
import argparse

sys.stdout.reconfigure(encoding='utf-8')

WEB_FETCH_PATTERNS = [
    'web_fetch',
    'web fetch',
    'readability',
    'extractMode',
    'fetched from url',
]

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('file', help='Implementation guide markdown file')
    args = parser.parse_args()
    
    with open(args.file, 'r', encoding='utf-8') as f:
        content = f.read().lower()
    
    findings = []
    lines = content.split('\n')
    
    for i, line in enumerate(lines, 1):
        line_lower = line.lower()
        for pattern in WEB_FETCH_PATTERNS:
            if pattern in line_lower:
                findings.append(f"Line {i}: web_fetch reference found: {line.strip()[:120]}")
                break
    
    if findings:
        print(f"FAIL: {len(findings)} web_fetch references found in audit output")
        print("RULE: All audit analysis must use crawler JSON, never web_fetch.")
        for f in findings:
            print(f"  ⚠ {f}")
        sys.exit(1)
    else:
        print("PASS: No web_fetch references in audit output")
        sys.exit(0)

if __name__ == '__main__':
    main()
