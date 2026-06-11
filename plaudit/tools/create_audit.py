#!/usr/bin/env python3
"""Create a fresh audit row and report prior audits for the same client.

Usage:
    python tools/create_audit.py --domain glenngow.com --campaign-id 862476
    python tools/create_audit.py --domain glenngow.com --campaign-id 862476 --dry-run
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
from datetime import datetime, UTC
from urllib.parse import urlparse


DEFAULT_DB = os.path.join(os.path.dirname(__file__), "..", "data", "rankings.db")


def now_utc() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def normalize_domain(domain: str) -> str:
    raw = (domain or "").strip().lower()
    if not raw:
        raise ValueError("domain is required")
    if "://" not in raw:
        raw = f"https://{raw}"
    parsed = urlparse(raw)
    host = (parsed.netloc or parsed.path or "").lower().strip()
    if host.startswith("www."):
        host = host[4:]
    return host.strip("/")


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Create a fresh audit and report prior audits")
    p.add_argument("--domain", required=True, help="Client domain")
    p.add_argument("--campaign-id", type=int, required=True, help="Agency Analytics campaign ID")
    p.add_argument("--audit-type", default="full")
    p.add_argument("--notes", default="Created by create_audit.py")
    p.add_argument("--db", default=DEFAULT_DB)
    p.add_argument("--dry-run", action="store_true", help="Show prior audits and the next audit ID without inserting")
    return p.parse_args()


def get_prior_audits(cur: sqlite3.Cursor, campaign_id: int, domain: str) -> list[dict]:
    rows = cur.execute(
        """
        SELECT id, campaign_id, audit_date, audit_type, notes, created_at,
               implementation_status, next_action, last_touched_at
        FROM audits
        WHERE campaign_id = ?
           OR lower(coalesce(notes, '')) LIKE ?
        ORDER BY id DESC
        """,
        (campaign_id, f"%domain={domain}%"),
    ).fetchall()

    seen = set()
    prior = []
    for row in rows:
        audit_id = int(row["id"])
        if audit_id in seen:
            continue
        seen.add(audit_id)
        prior.append({
            "audit_id": audit_id,
            "campaign_id": row["campaign_id"],
            "audit_date": row["audit_date"],
            "audit_type": row["audit_type"],
            "implementation_status": row["implementation_status"],
            "next_action": row["next_action"],
            "last_touched_at": row["last_touched_at"],
            "created_at": row["created_at"],
            "notes": row["notes"],
        })
    return prior


def next_audit_id(cur: sqlite3.Cursor) -> int:
    """Pick the next sane sequential audit ID.

    Some legacy rows used giant one-off IDs, so do not blindly use MAX(id).
    Prefer the normal contiguous audit range unless the table only contains
    large IDs.
    """
    max_normal_row = cur.execute(
        "SELECT COALESCE(MAX(id), 0) FROM audits WHERE id < 1000000"
    ).fetchone()
    max_any_row = cur.execute(
        "SELECT COALESCE(MAX(id), 0) FROM audits"
    ).fetchone()

    max_normal = int(max_normal_row[0])
    max_any = int(max_any_row[0])

    if max_normal > 0:
        return max_normal + 1
    return max_any + 1


def create_audit(cur: sqlite3.Cursor, audit_id: int, campaign_id: int, domain: str, audit_type: str, notes: str, created_at: str) -> None:
    audit_date = created_at[:10]
    combined_notes = f"{notes} | domain={domain}"
    cur.execute(
        """
        INSERT INTO audits (
            id, campaign_id, audit_date, audit_type, notes, created_at,
            implementation_status, next_action, last_touched_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            audit_id,
            campaign_id,
            audit_date,
            audit_type,
            combined_notes,
            created_at,
            "pending",
            "Phase 0 access check",
            created_at,
        ),
    )


def main() -> int:
    args = parse_args()
    domain = normalize_domain(args.domain)
    db_path = os.path.abspath(args.db)
    os.makedirs(os.path.dirname(db_path), exist_ok=True)

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    prior = get_prior_audits(cur, args.campaign_id, domain)
    new_audit_id = next_audit_id(cur)
    created_at = now_utc()

    result = {
        "status": "dry_run" if args.dry_run else "created",
        "domain": domain,
        "campaign_id": args.campaign_id,
        "new_audit_id": new_audit_id,
        "prior_audit_count": len(prior),
        "prior_audits": prior,
    }

    if not args.dry_run:
        create_audit(cur, new_audit_id, args.campaign_id, domain, args.audit_type, args.notes, created_at)
        conn.commit()
        result["audit_date"] = created_at[:10]
        result["message"] = "Fresh audit created. Use this audit_id for all new writes."
    else:
        result["message"] = "Dry run only. No audit row inserted."

    conn.close()
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
