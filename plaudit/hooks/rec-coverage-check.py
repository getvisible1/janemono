#!/usr/bin/env python3
"""
Rec Coverage Check — Ensures every data table with results has matching recs.
========================================================================
The pipeline-completeness hook checks tools RAN. This hook checks the data
actually became ACTIONABLE RECS. Catches the "data exists but no recs" gap.

Run: python hooks/rec-coverage-check.py --audit-id 37 [--db data/rankings.db]
"""
import sqlite3, sys, argparse
sys.stdout.reconfigure(encoding='utf-8')

# Map: data table → expected rec source_tool(s) that should exist
# If the data table has rows, at least one of these source_tools must have recs
DATA_TO_RECS = {
    'content_rewrites': {
        'source_tools': ['content_rewrite', 'rewrite_generator', 'semantic_analysis'],
        'desc': 'Content rewrites (opening paras, section rewrites)',
        'min_ratio': 0.1,  # at least 10% of data rows should become recs
    },
    'schema_validation': {
        'source_tools': ['schema_analysis', 'technical_seo_check'],
        'desc': 'Schema markup issues',
        'min_ratio': 0.05,
        'filter': "AND (result='fail' OR result='missing' OR result='error' OR has_schema=0)",
    },
    'url_cannibalization': {
        'source_tools': ['cannibalization_analysis', 'cannibalization'],
        'desc': 'Keyword cannibalization',
        'min_ratio': 0.001,  # 10K+ rows but many are low-confidence
    },
    'entity_gaps': {
        'source_tools': ['entity_analysis', 'semantic_analysis', 'semantic_seo_audit'],
        'desc': 'Entity gap analysis',
        'min_ratio': 0.5,
    },
    'geo_scores': {
        'source_tools': ['geo_readiness', 'geo_analysis'],
        'desc': 'GEO/AI search readiness',
        'min_ratio': 0.1,
    },
    'context_map_scores': {
        'source_tools': ['linguistic_context', 'context_mapping'],
        'desc': 'Linguistic context mapping',
        'min_ratio': 0.1,
    },
    'qrg_scores': {
        'source_tools': ['qrg_scoring'],
        'desc': 'Quality Rater Guidelines scoring',
        'min_ratio': 0.05,
    },
    'abcd_scores': {
        'source_tools': ['abcd_scoring'],
        'desc': 'ABCD creative effectiveness',
        'min_ratio': 0.05,
    },
    'pagespeed_scores': {
        'source_tools': ['pagespeed_analysis'],
        'desc': 'PageSpeed / Core Web Vitals',
        'min_ratio': 0.1,
    },
    'internal_link_depth': {
        'source_tools': ['link_depth_analysis', 'internal_link_analysis', 'interlink_analysis'],
        'desc': 'Internal link depth / orphans',
        'min_ratio': 0.01,
    },
    'content_dispositions': {
        'source_tools': ['content_disposition_analysis'],
        'desc': 'Content dispositions (keep/refresh/merge/prune)',
        'min_ratio': 0.1,
        'filter': "AND disposition NOT IN ('keep', 'KEEP')",
    },
    'thin_content': {
        'source_tools': ['thin_content_analysis', 'technical_seo_check'],
        'desc': 'Thin content pages',
        'min_ratio': 0.5,
    },
    'redirect_chains': {
        'source_tools': ['redirect_analysis'],
        'desc': 'Redirect chains',
        'min_ratio': 0.1,
    },
    'discover_scores': {
        'source_tools': ['discover_analysis'],
        'desc': 'Google Discover readiness',
        'min_ratio': 0.05,
    },
}

