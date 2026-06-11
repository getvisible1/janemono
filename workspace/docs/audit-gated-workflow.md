# Gated Audit Workflow
### "Slow is smooth, smooth is fast."

_Created: March 6, 2026. Born from the OC audit disaster._

---

## Philosophy

**Quality over speed. Always.**

Every phase has a GATE. You cannot pass the gate until:
1. The work in that phase is verified (automated + manual)
2. [REDACTED_NAME] has seen and approved the output
3. Results are stored in the database (not just files)

If [REDACTED_NAME] hasn't confirmed, you're not done with that phase. Period.

---

## Phase 0: Access Check (MANDATORY — before anything runs)

Before starting ANY audit, confirm access to these services with [REDACTED_NAME]:
1. **GSC URL Inspection** — Do we have admin/owner access to the client's GSC property? If not, can we get the service account (`[EMAIL_REDACTED]`) added? If NO → skip GSC URL Inspection, document as "no access" in the audit.
2. **GA4** — Do we have GA4 access for this client? If NO → content disposition runs without traffic data (lower confidence).
3. **WordPress** — Do we have WP REST API credentials? If NO → no interlink implementation possible.

**Ask [REDACTED_NAME] BEFORE running the pipeline. Do not discover access gaps mid-audit.**

## Phase 0b: Execution Plan (MANDATORY — before anything runs)

**HARD RULE: Every audit starts with a plan. Nothing executes until [REDACTED_NAME] approves it.**

Before running any data collection, analysis, or recommendations, send [REDACTED_NAME] an execution plan:

```
AUDIT PLAN: [Client Name]
Domain: [domain]
Campaign ID: [AA campaign ID]

PHASE 1: DATA COLLECTION
 ☐ Full crawl (--max-pages 0, estimated pages: X from sitemap)
 ☐ AA rankings pull (X keywords tracked)
 ☐ GSC pull (last 28 days, --max-rows 500000)
 ☐ GA4 pull (last 3 months)
 ☐ GSC URL Inspection? (Y/N) — runs index status check on all URLs via API
 ☐ Blog structure check (logical/non-logical URL structure)
 ☐ Boilerplate detection
 ☐ Competitor backlinks (SEMrush + SpyFu)
 ☐ Competitor crawl (top 3 competitors, 20 pages each)
 ☐ GA4 traffic pull
 ☐ Redirect check
 ☐ Widget detection (site uses [detected builder] — recommend Y/N)
 ☐ Blog identifier (if non-logical URL structure)
 ☐ Content uniqueness check (runs right after crawl — MANDATORY)
 ☐ Page consolidation analyzer (blog posts only, Gemini embeddings, >0.85 = merge)
 ☐ Entity analysis (all target pages via tools/entity_analyzer.py — MANDATORY, ~X min for Y pages)
 ☐ Entity overlap matrix (multi-page audits — identifies cannibalization by entity)

PHASE 2: ANALYSIS
 ☐ Keyword-page mapper
 ☐ Semantic triple scoring (entity-informed — uses Phase 1 entity data)
 ☐ Entity focus check (--internal)
 ☐ URL cannibalization (--cannibalization, requires GSC data)
 ☐ Ranking gap analysis
 ☐ PageRank Power Series analysis (skills/pagerank-power-series/analyze.py — content-only mode)
 ☐ Who/What/When/Why/How content completeness
 ☐ GEO audit v2.0 (skills/geo-audit/geo_scan.py — 0-100 per page, research-backed)
 ☐ QRG / E-E-A-T audit (skills/content-auditing-qrg/qrg_score.py — zero tokens, mandatory)

PHASE 3: RECOMMENDATIONS + IMPLEMENTATION GUIDE

KNOWN CONTEXT:
 - [Any known issues, previous audits, client notes from CONTEXT.md]
 - [GSC access: yes/no]
 - [CORA data available: yes/no]

QUESTIONS BEFORE I START:
 - [Any missing data, access, or decisions needed]

Estimated total time: [X minutes]
Approve this plan?
```

**WAIT for [REDACTED_NAME] to say "go" or adjust before running anything.**

If [REDACTED_NAME] modifies the plan (skip a step, add something, change priority), update the plan and confirm before executing.

---

## Phase 1: Data Collection

### Steps
1. **Full crawl** (`--max-pages 0`)
   - Verify: page count matches sitemap count
   - Verify: all service/location pages are in the crawl
   - Store: crawl session logged in `crawl_sessions` table
   
1b. **Blog identifier (CONDITIONAL — runs after crawl)**
   - Quick scan: do blog/article URLs follow a logical pattern (`/blog/`, `/articles/`, `/news/`)?
   - If non-logical structure: Run `python skills/blog-identification/blog_identifier.py --crawl <crawl.json>`
   - Results stored in `blog_detection` table. Used by Phase 1 step 1d (page consolidation).

1c. **Content uniqueness check (MANDATORY — runs immediately after crawl)**
   - Run: `python tools/content_uniqueness_check.py --crawl <crawl.json> --client <name> --campaign-id <id>`
   - Compares all pages within URL groups (services vs services, blog vs blog, etc.)
   - Also runs cross-group comparison and location-page detection
   - Verdicts: DUPLICATE (>90%), NEAR-DUPLICATE (75-90%), SIMILAR (50-75%), UNIQUE
   - Results stored in DB (`content_uniqueness` table) + JSON backup
   - **Zero tokens — pure Python**
   - **WHY THIS IS IN PHASE 1:** If pages are duplicates, we need to know BEFORE writing any recs. No point optimizing meta tags on a page that's a carbon copy of another page. Content rewrite becomes #1 priority.
   - **If duplicates found:** Flag in Gate 1 summary. These pages get "content rewrite" as their first recommendation in Phase 3, overriding all other rec types.

