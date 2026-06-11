# Failure History

Generated from the local issue database and sanitized for external code review.
This is not a raw database export. Client names, people, URLs, emails, and token-like strings are redacted.

## [REDACTED_NAME] Audit 48 verified-live implementation actions must render as completed

- **Bug Key:** `[REDACTED_NAME]48-verified-live-items-render-pending-2026-05-13`
- **Status:** fixed
- **Severity:** medium
- **Component:** implementation guide renderer / implementation_actions status handling

**Description:** Four homepage implementation_actions are status=verified_live, but regeneration risked presenting them as new pending work if renderer only used recommendations.status or ignored implementation_actions.status.

**Evidence:** DB check showed implementation_actions audit_id=48 ids 321358, 321359, 321360, 321361 have status verified_live for homepage title/meta/H1/H2. recommendations table remains all pending.

**Expected Behavior:** Regenerated doc should label verified_live items as completed/verified live rather than active implementation tasks.

**Fix Plan:** Before final regen, ensure renderer reads implementation_actions.status and outputs completed/verified state for verified_live rows.

## Pages with hidden/source-only text need per-page Section 3 critical alert, not just site-wide SW-10A

- **Bug Key:** `[REDACTED_NAME]48-per-page-hidden-text-alert-missing-2026-05-13`
- **Status:** fixed
- **Severity:** high
- **Component:** Section 3 critical issues renderer / section_renderers.py

**Description:** SW-10A surfaces hidden heading issues at the site-wide level, but individual pages that have hidden text (Welcome to our Page H2, sr-only H1, etc.) do not get a per-page Section 3 Critical Issues alert. The implementer working on that page has no warning that hidden text exists and that their rewrite suggestions may be based on polluted heading data.

**Evidence:** [REDACTED_NAME] Audit 48: clitoral-hood-reduction page has "Welcome to our Page" H2 (hidden overlay) and a duplicated H1 from hidden text concatenation, but Section 3 shows no alert. H1 FIND shows garbage "Clitoral Hood Reduction Orange County Clitoral Hood Reduction Orange County" (75 chars) based on the polluted crawl H1.

**Expected Behavior:** Each page with hidden_heading_candidates or legacy suspicious headings must show a Section 3 Critical Issues alert: "⚠️ HIDDEN SOURCE-ONLY TEXT DETECTED — This page has hidden/modal/overlay heading text in the source code. Verify that H1/H2 data below is based on visible content, not hidden markup." Rewrite suggestions should not use the hidden/duplicated heading as FIND text.

**Fix Plan:** 1. Add per-page hidden text detection to Section 3 renderer in V5 section_renderers.py. 2. When hidden headings exist on a page, warn that heading data may be polluted. 3. Strip duplicated H1 text that comes from hidden+visible concatenation.

## Section 10 renders inbound internal-link actions under target page instead of source page

- **Bug Key:** `[REDACTED_NAME]48-inbound-links-under-target-page-2026-05-13`
- **Status:** fixed
- **Severity:** high
- **Component:** Section 10 internal link renderer / section_renderers.py

**Description:** Internal-link actions with target_url matching the current page were rendered as "Inbound Internal Link Support" under that target page section, telling the implementer to edit OTHER pages. Implementation instructions must group by source page (the page being edited).

**Evidence:** [REDACTED_NAME] Audit 48 before-after page Section 10 showed "Edit source page: /tag/vaginoplasty-los-angeles/page/3" with FIND/REPLACE instructions for that tag page. The implementer working on before-after cannot act on that.

**Expected Behavior:** Internal-link implementation instructions appear only under the source page section. Target pages should not render inbound link instructions at all; those edits belong to the source page.

**Fix Plan:** Removed the inbound/targeted link action rendering block from render_s10 in V5 section_renderers.py. Source pages already include these cross-links in their own outbound Section 10.

## [REDACTED_NAME] Audit 48 split opening rewrite and semantic support into confusing separate tasks

- **Bug Key:** `[REDACTED_NAME]48-opening-rewrite-semantic-support-split-2026-05-13`
- **Status:** fixed
- **Severity:** high
- **Component:** Section 8 content implementation renderer

**Description:** Before/after page DB 341077 rewrote the opening paragraph, while semantic triple DB 601111 still rendered as a separate fold-in/ADD item. The implementer could not tell whether to edit the newly rewritten paragraph again.

