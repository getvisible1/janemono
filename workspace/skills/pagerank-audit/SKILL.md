# PageRank Internal Linking Audit

## Version
- **Current:** 1.0
- **Last Updated:** 2026-02-20
- **Status:** active

### Changelog
- 1.0 (Feb 20) — Initial build


**Purpose:** Analyze internal link equity distribution, identify orphan/starved pages, generate exact implementation recommendations, simulate improvements, and deliver via Google Docs + implementation tracker.

**When to use:** Any client where internal linking needs analysis — standalone OR as Step 5+12 of the full audit pipeline.

**Input required:** Crawl JSON from `skills/seo-crawler/crawl.py`

---

## Process (10 Steps)

### Phase 1: Data Preparation

**Step 1: Filter Crawl Data**
- Load crawl JSON
- EXCLUDE: tag pages (`/tag/`), category pages (`/category/`), redirects, noindex, nofollow, robots-blocked, non-200, utility pages (cart, checkout, my-account, tickets)
- KEEP: 200 OK + indexable content pages (service pages, blog posts, about, contact, team)
- Present filtered page list with counts to [REDACTED_NAME] for approval BEFORE continuing
- Script: `pagerank_audit.py --step filter`

**Step 2: Build Link Graph**
- From filtered pages only, extract every internal link (source → destination + anchor text)
- Only count links where BOTH source and destination are in the filtered set
- Build adjacency matrix
- Output: total nodes, total edges, orphan pages (0 inlinks), dead-end pages (0 outlinks)
- Script: `pagerank_audit.py --step graph`

### Phase 2: Analysis

**Step 3: Run PageRank**
- NetworkX PageRank (damping=0.85, max_iter=100)
- Per page output: PageRank score, inlink count, outlink count, top 5 linking pages
- Rank all pages by PageRank descending
- Identify: equity-rich pages (top 10%) vs equity-starved pages (bottom 25%)
- Script: `pagerank_audit.py --step pagerank`

**Step 4: Identify Problems**
- Orphan pages (0 inlinks)
- Equity imbalance ratio (avg service page PR vs avg blog post PR)
- Missing cross-links between related service pages
- Pages with high outlinks but low inlinks (equity donors)
- Cannibalization candidates (multiple pages on same topic splitting equity)
- Script: `pagerank_audit.py --step problems`

### Phase 3: Recommendations

**Step 5: Generate Link Recommendations**
- For each equity-starved service page: find 3-5 best source pages (highest PageRank + topically relevant)
- For each recommendation: exact source URL, exact target URL, exact anchor text
- Anchor text rules: natural language, varied (not same phrase every time), contextually relevant
- Priority order: service/money pages first, then high-value content
- Output: table — Source URL | Target URL | Anchor Text | Source PageRank | Priority
- Script: `pagerank_audit.py --step recommend`

**Step 6: Simulate New PageRank**
- Add all recommended links to graph
- Rerun PageRank
- Before/after comparison per page
- Show predicted improvement: "Page X: rank #47 → #12, PR +340%"
- Script: `pagerank_audit.py --step simulate`

### Phase 4: Deliverable

**Step 7: Build Google Doc**
- Executive summary (problems found, fix count, expected impact)
- Current state: PageRank distribution, orphan list, equity imbalance stats
- Recommendation table (every link)
- Before/after PageRank comparison
- Implementation priority order
- Upload to client's Google Drive folder

**Step 8: Build Implementation Guide**
- For EVERY recommendation, generate:
  - `FIND THIS TEXT`: exact current text from crawl where link goes
  - `REPLACE WITH`: same text with link woven in naturally
  - `PAGE URL`: full https:// URL being edited
  - `PRIORITY`: emergency / critical / high / medium / low
  - `CATEGORY`: internal_link
- Group by page (implementer works page-by-page)
- Checklist format for team

### Phase 5: Tracking

**Step 9: Store in Database**
- `create_audit()` in rankings.db
- `add_recommendation()` for every item (find_text, replace_text, page_url, priority, category)
- `upsert_keyword_map()` if keyword mapping changes
- All recs timestamped for version comparison

**Step 10: Post-Implementation Verification**
- After team implements: recrawl affected pages (`--urls` flag)
- Confirm links are live on page
- Rerun PageRank on full graph
- Compare actual vs predicted improvement
- Update recs: `done` → `verified` in DB
- Report: "X/Y links implemented, PageRank improved Z% on service pages"

---

## Hard Rules
- NEVER guess page content — verify against crawl JSON
- NEVER deliver without [REDACTED_NAME]'s approval
- NEVER trust sub-agent output without verification
- ALWAYS filter out tag/category/noindex/robots-blocked before analysis
- ALWAYS use natural anchor text (no keyword stuffing)
- ALWAYS show before/after simulation
- ALWAYS store recs in DB for tracking
- ALWAYS use full URLs (https://...) in deliverables — never truncated paths
- ALWAYS normalize www/non-www to the canonical version (auto-detected from redirects)

## Filtering Rules (built into pagerank_audit.py)

### Pages excluded from analysis entirely (Step 1 filter)
- Tag/category/taxonomy pages (`/tag/`, `/category/`, `/topic/`, `/archive/`)
- Ecommerce pages (`/cart`, `/checkout`, `/shop`, `/wishlist`, `/order`, `/collections`)
- CMS internals (`/wp-admin/`, `/wp-json/`, `/feed/`, `/xmlrpc`, `/amp/`)
- Non-200 status codes, noindex, nofollow, robots-blocked
- www/non-www duplicates (merged automatically using canonical detection)

### Pages kept in graph but excluded from recommendations
- **Pagination pages** (`/author/`, `/page/`) — they pass equity to blog posts via link graph but are never used as recommendation targets or sources
- **Utility pages** (`/about`, `/contact`, `/team`, `/privacy`, `/terms`, `/sitemap`, `/legal`, `/disclaimer`, `/cookie`, `/gdpr`, `/accessibility`, `/careers`, `/faq`, `/testimonials`) — participate in graph for equity flow, excluded from targets and sources
- **Homepage** — participates in graph, excluded from being a recommendation target

### Pages never used as link SOURCES
All of the above plus: ecommerce, pagination, homepage. These pages either have no real content to embed links in, or nobody reads them (privacy policy, terms of service).

### Pages never used as link TARGETS
Ecommerce, utility, pagination, homepage. Only service pages and blog posts should receive recommended links.

## Lessons Learned
1. **www/non-www normalization is mandatory** — without it, the non-www homepage shows as an orphan with 0 inlinks (Rain Making bug, Feb 20 2026)
2. **Pagination pages must stay in the graph** — removing them causes blog posts to appear orphaned when they're actually linked from `/page/2`, `/page/3` etc.
3. **Sitemap pages inflate PageRank rankings** — they link to everything, so they rank #1 by PR. Filter them from the "Top Pages" display in deliverables.
4. **Full URLs in deliverables are non-negotiable** — truncated paths can't be clicked and waste the implementer's time.
5. **Vary anchor text per link** — same phrase 5x to one target looks spammy. Generate 5 variations automatically.
6. **Never recommend links FROM boilerplate pages** — privacy policy, terms of service, sitemap pages pass no real contextual equity.

## Integration with Full Audit
This skill is Step 5 (PageRank) + Step 12 (Internal Linking Recommendations) of the standard audit framework. It accepts crawl JSON from Step 1 and outputs structured data that feeds into the deliverable builder (Step 14).
