#!/usr/bin/env python3
"""
Block implementation-doc delivery when SW-1 competitor overview would render empty.

Intent:
- Future Lobster/Otter runs should fail before regeneration if competitor_overview
  was never populated for the audit.
- Delivery hooks should also fail if someone bypasses the pre-generation gate.
"""

import argparse
import sqlite3
import sys

sys.stdout.reconfigure(encoding='utf-8')


def parse_args():
    p = argparse.ArgumentParser(description='Require competitor overview data for implementation docs')
    p.add_argument('--audit-id', type=int, required=True)
    p.add_argument('--domain', default='')
    p.add_argument('--db', default='data/rankings.db')
    p.add_argument(
        '--min-competitors',
        type=int,
        default=3,
        help='Minimum real competitor rows required per competitor source. Default: 3',
    )
    return p.parse_args()


def scalar(cur, query, params):
    cur.execute(query, params)
    row = cur.fetchone()
    return row[0] if row else 0


def has_documented_unavailable(cur, audit_id: int, service: str) -> bool:
    return bool(scalar(
        cur,
        """SELECT COUNT(*) FROM access_checks
           WHERE audit_id = ?
             AND service = ?
             AND has_access = 0
             AND COALESCE(notes, '') <> ''""",
        (audit_id, service),
    ))


