#!/usr/bin/env python3
"""Measure approximate unique source-word retention in rewritten content.

Usage:
  python measure_source_usage.py --source source.txt --draft draft.txt --target 0.60

The script normalizes words, removes common stopwords for the unique-content
score, and reports how many unique source terms appear in the draft. This is a
practical check, not a plagiarism detector or semantic similarity model.
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "been", "but", "by", "can",
    "for", "from", "had", "has", "have", "he", "her", "his", "if", "in",
    "into", "is", "it", "its", "may", "more", "not", "of", "on", "or", "our",
    "so", "such", "that", "the", "their", "them", "these", "they", "this",
    "to", "under", "was", "we", "when", "where", "while", "with", "you", "your",
}


def tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+(?:'[a-z0-9]+)?", text.lower())


def content_tokens(text: str) -> list[str]:
    return [token for token in tokens(text) if token not in STOPWORDS and len(token) > 2]


def main() -> int:
    parser = argparse.ArgumentParser(description="Measure unique source-content retention.")
    parser.add_argument("--source", required=True, help="Path to original source text")
    parser.add_argument("--draft", required=True, help="Path to rewritten draft text")
    parser.add_argument("--target", type=float, default=0.60, help="Target retention ratio, default 0.60")
    parser.add_argument("--tolerance", type=float, default=0.05, help="Acceptable +/- tolerance, default 0.05")
    args = parser.parse_args()

    source = Path(args.source).read_text(encoding="utf-8", errors="ignore")
    draft = Path(args.draft).read_text(encoding="utf-8", errors="ignore")

    source_words = content_tokens(source)
    draft_words = set(content_tokens(draft))
    unique_source = set(source_words)
    matched_unique = unique_source & draft_words

    if not unique_source:
        raise SystemExit("No source content words found after normalization.")

    ratio = len(matched_unique) / len(unique_source)
    lower = args.target - args.tolerance
    upper = args.target + args.tolerance
    status = "PASS" if lower <= ratio <= upper else "ADJUST"

    print(f"Unique source content words: {len(unique_source)}")
    print(f"Matched unique source words in draft: {len(matched_unique)}")
    print(f"Retention: {ratio:.1%}")
    print(f"Target: {args.target:.0%} +/- {args.tolerance:.0%}")
    print(f"Status: {status}")

    if status != "PASS":
        if ratio < lower:
            print("Recommendation: Restore more distinctive source phrases and nouns before adding new copy.")
        else:
            print("Recommendation: Replace repeated source terms with natural equivalents or remove duplicated passages.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
