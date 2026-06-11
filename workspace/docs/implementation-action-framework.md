# Implementation Action Framework — Architecture & Usage

**Phase 1 Foundation** | Created April 7, 2026

## Overview

The Implementation Action Framework turns audit/tool outputs into normalized **implementation actions** — a unified table of specific, actionable changes (rewrites, link additions, schema fixes, etc.) that can flow into doc generation, review workflows, and future automation.

Key design principles:
- **Adapter-based ingestion**: each data source (QRG, ABCD, PageRank, etc.) has a pluggable adapter
- **Normalized output**: all actions land in one table (`implementation_actions`) regardless of source
- **Scope/budget control**: configurable limits on pages, action types, and rewrite depth
- **Eligibility filtering**: default exclusions for privacy/terms/junk/utility pages
- **Deduplication**: hash-based dedup prevents duplicate actions across runs
- **Dry-run first**: plan is always generated before any DB writes

## Architecture

```
CLI args / config
       │
       ▼
┌─────────────────────┐
│  Scope Planner      │  ← site_preset, scope_mode, budget_mode, etc.
│  + Eligibility      │  ← URL/page-type exclusions, junk filter
└────────┬────────────┘
         │ candidate URLs
         ▼
┌─────────────────────┐
│  Adapter Registry    │  ← pluggable signal adapters
│  (12 built-in)      │     qrg, abcd, geo, pagerank, semantic_triples,
└────────┬────────────┘     entity_gaps, topical_authority, schema_validation,
         │ Signal[]          content_dispositions, gsc_keywords,
         ▼                   internal_link_depth, content_rewrites
┌─────────────────────┐
│  Normalizer          │  ← signal_type → action_family mapping
└────────┬────────────┘
         │ ImplementationAction[]
         ▼
┌─────────────────────┐
│  Conflict Resolver   │  ← highest confidence per page+family+type
└────────┬────────────┘
         ▼
┌─────────────────────┐
│  Semantic Enricher   │  ← tags actions with relevant triples
└────────┬────────────┘
         ▼
┌─────────────────────┐
│  Generator (stub)    │  ← Phase 2+: LLM generation with style match
└────────┬────────────┘
         ▼
┌─────────────────────┐
│  Budget Controller   │  ← enforces max_pages / max_actions_per_page
└────────┬────────────┘
         ▼
┌─────────────────────┐
│  Deduper             │  ← hash-based dedup against existing DB rows
└────────┬────────────┘
         ▼
┌─────────────────────┐
│  Output Writer       │  ← writes to implementation_actions table
└─────────────────────┘
```

## CLI Usage

```bash
# Dry run (default) — shows plan summary, no DB writes
python tools/implementation_action_orchestrator.py --audit-id 34

# Execute — writes bounded set of actions to DB
python tools/implementation_action_orchestrator.py --audit-id 34 --execute

# With site preset
python tools/implementation_action_orchestrator.py --audit-id 37 \
    --site-preset law_firm --budget-mode standard --max-pages 10

# Minimal smoke test (1 page, title+meta only)
python tools/implementation_action_orchestrator.py --audit-id 34 \
    --site-preset minimal_test --execute

# Specific adapters only
python tools/implementation_action_orchestrator.py --audit-id 34 \
    --adapters qrg_scores,content_rewrites,internal_link_depth
```

### All CLI Flags

| Flag | Default | Description |
|------|---------|-------------|
| `--audit-id` | required | Audit ID |
| `--campaign-id` | auto | Campaign ID (auto-looked up from audits table) |
| `--db` | `data/rankings.db` | Database path |
| `--crawl` | none | Crawl JSON path (reserved for Phase 2+) |
| `--client` | none | Client slug (informational) |
| `--site-preset` | none | `law_firm`, `ecommerce`, `medical`, `minimal_test` |
| `--scope-mode` | `service_pages` | `service_pages`, `full_site`, `homepage_only`, `custom` |
| `--budget-mode` | `minimal` | `minimal` (5), `standard` (20), `full` (all), `custom` |
| `--rewrite-depth` | `standard` | `title_meta_only`, `headings`, `standard`, `full` |
| `--max-pages` | 5 | Maximum pages to process |
| `--execute` | false | Write actions to DB (default is dry-run) |
| `--adapters` | all available | Comma-separated adapter names |

## DB Schema

### implementation_actions

