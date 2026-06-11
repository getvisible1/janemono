#!/usr/bin/env python3
"""Load crawl JSON + PageRank JSON into rankings.db for persistent storage."""
import json
import sqlite3
import argparse
import os
from datetime import datetime

def main():
    parser = argparse.ArgumentParser(description="Load crawl + PageRank data into DB")
    parser.add_argument("--crawl", required=True, help="Path to crawl JSON")
    parser.add_argument("--pagerank", help="Path to PageRank JSON")
    parser.add_argument("--client", required=True, help="Client name (e.g. [REDACTED_NAME])")
    parser.add_argument("--campaign-id", type=int, help="AA campaign ID")
    parser.add_argument("--db", default=os.path.join(os.path.dirname(__file__), "..", "data", "rankings.db"))
    args = parser.parse_args()

    db = sqlite3.connect(args.db)
    cur = db.cursor()
    now = datetime.utcnow().isoformat()

    # Create tables if needed
    cur.execute("""CREATE TABLE IF NOT EXISTS crawl_pages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        client TEXT NOT NULL,
        campaign_id INTEGER,
        url TEXT NOT NULL,
        status_code INTEGER,
        title TEXT,
        meta_description TEXT,
        h1 TEXT,
        canonical TEXT,
        word_count INTEGER,
        response_time REAL,
        indexable INTEGER,
        noindex INTEGER,
        schema_types TEXT,
        internal_links_count INTEGER,
        external_links_count INTEGER,
        images_count INTEGER,
        images_missing_alt INTEGER,
        crawl_date TEXT NOT NULL,
        UNIQUE(client, url, crawl_date)
    )""")

    cur.execute("""CREATE TABLE IF NOT EXISTS pagerank_scores (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        client TEXT NOT NULL,
        campaign_id INTEGER,
        url TEXT NOT NULL,
        pagerank_score REAL,
        inlinks INTEGER,
        outlinks INTEGER,
        is_dangling INTEGER,
        classification TEXT,
        sensitivity REAL,
        analysis_date TEXT NOT NULL,
        UNIQUE(client, url, analysis_date)
    )""")

    # Load crawl data
    with open(args.crawl, encoding="utf-8") as f:
        crawl = json.load(f)

    pages = crawl.get("pages", [])
    crawl_date = now[:10]
    crawl_count = 0

    for page in pages:
        url = page.get("url", "")
        if not url:
            continue
        status = page.get("status_code", page.get("status", 0))
        title = page.get("title", "")
        meta_desc = page.get("meta_description", "")
        h1_list = page.get("h1s", page.get("h1", []))
        h1 = h1_list[0] if isinstance(h1_list, list) and h1_list else (h1_list if isinstance(h1_list, str) else "")
        canonical = page.get("canonical", "")
        word_count = page.get("word_count", page.get("words", 0))
        resp_time = page.get("response_time", 0)
        indexable = 1 if page.get("indexable", True) else 0
        noindex = 1 if page.get("noindex", False) else 0
        schema_types = ",".join(page.get("schema_types", [])) if page.get("schema_types") else ""
        int_links = len(page.get("internal_links", []))
        ext_links = len(page.get("external_links", []))
        images = page.get("images", [])
        img_count = len(images) if isinstance(images, list) else 0
        img_no_alt = sum(1 for img in (images if isinstance(images, list) else []) if not img.get("alt"))

        try:
            cur.execute("""INSERT OR REPLACE INTO crawl_pages 
                (client, campaign_id, url, status_code, title, meta_description, h1, canonical,
                 word_count, response_time, indexable, noindex, schema_types,
                 internal_links_count, external_links_count, images_count, images_missing_alt, crawl_date)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (args.client, args.campaign_id, url, status, title, meta_desc, h1, canonical,
                 word_count, resp_time, indexable, noindex, schema_types,
                 int_links, ext_links, img_count, img_no_alt, crawl_date))
            crawl_count += 1
        except Exception as e:
            print(f"  WARN: {url[:60]} - {e}")

    print(f"Crawl: {crawl_count} pages loaded into crawl_pages table")

    # Load PageRank data if provided
    if args.pagerank:
        with open(args.pagerank, encoding="utf-8") as f:
            pr = json.load(f)

        pr_pages = pr.get("pages", [])
        pr_count = 0
        for p in pr_pages:
            url = p.get("url", "")
            if not url:
                continue
            try:
                cur.execute("""INSERT OR REPLACE INTO pagerank_scores
                    (client, campaign_id, url, pagerank_score, inlinks, outlinks, 
                     is_dangling, classification, sensitivity, analysis_date)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (args.client, args.campaign_id, url,
                     p.get("pagerank", p.get("score", 0)),
                     p.get("inlinks", 0), p.get("outlinks", 0),
                     1 if p.get("is_dangling") else 0,
                     p.get("classification", ""),
                     p.get("sensitivity", 0),
                     crawl_date))
                pr_count += 1
            except Exception as e:
                print(f"  WARN PR: {url[:60]} - {e}")

        print(f"PageRank: {pr_count} scores loaded into pagerank_scores table")

    db.commit()
    db.close()
    print("Done. All data in DB.")

if __name__ == "__main__":
    main()
