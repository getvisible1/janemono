#!/usr/bin/env python3
"""
Shared audit path resolution for hooks.
Auto-resolves guide files, crawl data, and domains from audit ID.

Important:
- Some audits store artifacts in dated client folders.
- Others, like [REDACTED_NAME] audit 40 on 2026-04-14, store flat files directly
  under clients/ (for example clients/glenngow.com-crawl.json).
The resolver must support both without guessing from unrelated client files.
"""
import sqlite3
import os
import glob
import re
import json
from pathlib import Path


def _extract_domain_from_notes(notes):
    if not notes:
        return None
    m = re.search(r'domain=([^\s|]+)', notes)
    return m.group(1).strip() if m else None


def _existing(path):
    return path if path and os.path.exists(path) else None


def _crawl_json_priority(path):
    """Prefer real crawler JSON artifacts over topical/auxiliary JSON files."""
    name = Path(path).name.lower()
    score = 0
    if 'crawl' in name:
        score -= 100
    if 'sitemap' in name or 'coffee-shop' in name or 'keyword' in name or 'geo' in name:
        score += 25
    try:
        with open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        if isinstance(data, dict):
            pages = data.get('pages')
            if isinstance(pages, list) and pages:
                score -= 200
            if isinstance(data.get('sitemap_audit'), dict):
                score -= 100
            if data.get('crawl_stats') or data.get('robots_txt'):
                score -= 50
        elif isinstance(data, list) and data and isinstance(data[0], dict) and data[0].get('url'):
            score -= 150
    except Exception:
        score += 100
    return (score, name)

