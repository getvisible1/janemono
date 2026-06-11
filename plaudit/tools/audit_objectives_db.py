#!/usr/bin/env python3
"""Create and update DB storage for Lobster audit objectives."""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
from datetime import UTC, datetime
from typing import Any


DEFAULT_DB = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "data", "rankings.db"))
TOOL_NAME = "audit_objectives_db"
VERSION = "2026-05-28.1"


TABLE_COLUMNS: dict[str, list[str]] = {
    "audit_objectives": [
        "id", "audit_id", "campaign_id", "domain", "objective_type", "objective_label",
        "priority", "target_locations_json", "target_pages_json", "target_queries_json",
        "success_metric", "details", "source", "created_at", "updated_at",
    ],
    "objective_checks": [
        "id", "audit_id", "campaign_id", "domain", "objective_id", "objective_type",
        "check_key", "status", "score", "summary", "evidence_json", "created_at", "updated_at",
    ],
    "objective_recommendations": [
        "id", "audit_id", "campaign_id", "domain", "objective_id", "objective_type",
        "severity", "title", "recommendation", "target_url", "evidence_json",
        "routing", "created_at", "updated_at",
    ],
}


DDL = [
    """
    CREATE TABLE IF NOT EXISTS audit_objectives (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        audit_id INTEGER NOT NULL,
        campaign_id INTEGER NOT NULL,
        domain TEXT NOT NULL,
        objective_type TEXT NOT NULL,
        objective_label TEXT NOT NULL,
        priority INTEGER NOT NULL DEFAULT 10,
        target_locations_json TEXT DEFAULT '[]',
        target_pages_json TEXT DEFAULT '[]',
        target_queries_json TEXT DEFAULT '[]',
        success_metric TEXT,
        details TEXT,
        source TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(audit_id, campaign_id, objective_type, objective_label)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS objective_checks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        audit_id INTEGER NOT NULL,
        campaign_id INTEGER NOT NULL,
        domain TEXT NOT NULL,
        objective_id INTEGER,
        objective_type TEXT NOT NULL,
        check_key TEXT NOT NULL,
        status TEXT NOT NULL,
        score REAL,
        summary TEXT,
        evidence_json TEXT DEFAULT '{}',
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(audit_id, campaign_id, objective_type, check_key)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS objective_recommendations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        audit_id INTEGER NOT NULL,
        campaign_id INTEGER NOT NULL,
        domain TEXT NOT NULL,
        objective_id INTEGER,
        objective_type TEXT NOT NULL,
        severity TEXT NOT NULL,
        title TEXT NOT NULL,
        recommendation TEXT NOT NULL,
        target_url TEXT,
        evidence_json TEXT DEFAULT '{}',
        routing TEXT DEFAULT 'implementation_doc',
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT DEFAULT CURRENT_TIMESTAMP
    )
    """,
]


INDEXES = [
    "CREATE INDEX IF NOT EXISTS idx_audit_objectives_audit_campaign ON audit_objectives(audit_id, campaign_id)",
    "CREATE INDEX IF NOT EXISTS idx_audit_objectives_type ON audit_objectives(objective_type)",
    "CREATE INDEX IF NOT EXISTS idx_objective_checks_audit_campaign ON objective_checks(audit_id, campaign_id)",
    "CREATE INDEX IF NOT EXISTS idx_objective_checks_type_status ON objective_checks(objective_type, status)",
    "CREATE INDEX IF NOT EXISTS idx_objective_recs_audit_campaign ON objective_recommendations(audit_id, campaign_id)",
    "CREATE INDEX IF NOT EXISTS idx_objective_recs_type ON objective_recommendations(objective_type)",
]


OBJECTIVE_ALIASES = {
    "local": "local_store_traffic",
    "local seo": "local_store_traffic",
    "store traffic": "local_store_traffic",
    "location traffic": "local_store_traffic",
    "local_store": "local_store_traffic",
    "local_store_traffic": "local_store_traffic",
    "ecommerce": "ecommerce_sales",
    "ecommerce sales": "ecommerce_sales",
    "online sales": "ecommerce_sales",
    "online coffee sales": "ecommerce_sales",
    "shopify": "ecommerce_sales",
    "lead gen": "lead_generation",
    "lead generation": "lead_generation",
    "appointments": "appointment_booking",
    "appointment booking": "appointment_booking",
    "brand": "brand_visibility",
    "brand visibility": "brand_visibility",
    "content": "content_growth",
    "content growth": "content_growth",
}