**Evidence:** [REDACTED_NAME] screenshot: DB 341077 opening rewrite did not include “Vaginoplasty involves vaginal cosmetic surgery.” DB 601111 rendered separately as semantic support.

**Expected Behavior:** Opening-targeted semantic support must be baked into the opening replacement text and shown as covered by the opening rewrite DB IDs, not rendered as a separate mystery task.

**Fix Plan:** Patched tools/generate_implementation_guide.py to fold opening-targeted semantic support items into the opening replacement and show folded semantic DB IDs. Verify on regen.

## [REDACTED_NAME] Audit 48 hidden/source-only alert must include new hidden H1 finding

- **Bug Key:** `[REDACTED_NAME]48-hidden-source-alert-needs-new-h1-2026-05-13`
- **Status:** open
- **Severity:** high
- **Component:** audit rendering SW-10A / Section 3B

**Description:** The current [REDACTED_NAME] audit surfaces 20 hidden/source-only Welcome to our Page H2 flags but was generated before the sr-only H1 parser fix, so the before/after hidden H1 is absent from SW-10A and Section 3B.

**Evidence:** hidden_content_checker on the original [REDACTED_NAME] full crawl reports 20 Welcome to our Page H2 issues. Single-page recrawl after parser fix reports the Before and After Photos hidden H1.

**Expected Behavior:** Regenerated audit should include the existing hidden H2 issues plus the sr-only hidden H1 warning in SW-10A / affected page Section 3B.

**Fix Plan:** Rerun crawl/hidden-content data for affected page or full crawl, then regenerate and verify hidden-content-check output includes the sr-only H1.

## [REDACTED_NAME] Audit 48 missed hidden descendant H1 inside span.sr-only

- **Bug Key:** `[REDACTED_NAME]48-hidden-descendant-h1-missed-2026-05-13`
- **Status:** fixed
- **Severity:** high
- **Component:** seo-crawler hidden content detection

**Description:** [REDACTED_NAME] before/after page had an H1 whose text lived inside <span class="sr-only">Before and After Photos</span>. The crawler/checker did not flag it because the hidden context closed before the H1 closed.

**Evidence:** [REDACTED_NAME] screenshot and single-page inspection for https://[REDACTED_NAME].com/cosmetic-gyn/before-after-pics/ showed hidden H1 text inside span.sr-only. Pre-fix full crawl only flagged Welcome to our Page H2 fallback rows.

**Expected Behavior:** Crawler should treat hidden descendants inside headings as hidden_heading_candidates and not allow them to silently enter normal heading analysis.

**Fix Plan:** Patched skills/seo-crawler/crawl.py to track hidden text fragments inside headings and emit hidden_heading_candidates with ancestor tag/class. Recrawl/regen required for Audit 48.

## Phase 2 stores unfiltered thin/orphan/cannibalization/duplicate noise as implementation signals

- **Bug Key:** `phase2-unfiltered-noisy-signals-2026-04-28`
- **Status:** fixed
- **Severity:** high
- **Component:** audit-pipeline phase2 signal detectors

**Description:** Pacific audit 47 showed Phase 2 detectors writing raw diagnostic noise directly to downstream tables: thin content included non-actionable zero-word/system/redirect pages, cannibalization emitted hundreds of query-level pairwise rows, content uniqueness stored broad SIMILAR rows, and orphan detection included pages that should be filtered before implementation planning.

**Evidence:** Pacific audit 47 snapshot: thin_content=48 with 35 critical <100 words; orphan_pages=41; url_cannibalization=426 including 264 high; content_uniqueness=1539 including 1366 SIMILAR rows. Example cannibalization: ac repair east hollywood produced multiple raw overlapping URLs instead of one implementation-ready cluster/action. After patch validation on Pacific audit 47: thin_content=8 (0 critical), orphan_pages=22, content_uniqueness=194 (near-duplicate/duplicate only), url_cannibalization=84 clustered/actionable rows.

**Expected Behavior:** Phase 2 should store implementation-useful signals: indexable 200 pages only for thin/orphan checks, near-duplicate/duplicate content only by default, cannibalization clustered/deduped by intent with minimum demand threshold, and clear summaries for downstream action generation.

