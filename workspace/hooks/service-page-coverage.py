#!/usr/bin/env python3
"""
Service Page Coverage Hook — Enforce per-service-page coverage thresholds.

Background (2026-04-06): pipeline-completeness only checks if a tool produced
ANY rows. It misses the case where a tool ran on a small subset and skipped
most service pages. Audit 37 had:
  - content_dispositions: 0/179 service pages (0%)
  - discover_scores: 0/179 service pages (0%)
  - content_rewrites: 10/179 service pages (6%)
  - pagespeed_scores: 45/179 service pages (25%)
  - abcd_scores: 129/179 service pages (72%)

All passed pipeline-completeness because the tables had SOME rows somewhere,
but the doc was full of "NOT RUN for this page" warnings.

This hook checks per-service-page coverage and fails delivery if any
"required" tool has < 90% service page coverage.

Usage:
  python hooks/service-page-coverage.py --audit-id 37
"""
import sqlite3
import sys
import argparse
from urllib.parse import urlparse

sys.stdout.reconfigure(encoding='utf-8')


# Legacy/base tables that still matter directly for doc readiness.
# Framework-migrated data like content_rewrites / semantic_triples is checked via
# ACTION_FAMILY_COVERAGE below and should not double-block delivery here.
REQUIRED_COVERAGE = {
    'crawl_pages':            ('url',         'Site crawler'),
    'pagerank_scores':        ('url',         'PageRank calculator'),
    'internal_link_depth':    ('url',         'Internal link depth'),
    'schema_validation':      ('url',         'Schema validator'),
    'qrg_scores':             ('url',         'QRG / E-E-A-T scorer'),
    'abcd_scores':            ('url',         'ABCD creative scorer'),
    'content_dispositions':   ('url',         'Content disposition engine'),
    'content_relevance':      ('page_url',    'Content relevance analyzer'),
    'context_map_scores':     ('page_url',    'Linguistic context mapper'),
    'geo_scores':             ('page_url',    'GEO scorer'),
    'page_entities':          ('page_url',    'Entity analyzer'),
    'page_classifications':   ('url',         'Page classifier'),
    'blog_detection':         ('url',         'Blog detector'),
    'widget_detection':       ('url',         'Widget detector'),
}

ACTION_FAMILY_COVERAGE = {
    'rewrite_coverage': {
        'families': ('title_rewrite', 'meta_rewrite', 'h1_rewrite', 'h2_rewrite', 'opening_paragraph_rewrite', 'body_rewrite', 'section_rewrite'),
        'desc': 'Rewrite coverage (implementation_actions or content_rewrites)',
        'min_ratio': 0.90,
    },
    'semantic_triple_coverage': {
        'families': ('semantic_triple_add',),
        'desc': 'Semantic triple coverage (semantic_triples or semantic_triple_add)',
        'min_ratio': 0.90,
    },
}

# Tools that are partial-by-design (filter-only or rate-limited).
# Track coverage but don't fail.
INFORMATIONAL_ONLY = {
    'pagespeed_scores':       ('url',         'PageSpeed (rate-limited, service pages only)'),
    'discover_scores':        ('page_url',    'Discover audit (blog/news only)'),
    'url_inspections':        ('url',         'GSC URL inspection (quota limited)'),
    'thin_content':           ('url',         'Thin content (filter only)'),
    'consolidation_recommendations': ('primary_url', 'Page consolidation (filter only)'),
    'ga4_metrics':            ('url',         'GA4 (pages with traffic only)'),
}


