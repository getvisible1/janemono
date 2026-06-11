# SEO Audit Framework — The Doctor's Approach

_Source: [REDACTED_NAME], Feb 19 2026. Core operating philosophy for all audits._

## Version
- **Current:** 2.0
- **Last Updated:** 2026-03-10
- **Status:** active

### Changelog
- 2.0 (Mar 10) — Category expansion: require full crawl (min 100 pages), prevent false positives
- 1.8 (Mar 07) — Integrate GEO audit as Layer 1.5, add structured context system
- 1.5 (Mar 06) — Content uniqueness, verification rules, hub-service consolidation
- 1.0 (Feb 20) — Initial framework build

## Principle

Treat every site like a sick patient. Diagnose ALL problems, **prioritize by impact**, put everything in ONE guide ordered by priority. Implementation team works top-down. **Measure after each priority tier (2-4 weeks) before deciding if lower-priority items need adjustment.**

## Pre-Audit: Mandatory Preflight Questions

Before starting ANY new client analysis, ask this preflight block first and wait for answers.

### Preflight message template (use this exact structure)
> "We're about to dig into [client]. I'm planning to run [list of analyses]. Anything specific you want me to add or focus on? Should I request a CORA report for any keywords upfront?"
>
> "Do you want the Content Audit module included for this audit?"
>
> "If yes, which modes do you want: Quality, Structure/Organization, Migration, or all three?"
>
> "What scope should I run: full site, specific sections, or selected URLs?"
>
> "Because full-scope content audits can be heavy, do you want a sample-first pass or full-page coverage?"

### Required behavior
- Do not run content-audit analysis by default.
- Do not assume scope.
- If content audit is requested, capture the chosen modes and scope in the audit notes before execution.
- If full-scope is requested, warn about runtime/token cost and offer staged execution.

This ensures we gather ALL data before making any changes — no re-crawling later.

## CRAWL COMPLETENESS GATE (MANDATORY)

**Before moving past Layer 1, verify the technical crawl is complete:**
1. Crawl must use --max-pages 0 (unlimited) -- NEVER use a page cap for audits
2. Compare crawled page count vs sitemap URL count -- must match or exceed
3. Cross-reference every page from rankings/AA data against crawl URLs
4. If ANY ranked page is missing from crawl: STOP, re-crawl, do NOT proceed

**Lesson (2026-02-28):** [REDACTED_NAME] audit used default 60-page cap on a 73-page site. Missed the NY page. Built recommendations on incomplete data. This gate prevents that.

## SEMANTIC TRIPLE ANALYSIS GATE (MANDATORY)

**Before building ANY implementation doc, run semantic triple scoring on all priority pages.**
This is not optional. Every audit must include semantic analysis before recommendations.

### What to check:
1. **H1 Triple** (15 pts): Does H1 contain brand + service + location?
2. **H2 Triples** (20 pts): Do H2s form entity-connected statements?
3. **Body Content Triples** (25 pts): Are subject-predicate-object patterns present?
4. **Entity Associations** (20 pts): Is brand explicitly connected to service + location?
5. **Answer-First Phrasing** (10 pts): Is key info front-loaded in sentences?
6. **Category Positioning** (10 pts): Does content position brand within category?

### Rules:
- Run BEFORE writing recommendations (semantic issues may be bigger than technical ones)
- Score every page that will receive recommendations
- Include semantic triple fixes in the implementation doc alongside technical fixes
- If site-wide average is below 25/100 (F), semantic fixes become Phase 1 priority

**Lesson (2026-02-28):** [REDACTED_NAME] first implementation doc had 18 technical recs (titles, H1s, schema) but missed that ALL 13 priority pages scored F on semantic triples. Zero body content triples, zero answer-first phrasing, zero category positioning, brand entity missing from every H1. The semantic layer was a bigger problem than the technical fixes.

## Layer 1 — Diagnostics (Gather Everything Upfront)

Front-load ALL data gathering before touching anything. The more data we have before making changes, the better decisions we make later.

Run as many of these as possible before moving to diagnosis:

