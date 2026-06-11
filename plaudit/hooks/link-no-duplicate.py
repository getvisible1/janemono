#!/usr/bin/env python3
"""
Hook #27: link-no-duplicate.py
Verifies link_from_suggestions doesn't suggest links that already exist on the source page.
"""

import argparse
import sqlite3
import json
import os
import sys
from urllib.parse import urlparse


def normalize_url(url):
    """Normalize URL for comparison"""
    if not url:
        return ""
    
    # Remove protocol and www
    url = url.lower()
    if url.startswith('http://'):
        url = url[7:]
    elif url.startswith('https://'):
        url = url[8:]
    
    if url.startswith('www.'):
        url = url[4:]
    
    # Remove trailing slash
    url = url.rstrip('/')
    
    return url


def is_body_link(link):
    if not isinstance(link, dict):
        return True
    locations = link.get('locations', []) or []
    if not locations:
        return True
    return 'body' in locations


def get_page_type(cursor, audit_id, url):
    try:
        normalized = normalize_url(url)
        rows = cursor.execute(
            "SELECT url, page_type FROM page_classifications WHERE audit_id = ?",
            (audit_id,),
        ).fetchall()
        for candidate_url, page_type in rows:
            if normalize_url(candidate_url) == normalized:
                return (page_type or '').lower()
        return ''
    except Exception:
        return ''


def should_ignore_source_page(cursor, audit_id, url):
    page_type = get_page_type(cursor, audit_id, url)
    return page_type in {'category', 'utility', 'error_page', 'terms_policy'}


def main():
    parser = argparse.ArgumentParser(description="Check for duplicate link suggestions")
    parser.add_argument("--audit-id", type=int, required=True, help="Audit ID")
    parser.add_argument("--db", default="data/rankings.db", help="Database path")
    args = parser.parse_args()

    if not os.path.exists(args.db):
        print(f"[ERROR] Database not found: {args.db}")
        return 1

    try:
        conn = sqlite3.connect(args.db)
        cursor = conn.cursor()
        
        # Get internal link suggestions
        cursor.execute("""
            SELECT url, link_from_suggestions 
            FROM internal_link_depth 
            WHERE audit_id = ? 
            AND link_from_suggestions IS NOT NULL 
            AND link_from_suggestions != '[]'
        """, (args.audit_id,))
        
        suggestion_rows = cursor.fetchall()
        
        failures = []
        
        for source_url, suggestions_json in suggestion_rows:
            if should_ignore_source_page(cursor, args.audit_id, source_url):
                continue
            try:
                suggestions = json.loads(suggestions_json)
                if not isinstance(suggestions, list):
                    continue
                
                # Extract suggested target URLs
                suggested_targets = set()
                for suggestion in suggestions:
                    if isinstance(suggestion, dict) and 'url' in suggestion:
                        target_url = normalize_url(suggestion['url'])
                        if target_url:
                            suggested_targets.add(target_url)
                
                if not suggested_targets:
                    continue
                
                # Query crawl_pages for existing internal links on this source page
                # Try audit_id as both int and str
                cursor.execute("""
                    SELECT internal_links 
                    FROM crawl_pages 
                    WHERE url = ? AND audit_id = ?
                """, (source_url, args.audit_id))
                
                crawl_row = cursor.fetchone()
                
                if not crawl_row:
                    # Try audit_id as string
                    cursor.execute("""
                        SELECT internal_links 
                        FROM crawl_pages 
                        WHERE url = ? AND audit_id = ?
                    """, (source_url, str(args.audit_id)))
                    crawl_row = cursor.fetchone()
                
                if not crawl_row or not crawl_row[0]:
                    continue
                
                try:
                    existing_links = json.loads(crawl_row[0])
                    if not isinstance(existing_links, list):
                        continue
                    
                    # Build set of existing BODY target URLs only
                    existing_targets = set()
                    for link in existing_links:
                        if isinstance(link, dict) and 'url' in link:
                            if not is_body_link(link):
                                continue
                            target_url = normalize_url(link['url'])
                            if target_url:
                                existing_targets.add(target_url)
                    
                    # Check for duplicates
                    duplicates = suggested_targets.intersection(existing_targets)
                    
                    for duplicate_target in duplicates:
                        failures.append((source_url, duplicate_target, 'internal_link_depth'))
                        
                except json.JSONDecodeError:
                    continue
                    
            except json.JSONDecodeError:
                continue
        
        # Also check implementation_actions.internal_link_add rows
        cursor.execute("""
            SELECT id, page_url, target_url
            FROM implementation_actions
            WHERE audit_id = ?
              AND action_family = 'internal_link_add'
              AND status IN ('planned', 'approved', 'pending')
              AND target_url IS NOT NULL
              AND target_url != ''
        """, (args.audit_id,))
        ia_rows = cursor.fetchall()

        for ia_id, source_url, target_url in ia_rows:
            if should_ignore_source_page(cursor, args.audit_id, source_url):
                continue
            norm_target = normalize_url(target_url)
            if not norm_target:
                continue

            cursor.execute("""
                SELECT internal_links
                FROM crawl_pages
                WHERE url = ? AND audit_id = ?
            """, (source_url, args.audit_id))
            crawl_row = cursor.fetchone()

            if not crawl_row:
                cursor.execute("""
                    SELECT internal_links
                    FROM crawl_pages
                    WHERE url = ? AND audit_id = ?
                """, (source_url, str(args.audit_id)))
                crawl_row = cursor.fetchone()

            if not crawl_row or not crawl_row[0]:
                continue

            try:
                existing_links = json.loads(crawl_row[0])
                if not isinstance(existing_links, list):
                    continue
            except json.JSONDecodeError:
                continue

            existing_targets = set()
            for link in existing_links:
                if isinstance(link, dict) and 'url' in link:
                    if not is_body_link(link):
                        continue
                    existing_target = normalize_url(link['url'])
                    if existing_target:
                        existing_targets.add(existing_target)

            if norm_target in existing_targets:
                failures.append((source_url, norm_target, f'implementation_actions:{ia_id}'))

        if failures:
            conn.close()
            print("[ERROR] Found internal link suggestions/actions that duplicate existing BODY links:")
            for source_url, duplicate_target, source_ref in failures:
                print(f"  Source: {source_url}")
                print(f"  Duplicate target: {duplicate_target}")
                print(f"  Source row: {source_ref}")
                print()
            return 1
        else:
            conn.close()
            print(f"[OK] No duplicate BODY-link suggestions found in {len(suggestion_rows)} suggestion rows and {len(ia_rows)} internal_link_add rows")
            return 0
            
    except Exception as e:
        print(f"[ERROR] Database query failed: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
