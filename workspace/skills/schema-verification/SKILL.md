# Schema Verification Skill

## Version
- **Current:** 1.0
- **Last Updated:** 2026-03-14
- **Status:** active

### Changelog
- 1.0 (Mar 14) — Initial build


## WHEN TO USE
- **MANDATORY** after generating or updating schema JSON-LD files for any client
- **MANDATORY** before sending schema files for deployment
- No schema ZIP leaves this machine without passing verification

## WHEN NOT TO USE
- For general SEO audits (use seo-crawler or semantic-seo-audit)
- For content analysis (use cora-seo-analysis)

## INPUT
- Schema JSON-LD files (directory path)
- Client name
- Wikidata Q-number
- GBP phone numbers (file or live pull)

## OUTPUT
- Pass/fail verification report
- List of issues found with severity (CRITICAL / WARNING / INFO)
- Consistency matrix across all pages

## THE #1 RULE

**NEVER build schema from memory or old data. ALWAYS crawl the live site first.**

Every URL, every phone number, every page path must come from what's actually live on the site — not from what you think the URL structure is, not from a previous crawl, not from a spreadsheet.

### What went wrong (March 13, 2026)
- Used `[REDACTED_NAME]company.com` instead of `www.[REDACTED_NAME]company.com` → 404s
- Used `/about/` instead of `/company/about-attic-projects/` → dead URL in schema
- Used `/services/` paths instead of `/locations/` → all wrong
- Phone numbers from old data instead of GBP → 3 mismatches
- LinkedIn URL from memory instead of checking → wrong slug

ALL of these would have been caught by crawling first.

## MANDATORY PROCESS

### Step 0: Crawl First (NON-NEGOTIABLE)
Before writing ANY schema:
1. Crawl the live site with `skills/seo-crawler/crawl.py`
2. Pull GBP phone numbers (Google search or Maps)
3. Verify the actual URL structure (www vs non-www, path patterns)
4. Use ONLY crawl data for URLs, page names, and structure

### Step 1: Generate Schema Files
Build from crawl data, not assumptions.

### Step 2: Run Automated Verification
```
python skills/schema-verification/verify.py \
  --dir clients/<name>/schema/ \
  --wikidata Q123456 \
  --phones clients/<name>/gmb-phones.json
```

This checks:
- **LIVE URL verification** — every URL in schema is hit with a real request. 404 = CRITICAL fail.
- Valid JSON-LD structure
- Schema.org type compliance
- Org name consistency across all files
- Phone format (+1XXXXXXXXXX) and GBP match
- Wikidata sameAs present on all org entities
- WebPage has name, Business has telephone
- No http:// links (must be https)
- Logo consistency
- Founder vs employee correctness
- Consistency matrix

### Step 3: Fix All CRITICAL Issues
No exceptions. No "it's probably fine."

### Step 4: Spawn GPT Sub-Agent for Semantic Review
After structural checks pass, spawn a GPT sub-agent with all schema files. It reviews:
- Entity relationship logic (parent/child orgs make sense)
- Description quality and uniqueness
- Cross-reference integrity
- Anything that looks wrong to a fresh pair of eyes

### Step 5: Gate Decision
- **0 CRITICAL** → PASS — safe to deploy
- **Any CRITICAL** → FAIL — fix and re-verify
- **WARNINGs only** → CONDITIONAL PASS — note issues, deploy, fix soon

### Step 6: Zip and Send
Only after PASS or CONDITIONAL PASS.

## LESSONS LEARNED (add to this list)
1. www vs non-www matters — always check with a live request
2. URL paths change — never assume /about/ is /about/
3. Phone numbers on website ≠ GBP numbers — always pull from GBP
4. LinkedIn slugs change — verify the actual profile URL
5. Wikipedia links can be http or https — always use https
6. Schema phone format must be +1XXXXXXXXXX everywhere
7. If the crawler can't reach a site, use curl_cffi (Chrome TLS fingerprint)