1. **Technical Crawl** — Meta tags, headers, schema, page speed, broken links, crawlability, indexability
2. **PageRank Power Series** — Internal link equity flow, authority distribution, fragile pages, dangling nodes
3. **AA Keyword Data** — Current rankings, traffic, gaps between tracked keywords and actual performance
4. **Keyword-to-Page Mapping** — MANDATORY. Run `skills/keyword-page-mapper/map_keywords.py` after crawl + AA pull. Maps every tracked keyword to its intended target page, compares against actual ranking URL, flags mismatches (cannibalization), unmapped keywords (content gaps), and not-ranking keywords. This MUST run before any H1, content, or keyword scan recommendations. Feeds into cannibalization check and content recs.
5. **SERP Competitive Analysis** — Who's ranking for target keywords? What do their pages look like?
6. **Semantic Triple Scoring** — Entity alignment across key pages (if applicable)
7. **CORA Report** — If [REDACTED_NAME] wants to order one upfront for a priority keyword, do it NOW not later
8. **Page Consolidation / Near-Duplicate Analysis** — Run Gemini embeddings on all pages, calculate cosine similarity, flag cannibalization pairs. CRITICAL for sites with many geo/city pages. Use `skills/page-consolidation-analyzer`
9. **Category Expansion Analysis** — After keyword-page-mapper identifies UNMAPPED keywords, run `skills/keyword-page-mapper/category_expansion.py` to cluster gap keywords, classify intent, compare against competitor structure, and generate new page recommendations with URLs/H1s/linking plans. **REQUIRES FULL SITE CRAWL (--max-pages 0).** Tool will refuse to run on crawls under 100 pages to prevent false positives. Stores in `category_expansion_recs` DB table.
10. **Content Uniqueness Check** — MANDATORY for any client with location pages or service pages targeting different geos. Run `tools/content_uniqueness_check.py`. If >90% similarity found → content rewrite becomes #1 priority, OVERRIDES everything else. The implementation guide MUST include actual paste-ready replacement content for every duplicate page — unique opening paragraphs, rewritten H2s with location-specific angles, and 2-3 unique content sections per page. NOT just "rewrite needed." (Lesson: March 6, 2026 — [REDACTED_NAME] OC, all 11 pages were 100% duplicates.)

**Goal: Gather broadly so we never have to re-crawl or re-pull just to try a different treatment.**

## SKILLS ATTRIBUTION (MANDATORY — EVERY REC AND EVERY DOC)

**Every recommendation must record which skill(s) produced it.**

### In the Database
- `skills_used` field on every recommendation row (comma-separated skill names)
- Example: `keyword-page-mapper, seo-crawler, pagerank-power-series`

### In Implementation Docs
- Each section header includes the source skill in parentheses
- Example: "## H1 Recommendations (keyword-page-mapper + semantic-seo)"
- Footer of every doc includes a full skills inventory:
  ```
  Skills Used in This Audit:
  - seo-crawler: Full site crawl (X pages)
  - aa-ranking-pull: X keywords pulled
  - keyword-page-mapper: X keywords mapped, X mismatches found
  - pagerank-power-series: X pages analyzed, X link recs
  - semantic-seo-audit: X pages scored, avg score X/100
  - page-consolidation-analyzer: X pairs above 0.85 threshold
  - keyword_scan: X pages scanned for keyword presence
  - cora-seo-analysis: X items from CORA run (if applicable)
  ```

### Why This Matters
- [REDACTED_NAME] can see which tools drove which recommendations
- If a skill produces bad recs, we know which one to fix
- Builds trust by showing the work, not just the output
- New team members can understand the methodology

## Layer 1.5 — GEO Readiness Assessment (MANDATORY)

**After crawl and before diagnosis, run the GEO audit on all crawled pages.**

```bash
python skills/geo-audit/geo_scan.py --crawl-dir clients/<client>-crawl-<date> --domain example.com
```

