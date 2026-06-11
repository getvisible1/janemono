"""
Hook: no-jargon-check.py
Scans implementation guide markdown AND DB details for banned jargon phrases.
FAIL if any found.
"""
import sys
import re
import sqlite3
import argparse

sys.stdout.reconfigure(encoding='utf-8')


def strip_html(text):
    return re.sub(r'<[^>]+>', '', text or '')


def is_hyperlink_only_passthrough(action_family, suggested_text, replace_text):
    if action_family != 'internal_link_add':
        return False
    suggested_plain = strip_html(suggested_text).strip()
    replace_plain = strip_html(replace_text).strip()
    if not suggested_plain or not replace_plain:
        return False
    return suggested_plain == replace_plain

BANNED_PHRASES = [
    '[REDACTED_NAME] framework',
    '[REDACTED_NAME]',
    'semantic triple per',
    'per framework',
    'correlation data suggests',
]

# AI slop patterns — reject any generated content containing these
AI_SLOP_PHRASES = [
    'in today\'s digital landscape',
    'in today\'s competitive',
    'in the ever-evolving',
    'whether you\'re looking for',
    'our team of experienced',
    'we understand that',
    'we believe that',
    'navigating the complexities',
    'comprehensive approach',
    'cutting-edge',
    'state-of-the-art',
    'leverage our',
    'leveraging the',
    'it\'s important to note',
    'it is important to note',
    'in conclusion,',
    'at the end of the day',
    'look no further',
    'don\'t hesitate to',
    'we pride ourselves',
    'your trusted partner',
    'second to none',
    'one-stop shop',
    'holistic approach',
    'tailored solutions',
    'unparalleled expertise',
    'rest assured',
    'delve into',
    'navigating the',
    'understanding the intricacies',
    'in the realm of',
    'plays a crucial role',
    'serves as a testament',
    'it\'s worth noting',
]

ALL_BANNED = BANNED_PHRASES + AI_SLOP_PHRASES

def check_file(filepath):
    """Check markdown file for jargon and AI slop"""
    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()
    
    findings = []
    lines = content.split('\n')
    for i, line in enumerate(lines, 1):
        stripped = line.strip()
        if stripped.startswith((
            '**WHERE:**',
            '**Content scan:**',
            '**FIND THIS TEXT',
            '**REPLACE WITH (paste this exactly):**',
            'Title:',
            'Meta:',
            'H1:',
            '- CURRENT:',
            '- FIND:',
            '- **FIND:**',
        )):
            continue
        line_lower = line.lower()
        for phrase in ALL_BANNED:
            if phrase in line_lower:
                tag = 'AI_SLOP' if phrase in AI_SLOP_PHRASES else 'JARGON'
                findings.append(f"Line {i}: [{tag}] '{phrase}' found in: {line.strip()[:100]}")
    
    return findings

def check_db(audit_id, db_path='data/rankings.db'):
    """Check DB details + suggested_content for jargon and AI slop"""
    findings = []
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    
    # Check recommendations
    c.execute("""
        SELECT id, details FROM recommendations 
        WHERE audit_id=? AND status NOT IN ('done','superseded')
    """, (audit_id,))
    
    for rec_id, details in c.fetchall():
        if not details:
            continue
        details_lower = details.lower()
        for phrase in ALL_BANNED:
            if phrase in details_lower:
                tag = 'AI_SLOP' if phrase in AI_SLOP_PHRASES else 'JARGON'
                findings.append(f"DB Rec #{rec_id}: [{tag}] '{phrase}' found in details")
    
    # Check content_rewrites suggested_content
    try:
        c.execute("""
            SELECT id, suggested_content FROM content_rewrites 
            WHERE audit_id=?
        """, (audit_id,))
        for rw_id, suggested in c.fetchall():
            if not suggested:
                continue
            suggested_lower = suggested.lower()
            for phrase in ALL_BANNED:
                if phrase in suggested_lower:
                    tag = 'AI_SLOP' if phrase in AI_SLOP_PHRASES else 'JARGON'
                    findings.append(f"DB Rewrite #{rw_id}: [{tag}] '{phrase}' found in suggested_content")
    except: pass

    # Check implementation_actions content plans and rewrite payloads
    try:
        c.execute("""
            SELECT id, action_family, suggested_text, replace_text, reason_why, source_signals_json
            FROM implementation_actions
            WHERE audit_id=?
              AND status NOT IN ('done','superseded')
        """, (audit_id,))
        for ia_id, action_family, suggested_text, replace_text, reason_why, source_signals_json in c.fetchall():
            hyperlink_only_passthrough = is_hyperlink_only_passthrough(
                action_family,
                suggested_text or '',
                replace_text or '',
            )
            blobs = [
                ('suggested_text', suggested_text or ''),
                ('replace_text', replace_text or ''),
                ('reason_why', reason_why or ''),
            ]
            if action_family == 'content_update_plan':
                blobs.append(('source_signals_json', source_signals_json or ''))
            for field_name, blob in blobs:
                if not blob:
                    continue
                blob_lower = blob.lower()
                for phrase in ALL_BANNED:
                    if phrase in blob_lower:
                        if hyperlink_only_passthrough and field_name in {'suggested_text', 'replace_text'}:
                            continue
                        tag = 'AI_SLOP' if phrase in AI_SLOP_PHRASES else 'JARGON'
                        findings.append(f"DB IA #{ia_id}: [{tag}] '{phrase}' found in {field_name} ({action_family})")
    except: pass

    conn.close()
    return findings

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('file', nargs='?', help='Implementation guide markdown file')
    parser.add_argument('--audit-id', type=int, help='Audit ID to check DB details and auto-resolve file')
    parser.add_argument('--db', default='data/rankings.db')
    args = parser.parse_args()
    
    # Auto-resolve file if audit_id provided but file missing
    if args.audit_id and not args.file:
        import sys
        import os
        sys.path.insert(0, os.path.dirname(__file__))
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
    
    file_findings = check_file(args.file)
    db_findings = []
    if args.audit_id:
        db_findings = check_db(args.audit_id, args.db)
    
    all_findings = file_findings + db_findings
    
    if all_findings:
        print(f"FAIL: {len(all_findings)} jargon/AI-slop instances found")
        for finding in all_findings:
            print(f"  \u2022 {finding}")
        raise SystemExit(1)
    else:
        print("PASS: No banned jargon or AI slop found")
        raise SystemExit(0)

if __name__ == '__main__':
    main()
