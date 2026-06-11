# HOOK MAINTENANCE RULE: When adding/modifying audit tools,
# check if this hook's checks need updating.
# Last reviewed: 2026-03-23

"""
Audit Checklist Hook
=====================
Verifies all required sections are present in an implementation guide before delivery.
Updated for current audit pipeline sections (March 23, 2026).

Usage:
    python hooks/audit-checklist.py --audit-file path/to/guide.md

Returns exit 0 if all sections found, exit 1 with missing sections listed.
"""

import sys

sys.stdout.reconfigure(encoding='utf-8')
import re
import argparse

# Based on tools/generate_implementation_guide.py current sections
REQUIRED_SECTIONS = [
    {"name": "Technical SEO", "patterns": [r"technical\s+seo", r"technical.*issue", r"meta\s+title", r"meta\s+description"]},
    {"name": "Per-Page Recommendations", "patterns": [r"per.page.*recommend", r"page.by.page.*task", r"implementation.*task", r"find\s+this\s+text", r"db\s+id"]},
    {"name": "Internal Linking / PageRank", "patterns": [r"internal\s+link", r"pagerank", r"link\s+equity", r"dangling\s+page"]},
    {"name": "Summary Checklist", "patterns": [r"summary\s+checklist", r"implementation\s+checklist", r"total.*time", r"analysis\s+summary", r"db.*task"]},
]

# Optional sections (warn if missing, but don't fail)
OPTIONAL_SECTIONS = [
    {"name": "Content Disposition Summary", "patterns": [r"content\s+disposition\s+summary", r"keep.*refresh.*rewrite.*merge.*prune"]},
    {"name": "Content Uniqueness Warnings", "patterns": [r"content\s+uniqueness", r"duplicate.*pair", r"near.duplicate"]},
    {"name": "Blog Consolidation", "patterns": [r"blog\s+consolidation", r"merge.*recommendation", r"blog.*merge"]},
    {"name": "Unified Gap Analysis", "patterns": [r"unified\s+gap", r"concept.*gap", r"modifier.*gap", r"knowledge\s+graph.*connectivity"]},
    {"name": "Semantic SEO Findings", "patterns": [r"semantic\s+seo", r"heading.*quality", r"triple.*coverage", r"semantic.*score"]},
    {"name": "QRG / E-E-A-T Scores", "patterns": [r"qrg.*score", r"e.e.a.t", r"quality.*rating", r"trust.*signal"]},
    {"name": "GEO Audit Results", "patterns": [r"geo\s+audit", r"ai.*readiness", r"discover.*score"]},
    {"name": "Keyword-to-Page Mapping", "patterns": [r"keyword.*(page|mapping|map)", r"page.*keyword.*map", r"keyword.*assignment"]},
    {"name": "Ranking Gap Analysis", "patterns": [r"ranking.*gap", r"not.ranking.*keyword", r"cannibalization", r"keyword.*steal"]},
]

def check_audit(audit_file):
    with open(audit_file, "r", encoding="utf-8") as f:
        content = f.read().lower()
    
    print(f"[CHECK] Implementation Guide Checklist Verification")
    print(f"   File: {audit_file}")
    print(f"   Length: {len(content):,} chars")
    print(f"{'='*60}")
    
    missing_required = []
    missing_optional = []
    found_required = []
    found_optional = []
    
    # Check required sections
    for section in REQUIRED_SECTIONS:
        section_found = False
        for pattern in section["patterns"]:
            if re.search(pattern, content, re.IGNORECASE):
                section_found = True
                break
        
        if section_found:
            found_required.append(section["name"])
        else:
            missing_required.append(section["name"])
    
    # Check optional sections
    for section in OPTIONAL_SECTIONS:
        section_found = False
        for pattern in section["patterns"]:
            if re.search(pattern, content, re.IGNORECASE):
                section_found = True
                break
        
        if section_found:
            found_optional.append(section["name"])
        else:
            missing_optional.append(section["name"])
    
    # Print results
    print(f"[PASS] REQUIRED SECTIONS FOUND ({len(found_required)}/{len(REQUIRED_SECTIONS)}):")
    for section in found_required:
        print(f"   * {section}")
    
    if found_optional:
        print(f"\n[PASS] OPTIONAL SECTIONS FOUND ({len(found_optional)}/{len(OPTIONAL_SECTIONS)}):")
        for section in found_optional:
            print(f"   * {section}")
    
    if missing_required:
        print(f"\n[FAIL] MISSING REQUIRED SECTIONS ({len(missing_required)}):")
        for section in missing_required:
            print(f"   * {section}")
    
    if missing_optional:
        print(f"\n[WARN] MISSING OPTIONAL SECTIONS ({len(missing_optional)}):")
        for section in missing_optional:
            print(f"   * {section}")
        print(f"\n   Note: These sections may be missing due to data availability")
        print(f"   (e.g., no GEO audit data, no blog consolidation needed)")
    
    print(f"\n{'='*60}")
    
    if missing_required:
        print(f"[FAIL] AUDIT FAILED: {len(missing_required)} required section(s) missing")
        return False
    else:
        print(f"[PASS] AUDIT PASSED: All {len(REQUIRED_SECTIONS)} required sections present")
        if missing_optional:
            print(f"   Warning: {len(missing_optional)} optional sections could be added if data is available")
        return True

def main():
    parser = argparse.ArgumentParser(description="Verify implementation guide has all required sections")
    parser.add_argument("--audit-file", help="Path to implementation guide markdown file")
    parser.add_argument("--audit-id", type=int, help="Audit ID for auto-resolve guide path")
    parser.add_argument("--db", default="data/rankings.db", help="Database path")
    args = parser.parse_args()
    
    # Auto-resolve paths if audit_id provided but audit_file missing
    if args.audit_id and not args.audit_file:
        import os as _os
        sys.path.insert(0, _os.path.dirname(__file__))
        from audit_resolver import resolve_audit_paths
        
        try:
            paths = resolve_audit_paths(args.audit_id, args.db)
            args.audit_file = paths['guide_path']
            print(f"[AUTO-RESOLVE] Audit {args.audit_id}: audit_file={args.audit_file}")
        except Exception as e:
            print(f"ERROR: Could not auto-resolve paths for audit {args.audit_id}: {e}")
            sys.exit(1)
    
    if not args.audit_file:
        parser.error("--audit-file is required (or provide --audit-id for auto-resolve)")
    
    try:
        success = check_audit(args.audit_file)
        sys.exit(0 if success else 1)
    except Exception as e:
        print(f"[ERROR] {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()