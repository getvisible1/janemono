#!/usr/bin/env python3
"""Source-layer confusion sweep for audit pipelines.

This gate looks for rows that can confuse one client/page/industry with another
before the recommendation renderer ever sees them.
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

WORKSPACE = Path(__file__).resolve().parent.parent
if str(WORKSPACE / "tools") not in sys.path:
    sys.path.insert(0, str(WORKSPACE / "tools"))

from industry_validator import resolve_industry_for_audit, validate_content_mismatch  # noqa: E402


NON_RENDERABLE_STATUSES = {
    "qa_suppressed",
    "quarantined",
    "rejected",
    "superseded",
    "archived",
    "inactive",
}

TEXT_FIELDS = {
    "implementation_actions": [
        "title",
        "current_text",
        "suggested_text",
        "find_text",
        "replace_text",
        "placement",
        "anchor_text",
        "reason_why",
        "source_signals_json",
    ],
    "semantic_rewrite_briefs": [
        "primary_entity",
        "page_role",
        "page_archetype",
        "differentiator",
        "planned_triples_json",
        "opening_brand_triple_json",
        "title_suggestion",
        "meta_suggestion",
        "h1_suggestion",
        "h2_sections_json",
        "h3_sections_by_h2_json",
        "notes_json",
    ],
    "content_rewrites": ["current_content", "suggested_content", "reasoning", "section"],
    "recommendations": ["title", "details", "find_text", "replace_text", "category", "subcategory"],
}

TARGET_SENSITIVE_FAMILIES = {
    "title_rewrite",
    "title_tag",
    "meta_rewrite",
    "h1_rewrite",
    "h2_rewrite",
    "opening_paragraph_rewrite",
    "semantic_triple_add",
    "content_update_plan",
    "body_rewrite",
}

PROTECTED_MODULE_TERMS = {
    "testimonial",
    "testimonials",
    "reviews",
    "patient review",
    "client review",
    "customer review",
    "google review",
    "review section",
    "star rating",
    "happy customers",
    "words from our",
    "what our patients say",
    "what our clients say",
    "gallery",
    "before and after",
    "contact form",
    "request form",
    "submission form",
    "footer",
    "navigation",
}


@dataclass
class Issue:
    severity: str
    issue_type: str
    table: str
    row_id: int | str
    field: str
    message: str
    sample: str = ""
    page_url: str = ""


def norm_text(value: str | None) -> str:
    value = (value or "").lower()
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def contains_normalized_phrase(normalized_text: str, normalized_phrase: str) -> bool:
    if not normalized_text or not normalized_phrase:
        return False
    return f" {normalized_phrase} " in f" {normalized_text} "


def intent_tokens(value: str) -> set[str]:
    stopwords = {
        "a",
        "an",
        "and",
        "ca",
        "county",
        "for",
        "in",
        "los",
        "near",
        "of",
        "orange",
        "the",
        "to",
        "with",
    }
    return {token for token in norm_text(value).split() if len(token) > 2 and token not in stopwords}


def keyword_intent_mismatch(source_target: str, selected_target: str) -> bool:
    if not source_target or not selected_target:
        return False
    if contains_normalized_phrase(source_target, selected_target) or contains_normalized_phrase(selected_target, source_target):
        return False
    source_tokens = intent_tokens(source_target)
    selected_tokens = intent_tokens(selected_target)
    if not source_tokens or not selected_tokens:
        return False
    return not bool(source_tokens & selected_tokens)


def normalize_url(url: str | None) -> str:
    value = (url or "").strip().rstrip("/")
    if not value:
        return ""
    parsed = urlparse(value if "://" in value else f"https://{value}")
    host = parsed.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    path = re.sub(r"/{2,}", "/", parsed.path or "/").rstrip("/")
    return f"{host}{path}".lower()


def row_status(row: sqlite3.Row) -> str:
    keys = set(row.keys())
    return str(row["status"] if "status" in keys else "planned").strip().lower()


def is_renderable(row: sqlite3.Row) -> bool:
    return row_status(row) not in NON_RENDERABLE_STATUSES


def table_columns(conn: sqlite3.Connection, table: str) -> set[str]:
    try:
        return {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
    except sqlite3.Error:
        return set()


def table_exists(conn: sqlite3.Connection, table: str) -> bool:
    return bool(conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone())


def audit_context(conn: sqlite3.Connection, audit_id: int) -> dict[str, Any]:
    row = conn.execute(
        """
        SELECT a.id, a.campaign_id, c.name AS client_name, c.domain, c.industry,
               c.business_type, c.business_description, c.key_services
        FROM audits a
        LEFT JOIN clients c ON c.campaign_id = a.campaign_id
        WHERE a.id = ?
        """,
        (audit_id,),
    ).fetchone()
    if not row:
        return {"audit_id": audit_id}
    return dict(row)


def client_allowed_terms(ctx: dict[str, Any], explicit_brand: str = "") -> set[str]:
    terms = {
        norm_text(explicit_brand),
        norm_text(ctx.get("client_name")),
        norm_text(ctx.get("domain")),
        norm_text((ctx.get("domain") or "").replace(".", " ")),
    }
    return {term for term in terms if term and len(term) >= 4}


def foreign_client_terms(conn: sqlite3.Connection, ctx: dict[str, Any], allowed: set[str]) -> list[tuple[str, str]]:
    if not table_exists(conn, "clients"):
        return []
    current_campaign = ctx.get("campaign_id")
    rows = conn.execute(
        "SELECT campaign_id, name, domain FROM clients WHERE campaign_id IS NULL OR campaign_id != ?",
        (current_campaign,),
    ).fetchall()
    terms: list[tuple[str, str]] = []
    generic = {
        "law",
        "legal",
        "center",
        "health",
        "medical",
        "clinic",
        "repair",
        "services",
        "group",
        "inc",
        "llc",
    }
    for row in rows:
        for raw in (row["name"], row["domain"], (row["domain"] or "").replace(".", " ")):
            term = norm_text(raw)
            if not term or term in allowed:
                continue
            words = set(term.split())
            if len(term) < 6 or words <= generic:
                continue
            if len(words) == 1 and next(iter(words)) in generic:
                continue
            terms.append((term, f"{row['name'] or ''} {row['domain'] or ''}".strip()))
    # Longest first avoids weaker brand fragments taking precedence in reports.
    return sorted(set(terms), key=lambda item: (-len(item[0]), item[0]))


def selected_keyword_targets(conn: sqlite3.Connection, audit_id: int) -> dict[str, str]:
    if not table_exists(conn, "page_keyword_targets"):
        return {}
    targets: dict[str, str] = {}
    for row in conn.execute(
        "SELECT page_url, primary_keyword_target FROM page_keyword_targets WHERE audit_id=?",
        (audit_id,),
    ):
        targets[normalize_url(row["page_url"])] = norm_text(row["primary_keyword_target"])
    return targets


def active_rows(conn: sqlite3.Connection, table: str, audit_id: int) -> list[sqlite3.Row]:
    if not table_exists(conn, table):
        return []
    cols = table_columns(conn, table)
    if "audit_id" not in cols:
        return []
    rows = conn.execute(f"SELECT * FROM {table} WHERE audit_id=?", (audit_id,)).fetchall()
    return [row for row in rows if is_renderable(row)]


def add_text_issues(
    issues: list[Issue],
    *,
    table: str,
    row: sqlite3.Row,
    field: str,
    text: str,
    industry: str,
    foreign_terms: list[tuple[str, str]],
    page_url: str,
) -> None:
    if not text:
        return
    ok, violations = validate_content_mismatch(text, industry)
    for violation in violations[:4]:
        issues.append(
            Issue(
                "blocker",
                "cross_industry_language",
                table,
                row["id"] if "id" in row.keys() else "?",
                field,
                violation,
                text[:220],
                page_url,
            )
        )

    normalized = norm_text(text)
    for term, label in foreign_terms:
        if term and term in normalized:
            issues.append(
                Issue(
                    "blocker",
                    "foreign_client_reference",
                    table,
                    row["id"] if "id" in row.keys() else "?",
                    field,
                    f"Contains foreign client/entity term: {label}",
                    text[:220],
                    page_url,
                )
            )
            break


def scan_protected_modules(issues: list[Issue], table: str, row: sqlite3.Row, page_url: str) -> None:
    if table != "implementation_actions":
        return
    action_family = str(row["action_family"] if "action_family" in row.keys() else "" or "").lower()
    if not action_family:
        return
    if action_family in {"internal_link_add", "semantic_triple_add", "content_update_plan", "body_rewrite", "opening_paragraph_rewrite"}:
        for field in ("find_text", "current_text", "placement"):
            if field not in row.keys():
                continue
            text = str(row[field] or "")
            normalized = norm_text(text)
            if any(contains_normalized_phrase(normalized, norm_text(term)) for term in PROTECTED_MODULE_TERMS):
                issues.append(
                    Issue(
                        "blocker",
                        "protected_module_edit_surface",
                        table,
                        row["id"],
                        field,
                        "Renderable action appears to use a protected/template module as editable source copy.",
                        text[:220],
                        page_url,
                    )
                )
                return


def scan_keyword_source_mismatch(
    issues: list[Issue],
    row: sqlite3.Row,
    page_url: str,
    targets: dict[str, str],
) -> None:
    if "action_family" not in row.keys() or "source_signals_json" not in row.keys():
        return
    family = str(row["action_family"] or "").lower()
    if family not in TARGET_SENSITIVE_FAMILIES:
        return
    selected = targets.get(normalize_url(page_url))
    if not selected:
        return
    raw = row["source_signals_json"] or ""
    try:
        data = json.loads(raw) if isinstance(raw, str) else raw
    except Exception:
        return
    if not isinstance(data, dict):
        return
    source_target = norm_text(data.get("primary_keyword_target"))
    if not source_target:
        source_target = norm_text(data.get("approved_h1_direction"))
    if source_target and selected and keyword_intent_mismatch(source_target, selected):
        issues.append(
            Issue(
                "blocker",
                "keyword_target_source_mismatch",
                "implementation_actions",
                row["id"],
                "source_signals_json.primary_keyword_target",
                f"Action source target '{source_target}' disagrees with selected page target '{selected}'.",
                raw[:220],
                page_url,
            )
        )


def scan_duplicate_renderable_actions(issues: list[Issue], rows: list[sqlite3.Row]) -> None:
    grouped: dict[tuple[str, str, str], list[sqlite3.Row]] = {}
    for row in rows:
        if "action_family" not in row.keys() or "page_url" not in row.keys():
            continue
        family = str(row["action_family"] or "").lower()
        if family not in {"title_rewrite", "meta_rewrite", "h1_rewrite", "h2_rewrite", "opening_paragraph_rewrite"}:
            continue
        selector = ""
        if family == "h2_rewrite":
            selector = norm_text(
                str(row["current_text"] if "current_text" in row.keys() else "")
                or str(row["find_text"] if "find_text" in row.keys() else "")
            )
            if not selector:
                continue
        key = (normalize_url(row["page_url"]), family, selector)
        grouped.setdefault(key, []).append(row)
    for (page_url, family, _selector), items in grouped.items():
        suggestions = {norm_text(row["suggested_text"] if "suggested_text" in row.keys() else "") for row in items}
        suggestions.discard("")
        if len(items) > 1 and len(suggestions) > 1:
            issues.append(
                Issue(
                    "blocker",
                    "conflicting_renderable_actions",
                    "implementation_actions",
                    ",".join(str(row["id"]) for row in items),
                    "suggested_text",
                    f"Multiple renderable {family} rows exist for the same page with different suggestions.",
                    "; ".join(str(row["suggested_text"] or "")[:90] for row in items if "suggested_text" in row.keys()),
                    page_url,
                )
            )


def scan_table(
    conn: sqlite3.Connection,
    *,
    table: str,
    audit_id: int,
    industry: str,
    foreign_terms: list[tuple[str, str]],
    targets: dict[str, str],
) -> tuple[list[Issue], list[sqlite3.Row]]:
    issues: list[Issue] = []
    rows = active_rows(conn, table, audit_id)
    cols = table_columns(conn, table)
    fields = [field for field in TEXT_FIELDS.get(table, []) if field in cols]
    for row in rows:
        page_url = ""
        for url_field in ("page_url", "url", "source_url"):
            if url_field in row.keys() and row[url_field]:
                page_url = str(row[url_field])
                break
        for field in fields:
            add_text_issues(
                issues,
                table=table,
                row=row,
                field=field,
                text=str(row[field] or ""),
                industry=industry,
                foreign_terms=foreign_terms,
                page_url=page_url,
            )
        if table == "implementation_actions":
            scan_protected_modules(issues, table, row, page_url)
            scan_keyword_source_mismatch(issues, row, page_url, targets)
    return issues, rows


def render_markdown(payload: dict[str, Any]) -> str:
    lines = [
        f"# Audit Confusion Sweep - audit {payload['audit_id']}",
        "",
        f"- Generated: {payload['generated_at_utc']}",
        f"- Stage: `{payload['stage']}`",
        f"- Industry: `{payload['industry']}`",
        f"- Status: **{payload['status']}**",
        f"- Blockers: {payload['blocker_count']}",
        f"- Warnings: {payload['warning_count']}",
        "",
    ]
    if payload["issues"]:
        lines.append("## Issues")
        lines.append("")
        for issue in payload["issues"][:100]:
            lines.append(f"- `{issue['severity']}` `{issue['issue_type']}` {issue['table']}:{issue['row_id']} `{issue['field']}`")
            if issue.get("page_url"):
                lines.append(f"  Page: `{issue['page_url']}`")
            lines.append(f"  Why: {issue['message']}")
            if issue.get("sample"):
                lines.append(f"  Sample: {issue['sample'][:220]}")
    else:
        lines.append("No confusion issues found.")
    lines.append("")
    return "\n".join(lines)


def run_sweep(args: argparse.Namespace) -> dict[str, Any]:
    db_path = Path(args.db)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        ctx = audit_context(conn, args.audit_id)
        industry = resolve_industry_for_audit(args.db, args.audit_id, explicit_industry=args.industry, crawl_path=args.crawl or None)
        allowed = client_allowed_terms(ctx, args.brand)
        foreign_terms = foreign_client_terms(conn, ctx, allowed)
        targets = selected_keyword_targets(conn, args.audit_id)

        issues: list[Issue] = []
        action_rows: list[sqlite3.Row] = []
        for table in TEXT_FIELDS:
            table_issues, rows = scan_table(
                conn,
                table=table,
                audit_id=args.audit_id,
                industry=industry,
                foreign_terms=foreign_terms,
                targets=targets,
            )
            issues.extend(table_issues)
            if table == "implementation_actions":
                action_rows = rows
        scan_duplicate_renderable_actions(issues, action_rows)

        blocker_count = sum(1 for issue in issues if issue.severity == "blocker")
        warning_count = sum(1 for issue in issues if issue.severity == "warning")
        payload = {
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "audit_id": args.audit_id,
            "stage": args.stage,
            "db": str(db_path),
            "industry": industry,
            "client": ctx,
            "status": "PASS" if blocker_count == 0 else "FAIL",
            "blocker_count": blocker_count,
            "warning_count": warning_count,
            "issues": [asdict(issue) for issue in issues],
        }
        return payload
    finally:
        conn.close()


def write_outputs(payload: dict[str, Any], output: str) -> tuple[Path, Path]:
    out = Path(output)
    if out.suffix.lower() == ".json":
        json_path = out
        md_path = out.with_suffix(".md")
    else:
        json_path = out.with_suffix(".json")
        md_path = out.with_suffix(".md")
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    md_path.write_text(render_markdown(payload), encoding="utf-8")
    return json_path, md_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Fail on client/page/industry confusion before audit suggestions render")
    parser.add_argument("--audit-id", type=int, required=True)
    parser.add_argument("--db", default="data/rankings.db")
    parser.add_argument("--stage", choices=["pre-suggestion", "generated-source", "pre-delivery"], default="generated-source")
    parser.add_argument("--industry", default="")
    parser.add_argument("--brand", default="")
    parser.add_argument("--crawl", default="")
    parser.add_argument("--output", default="")
    parser.add_argument("--warn-only", action="store_true")
    args = parser.parse_args()

    payload = run_sweep(args)
    if args.output:
        json_path, md_path = write_outputs(payload, args.output)
        print(f"Wrote confusion sweep JSON: {json_path}")
        print(f"Wrote confusion sweep report: {md_path}")

    print(f"Audit confusion sweep stage={payload['stage']} industry={payload['industry']} status={payload['status']}")
    print(f"Blockers: {payload['blocker_count']} | Warnings: {payload['warning_count']}")
    for issue in payload["issues"][:25]:
        print(f"- {issue['severity']} {issue['issue_type']} {issue['table']}:{issue['row_id']} {issue['field']} - {issue['message']}")

    if payload["blocker_count"] and not args.warn_only:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
