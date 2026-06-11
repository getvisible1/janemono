#!/usr/bin/env python3
"""
Page Consolidation Analyzer - Main CLI Interface
Writes to: consolidation_recommendations table

RULES (March 25, 2026 — [REDACTED_NAME]'s directive):
- NEVER recommend merging without fully verifying both URLs are real, live, separate pages
- Check redirects BEFORE comparing content
- Normalize URLs before comparison
- Skip malformed URLs, non-200 pages, redirects, homepage
"""
import sys
import json
import sqlite3
import argparse
import re
from pathlib import Path
from datetime import datetime
from difflib import SequenceMatcher
from urllib.parse import urlparse, unquote, urljoin

sys.stdout.reconfigure(encoding='utf-8')

DB_PATH = 'data/rankings.db'


def get_args():
    parser = argparse.ArgumentParser(description='Analyze pages for consolidation opportunities')
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--campaign-id', required=True)
    parser.add_argument('--crawl', required=True, help='Path to crawl JSON')
    parser.add_argument('--client', required=True)
    parser.add_argument('--db', default=DB_PATH)
    parser.add_argument('--threshold-merge', type=float, default=0.85, help='Similarity threshold for merge')
    parser.add_argument('--threshold-review', type=float, default=0.70, help='Similarity threshold for review')
    parser.add_argument('--dry-run', action='store_true', help='Print results without writing to DB')
    return parser.parse_args()


def load_crawl(path):
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)


def get_db(path):
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def emit_summary(tool_name, audit_id, rows, skipped=0, status='ok', error=None):
    """Print JSON summary as last line — runner reads this."""
    summary = {
        'tool': tool_name,
        'audit_id': audit_id,
        'rows_inserted': rows,
        'rows_skipped': skipped,
        'status': status
    }
    if error:
        summary['error'] = error
    print(json.dumps(summary))


# ─── URL VALIDATION & NORMALIZATION ───────────────────────────────────────────

def normalize_url(url):
    """Normalize a URL: lowercase, strip trailing slash, decode percent-encoding, remove fragments"""
    if not url:
        return None
    
    url = url.strip().strip('"').strip("'")
    url = unquote(url)
    
    try:
        parsed = urlparse(url)
    except Exception:
        return None
    
    # Rebuild with normalized components
    scheme = parsed.scheme.lower() or 'https'
    netloc = parsed.netloc.lower()
    path = parsed.path.rstrip('/')
    
    if not netloc:
        return None
    
    # Remove fragment
    normalized = f"{scheme}://{netloc}{path}"
    if parsed.query:
        normalized += f"?{parsed.query}"
    
    return normalized


def is_malformed_url(url):
    """Check if a URL is malformed and should be skipped"""
    if not url:
        return True
    
    # Spaces in path (anchor text appended to URL)
    parsed = urlparse(url)
    if ' ' in parsed.path:
        return True
    
    # Trailing quotes
    if url.endswith('"') or url.endswith("'"):
        return True
    
    # Double extensions or nonsense
    if '%20' in parsed.path or '%22' in parsed.path:
        return True
    
    # Path contains uppercase words that look like anchor text (heuristic)
    path_parts = parsed.path.split('/')
    for part in path_parts:
        if part and ' ' in unquote(part):
            return True
    
    return False


def is_homepage(url):
    """Check if URL is the homepage"""
    parsed = urlparse(url)
    path = parsed.path.strip('/')
    return path == '' or path == 'index.html' or path == 'index.php'


def is_utility_page(url):
    """Check if URL is a utility/non-content page"""
    url_lower = url.lower()
    skip_patterns = [
        '/contact', '/about', '/privacy', '/terms', '/legal', '/disclaimer',
        '/sitemap', '/404', '/wp-admin', '/wp-login', '/feed', '/xmlrpc',
        '/wp-json', '/cart', '/checkout', '/my-account', '/tag/', '/author/',
        '/page/', '/attachment/', '?replytocom=', '?p=', '/trackback'
    ]
    return any(pattern in url_lower for pattern in skip_patterns)


# ─── REDIRECT & STATUS CHECKING ──────────────────────────────────────────────

