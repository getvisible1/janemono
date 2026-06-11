#!/usr/bin/env python3
"""
Content Disposition Engine — REBUILT for REAL decisions
Cross-references multiple data sources to make intelligent disposition choices
"""
import sys
import json
import sqlite3
import argparse
from pathlib import Path
from collections import defaultdict
from datetime import datetime
import os

sys.stdout.reconfigure(encoding='utf-8')

DB_PATH = 'data/rankings.db'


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

def get_args():
    parser = argparse.ArgumentParser(description='Content Disposition Engine — REAL decisions via cross-referencing')
    parser.add_argument('--audit-id', type=int, required=True)
    return parser.parse_args()

def get_db(path=DB_PATH):
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA journal_mode=WAL")
    return conn

def check_table_schemas(conn):
    """Check table schemas to understand column names"""
    schemas = {}
    cursor = conn.cursor()
    
    tables = ['qrg_scores', 'abcd_scores', 'thin_content', 'orphan_pages', 
              'pagerank_scores', 'internal_link_depth', 'url_cannibalization',
              'gsc_query_data', 'ga4_metrics', 'content_uniqueness']
    
    for table in tables:
        try:
            cursor.execute(f"PRAGMA table_info({table})")
            columns = [col[1] for col in cursor.fetchall()]
            schemas[table] = columns
        except Exception as e:
            schemas[table] = []
    
    return schemas

def load_qrg_scores(conn, audit_id):
    """Load QRG scores"""
    cursor = conn.cursor()
    cursor.execute("""
        SELECT url, total_score, pq_rating, word_count
        FROM qrg_scores 
        WHERE audit_id = ?
    """, (audit_id,))
    
    scores = {}
    for row in cursor.fetchall():
        url = row[0].rstrip('/')
        scores[url] = {
            'total_score': row[1] or 0,
            'pq_rating': row[2] or 'Unknown',
            'word_count': row[3] or 0
        }
    
    return scores

def load_abcd_scores(conn, audit_id):
    """Load ABCD creative effectiveness scores"""
    cursor = conn.cursor()
    cursor.execute("""
        SELECT url, total_score
        FROM abcd_scores 
        WHERE audit_id = ?
    """, (audit_id,))
    
    scores = {}
    for row in cursor.fetchall():
        url = row[0].rstrip('/')
        scores[url] = row[1] or 0
    
    return scores

def load_content_uniqueness(conn, audit_id, campaign_id):
    """Load content uniqueness/similarity data"""
    cursor = conn.cursor()
    
    # Try audit_id first, then campaign_id
    similarities = {}
    
    try:
        cursor.execute("""
            SELECT url_a, url_b, body_similarity
            FROM content_uniqueness 
            WHERE audit_id = ?
        """, (audit_id,))
        rows = cursor.fetchall()
        
        if not rows:
            # Try with campaign_id as string
            cursor.execute("""
                SELECT url_a, url_b, body_similarity
                FROM content_uniqueness 
                WHERE campaign_id = ?
            """, (str(campaign_id),))
            rows = cursor.fetchall()
        
        for row in rows:
            url_a = row[0].rstrip('/')
            url_b = row[1].rstrip('/')
            similarity = row[2]
            
            if url_a not in similarities:
                similarities[url_a] = []
            if url_b not in similarities:
                similarities[url_b] = []
                
            similarities[url_a].append({'url': url_b, 'similarity': similarity})
            similarities[url_b].append({'url': url_a, 'similarity': similarity})
            
    except Exception as e:
        print(f"Warning: Could not load content uniqueness data: {e}")
    
    return similarities

def load_url_cannibalization(conn, audit_id):
    """Load URL cannibalization data"""
    cursor = conn.cursor()
    cursor.execute("""
        SELECT query, urls, severity
        FROM url_cannibalization 
        WHERE audit_id = ?
    """, (audit_id,))
    
    cannibalization = defaultdict(list)
    
    for row in cursor.fetchall():
        query = row[0]
        urls_json = row[1]
        severity = row[2]
        
        try:
            urls = json.loads(urls_json)
            if len(urls) > 1:  # Only conflicts with multiple URLs
                for url_data in urls:
                    url = url_data.get('url', '').rstrip('/')
                    cannibalization[url].append({
                        'query': query,
                        'severity': severity,
                        'competing_urls': len(urls)
                    })
        except:
            continue
    
    return dict(cannibalization)

