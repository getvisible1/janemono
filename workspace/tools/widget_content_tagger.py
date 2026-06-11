#!/usr/bin/env python3
"""
Widget Content Tagger

Detects page builder/widget systems used on crawled pages and tags text blocks
with their container type. Useful for understanding content structure and
informing content recommendations.

Usage:
    python tools/widget_content_tagger.py --crawl path/to/crawl.json [--audit-id N] [--db]

Detects:
    - Elementor (elementor-widget, elementor-element, etc.)
    - WPBakery/Visual Composer (vc_row, vc_column, wpb_text_column, etc.)  
    - Gutenberg blocks (wp-block-, has-text-align, block comments)
    - Divi (et_pb_module, et_pb_text, et_pb_section)
    - Raw HTML/post body (default if no builder detected)

Stores results in widget_detection table in rankings.db
"""

import sys
import json
import sqlite3
import gzip
import argparse
from pathlib import Path
from datetime import datetime
import re

def setup_stdout():
    """Configure stdout for UTF-8 encoding"""
    sys.stdout.reconfigure(encoding='utf-8')

def init_database():
    """Initialize the widget_detection table (use existing schema)"""
    conn = sqlite3.connect('data/rankings.db')
    cursor = conn.cursor()
    
    # Check if table exists and get its schema
    cursor.execute("PRAGMA table_info(widget_detection)")
    columns = cursor.fetchall()
    
    if columns:
        print(f"Using existing widget_detection table")
        column_names = [col[1] for col in columns]
        print(f"Columns: {column_names}")
    else:
        # Create new table with the established schema
        cursor.execute("""
            CREATE TABLE widget_detection (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                audit_id INTEGER,
                url TEXT NOT NULL,
                page_builder TEXT,
                widgets_found INTEGER,
                widget_data TEXT,
                recommendation TEXT,
                scan_date TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        print("Created widget_detection table")
    
    conn.commit()
    return conn

def detect_page_builder(html_content):
    """
    Analyze HTML content to detect page builder/widget system
    
    Args:
        html_content (str): Raw HTML content
        
    Returns:
        dict: {
            'builder_type': str,
            'text_widget_count': int, 
            'content_in_widgets': bool,
            'details': dict
        }
    """
    if not html_content:
        return {
            'builder_type': 'unknown',
            'text_widget_count': 0,
            'content_in_widgets': False,
            'details': {'error': 'No HTML content provided'}
        }
    
    # Widget detection patterns
    widget_indicators = {
        'elementor': [
            'elementor-widget',
            'elementor-element', 
            'elementor-text-editor',
            'elementor-widget-text-editor',
            'class="elementor-',
            'data-elementor-type'
        ],
        'wpbakery': [
            'vc_row',
            'vc_column', 
            'wpb_text_column',
            'wpb_wrapper',
            'class="vc_',
            'data-vc-'
        ],
        'gutenberg': [
            'wp-block-',
            'has-text-align',
            '<!-- wp:paragraph -->',
            '<!-- wp:heading -->',
            '<!-- wp:group -->',
            'class="wp-block-'
        ],
        'divi': [
            'et_pb_module',
            'et_pb_text', 
            'et_pb_section',
            'class="et_pb_',
            'data-et-'
        ]
    }
    
    # Count pattern matches
    detected_builders = {}
    total_widget_count = 0
    
    for builder, patterns in widget_indicators.items():
        count = 0
        pattern_matches = {}
        
        for pattern in patterns:
            pattern_count = html_content.count(pattern)
            if pattern_count > 0:
                pattern_matches[pattern] = pattern_count
                count += pattern_count
        
        if count > 0:
            detected_builders[builder] = {
                'total_matches': count,
                'patterns': pattern_matches
            }
            total_widget_count += count
    
    # Determine primary builder
    if detected_builders:
        # Get builder with most matches
        primary_builder = max(detected_builders.keys(), 
                            key=lambda b: detected_builders[b]['total_matches'])
        
        # Count text-specific widgets (more accurate for content analysis)
        text_widget_patterns = {
            'elementor': ['elementor-text-editor', 'elementor-widget-text-editor'],
            'wpbakery': ['wpb_text_column'],
            'gutenberg': ['wp-block-paragraph', 'wp-block-heading'],
            'divi': ['et_pb_text']
        }
        
        text_widget_count = 0
        if primary_builder in text_widget_patterns:
            for pattern in text_widget_patterns[primary_builder]:
                text_widget_count += html_content.count(pattern)
        
        # If no text-specific patterns, use a portion of total matches
        if text_widget_count == 0:
            text_widget_count = detected_builders[primary_builder]['total_matches'] // 3
        
        content_in_widgets = text_widget_count > 5  # Threshold for widget-heavy content
        
        return {
            'builder_type': primary_builder,
            'text_widget_count': text_widget_count,
            'content_in_widgets': content_in_widgets,
            'details': detected_builders
        }
    else:
        return {
            'builder_type': 'raw',
            'text_widget_count': 0,
            'content_in_widgets': False,
            'details': {'message': 'No page builder widgets detected - content likely in raw HTML/theme'}
        }

def get_html_from_crawl_json(crawl_data, url):
    """
    Try to extract HTML from crawl JSON data
    
    Args:
        crawl_data (dict): Crawl JSON data
        url (str): Page URL
        
    Returns:
        str or None: HTML content if found
    """
    # Check if crawl JSON includes HTML fields
    pages = crawl_data.get('pages', [])
    
    for page in pages:
        if page.get('url') == url:
            # Check for common HTML field names
            for field in ['html', 'raw_html', 'body_html', 'page_html']:
                if field in page and page[field]:
                    return page[field]
    
    return None

def get_html_from_database(url, audit_id=None):
    """
    Retrieve HTML from rankings.db crawl_pages first, then legacy crawl_data.db.
    
    Args:
        url (str): Page URL
        audit_id (int, optional): Audit ID to prefer for rankings.db lookup
        
    Returns:
        str or None: HTML content if found
    """
    try:
        conn = sqlite3.connect('data/rankings.db')
        cursor = conn.cursor()
        if audit_id:
            cursor.execute("""
                SELECT raw_html
                FROM crawl_pages
                WHERE audit_id = ? AND url = ? AND raw_html IS NOT NULL AND length(raw_html) > 0
                ORDER BY id DESC
                LIMIT 1
            """, (audit_id, url))
        else:
            cursor.execute("""
                SELECT raw_html
                FROM crawl_pages
                WHERE url = ? AND raw_html IS NOT NULL AND length(raw_html) > 0
                ORDER BY id DESC
                LIMIT 1
            """, (url,))
        row = cursor.fetchone()
        conn.close()
        if row and row[0]:
            return row[0]
    except Exception as e:
        print(f"Warning: Could not access rankings crawl_pages HTML: {e}")

    try:
        conn = sqlite3.connect('data/crawl_data.db')
        cursor = conn.cursor()
        
        # Look for the URL in page_html table
        cursor.execute("""
            SELECT html_compressed, html_size 
            FROM page_html 
            WHERE url = ? OR final_url = ?
            ORDER BY created_at DESC 
            LIMIT 1
        """, (url, url))
        
        result = cursor.fetchone()
        if result:
            html_compressed, html_size = result
            if html_compressed:
                try:
                    html_content = gzip.decompress(html_compressed).decode('utf-8')
                    return html_content
                except Exception as e:
                    print(f"Warning: Failed to decompress HTML for {url}: {e}")
        
        conn.close()
    except Exception as e:
        print(f"Warning: Could not access crawl database: {e}")
    
    return None

def process_crawl_file(crawl_path, audit_id=None):
    """
    Process a crawl JSON file and detect widgets for each page
    
    Args:
        crawl_path (str): Path to crawl JSON file
        audit_id (int, optional): Audit ID to associate with results
        
    Returns:
        list: Results for each processed page
    """
    try:
        with open(crawl_path, 'r', encoding='utf-8') as f:
            crawl_data = json.load(f)
    except Exception as e:
        print(f"Error reading crawl file {crawl_path}: {e}")
        return []
    
    results = []
    
    # Handle different crawl file formats
    if isinstance(crawl_data, dict) and 'pages' in crawl_data:
        # New format: {pages: [...], stats: {...}}
        pages = crawl_data['pages']
        print(f"Processing {len(pages)} pages from crawl file")
    elif isinstance(crawl_data, list):
        # Old format: direct list of pages
        pages = crawl_data
        print(f"Processing {len(pages)} pages from crawl file")
    else:
        print("Error: Unrecognized crawl file format")
        return []
    
    html_found_count = 0
    html_missing_count = 0
    
    for page in pages:
        url = page.get('url')
        if not url:
            continue
        
        # Try to get HTML content
        html_content = None
        
        # First, try from crawl JSON
        html_content = get_html_from_crawl_json(crawl_data, url)
        
        # If not found, try database
        if not html_content:
            html_content = get_html_from_database(url, audit_id)
        
        if html_content:
            html_found_count += 1
            
            # Detect widgets
            detection_result = detect_page_builder(html_content)
            
            result = {
                'url': url,
                'audit_id': audit_id,
                **detection_result
            }
            
            results.append(result)
            
            print(f"✓ {url}: {detection_result['builder_type']} "
                  f"({detection_result['text_widget_count']} text widgets)")
        else:
            html_missing_count += 1
            result = {
                'url': url,
                'audit_id': audit_id,
                'builder_type': 'unknown',
                'text_widget_count': 0,
                'content_in_widgets': False,
                'details': {'error': 'HTML not available in crawl JSON or database'}
            }
            results.append(result)
            
            print(f"✗ {url}: HTML not captured")
    
    print(f"\nSummary: {html_found_count} pages with HTML, {html_missing_count} without HTML")
    
    if html_missing_count > 0:
        print("Note: Re-crawl with HTML capture enabled for complete widget detection")
        print("Command: python skills/seo-crawler/crawl.py <domain> --max-pages N")
    
    return results

def save_results(results):
    """Save results to database using existing schema"""
    if not results:
        print("No results to save")
        return
    
    conn = init_database()
    cursor = conn.cursor()
    
    # Clear existing results for same audit_id if provided
    audit_ids = {r.get('audit_id') for r in results if r.get('audit_id')}
    if audit_ids:
        for audit_id in audit_ids:
            cursor.execute("DELETE FROM widget_detection WHERE audit_id = ?", (audit_id,))
        print(f"Cleared existing results for audit_id(s): {audit_ids}")
    
    # Insert new results using existing schema
    for result in results:
        # Map our result fields to existing schema
        page_builder = result['builder_type']
        widgets_found = result['text_widget_count']
        widget_data = json.dumps({
            'builder_type': result['builder_type'],
            'text_widget_count': result['text_widget_count'],
            'content_in_widgets': result['content_in_widgets'],
            'detection_details': result['details']
        })
        
        # Generate recommendation based on results
        recommendation = ""
        if result['builder_type'] == 'elementor' and result['text_widget_count'] > 10:
            recommendation = "High Elementor widget usage - consider content consolidation"
        elif result['builder_type'] == 'raw' and result['text_widget_count'] == 0:
            recommendation = "Raw HTML content - good for performance and SEO"
        elif result['content_in_widgets']:
            recommendation = f"Widget-heavy content ({result['builder_type']}) - monitor for SEO impact"
        
        cursor.execute("""
            INSERT INTO widget_detection (
                audit_id, url, page_builder, widgets_found, 
                widget_data, recommendation, scan_date
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            result.get('audit_id'),
            result['url'],
            page_builder,
            widgets_found,
            widget_data,
            recommendation,
            datetime.now().strftime('%Y-%m-%d')
        ))
    
    conn.commit()
    conn.close()
    
    print(f"Saved {len(results)} widget detection results to database")

