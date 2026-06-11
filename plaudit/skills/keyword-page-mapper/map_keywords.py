#!/usr/bin/env python3
"""
Keyword-to-Page Mapper
Maps tracked keywords to intended target pages, compares against actual ranking URLs.
Writes to: keyword_page_map table
"""

import json
import sqlite3
import argparse
import sys
import os
import re
from datetime import datetime
from urllib.parse import urlparse
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

DB_PATH = 'data/rankings.db'

def get_args():
    parser = argparse.ArgumentParser(description='Map keywords to intended pages')
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--campaign-id', required=True)
    parser.add_argument('--crawl', required=True, help='Path to crawl JSON')
    parser.add_argument('--client', required=True)
    parser.add_argument('--db', default=DB_PATH)
    # Tool-specific args
    parser.add_argument('--rankings', help='Path to rankings JSON (optional, uses DB if not provided)')
    parser.add_argument('--output', help='Output JSON path')
    return parser.parse_args()

def load_crawl(path):
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)

def get_db(path):
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA journal_mode=WAL")
    return conn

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

def normalize_url(url):
    """Normalize URL for comparison"""
    if not url:
        return ''
    url = url.lower().rstrip('/')
    url = re.sub(r'^https?://(www\.)?', '', url)
    return url

def keyword_in_text(keyword, text):
    """Check if keyword phrase appears in text (case insensitive)"""
    if not text or not keyword:
        return False
    return keyword.lower() in text.lower()

def keyword_in_slug(keyword, url):
    """Check if keyword words appear in URL slug"""
    if not url or not keyword:
        return False
    slug = urlparse(url).path.lower().replace('-', ' ').replace('_', ' ').replace('/', ' ')
    kw_words = keyword.lower().split()
    matches = sum(1 for w in kw_words if w in slug)
    return matches / len(kw_words) if kw_words else 0

def map_keyword_to_page(keyword, pages):
    """
    Map a keyword to its best-fit page.
    Returns (url, confidence, reason)
    """
    best_match = None
    best_score = 0
    best_reason = ''
    
    kw_lower = keyword.lower()
    
    for page in pages:
        url = page.get('url', '')
        h1 = page.get('h1', '') or ''
        title = page.get('title', '') or ''
        content = page.get('text', '') or page.get('content', '') or ''
        
        score = 0
        reason = []
        
        # Signal 1: Exact keyword in H1 (strongest)
        if keyword_in_text(kw_lower, h1):
            score += 50
            reason.append('H1 match')
        
        # Signal 2: Exact keyword in title
        if keyword_in_text(kw_lower, title):
            score += 40
            reason.append('title match')
        
        # Signal 3: Keyword in URL slug
        slug_match = keyword_in_slug(kw_lower, url)
        if slug_match > 0.7:
            score += 35
            reason.append(f'URL match ({slug_match:.0%})')
        elif slug_match > 0.4:
            score += 20
            reason.append(f'partial URL match ({slug_match:.0%})')
        
        # Signal 4: Keyword in content (weaker but valid)
        if content and keyword_in_text(kw_lower, content):
            # Count occurrences
            count = content.lower().count(kw_lower)
            if count >= 3:
                score += 15
                reason.append(f'content match ({count}x)')
            elif count >= 1:
                score += 8
                reason.append(f'content mention ({count}x)')
        
        # Signal 5: H2 match
        h2s = page.get('h2s', []) or page.get('h2', []) or []
        if isinstance(h2s, list):
            for h2 in h2s:
                h2_text = h2 if isinstance(h2, str) else h2.get('text', '')
                if keyword_in_text(kw_lower, h2_text):
                    score += 20
                    reason.append('H2 match')
                    break
        
        if score > best_score:
            best_score = score
            best_match = url
            best_reason = ' + '.join(reason)
    
    confidence = min(best_score / 100, 1.0)
    return best_match, confidence, best_reason

