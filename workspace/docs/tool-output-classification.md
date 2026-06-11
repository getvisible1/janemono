# Tool Output Classification — How Each Tool Feeds the Implementation Doc
_Created: 2026-03-25. Source: [REDACTED_NAME]'s review session._

This document defines how each pipeline tool's output should appear (or not appear) in implementation guides.

---

## Categories

### 🔧 DIRECT TASK GENERATOR
Tool output = specific actionable tasks with FIND/REPLACE. Each finding becomes its own task in the doc.

### 🧠 DIAGNOSTIC + SUMMARY TABLE
Tool output = intelligence that informs my analysis. Appears in doc as a **summary table** showing current state, trends, what needs attention. NOT tasks — context that explains WHY tasks exist.

### 📊 REFERENCE / APPENDIX
Tool output = metadata or reference data. Goes in backlog sheet or appendix, not the main doc body.

---

## Global Rules

### NEVER use web_fetch for audit analysis
`web_fetch` is for quick lookups only. ALL page analysis for audit recommendations MUST come from crawler JSON. The readability parser in web_fetch mangles heading structure (e.g., flattens H1 to H2). This caused a false "missing H1" finding during the March 25 classification review. No exceptions.

### Every task gets WHAT/WHY/HOW
Every recommendation in the implementation doc must explain: WHAT the problem is (in plain language), WHY it matters for rankings/AI engines, and HOW to fix it. Not just "fix this" — the implementer should understand the reasoning.

### Synthesis pass — merge overlapping findings
When multiple tools flag the same page for related issues, merge into ONE task that cites all sources. Don't create separate tasks per tool for the same underlying problem.

### Auto-rewrite generation is MANDATORY before doc generation
After synthesis pass completes, `tools/auto_rewrite_generator.py` MUST run to generate actual FIND/REPLACE content for all pages with disposition = 'rewrite' or 'refresh'. No implementation doc is generated with generic "fix this" recommendations — every content rec needs specific text. The tool uses: entity gap words, style profile matching, semantic triple enforcement, and AI slop checking.

### Tools write SCORES, not recommendations
Diagnostic tools (semantic audit, QRG, GEO, ABCD, entity analysis) write SCORES to their own tables. They do NOT write to the recommendations table. All content recommendations come from the synthesis pass, which reads scores from every tool and creates unified, merged recommendations. This rule was enforced in code on March 25, 2026 — the semantic_score.py --db-store flag was disabled.

---

## Tool-by-Tool Classification

