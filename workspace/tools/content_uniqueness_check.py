#!/usr/bin/env python3
"""
Content Uniqueness Check — High-performance content duplicate detection using TF-IDF
Writes to: content_uniqueness table
"""
import sys
import json
import sqlite3
import argparse
from pathlib import Path
import re
import math
import time
from collections import defaultdict, Counter
from datetime import datetime
import random
from urllib.parse import urlsplit

sys.stdout.reconfigure(encoding='utf-8')

DB_PATH = 'data/rankings.db'

# Expanded location terms to strip for location-specific comparison
LOCATION_TERMS = [
    'orange county', 'los angeles', 'san diego', 'san francisco', 'sacramento',
    'seattle', 'portland', 'phoenix', 'las vegas', 'denver',
    'anaheim', 'irvine', 'santa ana', 'huntington beach', 'fullerton',
    'costa mesa', 'newport beach', 'tustin', 'yorba linda', 'lake forest',
    'mission viejo', 'laguna', 'san clemente', 'dana point', 'corona',
    'riverside', 'temecula', 'bellevue', 'tacoma', 'redmond', 'kirkland',
    'everett', 'kent', 'renton', 'auburn', 'federal way',
    'southern california', 'northern california', 'so cal', 'socal',
    'california', 'washington', 'oregon', 'arizona', 'nevada', 'colorado',
    'long beach', 'pasadena', 'glendale', 'burbank', 'torrance',
]

def get_args():
    parser = argparse.ArgumentParser(description='Content Uniqueness Check — TF-IDF duplicate detection')
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--campaign-id', required=True)
    parser.add_argument('--crawl', required=True, help='Path to crawl JSON')
    parser.add_argument('--client', required=True)
    parser.add_argument('--db', default=DB_PATH)
    parser.add_argument('--limit', type=int, help='Limit number of pages for testing')
    parser.add_argument('--boilerplate-threshold', type=float, default=0.5, help='Boilerplate detection threshold')
    parser.add_argument('--min-similarity', type=float, default=0.75, help='Minimum body similarity to store. Default suppresses broad SIMILAR noise and keeps near-duplicates/duplicates.')
    return parser.parse_args()

def load_crawl(path):
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)

def get_db(path):
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA journal_mode=WAL")
    return conn

def ensure_audit_id_column(conn):
    """Add audit_id column to content_uniqueness table if it doesn't exist."""
    try:
        conn.execute("SELECT audit_id FROM content_uniqueness LIMIT 1")
    except sqlite3.OperationalError:
        # Column doesn't exist, add it
        conn.execute("ALTER TABLE content_uniqueness ADD COLUMN audit_id INTEGER")
        conn.commit()
        print("Added audit_id column to content_uniqueness table")

