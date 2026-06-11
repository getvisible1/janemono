# Post-Pipeline Cleanup Standard

**Created:** April 1, 2026  
**Why:** Audit 37 ([REDACTED_NAME]) required 6 manual cleanup rounds that should have been automatic. 6,543 recs → 2,212 after removing duplicates, garbage URLs, foreign domains, utility pages, and near-duplicate meanings. This document ensures it never happens again.

## The Problem

Every tool in the pipeline writes recs independently. Without coordination:
- Crawler stores both `www.` and non-`www.` URLs → duplicate recs
- Trailing slash and no-slash variants → duplicate recs
- GEO and QRG tools both flag "add date" for the same page → near-duplicate recs
- Same template issue (schema errors, placeholder links) gets a rec on every page → 458 copies of one rec
- Utility pages (thank-you, sitemap, terms) get recs they'll never use
- Foreign domain URLs from prior audits contaminate current audit

## Automatic Protections (Already Installed)

### 1. SQLite URL Triggers (DB-level, cannot be bypassed)
- **Tool:** `tools/install_url_triggers.py` — run once per new database
- **What:** Triggers on INSERT/UPDATE that auto-strip `www.`, force `https://`, add trailing slash
- **Tables covered:** recommendations, geo_scores, qrg_scores, content_rewrites, pr_links_uploaded, redirect_chains
- **Test:** Insert a `www.` URL → check it stored without `www.`

### 2. Client Validation Gate
- **Tool:** `hooks/client-validation.py --audit-id N --domain X`
- **When:** Phase 0 AND pre-delivery
- **What:** Catches wrong campaign_id, foreign domain URLs, www dupes

### 3. No-Jargon + AI Slop Hook
- **Tool:** `hooks/no-jargon-check.py --audit-id N`
- **When:** Pre-delivery
- **What:** 37 AI slop phrases + 5 jargon phrases checked in recs AND content_rewrites

## Manual Steps (Run ONCE After Pipeline Completes, Before Delivery)

### Step 1: URL Normalization Verification
```bash
python hooks/url-normalize.py --audit-id N --fix
```
Even with triggers, run this to catch anything that slipped through (bulk imports, direct SQL, etc.).

### Step 2: Deduplicate Exact Duplicates
Same page_url + title + source_tool appearing 2+ times. Keep lowest ID, delete rest.
```sql
-- Find them
SELECT page_url, title, source_tool, COUNT(*) as cnt
FROM recommendations WHERE audit_id=N
GROUP BY page_url, title, source_tool HAVING cnt > 1;
```

### Step 3: Merge Near-Duplicate Meanings
GEO and QRG tools both generate recs for the same thing:
- "Add publish/update date" (geo_audit) vs "Add published/updated date" (qrg_scoring)
- "Add author byline" from both tools
- "Add FAQ section" from both tools
- "Add schema types" from both tools
- "Entity authority" from both tools

**Rule:** Keep the one with more detail (longer `details` field). Delete the other.

### Step 4: Consolidate Site-Wide Recs
Any rec with the same title appearing on 20+ pages is a template-level issue.
- Consolidate into ONE rec with `[SITE-WIDE]` prefix
- Set `page_url` to domain root
- Note affected page count in details

### Step 5: Remove Utility Page Recs
These pages should NEVER have SEO recs:
- `/terms-of-use/`, `/terms-of-service/`, `/privacy-policy/`
- `/sitemap/`, `/sitemap_index.xml`, `/sitemap.xml`
- `/thank-you/`, `/thanks/`
- `/404/`, `/wp-admin/`, `/wp-content/`, `/feed/`
- `/cart/`, `/checkout/`, `/my-account/`, `/login/`
- `/tag/*`, `/page/*` (pagination)

**Keep:** `/contact/`, `/about/`, `/testimonials/` — these have SEO value.

### Step 6: Remove Foreign Domain URLs
```sql
DELETE FROM recommendations WHERE audit_id=N AND page_url NOT LIKE '%<client-domain>%';
```

### Step 7: Final Verification
Run the full clean check (all 8 checks must pass):
1. Zero www URLs
2. Zero trailing slash dupes
3. Zero garbage URLs (spaces, quotes)
4. Zero exact duplicates
5. Zero duplicate site-wide recs
6. Zero near-duplicate meanings on same page
7. Zero foreign domain URLs
8. Zero NULL/empty page_urls

## TODO: Automate This Entirely

**Build `tools/post_pipeline_cleanup.py`** that runs Steps 1-7 in one command:
```bash
python tools/post_pipeline_cleanup.py --audit-id N --domain [REDACTED_NAME]law.com
```
This should be a MANDATORY step in the pipeline — runs automatically after all tools complete, before any delivery.

Add to `hooks/pipeline-completeness.py` as a required check.

## Utility Page Exclusion List

Store in DB as `utility_patterns` table or as a constant in the cleanup tool:
```python
UTILITY_PATTERNS = [
    '%/terms-of-use/%', '%/terms-of-service/%', '%/privacy-policy/%', '%/privacy/%',
    '%/cookie-policy/%', '%/disclaimer/%',
    '%/sitemap/%', '%/sitemap_index.xml%', '%/sitemap.xml%',
    '%/thank-you/%', '%/thanks/%',
    '%/404%', '%/wp-admin/%', '%/wp-content/%', '%/wp-login%',
    '%/feed/%', '%/feed$',
    '%/cart/%', '%/checkout/%', '%/my-account/%', '%/login/%',
    '%/tag/%', '%/page/%',
    '%#%',  # fragment URLs
]
```

## Lessons Learned (Audit 37)

1. **URL triggers are bulletproof for www/slash** — but only if installed. Run `install_url_triggers.py` on every new DB.
2. **Near-duplicate recs are the biggest bloat source** — GEO and QRG independently flag the same issues. The merger in Step 3 is critical.
3. **Site-wide consolidation cut 3,555 recs** — template issues should be ONE rec, not N×pages recs.
4. **Don't rely on humans to run hooks** — automate at the DB layer (triggers) or pipeline layer (mandatory post-step).
5. **Utility pages waste tokens** — filter them out early, not at delivery time.
