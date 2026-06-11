# Standard SEO Audit Process

**This is THE process. Every client. Every audit. No improvising.**

Read this at the start of every audit session. If a step isn't here, it doesn't happen.

---

## Overview

```
Phase 0: Setup & Access       → Create audit, verify access, set up folders
Phase 1: Data Collection      → Crawl + all 34 pipeline tools
Phase 2: Data Validation      → Hooks verify data integrity
Phase 3: Document Generation  → Build implementation doc from DB data
Phase 4: Pre-Delivery QA      → All hooks pass, no exceptions
Phase 5: Delivery             → Upload, send to [REDACTED_NAME], wait for approval
```

---

## Phase 0: Setup & Access

**Goal:** Create audit record, verify we can access everything, set up file structure.

### Step 0.1 — Create audit record
```bash
python tools/create_audit.py --domain <domain.com> --campaign-id <AA_ID>
# Returns: fresh audit_id + prior audits for that client/campaign
# Use the NEW audit_id for ALL subsequent commands
```
The tool must:
- create a **new** audit row every run
- report any prior audits for the same client/campaign before creation
- never reuse an old audit_id for a new run
- keep all downstream writes scoped to the new audit_id only

### Step 0.2 — Create client folder
```
clients/<domain>-audit-YYYY-MM-DD/
```

### Step 0.3 — Audit intake packet
Before any live GSC/GA4 pulls, Lobster must generate and block on a Phase 0 intake packet.

Run/confirm:
```bash
python tools/audit_intake_packet.py \
  --audit-id <ID> --campaign-id <CAMPAIGN_ID> --domain <domain.com> \
  --client-name "<Client Name>" --client-key <client-key> --brand "<Brand>" \
  --location "<Location>" --service-area "<Service Area>" \
  --service-terms "<comma,separated,terms>" --industry "<specific industry>" \
  --competitors "<competitors>" --objectives "<audit objectives>" --priority-pages "<priority pages>" \
  --exclusions "<exclusions>" --cms-status "<CMS status>" \
  --shopify-audit true|false --confirmed true \
  --output clients/<domain>-audit-intake-packet.json
```

The packet asks for and persists the audit setup fields [REDACTED_NAME] needs to confirm: client/domain, campaign ID, GSC/GA4 client key, brand, location/service area, service or product terms, industry, competitors, audit objectives, priority pages, exclusions, CMS status, and Shopify/ecommerce yes/no.

### Step 0.3B — Audit objectives scope
Every audit may declare one or more business objectives. Objectives determine which evidence checks and recommendation buckets matter.

```bash
python tools/audit_objectives_db.py upsert-objectives \
  --audit-id <ID> --campaign-id <CAMPAIGN_ID> --domain <domain.com> \
  --objectives "local_store_traffic|Hermosa Beach|coffee shop hermosa beach;ecommerce_sales" \
  --source phase0_intake
```

Supported starting objective types include `local_store_traffic`, `ecommerce_sales`, `lead_generation`, `appointment_booking`, `brand_visibility`, and `content_growth`.

For `local_store_traffic`, Lobster must later check whether location/store pages exist, whether local copy supports discovery, whether local business schema exists, and whether internal links support those pages. Failed/warning checks must generate objective-specific recommendations.

**GATE:** if `audit_intake_confirmed=false`, if Shopify scope is still `ask`, or if required context is missing, Lobster stops before live access checks.

### Step 0.4 — Access checks
```bash
python hooks/access-check.py --audit-id <ID> --domain <domain.com>
```
Verifies: GSC access, GA4 access, WordPress access (if applicable), AA campaign exists.
Log results in `access_checks` table.

### Step 0.5 — Client validation
```bash
python hooks/client-validation.py --audit-id <ID> --domain <domain.com>
```
Verifies: campaign_id matches domain, no foreign data in DB.

### Step 0.6 — Shopify/ecommerce scope gate
Before the crawl starts, ask [REDACTED_NAME] whether this is a Shopify/ecommerce audit.

Run the scope gate with the confirmed answer:
```bash
# Regular audit
python tools/shopify_scope_gate.py --audit-id <ID> --campaign-id <CAMPAIGN_ID> --domain <domain.com> --shopify-audit false

# Shopify/ecommerce audit
python tools/shopify_scope_gate.py --audit-id <ID> --campaign-id <CAMPAIGN_ID> --domain <domain.com> --shopify-audit true
```