class TFIDFSimilarity:
    """Pure Python TF-IDF implementation with cosine similarity."""
    
    def __init__(self):
        self.vocabulary = {}
        self.idf_scores = {}
        self.documents = []
    
    def _tokenize(self, text):
        """Simple tokenization - split on whitespace and punctuation."""
        if not text:
            return []
        # Convert to lowercase and split on non-alphanumeric chars
        tokens = re.findall(r'\b[a-zA-Z0-9]+\b', text.lower())
        return tokens
    
    def _compute_tf(self, doc_tokens):
        """Compute term frequency for a document."""
        tf = Counter(doc_tokens)
        doc_length = len(doc_tokens)
        
        # Normalize by document length
        for term in tf:
            tf[term] = tf[term] / doc_length
        return tf
    
    def _compute_idf(self, documents):
        """Compute inverse document frequency for all terms."""
        doc_count = len(documents)
        term_doc_count = Counter()
        
        # Count how many documents each term appears in
        for doc_tokens in documents:
            unique_terms = set(doc_tokens)
            for term in unique_terms:
                term_doc_count[term] += 1
        
        # Compute IDF scores
        idf_scores = {}
        for term, doc_freq in term_doc_count.items():
            # Smoothed IDF to avoid zeroing out shared terms in pairwise comparisons
            idf_scores[term] = math.log((doc_count + 1) / (doc_freq + 1)) + 1
        
        return idf_scores
    
    def fit_transform(self, texts):
        """Fit the model and transform texts to TF-IDF vectors."""
        if not texts:
            return []
        
        # Tokenize all documents
        self.documents = [self._tokenize(text) for text in texts]
        
        # Build vocabulary
        all_terms = set()
        for doc_tokens in self.documents:
            all_terms.update(doc_tokens)
        
        self.vocabulary = {term: idx for idx, term in enumerate(sorted(all_terms))}
        
        # Compute IDF scores
        self.idf_scores = self._compute_idf(self.documents)
        
        # Transform documents to TF-IDF vectors
        vectors = []
        vocab_size = len(self.vocabulary)
        
        for doc_tokens in self.documents:
            vector = [0.0] * vocab_size
            tf_scores = self._compute_tf(doc_tokens)
            
            for term, tf_score in tf_scores.items():
                if term in self.vocabulary:
                    idx = self.vocabulary[term]
                    tfidf_score = tf_score * self.idf_scores[term]
                    vector[idx] = tfidf_score
            
            vectors.append(vector)
        
        return vectors
    
    @staticmethod
    def cosine_similarity(vec1, vec2):
        """Compute cosine similarity between two vectors."""
        if not vec1 or not vec2:
            return 0.0
        
        # Dot product
        dot_product = sum(a * b for a, b in zip(vec1, vec2))
        
        # Magnitudes
        mag1 = math.sqrt(sum(a * a for a in vec1))
        mag2 = math.sqrt(sum(a * a for a in vec2))
        
        if mag1 == 0.0 or mag2 == 0.0:
            return 0.0
        
        return dot_product / (mag1 * mag2)

def extract_page_text(page):
    """Extract text content from a crawl page, handling multiple field formats."""
    # Try sections (our crawler format)
    sections = page.get('sections', [])
    if sections:
        parts = []
        for section in sections:
            h2 = section.get('h2', '')
            if h2 and h2 != '__intro__':
                parts.append(h2)
            for para in section.get('paragraphs', []):
                if para and len(para.strip()) > 10:
                    parts.append(para.strip())
        text = '\n'.join(parts)
        if len(text) >= 200:
            return text, False
    
    # Try paragraphs array
    paragraphs = page.get('paragraphs', [])
    if paragraphs:
        text = '\n'.join(str(p) for p in paragraphs if p)
        if len(text) >= 200:
            return text, False
    
    # Return whatever we have, flagged as thin if <200 chars
    final_text = '\n'.join(str(p) for p in paragraphs) if paragraphs else ''
    return final_text, len(final_text) < 200

def detect_boilerplate(pages, threshold=0.5):
    """Find paragraphs that appear on more than threshold% of pages."""
    paragraph_counts = Counter()
    total_pages = len(pages)
    
    for page in pages:
        text, _ = extract_page_text(page)
        if not text:
            continue
        
        # Split into sentences for more granular detection
        sentences = []
        for para in text.split('\n'):
            para = para.strip()
            if len(para) > 100:  # Only look at substantial paragraphs
                for sentence in para.split('.'):
                    sentence = sentence.strip()
                    if len(sentence) > 50:
                        # Normalize whitespace and punctuation
                        normalized = ' '.join(sentence.split()).lower()
                        sentences.append(normalized)
        
        # Count unique sentences per page
        unique_sentences = set(sentences)
        for sentence in unique_sentences:
            paragraph_counts[sentence] += 1
    
    # Find sentences that appear on more than threshold% of pages
    boilerplate = set()
    min_occurrences = max(2, int(total_pages * threshold))
    
    for sentence, count in paragraph_counts.items():
        if count >= min_occurrences:
            boilerplate.add(sentence)
    
    return boilerplate

def remove_boilerplate(text, boilerplate_set):
    """Remove boilerplate sentences from text."""
    if not text or not boilerplate_set:
        return text
    
    # Split text into sentences and filter out boilerplate
    result_sentences = []
    for para in text.split('\n'):
        para = para.strip()
        if len(para) > 100:
            para_sentences = []
            for sentence in para.split('.'):
                sentence = sentence.strip()
                if len(sentence) > 10:
                    normalized = ' '.join(sentence.split()).lower()
                    if normalized not in boilerplate_set:
                        para_sentences.append(sentence)
            
            if para_sentences:
                result_sentences.append('. '.join(para_sentences) + '.')
        else:
            result_sentences.append(para)
    
    return '\n'.join(result_sentences)

