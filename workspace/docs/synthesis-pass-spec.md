# Synthesis Pass Specification
_Created March 25, 2026. This is the blueprint for tools/audit_synthesis.py rebuild._
_After tonight's [REDACTED_NAME] audit, we learned the synthesis pass needs to be fully automated._

## What This Tool Does
Reads ALL tool data from the DB for a given audit_id and generates a complete set of recommendations across every category. One command, full output. No manual prompting.

## Usage
```
python tools/audit_synthesis.py --audit-id 37 --domain [REDACTED_NAME]law.com
```

## Input: DB Tables It Reads
| Table | What It Provides |
|---|---|
| pagerank_scores | Equity distribution, dangling pages, low-PR pages |
| orphan_pages | Pages with zero inbound links |
| internal_link_depth | Click depth from homepage |
| technical_seo_checks | Meta, title, H1, canonical, alt, heading failures |
| url_cannibalization | Keywords where multiple pages compete |
| geo_audit_results | AI/GEO readiness scores per page |
| qrg_scores | E-E-A-T quality scores per page |
| abcd_scores | Creative quality scores per page |
| content_dispositions | Keep/refresh/rewrite/merge/prune per page |
| redirect_chains | Internal links pointing to redirects |
| schema_validation | Missing/incorrect structured data |
| entity_analysis / page_entities | Entity coverage and gaps |
| content_uniqueness | Duplicate/near-duplicate pages |
| thin_content | Pages below word count threshold |
| crawl_pages | Full crawl data for FIND text extraction |

## Output: Recommendation Categories It Generates

### 1. internal_links (HIGH priority)
**Source:** pagerank_scores (dangling + low-PR), orphan_pages, internal_link_depth
**Logic:**
- Dangling pages (outlinks=0): Recommend 3-5 contextual outlinks to related pages
- Orphan pages (inlinks=0): Find 2-3 high-PR related pages that should link TO the orphan
- Low-PR service pages: Identify blog posts and hub pages that should link down
- Deep pages (depth > 3): Recommend adding to nav or hub page
**Fields:** page_url, source_url, target_url, pagerank, inlinks

### 2. technical_seo (HIGH priority)
**Source:** technical_seo_checks WHERE status='fail'
**Logic:**
- Missing meta descriptions: Write new ones from page content (crawl_pages.paragraphs)
- Short/long titles: Rewrite with target keyword + brand
- Missing/duplicate H1: Write correct H1
- Canonical mismatches: Specify correct canonical
- Image alt text: Write descriptive alt from context
- Heading hierarchy gaps: Recommend fixes
**Fields:** page_url, find_text (current), replace_text (new), current_value

### 3. cannibalization (HIGH priority)
**Source:** url_cannibalization WHERE severity='critical'
**Logic:**
- Identify primary URL for each keyword (highest impressions/clicks)
- Recommend: differentiate titles/H1s, add canonical signals, or merge/redirect
- Cap at 50 in doc, rest in backlog sheet
**Fields:** page_url, details (competing URLs + keyword + impressions)

### 4. geo_readiness (MEDIUM priority)
**Source:** geo_audit_results WHERE geo_score < 50
**Logic:**
- Site-wide template recs (not 261 individual recs):
  - FAQ schema on service pages
  - Conversational Q&A sections
  - Evidence/citation density improvements
  - Author schema + bios
- Per-page only for bottom 20 worst scores
**Fields:** page_url (site-wide or specific), details with dimension scores

### 5. schema (MEDIUM priority)
**Source:** schema_validation
**Logic:**
- Missing JSON-LD on service pages
- Wrong @type for page content
- Inconsistent Organization/LocalBusiness across pages
- Site-wide template rec + per-page specifics for worst offenders
**Fields:** page_url, details (what schema to add/fix)

### 6. eeat (MEDIUM priority)
**Source:** qrg_scores
**Logic:**
- Site-wide: author bios, publication dates, credentials, external citations
- Per-page for YMYL pages scoring below 30
- Tie to specific QRG checks that failed
**Fields:** page_url, details (which checks failed + fix)

### 7. content_quality (MEDIUM priority)
**Source:** abcd_scores, content_dispositions
**Logic:**
- Pages with ABCD < 5/20: full content overhaul rec
- Weakest dimension per page drives the specific rec
- Disposition-aware: don't write content recs for MERGE/PRUNE pages
**Fields:** page_url, details (ABCD scores + weakest dimension)

### 8. redirects (MEDIUM priority)
**Source:** redirect_chains
**Logic:**
- For each redirect chain: update internal link to final destination
- Remove redirect URLs from sitemap
**Fields:** source_url (page with bad link), find_text (old URL), replace_text (final URL)

### 9. content_uniqueness (HIGH priority for duplicates)
**Source:** content_uniqueness
**Logic:**
- DUPLICATE (>90%): merge/redirect rec
- NEAR-DUPLICATE (75-90%): differentiate content rec
**Fields:** page_url, target_url (the page it duplicates), details

### 10. thin_content (HIGH priority)
**Source:** thin_content
**Logic:**
- Pages below threshold: expand content rec with specific topics to cover
**Fields:** page_url, details (current word count, target, topics to add)

## Rec Format (EVERY rec must have these)
```sql
INSERT INTO recommendations (
    audit_id, campaign_id, page_url, category, priority,
    title, details, find_text, replace_text,
    target_url, source_url, pagerank, inlinks, source_tool
)
```

- **title**: Short action statement ("Fix orphan page", "Add outlinks to equity sink")
- **details**: WHAT is wrong + WHY it matters for rankings + HOW to fix it
- **find_text**: Current text/value (when applicable, extracted from crawl data)
- **replace_text**: New text/value (when applicable)
- **source_tool**: Which tool's data drove this rec

## Disposition Awareness
Before writing ANY rec for a page, check content_dispositions:
- KEEP/REFRESH/REWRITE → write full recs
- MERGE/PRUNE/REDIRECT → only write the merge/prune/redirect rec, skip everything else

## Deduplication
- Before inserting, check if a rec already exists for same page_url + category + title
- Skip if exists (don't duplicate)
- The 169 existing opening_para recs must not be touched

## Volume Caps (for implementation doc)
- Internal links: all (these are high-impact)
- Technical SEO: all failures get recs
- Cannibalization: top 50 critical in doc, rest in backlog
- GEO: site-wide template recs + bottom 20 individual pages
- Schema: site-wide + worst 20
- E-E-A-T: site-wide + worst 20 YMYL pages
- Redirects: all
- Content quality: top 30 worst ABCD scores

## Exit Checks
After generating all recs:
1. Run client validation: `python hooks/client-validation.py --audit-id N --domain X`
2. Print totals by category and priority
3. Verify no foreign URLs in recs
4. Verify no recs for MERGE/PRUNE pages (except the merge/prune rec itself)
