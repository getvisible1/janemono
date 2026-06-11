#!/usr/bin/env python
"""
Quick audit handoff tracker for data/rankings.db

Examples:
  python tools/audit_status.py --campaign 1224813
  python tools/audit_status.py --audit-id 18
  python tools/audit_status.py --audit-id 18 --set-status waiting_on_dev --set-waiting-on "[REDACTED_NAME] (dev)" --set-next-action "Verify ITEM 4 + ITEM 5 live" --set-clickup 86b7pbgqv
"""

from __future__ import annotations
import argparse
import sqlite3
from datetime import datetime, UTC
from pathlib import Path

DB_PATH = Path(__file__).resolve().parents[1] / "data" / "rankings.db"


def now_utc() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def print_rows(rows):
    if not rows:
        print("No matching audits found.")
        return

    for r in rows:
        print("-" * 80)
        print(f"id={r['id']} | campaign={r['campaign_id']} | type={r['audit_type']} | date={r['audit_date']}")
        print(f"status={r['implementation_status'] or ''} | waiting_on={r['waiting_on'] or ''}")
        print(f"clickup={r['primary_clickup_task_id'] or ''} | {r['primary_clickup_task_url'] or ''}")
        print(f"doc={r['doc_url'] or ''}")
        print(f"impl_doc={r['impl_doc_url'] or ''}")
        print(f"next_action={r['next_action'] or ''}")
        print(f"blocker={r['blocking_reason'] or ''}")
        print(f"last_touched_at={r['last_touched_at'] or ''}")


def main():
    p = argparse.ArgumentParser(description="Audit handoff tracker")
    p.add_argument("--audit-id", type=int)
    p.add_argument("--campaign", type=int)

    p.add_argument("--set-status")
    p.add_argument("--set-waiting-on")
    p.add_argument("--set-blocker")
    p.add_argument("--set-next-action")
    p.add_argument("--set-clickup")
    p.add_argument("--set-clickup-url")

    args = p.parse_args()

    if not args.audit_id and not args.campaign:
        p.error("Provide --audit-id or --campaign")

    conn = connect()
    cur = conn.cursor()

    updates = {}
    if args.set_status is not None:
        updates["implementation_status"] = args.set_status
    if args.set_waiting_on is not None:
        updates["waiting_on"] = args.set_waiting_on
    if args.set_blocker is not None:
        updates["blocking_reason"] = args.set_blocker
    if args.set_next_action is not None:
        updates["next_action"] = args.set_next_action
    if args.set_clickup is not None:
        updates["primary_clickup_task_id"] = args.set_clickup
        if not args.set_clickup_url:
            updates["primary_clickup_task_url"] = f"[URL_REDACTED]"
    if args.set_clickup_url is not None:
        updates["primary_clickup_task_url"] = args.set_clickup_url

    if updates:
        updates["last_touched_at"] = now_utc()
        set_clause = ", ".join([f"{k}=?" for k in updates.keys()])
        values = list(updates.values())

        if args.audit_id:
            cur.execute(f"UPDATE audits SET {set_clause} WHERE id=?", values + [args.audit_id])
        else:
            cur.execute(
                f"UPDATE audits SET {set_clause} WHERE id=(SELECT id FROM audits WHERE campaign_id=? ORDER BY id DESC LIMIT 1)",
                values + [args.campaign],
            )

        conn.commit()
        print("Updated audit tracker fields.")

    if args.audit_id:
        cur.execute(
            """
            SELECT id,campaign_id,audit_date,audit_type,doc_url,impl_doc_url,
                   primary_clickup_task_id,primary_clickup_task_url,
                   implementation_status,waiting_on,blocking_reason,next_action,last_touched_at
            FROM audits
            WHERE id=?
            """,
            (args.audit_id,),
        )
        rows = cur.fetchall()
    else:
        cur.execute(
            """
            SELECT id,campaign_id,audit_date,audit_type,doc_url,impl_doc_url,
                   primary_clickup_task_id,primary_clickup_task_url,
                   implementation_status,waiting_on,blocking_reason,next_action,last_touched_at
            FROM audits
            WHERE campaign_id=?
            ORDER BY id DESC
            LIMIT 8
            """,
            (args.campaign,),
        )
        rows = cur.fetchall()

    print_rows(rows)


if __name__ == "__main__":
    main()
