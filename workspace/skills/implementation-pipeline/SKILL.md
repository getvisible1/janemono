# Implementation Pipeline — The Complete Framework

## Version
- **Current:** 1.2
- **Last Updated:** 2026-03-09
- **Status:** active

### Changelog
- 1.2 (Mar 09) — Fact-checking skill created + pipeline gate 1c + verified OC insulation data table
- 1.0 (Mar 05) — Initial build


**Purpose:** Take any client's pages from raw URLs to a finished implementation guide. One guide, one implementation pass, fix once.

**Cardinal Rule:** COMPLETE ALL ANALYSIS → DIAGNOSE → PRIORITIZE ALL TREATMENTS → ONE GUIDE. Never generate a guide with pending analyses. Everything goes in one guide, ordered by impact. Implementation is phased; the guide is complete.

---

## PHASE 1: Data Collection (Zero Tokens)

Run ALL of these. They're free. No exceptions, no shortcuts.

### Step 1.1: Full-Site Crawl
```bash
python skills/seo-crawler/crawl.py <domain> --max-pages 0 --output clients/<client>-crawl.json
```
- `--max-pages 0` = unlimited (NEVER cap for audits)
- `--googlebot` for hostile hosts
- SOAX proxy for 403-blocked sites
- **VERIFY:** Compare crawled count vs sitemap count. If ANY ranked page missing → re-crawl.

### Step 1.2: PageRank Analysis
```bash
python skills/pagerank-power-series/pagerank.py --crawl <crawl.json> --output <pagerank.json>
```
- Run on FULL crawl (not just target pages)
- **VERIFY:** All target pages appear. Check for zero-inlink pages (orphans).

### Step 1.3: AA Rankings Pull
```bash
python skills/aa-ranking-pull/pull_rankings.py --campaign <id>
```
- **VERIFY:** Count query matches AA dashboard. Data in rankings.db.

### Step 1.4: GSC Data Pull
```bash
python tools/gsc_smart_pull.py --client <name> --max-rows 500000
```
- **VERIFY:** Data in analytics.db with count query.

### Step 1.5: GA4 Data Pull
```bash
python tools/ga4_pull_to_db.py --client <name> --months 3
```
- **VERIFY:** Data in analytics.db.

### Step 1.6: Boilerplate Detection
```python
from collections import Counter
h_counts = Counter()
for page in crawl['pages']:
    for level in ['h1s', 'h2s', 'h3s', 'h4s']:
        for h in page.get(level, []):
            h_counts[h.strip()] += 1
threshold = len(crawl['pages']) * 0.5
boilerplate = {h for h, c in h_counts.items() if c >= threshold}
```
- Save to `clients/<name>-boilerplate.json`
- Also flag: empty headings, ALL CAPS nav (≤3 words), CTA widgets, H4s used as styled list items

### Step 1.7: Template Zone Detection
**NEVER place recommendations in non-editable template sections.**

Template zones are CMS-injected content that appears on many pages and CANNOT be edited per-page:
- Content under boilerplate H2s (testimonials, forms, location selectors, warranty, CTAs)
- Paragraphs that appear on 10%+ of pages (testimonials, form text, service area text)
- Footer/nav sections, sidebar widgets

**Detection method:**
1. Count heading frequency across all pages — any heading on 10%+ of pages = boilerplate
2. Count paragraph frequency — any paragraph prefix on 10%+ of pages = boilerplate
3. Map every page into sections by H2 — all content under a boilerplate H2 = template zone
4. When placing internal links, ONLY use paragraphs in content sections (non-boilerplate H2s)
5. When suggesting heading rewrites, SKIP boilerplate headings entirely

**The generator (`tools/generate_implementation_guide.py`) has this rule built in.**
Save the boilerplate list to `clients/<name>-boilerplate.json` for reuse.

### Step 1.8: GEO Audit (Generative Engine Optimization)
**Every audit must assess how well pages perform in AI/generative search results.**

AI engines (Google AI Overviews, ChatGPT, Perplexity, Gemini) pull from pages differently than traditional search. Check each target page for:

1. **Structured Data Completeness** — FAQ, HowTo, LocalBusiness, Service schemas that AI engines extract. Missing schema = invisible to AI answers.
2. **Direct Answer Format** — Does the page answer the target query in the first 1-2 sentences? AI engines favor concise, authoritative answers they can cite.
3. **Entity Clarity** — Is it immediately clear WHO does WHAT and WHERE? Semantic triples must be explicit, not implied. AI engines parse entities, not vibes.
4. **E-E-A-T Signals** — Author info, credentials, citations, expertise markers. AI engines weight trustworthiness when selecting sources.
5. **Conversational Keyword Coverage** — How people ask AI ("what's the best attic cleaning company in Orange County") vs how they type in Google ("attic cleaning orange county"). Map question-format queries from GSC + People Also Ask.
6. **Citation-Worthiness** — Would an AI engine cite this page? Pages need unique data, specific claims, authoritative positioning. Generic content gets skipped.
7. **Content Structure for Extraction** — Clear H2/H3 hierarchy, bullet lists, definition patterns. AI engines extract structured content more reliably than prose walls.

**Output:** GEO score per page (0-100) + specific recommendations. Save to `clients/<name>-geo-audit.json`.

**Integration with other phases:** GEO findings feed into:
- Content rewrites (add direct answers, question-format headers)
- Schema recommendations (add FAQ, HowTo where applicable)
- New section recs (add "Frequently Asked Questions" sections with real PAA data)

### Phase 1 Gate
Before proceeding, verify ALL data is collected AND in the database:
```
[ ] Crawl complete (page count matches sitemap)
[ ] PageRank complete (all target pages present)
[ ] AA rankings in DB (count verified)
[ ] GSC data in DB (count verified)
[ ] GA4 data in DB (count verified)
[ ] Boilerplate list saved
[ ] GEO audit complete (scores + recs saved)
```

---

## PHASE 2: Analysis (Opus Tokens)

### MANDATORY analyses (run for EVERY client):

#### 2.1: Keyword-to-Page Mapping (RUN FIRST — everything depends on this)
```bash
python skills/keyword-page-mapper/map_keywords.py --campaign <id> --crawl <crawl.json> --output <mapping.json>
```
**This tells you:**
- Which keywords map to which pages (MATCH)
- Which pages Google ranks instead of the intended page (MISMATCH = cannibalization)
- Which keywords have no target page (UNMAPPED = content gap)
- Which keywords aren't ranking at all (NOT_RANKING)

**If >50% are MISMATCH → architecture/cannibalization is the primary problem, not content.**
**Run this BEFORE any content recommendations. Period.**

#### 2.2: Content Uniqueness / Location Page Duplicate Detection (RUN SECOND)
**CRITICAL: Many local SEO clients have location pages that are copy-pasted from a template. Google suppresses these.**

**When to run:** ANY client with multiple location pages OR service pages targeting different geos.

**How:**
1. Group pages by type (e.g., all `/services/*-orange-county/` vs `/services/*-seattle/` vs generic `/services/*`)
2. Strip location names from text (city, county, state references)
3. Run `SequenceMatcher` on location-stripped text (first 5000 chars)
4. Flag pages with >75% similarity as NEAR-DUPLICATE

