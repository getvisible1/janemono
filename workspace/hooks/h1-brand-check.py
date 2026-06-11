# HOOK MAINTENANCE RULE: When adding/modifying audit tools,
# check if this hook's checks need updating.
# Last reviewed: 2026-03-23

#!/usr/bin/env python3
"""
Pre-delivery hook: Check ALL H1 recommendations for brand name violations.
NO brand name in H1. Ever. (Exception: attorney bio pages where the person IS the entity)

Run before ANY implementation guide delivery.
"""
import sqlite3
import sys

sys.stdout.reconfigure(encoding='utf-8')
import json
import os

def get_brand_names(audit_id=None):
    """Get brand names with DB lookup fallback"""
    
    # Hardcoded list as fallback (TODO: update for new clients)
    brand_names = {
        '[REDACTED_NAME]': ['[REDACTED_NAME]'],
        '[REDACTED_NAME]': ['greenbaum law group', 'greenbaum'],
        '[REDACTED_NAME]': ['[REDACTED_NAME] law', '[REDACTED_NAME]', '[REDACTED_NAME] [REDACTED_NAME]'],
        '[REDACTED_NAME]': ['[REDACTED_NAME]'],
        'goldstar': ['[REDACTED_NAME]', 'goldstar'],
    }
    
    if not audit_id:
        return brand_names
    
    conn = sqlite3.connect('data/rankings.db')
    cursor = conn.cursor()
    
    try:
        # Try to get client name from audits table via campaign_id
        cursor.execute("SELECT campaign_id FROM audits WHERE id=?", (audit_id,))
        result = cursor.fetchone()
        if result:
            campaign_id = result[0]
            # Check if there's client info in campaign or related tables
            # This is a fallback for future expansion
            pass
        
        # Try to get Organization schema name from crawl data
        # Look for any crawl JSON files with Organization schema
        if os.path.exists('data/crawls'):
            for file in os.listdir('data/crawls'):
                if file.endswith('.json'):
                    try:
                        with open(f'data/crawls/{file}', 'r', encoding='utf-8') as f:
                            crawl_data = json.load(f)
                            pages = crawl_data.get('pages', [])
                            for page in pages:
                                schema = page.get('schema', {})
                                if isinstance(schema, dict):
                                    # Look for Organization schema
                                    org_schemas = []
                                    if schema.get('@type') == 'Organization':
                                        org_schemas.append(schema)
                                    elif isinstance(schema.get('@graph'), list):
                                        for item in schema.get('@graph'):
                                            if isinstance(item, dict) and item.get('@type') == 'Organization':
                                                org_schemas.append(item)
                                    
                                    for org in org_schemas:
                                        org_name = org.get('name', '').lower().strip()
                                        if org_name and org_name not in [name for names in brand_names.values() for name in names]:
                                            # Add found brand name to the list
                                            domain = page.get('url', '').split('/')[2] if page.get('url') else 'unknown'
                                            brand_names[domain] = [org_name]
                                            print(f"Found brand name from Organization schema: '{org_name}' for {domain}")
                                            break
                    except (json.JSONError, KeyError, FileNotFoundError):
                        continue
    
    except Exception as e:
        print(f"Warning: Could not lookup brand name from DB: {e}")
    
    finally:
        conn.close()
    
    return brand_names

def check_h1s(audit_id=None, client_name=None):
    """Check all H1 recommendations for brand name in H1"""
    
    conn = sqlite3.connect('data/rankings.db')
    cursor = conn.cursor()
    
    # Get client brand names with DB fallback
    brand_names = get_brand_names(audit_id)
    
    # Check recommendations table for H1 changes
    query = "SELECT id, page_url, title, replace_text FROM recommendations WHERE category IN ('h1','technical') AND title LIKE '%H1%'"
    params = []
    if audit_id:
        query += " AND audit_id=?"
        params.append(audit_id)
    
    cursor.execute(query, params)
    recs = cursor.fetchall()
    
    violations = []
    
    for rec_id, url, rec_text, new_value in recs:
        check_text = (new_value or rec_text or '').lower()
        
        for client, brands in brand_names.items():
            for brand in brands:
                if brand in check_text:
                    # Exception: bio/about pages where brand IS the entity
                    if any(x in (url or '').lower() for x in ['/about', '/team', '/attorney', '/lawyer/', '/martin-', '/stephen-']):
                        continue
                    violations.append({
                        'rec_id': rec_id,
                        'url': url,
                        'text': check_text[:200],
                        'brand_found': brand
                    })
    
    conn.close()
    
    if violations:
        print(f"FAIL: {len(violations)} H1 recommendations contain brand name!")
        print("=" * 80)
        for v in violations:
            print(f"  Rec #{v['rec_id']}: {v['url']}")
            print(f"    Brand found: '{v['brand_found']}'")
            print(f"    H1 text: {v['text']}")
            print()
        print("RULE: H1 = keyword-first, matching search query.")
        print("Brand goes in opening paragraph as semantic triple.")
        print("Source: [REDACTED_NAME] Entity Alignment Framework")
        return False
    else:
        print(f"PASS: {len(recs)} H1 recommendations checked, no brand violations found.")
        return True


