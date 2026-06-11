"""
Unified hook runner for implementation doc pre-delivery.
Runs all hooks with correct args, reports pass/fail, blocks delivery on any failure.

Usage:
  python tools/run_hooks.py --audit-id 37 --domain [REDACTED_NAME]law.com \
    --file clients/[REDACTED_NAME]-audit-2026-03-25/doc.md \
    --crawl-dir clients/[REDACTED_NAME]-audit-2026-03-25 \
    --brand "[REDACTED_NAME] Law"
"""
import subprocess, sys, argparse, os, json, re
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "hooks"))
from audit_resolver import resolve_audit_paths

sys.stdout.reconfigure(encoding='utf-8')


def _slug(text):
    clean = re.sub(r'[^A-Za-z0-9._-]+', '-', str(text or '').strip())
    clean = re.sub(r'-{2,}', '-', clean).strip('-')
    return clean or 'unknown'


def _tail_lines(output, limit=15):
    lines = (output or '').strip().split('\n')
    return lines[-limit:] if lines and lines != [''] else []


def write_hook_report(audit_id, domain, file_path, crawl_path, results):
    """Write a durable hook report automatically for every run."""
    ts = datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')
    out_dir = Path(__file__).resolve().parent.parent / 'clients' / 'audit-logs'
    out_dir.mkdir(parents=True, exist_ok=True)

    base = f"{_slug(domain)}-audit-{audit_id}-hook-report"
    latest_md = out_dir / f"{base}.md"
    latest_json = out_dir / f"{base}.json"
    hist_md = out_dir / f"{base}-{ts}.md"
    hist_json = out_dir / f"{base}-{ts}.json"

    passed_count = sum(1 for r in results if r['passed'])
    failed = [r for r in results if not r['passed']]

    payload = {
        'generated_at_utc': ts,
        'audit_id': int(audit_id),
        'domain': domain,
        'file': file_path,
        'crawl': crawl_path,
        'passed': passed_count,
        'failed': len(failed),
        'total': len(results),
        'status': 'PASS' if not failed else 'FAIL',
        'results': results,
    }

    md = []
    md.append(f"# Hook Report - {domain} audit {audit_id}")
    md.append("")
    md.append(f"- Generated (UTC): {ts}")
    md.append(f"- File: `{file_path}`")
    md.append(f"- Crawl: `{crawl_path}`")
    md.append(f"- Result: **{passed_count}/{len(results)} passed**")
    md.append(f"- Status: **{'PASS' if not failed else 'FAIL'}**")
    md.append("")

    if failed:
        md.append("## Failures")
        md.append("")
        for r in failed:
            md.append(f"### {r['name']}")
            md.append("")
            md.append(f"- Command: `{r['command']}`")
            tail = r.get('tail_lines') or []
            if tail:
                md.append("- Last lines:")
                md.append("```")
                md.extend(tail)
                md.append("```")
            else:
                md.append("- Last lines: none")
            md.append("")
    else:
        md.append("## Failures")
        md.append("")
        md.append("None.")
        md.append("")

    md.append("## Full Results")
    md.append("")
    for r in results:
        icon = 'PASS' if r['passed'] else 'FAIL'
        md.append(f"- [{icon}] {r['name']}")

    md_text = '\n'.join(md) + '\n'
    json_text = json.dumps(payload, indent=2)

    for path, content in (
        (latest_md, md_text),
        (latest_json, json_text),
        (hist_md, md_text),
        (hist_json, json_text),
    ):
        path.write_text(content, encoding='utf-8')

    return latest_md, latest_json

