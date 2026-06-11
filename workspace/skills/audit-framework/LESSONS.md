# Audit Framework Lessons Learned

## 2026-02-25 â€” Placement-note mismatch bug ([REDACTED_NAME])

### What went wrong
Some implementation lines said "First paragraph under H1/hero" while the actual target sentence lived in a later paragraph block.

### Why it matters
- Causes implementer confusion
- Risks editing the wrong section
- Creates false pending/false mismatch verification outcomes

### New rule
For copy replacements, **find-text location is source of truth**, not placement note text.

### Required process
1. Fetch live page.
2. Locate exact/near-exact before-text in DOM.
3. Record actual block index/selector (or state "not found").
4. Generate replacement HTML for that located block.
5. Preserve existing contextual interlinks in the replacement HTML.
6. If no exact match, mark as "close variant" path and avoid forcing stale template text.

### Verification standard
- `IMPLEMENTED`: after-text (or approved close variant) present in correct block.
- `PENDING`: before-text still present in located block.
- `SUPERSEDED_V2`: original wording no longer valid; replaced by live-aware v2 instructions.

## 2026-03-01 - Redirect vs Canonical confusion ([REDACTED_NAME])

### What went wrong
The trucking page (/trucking-and-transportation-debt-collection/) was flagged as having a canonical mismatch pointing to the homepage. In reality, the page was 301 redirecting to the homepage - the page had been removed entirely.

### Why it happened
The crawler follows redirects and stores the final page content under the original URL. The redirect_chain field correctly recorded the 301, but the analysis code never checked it.

### New rule: REDIRECT CHECK GATE
Before flagging any canonical mismatch, ALWAYS check:
1. Does the page have a redirect_chain field?
2. If yes, is the final URL different from the original URL?
3. If yes - this is a REDIRECT, not a canonical issue. Flag differently.

### Required process for redirect pages
- Category: technical (not canonical)
- Title should say 301 Redirect not Canonical Mismatch
- Rec should ask: Was this redirect intentional? If service is still active, restore the page.
- Do NOT generate content/H1/title recs for redirected pages - the content does not exist

## 2026-03-02 - H1 Brand Name Error ([REDACTED_NAME])

### What went wrong
All 19 H1 recommendations included brand name prefix (e.g. "Greenbaum Law Group - San Diego Debt Collection Attorneys"). This violates entity alignment principles.

### Why it happened
- Semantic scoring rubric rewarded brand-in-H1 as a positive signal
- Memory search was broken (OpenAI API billing limit), so the Feb 16 training about keyword-first H1s was missed
- No hard rule existed in the skill file to prevent this

### New rule: H1 KEYWORD-FIRST GATE
Before writing ANY H1 recommendation:
1. H1 = search query match. Minimize Levenshtein distance to what users actually search.
2. NEVER put brand name in H1.
3. Brand entity goes in opening paragraph as a semantic triple.
4. Pattern: H1: "Service + Location" -> Body: "Brand Name is a [location] [service] firm that..."

### Why (from training materials)
- [REDACTED_NAME] entity alignment: Step 3 = one-to-one entity assignment. H1 targets the SERVICE entity users search for. Brand is a separate entity.
- TripleRank paper: authority ranking scores triples, not pages. H1 creates the primary triple for the page.
- Levenshtein distance: smaller distance between H1 and search query = stronger entity match signal.
- [REDACTED_NAME]'s explicit training (Feb 16): keep keyword-first H1s, put brand in opening paragraph.

### Reference files
- `skills/semantic-seo/references/entity-alignment-casey-keith.md`
- `skills/semantic-seo/references/triplerank-tensor-decomposition.pdf`
- `skills/semantic-seo/references/washing-machine-repair-san-diego-example.docx`
- `skills/semantic-seo/references/dhi-ontology-triples-guide.md`

## 2026-03-02 - False Positive Orphan from Partial Crawl ([REDACTED_NAME])

### What went wrong
Newport Beach HQ page (/newport-beach-orange-county/) was flagged as orphaned (zero inlinks). In reality, the /locations/ page links to it via a "Learn more" link. The v2 crawl only covered 60 pages and missed /locations/.

### Why it happened
Orphan detection ran against a partial crawl (60 of 200+ pages). Pages with inlinks from uncrawled pages appeared orphaned.

### New rule: FULL CRAWL GATE
**Always crawl the FULL site before providing ANY recommendations.** No partial crawls for audits.
- Internal link analysis requires complete link graph
- Orphan detection is meaningless without all pages
- PageRank calculations are skewed by missing nodes
- Canonical/redirect checks need the full picture

### Required process
1. Run full site crawl (follow all internal links until exhausted)
2. Verify crawl completeness: compare page count against sitemap
3. Only THEN run analysis (semantic scoring, orphan detection, PageRank, etc.)
4. If a partial crawl was used, flag ALL internal link recs as LOW CONFIDENCE

## 2026-03-02 - Competitive H1/Content Analysis Required

### What was missing
Recommendations were made based on framework theory alone without checking what's actually working in the SERPs. The pages ranking #1-3 for target keywords are proof of what Google rewards.

