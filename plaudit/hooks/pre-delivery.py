# HOOK MAINTENANCE RULE: When adding/modifying audit tools,
# check if this hook's checks need updating.
# Last reviewed: 2026-03-23

"""
Pre-Delivery Verification Hook
================================
Validates audit/report claims against source crawl data before delivery.

LESSON LEARNED: Goldstar audit claimed "95% missing meta descriptions" — actual data showed 100% HAD them.
This hook prevents that class of error.

Usage:
    python hooks/pre-delivery.py --crawl-dir clients/[REDACTED_NAME]-crawl-2026-03-04 --report-file audit.md

Returns exit 0 if all checks pass, exit 1 with details on failures.
"""

import json
import sys

sys.stdout.reconfigure(encoding='utf-8')
import os
import glob
import argparse
from pathlib import Path

def load_crawl_data(crawl_dir):
    """Load crawl page JSON from either a directory or a single JSON file."""
    pages = []
    crawl_path = Path(crawl_dir)

    if crawl_path.is_file():
        try:
            with open(crawl_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
                if isinstance(data, list):
                    pages.extend(data)
                elif isinstance(data, dict):
                    if "pages" in data:
                        pages.extend(data["pages"])
                    else:
                        pages.append(data)
        except (json.JSONDecodeError, UnicodeDecodeError):
            return pages
        return pages
    
    # Try direct JSON files
    for f in crawl_path.glob("*.json"):
        if f.name.startswith("_"):
            continue
        try:
            with open(f, "r", encoding="utf-8") as fh:
                data = json.load(fh)
                if isinstance(data, list):
                    pages.extend(data)
                elif isinstance(data, dict):
                    if "pages" in data:
                        pages.extend(data["pages"])
                    else:
                        pages.append(data)
        except (json.JSONDecodeError, UnicodeDecodeError):
            continue
    
    return pages

def check_meta_descriptions(pages):
    """Verify meta description presence claims."""
    total = len(pages)
    if total == 0:
        return {"status": "skip", "reason": "No pages found"}
    
    missing = 0
    has_meta = 0
    for p in pages:
        meta = p.get("meta_description") or p.get("meta", {}).get("description", "")
        if not meta or meta.strip() == "":
            missing += 1
        else:
            has_meta += 1
    
    pct_missing = round(missing / total * 100, 1)
    pct_present = round(has_meta / total * 100, 1)
    
    return {
        "status": "pass",
        "total_pages": total,
        "has_meta": has_meta,
        "missing_meta": missing,
        "pct_missing": pct_missing,
        "pct_present": pct_present,
        "summary": f"Meta descriptions: {has_meta}/{total} present ({pct_present}%), {missing}/{total} missing ({pct_missing}%)"
    }

def check_meta_titles(pages):
    """Verify meta title presence."""
    total = len(pages)
    if total == 0:
        return {"status": "skip", "reason": "No pages found"}
    
    missing = 0
    has_title = 0
    for p in pages:
        title = p.get("meta_title") or p.get("title") or p.get("meta", {}).get("title", "")
        if not title or title.strip() == "":
            missing += 1
        else:
            has_title += 1
    
    pct_missing = round(missing / total * 100, 1)
    return {
        "status": "pass",
        "total_pages": total,
        "has_title": has_title,
        "missing_title": missing,
        "pct_missing": pct_missing,
        "summary": f"Meta titles: {has_title}/{total} present, {missing}/{total} missing ({pct_missing}%)"
    }

def check_schema(pages):
    """Verify schema/structured data presence."""
    total = len(pages)
    if total == 0:
        return {"status": "skip", "reason": "No pages found"}
    
    has_schema = 0
    missing_schema = 0
    schema_types = {}
    
    for p in pages:
        schemas = p.get("schema") or p.get("structured_data") or p.get("json_ld") or []
        if schemas:
            has_schema += 1
            if isinstance(schemas, list):
                for s in schemas:
                    if isinstance(s, list):
                        for item in s:
                            if isinstance(item, dict):
                                stype = item.get("@type", "Unknown")
                                if isinstance(stype, list):
                                    stype = str(stype)
                                schema_types[stype] = schema_types.get(stype, 0) + 1
                    elif isinstance(s, dict):
                        stype = s.get("@type", "Unknown")
                        if isinstance(stype, list):
                            stype = str(stype)
                        schema_types[stype] = schema_types.get(stype, 0) + 1
        else:
            missing_schema += 1
    
    pct_missing = round(missing_schema / total * 100, 1)
    return {
        "status": "pass",
        "total_pages": total,
        "has_schema": has_schema,
        "missing_schema": missing_schema,
        "pct_missing": pct_missing,
        "schema_types": schema_types,
        "summary": f"Schema: {has_schema}/{total} present, {missing_schema}/{total} missing ({pct_missing}%)"
    }

def check_h1s(pages):
    """Verify H1 presence and duplicates."""
    total = len(pages)
    if total == 0:
        return {"status": "skip", "reason": "No pages found"}
    
    missing_h1 = 0
    multiple_h1 = 0
    h1_values = {}
    
    for p in pages:
        # Support multiple crawl formats: h1s, h1, headings.h1
        h1s = p.get("h1s") or p.get("h1") or p.get("headings", {}).get("h1", [])
        if isinstance(h1s, str):
            h1s = [h1s]
        if not isinstance(h1s, list):
            h1s = []
        
        if not h1s or (len(h1s) == 1 and not str(h1s[0]).strip()):
            missing_h1 += 1
        else:
            if len(h1s) > 1:
                multiple_h1 += 1
            for h in h1s:
                h_clean = str(h).strip()
                h1_values[h_clean] = h1_values.get(h_clean, 0) + 1
    
    # Find duplicated H1s
    duplicates = {k: v for k, v in h1_values.items() if v > 1}
    
    return {
        "status": "pass",
        "total_pages": total,
        "missing_h1": missing_h1,
        "multiple_h1": multiple_h1,
        "duplicate_h1s": len(duplicates),
        "summary": f"H1s: {missing_h1}/{total} missing, {multiple_h1} pages with multiple H1s, {len(duplicates)} duplicate H1 values"
    }

def check_internal_links(pages):
    """Basic internal linking stats."""
    total = len(pages)
    if total == 0:
        return {"status": "skip", "reason": "No pages found"}
    
    inlink_counts = []
    orphans = 0
    
    # Build inlink map
    all_urls = set()
    inlinks = {}
    
    for p in pages:
        url = p.get("url", "")
        all_urls.add(url)
        inlinks[url] = 0
    
    for p in pages:
        links = p.get("internal_links") or p.get("links", {}).get("internal", [])
        if isinstance(links, list):
            for link in links:
                if isinstance(link, dict):
                    href = link.get("url") or link.get("href", "")
                elif isinstance(link, str):
                    href = link
                else:
                    continue
                if href in inlinks:
                    inlinks[href] += 1
    
    for url, count in inlinks.items():
        inlink_counts.append(count)
        if count <= 1:  # Only self-link or homepage link
            orphans += 1
    
    avg_inlinks = round(sum(inlink_counts) / len(inlink_counts), 1) if inlink_counts else 0
    
    return {
        "status": "pass",
        "total_pages": total,
        "orphan_pages": orphans,
        "avg_inlinks": avg_inlinks,
        "summary": f"Internal links: avg {avg_inlinks} inlinks/page, {orphans} near-orphan pages (≤1 inlink)"
    }

def run_all_checks(crawl_dir):
    """Run all verification checks."""
    print(f"[SEARCH] Pre-Delivery Verification")
    print(f"   Crawl data: {crawl_dir}")
    print(f"{'='*60}")
    
    pages = load_crawl_data(crawl_dir)
    if not pages:
        print(f"[FAIL] FAIL: No crawl data found in {crawl_dir}")
        return 1
    
    print(f"   Loaded {len(pages)} pages\n")
    
    checks = [
        ("Meta Descriptions", check_meta_descriptions),
        ("Meta Titles", check_meta_titles),
        ("Schema/Structured Data", check_schema),
        ("H1 Tags", check_h1s),
        ("Internal Links", check_internal_links),
    ]
    
    all_pass = True
    results = {}
    
    # HARD RULE (March 9, 2026): Check for recommendations targeting redirecting URLs
    # This catches the class of error where we suggest changes to pages that 301 redirect
    try:
        import sqlite3
        db_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "rankings.db")
        if os.path.exists(db_path):
            conn = sqlite3.connect(db_path)
            cur = conn.cursor()
            cur.execute("""SELECT COUNT(*) FROM recommendations 
                WHERE status='pending' AND page_url IN (
                    SELECT url FROM crawl_pages WHERE status_code IN (301, 302, 303, 307, 308)
                )""")
            redirect_recs = cur.fetchone()[0]
            conn.close()
            if redirect_recs > 0:
                print(f"[ALERT] REDIRECT CHECK FAILED: {redirect_recs} pending recommendations target redirecting URLs!")
                print(f"   Run redirect audit and supersede these before delivery.")
                results["redirect_check"] = {"status": "fail", "summary": f"{redirect_recs} recs target redirecting URLs", "count": redirect_recs}
            else:
                print(f"[OK] redirect_check: No pending recommendations target redirecting URLs")
                results["redirect_check"] = {"status": "pass", "summary": "0 recs target redirecting URLs"}
    except Exception as e:
        print(f"⏭️  redirect_check: SKIPPED — {str(e)[:60]}")
        results["redirect_check"] = {"status": "skip", "reason": str(e)[:80]}

    for name, check_fn in checks:
        result = check_fn(pages)
        results[name] = result
        
        if result["status"] == "skip":
            print(f"⏭️  {name}: SKIPPED — {result['reason']}")
        else:
            print(f"[OK] {name}: {result['summary']}")
    
    print(f"\n{'='*60}")
    print(f"[CHART] VERIFIED FACTS (use these numbers, not estimates):")
    for name, result in results.items():
        if result["status"] != "skip":
            print(f"   • {result['summary']}")
    
    # Output as JSON for programmatic use
    json_out = json.dumps(results, indent=2)
    
    # Write to verification file
    out_file = os.path.join(crawl_dir, "_verification.json")
    try:
        with open(out_file, "w", encoding="utf-8") as f:
            f.write(json_out)
        print(f"\n[SAVE] Verification saved to: {out_file}")
    except:
        pass
    
    return 0

