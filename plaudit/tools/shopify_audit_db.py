#!/usr/bin/env python3
"""Create and verify DB storage for the conditional Shopify audit layer."""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
from datetime import UTC, datetime
from typing import Any


DEFAULT_DB = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "data", "rankings.db"))
TOOL_NAME = "shopify_audit_db"
VERSION = "2026-05-27.1"


TABLE_COLUMNS: dict[str, list[str]] = {
    "shopify_module_runs": [
        "id", "audit_id", "campaign_id", "domain", "module_name", "status",
        "rows_found", "cannot_collect_reason", "source_files_json",
        "created_at", "updated_at",
    ],
    "shopify_audit_scope": [
        "id", "audit_id", "campaign_id", "domain", "is_shopify", "platform",
        "platform_confidence", "confirmation_source", "evidence_json",
        "confirmed_by", "confirmed_at", "created_at", "updated_at",
    ],
    "shopify_template_samples": [
        "id", "audit_id", "campaign_id", "domain", "url", "template_type",
        "sample_reason", "sample_priority", "page_type", "indexable",
        "canonical", "status_code", "schema_types", "issues_json", "routing",
        "recommendation_id", "implementation_action_id", "created_at", "updated_at",
    ],
    "shopify_duplicate_patterns": [
        "id", "audit_id", "campaign_id", "domain", "pattern_type", "url",
        "canonical", "index_status", "duplicate_group", "evidence_json",
        "severity", "routing", "recommendation_id", "implementation_action_id",
        "created_at", "updated_at",
    ],
    "shopify_collection_opportunities": [
        "id", "audit_id", "campaign_id", "domain", "action", "proposed_handle",
        "proposed_url", "keyword_cluster", "buyer_intent", "inventory_fit",
        "inventory_evidence_json", "existing_url", "competing_url",
        "competitor_examples_json", "h1_direction", "title_direction",
        "meta_direction", "intro_angle", "faq_ideas_json",
        "products_to_include_json", "subcollections_json",
        "internal_links_needed_json", "metafields_needed_json", "priority",
        "effort", "routing", "recommendation_id", "implementation_action_id",
        "created_at", "updated_at",
    ],
    "shopify_metafield_gaps": [
        "id", "audit_id", "campaign_id", "domain", "url", "template_type",
        "gap_type", "fact_type", "current_evidence", "current_value",
        "recommended_namespace_key", "example_value", "display_placement",
        "schema_usage", "filter_usage", "buyer_search_ai_impact", "priority",
        "effort", "routing", "recommendation_id", "implementation_action_id",
        "created_at", "updated_at",
    ],
    "shopify_ai_visibility_prompts": [
        "id", "audit_id", "campaign_id", "domain", "prompt_cluster",
        "prompt_text", "platform", "test_date", "brand_mentioned",
        "client_cited", "cited_urls_json", "cited_sources_json",
        "competitor_mentions_json", "source_type", "answer_accuracy",
        "missing_facts_json", "owned_page_gap", "recommended_action",
        "routing", "recommendation_id", "implementation_action_id",
        "created_at", "updated_at",
    ],
}