def main():
    args = parse_args()
    conn = sqlite3.connect(args.db)
    cur = conn.cursor()
    semrush_unavailable = has_documented_unavailable(cur, args.audit_id, 'semrush_competitor_overview')

    total_rows = scalar(
        cur,
        'SELECT COUNT(*) FROM competitor_overview WHERE audit_id = ?',
        (args.audit_id,),
    )
    client_rows = scalar(
        cur,
        'SELECT COUNT(*) FROM competitor_overview WHERE audit_id = ? AND is_client = 1',
        (args.audit_id,),
    )
    competitor_rows = scalar(
        cur,
        'SELECT COUNT(*) FROM competitor_overview WHERE audit_id = ? AND COALESCE(is_client, 0) = 0',
        (args.audit_id,),
    )
    semrush_valid_client_metric_rows = scalar(
        cur,
        """SELECT COUNT(*) FROM competitor_overview
           WHERE audit_id = ? AND is_client = 1
           AND (
               COALESCE(authority_score, 0) > 0
               OR COALESCE(organic_keywords, 0) > 0
               OR COALESCE(organic_traffic, 0) > 0
               OR COALESCE(backlinks, 0) > 0
               OR COALESCE(referring_domains, 0) > 0
           )""",
        (args.audit_id,),
    )
    semrush_valid_competitor_metric_rows = scalar(
        cur,
        """SELECT COUNT(*) FROM competitor_overview
           WHERE audit_id = ? AND COALESCE(is_client, 0) = 0
           AND (
               COALESCE(authority_score, 0) > 0
               OR COALESCE(organic_keywords, 0) > 0
               OR COALESCE(organic_traffic, 0) > 0
               OR COALESCE(backlinks, 0) > 0
               OR COALESCE(referring_domains, 0) > 0
           )""",
        (args.audit_id,),
    )
    try:
        spyfu_total_rows = scalar(
            cur,
            'SELECT COUNT(*) FROM spyfu_competitor_overview WHERE audit_id = ?',
            (args.audit_id,),
        )
        spyfu_client_rows = scalar(
            cur,
            'SELECT COUNT(*) FROM spyfu_competitor_overview WHERE audit_id = ? AND is_client = 1',
            (args.audit_id,),
        )
        spyfu_competitor_rows = scalar(
            cur,
            'SELECT COUNT(*) FROM spyfu_competitor_overview WHERE audit_id = ? AND COALESCE(is_client, 0) = 0',
            (args.audit_id,),
        )
        spyfu_manual_rows = scalar(
            cur,
            """SELECT COUNT(*) FROM spyfu_competitor_overview
               WHERE audit_id = ?
               AND COALESCE(source_url, '') NOT LIKE '[URL_REDACTED]'""",
            (args.audit_id,),
        )
        spyfu_valid_client_rows = scalar(
            cur,
            """SELECT COUNT(*) FROM spyfu_competitor_overview
               WHERE audit_id = ? AND is_client = 1
               AND COALESCE(source_url, '') LIKE '[URL_REDACTED]'""",
            (args.audit_id,),
        )
        spyfu_valid_competitor_metric_rows = scalar(
            cur,
            """SELECT COUNT(*) FROM spyfu_competitor_overview
               WHERE audit_id = ? AND COALESCE(is_client, 0) = 0
               AND COALESCE(source_url, '') LIKE '[URL_REDACTED]'
               AND (
                   COALESCE(organic_keywords, 0) > 0
                   OR COALESCE(estimated_monthly_seo_clicks, 0) > 0
                   OR COALESCE(paid_keywords, 0) > 0
               )""",
            (args.audit_id,),
        )
    except sqlite3.OperationalError:
        spyfu_total_rows = spyfu_client_rows = spyfu_competitor_rows = 0
        spyfu_manual_rows = spyfu_valid_client_rows = spyfu_valid_competitor_metric_rows = 0
    serp_rows = scalar(
        cur,
        'SELECT COUNT(*) FROM competitor_serp WHERE audit_id = ?',
        (args.audit_id,),
    )
    serp_placeholder_rows = scalar(
        cur,
        """SELECT COUNT(*) FROM competitor_serp
           WHERE audit_id = ?
           AND (
               COALESCE(keyword_group, '') IN ('serp_no_results', 'no_keywords')
               OR COALESCE(target_keyword, '') IN ('SERP_ANALYSIS_FAILED', 'NO_TARGET_KEYWORDS')
               OR COALESCE(competitor_domain, '') IN ('Manual SERP analysis recommended', 'Manual keyword research needed')
               OR COALESCE(competitor_url, '') IN ('Could not retrieve SERP data', 'No target keywords found in rankings data')
           )""",
        (args.audit_id,),
    )
    serp_real_rows = scalar(
        cur,
        """SELECT COUNT(*) FROM competitor_serp
           WHERE audit_id = ?
           AND COALESCE(position, 0) > 0
           AND COALESCE(competitor_domain, '') NOT IN ('', 'Manual SERP analysis recommended', 'Manual keyword research needed')
           AND COALESCE(competitor_url, '') NOT IN ('', 'Could not retrieve SERP data', 'No target keywords found in rankings data')""",
        (args.audit_id,),
    )
    conn.close()

    print(f'[COMPETITOR-DATA-REQUIRED] Audit {args.audit_id} | Domain: {args.domain or "(unknown)"}')
    print(f'  SEMrush competitor_overview rows: {total_rows}')
    print(f'  SEMrush client rows: {client_rows}')
    print(f'  SEMrush competitor rows: {competitor_rows}')
    print(f'  SEMrush valid client rows with metrics: {semrush_valid_client_metric_rows}')
    print(f'  SEMrush valid competitor rows with metrics: {semrush_valid_competitor_metric_rows}')
    if semrush_unavailable:
        print('  SEMrush unavailable: documented in access_checks; requiring SpyFu + real SERP fallback.')
    print(f'  SpyFu competitor_overview rows: {spyfu_total_rows}')
    print(f'  SpyFu client rows: {spyfu_client_rows}')
    print(f'  SpyFu competitor rows: {spyfu_competitor_rows}')
    print(f'  SpyFu manual/fallback rows: {spyfu_manual_rows}')
    print(f'  SpyFu valid client rows: {spyfu_valid_client_rows}')
    print(f'  SpyFu valid competitor rows with metrics: {spyfu_valid_competitor_metric_rows}')
    print(f'  competitor_serp rows: {serp_rows}')
    print(f'  competitor_serp placeholder rows: {serp_placeholder_rows}')
    print(f'  competitor_serp real rows: {serp_real_rows}')

    failures = []
    if not semrush_unavailable:
        if total_rows < 2:
            failures.append('SEMrush competitor_overview needs at least 2 rows (client + competitor).')
        if client_rows < 1:
            failures.append('SEMrush competitor_overview is missing the client domain row.')
        if competitor_rows < args.min_competitors:
            failures.append(f'SEMrush competitor_overview needs at least {args.min_competitors} competitor rows.')
        if semrush_valid_client_metric_rows < 1:
            failures.append('SEMrush client row has no usable metrics; placeholder zero rows are not valid data.')
        if semrush_valid_competitor_metric_rows < args.min_competitors:
            failures.append(f'SEMrush needs at least {args.min_competitors} competitor rows with non-zero metrics; placeholder zero rows are not valid data.')
    if spyfu_total_rows < 2:
        failures.append('SpyFu spyfu_competitor_overview needs at least 2 rows (client + competitor).')
    if spyfu_client_rows < 1:
        failures.append('SpyFu spyfu_competitor_overview is missing the client domain row.')
    if spyfu_competitor_rows < args.min_competitors:
        failures.append(f'SpyFu spyfu_competitor_overview needs at least {args.min_competitors} competitor rows.')
    if spyfu_manual_rows > 0:
        failures.append('SpyFu contains manual/fallback rows instead of browser-collected SpyFu rows.')
    if spyfu_valid_client_rows < 1:
        failures.append('SpyFu client row must come from a real spyfu.com source URL.')
    if spyfu_valid_competitor_metric_rows < args.min_competitors:
        failures.append(f'SpyFu needs at least {args.min_competitors} browser-collected competitor rows with non-zero SpyFu metrics; placeholder zero rows are not valid data.')
    if serp_placeholder_rows > 0:
        failures.append('competitor_serp contains placeholder/no-results rows; rerun SERP collection or use a documented fallback before doc generation.')
    if serp_real_rows < args.min_competitors:
        failures.append(f'competitor_serp needs at least {args.min_competitors} real competitor result rows; placeholder rows are not valid data.')

    if failures:
        for item in failures:
            print(f'  FAIL: {item}')
        print('  FIX: Run the SEMrush and SpyFu competitor overview steps before regenerating the implementation doc.')
        sys.exit(1)

    if semrush_unavailable:
        print('  PASS: SEMrush unavailable is documented; SpyFu and SERP competitor data are present for regeneration.')
    else:
        print('  PASS: SEMrush, SpyFu, and SERP competitor data are present for regeneration.')


if __name__ == '__main__':
    main()