def main():
    args = get_args()
    crawl = load_crawl(args.crawl)
    conn = get_db(args.db)
    
    # Handle different crawl formats
    if isinstance(crawl, dict):
        pages = crawl.get('pages', crawl.get('results', []))
    else:
        pages = crawl
    
    rows = 0
    try:
        # Ensure table exists with proper schema
        conn.execute("""
            CREATE TABLE IF NOT EXISTS keyword_page_map (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                audit_id INTEGER NOT NULL,
                campaign_id TEXT NOT NULL,
                keyword_id INTEGER,
                keyword_phrase TEXT NOT NULL,
                target_url TEXT NOT NULL,
                ranking_url TEXT,
                cannibalization INTEGER DEFAULT 0,
                mapped_date TEXT NOT NULL,
                notes TEXT,
                created_at TEXT DEFAULT (datetime('now'))
            )
        """)

        # Clear existing audit-scoped rows so reruns replace stale/fallback output
        conn.execute("DELETE FROM keyword_page_map WHERE audit_id = ?", (args.audit_id,))
        conn.commit()
        
        # Load keyword signals from DB, combining AA rankings + audit GSC query data.
        rankings = {}
        query_rows = conn.execute("""
            SELECT keyword, google_rank, google_url, volume 
            FROM ranking_snapshots 
            WHERE campaign_id=? 
            ORDER BY snapshot_date DESC
        """, (str(args.campaign_id),)).fetchall()
        
        if not query_rows:
            # Fall back to rankings joined with keywords table
            query_rows = conn.execute("""
                SELECT k.keyword_phrase, r.google_rank, r.google_url, r.volume 
                FROM rankings r
                JOIN keywords k ON r.keyword_id = k.id
                WHERE k.campaign_id=?
                ORDER BY r.date DESC
            """, (str(args.campaign_id),)).fetchall()
        
        for kw, rank, url, vol in query_rows:
            if not kw:
                continue
            norm_kw = kw.strip().lower()
            if norm_kw not in rankings:
                rankings[norm_kw] = {
                    'rank': rank or 0,
                    'url': url or '',
                    'volume': vol or 0,
                    'source': 'aa'
                }

        # Merge in audit-scoped GSC query data so pages can map against real search demand,
        # not only the Agency Analytics tracked set.
        gsc_rows = conn.execute("""
            SELECT query, url, clicks, impressions, position
            FROM gsc_query_data
            WHERE audit_id = ?
              AND query IS NOT NULL AND TRIM(query) != ''
              AND url IS NOT NULL AND TRIM(url) != ''
            ORDER BY impressions DESC, clicks DESC, position ASC
        """, (args.audit_id,)).fetchall()

        if not gsc_rows:
            gsc_rows = conn.execute("""
                SELECT query, url, clicks, impressions, position
                FROM gsc_keywords
                WHERE campaign_id = ?
                  AND query IS NOT NULL AND TRIM(query) != ''
                  AND url IS NOT NULL AND TRIM(url) != ''
                ORDER BY impressions DESC, clicks DESC, position ASC
            """, (str(args.campaign_id),)).fetchall()

        gsc_seen = set()
        for query, url, clicks, impressions, position in gsc_rows:
            if not query:
                continue
            norm_query = query.strip().lower()
            if norm_query in gsc_seen:
                continue
            gsc_seen.add(norm_query)

            if norm_query in rankings:
                if not rankings[norm_query].get('url') and url:
                    rankings[norm_query]['url'] = url
                if not rankings[norm_query].get('rank') and position:
                    rankings[norm_query]['rank'] = int(round(position)) if position else 0
                rankings[norm_query]['source'] = 'aa+gsc'
                continue

            rankings[norm_query] = {
                'rank': int(round(position)) if position else 0,
                'url': url or '',
                'volume': impressions or 0,
                'source': 'gsc'
            }
        
        # If still no keyword data, store the fallback finding.
        if not rankings:
            conn.execute("""
                INSERT OR IGNORE INTO keyword_page_map 
                (audit_id, campaign_id, keyword_phrase, target_url, mapped_date, notes)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (args.audit_id, args.campaign_id, "NO_KEYWORD_DATA_FOUND", "", 
                  datetime.now().strftime('%Y-%m-%d'), "No AA or GSC keyword data found for this audit/campaign"))
            rows += 1
        else:
            # Map each keyword
            today = datetime.now().strftime('%Y-%m-%d')
            
            for kw, rank_info in rankings.items():
                intended_url, confidence, reason = map_keyword_to_page(kw, pages)
                ranking_url = rank_info.get('url', '')
                google_rank = rank_info.get('rank', 0)
                
                # Determine cannibalization
                cannibalization = 0
                if intended_url and ranking_url and normalize_url(intended_url) != normalize_url(ranking_url):
                    cannibalization = 1
                
                conn.execute("""
                    INSERT OR IGNORE INTO keyword_page_map 
                    (audit_id, campaign_id, keyword_phrase, target_url, ranking_url, 
                     cannibalization, mapped_date, notes)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, (args.audit_id, args.campaign_id, kw, intended_url or '',
                      ranking_url, cannibalization, today, reason))
                rows += 1
        
        conn.commit()
        emit_summary('keyword_page_mapper', args.audit_id, rows)
    except Exception as e:
        emit_summary('keyword_page_mapper', args.audit_id, 0, 'error', str(e))
        sys.exit(1)
    finally:
        conn.close()

if __name__ == '__main__':
    main()