#!/usr/bin/env python3
"""
Schema Validator — Audit-Grade JSON-LD checks
Writes to schema_validation table.

Usage:
  python tools/schema_validator.py --audit-id 34 --crawl <crawl.json> [--db data/rankings.db]
"""
import argparse
import json
import sqlite3
from datetime import datetime


def parse_args():
    p = argparse.ArgumentParser(description="Validate JSON-LD schema blocks and write to DB")
    p.add_argument("--audit-id", type=int, required=True)
    p.add_argument("--crawl", required=True, help="Path to crawl JSON")
    p.add_argument("--db", default="data/rankings.db")
    return p.parse_args()


def flatten_schema_items(json_ld):
    """Flatten @graph items into a list of schema nodes."""
    items = []
    if isinstance(json_ld, dict):
        json_ld = [json_ld]
    if not isinstance(json_ld, list):
        return []
    for item in json_ld:
        if not isinstance(item, dict):
            continue
        if "@graph" in item and isinstance(item["@graph"], list):
            items.extend([n for n in item["@graph"] if isinstance(n, dict)])
        else:
            items.append(item)
    return items


def get_types(node):
    t = node.get("@type")
    if isinstance(t, list):
        return [str(x) for x in t]
    if t:
        return [str(t)]
    return []


def validate_node(node):
    """Return (errors, warnings) for a schema node."""
    errors = []
    warnings = []

    if "@type" not in node:
        errors.append("Missing @type")
    if "@context" not in node:
        warnings.append("Missing @context")

    # Generic checks for Organization / LocalBusiness
    types = get_types(node)
    tset = set([t.lower() for t in types])
    if "organization" in tset:
        if not node.get("name"):
            errors.append("Organization missing name")
        if not node.get("url"):
            warnings.append("Organization missing url")
    if "localbusiness" in tset or "homeandconstructionbusiness" in tset:
        if not node.get("name"):
            errors.append("LocalBusiness missing name")
        if not node.get("address"):
            errors.append("LocalBusiness missing address")

    # AggregateRating checks
    if "aggregateRating" in node:
        ar = node.get("aggregateRating") or {}
        if not isinstance(ar, dict):
            errors.append("aggregateRating not an object")
        else:
            if not ar.get("ratingValue"):
                errors.append("aggregateRating missing ratingValue")
            if not ar.get("reviewCount") and not ar.get("ratingCount"):
                errors.append("aggregateRating missing reviewCount/ratingCount")

    # Review checks
    if "review" in node:
        rev = node.get("review")
        if isinstance(rev, dict):
            rr = rev.get("reviewRating") or {}
            if not rr.get("ratingValue"):
                warnings.append("reviewRating missing ratingValue")

    # FAQPage checks
    if "faqpage" in tset:
        if not node.get("mainEntity"):
            warnings.append("FAQPage missing mainEntity")

    return errors, warnings


def main():
    args = parse_args()

    with open(args.crawl, "r", encoding="utf-8") as f:
        crawl = json.load(f)

    pages = crawl.get("pages", [])

    conn = sqlite3.connect(args.db)
    cur = conn.cursor()

    # Clear existing rows for this audit_id
    cur.execute("DELETE FROM schema_validation WHERE audit_id=?", (args.audit_id,))

    total = 0
    valid = 0
    invalid = 0
    none = 0

    for p in pages:
        url = p.get("url")
        json_ld = p.get("json_ld")
        schema_types = p.get("schema_types", [])

        if not json_ld:
            none += 1
            total += 1
            cur.execute(
                """
                INSERT INTO schema_validation (audit_id, url, schema_type, is_valid, errors, warnings, current_markup, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    args.audit_id,
                    url,
                    "none",
                    0,
                    "No JSON-LD found",
                    "",
                    "",
                    datetime.now().isoformat(timespec="seconds"),
                ),
            )
            continue

        # Flatten nodes and validate
        nodes = flatten_schema_items(json_ld)
        all_errors = []
        all_warnings = []
        for node in nodes:
            errs, warns = validate_node(node)
            all_errors.extend(errs)
            all_warnings.extend(warns)

        is_valid = 1 if len(all_errors) == 0 else 0
        if is_valid:
            valid += 1
        else:
            invalid += 1

        # Schema type string
        if schema_types:
            schema_type_str = ",".join(schema_types)
        else:
            # fall back to derived @type list
            types = []
            for node in nodes:
                types.extend(get_types(node))
            schema_type_str = ",".join(sorted(set(types))) if types else "unknown"

        cur.execute(
            """
            INSERT INTO schema_validation (audit_id, url, schema_type, is_valid, errors, warnings, current_markup, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                args.audit_id,
                url,
                schema_type_str,
                is_valid,
                "; ".join(all_errors),
                "; ".join(all_warnings),
                json.dumps(json_ld),
                datetime.now().isoformat(timespec="seconds"),
            ),
        )
        total += 1

    conn.commit()
    conn.close()

    print("[OK] Schema validation complete")
    print(f"  Total pages: {total}")
    print(f"  Valid: {valid}")
    print(f"  Invalid: {invalid}")
    print(f"  No schema: {none}")
    print(json.dumps({"tool": "schema_validator", "audit_id": args.audit_id, "rows_inserted": total, "status": "ok"}))


if __name__ == "__main__":
    main()