DDL: list[str] = [
    """
    CREATE TABLE IF NOT EXISTS shopify_module_runs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        audit_id INTEGER NOT NULL,
        campaign_id INTEGER NOT NULL,
        domain TEXT NOT NULL,
        module_name TEXT NOT NULL,
        status TEXT NOT NULL,
        rows_found INTEGER DEFAULT 0,
        cannot_collect_reason TEXT,
        source_files_json TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(audit_id, campaign_id, module_name)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS shopify_audit_scope (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        audit_id INTEGER NOT NULL,
        campaign_id INTEGER NOT NULL,
        domain TEXT NOT NULL,
        is_shopify INTEGER NOT NULL,
        platform TEXT DEFAULT 'shopify',
        platform_confidence REAL,
        confirmation_source TEXT,
        evidence_json TEXT,
        confirmed_by TEXT,
        confirmed_at TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(audit_id, campaign_id, domain)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS shopify_template_samples (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        audit_id INTEGER NOT NULL,
        campaign_id INTEGER NOT NULL,
        domain TEXT NOT NULL,
        url TEXT NOT NULL,
        template_type TEXT,
        sample_reason TEXT,
        sample_priority TEXT,
        page_type TEXT,
        indexable INTEGER,
        canonical TEXT,
        status_code INTEGER,
        schema_types TEXT,
        issues_json TEXT,
        routing TEXT,
        recommendation_id INTEGER,
        implementation_action_id INTEGER,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(audit_id, campaign_id, url, template_type, sample_reason)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS shopify_duplicate_patterns (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        audit_id INTEGER NOT NULL,
        campaign_id INTEGER NOT NULL,
        domain TEXT NOT NULL,
        pattern_type TEXT NOT NULL,
        url TEXT,
        canonical TEXT,
        index_status TEXT,
        duplicate_group TEXT,
        evidence_json TEXT,
        severity TEXT,
        routing TEXT,
        recommendation_id INTEGER,
        implementation_action_id INTEGER,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS shopify_collection_opportunities (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        audit_id INTEGER NOT NULL,
        campaign_id INTEGER NOT NULL,
        domain TEXT NOT NULL,
        action TEXT,
        proposed_handle TEXT,
        proposed_url TEXT,
        keyword_cluster TEXT,
        buyer_intent TEXT,
        inventory_fit TEXT,
        inventory_evidence_json TEXT,
        existing_url TEXT,
        competing_url TEXT,
        competitor_examples_json TEXT,
        h1_direction TEXT,
        title_direction TEXT,
        meta_direction TEXT,
        intro_angle TEXT,
        faq_ideas_json TEXT,
        products_to_include_json TEXT,
        subcollections_json TEXT,
        internal_links_needed_json TEXT,
        metafields_needed_json TEXT,
        priority TEXT,
        effort TEXT,
        routing TEXT,
        recommendation_id INTEGER,
        implementation_action_id INTEGER,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS shopify_metafield_gaps (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        audit_id INTEGER NOT NULL,
        campaign_id INTEGER NOT NULL,
        domain TEXT NOT NULL,
        url TEXT,
        template_type TEXT,
        gap_type TEXT NOT NULL,
        fact_type TEXT,
        current_evidence TEXT,
        current_value TEXT,
        recommended_namespace_key TEXT,
        example_value TEXT,
        display_placement TEXT,
        schema_usage TEXT,
        filter_usage TEXT,
        buyer_search_ai_impact TEXT,
        priority TEXT,
        effort TEXT,
        routing TEXT,
        recommendation_id INTEGER,
        implementation_action_id INTEGER,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS shopify_ai_visibility_prompts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        audit_id INTEGER NOT NULL,
        campaign_id INTEGER NOT NULL,
        domain TEXT NOT NULL,
        prompt_cluster TEXT,
        prompt_text TEXT NOT NULL,
        platform TEXT,
        test_date TEXT,
        brand_mentioned INTEGER,
        client_cited INTEGER,
        cited_urls_json TEXT,
        cited_sources_json TEXT,
        competitor_mentions_json TEXT,
        source_type TEXT,
        answer_accuracy TEXT,
        missing_facts_json TEXT,
        owned_page_gap TEXT,
        recommended_action TEXT,
        routing TEXT,
        recommendation_id INTEGER,
        implementation_action_id INTEGER,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT DEFAULT CURRENT_TIMESTAMP
    )
    """,
]


INDEXES: list[str] = [
    "CREATE INDEX IF NOT EXISTS idx_shopify_runs_audit_campaign ON shopify_module_runs(audit_id, campaign_id)",
    "CREATE INDEX IF NOT EXISTS idx_shopify_scope_audit_campaign ON shopify_audit_scope(audit_id, campaign_id)",
    "CREATE INDEX IF NOT EXISTS idx_shopify_scope_domain ON shopify_audit_scope(domain)",
    "CREATE INDEX IF NOT EXISTS idx_shopify_template_audit_campaign ON shopify_template_samples(audit_id, campaign_id)",
    "CREATE INDEX IF NOT EXISTS idx_shopify_template_url ON shopify_template_samples(url)",
    "CREATE INDEX IF NOT EXISTS idx_shopify_duplicate_audit_campaign ON shopify_duplicate_patterns(audit_id, campaign_id)",
    "CREATE INDEX IF NOT EXISTS idx_shopify_duplicate_pattern ON shopify_duplicate_patterns(pattern_type)",
    "CREATE INDEX IF NOT EXISTS idx_shopify_collection_audit_campaign ON shopify_collection_opportunities(audit_id, campaign_id)",
    "CREATE INDEX IF NOT EXISTS idx_shopify_collection_routing ON shopify_collection_opportunities(routing)",
    "CREATE INDEX IF NOT EXISTS idx_shopify_metafield_audit_campaign ON shopify_metafield_gaps(audit_id, campaign_id)",
    "CREATE INDEX IF NOT EXISTS idx_shopify_metafield_gap_type ON shopify_metafield_gaps(gap_type)",
    "CREATE INDEX IF NOT EXISTS idx_shopify_ai_prompts_audit_campaign ON shopify_ai_visibility_prompts(audit_id, campaign_id)",
    "CREATE INDEX IF NOT EXISTS idx_shopify_ai_prompts_platform ON shopify_ai_visibility_prompts(platform)",
]


def utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def json_text(value: Any) -> str:
    if value is None:
        return "{}"
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return "{}"
        json.loads(stripped)
        return stripped
    return json.dumps(value, sort_keys=True)


