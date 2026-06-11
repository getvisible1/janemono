#!/usr/bin/env python3
"""
Content Quality Check Hook
===========================
Validates ALL generated content in an implementation doc against the universal
content writing rules. Catches AI slop, generic filler, and tone mismatches
BEFORE delivery.

Run: python hooks/content-quality-check.py <doc.md> [--strict]

Checks:
1. SUGGESTED blocks for banned phrases (from content_writing_rules.py)
2. H1/H2 suggestions for anti-patterns
3. Opening paragraph rewrites for AI slop
4. FAQ content for generic filler
5. Meta description rewrites for quality

Exit code 0 = PASS, 1 = FAIL (violations found)
"""
import sys
import os
import re

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'tools'))

from content_writing_rules import BANNED_PHRASES, validate_content

def extract_generated_content(doc_path):
    """Extract all LLM-generated content blocks from the implementation doc."""
    with open(doc_path, encoding='utf-8') as f:
        content = f.read()
    
    blocks = []
    
    # Find SUGGESTED blocks
    for match in re.finditer(r'(?:SUGGESTED|REPLACE|NEW):\s*\n?((?:>.*\n?)+|.+)', content):
        text = match.group(1).strip()
        text = re.sub(r'^>\s*', '', text, flags=re.MULTILINE)
        if len(text) > 20:  # Skip short labels
            blocks.append(('SUGGESTED', match.start(), text))
    
    # Find H1 suggestions  
    for match in re.finditer(r'suggested[_ ]h1[:\s]+(.+)', content, re.IGNORECASE):
        blocks.append(('H1', match.start(), match.group(1).strip()))
    
    # Find meta description suggestions (only SUGGESTED, not CURRENT)
    for match in re.finditer(r'(?:\*\*SUGGESTED:\*\*|SUGGESTED:)\s*(.+)', content):
        text = match.group(1).strip()
        if len(text) > 20:
            blocks.append(('META', match.start(), text))
    
    # Find FAQ answers
    for match in re.finditer(r'(?:A:|Answer:)\s*(.+?)(?=\n(?:Q:|Question:|\n|$))', content, re.DOTALL):
        text = match.group(1).strip()
        if len(text) > 30:
            blocks.append(('FAQ', match.start(), text))
    
    # Filter out blocks that are actually structured data (tables, competitor overviews)
    filtered = []
    for block_type, pos, text in blocks:
        # Skip if it looks like table/structured data (repeated colons, pipe chars, list of domains)
        if text.count(':') > 4 and ('domain' in text.lower() or 'backlink' in text.lower() or 'authority' in text.lower()):
            continue
        filtered.append((block_type, pos, text))
    
    return filtered


def check_content_quality(doc_path, strict=False):
    """Run all quality checks on generated content."""
    blocks = extract_generated_content(doc_path)
    
    if not blocks:
        print("No generated content blocks found in doc.")
        print("PASS (nothing to check)")
        return 0
    
    violations = []
    
    for block_type, position, text in blocks:
        issues = validate_content(text)
        if issues:
            # Find approximate line number
            with open(doc_path, encoding='utf-8') as f:
                line_num = f.read()[:position].count('\n') + 1
            
            for issue in issues:
                violations.append({
                    'type': block_type,
                    'line': line_num,
                    'issue': issue,
                    'text': text[:100] + '...' if len(text) > 100 else text,
                })
    
    if violations:
        print(f"FAIL: {len(violations)} content quality violation(s) found:\n")
        for v in violations:
            print(f"  Line ~{v['line']} [{v['type']}]: {v['issue']}")
            print(f"    Text: {v['text']}")
            print()
        
        print("FIX: Regenerate content using content_writing_rules.py.")
        print("Every generated block must pass validate_content() before delivery.")
        return 1
    else:
        print(f"PASS: {len(blocks)} content block(s) checked, all clean.")
        return 0


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("Usage: python hooks/content-quality-check.py <doc.md> [--strict]")
        sys.exit(1)
    
    doc_path = sys.argv[1]
    strict = '--strict' in sys.argv
    
    if not os.path.exists(doc_path):
        print(f"File not found: {doc_path}")
        sys.exit(1)
    
    sys.exit(check_content_quality(doc_path, strict))
