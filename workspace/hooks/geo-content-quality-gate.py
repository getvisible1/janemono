#!/usr/bin/env python3
"""
GEO Content Quality Gate
========================
Checks implementation-guide content recommendations for AI-answer readability
and source-risk before delivery.

This is a lightweight gate, not a full CORE-EEAT scorer. It blocks:
1. Generated ADD/REPLACE/SUGGESTED copy with unsupported claim language.
2. Substantial content rewrite blocks that are mostly not self-contained,
   answer-first, process-oriented, or problem/solution-oriented.

Run:
  python hooks/geo-content-quality-gate.py --file guide.md [--audit-id 37]

Exit code 0 = PASS, 1 = FAIL
"""
from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")


CONTENT_LABELS = (
    "OPENING REPLACE WITH:",
    "BODY REPLACE WITH:",
    "PARAGRAPH REPLACE WITH:",
    "FAQ REPLACE WITH:",
    "ADD:",
    "REPLACE:",
    "REPLACE WITH:",
    "SUGGESTED:",
    "NEW:",
)
STOP_LABELS = (
    "FIND:",
    "CURRENT:",
    "CURRENT TEXT:",
    "WHY:",
    "WHAT:",
    "WHERE:",
    "HOW:",
    "IMPLEMENTATION:",
    "DB ID:",
)

SKIP_BLOCK_HINTS = (
    "meta description",
    "title tag",
    "h1:",
    "h2:",
    "internal link",
    "anchor text",
    "link to:",
    "url:",
)

UNSUPPORTED_CLAIM_PATTERNS = [
    (r"\bguarantee(?:d|s)?\b", "guarantee language needs explicit source/support"),
    (r"\b100%\b", "absolute percentage claim needs explicit source/support"),
    (r"\bzero risk\b|\brisk-free\b", "risk-free claim needs explicit source/support"),
    (r"\bensure(?:s|d)?\b", "ensure/ensures claim is usually too absolute"),
    (r"\bproven\b", "proven claim needs explicit source/support"),
    (r"\bclinically proven\b|\bscientifically proven\b", "scientific proof claim needs source support"),
    (r"\b#\s*1\b|\bnumber one\b|\bbest\b", "best/#1 claim needs explicit source/support"),
    (r"\bcure(?:s|d)?\b|\btreat(?:s|ed)? disease\b", "medical/disease claim needs explicit source/support"),
    (r"\beliminate(?:s|d)? (?:all )?(?:risk|risks|problems|issues)\b", "absolute elimination claim needs source support"),
    (r"\bpermanent(?:ly)?\b", "permanence claim needs explicit source/support"),
]

DIRECT_ANSWER_PATTERNS = [
    r"\b[A-Z][A-Za-z0-9 &'/.-]{2,80}\s+(?:is|are|means|refers to)\b",
    r"\b(?:provides|offers|helps|removes|reduces|addresses|protects|supports|prepares|repairs|installs|replaces)\b",
    r"\b(?:first|next|then|finally|step\s+\d+|the process)\b",
    r"\b(?:problem|issue|symptom|cause|solution|when|why|how)\b",
]


@dataclass
class Block:
    label: str
    line: int
    text: str


def clean_generated_text(text: str) -> str:
    text = re.sub(r"^>\s*", "", text, flags=re.MULTILINE)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def extract_blocks(content: str) -> list[Block]:
    blocks: list[Block] = []
    lines = content.splitlines()
    current_label: str | None = None
    current_start = 0
    current_lines: list[str] = []

    def flush() -> None:
        nonlocal current_label, current_start, current_lines
        if current_label and current_lines:
            text = clean_generated_text("\n".join(current_lines))
            if len(text) >= 30:
                blocks.append(Block(current_label, current_start, text))
        current_label = None
        current_start = 0
        current_lines = []

    for idx, raw in enumerate(lines, 1):
        stripped = raw.strip()
        normalized = re.sub(r"^>\s*", "", stripped)
        normalized = re.sub(r"^\s*[-*]\s+", "", normalized)
        normalized = normalized.replace("**", "").strip()
        upper = normalized.upper()

        matched_label = next((label for label in CONTENT_LABELS if upper.startswith(label)), None)
        if matched_label:
            flush()
            current_label = matched_label.rstrip(":")
            current_start = idx
            remainder = normalized[len(matched_label) :].strip()
            current_lines = [remainder] if remainder else []
            continue

        if upper.startswith(STOP_LABELS) or stripped.startswith("#"):
            flush()
            continue

        if current_label:
            current_lines.append(raw)

    flush()
    return blocks


