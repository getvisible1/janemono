# Audit Pipeline

This document describes the complete SEO audit pipeline with all phases and steps.
Generated automatically from audit_registry.json on 2026-03-23 14:22.

## Pipeline Verification Gates — MANDATORY (March 27, 2026)

**CRITICAL: Automated verification gates are now enforced after each phase to catch silent failures.**

### Verification Script: `tools/verify_pipeline_output.py`

This script is the **mandatory verification gate** that runs after each phase to ensure tools actually wrote data to the database. Tools often report "success" but fail to write data.

**Usage:**
```bash
# Verify specific phase
python tools/verify_pipeline_output.py --audit-id 38 --campaign-id 999888 --phase 1

# Verify all phases
python tools/verify_pipeline_output.py --audit-id 38 --campaign-id 999888 --phase all

# Verify with automatic fixes
python tools/verify_pipeline_output.py --audit-id 38 --campaign-id 999888 --fix
```

**Exit Codes:**
- `0` - All expected tables have data (PASS)
- `1` - One or more expected tables empty (FAIL)
- `2` - Invalid arguments or database error

### Pipeline Integration

Verification gates are automatically integrated into `audit-pipeline-v2.lobster`:

1. **Phase 1 Gate** - After data collection, before analysis
2. **Phase 2 Gate** - After analysis, before synthesis  
3. **Phase 3 Gate** - After synthesis, before deliverables
4. **Final Gate** - Complete verification before notification

**HARD RULE:** If ANY verification gate fails (exit code 1), the pipeline STOPS. No exceptions.

### Table Registry

The verification script checks these tables for data integrity:

**Phase 1 (Data Collection):**
- `crawl_pages` - Site Crawler output
- `blog_detection` - Blog identification results  
- `content_uniqueness` - Content uniqueness analysis
- `technical_seo_checks` - Technical SEO analysis
- `page_similarities` - Page similarity analysis
- `gsc_keywords` - GSC keyword data  
- `ga4_data` - Google Analytics data
- `url_inspections` - GSC URL inspection
- `page_entities` + `entity_gaps` - Entity analysis
- `pagespeed_scores` - Page speed analysis
- `schema_validation` - Schema verification
- `discover_scores` - Google Discover audit
- `widget_detection` - Widget detection
- `redirect_chains` - Redirect analysis
- `backlink_profile` - Backlink analysis
- `thin_content` - Thin content detection
- `internal_link_depth` - Link depth analysis  
- `orphan_pages` - Orphan page detection
- `sitemap_analysis` - Sitemap audit

**Phase 2 (Analysis):**
- `qrg_scores` - Quality scoring (garbage detection: url = 'QRG_ANALYSIS_COMPLETED')
- `pagerank_scores` - PageRank analysis
- `url_cannibalization` - Cannibalization detection
- `entity_page_focus` - Entity focus analysis
- `geo_scores` - Geographic scoring
- `abcd_scores` - ABCD framework scoring  
- `competitor_serp` - SERP analysis (garbage detection: target_keyword = 'SERP_ANALYSIS_FAILED')
- `topical_authority` - Authority analysis
- `content_dispositions` - Content recommendations

**Phase 3 (Synthesis):**
- `audit_synthesis` - Final audit synthesis (campaign_id must NOT be NULL)
- Implementation Guide file - Must exist and be > 1KB

### Garbage Data Detection

The verification script detects and filters garbage data:

- **qrg_scores**: Rows with `url = 'QRG_ANALYSIS_COMPLETED'` are ignored  
- **competitor_serp**: Rows with `target_keyword = 'SERP_ANALYSIS_FAILED'` are ignored
- **backlink_profile**: Single error message rows are ignored
- **audit_synthesis**: Rows with NULL campaign_id are flagged as failures

### Automatic Fixes

With `--fix` flag, the script attempts to:
- Update NULL campaign_ids in audit_synthesis table
- Other common data integrity issues

### Results Logging

All verification results are saved to the `tool_runs` table in rankings.db for audit trail and debugging.

## Data Integrity Rule — NO EXCEPTIONS (March 23, 2026)

**There is no "good enough." There is full data or data we can't collect.**

Every one of the 36 checks must end in one of two states:
1. **FULL DATA** — tool ran, results in DB, row count verified by verification gate
2. **CANNOT COLLECT** — explicitly documented WHY (no API access, no credentials, not applicable to this client) with [REDACTED_NAME]'s acknowledgment

