"""
Hook: source-completeness.py
Compare tools from DB + audit-data files against Sources section in the doc.
FAIL if any tool is missing from Sources.
"""
import sys
import os
import re
import sqlite3
import argparse

sys.stdout.reconfigure(encoding='utf-8')

AUDIT_DATA_FILE_PATTERNS = {
    '-pagerank.json': 'pagerank_analysis.py',
    '-pagespeed.json': 'pagespeed_check.py',
    '-qrg.json': 'qrg_scorer.py',
    '-geo': 'geo_scan.py',
    '_geo_': 'geo_scan.py',
    '-entities.json': 'entity_analyzer.py',
    '-entity-graph.json': 'entity_analyzer.py',
    'blog_detection.json': 'blog_identifier.py',
    '-discover.json': 'discover_audit.py',
    'content-recommendations': 'content_analysis.py',
    'validation-results.json': 'schema_validation.py',
    'abcd': 'abcd_creative_score.py',
}

def normalize_tool_name(tool):
    """Normalize source tool names so `geo_scan` and `geo_scan.py` compare equal."""
    return re.sub(r'\.py$', '', str(tool or '').strip())

def get_expected_tools(audit_id, db_path, audit_data_dir):
    """Get all tools that should be in Sources"""
    tools = set()
    
    # From DB
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    c.execute("SELECT DISTINCT source_tool FROM recommendations WHERE audit_id=?", (audit_id,))
    for row in c.fetchall():
        if row[0]:
            tools.add(normalize_tool_name(row[0]))
    conn.close()
    
    # From audit-data files
    if audit_data_dir and os.path.isdir(audit_data_dir):
        for filename in os.listdir(audit_data_dir):
            fname_lower = filename.lower()
            for pattern, tool_name in AUDIT_DATA_FILE_PATTERNS.items():
                if pattern.lower() in fname_lower:
                    tools.add(normalize_tool_name(tool_name))
                    break
    
    return tools

def get_listed_tools(filepath):
    """Extract tool names from the Sources section of the doc"""
    tools = set()
    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()
    
    in_sources = False
    for line in content.split('\n'):
        if line.startswith('## Sources') or line.startswith('## Data Sources'):
            in_sources = True
            continue
        if line.startswith('## ') and in_sources:
            break
        if in_sources and line.strip():
            # Match patterns like:
            # [1] tool_name.py — description
            # 1. tool_name (table: 123 rows)
            # - tool_name — description
            match = re.match(r'(?:\[\d+\]|\d+\.|[-*])\s+(\S+)', line)
            if match:
                tool = match.group(1).rstrip('(').rstrip(',')
                # Strip common suffixes to get base tool name
                tools.add(normalize_tool_name(tool))
    
    return tools

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('file', nargs='?', help='Implementation guide markdown file')
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--audit-data-dir', help='Audit data directory')
    parser.add_argument('--db', default='data/rankings.db')
    args = parser.parse_args()
    
    # Auto-resolve paths if audit_id provided but paths missing
    if not args.file or not args.audit_data_dir:
        sys.path.insert(0, os.path.dirname(__file__))
        from audit_resolver import resolve_audit_paths
        
        try:
            paths = resolve_audit_paths(args.audit_id, args.db)
            if not args.file:
                args.file = paths['guide_path']
            if not args.audit_data_dir:
                args.audit_data_dir = paths['audit_data_dir']
            print(f"[AUTO-RESOLVE] Audit {args.audit_id}: file={args.file}, audit_data_dir={args.audit_data_dir}")
        except Exception as e:
            print(f"ERROR: Could not auto-resolve paths for audit {args.audit_id}: {e}")
            sys.exit(1)
    
    if not args.file:
        parser.error("file is required (or provide --audit-id for auto-resolve)")
    if not args.audit_data_dir:
        parser.error("--audit-data-dir is required (or provide --audit-id for auto-resolve)")
    
    if not args.audit_data_dir and args.file:
        doc_dir = os.path.dirname(args.file)
        if doc_dir and os.path.isdir(doc_dir):
            args.audit_data_dir = doc_dir

    expected = get_expected_tools(args.audit_id, args.db, args.audit_data_dir)
    listed = get_listed_tools(args.file)
    
    missing = expected - listed
    
    if missing:
        print(f"FAIL: {len(missing)} tools missing from Sources section")
        for t in sorted(missing):
            print(f"  • {t}")
        print(f"\nExpected: {sorted(expected)}")
        print(f"Listed: {sorted(listed)}")
        sys.exit(1)
    else:
        print(f"PASS: All {len(expected)} source tools listed ({len(listed)} in doc)")
        sys.exit(0)

if __name__ == '__main__':
    main()
