#!/usr/bin/env python3
"""Require Shopify template/component worklist rows at the source layer."""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")

DB_PATH = "data/rankings.db"
REQUIRED_COMPONENTS = {
    "Theme head / SEO snippet",
    "Product page template",
    "Collection page template",
    "Collection filters / facets",
    "Header / navigation / mega menu",
    "Product-card / promo-badge snippets",
    "Cart drawer / modal",
    "App embeds / third-party widgets",
}


def table_exists(cur: sqlite3.Cursor, table: str) -> bool:
    cur.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,))
    return cur.fetchone() is not None


def is_shopify_audit(cur: sqlite3.Cursor, audit_id: int) -> bool:
    if table_exists(cur, "shopify_audit_scope"):
        cur.execute(
            "SELECT is_shopify FROM shopify_audit_scope WHERE audit_id=? ORDER BY id DESC LIMIT 1",
            (audit_id,),
        )
        row = cur.fetchone()
        if row:
            return int(row[0] or 0) == 1

    if table_exists(cur, "crawl_pages"):
        cur.execute("SELECT url FROM crawl_pages WHERE audit_id=?", (audit_id,))
        urls = [str(r[0] or "").lower() for r in cur.fetchall()]
        if sum("/products/" in u for u in urls) >= 2 and sum("/collections/" in u for u in urls) >= 1:
            return True

    return False


def validate_rows(rows: list[sqlite3.Row]) -> list[str]:
    failures: list[str] = []
    seen: set[str] = set()
    for row in rows:
        row_id = row["id"]
        if row["action_family"] != "shopify_template_worklist":
            failures.append(f"row {row_id}: wrong action_family")
        if row["action_type"] != "shopify_template_component_worklist":
            failures.append(f"row {row_id}: wrong action_type")
        if not row["placement"]:
            failures.append(f"row {row_id}: missing likely Shopify edit surface in placement")
        if not row["suggested_text"]:
            failures.append(f"row {row_id}: missing work_to_fix in suggested_text")

        try:
            signals = json.loads(row["source_signals_json"] or "{}")
        except Exception:
            failures.append(f"row {row_id}: source_signals_json is not valid JSON")
            continue

        component = str(signals.get("component_name") or "")
        if component:
            seen.add(component)
        if signals.get("contract") != "shopify_template_component_worklist_v1":
            failures.append(f"row {row_id}: missing contract marker")
        if signals.get("edit_surface") != "shopify_template_component":
            failures.append(f"row {row_id}: edit_surface must be shopify_template_component")
        for key in ("likely_shopify_edit_surface", "work_to_fix", "evidence_buckets", "evidence_counts"):
            if not signals.get(key):
                failures.append(f"row {row_id}: missing {key} in source_signals_json")
        specific_fixes = signals.get("specific_fixes") or []
        if not specific_fixes:
            failures.append(f"row {row_id}: missing specific_fixes in source_signals_json")
        for idx, fix in enumerate(specific_fixes, 1):
            for key in ("label", "current_heading_pattern", "replace_with", "why", "affected_area", "source"):
                if not fix.get(key):
                    failures.append(f"row {row_id}: specific_fixes[{idx}] missing {key}")

    missing = sorted(REQUIRED_COMPONENTS - seen)
    for component in missing:
        failures.append(f"missing component action: {component}")
    return failures


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Block Shopify Lobster runs without source-layer template worklist actions")
    parser.add_argument("--audit-id", type=int, required=True)
    parser.add_argument("--db", default=DB_PATH)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    print(f"[SHOPIFY-TEMPLATE-WORKLIST-CONTRACT] Audit {args.audit_id}")
    if not is_shopify_audit(cur, args.audit_id):
        print("  Non-Shopify audit; source worklist contract skipped.")
        conn.close()
        return 0

    if not table_exists(cur, "implementation_actions"):
        print("FAIL: implementation_actions table missing")
        conn.close()
        return 1

    cur.execute(
        """
        SELECT * FROM implementation_actions
        WHERE audit_id=?
          AND status IN ('planned', 'approved', 'pending', 'verified_live')
          AND action_family='shopify_template_worklist'
        ORDER BY id
        """,
        (args.audit_id,),
    )
    rows = cur.fetchall()
    failures = validate_rows(rows)
    print(f"  Template worklist action rows: {len(rows)}")
    print(f"  Required components: {len(REQUIRED_COMPONENTS)}")
    print(f"  Failures: {len(failures)}")
    conn.close()

    if failures:
        print("\nFAILURES:")
        for failure in failures:
            print(f"  FAIL: {failure}")
        print("\nFIX: Run tools/materialize_shopify_template_worklist.py before document generation.")
        return 1

    print("\nPASS: Shopify template/component worklist exists at the Lobster source layer")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