1d. **Technical SEO check (MANDATORY — runs immediately after content uniqueness)**
   - Run: `python tools/technical_seo_check.py --crawl <crawl.json> --output <client>-techseo.md --json <client>-techseo.json --audit-id N`
   - Zero tokens — pure Python analysis of crawler data
   - Per-page checks: title (missing/length/duplicate), meta description (missing/length/duplicate), canonical (missing/mismatch), H1 (missing/multiple/duplicate), heading hierarchy, image alt coverage, internal links, word count, schema presence, URL issues
   - Site-wide checks: duplicate titles/metas/H1s, orphan pages, coverage percentages
   - Failing checks → DB recs in `recommendations` table (category='technical_seo')
   - Results stored in `technical_seo_checks` table
   - **WHY IN PHASE 1:** Analyzes raw crawler data, so it belongs in data collection. These issues are often quick wins that should be fixed before content optimization.
   - **Findings feed into implementation guide as:** READY technical fixes (title length, meta missing, H1 missing, canonical errors, alt text, orphan page linking)

1e. **Page consolidation analyzer (BLOG POSTS ONLY — runs after technical check)**
   - Run: `python skills/page-consolidation-analyzer/analyzer.py` on blog posts only (use blog_detection data from step 1b)
   - Uses Gemini embeddings + cosine similarity to find semantically similar posts
   - **Only blog-to-blog comparison** — service pages are excluded (service + blog overlap is normal, not cannibalization)
   - Threshold: >0.85 similarity = MERGE recommendation. Below 0.85 = ignore.
   - Stores in DB: `page_embeddings`, `page_similarities`, `consolidation_recommendations`
   - Cost: Gemini embedding API (~$0.01 per 80 blog posts)
   - **WHY BLOG ONLY:** Running all pages flags 95% of pairs as similar (shared industry vocabulary). Blog-to-blog catches real fragmentation: 3 posts about the same topic competing for the same query.
   - **WHY IN PHASE 1:** Needs Gemini API calls. Running here avoids having to re-fetch content later. Results feed into Phase 2 cannibalization analysis and Phase 3 consolidation recs.
   - **Findings feed into implementation guide as:** READY recs (301 redirect secondary → primary) or BLOCKED recs (needs [REDACTED_NAME]/team decision on which post to keep)

2. **AA rankings pull**
   - Verify: keyword count in DB matches AA dashboard
   - Verify: all tracked keywords have positions
   
3. **GSC pull** (if available)
   - Verify: row count in DB after pull
   - **NOTE:** GSC page+date data also feeds content disposition engine in Phase 2
   
4. **GA4 pull** (if available)
   - Verify: row count in DB after pull
   - **NOTE:** GA4 page+date data also feeds content disposition engine in Phase 2

5. **GSC URL Inspection (OPTIONAL — ASK [REDACTED_NAME])**
   - **ASK:** "Want me to run GSC URL Inspection? It checks Google's index status for every URL (indexed, not indexed, canonical mismatches, redirects, sitemap issues). Takes a while since it runs in chunks of 30 URLs with API rate limits."
   - If yes: Run `python skills/gsc-url-inspection/gsc_inspect.py --domain <domain> --property <gsc_property> --campaign-id <id> --account <account> --crawl <crawl.json>`
   - **BLOCKING:** This step takes a long time (5-20 min for 100 pages, 30-90 min for 500+ pages). Run it as a background sub-agent.
   - **DO NOT proceed to Phase 2 until URL inspection is complete.** The data informs which pages are worth optimizing.
   - After completion, run `python skills/gsc-url-inspection/report.py` for the Excel report.
   - Cross-references sitemap vs crawl vs what Google actually knows.
   - Results stored in `url_inspections` table with `in_sitemap` flag.
   - **How this feeds the audit:**
     - Pages NOT indexed: first recommendation = fix indexing (before any content work)
     - Canonical mismatches: flag as priority technical issue
     - Sitemap pollution: recommend cleanup (taxonomy sitemaps, redirect URLs in sitemap)
     - Redirect URLs not in sitemap: deprioritize (working as intended)
   - If skipped: audit proceeds without index status data (recs assume all pages are indexed)

6. **Blog structure check (CONDITIONAL — renumbered from 5)**
   - After crawl completes, quick scan: do blog/article URLs follow a logical pattern (`/blog/`, `/articles/`, `/news/`, `/posts/`)?
   - Check crawl URLs for standard blog prefixes. If 80%+ of editorial content has a recognizable blog path, structure is LOGICAL, skip blog identifier.
   - If blog content lives at root URLs or non-standard paths (like rainmakingforlawyers.com), structure is NON-LOGICAL.
   - **If non-logical:** Run `python skills/blog-identification/blog_identifier.py --crawl <crawl.json>` as a MANDATORY step.
   - This classifies every page as blog/service/unclear so downstream analysis treats them correctly.
   - Results stored in `rankings.db` > `blog_detection` table.
   - **If logical:** Skip the identifier, just use URL pattern matching for blog/service split.