DEFAULT_LABELS = {
    "local_store_traffic": "Drive traffic to physical locations",
    "ecommerce_sales": "Sell products online",
    "lead_generation": "Generate qualified leads",
    "appointment_booking": "Book appointments or consultations",
    "brand_visibility": "Improve brand visibility",
    "content_growth": "Grow non-brand organic traffic",
}


def utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def connect(db_path: str = DEFAULT_DB) -> sqlite3.Connection:
    return sqlite3.connect(os.path.abspath(db_path))


def json_text(value: Any) -> str:
    if value is None:
        return "[]"
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return "[]"
        try:
            json.loads(stripped)
            return stripped
        except json.JSONDecodeError:
            return json.dumps([part.strip() for part in stripped.split(",") if part.strip()])
    return json.dumps(value, sort_keys=True)


def ensure_schema(db_path: str = DEFAULT_DB) -> dict[str, Any]:
    conn = connect(db_path)
    try:
        cur = conn.cursor()
        for ddl in DDL:
            cur.execute(ddl)
        for idx in INDEXES:
            cur.execute(idx)
        try:
            cur.execute(
                """
                INSERT INTO tool_versions (tool_name, version, last_updated, changelog, file_path)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(tool_name) DO UPDATE SET
                    version = excluded.version,
                    last_updated = excluded.last_updated,
                    changelog = excluded.changelog,
                    file_path = excluded.file_path
                """,
                (
                    TOOL_NAME,
                    VERSION,
                    utc_now(),
                    "Adds DB-backed audit objectives and objective-fit checks.",
                    "tools/audit_objectives_db.py",
                ),
            )
        except sqlite3.OperationalError:
            pass
        conn.commit()
        return {"status": "ok", "db": os.path.abspath(db_path), "tables": sorted(TABLE_COLUMNS)}
    finally:
        conn.close()


def verify_schema(db_path: str = DEFAULT_DB) -> dict[str, Any]:
    conn = connect(db_path)
    missing: dict[str, list[str]] = {}
    present: dict[str, list[str]] = {}
    try:
        cur = conn.cursor()
        for table, expected in TABLE_COLUMNS.items():
            rows = cur.execute(f"PRAGMA table_info({table})").fetchall()
            actual = [row[1] for row in rows]
            present[table] = actual
            missing_cols = [col for col in expected if col not in actual]
            if missing_cols:
                missing[table] = missing_cols
    finally:
        conn.close()
    return {
        "status": "ok" if not missing else "failed",
        "db": os.path.abspath(db_path),
        "missing": missing,
        "present": present,
        "tables": sorted(TABLE_COLUMNS),
    }


def normalize_objective_type(value: str) -> str:
    key = (value or "").strip().lower().replace("-", "_")
    key = key.replace("_", " ")
    return OBJECTIVE_ALIASES.get(key, key.replace(" ", "_") or "custom")


def parse_objectives(raw: str) -> list[dict[str, Any]]:
    """Parse a compact objective string.

    Supported examples:
    - "local_store_traffic;ecommerce_sales"
    - "local_store_traffic|Hermosa Beach,Manhattan Beach|coffee shop hermosa beach"
    """
    objectives: list[dict[str, Any]] = []
    for idx, chunk in enumerate([part.strip() for part in (raw or "").split(";") if part.strip()], start=1):
        parts = [part.strip() for part in chunk.split("|")]
        objective_type = normalize_objective_type(parts[0])
        label = DEFAULT_LABELS.get(objective_type, parts[0].strip())
        target_locations = [p.strip() for p in parts[1].split(",") if p.strip()] if len(parts) > 1 else []
        target_queries = [p.strip() for p in parts[2].split(",") if p.strip()] if len(parts) > 2 else []
        objectives.append({
            "objective_type": objective_type,
            "objective_label": label,
            "priority": idx,
            "target_locations": target_locations,
            "target_pages": [],
            "target_queries": target_queries,
            "success_metric": "",
            "details": chunk,
        })
    return objectives