If the answer is unknown, stop and ask. Do not assume. Shopify/ecommerce scope controls whether the Shopify audit module and `SHOP-1` implementation output are active. The scope gate stores the answer in `shopify_audit_scope`, and `tools/shopify_audit_db.py verify-schema` must pass before collection starts. For Shopify audits, `SHOP-1` must be backed by `implementation_actions.action_family='shopify_template_worklist'` rows plus Shopify evidence tables; renderer-only Shopify advice is not deliverable.

### Step 0.7 — Scope gate approval
After access + client validation + Shopify/ecommerce scope pass, stop and get explicit approval before collection starts.

This is the checkpoint between Phase 0 and Phase 1. The crawl does not start until this gate is approved.

**GATE: Access checks + client validation + Shopify/ecommerce scope must pass, then scope gate approval is required before Phase 1.**

---

## Phase 1: Data Collection

**Goal:** Run all 34 pipeline tools. Every tool writes to DB. No exceptions.

### Run order matters. Follow this sequence:

```bash
# === TIER 1: Foundation (must run first) ===

# 1. Crawl the site
python skills/seo-crawler/crawl.py <domain> --max-pages 500 \
  --output clients/<folder>/<domain>-crawl.json

# 2. Crawl canonical compare (MANDATORY before import/normalization)
# Inspect where the raw crawl actually landed (www vs non-www, redirect finals,
# slash style) and compare that to the canonical target before any DB normalization.
python tools/crawl_canonical_compare.py --crawl clients/<folder>/<domain>-crawl.json \
  --domain <domain> --output clients/<folder>/<domain>-crawl-canonical-compare.json

# 3. Sitemap coverage check (MANDATORY — Phase 1 requirement)
# The crawler now performs sitemap reconciliation during the crawl and records a
# structured `sitemap_audit` block in the crawl JSON (real pages, redirecting sitemap
# URLs, true misses after retry, and crawled-not-in-sitemap URLs).
# This hook should validate the crawler-generated sitemap audit, not redo discovery work.
python hooks/sitemap-coverage.py --audit-id <ID> --domain <domain> \
  --crawl clients/<folder>/<domain>-crawl.json --fix

# 4. Import crawl to DB
python tools/import_crawl.py --audit-id <ID> --crawl clients/<folder>/<domain>-crawl.json

# 5. Normalize URLs in DB (MANDATORY after import)
# url-normalize.py works on audit tables in rankings.db, not directly on crawl JSON.
python hooks/url-normalize.py --audit-id <ID> --fix

# === TIER 2: Core Analysis (depends on crawl data) ===

# 4. Technical SEO checks
python tools/technical_seo_check.py --audit-id <ID>

# 5. Schema validation  
python tools/schema_validator.py --audit-id <ID>

# 6. Internal link depth (was #7)
python tools/link_depth_analyzer.py --audit-id <ID>

# 8. PageRank power series
python tools/pagerank_calculator.py --audit-id <ID>

# 9. Redirect analysis
python tools/redirect_analyzer.py --audit-id <ID>

# 10. Sitemap analysis
python tools/sitemap_checker.py --audit-id <ID>

# 11. Blog detection
python tools/blog_detector.py --audit-id <ID>

# 12. Page classification
python tools/page_classifier.py --audit-id <ID>

# 13. Widget detection (included in crawl, but verify)
# Already populated by crawler — check: SELECT COUNT(*) FROM widget_detection WHERE audit_id=<ID>

# 14. Thin content detection
python tools/thin_content_checker.py --audit-id <ID>

# 15. Orphan page detection
python tools/orphan_detector.py --audit-id <ID>

# 16. PageSpeed analysis — LAST STEP IN TIER 2, SERVICE PAGES ONLY (default)
# HARD RULE: Only run on homepage + service/practice-area pages.
# Blog posts, location pages, and other non-service pages are EXCLUDED.
# Runs last in Tier 2 because it's slow and rate-limited. Nothing else depends on it.
python tools/pagespeed_check.py --crawl <crawl.json> --audit-id <ID>

# === TIER 3: External Data (API pulls) ===

# 16. AA rankings pull
python skills/aa-ranking-pull/pull_rankings.py --audit-id <ID> --campaign-id <AA_ID>

# 17. GSC data pull
python tools/gsc_data_pull.py --audit-id <ID> --domain <domain>

# 18. GA4 data pull  
python tools/ga4_data_pull.py --audit-id <ID> --domain <domain>

# 19. GSC URL inspection
python tools/gsc_url_inspection.py --audit-id <ID>

# 20. Backlink profiler
python tools/backlink_profiler.py --audit-id <ID>

# === TIER 4: Smart Analysis (depends on Tier 2+3 data) ===

# 20b. Confusion sweep gate (MANDATORY before suggestion generation)
# Blocks if Phase 1 source rows already contain cross-client/entity bleed,
# cross-industry language, protected/template module edit surfaces,
# keyword-target/source mismatches, or conflicting renderable rows.
python tools/audit_confusion_sweep.py --audit-id <ID> --stage pre-suggestion \
  --industry "<industry>" --brand "<Brand>" --crawl <crawl.json> \
  --output clients/audit-logs/<domain>-audit-<ID>-confusion-sweep-pre-suggestion.json

# 21. Content uniqueness check
python tools/content_uniqueness_check.py --audit-id <ID>

# 21b. Page consolidation analysis (Gemini embeddings)
python skills/page-consolidation-analyzer/analyzer.py --audit-id <ID> --campaign-id <CID> --crawl <CRAWL_JSON> --client "<CLIENT>" --output <OUTPUT_CSV>

# 22. Entity analysis
python tools/entity_analyzer.py full --audit-id <ID>

# 23. Entity gap analysis  
python tools/entity_gap_analyzer.py --audit-id <ID>

# 24. Semantic SEO audit (scoring)
python skills/semantic-seo-audit/scripts/semantic_score.py <crawl.json> "<Brand>" "<Location>" \
  --service-terms "term1,term2,term3" --db-store --audit-id <ID> --campaign-id <CID>

# 24b. Semantic triple extraction (actual S-P-O triples per page)
python tools/semantic_triple_extractor.py --audit-id <ID> \
  --crawl <crawl.json> --brand "<Brand>" --location "<Location>"

# 25. QRG / E-E-A-T scoring
python tools/qrg_scorer.py --audit-id <ID>

# 26. ABCD creative scoring
python tools/abcd_scorer.py --audit-id <ID>

# 27. Content relevance analyzer
python tools/content_relevance_analyzer.py --audit-id <ID>

# 28. Linguistic context mapper (MANDATORY — every page must be scored)
# Generates semantic context maps per service/page, scores against them,
# writes to context_maps + context_map_scores tables.
# Hook: linguistic-context-required.py blocks delivery if any page is missing data.
python tools/linguistic_context_mapper.py score --audit-id <ID>

# 29. URL cannibalization detection
python tools/cannibalization_detector.py --audit-id <ID>

# 30. Topical authority mapping
python tools/topical_authority.py --audit-id <ID>

# 31. Google Discover audit
python tools/discover_audit.py --audit-id <ID>

# 32. GEO audit
python tools/geo_audit.py --audit-id <ID>

# 33. Competitor SERP analysis
python tools/competitor_serp.py --audit-id <ID>

# === TIER 5: Synthesis (depends on everything above) ===

# 34. Content disposition engine
python tools/content_disposition.py --audit-id <ID>

# 35. Audit synthesis pass
python tools/audit_synthesis.py --audit-id <ID>

# 36. Interlink analysis
python tools/interlink_analyzer.py --audit-id <ID>


```

