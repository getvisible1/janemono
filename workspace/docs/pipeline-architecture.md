# Implementation Audit Pipeline Architecture

## Overview

The deterministic template-driven implementation audit pipeline generates
Template v2-compliant SEO implementation guides from DB data.  It replaces
ad-hoc generation logic with a contract-driven, phase-based system.

**Source of truth:** `docs/page-section-template-v2.md`

## Hard Rule: Real Renderer Output Is Canonical

- The active implementation doc structure is defined by the real production renderer/tool path, not by memory, notes, or one-off hand assembly.
- Canonical generation path:
  1. rewrite/action generation via `tools/implementation_action_orchestrator.py`
  2. document render via `tools/generate_implementation_guide.py --pipeline`
  3. validation via `tools/run_hooks.py`
- If the rendered output and the template doc ever drift, update the template and/or renderer immediately so they match again.
- Do not manually invent section order, section names, or formatting outside this path.
- The latest [REDACTED_NAME] tuning is now part of the defined system and must flow through this path every time.

## Phases

```
Phase 1: Data completeness check
    |  Verify which DB tables have data for this audit
    v
Phase 2: Payload enrichment
    |  Load ALL required data into structured AuditPayload
    |  (one bulk query per table, not per-page)
    v
Phase 3: Template render
    |  Render each section via its registered renderer
    |  Contract-driven: section order, conditions, rules all from registry
    v
Phase 4: Template validation
    |  Check forbidden patterns, section order, completeness
    |  Flag errors (block delivery) vs warnings (log only)
    v
Phase 5: Output
    |  Write .md file
    |  Optionally convert to .docx
```

## Module Map

```
tools/implementation_framework/
    section_contracts.py   -- Section Contract Registry (A)
    payload_enricher.py    -- Payload Enrichment Orchestrator (B)
    section_renderers.py   -- Per-section render functions (C)
    template_validator.py  -- Template Compliance Validator (D)
    pipeline.py            -- Workflow orchestrator (E)
```

### A. Section Contract Registry (`section_contracts.py`)

Defines a `SectionContract` dataclass for each Template v2 section:
- `section_id`: "SW-1", "S0", "S4", etc.
- `heading`: Display heading text
- `part`: "A" (site-wide) or "B" (per-page)
- `mandatory`: Whether section always renders
- `condition_fn`: Python callable for conditional sections
- `source_tables`: DB tables queried, in priority order
- `fields`: `FieldSpec` tuples with source/fallback mapping
- `forbidden_patterns`: Regex patterns banned from output
- `format_rules`: Tags like `no_pipe_tables`, `db_id_required`, `no_json_ld`
- `slack_cta`: Whether truncated output must include Slack CTA

**Registry:** `CONTRACTS` dict keyed by section_id. Also provides
`site_wide_contracts()` and `per_page_contracts()` in template order.

### B. Payload Enrichment Orchestrator (`payload_enricher.py`)

Loads all DB data into structured `AuditPayload` / `PagePayload` objects.
Renderers never touch the DB cursor.

Key types:
- `AuditPayload`: audit_id, client info, site_wide data dict, list of PagePayloads
- `PagePayload`: url, pagerank, data dict, impl_actions_by_family, recs, rewrites

Data loading:
- One bulk query per table (not per-page)
- URL variant matching (with/without trailing slash, www/non-www)
- Recommendations split into site-wide vs per-page, deduped by (url, category)
- implementation_actions grouped by action_family

### C. Section Renderers (`section_renderers.py`)

Registry of render functions, one per section ID. Each renderer:
- Receives `(contract, data_dict, RenderContext)`
- Returns `list[str]` of markdown lines
- Reads only from pre-loaded data dict (never touches DB)
- Respects contract rules (forbidden patterns, max_items, etc.)

`RenderContext` holds shared state: audit_id, domain, brand, task counter.

`render_full_document(payload)` assembles the complete document by iterating
through site-wide contracts then per-page contracts in template order.