**Fix Plan:** Patch thin_content_detector, orphan_detector, content_uniqueness_check, and cannibalization_detector; rerun Pacific audit 47 Phase 2 checks; commit and log patch cabinet entry.

## SYSTEMIC: Semantic rewrite planner leaked home-services/remediation language into healthcare support items

- **Bug Key:** `semantic-rewrite-planner-local-service-home-services-contamination-2026-06-03`
- **Status:** fixed
- **Severity:** critical
- **Component:** semantic_rewrite_planner / industry-consistency hook / implementation_actions / semantic_rewrite_briefs

**Description:** Audit 49 [REDACTED_NAME] rendered Section 8 semantic support items for the vaginoplasty page that said the procedure starts with inspection of contamination, damage, and access conditions and can reduce air, pest, or property risk. This language came from deterministic local_service fallback triples in semantic_rewrite_planner, which treated local_service as home-services/remediation rather than an industry-neutral archetype.

**Evidence:** Affected examples: implementation_actions 366605 and 366606 on /cosmetic-gyn/vaginoplasty/; related contaminated rows 366628, 366629, and 366636. semantic_rewrite_briefs 500520 included the bad planned triples. Old title row 366599 also used clipped primary target Vaginoplasty Orange from the same stale source batch. Existing industry-consistency hook resolved Audit 49 as healthcare but passed because it did not ban pest/property/homeowner/remediation phrases.

**Expected Behavior:** Future semantic rewrite planning must never use home-services/remediation/property/pest language for healthcare or other non-home-service clients. Local-service fallbacks must be industry-neutral unless source evidence supports the domain-specific language. Active rows with cross-industry language must fail the industry-consistency hook before delivery.

**Fix Plan:** Patched semantic_rewrite_planner to remove homeowner/pest/property local-service fallback language, reject junk planned triples before merging/materialization, and generate neutral local-service support triples. Patched industry_validator with home-services contamination phrases. Patched industry-consistency to scan renderable rows while preserving suppressed/quarantined history. Cleaned Audit 49 source data: quarantined rows 366605, 366606, 366628, 366629, 366636; removed 8 dirty planned triples from semantic briefs 500510, 500515, 500517, 500520; superseded stale vaginoplasty rows 366599-366604 and 366607 so corrected manual QA rows render instead.

## SYSTEMIC: PageRank internal-link materializer used testimonial/review copy as editable placement

- **Bug Key:** `pagerank-internal-link-testimonial-placement-2026-06-03`
- **Status:** fixed
- **Severity:** critical
- **Component:** PageRank/internal-link materializer / implementation_actions / Section 10 QA hook

**Description:** Audit 49 Section 10 asked implementers to add internal links inside or immediately after protected testimonial/proof copy. Testimonials/reviews are not editable body copy and must never be used as FIND THIS TEXT anchors or insertion points.

**Evidence:** [REDACTED_NAME] screenshot showed Section 10 on /cosmetic-gyn/vaginoplasty/ asking to replace testimonial sentence "I found a family member in Marisol..." with appended internal-link sentences. Source DB confirmed active implementation_actions rows 375201, 375202, 375203, and 375204 used that testimonial sentence. Row 375663 also used patient-proof/outcome copy as an editable internal-link paragraph.

**Expected Behavior:** For all future audits, PageRank/internal-link actions must only use safe editable body copy. Testimonials, reviews, quoted patient/customer proof, CTA/form/gallery/nav/footer/template modules, and protected patient-outcome proof copy are ineligible. If no safe editable placement exists, suppress or quarantine the action instead of rendering a bad FIND/REPLACE.

**Fix Plan:** Fixed at source layer: tools/materialize_internal_link_actions.py now detects and excludes testimonial/review/protected proof copy before writing internal_link_add actions. hooks/pagerank-action-payload-contract.py now blocks active internal-link rows whose find_text or replace_text uses protected testimonial/review copy. Existing Audit 49 bad source rows were quarantined: 375201, 375202, 375203, 375204, 375663. Tests added in tools/tests/test_internal_link_materializer.py and tools/tests/test_pagerank_action_payload_contract.py. Docs and memory lesson updated.

## SYSTEMIC: Primary keyword selection/rendering ignored selected source target and lacked body-content validation

- **Bug Key:** `primary-keyword-selector-renderer-mismatch-no-body-validation-2026-06-03`
- **Status:** fixed
- **Severity:** critical
- **Component:** page keyword target selector / implementation guide renderer / audit QA hooks