def load_thin_content(conn, audit_id):
    """Load thin content data"""
    cursor = conn.cursor()
    cursor.execute("""
        SELECT url, word_count
        FROM thin_content 
        WHERE audit_id = ?
    """, (audit_id,))
    
    thin = {}
    for row in cursor.fetchall():
        url = row[0].rstrip('/')
        thin[url] = row[1] or 0
    
    return thin

def load_orphan_pages(conn, audit_id):
    """Load orphan pages data"""
    cursor = conn.cursor()
    cursor.execute("""
        SELECT url, internal_links_count
        FROM orphan_pages 
        WHERE audit_id = ?
    """, (audit_id,))
    
    orphans = {}
    for row in cursor.fetchall():
        url = row[0].rstrip('/')
        orphans[url] = row[1] or 0
    
    return orphans

def load_pagerank_scores(conn, audit_id):
    """Load PageRank internal authority scores"""
    cursor = conn.cursor()
    cursor.execute("""
        SELECT url, pagerank_score
        FROM pagerank_scores 
        WHERE audit_id = ?
    """, (audit_id,))
    
    pagerank = {}
    for row in cursor.fetchall():
        url = row[0].rstrip('/')
        pagerank[url] = row[1] or 0
    
    return pagerank

def load_internal_link_depth(conn, audit_id):
    """Load internal link depth data"""
    cursor = conn.cursor()
    cursor.execute("""
        SELECT url, clicks_from_home, crawl_depth, internal_links_in
        FROM internal_link_depth 
        WHERE audit_id = ?
    """, (audit_id,))
    
    depth = {}
    for row in cursor.fetchall():
        url = row[0].rstrip('/')
        depth[url] = {
            'clicks_from_home': row[1] or 999,
            'crawl_depth': row[2] or 999,
            'internal_links_in': row[3] or 0
        }
    
    return depth

def load_gsc_data(conn, audit_id):
    """Load GSC query data aggregated by URL"""
    cursor = conn.cursor()
    cursor.execute("""
        SELECT url, SUM(clicks), SUM(impressions)
        FROM gsc_query_data 
        WHERE audit_id = ?
        GROUP BY url
    """, (audit_id,))
    
    gsc = {}
    for row in cursor.fetchall():
        url = row[0].rstrip('/')
        gsc[url] = {
            'clicks': row[1] or 0,
            'impressions': row[2] or 0
        }
    
    return gsc

def load_ga4_data(conn, audit_id):
    """Load GA4 metrics if available"""
    cursor = conn.cursor()
    try:
        cursor.execute("""
            SELECT url, SUM(sessions), SUM(pageviews)
            FROM ga4_metrics 
            WHERE audit_id = ?
            GROUP BY url
        """, (audit_id,))
        
        ga4 = {}
        for row in cursor.fetchall():
            url = row[0].rstrip('/')
            ga4[url] = {
                'sessions': row[1] or 0,
                'pageviews': row[2] or 0
            }
        
        return ga4
    except:
        return {}

def normalize_url(url):
    """Normalize URL for consistent matching"""
    return url.rstrip('/')

def find_merge_candidate(url, similarities, gsc_data, pagerank_data):
    """Find best merge target based on traffic and authority"""
    if url not in similarities:
        return None
    
    candidates = []
    for sim in similarities[url]:
        if sim['similarity'] > 0.85:  # 85% similarity threshold
            target_url = sim['url']
            gsc = gsc_data.get(target_url, {})
            pagerank = pagerank_data.get(target_url, 0)
            
            candidates.append({
                'url': target_url,
                'similarity': sim['similarity'],
                'clicks': gsc.get('clicks', 0),
                'impressions': gsc.get('impressions', 0),
                'pagerank': pagerank
            })
    
    if not candidates:
        return None
    
    # Pick winner: more clicks > more impressions > higher PageRank > higher similarity
    best = max(candidates, key=lambda x: (x['clicks'], x['impressions'], x['pagerank'], x['similarity']))
    return best

