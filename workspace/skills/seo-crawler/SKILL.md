---
name: seo-crawler
description: Zero-LLM technical SEO site crawler. Collects robots.txt, sitemaps, SSL, security headers, meta tags, schema markup, H1s, images, internal/external links, and page speed data. Use as Phase 1 before running analysis with a smart model. Saves raw JSON for reuse.
---

# SEO Crawler (Zero-Token)

## Version
- **Current:** 1.2
- **Last Updated:** 2026-03-14
- **Status:** active

### Changelog
- 1.2 (Mar 14) — Git backup: March 14, 2026 - [REDACTED_NAME] schema updates, new schema verification skill, meeting reminders, rankings DB updates, and daily memory
- 1.0 (Feb 13) — Initial build


## Purpose
Crawl a site and collect all technical SEO data without burning LLM tokens. Save raw data to JSON for later analysis by a smart model.

## WHEN TO USE
- Any SEO audit (this is ALWAYS the first step)
- Checking a specific page's meta/schema/H1/links
- Getting fresh data for content recommendations
- Verifying implementation changes were made

## WHEN NOT TO USE
- Reading a single page's text content (use `web_fetch` instead)
- Non-SEO tasks
- Sites already crawled in the last 24 hours (reuse existing data unless explicitly asked to re-crawl)

## INPUT
- Domain name or specific URLs (`--urls`)
- Max pages flag (`--max-pages 0` for audits, `--max-pages 10` for quick recon)
- Output directory (`--output clients/`)

## OUTPUT
- JSON file: `{domain}-crawl.json` or `{domain}-checkpoint-{N}.json`
- Contains: all pages with meta, schema, headings, links, images, speed, status codes
- Feed into: `pre-delivery.py` hook, `technical-seo-checker`, `semantic-seo`, `keyword_scan.py`

## MANDATORY RULES

### Rule 1: Always Crawl Everything
**NEVER use the default page cap for audit/analysis crawls.** Use `--max-pages 0` (unlimited) or set it higher than the sitemap count.

**Lesson learned (2026-02-28):** [REDACTED_NAME] had 73 sitemap URLs. Crawled with default cap of 60. Missed the NY page (#64 in queue). Built an entire implementation doc with missing page data. Never again.

### Rule 2: Verify Completeness After Every Crawl
After crawling, ALWAYS:
1. Compare pages_crawled vs sitemap_urls -- they should match
2. Cross-reference key pages from rankings data against crawl URLs
3. If ANY ranked page is missing, STOP and re-crawl before building recommendations
4. Tell [REDACTED_NAME] immediately if a page couldn't be crawled (blocked, 404, timeout)

### Rule 3: Never Build Recommendations on Incomplete Data
If the crawl is missing pages, do NOT proceed. Re-crawl first.

## SEMANTIC TRIPLE ANALYSIS (MANDATORY POST-CRAWL)

After every audit crawl, before building recommendations:
1. Run semantic triple scoring on all priority/ranked pages
2. Score: H1 triple, H2 triples, body triples, entity associations, answer-first phrasing, category positioning
3. If average score < 25 (F grade), semantic fixes become Phase 1 priority
4. Include semantic findings in every implementation doc

Never skip this step. Technical fixes without semantic analysis = incomplete audit.

## Usage

```bash
# Full crawl for audits (ALWAYS use this)
python skills/seo-crawler/crawl.py <domain> --max-pages 0 --output clients/

# Quick recon only (NOT for building recommendations)
python skills/seo-crawler/crawl.py <domain> --max-pages 10 --output clients/
```

### Examples
```bash
# Full audit crawl (unlimited pages)
python skills/seo-crawler/crawl.py [REDACTED_NAME]company.com --max-pages 0 --output clients/

# Quick check (NOT for audit use)
python skills/seo-crawler/crawl.py example.com --max-pages 10
```

## What It Collects
- SSL certificate validity and expiry
- HTTP to HTTPS redirect
- robots.txt content and analysis
- Sitemap parsing (including sitemap indexes)
- Per-page: title, meta description, canonical, H1s, H2s, schema/JSON-LD, OG tags
- Per-page: images (alt text, dimensions), internal/external links
- Per-page: security headers (HSTS, CSP, X-Frame-Options, etc.)
- Per-page: response time, status code, page size
- Summary stats across all pages

## Output
Saves `{domain}-crawl.json` with full raw data. Use this file as input for the `technical-seo-checker` skill analysis phase.

## Two-Phase Workflow
1. **Crawl** (this skill): `python crawl.py domain.com --output clients/` — zero tokens
2. **Analyze** (smart model): Read the JSON, run one of:
   - `technical-seo-checker` skill — full technical audit
   - `semantic-seo` skill — entity alignment and semantic structure audit

## Comprehensive Audit Gate
When this crawl is part of a comprehensive audit workflow, ask preflight questions before deep analysis modules:
- Should optional content-audit module be included?
- If yes, which modes (Quality / Structure / Migration)?
- What scope (full site / sections / selected URLs)?
- Sample-first or full-page coverage?

Do not run the content-audit module by default; run only after explicit confirmation.