**Description:** Audit 49 [REDACTED_NAME] exposed a systemic primary keyword failure. The source selector had a better page-level target for the vaginoplasty page, but the implementation guide renderer ignored page_keyword_targets and fell back to raw/high-impression GSC query data. The selector also did not sufficiently validate candidate keywords against actual page body content before locking the primary target. This allowed a broader adjacent query to appear as the client-facing primary keyword.

**Evidence:** Affected audit/page: Audit 49, /cosmetic-gyn/vaginoplasty/. Old rendered Section 1 showed Primary Keyword "vaginal rejuvenation los angeles". Source evidence supported a vaginoplasty target: AA showed "vaginoplasty orange" ranking #2 with the exact vaginoplasty URL; exact-URL GSC included "vaginoplasty orange county" with 26 impressions and avg position 13.0; page body/content had "vaginoplasty" 8 mentions, "vaginal rejuvenation" 1 mention, "vaginal loosening" 0, and "Los Angeles" 0 in paragraph copy. The old v3 doc now fails the new primary-keyword-target-consistency hook with 14 Section 1/source mismatches, including this page.

**Expected Behavior:** For all future audits, primary keyword selection must use Agency Analytics ranking URL evidence first, exact-URL GSC data second, and actual page body/headings/content validation before the target is locked. GA4 may judge page value/context but must not choose the keyword. Google Ads/search volume may only be fallback or tie-breaker. The implementation guide must render the selected page_keyword_targets source row and hooks must block rendered/source mismatches.

**Fix Plan:** Fixed in source layer. tools/page_keyword_target_selector.py now reads title/H1/meta plus H2s, H3s, paragraphs, and raw HTML fallback from crawl_pages, then adds body/content focus scoring that rewards candidates supported by page content and penalizes weak/adjacent topic matches. tools/generate_implementation_guide.py now renders Section 1 from page_keyword_targets before keyword_page_map/GSC fallback. Added hooks/primary-keyword-target-consistency.py and wired it into tools/run_hooks.py to block rendered primary keyword/source target disagreement. Updated keyword-target workflow/spec references to make body-content validation part of the permanent order. Added regression tests; focused selector rerun for the vaginoplasty page now stores primary_keyword_target "vaginoplasty orange county" with body-support reason. Patch cabinet entries: 262 primary-keyword-source-target-contract-2026-06-03 and 263 primary-keyword-body-content-validation-2026-06-03.

## SYSTEMIC: Heading rewrites (H1-H5) introduce topics with no supporting body copy underneath

- **Bug Key:** `systemic-h2-rewrite-no-body-coherence-check-2026-05-13`
- **Status:** verified
- **Severity:** critical
- **Component:** semantic rewrite planner / H2 materializer / Section 7-8 coordination

**Description:** Heading rewrites (H1 through H5) can introduce new topic concepts into a heading when there is no body content under that heading section that supports the new topic. The implementer changes the heading but the body still talks about something else, creating a heading-content mismatch. Applies to all heading levels.

**Evidence:** [REDACTED_NAME] clitoral-hood-reduction page: H2 changed to "Clitoral Hood Reduction Procedure and Recovery" but the body content under that heading has no recovery information. If recovery was the intent, Section 8 should have included a body content suggestion to add recovery content.

2026-05-13 H1 path verified: _render_rewrite_section now applies _heading_rewrite_quality_check to H1 implementation_actions. Regenerated Audit 48 H1 gate test doc passed pipeline validation (0 errors / 277 warnings), and heading-keyword-preservation + heading-body-coherence hooks passed.

**Expected Behavior:** When any heading (H1-H5) is rewritten: (1) Check the body content in that heading section. (2) If the new heading introduces concepts not present in the body, EITHER block the change, OR generate a companion Section 8 content addition for the missing body copy, OR explicitly flag it.

**Fix Plan:** Add body-heading coherence validation to ALL heading materializers (H1-H5) and a post-materialization check: (1) Parse body content under each heading section boundary, (2) Extract key concepts from the proposed new heading, (3) Check if those concepts appear in the body text, (4) If missing, adjust the heading to match existing body or generate a paired content addition. Also add as a hook.

## SYSTEMIC: Heading rewrites (H1-H5) drop intentional keyword variants without checking search data

