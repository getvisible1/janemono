# Recommendation Engine Rules — v1.0 (March 23, 2026)

_This document defines HOW recommendations are generated after audit data is collected. It is part of the audit framework, not a one-off process. Every audit runs through these rules._

## When This Runs
After all 36 audit checks pass the mandatory checkpoint. Before deliverable generation.

## Scope
**Every SEO-relevant page gets recommendations.** Skip utility pages that don't need optimization:
- Contact Us
- Privacy Policy
- Terms of Service / Terms & Conditions
- Cookie Policy
- Data Processing Agreement
- Legal disclaimers
- Login/signup pages
- Thank you / confirmation pages
- Tag/category/archive pages with no unique content
- Pagination pages (/page/2, /page/3)

These get flagged as "no optimization needed" and excluded from recommendations. Everything else gets:
- Meta title: current → recommended
- Meta description: current → recommended
- H1: current → recommended
- Schema: what's needed
- Internal linking: what to add
- Content: what to change

Priority ordering determines implementation sequence, but the ANALYSIS covers everything.

**NO SAMPLING. NO "TOP PAGES." NO "LET'S START WITH 5."**
If the crawl found 60 optimizable pages, all 60 get the full treatment. The only filter is the exclusion list above. Full audit = full audit. This is not negotiable.

## Mandatory Rules (applied automatically, not by memory)

### 1. H1 Rule
- H1 = keyword-first, matches search query (smallest Levenshtein distance)
- NO brand name in H1 — brand goes in opening paragraph as semantic triple
- Source: [REDACTED_NAME] Entity Alignment Framework
- Hook: `hooks/h1-brand-check.py` validates this before delivery

### 2. Semantic Triple Rule
- Every page's opening paragraph must contain: [Brand] is a [location/type] [service] that [action verb]
- Pattern: "[REDACTED_NAME] Inc is a Salesforce-native lending automation platform that streamlines loan origination..."
- At least 1 triple per 200 words in body content
- Entity-Property-Value throughout

### 3. Meta Title Rule
- Primary keyword first, brand at end: "Salesforce Loan Origination Software | [REDACTED_NAME] Inc"
- 50-60 characters
- Must include the page's target keyword from AA/GSC data
- No generic titles like "[REDACTED_NAME] - Solutions"

### 4. Meta Description Rule
- 130-155 characters
- Include primary keyword naturally
- Include call to action
- Brand name OK in meta description
- Must be unique per page (no duplicates)

### 5. Anti-Slop Rule
- No throat-clearing openers
- No passive voice
- No SEO slop phrases ("look no further", "trusted partner", "comprehensive solutions")
- No unnecessary adverbs
- No em dashes
- Every piece of text must pass `~/.openclaw/skills/seo/references/anti-slop.md`

### 6. Service Page vs Educational Page
- Determine page type BEFORE writing recommendations
- Service pages: sales-focused, "we/our" voice, specific problems solved, CTAs
- Educational pages (blogs): can be informational
- Never write educational content for a service page

### 7. Keyword Data Required
- Every title/H1/meta rec must reference actual keyword data (AA position, GSC impressions, search volume)
- No recommendations based on gut feeling
- Target keywords assigned from: AA tracked keywords + GSC top queries per URL

### 8. Before/After Format (MANDATORY)
Every recommendation must include:
```
URL: [URL_REDACTED]
CURRENT: [exact current value from crawl]
RECOMMENDED: [new value]
REASON: [specific data point — "ranks #8 for 'salesforce loan origination', adding to title improves relevance"]
```

### 9. Content Body Rules
- Match the existing page's text style and voice
- No AI fluff — recommendations must sound like a human wrote them
- Verify technical claims against the actual product
- Consistent terminology (same product names everywhere)
- Keyword density 1-2% per section, never >3%
- Never repeat exact phrase in back-to-back sentences

### 10. Internal Link Rules
- Every internal link rec must specify: source URL, exact anchor text, target URL, placement location
- Anchor text forms semantic triple
- Verify link doesn't already exist on source page
- Check live HTML for existing links before recommending

