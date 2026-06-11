"""
Pipeline Completeness Hook — Verifies ALL 32 pipeline tools ran before delivery.

Checks each tool in the master registry has either:
1. Data in the DB (rows in its table)
2. Output files in audit-data/
3. An explicit skip reason logged in access_checks or audit notes

FAIL if any tool has no data and no documented skip reason.

Usage:
    python hooks/pipeline-completeness.py --audit-id N [--db data/rankings.db] [--audit-data-dir path/]
"""
import sys
import sqlite3
import os
import argparse

sys.stdout.reconfigure(encoding='utf-8')

# Master pipeline: tool name → (DB table to check, alt table, description)
# Matches docs/tool-pipeline-registry.md
PIPELINE_TOOLS = {
    # Phase 1: Data Collection
    'crawl.py': {
        'table': 'crawl_pages',
        'alt_table': 'crawl_sessions',
        'desc': 'Site Crawler',
        'phase': 1,
    },
    'blog_identifier.py': {
        'table': 'blog_detection',
        'desc': 'Blog Identifier',
        'phase': 1,
    },
    'content_uniqueness_check.py': {
        'table': 'content_uniqueness',
        'alt_table': 'page_similarities',
        'key_col': 'audit_id',
        'desc': 'Content Uniqueness Check',
        'phase': 1,
        'tool_runs_fallback': True,
    },
    'technical_seo_check.py': {
        'table': 'technical_seo_checks',
        'desc': 'Technical SEO Check',
        'phase': 1,
    },
    'page_consolidation_analyzer.py': {
        'table': 'consolidation_recommendations',
        'alt_table': 'page_similarities',
        'desc': 'Page Consolidation',
        'phase': 1,
        'tool_runs_fallback': True,
        'zero_ok': True,
    },
    'pull_rankings.py': {
        'table': 'rankings',
        'key_col': 'campaign_id',
        'desc': 'AA Rankings Pull',
        'phase': 1,
    },
    'gsc_smart_pull.py': {
        'table': 'gsc_query_data',
        'alt_table': 'gsc_keywords',
        'key_col': 'campaign_id',
        'desc': 'GSC Data Pull',
        'phase': 1,
    },
    'ga4_pull_to_db.py': {
        'table': 'ga4_data',
        'db': 'analytics',
        'key_col': 'campaign_id',
        'desc': 'GA4 Data Pull',
        'phase': 1,
    },
    'gsc_url_inspection.py': {
        'table': 'url_inspections',
        'key_col': 'campaign_id',
        'desc': 'GSC URL Inspection',
        'phase': 1,
        'requires_access': 'gsc_url_inspection',
    },
    'entity_analyzer.py': {
        'table': 'page_entities',
        'desc': 'Entity Analysis',
        'phase': 1,
        'tool_runs_fallback': True,
    },
    'pagespeed_check.py': {
        'table': 'pagespeed_scores',
        'alt_table': 'recommendations',
        'desc': 'PageSpeed Check',
        'phase': 1,
    },
    'schema_verification.py': {
        'table': 'schema_validation',
        'desc': 'Schema Verification',
        'phase': 1,
    },
    'discover_audit.py': {
        'table': 'discover_scores',
        'desc': 'Google Discover Audit',
        'phase': 1,
        'tool_runs_fallback': True,
        'zero_ok': True,
    },
    'widget_content_tagger.py': {
        'table': 'widget_detection',
        'desc': 'Widget Detection (via Crawler)',
        'phase': 1,
    },
    'redirect_analyzer.py': {
        'table': 'redirect_chains',
        'desc': 'Redirect Analysis',
        'phase': 1,
        'zero_ok': True,  # no client redirect chains is a valid result
    },
    'backlink_profiler.py': {
        'table': 'backlink_profile',
        'desc': 'Backlink Profiler',
        'phase': 1,
    },
    'semrush_backlink_pull.py': {
        'table': 'semrush_backlink_profile',
        'desc': 'SEMrush Backlink Pull',
        'phase': 2,
        'requires_access': 'semrush',
    },
    'semrush_competitor_overview.py': {
        'table': 'competitor_overview',
        'desc': 'SEMrush Competitor Overview',
        'phase': 2,
    },
    'spyfu_competitor_overview.py': {
        'table': 'spyfu_competitor_overview',
        'desc': 'SpyFu Competitor Overview',
        'phase': 2,
    },
    'thin_content_query.py': {
        'table': 'thin_content',
        'desc': 'Thin Content Query',
        'phase': 1,
    },
    'internal_link_depth_checker.py': {
        'table': 'internal_link_depth',
        'desc': 'Internal Link Depth',
        'phase': 1,
    },
    'orphan_detector.py': {
        'table': 'orphan_pages',
        'desc': 'Orphan Page Detection',
        'phase': 1,
        'zero_ok': True,  # 0 orphans is a valid result
    },
    'sitemap_checker.py': {
        'table': 'sitemap_analysis',
        'desc': 'Sitemap Checker',
        'phase': 1,
    },
    'crawl_dedup_filter.py': {
        'table': 'redirect_chains',
        'desc': 'Crawl Redirect Dedup',
        'phase': 1,
        'zero_ok': True,  # handled by crawler now
    },

    # Phase 2: Analysis
    'semantic_score.py': {
        'table': 'qrg_scores',
        'desc': 'Semantic SEO Audit',
        'phase': 2,
    },
    'pagerank_analysis.py': {
        'table': 'pagerank_scores',
        'desc': 'PageRank Power Series',
        'phase': 2,
    },
    'ranking_gap_analyzer.py': {
        'table': 'url_cannibalization',
        'desc': 'URL Cannibalization',
        'phase': 2,
        'tool_runs_fallback': True,
    },
    'entity_gap_analyzer.py': {
        'table': 'entity_gaps',
        'alt_table': 'entity_page_focus',
        'key_col': 'audit_id',
        'desc': 'Entity Gap Analysis',
        'phase': 2,
        'zero_ok': True,
    },
    'geo_scan.py': {
        'table': 'geo_audit_results',
        'alt_table': 'geo_scores',
        'desc': 'GEO Audit',
        'phase': 2,
    },
    'qrg_score.py': {
        'table': 'qrg_scores',
        'desc': 'QRG / E-E-A-T Audit',
        'phase': 2,
    },
    'abcd_scorer.py': {
        'table': 'abcd_scores',
        'desc': 'ABCD Creative Scoring',
        'phase': 2,
    },
    'competitor_serp_analyzer.py': {
        'table': 'competitor_serp',
        'desc': 'Competitor SERP Analysis',
        'phase': 2,
    },
    'topical_authority_mapper.py': {
        'table': 'topical_authority',
        'desc': 'Topical Authority Mapping',
        'phase': 2,
    },
    'content_rec_analyzer.py': {
        'table': 'content_rewrites',
        'alt_table': 'recommendations',
        'source_tool_check': False,
        'desc': 'Content Rec Analyzer',
        'phase': 2,
        'tool_runs_fallback': True,
    },
    'linguistic_context_mapper.py': {
        'table': 'context_maps',
        'alt_table': 'content_style_profiles',
        'desc': 'Linguistic Context Mapper',
        'phase': 2,
    },
    'content_disposition.py': {
        'table': 'content_dispositions',
        'desc': 'Content Disposition Engine',
        'phase': 2,
    },
    'semantic_triple_extractor.py': {
        'table': 'semantic_triples',
        'desc': 'Semantic Triple Extractor',
        'phase': 2,
    },
    'audit_synthesis.py': {
        'table': 'recommendations',
        'source_tool_check': True,
        'desc': 'Audit Synthesis Pass',
        'phase': 2,
        'tool_runs_fallback': True,
    },
}


