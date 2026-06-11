#!/usr/bin/env python3
"""
Content Freshness Checker - Content freshness analysis
Writes to: content_freshness table
"""
import sys
import json
import sqlite3
import argparse
from pathlib import Path
from datetime import datetime, timedelta
import re

sys.stdout.reconfigure(encoding='utf-8')

DB_PATH = 'data/rankings.db'

def get_args():
    parser = argparse.ArgumentParser(description='Content freshness analysis')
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

def parse_last_modified(last_modified_str):
    """Parse various last-modified header formats."""
    if not last_modified_str:
        return None
    
    # Common formats:
    # "Wed, 22 Jul 2009 19:15:56 GMT"
    # "Wed, 22-Jul-09 19:15:56 GMT"
    # "Wednesday, 22-Jul-09 19:15:56 GMT"
    
    formats = [
        "%a, %d %b %Y %H:%M:%S %Z",  # Wed, 22 Jul 2009 19:15:56 GMT
        "%a, %d %b %Y %H:%M:%S GMT", # Wed, 22 Jul 2009 19:15:56 GMT
        "%a, %d-%b-%y %H:%M:%S %Z",  # Wed, 22-Jul-09 19:15:56 GMT
        "%a, %d-%b-%Y %H:%M:%S %Z",  # Wed, 22-Jul-2009 19:15:56 GMT
        "%A, %d-%b-%y %H:%M:%S %Z",  # Wednesday, 22-Jul-09 19:15:56 GMT
        "%Y-%m-%d %H:%M:%S",         # 2009-07-22 19:15:56
        "%Y-%m-%dT%H:%M:%SZ",        # 2009-07-22T19:15:56Z
    ]
    
    for fmt in formats:
        try:
            # Handle GMT vs UTC
            clean_str = last_modified_str.replace('GMT', 'UTC')
            return datetime.strptime(clean_str, fmt.replace('%Z', 'UTC'))
        except ValueError:
            continue
    
    return None

def extract_date_from_url(url):
    """Try to extract date from URL patterns."""
    # Look for date patterns in URL like /2023/12/ or /2023-12-25/
    date_patterns = [
        r'/(\d{4})/(\d{1,2})/',           # /2023/12/
        r'/(\d{4})-(\d{1,2})-(\d{1,2})/', # /2023-12-25/
        r'/(\d{4})(\d{2})(\d{2})/',       # /20231225/
    ]
    
    for pattern in date_patterns:
        match = re.search(pattern, url)
        if match:
            try:
                if len(match.groups()) == 2:  # Year/Month only
                    year, month = int(match.group(1)), int(match.group(2))
                    return datetime(year, month, 1)
                elif len(match.groups()) == 3:  # Year/Month/Day
                    year, month, day = int(match.group(1)), int(match.group(2)), int(match.group(3))
                    return datetime(year, month, day)
            except ValueError:
                continue
    
    return None

def get_impression_trend(url, gsc_data):
    """Get impression trend from GSC data if available."""
    # This would require GSC data integration
    # For now, return placeholder
    return "unknown"

def calculate_days_since_update(last_modified_date):
    """Calculate days since last update."""
    if not last_modified_date:
        return None
    
    now = datetime.now()
    delta = now - last_modified_date
    return delta.days

def get_freshness_recommendation(days_since_update, url, impression_trend="unknown"):
    """Generate recommendation based on freshness."""
    if days_since_update is None:
        return "Unknown: No last-modified date available"
    
    if days_since_update < 30:
        return "Fresh: Recently updated"
    elif days_since_update < 90:
        return "Good: Updated within 3 months"
    elif days_since_update < 180:
        return "Moderate: Consider updating content"
    elif days_since_update < 365:
        return "Stale: Content is 6+ months old, should be refreshed"
    else:
        return "Critical: Content is 1+ year old, needs immediate refresh"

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
        conn.execute("DELETE FROM content_freshness WHERE audit_id = ?", (args.audit_id,))
        
        # TODO: Load GSC data for impression trends
        gsc_data = {}  # Placeholder
        
        fresh_count = 0
        stale_count = 0
        critical_count = 0
        unknown_count = 0
        
        # Process each page
        for page in crawl['pages']:
            url = page['url']
            
            # Try to get last modified from response headers
            headers = page.get('headers', {})
            last_modified_header = (
                headers.get('last-modified') or 
                headers.get('Last-Modified') or
                headers.get('LAST-MODIFIED')
            )
            
            last_modified_date = None
            last_modified_str = ""
            
            if last_modified_header:
                last_modified_date = parse_last_modified(last_modified_header)
                last_modified_str = last_modified_header
            
            # If no header date, try to extract from URL
            if not last_modified_date:
                url_date = extract_date_from_url(url)
                if url_date:
                    last_modified_date = url_date
                    last_modified_str = url_date.strftime("%Y-%m-%d (from URL)")
            
            # Calculate days since update
            days_since_update = calculate_days_since_update(last_modified_date)
            
            # Get impression trend (placeholder)
            impression_trend = get_impression_trend(url, gsc_data)
            
            # Generate recommendation
            recommendation = get_freshness_recommendation(days_since_update, url, impression_trend)
            
            # Count by category
            if days_since_update is None:
                unknown_count += 1
            elif days_since_update < 180:
                fresh_count += 1
            elif days_since_update < 365:
                stale_count += 1
            else:
                critical_count += 1
            
            # Insert record
            conn.execute("""
                INSERT INTO content_freshness (
                    audit_id, url, last_modified, days_since_update,
                    impression_trend, recommendation, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, datetime('now'))
            """, (
                args.audit_id, url, last_modified_str, days_since_update,
                impression_trend, recommendation
            ))
            
            rows += 1
        
        conn.commit()
        
        # Print summary
        total_pages = len(crawl['pages'])
        print(f"Content freshness analysis completed:")
        print(f"  Total pages analyzed: {total_pages}")
        print(f"  Fresh/Good (<6 months): {fresh_count}")
        print(f"  Stale (6-12 months): {stale_count}")
        print(f"  Critical (1+ year): {critical_count}")
        print(f"  Unknown date: {unknown_count}")
        
        if critical_count > 0:
            print(f"  → {critical_count} pages need immediate content refresh")
        if stale_count > 0:
            print(f"  → {stale_count} pages should be updated soon")
        
        emit_summary('content_freshness_checker', args.audit_id, rows)
        
    except Exception as e:
        emit_summary('content_freshness_checker', args.audit_id, 0, 'error', str(e))
        sys.exit(1)
    finally:
        conn.close()

if __name__ == '__main__':
    main()