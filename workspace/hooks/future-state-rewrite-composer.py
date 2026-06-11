#!/usr/bin/env python3
"""Block doc generation when source rewrite rows are not one future page state."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

from future_state_page_composer import check_audit  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate source-layer future-state rewrite composition")
    parser.add_argument("--audit-id", type=int, required=True)
    parser.add_argument("--db", default="data/rankings.db")
    args = parser.parse_args()

    result = check_audit(args.audit_id, args.db)
    print(f"[FUTURE-STATE-REWRITE-COMPOSER] Audit {args.audit_id}")
    print(f"  Future-state items: {len(result.items)}")
    print(f"  Source merges/warnings: {len(result.warnings)}")
    print(f"  Failures: {len(result.failures)}")

    if result.warnings:
        for warning in result.warnings[:20]:
            print(f"  WARN: {warning}")
        if len(result.warnings) > 20:
            print(f"  ... {len(result.warnings) - 20} more warnings")

    if result.failures:
        print("\nFAILURES:")
        for failure in result.failures[:60]:
            print(f"  FAIL: {failure}")
        if len(result.failures) > 60:
            print(f"  ... {len(result.failures) - 60} more")
        print("\nFIX: Regenerate or merge rewrite rows at the source layer so every page has one cumulative future state before rendering.")
        return 1

    print("\nPASS: source rewrite rows compose into one future-state page model")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
