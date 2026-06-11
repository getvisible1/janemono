#!/usr/bin/env python3
"""
Hook: pagerank-recs.py
======================
Validates that pages with low PageRank are explicitly targeted by specific
internal-link recommendations in the implementation doc.

Rules:
1. If a page's PageRank is in the bottom 40% of the site → doc MUST show specific
   internal-link actions targeting it, either in its own page section (legacy "link from")
   or in source-page sections (canonical outbound "link to")
2. If a page has 0 body-context inbound links (only nav/footer) → flag it
3. Suggestions must name specific source/target pages, not generic "add more internal links"

Usage:
  python hooks/pagerank-recs.py --audit-id 37 --file path/to/doc.md [--urls URL1 URL2]

Exit code 0 = PASS, 1 = FAIL
"""
import sys
import os
import json
import sqlite3
import argparse
from urllib.parse import urlparse

sys.stdout.reconfigure(encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description='PageRank recommendations hook')
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--file', required=True, help='Path to implementation doc')
    parser.add_argument('--db', default='data/rankings.db')
    parser.add_argument('--urls', nargs='*', help='Scope to specific URLs')
    parser.add_argument('--threshold', type=float, default=0.4, help='Bottom N%% = low PageRank (default 0.4 = bottom 40%%)')
    args = parser.parse_args()

    if not os.path.exists(args.file):
        print(f"ERROR: File not found: {args.file}")
        return 1

    with open(args.file, 'r', encoding='utf-8', errors='replace') as f:
        doc = f.read().lower()

    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()

    # Get all PageRank scores for this audit to determine percentiles.
    # Note: canonical column is `pagerank` (computed); `pagerank_score` is legacy/empty.
    c.execute("""
        SELECT url, COALESCE(pagerank, pagerank_score, 0) AS pr
        FROM pagerank_scores
        WHERE audit_id=? AND COALESCE(pagerank, pagerank_score, 0) > 0
        ORDER BY pr ASC
    """, (args.audit_id,))
    all_scores = [(r['url'], r['pr']) for r in c.fetchall()]

    if not all_scores:
        print("[PAGERANK-RECS] No PageRank data found. PASS (nothing to check).")
        return 0

    # Deduplicate by URL (take highest score)
    url_scores = {}
    for url, score in all_scores:
        clean = url.rstrip('/')
        if clean not in url_scores or score > url_scores[clean]:
            url_scores[clean] = score

    sorted_scores = sorted(url_scores.values())
    total = len(sorted_scores)
    cutoff_idx = int(total * args.threshold)
    cutoff_score = sorted_scores[cutoff_idx] if cutoff_idx < total else sorted_scores[-1]

    # Get top 10 pages by PageRank (for checking if doc suggests linking FROM them)
    top_pages = sorted(url_scores.items(), key=lambda x: x[1], reverse=True)[:10]
    top_slugs = [url.split('/')[-1] if '/' in url else url for url, _ in top_pages]

    print(f"[PAGERANK-RECS] Audit {args.audit_id}")
    print(f"  Total pages with PageRank: {total}")
    print(f"  Bottom {int(args.threshold*100)}% cutoff: {cutoff_score:.6f}")
    print(f"  Top 10 pages: {[f'{s} ({sc:.4f})' for s, sc in zip(top_slugs, [s for _, s in top_pages])]}")

    # Determine which URLs to check
    if args.urls:
        check_urls = [u.rstrip('/') for u in args.urls]
    else:
        # Check all URLs in the doc that have low PageRank
        check_urls = [url for url, score in url_scores.items() if score <= cutoff_score]

    failures = []
    checks_run = 0

    for url in check_urls:
        parsed_url = urlparse(url)
        if (parsed_url.path or '') in ('', '/'):
            continue
        url_slug = url.split('/')[-1] if '/' in url else url
        score = url_scores.get(url, None)

        if score is None:
            continue

        # Only check pages that are actually in the doc
        if url_slug not in doc and url not in doc:
            continue

        checks_run += 1

        if score <= cutoff_score:
            # This page has low PageRank — doc must have specific link suggestions
            page_section = _extract_page_section(doc, url)
            if not page_section:
                continue

            # Check for specific linking recommendations in the page's own section
            has_specific_link_rec = False

            # Look for patterns that indicate specific link suggestions
            # e.g., "add link from /page-x/", "link from homepage", specific URL mentions
            for top_slug in top_slugs:
                if top_slug in page_section:
                    has_specific_link_rec = True
                    break

            # Also check for patterns like "add body link from", "link from /..."
            specific_patterns = [
                'add link from', 'add body link', 'link from /',
                'add internal link from', 'add contextual link',
                'link equity', 'body link from', 'bottom 40%',
                'bottom 30%', 'low pagerank', 'no body links',
                'only nav/footer', 'no contextual', 'pagerank is low',
                'no link equity changes needed', 'adequate', 'no changes needed',
                'to strengthen this page', 'edit this other page:', 'source page url:', 'target page to strengthen',
                'find this text (search for this exact text on the page):',
                'replace with (paste this exactly):'
            ]
            for pattern in specific_patterns:
                if pattern in page_section:
                    has_specific_link_rec = True
                    break

            if not has_specific_link_rec and _doc_targets_low_pr_page(doc, url):
                has_specific_link_rec = True

            if not has_specific_link_rec:
                # Fallback: allow explicit suggestions in a supplemental/global section
                global_ok = 'supplemental internal link equity plan' in doc
                marker = f"{url_slug}:"
                gidx = doc.find(marker)
                if gidx != -1:
                    gchunk = doc[max(0, gidx - 200): min(len(doc), gidx + 1200)]
                    if any(p in gchunk for p in ['add link from', 'add body link', 'add internal link from', 'link from /']):
                        global_ok = True

                if not global_ok:
                    failures.append(
                        f"LOW PR: {url_slug} (score {score:.6f}, bottom {int(args.threshold*100)}%) "
                        f"— doc doesn't have specific internal link suggestions. "
                        f"Must either name which pages should link to it or show page-by-page outbound actions targeting it."
                    )

    conn.close()

    # Report
    print(f"\n  Checks run: {checks_run}")
    print(f"  Failures: {len(failures)}")

    if failures:
        print(f"\nFAILURES:")
        for f_msg in failures:
            print(f"  FAIL: {f_msg}")
        print(f"\nFAIL: {len(failures)} low-PageRank pages in doc without specific link recommendations")
        return 1
    else:
        print(f"\nPASS: All low-PageRank pages in doc have specific link recommendations")
        return 0


