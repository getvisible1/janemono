# Audit Delivery Orchestrator — Build Spec
Created: 2026-03-28 | Approved by [REDACTED_NAME]

## One Command
```
python tools/run_audit_delivery.py --audit-id 38
```

Auto-detects campaign_id and domain from DB. Outputs:
- Implementation doc (DOCX) for Critical + High recs
- Spreadsheet (XLSX) for Medium + Low recs (only if 300+ total recs)
- Both go to `clients/<domain>-audit-<date>/` output dir

## Pipeline Steps (in order)

### Step 0: Validate
- Audit exists in `audits` table
- Get campaign_id, domain from DB
- Confirm tool_runs has entries for this audit

### Step 1: URL Normalize + Phantom Purge
- Run `hooks/url-normalize.py --audit-id N --fix`
- This now includes redirect phantom purge (already built)
- If a URL 301s to another URL in crawl_pages, delete source from ALL tables

### Step 2: Client Validation
- Run `hooks/client-validation.py --audit-id N --domain X`
- Catches wrong campaign_id, foreign URLs, www dupes

### Step 3: Pipeline Completeness Check
- Run `hooks/pipeline-completeness.py --audit-id N`
- Verifies all expected tools ran and have data
- WARN (don't block) for tools with 0 rows that legitimately can be 0

### Step 4: Rec Population (THE BIG ONE)
Convert every tool table's findings into `recommendations` rows.

**Source tables and what they generate:**

1. `technical_seo_checks` → title fixes, meta desc fixes, canonical fixes, H1 fixes, heading hierarchy, etc.
   - Simple format: "Change title to: [X]" or "Add meta description: [X]"
   - Generate actual replacement text using GSC keywords for that page
   
2. `geo_scores` → GEO optimization recs (location entities, service area content)

3. `qrg_scores` → Quality rater guideline recs (E-E-A-T signals, trust signals)

4. `page_entities` → Entity gap recs (missing entities vs competitors)

5. `internal_link_depth` + `orphan_pages` + `pagerank_scores` → Internal linking recs
   - Specific: "Add link FROM [page A] TO [page B] with anchor text '[X]'"
   - Use PageRank to prioritize link sources

6. `schema_validation` → Schema recs (add/fix JSON-LD)
   - Generate actual schema code blocks

7. `content_dispositions` → Page-level actions (rewrite/refresh/prune/merge/redirect)
   - PRUNE = delete page + 410
   - REDIRECT = 301 to target
   - REWRITE = full content rewrite (ACTUALLY WRITE IT using semantic SEO skill)
   - REFRESH = partial update

8. `thin_content` → Content expansion recs with word count targets

9. `redirect_chains` → Only for BROKEN chains (loops, 404s, 3+ hops)
   - Do NOT generate recs for working 301s (severity='ok')

10. `pagespeed_scores` → Performance recs (only if scores < 50)

11. `sitemap_audit` / `sitemap_analysis` → Sitemap fix recs

12. `gsc_keywords` → Keyword targeting recs per page (which keywords to target, what position)

13. `backlink_profile` → Link profile summary (informational, rarely generates tasks)

14. `blog_detection` → Blog identification (informational)

15. `cannibalization` → Keyword cannibalization fixes (merge/differentiate pages)

16. `topical_authority` → Topical coverage gaps

17. `widget_detection` → Third-party widget issues

18. `content_uniqueness` → Duplicate content fixes

19. `audit_synthesis` → Already-merged multi-tool findings (use as additional context, don't double-count)

**Each rec row has:**
- audit_id, campaign_id, page_url
- category (technical_seo, content, internal_links, schema, geo, eeat, etc.)
- priority (critical, high, medium, low)
- title (short, actionable)
- details (the actual instruction)
- find_text / replace_text (when applicable — NOT for everything)
- source_tool (which tool generated this)
- dedup_hash (prevent duplicates across tools)

**Dedup rules:**
- Same page + same category + same fix = one rec, not two
- If technical_seo_checks says "fix title" AND audit_synthesis says "fix title" → one rec
- Use dedup_hash = hash(page_url + category + title_normalized)

### Step 5: Generate Doc (MD)

**Structure:**
1. **Header:** Client name, domain, date, audit ID
2. **Tool Accountability Summary:** Table showing every tool, rows produced, recs generated
   - "Site Crawler: 9 pages → 0 recs (data source only)"
   - "Technical SEO: 75 checks → 14 recs"
   - "GEO Audit: 9 scores → 6 recs"
   - "Cannibalization: 0 findings → 0 recs"
   - This proves nothing was missed
3. **General Findings Summary:** 2-3 paragraph overview of site health
4. **Site-Wide Tasks:** Tasks not tied to a specific page (robots.txt, sitemap, redirects)
5. **Page-by-Page Tasks:** Grouped by page, ordered by priority
   - Each task has a unique ID (e.g., TSP-001)
   - Simple fixes: "Change meta description to: [text]"
   - Complex fixes: Full instructions
   - Content rewrites: ACTUAL CONTENT (not outlines)
   - Schema: Actual JSON-LD code blocks
   - Internal links: Specific source → target with anchor text
6. **Checklist:** All tasks as checkboxes at the end

**Task format (simple fixes):**
```
TSP-003: Update meta description [HIGH]
Page: /pool-cleaning-services/
Change meta description to: "Professional pool cleaning services in Phoenix AZ. Weekly & bi-weekly plans, transparent pricing, 5-star rated. Get a free quote today!"
Source: technical_seo_checks
```

**Task format (content rewrite):**
```
TSP-015: Rewrite pool-repair page content [CRITICAL]
Page: /pool-repair/
Current: 0 words (empty page)
Target: 800+ words

[FULL REWRITTEN CONTENT HERE - not an outline]

Source: content_dispositions, thin_content, semantic_seo
```

**NOT hardcoded for T's Pools.** Uses DB data for:
- Brand name → from crawl_pages title or client table
- Services → from page URLs and GSC keywords
- Location → from page entities
- Phone number → from crawl data (extracted from page content)

### Step 6: Run Quality Hooks
- no-jargon-check.py
- placement-check.py (every content addition has WHERE)
- source-completeness.py (every rec cites source tool)
- no-raw-tables.py (no pipe tables in output)
- pre-delivery.py (factual claims match crawl data)

### Step 7: Convert to DOCX
- Run md_to_docx.py
- Formatted with proper headings, checkboxes, code blocks

### Step 8: Generate Spreadsheet (conditional)
- Only if total recs > 300
- Medium + Low priority recs go here
- Columns: ID, Page URL, Category, Priority, Title, Details, Source Tool, Status

## Rules Baked Into Code

1. **Redirect phantoms:** URL that 301s to another crawled URL = not a page, no recs
2. **No false positives:** Working 301 redirects (severity='ok') are NOT tasks
3. **No brand in H1** (existing hook)
4. **No AI slop in content rewrites** — use semantic SEO triples, real entities, real keywords
5. **Every rec traces to a source tool** — no orphan recommendations
6. **Dedup across tools** — same fix from two tools = one rec
7. **cdn-cgi, wp-admin, email-protection URLs excluded** — not real pages

## Files to Create/Modify

### NEW:
- `tools/run_audit_delivery.py` — orchestrator (calls everything in order)
- `tools/populate_recommendations.py` — the rec populator (Step 4)

### MODIFY:
- `tools/generate_implementation_guide.py` — rewrite to read from `recommendations` table instead of `audit_synthesis`
- `hooks/url-normalize.py` — already done (phantom purge added)

### EXISTING (use as-is):
- `hooks/pipeline-completeness.py`
- `hooks/client-validation.py`  
- `hooks/no-jargon-check.py`
- `hooks/placement-check.py`
- `hooks/source-completeness.py`
- `tools/md_to_docx.py`

## Test Plan
1. Run on T's Pools (audit 38, campaign 999888)
2. Verify: phantom URLs gone, no false redirect recs
3. Verify: every tool's findings represented in recs or logged as "0 recs"
4. Verify: doc has tool accountability summary
5. Verify: simple fixes use simple format
6. Verify: all hooks pass
7. Run on second client ([REDACTED_NAME] audit 36?) to prove generalization
