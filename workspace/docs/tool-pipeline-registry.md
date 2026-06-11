# Tool Pipeline Registry — Master Reference
_Last updated: 2026-03-24_

## Phase 1: Data Collection
| # | Tool | Actual Path | DB Table | Produces Recs | Status |
|---|------|-------------|----------|--------------|--------|
| 1 | Site Crawler | skills/seo-crawler/crawl.py | page_html, page_body_text | No (raw data) | ✅ Active |
| 2 | Blog Identifier | skills/blog-identification/blog_identifier.py | blog_detection | No | ✅ Active |
| 3 | Content Uniqueness Check | tools/content_uniqueness_check.py | content_uniqueness | No | ✅ Active |
| 4 | Technical SEO Check | tools/technical_seo_check.py | technical_seo_checks, recommendations | Yes | ✅ Active |
| 5 | Page Consolidation Analyzer | skills/page-consolidation-analyzer/analyzer.py | page_embeddings, page_similarities, consolidation_recommendations | Yes | ✅ Active |
| 6 | GSC Pull | tools/gsc_smart_pull.py | gsc_query_data | No | ✅ Active |
| 7 | GA4 Pull | tools/ga4_pull_to_db.py | ga4_metrics | No | ✅ Active |
| 8 | GSC URL Inspection | skills/gsc-url-inspection/gsc_inspect.py | url_inspections | No | ✅ Active |
| 9 | Entity Analysis | tools/entity_analyzer.py | page_entities, entity_gaps | No | ✅ Active |
| 10 | PageSpeed Check | tools/pagespeed_check.py | pagespeed_scores, recommendations | Yes | ✅ Active | **Last step in Tier 2. SERVICE PAGES ONLY by default.** |
| 11 | Schema Verification | skills/schema-verification/verify.py | schema_validation | No | ✅ Active |
| 12 | Google Discover Audit | skills/google-discover-audit/scripts/discover_audit.py | discover_scores | No | ✅ Active |
| 13 | Widget Detection | tools/widget_detector.py | widget_detection | No | ✅ Active |
| 14 | Redirect Check | tools/redirect_analyzer.py | redirect_chains | No | ✅ Active |
| 15 | Backlink Profile | tools/backlink_profiler.py | backlink_profile | Yes | ✅ Active |
| 15b | **SEMrush Backlink Pull** | Browser automation (semrush.com/analytics/backlinks) | backlink_profile (update) | Yes | ✅ MANDATORY — AA API often returns 0; SEMrush is fallback. Hook blocks delivery if backlink_profile has 0 referring_domains. |
| 16 | Thin Content Detection | tools/thin_content_detector.py | thin_content | No | ✅ Active |
| 17 | Internal Link Depth | tools/internal_link_depth_checker.py | internal_link_depth | No | ✅ Active |
| 18 | Orphan Page Detection | tools/orphan_detector.py | orphan_pages | No | ✅ Active |
| 19 | Sitemap Audit | tools/sitemap_auditor.py | sitemap_analysis | No | ✅ Active |

## Phase 2: Analysis
| # | Tool | Actual Path | DB Table | Produces Recs | Status |
|---|------|-------------|----------|--------------|--------|
| 20 | Keyword Page Mapper | skills/keyword-page-mapper/map_keywords.py | keyword_page_map | No | ✅ Active |
| 21 | Semantic SEO Audit | skills/semantic-seo-audit/scripts/semantic_score.py | qrg_scores, recommendations | Yes | ✅ Active |
| 22 | PageRank Power Series | skills/pagerank-power-series/analyze.py | pagerank_scores | No | ✅ Active |
| 23 | URL Cannibalization Check | tools/ranking_gap_analyzer.py | url_cannibalization | Yes | ✅ Active |
| 24 | Entity Focus Check | tools/entity_gap_analyzer.py | entity_page_focus, entity_cannibalization | Yes | ✅ Active |
| 25 | GEO Audit v2.0 | skills/geo-audit/geo_scan.py | geo_scores | Yes | ✅ Active |
| 26 | QRG / E-E-A-T Audit | skills/content-auditing-qrg/qrg_score.py + tools/qrg_scorer.py | qrg_scores, recommendations | Yes | ✅ Active |
| 27 | ABCD Creative Effectiveness | tools/abcd_scorer.py | abcd_scores | No | ✅ Active |
| 28 | Competitor SERP Analysis | tools/competitor_serp_analyzer.py | competitor_serp | No | ✅ Active |
| 29 | Topical Authority Mapping | tools/topical_authority_mapper.py | topical_authority | No | ✅ Active |
| 30 | Content Rec Analysis | tools/content_rec_analyzer.py | recommendations (enriched) | No | ✅ Active |
| 31 | Content Disposition Engine | tools/content_disposition.py | content_dispositions, recommendations | Yes | ✅ Active |