def compare_pages(page_a, page_b, boilerplate_set=None, tfidf_model=None):
    """Compare two pages for content similarity using TF-IDF."""
    # Extract and clean text
    text_a, is_thin_a = extract_page_text(page_a)
    text_b, is_thin_b = extract_page_text(page_b)
    
    # Remove boilerplate
    if boilerplate_set:
        text_a = remove_boilerplate(text_a, boilerplate_set)
        text_b = remove_boilerplate(text_b, boilerplate_set)
    
    # Compute body similarity using TF-IDF
    if tfidf_model and text_a and text_b:
        vectors = tfidf_model.fit_transform([text_a, text_b])
        if len(vectors) >= 2:
            body_sim = TFIDFSimilarity.cosine_similarity(vectors[0], vectors[1])
        else:
            body_sim = 0.0
    else:
        body_sim = 0.0
    
    # H2 structure similarity
    h2_a = ' | '.join(page_a.get('h2s', []))
    h2_b = ' | '.join(page_b.get('h2s', []))
    from difflib import SequenceMatcher
    h2_sim = SequenceMatcher(None, h2_a, h2_b).ratio() if h2_a or h2_b else 0.0
    
    # Title similarity
    title_a = page_a.get('title', '').lower()
    title_b = page_b.get('title', '').lower()
    title_sim = SequenceMatcher(None, title_a, title_b).ratio()
    
    # Word counts
    wc_a = len(text_a.split()) if text_a else 0
    wc_b = len(text_b.split()) if text_b else 0
    
    return {
        'body_similarity': body_sim,
        'h2_similarity': h2_sim,
        'title_similarity': title_sim,
        'word_count_a': wc_a,
        'word_count_b': wc_b,
        'thin_content_a': is_thin_a,
        'thin_content_b': is_thin_b,
    }

def get_verdict(body_similarity):
    """Get verdict based on body similarity."""
    if body_similarity > 0.9:
        return 'DUPLICATE'
    elif body_similarity > 0.75:
        return 'NEAR-DUPLICATE'
    elif body_similarity > 0.5:
        return 'SIMILAR'
    else:
        return 'UNIQUE'

def group_pages_by_pattern(pages):
    """Group pages by URL pattern (first path segment)."""
    groups = defaultdict(list)
    
    for page in pages:
        url = page.get('url', '')
        if not url:
            continue
        
        # Extract first path segment
        try:
            if '//' in url:
                path_part = url.split('//', 1)[1]
            else:
                path_part = url
            
            # Remove domain
            if '/' in path_part:
                path_segments = path_part.split('/')
                if len(path_segments) > 1:
                    first_segment = '/' + path_segments[1] + '/'
                else:
                    first_segment = '/homepage/'
            else:
                first_segment = '/homepage/'
        except:
            first_segment = '/other/'
        
        groups[first_segment].append(page)
    
    return groups

def is_actionable_content_page(page):
    status = int(page.get('status') or page.get('status_code') or 0)
    if status and status != 200:
        return False
    if page.get('is_noindex') or page.get('noindex'):
        return False
    if page.get('indexable') is False or page.get('indexable') == 0:
        return False
    url = (page.get('url') or '').rstrip('/')
    if (urlsplit(url).path.rstrip('/') or '/') in {'/', '/blog', '/services'}:
        return False
    canonical = (page.get('canonical') or '').rstrip('/')
    if canonical and canonical != url:
        return False
    return True