### After ALL tools run:

```bash
# Verify redirect chains with Googlebot
python tools/verify_redirects.py --audit-id <ID> --fix

# Check pipeline completeness
python hooks/pipeline-completeness.py --audit-id <ID>
```

**GATE: pipeline-completeness must show 34/34 (or documented skip reasons for any missing).**

---

## Phase 2: Data Validation

**Goal:** Verify data integrity before writing any docs.

```bash
# Full validation suite
python hooks/pipeline-completeness.py --audit-id <ID>
python hooks/client-validation.py --audit-id <ID> --domain <domain>
python hooks/url-normalize.py --audit-id <ID>  # retroactive cleanup if needed
python tools/verify_redirects.py --audit-id <ID>
```

Check for:
- [ ] All 34 tools have data (or documented skip reasons)
- [ ] No foreign URLs in any table
- [ ] No www/non-www duplicates
- [ ] All redirects verified with Googlebot
- [ ] Campaign ID matches domain

**GATE: All checks pass.**

---

## Phase 3: Document Generation

**Goal:** Build the implementation doc from verified DB data using the real production tool path every time.

### Step 3.1 — Get [REDACTED_NAME]'s approval to generate
**HARD RULE: Do not start writing until [REDACTED_NAME] says "go."**

Tell [REDACTED_NAME]:
- Audit is complete
- Pipeline: X/34 tools passed
- rewrite/action data is in DB
- Ready to generate — which pages to prioritize?

