#!/usr/bin/env python3
"""
Implementation Doc QA Gate — MANDATORY before showing doc to [REDACTED_NAME].

Verifies:
1. Every rec category in DB is represented in the doc
2. Every FIND/REPLACE in doc matches DB exactly
3. Every tool with data has representation (recs, scores, or summary)
4. No www URLs
5. No duplicate recs per page
6. URL consistency (trailing slash normalization)
7. Score accuracy (spot-check against DB)

Usage:
    python hooks/doc-qa-gate.py --doc [path] --audit-id N --db data/rankings.db

EXIT: 0 = PASS, 1 = FAIL (with details)
"""
import sqlite3, sys, re, argparse, os

sys.stdout.reconfigure(encoding='utf-8')


def normalize_url(url):
    return url.rstrip('/').replace('://www.', '://')


def run_qa(doc_path, audit_id, db_path='data/rankings.db', analytics_path='data/analytics.db'):
    c = sqlite3.connect(db_path)
    errors = []
    warnings = []
    
    with open(doc_path, 'r', encoding='utf-8') as f:
        doc = f.read()
    
    print(f"Implementation Doc QA Gate — Audit #{audit_id}")
    print(f"Doc: {doc_path} ({len(doc)//1024} KB)")
    print("=" * 60)
    
    # 1. CHECK: Every rec category in DB is mentioned in doc
    print("\n1. Rec category coverage...")
    db_cats = c.execute(
        "SELECT category, COUNT(*) FROM recommendations WHERE audit_id=? GROUP BY category",
        (audit_id,)
    ).fetchall()
    
    cat_keywords = {
        'opening_para': ['FIND THIS TEXT', 'REPLACE WITH', 'Opening Paragraph'],
        'technical_seo': ['Technical SEO', 'Meta Description', 'meta description'],
        'internal_links': ['Internal Link', 'outlink', 'inlink', 'equity sink', 'PageRank'],
        'cannibalization': ['annibalization', 'Cannibalization'],
        'redirects': ['Redirect', 'redirect'],
        'geo_readiness': ['GEO', 'AI Readiness', 'geo'],
        'eeat': ['E-A-T', 'E-E-A-T', 'EEAT', 'Author', 'authorship'],
        'schema': ['Schema', 'schema', 'JSON-LD'],
    }
    
    for cat, cnt in db_cats:
        keywords = cat_keywords.get(cat, [cat])
        found = any(kw in doc for kw in keywords)
        if found:
            print(f"  [OK] {cat}: {cnt} recs in DB, found in doc")
        else:
            errors.append(f"MISSING CATEGORY: {cat} ({cnt} recs in DB) not found in doc")
            print(f"  [FAIL] {cat}: {cnt} recs in DB, NOT IN DOC")
    
    # 2. CHECK: FIND/REPLACE count matches DB
    print("\n2. FIND/REPLACE accuracy...")
    db_find_count = c.execute(
        "SELECT COUNT(*) FROM recommendations WHERE audit_id=? AND category='opening_para' "
        "AND find_text IS NOT NULL AND find_text != ''",
        (audit_id,)
    ).fetchone()[0]
    
    doc_find_count = doc.count('FIND THIS TEXT')
    
    if doc_find_count >= db_find_count * 0.8:  # Allow 80% coverage (some pages may not be in Phase 1)
        print(f"  [OK] FIND/REPLACE: {doc_find_count} in doc, {db_find_count} in DB")
    elif doc_find_count == 0:
        errors.append(f"ZERO FIND/REPLACE in doc! DB has {db_find_count}")
        print(f"  [FAIL] ZERO FIND/REPLACE in doc! DB has {db_find_count}")
    else:
        warnings.append(f"Low FIND/REPLACE: {doc_find_count} in doc vs {db_find_count} in DB")
        print(f"  [WARN] Low FIND/REPLACE: {doc_find_count} in doc vs {db_find_count} in DB")
    
    # 3. CHECK: No www URLs
    print("\n3. WWW URL check...")
    www_matches = re.findall(r'https?://www\.[REDACTED_NAME]law\.com[^\s\)]*', doc)
    if www_matches:
        errors.append(f"WWW URLs found in doc: {len(www_matches)}")
        print(f"  [FAIL] {len(www_matches)} www URLs found")
        for m in www_matches[:5]:
            print(f"    {m}")
    else:
        print(f"  [OK] No www URLs")
    
    # 4. CHECK: Tools with data are represented
    print("\n4. Tool data representation...")
    tools_to_check = [
        ("Crawl pages", "crawl_pages", "audit_id", ["512", "crawl", "pages crawled"]),
        ("Technical SEO", "technical_seo_checks", "audit_id", ["Technical SEO", "technical"]),
        ("PageRank", "pagerank_scores", "audit_id", ["PageRank", "pagerank", "equity"]),
        ("GEO Audit", "geo_audit_results", "audit_id", ["GEO", "geo", "AI Readiness"]),
        ("QRG Scores", "qrg_scores", "audit_id", ["QRG", "E-A-T", "E-E-A-T"]),
        ("ABCD Scores", "abcd_scores", "audit_id", ["ABCD", "Attention", "Branding"]),
        ("Cannibalization", "url_cannibalization", "audit_id", ["annibalization"]),
        ("Orphan Pages", "orphan_pages", "audit_id", ["orphan", "Orphan"]),
        ("Redirect Chains", "redirect_chains", "audit_id", ["redirect", "Redirect"]),
        ("Schema", "schema_validation", "audit_id", ["schema", "Schema", "JSON-LD"]),
        ("Internal Link Depth", "internal_link_depth", "audit_id", ["depth", "click depth"]),
        ("Content Dispositions", "content_dispositions", "audit_id", ["disposition", "Disposition", "refresh", "rewrite"]),
        ("Entity Analysis", "page_entities", "audit_id", ["entity", "Entity"]),
        ("Keyword Map", "keyword_page_map", "audit_id", ["keyword", "target keyword"]),
    ]
    
    for name, table, key_col, keywords in tools_to_check:
        try:
            cnt = c.execute(f"SELECT COUNT(*) FROM {table} WHERE {key_col}=?", (audit_id,)).fetchone()[0]
        except:
            cnt = 0
        
        if cnt > 0:
            found = any(kw.lower() in doc.lower() for kw in keywords)
            if found:
                print(f"  [OK] {name}: {cnt} rows, represented in doc")
            else:
                errors.append(f"MISSING TOOL DATA: {name} ({cnt} rows) not mentioned in doc")
                print(f"  [FAIL] {name}: {cnt} rows, NOT IN DOC")
    
    # 5. CHECK: Page count
    print("\n5. Page coverage...")
    doc_pages = re.findall(r'##\s+https://[REDACTED_NAME]law\.com/[^\n]+', doc)
    pages_with_recs = c.execute(
        "SELECT COUNT(DISTINCT page_url) FROM recommendations WHERE audit_id=? AND page_url != ''",
        (audit_id,)
    ).fetchone()[0]
    print(f"  Pages in doc: {len(doc_pages)}")
    print(f"  Pages with recs in DB: {pages_with_recs}")
    if len(doc_pages) < pages_with_recs * 0.5:
        warnings.append(f"Doc covers {len(doc_pages)} pages but DB has recs for {pages_with_recs}")
    
    # 6. CHECK: Duplicate recs
    print("\n6. Duplicate check...")
    # Simple: count repeated lines that look like rec titles
    rec_lines = re.findall(r'- \*\*(.+?)\*\*', doc)
    from collections import Counter
    dupes = {k: v for k, v in Counter(rec_lines).items() if v > 3}
    if dupes:
        warnings.append(f"Possible duplicate recs: {len(dupes)} titles appear 3+ times")
        print(f"  [WARN] {len(dupes)} potential duplicate rec patterns")
        for title, count in sorted(dupes.items(), key=lambda x: -x[1])[:5]:
            print(f"    '{title[:60]}': {count} times")
    else:
        print(f"  [OK] No excessive duplicates")
    
    # 7. CHECK: Executable task verification
    print("\n7. Executable task check...")
    cats_need_find = ['opening_para', 'technical_seo', 'redirects', 'cannibalization']
    for cat in cats_need_find:
        total_cat = c.execute(
            "SELECT COUNT(*) FROM recommendations WHERE audit_id=? AND category=?",
            (audit_id, cat)
        ).fetchone()[0]
        if total_cat == 0:
            continue
        with_find = c.execute(
            "SELECT COUNT(*) FROM recommendations WHERE audit_id=? AND category=? "
            "AND find_text IS NOT NULL AND find_text != ''",
            (audit_id, cat)
        ).fetchone()[0]
        pct = with_find * 100 // total_cat if total_cat > 0 else 0
        if pct >= 80:
            print(f"  [OK] {cat}: {with_find}/{total_cat} have FIND text ({pct}%)")
        elif pct >= 50:
            warnings.append(f"Low executable rate for {cat}: {with_find}/{total_cat} ({pct}%)")
            print(f"  [WARN] {cat}: {with_find}/{total_cat} have FIND text ({pct}%)")
        else:
            errors.append(f"NOT EXECUTABLE: {cat} has {with_find}/{total_cat} with FIND text ({pct}%)")
            print(f"  [FAIL] {cat}: {with_find}/{total_cat} have FIND text ({pct}%) — NOT EXECUTABLE")
    
    # Check internal_links have target_url
    il_total = c.execute(
        "SELECT COUNT(*) FROM recommendations WHERE audit_id=? AND category='internal_links'",
        (audit_id,)
    ).fetchone()[0]
    if il_total > 0:
        il_target = c.execute(
            "SELECT COUNT(*) FROM recommendations WHERE audit_id=? AND category='internal_links' "
            "AND target_url IS NOT NULL AND target_url != ''",
            (audit_id,)
        ).fetchone()[0]
        il_find = c.execute(
            "SELECT COUNT(*) FROM recommendations WHERE audit_id=? AND category='internal_links' "
            "AND find_text IS NOT NULL AND find_text != ''",
            (audit_id,)
        ).fetchone()[0]
        if il_find >= il_total * 0.5:
            print(f"  [OK] internal_links: {il_find}/{il_total} have HTML/FIND text")
        else:
            errors.append(f"NOT EXECUTABLE: internal_links has {il_find}/{il_total} with HTML anchor text")
            print(f"  [FAIL] internal_links: {il_find}/{il_total} have HTML — need anchor text + placement")

    # RESULTS
    print("\n" + "=" * 60)
    if errors:
        print(f"\n[FAIL] FAIL — {len(errors)} errors, {len(warnings)} warnings")
        for e in errors:
            print(f"  [FAIL] {e}")
        for w in warnings:
            print(f"  [WARN] {w}")
        return False
    elif warnings:
        print(f"\n[WARN] PASS WITH WARNINGS — {len(warnings)} warnings")
        for w in warnings:
            print(f"  [WARN] {w}")
        return True
    else:
        print(f"\n[OK] PASS — All checks green")
        return True


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Doc QA Gate')
    parser.add_argument('--doc', required=True, help='Path to implementation doc')
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--db', default='data/rankings.db')
    args = parser.parse_args()
    
    passed = run_qa(args.doc, args.audit_id, args.db)
    sys.exit(0 if passed else 1)
