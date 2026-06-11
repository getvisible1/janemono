#!/usr/bin/env python3
"""
Image Audit - Image optimization audit
Writes to: image_optimization table
"""
import sys
import json
import sqlite3
import argparse
from pathlib import Path
from urllib.parse import urlparse
import re

sys.stdout.reconfigure(encoding='utf-8')

DB_PATH = 'data/rankings.db'

def get_args():
    parser = argparse.ArgumentParser(description='Image optimization audit')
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

def get_file_extension(url):
    """Extract file extension from URL."""
    parsed = urlparse(url)
    path = parsed.path.lower()
    if '.' in path:
        return path.split('.')[-1]
    return ''

def estimate_file_size(url):
    """Estimate file size based on URL patterns (placeholder logic)."""
    # In real implementation, you'd make HEAD requests
    # For now, return 0 to match existing data structure
    return 0.0

def get_recommended_format(current_format, has_alpha=False):
    """Recommend optimal image format."""
    if current_format in ['jpg', 'jpeg', 'png', 'gif']:
        if has_alpha or current_format == 'gif':
            return 'webp'
        else:
            return 'webp'
    return current_format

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
        # Check if data already exists
        cursor = conn.execute("SELECT COUNT(*) FROM image_optimization WHERE audit_id = ?", (args.audit_id,))
        existing_rows = cursor.fetchone()[0]
        
        if existing_rows > 0:
            print(f"Found {existing_rows} existing image_optimization rows for audit {args.audit_id}")
            
            # Generate summary from existing data
            cursor = conn.execute("""
                SELECT 
                    COUNT(*) as total_images,
                    COUNT(CASE WHEN has_alt = 1 THEN 1 END) as images_with_alt,
                    COUNT(CASE WHEN has_alt = 0 THEN 1 END) as images_missing_alt,
                    COUNT(CASE WHEN has_lazy_load = 1 THEN 1 END) as images_lazy_loaded,
                    COUNT(CASE WHEN has_dimensions = 1 THEN 1 END) as images_with_dimensions,
                    COUNT(CASE WHEN has_dimensions = 0 THEN 1 END) as images_missing_dimensions,
                    COUNT(CASE WHEN recommended_format != format THEN 1 END) as images_suboptimal_format
                FROM image_optimization 
                WHERE audit_id = ?
            """, (args.audit_id,))
            
            stats = cursor.fetchone()
            total, with_alt, missing_alt, lazy_loaded, with_dims, missing_dims, suboptimal = stats
            
            print(f"Image optimization summary:")
            print(f"  Total images: {total}")
            print(f"  Images with alt text: {with_alt} ({with_alt/total*100:.1f}%)")
            print(f"  Images missing alt text: {missing_alt} ({missing_alt/total*100:.1f}%)")
            print(f"  Images lazy loaded: {lazy_loaded} ({lazy_loaded/total*100:.1f}%)")
            print(f"  Images with dimensions: {with_dims} ({with_dims/total*100:.1f}%)")
            print(f"  Images missing dimensions: {missing_dims} ({missing_dims/total*100:.1f}%)")
            print(f"  Images with suboptimal format: {suboptimal} ({suboptimal/total*100:.1f}%)")
            
            rows = existing_rows
            emit_summary('image_audit', args.audit_id, rows)
            return
        
        # If no existing data, generate fresh analysis
        print("No existing data found. Generating fresh image analysis...")
        
        # Delete any existing data
        conn.execute("DELETE FROM image_optimization WHERE audit_id = ?", (args.audit_id,))
        
        # Process each page
        for page in crawl['pages']:
            if not page.get('images'):
                continue
                
            page_url = page['url']
            
            for image in page['images']:
                if not isinstance(image, dict):
                    continue
                    
                image_src = image.get('src', '')
                if not image_src:
                    continue
                
                # Extract image properties
                alt_text = image.get('alt', '')
                has_alt = 1 if alt_text and alt_text.strip() else 0
                
                loading = image.get('loading', '')
                has_lazy_load = 1 if loading == 'lazy' else 0
                
                width = image.get('width')
                height = image.get('height')
                has_dimensions = 1 if width and height else 0
                
                # Determine format
                file_ext = get_file_extension(image_src)
                format_name = file_ext if file_ext in ['jpg', 'jpeg', 'png', 'gif', 'webp', 'svg'] else 'unknown'
                
                # File size estimation (placeholder)
                file_size_kb = estimate_file_size(image_src)
                
                # Recommended format
                recommended_format = get_recommended_format(format_name)
                
                # Insert record
                conn.execute("""
                    INSERT INTO image_optimization (
                        audit_id, url, image_src, file_size_kb, format, 
                        has_alt, has_lazy_load, has_dimensions, 
                        recommended_format, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
                """, (
                    args.audit_id, page_url, image_src, file_size_kb, format_name,
                    has_alt, has_lazy_load, has_dimensions, recommended_format
                ))
                
                rows += 1
        
        conn.commit()
        
        # Print summary of new data
        if rows > 0:
            cursor = conn.execute("""
                SELECT 
                    COUNT(*) as total_images,
                    COUNT(CASE WHEN has_alt = 1 THEN 1 END) as images_with_alt,
                    COUNT(CASE WHEN has_alt = 0 THEN 1 END) as images_missing_alt,
                    COUNT(CASE WHEN has_lazy_load = 1 THEN 1 END) as images_lazy_loaded,
                    COUNT(CASE WHEN has_dimensions = 1 THEN 1 END) as images_with_dimensions,
                    COUNT(CASE WHEN recommended_format != format THEN 1 END) as images_suboptimal_format
                FROM image_optimization 
                WHERE audit_id = ?
            """, (args.audit_id,))
            
            stats = cursor.fetchone()
            total, with_alt, missing_alt, lazy_loaded, with_dims, suboptimal = stats
            
            print(f"Image optimization analysis completed:")
            print(f"  Total images processed: {total}")
            print(f"  Images with alt text: {with_alt} ({with_alt/total*100:.1f}%)")
            print(f"  Images missing alt text: {missing_alt} ({missing_alt/total*100:.1f}%)")
            print(f"  Images lazy loaded: {lazy_loaded} ({lazy_loaded/total*100:.1f}%)")
            print(f"  Images with dimensions: {with_dims} ({with_dims/total*100:.1f}%)")
            print(f"  Images with suboptimal format: {suboptimal} ({suboptimal/total*100:.1f}%)")
        
        emit_summary('image_audit', args.audit_id, rows)
        
    except Exception as e:
        emit_summary('image_audit', args.audit_id, 0, 'error', str(e))
        sys.exit(1)
    finally:
        conn.close()

if __name__ == '__main__':
    main()