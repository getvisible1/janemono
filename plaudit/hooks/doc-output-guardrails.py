#!/usr/bin/env python3
"""Fail delivery when client-facing doc output leaks internal phrasing or generic extraction CTAs."""

import argparse
import pathlib
import sys

sys.stdout.reconfigure(encoding='utf-8')

BANNED_PATTERNS = {
    "generic_slack_cta": [
        "message @[REDACTED_NAME] on slack",
        "ask [REDACTED_NAME] on slack",
        "on request via slack",
    ],
    "internal_llm_phrasing": [
        "llm-generated",
        "llm generated",
        "keyword-first h1",
        "keyword-first",
        "openai api",
        "gpt-4",
        "gpt-5",
    ],
    "generic_internal_link_fallback": [
        "no safe exact in-content match was found",
        "no safe exact body-text match",
        "add a body sentence that naturally introduces",
        "pagerank math selected",
        "pageRank math says this page should pass more contextual equity".lower(),
    ],
}

REQUIRED_SIGNAL = "type exactly: `@[REDACTED_NAME]"


def main() -> int:
    parser = argparse.ArgumentParser(description="Block generic/internal doc phrasing before delivery")
    parser.add_argument("file", help="Generated markdown file")
    parser.add_argument("--audit-id", help="Audit id for reporting")
    args = parser.parse_args()

    text = pathlib.Path(args.file).read_text(encoding="utf-8", errors="ignore")
    lowered = text.lower()
    failures: list[str] = []

    for group, patterns in BANNED_PATTERNS.items():
        for pattern in patterns:
            if pattern in lowered:
                failures.append(f"{group}: found banned phrase '{pattern}'")

    if "showing " in lowered and REQUIRED_SIGNAL not in lowered:
        failures.append("truncation-prompt: doc contains truncated sections but no exact 'Type exactly:' extraction prompt")

    if failures:
        audit_label = f" for audit {args.audit_id}" if args.audit_id else ""
        print(f"FAIL doc-output-guardrails{audit_label}")
        for item in failures:
            print(f"- {item}")
        return 1

    print(f"PASS doc-output-guardrails{' for audit ' + args.audit_id if args.audit_id else ''}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