def connect(db_path: str = DEFAULT_DB) -> sqlite3.Connection:
    return sqlite3.connect(os.path.abspath(db_path))


def ensure_schema(db_path: str = DEFAULT_DB) -> dict[str, Any]:
    conn = connect(db_path)
    try:
        cur = conn.cursor()
        for ddl in DDL:
            cur.execute(ddl)
        for idx in INDEXES:
            cur.execute(idx)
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
                "Adds dedicated Shopify audit evidence tables and schema verification.",
                "tools/shopify_audit_db.py",
            ),
        )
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
        "tables": sorted(TABLE_COLUMNS),
        "present": present,
    }


def parse_bool(value: str) -> bool:
    raw = (value or "").strip().lower()
    if raw in {"true", "yes", "y", "1", "shopify", "ecommerce"}:
        return True
    if raw in {"false", "no", "n", "0", "regular", "non-shopify", "none"}:
        return False
    raise ValueError(f"Cannot parse boolean value: {value!r}")


def upsert_scope(
    *,
    db_path: str = DEFAULT_DB,
    audit_id: int,
    campaign_id: int,
    domain: str,
    is_shopify: bool,
    evidence: Any | None = None,
    platform_confidence: float | None = None,
    confirmation_source: str = "phase0_scope_gate",
    confirmed_by: str = "[REDACTED_NAME]/[REDACTED_NAME]",
) -> dict[str, Any]:
    ensure_schema(db_path)
    now = utc_now()
    confidence = platform_confidence
    if confidence is None:
        confidence = 1.0 if is_shopify else 0.0
    conn = connect(db_path)
    try:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO shopify_audit_scope (
                audit_id, campaign_id, domain, is_shopify, platform,
                platform_confidence, confirmation_source, evidence_json,
                confirmed_by, confirmed_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(audit_id, campaign_id, domain) DO UPDATE SET
                is_shopify = excluded.is_shopify,
                platform = excluded.platform,
                platform_confidence = excluded.platform_confidence,
                confirmation_source = excluded.confirmation_source,
                evidence_json = excluded.evidence_json,
                confirmed_by = excluded.confirmed_by,
                confirmed_at = excluded.confirmed_at,
                updated_at = excluded.updated_at
            """,
            (
                audit_id,
                campaign_id,
                domain,
                1 if is_shopify else 0,
                "shopify" if is_shopify else "not_shopify",
                confidence,
                confirmation_source,
                json_text(evidence),
                confirmed_by,
                now,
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
        "is_shopify": is_shopify,
        "table": "shopify_audit_scope",
    }


def summary(db_path: str, audit_id: int, campaign_id: int) -> dict[str, Any]:
    ensure_schema(db_path)
    conn = connect(db_path)
    counts: dict[str, int] = {}
    try:
        cur = conn.cursor()
        for table in TABLE_COLUMNS:
            row = cur.execute(
                f"SELECT COUNT(*) FROM {table} WHERE audit_id = ? AND campaign_id = ?",
                (audit_id, campaign_id),
            ).fetchone()
            counts[table] = int(row[0] or 0)
    finally:
        conn.close()
    return {"status": "ok", "audit_id": audit_id, "campaign_id": campaign_id, "counts": counts}


def main() -> int:
    parser = argparse.ArgumentParser(description="Shopify audit DB schema helper")
    parser.add_argument("--db", default=DEFAULT_DB)
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("ensure-schema")
    sub.add_parser("verify-schema")

    upsert = sub.add_parser("upsert-scope")
    upsert.add_argument("--audit-id", type=int, required=True)
    upsert.add_argument("--campaign-id", type=int, required=True)
    upsert.add_argument("--domain", required=True)
    upsert.add_argument("--is-shopify", required=True)
    upsert.add_argument("--evidence-json", default="{}")
    upsert.add_argument("--platform-confidence", type=float)
    upsert.add_argument("--confirmation-source", default="phase0_scope_gate")
    upsert.add_argument("--confirmed-by", default="[REDACTED_NAME]/[REDACTED_NAME]")

    summ = sub.add_parser("summary")
    summ.add_argument("--audit-id", type=int, required=True)
    summ.add_argument("--campaign-id", type=int, required=True)

    args = parser.parse_args()
    command = args.command or "ensure-schema"

    if command == "ensure-schema":
        result = ensure_schema(args.db)
    elif command == "verify-schema":
        result = verify_schema(args.db)
    elif command == "upsert-scope":
        result = upsert_scope(
            db_path=args.db,
            audit_id=args.audit_id,
            campaign_id=args.campaign_id,
            domain=args.domain,
            is_shopify=parse_bool(args.is_shopify),
            evidence=args.evidence_json,
            platform_confidence=args.platform_confidence,
            confirmation_source=args.confirmation_source,
            confirmed_by=args.confirmed_by,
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
