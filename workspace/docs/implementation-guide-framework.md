# Implementation Guide Framework
_Last updated: 2026-04-02. Built from homepage template with [REDACTED_NAME]'s feedback._

## Document Structure

### Site-Wide Section (ONE TIME — do not duplicate per page)
The following data is site-level and goes in a single "Site-Wide Issues" section at the top of the doc (or as a separate doc). NEVER repeat on individual pages:
- Sitemap analysis
- Topical authority clusters
- Backlink profile (unless page-specific backlink data exists)
- Multi-hop redirect chains (site-wide list)
- NAP consistency
- GA4 traffic overview / site-wide traffic patterns
- Site-wide PageSpeed patterns
- Site-wide schema coverage stats
- Site-wide QRG checks (HTTPS, about/contact/privacy detection)

Individual pages reference these by section number ("See Site-Wide §X") but DO NOT duplicate the data.

### Page-Specific Content Only
Each page section contains ONLY data specific to that URL. Traffic data goes on the individual page IF it's page-specific (e.g., this page got 45 organic sessions). Site-wide traffic summaries do NOT repeat.

### Content Must Match Actual Page Structure
Before recommending any content additions or changes, verify HOW the page is built:
- If the page uses Elementor card blocks (image + title + description), don't recommend "add a text blurb" — recommend "add a new card block matching existing layout"
- If sections are visual widgets, the recommendation must account for the widget structure (image needed, Elementor block type, grid position)
- Reference the actual page builder detected in `widget_detection` table
- NEVER recommend adding content in a format that doesn't match the page's existing structure

## Per-Page Section Format

Every page in the implementation guide MUST include ALL of the following sections (page-specific data only). If a data source has no data for a page, say "No data — [tool] needs to run" rather than silently omitting.

### Page Header
- URL
- Current Title (with char count)
- Current H1
- Word Count
- PageRank Score + rank relative to site
- Internal Links In
- PageSpeed (Mobile/Desktop scores)
- LCP, CLS, TBT
- Current Schema types