### Step 3.2 — Structure decision
[REDACTED_NAME] decides:
- **Phase 1 doc:** Top priority pages only (e.g., service pages)
- **Backlog sheet:** Everything else as a Google Sheet
- **Combined doc:** All pages in one doc (for smaller sites)

### Step 3.3 — Generate rewrite/actions through the defined system
Use the real tool path, not hand-built page prompts or manual doc drafting:
```bash
python tools/implementation_action_orchestrator.py \
  --audit-id <ID> --campaign-id <AA_ID> --db data/rankings.db \
  --scope-mode <service_pages|full_site|homepage_only> \
  --budget-mode <minimal|standard|full> \
  --rewrite-depth standard \
  --generation-provider claude_cli \
  --rewrite-page-mode auto \
  --force-rewrite-regeneration --execute
```

**System rules:**
- homepage and non-homepage pages both run through this same path
- use real crawl-backed current text/context
- URL normalization and dedup must collapse www/non-www and slash variants
- if a larger run is too heavy, batch it, but still use the same orchestrator path
- do not substitute ad-hoc prompt files as the production process

### Step 3.4 — Render the doc with the production renderer
```bash
python tools/generate_implementation_guide.py \
  --audit-id <ID> --domain <domain.com> \
  --output <path-to-doc.md> --pipeline
```

For confirmed Shopify/ecommerce audits only, include the Shopify flag:
```bash
python tools/generate_implementation_guide.py \
  --audit-id <ID> --domain <domain.com> \
  --output <path-to-doc.md> --pipeline --shopify
```

Do not use `--shopify` for regular service-business audits. In Lobster, this is controlled by the Phase 0 `shopify_audit=true/false` answer.

**Hard rule:** the renderer output is canonical. The template file (`docs/page-section-template-v2.md`) must match the real renderer output, and any tuning that proves out in production must be folded back into this path.

**DOCX formatting hard rule:** final DOCX output must use the styled/highlighted `tools/md_to_docx.py` converter. The minimal fallback converter is forbidden for delivery. Bad/blocked remote images should be skipped, not allowed to downgrade the whole document. `docx-style-gate.py` blocks any DOCX missing blue DB-ID shading or green action/summary shading.

**Section 10 internal-link hard rule:** internal-link implementation actions must be solved in the generation/regeneration layer, not patched by hand after the doc is rendered. If `implementation_actions.action_family='internal_link_add'` exists for a page, the renderer must output source-page editor instructions with `SOURCE PAGE EDIT`, `Link TO`, `Anchor text`, exact `FIND THIS TEXT`, exact `REPLACE WITH`, `WHERE`, `WHY`, and DB IDs. The page section being rendered is the page to edit; the linked page is only the destination. If `/about/` needs to link to `/service/`, the edit belongs under `/about/`, using `/about/` body copy, not under `/service/`. Testimonials, reviews, quoted patient/customer proof, CTAs, forms, galleries, nav, footer, and other protected/template modules are never eligible source copy for internal-link insertion. Pages with no safe current-page outbound edit may show the backlog note, but pages with DB-backed internal-link actions must never say “No new internal link actions needed.”

### Step 3.5 — Required output expectations
The generated doc must follow the active Template v2 / renderer structure, including:
- site-wide summary sections at the top
- per-page sections in renderer order
- homepage handled as homepage, not as a normal service page
- title/meta/H1/opening/body/link suggestions pulled from the framework output
- Section 10 link suggestions rendered from DB-backed `implementation_actions` as implementation-ready SOURCE PAGE EDIT / FIND/REPLACE edits when those actions exist
- styled/highlighted DOCX output with DB ID blue shading and action/summary green shading
- no em dashes, no AI slop, no fake pass lines hiding missing rewrite payloads
- DB IDs and exact implementation instructions where required

**Rules:**
- No em dashes in suggested content
- No brand in H1 suggestions
- No AI slop
- No pipe tables in task sections
- Every content addition specifies WHERE
- DB IDs on every section
- Section 10 cannot use a no-action/backlog statement to mask materialized internal-link actions
- Section 7 must render the full H1-H6 heading inventory from crawl data and provide header suggestions when headings are generic, duplicated, skipped, missing, or semantically thin
- Section 8 must operationalize semantic/entity/context data into multiple implementation-ready body/header support items when gaps exist; one opening paragraph rewrite is not enough for a priority page with semantic gaps
- Site-wide issues in separate section, not repeated per page
- Do not manually invent sections or reorder the doc outside the renderer path
- The latest tuning/instructions must be preserved by updating the production path, not by relying on memory