### 11. Schema Rules
- Organization schema on every page
- SoftwareApplication on product pages
- Article with author on blog posts
- FAQPage on pages with FAQ sections
- BreadcrumbList for navigation
- LocalBusiness for location pages

### 12. Content Integration Rule
- Look for existing sections that can be upgraded FIRST
- Don't add new sections when existing ones can be enhanced
- Check for redundant sections before recommending new content

### 13. Redirect Check Rule
- Before generating recs for ANY URL, verify it's not a redirect
- www vs non-www, http vs https — confirm canonical
- Exclude redirecting URLs from all recommendations

### 14. Entity Gap Integration
- CRITICAL-Concept gaps → map to existing H2 sections
- CRITICAL-Modifier gaps → weave into existing copy
- Subtopic variants → add as natural mentions
- Use crawl JSON H2 structure for placement mapping

## Output Format

### Per-page JSON:
```json
{
  "url": "[URL_REDACTED]",
  "page_type": "service",
  "current_title": "Loan Origination Platform for Lenders and Brokers",
  "recommended_title": "Salesforce Loan Origination Software for Lenders & Brokers | [REDACTED_NAME]",
  "title_reasoning": "Ranks #8 for 'best salesforce loan origination system'. Adding 'Salesforce' and 'Software' to title aligns with search queries.",
  "current_meta_description": "End-to-end loan origination in Salesforce...",
  "recommended_meta_description": "Automate loan origination in Salesforce. Intake, underwriting, decisioning, and offers in one platform built for lenders, brokers, and CDFIs.",
  "current_h1": "Loan Origination",
  "recommended_h1": "Salesforce Loan Origination Software for Lenders and Brokers",
  "h1_reasoning": "H1 should match search query. Current H1 is product-name-only. Adding target keyword phrase.",
  "schema_needed": ["SoftwareApplication", "Organization", "BreadcrumbList"],
  "entity_gaps": ["underwriting automation", "credit decisioning", "document collection"],
  "target_keywords": ["salesforce loan origination", "loan origination software salesforce"],
  "current_positions": {"best salesforce loan origination system": 8, "loan origination software salesforce": 30},
  "priority": "P1",
  "internal_links_needed": [
    {"from": "/blog/seamless-loan-approvals...", "anchor": "loan origination software", "to": "/products/loan-origination", "placement": "2nd paragraph"}
  ]
}
```

### DB Storage
All recommendations → `recommendations` table with:
- audit_id, page_url, category, subcategory, priority
- find_text (current value), replace_text (recommended value)
- details (reasoning with data references)
- source_tool = 'recommendation_engine'

## Process Integration
This is step 37 in the pipeline — runs AFTER all 36 data checks pass. Add to `audit_registry.json`:
```json
{
  "name": "recommendation_generation",
  "phase": 9,
  "phase_name": "Recommendation Generation",
  "display_name": "Generate specific recommendations",
  "db_table": "recommendations",
  "execution": "hybrid",
  "depends_on": ["all_checks_passed"],
  "active": true
}
```

## OpenAI Validation Pass (MANDATORY)
After generating all recommendations, before delivery:

1. Pull ALL recs from DB for this audit_id
2. Pull keyword data (AA rankings + GSC queries) for context
3. Send to gpt-4o in batches for validation:
   - Meta titles: length 50-60 chars? Keyword included? Brand at end?
   - H1s: NO brand name? Keyword-first? Matches search queries?
   - Meta descriptions: 130-155 chars? CTA included? Primary keyword?
   - Schema: appropriate types for page type?
   - Cross-check: any cannibalization created by new titles?
   - Coverage: any important pages missing recs?
4. Fix any issues found — UPDATE recommendations table
5. Save validation report to DB and output file
6. Log issues found + issues fixed

This is NOT optional. Every audit's recommendations go through OpenAI validation before delivery.

## Quality Gate
Before deliverable generation:
1. Every page has title/meta/H1 rec or documented "no change needed"
2. H1 brand check passes (hooks/h1-brand-check.py)
3. Anti-slop filter passes
4. Keyword density check passes
5. No duplicate recommendations
6. Every rec has before/after with data reasoning
