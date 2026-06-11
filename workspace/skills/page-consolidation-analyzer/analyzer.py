"""
Page Consolidation Analyzer v2 — Gemini embedding-based page similarity detection
Identifies pages that should be merged based on semantic content similarity.
Writes to: page_embeddings, page_similarities, consolidation_recommendations
Feeds into: content_disposition engine (MERGE decisions)
"""
import sqlite3
import requests
import json
import numpy as np
import os
import re
import sys
import csv
import argparse
import time
from datetime import datetime

sys.stdout.reconfigure(encoding='utf-8')

# Configuration
# Embedding cosine similarity measures topical/tone similarity. Same-domain pages
# naturally score 88-95% due to shared vocabulary, entities, and writing style.
# We require BOTH high embedding similarity AND high text-token overlap to flag
# a real duplicate. See lessons.md (2026-04-06 consolidation thresholds).
SIMILARITY_THRESHOLD_MERGE = 0.97      # Auto-recommend merge only when embedding is very high
SIMILARITY_THRESHOLD_REVIEW = 0.94     # Flag for manual review
TEXT_OVERLAP_MERGE = 0.55              # Must share 55%+ of content word tokens to merge
TEXT_OVERLAP_REVIEW = 0.35             # Must share 35%+ of content word tokens to review
MIN_WORD_COUNT = 200                   # Skip thin pages
GEMINI_MODEL = "models/gemini-embedding-001"
BATCH_DELAY = 0.1                      # Seconds between API calls (rate limit)

# Common English stopwords — excluded from text overlap comparison
STOPWORDS = set("""
a about above after again against all am an and any are as at be because been before being below between
both but by could did do does doing down during each few for from further had has have having he her here hers
herself him himself his how i if in into is it its itself just me more most my myself no nor not now of off
on once only or other our ours ourselves out over own same she should so some such than that the their theirs
them themselves then there these they this those through to too under until up very was we were what when where
which while who whom why will with would you your yours yourself yourselves
""".split())

# Paths
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'data', 'rankings.db')
CREDENTIALS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '.credentials')


def get_args():
    parser = argparse.ArgumentParser(description='Page Consolidation Analyzer — semantic similarity detection via Gemini embeddings')
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--campaign-id', required=True)
    parser.add_argument('--crawl', required=True, help='Path to crawl JSON')
    parser.add_argument('--client', required=True)
    parser.add_argument('--db', default=DB_PATH)
    parser.add_argument('--output', help='Output CSV file')
    parser.add_argument('--limit', type=int, help='Limit pages for testing')
    return parser.parse_args()


def load_gemini_api_key():
    """Load Gemini API key from credentials"""
    with open(CREDENTIALS_PATH, 'r') as f:
        content = f.read()
        for line in content.split('\n'):
            if 'API Key:' in line and 'AIzaSy' in line:
                return line.split('API Key:')[-1].strip()
    raise ValueError("Gemini API key not found in .credentials")


def get_page_embedding(text_content, api_key):
    """Generate Gemini embedding for page content"""
    url = f"[URL_REDACTED]"
    
    text_content = re.sub(r'\s+', ' ', text_content.strip())[:8000]
    
    payload = {
        "content": {
            "parts": [{"text": text_content}]
        },
        "taskType": "RETRIEVAL_DOCUMENT"
    }
    
    try:
        response = requests.post(url, json=payload, timeout=30)
        if response.status_code == 200:
            result = response.json()
            embedding = result.get('embedding', {}).get('values', [])
            return np.array(embedding)
        elif response.status_code == 429:
            print(f"  Rate limited — waiting 5s...")
            time.sleep(5)
            response = requests.post(url, json=payload, timeout=30)
            if response.status_code == 200:
                result = response.json()
                return np.array(result.get('embedding', {}).get('values', []))
            return None
        else:
            print(f"  Gemini API error: {response.status_code}")
            return None
    except Exception as e:
        print(f"  Error getting embedding: {e}")
        return None


def calculate_text_overlap(text1, text2):
    """Jaccard similarity over content word sets (after stopword removal).
    
    This measures how much actual VOCABULARY the two pages share, excluding
    filler words. A score of 0.25 means only 25% of meaningful words overlap
    — not a duplicate. A score of 0.70+ means most of the meaningful content
    is the same.
    """
    def tokens(txt):
        import re
        words = re.findall(r"[a-z][a-z']{2,}", (txt or '').lower())
        return {w for w in words if w not in STOPWORDS}
    
    set1 = tokens(text1)
    set2 = tokens(text2)
    if not set1 or not set2:
        return 0.0
    intersection = set1 & set2
    union = set1 | set2
    return len(intersection) / len(union) if union else 0.0