def build_page_index(pages):
    """Build an index of pages by URL with status codes and redirect info"""
    index = {}
    redirect_map = {}  # source -> final destination
    
    for page in pages:
        url = page.get('url', '')
        status = page.get('status_code', page.get('status', 200))
        final_url = page.get('final_url', page.get('redirect_url', None))
        
        normalized = normalize_url(url)
        if not normalized:
            continue
        
        # Build text from multiple possible sources
        text = page.get('text', '') or page.get('content', '') or page.get('body_text', '')
        if not text:
            # Crawl JSON uses 'paragraphs' (list of strings) or 'sections'
            paras = page.get('paragraphs', [])
            if paras and isinstance(paras, list):
                text = ' '.join(str(p) for p in paras if p)
            if not text:
                sections = page.get('sections', [])
                if sections and isinstance(sections, list):
                    for sec in sections:
                        if isinstance(sec, dict):
                            sec_content = sec.get('content', '') or sec.get('text', '')
                            if sec_content:
                                text += ' ' + sec_content
                        elif isinstance(sec, str):
                            text += ' ' + sec
        
        # Get H1 from list or string
        h1_raw = page.get('h1', '') or page.get('h1s', '')
        if isinstance(h1_raw, list):
            h1 = h1_raw[0] if h1_raw else ''
        else:
            h1 = str(h1_raw)
        
        index[normalized] = {
            'url': url,
            'status': status,
            'final_url': normalize_url(final_url) if final_url else None,
            'title': page.get('title', '') or h1,
            'text': text.strip(),
            'word_count': page.get('word_count', 0),
            'h1': h1,
        }
        
        # Track redirects
        if final_url and normalize_url(final_url) != normalized:
            redirect_map[normalized] = normalize_url(final_url)
        if status and str(status).startswith('3'):
            if final_url:
                redirect_map[normalized] = normalize_url(final_url)
    
    return index, redirect_map


def urls_resolve_to_same_page(url1, url2, redirect_map):
    """Check if two URLs ultimately redirect to the same destination"""
    # Follow redirect chains (max 10 hops)
    def resolve(url, depth=0):
        if depth > 10:
            return url
        dest = redirect_map.get(url)
        if dest and dest != url:
            return resolve(dest, depth + 1)
        return url
    
    final1 = resolve(url1)
    final2 = resolve(url2)
    
    return final1 == final2


# ─── CONTENT SIMILARITY ──────────────────────────────────────────────────────

def calculate_content_similarity(text1, text2):
    """Calculate content similarity using SequenceMatcher (much better than word overlap)"""
    if not text1 or not text2:
        return 0.0
    
    # Truncate to first 5000 chars for performance (still captures the main content)
    t1 = text1[:5000].lower().strip()
    t2 = text2[:5000].lower().strip()
    
    if not t1 or not t2:
        return 0.0
    
    return SequenceMatcher(None, t1, t2).ratio()


def calculate_title_similarity(title1, title2):
    """Calculate similarity between page titles"""
    if not title1 or not title2:
        return 0.0
    
    t1 = title1.lower().strip()
    t2 = title2.lower().strip()
    
    if t1 == t2:
        return 1.0
    
    return SequenceMatcher(None, t1, t2).ratio()


# ─── MAIN ANALYSIS ───────────────────────────────────────────────────────────

def analyze_page_consolidation(pages, threshold_merge=0.85, threshold_review=0.70):
    """Analyze pages for consolidation — with full URL validation and redirect checking"""
    
    # Build page index and redirect map
    page_index, redirect_map = build_page_index(pages)
    
    print(f"  Total pages in crawl: {len(pages)}")
    print(f"  Pages indexed (normalized): {len(page_index)}")
    print(f"  Redirect mappings: {len(redirect_map)}")
    
    # Filter to valid content pages only
    valid_pages = {}
    skip_reasons = {'malformed': 0, 'homepage': 0, 'utility': 0, 'redirect': 0, 'non200': 0, 'no_content': 0}
    
    for norm_url, data in page_index.items():
        # Skip malformed
        if is_malformed_url(data['url']):
            skip_reasons['malformed'] += 1
            continue
        
        # Skip homepage
        if is_homepage(norm_url):
            skip_reasons['homepage'] += 1
            continue
        
        # Skip utility pages
        if is_utility_page(norm_url):
            skip_reasons['utility'] += 1
            continue
        
        # Skip redirects (the source page — we keep the destination)
        if norm_url in redirect_map:
            skip_reasons['redirect'] += 1
            continue
        
        # Skip non-200 status
        status = data.get('status', 200)
        if status and str(status) != '200' and str(status) != 'None':
            skip_reasons['non200'] += 1
            continue
        
        # Skip pages with no meaningful content
        text = data.get('text', '')
        if not text or len(text.strip()) < 100:
            skip_reasons['no_content'] += 1
            continue
        
        valid_pages[norm_url] = data
    
    print(f"  Valid content pages for comparison: {len(valid_pages)}")
    print(f"  Skipped: {dict(skip_reasons)}")
    
    # Compare valid pages only
    recommendations = []
    urls = sorted(valid_pages.keys())
    comparisons = 0
    
    for i in range(len(urls)):
        for j in range(i + 1, len(urls)):
            url1 = urls[i]
            url2 = urls[j]
            data1 = valid_pages[url1]
            data2 = valid_pages[url2]
            
            # Double-check: do these resolve to the same page via redirects?
            if urls_resolve_to_same_page(url1, url2, redirect_map):
                continue  # Same page — not a consolidation candidate
            
            # Calculate similarities
            title_sim = calculate_title_similarity(data1['title'], data2['title'])
            content_sim = calculate_content_similarity(data1['text'], data2['text'])
            
            # Weighted similarity (content matters more than title for consolidation)
            overall_similarity = (title_sim * 0.3) + (content_sim * 0.7)
            
            comparisons += 1
            
            # Determine recommendation type
            if overall_similarity >= threshold_merge:
                rec_type = 'merge'
                confidence = min(0.95, overall_similarity)
                reason = f"High content similarity ({content_sim:.3f}). Title similarity: {title_sim:.3f}. Pages likely cover same topic and should be merged."
            elif overall_similarity >= threshold_review:
                rec_type = 'review'
                confidence = overall_similarity
                reason = f"Moderate content similarity ({content_sim:.3f}). Manual review recommended to determine if pages should be consolidated."
            else:
                continue
            
            # Choose primary: prefer more content, then shorter URL
            wc1 = data1.get('word_count', 0) or len(data1.get('text', '').split())
            wc2 = data2.get('word_count', 0) or len(data2.get('text', '').split())
            
            if wc1 >= wc2:
                primary_url = url1
                secondary_url = url2
            else:
                primary_url = url2
                secondary_url = url1
            
            recommendations.append({
                'primary_url': primary_url,
                'secondary_url': secondary_url,
                'similarity_score': round(overall_similarity, 4),
                'recommendation_type': rec_type,
                'confidence_score': round(confidence, 4),
                'reason': reason
            })
    
    print(f"  Comparisons made: {comparisons}")
    print(f"  Consolidation candidates found: {len(recommendations)}")
    
    # Sort by similarity score (highest first)
    recommendations.sort(key=lambda x: x['similarity_score'], reverse=True)
    
    return recommendations