def check(audit_id, db_path='data/rankings.db', min_coverage=0.90):
    conn = sqlite3.connect(db_path)

    def norm(url):
        parsed = urlparse((url or '').strip())
        host = (parsed.netloc or '').lower()
        if host.startswith('www.'):
            host = host[4:]
        path = (parsed.path or '').rstrip('/')
        if not host and not path:
            return (url or '').rstrip('/')
        return f"{host}{path}"
    
    # Get service pages
    service = set(norm(r[0]) for r in conn.execute("""
        SELECT DISTINCT url FROM page_classifications 
        WHERE audit_id=? 
        AND page_type IN ('service','service_page','service_location','geo_service_page','homepage')
    """, (audit_id,)).fetchall())
    
    if not service:
        print(f"  [WARN] No service page classifications for audit {audit_id}, falling back to all 200 pages")
        service = set(norm(r[0]) for r in conn.execute(
            "SELECT DISTINCT url FROM crawl_pages WHERE audit_id=? AND status_code=200",
            (audit_id,)
        ).fetchall())
    
    if not service:
        print(f"  [FAIL] Audit {audit_id} has no pages at all.")
        conn.close()
        return False
    
    print(f"Service Page Coverage Hook — Audit #{audit_id}")
    print("=" * 70)
    print(f"  Service pages: {len(service)}")
    print(f"  Required coverage: {min_coverage:.0%}")
    print()
    
    failures = []
    
    print(f"  {'Table':<30} {'Coverage':<20} {'Status':<10}")
    print(f"  {'-' * 60}")
    
    for table, (col, desc) in REQUIRED_COVERAGE.items():
        try:
            rows = set(norm(r[0]) for r in conn.execute(
                f"SELECT DISTINCT {col} FROM {table} WHERE audit_id=?",
                (audit_id,)
            ).fetchall())
            covered = len(service & rows)
            pct = covered / len(service)
            status = "OK" if pct >= min_coverage else "FAIL"
            print(f"  {table:<30} {covered}/{len(service)} ({pct:.0%}){' ' * 8} {status}")
            if pct < min_coverage:
                failures.append((table, desc, covered, len(service), pct, sorted(service - rows)[:5]))
        except sqlite3.OperationalError as e:
            print(f"  {table:<30} ERROR: {e}")
            failures.append((table, desc, 0, len(service), 0.0, []))
    
    print()
    print(f"  Action-framework coverage checks:")
    print(f"  {'-' * 60}")
    for label, config in ACTION_FAMILY_COVERAGE.items():
        fams = config['families']
        placeholders = ','.join('?' for _ in fams)
        if label == 'rewrite_coverage':
            action_rows = set(norm(r[0]) for r in conn.execute(
                f"SELECT DISTINCT page_url FROM implementation_actions WHERE audit_id=? AND action_family IN ({placeholders})",
                (audit_id, *fams)
            ).fetchall())
            rewrite_rows = set(norm(r[0]) for r in conn.execute(
                "SELECT DISTINCT page_url FROM content_rewrites WHERE audit_id=?",
                (audit_id,)
            ).fetchall())
            rows = action_rows | rewrite_rows
        elif label == 'semantic_triple_coverage':
            action_rows = set(norm(r[0]) for r in conn.execute(
                f"SELECT DISTINCT page_url FROM implementation_actions WHERE audit_id=? AND action_family IN ({placeholders})",
                (audit_id, *fams)
            ).fetchall())
            triple_rows = set(norm(r[0]) for r in conn.execute(
                "SELECT DISTINCT url FROM semantic_triples WHERE audit_id=?",
                (audit_id,)
            ).fetchall())
            rows = action_rows | triple_rows
        else:
            rows = set(norm(r[0]) for r in conn.execute(
                f"SELECT DISTINCT page_url FROM implementation_actions WHERE audit_id=? AND action_family IN ({placeholders})",
                (audit_id, *fams)
            ).fetchall())
        covered = len(service & rows)
        pct = covered / len(service)
        status = 'OK' if pct >= config['min_ratio'] else 'FAIL'
        print(f"  {label:<30} {covered}/{len(service)} ({pct:.0%}){' ' * 8} {status}")
        if pct < config['min_ratio']:
            failures.append((label, config['desc'], covered, len(service), pct, sorted(service - rows)[:5]))

    print()
    print(f"  Informational-only tools (won't block):")
    print(f"  {'-' * 60}")
    for table, (col, desc) in INFORMATIONAL_ONLY.items():
        try:
            rows = set(norm(r[0]) for r in conn.execute(
                f"SELECT DISTINCT {col} FROM {table} WHERE audit_id=?",
                (audit_id,)
            ).fetchall())
            covered = len(service & rows)
            pct = covered / len(service)
            print(f"  {table:<30} {covered}/{len(service)} ({pct:.0%})")
        except sqlite3.OperationalError as e:
            print(f"  {table:<30} no table or column")
    
    print()
    print("=" * 70)
    
    if failures:
        print(f"  [FAIL] {len(failures)} required tool(s) below {min_coverage:.0%} coverage:")
        for table, desc, covered, total, pct, samples in failures:
            print(f"\n  - {table} ({desc})")
            print(f"      {covered}/{total} ({pct:.0%}) — {total-covered} pages missing")
            if samples:
                print(f"      Sample missing:")
                for u in samples:
                    print(f"        - {u}")
        print(f"\n  FIX: Rerun the affected tools without page-cap flags (e.g. --top-n, --limit).")
        conn.close()
        return False
    
    print(f"  [OK] PASS — All required tools have >= {min_coverage:.0%} coverage")
    conn.close()
    return True


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--db', default='data/rankings.db')
    parser.add_argument('--min-coverage', type=float, default=0.90)
    args = parser.parse_args()
    sys.exit(0 if check(args.audit_id, args.db, args.min_coverage) else 1)