def upsert_objectives(
    *,
    db_path: str,
    audit_id: int,
    campaign_id: int,
    domain: str,
    objectives: list[dict[str, Any]],
    source: str,
) -> dict[str, Any]:
    ensure_schema(db_path)
    now = utc_now()
    conn = connect(db_path)
    try:
        cur = conn.cursor()
        for obj in objectives:
            cur.execute(
                """
                INSERT INTO audit_objectives (
                    audit_id, campaign_id, domain, objective_type, objective_label, priority,
                    target_locations_json, target_pages_json, target_queries_json,
                    success_metric, details, source, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(audit_id, campaign_id, objective_type, objective_label) DO UPDATE SET
                    priority = excluded.priority,
                    target_locations_json = excluded.target_locations_json,
                    target_pages_json = excluded.target_pages_json,
                    target_queries_json = excluded.target_queries_json,
                    success_metric = excluded.success_metric,
                    details = excluded.details,
                    source = excluded.source,
                    updated_at = excluded.updated_at
                """,
                (
                    audit_id,
                    campaign_id,
                    domain,
                    obj["objective_type"],
                    obj["objective_label"],
                    int(obj.get("priority") or 10),
                    json_text(obj.get("target_locations", [])),
                    json_text(obj.get("target_pages", [])),
                    json_text(obj.get("target_queries", [])),
                    obj.get("success_metric", ""),
                    obj.get("details", ""),
                    source,
                    now,
                ),
            )
        conn.commit()
    finally:
        conn.close()
    return {
        "status": "ok",
        "audit_id": audit_id,
        "campaign_id": campaign_id,
        "domain": domain,
        "objective_count": len(objectives),
        "objectives": [obj["objective_type"] for obj in objectives],
    }


def summary(db_path: str, audit_id: int, campaign_id: int) -> dict[str, Any]:
    ensure_schema(db_path)
    conn = connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        cur = conn.cursor()
        objectives = [
            dict(r) for r in cur.execute(
                "SELECT * FROM audit_objectives WHERE audit_id = ? AND campaign_id = ? ORDER BY priority, id",
                (audit_id, campaign_id),
            ).fetchall()
        ]
        check_count = cur.execute(
            "SELECT COUNT(*) FROM objective_checks WHERE audit_id = ? AND campaign_id = ?",
            (audit_id, campaign_id),
        ).fetchone()[0]
        rec_count = cur.execute(
            "SELECT COUNT(*) FROM objective_recommendations WHERE audit_id = ? AND campaign_id = ?",
            (audit_id, campaign_id),
        ).fetchone()[0]
    finally:
        conn.close()
    return {
        "status": "ok",
        "audit_id": audit_id,
        "campaign_id": campaign_id,
        "objective_count": len(objectives),
        "check_count": check_count,
        "recommendation_count": rec_count,
        "objectives": objectives,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit objectives DB helper")
    parser.add_argument("--db", default=DEFAULT_DB)
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("ensure-schema")
    sub.add_parser("verify-schema")

    upsert = sub.add_parser("upsert-objectives")
    upsert.add_argument("--audit-id", type=int, required=True)
    upsert.add_argument("--campaign-id", type=int, required=True)
    upsert.add_argument("--domain", required=True)
    upsert.add_argument("--objectives", required=True)
    upsert.add_argument("--source", default="phase0_intake")

    summ = sub.add_parser("summary")
    summ.add_argument("--audit-id", type=int, required=True)
    summ.add_argument("--campaign-id", type=int, required=True)

    args = parser.parse_args()
    command = args.command or "ensure-schema"
    if command == "ensure-schema":
        result = ensure_schema(args.db)
    elif command == "verify-schema":
        result = verify_schema(args.db)
    elif command == "upsert-objectives":
        parsed = parse_objectives(args.objectives)
        result = upsert_objectives(
            db_path=args.db,
            audit_id=args.audit_id,
            campaign_id=args.campaign_id,
            domain=args.domain,
            objectives=parsed,
            source=args.source,
        )
    elif command == "summary":
        result = summary(args.db, args.audit_id, args.campaign_id)
    else:
        parser.error(f"Unknown command: {command}")
        return 2

    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("status") == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