def calculate_disposition(url, all_data):
    """Calculate disposition for a single URL based on all available data"""
    
    # Extract data for this URL
    qrg = all_data['qrg'].get(url, {})
    abcd = all_data['abcd'].get(url, 0)
    gsc = all_data['gsc'].get(url, {})
    ga4 = all_data['ga4'].get(url, {})
    thin = all_data['thin'].get(url)
    orphan = all_data['orphan'].get(url)
    pagerank = all_data['pagerank'].get(url, 0)
    depth = all_data['depth'].get(url, {})
    cannibalization = all_data['cannibalization'].get(url, [])
    
    qrg_score = qrg.get('total_score', 0)
    qrg_word_count = qrg.get('word_count', 0)
    clicks = gsc.get('clicks', 0)
    impressions = gsc.get('impressions', 0)
    sessions = ga4.get('sessions', 0)
    
    # Check for thin content (use QRG word count first, then thin content table)
    word_count = qrg_word_count if qrg_word_count > 0 else thin
    is_thin = word_count is not None and word_count < 200
    is_very_thin = word_count is not None and word_count < 100
    
    # Check if orphan
    is_orphan = orphan is not None
    
    # Check for cannibalization conflicts
    has_cannibalization = len(cannibalization) > 0
    severe_cannibalization = any(c['severity'] == 'critical' for c in cannibalization)
    
    # Check for high similarity (potential merge)
    merge_candidate = find_merge_candidate(url, all_data['similarities'], all_data['gsc'], all_data['pagerank'])
    
    # ===== DISPOSITION LOGIC =====
    
    # PRUNE: Zero traffic + thin + orphan + no tracked keywords
    if (clicks == 0 and impressions == 0 and sessions == 0 and 
        is_very_thin and is_orphan):
        return {
            'disposition': 'prune',
            'disposition_reason': f'Zero traffic + very thin ({word_count}w) + orphan page',
            'merge_target_url': None,
            'target_url': None
        }
    
    # REDIRECT: Very high similarity (>90%) - redirect to winner
    if merge_candidate and merge_candidate['similarity'] > 0.90:
        # This page is the loser, redirect to the winner
        current_value = (clicks, impressions, pagerank)
        target_value = (merge_candidate['clicks'], merge_candidate['impressions'], merge_candidate['pagerank'])
        
        if target_value > current_value:
            return {
                'disposition': 'redirect',
                'disposition_reason': f'Duplicate content (>{merge_candidate["similarity"]:.1%}) - redirect to better performing page',
                'merge_target_url': None,
                'target_url': merge_candidate['url']
            }
    
    # MERGE: High similarity (85-90%) - combine pages
    if merge_candidate and 0.85 <= merge_candidate['similarity'] <= 0.90:
        current_value = (clicks, impressions, pagerank)
        target_value = (merge_candidate['clicks'], merge_candidate['impressions'], merge_candidate['pagerank'])
        
        if target_value > current_value:
            return {
                'disposition': 'merge',
                'disposition_reason': f'Similar content ({merge_candidate["similarity"]:.1%}) - merge into better performing page',
                'merge_target_url': merge_candidate['url'],
                'target_url': None
            }
        else:
            return {
                'disposition': 'merge',
                'disposition_reason': f'Similar content ({merge_candidate["similarity"]:.1%}) - merge other page into this one',
                'merge_target_url': url,  # This page is the winner
                'target_url': None
            }
    
    # REWRITE: Low quality scores OR impressions but no clicks
    rewrite_reasons = []
    if qrg_score > 0 and qrg_score < 50:  # Only use QRG if we have it
        rewrite_reasons.append(f'low QRG score ({qrg_score})')
    if abcd > 0 and abcd < 5:  # Only use ABCD if we have it
        rewrite_reasons.append(f'low ABCD score ({abcd})')
    if impressions > 10 and clicks == 0:
        rewrite_reasons.append(f'impressions ({impressions}) but no clicks')
    if is_thin and (impressions > 0 or clicks > 0):
        rewrite_reasons.append(f'thin content ({word_count}w) with traffic potential')
    
    # Special case: No QRG/ABCD data but clear rewrite signals from traffic
    if not rewrite_reasons and impressions > 50 and clicks == 0:
        rewrite_reasons.append(f'high impressions ({impressions}) but zero clicks - content not compelling')
    
    if rewrite_reasons:
        return {
            'disposition': 'rewrite',
            'disposition_reason': f'Major content overhaul needed: {", ".join(rewrite_reasons)}',
            'merge_target_url': None,
            'target_url': None
        }
    
    # KEEP: High quality + traffic + no issues
    if ((qrg_score > 70 and clicks > 0) or  # High QRG with traffic
        (qrg_score == 0 and clicks > 10 and impressions > 100)) and not is_thin and not merge_candidate:  # Good traffic even without QRG
        reason = f'High quality content'
        if qrg_score > 0:
            reason += f' (QRG {qrg_score})'
        reason += f' with traffic ({clicks} clicks)'
        
        return {
            'disposition': 'keep',
            'disposition_reason': reason,
            'merge_target_url': None,
            'target_url': None
        }
    
    # REFRESH: Everything else - medium quality, minor issues
    reasons = []
    if 50 <= qrg_score <= 70:
        reasons.append(f'medium QRG score ({qrg_score})')
    if impressions > 0:
        reasons.append(f'{impressions} impressions')
    if clicks > 0:
        reasons.append(f'{clicks} clicks')
    if has_cannibalization:
        reasons.append(f'keyword cannibalization ({len(cannibalization)} conflicts)')
    if is_orphan:
        reasons.append('orphan page')
    
    reason = f'Minor improvements needed: {", ".join(reasons)}' if reasons else 'Content refresh needed'
    
    return {
        'disposition': 'refresh',
        'disposition_reason': reason,
        'merge_target_url': None,
        'target_url': None
    }

