# HOOK MAINTENANCE RULE: When adding/modifying audit tools,
# check if this hook's checks need updating.
# Last reviewed: 2026-03-23

"""
Keyword Density Hook
=====================
Checks content recommendations for keyword stuffing violations.
Based on anti-stuffing rules from MEMORY.md.

Usage:
    python hooks/keyword-density.py --content-file path/to/content.txt --keywords "keyword1,keyword2,keyword3"

Returns exit 0 if density is within bounds, exit 1 with violations.
"""

import sys

sys.stdout.reconfigure(encoding='utf-8')
import re
import argparse
from collections import Counter

MAX_DENSITY_PCT = 5.0  # SE Ranking guideline
MAX_EXACT_REPEATS = 4  # Max times an exact keyword phrase should appear
WARN_REPEATS = 3       # Warning threshold

def count_words(text):
    return len(re.findall(r'\b\w+\b', text.lower()))

def count_phrase(text, phrase):
    pattern = re.escape(phrase.lower())
    return len(re.findall(pattern, text.lower()))

def check_back_to_back(text, phrase):
    """Check if phrase appears in consecutive sentences."""
    sentences = re.split(r'[.!?]+', text)
    phrase_lower = phrase.lower()
    consecutive = 0
    max_consecutive = 0
    
    for sent in sentences:
        if phrase_lower in sent.lower():
            consecutive += 1
            max_consecutive = max(max_consecutive, consecutive)
        else:
            consecutive = 0
    
    return max_consecutive

def check_density(content_file, keywords_str):
    with open(content_file, "r", encoding="utf-8") as f:
        content = f.read()
    
    keywords = [k.strip() for k in keywords_str.split(",") if k.strip()]
    word_count = count_words(content)
    
    print(f"[SEARCH] Keyword Density Check")
    print(f"   File: {content_file}")
    print(f"   Word count: {word_count:,}")
    print(f"   Keywords: {len(keywords)}")
    print(f"{'='*60}")
    
    violations = []
    warnings = []
    
    for kw in keywords:
        count = count_phrase(content, kw)
        kw_words = len(kw.split())
        density = round((count * kw_words) / word_count * 100, 2) if word_count > 0 else 0
        consecutive = check_back_to_back(content, kw)
        
        status = "[OK]"
        if count > MAX_EXACT_REPEATS:
            status = "[FAIL]"
            violations.append(f'"{kw}" appears {count}x (max {MAX_EXACT_REPEATS})')
        elif count >= WARN_REPEATS:
            status = "[WARN]"
            warnings.append(f'"{kw}" appears {count}x (approaching limit)')
        
        if density > MAX_DENSITY_PCT:
            status = "[FAIL]"
            violations.append(f'"{kw}" density {density}% (max {MAX_DENSITY_PCT}%)')
        
        if consecutive >= 2:
            status = "[WARN]" if status == "[OK]" else status
            warnings.append(f'"{kw}" in {consecutive} consecutive sentences')
        
        print(f"   {status} \"{kw}\": {count}x, density {density}%, max consecutive {consecutive}")
    
    print(f"\n{'='*60}")
    
    if violations:
        print(f"[FAIL] VIOLATIONS ({len(violations)}):")
        for v in violations:
            print(f"   • {v}")
    
    if warnings:
        print(f"[WARN]  WARNINGS ({len(warnings)}):")
        for w in warnings:
            print(f"   • {w}")
    
    if not violations and not warnings:
        print(f"[OK] All keywords within acceptable density ranges")
    
    return 1 if violations else 0

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Keyword density check hook")
    parser.add_argument("--content-file", required=True, help="Path to content file")
    parser.add_argument("--keywords", required=True, help="Comma-separated keywords to check")
    args = parser.parse_args()
    
    exit_code = check_density(args.content_file, args.keywords)
    sys.exit(exit_code)
