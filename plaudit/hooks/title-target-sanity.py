#!/usr/bin/env python3
"""Block title rewrites that repeat the brand or omit non-brand target terms."""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")


STOP = {"in", "the", "for", "and", "of", "a", "an", "to", "on", "at", "with", "services", "service"}


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\s]", " ", (text or "").lower())).strip()


def tokens(text: str) -> set[str]:
    return {t for t in norm(text).split() if len(t) >= 3 and t not in STOP}


def brand_terms(brand: str, domain: str) -> set[str]:
    out = tokens(brand)
    host = domain.lower().replace("www.", "").split("/")[0]
    out.update(t for t in re.split(r"[^a-z0-9]+", host) if len(t) >= 3)
    joined = re.sub(r"[^a-z0-9]+", "", host.split(".")[0])
    if joined:
        out.add(joined)
    return out


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Validate title rewrite target terms")
    p.add_argument("--audit-id", type=int, required=True)
    p.add_argument("--domain", required=True)
    p.add_argument("--brand", default="")
    p.add_argument("--db", default="data/rankings.db")
    return p.parse_args()


def main() -> int:
    args = parse_args()
    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    brand = args.brand or " ".join(part.capitalize() for part in args.domain.split(".")[0].split("-"))
    bterms = brand_terms(brand, args.domain)

    cur.execute("""
        SELECT id, page_url, action_type, title, suggested_text, replace_text, keyword_target, source_signals_json
        FROM implementation_actions
        WHERE audit_id=?
          AND COALESCE(status,'planned') IN ('planned','approved','pending','verified_live')
          AND LOWER(COALESCE(action_type,'') || ' ' || COALESCE(title,'')) LIKE '%title%'
    """, (args.audit_id,))
    failures: list[str] = []
    for row in cur.fetchall():
        suggested = row["suggested_text"] or row["replace_text"] or ""
        if not suggested:
            continue
        title_parts = [part.strip() for part in re.split(r"\s+\|\s+|\s+-\s+", suggested) if part.strip()]
        normalized_parts = [norm(part).replace(" ", "") for part in title_parts]
        if len(normalized_parts) != len(set(normalized_parts)):
            failures.append(f"#{row['id']} repeats the same title part: {suggested}")
        title_toks = tokens(suggested)
        non_brand_title = title_toks - bterms
        target = row["keyword_target"] or ""
        if not target and row["source_signals_json"]:
            try:
                signals = json.loads(row["source_signals_json"])
                target = signals.get("primary_keyword_target") or ""
            except Exception:
                target = ""
        target_non_brand = tokens(target) - bterms
        if target_non_brand and not (non_brand_title & target_non_brand):
            failures.append(f"#{row['id']} title lacks non-brand target terms from `{target}`: {suggested}")
        if not non_brand_title:
            failures.append(f"#{row['id']} title has no non-brand keyword terms: {suggested}")
    conn.close()

    print(f"[TITLE-TARGET-SANITY] Audit {args.audit_id}")
    if failures:
        for failure in failures:
            print(f"  FAIL: {failure}")
        return 1
    print("  PASS: title rewrites include non-brand target terms and do not repeat brand-only parts.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

