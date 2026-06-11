---
name: semantic-seo-audit
description: Semantic SEO audit with entity analysis, semantic triple scoring, rewrite guidance, and AI visibility checks. Use when auditing service or location pages for entity coverage, brand-service-location alignment, semantic SEO weakness, internal link relationship quality, or AEO/AI visibility. Also use when [REDACTED_NAME] asks for semantic triple analysis, entity alignment, [REDACTED_NAME] style review, or semantic rewrite planning. Works with seo-crawler outputs and page-level recrawls. Includes production workflow for scoring and guidance, plus optional experimental triple extraction and implementation-framework enrichment.
---

# Semantic SEO Audit

Use this skill to diagnose whether a page clearly connects brand + service + location entities, and to turn those findings into implementation guidance.

## What this skill is for

Use this skill when a page has decent technical SEO or content depth but still does not rank, when an audit needs semantic/entity analysis, or when [REDACTED_NAME] asks for semantic triples or [REDACTED_NAME] style entity alignment.

This skill is for:
- semantic diagnosis
- entity alignment checks
- semantic triple scoring
- internal link relationship review
- rewrite guidance driven by entity gaps
- AI visibility / AEO support

This skill is **not** a separate deliverable generator. Its job is to improve the implementation guide and recommendation quality.

## Core rule

The goal is not to stuff keywords. The goal is to make the page unambiguous about:
- who the entity is
- what service or topic the page is about
- where the service applies
- how related pages and entities connect

## Production workflow

### 1. Collect page data
Run:
- `scripts/recrawl.py <domain> <url_list_file>`
- `tools/entity_analyzer.py`
- `scripts/semantic_score.py <crawl_json> <brand_name> <location> --service-terms "term1,term2,term3"`

These are the production-ready parts of the workflow.

### 2. Apply the universal rules
Read and follow:
- `C:\Users\1099\.openclaw\workspace\docs\universal-semantic-seo-rules.md`

Treat that file as the canonical rule set for:
- H1
- H2
- opening paragraph triples
- body triple distribution
- internal links
- content rewrites
- clustering and ambiguity elimination

### 3. Score and diagnose
Use:
- `references/scoring-rubric.md`

Check for:
- keyword-first H1, no brand
- opening paragraph brand triple
- semantic triples in H2/body sections
- entity gaps
- weak brand-service-location association
- weak relationship modeling in internal links
- duplicated or diluted entities across sibling pages

### 4. Map editability before recommendations

Before turning a semantic/content gap into an implementation recommendation, classify the target section/component and allowed edit type.

Allowed normal implementation actions:
- replace existing heading
- replace existing paragraph/body copy
- rewrite existing CTA text
- rewrite existing card title/body copy
- rewrite existing FAQ item
- add copy only inside a confirmed editable WYSIWYG/body content slot

Forbidden as normal implementation actions:
- add new copy inside/between fixed hero modules, trust bullets, CTA/form modules, service-card grids, galleries, testimonials, nav, footer, or other designed components
- recommend layout/design changes as if they are paste-ready content edits
- use hero stats, cards, CTAs, testimonials, or template microcopy as body paragraph FIND text

If a semantic improvement needs a new block but no editable slot is proven, suppress it from the normal implementation doc or mark it separately as `requires design/dev layout approval`.

Every recommendation must include:
- URL
- visible section/component name
- component type
- allowed action
- exact FIND text when replacing existing text
- exact REPLACE/ADD text
- blocked reason if no safe editable target exists

### 5. Turn failures into recommendations
Use:
- `references/triple-rewrite-guide.md`

Rules:
- cite the failed semantic rule or entity gap
- specify what entities must appear in the fix
- do not generate vague generic advice
- do not let recommendations become keyword stuffing
- do not recommend ADD unless editability has been proven
- recommendations feed implementation docs, not a separate semantic report unless asked

### 5B. Run rewrite planning gate before rendering

Before any rewrite/link action is allowed into an implementation doc, run the planning gate:

1. Enrich missing signals:
   - `tools/rewrite_signal_enricher.py` for Google Keyword Planner storage and URL-level `page_entity_guidance`.
2. Run planner:
   - `tools/rewrite_planning_pipeline.py`
3. Render/review only through:
   - `tools/render_rewrite_planning_pipeline.py`

Rules:
- renderer must only treat `doc_ready` and `combined_rewrite_and_link` as main implementation actions
- `needs_source_text`, `blocked_low_quality_link_source`, `blocked_same_topic_cannibalization`, `blocked_anchor_target_mismatch`, `blocked_no_editable_slot`, and `backlog_design_dev` must stay out of client-ready implementation instructions
- link actions without exact source FIND/REPLACE are not doc-ready
- if a link action overlaps rewritten copy, the final replacement must use the rewritten copy with the link inserted
- same-topic service/location/landing links require cannibalization/intent review before PageRank links are rendered
- Google Keyword Planner and URL-level entity guidance coverage must be explicit; if missing, do not claim those signals were analyzed

### 6. Run optional modes only when needed
Read:
- `references/workflow-modes.md`

That file explains which parts are production-ready versus experimental.

## Reference files

Read these as needed:
- `references/scoring-rubric.md`
- `references/triple-rewrite-guide.md`
- `references/workflow-modes.md`
- `references/entity-alignment-casey-keith.md`
- `references/dhi-ontology-triples-guide.md`
- `references/iloveseo-semantics-search-llms-guide.md`
- `references/se-ranking-semantic-seo-guide.md`
- `references/washing-machine-repair-example.md`

## Scripts and tools

Primary:
- `scripts/recrawl.py`
- `scripts/semantic_score.py`
- `tools/entity_analyzer.py`

Optional / experimental:
- `tools/semantic_triple_extractor.py`
- `tools/implementation_framework/semantic_enricher.py`

## Production vs experimental

Production-ready:
- recrawl
- entity analysis
- semantic scoring
- rules-based rewrite guidance

Experimental / partial:
- full-scale semantic triple extraction as a standard audit step
- automatic rewrite generation directly from extracted triple gaps
- implementation-framework semantic enrichment as a complete rewrite engine

Do not present the experimental pieces as fully production-complete.

## Output standard

Default output should be actionable findings that improve the main audit or implementation guide.

Preferred output shape:
- page
- failed check
- why it matters
- exact implementation direction
- exact entities or relationships missing

Only create a standalone semantic deliverable when [REDACTED_NAME] asks for one explicitly.
