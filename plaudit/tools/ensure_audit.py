#!/usr/bin/env python3
"""Ensure an audit record exists in rankings.db for a given audit ID.

Usage:
    python tools/ensure_audit.py --audit-id 39 --campaign-id 123456 --domain example.com
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
from datetime import datetime, UTC


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Ensure audit record exists")
    p.add_argument("--audit-id", type=int, required=True)
    p.add_argument("--campaign-id", type=int, required=True)
    p.add_argument("--domain", required=True)
    p.add_argument("--audit-type", default="full")
    p.add_argument("--notes", default="Created by Lobster v2 workflow bootstrap")
    p.add_argument("--db", default=os.path.join(os.path.dirname(__file__), "..", "data", "rankings.db"))
    return p.parse_args()


def main() -> int:
    args = parse_args()
    db_path = os.path.abspath(args.db)
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    now = datetime.now(UTC).isoformat()
    audit_date = now[:10]

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    row = cur.execute(
        "SELECT id, campaign_id, audit_date, audit_type, notes, created_at FROM audits WHERE id = ?",
        (args.audit_id,),
    ).fetchone()

    if row:
        if int(row["campaign_id"]) != int(args.campaign_id):
            print(json.dumps({
                "status": "error",
                "message": f"Audit {args.audit_id} exists with campaign_id {row['campaign_id']}, expected {args.campaign_id}",
            }))
            conn.close()
            return 1

        cur.execute(
            "UPDATE audits SET last_touched_at = ? WHERE id = ?",
            (now, args.audit_id),
        )
        conn.commit()
        print(json.dumps({
            "status": "exists",
            "audit_id": args.audit_id,
            "campaign_id": args.campaign_id,
            "domain": args.domain,
        }))
        conn.close()
        return 0

    cur.execute(
        """
        INSERT INTO audits (
            id, campaign_id, audit_date, audit_type, notes, created_at,
            implementation_status, next_action, last_touched_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            args.audit_id,
            args.campaign_id,
            audit_date,
            args.audit_type,
            f"{args.notes} | domain={args.domain}",
            now,
            "pending",
            "Phase 0 access check",
            now,
        ),
    )
    conn.commit()
    conn.close()

    print(json.dumps({
        "status": "created",
        "audit_id": args.audit_id,
        "campaign_id": args.campaign_id,
        "domain": args.domain,
        "audit_date": audit_date,
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
