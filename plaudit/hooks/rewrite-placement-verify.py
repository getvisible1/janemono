#!/usr/bin/env python3
"""
Rewrite Placement Verification Gate

Verifies that content_rewrites render under the CORRECT task in the document.
Catches the bug where a rewrite gets "stolen" by an earlier unrelated task
on the same page due to dedup logic.

For each content_rewrite in the DB:
1. Find which task block in the doc renders it (by CURRENT/SUGGESTED text match)
2. Verify the task title matches the rewrite's element_type
   - H1 rewrites must be under "Rewrite H1" tasks
   - Title rewrites must be under title-related tasks
   - Meta description rewrites must be under meta-related tasks

Exit 0 = pass, Exit 1 = misplaced rewrites found.
"""

import sys
import re
import sqlite3
import argparse

sys.stdout.reconfigure(encoding='utf-8')


def normalize_url(url):
    if not url:
        return ''
    url = url.lower().strip().rstrip('/')
    url = url.replace('://www.', '://')
    return url


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--file', required=True)
    parser.add_argument('--db', default='data/rankings.db')
    args = parser.parse_args()

    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    # Get all content_rewrites
    cur.execute("""
        SELECT page_url, element_type, suggested_content
        FROM content_rewrites WHERE audit_id = ?
    """, (args.audit_id,))
    rewrites = cur.fetchall()

    with open(args.file, 'r', encoding='utf-8') as f:
        content = f.read()

    # Extract task blocks with their content
    task_pattern = re.compile(
        r'(\*\*(\w+-\d+):\s*(.+?)\s*\[(?:CRITICAL|HIGH|MEDIUM|LOW)\]\*\*.*?)(?=\*\*\w+-\d+:|\n### |\n## |\Z)',
        re.DOTALL
    )
    task_blocks = task_pattern.findall(content)

    # Map element types to expected title keywords
    expected_keywords = {
        'h1': ['h1', 'rewrite h1'],
        'title_tag': ['title', 'shorten title', 'rewrite title'],
        'meta_description': ['meta description', 'expand meta', 'shorten meta', 'rewrite meta'],
        'opening_para': ['opening paragraph', 'opening para', 'intro paragraph'],
        'h2_structure': ['h2', 'header structure', 'heading structure'],
    }

    misplaced = []
    
    for rewrite in rewrites:
        element_type = rewrite['element_type']
        suggested = (rewrite['suggested_content'] or '')[:80]
        
        if not suggested or len(suggested) < 10:
            continue
            
        # Only check element types where misplacement is harmful
        if element_type not in expected_keywords:
            continue

        # Find which task block contains this SUGGESTED text
        # Must match BOTH the suggested text AND the page URL to avoid false positives
        page_url = rewrite['page_url']
        page_path = page_url.replace('https://', '').split('/', 1)[-1] if 'https://' in page_url else page_url
        page_path = '/' + page_path.strip('/')
        
        for block_text, task_id, task_title in task_blocks:
            # Check suggested text is in this block AND the page path matches
            if suggested[:50] in block_text:
                # Verify this block is for the same page
                page_match = re.search(r'Page:\s*(.+)', block_text)
                if page_match:
                    block_page = page_match.group(1).strip().rstrip('/')
                    if block_page != page_path.rstrip('/'):
                        continue  # Different page, keep looking
                
                # Check if the task title matches expected keywords
                title_lower = task_title.lower()
                keywords = expected_keywords[element_type]
                if not any(kw in title_lower for kw in keywords):
                    misplaced.append({
                        'task_id': task_id,
                        'task_title': task_title[:60],
                        'element_type': element_type,
                        'page_url': rewrite['page_url'],
                        'expected_keywords': keywords,
                    })
                break

    conn.close()

    if misplaced:
        print(f"FAIL: {len(misplaced)} content rewrites rendered under WRONG tasks:")
        for m in misplaced[:20]:
            print(f"  ❌ {m['element_type']} rewrite for {m['page_url']}")
            print(f"     Rendered under: {m['task_id']}: {m['task_title']}")
            print(f"     Expected task with: {m['expected_keywords']}")
        return 1
    else:
        print(f"PASS: All {len(rewrites)} content rewrites are under correct tasks")
        return 0


if __name__ == '__main__':
    sys.exit(main())