### What it checks:
1. **AI Crawler Access** (10 pts) — robots.txt allows GPTBot, ClaudeBot, PerplexityBot; llms.txt present
2. **Answer-First Structure** (15 pts) — Opening paragraphs under 60 words, FAQ sections, question-based H2s
3. **Schema GEO Coverage** (20 pts) — FAQPage, Person, LegalService/Service, Speakable, BreadcrumbList
4. **Freshness Signals** (10 pts) — dateModified in schema, "Last updated" visible text
5. **Content Extractability** (20 pts) — Clean heading hierarchy, short paragraphs, lists, statistics
6. **Entity Consistency** (15 pts) — NAP matching across schema, footer, contact page

### GEO recommendations go into the implementation guide:
- Use the same FIND/REPLACE format as all other recommendations
- FAQ additions: provide exact FAQ HTML + FAQPage schema JSON-LD
- Schema additions: provide exact JSON-LD blocks ready to paste
- Content restructures: provide exact before/after opening paragraphs
- Store all GEO recs in rankings.db with `skills_used: geo-audit`

### Manual AI Visibility Test (do during audit):
- Ask ChatGPT: "Who is the best [service] in [city]?"
- Ask Perplexity the same query
- Record: Does client appear? Position? Competitors mentioned?
- This is the GEO baseline — track over time like AA rankings

## Layer 2 — Diagnosis (Use Intellect)

Based on Layer 1 data, identify the **PRIMARY problem**. Not all problems — the main one.

| Signal | Likely Diagnosis | Treatment Direction |
|--------|-----------------|---------------------|
| Crawl errors, slow speed, missing meta | **Technical foundation broken** | Fix basics first |
| Authority pooling on low-value pages, orphan important pages | **Link equity misallocation** | Internal linking restructure |
| Page ranks for scattered unrelated terms, diluted headers | **Weak keyword clustering** | Tighten clusters, possible rewrite |
| Thin entity connections, missing schema, weak E-E-A-T signals | **Semantic weakness** | Triple alignment, schema, entity work |
| Page is solid but competitors have deeper/better content | **Competitive content gap** | Content expansion, new supporting pages |
| Ranking but stuck (positions 5-15), need correlation data | **CORA case** | Ask [REDACTED_NAME] for CORA report on target keyword |
| Service+geo page underperforming despite good content | **Clustering opportunity** | Apply EMD tight clustering model |
| Many similar geo/city pages, content overlap | **Cannibalization / near-duplicates** | Run page consolidation analysis, merge or differentiate |

### Decision Logic

1. **Is it technical?** → Fix first. Nothing else matters if Google can't crawl/index properly.
2. **Is it link equity?** → Second priority. Pages can't rank if authority isn't flowing to them.
3. **Is it content/clustering?** → Third. The page needs to clearly answer the search intent.
4. **Is it semantic/entity?** → Fourth. Fine-tuning for AI search and knowledge graph.
5. **Is it competitive?** → Last. Only matters once the page itself is solid.

### When to Ask for CORA

Request a CORA report when:
- A page is ranking but stuck in positions 5-15
- The basics are fine but something invisible is holding it back
- Need correlation data to find what top competitors have that the client doesn't
- Keyword is high-value enough to justify the analysis

Format: "I think a CORA report for '[keyword]' would help diagnose why [page] is stuck at position X."

## PRE-IMPLEMENTATION CHECKPOINT (MANDATORY)

**Before building ANY implementation doc, run this checklist and present it to [REDACTED_NAME].**

### Checklist (compare against Layer 1 requirements):
1. [ ] Technical crawl complete? (--max-pages 0, verified against sitemap)
2. [ ] PageRank analysis run?
3. [ ] AA keyword data pulled and loaded to DB?
4. [ ] GSC data pulled and loaded to DB?
5. [ ] GA4 data pulled and loaded to DB?
6. [ ] Semantic triple scoring run on all priority pages?
7. [ ] Keyword-to-page mapping run? (mismatches, unmapped, not-ranking flagged)
9. [ ] SERP competitive analysis run for target keywords?
9. [ ] Content audit run? (if approved by [REDACTED_NAME])
10. [ ] CORA report requested? (if applicable)
11. [ ] Page consolidation/cannibalization analysis run? (Gemini embeddings, cosine similarity)
12. [ ] All data verified in database? (count queries)
13. [ ] Internal link recs have exact sentence-level placement? (HARD RULE)
14. [ ] Auto-verification fields populated? (original_content, expected_content, verification_method)

