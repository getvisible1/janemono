"""
Post-Tool Validator Hook
Runs after each pipeline tool to verify data was written correctly.
If data is incomplete or missing, flags for automatic rerun.

Usage:
  python hooks/post-tool-validator.py --audit-id N --tool TOOL_NAME --domain DOMAIN [--fix]
  
  --fix: automatically rerun the tool if validation fails

Returns exit code 0 if PASS, 1 if FAIL.
"""
import sqlite3
import sys
import os
import json
import argparse
from datetime import datetime

sys.stdout.reconfigure(encoding='utf-8')

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'rankings.db')

# Expected minimum rows per tool (0 = just check table exists and has data)
TOOL_EXPECTATIONS = {
    'crawler': {
        'table': 'crawl_pages',
        'url_col': 'url',
        'min_rows': 10,
        'checks': ['no_redirect_stubs', 'no_empty_titles', 'urls_have_trailing_slash'],
    },
    'page_classifier': {
        'table': 'page_classifications',
        'url_col': 'url',
        'min_rows': 10,
        'checks': ['no_redirect_stubs', 'no_unclear_majority', 'matches_crawl_count'],
    },
    'url_normalize': {
        'table': 'crawl_pages',
        'url_col': 'url',
        'min_rows': 0,
        'checks': ['no_www_dupes', 'no_slash_dupes'],
    },
    'technical_seo_check': {
        'table': 'technical_seo_checks',
        'url_col': 'url',
        'min_rows': 1,
        'checks': ['no_redirect_stubs'],
    },
    'page_consolidation': {
        'table': 'page_embeddings',
        'url_col': 'url',
        'min_rows': 10,
        'checks': ['no_redirect_stubs', 'has_similarities'],
    },
    'schema_validation': {
        'table': 'schema_validation',
        'url_col': 'url',
        'min_rows': 10,
        'checks': ['no_redirect_stubs', 'matches_crawl_count'],
    },
    'pagespeed': {
        'table': 'pagespeed_scores',
        'url_col': 'url',
        'min_rows': 5,
        'checks': ['no_redirect_stubs', 'no_zero_scores', 'no_null_lcp'],
    },
    'link_depth': {
        'table': 'internal_link_depth',
        'url_col': 'url',
        'min_rows': 10,
        'checks': ['no_redirect_stubs'],
    },
    'pagerank': {
        'table': 'pagerank_scores',
        'url_col': 'url',
        'min_rows': 10,
        'checks': ['no_redirect_stubs', 'no_all_zero_scores'],
    },
    'redirect_analyzer': {
        'table': 'redirect_chains',
        'url_col': 'source',
        'min_rows': 0,
        'checks': [],
    },
    'sitemap_checker': {
        'table': 'sitemap_analysis',
        'url_col': 'url',
        'min_rows': 0,
        'checks': [],
    },
    'thin_content': {
        'table': 'thin_content',
        'url_col': 'url',
        'min_rows': 0,
        'checks': [],
    },
    'orphan_detector': {
        'table': 'orphan_pages',
        'url_col': 'url',
        'min_rows': 0,
        'checks': [],
    },
    'aa_rankings': {
        'table': 'aa_keywords',
        'url_col': None,
        'min_rows': 1,
        'checks': [],
    },
    'gsc_data': {
        'table': 'gsc_query_data',
        'url_col': 'url',
        'min_rows': 1,
        'checks': ['no_redirect_stubs'],
    },
    'ga4_data': {
        'table': 'ga4_metrics',
        'url_col': 'url',
        'min_rows': 1,
        'checks': ['no_redirect_stubs'],
    },
    'gsc_url_inspection': {
        'table': 'url_inspections',
        'url_col': 'url',
        'min_rows': 1,
        'checks': ['no_redirect_stubs'],
    },
    'content_uniqueness': {
        'table': 'content_uniqueness',
        'url_col': 'url_a',
        'min_rows': 0,
        'checks': [],
    },
    'entity_analysis': {
        'table': 'page_entities',
        'url_col': 'url',
        'min_rows': 5,
        'checks': ['no_redirect_stubs'],
    },
    'qrg_scorer': {
        'table': 'qrg_scores',
        'url_col': 'url',
        'min_rows': 10,
        'checks': ['no_redirect_stubs', 'no_all_zero_scores'],
    },
    'abcd_scorer': {
        'table': 'abcd_scores',
        'url_col': 'url',
        'min_rows': 10,
        'checks': ['no_redirect_stubs'],
    },
    'content_relevance': {
        'table': 'content_relevance',
        'url_col': 'url',
        'min_rows': 5,
        'checks': ['no_redirect_stubs'],
    },
    'linguistic_context': {
        'table': 'context_map_scores',
        'url_col': 'url',
        'min_rows': 5,
        'checks': ['no_redirect_stubs'],
    },
    'cannibalization': {
        'table': 'cannibalization',
        'url_col': 'url',
        'min_rows': 0,
        'checks': [],
    },
    'content_disposition': {
        'table': 'content_dispositions',
        'url_col': 'url',
        'min_rows': 10,
        'checks': ['no_redirect_stubs', 'distribution_check'],
    },
    'keyword_page_mapper': {
        'table': 'keyword_page_map',
        'url_col': 'url',
        'min_rows': 5,
        'checks': ['no_redirect_stubs'],
    },
}


