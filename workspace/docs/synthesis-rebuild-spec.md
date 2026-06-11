# Synthesis Pass Rebuild Spec
*March 30, 2026 — Permanent fix for thin/missing recs*

## Problem

The current pipeline has two layers that generate recs:

1. **`tools/technical_seo_check.py`** — Generates recs from crawl data, but ONLY for failures (missing title, missing H1, etc.). If a page has a title, it gets no title rec even if the title sucks.
2. **`tools/audit_synthesis.py`** — Reads all DB tables and generates higher-level recs. Currently only produces broad category recs (content_quality, schema, backlinks, topical_authority). Misses specific on-page optimization opportunities.

**Result:** Homepage of T&S Pools had rich crawl data (title, meta desc, H1, 20 placeholder links, empty OG tags, low text ratio, missing image dimensions) but only got 5 recs — none for title optimization, meta desc optimization, images, OG tags, placeholder links, or page speed.

## Solution: Two-Part Fix

### Part 1: Expand `technical_seo_check.py` to generate OPTIMIZATION recs (not just failure recs)

Currently checks: does title exist? → fail/pass
Should also check: is title optimized? → specific rec

**New checks per page (from crawl data alone, zero LLM):**

| Check | Source Field | Fail Condition | Rec Category |
|-------|-------------|----------------|--------------|
| Title length | title_length | <30 or >60 chars | title_tag |
| Title keyword presence | title + target keyword | Primary keyword not in title | title_tag |
| Meta desc length | meta_description_length | <120 or >160 chars | meta_description |
| Meta desc CTA | meta_description | No action word (call, get, learn, schedule, etc.) | meta_description |
| H1 matches title | h1s[0] vs title | H1 = exact copy of title | h1_optimization |
| H1 keyword presence | h1s[0] + target keyword | Primary keyword not in H1 | h1_optimization |
| Images missing alt | images_missing_alt | >0 | images |
| Images missing dimensions | images_missing_dimensions | >0 | images |
| OG tags missing | og_tags | Empty or missing og:title/og:description/og:image | meta_tags |
| Text ratio | text_ratio | <10% | content_quality |
| Placeholder links | placeholder_links_count | >0 | internal_links |
| Word count thin | word_count | <300 for service pages | thin_content |
| External links | external_links_count | 0 for service pages | eeat |
| Schema type | schema_types | Missing or wrong type for page type | schema |
| Canonical issues | canonical vs url | Mismatch or missing | canonical |
| Heading hierarchy | heading_sequence | Skipped levels (h1→h3) | heading_optimization |
| Contact links | contact_links | Missing on service pages | local_seo |
| Page speed | pagespeed_scores table | Performance <50 | page_speed |
| Internal link equity | internal_link_depth table | Orphan or depth >3 | internal_links |
| Hreflang | hreflang | Multi-language site without hreflang | technical_seo |

### Part 2: Rebuild `audit_synthesis.py` to generate cross-page recs

These require looking at multiple pages/tables together:

| Check | Source Tables | Rec Category |
|-------|-------------|--------------|
| Cannibalization | url_cannibalization | cannibalization |
| Thin content clusters | thin_content | content_disposition |
| Redirect chains | redirect_chains | redirects |
| Schema consistency | schema_validation | schema |
| E-E-A-T gaps | qrg_scores | eeat |
| GEO readiness | geo_scores | geo_readiness |
| Backlink profile | backlink_profile | backlinks |
| Topical authority gaps | topical_authority | content_strategy |
| Content uniqueness | content_uniqueness | content_quality |
| ABCD creative scores | abcd_scores | content_quality |
| Entity coverage gaps | page_entities | entity_alignment |
| Internal link graph | pagerank_scores + internal_link_depth | internal_links |

### Part 3: Rec quality standards (every rec, always)

Every rec MUST have:
- **WHAT:** Specific finding with current value ("Title is 28 chars, below 30 minimum")
- **WHY:** Impact on rankings/users (not jargon)  
- **HOW:** Exact action with WHERE to make the change
- **Priority:** critical/high/medium/low based on impact
- **Source tool:** Which tool generated it

### Implementation Plan

1. **Expand `technical_seo_check.py`** — Add optimization checks (Part 1). These run on crawl JSON, zero LLM tokens. Each check produces a rec with WHAT/WHY/HOW.

2. **Rebuild `audit_synthesis.py`** — Replace current broad-stroke logic with specific cross-page checks (Part 2). Reads from DB tables, generates specific recs.

3. **Dedup layer** — Both tools write to `recommendations` table. Add dedup: if technical_seo_check already created a "missing schema" rec, audit_synthesis shouldn't create another one.

4. **Pipeline integration** — Both tools run automatically in every audit. Order: technical_seo_check first (per-page), then audit_synthesis (cross-page), then implementation guide generator.

### What This Fixes

- Homepage getting only 5 recs → will get 15+ specific actionable recs
- "Full content rewrite required" (vague) → specific title/meta/H1/content recs
- Missing categories entirely (images, OG tags, placeholder links, page speed)
- Every page gets comprehensive coverage from crawl data alone

### What This Does NOT Do (stays manual/LLM)

- Content rewrites (actual new copy) — still needs LLM or human
- Keyword research — still needs tools like AA/SEMrush
- Competitive analysis — still needs SERP data
- Link building strategy — still needs human judgment

## Estimated Effort

- Part 1 (technical_seo_check expansion): ~2 hours
- Part 2 (audit_synthesis rebuild): ~3 hours  
- Part 3 (dedup + integration): ~1 hour
- Testing on T&S Pools + verification: ~1 hour

Total: ~7 hours of dev time (sub-agent work)