### New rule: COMPETITIVE STRUCTURE CHECK
Before writing H1, opening paragraph, or content structure recs for any client:
1. Identify the primary keyword for each key service page
2. Search that keyword in the browser
3. Open the top 3 organic results (skip ads, directories, maps)
4. Document for each competitor:
   - H1 tag (exact text)
   - Opening paragraph (first 1-2 sentences)
   - H2 structure
   - Brand placement (where does brand name appear?)
   - Content format (FAQ, lists, paragraphs, etc.)
5. Use this as the BASELINE for recommendations — don't guess, match what's winning

### Why
- If top 3 all use keyword-first H1s, that confirms the approach
- If top 3 all include brand in H1, maybe that's what works for this niche
- Data over gut. Always.

### Process
- Do this for at least the top 3-5 target keywords per client
- Save findings to clients/{client}-competitive-analysis.json
- Reference specific competitor patterns in recommendation details

## 2026-03-02 - Missing Cannibalization Analysis ([REDACTED_NAME])

### What went wrong
The page-consolidation-analyzer skill existed but was never run as part of the [REDACTED_NAME] audit. [REDACTED_NAME] has 200+ pages with dozens of near-identical city pages ("Welcome to Greenbaum Law Group, LLP, your trusted [city] collection attorneys..."). These are prime cannibalization candidates that could be competing against each other in SERPs.

### Why it happened
The page consolidation skill was built as a standalone tool but never wired into the audit framework. It wasn't in Layer 1 diagnostics or the pre-implementation checklist.

### New rule: CANNIBALIZATION CHECK GATE
For ANY site with multiple geo/city/service pages:
1. Run Gemini embeddings on all pages
2. Calculate pairwise cosine similarity
3. Flag pairs above 0.75 similarity
4. Cross-reference with AA ranking data for SERP overlap
5. Generate merge/differentiate/review recommendations
6. This is now item #7 in Layer 1 and item #10 in the pre-implementation checklist

### Why this matters
- Near-duplicate pages split authority (PageRank dilution)
- Google may pick the wrong page to rank (keyword cannibalization)
- Especially critical for law firms, home services, medical practices with many city pages
- The page-consolidation-analyzer skill already exists and does this - it just wasn't in the process

## 2026-03-02 - Use Proxy When Blocked, Don't Ask for Copy/Paste

### What went wrong
[REDACTED_NAME] site returned 403 (MalCare firewall). Instead of using the SOAX proxy (which was already documented in TOOLS.md), I asked [REDACTED_NAME] to copy/paste the content. This has happened multiple times.

### New rule: PROXY FIRST, NOT WORKAROUNDS
When a site returns 403/firewall:
1. Known blocked sites ([REDACTED_NAME], etc) → use proxy immediately, no asking
2. Unknown sites → ask [REDACTED_NAME] "want me to use the proxy?" 
3. NEVER suggest copy/paste, screenshots, or Google cache as alternatives
4. The proxy exists for this exact reason

## 2026-03-02 - Always Update DB When Verifying Fixes

### Rule
When verifying ANY implementation fix (live page check, CORA item, etc):
1. Immediately update the DB rec status to 'done'
2. Add verification notes: date, method (proxy/browser/crawl), what matched, any variations
3. Don't wait — do it in the same step as the verification, not as a separate task later

## 2026-03-02 - CORA Schema Check Gate (Item 15 Failure)

### Rule
Before writing ANY schema recommendation from CORA data, MUST run the Schema Audit process in `skills/cora-seo-analysis/SKILL.md` (Steps 1-4). Extract live schema, compare against CORA recs, only recommend what's actually missing.

### What Happened
Item 15 recommended adding Service + FAQPage schema. The page already had BOTH plus LocalBusiness, WebPage, and BreadcrumbList. Would have created duplicate schema blocks. The only actual gap was dateModified/datePublished on the WebPage block.

### Why It Failed
The CORA skill already had this rule. I skipped it. The schema audit steps exist for exactly this reason. READ AND FOLLOW YOUR OWN SKILLS.

## 2026-03-02 - No Em Dashes in Content Recommendations

### Rule
NEVER use em dashes (—) in content rewrites, opening paragraphs, H1s, or any client-facing copy. Use commas, periods, or rewrite the sentence instead. This applies to ClickUp comments, CORA output, implementation guides, AND content recommendations.

## 2026-03-02 - CORA Recs Must Cross-Reference Other Audit Items

### Rule
When building CORA implementation recs, check them against existing audit items (PageRank, internal linking, content recs):
1. If a CORA rec adds an external link — check if it replaces an internal link. If so, flag it and recommend keeping both.
2. If a CORA rec changes heading structure — check if it conflicts with PageRank-driven internal linking recommendations.
3. If a CORA rec rewrites content — check if that section contains anchor text for internal links in the PageRank audit.
4. CORA usually supersedes, but NOT when it would break a high-value internal link or PageRank flow.
5. When in doubt, FLAG IT and ask [REDACTED_NAME] before implementing. Present both recommendations side by side.

### Why
[REDACTED_NAME] changed an internal link while implementing an EPA external link from CORA Item 12. The internal link was part of the PageRank link graph. Implementation guides must call out these conflicts explicitly so the implementer can make an informed choice.

## 2026-03-02 - Reference DB ID in Implementation Documents

### Rule
Every recommendation in a Google Doc / implementation document must include its database ID (e.g. "DB #491") so it can be quickly located in the DB for status updates, superseding, or verification.

### Format
"### #[DB_ID]: [Title]" — already doing this, but enforce it consistently in all future docs.