def check_crawl_h1s(crawl_json_path, brand_terms):
    """Check existing page H1s from crawl data for brand violations"""
    
    with open(crawl_json_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    pages = data if isinstance(data, list) else data.get('pages', [])
    violations = []
    
    for page in pages:
        h1 = page.get('h1', '') or ''
        url = page.get('url', '')
        
        # Skip bio/about pages
        if any(x in url.lower() for x in ['/about', '/team', '/attorney', '/lawyer/']):
            continue
        
        for brand in brand_terms:
            if brand.lower() in h1.lower():
                violations.append({
                    'url': url,
                    'h1': h1,
                    'brand_found': brand
                })
    
    if violations:
        print(f"\nEXISTING H1 VIOLATIONS: {len(violations)} pages have brand in H1")
        for v in violations:
            print(f"  {v['url']}")
            print(f"    H1: {v['h1']}")
            print(f"    Brand: '{v['brand_found']}'")
        return violations
    else:
        print(f"\nNo existing H1 brand violations found in {len(pages)} pages.")
        return []


def check_h2s_for_brand(audit_id=None):
    """Check H2 recommendations for brand name violations"""
    conn = sqlite3.connect('data/rankings.db')
    cursor = conn.cursor()
    
    brand_names = get_brand_names(audit_id)
    
    query = "SELECT id, page_url, title, replace_text FROM recommendations WHERE category IN ('h2_rewrite','semantic_content') AND title LIKE '%H2%'"
    params = []
    if audit_id:
        query += " AND audit_id=?"
        params.append(audit_id)
    
    cursor.execute(query, params)
    recs = cursor.fetchall()
    violations = []
    
    for rec_id, url, rec_text, new_value in recs:
        check_text = (new_value or rec_text or '').lower()
        for client, brands in brand_names.items():
            for brand in brands:
                if brand in check_text:
                    violations.append({'rec_id': rec_id, 'url': url, 'text': check_text[:200], 'brand_found': brand})
    
    conn.close()
    
    if violations:
        print(f"FAIL: {len(violations)} H2 recommendations contain brand name!")
        for v in violations:
            print(f"  Rec #{v['rec_id']}: {v['url']}")
            print(f"    Brand found: '{v['brand_found']}'")
        print("RULE: No brand in H2. Brand goes in opening paragraph.")
        return False
    else:
        print(f"PASS: {len(recs)} H2 recommendations checked, no brand violations.")
        return True


def check_opening_paragraphs_have_brand(audit_id=None):
    """Check that opening paragraph recs INCLUDE brand triple"""
    conn = sqlite3.connect('data/rankings.db')
    cursor = conn.cursor()
    
    brand_names = get_brand_names(audit_id)
    
    query = "SELECT id, page_url, title, replace_text FROM recommendations WHERE category IN ('opening_para','semantic_content') AND title LIKE '%Opening%'"
    params = []
    if audit_id:
        query += " AND audit_id=?"
        params.append(audit_id)
    
    cursor.execute(query, params)
    recs = cursor.fetchall()
    missing = []
    
    for rec_id, url, rec_text, new_value in recs:
        check_text = (new_value or rec_text or '').lower()
        # Skip bio/about pages
        if any(x in (url or '').lower() for x in ['/about', '/team', '/attorney']):
            continue
        has_brand = False
        for client, brands in brand_names.items():
            for brand in brands:
                if brand in check_text:
                    has_brand = True
                    break
        if not has_brand:
            missing.append({'rec_id': rec_id, 'url': url, 'text': check_text[:200]})
    
    conn.close()
    
    if missing:
        print(f"WARNING: {len(missing)} opening paragraphs MISSING brand triple!")
        for m in missing:
            print(f"  Rec #{m['rec_id']}: {m['url']}")
        print("RULE: Opening paragraph MUST contain brand as semantic triple.")
        return False
    else:
        print(f"PASS: {len(recs)} opening paragraphs checked, all have brand triple.")
        return True


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] in ['--help', '-h']:
        print("Usage: python hooks/h1-brand-check.py [audit_id]")
        print("Check H1 recommendations for brand name violations")
        print("audit_id: Optional audit ID to check specific audit")
        sys.exit(0)
    
    audit_id = None
    if len(sys.argv) > 1:
        try:
            audit_id = int(sys.argv[1])
        except ValueError:
            print(f"Error: audit_id must be an integer, got: {sys.argv[1]}")
            sys.exit(1)
    
    h1_ok = check_h1s(audit_id)
    h2_ok = check_h2s_for_brand(audit_id)
    op_ok = check_opening_paragraphs_have_brand(audit_id)
    
    if h1_ok and h2_ok and op_ok:
        print("\nALL CHECKS PASSED")
        sys.exit(0)
    else:
        print("\nFAILURES DETECTED - FIX BEFORE DELIVERY")
        sys.exit(1)