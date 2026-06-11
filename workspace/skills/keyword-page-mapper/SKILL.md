# Keyword-to-Page Mapper — Audit Stage 1 Tool

## Version
- **Current:** 1.3
- **Last Updated:** 2026-03-17
- **Status:** active

### Changelog
- 1.3 (Mar 17) — Added keyword inference for untracked pages (H1→title→URL→content). All inferred keywords are PENDING until [REDACTED_NAME] approves.
- 1.2 (Mar 10) — Category expansion: require full crawl (min 100 pages), prevent false positives from scoped crawls
- 1.0 (Mar 03) — Initial build


_Maps every tracked keyword to its intended target page, compares against actual ranking URL, and flags mismatches._

## When to Use
- **MANDATORY** in Layer 1 of every audit, after AA keyword pull and full crawl
- Before ANY content or H1 recommendations
- Before keyword scan or semantic analysis

## Inputs Required
1. **AA keyword rankings** (from `skills/aa-ranking-pull/`) — keywords + currently ranking URLs
2. **Full site crawl** (from `skills/seo-crawler/`) — all pages with titles, H1s, content
3. **GSC data** (if available) — impressions/clicks per page per keyword

## How It Works

### Step 1: Auto-Map Keywords to Intended Pages
For each tracked keyword, determine which page SHOULD rank using these signals (in priority order):
1. **Exact keyword in H1** — strongest signal
2. **Exact keyword in title tag** — second strongest
3. **Keyword in URL slug** — e.g., `/debt-collection-attorney-los-angeles/` matches "debt collection attorney los angeles"
4. **Keyword density in page content** — which page mentions the keyword most naturally
5. **Page type match** — service keywords → service pages, location keywords → location pages, info keywords → blog posts

### Step 2: Compare Intended vs Actual
For each keyword:
- **MATCH** ✅ — intended page = ranking page (good)
- **MISMATCH** ⚠️ — different page ranking than intended (cannibalization risk)
- **UNMAPPED** ❓ — no clear target page exists (content gap)
- **NOT RANKING** 🔴 — has a target page but not in Google top 100

### Step 3: Generate Report
Output a structured mapping with:
```
KEYWORD | VOLUME | INTENDED PAGE | RANKING PAGE | RANK | STATUS
```

Group by status: mismatches first (actionable), then not ranking, then unmapped, then matches.

### Step 4: Store in DB
Save to `keyword_page_map` table in rankings.db:
- keyword, campaign_id, intended_url, ranking_url, google_rank, status, confidence, mapped_at

## Output Format

### Summary Stats
- Total keywords mapped
- Matches: X (Y%)
- Mismatches: X (Y%) — THESE ARE YOUR CANNIBALIZATION PROBLEMS
- Unmapped: X (Y%) — THESE ARE YOUR CONTENT GAPS
- Not ranking: X (Y%) — THESE NEED INVESTIGATION

### Mismatch Detail (sorted by volume)
For each mismatch:
- Keyword + volume
- Intended page (and why — H1 match, URL match, etc.)
- Actually ranking page
- Recommendation: fix H1? add content? redirect? consolidate?

### Content Gap Detail
For each unmapped keyword:
- Keyword + volume
- Closest existing page (and similarity score)
- Recommendation: create new page? add to existing page?

## Rules
- **NEVER recommend an H1 or content change without checking this mapping first**
- If a keyword maps to Page A but Page B is ranking, the fix might be on Page B (not Page A)
- High-volume mismatches are ALWAYS critical priority
- Run BEFORE cannibalization check — this catches keyword-level cannibalization, embeddings catch content-level

## Script Location
- `skills/keyword-page-mapper/map_keywords.py` — keyword-to-page mapper
- `skills/keyword-page-mapper/category_expansion.py` — category expansion engine

## Category Expansion Engine

Extends the keyword mapper by clustering unmapped/gap keywords, comparing against competitor site structure, and generating new page recommendations.

### When to Use
- After keyword-page-mapper identifies UNMAPPED keywords (content gaps)
- When client has untapped keyword demand with no pages targeting it
- When competitors rank for categories/topics the client doesn't cover
- As part of growth planning after initial audit is complete

### FULL CRAWL REQUIRED (HARD RULE)
**Category expansion REQUIRES a full site crawl (min 100 pages).** A partial or scoped crawl will produce false positives — pages that exist on the site but weren't crawled will be flagged as content gaps. The tool will refuse to run on small crawls unless `--force` is used (NOT recommended).

**Lesson (March 10, 2026):** Ran on [REDACTED_NAME] Seattle with a 50-page scoped crawl. Flagged mold remediation (330K vol) as a content gap — but `/services/mold-remediation/` and `/services/seattle-mold-remediation/` both existed. The crawl just didn't include them. Always use `--max-pages 0` (unlimited) crawl.

