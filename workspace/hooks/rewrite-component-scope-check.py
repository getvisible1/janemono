#!/usr/bin/env python3
"""Block rewrite actions whose requested action type conflicts with source component context.

Example caught: a homepage service card being rendered as an opening paragraph rewrite.
"""
from __future__ import annotations

import argparse
import os
import sqlite3
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "tools"))
from rewrite_scope_decider import decide_for_action, should_allow_opening_rewrite  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")

OPENING_ACTION_TYPES = {"opening_paragraph_rewrite", "replace_opening_paragraph"}


def main() -> int:
    ap = argparse.ArgumentParser(description="Validate component-aware rewrite scope")
    ap.add_argument("--audit-id", required=True, type=int)
    ap.add_argument("--db", default="data/rankings.db")
    ap.add_argument("--limit", type=int, default=0, help="Optional max rows for targeted debugging")
    args = ap.parse_args()

    con = sqlite3.connect(args.db)
    con.row_factory = sqlite3.Row
    sql = """
        SELECT *
        FROM implementation_actions
        WHERE audit_id = ?
          AND COALESCE(status, 'planned') IN ('planned', 'approved', 'pending')
          AND (
            action_family = 'opening_paragraph_rewrite'
            OR action_type IN ('opening_paragraph_rewrite', 'replace_opening_paragraph')
            OR placement LIKE '%opening%'
          )
        ORDER BY id
    """
    rows = con.execute(sql, (args.audit_id,)).fetchall()
    if args.limit:
        rows = rows[: args.limit]

    failures = []
    warnings = []
    for row in rows:
        action = dict(row)
        decision = decide_for_action(con, args.audit_id, action)
        action_type = action.get("action_type") or action.get("action_family") or ""
        placement = action.get("placement") or ""
        is_opening_intent = (
            action.get("action_family") == "opening_paragraph_rewrite"
            or action_type in OPENING_ACTION_TYPES
            or "opening" in placement.lower()
        )
        hard_component_mismatch = (
            decision.component_type in {"service_card", "cta_or_form", "heading"}
            or decision.confidence >= 0.7
        )
        if is_opening_intent and not should_allow_opening_rewrite(decision) and hard_component_mismatch:
            failures.append((action, decision))
        elif is_opening_intent and not should_allow_opening_rewrite(decision):
            warnings.append((action, decision))
        elif decision.confidence < 0.5:
            warnings.append((action, decision))

    if failures:
        print(f"FAIL: {len(failures)} rewrite action(s) have opening-paragraph intent but source context is not opening_body.")
        for action, decision in failures[:20]:
            print("")
            print(f"DB ID: {action.get('id')}")
            print(f"URL: {action.get('page_url') or action.get('url')}")
            print(f"Action: family={action.get('action_family')} type={action.get('action_type')} placement={action.get('placement')}")
            print(f"Component: {decision.component_type} topic={decision.component_topic} scope={decision.rewrite_scope} confidence={decision.confidence}")
            print("Reasons:")
            for reason in decision.reasons:
                print(f"- {reason}")
            current = (action.get("current_text") or action.get("find_text") or "").strip().replace("\n", " ")
            if current:
                print(f"Current text: {current[:220]}")
        if len(failures) > 20:
            print(f"... {len(failures) - 20} more failure(s) not shown")
        return 1

    print(f"PASS: {len(rows)} opening-intent rewrite action(s) have compatible component scope.")
    if warnings:
        print(f"WARN: {len(warnings)} action(s) had low component-classification confidence; review if output looks suspicious.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