**Scoring:**
- >90% similarity = DUPLICATE (red flag — content rewrite is #1 priority, above everything else)
- 75-90% = NEAR-DUPLICATE (yellow — needs significant differentiation)
- 50-75% = SIMILAR (minor — may be OK with unique H2s, local examples, different structure)
- <50% = UNIQUE (green)

**What to check:**
- Body text similarity (location-stripped)
- H2 structure similarity (same headings = same template)
- Title tag similarity
- Opening paragraph similarity

**If duplicates found:**
- This OVERRIDES all other priorities. No amount of internal linking, meta optimization, or schema will fix rankings if Google is suppressing duplicate content.
- Present to [REDACTED_NAME] BEFORE generating other recommendations — it may change the entire audit scope.

**MANDATORY: Write the actual replacement content (not just "rewrite needed").**
The implementation guide MUST include paste-ready content for every duplicate page:

1. **Full replacement opening paragraph** — unique to the location, not a template. Include brand + service + location + CTA. Lead with a location-specific homeowner problem (climate, local pest species, building codes, regional weather patterns, neighborhoods).

2. **Rewritten H2s** — don't just append the location name. Create unique angles specific to the area. Example: instead of "Signs You Need Insulation in [City]" → "How [City]'s Coastal Humidity Affects Your Insulation Performance"

3. **2-3 unique location-specific content sections** — paragraphs with NO equivalent in the generic page. Topics by market: local building codes/regulations, regional pest species, climate effects on attic/crawl space, neighborhoods/areas served, local statistics or case references.

4. **Internal links embedded in the new content** — cross-link tasks should be woven into the new paragraphs, not added as separate "Learn more" sentences.

5. **Apply SEO content standards:**
   - Primary keyword in first sentence of opening paragraph
   - 2-5% keyword density (no stuffing)
   - Use synonyms and long-tail variations naturally
   - Location name 3-5x total per page (NOT in every sentence)
   - Run `skills/seo-crawler/keyword_scan.py` on the new content before finalizing
   - Each page must be 60%+ unique vs the generic version

**This is NOT optional.** If we tell the team "rewrite this page" without giving them the content, it's the same as telling them "add a link" without the replacement text. The implementation guide must be paste-ready.

**Lesson (March 6, 2026):** [REDACTED_NAME] OC audit — all 11 OC service pages were 100% identical to their generic counterparts. We spent weeks on internal linking, H2 rewrites, and meta fixes that couldn't move rankings because the core content was copy-pasted. Duplicate content was the actual #1 problem.

#### 2.3: Semantic Triple Scoring
```bash
python skills/semantic-seo-audit/scripts/semantic_score.py <crawl.json> "<Brand>" "<Location>"
```
- Scores: H1 triple (15), H2 triples (20), body triples (25), entity assoc (20), answer-first (10), positioning (10)
- **If avg < 25 (F grade) → semantic fixes are Phase 1 priority**
- **If avg 25-55 → semantic fixes are Treatment 2 after architecture**
- Run on ALL target pages, not just a sample

#### 2.3: Technical SEO Check
From crawl JSON, check every target page for:
- Missing meta descriptions (length, keywords, entities)
- Missing/bad meta titles (length, keywords)
- Missing schema (compare page vs site average)
- Empty headings, H-level skips
- Missing alt text
- Canonical issues, redirect chains

#### 2.4: Internal Link Analysis
From PageRank + crawl data:
- Inlink count per target page (anything <5 = starved)
- Cross-links between target pages (do they link to each other?)
- Blog→service links (do blogs link to service pages?)
- Hub→spoke links (does the hub page link to all service pages?)
- Anchor text quality (empty anchor = wasted link)

### SITUATIONAL analyses (run when applicable — skip what doesn't matter):
**Don't waste time on analyses that aren't relevant.** No blog = skip Discover. No Bing data = skip Bing CTR. No CORA file = skip CORA. Use judgment.

#### 2.5: CORA Analysis (when CORA report available)
**Follow `skills/cora-seo-analysis/SKILL.md` tab-by-tab. No shortcuts.**
1. Parse XLSX: `python skills/cora-seo-analysis/scripts/parse_cora.py <file> -o <output.json>`
2. Strategic Overview → density metrics, word count vs P1 avg, factor usage
3. Structure → per heading-level entity/variation/LSI gaps
4. Entities → which entities to add and WHERE
5. LSI Keywords → which LSI terms competitors use
6. Variations → keyword variation usage
7. Top Factors → statistical validation of what correlates
8. **DENSITY IMPACT MODELING (MANDATORY):**
   - Record current: word count, entity density, LSI density, variation density
   - For EACH proposed change, calculate: new word count → new densities → closer or further from P1 avg?
   - Present before/after density table
   - If any change moves density FURTHER from P1 avg → flag it

#### 2.6: Page Consolidation (when similar/duplicate pages exist)
- Use `skills/page-consolidation-analyzer/` with Gemini embeddings + cosine similarity
- Threshold: 0.85+ = recommend merge/redirect
- Cross-reference AA rankings: same keywords = cannibalization, different keywords = keep separate
- **Never optimize a page that will be redirected**

#### 2.7: Content/QRG Audit (when [REDACTED_NAME] approves)
- Follow `skills/content-auditing-qrg/SKILL.md`
- E-E-A-T scoring per page
- YMYL identification
- Only run when [REDACTED_NAME] explicitly requests

#### 2.8: EMD Clustering Analysis (when competitors are EMDs)
- Follow `skills/emd-clustering/SKILL.md`
- Analyze EMD competitors' page structure
- Apply clustering insights to client pages

#### 2.9: SERP Competitor Analysis
- Search top 5-10 target keywords
- Note who ranks #1-3 and their page structure
- Compare content depth, schema, backlinks

#### 2.10: Discover Audit (when blog-heavy)
- Follow `skills/google-discover-audit/SKILL.md`
- Image readiness, content freshness, Discover scoring

#### 2.11: Bing CTR Analysis (when Bing data available)
- Follow `skills/bing-ctr-analysis/SKILL.md`

### Phase 2 Gate — THE CHECKPOINT
**Present this to [REDACTED_NAME] before generating ANY guide:**

```
ANALYSIS COMPLETE — [Client] [Location] Audit

Data Collection:
[x] Full-site crawl: X pages (matches sitemap Y)
[x] PageRank: X pages, X orphans found
[x] AA rankings: X keywords in DB
[x] GSC: X rows in DB
[x] GA4: X rows in DB
[x] Boilerplate: X headings identified

Mandatory Analyses:
[x] Keyword-page mapping: X match / X mismatch / X not ranking / X unmapped
[x] Content uniqueness check: X duplicate / X near-duplicate / X unique (CRITICAL if any >90%)
[x] Semantic triple scoring: avg X/100, X A-grade, X F-grade
[x] Technical SEO: X issues across X pages
[x] Internal link analysis: X starved pages, X missing cross-links

Situational Analyses:
[x/na] CORA: [done/not applicable/pending]
[x/na] Page consolidation: [done/not applicable]
[x/na] Content/QRG audit: [done/not requested]
[x/na] EMD clustering: [done/not applicable]
[x/na] SERP competitors: [done/not applicable]
[x/na] Discover audit: [done/not applicable]
[x/na] Bing CTR: [done/not applicable]

DIAGNOSIS: [one-sentence primary problem]
PRESCRIBED TREATMENT: [one treatment focus]

Ready to generate guide? [waiting for [REDACTED_NAME]'s approval]
```

**DO NOT proceed without [REDACTED_NAME]'s explicit approval on the diagnosis and treatment.**

---

## PHASE 3: Diagnosis (The Doctor's Approach)

Use keyword mapping + PageRank + semantic scores to diagnose the PRIMARY problem:

| Signal | Diagnosis | Treatment |
|---|---|---|
| >50% keyword mismatches + low inlinks | **Architecture/Link Equity** | Internal linking restructure |
| High inlinks but low semantic scores (<40 avg) | **Semantic Weakness** | Triple alignment, entity work |
| Good architecture + good semantic but stuck #5-15 | **CORA Case** | Request CORA, implement entity gaps |
| Pages solid but competitors deeper | **Content Gap** | Content expansion + new supporting pages |
| Many similar pages competing | **Cannibalization** | Consolidate/redirect + differentiate |
| Technical issues blocking crawl/index | **Technical Foundation** | Fix basics first |
| Good everything but 0 backlinks vs competitors | **Authority Deficit** | Link building (off-page) |

**Decision priority:**
1. Technical → 2. Architecture/Links → 3. Semantic/Content → 4. CORA entities → 5. Off-page

**PRIORITIZE treatments by impact. Put them ALL in one guide, ordered by priority.**
**Implementation team works top-down. Measure after each phase is done (2-4 weeks).**
**The guide has everything. The implementation is phased by priority.**

Priority order for the guide:
1. 301 redirects / page consolidation (stop the bleeding)
2. Architecture / internal linking (fix the foundation)
3. Technical basics (schema, meta, canonicals)
4. Semantic triples / content rewrites (improve the content)
5. CORA entity work (fine-tuning)
6. Off-page / backlinks (authority building)

---

## PHASE 4: Generate Recommendations (Opus Tokens)

Generate recs for ALL treatments, prioritized by impact. One guide covers everything — implementation team works top-down.

### Pre-Rec Quality Gate
**Every single rec must pass `skills/audit-framework/pre-rec-quality-gate.md` before entering DB:**
- Gate 1: Data verification (full crawl, live page, redirect check)
- Gate 1b: **Widget detection** — scan target section HTML for accordion/toggle/tab/iconbox patterns. If found, split into per-block recs (see `skills/widget-content-detection/SKILL.md`). NEVER write a single section_rewrite for a widget section.
- Gate 1c: **Fact-check all data claims** — costs, percentages, timelines, ROI, code references, product capabilities. See `skills/fact-checking/SKILL.md`. Every claim needs verification before it enters the DB.
- Gate 2: Category-specific checks (H1 rules, competitive SERP, voice match, keyword scan)
- Gate 3: Writing quality (no em dashes, no AI clichés, read aloud test)
- Gate 4: Cross-reference (conflicts with other recs, superseding, DB IDs)
- Gate 5: Sanity check (confidence level, simplicity)

### Store in DB
Every rec goes into `data/rankings.db` with:
- `audit_id`, `campaign_id`, `page_url`, `category`, `priority`
- `find_text` (EXACT from crawl), `replace_text` (actual rewrite, NOT placeholder)
- `heading_level`, `target_url`, `skills_used`, `model_used`
- `original_content`, `expected_content`, `verification_method`

### Skills Attribution
Every rec records which skill produced it. Implementation doc footer lists all skills used.

---

## PHASE 5: Generate & Deliver (Zero Tokens)

### 5.1: Quality Check (MANDATORY before presenting)
```python
# 1. Zero placeholders
assert not re.findall(r'\[(?:Rewrite|LLM|Full|Needs|TODO).*?\]', content)
# 2. Zero awkward punct+location
assert not re.findall(r'[?!:]\s*in [A-Z]', content)
# 3. Task count matches DB
# 4. No boilerplate headings in rewrite tasks
# 5. Unicode consistency (smart quotes, zero-width spaces)
# 6. Meta desc 130-155 chars, titles under 60
# 7. No duplicate tasks per page
```

### 5.2: Present Summary to [REDACTED_NAME]
Show: page count, task count, category breakdown, estimated time, treatment focus.

### 5.3: Generate Guide
```bash
python tools/generate_implementation_guide.py --audit-id <N> --crawl <crawl.json> --pagerank <pagerank.json> --output <guide.md>
```

### 5.4: Upload After Approval
Convert to DOCX → Google Docs in client folder → update DB → create ClickUp task if needed.

---

## POST-IMPLEMENTATION

1. Request indexing via GSC ([REDACTED_NAME] does manually)
2. Pull AA rankings as baseline
3. Set follow-up for 2-4 weeks
4. Re-pull rankings, compare
5. If improved → diagnose next treatment
6. If no change → reassess diagnosis
7. Track everything in `skills/audit-implementation-tracker/`

---

## ADDITIVE RULE (NEVER DROP EXISTING WORK)

**When adding a new analysis, finding, or skill to an audit — it is ADDITIVE, not a replacement.**

New findings get ADDED to the existing guide. They do NOT replace existing meta descriptions, H2 rewrites, internal links, schema, blog links, or any other recommendations that are still valid.

Example: If content uniqueness reveals 100% duplicates, the content rewrite tasks get added as #1 priority. But the meta descriptions, schema, internal links, and blog links are STILL in the guide — they just move to a lower priority tier.

**Why this rule exists:** Pattern observed March 6, 2026. When adding content uniqueness to V7, the initial rebuild only included the new content stuff and dropped all the meta/schema/link tasks from V6. [REDACTED_NAME] caught it: "when we add a new skill you forget the other stuff." This is a structural failure, not a one-time mistake.

**Implementation for version upgrades (VN → VN+1):**
1. Start from the previous version (read the full VN doc)
2. Remove DONE tasks (move to "Completed" section)
3. FIX format issues in remaining tasks (the reason for the upgrade)
4. ADD new findings/tasks
5. VERIFY the new doc has >= the pending task count of the old doc (minus done items)
6. If task count drops significantly — something got dropped. Check before delivering.

---

## SELF-TEST CHECKLIST

Before starting any new audit, answer these questions:
1. Do I have ALL data collected? (Phase 1 gate)
2. Did I run keyword-page mapping FIRST? (Phase 2.1)
3. Did I run content uniqueness check? (Phase 2.2) — CRITICAL for multi-location clients
4. Did I run ALL mandatory analyses? (Phase 2 gate)
5. Did I present the checkpoint to [REDACTED_NAME]? (Phase 2 gate)
6. Did I diagnose ONE primary problem? (Phase 3)
7. Did I get [REDACTED_NAME]'s approval on diagnosis + treatment? (Phase 3)
8. Does my guide cover ALL treatments, prioritized by impact? (Phase 4)
9. If duplicates found: does the guide include ACTUAL replacement content? (NOT "rewrite needed")
10. Are ALL internal links paste-ready HTML `<a href>` tags in natural sentences? (NOT instructions)
11. Did every rec pass the quality gate? (Phase 4)
12. Did I run the quality check on the guide? (Phase 5)
13. Did I get approval before uploading? (Phase 5)

If ANY answer is NO → STOP and fix it before proceeding.
