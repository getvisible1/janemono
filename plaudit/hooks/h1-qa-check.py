"""
H1 QA Check Hook
=================
Validates all H1 suggestions in content_rewrites table before delivery.
Catches LLM hallucinations that slip past prompt rules.

Usage:
    python hooks/h1-qa-check.py --audit-id 37 [--db data/rankings.db] [--fix]

With --fix: auto-deletes failing entries so they get regenerated.
Without --fix: reports issues only.
"""

import sqlite3
import sys
import argparse
import re

sys.stdout.reconfigure(encoding='utf-8')

# Hard limits
MAX_H1_LENGTH = 60
MAX_H2_LENGTH = 70
MAX_H3_LENGTH = 80
MAX_H4_LENGTH = 80

# Banned patterns in H1s
BANNED_H1_PATTERNS = [
    r'^understanding\b',
    r'^overview of\b',
    r'^exploring\b',
    r'^a guide to\b',
    r'^comprehensive\b',
    r'^everything you need',
    r'^navigating\b',
    r'^addressing\b',
    r'^delving into\b',
    r'^top \d+',
    r'^best \w+',
    r'^leading \w+',
    r'defense lawyer defense',  # double defense
    r'lawyer lawyer',  # doubled words
    r'attorney attorney',
]

# Brand names to check (added per-audit, but these are universal)
COMMON_BRAND_WORDS = []  # Populated from audit data


def get_brand_for_audit(conn, audit_id):
    """Try to get brand/firm name from audit data."""
    c = conn.cursor()
    # Check if there's a domain we can infer from
    c.execute("SELECT campaign_id FROM audits WHERE id=?", (audit_id,))
    row = c.fetchone()
    if not row:
        return []
    
    # Look for brand mentions in existing recs
    c.execute("""SELECT details FROM recommendations 
        WHERE audit_id=? AND category='h1_optimization' AND details LIKE '%brand%'
        LIMIT 1""", (audit_id,))
    row = c.fetchone()
    # Can't reliably extract brand from this, return empty
    return []


def validate_heading(text, current='', max_length=60, level='h1'):
    """Validate a heading suggestion. Returns list of issues."""
    issues = []
    
    if not text or text.strip() == '':
        issues.append(f"Empty {level.upper()} suggestion")
        return issues
    
    # Skip KEEP entries
    if text.strip().upper() == 'KEEP':
        return []
    
    # Length check
    if len(text) > max_length:
        issues.append(f"Over {max_length} chars ({len(text)} chars): \"{text[:60]}\"")
    
    # Banned patterns
    text_lower = text.lower().strip()
    for pattern in BANNED_H1_PATTERNS:
        if re.search(pattern, text_lower):
            issues.append(f"Banned pattern '{pattern}': \"{text[:60]}\"")
    
    # ALL CAPS check
    if text == text.upper() and len(text) > 10:
        issues.append(f"ALL CAPS: \"{text[:60]}\"")
    
    # Em dash check
    if '—' in text or ' – ' in text:
        issues.append(f"Contains em/en dash: \"{text[:60]}\"")
    
    # H1-specific checks
    if level == 'h1':
        # Looks like URL slug with "Los Angeles" prepended
        if re.match(r'^los angeles\s+\w+\s+\w+\s+\w+\s+\w+\s+\w+', text_lower) and len(text.split()) > 6:
            issues.append(f"Looks like 'Los Angeles + URL slug': \"{text[:60]}\"")
    
    # Same as current (lateral move, waste of effort)
    if current and text.strip().lower() == current.strip().lower():
        issues.append(f"Identical to current {level.upper()}: \"{text[:60]}\"")
    
    # Exclamation points
    if '!' in text:
        issues.append(f"Contains exclamation point: \"{text[:60]}\"")
    
    return issues


# Keep backward compat
def validate_h1(h1_text, current_h1=''):
    return validate_heading(h1_text, current_h1, MAX_H1_LENGTH, 'h1')


def main():
    parser = argparse.ArgumentParser(description='H1 QA Check Hook')
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--db', default='data/rankings.db')
    parser.add_argument('--fix', action='store_true', help='Delete failing entries')
    args = parser.parse_args()
    
    conn = sqlite3.connect(args.db)
    c = conn.cursor()
    
    # Get all heading suggestions (H1, H2, H3, H4)
    c.execute("""SELECT id, page_url, current_content, suggested_content, element_type 
        FROM content_rewrites 
        WHERE audit_id=? AND element_type IN ('h1', 'h2', 'h3', 'h4')
        ORDER BY element_type, page_url""", (args.audit_id,))
    
    rows = c.fetchall()
    
    if not rows:
        print(f"No H1 entries in content_rewrites for audit {args.audit_id}")
        sys.exit(0)
    
    total = len(rows)
    failed = 0
    failed_ids = []
    
    print(f"H1 QA Check — Audit #{args.audit_id}")
    print(f"Checking {total} H1 suggestions...")
    print("=" * 60)
    
    for row in rows:
        row_id, url, current, suggested = row[0], row[1], row[2], row[3]
        element_type = row[4] if len(row) > 4 else 'h1'
        short_url = url.split('.com')[-1] if '.com' in url else url[:50]
        
        # Pick the right max length per heading level
        max_len = {'h1': MAX_H1_LENGTH, 'h2': MAX_H2_LENGTH, 'h3': MAX_H3_LENGTH, 'h4': MAX_H4_LENGTH}.get(element_type, MAX_H1_LENGTH)
        
        # For H2/H3/H4, content may be newline-joined list — validate each line
        if element_type in ('h2', 'h3', 'h4') and suggested and '\n' in suggested:
            lines = [l.strip() for l in suggested.split('\n') if l.strip()]
            all_issues = []
            for line in lines:
                line_issues = validate_heading(line, current, max_len, element_type)
                all_issues.extend(line_issues)
            issues = all_issues
        else:
            issues = validate_heading(suggested, current, max_len, element_type)
        
        if issues:
            failed += 1
            failed_ids.append(row_id)
            print(f"\n❌ [{element_type.upper()}] {short_url}")
            print(f"   Current:   \"{current or '(none)'}\"")
            print(f"   Suggested: \"{suggested[:80]}\"")
            for issue in issues:
                print(f"   ⚠️  {issue}")
    
    print(f"\n{'=' * 60}")
    print(f"Results: {total - failed}/{total} passed, {failed} failed")
    
    if failed > 0 and args.fix:
        print(f"\n--fix enabled: Deleting {failed} failing entries...")
        c.execute(f"DELETE FROM content_rewrites WHERE id IN ({','.join(str(i) for i in failed_ids)})")
        conn.commit()
        print(f"Deleted {failed} entries. Re-run h1_h2_rewriter.py to regenerate.")
    elif failed > 0:
        print(f"\nRun with --fix to auto-delete failing entries.")
        sys.exit(1)
    else:
        print("\n✅ All H1 suggestions pass QA.")
    
    conn.close()


if __name__ == '__main__':
    main()
