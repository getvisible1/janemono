#!/usr/bin/env python3
"""
Hook: pagerank-in-recs.py
Blocks delivery if internal link recommendations don't include PageRank data.

Every interlink/internal_link rec MUST include:
- Source page PR score + inlink count
- Target page PR score + inlink count
- Equity direction indicator

Without this data, the recs are just generic "add a link" suggestions
with no strategic priority.
"""

import sys
import re


def check_pagerank_in_recs(doc_path):
    """Check that internal link recs include PageRank data."""
    
    with open(doc_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # Find internal link / interlink recommendation sections
    # Look for patterns like "Add internal link", "Cross-link", "interlink", "link to"
    interlink_patterns = [
        r'(?:add|create|insert)\s+(?:an?\s+)?internal\s+link',
        r'cross-?link',
        r'sibling\s+pages?\s+should\s+(?:cross-?)?link',
        r'interlink',
        r'link\s+(?:from|to)\s+.*(?:page|url)',
        r'internal\s+link(?:ing)?\s+(?:opportunity|recommendation|suggestion)',
    ]
    
    compiled = [re.compile(p, re.IGNORECASE) for p in interlink_patterns]
    
    violations = []
    
    # Split content into recommendation blocks
    # Look for task/rec headers (numbered items, bullet points, or heading-style)
    lines = content.split('\n')
    current_block = []
    current_start = 0
    blocks = []
    
    for i, line in enumerate(lines):
        # Detect start of a new rec block
        if re.match(r'^(?:#{1,4}\s+|\d+\.\s+|\*\s+|-\s+).*(?:Task|Rec|Action|Fix|Add|Create|Update|Link)', line, re.IGNORECASE):
            if current_block:
                blocks.append(('\n'.join(current_block), current_start))
            current_block = [line]
            current_start = i + 1
        elif current_block:
            current_block.append(line)
    if current_block:
        blocks.append(('\n'.join(current_block), current_start))
    
    # Check each block
    for block_text, line_num in blocks:
        is_interlink = any(p.search(block_text) for p in compiled)
        if not is_interlink:
            continue
        
        # Check if PageRank data is present
        has_pr = bool(re.search(r'(?:pagerank|PR)[\s:]*[\d.]+', block_text, re.IGNORECASE))
        has_inlinks = bool(re.search(r'(?:inlinks?|internal\s+links?)[\s:]*\d+', block_text, re.IGNORECASE))
        has_equity = bool(re.search(r'(?:equity|link\s+value|authority|stronger|weaker)', block_text, re.IGNORECASE))
        
        if not has_pr:
            # Extract a preview of the block
            preview = block_text[:150].replace('\n', ' ').strip()
            violations.append({
                'line': line_num,
                'preview': preview,
                'missing': []
            })
            if not has_pr:
                violations[-1]['missing'].append('PageRank score')
            if not has_inlinks:
                violations[-1]['missing'].append('inlink count')
    
    return violations


def main():
    if len(sys.argv) < 2:
        print("Usage: python pagerank-in-recs.py <doc_path>")
        sys.exit(1)
    
    doc_path = sys.argv[1]
    
    violations = check_pagerank_in_recs(doc_path)
    
    if violations:
        print(f"FAIL: {len(violations)} internal link rec(s) missing PageRank data:")
        print()
        for v in violations:
            print(f"  Line ~{v['line']}: {v['preview'][:100]}...")
            print(f"  Missing: {', '.join(v['missing'])}")
            print()
        print("FIX: Every internal link rec must include source/target PageRank scores and inlink counts.")
        print("This data comes from the pagerank tool in the DB. Join it during generation.")
        sys.exit(1)
    
    print("PASS: All internal link recs include PageRank data (or no interlink recs found).")
    sys.exit(0)


if __name__ == '__main__':
    main()