def run_content_uniqueness_check(crawl, audit_id, campaign_id, limit=None, min_similarity=0.75):
    """Main function to run content uniqueness check."""
    # Set deterministic seed for reproducible results
    random.seed(42)
    
    all_pages = crawl.get('pages', [])
    if not all_pages:
        return []
    
    # Filter pages with meaningful content
    pages = []
    for page in all_pages:
        if not is_actionable_content_page(page):
            continue
        url = page.get('url', '').strip()
        text, is_thin = extract_page_text(page)
        if url and text:
            pages.append(page)
    
    # Apply limit if specified
    if limit and limit > 0:
        random.seed(42)
        if len(pages) > limit:
            pages = random.sample(pages, limit)
    
    if len(pages) < 2:
        return []
    
    # Group pages by URL pattern
    url_groups = group_pages_by_pattern(pages)
    
    # Detect boilerplate content
    boilerplate_set = detect_boilerplate(pages, threshold=0.5)
    
    all_results = []
    comparison_pairs = set()
    tfidf_model = TFIDFSimilarity()
    
    # Compare within each group
    for group_name, group_pages in url_groups.items():
        if len(group_pages) < 2:
            continue
        
        # For large groups, sample to avoid n^2 explosion
        if len(group_pages) > 50:
            random.seed(42)
            for page_a in group_pages:
                available_pages = [p for p in group_pages if p != page_a]
                sample_size = min(20, len(available_pages))
                sample_pages = random.sample(available_pages, sample_size)
                
                for page_b in sample_pages:
                    url_a = page_a.get('url', '')
                    url_b = page_b.get('url', '')
                    pair = tuple(sorted([url_a, url_b]))
                    
                    if pair in comparison_pairs:
                        continue
                    comparison_pairs.add(pair)
                    
                    comparison = compare_pages(page_a, page_b, boilerplate_set, tfidf_model)
                    verdict = get_verdict(comparison['body_similarity'])
                    
                    if comparison['body_similarity'] >= min_similarity:
                        all_results.append({
                            'url_a': url_a,
                            'url_b': url_b,
                            'comparison': comparison,
                            'verdict': verdict,
                            'group': group_name,
                        })
        else:
            # Full pairwise comparison for smaller groups
            for i, page_a in enumerate(group_pages):
                for page_b in group_pages[i+1:]:
                    url_a = page_a.get('url', '')
                    url_b = page_b.get('url', '')
                    pair = tuple(sorted([url_a, url_b]))
                    
                    if pair in comparison_pairs:
                        continue
                    comparison_pairs.add(pair)
                    
                    comparison = compare_pages(page_a, page_b, boilerplate_set, tfidf_model)
                    verdict = get_verdict(comparison['body_similarity'])
                    
                    if comparison['body_similarity'] >= min_similarity:
                        all_results.append({
                            'url_a': url_a,
                            'url_b': url_b,
                            'comparison': comparison,
                            'verdict': verdict,
                            'group': group_name,
                        })
    
    return all_results

def save_to_database(conn, audit_id, campaign_id, client_name, crawl_path, results):
    """Save results to database."""
    cursor = conn.cursor()
    
    # Clear existing results for this audit
    cursor.execute("DELETE FROM content_uniqueness WHERE audit_id = ?", (audit_id,))
    
    # Insert new results
    scan_date = datetime.now().isoformat()
    
    inserted = 0
    for result in results:
        cursor.execute("""
            INSERT INTO content_uniqueness (
                audit_id, campaign_id, client_name, url_a, url_b, body_similarity,
                h2_similarity, title_similarity, word_count_a, word_count_b,
                url_group, verdict, scan_date, crawl_path
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            audit_id, campaign_id, client_name, result['url_a'], result['url_b'],
            result['comparison']['body_similarity'], result['comparison']['h2_similarity'],
            result['comparison']['title_similarity'], result['comparison']['word_count_a'],
            result['comparison']['word_count_b'], result['group'], result['verdict'],
            scan_date, crawl_path
        ))
        inserted += 1
    
    return inserted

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

def main():
    args = get_args()
    
    try:
        crawl = load_crawl(args.crawl)
        conn = get_db(args.db)
        
        # Ensure audit_id column exists
        ensure_audit_id_column(conn)
        
        # Run content uniqueness check
        results = run_content_uniqueness_check(crawl, args.audit_id, args.campaign_id, args.limit, args.min_similarity)
        
        # Save to database
        rows = save_to_database(conn, args.audit_id, args.campaign_id, args.client, args.crawl, results)
        
        conn.commit()
        emit_summary('content_uniqueness_check', args.audit_id, rows)
        
    except Exception as e:
        emit_summary('content_uniqueness_check', args.audit_id, 0, 'error', str(e))
        sys.exit(1)
    finally:
        if 'conn' in locals():
            conn.close()

if __name__ == '__main__':
    main()