---

## Phase 4: Pre-Delivery QA

**Goal:** Run every hook. Fix every failure. No exceptions.

```bash
python tools/run_hooks.py \
  --audit-id <ID> \
  --domain <domain.com> \
  --file <path-to-doc.md> \
  --crawl-dir <crawl-dir> \
  --brand "<Brand Name>"
```

This runs the full blocking hook suite, including Section 10 actionability checks:
1. pipeline-completeness
2. client-validation
3. pre-delivery (factual claims vs crawl data)
4. audit-checklist (required sections)
5. h1-brand-check
6. no-jargon-check
7. docx-style-gate (blocks fallback/minimal DOCX output with missing highlights)
8. section10-contract
9. section10-link-integrity
10. section10-actionability
11. link-suggestions-coverage
12. link-no-duplicate
13. rewrite-semantic-coverage (blocks collected-but-not-rendered semantic/header work)
14. audit-confusion-sweep (blocks cross-client/entity bleed, cross-industry language, protected-module edit surfaces, keyword-target/source mismatches, and conflicting renderable rows)
15. placement-check / source / content / semantic / coverage hooks

**GATE: every hook must pass. Fix and re-run until clean. Green hooks are still not enough if Section 10 lacks implementation-ready link edits or if the DOCX lacks the styled/highlighted template; those are delivery blockers.**

---

## Phase 5: Delivery

### Step 5.1 — Convert and upload
```bash
python tools/md_to_docx.py "<doc.md>" --upload --title "<title>" --folder "<gdrive-folder>"
```
Do NOT use `--skip-gate-check`. After DOCX creation, run `tools/run_hooks.py` again so `docx-style-gate.py` verifies the actual DOCX that will be shared.

### Step 5.2 — Send to [REDACTED_NAME]
Send Google Drive link. Include:
- Pipeline status (X/34 tools)
- Total recommendations
- Critical findings summary (2-3 bullets)
- Hook results (11/11 passed)

### Step 5.3 — Wait for approval
Do NOT send to client. Do NOT generate additional docs. Wait for [REDACTED_NAME]'s feedback.

---

## Quick Reference: Tool → DB Table Mapping

| Tool | DB Table | Notes |
|------|----------|-------|
| Crawler | crawl_pages | Foundation — everything depends on this |
| Technical SEO | technical_seo_checks | |
| Schema | schema_validation | |
| PageSpeed | pagespeed_scores | |
| Link Depth | internal_link_depth | |
| PageRank | pagerank_scores | |
| Redirects | redirect_chains | Must verify with Googlebot |
| Sitemap | sitemap_analysis | |
| Blog Detection | blog_detection | |
| Page Classification | page_classifications | |
| Widget Detection | widget_detection | From crawler |
| Thin Content | thin_content | |
| Orphan Pages | orphan_pages | |
| AA Rankings | aa_rankings | |
| GSC Data | gsc_query_data | |
| GA4 Data | ga4_metrics | |
| URL Inspection | url_inspections | |
| Backlinks | backlink_profile | |
| Content Uniqueness | content_uniqueness | |
| Entity Analysis | entity_analysis | |
| Entity Gaps | entity_gaps | |
| Semantic SEO | semantic_scores | |
| QRG Scoring | qrg_scores | |
| ABCD Scoring | abcd_scores | |
| Content Relevance | content_relevance | |
| Linguistic Context | linguistic_context | |
| Cannibalization | url_cannibalization | |
| Topical Authority | topical_authority | |
| Discover Audit | discover_scores | |
| GEO Audit | geo_audit | |
| Competitor SERP | competitor_serp | |
| Content Disposition | content_dispositions | Tier 5 — runs last |
| Audit Synthesis | recommendations | Tier 5 — generates recs |
| Interlink Analysis | interlink_suggestions | Tier 5 |

---

## Failure Playbook

