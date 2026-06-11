#!/usr/bin/env python3
"""Populate missing implementation_actions families for [REDACTED_NAME] audit 34.

Sources:
  h2_rewrite         → crawl_pages.h2s (current H2 text for review)
  internal_link_add  → recommendations where category='internal_links'
  semantic_triple_add→ recommendations where category='entity_alignment'
  content_addition   → recommendations where category='content_quality'

Skipped:
  anchor_upgrade     → no depth>=3 pages or link suggestions for audit 34
"""

import json
import os
import sqlite3
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from tools.implementation_framework.signal_models import (
    ActionFamily, ImplementationAction, Priority, ReviewTier, ImplementationEffort,
)
from tools.implementation_framework.output_writer import OutputWriter

DB_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "rankings.db")
AUDIT_ID = 34


def populate_h2_rewrite(conn):
    """Create h2_rewrite actions from crawl_pages H2 data."""
    rows = conn.execute(
        "SELECT url, h2s FROM crawl_pages WHERE audit_id=? AND h2s IS NOT NULL AND h2s != '[]'",
        (AUDIT_ID,),
    ).fetchall()

    actions = []
    for r in rows:
        url = r["url"]
        try:
            h2s = json.loads(r["h2s"])
        except (json.JSONDecodeError, TypeError):
            continue
        if not h2s:
            continue

        for i, h2_text in enumerate(h2s):
            if not h2_text or not h2_text.strip():
                continue
            h2_text = h2_text.strip()
            actions.append(ImplementationAction(
                audit_id=AUDIT_ID,
                page_url=url,
                action_family=ActionFamily.H2_REWRITE.value,
                action_type="crawl_sourced",
                title=f"Review H2: {h2_text[:60]}",
                current_text=h2_text,
                placement=f"H2 #{i+1} on page",
                reason_why="H2 heading identified for quality review and keyword optimization",
                source_signals_json=json.dumps({"h2_index": i, "h2_count": len(h2s)}),
                source_tools_json=json.dumps(["crawl_pages"]),
                priority=Priority.MEDIUM.value,
                confidence=0.6,
                review_tier=ReviewTier.FULL.value,
                implementation_effort=ImplementationEffort.SMALL.value,
            ))
    return actions


def populate_internal_link_add(conn):
    """Create internal_link_add actions from internal_links recommendations."""
    rows = conn.execute(
        "SELECT page_url, title, details, priority, find_text, replace_text, "
        "target_url, source_url FROM recommendations "
        "WHERE audit_id=? AND category='internal_links'",
        (AUDIT_ID,),
    ).fetchall()

    actions = []
    for r in rows:
        rec_title = r["title"]
        details = r["details"] or ""
        rec_priority = r["priority"] or "medium"

        priority_map = {"critical": Priority.CRITICAL.value, "high": Priority.HIGH.value,
                        "medium": Priority.MEDIUM.value, "low": Priority.LOW.value}
        priority = priority_map.get(rec_priority, Priority.MEDIUM.value)

        # Determine action_type from recommendation title
        if "placeholder" in rec_title.lower():
            action_type = "fix_placeholder_link"
        elif "orphan" in rec_title.lower():
            action_type = "fix_orphan_page"
        elif "dangling" in rec_title.lower():
            action_type = "fix_dangling_page"
        else:
            action_type = "recommendation_sourced"

        actions.append(ImplementationAction(
            audit_id=AUDIT_ID,
            page_url=r["page_url"],
            action_family=ActionFamily.INTERNAL_LINK_ADD.value,
            action_type=action_type,
            title=rec_title,
            find_text=r["find_text"],
            replace_text=r["replace_text"],
            target_url=r["target_url"],
            source_url=r["source_url"],
            reason_why=details,
            source_signals_json=json.dumps({"recommendation_title": rec_title}),
            source_tools_json=json.dumps(["recommendations"]),
            priority=priority,
            confidence=0.7,
            review_tier=ReviewTier.FULL.value,
            implementation_effort=ImplementationEffort.SMALL.value
            if "placeholder" in rec_title.lower()
            else ImplementationEffort.MEDIUM.value,
        ))
    return actions


