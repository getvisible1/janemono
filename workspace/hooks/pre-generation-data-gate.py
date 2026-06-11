#!/usr/bin/env python3
"""
Pre-Generation Data Gate — MUST run BEFORE doc generator.
Validates that DB data is clean and complete enough to produce a usable doc.
If this fails, fix the data FIRST. Do not generate.

Usage:
    python hooks/pre-generation-data-gate.py --audit-id 37 --db data/rankings.db
"""
import sqlite3, sys, argparse
sys.stdout.reconfigure(encoding='utf-8')

def run_gate(audit_id, db_path='data/rankings.db'):
    c = sqlite3.connect(db_path)
    errors = []
    warnings = []
    
    print(f"Pre-Generation Data Gate — Audit #{audit_id}")
    print("=" * 60)
    
    total = c.execute("SELECT COUNT(*) FROM recommendations WHERE audit_id=?", (audit_id,)).fetchone()[0]
    print(f"Total recommendations: {total}")
    
    if total == 0:
        errors.append("ZERO recommendations in DB")
        print("  [FAIL] No recommendations found")
        return False
    
    # 1. source_tool populated
    no_source = c.execute(
        "SELECT COUNT(*) FROM recommendations WHERE audit_id=? AND (source_tool IS NULL OR source_tool='')",
        (audit_id,)
    ).fetchone()[0]
    if no_source > 0:
        errors.append(f"{no_source}/{total} recs missing source_tool")
        print(f"  [FAIL] source_tool: {no_source} empty")
    else:
        print(f"  [OK] source_tool: all populated")
    
    # 2. replace_text populated
    no_replace = c.execute(
        "SELECT COUNT(*) FROM recommendations WHERE audit_id=? AND (replace_text IS NULL OR replace_text='')",
        (audit_id,)
    ).fetchone()[0]
    if no_replace > total * 0.1:
        errors.append(f"{no_replace}/{total} recs missing replace_text ({no_replace*100//total}%)")
        print(f"  [FAIL] replace_text: {no_replace} empty ({no_replace*100//total}%)")
    elif no_replace > 0:
        warnings.append(f"{no_replace}/{total} recs missing replace_text")
        print(f"  [WARN] replace_text: {no_replace} empty")
    else:
        print(f"  [OK] replace_text: all populated")
    
    # 3. find_text on executable categories
    for cat in ['opening_para', 'technical_seo', 'redirects']:
        cat_total = c.execute("SELECT COUNT(*) FROM recommendations WHERE audit_id=? AND category=?", (audit_id, cat)).fetchone()[0]
        no_find = c.execute(
            "SELECT COUNT(*) FROM recommendations WHERE audit_id=? AND category=? AND (find_text IS NULL OR find_text='')",
            (audit_id, cat)
        ).fetchone()[0]
        if cat_total > 0 and no_find > cat_total * 0.2:
            errors.append(f"{cat}: {no_find}/{cat_total} missing find_text")
            print(f"  [FAIL] {cat} find_text: {no_find}/{cat_total} empty")
        elif cat_total > 0:
            print(f"  [OK] {cat} find_text: {cat_total - no_find}/{cat_total}")
    
    # 4. Client domain populated
    audit = c.execute("SELECT campaign_id FROM audits WHERE id=?", (audit_id,)).fetchone()
    if audit:
        client = c.execute("SELECT domain FROM clients WHERE campaign_id=?", (audit[0],)).fetchone()
        if client and client[0] and client[0] != 'unknown':
            print(f"  [OK] Client domain: {client[0]}")
        else:
            errors.append("Client domain is NULL or 'unknown'")
            print(f"  [FAIL] Client domain missing")
    
    # 5. No www URLs in data
    for col in ['page_url', 'target_url', 'source_url']:
        try:
            www = c.execute(
                f"SELECT COUNT(*) FROM recommendations WHERE audit_id=? AND {col} LIKE '%://www.%'",
                (audit_id,)
            ).fetchone()[0]
            if www > 0:
                errors.append(f"{www} www URLs in {col}")
                print(f"  [FAIL] www in {col}: {www}")
        except:
            pass
    
    # 6. No duplicate site-wide recs
    for cat in ['schema', 'geo_readiness', 'eeat']:
        dupes = c.execute(
            "SELECT title, COUNT(*) FROM recommendations WHERE audit_id=? AND category=? GROUP BY title HAVING COUNT(*) > 1",
            (audit_id, cat)
        ).fetchall()
        if dupes:
            errors.append(f"Duplicate {cat} recs: {[d[0] for d in dupes]}")
            print(f"  [FAIL] Duplicate {cat}: {len(dupes)} titles repeated")
    
    # 7. Category breakdown
    print(f"\n  Category breakdown:")
    cats = c.execute(
        "SELECT category, COUNT(*) FROM recommendations WHERE audit_id=? GROUP BY category ORDER BY COUNT(*) DESC",
        (audit_id,)
    ).fetchall()
    for cat, cnt in cats:
        print(f"    {cat}: {cnt}")
    
    print("\n" + "=" * 60)
    if errors:
        print(f"[FAIL] FAIL — {len(errors)} errors. Fix data before generating.")
        for e in errors:
            print(f"  [FAIL] {e}")
        return False
    elif warnings:
        print(f"[WARN] PASS WITH WARNINGS — {len(warnings)}")
        for w in warnings:
            print(f"  [WARN] {w}")
        return True
    else:
        print(f"[OK] PASS — Data is clean. Safe to generate.")
        return True

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--db', default='data/rankings.db')
    args = parser.parse_args()
    passed = run_gate(args.audit_id, args.db)
    sys.exit(0 if passed else 1)
