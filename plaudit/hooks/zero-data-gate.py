#!/usr/bin/env python3
"""Named gate that blocks placeholder zero-data rows from powering audit claims."""

from __future__ import annotations

import argparse
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")


def scalar(cur: sqlite3.Cursor, query: str, params: tuple = ()) -> int:
    cur.execute(query, params)
    row = cur.fetchone()
    return int(row[0] or 0) if row else 0


def table_exists(cur: sqlite3.Cursor, table: str) -> bool:
    cur.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,))
    return cur.fetchone() is not None


def main() -> int:
    parser = argparse.ArgumentParser(description="Block zero-data competitor/profile rows")
    parser.add_argument("--audit-id", type=int, required=True)
    parser.add_argument("--db", default="data/rankings.db")
    args = parser.parse_args()

    conn = sqlite3.connect(args.db)
    cur = conn.cursor()
    failures: list[str] = []

    if table_exists(cur, "competitor_overview"):
        zero_client = scalar(cur, """
            SELECT COUNT(*) FROM competitor_overview
            WHERE audit_id=? AND is_client=1
              AND COALESCE(authority_score,0)=0
              AND COALESCE(organic_keywords,0)=0
              AND COALESCE(organic_traffic,0)=0
              AND COALESCE(backlinks,0)=0
              AND COALESCE(referring_domains,0)=0
        """, (args.audit_id,))
        if zero_client:
            failures.append("SEMrush client competitor_overview row has all-zero metrics.")
        generic_noise = scalar(cur, """
            SELECT COUNT(*) FROM competitor_overview
            WHERE audit_id=? AND LOWER(COALESCE(domain,'')) IN ('ebay.com','amazon.com','walmart.com')
        """, (args.audit_id,))
        if generic_noise:
            failures.append("SEMrush competitor_overview contains generic marketplace noise such as ebay.com.")

    if table_exists(cur, "spyfu_competitor_overview"):
        zero_spyfu = scalar(cur, """
            SELECT COUNT(*) FROM spyfu_competitor_overview
            WHERE audit_id=? AND COALESCE(is_client,0)=0
              AND COALESCE(organic_keywords,0)=0
              AND COALESCE(estimated_monthly_seo_clicks,0)=0
              AND COALESCE(paid_keywords,0)=0
        """, (args.audit_id,))
        if zero_spyfu:
            failures.append("SpyFu competitor row has all-zero metrics.")

    conn.close()
    print(f"[ZERO-DATA-GATE] Audit {args.audit_id}")
    if failures:
        for failure in failures:
            print(f"  FAIL: {failure}")
        return 1
    print("  PASS: no all-zero competitor/profile rows are eligible for interpretation.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

