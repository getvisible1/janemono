#!/usr/bin/env python3
"""
Entity Analyzer Wrapper - Interface Standard Compliant
Writes to: page_entities table
"""
import sys
import json
import sqlite3
import argparse
import subprocess
import os
from pathlib import Path
from datetime import datetime

sys.stdout.reconfigure(encoding='utf-8')

WORKSPACE = Path(__file__).resolve().parent.parent
if str(WORKSPACE) not in sys.path:
    sys.path.insert(0, str(WORKSPACE))

from refresh_priority_url_inspections import _append_top_blog_pages, _is_archive_like  # noqa: E402
from tools.implementation_framework.payload_enricher import _load_page_list  # noqa: E402

DB_PATH = 'data/rankings.db'

def get_args():
    parser = argparse.ArgumentParser(description='Entity analysis for pages')
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--campaign-id', required=True)
    parser.add_argument('--crawl', required=True, help='Path to crawl JSON')
    parser.add_argument('--client', required=True)
    parser.add_argument('--db', default=DB_PATH)
    parser.add_argument('--cache', help='Optional explicit entity graph cache path')
    parser.add_argument('--wipe-existing', action='store_true', help='Delete existing page_entities rows for this audit before insert')
    parser.add_argument('--include-all-pages', action='store_true', help='Analyze all doc pages, not just homepage/service pages plus top blogs')
    parser.add_argument('--url-filter', default=None, help='Optional URL substring filter for scoped audit page selection')
    parser.add_argument('--top-blogs', type=int, default=10, help='Audit mode: append this many top blog/resource pages by PageRank')
    parser.add_argument('--entity-provider', choices=['gcp', 'textrazor', 'combined'], default='gcp', help='Entity extraction provider to use for the scan path')
    # Tool-specific args
    parser.add_argument('--urls', nargs='*', help='Specific URLs to analyze (defaults to priority URLs)')
    return parser.parse_args()

def load_crawl(path):
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)

def get_db(path):
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def get_scoped_audit_urls(conn, audit_id, include_all_pages=False, url_filter=None, top_blogs=10):
    """Match the implementation-doc page scope used elsewhere in the audit pipeline."""
    c = conn.cursor()
    page_rows = _load_page_list(c, audit_id, url_filter, include_all_pages)
    if not include_all_pages and not url_filter:
        page_rows = _append_top_blog_pages(c, audit_id, page_rows, top_blogs)

    urls = []
    seen = set()
    for url, _ in page_rows:
        if not url or url in seen:
            continue
        if not include_all_pages and not url_filter and _is_archive_like(url):
            continue
        urls.append(url)
        seen.add(url)
    return urls

def emit_summary(tool_name, audit_id, rows, status='ok', error=None):
    """Print JSON summary as last line — runner reads this."""
    summary = {
        'tool': tool_name,
        'audit_id': audit_id,
        'rows_inserted': rows,
        'status': status
    }
    if error:
        summary['error'] = error
    print(json.dumps(summary))


def is_missing_gcp_key(message: str) -> bool:
    msg = (message or '').lower()
    return 'gcp_api_key not found' in msg or 'gcp api key not found' in msg

