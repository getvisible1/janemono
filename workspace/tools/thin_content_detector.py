#!/usr/bin/env python3
"""
Thin Content Detector - Thin content detection
Writes to: thin_content table
"""
import sys
import json
import sqlite3
import argparse
from pathlib import Path
import re

try:
    from tools.url_utils import normalize_url_for_audit, detect_canonical_from_crawl
except ImportError:
    sys.path.insert(0, '.')
    from tools.url_utils import normalize_url_for_audit, detect_canonical_from_crawl

sys.stdout.reconfigure(encoding='utf-8')

DB_PATH = 'data/rankings.db'

def get_args():
    parser = argparse.ArgumentParser(description='Thin content detection')
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--campaign-id', required=True)
    parser.add_argument('--crawl', required=True, help='Path to crawl JSON')
    parser.add_argument('--client', required=True)
    parser.add_argument('--db', default=DB_PATH)
    return parser.parse_args()

def load_crawl(path):
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)

def get_db(path):
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA journal_mode=WAL")
    return conn

def extract_text_content(page):
    """Extract text content from page data."""
    # Try multiple fields that might contain text content
    content_fields = ['text', 'body', 'content', 'main_content', 'page_text']
    
    text_content = ""
    
    # Try direct text fields first
    for field in content_fields:
        if field in page and page[field]:
            text_content = page[field]
            break
    
    # If no direct text field, build from paragraphs
    if not text_content and 'paragraphs' in page and page['paragraphs']:
        text_content = ' '.join(page['paragraphs'])
    
    # If still no content, use word_count if available with title/meta as fallback
    if not text_content:
        # Fallback to title and meta description
        title = page.get('title', '')
        meta_desc = page.get('meta_description', '')
        text_content = f"{title} {meta_desc}"
    
    return text_content.strip()

def count_words(text):
    """Count words in text, excluding common boilerplate."""
    if not text:
        return 0
    
    # Remove HTML tags if any
    text = re.sub(r'<[^>]+>', ' ', text)
    
    # Split into words and filter out very short ones
    words = re.findall(r'\b\w+\b', text.lower())
    
    # Filter out very common words that don't add value
    stopwords = {
        'the', 'a', 'an', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for', 
        'of', 'with', 'by', 'is', 'are', 'was', 'were', 'be', 'been', 'have', 
        'has', 'had', 'do', 'does', 'did', 'will', 'would', 'could', 'should',
        'this', 'that', 'these', 'those', 'i', 'you', 'he', 'she', 'it', 'we', 'they'
    }
    
    meaningful_words = [word for word in words if len(word) > 2 and word not in stopwords]
    
    return len(meaningful_words)

def calculate_boilerplate_percentage(page):
    """Calculate approximate boilerplate percentage."""
    # This is a simplified calculation
    # In practice, you'd compare against template patterns
    
    total_text = extract_text_content(page)
    word_count = count_words(total_text)
    
    # Estimate boilerplate based on navigation/footer patterns
    nav_links = page.get('internal_links_count', 0)
    
    # Higher nav link density suggests more boilerplate
    if word_count > 0:
        boilerplate_estimate = min(nav_links / word_count * 100, 50)  # Cap at 50%
    else:
        boilerplate_estimate = 0
    
    return round(boilerplate_estimate, 1)

def get_recommendation(word_count, boilerplate_pct):
    """Generate recommendation based on word count and boilerplate."""
    if word_count < 100:
        return "Critical: Add substantial content (200+ words minimum)"
    elif word_count < 300:
        return "Moderate: Add 100+ words of relevant content"
    elif word_count < 500:
        return "Light: Consider adding 50+ words for better depth"
    else:
        if boilerplate_pct > 40:
            return "Good length but reduce boilerplate content"
        else:
            return "Sufficient content length"

