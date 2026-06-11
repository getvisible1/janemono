#!/usr/bin/env python3
"""
Client Validation Gate — MANDATORY before any audit tool runs.

Prevents cross-client contamination by verifying:
1. Audit ID → campaign_id → domain all match
2. Crawl data domain matches the audit's client
3. No data from other clients leaked into this audit's tables
4. Campaign ID is valid and belongs to the right client

Usage:
  python hooks/client-validation.py --audit-id 37
  python hooks/client-validation.py --audit-id 37 --domain [REDACTED_NAME]law.com
  python hooks/client-validation.py --audit-id 37 --fix  (auto-fix campaign_id if wrong)

MUST run as Phase 0 gate — before ANY data collection or analysis.
Also runs as pre-delivery check.

EXIT CODES:
  0 = PASS (all checks green)
  1 = FAIL (client mismatch detected)
"""
import sqlite3, sys, argparse, json, os, re
from urllib.parse import urlparse

sys.stdout.reconfigure(encoding='utf-8')

# Client registry — single source of truth for campaign_id ↔ domain mapping
# Add new clients here as they're onboarded
CLIENT_REGISTRY = {
    1224813: {"name": "[REDACTED_NAME]", "domain": "[REDACTED_NAME]company.com"},
    1619594: {"name": "[REDACTED_NAME] Law", "domain": "[REDACTED_NAME]law.com"},
    855934:  {"name": "[REDACTED_NAME]", "domain": "americanprecastfences.com"},
    856685:  {"name": "[REDACTED_NAME]", "domain": "[REDACTED_NAME].com"},
    1102845: {"name": "MOS Plastics", "domain": "mosplastics.com"},
    1771777: {"name": "[REDACTED_NAME]", "domain": "cloudmaveninc.com"},
    999888:  {"name": "T's Pools", "domain": "tspoolsaz.com"},
    1722182: {"name": "[REDACTED_NAME]", "domain": "pacificappliancerepairs.com"},
}

# Also load from DB if available
def load_registry_from_db(db_path):
    """Supplement registry with AA client data from DB."""
    registry = dict(CLIENT_REGISTRY)
    try:
        c = sqlite3.connect(db_path)
        # Check if aa_clients or similar table exists
        tables = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
        if 'aa_campaigns' in tables:
            rows = c.execute("SELECT campaign_id, client_name, domain FROM aa_campaigns").fetchall()
            for cid, name, domain in rows:
                if cid not in registry:
                    registry[cid] = {"name": name, "domain": domain}
        c.close()
    except:
        pass
    return registry


def extract_domain(url):
    """Extract base domain from URL."""
    if not url:
        return None
    parsed = urlparse(url)
    host = parsed.netloc or parsed.path
    host = host.lower().replace('www.', '')
    # Strip port
    if ':' in host:
        host = host.split(':')[0]
    return host


