#!/usr/bin/env python3
"""Require rendered Section 1 primary keywords to match page_keyword_targets.

Section 1 is the client-facing keyword target. If the source selector has a
page-level target, the renderer must not fall back to the highest-impression GSC
query or a noisy keyword_page_map/archive match.
"""

from __future__ import annotations

import argparse
import re
import sqlite3
import sys
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

sys.stdout.reconfigure(encoding="utf-8")


def normalize_url(url: str | None) -> str:
    value = (url or "").strip().lower()
    value = re.sub(r"^http://", "https://", value)
    value = value.replace("://www.", "://")
    if value.endswith("/") and value.count("/") > 3:
        value = value.rstrip("/")
    return value


def normalize_phrase(text: str | None) -> str:
    value = (text or "").strip().lower()
    value = re.sub(r"[^a-z0-9\s]", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def url_variants(url: str) -> set[str]:
    norm = normalize_url(url)
    if not norm:
        return set()
    parsed = urlparse(norm)
    path = parsed.path.rstrip("/")
    host = parsed.netloc
    variants = {
        norm,
        f"https://{host}{path}",
        f"https://{host}{path}/",
    }
    if host.startswith("www."):
        variants.add(f"https://{host[4:]}{path}")
        variants.add(f"https://{host[4:]}{path}/")
    else:
        variants.add(f"https://www.{host}{path}")
        variants.add(f"https://www.{host}{path}/")
    return {v for v in variants if v}


@dataclass
class RenderedPage:
    url: str
    primary_keyword: str


def parse_rendered_pages(doc_text: str) -> list[RenderedPage]:
    pages: list[RenderedPage] = []
    blocks = re.split(r"(?=^##\s+)", doc_text, flags=re.M)
    for block in blocks:
        url_match = re.search(r"^URL:\s*(\S+)\s*$", block, flags=re.M)
        if not url_match:
            continue
        section_match = re.search(
            r"^### Section 1: Keyword Target\s*(.*?)(?=^### Section \d+:|\Z)",
            block,
            flags=re.M | re.S,
        )
        if not section_match:
            continue
        primary_match = re.search(
            r'^\s*-\s+\*\*Primary Keyword:\*\*\s+"?([^"\n]+)"?\s*$',
            section_match.group(1),
            flags=re.M,
        )
        if not primary_match:
            continue
        pages.append(RenderedPage(url=url_match.group(1), primary_keyword=primary_match.group(1).strip()))
    return pages


def load_targets(db_path: str, audit_id: int) -> dict[str, dict[str, str]]:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            """
            SELECT id, page_url, primary_keyword_target
            FROM page_keyword_targets
            WHERE audit_id = ?
              AND COALESCE(primary_keyword_target, '') != ''
            """,
            (audit_id,),
        ).fetchall()
    finally:
        conn.close()

    targets: dict[str, dict[str, str]] = {}
    for row in rows:
        payload = {
            "id": str(row["id"]),
            "page_url": row["page_url"] or "",
            "primary_keyword_target": row["primary_keyword_target"] or "",
        }
        for variant in url_variants(payload["page_url"]):
            targets[normalize_url(variant)] = payload
    return targets


def check_document(doc_text: str, targets: dict[str, dict[str, str]]) -> list[str]:
    failures: list[str] = []
    for page in parse_rendered_pages(doc_text):
        target = targets.get(normalize_url(page.url))
        if not target:
            continue
        rendered = normalize_phrase(page.primary_keyword)
        expected = normalize_phrase(target["primary_keyword_target"])
        if rendered != expected:
            failures.append(
                f"{page.url}: rendered primary keyword '{page.primary_keyword}' "
                f"does not match page_keyword_targets #{target['id']} "
                f"'{target['primary_keyword_target']}'"
            )
    return failures


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Check rendered Section 1 keyword targets against page_keyword_targets")
    parser.add_argument("--audit-id", required=True, type=int)
    parser.add_argument("--file", required=True)
    parser.add_argument("--db", default="data/rankings.db")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    path = Path(args.file)
    if not path.exists():
        print(f"ERROR: file not found: {args.file}")
        return 1
    targets = load_targets(args.db, args.audit_id)
    doc_text = path.read_text(encoding="utf-8", errors="ignore")
    failures = check_document(doc_text, targets)

    print(f"[PRIMARY-KEYWORD-TARGET-CONSISTENCY] Audit {args.audit_id}")
    print(f"  Source targets: {len({v['id'] for v in targets.values()})}")
    print(f"  Rendered pages checked: {len(parse_rendered_pages(doc_text))}")
    print(f"  Failures: {len(failures)}")
    if failures:
        print("\nFAILURES:")
        for failure in failures[:80]:
            print(f"  FAIL: {failure}")
        if len(failures) > 80:
            print(f"  ... {len(failures) - 80} more")
        return 1
    print("\nPASS: Rendered Section 1 primary keywords match page_keyword_targets")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