def calculate_cosine_similarity(embedding1, embedding2):
    if embedding1 is None or embedding2 is None:
        return 0.0
    dot_product = np.dot(embedding1, embedding2)
    norm1 = np.linalg.norm(embedding1)
    norm2 = np.linalg.norm(embedding2)
    if norm1 == 0 or norm2 == 0:
        return 0.0
    return float(dot_product / (norm1 * norm2))


def extract_page_text(page):
    """Extract clean unique content from a crawl page, stripping nav/footer boilerplate."""
    text = ''
    
    # Priority 1: sections (H2-grouped content, cleanest signal)
    sections = page.get('sections', [])
    if sections:
        parts = []
        for s in sections:
            if isinstance(s, dict):
                h2 = s.get('h2', '')
                if h2 and h2 != '__intro__':
                    parts.append(h2)
                for p in s.get('paragraphs', []):
                    if p and len(str(p).strip()) > 20:
                        parts.append(str(p).strip())
        text = '\n'.join(parts)
    
    # Priority 2: paragraphs if sections were sparse
    if len(text) < 200:
        paragraphs = page.get('paragraphs', [])
        if paragraphs:
            clean = [str(p).strip() for p in paragraphs if p and len(str(p).strip()) > 20]
            candidate = '\n'.join(clean)
            if len(candidate) > len(text):
                text = candidate
    
    # Priority 3: body_text as last resort
    if len(text) < 200:
        body = page.get('body_text', '')
        if body and len(body) > len(text):
            text = body
    
    # ALWAYS strip boilerplate from whatever we extracted
    text = strip_boilerplate(text, page)
    
    return text


# Site-wide boilerplate patterns to strip from ALL extracted text
BOILERPLATE_PATTERNS = [
    # CTA form block
    r'(?:Get A Case Review|Best Number To Reach You|City where case is located|Tell Us About Your Case|Please prove you are human by selecting the \w+)',
    # Address blocks  
    r'Los Angeles\s*11400 W\. Olympic Blvd.*?CA \d{5}',
    r'Van Nuys\s*6454 Van Nuys Blvd.*?CA \d{5}',
    # Phone patterns
    r'\(?866\)?[\s-]*713[\s-]*2159',
    r'CALL NOW\s*',
    # Nav/menu
    r'Menu\s+',
    # Common CTA phrases
    r'Arrested\?\s*(?:Charged [Ww]ith [Aa] [Cc]rime\?\s*)?',
    r'(?:Or Charged With Drunk Driving.*?)?CALL NOW\s*(?:Firearms Defense(?:\s+Attorney)?\s*)?',
    # Location footers
    r'Locations We Serve',
    r'Practice Areas\s*$',
    # Ready to win
    r'Ready to Win Together\?',
    r'City Where Case Is Located',
    r'Tell Us About Your Case…?',
]


def strip_boilerplate(text, page=None):
    """Remove nav, menu, footer, CTA, and repeated site-wide text."""
    for pattern in BOILERPLATE_PATTERNS:
        text = re.sub(pattern, '', text, flags=re.IGNORECASE | re.DOTALL)
    
    # Strip footer after last real content marker
    footer_markers = [
        'All Rights Reserved', 'Privacy Policy', 'Terms of Service',
        'Terms and Conditions', '© 20', 'Copyright 20',
        'Follow Us', 'Connect With Us'
    ]
    for marker in footer_markers:
        idx = text.rfind(marker)
        if idx > len(text) * 0.6:
            text = text[:idx]
            break
    
    # Collapse whitespace
    text = re.sub(r'\s+', ' ', text).strip()
    
    return text