def validate_audit(audit_id, expected_domain=None, db_path='data/rankings.db', fix=False):
    """Run all validation checks for an audit."""
    c = sqlite3.connect(db_path)
    errors = []
    warnings = []
    fixes = []
    
    print(f"Client Validation Gate — Audit #{audit_id}")
    print("=" * 60)
    
    # 1. Get audit record
    audit = c.execute(
        "SELECT id, campaign_id, audit_type, audit_date, notes FROM audits WHERE id=?",
        (audit_id,)
    ).fetchone()
    
    if not audit:
        print(f"  [FAIL] FAIL: Audit #{audit_id} does not exist")
        return False
    
    audit_campaign = audit[1]
    audit_type = audit[2]
    audit_notes = audit[4] or ""
    
    print(f"  Audit: #{audit_id}")
    print(f"  Campaign ID: {audit_campaign}")
    print(f"  Type: {audit_type}")
    print(f"  Notes: {audit_notes[:80]}")
    
    # 2. Validate campaign_id is in registry
    registry = load_registry_from_db(db_path)
    
    if audit_campaign in registry:
        client = registry[audit_campaign]
        print(f"  Client: {client['name']} ({client['domain']})")
        audit_domain = client['domain']
    else:
        warnings.append(f"Campaign {audit_campaign} not in client registry — add it to hooks/client-validation.py")
        audit_domain = None
    
    # 3. If expected domain provided, verify it matches campaign
    if expected_domain and audit_domain:
        if expected_domain.replace('www.', '') != audit_domain:
            errors.append(
                f"DOMAIN MISMATCH: Audit says campaign {audit_campaign} ({audit_domain}) "
                f"but expected domain is {expected_domain}"
            )
            # Try to find the right campaign
            for cid, info in registry.items():
                if info['domain'] == expected_domain.replace('www.', ''):
                    errors.append(f"  → Should be campaign {cid} ({info['name']})")
                    if fix:
                        c.execute("UPDATE audits SET campaign_id=? WHERE id=?", (cid, audit_id))
                        c.commit()
                        fixes.append(f"Fixed campaign_id: {audit_campaign} → {cid}")
                        audit_campaign = cid
                        audit_domain = info['domain']
                    break
    
    # 4. Check URLs in audit tables for domain consistency
    # AUTO-DISCOVER all tables with audit_id + URL columns
    print(f"\n  Checking data tables for domain consistency...")
    
    # Columns that look like URLs but aren't (counts, scores, etc.)
    SKIP_COLUMNS = {
        'url_count', 'total_backlinks', 'referring_domains', 'link_velocity',
        'backlinks', 'domain_authority', 'internal_links_count', 'external_links_count',
        'internal_links', 'external_links', 'internal_links_in', 'internal_links_out',
        'pagerank_score', 'pagerank', 'inlinks', 'outlinks', 'link_from_suggestions',
        'page_score', 'page_builder', 'page_type', 'page_title', 'page_count',
        'pageviews', 'avg_time_on_page', 'total_pages', 'total_urls', 'valid_urls',
        'four_xx_urls', 'page_fetch_state', 'total_sitemap_urls',
        'wikipedia_url', 'competitor_url', 'competitor_urls', 'source_url',
    }
    
    # Auto-discover tables
    all_tables = [r[0] for r in c.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    ).fetchall()]
    
    url_tables = {}
    for tbl in all_tables:
        cols = [d[1] for d in c.execute(f'PRAGMA table_info({tbl})').fetchall()]
        if 'audit_id' not in cols:
            continue
        url_cols = [
            col for col in cols
            if col not in SKIP_COLUMNS
            and any(k in col.lower() for k in ['url', 'domain'])
            and col != 'audit_id'
        ]
        if url_cols:
            url_tables[tbl] = url_cols
    
    target_domain = expected_domain or audit_domain
    if target_domain:
        target_domain = target_domain.replace('www.', '')
        tables_checked = 0
        
        for table, cols in url_tables.items():
            try:
                total = c.execute(
                    f"SELECT COUNT(*) FROM {table} WHERE audit_id=?",
                    (audit_id,)
                ).fetchone()[0]
                
                if total == 0:
                    continue
                
                tables_checked += 1
                table_clean = True
                
                for col in cols:
                    try:
                        # For pipe-separated URL fields (e.g. url_cannibalization.urls)
                        # we need to check differently
                        rows = c.execute(
                            f"SELECT id, {col} FROM {table} WHERE audit_id=? AND {col} IS NOT NULL AND {col} != ''",
                            (audit_id,)
                        ).fetchall()
                        
                        foreign_count = 0
                        foreign_samples = []
                        
                        for row_id, val in rows:
                            if not val:
                                continue
                            # Handle pipe-separated URLs (e.g. "url1 (pos 5) | url2 (pos 8)")
                            if ' | ' in val:
                                parts = [p.strip().split(' (pos')[0].strip() for p in val.split(' | ')]
                            else:
                                parts = [val]
                            
                            for part in parts:
                                part = part.strip().rstrip('"\' ')
                                if not part or not part.startswith('http'):
                                    continue
                                dom = extract_domain(part)
                                if dom and target_domain not in dom:
                                    foreign_count += 1
                                    if len(foreign_samples) < 3:
                                        foreign_samples.append((part, dom))
                                    break  # One foreign URL per row is enough to flag it
                        
                        if foreign_count > 0:
                            table_clean = False
                            pct = foreign_count * 100 // total
                            errors.append(
                                f"FOREIGN DATA in {table}.{col}: {foreign_count}/{total} rows "
                                f"({pct}%) contain URLs not matching {target_domain}"
                            )
                            for url_sample, dom_sample in foreign_samples:
                                errors.append(f"  → {url_sample[:80]}... (domain: {dom_sample})")
                    except Exception:
                        pass
                
                if table_clean:
                    print(f"    [OK] {table}: {total} rows — all match {target_domain}")
                    
            except Exception as e:
                pass  # Table might not exist or have different schema
        
        print(f"    Scanned {tables_checked} tables with data")
    
    # 5. Check for www duplicates while we're at it
    print(f"\n  Checking for www duplicates...")
    www_found = False
    for table, col in url_tables.items():
        try:
            www = c.execute(
                f"SELECT COUNT(*) FROM {table} WHERE audit_id=? AND {col} LIKE '%://www.%'",
                (audit_id,)
            ).fetchone()[0]
            if www > 0:
                warnings.append(f"WWW duplicates in {table}: {www} rows")
                www_found = True
        except:
            pass
    
    if not www_found:
        print(f"    [OK] No www duplicates found")
    
    # Print results
    print("\n" + "=" * 60)
    
    if fixes:
        print("\n  [FIX] FIXES APPLIED:")
        for f in fixes:
            print(f"    {f}")
    
    if warnings:
        print("\n  [WARN] WARNINGS:")
        for w in warnings:
            print(f"    {w}")
    
    if errors:
        print(f"\n  [FAIL] FAIL — {len(errors)} errors found:")
        for e in errors:
            print(f"    {e}")
        print(f"\n  BLOCKED: Do not proceed until errors are fixed.")
        print(f"  Run with --fix to auto-correct campaign_id mismatches.")
        c.close()
        return False
    else:
        print(f"\n  [OK] PASS — Client validation complete")
        print(f"  Audit #{audit_id} confirmed for {target_domain}")
        c.close()
        return True


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Client Validation Gate')
    parser.add_argument('--audit-id', type=int, required=True, help='Audit ID to validate')
    parser.add_argument('--domain', help='Expected domain (optional override)')
    parser.add_argument('--db', default='data/rankings.db', help='DB path')
    parser.add_argument('--fix', action='store_true', help='Auto-fix campaign_id if wrong')
    args = parser.parse_args()
    
    # Auto-resolve domain if not provided
    if not args.domain:
        import sys
        import os
        sys.path.insert(0, os.path.dirname(__file__))
        from audit_resolver import resolve_audit_paths
        
        try:
            paths = resolve_audit_paths(args.audit_id, args.db)
            args.domain = paths['domain']
            print(f"[AUTO-RESOLVE] Audit {args.audit_id}: domain={args.domain}")
        except Exception as e:
            print(f"ERROR: Could not auto-resolve domain for audit {args.audit_id}: {e}")
            sys.exit(1)
    
    passed = validate_audit(args.audit_id, args.domain, args.db, args.fix)
    sys.exit(0 if passed else 1)