def save_to_database(conn, audit_id, results):
    """Save results to content_dispositions table"""
    cursor = conn.cursor()
    
    # Delete existing results for this audit
    cursor.execute('DELETE FROM content_dispositions WHERE audit_id = ?', (audit_id,))
    
    # Insert new results
    inserted = 0
    for result in results:
        cursor.execute('''
            INSERT INTO content_dispositions (
                audit_id, url, disposition, disposition_reason,
                merge_target_url, target_url, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, datetime('now'))
        ''', (
            audit_id,
            result['url'],
            result['disposition'],
            result['disposition_reason'],
            result.get('merge_target_url'),
            result.get('target_url')
        ))
        inserted += 1
    
    conn.commit()
    return inserted

def main():
    args = get_args()
    audit_id = args.audit_id
    
    print(f"[TARGET] Content Disposition Engine - Processing audit_id={audit_id}")
    
    try:
        conn = get_db()
        
        # Check table schemas
        schemas = check_table_schemas(conn)
        print("[CHART] Checking data availability...")
        
        # Get campaign_id for this audit
        cursor = conn.cursor()
        cursor.execute('SELECT campaign_id FROM audits WHERE id = ?', (audit_id,))
        audit_row = cursor.fetchone()
        campaign_id = audit_row[0] if audit_row else None
        
        # Load all data sources
        print("[REFRESH] Loading data sources...")
        
        qrg_scores = load_qrg_scores(conn, audit_id)
        print(f"   QRG scores: {len(qrg_scores)} URLs")
        
        abcd_scores = load_abcd_scores(conn, audit_id)
        print(f"   ABCD scores: {len(abcd_scores)} URLs")
        
        similarities = load_content_uniqueness(conn, audit_id, campaign_id)
        print(f"   Content similarities: {len(similarities)} URLs")
        
        cannibalization = load_url_cannibalization(conn, audit_id)
        print(f"   URL cannibalization: {len(cannibalization)} URLs")
        
        thin_content = load_thin_content(conn, audit_id)
        print(f"   Thin content: {len(thin_content)} URLs")
        
        orphan_pages = load_orphan_pages(conn, audit_id)
        print(f"   Orphan pages: {len(orphan_pages)} URLs")
        
        pagerank_scores = load_pagerank_scores(conn, audit_id)
        print(f"   PageRank scores: {len(pagerank_scores)} URLs")
        
        link_depth = load_internal_link_depth(conn, audit_id)
        print(f"   Internal link depth: {len(link_depth)} URLs")
        
        gsc_data = load_gsc_data(conn, audit_id)
        print(f"   GSC data: {len(gsc_data)} URLs")
        
        ga4_data = load_ga4_data(conn, audit_id)
        print(f"   GA4 data: {len(ga4_data)} URLs")
        
        # Combine all data
        all_data = {
            'qrg': qrg_scores,
            'abcd': abcd_scores,
            'similarities': similarities,
            'cannibalization': cannibalization,
            'thin': thin_content,
            'orphan': orphan_pages,
            'pagerank': pagerank_scores,
            'depth': link_depth,
            'gsc': gsc_data,
            'ga4': ga4_data
        }
        
        # Get all unique URLs from ALL data sources (fallback chain)
        all_urls = set()
        
        # Primary: QRG scores (but exclude dummy entries)
        real_qrg_urls = {url for url in qrg_scores.keys() if not url.upper().startswith('QRG_')}
        if real_qrg_urls:
            all_urls.update(real_qrg_urls)
            print(f"   Using QRG scores as primary URL source: {len(real_qrg_urls)} URLs")
        
        # Fallback 1: Internal link depth (most comprehensive - covers all crawled pages)
        elif link_depth:
            all_urls.update(link_depth.keys())
            print(f"   Using Internal Link Depth as comprehensive URL source: {len(link_depth)} URLs")
        
        # Fallback 2: ABCD scores
        elif abcd_scores:
            all_urls.update(abcd_scores.keys())
            print(f"   Using ABCD scores as URL source: {len(abcd_scores)} URLs")
        
        # Fallback 3: PageRank scores
        elif pagerank_scores:
            all_urls.update(pagerank_scores.keys())
            print(f"   Using PageRank scores as URL source: {len(pagerank_scores)} URLs")
        
        # Fallback 4: GSC data 
        elif gsc_data:
            all_urls.update(gsc_data.keys())
            print(f"   Using GSC data as URL source: {len(gsc_data)} URLs")
        
        if not all_urls:
            print(f"\n[FAIL] No URL data found for audit_id={audit_id}")
            return
        
        print(f"\n[TARGET] Processing {len(all_urls)} URLs...")
        
        # Calculate dispositions
        results = []
        disposition_counts = defaultdict(int)
        
        for url in all_urls:
            disposition_data = calculate_disposition(url, all_data)
            disposition_data['url'] = url
            results.append(disposition_data)
            disposition_counts[disposition_data['disposition']] += 1
        
        # Save to database
        inserted = save_to_database(conn, audit_id, results)
        
        # Print summary
        print(f"\n[OK] DISPOSITION SUMMARY for audit_id={audit_id}")
        print(f"   [NOTE] Total processed: {len(results)} URLs")
        print(f"   [SAVE] Inserted to DB: {inserted} rows")
        print(f"\n[CHART] Disposition breakdown:")
        for disposition in ['keep', 'refresh', 'rewrite', 'merge', 'prune', 'redirect']:
            count = disposition_counts[disposition]
            if count > 0:
                pct = (count / len(results)) * 100
                print(f"   {disposition.upper()}: {count} ({pct:.1f}%)")
        
        # Update tool rebuild tracker
        cursor.execute('''
            UPDATE tool_rebuild_tracker 
            SET status='done', completed_at=datetime('now'), 
                test_result=? 
            WHERE fix_number=9
        ''', (f"Success: {len(results)} URLs processed, {len(disposition_counts)} different dispositions: {dict(disposition_counts)}",))
        conn.commit()
        
        print(f"\n[PARTY] Content Disposition Engine rebuild complete!")
        emit_summary('content_disposition', audit_id, inserted)
        
    except Exception as e:
        print(f"[FAIL] Error: {str(e)}")
        import traceback
        traceback.print_exc()
        
        # Update tracker with error
        try:
            conn = get_db()
            cursor = conn.cursor()
            cursor.execute('''
                UPDATE tool_rebuild_tracker 
                SET status='failed', completed_at=datetime('now'), 
                    test_result=? 
                WHERE fix_number=9
            ''', (f"Error: {str(e)}",))
            conn.commit()
        except:
            pass
        
        emit_summary('content_disposition', audit_id, 0, 'error', str(e))
        sys.exit(1)
    finally:
        if 'conn' in locals():
            conn.close()

if __name__ == '__main__':
    main()