- **Bug Key:** `systemic-h2-rewrite-drops-intentional-keywords-2026-05-13`
- **Status:** verified
- **Severity:** critical
- **Component:** semantic rewrite planner / H2 materializer / rewrite_planning_pipeline

**Description:** Heading rewrites (H1 through H5) generated from the semantic brief can remove terms that were intentionally placed in headings because people search for them. The rewriter does not cross-reference current heading terms against GSC query data before dropping them. Applies to all heading levels, not just H2.

**Evidence:** [REDACTED_NAME] clitoral-hood-reduction page: H2 "Minimally Invasive Clitoropexy" rewritten to "Clitoral Hood Reduction Procedure and Recovery" — dropped "Clitoropexy" which is a keyword variant patients search for. DB ID 318426.

2026-05-13 H1 path verified: _render_rewrite_section now applies _heading_rewrite_quality_check to H1 implementation_actions. Regenerated Audit 48 H1 gate test doc passed pipeline validation (0 errors / 277 warnings), and heading-keyword-preservation + heading-body-coherence hooks passed.

**Expected Behavior:** Before finalizing any heading rewrite (H1-H5), cross-reference each term in the current heading against GSC impressions/clicks. If a term has search demand, it must be preserved in the new heading OR the rewrite must explicitly justify the removal with evidence that the replacement captures the same queries.

**Fix Plan:** Add a keyword-preservation gate to ALL heading rewrite materializers (H1-H5): (1) Extract unique terms from current heading, (2) Check GSC query data for those terms, (3) If any term has impressions > 0, flag it as intentional and require the rewritten heading to include it or a direct synonym. (4) Add this as a hook check too.

## [REDACTED_NAME] Audit 48 SpyFu table rendered placeholder zero rows as benchmark data

- **Bug Key:** `[REDACTED_NAME]48-spyfu-placeholder-zero-rows-passed-2026-05-13`
- **Status:** fixed
- **Severity:** critical
- **Component:** SpyFu competitor data gate / SW-1 competitor overview

**Description:** SpyFu auto-discovery returned no competitors, but manual fallback competitor rows with zero organic keywords/clicks were inserted and passed the row-count gate. SW-1 then rendered zeros as if real SpyFu data existed.

**Evidence:** data/rankings.db spyfu_competitor_overview audit_id=48 had 6 rows; 5 competitor rows used source_url manual-phase0-competitor-set and all-zero metrics. [REDACTED_NAME] screenshot flagged missing SpyFu rank/organic keyword/click data.

**Expected Behavior:** SpyFu rows must be browser-collected from spyfu.com and include at least one real competitor row with non-zero SpyFu metrics, or the audit must block/label unavailable.

**Fix Plan:** Patched hooks/competitor-data-required.py and tools/verify_pipeline_output.py to fail manual/fallback/all-zero SpyFu rows. Need rerun SpyFu collection before final regen can pass.

## H2 rewrite planner allowed flat crawl headings/template modules into implementation actions

- **Bug Key:** `rewrite-h2-flat-heading-template-leak-2026-05-01`
- **Status:** fixed
- **Severity:** critical
- **Component:** semantic rewrite planner / implementation action materializer / delivery gates

**Description:** Rewrite actions used crawl_pages.h2s as a flat list without requiring editable main-content classification. CTA, request-service, FAQ, social/follow, testimonial, and service-card headings could become H2 rewrite instructions or current_text context even when they were not page-section headings that implementers should rewrite.

**Evidence:** Pacific audit 47 action 308511 used homepage crawl row 9555 h2 list including Need Help Now? Call Us!, Request Service, Follow Us:, All Frequently Asked Questions and generated generic H2 suggestions like Inspection Process Before Repair. [REDACTED_NAME] flagged these as nonsensical and not implementation-ready.

**Expected Behavior:** Title/meta/H1/H2/body rewrite actions must be generated only after approved keyword map. H2 rewrite actions must use exact live/editable main-content headings or be quarantined as needs_human_review. Template/module headings must not render as implementation instructions.

**Fix Plan:** Add global H2 headline gate in materialize_semantic_actions and pre-delivery hook logic: classify obvious template/module headings, require current heading mapping, quarantine generic/unmapped H2 semantic brief actions, and log patch cabinet entry. Do not regenerate audit until fix is verified.
