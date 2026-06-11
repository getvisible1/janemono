#!/usr/bin/env python3
"""Compare raw crawl URL resolution against the canonical normalization target.

Purpose:
- inspect where the crawl actually landed (www vs non-www, path style, redirect finals)
- infer the canonical host target from crawl evidence
- produce a machine-readable summary before URL normalization runs

This is the pre-normalization checkpoint for Phase 1.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse

try:
    from tools.url_utils import detect_canonical_from_crawl
except ImportError:
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from tools.url_utils import detect_canonical_from_crawl


def host_of(url: str) -> str:
    if not url:
        return ""
    try:
        return (urlparse(url).netloc or "").lower()
    except Exception:
        return ""


def path_of(url: str) -> str:
    if not url:
        return ""
    try:
        return urlparse(url).path or "/"
    except Exception:
        return ""


def slash_style(url: str) -> str:
    path = path_of(url)
    if not path or path == "/":
        return "root-trailing-slash"
    return "subpage-trailing-slash" if path.endswith("/") else "subpage-no-trailing-slash"


def sample_pairs(items, limit=10):
    out = []
    seen = set()
    for src, dst in items:
        key = (src, dst)
        if key in seen:
            continue
        seen.add(key)
        out.append({"from": src, "to": dst})
        if len(out) >= limit:
            break
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="Compare crawl resolution to canonical normalization target")
    ap.add_argument("--crawl", required=True, help="Path to crawl JSON")
    ap.add_argument("--domain", default="", help="Expected bare domain, e.g. example.com")
    ap.add_argument("--output", default="", help="Optional JSON output path")
    args = ap.parse_args()

    crawl_path = Path(args.crawl)
    crawl = json.loads(crawl_path.read_text(encoding="utf-8"))

    pages = crawl.get("pages", []) or []
    redirects = crawl.get("redirects", []) or []

    page_hosts = Counter(host_of(p.get("url", "")) for p in pages if p.get("url"))
    canonical_hosts = Counter(host_of(p.get("canonical", "")) for p in pages if p.get("canonical"))
    redirect_pairs = []
    redirect_host_pairs = Counter()
    for r in redirects:
        src = r.get("url", "")
        final_url = r.get("final_url", "")
        if src and final_url:
            redirect_pairs.append((src, final_url))
            redirect_host_pairs[(host_of(src), host_of(final_url))] += 1

    detected_canonical_host = detect_canonical_from_crawl(str(crawl_path))
    expected_domain = (args.domain or crawl.get("domain") or "").lower().strip()
    expected_www = f"www.{expected_domain}" if expected_domain and not expected_domain.startswith("www.") else expected_domain
    normalization_target_host = detected_canonical_host or expected_www or expected_domain
    normalization_target_root = f"https://{normalization_target_host}/" if normalization_target_host else ""

    homepage_candidates = [p for p in pages if path_of(p.get("url", "")) in ("", "/")]
    homepage_url = homepage_candidates[0].get("url", "") if homepage_candidates else ""
    homepage_canonical = homepage_candidates[0].get("canonical", "") if homepage_candidates else ""

    mixed_host_examples = []
    for p in pages:
        url = p.get("url", "")
        canonical = p.get("canonical", "")
        if url and canonical and host_of(url) and host_of(canonical) and host_of(url) != host_of(canonical):
            mixed_host_examples.append((url, canonical))

    result = {
        "crawl": str(crawl_path),
        "domain": expected_domain,
        "base_url": crawl.get("base_url"),
        "http_redirect": crawl.get("http_redirect"),
        "site_redirect": crawl.get("site_redirect"),
        "detected_canonical_host": detected_canonical_host,
        "normalization_target_host": normalization_target_host,
        "normalization_target_root": normalization_target_root,
        "homepage_url": homepage_url,
        "homepage_canonical": homepage_canonical,
        "homepage_slash_style": slash_style(homepage_url) if homepage_url else "",
        "page_host_counts": dict(page_hosts.most_common()),
        "canonical_host_counts": dict(canonical_hosts.most_common()),
        "redirect_host_pairs": [
            {"from_host": src, "to_host": dst, "count": count}
            for (src, dst), count in redirect_host_pairs.most_common()
        ],
        "redirect_samples": sample_pairs(redirect_pairs, limit=10),
        "mixed_host_examples": sample_pairs(mixed_host_examples, limit=10),
    }

    print("CRAWL CANONICAL COMPARE")
    print("=" * 60)
    print(f"Crawl file: {crawl_path}")
    print(f"Detected canonical host: {detected_canonical_host or 'UNKNOWN'}")
    print(f"Normalization target: {normalization_target_root or 'UNKNOWN'}")
    print(f"Homepage URL: {homepage_url or 'N/A'}")
    if homepage_canonical:
        print(f"Homepage canonical: {homepage_canonical}")
    print(f"Page hosts: {dict(page_hosts.most_common())}")
    if canonical_hosts:
        print(f"Canonical hosts: {dict(canonical_hosts.most_common())}")
    if redirect_host_pairs:
        print("Redirect host pairs:")
        for (src, dst), count in redirect_host_pairs.most_common():
            print(f"  {src} -> {dst}: {count}")
    if mixed_host_examples:
        print("Mixed-host examples:")
        for item in sample_pairs(mixed_host_examples, limit=5):
            print(f"  {item['from']} -> canonical {item['to']}")

    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
        print(f"Saved: {out_path}")

    if not normalization_target_host:
        print("FAIL: Could not determine canonical normalization target from crawl")
        return 1

    print("PASS: Crawl canonical comparison complete")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