def main():
    setup_stdout()
    
    parser = argparse.ArgumentParser(description='Detect page builder widgets in crawl data')
    parser.add_argument('--crawl', required=True, help='Path to crawl JSON file')
    parser.add_argument('--audit-id', type=int, help='Audit ID to associate with results')
    parser.add_argument('--db', action='store_true', help='Save results to database')
    
    args = parser.parse_args()
    
    # Validate crawl file
    crawl_path = Path(args.crawl)
    if not crawl_path.exists():
        print(f"Error: Crawl file not found: {crawl_path}")
        sys.exit(1)
    
    print(f"Widget Content Tagger - Processing {crawl_path}")
    print(f"Audit ID: {args.audit_id or 'None'}")
    print("-" * 50)
    
    # Process crawl file
    results = process_crawl_file(crawl_path, args.audit_id)
    
    if not results:
        print("No results generated")
        sys.exit(1)
    
    # Display summary
    print("\n" + "="*50)
    print("WIDGET DETECTION SUMMARY")
    print("="*50)
    
    builder_counts = {}
    total_text_widgets = 0
    content_in_widgets_count = 0
    
    for result in results:
        builder = result['builder_type']
        builder_counts[builder] = builder_counts.get(builder, 0) + 1
        total_text_widgets += result['text_widget_count']
        if result['content_in_widgets']:
            content_in_widgets_count += 1
    
    print(f"Pages processed: {len(results)}")
    print(f"Builder distribution:")
    for builder, count in builder_counts.items():
        percentage = (count / len(results)) * 100
        print(f"  {builder}: {count} pages ({percentage:.1f}%)")
    
    print(f"Total text widgets detected: {total_text_widgets}")
    print(f"Pages with widget-heavy content: {content_in_widgets_count}")
    
    # Save to database if requested
    if args.db:
        print("\nSaving to database...")
        save_results(results)
    else:
        print("\nResults generated but not saved (use --db to save)")

if __name__ == "__main__":
    main()