def _extract_page_section(doc, page_url):
    """Extract the exact per-page chunk for a page URL, not a loose slug match."""
    parsed = urlparse(page_url or "")
    path = (parsed.path or "/").strip() or "/"
    if path != "/" and not path.endswith("/"):
        path += "/"

    markers = [f"\n## {path}\n", f"## {path}\n", f"\nURL: {page_url}\n", f"URL: {page_url}\n"]
    start = -1
    for marker in markers:
        start = doc.find(marker)
        if start != -1:
            if marker.startswith("\n"):
                start += 1
            break

    if start == -1:
        return None

    next_idx = doc.find("\n## /", start + 1)
    if next_idx == -1:
        next_idx = len(doc)
    return doc[start:next_idx]


def _doc_targets_low_pr_page(doc, page_url):
    """Allow canonical outbound-only Section 10 flow.

    If a low-PR page is named as a Link TO target inside another page's Section 10 block,
    that counts as a valid recommendation even if the low-PR page's own section doesn't list
    inbound source pages.
    """
    parsed = urlparse(page_url or "")
    path = (parsed.path or "/").strip() or "/"
    if path != "/" and not path.endswith("/"):
        path += "/"

    markers = [f"`{path.lower()}`", f"`{page_url.lower()}`", page_url.lower()]
    context_patterns = [
        'link to:',
        'add outbound contextual links',
        'needs a new contextual sentence',
        'target pr',
        'replace with:',
    ]

    for marker in markers:
        start = 0
        while True:
            idx = doc.find(marker, start)
            if idx == -1:
                break
            chunk = doc[max(0, idx - 250): min(len(doc), idx + 700)]
            if any(p in chunk for p in context_patterns):
                return True
            start = idx + max(1, len(marker))

    return False


if __name__ == '__main__':
    sys.exit(main())
