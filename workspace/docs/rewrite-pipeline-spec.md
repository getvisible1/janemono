# Rewrite Pipeline Integration Spec
*March 30, 2026 — Wire existing skills into implementation guide output*

## Goal
Every implementation guide includes actual before/after rewrites — not just "fix title tag" but the actual new title. The skills already exist. They just need to run automatically and feed into the guide.

## What Already Exists
1. `skills/semantic-seo-audit/` — Triple scoring, entity gaps, FIND/REPLACE suggestions
2. `skills/competitor-informed-rewrite/` — SERP competitor analysis → rewrite blueprints
3. `skills/service-page-rewriter/` — 7-part service page template
4. `skills/content-auditing-qrg/` — QRG E-E-A-T scoring
5. `skills/geo-audit/` — GEO/AI readiness
6. `tools/entity_analyzer.py` — Entity analysis (GCP NLP, free)
7. `skills/semantic-seo-audit/references/triple-rewrite-guide.md` — Before/after patterns

## What Needs to Be Built

### 1. `tools/rewrite_generator.py` — The Bridge Script

A single script that:
- Reads crawl data from DB (current title, meta desc, H1, H2s, body text, entities)
- Reads target keywords from AA keyword_page_map (if available)
- For each page with optimization recs, generates:

**Zero-token rewrites (formulaic, no LLM):**
- Title tag: keyword-first + location + brand, 50-60 chars
- Meta description: benefit + CTA + location, 130-155 chars
- H1: keyword-first, no exact title duplicate

**LLM-powered rewrites (gpt-4o-mini, ~$0.01/page):**
- Opening paragraph: brand semantic triple + primary benefit hook
- H2 restructure: suggested header hierarchy based on service-page-rewriter template
- Per-section FIND/REPLACE: current generic text → entity-rich replacement
- FAQ suggestions: 3-5 questions based on search intent

### 2. DB Storage — `content_rewrites` table

```sql
CREATE TABLE content_rewrites (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    audit_id INTEGER,
    campaign_id INTEGER,
    page_url TEXT,
    element_type TEXT,  -- title_tag, meta_description, h1, h2, opening_para, section, faq
    current_content TEXT,
    suggested_content TEXT,
    reasoning TEXT,
    source_skill TEXT,  -- semantic-seo-audit, competitor-informed-rewrite, etc.
    confidence REAL,
    created_at TEXT DEFAULT (datetime('now')),
    UNIQUE(audit_id, page_url, element_type, current_content)
);
```

### 3. Implementation Guide Integration

`tools/generate_implementation_guide.py` reads from `content_rewrites` table and renders:

```
**TSP-005: Optimize title tag [HIGH]**
Page: /pool-cleaning-services/

**CURRENT:** Pool Cleaning
**SUGGESTED:** Pool Cleaning Services in Greater Phoenix Area | T's Pools
**WHY:** Current title is 14 chars (too short). Suggested includes primary keyword,
location, and brand. 58 chars — optimal for SERP display.

---

**TSP-012: Rewrite opening paragraph [HIGH]**
Page: /pool-cleaning-services/

**CURRENT:**
> We offer pool cleaning services for residential and commercial customers.

**SUGGESTED:**
> T's Pools provides professional pool cleaning services across the Greater Phoenix Area,
> including Scottsdale, Tempe, and Mesa. Our weekly and bi-weekly maintenance plans keep
> your pool crystal clear with transparent pricing and same-week scheduling — no contracts required.

**WHY:** Current opening has no brand triple (brand + service + location), no trust signals,
no geographic coverage. Suggested version establishes entity relationships Google needs
to connect T's Pools with pool cleaning in Phoenix.
```

### 4. Pipeline Order

After crawl + technical checks + synthesis:
1. `tools/rewrite_generator.py --audit-id N --crawl path.json` 
2. Reads: crawl_pages, recommendations, page_entities, keyword data
3. Generates: title/meta/H1 (zero-token) + opening para/H2s/sections (gpt-4o-mini)
4. Stores: content_rewrites table
5. `tools/generate_implementation_guide.py` reads content_rewrites and renders before/after

### 5. Anti-Slop Rules (from semantic-seo-audit)
- No em dashes in suggested copy
- No "leverage", "harness", "elevate", "cutting-edge", "comprehensive"
- First-person voice for service pages (we/our)
- Answer-first formatting
- Run `tools/rec_keyword_check.py` on all suggested text — MUST pass
- Triples must target specific entity gaps from entity analysis, not generic patterns

## Estimated Cost Per Audit
- Zero-token rewrites: $0.00 (title, meta desc, H1)
- LLM rewrites: ~$0.05-0.15 per audit (gpt-4o-mini for opening paras + H2 suggestions)
- Total: under $0.20 per audit