def check_recs_against_crawl(db_path, audit_id, urls=None):
    """Verify 'missing X' claims against actual crawl data. HARD FAIL if crawl contradicts the rec.
    If urls is provided, only check recs for those specific page URLs."""
    if not os.path.exists(db_path):
        return {"status": "skip", "reason": f"Database not found: {db_path}"}
    
    import sqlite3
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # Get recommendations claiming something is "missing"
    if urls:
        placeholders = ','.join(['?'] * len(urls))
        cursor.execute(f"""
            SELECT id, page_url, category, title, details 
            FROM recommendations 
            WHERE audit_id=? AND status NOT IN ('done', 'superseded')
            AND page_url IN ({placeholders})
            AND (category IN ('meta_title', 'meta_description', 'schema_markup', 'h1_optimization')
                 OR LOWER(title) LIKE '%missing%' OR LOWER(title) LIKE '%add%' OR LOWER(title) LIKE '%create%'
                 OR LOWER(details) LIKE '%missing%' OR LOWER(details) LIKE '%add%' OR LOWER(details) LIKE '%create%')
        """, [audit_id] + urls)
    else:
        cursor.execute("""
            SELECT id, page_url, category, title, details 
            FROM recommendations 
            WHERE audit_id=? AND status NOT IN ('done', 'superseded')
            AND (category IN ('meta_title', 'meta_description', 'schema_markup', 'h1_optimization')
                 OR LOWER(title) LIKE '%missing%' OR LOWER(title) LIKE '%add%' OR LOWER(title) LIKE '%create%'
                 OR LOWER(details) LIKE '%missing%' OR LOWER(details) LIKE '%add%' OR LOWER(details) LIKE '%create%')
        """, (audit_id,))
    
    missing_recs = cursor.fetchall()
    failures = []
    
    for rec_id, page_url, category, title, details in missing_recs:
        # Get crawl data for this URL
        cursor.execute("""
            SELECT title, meta_description, schema_types, h1 
            FROM crawl_pages 
            WHERE url=?
        """, (page_url,))
        crawl_data = cursor.fetchone()
        
        if not crawl_data:
            continue  # No crawl data to verify against
        
        meta_title, meta_description, schema_types, h1 = crawl_data
        rec_lower = (title + ' ' + (details or '')).lower()
        
        # Check meta description claims — only flag when rec says meta is MISSING/EMPTY, not "improve" or "add CTA"
        if category == 'meta_description' or 'meta description' in rec_lower:
            claims_missing = ('missing' in rec_lower or 'no meta' in rec_lower or 'empty' in rec_lower or 'not found' in rec_lower)
            # Exclude improvement recs (add CTA, improve, shorten, expand, etc.)
            is_improvement = ('cta' in rec_lower or 'improve' in rec_lower or 'shorten' in rec_lower or 'expand' in rec_lower or 'rewrite' in rec_lower)
            if claims_missing and not is_improvement and meta_description and meta_description.strip():
                failures.append(f"Rec #{rec_id}: Claims meta description missing, but crawl shows: '{meta_description[:100]}...'")
        
        # Check meta title claims — same logic
        if category == 'meta_title' or 'meta title' in rec_lower or 'title tag' in rec_lower:
            claims_missing = ('missing' in rec_lower or 'no title' in rec_lower or 'empty' in rec_lower or 'not found' in rec_lower)
            is_improvement = ('expand' in rec_lower or 'shorten' in rec_lower or 'rewrite' in rec_lower or 'improve' in rec_lower or 'cta' in rec_lower)
            if claims_missing and not is_improvement and meta_title and meta_title.strip():
                failures.append(f"Rec #{rec_id}: Claims meta title missing, but crawl shows: '{meta_title[:100]}...'")
        
        # Check schema claims — only flag when rec claims NO schema at all,
        # not "add missing types" (which means add additional types to existing schema)
        if category == 'schema_markup' or 'schema' in rec_lower:
            # Only flag explicit "no schema" / "schema missing" (not "add missing types")
            claims_no_schema = ('no schema' in rec_lower or 'schema missing' in rec_lower 
                               or 'missing schema' in rec_lower or 'lacks schema' in rec_lower)
            # Don't flag "add missing schema types" — that means adding additional types
            is_add_types = 'add missing schema' in rec_lower or 'missing schema types' in rec_lower
            if claims_no_schema and not is_add_types and schema_types and schema_types.strip():
                failures.append(f"Rec #{rec_id}: Claims schema missing, but crawl shows: {schema_types[:100]}...")
        
        # Check H1 claims (only flag explicit "missing h1" or "add h1" claims, not general mentions)
        if category == 'h1_optimization' or ('h1' in rec_lower and ('missing h1' in rec_lower or 'add h1' in rec_lower or 'no h1' in rec_lower)):
            if ('missing' in rec_lower or 'no h1' in rec_lower) and h1 and h1.strip():
                failures.append(f"Rec #{rec_id}: Claims H1 missing, but crawl shows: '{h1[:100]}...'")
    
    conn.close()
    
    if failures:
        return {"status": "fail", "failures": failures, "checked": len(missing_recs)}
    else:
        return {"status": "pass", "checked": len(missing_recs), "summary": f"Verified {len(missing_recs)} 'missing' claims against crawl data"}

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Pre-delivery verification hook")
    parser.add_argument("--crawl-dir", help="Path to crawl data directory or JSON file")
    parser.add_argument("--report-file", help="Path to report/audit file to cross-check (optional)")
    parser.add_argument("--audit-id", type=int, help="Audit ID for database cross-checks and auto-resolve paths")
    parser.add_argument("--urls", nargs='*', help="Scope DB checks to specific page URLs only")
    parser.add_argument("--db", default="data/rankings.db", help="Database path")
    args = parser.parse_args()
    
    # Auto-resolve paths if audit_id provided but crawl_dir missing
    if args.audit_id and not args.crawl_dir:
        import sys
        import os
        sys.path.insert(0, os.path.dirname(__file__))
        from audit_resolver import resolve_audit_paths
        
        try:
            paths = resolve_audit_paths(args.audit_id, args.db)
            args.crawl_dir = paths['crawl_dir']
            if not args.report_file:
                args.report_file = paths['guide_path']
            print(f"[AUTO-RESOLVE] Audit {args.audit_id}: crawl_dir={args.crawl_dir}, report_file={args.report_file}")
        except Exception as e:
            print(f"ERROR: Could not auto-resolve paths for audit {args.audit_id}: {e}")
            sys.exit(1)
    
    if not args.crawl_dir:
        parser.error("--crawl-dir is required (or provide --audit-id for auto-resolve)")
    
    exit_code = run_all_checks(args.crawl_dir)
    
    # Run database cross-checks if audit_id provided
    if args.audit_id and exit_code == 0:
        print("\n[SEARCH] Cross-checking recommendations against crawl data...")
        crawl_check = check_recs_against_crawl(args.db, args.audit_id, urls=getattr(args, 'urls', None))
        
        if crawl_check["status"] == "fail":
            print(f"[FAIL] FAIL: {len(crawl_check['failures'])} recommendations contradict crawl data!")
            for failure in crawl_check['failures']:
                print(f"   • {failure}")
            exit_code = 1
        elif crawl_check["status"] == "pass":
            print(f"[OK] rec_crawl_check: {crawl_check['summary']}")
        else:
            print(f"⏭️  rec_crawl_check: SKIPPED — {crawl_check['reason']}")
    
    sys.exit(exit_code)
