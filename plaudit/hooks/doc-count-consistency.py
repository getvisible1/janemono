#!/usr/bin/env python3
"""Ensure document header counts match emitted page sections."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")


def main() -> int:
    p = argparse.ArgumentParser(description="Check rendered doc page counts")
    p.add_argument("--file", required=True)
    p.add_argument("--audit-id", required=True)
    args = p.parse_args()
    text = Path(args.file).read_text(encoding="utf-8", errors="ignore")
    match = re.search(r"\*\*Pages Analyzed:\*\*\s*(\d+)", text)
    claimed = int(match.group(1)) if match else None
    part_b = text.split("# PART B: PER-PAGE SECTIONS", 1)[1] if "# PART B: PER-PAGE SECTIONS" in text else ""
    emitted = 0
    sections = re.split(r"(?=^##\s+)", part_b, flags=re.M)
    for section in sections:
        if not re.match(r"^##\s+(?:https?://|/)", section, flags=re.M):
            continue
        if "### Section 1:" in section:
            emitted += 1
    if emitted == 0:
        emitted = len(re.findall(r"^URL:\s+https?://", part_b, flags=re.M))
    print(f"[DOC-COUNT-CONSISTENCY] Audit {args.audit_id}")
    print(f"  Claimed pages analyzed: {claimed}")
    print(f"  Emitted page sections: {emitted}")
    if claimed is None:
        print("  FAIL: document header is missing Pages Analyzed.")
        return 1
    if claimed != emitted:
        print("  FAIL: Pages Analyzed does not match emitted per-page sections.")
        return 1
    print("  PASS: header page count matches emitted sections.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