There is no third option. "Ran but didn't save to DB" is a failure. "Partial data" is a failure. "Output to file but not DB" is a failure.

### Tool Write Rule
Every audit tool MUST write directly to its DB table with audit_id. Output files (JSON/MD) are supplementary — DB is the source of truth. If a tool only outputs files, it is broken and must be fixed before the next audit.

### Client Validation Gate — MANDATORY (March 25, 2026)
**Run `python hooks/client-validation.py --audit-id N --domain <domain>` at TWO points:**
1. **Phase 0** — Before any data collection starts
2. **Pre-delivery** — Before generating implementation doc

Checks:
- Campaign ID matches the client's domain (prevents [REDACTED_NAME] data tagged as [REDACTED_NAME])
- No foreign URLs from other clients in any audit table (catches [REDACTED_NAME]/test data leaking in)
- No www duplicates
- Campaign ID exists in the client registry

**History:** Audit 37 had wrong campaign_id (1224813/[REDACTED_NAME] instead of 1619594/[REDACTED_NAME]) AND contained [REDACTED_NAME], example.com, and httpbin.org test data. With 50+ clients, this would be catastrophic.

### URL Normalization Rule — MANDATORY (March 25, 2026)
**After crawling, BEFORE any analysis tool runs:**
1. Run `python hooks/url-normalize.py --crawl path/to/crawl.json` to normalize the crawl file
2. This strips www prefixes, forces https, normalizes trailing slashes, and removes duplicates
3. If skipped, www vs non-www duplicates will pollute EVERY downstream table (dispositions, synthesis, tech checks, recs — all of them)

**For existing audits with dupes:** `python hooks/url-normalize.py --audit-id N` cleans DB retroactively.
**Validation only:** `python hooks/url-normalize.py --validate path/to/crawl.json` checks without modifying.

**History:** Audit 37 ([REDACTED_NAME]) had 50 www duplicates across 8 tables — 472+ phantom rows that inflated counts and would have produced duplicate recommendations in deliverables. Never again.

## Table of Contents