6. **Boilerplate detection**
   - Identify template zones (forms, reviews, footers, carousels)
   - Document which H2s are editable vs boilerplate
   - Compare H2s + paragraphs across all pages. 15%+ frequency = boilerplate

7. **Competitor backlink profiles (SEMrush + SpyFu)**
   - Pull from SEMrush Backlink Analytics for client AND top 3-5 competitors
   - Capture: authority score, referring domains, backlinks, organic traffic, follow/nofollow %, top anchors, RD by authority distribution, top countries, network health
   - Pull from SpyFu for cross-reference
   - Save to `clients/<name>-competitor-backlinks.json`
   - Build side-by-side comparison matrix
   - Identify backlink gap (domains competitors have that client doesn't)

8. **Competitor content crawl**
   - Crawl top 20 pages of each top competitor (--max-pages 20)
   - Compare: avg word count, H1 patterns, H2 patterns, schema types, opening paragraph patterns
   - Save to `clients/<name>-competitor-<domain>.json`

9. **GA4 traffic pull**
   - Run `tools/ga4_pull_to_db.py --client <name> --months 3`
   - Identify: top pages by organic sessions, zero-traffic pages with tracked keywords, high bounce pages, engagement patterns
   - This drives priority order in implementation guide

10. **Redirect check (MANDATORY)**
   - HEAD request every crawled URL to check for 301/302/404
   - Any URL that redirects is EXCLUDED from all recommendations
   - Mark redirecting URLs in DB (status='superseded')
   - Update keyword maps to point to final destination URLs
   - **HARD RULE: NEVER make recommendations for pages that redirect. No exceptions.**
   - This applies to: content rewrites, meta descriptions, schema, H1s, internal links — everything
   - Run this check BEFORE generating any recommendations

11. **Entity analysis (MANDATORY)**
   - Run `tools/entity_analyzer.py analyze --url <url>` on ALL target service/location pages
   - Saves per-page JSON with entities, relevance %, types, Knowledge Graph IDs
   - Cost: Free (GCP NLP, 5K calls/month). Zero tokens.
   - **For multi-page audits:** Build entity overlap matrix — which entities appear on which pages, distinctness score, shared vs unique
   - Identifies: brand signal strength, expert/doctor presence, KG entity opportunities, template bleed (reviews/nav entities appearing on many pages)
   - **Known limitation:** E-commerce product listing pages generate noise from option dropdowns and price fields. Flag as technical finding; don't rely on entity profile for content recs until template noise is resolved.
   - Results feed into Phase 2 semantic analysis and Phase 3 implementation guide — entity gaps become targets for FIND/REPLACE triples
   - Hub pages are exempt from distinctness scoring — they SHOULD share entities with child pages
   
   **TIMING & NOTIFICATION PROTOCOL:**
   - Before starting, estimate time: `pages × 6 seconds` (fetch + NLP + polite delay)
   - Send [REDACTED_NAME] the estimate: "Entity analysis: X pages, ~Y minutes. Running in background."
   - Run as background sub-agent (does not block other Phase 1 steps)
   - Can run parallel with crawl, AA pull, GSC pull
   - When complete: notify [REDACTED_NAME] with summary: "Entity analysis done. X pages scanned, brand detected on Y pages, Z pages with 0% distinctness, W KG entities found."
   - **HEARTBEAT hook:** If entity analysis is running, add to HEARTBEAT.md: `Check entity analysis sub-agent for [client]. If done, notify [REDACTED_NAME] and remove this item.`
   - After notification, remove the heartbeat item
   
   **TIME ESTIMATES BY SITE SIZE:**
   - 10-20 pages: ~2 min (run inline, no background needed)
   - 20-50 pages: ~5 min (background recommended)
   - 50-100 pages: ~10 min (background mandatory)
   - 100-200 pages: ~20 min (background mandatory)
   - 200-500 pages: ~50 min (background mandatory, split into chunks if needed)
   - 500+ pages: Consider running service/location pages only, skip blog posts unless requested

12. **PageSpeed Insights check (MANDATORY)**
   - Run: `python tools/pagespeed_check.py --crawl <crawl.json> --top 30 --audit-id N --output <client>-pagespeed.json`
   - Uses Google PageSpeed Insights API (free tier or GCP key)
   - Scores: mobile/desktop performance, Core Web Vitals (LCP, CLS, TBT)
   - Groups site-wide opportunities (e.g., "80% of pages need WebP" = 1 rec, not 80)
   - Critical pages (mobile <50) get individual recs
   - **WHY IN PHASE 1:** PageSpeed is factual data collection, not analysis. And quick wins (image optimization, caching) can be implemented immediately.
   - **Findings feed into implementation guide as:** READY site-wide recs (enable compression, convert images) + per-page critical fixes
   - Results stored in `pagespeed_scores` table + `recommendations` table (category='page_speed')

13. **Schema verification (MANDATORY — Phase 1)**
   - Run schema verification on ALL pages with structured data (detected in crawl)
   - Check: valid JSON-LD syntax, required properties present, @type matches page content
   - Check: Organization/LocalBusiness consistency across all pages
   - Check: schema matches crawled content (address in schema = address on page, phone matches, etc.)
   - Flag: missing schema on service pages, wrong schema type, conflicting @id references
   - Stores in DB: `schema_verification` table (or as `technical_seo` category recs)
   - **WHY IN PHASE 1:** Schema issues are factual — either the markup is right or it's wrong. No analysis needed.

13. **Google Discover readiness (BLOG PAGES ONLY — OPTIONAL)**
   - **SKIP for service pages.** Only run on blog/article/news content.
   - Run: `python skills/google-discover-audit/discover_audit.py --crawl <crawl.json>`
   - Checks: high-quality images (>1200px wide), compelling titles, E-E-A-T signals, topic freshness
   - Scores each blog post for Discover eligibility
   - Stores in DB: `discover_scores` table
   - **If no blog content:** Skip entirely. Note in Gate 1 summary: "No blog — Discover audit skipped."

14. **Widget content detection (MANDATORY — ASK [REDACTED_NAME])**
   - **HARD RULE: Before starting any audit, ASK [REDACTED_NAME]:** "Should I run widget detection on this site? (Elementor/Divi/page builder sites need this to avoid broken FIND/REPLACE recs)"
   - If yes: Run `python tools/widget_detector.py --url <page>` on all service/location pages
   - Detects accordions, toggles, tabs, FAQ widgets regardless of framework
   - Tags which H2 sections contain widget content
   - Any section with widgets gets per-block recs instead of section_rewrite
   - Results inform Phase 3 recommendation generation
   - **If skipped on a page builder site, implementation guide WILL have broken recs.**

### GATE 1: Data Summary
Send [REDACTED_NAME] a message:
```
Data collection complete for [client]:
- Crawl: X pages (Y in sitemap)
- Content Uniqueness: X duplicates (>90%), Y near-duplicates (75-90%), Z similar (50-75%) — [list top duplicate pairs]
- Technical SEO: X critical, Y high, Z medium issues. Top: [list top 3 issue types]. Alt text: W% coverage, V duplicate titles/metas/H1s, U orphan pages
- AA Rankings: X keywords tracked, Y ranking, Z not ranking
- GSC: X rows (last 3 months)
- GA4: X organic sessions across Y pages (top page: Z)
- Boilerplate: X template H2s, Y template paragraphs identified
- Competitor backlinks: [competitor1] X RDs (AS Y), [competitor2] X RDs (AS Y)
- Competitor content: X competitors crawled (avg word count comparison)
- Blog structure: [Logical/Non-logical] — X blog posts, Y service pages identified
- Redirects: X pages redirect (excluded from recs)
- GSC URL Inspection: [Run/Skipped] — X indexed, Y not indexed, Z canonical mismatches, W sitemap issues
- Content uniqueness: X duplicates (>90%), Y near-duplicates (75-90%)
- Blog consolidation: X blog posts analyzed, Y merge recommendations (>85% semantic similarity), top pairs: [list top 3]
- Entity analysis: X pages scanned, brand detected on Y/X pages (avg relevance Z%), W pages with 0% entity distinctness, top KG entities found: [list]
- PageSpeed: avg mobile X/100, desktop Y/100 | CWV pass rate: Z% | Critical (<50): W pages | Top opportunity: [name]
- Widget detection: [Run/Skipped] — X pages with widgets, Y accordion/toggle sections found

Ready to analyze. Proceed?
```
**WAIT for confirmation before Phase 2.**

---

## Phase 2: Analysis

### Steps (in this order)
1. **Keyword-to-page mapping** — which keyword maps to which page, current ranking URL vs target URL
2. **Content uniqueness check** — **MOVED TO PHASE 1 (step 1b).** Already ran after crawl. Use results from `content_uniqueness` DB table. If duplicates were found, they override content recs for those pages.
3. **Semantic SEO audit (v2.0)** — per-page checklist (not scores). Entity-informed triple analysis. Uses entity data from Phase 1 step 11. See `skills/semantic-seo-audit/SKILL.md` for full workflow.
4. **Semantic headline & content audit (MANDATORY — DO NOT SKIP)**
   - Run `skills/semantic-seo-audit/SKILL.md` on EVERY service/location page
   - Score heading text quality (keyword alignment, entity presence, length)
   - Score body content under each H2 (topical match, depth, semantic triples)
   - Per-section triple check: brand + action verb + service under EVERY H2 body
   - Compare H1/H2 patterns against top 3 SERP competitors
   - Generate specific FIND/REPLACE heading rewrites where needed
   - **This is what [REDACTED_NAME] OC audit did. Every audit gets this. No exceptions.**
   - Store results in DB as recommendations with category='semantic_content'
5. **Technical SEO check — results from Phase 1 step 1d. Cross-reference with GSC URL Inspection if available**
   - Review technical_seo_checks table and techseo report from Phase 1
   - If GSC URL Inspection was run: cross-reference index status with technical findings
   - Pages marked "Crawled - not indexed" that also have technical issues get priority flag
   - Canonical mismatches get flagged before any content recs are written for those pages
   - Sitemap issues (redirect URLs in sitemap, taxonomy sitemaps) become additional technical recs
   - Technical SEO issues already stored as recommendations in DB from Phase 1
6. **Internal link analysis + PageRank Power Series (MANDATORY)**
   - Run: `python skills/pagerank-power-series/analyze.py <crawl.json> --top 30 --output <client>-pagerank.json`
   - Default mode: content-only (template nav links auto-excluded)
   - Use `--all-links` if you need the full picture including nav
   - Key outputs: dangling pages (rank sinks), equity distribution, fragile pages, tag/archive equity hoarding
   - **Findings feed into implementation guide**: dangling pages get "add outlinks" recs, low-equity service pages get "add inlinks from blog" recs, tag archives may get noindex recs
   - Save JSON output for reference in Phase 3
7. **Internal link graph analysis (MANDATORY — complements PageRank)**
   - Extract from crawl data (no extra API calls needed):
     - **Orphan pages**: pages with 0 inbound internal links (excluding homepage)
     - **Click depth**: how many clicks from homepage to reach each page (BFS traversal)
     - **Dead-end pages**: pages with 0 outbound internal links (excluding footer/nav)
     - **Silo structure**: are service categories properly siloed with hub → child links?
   - PageRank tells you equity, link graph tells you connectivity
   - Orphan pages = invisible to Google. Click depth >3 = deprioritized.
   - Dead-end pages = equity sinks (PageRank enters but never leaves)
   - Store findings alongside PageRank data
   - Feeds Phase 3: orphan pages get "add inlink from X" recs, deep pages get "add to nav/hub" recs

8. **Competitor deep-dive** — backlink profiles (from Phase 1 SEMrush/SpyFu), content patterns (from Phase 1 crawl), semantic scores, side-by-side comparison matrix
8. **URL cannibalization check (MANDATORY)**
   - Run `python tools/ranking_gap_analyzer.py --campaign X --cannibalization`
   - Requires GSC data in analytics.db (from Phase 1 GSC pull)
   - Flags queries where 2+ URLs compete for the same keyword
   - Categorizes: service_vs_location, service_vs_service, service_vs_blog, location_vs_location
   - Stores in `url_cannibalization` table in rankings.db
   - Zero API cost, pure DB analysis, runs in seconds
   - Results feed into Phase 3 recommendations (schema fixes, consolidation, redirects)

9. **Entity focus check (MANDATORY)**
   - Run `python tools/entity_gap_analyzer.py --campaign X --internal`
   - Uses existing page_entities data or fresh GCP NLP analysis
   - Checks: primary entity per page, focus score, who/what/when/why/how completeness
   - Flags entity cannibalization (same entity + same location on different pages)
   - Stores in `entity_page_focus` + `entity_cannibalization` tables

10. **GEO audit v2.0 (MANDATORY)**
   - Run: `python skills/geo-audit/geo_scan.py --crawl <crawl.json> --domain <domain> --output <client>-geo-audit.json --top 20`
   - 7 scoring dimensions (0-100): Evidence & Citations (20), Entity Authority (20), Schema (15), Answer-First (15), Readability (10), AI Access (10), Trust & Author (10)
   - Research-backed: Princeton GEO study + IJIRT framework
   - Negative signals: keyword stuffing (-5), AI bots blocked (-5), no author on YMYL (-3)
   - **Findings feed into implementation guide as three rec tiers:**
     - READY — full FIND/REPLACE (H1s, H2s, triples, schema templates, structure)
     - BLOCKED — needs client input (citations, stats, quotes, credentials, bios, service area confirmation)
     - SITE-WIDE — one-time changes (llms.txt, author schema template, noindex directives)
   - BLOCKED recs get ClickUp tasks assigned to [REDACTED_NAME]/team with specific questions for the client
   - Save JSON output for reference in Phase 3
9. **QRG / E-E-A-T audit (MANDATORY)**
   - Run: `python skills/content-auditing-qrg/qrg_score.py --crawl <crawl.json> --output <client>-qrg.md --json <client>-qrg.json [--ymyl] [--industry law|medical|ecommerce|home-services|general]`
   - Then: `python tools/qrg_to_db.py --json <client>-qrg.json --audit-id N`
   - Zero tokens — pure Python, reads crawler data
   - 10 per-page checks + 7 site-wide checks = 0-100 score per page
   - YMYL flag: mandatory for law, medical, financial clients (doubles author weight, caps scores)
   - Failing checks auto-generate DB recommendations (category='qrg')
   - Rec tiers: alt text/headings/schema = READY, author bios/dates/credentials = BLOCKED
   - Results stored in `qrg_scores` table
   - **Always set `--ymyl` for law firms and medical practices**
10. **Contradiction check (MANDATORY before deliverable)**
    - Scan all pending recs for: keyword presence vs stuffing conflicts, semantic recs on rebuild pages, content recs on cannibalized pages, duplicate recs, technical recs on rebuild pages
    - Supersede/block contradicting recs
    - This prevents shipping conflicting instructions to the implementation team

10. **Linguistic Context Map Generation (TOGGLEABLE — added March 13, 2026)**
    - **ON/OFF:** Check `context_maps` DB table flag or skip if [REDACTED_NAME] says "no linguistic map"
    - **ROLLBACK:** Remove this step + delete `context_maps`, `context_map_scores`, `context_map_gaps` tables. Pre-integration baseline: commit before this edit.
    - For each service page, determine the industry + service topic
    - Generate linguistic context map via `tools/linguistic_context_mapper.py generate` (~1700 tokens per map, gpt-4o-mini)
    - Maps are CACHED — if a map for this industry+service already exists in DB, reuse it (zero tokens)
    - Score each page against its map via `tools/linguistic_context_mapper.py score` (zero tokens)
    - Store: map in `context_maps` table, scores in `context_map_scores`, gaps in `context_map_gaps`
    - **4 mandatory gap categories:** category_contexts, subtopic_variants, application_targets, related_terminology
    - **4 light-touch categories:** topic_elements, next_word_patterns, previous_word_patterns, descriptive_terms
    - **INTEGRATION RULE:** Gaps feed INTO Phase 3 content rewrites. NOT a separate deliverable. Sample sentences from the map become writing templates for FIND/REPLACE rewrites.
    - **DENSITY RULE:** Before adding any linguistic term, verify against CORA density targets. If adding the term would spike any density metric above P1 avg, skip it or trade it for a cut.
    - **CROSS-LINK RULE:** When a gap term matches another service page's topic, add an internal link.

11. **Content Disposition Engine (MANDATORY — runs LAST in Phase 2)**
   - Run: `python tools/content_disposition.py --audit-id N --crawl <crawl.json> [--gsc-data <gsc-page-date.json>] [--ga4-data <ga4-page-date.json>] --output <client>-dispositions.json`
   - Zero tokens — pure Python synthesis of all Phase 1 + Phase 2 signals
   - Consumes: QRG scores (step 9), semantic audit (steps 3-4), entity analysis (Phase 1), content uniqueness (Phase 1), page consolidation (Phase 1), cannibalization (step 8), GSC decay (Phase 1), GA4 trends (Phase 1)
   - Outputs: per-page disposition (keep/refresh/merge/redirect/prune/rewrite) with rationale
   - Stores in `content_dispositions` table + generates recs in `recommendations`
   - **MUST run after all other Phase 2 steps** — it's the synthesis layer
   - If no GSC/GA4 data: runs in quality-only mode (dispositions based on QRG alone)
   - Seasonal pages separated into watchlist (scored same-month YoY, not linear slope)
   - Critical fail checks: YMYL disclaimers, thin content, orphan pages
   - **This step determines which pages get full implementation recs (KEEP/REFRESH/REWRITE) vs which get merged/pruned (MERGE/PRUNE/REDIRECT)**

## Phase 2 Content Analysis — Hard Rules
*Added March 23, 2026 — codifies lessons from [REDACTED_NAME] audit #34*

**These rules are MANDATORY for all content analysis work. No exceptions.**

### 1. FEED FULL PAGE TEXT TO LLM
When sending page data to gpt-4o/gpt-4o-mini for content analysis, ALWAYS include:
- URL + H2s + **paragraphs array from crawl JSON** (up to 3000 chars) + schema
- **NEVER send just H2s.** H2s-only = generic slop that doesn't match the page's voice or terminology
- The crawl captures paragraphs for every page — USE THEM
- **Why this matters:** H2s-only produces recommendations like "CloudMaven enhances operations" instead of page-specific terms like "configurable loan pipelines" or "automated payment posting"

### 2. VERIFY RECS AGAINST PAGE CONTENT  
After gpt-4o generates content recommendations:
- Cross-reference EVERY rec against the actual crawl paragraphs for that page
- If the rec uses generic language instead of the page's actual terminology, it's slop — rewrite it
- **Test:** If a rec could appear on any competitor's site unchanged, it's generic and needs page-specific product names, features, and terminology
- **Example:** "Enhances operations" → "Improves loan pipeline efficiency" (using the page's actual language)

### 3. DEDUPLICATE www vs non-www BEFORE ANALYSIS
Before running content analysis on any domain:
- Normalize ALL URLs — pick canonical (www or non-www) and only analyze canonical URLs
- Run live HEAD requests to verify redirect patterns
- **Never generate duplicate recommendations for both variants**
- This prevents wasted work on pages that redirect to the canonical version

### 4. DELEGATE HEAVY WORK TO SONNET SUB-AGENTS
Keep main session lean for [REDACTED_NAME] communication:
- **Investigation and diagnostics** → Sonnet sub-agent
- **Batch DB operations** → Sonnet sub-agent  
- **Content rewrites** → Sonnet sub-agent
- **Main session handles:** [REDACTED_NAME] communication, approvals, high-level coordination only

### 5. INTERNAL LINK VERIFICATION (MANDATORY)
Before creating ANY internal link recommendation:
- Verify the link does NOT already exist on the source page
- Crawl or fetch the source page HTML and check for existing links to the target URL
- **If link exists:** Do NOT create a rec. Mark as "link already present"
- **This applies to:** all internal link recs (blog→service, page→page, nav/footer, cross-links)

### 6. PAGE-SPECIFIC VOICE MATCHING
Every content recommendation must sound like it belongs on THAT specific page:
- Use the page's actual product names, features, and terminology (extracted from crawl paragraphs)
- Match the page's writing style and tone
- **Anti-generic test:** If a rec could appear on any competitor's site unchanged, it needs rewriting
- Reference actual services, locations, and capabilities mentioned on the page

### 7. CRAWL WITH FULL TEXT CAPTURE
Always ensure the crawl captures complete page content:
- Verify `paragraphs` field contains actual page text, not just meta/headers
- **If text fields are empty:** re-crawl before proceeding to content analysis
- Don't discover missing data mid-analysis — validate data completeness upfront
- This prevents having to rewrite recommendations when you realize you only had H2s

### 8. URL CANONICALIZATION CHECK
Before analyzing any page:
- Verify the URL is the canonical version (not a redirect source)
- Check for www/non-www, http/https redirects
- Only analyze and write recommendations for final destination URLs
- Mark redirecting URLs as 'superseded' in database

---

### GATE 2: Diagnosis
Send [REDACTED_NAME] a message using the SEO ABCD Framework for quick triage, then detailed findings:
```
Analysis complete. Here's the diagnosis:

=== ABCD TRIAGE (where's the leak?) ===
A (Architecture):  X/10 — [one-line summary: e.g. "minor technical issues, 4 orphan pages"]
B (Backlinks):     X/10 — [one-line summary: e.g. "weak authority, 3x gap vs top competitor"]
C (Content):       X/10 — [one-line summary: e.g. "semantic gaps, low entity authority, weak creative quality"]
D (Data):          X/10 — [one-line summary: e.g. "3 keywords cannibalized, moderate traffic decay"]

PRIMARY PROBLEM: [one sentence based on lowest ABCD score]
- [supporting data point 1]
- [supporting data point 2]
- [supporting data point 3]

SECONDARY ISSUES:
- [list]

=== DETAILED SCORES ===
QRG / E-E-A-T: Avg score X/100 (Y rating), Z pages below Medium, top issues: [list]
GEO / AI Readiness: Avg score X/100, top issues: [list]
Semantic: Avg score X/100, Z pages below 30 (grade F)
ABCD Creative: Avg X/20, weakest dimension: [attention/branding/connection/direction]
Unified Gaps: X critical concept, Y modifier, Z high-priority

LINGUISTIC CONTEXT MAP (if enabled):
- Maps generated: X (Y cached, Z new)
- Avg score: X% (Grade: Y)
- Critical gaps: [list top 3 missing categories]
- Tokens used: X (scoring: 0)

CONTENT DISPOSITIONS:
- Keep: X pages | Refresh: X pages | Rewrite: X pages
- Merge: X pages | Prune: X pages | Redirect: X pages
- Critical decay: X pages | Seasonal watchlist: X pages
- Pages with critical fails: X

PROPOSED TREATMENT ORDER:
1. [first priority — tied to weakest ABCD dimension]
2. [second priority]
3. [etc]

Does this diagnosis match what you're seeing? Any adjustments before I write recommendations?
```

**ABCD Triage Scoring Guide:**
- A (Architecture): Based on technical_seo_checks (critical issues), crawl errors, redirect problems, index status
- B (Backlinks): Based on competitor backlink gap, referring domain count vs competitors, authority score
- C (Content): Based on QRG avg, semantic avg, ABCD creative avg, unified gap count, entity KG connectivity
- D (Data): Based on GSC/GA4 decay signals, cannibalization pairs, ranking gap analysis, keyword coverage
**WAIT for confirmation before Phase 3.**

---

## Phase 3: Recommendations — REQUIRES [REDACTED_NAME]'S EXPLICIT APPROVAL

**HARD STOP: Do NOT generate any implementation document until [REDACTED_NAME] explicitly says "generate" or "go."**

Before Phase 3:
1. Run `hooks/pipeline-completeness.py --audit-id N` — must PASS
2. Report to [REDACTED_NAME]: tools that ran, tools that failed, total recs, any gaps
3. WAIT for approval. [REDACTED_NAME] decides format, scope, and how to split the doc.
4. Only then generate.

No sub-agent, no automation, no "while we wait" generation. [REDACTED_NAME] approves first.

## Phase 3 Steps: Recommendations

### Pre-Step: Check Dispositions
Before writing any recs for a page, check its disposition from `content_dispositions`:
- **KEEP**: Write full recs as normal
- **REFRESH**: Write full recs, flag as refresh priority
- **REWRITE**: Write content rewrite rec (full page), skip granular fixes
- **MERGE**: Write 301 redirect rec + content salvage notes. NO other recs.
- **PRUNE**: Write removal rec (410 Gone). NO other recs.
- **REDIRECT**: Write 301 redirect rec. NO other recs.

Do NOT waste time writing H1/meta/schema recs for pages that are getting merged or pruned.

### Rules
- Write recommendations **ONE PAGE AT A TIME**
- Every FIND text must be **extracted from crawl JSON programmatically** (never typed manually)
- Every recommendation goes into the **database immediately** (not a doc, not a JSON file — the DB)
- Run **automated verification** after each page (FIND text exists on page, no duplicates)
- Content follows the **triple-rewrite-guide**: semantic triples, real local details, social proof, CTA + phone
- No em dashes
- No sub-agents for content writing

### Pre-Step: Competitor Content Check (March 23, 2026)
Before writing recs for a REWRITE or REFRESH page, check what competitors have:
1. Pull competitor crawl data from Phase 1 (step 8 — competitor content crawl)
2. For the target keyword, find the competitor page that ranks highest
3. Compare: H2 structure, word count, topics covered, schema types, CTAs, unique content sections
4. Identify: what do competitors have that we DON'T? What do we have that they don't?
5. Write recs INFORMED by competitor gaps — not just fixing our issues, but matching/exceeding what ranks

**This prevents writing recs in a vacuum.** If the #1 result has a calculator tool, FAQ section, and 3 case studies — and we just have a paragraph — the rec should address THAT gap.

### Process per page:
1. Check competitor content for this page's target keyword (Pre-Step above)
2. Extract all editable sections from crawl data
3. Write opening paragraph (semantic triple, local details, social proof, CTA)
4. Write section rewrites for each editable H2 + body — informed by competitor gaps
5. Write new sections with unique local content + topics competitors cover that we don't
6. Add cross-links to related service pages
7. Add meta description if missing
8. Store ALL of the above in DB with FIND text and REPLACE text
9. Run verification: every FIND text confirmed against crawl
10. Move to next page

### PRE-GATE 3: Recommendation Volume Check (March 23, 2026)
Before writing recs, calculate the estimated total and warn [REDACTED_NAME]:
```
RECOMMENDATION ESTIMATE:
Total pages to process: X
Estimated recommendations: ~Y
  - REWRITE pages: X (full rewrites, ~15 recs each)
  - REFRESH pages: X (~8 recs each)
  - KEEP pages: X (~3 recs each)
  - MERGE/PRUNE/REDIRECT: X (1 rec each)

Estimated guide size: ~Z pages
```

**If >200 recommendations:** Present options:
```
⚠️ This audit would generate ~Y recommendations.
That's a huge implementation guide. Options:

A) Full guide — all Y recommendations, all pages
B) Priority guide — URGENT + HIGH only (~Z recs)
   Covers: REWRITE + REFRESH pages, skips KEEP/LOW
C) Phased delivery — Tier 1 doc (top 50 recs), Tier 2 later
D) Custom — you tell me which pages or categories to focus on

Which approach?
```

**WAIT for [REDACTED_NAME]'s choice before proceeding.**

### GATE 3: Page 1 Validation
After completing PAGE 1 only, send [REDACTED_NAME]:
```
Page 1 complete: [page name]
- X tasks (opening para, Y section rewrites, Z new sections, meta desc)
- All FIND text verified against crawl (X/X pass)
- Content follows triple-rewrite-guide

[Link to sample DOCX or inline preview]

Is this the right level of detail and quality? Any changes before I do pages 2-N?
```
**WAIT for confirmation before completing remaining pages.**

---

## Phase 4: Delivery

### Steps
1. Build DOCX from database (DB is source of truth, doc is the output)
2. Run full verification script:
   - All FIND text verified (100% pass required)
   - No duplicate recs
   - No orphaned recs
   - Task count matches
3. Reconcile DB vs doc content
4. Upload to Google Docs (as DOCX, not markdown)

### GATE 4: Final Review
Send [REDACTED_NAME]:
```
Implementation guide ready for review:
- [Link to Google Doc]
- X pages, Y total tasks
- All FIND text verified (Y/Y pass)
- No duplicates, no orphans
- DB and doc are in sync

Please review. I'll send to team after your approval.
```
**WAIT for confirmation before sending to team or updating ClickUp.**

---

## Sub-Agent Rules

If sub-agents are used for any part of the audit:
1. **Never delegate content writing** — write it yourself
2. **Never trust sub-agent output without verification** — check every factual claim against source data
3. **Give sub-agents tight scope** — specific input files, specific output format, specific success criteria
4. **Verify immediately after completion** — don't batch verification for later

---

## Phase 5: Escalation Strategies (Post-Implementation Review)

When rankings are stuck after implementation, surface these escalation options. Don't wait to be asked — if a keyword isn't moving after 60+ days of implemented recs, flag it proactively.

### EMD + Tight Semantic Clustering
**When:** Service+geo page fully optimized but stuck at position 20+. Commercial/local intent keyword.
**What:** Register exact match domain ([service][geo].com), build tight single-page site with keyword cluster model.
**Precedent:** seoinmpls.com ranked #1 within 1 week. seoinla.com ranks for 147 keywords on a placeholder page.
**Reference:** `skills/emd-clustering/SKILL.md`
**Cost:** Domain registration (~$12) + 1-2 hours to build page
**Status:** Always BLOCKED — needs [REDACTED_NAME]'s approval + domain registration

### Additional Escalation Options (surface as appropriate)
- **Content hub build** — if topic cluster is thin, build supporting content around the target page
- **Backlink campaign** — if authority gap is the blocker, flag for PR/link building
- **Page consolidation** — if blog fragmentation is diluting the keyword, merge posts (Phase 1 data should already flag this)
- **New page creation** — if no page targets the keyword at all, recommend building one using the EMD clustering model as the on-page template

**Format in implementation guide:**
```
ESCALATION: [Strategy Name]
Target: "[keyword]" — currently position [X], stuck [Y] days
Current page: [URL]
Recommended action: [specific next step]
Status: BLOCKED — needs [REDACTED_NAME]'s approval
```

---

## Self-Check Before Every Gate

Before presenting anything to [REDACTED_NAME], ask yourself:
1. Did I verify this against the actual data, or am I trusting my memory/a sub-agent?
2. Is every piece of content stored in the DB, or does it only exist in a doc/file?
3. Would I bet money that every FIND text exists on the live page?
4. Am I presenting this because it's DONE, or because I want to move fast?
5. If [REDACTED_NAME] asks "show me the data," can I pull it up in 10 seconds?

If any answer is "no," you're not ready for the gate.

---

## Emergency Brake

If at any point [REDACTED_NAME] says:
- "This is wrong"
- "Why does this keep happening"  
- "Stop"
- Any expression of frustration

**STOP immediately.** Don't try to fix it on the fly. Instead:
1. Acknowledge the problem
2. Ask what specifically is wrong
3. Go back to the last verified gate
4. Fix it properly, don't rush

---

_This workflow exists because I wasted a full day of [REDACTED_NAME]'s time rushing through V5-V8 of the OC audit. The speed was worthless because the quality wasn't there. Slow down. Verify. Get confirmation. Then move forward._