# Checks that specific rec types exist regardless of data tables
MANDATORY_REC_CHECKS = {
    'h1_rewrites': {
        'desc': 'H1 rewrites with SPECIFIC replacement text (not vague instructions)',
        'query': """SELECT COUNT(*) FROM recommendations 
            WHERE audit_id=? AND status='pending' 
            AND (source_tool='h1_analysis' OR source_tool='h1_h2_rewriter')
            AND details LIKE '%SUGGESTED:%'
            AND details NOT LIKE '%Shorten to under%'
            AND details NOT LIKE '%keep primary keyword%'""",
        'alt_query': """SELECT COUNT(*) FROM recommendations 
            WHERE audit_id=? AND status='pending' 
            AND source_tool='h1_analysis'""",
        'min_count': 5,
        'severity': 'CRITICAL',
    },
    'homepage_recs': {
        'desc': 'Homepage has recs from at least 5 different tools',
        'query': """SELECT COUNT(DISTINCT source_tool) FROM recommendations 
            WHERE audit_id=? AND status='pending' 
            AND (
                (page_url LIKE 'https://%/' AND page_url NOT LIKE 'https://%/%/%')
                OR (page_url LIKE 'https://%' AND page_url NOT LIKE 'https://%/%')
            )""",
        'min_count': 5,
        'severity': 'CRITICAL',
    },
    'backlink_data': {
        'desc': 'Backlink profile has REAL data from SEMrush/SpyFu (not AA placeholder)',
        'query': """SELECT COUNT(*) FROM recommendations 
            WHERE audit_id=? AND status='pending' 
            AND source_tool='backlink_analysis'
            AND details NOT LIKE '%no data%' AND details NOT LIKE '%returned no%'
            AND details NOT LIKE '%AA API returned%'
            AND (details LIKE '%Referring Domains:%' OR details LIKE '%referring_domains%')""",
        'min_count': 1,
        'severity': 'CRITICAL',
    },
    'backlink_numbers': {
        'desc': 'Backlink profile table has actual numbers (referring_domains > 0 or total_backlinks > 0)',
        'query': """SELECT COUNT(*) FROM backlink_profile
            WHERE audit_id=? AND (referring_domains > 0 OR total_backlinks > 0)""",
        'min_count': 1,
        'severity': 'CRITICAL',
    },
    'semantic_rewrites': {
        'desc': 'Semantic rewrites exist with REPLACE WITH text',
        'query': """SELECT COUNT(*) FROM recommendations 
            WHERE audit_id=? AND status='pending' 
            AND source_tool='semantic_analysis'
            AND details LIKE '%REPLACE WITH%'""",
        'alt_query': """SELECT COUNT(*) FROM implementation_actions
            WHERE audit_id=? AND action_family='semantic_triple_add'
            AND suggested_text IS NOT NULL AND TRIM(suggested_text) != ''""",
        'min_count': 10,
        'severity': 'CRITICAL',
    },
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--db', default='data/rankings.db')
    parser.add_argument('--verbose', action='store_true')
    args = parser.parse_args()

    conn = sqlite3.connect(args.db)
    c = conn.cursor()
    
    failures = []
    warnings = []
    passes = 0
    
    print(f"=== REC COVERAGE CHECK — Audit {args.audit_id} ===\n")
    
    # Check 1: Data table → rec coverage
    print("--- Data-to-Rec Coverage ---")
    for table, config in DATA_TO_RECS.items():
        try:
            # Count data rows
            filter_clause = config.get('filter', '')
            c.execute(f"SELECT COUNT(*) FROM [{table}] WHERE audit_id=? {filter_clause}", (args.audit_id,))
            data_count = c.fetchone()[0]
        except:
            if args.verbose:
                print(f"  ⚪ {table}: table doesn't exist (skipped)")
            continue
        
        if data_count == 0:
            if args.verbose:
                print(f"  ⚪ {table}: 0 data rows (skipped)")
            continue
        
        # Count matching recs
        tools_str = ','.join(f"'{t}'" for t in config['source_tools'])
        c.execute(f"""SELECT COUNT(*) FROM recommendations 
            WHERE audit_id=? AND status='pending' AND source_tool IN ({tools_str})""", 
            (args.audit_id,))
        rec_count = c.fetchone()[0]
        
        ratio = rec_count / data_count if data_count > 0 else 0
        min_ratio = config['min_ratio']
        
        if rec_count == 0:
            msg = f"❌ {config['desc']}: {data_count} data rows → 0 recs (expected ≥{int(data_count * min_ratio)})"
            failures.append(msg)
            print(f"  {msg}")
        elif ratio < min_ratio:
            msg = f"⚠️  {config['desc']}: {data_count} data rows → {rec_count} recs ({ratio:.1%}, expected ≥{min_ratio:.0%})"
            warnings.append(msg)
            print(f"  {msg}")
        else:
            passes += 1
            if args.verbose:
                print(f"  ✅ {config['desc']}: {data_count} data → {rec_count} recs ({ratio:.1%})")
    
    # Check 2: Mandatory rec types
    print("\n--- Mandatory Rec Checks ---")
    for check_name, config in MANDATORY_REC_CHECKS.items():
        c.execute(config['query'], (args.audit_id,))
        count = c.fetchone()[0]
        
        if count < config['min_count']:
            # Try alt query if exists
            alt_count = None
            if 'alt_query' in config:
                c.execute(config['alt_query'], (args.audit_id,))
                alt_count = c.fetchone()[0]
            
            severity = config.get('severity', 'HIGH')
            msg = f"❌ [{severity}] {config['desc']}: {count} found (need ≥{config['min_count']})"
            if alt_count is not None:
                msg += f" [{alt_count} total H1 recs exist but lack specific text]"
            failures.append(msg)
            print(f"  {msg}")
        else:
            passes += 1
            if args.verbose:
                print(f"  ✅ {config['desc']}: {count} found")
    
    # Summary
    print(f"\n{'='*60}")
    print(f"RESULTS: {passes} passed, {len(warnings)} warnings, {len(failures)} failures")
    
    if failures:
        print(f"\nFAIL: {len(failures)} coverage gaps found:")
        for f in failures:
            print(f"  {f}")
        print("\nThese data tables have analysis results but no actionable recs.")
        print("Fix: Add/fix generate_X_recs() in audit_pipeline.py for each gap.")
        sys.exit(1)
    elif warnings:
        print(f"\nWARN: {len(warnings)} low-coverage tools (may be OK)")
        for w in warnings:
            print(f"  {w}")
        sys.exit(0)
    else:
        print("\nPASS: All data tables have matching recs")
        sys.exit(0)

    conn.close()

if __name__ == '__main__':
    main()