- [Phase 1: Data Collection](#phase-1-data-collection)
- [Phase 2: Technical Analysis](#phase-2-technical-analysis)
- [Phase 3: Content & Structure Analysis](#phase-3-content-and-structure-analysis)
- [Phase 4: Keyword & Ranking Analysis](#phase-4-keyword-and-ranking-analysis)
- [Phase 5: Entity & Semantic Analysis](#phase-5-entity-and-semantic-analysis)
- [Phase 6: Link & Architecture Analysis](#phase-6-link-and-architecture-analysis)
- [Phase 7: Quality & Scoring](#phase-7-quality-and-scoring)
- [Phase 8: Competitive Context](#phase-8-competitive-context)

## Phase 1: Data Collection

**Steps:** 5 active, 0 inactive
**Estimated Time:** ~50 minutes

| Step | Display Name | Database Table | Execution | Dependencies |
|------|--------------|----------------|-----------|--------------|
| ✓ `crawl` | Full site crawl | `crawl_pages` | subprocess | none |
| ✓ `gsc_pull` | Google Search Console data pull | `gsc_query_data` | subprocess | none |
| ✓ `ga4_pull` | Google Analytics 4 data pull | `ga4_metrics` | subprocess | none |
| ✓ `aa_rankings` | Agency Analytics ranking data pull | `rankings` | subprocess | none |
| ✓ `pagespeed` | Page speed analysis | `pagespeed_scores` | subprocess | crawl |

### Full site crawl

- **Name:** `crawl`
- **Database Table:** `crawl_pages`
- **Execution Type:** subprocess
- **Required:** Yes
- **Dependencies:** None
- **Feeds Deliverable:** technical
- **Time Estimate:** ~15 minutes
- **Command:** `python skills/seo-crawler/crawl.py {domain} --max-pages 0 --output {crawl_path}`

### Google Search Console data pull

- **Name:** `gsc_pull`
- **Database Table:** `gsc_query_data`
- **Execution Type:** subprocess
- **Required:** Yes
- **Dependencies:** None
- **Feeds Deliverable:** keywords
- **Time Estimate:** ~10 minutes
- **Command:** `python tools/gsc_smart_pull.py --client {client} --max-rows 500000`

### Google Analytics 4 data pull

- **Name:** `ga4_pull`
- **Database Table:** `ga4_metrics`
- **Execution Type:** subprocess
- **Required:** No
- **Dependencies:** None
- **Feeds Deliverable:** content
- **Time Estimate:** ~8 minutes
- **Command:** `python tools/ga4_pull_to_db.py --client {client} --months 3`

### Agency Analytics ranking data pull

- **Name:** `aa_rankings`
- **Database Table:** `rankings`
- **Execution Type:** subprocess
- **Required:** Yes
- **Dependencies:** None
- **Feeds Deliverable:** keywords
- **Time Estimate:** ~5 minutes
- **Command:** `python skills/aa-ranking-pull/pull_rankings.py --campaign {campaign_id}`

### Page speed analysis

- **Name:** `pagespeed`
- **Database Table:** `pagespeed_scores`
- **Execution Type:** subprocess
- **Required:** Yes
- **Dependencies:** crawl
- **Feeds Deliverable:** technical
- **Time Estimate:** ~12 minutes
- **Command:** `python tools/pagespeed_check.py --crawl {crawl_path} --top 30 --audit-id {audit_id} --output {output_dir}/{client}-pagespeed.json`

## Phase 2: Technical Analysis

**Steps:** 7 active, 1 inactive
**Estimated Time:** ~41 minutes

| Step | Display Name | Database Table | Execution | Dependencies |
|------|--------------|----------------|-----------|--------------|
| ✓ `technical_seo` | Technical SEO check | `technical_seo_checks` | subprocess | crawl |
| ✓ `schema_verification` | Schema markup verification | `schema_validation` | subprocess | crawl |
| ✓ `redirect_check` | Redirect chain analysis | `redirect_chains` | subprocess | crawl |
| ✓ `redirect_mapper` | Redirect mapping | `redirect_map` | subprocess | crawl |
| ✓ `sitemap_audit` | XML sitemap audit | `sitemap_audit` | llm | crawl |
| ✓ `image_optimization` | Image optimization audit | `image_optimization` | llm | crawl |
| ✓ `gsc_url_inspection` | GSC URL inspection | `url_inspections` | subprocess | crawl |
| ✗ `js_rendering` | JS Rendering Check | `js_rendering` | llm | crawl |

### Technical SEO check

- **Name:** `technical_seo`
- **Database Table:** `technical_seo_checks`
- **Execution Type:** subprocess
- **Required:** Yes
- **Dependencies:** crawl
- **Feeds Deliverable:** technical
- **Time Estimate:** ~8 minutes
- **Command:** `python tools/technical_seo_check.py --crawl {crawl_path} --audit-id {audit_id} --client {client}`

### Schema markup verification

- **Name:** `schema_verification`
- **Database Table:** `schema_validation`
- **Execution Type:** subprocess
- **Required:** Yes
- **Dependencies:** crawl
- **Feeds Deliverable:** technical
- **Time Estimate:** ~6 minutes
- **Command:** `python skills/schema-verification/verify_schema.py --crawl {crawl_path} --audit-id {audit_id}`

### Redirect chain analysis

- **Name:** `redirect_check`
- **Database Table:** `redirect_chains`
- **Execution Type:** subprocess
- **Required:** Yes
- **Dependencies:** crawl
- **Feeds Deliverable:** technical
- **Time Estimate:** ~5 minutes
- **Command:** `python tools/redirect_analyzer.py --crawl {crawl_path} --audit-id {audit_id} --client {client}`

### Redirect mapping

- **Name:** `redirect_mapper`
- **Database Table:** `redirect_map`
- **Execution Type:** subprocess
- **Required:** Yes
- **Dependencies:** crawl
- **Feeds Deliverable:** technical
- **Time Estimate:** ~4 minutes
- **Command:** `python tools/redirect_mapper.py --crawl {crawl_path} --audit-id {audit_id} --client {client}`

### XML sitemap audit

- **Name:** `sitemap_audit`
- **Database Table:** `sitemap_audit`
- **Execution Type:** llm
- **Required:** Yes
- **Dependencies:** crawl
- **Feeds Deliverable:** technical
- **Time Estimate:** ~3 minutes

### Image optimization audit

- **Name:** `image_optimization`
- **Database Table:** `image_optimization`
- **Execution Type:** llm
- **Required:** Yes
- **Dependencies:** crawl
- **Feeds Deliverable:** technical
- **Time Estimate:** ~5 minutes

### GSC URL inspection

- **Name:** `gsc_url_inspection`
- **Database Table:** `url_inspections`
- **Execution Type:** subprocess
- **Required:** No
- **Dependencies:** crawl
- **Feeds Deliverable:** technical
- **Time Estimate:** ~10 minutes
- **Command:** `python skills/gsc-url-inspection/gsc_inspect.py --domain {domain} --property {gsc_property} --campaign-id {campaign_id} --account {gsc_account} --crawl {crawl_path}`

## Phase 3: Content & Structure Analysis

**Steps:** 7 active, 0 inactive
**Estimated Time:** ~33 minutes

| Step | Display Name | Database Table | Execution | Dependencies |
|------|--------------|----------------|-----------|--------------|
| ✓ `content_uniqueness` | Content uniqueness check | `content_uniqueness` | subprocess | crawl |
| ✓ `thin_content` | Thin content detection | `thin_content` | llm | crawl |
| ✓ `content_freshness` | Content freshness analysis | `content_freshness` | llm | crawl, gsc_pull |
| ✓ `blog_detection` | Blog detection | `blog_detection` | subprocess | crawl |
| ✓ `widget_detection` | Widget detection | `widget_detection` | subprocess | crawl |
| ✓ `content_disposition` | Content disposition analysis | `content_dispositions` | subprocess | crawl, content_uniqueness |
| ✓ `discover_audit` | Google Discover audit | `discover_scores` | llm | crawl |

### Content uniqueness check

- **Name:** `content_uniqueness`
- **Database Table:** `content_uniqueness`
- **Execution Type:** subprocess
- **Required:** Yes
- **Dependencies:** crawl
- **Feeds Deliverable:** content
- **Time Estimate:** ~7 minutes
- **Command:** `python tools/content_uniqueness_check.py --crawl {crawl_path} --client {client} --campaign-id {campaign_id}`

### Thin content detection

- **Name:** `thin_content`
- **Database Table:** `thin_content`
- **Execution Type:** llm
- **Required:** Yes
- **Dependencies:** crawl
- **Feeds Deliverable:** content
- **Time Estimate:** ~4 minutes

### Content freshness analysis

- **Name:** `content_freshness`
- **Database Table:** `content_freshness`
- **Execution Type:** llm
- **Required:** Yes
- **Dependencies:** crawl, gsc_pull
- **Feeds Deliverable:** content
- **Time Estimate:** ~6 minutes

### Blog detection

- **Name:** `blog_detection`
- **Database Table:** `blog_detection`
- **Execution Type:** subprocess
- **Required:** Yes
- **Dependencies:** crawl
- **Feeds Deliverable:** content
- **Time Estimate:** ~3 minutes
- **Command:** `python skills/blog-identification/detect_blog.py --crawl {crawl_path} --audit-id {audit_id} --client {client}`

### Widget detection

- **Name:** `widget_detection`
- **Database Table:** `widget_detection`
- **Execution Type:** subprocess
- **Required:** Yes
- **Dependencies:** crawl
- **Feeds Deliverable:** content
- **Time Estimate:** ~4 minutes
- **Command:** `python tools/widget_detector.py --crawl {crawl_path} --audit-id {audit_id} --client {client}`

### Content disposition analysis

- **Name:** `content_disposition`
- **Database Table:** `content_dispositions`
- **Execution Type:** subprocess
- **Required:** Yes
- **Dependencies:** crawl, content_uniqueness
- **Feeds Deliverable:** content
- **Time Estimate:** ~5 minutes
- **Command:** `python tools/content_disposition.py --crawl {crawl_path} --audit-id {audit_id} --client {client}`

### Google Discover audit

- **Name:** `discover_audit`
- **Database Table:** `discover_scores`
- **Execution Type:** llm
- **Required:** Yes
- **Dependencies:** crawl
- **Feeds Deliverable:** content
- **Time Estimate:** ~4 minutes

## Phase 4: Keyword & Ranking Analysis

**Steps:** 4 active, 0 inactive
**Estimated Time:** ~26 minutes

| Step | Display Name | Database Table | Execution | Dependencies |
|------|--------------|----------------|-----------|--------------|
| ✓ `keyword_mapping` | Keyword-to-page mapping | `keyword_page_map` | subprocess | crawl, gsc_pull, aa_rankings |
| ✓ `cannibalization` | Keyword cannibalization analysis | `url_cannibalization` | llm | keyword_mapping |
| ✓ `consolidation` | Page consolidation recommendations | `consolidation_recommendations` | subprocess | cannibalization, content_uniqueness |
| ✓ `featured_snippets` | Featured snippet opportunities | `featured_snippet_opps` | llm | gsc_pull, aa_rankings |

### Keyword-to-page mapping

- **Name:** `keyword_mapping`
- **Database Table:** `keyword_page_map`
- **Execution Type:** subprocess
- **Required:** Yes
- **Dependencies:** crawl, gsc_pull, aa_rankings
- **Feeds Deliverable:** keywords
- **Time Estimate:** ~8 minutes
- **Command:** `python skills/keyword-page-mapper/map_keywords.py --crawl {crawl_path} --audit-id {audit_id} --client {client} --campaign-id {campaign_id}`

### Keyword cannibalization analysis

- **Name:** `cannibalization`
- **Database Table:** `url_cannibalization`
- **Execution Type:** llm
- **Required:** Yes
- **Dependencies:** keyword_mapping
- **Feeds Deliverable:** keywords
- **Time Estimate:** ~6 minutes

### Page consolidation recommendations

- **Name:** `consolidation`
- **Database Table:** `consolidation_recommendations`
- **Execution Type:** subprocess
- **Required:** Yes
- **Dependencies:** cannibalization, content_uniqueness
- **Feeds Deliverable:** keywords
- **Time Estimate:** ~7 minutes
- **Command:** `python skills/page-consolidation-analyzer/analyze.py --crawl {crawl_path} --audit-id {audit_id} --client {client}`

### Featured snippet opportunities

- **Name:** `featured_snippets`
- **Database Table:** `featured_snippet_opps`
- **Execution Type:** llm
- **Required:** Yes
- **Dependencies:** gsc_pull, aa_rankings
- **Feeds Deliverable:** keywords
- **Time Estimate:** ~5 minutes

## Phase 5: Entity & Semantic Analysis

**Steps:** 4 active, 0 inactive
**Estimated Time:** ~31 minutes

| Step | Display Name | Database Table | Execution | Dependencies |
|------|--------------|----------------|-----------|--------------|
| ✓ `entity_analysis` | Entity analysis | `page_entities` | subprocess | crawl |
| ✓ `semantic_audit` | Semantic SEO audit | `recommendations` | llm | crawl, entity_analysis |
| ✓ `linguistic_context` | Linguistic context mapping | `context_maps` | subprocess | crawl |
| ✓ `topical_authority` | Topical authority analysis | `topical_authority` | llm | crawl, keyword_mapping |

### Entity analysis

- **Name:** `entity_analysis`
- **Database Table:** `page_entities`
- **Execution Type:** subprocess
- **Required:** Yes
- **Dependencies:** crawl
- **Feeds Deliverable:** content
- **Time Estimate:** ~10 minutes
- **Command:** `python tools/entity_analyzer.py full --urls {top_urls} --cache {output_dir}/{client}-entity-graph.json --output {output_dir}/{client}-entities.json`

### Semantic SEO audit

- **Name:** `semantic_audit`
- **Database Table:** `recommendations`
- **Execution Type:** llm
- **Required:** Yes
- **Dependencies:** crawl, entity_analysis
- **Feeds Deliverable:** content
- **Time Estimate:** ~8 minutes

### Linguistic context mapping

- **Name:** `linguistic_context`
- **Database Table:** `context_maps`
- **Execution Type:** subprocess
- **Required:** Yes
- **Dependencies:** crawl
- **Feeds Deliverable:** content
- **Time Estimate:** ~6 minutes
- **Command:** `python tools/linguistic_context_mapper.py --crawl {crawl_path} --audit-id {audit_id} --client {client}`

### Topical authority analysis

- **Name:** `topical_authority`
- **Database Table:** `topical_authority`
- **Execution Type:** llm
- **Required:** Yes
- **Dependencies:** crawl, keyword_mapping
- **Feeds Deliverable:** content
- **Time Estimate:** ~7 minutes

## Phase 6: Link & Architecture Analysis

**Steps:** 4 active, 0 inactive
**Estimated Time:** ~18 minutes

| Step | Display Name | Database Table | Execution | Dependencies |
|------|--------------|----------------|-----------|--------------|
| ✓ `pagerank` | PageRank analysis | `pagerank_scores` | subprocess | crawl |
| ✓ `internal_link_depth` | Internal link depth analysis | `internal_link_depth` | llm | crawl |
| ✓ `orphan_pages` | Orphan page detection | `orphan_pages` | llm | crawl, gsc_pull |
| ✓ `backlink_profile` | Backlink profile analysis | `backlink_profile` | llm | aa_rankings |

### PageRank analysis

- **Name:** `pagerank`
- **Database Table:** `pagerank_scores`
- **Execution Type:** subprocess
- **Required:** Yes
- **Dependencies:** crawl
- **Feeds Deliverable:** links
- **Time Estimate:** ~5 minutes
- **Command:** `python skills/pagerank-power-series/pagerank.py --crawl {crawl_path} --audit-id {audit_id} --output {output_dir}/{client}-pagerank.json`

### Internal link depth analysis

- **Name:** `internal_link_depth`
- **Database Table:** `internal_link_depth`
- **Execution Type:** llm
- **Required:** Yes
- **Dependencies:** crawl
- **Feeds Deliverable:** links
- **Time Estimate:** ~4 minutes

### Orphan page detection

- **Name:** `orphan_pages`
- **Database Table:** `orphan_pages`
- **Execution Type:** llm
- **Required:** Yes
- **Dependencies:** crawl, gsc_pull
- **Feeds Deliverable:** links
- **Time Estimate:** ~3 minutes

### Backlink profile analysis

- **Name:** `backlink_profile`
- **Database Table:** `backlink_profile`
- **Execution Type:** llm
- **Required:** Yes
- **Dependencies:** aa_rankings
- **Feeds Deliverable:** links
- **Time Estimate:** ~6 minutes

## Phase 7: Quality & Scoring

**Steps:** 3 active, 1 inactive
**Estimated Time:** ~22 minutes

| Step | Display Name | Database Table | Execution | Dependencies |
|------|--------------|----------------|-----------|--------------|
| ✓ `qrg_scoring` | Quality Rater Guidelines scoring | `qrg_scores` | llm | crawl |
| ✓ `geo_scoring` | Geographic relevance scoring | `geo_scores` | llm | crawl |
| ✗ `abcd_scoring` | ABCD scoring | `abcd_scores` | subprocess | crawl |
| ✓ `unified_gap` | Unified gap analysis | `ranking_gaps` | subprocess | keyword_mapping, entity_analysis, semantic_audit, pagerank |

### Quality Rater Guidelines scoring

- **Name:** `qrg_scoring`
- **Database Table:** `qrg_scores`
- **Execution Type:** llm
- **Required:** Yes
- **Dependencies:** crawl
- **Feeds Deliverable:** scoring
- **Time Estimate:** ~9 minutes

### Geographic relevance scoring

- **Name:** `geo_scoring`
- **Database Table:** `geo_scores`
- **Execution Type:** llm
- **Required:** Yes
- **Dependencies:** crawl
- **Feeds Deliverable:** scoring
- **Time Estimate:** ~5 minutes

### Unified gap analysis

- **Name:** `unified_gap`
- **Database Table:** `ranking_gaps`
- **Execution Type:** subprocess
- **Required:** Yes
- **Dependencies:** keyword_mapping, entity_analysis, semantic_audit, pagerank
- **Feeds Deliverable:** scoring
- **Time Estimate:** ~8 minutes
- **Command:** `python tools/unified_gap_analyzer.py --crawl {crawl_path} --audit-id {audit_id} --client {client} --campaign-id {campaign_id}`

## Phase 8: Competitive Context

**Steps:** 1 active, 0 inactive
**Estimated Time:** ~7 minutes

| Step | Display Name | Database Table | Execution | Dependencies |
|------|--------------|----------------|-----------|--------------|
| ✓ `competitor_serp` | Competitor SERP analysis | `competitor_serp` | llm | keyword_mapping |

### Competitor SERP analysis

- **Name:** `competitor_serp`
- **Database Table:** `competitor_serp`
- **Execution Type:** llm
- **Required:** Yes
- **Dependencies:** keyword_mapping
- **Feeds Deliverable:** competitive
- **Time Estimate:** ~7 minutes