| Situation | What to Do |
|-----------|-----------|
| Tool crashes | Log error, check if partial data was written, re-run |
| Tool has 0 results | Log in `tool_runs` table with reason, continue |
| MalCare/WAF blocks crawl | Use proxy or Googlebot UA |
| Pipeline shows missing tools | Run them or document skip reason in `access_checks` |
| Client-validation finds foreign URLs | Clean DB, re-run validation |
| Pre-delivery finds bad claims | Fix recs in DB, regenerate affected sections |
| Hook won't run (arg error) | Check `tools/run_hooks.py` for correct arg mapping |
| [REDACTED_NAME] says "stop" mid-audit | Save state, note where you stopped in daily memory |

---

## Files That Define This Process

| File | Purpose |
|------|---------|
| `docs/standard-audit-process.md` | THIS FILE — the master process |
| `docs/implementation-guide-framework.md` | Per-page section template |
| `docs/implementation-doc-process.md` | Doc generation subprocess (Phase 3-5 detail) |
| `tools/run_hooks.py` | Pre-delivery hook runner |
| `tools/verify_redirects.py` | Googlebot redirect verification |
| `hooks/*.py` | Individual validation hooks |
| `hooks/pipeline-completeness.py` | Pipeline tool checker |
| `hooks/client-validation.py` | Cross-client contamination checker |

---

## HARD RULE: Rewrites Must Exist Before Doc Generation (April 6, 2026)

When [REDACTED_NAME] says "build the audit," the doc generator MUST NOT run until ALL of these are verified in the DB:

1. **content_rewrites table** has `title`, `meta_description`, `h1`, `h2`, `body` for ≥90% of priority pages (service / service_location / geo_service_page / homepage). Enforced by `hooks/rewrites-required.py` (#29, BLOCKING).
2. **internal_link_depth.link_from_suggestions** populated for ≥90% of low-PR service pages. Enforced by `hooks/link-suggestions-coverage.py` (#22, BLOCKING).
3. **abcd_scores** for ≥90% of priority pages + homepage. Enforced by `hooks/abcd-coverage.py` (#20, BLOCKING).
4. **entity data** for ≥90% of priority pages. Enforced by `hooks/entity-coverage.py` (#18, BLOCKING).
5. **page_classifications** populated (required for priority page filtering).
6. **Header inventory and semantic rewrite operationalization**: rendered docs must include full H1-H6 header inventory and rich Section 8 semantic/body support when semantic/entity/context rows exist. Enforced by `hooks/rewrite-semantic-coverage.py`.
7. **Content rewrite quality**: no placeholder text, no generic phrases in ABCD recs, no duplicate link suggestions. Enforced by #26, #27, #28.

### Audit pipeline order (Phase 1)
Run in this order. If any step produces 0 rows or fewer rows than expected, STOP and investigate before moving to the next step:

1. Crawl → crawl_pages
2. URL normalization → clean all tables
3. Page classification → page_classifications
4. PageRank → pagerank_scores
5. Internal link depth → internal_link_depth (with link_from_suggestions)
6. AA rankings pull → rankings + keywords
7. GSC data pull → gsc_query_data + gsc_keywords
8. Keyword mapping (AA + GSC) → keyword_page_map
9. Cannibalization detection → url_cannibalization
10. Entity analysis → page_entities + context_map_gaps
11. Semantic triples → semantic_triples
12. Linguistic context mapper → linguistic_context_scores
13. Schema validation → schema_validation
14. **Content rewriter (LLM)** → content_rewrites [title + meta + h1 + h2 + body per page]
15. ABCD scorer → abcd_scores
16. QRG scorer → qrg_scores
17. Content disposition → content_dispositions
18. Content relevance → content_relevance
19. Google Discover audit → discover_scores
20. Page consolidation → page_consolidation + page_similarities
21. PageSpeed (service pages only) → pagespeed_scores

### Phase 2 Gate
Before generating the doc, run `python tools/run_hooks.py --audit-id N ...`. ALL blocking hooks must PASS. If any fail, fix the data, not the hook.

### Phase 3 Generation
Only after the gate passes: generate the markdown, convert to DOCX, run the post-delivery hook suite, upload to Drive.

---

## V9.3 Hooks (April 6, 2026)

24. mc-depth-rubric-check — informational, validates QRG glossary alignment
25. redirect-coverage — informational, surfaces redirect_chains state
26. abcd-specific-recs — BLOCKING, blocks delivery if banned generic phrases in ABCD recs
27. link-no-duplicate — BLOCKING, blocks delivery if link suggestions duplicate existing on-page links
28. no-placeholder-text — BLOCKING, blocks delivery if doc contains placeholder text patterns