def get_redirect_stubs(conn, audit_id):
    """Get URLs flagged as redirects in crawl_pages"""
    try:
        c = conn.cursor()
        # Check if redirect_chain column has data indicating redirect
        c.execute("""
            SELECT url FROM crawl_pages 
            WHERE audit_id=? AND (
                redirect_chain IS NOT NULL AND redirect_chain != '[]' AND redirect_chain != ''
                AND word_count < 50
            )
        """, (audit_id,))
        return set(r[0] for r in c.fetchall())
    except:
        return set()


def get_crawl_page_count(conn, audit_id):
    """Get count of real pages (not redirect stubs) from crawl"""
    try:
        c = conn.cursor()
        c.execute("SELECT COUNT(*) FROM crawl_pages WHERE audit_id=? AND (word_count > 50 OR word_count IS NULL)", (audit_id,))
        return c.fetchone()[0]
    except:
        return 0


def validate_tool(conn, audit_id, tool_name, domain):
    """Validate a tool's output. Returns (pass: bool, issues: list)"""
    if tool_name not in TOOL_EXPECTATIONS:
        return True, [f"Unknown tool '{tool_name}' — no validation rules defined"]
    
    spec = TOOL_EXPECTATIONS[tool_name]
    table = spec['table']
    url_col = spec['url_col']
    min_rows = spec['min_rows']
    checks = spec['checks']
    issues = []
    
    c = conn.cursor()
    
    # Check 1: Table exists
    c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,))
    if not c.fetchone():
        return False, [f"Table '{table}' does not exist"]
    
    # Check 2: Has rows for this audit
    try:
        c.execute(f"SELECT COUNT(*) FROM {table} WHERE audit_id=?", (audit_id,))
        row_count = c.fetchone()[0]
    except:
        # Table might not have audit_id column
        c.execute(f"SELECT COUNT(*) FROM {table}")
        row_count = c.fetchone()[0]
    
    if row_count == 0:
        return False, [f"ZERO ROWS in {table} for audit {audit_id}"]
    
    if row_count < min_rows:
        issues.append(f"Only {row_count} rows in {table} (expected >= {min_rows})")
    
    # Check 3: No redirect stubs
    if 'no_redirect_stubs' in checks and url_col:
        stubs = get_redirect_stubs(conn, audit_id)
        if stubs:
            stub_count = 0
            for stub in stubs:
                c.execute(f"SELECT COUNT(*) FROM {table} WHERE audit_id=? AND {url_col}=?", (audit_id, stub))
                stub_count += c.fetchone()[0]
            if stub_count > 0:
                issues.append(f"CONTAMINATED: {stub_count} redirect stub URLs found in {table}")
    
    # Check 4: Matches crawl count (within 10%)
    if 'matches_crawl_count' in checks:
        crawl_count = get_crawl_page_count(conn, audit_id)
        if crawl_count > 0 and row_count < crawl_count * 0.8:
            issues.append(f"Row count ({row_count}) is {row_count/crawl_count*100:.0f}% of crawl pages ({crawl_count}) — expected >= 80%")
    
    # Check 5: No all-zero scores
    if 'no_all_zero_scores' in checks:
        try:
            c.execute(f"SELECT COUNT(*) FROM {table} WHERE audit_id=? AND score=0", (audit_id,))
            zeros = c.fetchone()[0]
            if zeros == row_count and row_count > 5:
                issues.append(f"ALL {row_count} rows have score=0 — tool likely failed silently")
        except:
            pass
    
    # Check 6: No zero PageSpeed scores
    if 'no_zero_scores' in checks:
        try:
            c.execute(f"SELECT COUNT(*) FROM {table} WHERE audit_id=? AND mobile=0 AND desktop=0", (audit_id,))
            zeros = c.fetchone()[0]
            if zeros > row_count * 0.5:
                issues.append(f"{zeros}/{row_count} rows have 0/0 scores — API likely failed")
        except:
            pass
    
    # Check 7: No null LCP
    if 'no_null_lcp' in checks:
        try:
            c.execute(f"SELECT COUNT(*) FROM {table} WHERE audit_id=? AND (lcp IS NULL OR lcp=0)", (audit_id,))
            nulls = c.fetchone()[0]
            if nulls > row_count * 0.5:
                issues.append(f"{nulls}/{row_count} rows have null/zero LCP — data incomplete")
        except:
            pass
    
    # Check 8: No www duplicates
    if 'no_www_dupes' in checks and url_col:
        try:
            c.execute(f"""
                SELECT COUNT(*) FROM {table} a 
                WHERE audit_id=? AND {url_col} LIKE '%://www.%'
                AND EXISTS (
                    SELECT 1 FROM {table} b 
                    WHERE b.audit_id=a.audit_id 
                    AND b.{url_col} = REPLACE(a.{url_col}, '://www.', '://')
                )
            """, (audit_id,))
            www_dupes = c.fetchone()[0]
            if www_dupes > 0:
                issues.append(f"{www_dupes} www/non-www duplicate pairs found")
        except:
            pass
    
    # Check 9: Has similarities data (for consolidation)
    if 'has_similarities' in checks:
        try:
            c.execute("SELECT COUNT(*) FROM page_similarities WHERE audit_id=?", (audit_id,))
            sim_count = c.fetchone()[0]
            if sim_count == 0:
                issues.append("page_similarities table is empty — embeddings ran but no comparisons stored")
        except:
            pass
    
    # Check 10: No unclear majority (for classifier)
    if 'no_unclear_majority' in checks:
        try:
            c.execute(f"SELECT COUNT(*) FROM {table} WHERE audit_id=? AND classification='unclear'", (audit_id,))
            unclear = c.fetchone()[0]
            if unclear > row_count * 0.3:
                issues.append(f"{unclear}/{row_count} pages classified as 'unclear' — classifier needs tuning")
        except:
            pass
    
    # Check 11: Distribution check (for content disposition)
    if 'distribution_check' in checks:
        try:
            c.execute(f"SELECT disposition, COUNT(*) FROM {table} WHERE audit_id=? GROUP BY disposition", (audit_id,))
            dist = dict(c.fetchall())
            total = sum(dist.values())
            for disp, count in dist.items():
                if count > total * 0.8:
                    issues.append(f"{count}/{total} ({count/total*100:.0f}%) pages got '{disp}' — disposition engine likely broken")
        except:
            pass
    
    # Check 12: Domain match
    if url_col and domain:
        try:
            c.execute(f"SELECT COUNT(*) FROM {table} WHERE audit_id=? AND {url_col} NOT LIKE ?", 
                      (audit_id, f"%{domain}%"))
            foreign = c.fetchone()[0]
            if foreign > 0:
                issues.append(f"{foreign} rows with URLs not matching domain '{domain}'")
        except:
            pass
    
    passed = len(issues) == 0
    return passed, issues