### D. Template Compliance Validator (`template_validator.py`)

Post-render checks:
- **Structural:** Part A before Part B, SW section order, homepage first
- **Per-section:** Forbidden patterns, DB ID presence, Slack CTA
- **Global:** No pipe tables, no em dashes, no placeholders, no JSON-LD blocks

Returns `ValidationReport` with errors (block delivery) and warnings (log only).

Can also be run standalone:
```
python -m implementation_framework.template_validator path/to/guide.md
```

### E. Pipeline Orchestrator (`pipeline.py`)

Single entry point that runs all phases. Returns `PipelineResult` with:
- output_path, line_count, task_count, page_count
- validation report
- coverage summary
- timing per phase

## How to Run

### New Pipeline (V5)

```bash
# Basic run
python tools/generate_implementation_guide.py \
    --audit-id 34 --domain cloudmaveninc.com \
    --output tmp/guide-v5.md --pipeline

# With validation
python tools/generate_implementation_guide.py \
    --audit-id 34 --domain cloudmaveninc.com \
    --output tmp/guide-v5.md --pipeline --validate

# With DOCX conversion
python tools/generate_implementation_guide.py \
    --audit-id 34 --domain cloudmaveninc.com \
    --output tmp/guide-v5.md --pipeline --validate --docx

# Direct pipeline invocation
python -m implementation_framework.pipeline \
    --audit-id 34 --domain cloudmaveninc.com \
    --output tmp/guide-v5.md
```

### Legacy (V4) - unchanged

```bash
python tools/generate_implementation_guide.py \
    --audit-id 34 --domain cloudmaveninc.com \
    --output tmp/guide-v4.md
```

### Standalone Validation

```bash
python -m implementation_framework.template_validator tmp/guide-v5.md
```

## Source Mapping

How DB tables map to template sections:

| Section | Primary Source | Fallback |
|---------|--------------|----------|
| SW-1 | competitor_overview | - |
| SW-2 | url_cannibalization | - |
| SW-3 | schema_validation | - |
| SW-6 | pagespeed_scores | - |
| S0 | crawl_pages + pagerank_scores | - |
| S1 | keyword_page_map | gsc_keywords |
| S4 | implementation_actions (title_rewrite) | content_rewrites, recommendations |
| S5 | implementation_actions (meta_rewrite) | content_rewrites, recommendations |
| S6 | implementation_actions (h1_rewrite) | content_rewrites, recommendations |
| S10 | internal_link_depth.link_from_suggestions | implementation_actions, content_rewrites |
| S12 | schema_validation | recommendations |

## Intentionally Out of Scope

- LLM-based payload generation (handled by `generator.py` in Phase 2)
- Client-specific data loading (crawlers, SEMrush import, etc.)
- Full Lobster/ClawFlow integration (see next section)
- DOCX styling beyond basic heading/list conversion
- Multi-audit comparison or trend analysis

## Lobster / ClawFlow Integration

The pipeline is designed to be wrapped in a workflow system:

```python
# Future Lobster/ClawFlow integration pattern:
from implementation_framework.pipeline import run

@lobster.task("generate-implementation-guide")
def generate_guide(audit_id: int, domain: str) -> str:
    result = run(
        audit_id=audit_id,
        domain=domain,
        output_path=f"outputs/{domain}-guide.md",
        docx=True,
    )
    if not result.success:
        raise TaskError(result.error)
    if result.validation and not result.validation.passed:
        raise ValidationError(result.validation.summary())
    return result.output_path
```

Phase entrypoints for granular workflow control:
1. `payload_enricher.build_audit_payload()` - data loading
2. `section_renderers.render_full_document()` - rendering
3. `template_validator.validate_document()` - validation
4. `pipeline._convert_to_docx()` - conversion

Each phase can be run independently, enabling:
- Parallel payload enrichment across audits
- Validation-only runs on existing docs
- Re-render without re-loading data