## Phase 3: Output
| # | Tool | Actual Path | DB Table | Produces Recs | Status |
|---|------|-------------|----------|--------------|--------|
| 32 | Implementation Guide Generator | tools/generate_implementation_guide.py | N/A (reads DB) | No (output only) | ✅ Active |
| 35 | Pre-Doc Quality Gate | hooks/pre-doc-quality-gate.py | N/A (validates DB) | No (gate) | ✅ Active |
| 36 | Doc Review (Opus Pass) | tools/doc_review.py | N/A (reads doc) | No (review) | ✅ Active |

## Universal Pipeline Workflow

**`tools/audit-pipeline-v2.lobster`** — Canonical production workflow for ALL audits. Handles setup, collection, analysis, rewrite/recommendation quality gates, doc generation, hooks, and doc review.

**Legacy reference:** `tools/audit_pipeline.py` remains in the repo as a legacy/reference runner, but it is no longer the default production entrypoint.

**`tools/audit_intake_packet.py`** — Mandatory Phase 0 intake questionnaire for every Lobster audit. It writes the pre-crawl intake packet and blocks live data pulls until [REDACTED_NAME] confirms client/context/CMS/Shopify fields.

**`tools/shopify_scope_gate.py`** — Mandatory Phase 0 scope gate in Lobster. It asks/validates whether Shopify/ecommerce applies, stores `shopify_audit=true/false` in audit notes, and writes the answer to `shopify_audit_scope`.

**`tools/shopify_audit_db.py`** — Idempotent schema helper for the conditional Shopify audit layer. It creates/verifies Shopify evidence tables in `data/rankings.db` and provides the `shopify_audit_scope` upsert used by the Phase 0 gate.

**`tools/audit_confusion_sweep.py`** — Blocking source-layer confusion gate in Lobster and `run_hooks.py`. It runs once after Phase 1 foundation data and before smart suggestion generation, then again after source actions/rewrites are materialized and before document generation. It fails on cross-client/entity bleed, cross-industry language, protected/template module edit surfaces, keyword-target source mismatches, and conflicting renderable source rows.

**Rec generators baked in (Phase 4):**
- H1 analysis (missing, brand-in-H1, too long, no location)
- Semantic triple analysis (brand+service+location in sections)
- Interlink analysis (sibling cross-links, article→service links)
- Orphan page fixes
- Cannibalization fixes (keyword conflicts)
- PageSpeed fixes (CWV issues)
- PageRank equity boosts (low-equity priority pages)
- Redirect chain fixes (multi-hop, 302s)
- Thin content expansion

**Phase gates:**
- Phase 2: Data quality (all tables populated, PageRank varies)
- Phase 3: Rec quality (no junk URLs, no dupes, recs exist)

**Flags:**
- `--skip-tools` — Skip tool execution, just generate recs from existing data
- `--skip-recs` — Skip rec generation, just run tools

## Phase 4.6: Content Rewrite Generation
| # | Tool | Actual Path | DB Table | Produces Recs | Status |
|---|------|-------------|----------|--------------|--------|
| 33 | H1/H2 Rewriter | tools/h1_h2_rewriter.py | content_rewrites | No (enriches recs) | ✅ Active |
| 34 | Content Writing Rules | tools/content_writing_rules.py | N/A (shared module) | N/A | ✅ Active |

### Content Writing Rules — MANDATORY FOR ALL LLM-GENERATED CONTENT

Every tool that generates content (H1s, H2s, FAQs, meta descriptions, opening paragraphs, section rewrites) MUST:

1. **Import `content_writing_rules.py`** and include `CONTENT_WRITING_SYSTEM_PROMPT` in every LLM system message
2. **Read the actual page content** — pull at least 500 chars of body text as a tone sample
3. **Match the voice** — if the page is formal, write formal. If conversational, match that.
4. **Apply semantic SEO** — entity salience, natural keyword placement, topical relevance
5. **Run `validate_content()`** on every generated output before saving to DB
6. **No AI slop** — banned phrases list in `content_writing_rules.py` is the source of truth

**Tools currently wired:**
- `tools/h1_h2_rewriter.py` — H1 rewrites
- `tools/rewrite_generator.py` — meta descriptions, opening paragraphs, H2s, section rewrites
- Future: `tools/faq_generator.py`

**If you build a new tool that writes content, it MUST import and use `content_writing_rules.py`. No exceptions.**