### Required behavior:
- Present this checklist to [REDACTED_NAME] with done/not-done status for each item
- Ask: "These items haven't been run yet: [list]. Should I run them before building the implementation doc, or proceed without?"
- Do NOT build the implementation doc until [REDACTED_NAME] confirms
- This prevents wasting time redoing implementation docs when data was incomplete

**Lesson (2026-02-28):** [REDACTED_NAME] implementation was built without SERP competitive analysis, content audit, exact internal link placements, or auto-verification fields. Had to redo the entire doc. This checkpoint would have caught all of it in 30 seconds.

## PRE-RECOMMENDATION QUALITY GATE (MANDATORY — EVERY SINGLE REC)

**Before writing ANY recommendation, read and follow `pre-rec-quality-gate.md`.**

This is not optional. Every rec must pass all applicable gates before entering the DB or an implementation doc. The gate covers:
- Gate 1: Data verification (full crawl, live page, redirect checks)
- Gate 2: Category-specific checks (H1, content, schema, links, CORA, cannibalization)
- Gate 3: Writing quality (voice matching, no em dashes, no AI clichés, read aloud)
- Gate 4: Cross-reference & conflict checks (rec conflicts, superseding, DB IDs)
- Gate 5: Final sanity check (confidence level, simplicity, approval needs)

**If any gate fails: STOP, fix the gap, re-run. Do not proceed with a failing gate.**

This gate exists because we've shipped wrong H1s, duplicate schema, broken links, false orphans, and AI-sounding content. Each mistake cost hours of human rework. The 2 minutes this gate takes saves 2 hours of damage control.

## Layer 3 — Prescription (Prioritized, All in One Guide)

**CRITICAL RULE: All treatments in one guide, ordered by impact. Measure after each priority tier.**

1. Prioritize ALL fixes by impact (redirects → architecture → technical → semantic → content → off-page)
2. Create specific, implementable action items for ALL of them
3. Get implementation done top-down ([REDACTED_NAME]/[REDACTED_NAME]/[REDACTED_NAME] via ClickUp)
4. **Wait 1-2 weeks** for Google to recrawl and reindex
5. Check AA rankings — did positions improve?
6. **If improved** → Move to next priority item
7. **If no change** → Reassess. Was it implemented correctly? Is the diagnosis wrong? Try next treatment.

### Internal Linking — Always Show Exact Placement

When recommending internal links, NEVER just list "add a link to [page]." Always:
1. **Crawl the LIVE page** to get current body text
2. **Find the specific sentence/paragraph** where the link fits naturally
3. **Show the exact before/after** — "FIND THIS TEXT: [quote] → REPLACE WITH: [linked version]"
4. **Verify which pages are already done** before generating guides (check ClickUp + ask [REDACTED_NAME])

This is a HARD rule — learned from [REDACTED_NAME]'s feedback Feb 19, 2026.

### Copy Replacement Placement Rule (critical)
For replacement copy tasks, **find-text match beats placement label**. If a doc says "under H1" but live before-text appears elsewhere, edit the live matched block, not the label target. Preserve existing contextual links in replacement HTML.

### Mandatory output format for implementation docs
Always provide implementation items as:
1. **FIND THIS TEXT** (exact string or closest live variant phrase)
2. **REPLACE WITH THIS HTML** (ready to paste)

Never ship replacement-only instructions without an explicit find target.
See `skills/audit-framework/LESSONS.md`.

### Auto-Verification Rules

When verifying whether an implementation is done, follow these strict rules:

**Database fields for verification:**
- `original_content` — exact text that was on the page at audit time (snapshot before any changes)
- `expected_content` — exact text or keyword phrases we expect to see after implementation
- `verification_method` — how to verify: `exact_match`, `keyword_in_element`, `element_changed`, `crawl_required`