def ensure_tables(conn):
    """Create tables if they don't exist."""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS page_embeddings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            audit_id INTEGER,
            campaign_id TEXT,
            url TEXT NOT NULL,
            page_title TEXT,
            word_count INTEGER,
            embedding BLOB,
            embedding_model TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(audit_id, url)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS page_similarities (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            audit_id INTEGER,
            campaign_id TEXT,
            page1_url TEXT NOT NULL,
            page2_url TEXT NOT NULL,
            similarity_score REAL,
            text_overlap_score REAL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(audit_id, page1_url, page2_url)
        )
    """)
    # Add column if upgrading from older schema
    try:
        conn.execute("ALTER TABLE page_similarities ADD COLUMN text_overlap_score REAL")
    except sqlite3.OperationalError:
        pass
    conn.execute("""
        CREATE TABLE IF NOT EXISTS consolidation_recommendations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            audit_id INTEGER,
            campaign_id TEXT,
            primary_url TEXT NOT NULL,
            secondary_url TEXT NOT NULL,
            similarity_score REAL,
            recommendation_type TEXT,
            confidence_score REAL,
            reason TEXT,
            status TEXT DEFAULT 'pending',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_pagesim_audit ON page_similarities(audit_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_consrec_audit ON consolidation_recommendations(audit_id)")
    conn.commit()


def run_analysis(crawl_data, audit_id, campaign_id, conn, limit=None):
    """Main analysis: embed pages, compare, find merge candidates."""
    api_key = load_gemini_api_key()
    
    pages = crawl_data.get('pages', [])
    
    # Filter to 200-status pages with enough content
    eligible = []
    for p in pages:
        status = p.get('status', p.get('status_code'))
        if status is not None and status != 200:
            continue
        word_count = p.get('word_count', 0)
        if word_count < MIN_WORD_COUNT:
            continue
        text = extract_page_text(p)
        if len(text) < 200:
            continue
        # After boilerplate strip, must still have meaningful content
        if len(text.strip()) < 100:
            continue
        eligible.append({
            'url': p['url'],
            'title': p.get('title', ''),
            'text': text,
            'word_count': word_count,
        })
    
    if limit:
        eligible = eligible[:limit]
    
    # Detect soft-404s: pages serving identical content to the homepage
    homepage_text = None
    for p in eligible:
        if p['url'].rstrip('/').count('/') == 2:  # Just scheme://domain
            homepage_text = p['text']
            break
    
    if homepage_text:
        soft404_count = 0
        filtered = []
        for p in eligible:
            # If page text matches homepage exactly (after strip), it's a soft 404
            if p['url'] != eligible[0]['url'] and p['text'] == homepage_text:
                soft404_count += 1
                continue
            filtered.append(p)
        if soft404_count:
            print(f"  Filtered {soft404_count} soft-404 pages (serve homepage content)")
        eligible = filtered
    
    print(f"Eligible pages for embedding: {len(eligible)}")
    
    # Clear old data for this audit
    conn.execute("DELETE FROM page_embeddings WHERE audit_id=?", (audit_id,))
    conn.execute("DELETE FROM page_similarities WHERE audit_id=?", (audit_id,))
    conn.execute("DELETE FROM consolidation_recommendations WHERE audit_id=?", (audit_id,))
    conn.commit()
    
    # Phase 1: Generate embeddings
    embeddings = {}
    for i, page in enumerate(eligible):
        if (i + 1) % 50 == 0 or i == 0:
            print(f"  Embedding {i+1}/{len(eligible)}...")
        
        embedding = get_page_embedding(page['text'], api_key)
        if embedding is not None and len(embedding) > 0:
            embeddings[page['url']] = embedding
            
            conn.execute("""
                INSERT OR REPLACE INTO page_embeddings 
                (audit_id, campaign_id, url, page_title, word_count, embedding, embedding_model)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (audit_id, campaign_id, page['url'], page['title'],
                  page['word_count'], embedding.tobytes(), GEMINI_MODEL))
        
        time.sleep(BATCH_DELAY)
    
    conn.commit()
    print(f"  Embeddings generated: {len(embeddings)}")
    
    # Phase 2: Calculate pairwise similarities (only store above review threshold)
    urls = list(embeddings.keys())
    similarities_stored = 0
    recommendations = []
    
    print(f"  Comparing {len(urls)} pages ({len(urls) * (len(urls)-1) // 2} pairs)...")
    
    # Build a text-lookup for Jaccard
    page_text = {p['url']: p['text'] for p in eligible}
    
    for i in range(len(urls)):
        for j in range(i + 1, len(urls)):
            url1, url2 = urls[i], urls[j]
            sim = calculate_cosine_similarity(embeddings[url1], embeddings[url2])
            
            # Only go deeper if embeddings are high enough to matter
            if sim < SIMILARITY_THRESHOLD_REVIEW:
                continue
            
            # Calculate actual text overlap (Jaccard on content words)
            overlap = calculate_text_overlap(page_text.get(url1, ''), page_text.get(url2, ''))
            
            # Require BOTH high embedding AND meaningful text overlap.
            # This filters out same-domain "tone match" false positives.
            if overlap < TEXT_OVERLAP_REVIEW:
                continue
            
            # Ensure consistent ordering
            if url1 > url2:
                url1, url2 = url2, url1
            
            conn.execute("""
                INSERT OR REPLACE INTO page_similarities 
                (audit_id, campaign_id, page1_url, page2_url, similarity_score, text_overlap_score)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (audit_id, campaign_id, url1, url2, round(sim, 4), round(overlap, 4)))
            similarities_stored += 1
            
            # Generate recommendation based on BOTH signals
            if sim >= SIMILARITY_THRESHOLD_MERGE and overlap >= TEXT_OVERLAP_MERGE:
                rec_type = "merge"
                confidence = min(0.95, (sim + overlap) / 2)
                reason = (f"High embedding similarity ({sim:.1%}) AND strong text overlap "
                         f"({overlap:.1%}). Pages share most vocabulary and should be consolidated.")
            else:
                rec_type = "review"
                confidence = (sim + overlap) / 2 * 0.7
                reason = (f"Embedding similarity {sim:.1%}, text overlap {overlap:.1%}. "
                         f"Moderate duplication risk — manual review recommended.")
            
            conn.execute("""
                INSERT INTO consolidation_recommendations
                (audit_id, campaign_id, primary_url, secondary_url, similarity_score,
                 recommendation_type, confidence_score, reason, status)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending')
            """, (audit_id, campaign_id, url1, url2, round(sim, 4),
                  rec_type, round(confidence, 3), reason))
            
            recommendations.append({
                'page1_url': url1,
                'page2_url': url2,
                'similarity': round(sim, 4),
                'text_overlap': round(overlap, 4),
                'type': rec_type,
                'confidence': round(confidence, 3),
                'reason': reason,
            })
    
    conn.commit()
    
    return {
        'pages_embedded': len(embeddings),
        'pairs_above_threshold': similarities_stored,
        'merge_candidates': len([r for r in recommendations if r['type'] == 'merge']),
        'review_candidates': len([r for r in recommendations if r['type'] == 'review']),
        'recommendations': recommendations,
    }


def export_csv(recommendations, output_path):
    """Export recommendations to CSV."""
    with open(output_path, 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['Page 1 URL', 'Page 2 URL', 'Similarity', 'Recommendation', 'Confidence', 'Reason'])
        for r in sorted(recommendations, key=lambda x: x['similarity'], reverse=True):
            w.writerow([r['page1_url'], r['page2_url'], f"{r['similarity']:.1%}",
                       r['type'].upper(), f"{r['confidence']:.1%}", r['reason']])


def main():
    args = get_args()
    
    # Load crawl
    with open(args.crawl, 'r', encoding='utf-8') as f:
        crawl_data = json.load(f)
    
    conn = sqlite3.connect(args.db)
    conn.execute("PRAGMA journal_mode=WAL")
    ensure_tables(conn)
    
    result = run_analysis(crawl_data, args.audit_id, args.campaign_id, conn, args.limit)
    
    # Export if requested
    if args.output and result['recommendations']:
        export_csv(result['recommendations'], args.output)
    
    output = {
        'tool': 'page_consolidation_analyzer',
        'version': '2.0',
        'audit_id': args.audit_id,
        'status': 'ok',
        'pages_embedded': result['pages_embedded'],
        'pairs_above_threshold': result['pairs_above_threshold'],
        'merge_candidates': result['merge_candidates'],
        'review_candidates': result['review_candidates'],
    }
    
    print(json.dumps(output))
    
    # Print top findings
    if result['recommendations']:
        print(f"\nTop similarity pairs:")
        for r in sorted(result['recommendations'], key=lambda x: x['similarity'], reverse=True)[:10]:
            print(f"  [{r['type'].upper()}] {r['similarity']:.1%} — {r['page1_url'][:50]}")
            print(f"       vs {r['page2_url'][:50]}")
    
    conn.close()


if __name__ == '__main__':
    main()
