#!/usr/bin/env python3
"""
QRG Display Sanity Hook \u2014 catches the bug where the QRG section shows
ALL checks at 0 even though the total score is high.

History (April 6, 2026): V9.3 shipped with QRG sections showing every check
as 0/10 even when total_score was 79/100. Root cause: generator was reading
non-existent 'found'/'present'/'score' keys from checks_json instead of the
canonical 'points' key. Total was right; per-check display was hardcoded 0.

This hook scans the doc for any QRG block where total score > 50 but EVERY
listed check shows 0/N. That's an impossible state and indicates the display
logic is broken.

Usage:
    python hooks/qrg-display-sanity.py --file path/to/doc.md
"""
import sys
import re
import argparse

sys.stdout.reconfigure(encoding='utf-8')


def check(file_path):
    print(f"QRG Display Sanity Hook")
    print("=" * 60)
    
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            text = f.read()
    except Exception as e:
        print(f"  [FAIL] Cannot read file: {e}")
        return False
    
    # Find QRG sections: Section 15 + total score line
    qrg_pattern = re.compile(
        r'### Section 15: QRG[^\n]*\n[^\n]*\n\*\*QRG Score: ([\d.]+)/100[^\n]*\n(.*?)(?=###|\Z)',
        re.DOTALL
    )
    
    failures = []
    for m in qrg_pattern.finditer(text):
        score = float(m.group(1))
        body = m.group(2)
        
        if score < 50:
            continue  # Low score is fine, 0/10 checks make sense
        
        # Find all per-check lines like "**Mc Depth (0/15):**" or "**Schema (0/10):**"
        check_lines = re.findall(r'\*\*[^*]+\((\d+(?:\.\d+)?)/(\d+)\)[^*]*\*\*', body)
        if not check_lines:
            continue
        
        # Count how many show 0
        zero_count = sum(1 for got, _ in check_lines if float(got) == 0)
        total_checks = len(check_lines)
        
        # If high total score but ALL checks show 0, that's the bug
        if zero_count == total_checks and total_checks >= 3:
            # Get URL context
            ctx_start = max(0, m.start() - 500)
            ctx = text[ctx_start:m.start()]
            url_m = re.search(r'PAGE: ([^\n]+)', ctx)
            url = url_m.group(1) if url_m else 'unknown'
            failures.append((url, score, total_checks))
    
    if failures:
        print(f"  [FAIL] {len(failures)} QRG section(s) show ALL checks at 0/N despite high total score:")
        for url, score, n in failures[:10]:
            print(f"    - {url}: total {score}/100 but {n}/{n} checks show 0")
        print()
        print("  This is the V9.3 display bug. Generator is reading the wrong key from")
        print("  qrg_scores.checks_json. Fix: use cv.get('points') not cv.get('score').")
        return False
    
    print(f"  [OK] PASS \u2014 No QRG display inconsistencies found")
    return True


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--file', required=True)
    parser.add_argument('--audit-id', type=int, default=None)  # ignored, for runner compat
    args = parser.parse_args()
    sys.exit(0 if check(args.file) else 1)
