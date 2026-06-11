#!/usr/bin/env python3
"""Phase 0 intake questionnaire for Lobster audits."""
from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path


def split_csv(value: str) -> list[str]:
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


def truthy(value: str) -> bool:
    return str(value or "").strip().lower() in {"1", "true", "yes", "y", "confirmed", "ok"}


def build_packet(args: argparse.Namespace) -> dict:
    allow_generic = truthy(args.allow_generic_client_context)
    fields = {
        "audit_id": args.audit_id,
        "campaign_id": args.campaign_id,
        "domain": args.domain,
        "client_name": args.client_name,
        "client_key": args.client_key,
        "brand": args.brand,
        "location": args.location,
        "service_area": args.service_area,
        "service_terms": split_csv(args.service_terms),
        "industry": args.industry,
        "competitors": split_csv(args.competitors),
        "objectives": split_csv(args.objectives.replace(";", ",")),
        "priority_pages": split_csv(args.priority_pages),
        "exclusions": split_csv(args.exclusions),
        "cms_status": args.cms_status,
        "shopify_audit": args.shopify_audit,
        "allow_generic_client_context": allow_generic,
    }

    missing: list[str] = []
    for key in ("audit_id", "campaign_id", "domain", "client_name", "client_key", "brand"):
        if not str(fields[key] or "").strip():
            missing.append(key)
    if not allow_generic:
        if not str(fields["location"] or "").strip():
            missing.append("location")
        if not fields["service_terms"]:
            missing.append("service_terms")
        if not str(fields["industry"] or "").strip() or str(fields["industry"]).strip().lower() == "general":
            missing.append("industry")
    if str(fields["shopify_audit"]).strip().lower() in {"", "ask", "unknown"}:
        missing.append("shopify_audit true/false")

    questions = [
        "Client/domain?",
        "Agency Analytics campaign ID?",
        "Client key for GSC/GA4 pulls?",
        "Canonical brand name?",
        "Primary location and service area, if relevant?",
        "Core service/product terms?",
        "Specific industry/vertical?",
        "Known competitors?",
        "Primary business objectives for this audit? Examples: local_store_traffic, ecommerce_sales, lead_generation, appointment_booking.",
        "Priority pages or sections?",
        "Exclusions?",
        "CMS/WordPress/Shopify access or implementation status?",
        "Is this Shopify/ecommerce? true or false?",
    ]

    return {
        "created_at": datetime.now(UTC).replace(microsecond=0).isoformat(),
        "status": "pending_confirmation",
        "fields": fields,
        "missing_or_unconfirmed": missing,
        "questions": questions,
        "rerun_instruction": (
            "Confirm the packet, fill missing fields, then rerun Lobster with "
            "audit_intake_confirmed=true before live GSC/GA4 pulls."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Build and validate a Lobster Phase 0 intake packet")
    parser.add_argument("--audit-id", required=True)
    parser.add_argument("--campaign-id", required=True)
    parser.add_argument("--domain", required=True)
    parser.add_argument("--client-name", required=True)
    parser.add_argument("--client-key", required=True)
    parser.add_argument("--brand", required=True)
    parser.add_argument("--location", default="")
    parser.add_argument("--service-area", default="")
    parser.add_argument("--service-terms", default="")
    parser.add_argument("--industry", default="general")
    parser.add_argument("--competitors", default="")
    parser.add_argument("--objectives", default="")
    parser.add_argument("--priority-pages", default="")
    parser.add_argument("--exclusions", default="")
    parser.add_argument("--cms-status", default="")
    parser.add_argument("--shopify-audit", default="ask")
    parser.add_argument("--allow-generic-client-context", default="false")
    parser.add_argument("--confirmed", default="false")
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    packet = build_packet(args)
    confirmed = truthy(args.confirmed)
    if confirmed and not packet["missing_or_unconfirmed"]:
        packet["status"] = "ok"
    elif confirmed:
        packet["status"] = "blocked_missing_fields"
    else:
        packet["status"] = "blocked_needs_confirmation"

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(packet, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps({
        "status": packet["status"],
        "audit_id": args.audit_id,
        "domain": args.domain,
        "intake_packet": str(output),
        "missing_or_unconfirmed": packet["missing_or_unconfirmed"],
        "message": (
            "Audit intake confirmed. Lobster may continue to live access checks."
            if packet["status"] == "ok"
            else "Audit intake is not confirmed. Review/fill the intake packet before live data pulls."
        ),
    }, ensure_ascii=False, indent=2))
    return 0 if packet["status"] == "ok" else 2


if __name__ == "__main__":
    raise SystemExit(main())