| Column | Type | Description |
|--------|------|-------------|
| id | INTEGER PK | Auto-increment |
| audit_id | INTEGER | Links to audits table |
| campaign_id | INTEGER | Links to campaign |
| scope | TEXT | Scope context |
| page_url | TEXT | Target page URL |
| source_url | TEXT | For links: where the link comes from |
| target_url | TEXT | For links: where the link points |
| page_type | TEXT | From page_classifications |
| page_tier | TEXT | Priority tier |
| action_family | TEXT | title_rewrite, meta_rewrite, h1_rewrite, etc. |
| action_type | TEXT | Sub-type (qrg_triggered, existing_rewrite, etc.) |
| title | TEXT | Human-readable action title |
| current_text | TEXT | Current element text |
| suggested_text | TEXT | Suggested replacement |
| find_text | TEXT | FIND block for placement |
| replace_text | TEXT | REPLACE block |
| placement | TEXT | WHERE instruction for content additions |
| anchor_text | TEXT | For link actions |
| reason_why | TEXT | Why this action is recommended |
| source_signals_json | TEXT | JSON of source signal data |
| source_tools_json | TEXT | JSON list of tools that contributed |
| keyword_target | TEXT | Target keyword if applicable |
| semantic_triple_applied | TEXT | JSON of semantic triples applied |
| priority | TEXT | critical, high, medium, low |
| confidence | REAL | 0.0–1.0 |
| review_tier | TEXT | auto, light, full, expert |
| implementation_effort | TEXT | trivial, small, medium, large |
| status | TEXT | planned, pending, approved, rejected, implemented, skipped |
| dedup_hash | TEXT | MD5 for deduplication |
| created_at | TEXT | ISO timestamp |
| updated_at | TEXT | ISO timestamp |

### implementation_run_plans

Stores run configuration and dry-run summaries for audit trail.

## Supported Action Families (Phase 1)

- `title_rewrite` — title tag rewrites
- `meta_rewrite` — meta description rewrites
- `h1_rewrite` — H1 heading rewrites
- `opening_paragraph_rewrite` — opening paragraph rewrites
- `internal_link_add` — new internal links
- `anchor_upgrade` — improve existing anchor text
- `semantic_triple_add` — add missing entities/triples
- `service_schema_add` — fix/add schema markup

## Registered Adapters

| Adapter | Source Table | Signal Types |
|---------|-------------|-------------|
| qrg_scores | qrg_scores | qrg_quality |
| abcd_scores | abcd_scores | abcd_quality |
| geo_scores | geo_scores | geo_readiness |
| pagerank_scores | pagerank_scores | pagerank |
| semantic_triples | semantic_triples | semantic_triple |
| entity_gaps | entity_gaps | entity_gap |
| topical_authority | topical_authority | topic_coverage |
| schema_validation | schema_validation | schema_issue |
| content_dispositions | content_dispositions | disposition |
| gsc_keywords | gsc_query_data | keyword |
| internal_link_depth | internal_link_depth | link_depth, link_suggestion |
| content_rewrites | content_rewrites | existing_rewrite |

## Phase 2+ Extension Points

The architecture explicitly supports these future additions without core changes:

1. **LLM Generation** (`generator.py`): Style-matched, anti-slop text generation via `content_writing_rules.py`
2. **Style Matching** (`style_match.py`): Analyze current page voice before generating rewrites
3. **Full Semantic Enrichment** (`semantic_enricher.py`): Weave triples into generated text
4. **New Adapters**: Add any adapter by implementing `SignalAdapter` protocol and calling `register_adapter()`
5. **New Action Families**: Add to `ActionFamily` enum and `normalizer.py` handler table
6. **Sitewide/Template Actions**: Add `TEMPLATE_ACTION` and `SITEWIDE_ACTION` families
7. **Cross-Page Logic**: Use `source_url`/`target_url` fields for link and consolidation actions
8. **Hook Integration**: Actions can feed into existing pre-delivery hooks
9. **Doc Generation**: `implementation_actions` table can replace `content_rewrites` + `recommendations` as doc source

## File Layout

```
tools/
├── implementation_action_orchestrator.py   # CLI entrypoint
└── implementation_framework/
    ├── __init__.py
    ├── signal_models.py          # Data models, enums
    ├── signal_registry.py        # Adapter protocol + registry
    ├── adapters.py               # 12 built-in signal adapters
    ├── eligibility.py            # URL/page-type exclusion filter
    ├── scope_planner.py          # Site presets, plan builder
    ├── budget_controller.py      # Page/action budget enforcement
    ├── normalizer.py             # Signal → Action mapping
    ├── conflict_resolver.py      # Conflict detection + resolution
    ├── deduper.py                # Hash-based deduplication
    ├── generator.py              # Text generation (Phase 1 stub)
    ├── style_match.py            # Style analysis (Phase 1 stub)
    ├── semantic_enricher.py      # Triple enrichment (Phase 1 stub)
    └── output_writer.py          # DB bootstrap + write
```