### Usage
```bash
# Basic — from existing keyword mapping
python category_expansion.py --campaign 855934 --crawl clients/crawl.json

# With competitor analysis (need to crawl competitors first)
python category_expansion.py --campaign 855934 --crawl clients/crawl.json \
  --competitors "competitor1.com,competitor2.com" \
  --competitor-crawls "clients/comp1-crawl.json,clients/comp2-crawl.json"

# With GSC gap discovery (high impressions, low CTR = demand without good pages)
python category_expansion.py --campaign 855934 --crawl clients/crawl.json \
  --gsc-client clientname

# From existing mapping JSON
python category_expansion.py --campaign 855934 --crawl clients/crawl.json \
  --mapping clients/855934-keyword-mapping.json
```

### What It Does
1. **Gathers gap keywords** — UNMAPPED + NOT_RANKING from keyword mapper, optionally GSC high-impression/low-CTR keywords
2. **Clusters by topic** — Jaccard similarity on word overlap, seeds clusters with highest-volume keywords
3. **Classifies intent** — commercial, informational, comparison, local_commercial
4. **Scrapes competitor structure** — extracts category/service page hierarchy from competitor crawls, diffs against ours
5. **Generates new page recommendations** — URL, H1 (keyword-first), target keywords, word count, parent hub, sibling pages
6. **Priority scores** — volume × cluster size × intent weight
7. **Stores in DB** — `category_expansion_recs` table in rankings.db

### Output
- JSON file with all recommendations + clusters
- DB table: `category_expansion_recs`
- Feeds into: `generate_implementation_guide` for work orders

### Pipeline
```
AA Rankings + Crawl → keyword-page-mapper → category_expansion → implementation guide
                                              ↑
                              Competitor crawls + GSC data (optional)
```

## Step 5: Keyword Inference for Untracked Pages (NEW v1.3)

When a crawled page has NO matching keyword in AA or the database, infer the target keyword automatically.

### Inference Priority (use first match):
1. **H1** — Strip brand name, that's the keyword. Highest confidence.
2. **Title tag** — Strip brand/separator suffix (e.g., "– [REDACTED_NAME] Law"), use remaining text.
3. **URL slug** — Convert slug to phrase: `/violent-crimes/` → "violent crimes"
4. **Content analysis** — Most repeated meaningful phrase in first 500 words.

### Rules
- **ALL inferred keywords get status = `PENDING_REVIEW`** — they are NOT approved until [REDACTED_NAME] reviews them.
- Never use an inferred keyword in recommendations, H1 suggestions, or implementation guides until status = `APPROVED`.
- Store in DB with `source='inferred'` and `confidence` score (h1_match=0.9, title_match=0.8, url_match=0.7, content_match=0.5).
- Present inferred keywords to [REDACTED_NAME] as a separate table: "These pages had no tracked keyword — here's what I think they're targeting."
- [REDACTED_NAME] can: APPROVE (moves to active mapping), REJECT (marks as ignored), or EDIT (corrects the keyword).

### DB Schema Addition
```sql
-- Add to keyword_page_map table:
source TEXT DEFAULT 'aa'        -- 'aa', 'gsc', 'inferred'
confidence REAL DEFAULT 1.0     -- 0.0-1.0
review_status TEXT DEFAULT 'approved'  -- 'approved', 'pending_review', 'rejected'
reviewed_at DATETIME
```

### Output Format for Review
```
PAGES WITH INFERRED KEYWORDS (Pending [REDACTED_NAME]'s Review)
──────────────────────────────────────────────────────────
URL                                    Inferred Keyword              Source    Conf
/practice-areas/violent-crimes/        violent crime lawyer los angeles  H1     0.9
/practice-areas/drug-possession/       drug possession lawyer los angeles H1   0.9
/blog/what-is-assault/                 what is assault                title   0.8
──────────────────────────────────────────────────────────
Action: APPROVE / REJECT / EDIT for each
```

### Workflow
1. Run mapper normally (AA keywords first)
2. For pages with no match → run inference
3. Store inferred keywords as PENDING_REVIEW in DB
4. Present to [REDACTED_NAME] for review
5. **WAIT for approval before using in any recommendations**
6. After approval, inferred keywords are treated same as AA keywords

### HARD RULE
**NEVER auto-approve inferred keywords.** They are suggestions only. [REDACTED_NAME] decides.

## Integration
- Feeds into: cannibalization check, keyword scan, content recs, H1 recs, **category expansion**
- Depends on: AA ranking pull, full crawl
- DB tables: keyword_page_map, category_expansion_recs