def is_actionable_content_page(page):
    """Return False for pages that should not become thin-content recs.

    Thin content is only useful when the URL is a live, indexable HTML page.
    Redirects, noindex/system pages, and canonicalized-away pages create false
    "0 word" recommendations that pollute downstream implementation planning.
    """
    status = int(page.get('status') or page.get('status_code') or 0)
    if status and status != 200:
        return False

    if page.get('is_noindex') or page.get('noindex'):
        return False
    if page.get('indexable') is False or page.get('indexable') == 0:
        return False

    content_type = str(page.get('content_type') or '').lower()
    if content_type and 'html' not in content_type:
        return False

    url = (page.get('url') or '').rstrip('/')
    try:
        from urllib.parse import urlsplit
        if (urlsplit(url).path.rstrip('/') or '/') in {'/', '/blog', '/services'}:
            return False
    except Exception:
        pass
    canonical = (page.get('canonical') or '').rstrip('/')
    if canonical and canonical != url:
        return False

    return True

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
    crawl = load_crawl(args.crawl)
    conn = get_db(args.db)
    
    rows = 0
    try:
        # Delete existing data
        conn.execute("DELETE FROM thin_content WHERE audit_id = ?", (args.audit_id,))

        canonical_domain = detect_canonical_from_crawl(args.crawl)
        if canonical_domain:
            print(f"Using canonical host for thin content: {canonical_domain}")

        # Load page classifications and skip non-core/support/archive pages.
        # These pages are naturally thin or not useful for this analysis.
        skip_types = {
            'utility', 'homepage', 'home', 'contact', 'terms_policy',
            'category', 'about', 'placeholder'
        }
        # Legacy compatibility only. Current classifier mostly uses page_type, not sub_type.
        skip_subtypes = {'contact', 'privacy', 'terms', 'sitemap'}
        utility_urls = set()
        try:
            cls_rows = conn.execute(
                "SELECT url, page_type, sub_type FROM page_classifications WHERE audit_id = ?",
                (args.audit_id,)
            ).fetchall()
            for url, ptype, subtype in cls_rows:
                normalized = normalize_url_for_audit(url, args.audit_id, args.db, args.crawl)
                if ptype in skip_types or (subtype and subtype.lower() in skip_subtypes):
                    utility_urls.add(normalized)
            print(f"Skipping {len(utility_urls)} utility/homepage pages from thin content analysis")
        except Exception:
            pass  # If no classifications, analyze everything
        
        # NOTE: Canonical mismatch pages (canonical != self URL) are handled
        # at the crawler level via url_utils.is_redirect_page(). They never
        # reach this tool if the crawl data is clean.
        
        critical_pages = 0
        thin_pages = 0
        light_pages = 0
        skipped = 0
        
        # Process each page
        for page in crawl['pages']:
            raw_url = page['url']
            url = normalize_url_for_audit(raw_url, args.audit_id, args.db, args.crawl)
            if not is_actionable_content_page(page):
                skipped += 1
                continue
            
            # Skip utility pages (contact, privacy, terms, etc.) — naturally thin
            if url in utility_urls:
                skipped += 1
                continue
            

            
            # Extract and count words
            text_content = extract_text_content(page)
            word_count = count_words(text_content)
            
            # Use existing word_count if available and more accurate
            if 'word_count' in page and page['word_count'] > word_count:
                word_count = page['word_count']
            
            # Calculate boilerplate percentage
            boilerplate_pct = calculate_boilerplate_percentage(page)
            unique_content_pct = round(100 - boilerplate_pct, 1)
            
            # Get recommendation
            recommendation = get_recommendation(word_count, boilerplate_pct)
            
            # Only insert pages that need attention (under 500 words)
            if word_count < 500:
                conn.execute("""
                    INSERT INTO thin_content (
                        audit_id, url, word_count, boilerplate_pct, 
                        unique_content_pct, recommendation, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, datetime('now'))
                """, (
                    args.audit_id, url, word_count, boilerplate_pct,
                    unique_content_pct, recommendation
                ))
                
                rows += 1
                
                # Count by severity
                if word_count < 100:
                    critical_pages += 1
                elif word_count < 300:
                    thin_pages += 1
                else:
                    light_pages += 1
        
        conn.commit()
        
        # Print summary
        total_pages = len(crawl['pages'])
        print(f"Thin content analysis completed:")
        print(f"  Total pages analyzed: {total_pages}")
        print(f"  Pages with content issues: {rows}")
        print(f"  Critical (<100 words): {critical_pages}")
        print(f"  Thin (100-299 words): {thin_pages}")
        print(f"  Light (300-499 words): {light_pages}")
        print(f"  Adequate (500+ words): {total_pages - rows - skipped}")
        print(f"  Skipped (utility/homepage/canonical-mismatch): {skipped}")
        
        emit_summary('thin_content_detector', args.audit_id, rows)
        
    except Exception as e:
        emit_summary('thin_content_detector', args.audit_id, 0, 'error', str(e))
        sys.exit(1)
    finally:
        conn.close()

if __name__ == '__main__':
    main()
