#!/usr/bin/env python3
"""Import crawler JSON into crawl_pages for a specific audit.

Usage:
    python tools/import_crawl.py --audit-id 39 --crawl clients/example-crawl.json --domain example.com --campaign-id 123456
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
from datetime import datetime, UTC
from urllib.parse import urlparse


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Import crawl JSON into crawl_pages")
    p.add_argument("--audit-id", type=int, required=True)
    p.add_argument("--crawl", required=True)
    p.add_argument("--domain", required=True)
    p.add_argument("--campaign-id", type=int, required=True)
    p.add_argument("--db", default=os.path.join(os.path.dirname(__file__), "..", "data", "rankings.db"))
    p.add_argument("--keep-existing", action="store_true", help="Do not wipe existing crawl_pages rows for this audit before import")
    return p.parse_args()


def normalize_url(url: str) -> str:
    url = (url or "").strip()
    if not url:
        return ""
    parsed = urlparse(url)
    scheme = parsed.scheme or "https"
    netloc = parsed.netloc.lower()
    path = parsed.path or "/"
    if path != "/" and path.endswith("/"):
        path = path[:-1]
    return f"{scheme}://{netloc}{path}"


def as_json(value) -> str:
    try:
        return json.dumps(value if value is not None else [], ensure_ascii=False)
    except Exception:
        return "[]"


def first_h1(page: dict) -> str:
    h1s = page.get("h1s", [])
    if isinstance(h1s, list) and h1s:
        return str(h1s[0]).strip()
    return str(page.get("h1", "") or "").strip()


def main() -> int:
    args = parse_args()
    db_path = os.path.abspath(args.db)
    crawl_path = os.path.abspath(args.crawl)
    now = datetime.now(UTC).isoformat()

    with open(crawl_path, "r", encoding="utf-8") as f:
        crawl_data = json.load(f)

    pages = crawl_data.get("pages", [])
    crawl_date = crawl_data.get("crawl_date") or now[:10]

    conn = sqlite3.connect(db_path)
    cur = conn.cursor()

    if not args.keep_existing:
        cur.execute("DELETE FROM crawl_pages WHERE audit_id = ?", (str(args.audit_id),))

    inserted = 0
    for page in pages:
        url = page.get("url", "")
        if not url:
            continue

        status_code = page.get("status_code", page.get("status", 0)) or 0
        title = page.get("title", "") or ""
        meta_description = page.get("meta_description", "") or ""
        h1 = first_h1(page)
        canonical = page.get("canonical", "") or ""
        word_count = page.get("word_count", page.get("words", 0)) or 0
        response_time = page.get("response_time", 0.0) or 0.0
        indexable = 1 if page.get("indexable", False) else 0
        noindex = 1 if page.get("noindex", False) else 0

        schema_types = page.get("schema_types", [])
        if isinstance(schema_types, list):
            schema_types = ", ".join(str(x) for x in schema_types if x)
        elif not isinstance(schema_types, str):
            schema_types = ""

        internal_links = page.get("internal_links", []) or []
        external_links = page.get("external_links", []) or []
        images = page.get("images", []) or []
        images_missing_alt = 0
        if isinstance(images, list):
            images_missing_alt = sum(1 for img in images if not str((img or {}).get("alt", "") or "").strip())

        row = (
            args.domain,
            args.campaign_id,
            url,
            status_code,
            title,
            meta_description,
            h1,
            canonical,
            word_count,
            response_time,
            indexable,
            noindex,
            schema_types,
            len(internal_links) if isinstance(internal_links, list) else 0,
            len(external_links) if isinstance(external_links, list) else 0,
            len(images) if isinstance(images, list) else 0,
            images_missing_alt,
            crawl_date,
            str(args.audit_id),
            crawl_date,
            status_code,
            as_json(page.get("h2s", [])),
            as_json(page.get("h3s", [])),
            as_json(page.get("paragraphs", [])),
            as_json(internal_links),
            as_json(external_links),
            as_json(images),
            as_json(page.get("schema", [])),
            page.get("meta_robots", "") or "",
            as_json(page.get("redirect_chain", [])),
            page.get("response_time", 0.0) or 0.0,
            page.get("content_type", "") or "",
            page.get("raw_html", "") or "",
            page.get("normalized_url", "") or normalize_url(url),
        )

        cur.execute(
            """
            INSERT INTO crawl_pages (
                client, campaign_id, url, status_code, title, meta_description, h1, canonical,
                word_count, response_time, indexable, noindex, schema_types,
                internal_links_count, external_links_count, images_count, images_missing_alt,
                crawl_date, audit_id, crawl_date_iso, status, h2s, h3s, paragraphs,
                internal_links, external_links, images, schema_json, meta_robots,
                redirect_chain, response_time_s, content_type, raw_html, normalized_url
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            row,
        )
        inserted += 1

    cur.execute(
        """
        INSERT INTO tool_runs (audit_id, tool_name, status, rows_produced, started_at, completed_at, campaign_id, phase, notes)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(audit_id, tool_name) DO UPDATE SET
            status=excluded.status,
            rows_produced=excluded.rows_produced,
            started_at=excluded.started_at,
            completed_at=excluded.completed_at,
            campaign_id=excluded.campaign_id,
            phase=excluded.phase,
            notes=excluded.notes
        """,
        (
            args.audit_id,
            "import_crawl",
            "ok",
            inserted,
            now,
            datetime.now(UTC).isoformat(),
            args.campaign_id,
            "Phase1",
            os.path.basename(crawl_path),
        ),
    )

    conn.commit()
    conn.close()

    print(json.dumps({
        "status": "ok",
        "audit_id": args.audit_id,
        "pages_imported": inserted,
        "crawl": crawl_path,
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
