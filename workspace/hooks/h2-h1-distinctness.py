#!/usr/bin/env python3
"""Block H2 rewrite payloads that merely restate the page H1/title.

H1 = primary page topic. H2s should subdivide that topic into specific
sections (investigations, accusations, penalties, applications, hearings,
reinstatement, etc.), not echo the H1 with "attorney/lawyer" removed.
"""
from __future__ import annotations

import argparse
import re
import sqlite3
import sys
from difflib import SequenceMatcher
from pathlib import Path
from typing import Iterable, List

LEGAL_SUFFIX_WORDS = {
    "attorney", "attorneys", "lawyer", "lawyers", "law", "legal", "firm",
    "california", "ca", "unlock", "defense", "defence", "defending",
    "license", "licenses", "licensing", "professional", "professionals",
    "service", "services",
}

SUBTOPIC_WORDS = {
    "accusation", "accusations", "complaint", "complaints", "investigation",
    "investigations", "investigator", "interview", "interviews", "discipline",
    "disciplinary", "penalty", "penalties", "reinstatement", "petition",
    "reduction", "hearing", "hearings", "application", "applications",
    "denial", "denials", "statement", "statements", "issue", "issues",
    "board", "bureau", "department", "commission", "deadline", "deadlines",
    "violation", "violations", "conviction", "convictions", "criminal",
    "probation", "enforcement", "process", "risk", "risks", "threaten",
    "threatens", "threatened", "complaints", "citations", "charges",
    "revoke", "revocation", "suspension", "appeal", "appeals",
}


def words(text: str) -> List[str]:
    text = (text or "").lower().replace("�", "'").replace("’", "'")
    return re.findall(r"[a-z0-9]+", text)


def normalized_tokens(text: str, *, drop_suffix: bool = True) -> List[str]:
    toks = words(text)
    if drop_suffix:
        toks = [t for t in toks if t not in LEGAL_SUFFIX_WORDS and len(t) > 2]
    return toks


def normalized_text(text: str) -> str:
    return " ".join(normalized_tokens(text, drop_suffix=False))


def has_subtopic(text: str) -> bool:
    return bool(set(words(text)) & SUBTOPIC_WORDS)


def parse_h2s(text: str | None) -> List[str]:
    if not text:
        return []
    out: List[str] = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        line = re.sub(r"^[-*]\s*", "", line)
        line = re.sub(r"^#+\s*", "", line)
        line = re.sub(r"^H2\s*:\s*", "", line, flags=re.I)
        line = line.strip().strip('"')
        if line:
            out.append(line)
    return out


def too_close_to_h1(h2: str, h1: str, title: str = "") -> str | None:
    candidates = [c for c in (h1, title) if c]
    if not h2 or not candidates:
        return None
    h2_norm = normalized_text(h2)
    for candidate in candidates:
        cand_norm = normalized_text(candidate)
        if not cand_norm:
            continue
        ratio = SequenceMatcher(None, h2_norm, cand_norm).ratio()
        # Direct echo: H2 is basically the H1/title with legal suffix words removed.
        if ratio >= 0.86:
            return f"string similarity {ratio:.2f} to H1/title"

        h2_core = set(normalized_tokens(h2))
        cand_core = set(normalized_tokens(candidate))
        if h2_core and cand_core:
            overlap = len(h2_core & cand_core) / max(1, min(len(h2_core), len(cand_core)))
            # If the only meaningful words are the same entity/topic words and no
            # subtopic is introduced, the H2 is just a disguised H1 repeat.
            if overlap >= 0.80 and not has_subtopic(h2):
                return f"core topic overlap {overlap:.2f} without subtopic modifier"
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--audit-id", type=int, required=True)
    ap.add_argument("--db", default="data/rankings.db")
    ap.add_argument("--limit", type=int, default=200)
    args = ap.parse_args()

    db = Path(args.db)
    if not db.exists():
        print(f"ERROR: DB not found: {db}", file=sys.stderr)
        return 2

    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        """
        SELECT ia.id, ia.page_url, ia.suggested_text, cp.h1, cp.title
        FROM implementation_actions ia
        LEFT JOIN crawl_pages cp
          ON cp.audit_id = ia.audit_id
         AND (cp.url = ia.page_url OR cp.normalized_url = ia.page_url)
        WHERE ia.audit_id = ?
          AND ia.action_family = 'h2_rewrite'
          AND COALESCE(ia.status, '') NOT IN ('suppressed', 'rejected')
        ORDER BY ia.page_url, ia.id
        """,
        (args.audit_id,),
    ).fetchall()

    violations = []
    for row in rows:
        h1 = row["h1"] or row["title"] or ""
        title = row["title"] or ""
        for h2 in parse_h2s(row["suggested_text"]):
            reason = too_close_to_h1(h2, h1, title)
            if reason:
                violations.append((row["id"], row["page_url"], h1, h2, reason))
                if len(violations) >= args.limit:
                    break
        if len(violations) >= args.limit:
            break

    if violations:
        print("FAIL: H2/H1 distinctness gate found H2 recommendations that restate the H1/title.")
        print("Rule: H2s must subdivide/support the H1 with a specific subtopic, not repeat the page keyword.")
        for action_id, url, h1, h2, reason in violations:
            print(f"- implementation_actions:{action_id} {url}")
            print(f"  H1/title: {h1}")
            print(f"  H2: {h2}")
            print(f"  Reason: {reason}")
        return 1

    print(f"PASS: H2/H1 distinctness gate passed for audit {args.audit_id} ({len(rows)} h2_rewrite actions checked).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
