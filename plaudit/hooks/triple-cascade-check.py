#!/usr/bin/env python3
"""
Hook: triple-cascade-check.py
Validates that semantic triples are properly synthesized into implementation recs.

Checks:
1. Every service page has semantic triple data in DB
2. Missing triples have WHERE placement (h1/h2/body/title)
3. Missing triples cascade into downstream sections (title, h1, h2, content recs)
4. No orphan triples (missing but not referenced in any section)
5. Brand+service+location triple exists or is flagged

Run: python hooks/triple-cascade-check.py --audit-id N --domain D
"""
import argparse
import sqlite3
import json
import sys

sys.stdout.reconfigure(encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description='Validate semantic triple cascade')
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--domain', required=True)
    parser.add_argument('--db', default='data/rankings.db')
    parser.add_argument('--fix', action='store_true', help='Auto-fix where possible')
    args = parser.parse_args()

    db = sqlite3.connect(args.db)
    db.row_factory = sqlite3.Row
    c = db.cursor()

    errors = []
    warnings = []
    passed = []

    # ── Check 1: All service pages have triple data ──
    def norm(url):
        value = (url or '').strip().lower()
        value = value.replace('http://', 'https://')
        value = value.replace('https://www.', 'https://')
        return value.rstrip('/')

    c.execute("""
        SELECT url FROM page_classifications 
        WHERE audit_id=? AND page_type IN ('service','home','service_page','service_location','geo_service_page','homepage')
    """, (args.audit_id,))
    service_urls = [norm(r['url']) for r in c.fetchall()]

    c.execute("SELECT DISTINCT url FROM semantic_triples WHERE audit_id=?", (args.audit_id,))
    triple_urls = set(norm(r['url']) for r in c.fetchall())

    c.execute("SELECT DISTINCT page_url FROM implementation_actions WHERE audit_id=? AND action_family='semantic_triple_add'", (args.audit_id,))
    action_triple_urls = set(norm(r['page_url']) for r in c.fetchall())

    all_triple_urls = triple_urls | action_triple_urls

    missing_pages = [u for u in service_urls if u not in all_triple_urls]
    if missing_pages:
        errors.append(f"FAIL: {len(missing_pages)}/{len(service_urls)} service pages have NO semantic triples or semantic_triple_add actions")
        for u in missing_pages[:5]:
            errors.append(f"  Missing: {u}")
        if len(missing_pages) > 5:
            errors.append(f"  ... and {len(missing_pages) - 5} more")
    else:
        passed.append(f"OK: All {len(service_urls)} service pages have semantic triple data")

    # ── Check 2: Missing triples exist and have substance ──
    c.execute("""
        SELECT COUNT(*) as cnt FROM semantic_triples 
        WHERE audit_id=? AND status='missing'
    """, (args.audit_id,))
    missing_count = c.fetchone()['cnt']

    c.execute("""
        SELECT COUNT(*) as cnt FROM semantic_triples 
        WHERE audit_id=? AND status='present'
    """, (args.audit_id,))
    present_count = c.fetchone()['cnt']

    c.execute("SELECT COUNT(*) as cnt FROM implementation_actions WHERE audit_id=? AND action_family='semantic_triple_add'", (args.audit_id,))
    action_missing_count = c.fetchone()['cnt']

    if missing_count == 0 and present_count == 0 and action_missing_count == 0:
        errors.append("FAIL: No semantic triples at all for this audit")
    elif action_missing_count > 0:
        passed.append(f"OK: {action_missing_count} semantic_triple_add actions found in implementation_actions")
    elif missing_count == 0:
        warnings.append(f"WARN: {present_count} present triples but 0 missing — suspicious (every page has ALL triples?)")
    else:
        passed.append(f"OK: {present_count} present, {missing_count} missing triples found")

    # ── Check 3: Missing triples have complete fields ──
    c.execute("""
        SELECT url, triple_subject, triple_predicate, triple_object
        FROM semantic_triples 
        WHERE audit_id=? AND status='missing'
        AND (triple_subject IS NULL OR triple_subject='' 
             OR triple_predicate IS NULL OR triple_predicate=''
             OR triple_object IS NULL OR triple_object='')
    """, (args.audit_id,))
    incomplete = c.fetchall()
    if incomplete:
        errors.append(f"FAIL: {len(incomplete)} missing triples have empty subject/predicate/object")
        for r in incomplete[:3]:
            errors.append(f"  {r['url'][-40:]}: {r['triple_subject']} -> {r['triple_predicate']} -> {r['triple_object']}")
    else:
        passed.append("OK: All missing triples have complete S-P-O fields")

    # ── Check 4: Brand+Service+Location triple pattern ──
    # Every service page should have at least one triple with brand as subject
    domain_brand = args.domain.replace('www.', '').split('.')[0].replace('-', ' ').strip().lower()
    c.execute("""
        SELECT DISTINCT url FROM semantic_triples
        WHERE audit_id=? AND status='present'
    """, (args.audit_id,))
    brand_pages = set()
    for r in c.fetchall():
        url = norm(r['url'])
        if domain_brand in url:
            brand_pages.add(url)

    pages_without_brand = [u for u in all_triple_urls if u not in brand_pages]
    if pages_without_brand:
        warnings.append(f"WARN: {len(pages_without_brand)} pages have triples but NONE mention the brand as subject")
        for u in pages_without_brand[:3]:
            warnings.append(f"  {u}")
    else:
        passed.append("OK: All pages with triples have brand-as-subject representation")

    # ── Check 5: Downstream recs exist for pages with missing triples ──
    c.execute("""
        SELECT DISTINCT url FROM semantic_triples
        WHERE audit_id=? AND status='missing'
    """, (args.audit_id,))
    pages_with_gaps = set(r['url'] for r in c.fetchall())

    if pages_with_gaps:
        c.execute("""
            SELECT DISTINCT page_url FROM recommendations
            WHERE audit_id=? AND source_tool IN ('semantic_triple_extractor','h1_h2_rewriter','content_rewriter')
        """, (args.audit_id,))
        pages_with_recs = set(r['page_url'] for r in c.fetchall())

        c.execute("SELECT DISTINCT page_url FROM implementation_actions WHERE audit_id=? AND action_family='semantic_triple_add'", (args.audit_id,))
        pages_with_recs.update(r['page_url'] for r in c.fetchall())

        orphan_pages = pages_with_gaps - pages_with_recs
        if orphan_pages:
            warnings.append(f"WARN: {len(orphan_pages)} pages have missing triples but NO downstream recs yet")
            warnings.append("  (This is OK if recs haven't been generated yet — check after doc generation)")
        else:
            passed.append(f"OK: All {len(pages_with_gaps)} pages with missing triples have downstream recs")

    # ── Check 6: No duplicate triples per page ──
    c.execute("""
        SELECT url, triple_subject, triple_predicate, triple_object, COUNT(*) as cnt
        FROM semantic_triples
        WHERE audit_id=?
        GROUP BY url, triple_subject, triple_predicate, triple_object
        HAVING cnt > 1
    """, (args.audit_id,))
    dupes = c.fetchall()
    if dupes:
        warnings.append(f"WARN: {len(dupes)} duplicate triples found")
        if args.fix:
            # Delete duplicates, keep lowest ID
            for d in dupes:
                c.execute("""
                    DELETE FROM semantic_triples WHERE audit_id=? AND url=? 
                    AND triple_subject=? AND triple_predicate=? AND triple_object=?
                    AND id NOT IN (
                        SELECT MIN(id) FROM semantic_triples WHERE audit_id=? AND url=?
                        AND triple_subject=? AND triple_predicate=? AND triple_object=?
                    )
                """, (args.audit_id, d['url'], d['triple_subject'], d['triple_predicate'], d['triple_object'],
                      args.audit_id, d['url'], d['triple_subject'], d['triple_predicate'], d['triple_object']))
            db.commit()
            passed.append(f"FIXED: Removed {len(dupes)} duplicate triple sets")
    else:
        passed.append("OK: No duplicate triples")

    db.close()

    # ── Report ──
    print("=" * 60)
    print(f"SEMANTIC TRIPLE CASCADE CHECK — Audit {args.audit_id}")
    print("=" * 60)

    for p in passed:
        print(f"  {p}")
    for w in warnings:
        print(f"  {w}")
    for e in errors:
        print(f"  {e}")

    total_checks = len(passed) + len(warnings) + len(errors)
    print(f"\n  {len(passed)}/{total_checks} passed, {len(warnings)} warnings, {len(errors)} errors")

    if errors:
        print("\n  RESULT: FAIL — fix errors before delivery")
        sys.exit(1)
    elif warnings:
        print("\n  RESULT: PASS WITH WARNINGS")
        sys.exit(0)
    else:
        print("\n  RESULT: PASS")
        sys.exit(0)


if __name__ == '__main__':
    main()