def main():
    args = get_args()
    conn = get_db(args.db)

    rows = 0
    try:
        # Determine URLs to analyze
        if args.urls:
            target_urls = args.urls
        else:
            target_urls = get_scoped_audit_urls(
                conn,
                args.audit_id,
                include_all_pages=args.include_all_pages,
                url_filter=args.url_filter,
                top_blogs=args.top_blogs,
            )

            if not target_urls:
                crawl = load_crawl(args.crawl)
                if isinstance(crawl, dict):
                    pages = crawl.get('pages', crawl.get('results', []))
                else:
                    pages = crawl
                urls = []
                for p in pages:
                    u = p.get('url', '') if isinstance(p, dict) else ''
                    if not u:
                        continue
                    if p.get('is_redirect'):
                        continue
                    urls.append(u)
                seen = set()
                dedup = []
                for u in urls:
                    if u in seen:
                        continue
                    seen.add(u)
                    dedup.append(u)
                target_urls = dedup[:25] if dedup else []

        if not target_urls:
            emit_summary('entity_analyzer', args.audit_id, 0, 'error', 'No target URLs available from crawl')
            sys.exit(1)

        # Graph path: keep it in the same client folder as the crawl
        crawl_path = Path(args.crawl)
        graph_path = args.cache or str(crawl_path.parent / 'entity-graph.json')

        if args.wipe_existing:
            conn.execute("DELETE FROM page_entities WHERE audit_id = ?", (args.audit_id,))
            conn.commit()

        # Build graph if missing
        if not Path(graph_path).exists():
            discover_urls = target_urls[:5]
            dcmd = [
                sys.executable, 'tools/entity_analyzer.py', 'discover',
                '--urls', *discover_urls,
                '--cache', graph_path,
                '--crawl', args.crawl
            ]
            dres = subprocess.run(dcmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
            if dres.returncode != 0 or not Path(graph_path).exists():
                if is_missing_gcp_key(dres.stderr):
                    emit_summary('entity_analyzer', args.audit_id, 0, 'skipped', 'GCP_API_KEY unavailable; skipping v4 entity graph build for this run')
                    return
                emit_summary('entity_analyzer', args.audit_id, 0, 'error', f'Entity graph build failed: {dres.stderr[:500]}')
                sys.exit(1)

        # Run entity analyzer scan (crawl-backed)
        cmd = [
            sys.executable, 'tools/entity_analyzer.py', 'scan',
            '--urls', *target_urls,
            '--cache', graph_path,
            '--crawl', args.crawl,
            '--entity-provider', args.entity_provider,
        ]
        
        result = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
        
        if result.returncode != 0:
            if is_missing_gcp_key(result.stderr):
                emit_summary('entity_analyzer', args.audit_id, 0, 'skipped', 'GCP_API_KEY unavailable; skipping v4 entity scan for this run')
                return
            emit_summary('entity_analyzer', args.audit_id, 0, 'error', f'Entity analyzer failed: {result.stderr}')
            sys.exit(1)
        
        # Parse results and write to DB
        if result.stdout and result.stdout.strip():
            try:
                entity_data = json.loads(result.stdout)
                
                # Normalize output shape: entity_analyzer.py scan returns a LIST of page objects
                if isinstance(entity_data, list):
                    page_results = entity_data
                elif isinstance(entity_data, dict):
                    page_results = entity_data.get('pages', [])
                else:
                    page_results = []

                # Write results to page_entities table
                run_id = f"audit_{args.audit_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
                scan_date = datetime.now().strftime('%Y-%m-%d')
                
                for page in page_results:
                    if not isinstance(page, dict):
                        continue
                    url = page.get('url', '')
                    entities = page.get('entities', [])
                    
                    if not entities:
                        # Insert "no entities found" record
                        conn.execute("""
                            INSERT OR IGNORE INTO page_entities 
                            (run_id, scan_date, audit_id, page_url, entity_name, entity_type, 
                             mention_count, relevance_pct, analyzer_version)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """, (run_id, scan_date, args.audit_id, url, "NO_ENTITIES_FOUND", 
                              "NONE", 0, 0.0, "v4"))
                        rows += 1
                    else:
                        for entity in entities:
                            conn.execute("""
                                INSERT OR IGNORE INTO page_entities 
                                (run_id, scan_date, audit_id, page_url, entity_name, entity_type, 
                                 mention_count, relevance_pct, wikipedia_url, mid, related_words,
                                 hierarchy_level, graph_node_id, wikidata_qid, cross_reference, 
                                 analyzer_version)
                                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """, (run_id, scan_date, args.audit_id, url,
                                  entity.get('name') or entity.get('entity', ''),
                                  entity.get('type', ''),
                                  entity.get('mention_count', entity.get('count', 0)),
                                  entity.get('relevance_pct', entity.get('salience', 0.0)),
                                  entity.get('wikipedia_url', ''),
                                  entity.get('mid', ''),
                                  entity.get('related_words', ''),
                                  entity.get('hierarchy_level', entity.get('level', '')),
                                  entity.get('graph_node_id', ''),
                                  entity.get('wikidata_qid', ''),
                                  entity.get('cross_reference', ''),
                                  "v4"))
                            rows += 1
                
                conn.commit()
                
            except json.JSONDecodeError:
                emit_summary('entity_analyzer', args.audit_id, 0, 'error', 'Failed to parse entity analyzer output')
                sys.exit(1)
        else:
            # No output - insert "scan failed" record
            conn.execute("""
                INSERT OR IGNORE INTO page_entities 
                (run_id, scan_date, audit_id, page_url, entity_name, entity_type, 
                 mention_count, relevance_pct, analyzer_version)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (f"audit_{args.audit_id}_failed", datetime.now().strftime('%Y-%m-%d'), 
                  args.audit_id, "SCAN_FAILED", "NO_OUTPUT", "ERROR", 0, 0.0, "v4"))
            rows += 1
            conn.commit()
        
        emit_summary('entity_analyzer', args.audit_id, rows)
    except Exception as e:
        emit_summary('entity_analyzer', args.audit_id, 0, 'error', str(e))
        sys.exit(1)
    finally:
        conn.close()

if __name__ == '__main__':
    main()