**When creating recommendations, always populate:**
1. `find_text` — the text to find for implementation (what to change)
2. `replace_text` — the replacement text (what to change it to)
3. `original_content` — copy of `find_text` at creation time (snapshot for verification)
4. `expected_content` — the key phrases or exact text that must be present after implementation

**Verification process (strict):**
1. Fetch the live page
2. Check if `original_content` is STILL on the page — if yes, the change was **NOT made**
3. If `original_content` is gone AND `expected_content` matches in the correct element → **DONE** (safe to auto-mark)
4. If `original_content` is gone BUT `expected_content` doesn't match → **VARIANT** (the implementer changed it to something different). Alert [REDACTED_NAME] with what was expected vs what's live. Do NOT auto-mark. [REDACTED_NAME] will review and decide if the variant is acceptable.
5. Never match keywords "anywhere on page" — always verify the specific HTML element that was supposed to change
6. For nav fixes and technical items, a full site crawl is required — single page fetch cannot verify inlink counts from other pages

**Before marking anything done:**
- Auto-mark only when original is gone AND expected matches exactly
- Flag variants to [REDACTED_NAME] — he may approve them and adjust the expected content
- Present all findings to [REDACTED_NAME] before emailing team

### Post-Implementation: Request Indexing + Baseline Rankings

When an implementation is 90%+ done:
1. **Ask [REDACTED_NAME] to submit the URL for re-indexing** via Google Search Console (Request Indexing button). I can't do this programmatically — [REDACTED_NAME] needs to do it manually in GSC.
2. **Pull current AA rankings** for the client if not pulled in the last 24 hours. This is the baseline snapshot for measuring impact.
3. **Log the date** of indexing request + ranking pull in the DB and daily memory file.
4. **Set a follow-up** for 1-2 weeks to re-pull rankings and compare against baseline.

This ensures we always have a clean before/after comparison.

### Tracking

Every treatment gets logged:
- **What** was changed (specific elements: H1, meta, internal links, content, schema)
- **Which pages** were affected (full URLs)
- **When** it was implemented (date)
- **Target keywords** being monitored
- **Result** after 1-2 weeks (improved / no change / declined)

Use the Audit Implementation Tracker skill for this.

## Layer 4 — Advanced Techniques (Apply When Relevant)

These are NOT default recommendations. Apply only when the data suggests they'd help.

- **EMD + Tight Clustering** — When a service+geo page is diluted or a new page build is needed. Model after seoinla.com pattern. (See `skills/emd-clustering/SKILL.md`)
- **Full Page Rewrite** — When content is fundamentally weak, not just missing a few elements. Flag for [REDACTED_NAME] before recommending.
- **New Page Build vs Fix Existing** — Sometimes it's easier to build a new tightly-clustered page than fix a diluted one. Use judgment.
- **PageRank Simulation** — When considering internal link changes, run what-if scenarios with the PageRank tool first.
- **Semantic Triple Scoring** — When entity alignment is the suspected issue, run the semantic audit.

## New Client Onboarding Checklist

When adding a new client, always ask and set up:
1. **Do they have GSC access?** If yes, map their property in `clients/gsc-sites.json` using `python tools/google_client_setup.py` or manually. Which Google account is it on?
2. **Do they have GA4 access?** If yes, map their property in `clients/ga4-properties.json`. Get the property ID.
3. **AA campaign ID?** Add to both mapping files and the `clients` table in rankings.db.
4. **Which Google account?** `abc-ladezign` or `analytics-ladezign` — or a new one that needs OAuth setup.

Without GSC and GA4, content decay scoring and traffic analysis are impossible. Flag this to [REDACTED_NAME] if a new client is missing either — it directly impacts audit quality.

## Skills Tracking

Every audit run must record which skills were used. This enables:
- Retroactively applying new skills to old audits
- Knowing which clients haven't had a specific analysis (e.g., CORA, semantic scoring, content audit)
- Comparing audit quality over time as skills improve