def main():
    args = get_args()
    crawl = load_crawl(args.crawl)
    
    # Handle different crawl formats
    if isinstance(crawl, dict):
        pages = crawl.get('pages', crawl.get('results', []))
    else:
        pages = crawl
    
    print(f"Page Consolidation Analyzer")
    print(f"  Audit: {args.audit_id} | Client: {args.client}")
    print(f"  Merge threshold: {args.threshold_merge} | Review threshold: {args.threshold_review}")
    print()
    
    recommendations = analyze_page_consolidation(pages, args.threshold_merge, args.threshold_review)
    
    if args.dry_run:
        print(f"\n[DRY RUN] Would insert {len(recommendations)} rows")
        for rec in recommendations[:20]:
            print(f"  {rec['recommendation_type'].upper()} ({rec['similarity_score']:.3f}): {rec['primary_url'][:60]} <-> {rec['secondary_url'][:60]}")
        if len(recommendations) > 20:
            print(f"  ... and {len(recommendations) - 20} more")
        emit_summary('page_consolidation_analyzer', args.audit_id, 0, status='dry_run')
        return
    
    conn = get_db(args.db)
    rows = 0
    
    try:
        # Ensure table exists
        conn.execute("""
            CREATE TABLE IF NOT EXISTS consolidation_recommendations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                audit_id INTEGER NOT NULL,
                campaign_id TEXT NOT NULL,
                primary_url TEXT NOT NULL,
                secondary_url TEXT NOT NULL,
                similarity_score REAL NOT NULL,
                recommendation_type TEXT NOT NULL,
                confidence_score REAL,
                reason TEXT,
                status TEXT DEFAULT 'pending',
                created_at TEXT DEFAULT (datetime('now'))
            )
        """)
        
        # Clear old data for this audit
        deleted = conn.execute(
            "DELETE FROM consolidation_recommendations WHERE audit_id=?", (args.audit_id,)
        ).rowcount
        if deleted:
            print(f"\n  Cleared {deleted} old recommendations for audit {args.audit_id}")
        
        if not recommendations:
            conn.execute("""
                INSERT INTO consolidation_recommendations 
                (audit_id, campaign_id, primary_url, secondary_url, similarity_score,
                 recommendation_type, confidence_score, reason, status)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (args.audit_id, args.campaign_id, "NO_CONSOLIDATION_NEEDED", "", 0.0,
                  "none", 1.0, "No pages found with sufficient similarity for consolidation", "complete"))
            rows = 1
        else:
            for rec in recommendations:
                conn.execute("""
                    INSERT INTO consolidation_recommendations 
                    (audit_id, campaign_id, primary_url, secondary_url, similarity_score,
                     recommendation_type, confidence_score, reason, status)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (args.audit_id, args.campaign_id, rec['primary_url'], rec['secondary_url'],
                      rec['similarity_score'], rec['recommendation_type'],
                      rec['confidence_score'], rec['reason'], 'pending'))
                rows += 1
        
        conn.commit()
        print(f"\n  ✅ Inserted {rows} recommendations")
        emit_summary('page_consolidation_analyzer', args.audit_id, rows)
        
    except Exception as e:
        emit_summary('page_consolidation_analyzer', args.audit_id, 0, status='error', error=str(e))
        raise
    finally:
        conn.close()


if __name__ == '__main__':
    main()