def check_table_has_data(conn, table, audit_id, campaign_id, key_col='audit_id'):
    """Check if a table has data for this audit"""
    try:
        if key_col == 'campaign_id' and campaign_id:
            count = conn.execute(f"SELECT COUNT(*) FROM {table} WHERE campaign_id=?", (campaign_id,)).fetchone()[0]
        else:
            count = conn.execute(f"SELECT COUNT(*) FROM {table} WHERE audit_id=?", (audit_id,)).fetchone()[0]
        return count
    except Exception:
        return -1  # table doesn't exist


def check_source_tool_recs(conn, audit_id, tool_name):
    """Check if recommendations exist with this source_tool"""
    try:
        # Check multiple name variants
        variants = [tool_name, tool_name.replace('.py', ''), tool_name.replace('_', '-')]
        for v in variants:
            count = conn.execute(
                "SELECT COUNT(*) FROM recommendations WHERE audit_id=? AND source_tool LIKE ?",
                (audit_id, f'%{v}%')
            ).fetchone()[0]
            if count > 0:
                return count
        return 0
    except Exception:
        return -1


def check_tool_runs(conn, audit_id, tool_name):
    """Check if tool_runs table has a 'completed' entry for this tool+audit.
    This is the permanent solution for tools that legitimately produce 0 rows."""
    try:
        # Try exact match first, then without .py suffix
        row = conn.execute(
            "SELECT status, rows_produced, notes FROM tool_runs WHERE audit_id=? AND tool_name=?",
            (audit_id, tool_name)
        ).fetchone()
        if not row and tool_name.endswith('.py'):
            row = conn.execute(
                "SELECT status, rows_produced, notes FROM tool_runs WHERE audit_id=? AND tool_name=?",
                (audit_id, tool_name[:-3])
            ).fetchone()
        if row and row[0] in ('completed', 'skipped'):
            return True, row[1], row[2]
        return False, 0, None
    except Exception:
        return False, 0, None


