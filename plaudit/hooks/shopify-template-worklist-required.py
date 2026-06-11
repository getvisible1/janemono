#!/usr/bin/env python3
"""
Require SHOP-1 to include a concrete Shopify template/component worklist.

When a Shopify implementation section renders, the developer must be able to
see which theme/template surfaces to inspect before reading the generic fix
plan. This blocks docs that only say "template-level" without naming the likely
Liquid/theme areas.
"""

from __future__ import annotations

import argparse
import re
import sqlite3
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

REQUIRED_PHRASES = [
    "Template/component worklist (do this first)",
    "Likely Shopify edit surface",
    "Specific fixes",
    "Current heading/tag pattern",
    "Replace with",
    "Evidence counts behind the worklist",
    "Theme head / SEO snippet",
    "Product page template",
    "Collection page template",
    "Collection filters / facets",
    "Header / navigation / mega menu",
    "Product-card / promo-badge snippets",
    "Cart drawer / modal",
    "App embeds / third-party widgets",
    "Template Sampling / Crawlability",
]

BANNED_PHRASES = [
    "Problem in normal language",
    "AI-answer systems",
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Require SHOP-1 Shopify sections to include a template/component worklist"
    )
    parser.add_argument("--file", required=True)
    parser.add_argument("--audit-id", required=True)
    parser.add_argument("--db", default="data/rankings.db")
    return parser.parse_args()


def table_exists(cur: sqlite3.Cursor, table: str) -> bool:
    cur.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,))
    return cur.fetchone() is not None


def is_shopify_audit(cur: sqlite3.Cursor, audit_id: int) -> bool:
    if table_exists(cur, "shopify_audit_scope"):
        cur.execute("SELECT is_shopify FROM shopify_audit_scope WHERE audit_id=? ORDER BY id DESC LIMIT 1", (audit_id,))
        row = cur.fetchone()
        if row:
            return int(row[0] or 0) == 1
    if table_exists(cur, "crawl_pages"):
        cur.execute("SELECT url FROM crawl_pages WHERE audit_id=?", (audit_id,))
        urls = [str(r[0] or "").lower() for r in cur.fetchall()]
        return sum("/products/" in u for u in urls) >= 2 and sum("/collections/" in u for u in urls) >= 1
    return False


def shop_section(doc_text: str) -> str:
    match = re.search(
        r"^## SHOP-1: Shopify Ecommerce Audit Add-On\s*(.*?)(?=^---\s*$|^# PART B:|\Z)",
        doc_text,
        flags=re.M | re.S,
    )
    return match.group(1) if match else ""


def main() -> int:
    args = parse_args()
    path = Path(args.file)
    if not path.exists():
        print(f"ERROR: file not found: {args.file}")
        return 1

    doc_text = path.read_text(encoding="utf-8", errors="ignore")
    section = shop_section(doc_text)
    conn = sqlite3.connect(args.db)
    cur = conn.cursor()
    shopify_scope = is_shopify_audit(cur, int(args.audit_id))
    conn.close()
    if section and not shopify_scope:
        print(f"[SHOPIFY-TEMPLATE-WORKLIST] Audit {args.audit_id}")
        print("  FAIL: SHOP-1 rendered even though Shopify scope did not pass for this audit_id.")
        return 1
    if not section:
        print(f"[SHOPIFY-TEMPLATE-WORKLIST] Audit {args.audit_id}")
        print("  SHOP-1 section not present; skipping non-Shopify document.")
        return 0

    failures = [phrase for phrase in REQUIRED_PHRASES if phrase not in section]
    banned_hits = [phrase for phrase in BANNED_PHRASES if phrase in section]
    print(f"[SHOPIFY-TEMPLATE-WORKLIST] Audit {args.audit_id}")
    print(f"  Required markers checked: {len(REQUIRED_PHRASES)}")
    print(f"  Failures: {len(failures) + len(banned_hits)}")

    if failures or banned_hits:
        print("\nFAILURES:")
        for phrase in failures:
            print(f"  FAIL: SHOP-1 missing required worklist marker: {phrase}")
        for phrase in banned_hits:
            print(f"  FAIL: SHOP-1 contains internal/template wording that should not render: {phrase}")
        return 1

    print("\nPASS: SHOP-1 includes a concrete Shopify template/component worklist")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