## Available But Not In Pipeline
| Tool | Path | What It Does | Should Add? |
|------|------|--------------|------------|
| Unified Gap Analyzer | tools/unified_gap_analyzer.py | Combines entity analyzer + linguistic context mapper | 💡 Maybe - overlaps with existing tools |
| Featured Snippet Finder | tools/featured_snippet_finder.py | Find featured snippet opportunities | 💡 Maybe - opportunity identification |
| Content Freshness Checker | tools/content_freshness_checker.py | Analyze content age and freshness | 💡 Maybe - content maintenance |
| Image Auditor | tools/image_audit.py | Audit images for alt text, dimensions, optimization | 💡 Maybe - technical SEO |
| Cannibalization Detector | tools/cannibalization_detector.py | Advanced keyword cannibalization detection | 💡 Maybe - already covered by ranking_gap_analyzer |

## Utility Tools (Not Pipeline Components)
| Tool | Path | What It Does |
|------|------|--------------|
| Audit Status Checker | tools/audit_status.py | Check status of audits in database |
| Audit Integrity Checker | tools/audit_integrity_checker.py | Validate audit data integrity |
| Meeting Reminders | tools/meeting_reminders.py | Calendar-based meeting reminder system |
| Patient Lead Processor | tools/process_patient_leads.py | NY Metro Vein patient lead processing |
| Email Utilities | tools/send_email.py | Email sending utilities |
| DB Viewer | tools/db-viewer/server.py | Web-based database viewer |
| Google OAuth Setup | tools/google_oauth_login.py | Google API authentication setup |
| MD to DOCX Converter | tools/md_to_docx.py | Convert Markdown to Word documents |
| MD to Google Doc | tools/md_to_google_doc.py | Upload Markdown to Google Docs |
| Schema Zone Entity | tools/schema_zone_entity.py | Schema.zone entity analysis tool |
| Entity DB Management | tools/entity_db.py | Entity database management utilities |
| Security Scanner | tools/security-scan.py | Security vulnerability scanning |

## Tool Status Definitions
- ✅ **Active**: Tool exists, documented, works as expected
- ⚠️ **Needs Fix**: Tool exists but has issues (import errors, missing dependencies)
- ❌ **Broken**: Tool exists but doesn't work
- 🔍 **Missing**: Referenced in pipeline but file doesn't exist
- 💡 **Candidate**: Exists but not in pipeline, could be added

## Pipeline Name → Actual File Mappings
These tools were referenced in the audit workflow with incorrect names (now fixed):
- ~~`schema_validation.py`~~ → `skills/schema-verification/verify.py` ✅ Fixed
- ~~`discover_audit.py`~~ → `skills/google-discover-audit/scripts/discover_audit.py` ✅ Fixed
- ~~`semantic_score.py`~~ → `skills/semantic-seo-audit/scripts/semantic_score.py` ✅ Fixed
- ~~`content_analysis.py`~~ → 🔍 **MISSING** (replaced with `content_rec_analyzer.py`)
- ~~`abcd_creative_score.py`~~ → `tools/abcd_scorer.py` ✅ Fixed
- ~~`gsc_url_inspection.py`~~ → `skills/gsc-url-inspection/gsc_inspect.py` ✅ Fixed

## Summary Statistics
- **Total Tools Found**: 89 Python files across tools/ and skills/
- **Pipeline Tools**: 32 tools across 3 phases
- **Active Pipeline Tools**: 32/32 (100%)
- **Tools with DB Output**: 31/32 (97% - only guide generator is output-only)
- **Tools that Produce Recommendations**: 12/32 (38%)
- **Missing/Broken Tools**: 0 (all pipeline tools verified working)
- **Candidate Tools Available**: 5 tools could be added to pipeline
- **Utility Tools**: 15+ supporting tools for various functions

## Key Findings
1. **All pipeline tools exist and are functional** - no missing core components
2. **Tool paths in generator mappings were outdated** - now corrected
3. **Audit workflow already used correct paths** - no changes needed there
4. **Strong coverage across all audit phases** - from data collection through output
5. **Good separation of concerns** - clear distinction between pipeline and utility tools
6. **Comprehensive DB integration** - 31 of 32 tools write to database
7. **Ready for expansion** - several candidate tools available if needed

## Recommendations for Pipeline Enhancement
1. **Add Content Freshness Checker** - useful for content maintenance recommendations
2. **Consider Featured Snippet Finder** - opportunity identification for competitive keywords
3. **Evaluate Unified Gap Analyzer** - may provide additional insights beyond current entity analysis
4. **Regular tool audit** - quarterly review to ensure all tools remain functional and relevant