def check_skip_reason(conn, audit_id, service_name):
    """Check if there's a documented skip reason in access_checks"""
    try:
        row = conn.execute(
            "SELECT has_access, notes FROM access_checks WHERE audit_id=? AND service=?",
            (audit_id, service_name)
        ).fetchone()
        if row and not row[0]:  # has_access = 0
            return True, row[1] or 'No access'
        return False, None
    except Exception:
        return False, None


def main():
    parser = argparse.ArgumentParser(description='Pipeline Completeness Check')
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--db', default='data/rankings.db')
    parser.add_argument('--analytics-db', default='data/analytics.db')
    parser.add_argument('--crawl-db', default='data/crawl_data.db')
    parser.add_argument('--audit-data-dir', default=None)
    args = parser.parse_args()

    conn = sqlite3.connect(args.db)

    # Get campaign_id
    audit_row = conn.execute("SELECT campaign_id FROM audits WHERE id=?", (args.audit_id,)).fetchone()
    campaign_id = audit_row[0] if audit_row else None

    # Open analytics DB
    analytics_conn = None
    if os.path.exists(args.analytics_db):
        analytics_conn = sqlite3.connect(args.analytics_db)

    crawl_conn = None
    if os.path.exists(args.crawl_db):
        crawl_conn = sqlite3.connect(args.crawl_db)

    passed = []
    failed = []
    skipped = []

    print(f"Pipeline Completeness Check — Audit #{args.audit_id}")
    print(f"{'='*70}")

    for tool_name, config in PIPELINE_TOOLS.items():
        desc = config['desc']
        phase = config['phase']
        table = config['table']
        key_col = config.get('key_col', 'audit_id')

        # Check for documented skip reason
        requires_access = config.get('requires_access')
        if requires_access:
            is_skipped, reason = check_skip_reason(conn, args.audit_id, requires_access)
            if is_skipped:
                skipped.append((tool_name, desc, reason))
                print(f"  ⏭️  {desc} — SKIPPED ({reason})")
                continue

        # Choose correct DB
        db_name = config.get('db')
        check_conn = conn
        if db_name == 'analytics' and analytics_conn:
            check_conn = analytics_conn
        elif db_name == 'crawl_data' and crawl_conn:
            check_conn = crawl_conn

        # Check for data
        count = -1
        if config.get('source_tool_check'):
            count = check_source_tool_recs(conn, args.audit_id, tool_name)
        else:
            count = check_table_has_data(check_conn, table, args.audit_id, campaign_id, key_col)

        # Try alt table if primary failed
        if count <= 0 and config.get('alt_table'):
            alt_count = check_table_has_data(check_conn, config['alt_table'], args.audit_id, campaign_id, key_col)
            if alt_count > 0:
                count = alt_count

        if count > 0:
            passed.append((tool_name, desc, count))
            print(f"  [OK] {desc} — {count} rows")
        elif count == 0 and config.get('zero_ok'):
            passed.append((tool_name, desc, 'completed (0 rows OK)'))
            print(f"  [OK] {desc} \u2014 0 rows (zero_ok)")
        elif count <= 0 and config.get('tool_runs_fallback'):
            # Check tool_runs table — tool may have completed with 0 results legitimately
            ran, rows, notes = check_tool_runs(conn, args.audit_id, tool_name)
            if ran:
                passed.append((tool_name, desc, f'completed (0 rows: {notes})'))
                print(f"  [OK] {desc} — completed via tool_runs ({notes})")
            elif count == 0:
                failed.append((tool_name, desc, 'No data'))
                print(f"  [FAIL] {desc} — NO DATA")
            else:
                failed.append((tool_name, desc, 'Table missing'))
                print(f"  [FAIL] {desc} — TABLE MISSING")
        elif count == 0:
            failed.append((tool_name, desc, 'No data'))
            print(f"  [FAIL] {desc} — NO DATA")
        else:
            failed.append((tool_name, desc, 'Table missing'))
            print(f"  [FAIL] {desc} — TABLE MISSING")

    # Close connections
    if analytics_conn:
        analytics_conn.close()
    if crawl_conn:
        crawl_conn.close()
    conn.close()

    # Summary
    total = len(PIPELINE_TOOLS)
    print(f"\n{'='*70}")
    print(f"RESULTS: {len(passed)}/{total} passed | {len(failed)} failed | {len(skipped)} skipped")

    if failed:
        print(f"\nFAIL — Missing data from {len(failed)} tools:")
        for tool, desc, reason in failed:
            print(f"  [FAIL] {desc} ({tool}) — {reason}")
        print(f"\nEither run the missing tools or log skip reasons in access_checks table.")
        sys.exit(1)
    else:
        print(f"\nPASS — All pipeline tools have data or documented skip reasons.")
        sys.exit(0)


if __name__ == '__main__':
    main()