**When creating an audit:**
- Set `skills_used` on the audits table (comma-separated skill names)
- Set `skills_used` on each recommendation row

**When a new skill is added to the system:**
- Review past audits that didn't use the new skill
- Flag to [REDACTED_NAME]: "Client X was audited with [skills], but we now have [new skill] available. Want to run it?"

## Hooks — Automated Guardrails (MANDATORY)

**Before delivering ANY audit or report, run ALL applicable hooks. No exceptions.**

### Pre-Delivery Verification
```bash
python hooks/pre-delivery.py --crawl-dir clients/<client>-crawl-<date>
```
- Verifies meta descriptions, titles, schema, H1s, internal links against actual crawl data
- Outputs VERIFIED FACTS — use ONLY these numbers in the deliverable
- Saves `_verification.json` in the crawl directory for sub-agent use

### Audit Checklist
```bash
python hooks/audit-checklist.py --audit-file path/to/audit.md
```
- Checks all 10 required sections are present (technical SEO, competitor analysis, backlinks, keyword mapping, etc.)
- If score < 10/10, audit is INCOMPLETE — fill missing sections before delivery

### Keyword Density (for content recommendations)
```bash
python hooks/keyword-density.py --content-file path/to/content.txt --keywords "kw1,kw2,kw3"
```
- Checks for keyword stuffing violations (>5% density, >4 exact repeats, consecutive sentences)
- Run on EVERY piece of content recommendation before including in deliverable

### Content Uniqueness (post-crawl)
```bash
python hooks/content-uniqueness.py --crawl-dir clients/<client>-crawl-<date> --threshold 0.85
```
- Detects duplicate/templated pages (location pages, service pages)
- If duplicates found: CONTENT REWRITE becomes #1 priority, overrides everything else
- Run AFTER every crawl, BEFORE generating any recommendations

### Implementation Guide Validator (pre-delivery)
```bash
python hooks/validate-impl-guide.py --guide-file path/to/guide.md --crawl-dir clients/<client>-crawl-<date>
```
- Checks structure (page-based not task-type-based), DB IDs, FIND text, paste-ready HTML, placeholders
- Cross-references FIND text against crawl data if crawl-dir provided
- If errors: guide is NOT ready — fix before delivery

### Hook Workflow
1. After crawl: Run `content-uniqueness.py` → if duplicates, rewrite is #1 priority
2. Complete audit/report draft
3. Run `pre-delivery.py` → replace any estimated numbers with verified facts
4. Run `audit-checklist.py` → fill any missing sections
5. Run `keyword-density.py` on content recs → fix any stuffing violations
6. If implementation guide: Run `validate-impl-guide.py` → fix any structural errors
7. ONLY THEN present to [REDACTED_NAME] for review

**Lesson:** Goldstar audit shipped "95% missing meta descriptions" — actual data showed 100% HAD them. [REDACTED_NAME] audit shipped without competitor analysis or backlink sections. Hooks would have caught both instantly.

## Operating Rules

1. **Prioritize, don't shotgun.** All treatments in one guide, ordered by impact. Measure after each tier.
2. **Ask for CORA when stuck.** Don't guess — get correlation data.
3. **Track everything.** If it's not logged, it didn't happen.
4. **Easy wins first.** If it's just an internal link fix, say so. Don't overcomplicate.
5. **Use data, not gut.** Every recommendation needs a data-backed reason.
6. **Communicate clearly.** Tell [REDACTED_NAME]: "I think the primary issue is X, here's why, here's what I recommend first."
7. **Revisit and learn.** When a treatment works (or doesn't), update this framework with what you learned.

## As New Skills Are Learned

When [REDACTED_NAME] teaches a new technique or I discover one:
1. Create a skill file for it (like `emd-clustering/SKILL.md`)
2. Add it to Layer 4 with clear triggers for when to apply it
3. Update the diagnosis table if it introduces a new signal/treatment pair
4. **Don't retroactively apply to active audits** unless [REDACTED_NAME] approves — stay focused on current treatment plan

