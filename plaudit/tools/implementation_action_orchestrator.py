#!/usr/bin/env python3
"""Implementation Action Orchestrator — Phase 1.

Collects signals from audit data via adapters, normalizes them into
implementation actions, and writes them to the implementation_actions table.

Usage:
    # Dry run (default) — plan only, no DB writes
    python tools/implementation_action_orchestrator.py --audit-id 34

    # Execute — write bounded set of actions
    python tools/implementation_action_orchestrator.py --audit-id 34 --execute

    # With preset and limits
    python tools/implementation_action_orchestrator.py --audit-id 37 \\
        --site-preset law_firm --budget-mode standard --max-pages 10

    # Minimal smoke test
    python tools/implementation_action_orchestrator.py --audit-id 34 \\
        --site-preset minimal_test --execute
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")

# Add parent dir to path for imports
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from implementation_framework.signal_models import (
    ActionFamily, RunPlan, ScopeMode,
)
from implementation_framework.signal_registry import get_registry
from implementation_framework.adapters import register_all_adapters
from implementation_framework.eligibility import EligibilityFilter
from implementation_framework.scope_planner import ScopePlanner, PHASE1_ACTION_FAMILIES
from implementation_framework.budget_controller import BudgetController
from implementation_framework.normalizer import Normalizer
from implementation_framework.conflict_resolver import ConflictResolver
from implementation_framework.deduper import Deduper
from implementation_framework.generator import Generator
from implementation_framework.semantic_enricher import SemanticEnricher
from implementation_framework.context_populator import ContextPopulator
from implementation_framework.output_writer import OutputWriter, bootstrap_db
from implementation_framework.url_utils import normalize_url


def collapse_family_duplicates(actions):
    """Keep the strongest action per page_url + action_family within a run."""
    if not actions:
        return actions

    def score(action):
        suggestion = (action.suggested_text or "").strip()
        score_val = int((action.confidence or 0) * 100)
        if suggestion and not suggestion.startswith("[PHASE2:"):
            score_val += 1000
        if action.current_text:
            score_val += 100
        if action.action_type == "existing_rewrite":
            score_val += 10
        return score_val

    best = {}
    for action in actions:
        key = (normalize_url(action.page_url), action.action_family)
        current = best.get(key)
        if current is None or score(action) > score(current):
            best[key] = action
    return list(best.values())


def canonicalize_action_urls(actions):
    """Normalize URL fields so www/non-www variants collapse to one page."""
    def canon(url):
        if not url:
            return url
        cleaned = normalize_url(url).replace("://www.", "://")
        if cleaned.endswith('/') and len(cleaned) > len('[URL_REDACTED]'):
            cleaned = cleaned.rstrip('/')
        return cleaned

    for action in actions:
        action.page_url = canon(action.page_url)
        action.source_url = canon(action.source_url)
        action.target_url = canon(action.target_url)
    return actions


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Implementation Action Orchestrator — Phase 1"
    )
    p.add_argument("--audit-id", type=int, required=True)
    p.add_argument("--campaign-id", type=int, default=None)
    p.add_argument("--db", default="data/rankings.db")
    p.add_argument("--crawl", default=None, help="Path to crawl JSON (unused in Phase 1)")
    p.add_argument("--client", default=None, help="Client slug (informational)")
    p.add_argument("--site-preset", default=None,
                   choices=["law_firm", "ecommerce", "medical", "minimal_test"])
    p.add_argument("--scope-mode", default=None,
                   choices=["service_pages", "full_site", "homepage_only", "custom"])
    p.add_argument("--budget-mode", default=None,
                   choices=["minimal", "standard", "full", "custom"])
    p.add_argument("--rewrite-depth", default=None,
                   choices=["title_meta_only", "headings", "standard", "full"])
    p.add_argument("--max-pages", type=int, default=None)
    p.add_argument("--execute", action="store_true",
                   help="Actually write actions to DB (default is dry-run)")
    p.add_argument("--candidate-offset", type=int, default=0,
                   help="Skip this many eligible candidate URLs before applying max-pages; useful for batched runs")
    p.add_argument("--adapters", default=None,
                   help="Comma-separated adapter names to use (default: all available)")
    p.add_argument("--generation-provider", default="claude_cli",
                   choices=["claude_cli", "openai", "anthropic", "gemini"],
                   help="LLM provider for rewrite generation (default: claude_cli, with OpenAI fallback)")
    p.add_argument("--generation-model", default=None,
                   help="Model name for rewrite generation (default: provider default)")
    p.add_argument("--generation-base-url", default=None,
                   help="Custom base URL for OpenAI-compatible endpoints")
    p.add_argument("--rewrite-page-mode", default="auto",
                   choices=["auto", "homepage", "service_page"],
                   help="Prompt mode for rewrite generation: auto-detect per page, or force homepage/service-page rules")
    p.add_argument("--force-rewrite-regeneration", action="store_true",
                   help="Ignore existing suggested_text for rewrite families and regenerate them with the active LLM flow")
    return p.parse_args()


def load_campaign_id(db_path: str, audit_id: int) -> int | None:
    """Look up campaign_id from audits table."""
    try:
        conn = sqlite3.connect(db_path)
        row = conn.execute(
            "SELECT campaign_id FROM audits WHERE id=?", (audit_id,)
        ).fetchone()
        conn.close()
        return row[0] if row else None
    except Exception:
        return None


def run(args: argparse.Namespace) -> dict:
    db_path = args.db
    audit_id = args.audit_id
    dry_run = not args.execute

    # Bootstrap DB tables
    bootstrap_db(db_path)

    # Resolve campaign_id
    campaign_id = args.campaign_id or load_campaign_id(db_path, audit_id)

    # Register adapters
    register_all_adapters()
    registry = get_registry()

    # Build scope plan
    planner = ScopePlanner()
    plan = planner.build_plan(
        audit_id=audit_id,
        campaign_id=campaign_id,
        site_preset=args.site_preset,
        scope_mode=args.scope_mode,
        budget_mode=args.budget_mode,
        rewrite_depth=args.rewrite_depth,
        max_pages=args.max_pages,
        dry_run=dry_run,
    )

    # Validate plan
    errors = planner.validate_plan(plan)
    if errors:
        print(f"Plan validation errors: {errors}", file=sys.stderr)
        return {"tool": "implementation_action_orchestrator", "audit_id": audit_id,
                "status": "error", "errors": errors}

    # Get allowed families and excluded page types
    allowed_families = planner.get_allowed_families(plan)
    excluded_types = planner.get_excluded_page_types(plan)

    # Build eligibility filter
    elig = EligibilityFilter(
        excluded_page_types=excluded_types or EligibilityFilter().excluded_page_types,
        scope_mode=plan.scope_mode,
    )

    # Get candidate URLs
    candidate_urls_all = elig.get_candidate_urls(db_path, audit_id, max_pages=0)
    offset = max(0, args.candidate_offset or 0)
    if plan.max_pages > 0:
        candidate_urls = candidate_urls_all[offset:offset + plan.max_pages]
    else:
        candidate_urls = candidate_urls_all[offset:]

    if not candidate_urls:
        print(f"No eligible pages found for audit {audit_id}", file=sys.stderr)
        summary = {
            "tool": "implementation_action_orchestrator",
            "audit_id": audit_id,
            "status": "ok",
            "dry_run": dry_run,
            "eligible_pages": 0,
            "eligible_pages_total": len(candidate_urls_all),
            "candidate_offset": offset,
            "actions_planned": 0,
            "rows_inserted": 0,
        }
        print(json.dumps(summary))
        return summary

    # Check available adapters
    available = registry.available(db_path, audit_id)
    adapter_names = None
    if args.adapters:
        adapter_names = [a.strip() for a in args.adapters.split(",")]
        adapter_names = [a for a in adapter_names if a in available]
    else:
        adapter_names = available

    print(f"Audit {audit_id} | {len(candidate_urls)} eligible pages | "
          f"{len(adapter_names)} adapters available: {adapter_names}",
          file=sys.stderr)

    # Collect signals
    signals = registry.collect_all(db_path, audit_id, candidate_urls, adapter_names)
    print(f"Collected {len(signals)} signals", file=sys.stderr)

    # Normalize signals → candidate actions
    normalizer = Normalizer(audit_id, campaign_id, allowed_families)
    actions = normalizer.normalize(signals)
    actions = canonicalize_action_urls(actions)
    print(f"Normalized to {len(actions)} candidate actions", file=sys.stderr)

    # Resolve conflicts
    resolver = ConflictResolver()
    actions = resolver.resolve(actions)
    print(f"After conflict resolution: {len(actions)} actions", file=sys.stderr)

    # Populate context from crawl data and recommendations (Phase 1.5)
    populator = ContextPopulator(db_path)
    actions = populator.populate(actions, audit_id)
    print(f"Context populated for {len(actions)} actions", file=sys.stderr)

    # Enrich with semantic triples
    enricher = SemanticEnricher()
    actions = enricher.enrich(actions, signals)

    # Generate (Phase 2: LLM-backed suggestion generation for rewrite families)
    generator = Generator(
        db_path=db_path,
        audit_id=audit_id,
        provider=args.generation_provider,
        model=args.generation_model,
        base_url=args.generation_base_url,
        rewrite_page_mode=args.rewrite_page_mode,
        force_rewrite_regeneration=args.force_rewrite_regeneration,
    )
    actions = generator.generate(actions)
    actions = collapse_family_duplicates(actions)
    print(f"After intra-run family dedup: {len(actions)} actions", file=sys.stderr)

    # Apply budget limits
    budget = BudgetController.from_plan(plan)
    budgeted_actions = []
    for action in actions:
        if not budget.can_add_action(action.page_url):
            continue
        budget.record_action(action.page_url)
        budgeted_actions.append(action)
    actions = budgeted_actions
    print(f"After budget control: {len(actions)} actions across "
          f"{budget.pages_processed} pages", file=sys.stderr)

    # Build dry-run summary
    family_counts: dict[str, int] = {}
    page_counts: dict[str, int] = {}
    for a in actions:
        family_counts[a.action_family] = family_counts.get(a.action_family, 0) + 1
        page_counts[a.page_url] = page_counts.get(a.page_url, 0) + 1

    dry_run_summary = {
        "eligible_pages": len(candidate_urls),
        "pages_with_actions": len(page_counts),
        "total_actions": len(actions),
        "actions_by_family": family_counts,
        "actions_by_page": {url: count for url, count in
                            sorted(page_counts.items(), key=lambda x: -x[1])[:20]},
        "adapters_used": adapter_names,
        "budget": budget.summary(),
    }

    # Write plan
    writer = OutputWriter(db_path)
    plan.dry_run_summary_json = json.dumps(dry_run_summary)
    plan_id = writer.write_plan(plan)

    rows_inserted = 0
    if dry_run:
        print("\n=== DRY RUN SUMMARY ===", file=sys.stderr)
        print(json.dumps(dry_run_summary, indent=2), file=sys.stderr)
        print(f"\nPlan saved (id={plan_id}). Use --execute to write actions.", file=sys.stderr)
    else:
        # Deduplicate against existing DB rows
        deduper = Deduper()
        actions = deduper.deduplicate(actions, db_path)
        print(f"After dedup: {len(actions)} new actions to write", file=sys.stderr)

        rows_inserted = writer.write_actions(actions)
        print(f"Wrote {rows_inserted} actions to implementation_actions", file=sys.stderr)

    # Emit standard JSON summary
    summary = writer.emit_summary(
        tool_name="implementation_action_orchestrator",
        audit_id=audit_id,
        rows=rows_inserted,
        extra={
            "dry_run": dry_run,
            "plan_id": plan_id,
            "eligible_pages": len(candidate_urls),
            "eligible_pages_total": len(candidate_urls_all),
            "candidate_offset": offset,
            "actions_planned": len(actions),
            "adapters_used": adapter_names,
            "actions_by_family": family_counts,
        },
    )
    print(json.dumps(summary))
    return summary


if __name__ == "__main__":
    args = parse_args()
    run(args)