def resolve_audit_paths(audit_id, db_path='data/rankings.db'):
    """
    Resolve all audit-related paths from audit ID.
    
    Returns dict with:
        - domain: client domain
        - client_name: client display name
        - campaign_id: campaign ID
        - guide_path: implementation guide file path
        - crawl_dir: crawl data directory path
        - audit_data_dir: audit data directory path
    
    Raises ValueError if audit not found or paths cannot be resolved.
    """
    if not os.path.exists(db_path):
        raise ValueError(f"Database not found: {db_path}")
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # Get audit info
    cursor.execute("""
        SELECT a.id, a.campaign_id, a.audit_date, a.notes,
               c.domain, c.name as client_name
        FROM audits a
        LEFT JOIN clients c ON a.campaign_id = c.campaign_id
        WHERE a.id = ?
    """, (audit_id,))
    
    audit_row = cursor.fetchone()
    conn.close()
    
    if not audit_row:
        raise ValueError(f"Audit ID {audit_id} not found in database")
    
    audit_id_db, campaign_id, audit_date, notes, domain, client_name = audit_row

    if not domain:
        domain = _extract_domain_from_notes(notes)

    if not domain:
        raise ValueError(f"No domain found for audit ID {audit_id} (campaign_id: {campaign_id})")
    
    # Extract date from audit_date (format: 2026-03-27T13:43:04.308821)
    if audit_date:
        date_part = audit_date.split('T')[0]  # 2026-03-27
    else:
        date_part = 'unknown-date'
    
    # Find guide file - look for patterns like:
    # clients/domain-audit-YYYY-MM-DD/implementation-guide*.md
    # clients/domain/implementation-guide*.md
    guide_patterns = [
        f"clients/{domain}-implementation-v2.md",
        f"clients/{domain}-implementation.md",
        f"clients/*{domain}*audit*{date_part}*/implementation-guide*.md",
        f"clients/*{domain}*{date_part}*/implementation-guide*.md",
        f"clients/*{domain}*/implementation-guide*.md",
        f"clients/{domain}-audit-{date_part}/implementation-guide*.md",
        f"clients/{domain}/implementation-guide*.md",
    ]
    
    guide_path = None
    for pattern in guide_patterns:
        matches = glob.glob(pattern)
        if matches:
            # Prefer v2/newer generated docs, then newest by name
            matches.sort(key=lambda x: (
                not x.endswith('-implementation-v2.md'),
                not x.endswith('-new.md'),
                x,
            ))
            guide_path = matches[0]
            break

    # Find crawl artifact(s) - look for:
    # clients/domain-audit-YYYY-MM-DD/ (containing *.json files)
    # clients/domain-crawl-YYYY-MM-DD/
    # Same directory as guide
    crawl_dir = None
    crawl_path = None
    pagerank_path = None
    audit_data_dir = None

    # Flat-file artifacts directly in clients/
    flat_crawl_candidates = [
        f"clients/{domain}-crawl.json",
        f"clients/{domain}-full-crawl.json",
        f"clients/{domain}-crawl-v2.json",
    ]
    for candidate in flat_crawl_candidates:
        if _existing(candidate):
            crawl_path = candidate
            crawl_dir = str(Path(candidate).parent)
            audit_data_dir = str(Path(candidate).parent)
            break

    flat_pagerank_candidates = [
        f"clients/{domain}-pagerank.json",
    ]
    for candidate in flat_pagerank_candidates:
        if _existing(candidate):
            pagerank_path = candidate
            break

    if guide_path and not crawl_path:
        # Try same directory as guide first
        guide_dir = os.path.dirname(guide_path)
        if os.path.exists(guide_dir) and glob.glob(f"{guide_dir}/*.json"):
            crawl_dir = guide_dir
            audit_data_dir = guide_dir
    
    if not crawl_dir:
        # Search for crawl directories with flexible domain matching
        # Extract domain root for more flexible matching (tspoolsaz.com -> tspools)
        domain_parts = domain.split('.')
        domain_root = domain_parts[0] if domain_parts else domain
        
        # For domains like tspoolsaz.com, also try a shorter root
        domain_short = domain_root[:7] if len(domain_root) > 7 else domain_root  # tspoolsaz -> tspools
        
        crawl_patterns = [
            f"clients/*{domain}*audit*{date_part}*",
            f"clients/*{domain}*crawl*{date_part}*",
            f"clients/*{domain}*{date_part}*",
            f"clients/{domain}-audit-{date_part}",
            f"clients/{domain}-crawl-{date_part}",
            # Try with domain root for cases like tspoolsaz.com -> tspools
            f"clients/*{domain_root}*audit*",
            f"clients/*{domain_root}*crawl*",
            f"clients/*{domain_root}*",
            # Try with shorter domain root
            f"clients/*{domain_short}*audit*",
            f"clients/*{domain_short}*crawl*",
            f"clients/*{domain_short}*",
        ]
        
        for pattern in crawl_patterns:
            matches = glob.glob(pattern)
            for match in matches:
                if os.path.isdir(match):
                    # First, check for subdirectories with JSON files (preferred structure)
                    for subdir in glob.glob(f"{match}/*/"):
                        subjson = glob.glob(f"{subdir}*.json")
                        if subjson:
                            crawl_dir = subdir.rstrip('/\\')  # Remove trailing slash
                            audit_data_dir = match
                            break
                    
                    # If no subdirectory found, check for direct JSON files
                    if not crawl_dir:
                        json_files = glob.glob(f"{match}/*.json")
                        if json_files:
                            crawl_dir = match
                            audit_data_dir = match
                            break
                    
                    if crawl_dir:
                        break
            if crawl_dir:
                break
    
    # If still no crawl_dir, try to find any directory with domain name that has JSON files
    if not crawl_dir:
        client_dirs = glob.glob(f"clients/*{domain}*")
        for client_dir in client_dirs:
            if os.path.isdir(client_dir) and glob.glob(f"{client_dir}/*.json"):
                crawl_dir = client_dir
                audit_data_dir = client_dir
                break

    # If we only found a directory, prefer the crawl JSON inside it that matches the domain.
    if crawl_dir and not crawl_path:
        crawl_candidates = (
            glob.glob(os.path.join(crawl_dir, f"*{domain}*crawl*.json")) +
            glob.glob(os.path.join(crawl_dir, "*crawl*.json")) +
            glob.glob(os.path.join(crawl_dir, "*.json"))
        )
        if crawl_candidates:
            crawl_candidates = [p for p in crawl_candidates if not Path(p).name.startswith("_")]
            if crawl_candidates:
                crawl_candidates.sort(key=_crawl_json_priority)
                crawl_path = crawl_candidates[0]

    if crawl_path and not audit_data_dir:
        audit_data_dir = str(Path(crawl_path).parent)

    if not pagerank_path:
        pagerank_candidates = [
            f"clients/{domain}-pagerank.json",
            *(glob.glob(f"clients/*{domain}*pagerank*.json")),
        ]
        pagerank_candidates = [p for p in pagerank_candidates if _existing(p)]
        if pagerank_candidates:
            pagerank_path = sorted(set(pagerank_candidates))[0]

    return {
        'audit_id': audit_id,
        'domain': domain,
        'client_name': client_name,
        'campaign_id': campaign_id,
        'audit_date': audit_date,
        'notes': notes,
        'guide_path': guide_path,
        'crawl_path': crawl_path,
        'pagerank_path': pagerank_path,
        'crawl_dir': crawl_dir,
        'audit_data_dir': audit_data_dir,
        'date_part': date_part,
    }

def validate_paths(paths):
    """Validate that resolved paths actually exist."""
    issues = []
    
    if paths['guide_path'] and not os.path.exists(paths['guide_path']):
        issues.append(f"Guide file not found: {paths['guide_path']}")
    
    if paths['crawl_dir'] and not os.path.exists(paths['crawl_dir']):
        issues.append(f"Crawl directory not found: {paths['crawl_dir']}")
    
    if paths['crawl_dir'] and not glob.glob(f"{paths['crawl_dir']}/*.json"):
        issues.append(f"No JSON files found in crawl directory: {paths['crawl_dir']}")
    
    return issues

if __name__ == '__main__':
    # Test with audit 38
    import sys
    audit_id = int(sys.argv[1]) if len(sys.argv) > 1 else 38
    
    try:
        paths = resolve_audit_paths(audit_id)
        print(f"Audit {audit_id} paths:")
        for key, value in paths.items():
            print(f"  {key}: {value}")
        
        issues = validate_paths(paths)
        if issues:
            print("\nValidation issues:")
            for issue in issues:
                print(f"  - {issue}")
        else:
            print("\nAll paths validated OK")
            
    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)