def is_substantial_content_block(block: Block) -> bool:
    text = block.text.strip()
    lower = text.lower()
    if re.search(r"\(\s*\d+\s*chars?\s*\)\s*$", lower) and len(text.split()) < 35:
        return False
    if len(text.split()) < 18:
        return False
    if any(hint in lower[:120] for hint in SKIP_BLOCK_HINTS):
        return False
    if re.fullmatch(r"https?://\S+|\S+\s*->\s*\S+", text):
        return False
    return True


def has_direct_answer_signal(text: str) -> bool:
    if len(text.split()) < 12:
        return False
    return any(re.search(pattern, text, re.IGNORECASE) for pattern in DIRECT_ANSWER_PATTERNS)


def unsupported_claims(block: Block) -> list[str]:
    found: list[str] = []
    for pattern, message in UNSUPPORTED_CLAIM_PATTERNS:
        if re.search(pattern, block.text, re.IGNORECASE):
            found.append(message)
    return found


def run_gate(path: Path, audit_id: str | None = None) -> int:
    content = path.read_text(encoding="utf-8")
    blocks = extract_blocks(content)
    substantial = [b for b in blocks if is_substantial_content_block(b)]

    issues: list[str] = []

    for block in substantial:
        for claim_issue in unsupported_claims(block):
            preview = block.text[:140] + ("..." if len(block.text) > 140 else "")
            issues.append(f"Line {block.line} [{block.label}]: {claim_issue}\n    {preview}")

    if substantial:
        answer_ready = [b for b in substantial if has_direct_answer_signal(b.text)]
        ratio = len(answer_ready) / len(substantial)
        if len(substantial) >= 3 and ratio < 0.70:
            weak = [b for b in substantial if b not in answer_ready][:5]
            issues.append(
                f"Only {len(answer_ready)}/{len(substantial)} substantial generated content blocks "
                "read as self-contained direct-answer/process/problem-solution copy. "
                "Target is at least 70%."
            )
            for block in weak:
                preview = block.text[:140] + ("..." if len(block.text) > 140 else "")
                issues.append(f"Line {block.line} [{block.label}]: weak GEO/direct-answer structure\n    {preview}")

    label = f" audit {audit_id}" if audit_id else ""
    if issues:
        print(f"FAIL: GEO/content-quality gate found {len(issues)} issue(s){label}.")
        print("")
        for issue in issues:
            print(f"- {issue}")
        print("")
        print("FIX: Make content recommendations answer-first, quotable, and source-safe. "
              "Remove absolute claims unless backed by crawl/source data.")
        return 1

    if not substantial:
        print(f"PASS: No substantial generated content blocks found{label}; GEO gate not applicable.")
    else:
        ready = sum(1 for b in substantial if has_direct_answer_signal(b.text))
        print(
            f"PASS: GEO/content-quality gate checked {len(substantial)} substantial content block(s){label}; "
            f"{ready} are citation/direct-answer ready and no unsupported claim language was found."
        )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="GEO/content quality gate for implementation guides")
    parser.add_argument("--file", required=True, help="Implementation guide markdown file")
    parser.add_argument("--audit-id", default=None, help="Optional audit id for reporting")
    args = parser.parse_args()

    path = Path(args.file)
    if not path.exists():
        print(f"ERROR: File not found: {path}")
        return 1
    return run_gate(path, args.audit_id)


if __name__ == "__main__":
    sys.exit(main())
