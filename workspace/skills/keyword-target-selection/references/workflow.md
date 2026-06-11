# Keyword Target Selection Workflow

## Goal
Pick what each page should rank for before any downstream rewrite tool generates H1s, titles, metas, or semantic actions.

## Why this exists
Pages can have acceptable but weak phrasing based on the slug or current H1, while GSC and Agency Analytics already show a stronger target family.

This workflow makes the system decide the target family first, then write toward that target.

## Source-of-truth order
1. **Agency Analytics rankings and page mappings**
2. **GSC query data for the exact URL**
3. **Actual page content**: title, H1, headings, intro/body copy, and service/procedure/entity focus
4. **GA4 page value/context**
5. **Google Ads API** only when GSC + AA are missing, thin, or need tie-breaking

Permanent rule: do not start with raw GSC impressions or Google Ads. Start with AA ranking URL evidence, validate with exact-URL GSC, validate against the actual page copy, use GA4 for page value, and use Google Ads only as fallback or enrichment.

## Run sequence
### Step 1. Gather candidates for the page
Pull candidate phrases from:
- GSC queries for the page URL
- Agency Analytics ranking keywords and page maps
- current page slug/title/H1/headings/body copy as page-fit signals

### Step 2. Cluster close variants into families
Example:
- teacher credential defense
- teacher license defense lawyer
- teacher license defense attorneys
- teaching license defense attorney

Do not let one exact slug phrase force the result if the family is clearly stronger.

### Step 3. Score the families
Score each family on:
- demand
- traction
- commercial intent
- page fit from URL/title/H1/meta and actual body content
- cannibalization risk

### Step 4. Use Google Ads API only when needed
Use Google Ads only when:
- the page has too little GSC data
- AA data is missing or weak
- two or more families are plausible and need search-volume tie-breaking

Pull:
- avg monthly searches
- monthly volume trend
- competition
- competition index
- low/high top-of-page bid

### Step 5. Save the output
Per page, produce:
- `primary_keyword_target`
- `secondary_keyword_targets`
- `source_signals_used`
- `preferred_h1_phrase`
- `preferred_title_phrase`
- `selection_reason`

### Step 6. Feed downstream tools
Use selected targets before:
- rewrite generation
- semantic planning
- implementation-action materialization

## Required behavior
- Prefer the strongest page-fit keyword family, not the prettiest slug phrase
- Preserve commercial modifiers when they matter
- Downweight phrases already better claimed by another page
- Call out when Google Ads influenced the final choice

## Success test
This workflow is working when titles and H1s stop drifting toward weak literal slug phrasing and instead match the strongest real keyword family shown by live data.