def populate_semantic_triple_add(conn):
    """Create semantic_triple_add actions from entity_alignment recommendations."""
    rows = conn.execute(
        "SELECT page_url, title, details, priority FROM recommendations "
        "WHERE audit_id=? AND category='entity_alignment'",
        (AUDIT_ID,),
    ).fetchall()

    actions = []
    for r in rows:
        details = r["details"] or ""
        # Extract relevance % from details if present
        relevance = None
        if "relevance:" in details.lower():
            try:
                part = details.lower().split("relevance:")[1].strip()
                relevance = float(part.split("%")[0].strip())
            except (ValueError, IndexError):
                pass

        actions.append(ImplementationAction(
            audit_id=AUDIT_ID,
            page_url=r["page_url"],
            action_family=ActionFamily.SEMANTIC_TRIPLE_ADD.value,
            action_type="entity_alignment_rec",
            title=r["title"],
            reason_why=details,
            source_signals_json=json.dumps({
                "recommendation_title": r["title"],
                "entity_relevance_pct": relevance,
            }),
            source_tools_json=json.dumps(["recommendations", "audit_synthesis"]),
            priority=Priority.MEDIUM.value,
            confidence=0.5 if relevance is None else min(0.8, relevance / 100 + 0.3),
            review_tier=ReviewTier.FULL.value,
            implementation_effort=ImplementationEffort.MEDIUM.value,
        ))
    return actions


def populate_content_addition(conn):
    """Create content_addition actions from content_quality recommendations."""
    rows = conn.execute(
        "SELECT page_url, title, details, priority FROM recommendations "
        "WHERE audit_id=? AND category='content_quality'",
        (AUDIT_ID,),
    ).fetchall()

    actions = []
    for r in rows:
        details = r["details"] or ""
        rec_priority = r["priority"] or "medium"
        priority_map = {"critical": Priority.CRITICAL.value, "high": Priority.HIGH.value,
                        "medium": Priority.MEDIUM.value, "low": Priority.LOW.value}

        actions.append(ImplementationAction(
            audit_id=AUDIT_ID,
            page_url=r["page_url"],
            action_family=ActionFamily.CONTENT_ADDITION.value,
            action_type="content_quality_rec",
            title=r["title"],
            reason_why=details,
            source_signals_json=json.dumps({"recommendation_title": r["title"]}),
            source_tools_json=json.dumps(["recommendations"]),
            priority=priority_map.get(rec_priority, Priority.MEDIUM.value),
            confidence=0.6,
            review_tier=ReviewTier.FULL.value,
            implementation_effort=ImplementationEffort.MEDIUM.value,
        ))
    return actions


def main():
    writer = OutputWriter(DB_PATH)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    families = {
        "h2_rewrite": populate_h2_rewrite,
        "internal_link_add": populate_internal_link_add,
        "semantic_triple_add": populate_semantic_triple_add,
        "content_addition": populate_content_addition,
    }

    total = 0
    for name, fn in families.items():
        actions = fn(conn)
        if actions:
            inserted = writer.write_actions(actions)
            print(f"  {name}: {inserted} rows inserted (from {len(actions)} candidates)")
            total += inserted
        else:
            print(f"  {name}: 0 candidates generated — skipped")

    conn.close()

    # Validate: query final counts
    print(f"\nTotal new rows inserted: {total}")
    print("\n=== Final counts by family for audit 34 ===")
    conn2 = sqlite3.connect(DB_PATH)
    rows = conn2.execute(
        "SELECT action_family, COUNT(*) as cnt FROM implementation_actions "
        "WHERE audit_id=? GROUP BY action_family ORDER BY cnt DESC",
        (AUDIT_ID,),
    ).fetchall()
    grand = 0
    for r in rows:
        print(f"  {r[0]}: {r[1]}")
        grand += r[1]
    print(f"  TOTAL: {grand}")
    conn2.close()


if __name__ == "__main__":
    print(f"Populating missing implementation_actions families for audit {AUDIT_ID}...")
    print()
    main()