| # | Tool | Category | How It Appears in Doc |
|---|------|----------|----------------------|
| 1 | Site Crawler | 📊 Reference | Raw data. Foundation for all other tools. Does not appear directly. |
| 2 | Blog Identifier | 📊 Reference | Labels pages as blog/not-blog. Metadata for other tools. |
| 3 | Content Uniqueness Check | 📊 Reference | Duplicate content scores. Reference data unless I decide to consolidate. |
| 4 | Technical SEO Check | 🔧 Direct Tasks | Missing alt text, bad meta titles/descriptions, missing canonical, broken schema. Each finding = task with FIND/REPLACE. |
| 5 | Page Consolidation Analyzer | 📊 Reference | Merge candidates. Goes in backlog sheet. I pick which to act on. |
| 6 | GSC Pull | 🧠 Diagnostic + Summary Table | Summary table: impressions, clicks, positions, trends up/down, pages declining. Context for WHY tasks matter. |
| 7 | GA4 Pull | 🧠 Diagnostic + Summary Table | Summary table: traffic picture, sessions up/down, pages bleeding traffic. Context, not tasks. |
| 8 | GSC URL Inspection | 🔧 Direct Tasks | Wrong canonicals, not-indexed pages, coverage errors. Each = specific fix. Requires GSC admin access (Phase 0 check). Cross-reference with other tools — if entity/content tools flag same page, MERGE into one task. |
| 9 | Entity Analysis | 🧠 Diagnostic → Feeds Rewrites | **Depends on:** Competitor SERP (#28) runs first → [REDACTED_NAME] confirms competitors → THEN entity tool runs comparison. Gaps saved to DB as word list. Content rewrites MUST pull from this list and include ENTITIES ADDED checklist proving gaps were addressed. |
| 10 | PageSpeed Check | 🔧 Direct Tasks + 🧠 Diagnostic | Specific fixable items (compress image, defer script) = direct tasks. Scores/metrics (LCP, CLS) = diagnostic context. Split accordingly. |
| 11 | Schema Verification | |
| 12 | Google Discover Audit | 🔧 Direct Tasks (capped) + 📊 Sheet | **Conditional:** Only runs if Blog Identifier (#2) detects a blog. **Site-wide patterns** (max-image-preview, Article schema, OG tags) = ONE task each noting "affects X/Y posts, theme-level fix." **Individual tasks** only for top 10-15 priority blog posts by traffic potential. Everything else → backlog sheet with link in doc saying "See [Backlog Sheet - Discover Tab] for full X remaining blog recommendations." |
| 13 | Widget Detection | 📊 Reference (crawler-level) | **Move to crawler (#1).** Widget detection happens during initial crawl, not as a separate tool. Crawler tags every text block with its container (Elementor widget, WPBakery block, shortcode, Gutenberg block, raw post body). This data is stored and used later by the implementation generator — every FIND/REPLACE task must include WHERE the text lives (e.g. "Elementor Text Widget — Section 2, Column 1" or "Post body paragraph 3"). Without this, devs can't find the text to edit. |
| 14 | Redirect Check | 🔧 Direct Tasks (crawler-level) | **Move to crawler (#1).** Redirect chains detected during initial crawl. Three rules: (1) ALL downstream tools only process final destination pages (status 200) — never intermediate redirects. (2) Redirect chains with 2+ hops = direct task "fix chain to single 301." (3) Deduplication — never create tasks for both the redirect URL and final URL. This prevents garbage data in every other tool. |
| 15 | Backlink Profile | 🧠 Diagnostic + Summary Table | Summary on first page under "Backlinks" heading. Small table: total referring domains, client vs competitor comparison, toxic link count, anchor text ratio (brand vs keyword). Then strategic suggestions (not dev tasks): "Consider disavow file for X toxic domains," "Anchor text is over-optimized at 60% exact match," "135 domain gap vs top competitor." Not actionable dev tasks — strategy recommendations for [REDACTED_NAME]. |
| 16 | Thin Content Detection | 🧠 Diagnostic → Feeds Rewrites | **Threshold:** Under 200 words = thin. **Exclude:** contact, thank you, privacy policy, terms of use, disclaimer — pages that are naturally short. **Deduplicate:** www vs non-www are the same page (redirect dedup from crawler rule). Thin content findings are NOT standalone tasks — they feed into the content rewrite synthesis. If entity analysis + thin content + GSC all flag the same page, that's ONE merged "rewrite this page" task, not three separate ones. |
| 17 | Internal Link Depth | 🧠 Diagnostic → Feeds Tasks | Cross-reference depth with importance: if a page targets a high-volume keyword OR has GSC impressions but is 3+ clicks deep from homepage → flag it. Task becomes "add internal link from [high-authority page] to [buried page]" with specific anchor text. Depth alone isn't a task — depth + importance + poor rankings = task. Pages that are deep but don't target anything important → ignore. |
| 18 | Orphan Page Detection | 🔧 Direct Tasks (important pages only) | Only flag orphan pages that matter (have keyword targets, GSC impressions, or traffic). Each task includes: WHAT THIS MEANS (explain the concept — no internal links, Google can only find via sitemap), WHY IT MATTERS (page has demand but no authority flowing to it), FIX (specific pages to link from with anchor text, chosen by PageRank). Orphan pages with no keyword target and no impressions → backlog sheet, not the doc. |
| 19 | Sitemap Audit | 📊 Reference (fold into crawler) | **Move to crawler (#1).** On initial crawl: (1) Check robots.txt for sitemap directive — sitemaps can have custom names/paths, don't just check /sitemap.xml. (2) Does a sitemap exist? Yes/No. (3) URLs in sitemap that 404 or redirect? (4) Important live pages NOT in sitemap? Results = 2-3 tasks max in doc. Most overlap handled by orphan detection, redirect check, and GSC inspection. |
| 20 | Keyword Page Mapper | 🧠 Diagnostic (MANDATORY GATE) | Runs immediately after crawl (#1) + AA rankings pull. Maps every tracked keyword to its target page. This is a GATE — no content analysis tools run until this is done. Entity analysis, semantic audit, content rewrites, GEO audit all depend on knowing which keywords belong to which pages. Zero rows = nothing downstream works properly. |
| 21 | Semantic SEO Audit | 🧠 Diagnostic → Feeds Rewrites (SCORES ONLY) | Scores pages on semantic quality. **Recommendation generation DISABLED in code (March 25, 2026).** The --db-store flag no longer writes to recommendations table. Scores write to qrg_scores table ONLY. Content recommendations come from the synthesis pass (tools/audit_synthesis.py) which merges semantic scores + entity gaps + keyword map + GSC + ABCD into unified recs. Goal: make it clear to Google and AI engines what the business does, where, and why — not optimize every paragraph. |
| 22 | PageRank Power Series | 🧠 Diagnostic → Drives Internal Link Recs | Scores every page's internal authority. MUST drive internal link recommendations: (1) Strong pages with 0 outlinks = hoarding equity, should link out. (2) Weak pages targeting valuable keywords = need links FROM strong pages. (3) Cross-reference with keyword map to generate specific "link FROM [page] TO [page] with anchor text [keyword]" tasks. [REDACTED_NAME] had 512 pages scored but ZERO internal link recs — that's a failure. |
| 23 | URL Cannibalization | 🧠 Diagnostic → 🔧 Top 10-15 Tasks | Auto-filter: strip GSC operator strings, queries under 10 impressions, queries with no clicks and position 50+. Sort by impressions × click potential. Top 10-15 conflicts get full WHAT/WHY/DECISION/FIX treatment in the doc. I make the decision per conflict: which page wins, which gets redirected or differentiated. Remaining conflicts → backlog sheet "Cannibalization" tab with link in doc. UTM parameter variants = canonical tag fix (technical, not content). |
| 24 | Entity Focus Check | 🧠 Diagnostic → Feeds Rewrites | **Dependency chain: BLOCKED until** Keyword Page Mapper (#20) + Competitor confirmation + Entity Analysis (#9) are complete. Compares entity overlap between pages to find entity cannibalization. Output tells me which page should own which entities, then feeds into content rewrites that differentiate the pages. Without the prior steps, this tool runs blind. |
| 25 | GEO Audit | 🧠 Diagnostic + Summary + Page Recs | **In the doc:** Brief summary section — "GEO scores are weak/moderate/strong across the site. Key gaps: [direct answer formatting, citation-worthy content, entity clarity]." Then per-page suggestions listed under each page's section (not a separate GEO section). Unique contribution: direct-answer formatting for question keywords — first 2-3 sentences should give AI engines a clean extractable answer. Other findings (entity clarity, citation worthiness) merge into same content rewrites driven by semantic + entity tools. |
| 26 | QRG / E-E-A-T Audit | 🧠 Diagnostic + Summary + Suggestions + About Page Audit | **Three levels:** (1) SITE-WIDE summary — social proof gaps, author attribution missing, external citation gaps. These are SUGGESTIONS with ideas, not FIND/REPLACE. (2) **ABOUT PAGE AUDIT (MANDATORY)** — dedicated deep-dive using [REDACTED_NAME] template (`clients/attic-projects/about-page-eeat-audit.md`). Checklist: team photos, credentials/licenses with verification links, founding story, case studies, before/after galleries, review widgets, professional associations, community involvement, awards. Score current state, flag what's present/weak/missing, mark BLOCKED items that need client input. Standard template for every client. (3) Page-level scores feed into synthesis — reinforce which pages need content work. |
| 27 | ABCD Creative Effectiveness | 🧠 Diagnostic → Feeds E-E-A-T + CRO | Keep running. Scores attention hooks, branding, emotional connection, and CTAs. Overlaps with E-E-A-T but adds CRO/CTR angle — weak CTAs, poor opening hooks, missing brand differentiation. Findings merge into E-E-A-T summary and per-page content recs. Not standalone tasks — reinforces "this page needs a stronger opening" or "CTA is buried/missing." |
| 28 | Competitor SERP Analysis | 🧠 Diagnostic (CONFIRMATION GATE) | Finds top competitors per keyword. Present to [REDACTED_NAME] for confirmation BEFORE entity analysis runs. Feeds: entity analysis, schema comparison, content gap identification. Not tasks itself — enables other tools to work with the right competitor context. |
| 29 | Topical Authority Mapping | 🧠 Diagnostic + Content Strategy Suggestions | **Rebuild needed.** Current tool just groups by URL segment and counts. New approach: (1) Map topic clusters from crawl. (2) Cross-reference with keyword map — tracked keywords with no assigned page. (3) Cross-reference with GSC — impressions for topics with no dedicated page. (4) Score cluster depth, interlinking, content quality. Output = content strategy suggestions: "Consider building a page for [topic] — 500 impressions, no landing page." Top 10-15 opportunities in doc, rest in backlog sheet. No competitor dependency — uses site's own data. |
| 30 | Content Rec Analyzer | ⚙️ Utility (MANDATORY) | Runs AFTER all content recs are generated, BEFORE implementation doc is built. Tags every content rec as MODIFY_EXISTING (with exact FIND/REPLACE paragraph) or ADD_NEW (with WHERE placement). This prevents the "can I merge this?" question — the decision is already made. Was NOT run on [REDACTED_NAME], which is why [REDACTED_NAME] had to ask manually. Must be in the pipeline, no exceptions. |
| 31 | Content Disposition Engine | 🧠 Diagnostic → Drives Page Strategy | **Needs rebuild.** Current: all 513 [REDACTED_NAME] pages got "refresh." Useless. Must cross-reference: content uniqueness, cannibalization, GSC, GA4, QRG, entity analysis, thin content, orphan detection. Dispositions: KEEP (performing well), REFRESH (minor updates), REWRITE (major overhaul), MERGE (combine with similar page, pick winner), PRUNE (no traffic, no value, noindex/remove), REDIRECT (duplicate, 301 to winner). Each disposition drives what happens to that page in the implementation doc. |
| 32 | Implementation Guide Generator | ⚙️ Output (REBUILD LAST) | Reads DB, produces doc. Rebuild AFTER all tools are fixed and tested. Must follow all rules in this classification doc: summary tables for diagnostic tools, WHAT/WHY/HOW on every task, merged findings from synthesis pass, capped task counts with overflow to backlog sheet, explicit sheet links, MODIFY vs ADD_NEW tags from Content Rec Analyzer. |