### 1. TITLE TAG
- CURRENT (with char count)
- SUGGESTED (with char count)
- WHY (specific reasoning — what's missing, what the new version adds)

### 2. META DESCRIPTION
- CURRENT (with char count)
- SUGGESTED (with char count)
- WHY
- NOTE any claims that need client verification

### 3. H1
- CURRENT (with char count)
- SUGGESTED (with char count)
- WHY

### 4. H2 STRUCTURE
- List ALL current H2s
- List ALL suggested H2s
- WHY for each change

### 5. CONTENT CHANGES (Find → Replace)
Every content change must be:
- **FIND:** exact current text (copy-pasteable)
- **REPLACE WITH:** exact new text (copy-pasteable)
- **WHY:** specific reasoning

Categories:
- 5A, 5B, 5C... lettered subsections for each change
- Group by section of the page (hero, bio, practice areas, footer, etc.)

### 6. PAGERANK & LINK EQUITY ANALYSIS
- Page's PageRank score + site ranking
- How many links out (nav vs body vs footer breakdown)
- Top pages by PageRank — are they getting body links or just nav?
- Pages that SHOULD be linked but aren't
- Placeholder links wasting equity
- Equity distribution calculation
- Specific recommendations

### 7. PLACEHOLDER / BROKEN LINKS
- List each broken link with current href
- Provide exact replacement href
- WHY it matters (equity waste, crawler confusion)

### 8. INTERNAL LINKS TO ADD
For each new interlink:
- Anchor text
- Target URL
- Exact placement (which section, after which sentence)
- WHY (link depth reduction, equity flow, topical relevance)

### 9. IMAGE ISSUES
- Missing alt text — provide exact suggested alt
- Missing dimensions — provide width/height to add
- Unoptimized images — note format/size issues

### 10. SCHEMA IMPROVEMENTS
- Current schema (types + validation status)
- Issues with current schema
- Full JSON-LD block to add (copy-pasteable)
- Specific fixes to existing schema

### 11. OPEN GRAPH TAGS
- List all missing OG tags
- Provide exact HTML tags to add

### 12. PAGESPEED ANALYSIS
- Mobile/Desktop scores
- LCP, CLS, TBT with targets
- Top opportunities with estimated savings
- Specific developer instructions

### 13. TEXT-TO-HTML RATIO
- Current ratio vs target (>10%)
- Root cause analysis

### 14. QRG SCORES (Quality Rater Guidelines)
- Pull from qrg_scores table
- E-E-A-T assessment
- YMYL classification
- Specific improvements needed

### 15. CONTENT RELEVANCE ANALYSIS
- Relevance score (1-10)
- Primary keyword
- Search intent match
- Content gaps identified
- Specific recommendations (from content_relevance table)

### 16. REDIRECT CHAINS
- Any redirects involving this page
- Chain length + final destination
- Fix recommendations
- Redirect findings must be implementation-ready tables, not loose bullets.
- Include the table-qualified DB ID, one crawled page where the redirecting link was found, link location (`nav`, `header`, `footer`, `body`, or `unknown`), anchor text, affected page count when available, fix scope, bad linked URL, redirect target, redirect path, hops/statuses, severity, equity risk, and action.
- Use implementation-friendly labels: “Found on page,” “Bad linked URL,” and “Redirect target.” Do not use confusing duplicate labels like “Redirect URL” when the row means the internally linked URL that caused the issue.
- If the chain is a self-redirect loop, say so directly: “Self-redirect loop — repeated 301/302/etc. to the same URL; crawler stopped after X recorded hops.” For the Redirect target row, say “Same URL — self-redirect loop” instead of repeating the same long URL twice.
- If the link appears across many pages in `nav`, `header`, or `footer`, label it as a global menu/footer/template fix so the implementer knows where to look and does not edit pages one-by-one.

### 15. GSC QUERY SUMMARY
- **1-2 lines MAX.** Do NOT list individual queries.
- Format: "X total queries. Top non-branded: [keyword] at pos X. Branded queries dominate / Non-branded invisible / etc."
- If the page has 0 clicks on non-branded terms, say that in one sentence.
- Full GSC data lives in the DB — the doc just needs the insight, not the data dump.

### 16A. REDIRECT VERIFICATION (MANDATORY)
- After crawl captures redirect chains, run ALL source URLs through Googlebot UA verification
- Compare actual redirect destination vs DB-stored destination
- Fix mismatches in DB before building any docs
- Script: `tmp_verify_all_redirects.py` pattern (Googlebot UA, follow redirects, compare)
- This catches MalCare/WAF false redirects that poison the data
- Results saved to `<client>/redirect-verification-results.json`

### 17. ENTITY ANALYSIS
- Entity gaps (from entity_gaps table)
- Missing entities that competitors have
- Specific entity mentions to add with placement

### 18. BACKLINK PROFILE (homepage/key pages only)
- Authority score
- Referring domains
- Toxic percentage
- Geographic distribution issues
- Recommendations

### PRIORITY SUMMARY TABLE
At the bottom of every page section:
| Priority | Task | Section |
- CRITICAL, HIGH, MEDIUM, LOW
- Every task must reference its section number

---

## Data Sources Checklist

Before writing ANY page section, pull data from ALL of these. Check each one off:

- [ ] crawl_pages (title, meta, H1, H2s, H3s, word count, images, links, schema)
- [ ] recommendations (all categories for this URL)
- [ ] content_rewrites (H1, H2, meta_description rewrites)
- [ ] gsc_query_data (top queries, clicks, impressions)
- [ ] pagerank_scores (score, inlinks, outlinks)
- [ ] internal_link_depth (clicks from home, inlinks count)
- [ ] schema_validation (types, validity, errors)
- [ ] pagespeed_scores (mobile, desktop, LCP, CLS, TBT)
- [ ] technical_seo_checks (all checks for this URL)
- [ ] content_relevance (score, gaps, intent, recommendations)
- [ ] qrg_scores (E-E-A-T, YMYL scores)
- [ ] redirect_chains (any chains involving this URL)
- [ ] entity_gaps (missing entities)
- [ ] backlink_profile (site-wide, include on homepage + key pages)
- [ ] sitemap_analysis (site-wide)
- [ ] Crawl JSON (actual page text for find/replace, internal links structure with nav/body/footer locations, external links)
- [ ] abcd_scores (if available)

## Content Quality Rules

ALL suggested content (H1s, metas, rewrites, additions) MUST:
- Be specific to the page topic and jurisdiction
- Include geo targeting (city + state) where relevant
- Reference specific statutes/codes for legal pages
- Never use AI filler ("in today's digital landscape", "passionate", "comprehensive")
- Be ready to copy-paste — no placeholders like "add relevant content here"
- Follow tools/content_writing_rules.py standards

## What NOT to Do

- Do NOT silently skip sections with no data — say "No data" and why
- Do NOT generate the doc without [REDACTED_NAME]'s approval
- Do NOT ship generic recommendations ("improve content quality")
- Do NOT combine multiple pages into one task
- Do NOT use the auto-generator script without QA'ing every page against this checklist
- Do NOT rush to deliver — completeness > speed
