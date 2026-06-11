# Implementation Document — Pre-Delivery Checklist
_Created March 23, 2026. Exists because I kept shipping broken docs._

## BEFORE YOU BUILD: Gate 3 Rule
1. Pick ONE page from the audit
2. Build that page's complete section
3. Send it to [REDACTED_NAME] for review
4. Get explicit "yes this format is right"
5. ONLY THEN build the rest

## Document Structure: BY URL
The doc is organized BY PAGE URL. NOT by tool. NOT by category.

For each URL, ALL recommendations appear together:
```
## [URL_REDACTED]

### Meta Title [Rec #1234] [Source: technical_seo_check]
- **BEFORE:** Current Title Here
- **AFTER:** Recommended Title Here

### Meta Description [Rec #1235] [Source: technical_seo_check]
- **BEFORE:** Current description...
- **AFTER:** Recommended description...

### H1 [Rec #1236] [Source: semantic_audit]
- **BEFORE:** Current H1
- **AFTER:** Recommended H1

### Schema [Rec #1237] [Source: schema_validation]
- **BEFORE:** ```json current schema ```
- **AFTER:** ```json recommended schema ```

### Content — Opening Paragraph [Rec #1238] [Source: content_analysis]
- **BEFORE:** First paragraph text from crawl...
- **AFTER:** Recommended replacement...

### Content — Section "About Us" [Rec #1239] [Source: content_analysis]
- **BEFORE:** Current H2 body text...
- **AFTER:** Recommended replacement...

### Entity Gaps [Source: entity_analyzer]
- Missing: [Entity Name] (Type: Organization, Competitor avg relevance: 45%)
- Missing: [Entity Name] (Type: Thing, Found on 3/5 competitors)
- Action: Add these entities to the content sections above

### Internal Links [Rec #1240] [Source: pagerank_analysis]
- Add link FROM this page TO: /related-service (anchor: "related service name")
- Add link FROM /blog/post TO this page (anchor: "keyword phrase")

### QRG Score: 45/100 [Source: qrg_score]
- Missing: Author bio
- Missing: Publication date
- Missing: External citations

### GEO Score: 38/100 [Source: geo_audit]
- Missing: Direct answer format
- Missing: Citation-worthy statistics
- Missing: Structured FAQ

### PageSpeed: Mobile 52/100 [Source: pagespeed_check]
- Issue: LCP 4.2s (target: <2.5s)
- Fix: Optimize hero image

### Content Disposition: REFRESH [Source: content_disposition]
- Reason: Good foundation, needs entity enrichment + semantic gaps filled
```

## Every Recommendation MUST Have:
1. **[Rec #ID]** — Database ID for traceability
2. **[Source: tool_name]** — Which tool/skill generated it
3. **BEFORE** — What's currently on the page (from crawl data)
4. **AFTER** — What it should be changed to
5. For non-FIND/REPLACE recs (entity gaps, PageSpeed, etc.): clear action statement

## Pre-Delivery Validation Script
Run this BEFORE showing the doc to [REDACTED_NAME]:

### Check 1: Every rec has a DB ID
- Scan doc for [Rec #] tags
- Count must match total recs in DB for this audit
- If mismatch: FAIL

### Check 2: Every rec has a source citation
- Scan doc for [Source:] tags
- Every rec must have one
- If missing: FAIL

### Check 3: Every FIND/REPLACE rec has BEFORE and AFTER
- Scan doc for **BEFORE:** and **AFTER:** 
- Count BEFORE must equal count AFTER
- If mismatch: FAIL

### Check 4: BEFORE text exists on the live page
- For every BEFORE text, verify it appears in the crawl JSON
- If any BEFORE text is fabricated: FAIL

### Check 5: No duplicate recs
- Check for same page_url + same category appearing twice
- If duplicates: FAIL

### Check 6: URL deduplication
- No www and non-www versions of same URL
- All URLs normalized to canonical form
- If duplicates: FAIL

### Check 7: All audited pages are in the doc
- Compare pages in content_dispositions to pages in the doc
- If any REFRESH/REWRITE page is missing: FAIL

### Check 8: Document is sorted by URL
- URLs appear in alphabetical order
- All recs for a URL are grouped together (no scattering)
- If scattered: FAIL

### Check 9: Site-wide recs have their own section
- Recs that apply to all pages (redirects, canonical domain, image format)
- Grouped at the TOP of the doc under "Site-Wide Recommendations"
- If mixed in with per-page recs: FAIL

### Check 10: No empty/untitled recs
- Every rec has a title
- Every rec has a page_url (or is explicitly site-wide)
- If blank: FAIL

## Process
1. Run all checks automatically via validation script
2. Fix ANY failures
3. Re-run checks until 10/10 pass
4. THEN show Gate 3 sample page to [REDACTED_NAME]
5. Get approval
6. Build full doc
7. Run checks again on full doc
8. Upload to Google Docs
9. Send link to [REDACTED_NAME] for final review