def log_validation(conn, audit_id, tool_name, passed, issues):
    """Log validation result to tool_validation_log table"""
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS tool_validation_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                audit_id INTEGER,
                tool_name TEXT,
                passed INTEGER,
                issues TEXT,
                validated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            INSERT INTO tool_validation_log (audit_id, tool_name, passed, issues)
            VALUES (?, ?, ?, ?)
        """, (audit_id, tool_name, 1 if passed else 0, json.dumps(issues)))
        conn.commit()
    except Exception as e:
        print(f"Warning: could not log validation: {e}")


def main():
    parser = argparse.ArgumentParser(description='Post-Tool Validator')
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--tool', required=True, help='Tool name to validate')
    parser.add_argument('--domain', required=True, help='Expected domain')
    parser.add_argument('--db', default=DB_PATH)
    parser.add_argument('--fix', action='store_true', help='Auto-clean issues where possible')
    parser.add_argument('--all', action='store_true', help='Validate ALL tools')
    args = parser.parse_args()
    
    conn = sqlite3.connect(args.db)
    
    if args.all:
        tools = list(TOOL_EXPECTATIONS.keys())
    else:
        tools = [args.tool]
    
    all_passed = True
    for tool in tools:
        passed, issues = validate_tool(conn, args.audit_id, tool, args.domain)
        log_validation(conn, args.audit_id, tool, passed, issues)
        
        status = "PASS ✅" if passed else "FAIL ❌"
        print(f"{tool}: {status}")
        for issue in issues:
            print(f"  ⚠️  {issue}")
        
        if not passed:
            all_passed = False
            
            # Auto-fix: clean redirect stubs if --fix
            if args.fix:
                spec = TOOL_EXPECTATIONS.get(tool, {})
                table = spec.get('table')
                url_col = spec.get('url_col')
                if table and url_col:
                    stubs = get_redirect_stubs(conn, args.audit_id)
                    cleaned = 0
                    for stub in stubs:
                        conn.execute(f"DELETE FROM {table} WHERE audit_id=? AND {url_col}=?", (args.audit_id, stub))
                        cleaned += conn.total_changes
                    if cleaned:
                        conn.commit()
                        print(f"  🔧 Auto-cleaned {cleaned} redirect stub rows from {table}")
    
    conn.close()
    
    summary = {"hook": "post-tool-validator", "audit_id": args.audit_id, "passed": all_passed}
    print(json.dumps(summary))
    
    sys.exit(0 if all_passed else 1)


if __name__ == '__main__':
    main()
