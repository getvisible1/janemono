---
name: competitor-informed-rewrite
description: Generate content rewrites for audit pages using live competitor SERP analysis. Use when an audit has pending content_rewrite or section_rewrite recommendations AND [REDACTED_NAME] asks to rewrite pages informed by what competitors are doing. Triggers on "rewrite based on competitors", "apply competitor insights", "rerun content using SERP analysis", "rewrite using what we learned", or when content rewrites need competitor-informed structure. NOT for initial audits, technical SEO, or pages not yet in the audit DB.
---

# Competitor-Informed Content Rewrite

## Version
- **Current:** 1.0
- **Last Updated:** 2026-03-10
- **Status:** active

### Changelog
- 1.0 (Mar 10) — Initial build


Rewrite audit pages using patterns extracted from live SERP competitors. Produces unique, paste-ready content that outperforms what's currently ranking.

## Prerequisites

Before using this skill:
1. Audit must exist in `rankings.db` with `content_rewrite` or `section_rewrite` recs
2. Crawl JSON must exist for the client (current page content)
3. Competitor SERP analysis must be done (or do it now — see Step 1)

## Workflow

### Step 1: SERP Competitor Pull

For each target keyword the page should rank for:

1. `web_search` the keyword (count=10)
2. `web_fetch` the top 4-5 organic results (skip aggregators like Yelp/Reddit)
3. Extract from each competitor page:
   - H1 text
   - H2 structure (list all)
   - Opening paragraph pattern
   - Trust signals used (licensed/bonded, free estimates, savings claims, years experience)
   - FAQ presence and questions
   - City/geo mentions
   - Reviews/testimonials embedded
   - Word count estimate
   - Unique content angles (process breakdowns, educational content, comparison content)

Save extracted patterns to `clients/<client>/serp-analysis-<keyword-slug>.md` for reuse.

### Step 2: Pattern Synthesis

From competitor data, build a **rewrite blueprint** with:

**Structure Template:**
```
H1: [Primary keyword] in [Location] — keyword-first, no brand (Levenshtein rule)
Opening: Brand semantic triple + primary benefit hook + dollar/comfort claim
H2: What Is [Service]? — educational, builds topical authority
H2: Signs You Need [Service] — decision triggers, matches search intent
H2: Our [Service] Process — consultation → inspection → work → cleanup
H2: Why [Location] [Homeowners/Businesses] Choose [Brand] — trust signals + differentiators
H2: [Service] in [City List] — geo-relevance (8-12 cities, naturally written)
H2: Frequently Asked Questions — 4-5 Qs with FAQ schema potential
CTA: Free inspection/estimate
Cross-links: 2-3 related service pages (internal link recs from audit)
```

**Content Rules:**
- Opening paragraph: brand + service + location semantic triple in first sentence
- Every H2 section: 150-250 words, unique to location market
- Trust signals: "Licensed, Bonded & Insured", free estimate, dollar savings, experience years
- City mentions: weave naturally into content (not a raw list unless closing section)
- Reviews: embed 1-2 if client has location-specific testimonials
- Word count target: 1,200-1,800 words (outperform thin competitors without bloat)
- NO duplicate content from generic/other location pages — every paragraph unique

**Competitive Edge (add what competitors miss):**
- Proper schema (FAQ + LocalBusiness + Service)
- Internal cross-links between service pages
- E-E-A-T signals (team mention, certifications, years in market)
- Process detail (competitors are vague — be specific)
- Before/after framing when applicable

### Step 3: Generate Rewrites

For each pending `content_rewrite` rec:

1. Read current page content from crawl JSON
2. Identify FIND text (current opening, current H2 sections)
3. Write REPLACE text following the blueprint
4. Verify FIND text exists in crawl JSON (automated gate — never skip)
5. Store in DB: update `find_text`, `replace_text`, `expected_content` columns
6. Format as page-by-page work order (see format rule below)

**Output Format (per page):**
```markdown
## [Page URL]
**Current state:** [word count] words | [H1] | [meta desc status]
**Target keyword:** [primary keyword]

### Opening Paragraph
**FIND:** [exact current text from crawl]
**REPLACE WITH:** [new text with semantic triple + benefit hook]

### H2: [Section Name]
**FIND:** [exact current H2 + body]
**REPLACE WITH:** [new H2 + body with location-specific content]

### NEW SECTION: FAQ
**ADD AFTER:** [last H2 or before CTA]
**CONTENT:** [4-5 FAQ pairs]
```

### Step 4: Quality Gate

Before presenting to [REDACTED_NAME]:
1. ✅ Every FIND text verified against crawl JSON
2. ✅ No brand name in H1
3. ✅ Semantic triple in opening paragraph
4. ✅ City mentions present (minimum 5 location references per page)
5. ✅ Trust signals present (licensed/bonded, free estimate, savings)
6. ✅ FAQ section included
7. ✅ Cross-links to 2+ related service pages
8. ✅ Word count in 1,200-1,800 range
9. ✅ Zero duplicate content from generic pages (uniqueness check)
10. ✅ Run `hooks/pre-delivery.py` and `hooks/h1-brand-check.py`

### Step 5: Present for Approval

Show [REDACTED_NAME] ONE sample page first. Get approval on the pattern before batching the rest. Never generate all pages without checkpoint approval.

## Adapting the Template

The H2 structure template above is a starting point. Adapt based on:
- **What competitors actually use** (some niches need comparison content, cost breakdowns, or regulatory info)
- **Client's actual services** (don't recommend content for services they don't offer)
- **Search intent** (informational keywords need more educational content; transactional need more trust/CTA)
- **Existing content worth keeping** (if a section is already unique and good, don't rewrite it — flag as "KEEP")

## Files

- Competitor analysis saved per-keyword: `clients/<client>/serp-analysis-<keyword>.md`
- Rewrite output: stored in DB `recommendations` table + implementation guide doc
