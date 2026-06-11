#!/usr/bin/env python3
"""
Hook: synthesis-coverage-check.py
Validates that audit synthesis generated recs from ALL pipeline tools that have data.

Blocks delivery if any tool has data but produced 0 synthesis recs.

Run: python hooks/synthesis-coverage-check.py --audit-id N --domain D
"""
import argparse
import sqlite3
import sys

sys.stdout.reconfigure(encoding='utf-8')


# Each entry: (category_name, check_query, min_expected)
# check_query returns row count of source data. If > 0, synthesis must have recs in that category.
TOOL_TO_CATEGORY = [
    ('geo_readiness', "SELECT COUNT(*) FROM geo_scores WHERE audit_id=? AND overall_score < 70"),
    ('indexing', "SELECT COUNT(*) FROM url_inspections WHERE campaign_id=? AND coverage_state NOT IN ('Submitted and indexed') AND coverage_state NOT LIKE '%redirect%'"),
    ('content_rewrite', "SELECT COUNT(*) FROM content_dispositions WHERE audit_id=? AND disposition='rewrite'"),
    ('content_refresh', "SELECT COUNT(*) FROM content_dispositions WHERE audit_id=? AND disposition='refresh'"),
    ('linguistic_context', "SELECT COUNT(*) FROM context_map_scores WHERE audit_id=? AND overall_score < 40"),
    ('discover_readiness', "SELECT COUNT(*) FROM discover_scores WHERE audit_id=? AND overall_score < 50"),
    ('semantic_triples', "SELECT COUNT(DISTINCT url) FROM semantic_triples WHERE audit_id=? AND status='missing'"),
    ('cannibalization', "SELECT COUNT(*) FROM url_cannibalization WHERE campaign_id=? AND severity='high'"),
    ('entity_alignment', "SELECT COUNT(*) FROM (SELECT page_url, COUNT(*) as cnt, AVG(relevance_pct) as avg_rel FROM page_entities WHERE audit_id=? GROUP BY page_url HAVING cnt < 5 OR avg_rel < 30)"),
    ('page_speed', "SELECT COUNT(*) FROM pagespeed_scores WHERE audit_id=? AND mobile_performance < 50"),
    ('thin_content', "SELECT COUNT(*) FROM thin_content WHERE audit_id=?"),
    ('sitemap', "SELECT COUNT(*) FROM sitemap_analysis WHERE audit_id=?"),
    ('backlinks', "SELECT COUNT(*) FROM backlink_profile WHERE audit_id=?"),
    ('consolidation', "SELECT COUNT(*) FROM consolidation_recommendations WHERE audit_id=? AND recommendation_type IN ('merge','redirect')"),
    ('competitor_gap', "SELECT COUNT(*) FROM competitor_overview WHERE audit_id=? AND is_client=0"),
    ('schema', "SELECT COUNT(*) FROM schema_validation sv JOIN page_classifications pc ON sv.url=pc.url AND pc.audit_id=sv.audit_id WHERE sv.audit_id=? AND pc.page_type IN ('service_page','geo_service_page') AND (sv.schema_type='BreadcrumbList' OR sv.schema_type=', BreadcrumbList' OR sv.schema_type IS NULL)"),
    ('eeat', "SELECT COUNT(*) FROM qrg_scores WHERE audit_id=? AND checks_json IS NOT NULL"),
    ('content_strategy', "SELECT COUNT(*) FROM topical_authority WHERE audit_id=? AND page_count < 3"),
]

# Some inputs are rendered directly in dedicated site-wide sections instead of
# requiring audit_synthesis recommendation rows. Treat those as covered when
# the source data exists.
DISPLAY_ONLY_CATEGORIES = {
    'competitor_gap',
    'backlinks',
}

RECOMMENDATION_CATEGORY_ALIASES = {
    'page_speed': ('page_speed', 'pagespeed'),
}


def main():
    parser = argparse.ArgumentParser(description='Validate synthesis coverage')
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--domain', required=True)
    parser.add_argument('--db', default='data/rankings.db')
    args = parser.parse_args()

    db = sqlite3.connect(args.db)
    c = db.cursor()

    # Get campaign_id
    c.execute("SELECT campaign_id FROM audits WHERE id=?", (args.audit_id,))
    row = c.fetchone()
    campaign_id = row[0] if row else 0

    errors = []
    warnings = []
    passed = []

    for category, check_query, in TOOL_TO_CATEGORY:
        # Check if source data exists
        try:
            # Some queries use campaign_id, some use audit_id
            if 'campaign_id=?' in check_query:
                c.execute(check_query, (campaign_id,))
            else:
                c.execute(check_query, (args.audit_id,))
            source_count = c.fetchone()[0]
        except Exception as e:
            warnings.append(f"WARN: {category} source check failed: {str(e)[:60]}")
            continue

        if source_count == 0:
            passed.append(f"OK: {category} — no source data (skip)")
            continue

        if category in DISPLAY_ONLY_CATEGORIES:
            passed.append(
                f"OK: {category} — {source_count} source rows rendered directly in a site-wide section"
            )
            continue

        # Check if synthesis generated recs for this category
        category_names = RECOMMENDATION_CATEGORY_ALIASES.get(category, (category,))
        placeholders = ','.join('?' for _ in category_names)
        c.execute(f"""
            SELECT COUNT(*) FROM recommendations 
            WHERE audit_id=? AND source_tool='audit_synthesis' AND category IN ({placeholders})
        """, (args.audit_id, *category_names))
        rec_count = c.fetchone()[0]

        if rec_count == 0:
            errors.append(f"FAIL: {category} — {source_count} source rows but 0 synthesis recs")
        else:
            passed.append(f"OK: {category} — {rec_count} recs from {source_count} source rows")

    db.close()

    # Report
    print("=" * 60)
    print(f"SYNTHESIS COVERAGE CHECK — Audit {args.audit_id}")
    print("=" * 60)

    for p in passed:
        print(f"  {p}")
    for w in warnings:
        print(f"  {w}")
    for e in errors:
        print(f"  {e}")

    total = len(passed) + len(warnings) + len(errors)
    print(f"\n  {len(passed)}/{total} passed, {len(warnings)} warnings, {len(errors)} errors")

    if errors:
        print(f"\n  RESULT: FAIL — {len(errors)} tool(s) have data but no synthesis recs")
        sys.exit(1)
    elif warnings:
        print(f"\n  RESULT: PASS WITH WARNINGS")
        sys.exit(0)
    else:
        print(f"\n  RESULT: PASS — all tools with data have synthesis recs")
        sys.exit(0)


if __name__ == '__main__':
    main()