def run(cmd, name):
    """Run a hook, return (pass, output)."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=120,
                           encoding='utf-8', errors='replace')
        output = (r.stdout + r.stderr).strip()
        passed = r.returncode == 0
        return passed, output
    except FileNotFoundError:
        return False, f"Hook not found: {cmd[1]}"
    except subprocess.TimeoutExpired:
        return False, "TIMEOUT (120s)"
    except Exception as e:
        return False, f"ERROR: {e}"


def main():
    parser = argparse.ArgumentParser(description="Run all pre-delivery hooks")
    parser.add_argument("--audit-id", required=True, help="Audit ID in rankings.db")
    parser.add_argument("--domain", required=True, help="Client domain (e.g. [REDACTED_NAME]law.com)")
    parser.add_argument("--file", help="Path to implementation doc (.md). Optional if audit_id resolves it.")
    parser.add_argument("--crawl-dir", help="Path to crawl data directory or crawl JSON. Optional if audit_id resolves it.")
    parser.add_argument("--brand", default=None, help="Brand name for H1 check (e.g. '[REDACTED_NAME] Law')")
    parser.add_argument("--urls", nargs='*', help="Scope placement-check to specific page URLs")
    parser.add_argument("--fix", action="store_true", help="Show fix suggestions for failures")
    args = parser.parse_args()

    resolved = resolve_audit_paths(int(args.audit_id))
    if not args.file:
        args.file = resolved.get("guide_path")
    if not args.crawl_dir:
        args.crawl_dir = resolved.get("crawl_path") or resolved.get("crawl_dir")

    if not args.file:
        print(f"ERROR: Could not resolve guide file for audit {args.audit_id}")
        sys.exit(1)
    if not os.path.exists(args.file):
        print(f"ERROR: File not found: {args.file}")
        sys.exit(1)
    if not args.crawl_dir:
        print(f"ERROR: Could not resolve crawl artifact for audit {args.audit_id}")
        sys.exit(1)

    hooks_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "hooks")

    # Define all hooks with their correct arguments
    hooks = []

    # 1. Pipeline completeness â€” all tools ran?
    hooks.append(("pipeline-completeness", [
        sys.executable, os.path.join(hooks_dir, "pipeline-completeness.py"),
        "--audit-id", args.audit_id
    ]))

    # 2. Client validation â€” no foreign URLs
    hooks.append(("client-validation", [
        sys.executable, os.path.join(hooks_dir, "client-validation.py"),
        "--audit-id", args.audit_id, "--domain", args.domain
    ]))

    # 3. Pre-delivery â€” factual claims match crawl (scoped to doc URLs if provided)
    predelivery_cmd = [
        sys.executable, os.path.join(hooks_dir, "pre-delivery.py"),
        "--audit-id", args.audit_id, "--crawl-dir", args.crawl_dir
    ]
    if args.urls:
        predelivery_cmd.extend(["--urls"] + args.urls)
    hooks.append(("pre-delivery", predelivery_cmd))

    # 3B. Hidden content check â€” headings inside age gates, modals, overlays, or
    # hidden containers must not be treated as visible page-content headings.
    hidden_content_cmd = [
        sys.executable, os.path.join(hooks_dir, "hidden-content-check.py"),
        "--audit-id", args.audit_id, "--crawl-dir", args.crawl_dir, "--file", args.file
    ]
    if args.urls:
        hidden_content_cmd.extend(["--urls"] + args.urls)
    hooks.append(("hidden-content-check", hidden_content_cmd))

    # 4. Audit checklist â€” all required sections
    hooks.append(("audit-checklist", [
        sys.executable, os.path.join(hooks_dir, "audit-checklist.py"),
        "--audit-file", args.file, "--audit-id", args.audit_id
    ]))

    # 4B. Cannibalization consistency â€” if a focused side-audit found URL
    # swapping/conflicts, SW-2 must not render a false clean bill.
    hooks.append(("cannibalization-consistency", [
        sys.executable, os.path.join(hooks_dir, "cannibalization-consistency.py"),
        "--audit-id", args.audit_id, "--file", args.file
    ]))

    # 4C. Top pages only â€” main implementation docs must not include
    # blog/tag/category/archive/unclassified pages. Those belong in backlog sheets.
    hooks.append(("top-pages-only", [
        sys.executable, os.path.join(hooks_dir, "top-pages-only.py"),
        "--audit-id", args.audit_id, "--file", args.file
    ]))

    # 4D. Primary keyword target consistency - Section 1 must use the selected
    # page_keyword_targets row instead of falling back to raw GSC impression order.
    hooks.append(("primary-keyword-target-consistency", [
        sys.executable, os.path.join(hooks_dir, "primary-keyword-target-consistency.py"),
        "--audit-id", args.audit_id, "--file", args.file
    ]))

    hooks.append(("title-target-sanity", [
        sys.executable, os.path.join(hooks_dir, "title-target-sanity.py"),
        "--audit-id", args.audit_id, "--domain", args.domain,
        "--brand", args.brand or ""
    ]))

    hooks.append(("doc-count-consistency", [
        sys.executable, os.path.join(hooks_dir, "doc-count-consistency.py"),
        "--audit-id", args.audit_id, "--file", args.file
    ]))

    # 5. H1 brand check â€” no brand in H1 (takes audit_id as positional arg)
    hooks.append(("h1-brand-check", [
        sys.executable, os.path.join(hooks_dir, "h1-brand-check.py"),
        args.audit_id
    ]))

    # 6. No jargon
    hooks.append(("no-jargon-check", [
        sys.executable, os.path.join(hooks_dir, "no-jargon-check.py"),
        args.file, "--audit-id", args.audit_id
    ]))

    # 6A. Keyword glue / semantic slop â€” blocks copy that passes structural gates
    # but reads like raw keyword/location concatenation or a generic AI template.
    hooks.append(("keyword-glue-check", [
        sys.executable, os.path.join(hooks_dir, "keyword-glue-check.py"),
        args.file, "--audit-id", args.audit_id
    ]))

    # 6B. Doc output guardrails â€” block generic extraction CTAs, internal LLM phrasing,
    # and generic internal-link fallback text in client-facing docs.
    hooks.append(("doc-output-guardrails", [
        sys.executable, os.path.join(hooks_dir, "doc-output-guardrails.py"),
        args.file, "--audit-id", args.audit_id
    ]))

    # 6C. DOCX style gate â€” final implementation DOCX must use the styled/highlighted template,
    # not the minimal fallback converter.
    hooks.append(("docx-style-gate", [
        sys.executable, os.path.join(hooks_dir, "docx-style-gate.py"),
        "--audit-id", args.audit_id, "--file", args.file
    ]))

    # 6D. Semantic triple collision check â€” same paragraph cannot have competing replacements
    hooks.append(("semantic-triple-collision-check", [
        sys.executable, os.path.join(hooks_dir, "semantic-triple-collision-check.py"),
        "--audit-id", args.audit_id
    ]))

    # 6E. Opening/content collision check â€” block duplicated opening rewrites in Section 8
    hooks.append(("opening-content-collision-check", [
        sys.executable, os.path.join(hooks_dir, "opening-content-collision-check.py"),
        "--audit-file", args.file, "--audit-id", args.audit_id
    ]))

    # 6F. Semantic/content collision check â€” block Section 8 rewrites that duplicate semantic triple paragraph edits
    hooks.append(("semantic-content-collision-check", [
        sys.executable, os.path.join(hooks_dir, "semantic-content-collision-check.py"),
        "--audit-file", args.file, "--audit-id", args.audit_id
    ]))

    # 7. No summary tasks
    hooks.append(("no-summary-tasks", [
        sys.executable, os.path.join(hooks_dir, "no-summary-tasks.py"),
        args.file, "--audit-id", args.audit_id
    ]))

    # 8. Placement check (scoped to doc URLs if provided)
    placement_cmd = [
        sys.executable, os.path.join(hooks_dir, "placement-check.py"),
        "--file", args.file, "--audit-id", args.audit_id
    ]
    if args.urls:
        placement_cmd.extend(["--urls"] + args.urls)
    hooks.append(("placement-check", placement_cmd))

    # 9. No raw tables
    hooks.append(("no-raw-tables", [
        sys.executable, os.path.join(hooks_dir, "no-raw-tables.py"),
        args.file, "--audit-id", args.audit_id
    ]))

    # 10. Source completeness
    hooks.append(("source-completeness", [
        sys.executable, os.path.join(hooks_dir, "source-completeness.py"),
        "--audit-id", args.audit_id, "--audit-data-dir", args.crawl_dir, args.file
    ]))

    # 11. Content quality
    hooks.append(("content-quality-check", [
        sys.executable, os.path.join(hooks_dir, "content-quality-check.py"),
        args.file
    ]))

    # 12. Sitemap coverage â€” all sitemaps from robots.txt followed, all URLs crawled
    sitemap_cmd = [
        sys.executable, os.path.join(hooks_dir, "sitemap-coverage.py"),
        "--audit-id", args.audit_id, "--domain", args.domain
    ]
    if args.crawl_dir and str(args.crawl_dir).lower().endswith('.json'):
        sitemap_cmd.extend(["--crawl", args.crawl_dir])
    hooks.append(("sitemap-coverage", sitemap_cmd))

    # 13. Doc-data coverage â€” DB-flagged issues must be addressed in doc
    doc_data_cmd = [
        sys.executable, os.path.join(hooks_dir, "doc-data-coverage.py"),
        "--audit-id", args.audit_id, "--file", args.file
    ]
    if args.urls:
        doc_data_cmd.extend(["--urls"] + args.urls)
    hooks.append(("doc-data-coverage", doc_data_cmd))

    # 14. PageRank recs â€” low-PR pages must have specific link suggestions
    pagerank_cmd = [
        sys.executable, os.path.join(hooks_dir, "pagerank-recs.py"),
        "--audit-id", args.audit_id, "--file", args.file
    ]
    if args.urls:
        pagerank_cmd.extend(["--urls"] + args.urls)
    hooks.append(("pagerank-recs", pagerank_cmd))

    # 14B. Section 10 contract â€” actionable internal-link blocks must use the
    # baked-in target-page/source-page wording and exact FIND/REPLACE labels.
    hooks.append(("section10-contract", [
        sys.executable, os.path.join(hooks_dir, "section10-contract.py"),
        "--audit-id", args.audit_id, "--file", args.file
    ]))

    # 14C. Section 10 link integrity â€” block self-links, missing concrete link
    # examples, or missing PageRank framing in internal-link sections.
    hooks.append(("section10-link-integrity", [
        sys.executable, os.path.join(hooks_dir, "section10-link-integrity.py"),
        "--audit-id", args.audit_id, "--file", args.file
    ]))

    # 14D. Section 10 actionability â€” DB-backed internal-link actions must render
    # as implementation-ready current-page FIND/REPLACE edits in Section 10.
    hooks.append(("section10-actionability", [
        sys.executable, os.path.join(hooks_dir, "section10-actionability.py"),
        "--audit-id", args.audit_id, "--file", args.file
    ]))

    # 14E. Section 10 interlink coverage â€” rendered internal-link rows must
    # reflect DB source-of-truth volume by both source page_url and target_url.
    hooks.append(("section10-interlink-coverage", [
        sys.executable, os.path.join(hooks_dir, "section10-interlink-coverage.py"),
        "--audit-id", args.audit_id, "--file", args.file
    ]))

    # 14F. PageRank action payload contract — source-layer internal-link actions
    # must already be exact source-page edits before rendering can pass.
    hooks.append(("pagerank-action-payload-contract", [
        sys.executable, os.path.join(hooks_dir, "pagerank-action-payload-contract.py"),
        "--audit-id", args.audit_id
    ]))

    # 14G. PageRank examples required — every DB-backed internal-link action
    # must render its own Link TO + anchor + FIND/REPLACE implementation block.
    hooks.append(("pagerank-examples-required", [
        sys.executable, os.path.join(hooks_dir, "pagerank-examples-required.py"),
        "--audit-id", args.audit_id, "--file", args.file
    ]))

    # 14H. H2-H6 decision coverage — every crawled H2-H6 row in Section 7
    # must have a visible keep/rewrite/demote/plan decision.
    hooks.append(("h2-h6-decision-coverage", [
        sys.executable, os.path.join(hooks_dir, "h2-h6-decision-coverage.py"),
        "--audit-id", args.audit_id, "--file", args.file
    ]))

    # 14I. Shopify template worklist source contract - Shopify docs must have
    # source-layer implementation_actions rows before SHOP-1 rendering.
    hooks.append(("shopify-template-worklist-contract", [
        sys.executable, os.path.join(hooks_dir, "shopify-template-worklist-contract.py"),
        "--audit-id", args.audit_id
    ]))

    # 14J. Shopify template worklist - if SHOP-1 renders, it must tell the
    # developer which Shopify theme/template surfaces to inspect.
    hooks.append(("shopify-template-worklist-required", [
        sys.executable, os.path.join(hooks_dir, "shopify-template-worklist-required.py"),
        "--audit-id", args.audit_id, "--file", args.file
    ]))

    # 15. Linguistic context required â€” every page must have semantic analysis
    linguistic_cmd = [
        sys.executable, os.path.join(hooks_dir, "linguistic-context-required.py"),
        "--audit-id", args.audit_id, "--file", args.file
    ]
    if args.urls:
        linguistic_cmd.extend(["--urls"] + args.urls)
    hooks.append(("linguistic-context-required", linguistic_cmd))

    # 16. Triple cascade check â€” semantic triples exist and cascade into recs
    hooks.append(("triple-cascade-check", [
        sys.executable, os.path.join(hooks_dir, "triple-cascade-check.py"),
        "--audit-id", args.audit_id, "--domain", args.domain
    ]))

    # 17. Synthesis coverage check â€” every tool with data must produce synthesis recs
    hooks.append(("synthesis-coverage-check", [
        sys.executable, os.path.join(hooks_dir, "synthesis-coverage-check.py"),
        "--audit-id", args.audit_id, "--domain", args.domain
    ]))

    # 17B. Competitor data required â€” block docs when SW-1 would render empty.
    hooks.append(("competitor-data-required", [
        sys.executable, os.path.join(hooks_dir, "competitor-data-required.py"),
        "--audit-id", args.audit_id, "--domain", args.domain
    ]))

    hooks.append(("zero-data-gate", [
        sys.executable, os.path.join(hooks_dir, "zero-data-gate.py"),
        "--audit-id", args.audit_id
    ]))
    
    # 18. Entity coverage â€” at least 90% of service pages must have entity data
    hooks.append(("entity-coverage", [
        sys.executable, os.path.join(hooks_dir, "entity-coverage.py"),
        "--audit-id", args.audit_id
    ]))
    
    # 19. DB ID required â€” every section based on DB data must emit a DB ID line
    hooks.append(("db-id-required", [
        sys.executable, os.path.join(hooks_dir, "db-id-required.py"),
        args.file, "--audit-id", args.audit_id
    ]))

    # 20. No-op rewrite check â€” block fake CURRENT == AFTER payload rows
    hooks.append(("noop-rewrite-check", [
        sys.executable, os.path.join(hooks_dir, "noop-rewrite-check.py"),
        "--audit-id", args.audit_id
    ]))

    # 20B. H2/H1 distinctness â€” H2s must subdivide/support the H1,
    # not restate the page keyword/title with minor wording changes.
    hooks.append(("h2-h1-distinctness", [
        sys.executable, os.path.join(hooks_dir, "h2-h1-distinctness.py"),
        "--audit-id", args.audit_id, "--db", "data/rankings.db"
    ]))

    # 20C. Rewrite headline gate â€” title/meta/H1/H2/opening rewrites must be keyword-map backed,
    # and H2s must not use template/module headings or generic process headings.
    hooks.append(("rewrite-headline-gate", [
        sys.executable, os.path.join(hooks_dir, "rewrite-headline-gate.py"),
        "--audit-id", args.audit_id, "--db", "data/rankings.db", "--file", args.file
    ]))

    # 20D. Rewrite component scope â€” opening paragraph rewrites must come from
    # confirmed opening-body context, not service cards, CTAs, grids, or modules.
    hooks.append(("rewrite-component-scope-check", [
        sys.executable, os.path.join(hooks_dir, "rewrite-component-scope-check.py"),
        "--audit-id", args.audit_id, "--db", "data/rankings.db"
    ]))

    # 20E. Future-state rewrite composer - source rewrite rows must compose
    # into one cumulative page model before rendered-doc collision hooks run.
    hooks.append(("future-state-rewrite-composer", [
        sys.executable, os.path.join(hooks_dir, "future-state-rewrite-composer.py"),
        "--audit-id", args.audit_id, "--db", "data/rankings.db"
    ]))
    # 21. Doc payload coverage â€” every page in the delivered doc must have
    # generated rewrite/action payload, not fallback-only sections.
    hooks.append(("doc-payload-coverage", [
        sys.executable, os.path.join(hooks_dir, "doc-payload-coverage.py"),
        "--audit-id", args.audit_id, "--file", args.file
    ]))

    # 21B. Modify-existing-first â€” block body-content actions that skip
    # rewrite-existing protocol without explicit add-new justification.
    hooks.append(("modify-existing-first", [
        sys.executable, os.path.join(hooks_dir, "modify-existing-first.py"),
        "--audit-id", args.audit_id
    ]))

    # 21. ABCD coverage â€” at least 90% of service pages must have ABCD scores, homepage required
    hooks.append(("abcd-coverage", [
        sys.executable, os.path.join(hooks_dir, "abcd-coverage.py"),
        "--audit-id", args.audit_id
    ]))
    
    # 21. Service page coverage â€” every "required" tool must hit â‰¥90% of service pages
    # (catches partial runs from --top-n, --limit, or operator skipping pages)
    hooks.append(("service-page-coverage", [
        sys.executable, os.path.join(hooks_dir, "service-page-coverage.py"),
        "--audit-id", args.audit_id
    ]))
    
    # 22. Link suggestions coverage â€” low-PR service pages must have specific
    # "add link from X" recommendations in internal_link_depth.link_from_suggestions
    hooks.append(("link-suggestions-coverage", [
        sys.executable, os.path.join(hooks_dir, "link-suggestions-coverage.py"),
        "--audit-id", args.audit_id
    ]))
    
    # 23. URL fragment check â€” fail if any audit data still contains URL fragments
    # (#section, #anchor). Fragments are client-side and cause false cannibalization,
    # consolidation, and ranking bugs.
    hooks.append(("url-fragment-check", [
        sys.executable, os.path.join(hooks_dir, "url-fragment-check.py"),
        "--audit-id", args.audit_id
    ]))

    # 24. Industry consistency â€” BLOCKING, fail on cross-industry contamination
    hooks.append(("industry-consistency", [
        sys.executable, os.path.join(hooks_dir, "industry-consistency.py"),
        "--audit-id", args.audit_id, "--db", "data/rankings.db", "--crawl", str(args.crawl_dir), "--file", args.file
    ]))

    # 24B. Audit confusion sweep - block cross-client, cross-industry, protected-module,
    # stale-source, and keyword-target confusion before delivery.
    confusion_output = Path(__file__).resolve().parent.parent / "clients" / "audit-logs" / (
        f"{_slug(args.domain)}-audit-{args.audit_id}-confusion-sweep-pre-delivery.json"
    )
    hooks.append(("audit-confusion-sweep", [
        sys.executable, os.path.join(os.path.dirname(__file__), "audit_confusion_sweep.py"),
        "--audit-id", args.audit_id,
        "--db", "data/rankings.db",
        "--stage", "pre-delivery",
        "--brand", args.brand or "",
        "--crawl", str(args.crawl_dir),
        "--output", str(confusion_output),
    ]))

    # 29. Rewrites required â€” BLOCK doc generation if priority pages missing
    # LLM-generated rewrites (title/meta/h1/h2/body). Coverage must be â‰¥90%.
    hooks.append(("rewrites-required", [
        sys.executable, os.path.join(hooks_dir, "rewrites-required.py"),
        "--audit-id", args.audit_id
    ]))

    # 29B. Rewrite semantic coverage â€” semantic/entity/context source rows must be
    # operationalized in rendered Section 7/8, not merely collected in DB.
    hooks.append(("rewrite-semantic-coverage", [
        sys.executable, os.path.join(hooks_dir, "rewrite-semantic-coverage.py"),
        "--audit-id", args.audit_id, "--file", args.file
    ]))

    # 29C. Rewrite duplicate/generic quality â€” blocks templated semantic support
    # sentences, cross-page repeated support lines, and support text duplicated
    # inside the opening paragraph rewrite.
    hooks.append(("rewrite-duplicate-quality", [
        sys.executable, os.path.join(hooks_dir, "rewrite-duplicate-quality.py"),
        "--audit-id", args.audit_id, "--file", args.file
    ]))
    
    # 30. QRG display sanity â€” catches the bug where Section 15 shows all checks
    # at 0/N even though total_score is high. Indicates display logic is broken.
    hooks.append(("qrg-display-sanity", [
        sys.executable, os.path.join(hooks_dir, "qrg-display-sanity.py"),
        "--file", args.file
    ]))

    # 24. MC Depth rubric check â€” informational, validates QRG glossary alignment
    hooks.append(("mc-depth-rubric-check", [
        sys.executable, os.path.join(hooks_dir, "mc-depth-rubric-check.py"),
        "--audit-id", args.audit_id
    ]))

    # 25. Redirect coverage â€” informational, surfaces redirect_chains state
    hooks.append(("redirect-coverage", [
        sys.executable, os.path.join(hooks_dir, "redirect-coverage.py"),
        "--audit-id", args.audit_id
    ]))

    # 26. ABCD specific recs â€” BLOCKING, blocks delivery if banned generic phrases in ABCD recs
    hooks.append(("abcd-specific-recs", [
        sys.executable, os.path.join(hooks_dir, "abcd-specific-recs.py"),
        "--audit-id", args.audit_id
    ]))

    # 27. Link no duplicate â€” BLOCKING, blocks delivery if link suggestions duplicate existing on-page links
    hooks.append(("link-no-duplicate", [
        sys.executable, os.path.join(hooks_dir, "link-no-duplicate.py"),
        "--audit-id", args.audit_id
    ]))

    # 28. No placeholder text â€” BLOCKING, blocks delivery if doc contains placeholder text patterns
    hooks.append(("no-placeholder-text", [
        sys.executable, os.path.join(hooks_dir, "no-placeholder-text.py"),
        "--file", args.file
    ]))

    # 29. Heading keyword preservation â€” BLOCKING, blocks if heading rewrites drop GSC keyword terms
    hooks.append(("heading-keyword-preservation", [
        sys.executable, os.path.join(hooks_dir, "heading-keyword-preservation-check.py"),
        "--audit-id", args.audit_id, "--domain", args.domain, "--file", args.file
    ]))

    # 30. Heading body coherence â€” BLOCKING, blocks if heading rewrites introduce unsupported topics
    hooks.append(("heading-body-coherence", [
        sys.executable, os.path.join(hooks_dir, "heading-body-coherence-check.py"),
        "--audit-id", args.audit_id, "--domain", args.domain, "--file", args.file
    ]))

    # 31. Link source-target check â€” BLOCKING, blocks if inbound link actions leak into target page sections
    hooks.append(("link-source-target-check", [
        sys.executable, os.path.join(hooks_dir, "link-source-target-check.py"),
        "--audit-id", args.audit_id, "--domain", args.domain, "--file", args.file
    ]))

    # 30. LLM readability check â€” grounding coverage, self-containment,
    #     anchorable statements, DRY violations (inspired by limeygent/llm-audit)
    hooks.append(("llm-readability-check", [
        sys.executable, os.path.join(hooks_dir, "llm-readability-check.py"),
        "--audit-id", args.audit_id, "--file", args.file
    ]))

    print(f"{'='*70}")
    print(f"PRE-DELIVERY HOOK SUITE")
    print(f"  Audit: {args.audit_id} | Domain: {args.domain}")
    print(f"  File: {args.file}")
    print(f"  Crawl: {args.crawl_dir}")
    print(f"  Hooks: {len(hooks)}")
    print(f"{'='*70}\n")

    results = []
    for name, cmd in hooks:
        print(f"  Running {name}...", end=" ", flush=True)
        passed, output = run(cmd, name)
        status = "PASS" if passed else "FAIL"
        print(status)
        results.append({
            'name': name,
            'passed': passed,
            'output': output,
            'tail_lines': _tail_lines(output),
            'command': ' '.join(str(part) for part in cmd),
        })

    # Summary
    passed_count = sum(1 for r in results if r['passed'])
    failed = [r for r in results if not r['passed']]

    latest_md, latest_json = write_hook_report(
        args.audit_id,
        args.domain,
        args.file,
        args.crawl_dir,
        results,
    )

    print(f"\n{'='*70}")
    print(f"RESULTS: {passed_count}/{len(results)} passed")
    print(f"REPORT: {latest_md}")
    print(f"{'='*70}")

    for result in results:
        icon = "PASS" if result['passed'] else "FAIL"
        print(f"  [{icon}] {result['name']}")

    if failed:
        print(f"\n{'='*70}")
        print(f"FAILURES ({len(failed)}):")
        print(f"{'='*70}")
        for result in failed:
            print(f"\n--- {result['name']} ---")
            # Show last 500 chars of output to keep it readable
            for line in result['tail_lines']:
                print(f"  {line}")

        print(f"\n{'='*70}")
        print(f"BLOCKED: Fix {len(failed)} failure(s) before delivery.")
        print(f"Failure log: {latest_md}")
        print(f"JSON log: {latest_json}")
        print(f"{'='*70}")
        sys.exit(1)
    else:
        print(f"Logs: {latest_md} | {latest_json}")
        print(f"\nALL HOOKS PASSED. Doc is clear for delivery.")
        sys.exit(0)


if __name__ == "__main__":
    main()

