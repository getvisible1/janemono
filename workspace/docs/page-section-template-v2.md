# Implementation Doc Template v2

**Every implementation doc follows this template. No vibes. No improvising.**
**Updated: April 16, 2026 — aligned to the active Unlock renderer/output.**

## HARD RULE: Exact Extraction Prompt (ALL AUDITS)
Whenever a section shows truncated data (top 5-8 of many, summary instead of full list, etc.), end the section with an **exact copy-paste prompt**.

Required pattern:
> **Type exactly:** `@[REDACTED_NAME] send me the remaining [N] [section label] for [client name] audit [audit_id], continuing after DB ID [last_shown_id].`

If the section is summary-only with no last shown DB ID, use:
> **Type exactly:** `@[REDACTED_NAME] send me the full [section label] for [client name] audit [audit_id].`

This applies to: Linguistic Context gaps, Entity gaps, Semantic Triple gaps, Content Relevance details, QRG breakdowns, Consolidation matches, and ANY section where the doc shows a subset of what’s in the database. No generic “message [REDACTED_NAME] on Slack” CTA is allowed.

## HARD RULE: One Summary Entry Per Repeating Issue Family (ALL AUDITS)
If multiple rows represent the same issue with different numeric variants (example: "Improve Discover readiness (32/100)", "(35/100)", "(42/100)"), DO NOT list each variant separately.

Collapse them into **one summary line** with:
- total pages affected
- score range (min-max)
- one actionable fix direction

Example output:
- **Improve Discover readiness:** 118 pages affected (scores 10-48/100). Fix image sizing + headline quality + freshness signals.

No repetitive score-by-score bullets in site-wide sections.

---

# PART A: SITE-WIDE SECTIONS (one time, top of doc)

These sections appear ONCE at the beginning of the document, not repeated per page.

## HARD RULE: Site-Wide AI Summary Callout (ALL SW SECTIONS)

Every site-wide section must begin with a **1-2 sentence summary callout** immediately under the section heading.

**Purpose:**
- tell [REDACTED_NAME]/[REDACTED_NAME] in plain English whether the result is good, mixed, or bad
- explain the business/SEO implication
- state the next action clearly

**Format:**
- short paragraph only, not bullets
- green summary text in DOCX output
- concise, direct, no filler

**Example:**
> **Summary:** Cannibalization is hurting clarity across multiple keyword targets. Consolidate each term onto one primary page and retarget or merge the competing URLs so authority stops getting diluted.

## HARD RULE: Page 1 Branding

When a reliable company logo URL exists, page 1 must show the logo above the metadata block.

- preferred source: framework intake / stored brand asset
- acceptable fallback: homepage schema or homepage crawl asset discovery
- if the logo source is not trustworthy, leave it out instead of guessing

---

## SW-1: COMPETITOR OVERVIEW (ALWAYS — MANDATORY)

**Data source:** SEMrush + SpyFu (browser pull)

**Output — detailed comparison tables by default:**
- SEMrush table with client + top competitors: domain, role, Authority Score, referring domains, backlinks, organic keywords, and estimated organic traffic/month.
- SpyFu table with client + top competitors: domain, role, SpyFu rank, organic keywords, estimated monthly SEO clicks, and paid keywords.
- Do not render SW-1 as a bullet list when table data exists. Tables are the default for every implementation template.

**Then competitive interpretation:**
- Where client stands vs competition on links/authority.
- Biggest referring-domain gap.
- Biggest keyword-footprint gap.
- Biggest estimated-traffic gap.
- Practical implementation implication: what the page/content/link strategy must do to close the gaps.
- Keyword overlap / missing opportunity context where available.

**Data collection:** Browser automation with SEMrush and SpyFu (profile "openclaw"). Both sources are required before implementation doc generation unless [REDACTED_NAME] explicitly approves a one-off exception.

---

## OBJ-1: OBJECTIVE FIT (CONDITIONAL - OBJECTIVES ONLY)

**Data source:** `audit_objectives`, `objective_checks`, `objective_recommendations`

**Purpose:** connect technical SEO findings to the client's stated business objectives. If an objective is present and the site does not support it, this section must show the mismatch and provide implementation-ready recommendations.

**Condition:** render when `audit_objectives` exists or `objective_recommendations` contains rows for the audit.

**Output:**
- 1-2 sentence summary callout.
- Declared objectives with objective type and priority.
- Objective checks with status and score.
- Recommendations when objective support is missing.

**Local store traffic objective checks:**
- Do location/store pages exist and are they indexable/canonical/sitemap-eligible?
- Does page copy support local discovery for target cities/neighborhoods?
- Does local schema support the store objective, such as LocalBusiness or CafeOrCoffeeShop?
- Does internal linking support the location pages from homepage, nav/footer, and relevant store/ecommerce pages?
- Does competitor/local SERP evidence show missing local page, copy, title/H1, schema, menu/order, or proof elements?

**Required recommendation behavior:** if an objective check fails or warns, provide a recommendation tied to that objective. Example: if `local_store_traffic` exists but no strong Hermosa Beach location page is found, recommend creating or improving the Hermosa Beach location page with city-specific title/meta/H1/body copy, address/hours/menu/directions content, local schema, and internal links.

---

## SW-2: KEYWORD CANNIBALIZATION SUMMARY (ALWAYS — MANDATORY)

**Data source:** `cannibalization_detector.py` → DB, plus focused side-audit JSON when present:
- `clients/**/client-cannibalization-report-data-audit{audit_id}.json`
- `clients/**/cannibalization-report-data-audit{audit_id}.json`

**Output:**
- Total conflicts found
- If focused side-audit evidence exists, SW-2 must render readable tables, never raw JSON/list/dict bullets:
  - **Side-audit metrics table:** true same-domain conflicts, migration/reporting-only cases, AA URL-swapping keywords, old-domain observations, GSC multi-URL queries, duplicate AA keyword conflicts.
  - **Priority side-audit conflicts table:** Keyword, Topic, Best Rank, Current / Observed Owner, URL History.
- Per DB conflict when focused side-audit data is absent:
  - Keyword being fought over
  - Page A URL + current position
  - Page B URL + current position
  - Recommendation: which page should own it, what the other should retarget to

**Hard block:** SW-2 may not output Python/JSON artifacts such as `[{date...}]`, `{'url': ...}`, `clean`, or nested list/dict evidence as client-facing bullets. Convert nested evidence to tables before DOCX generation.

---

## SW-3: SITE-WIDE SCHEMA ISSUES (CONDITIONAL)

**Include IF:** brand name inconsistency, missing Organization schema, NAP mismatches

**Output — SHORT summary only:**
- Missing schema types across site (e.g., "28 of 45 service pages missing LegalService schema")
- Brand name variants found + correct canonical name
- Action: exact prompt for the full schema rows / implementation-ready schema markup

**No JSON-LD blocks. No full schema output.**

---

## SW-4: SITEMAP STATUS (ALWAYS)

**Data source:** `sitemap_analysis`

**Output:**
- Sitemap found: yes/no
- Total URLs in sitemap
- In sitemap but not crawled (if present)
- Important crawled pages not in sitemap (if present)
- Sub-sitemaps found (if present)
- DB ID line

**Purpose:** tell us whether the sitemap is trustworthy enough to support crawling/indexing work before we get into redirects.

---

## SW-5: REDIRECT SUMMARY (CONDITIONAL)

**Include IF:** redirect chains, loops, or orphan redirect issues are found

**Output:**
- Show only the top 5 redirect items in the main doc
- Render each redirect item as a real implementation table, not a loose bullet list
- Every redirect table must include:
  - DB ID with source table, e.g. `1688` (`redirect_chains`)
  - Found on page: one crawled source page containing the redirecting link
  - Link location: `nav`, `header`, `footer`, `body`, or `unknown`, with counts when available
  - Anchor text, with count/most common anchor when available
  - Fix scope: global navigation/template, global footer/template, shared module, or single-page body-content fix
  - Bad linked URL: the URL discovered in the internal link that triggers the redirect issue
  - Redirect target: the destination URL; for self-loops, say “Same URL — self-redirect loop” instead of repeating the same long URL twice
  - Redirect path: each unique hop when available; if the source redirects to itself, label it as a self-redirect loop instead of implying there are multiple unique URLs
  - Hops/statuses; self-loops must say “Self-redirect loop — repeated 301/302/etc. to the same URL; crawler stopped after X recorded hops”
  - Severity / equity risk
  - Action for critical/high/multi-hop items
- If a redirect URL is found on many pages in `nav`, `header`, or `footer`, explicitly tell the implementer to look in the menu/footer/template and fix it once, not page-by-page.
- End with a bold exact prompt for the full redirect export when more than the shown top items exist.

**Do NOT dump the full redirect list inline. Do NOT omit where the bad link was found.**

---

## SW-6: SITE-WIDE PAGESPEED (ALWAYS)

**ALL PageSpeed data lives here — not per page.**

**Output:**
- Site average: Mobile X/100, Desktop Y/100
- Average LCP: Xms
- Global issues affecting all/most pages (CSS bundles, JS bloat, server config, image format)
- Per-issue: affected page count + estimated savings
- Worst 5 pages by LCP with specific fix per page

**Per-page sections do NOT include PageSpeed.** It's a site-wide problem.

---

## SW-7: DISCOVER READINESS (CONDITIONAL — BLOG POSTS ONLY)

**Data source:** `discover_audit.py` → `discover_scores` table

**Include IF:** client has blog posts (detected by page classification, NOT URL pattern)

**Output per blog post:**
- Discover readiness score
- Image sizing: pass/fail (min 1200px wide)
- Headline engagement score
- Content freshness (last updated date)
- Specific fixes for each failing dimension

**NOT triggered by URL path** - uses `page_classifications` or `blog_detection` table to identify blog content regardless of URL structure.

**Honesty rule:**
- if blog posts exist but `discover_scores` is empty or mismatched, say that clearly
- do not fall back to random non-blog URLs just to fill the section
- if no blog content exists, say Discover is not a priority instead of faking a weak score section

---

## SW-8: GEO READINESS — AI SEARCH VISIBILITY (ALWAYS — MANDATORY)

**Data source:** `geo_scorer.py` → `geo_scores` table

**Output — site-wide summary only:**
- Average GEO score + grade distribution (A/B/C/D/F count)
- AI crawler access status (GPTBot, ClaudeBot, PerplexityBot — blocked or allowed)
- Top 3 site-wide issues (e.g., "406 pages missing FAQ sections", "377 pages weak entity authority")
- llms.txt status

**Per-page GEO scores are NOT listed here.** End with an exact prompt for the full SW-8 GEO score rows with dimension breakdowns.

---

## SW-9: TOPICAL AUTHORITY GAPS (CONDITIONAL)

**Data source:** `topical_authority` table via `audit_synthesis.py`

**Include IF:** any topic clusters with < 3 pages covering them

**Output:**
- List of topic clusters where the site has weak coverage
- Per cluster: current page count, recommended pages to create
- Priority: high for core service topics, medium for supporting topics

**Example:**
```
TOPICAL AUTHORITY GAPS

1. "Federal Drug Crimes" — 0 pages covering this cluster
   Create: Federal drug trafficking, Federal conspiracy charges, DEA investigations

2. "Juvenile Defense" — 1 page, needs 2-3 more
   Create: Juvenile court process, Minor sentencing alternatives
```

**End with:** exact prompt for the full topical authority list.

---

## SW-10: SITE-WIDE TEMPLATE ISSUES (CONDITIONAL)

**Data source:** site-wide/template-level recommendations grouped from `recommendations` / renderer site-wide recs

**Output — one consolidated summary paragraph only:**
- collapse repeating issue families into one line each
- include pages affected
- include score range when the issue title carries scores
- frame them as template/theme fixes that should be done once, not per-page tasks

**Example output shape:**
- `4 issues affect most/all pages and should be fixed once at the theme/template level: open Graph tags (135 pages), text-to-HTML ratio (422 pages), AI search readiness (350 pages), and discover readiness (272 pages, scores 5-45/100). All fixes are template-level - no per-page work required.`

**Do NOT** turn this into a long bullet dump or repeat the same issue family line-by-line.

---

## SW-10A: HIDDEN / SOURCE-ONLY CONTENT ALERT (CONDITIONAL — MANDATORY IF FOUND)

**Data source:** `hidden_content_checker.py` / crawler `hidden_heading_candidates`

**Include IF:** any heading or meaningful content is found inside an age gate, modal, overlay, popup, cookie/consent block, `display:none`, `visibility:hidden`, `hidden`, or `aria-hidden=true` container.

**Purpose:** notify [REDACTED_NAME] when Google/source-code crawlers may see text that users do not see on the visible page. This is especially important when hidden text is marked up as an H1/H2/H3 because it can pollute heading analysis and create bad implementation recommendations.

**Output — alert summary at site-wide level:**
- Start with an alert sentence: `ALERT: X pages may have hidden/source-only content in the HTML that is not visible to users.`
- State the most common source pattern, e.g. age gate, modal, overlay, cookie popup, or hidden container.
- State whether it looks like a global/template issue or isolated page issue.
- State the implementation direction: remove the heading tag from the hidden source code, convert it to non-heading text, or remove the hidden text entirely if it is not needed.
- If more than 5 pages are affected, show the top 5 and end with the exact prompt for the full hidden-content export.

**Example output shape:**
```
ALERT: 14 pages may have hidden/source-only content in the HTML that is not visible to users. The repeated issue appears to come from the age-gate overlay, so this should be fixed once in the shared template/module rather than page-by-page.

- Hidden source text: `Welcome to our Page`
  - Found as: H2 in source code
  - Found in: age-gate overlay / `#age-gate-overlay`
  - Affected pages shown: 5 of 14
  - Action: Remove this H2 from the source code or convert it to non-heading text inside the age-gate template.
  - Why: Google can parse source-code headings that users never see, which can pollute heading relevance and audit recommendations.
```

**Do NOT** treat hidden/modal/overlay headings as normal page H1/H2 content. They belong in this alert and in Section 3B for affected priority pages.

---

## SHOP-1: SHOPIFY ECOMMERCE AUDIT ADD-ON (CONDITIONAL - SHOPIFY/ECOMMERCE ONLY)

**Data source:** Shopify/ecommerce audit module output, crawl URL patterns, page classifications, `recommendations`, Shopify evidence tables, and normalized `implementation_actions`.

**Include IF:** the audit is explicitly run with Shopify mode OR the data strongly confirms Shopify/ecommerce context through product URLs, collection URLs, cart/checkout URLs, ecommerce page classifications, or Shopify/ecommerce recommendation/action rows.

**Hard rule:** this section must not appear in normal service-business implementation docs.

**Purpose:** keep Shopify-specific findings in one site-wide add-on section so ecommerce issues are not scattered through generic service-page sections or accidentally rendered for non-Shopify orders.

**Required output buckets:**
- Duplicate / Index Bloat
- Template Sampling / Crawlability
- Collection Opportunity Inventory
- Metafield / Product Facts
- Core AI Search Visibility

**Output - site-wide summary with data-backed rows only:**
- Start with a 1-2 sentence summary explaining why Shopify/ecommerce mode is active and what the main ecommerce risk or opportunity is.
- Show activation evidence: product URL count, collection URL count, cart/checkout URL count, ecommerce page classification count, and trigger.
- Render the template/component worklist from `implementation_actions.action_family='shopify_template_worklist'`, not from renderer-only static prose.
- Each worklist row must include the source action DB ID, likely Shopify edit surface, specific fix labels, current tag/pattern, replacement pattern, reason, affected area, and source table/reference.
- For each required bucket, show count of data-backed recommendations/actions or evidence rows.
- Show up to 5 example recommendations/actions per populated bucket with DB ID, affected URL/path, and routing when the document needs examples.
- If bucket output is truncated, end with: `For the full details, message @[REDACTED_NAME] on Slack.`

**Routing rules:**
- Implementation doc: high-confidence collection, duplicate/indexation, template, metafield, or AI source-of-truth items that have clear action text.
- Backlog: valid ecommerce opportunities that need inventory access, Shopify admin evidence, dev scoping, or bulk product work.
- Monitoring: AI/GEO visibility or crawl/index signals without a stable implementation action yet.
- Suppress: unsupported collection ideas, fake product groupings, generic ecommerce advice, or findings without data evidence.

**Forbidden:**
- Do not render this section for legal, medical, home services, SaaS, or other non-ecommerce audits unless [REDACTED_NAME] explicitly forces Shopify mode.
- Do not include generic Shopify best practices without a crawl, product, collection, GSC, competitor, schema, or AI/GEO evidence row.
- Do not recommend fake collections that the inventory does not support.
- Do not expose internal template labels such as `Problem in normal language`; write the sentence naturally instead.
- Do not use `AI-answer systems`; say `AI search systems` or the specific AI/GEO surface being discussed.

---

# PART B: PER-PAGE SECTIONS

Each page gets the following sections. Homepage appears FIRST.

---

## SECTION 0: PAGE HEADER (ALWAYS)

**Clean text format — NO pipe tables:**
```
URL: [URL_REDACTED]
Title: Current Title Here (58 chars)
H1: Current H1 Here
Meta: Current meta description here... (153 chars)
Word Count: 2,628 | PageRank: 0.011695 (rank #8/45) | Links In: 428 | Depth: 1 click
Schema: BreadcrumbList, LegalService | QRG: 81/100 (Highly Meets)
Content Disposition: KEEP — "Adequate depth and relevance"
```

---

## SECTION 1: KEYWORD TARGET (ALWAYS — MANDATORY)

**Data source:** `keyword_page_map` table + `rankings` table (AA rankings) + `gsc_keywords` table

**Output:**
- **Primary Keyword:** "keyword here" (volume: X/mo)
- **Current Ranking:** AA position #Y (trend: up/down/stable) when available
- **GSC Position:** avg position Z for this query (clicks, impressions)
- **Secondary Keywords:** "kw2", "kw3", "kw4"
- **Cannibalization:** None — OR — "⚠️ Competing with /other-page/ for 'keyword' — see SW-2"
- DB ID line when `keyword_page_map` row exists

**This section drives everything below it.** Title, H1, H2, meta, content all use this keyword.

**HOOK:** `keyword-target-required.py` blocks delivery if `keyword_page_map` is empty for any page in the doc.

---

## SECTION 2: ENTITY ANALYSIS (ALWAYS — MANDATORY)

**Data source:** `entity_analyzer.py` → `page_entities` + `entity_gaps`

**This section comes EARLY because entity data drives H1, H2, and content suggestions below.**

**Output:**
- Entities found on page in a compact mini-table (filtered for relevance, not a raw noisy dump)
- Missing entities (what competitors have that this page doesn't)
- Per missing entity:
  - Entity name + type
  - WHERE to add it (which section - H1, H2, content, schema)
  - Sample sentence for natural integration

**Filtering rule:**
- suppress obvious junk/noise entities before display
- prefer business/topic-relevant entities over malformed brand permutations or low-value scraps

**HARD RULE (April 22, 2026): Casey-first semantic brief visibility**
When `semantic_rewrite_briefs` exists for the page, Section 2 must also render a compact **Semantic Brief Direction** block with:
- primary entity
- page role / archetype
- differentiator
- opening brand triple
- planned triples preview
- Casey-style H2 targets (top few)
- `DB ID (semantic_rewrite_briefs): {id}`

This semantic brief block is the default planning source for Sections 4-8 when present. Legacy recs can supplement it, but they do not outrank it.

**"NOT RUN" is NOT acceptable.** Hook blocks delivery if data missing.

The missing entities identified here feed directly into:
- Section 4 (Title Tag) — primary entity in title
- Section 6 (H1) — key entities in heading
- Section 7 (H2 Structure) — entity coverage across subheadings
- Section 8 (Content Changes) — entity mentions in body text

---

## SECTION 2B: SEMANTIC RELATIONSHIP CHECK (ALWAYS — MANDATORY)

**Data source:** `semantic_triple_extractor.py` → `semantic_triples` table; implementation rows from `implementation_actions` / Section 8 content plan.

**HARD RULE (April 22, 2026): Casey-first default**
If `semantic_rewrite_briefs.planned_triples_json` exists, the rendered implementation payload should prefer `implementation_actions.action_family='semantic_triple_add'` rows sourced from `semantic_rewrite_briefs` / `semantic_rewrite_planner` over legacy fallback rows.

**Purpose:** this section is diagnostic/routing only. It tells the editor whether semantic relationship work exists and where it is handled. It must not create duplicate page-edit instructions when Section 8 already contains the coordinated content implementation.

**Output:**
- **Diagnostic relationships found** (top 5 only):
  - Source (h1/h2/body) | Subject → Predicate → Object
  - Example: `[body] [REDACTED_NAME] [REDACTED_NAME] → is → a top rated criminal defense lawyer in Southern California`
  - If more than 5 exist, say the remaining rows stay in `semantic_triples`.

- **Semantic Triple Routing Summary** whenever triples are implemented through Section 8:
  - Action required here: usually `none — do not edit from Section 2B`
  - Where handled: usually `Section 8 content implementation`
  - Relationships covered: compact human-readable triple descriptions, not raw JSON
  - DB/source: `implementation_actions`, `semantic_triples`, or `content_rewrites`

- Do **not** dump raw JSON, arrays, or `source_signals_json` payloads into the implementation doc.
- Do **not** show “Triples Being Covered” as loose bullets or large per-page tables. Use the compact routing summary.
- Do **not** tell the editor to make the same semantic edit in both Section 2B and Section 8.

**Key missing triple patterns to flag:**
- Brand → provides/offers → [service this page covers] → in → [location]
- [Service] → requires/involves → [key legal concept]
- [Attorney] → serves → [location/jurisdiction]
- [Practice area] → is governed by → [specific statute/code]

**Missing triples feed directly into:**
- Section 4 (Title Tag) — primary triple in title
- Section 6 (H1) — brand+service+location triple
- Section 7 (H2 Structure) — service+action triples across subheadings
- Section 8 (Content Changes) — full triples woven into body text

**HARD RULE (April 16, 2026): MODIFY EXISTING FIRST**
- When a missing triple affects body copy, first try to rewrite an existing paragraph or sentence on the page.
- Only suggest net-new body copy when no safe relevant existing paragraph can be modified.
- Any add-new fallback must record why modify-existing failed (`no_safe_relevant_existing_copy`, `missing_required_section`, or `topic_not_present_on_page`) plus exact placement.
- This rule belongs in planning/materialization, not cleanup after doc generation.

**"NOT RUN" is NOT acceptable.** Hook blocks delivery if data missing.

---

## SECTION 3: CRITICAL ISSUES (CONDITIONAL)

**Include IF:** page not indexed, not in sitemap, LCP > 5s, non-200 status

**Format:** Red-flag list with IMMEDIATE FIX REQUIRED label. Number each fix.

**HARD RULE (V9.3 April 6, 2026):** Critical Issues sections MUST be highlighted pink in DOCX output. The md_to_docx.py converter applies FFB6C1 to headings and FFE4E8 to body paragraphs inside ### Section 3: Critical Issues blocks.

**HARD RULE (April 27, 2026):** Every explicit `DB ID` / `DB IDs` line in the final implementation doc MUST render with the light-blue background treatment for fast traceability. Permanent formatter target: `DDEBF7` in DOCX, with matching light-blue background treatment in Google Docs output.

**IF none triggered:** Skip section entirely.

---

## SECTION 3B: HIDDEN SOURCE CONTENT (CONDITIONAL — MANDATORY IF FOUND ON THIS PAGE)

**Data source:** `hidden_content_checker.py` / crawler `hidden_heading_candidates`

**Include IF:** this page has any hidden/source-only heading or meaningful hidden text from an age gate, modal, overlay, popup, cookie/consent block, `display:none`, `visibility:hidden`, `hidden`, or `aria-hidden=true` container.

**Output — exact implementation format:**
```
### Section 3B: Hidden Source Content

ALERT: This page has hidden/source-only content in the HTML that users do not see on the visible page.

**Found in source code:**
- H2: `Welcome to our Page`
- Container: `#age-gate-overlay` / age-gate overlay

**Action:** Remove this from the source code as a heading. Convert it to non-heading text inside the modal/template, or remove the text entirely if it is not needed.

**Why:** Google can parse source-code headings that users never see. This can pollute the page heading hierarchy and cause false H2 recommendations.

DB ID / source: crawl hidden_heading_candidates / hidden_content_checker
```

**Rules:**
- Do not recommend rewriting this as a normal page H2.
- Do not mix hidden source text into the visible H2 list in Section 7.
- If the same hidden text appears on multiple pages, also summarize it in SW-10A as a likely template-level issue.
- Use blunt wording: `Remove this found in the source code` / `Remove this from the source code as a heading.`

---

## HARD RULE: EVERY RECOMMENDATION BLOCK NEEDS A WHY (ALL PER-PAGE SECTIONS)

If the doc tells the implementer to change something, it must also say **why**. If the doc is only documenting `KEEP AS-IS` / no-change status, do **not** add a filler WHY line.

Minimum requirement:
- every actionable recommendation/change block includes a `WHY` line
- every `KEEP AS-IS` / no-change row omits `WHY` unless there is a specific risk or implementation note the editor must know
- avoid empty/filler reasons like `best practice`, `SEO improvement`, or generic explanations for no-op rows
- tie the why to keyword target, entities, clarity, CTR, internal-link equity, or implementation safety

## SECTION 4: TITLE TAG (ALWAYS)

- CURRENT: {title} ({char count})
- SUGGESTED: {new title} ({char count})
- WHY: {specific reason — must reference primary keyword from Section 1 + entities from Section 2}

**Rules:** Max 60 chars. Primary geo + service. Brand at end. No em dashes.

**HARD RULE (April 22, 2026):** If a semantic brief exists for the page, the title section should default to the semantic-brief-derived `implementation_actions.title_rewrite` payload. Only fall back to legacy `content_rewrites` or generic recommendations if the semantic brief produced no changed title.

---

## SECTION 5: META DESCRIPTION (ALWAYS)

- CURRENT: {meta} ({char count})
- SUGGESTED: {new meta} ({char count})
- WHY: {reason}

**Rules:** 150-160 chars. Phone number if available. CTA. Primary geo + service. No em dashes.

**HARD RULE (April 22, 2026):** If a semantic brief exists for the page, the meta section should default to the semantic-brief-derived `implementation_actions.meta_rewrite` payload. Only fall back to legacy `content_rewrites` or generic recommendations if the semantic brief produced no changed meta.

---

## SECTION 6: H1 (ALWAYS)

- CURRENT: {h1} ({char count})
- SUGGESTED: {new h1} ({char count})
- WHY: {reason — reference entities from Section 2}

**Rules:** Max 60 chars. NO brand name. Primary geo. Primary service. No subjective filler.

**HARD RULE (April 22, 2026):** If a semantic brief exists for the page, the H1 section should default to the semantic-brief-derived `implementation_actions.h1_rewrite` payload. Only fall back to legacy `content_rewrites` or generic recommendations if the semantic brief produced no changed H1.

---

## SECTION 7: HEADER STRUCTURE / H2-H6 SUGGESTIONS (ALWAYS)

**Output — HARD FORMAT:**
```
### Section 7: H2-H6 Suggestions

**Full Heading Inventory (H1-H6 from crawl):**
- 1. H1: {h1}
- 2. H2: {h2}
- 3. H3: {h3}
- 4. H2: {h2}
DB ID (crawl_pages): {crawl_pages.id}

**H2-H6 Suggestions (actionable heading rewrites first):**
_Section 6 owns the H1. This section only lists H2-H6 recommendations that need implementation._
- PAGE ACTION: REVIEW_CHILDREN_OF_DEMOTED_H2_BLOCKS
  - RECOMMENDATION: When demoting template H2 blocks, review child H3s as a group. Keep valid service/entity card labels as card text or move the group under a new topical H2.
  - WHY: {count} H3s sit under H2s that are demoted after the child-heading guard.
  - SOURCE: crawl_pages:{crawl_pages.id}:h3-h6-v4-structure-guard
- H2 #2 | ACTION: REWRITE
  - CURRENT: "{current_h2}"
  - REPLACE WITH: "{new_h2}"
  - WHY: {reason}
  - SOURCE: implementation_actions:{id}
- H3 #3 | ACTION: KEEP_AS_CARD_TEXT
  - CURRENT: "{current_h3}"
  - REPLACE WITH: Keep as card/list/module label or convert to styled text; do not rewrite as an SEO subsection.
  - WHY: Module/card/list label rather than an editorial H3-H6 section.
  - SOURCE: crawl_pages:{crawl_pages.id}:h3-h6-v4-structure-guard

**Headers That Do Not Need Changes:**
_No replacement text is shown here because these headings are retained as-is._
- H3 #3: "{current_h3}" | SOURCE: crawl_pages:{crawl_pages.id}
- H4 #4: "{current_h4}" | SOURCE: crawl_pages:{crawl_pages.id}
```

**HARD RULES:**
0. **Casey-first default:** if a semantic brief exists for the page, H2-H6 suggestions should default to semantic-brief-derived `implementation_actions.h2_rewrite` payloads before any legacy fallback path.
0.25. **Full heading inventory is mandatory.** Section 7 must read and render all available page headings from crawl data, H1-H6. This is now part of the permanent process, not an optional audit note.
0.3. **H2-H6 suggestions first.** Aside from Section 6's dedicated H1 block, Section 7 must render actionable H2-H6 rewrite recommendations first under `H2-H6 Suggestions (actionable heading rewrites first)`.
0.35. **Separate no-change headings.** H2-H6 headings that do not need changes must render under `Headers That Do Not Need Changes` with current text + source only. Do not show `REPLACE WITH: KEEP AS-IS` in this no-change list.
0.4. **No WHY for no-op rows.** No-change rows should show current heading text and SOURCE only. Add WHY only for actual rewrites or specific implementation-risk notes.
0.5. **H2-H6 headline formula:** H2/H3/H4/H5/H6 rewrites must use the same headline formula as the rest of the audit: grounded in selected keyword + entity/triple context + visible page copy; H2s subdivide the H1 rather than repeat it; H3-H6 can be longer/descriptive when useful for section clarity; no generic marketing labels, no template/global module headings, no keyword glue, no duplicated geo stacking.
0.55. **H3-H6 future-state parent map:** Lower headings must be evaluated against the intended final H1 + H2 structure, not blindly against broken current template/CTA/proof H2s. If an H2 is demoted by the H2 V5.3 layer, its child H3-H6 headings must be reviewed as a group before any individual rewrite is emitted.
0.56. **Child-heading guard:** If a generic/demotable-looking H2 has 2+ strong semantic H3 children, do not destroy the subtree. Either demote the true template/global parent while preserving/reassigning the children as a group, or emit `REVIEW_PARENT_H2_LABEL` / `REWRITE_PARENT_H2` for a weak-but-structural parent label.
0.57. **Card/module labels are not rewrite tasks:** H3-H6 labels used as cards, service grids, location grids, proof modules, video libraries, or repeated module labels must render as `KEEP_AS_CARD_TEXT` or `REMOVE_HEADER_TAG`, not as SEO heading rewrites. Examples: `Areas We Serve`, `From Our Video Library`, `Customized Proposal`, repeated service-card labels.
0.58. **Accepted H3-H6 structure actions:** `KEEP_AS_CARD_TEXT`, `REMOVE_HEADER_TAG`, `REASSIGN_TO_REAL_PARENT_H2`, `ADD_MISSING_PARENT_LEVEL`, `ADD_PARENT_H2_GROUPS`, `REVIEW_CHILDREN_OF_DEMOTED_H2_BLOCKS`, `REVIEW_PARENT_H2_LABEL`, and `REWRITE_PARENT_H2` are valid Section 7 actions when sourced to crawl heading inventory / H3-H6 structure guard.
1. **Every actionable heading rewrite must render as explicit mapping:** `CURRENT` -> `REPLACE WITH`, with a specific `WHY` and `SOURCE`.
2. **Every heading rewrite must have source traceability:** `implementation_actions:{id}`, `content_rewrites:{id}`, or `crawl_pages:{id}`.
3. **Show simple replacement headings only.** Do not render section briefs, word counts, `INCLUDE:` lists, content-plan scaffolding, or any planning/spec text in the client-facing doc.
4. **DOCX styling requirement:** `REPLACE WITH` rewrite lines must render with the green background treatment. `CURRENT` lines stay non-green.
5. If legacy rows are missing stored current H2 text, renderer must fall back to the crawl heading list so the actionable suggestions still output concrete mappings instead of bulk add-only blocks.
6. If headings exist but no H2-H6 rewrites are suggested, say no H2-H6 rewrites are recommended and list current H2-H6 headings under `Headers That Do Not Need Changes` without replacement lines.

---

## SECTION 8: CONTENT CHANGES (CONDITIONAL)

**Include IF:** content_disposition = REWRITE OR content_relevance.score < 8 OR word_count < 800

**HARD FORMAT for content additions:**
```
### Section 8: Content Changes

> **Content Addition (1):**
> **Problem:** Text-to-HTML ratio is 4.4% (target: 10%+)
> **Solution:**
> - Add ~300 words of substantive content.
> - Expand content under these H2 sections: "X", "Y", "Z".
> - Explain the service/product in concrete terms: what it does, who it serves, and how it differs from alternatives.
> **WHERE:** Page body content - expand existing sections or add new subsections
> DB ID: {implementation_actions.id}
```

**HARD RULES:**
0. **Casey-first default:** if a semantic brief exists for the page, opening-paragraph rewrites and semantic-triple-driven body changes should default to semantic-brief-derived `implementation_actions` payloads before legacy fallback paths.
0.25. **Semantic data must be operationalized.** If `semantic_triples`, `entity_gaps`, `context_map_scores`, or semantic brief data exists for a priority page, Section 8 cannot stop at one opening paragraph rewrite. It must include semantic/body support items tied to those gaps, or explicitly say why each candidate was suppressed.
0.3. **One-body-rewrite-per-page is not enough when semantic gaps exist.** Missing triples and context-map gaps must become multiple implementation-ready support items: modify existing copy first, then add new section copy only when no safe current paragraph exists.
0.35. **ADD must be paste-ready copy.** Section 8 may never render `ADD: "Add a sentence explaining..."`, `ADD: "Include copy about..."`, or any other meta-instruction. The generation/materialization layer must convert semantic guidance into the exact sentence/paragraph to add, grounded in semantic triples, entity/context gaps, visible page copy, and the SEO writing rules.
0.4. **WHERE must be exact.** Each support item must show either the exact existing paragraph to modify (`FIND` / `REPLACE WITH`) or the exact add-new placement plus why modify-existing failed (`no_safe_relevant_existing_copy`, `missing_required_section`, or `topic_not_present_on_page`).
1. Do **not** collapse the problem and the solution into one long `ADD THIS:` paragraph.
2. Content additions must render as:
   - `Problem:` one short diagnosis line
   - `Solution:` bullet list of concrete actions
3. If the triggering issue is text-to-HTML ratio, the problem line must explicitly say: `Problem: Text-to-HTML ratio is ...`
4. Solutions should be broken into implementer-friendly bullets, not walls of text.
5. `WHERE` and `DB ID` lines remain mandatory.
6. **Modify existing copy first.** Expand or rewrite an existing relevant section before proposing net-new body copy.
7. Net-new body copy is allowed only when no safe relevant existing paragraph can be modified, and the action must say why plus exactly where it goes.
8. If one legacy `content_rewrites` row contains multiple `FIND #` / `REPLACE #` pairs, render it as **one Content Rewrite item with numbered sub-mappings**, not as one raw quoted blob.
9. If one numbered sub-mapping duplicates an opening paragraph rewrite already shown in Section 8, suppress that sub-mapping and keep the remaining numbered changes from the same rewrite row.
10. If one numbered sub-mapping targets the same paragraph already owned by a rendered `Semantic Triple Addition`, suppress that sub-mapping and let the semantic triple instruction own that paragraph.
11. Never print literal `FIND #1:` / `REPLACE #1:` scaffolding inside quoted text. Render each surviving pair as its own explicit `FIND #n` / `REPLACE WITH #n` line.

**IF PASS:** One line: "Content: PASS — {word_count} words, relevance {score}/10, disposition KEEP"

---

## SECTION 9: PAGERANK STATUS

**Merged rule (April 10, 2026):** Standalone PageRank status is no longer a separate implementation section. PageRank summary and internal link actions are now merged into **Section 10: PageRank + Internal Links** so the math and the work live in one place.

---

## SECTION 10: PAGERANK + INTERNAL LINKS (ALWAYS, CRITICAL — PAGERANK-DRIVEN, CONSOLIDATED SINGLE-BLOCK WORKFLOW)

**HARD RULE (April 10, 2026):** Section 10 is driven by PageRank math plus topical fit. If a page needs to pass or receive more contextual equity through related internal links, the doc MUST still surface that work. Do NOT silently drop needed links just because no exact body-text match was auto-found.

**HARD RULE (June 2, 2026):** Section 10 must always be written as a **SOURCE PAGE EDIT**. The page section being rendered is the page to edit. The linked page is only the destination. If `/about/` needs to link to `/service/`, the implementation instruction belongs under `/about/` and must use copy that exists on `/about/`; do not frame it as an issue or edit on `/service/`.

**HARD RULE (April 25, 2026):** Section 10 must always be written from the **current/source page editor's perspective**. Keep the same interlink math, but render the output as: on this source page, which links should be added out to other pages. Do not tell the implementer to leave this page section and edit some other page.

**HARD RULE (April 24, 2026):** Default to **one grounded implementation block per page** in Section 10. Split into multiple blocks only when a single paragraph/source instruction cannot safely support all needed links.

**HARD RULE (April 6, 2026 V9.3):** Section 10 link suggestions MUST NOT include any URL already linked from the relevant page body (deduped against `crawl_pages.internal_links`). Hook #27 (`link-no-duplicate`) blocks delivery if violated.

**Implementer workflow:** The editor should be able to complete the Section 10 work while staying on the current page section. Every actionable Section 10 block should tell them what outbound links to add on this page, with exact FIND/REPLACE instructions anchored to this page's body copy.

Internal linking is one of the highest-leverage SEO levers we have. This section MUST be populated with specific, actionable, page-by-page link suggestions — not generic advice and not fake filler sentences.

**Data sources (in priority order):**
1. `internal_link_depth.link_from_suggestions` (deterministic — canonical PageRank/topical suggestion inventory)
2. `content_rewrites` where `element_type='internal_link'` (implementation-ready FIND/REPLACE)
3. `recommendations` where `category='internal_links'`

**Include IF:** Always. This is now the merged PageRank + interlink section.

**HARD FORMAT:**
```
### Section 10: PageRank + Internal Links

- PageRank: PASS — score 0.045 (rank #8/45), 12 internal links in, no equity waste      (if healthy)
- PageRank: LOW — score 0.003 (rank #41/45), needs more contextual internal link support  (if low)
- Links In: {count} | Depth: {clicks} clicks from home
- ORPHAN PAGE — no internal links pointing here   (if is_orphan)

**Required implementation format (ALL page types):**
**SOURCE PAGE EDIT (`{current_path}`): make the change on this page only. The linked page below is only the destination.**
1. **Link TO:** `/target-page/` (target PR 0.027500, topical match: 4)
   **Anchor text:** "service keyword"
   **FIND THIS TEXT (search for this exact text on the page):** "{existing sentence or paragraph to update on the current page}"
   **REPLACE WITH (paste this exactly):** "{exact replacement text with the link added on the current page}"
   **WHERE:** Within the strongest related body paragraph on the current page
   **Content scan:** "{grounding sentence from the current page body}"
   **WHY:** The surrounding paragraph already supports this related topic, but it does not yet include a grounded internal link.

**Placement rule:**
- first try to use a natural in-content phrase that already exists in the relevant body copy
- when an exact match does not exist, scan the actual body copy and anchor the new sentence to the most relevant existing sentence or paragraph
- fallback copy belongs in a relevant body section, not in hero text, nav, footer, or generic CTA blocks
- keep Section 10 to one grounded instruction block per page unless a split is truly necessary

DB ID (internal_link_depth): {row.id}
Source: pagerank_scores (ID {pagerank_scores.id})

[Then any AI-generated FIND/REPLACE rewrites from content_rewrites]
[Then any DB recs from recommendations]
```

**HARD RULES:**
1. Section is now the merged PageRank + Internal Links section and MUST be present on every page.
2. `link_from_suggestions` in `internal_link_depth` is the canonical source. The generator MUST parse it and render it.
3. The math-driven suggestion inventory MUST survive rendering, but the implementation doc must render it as source-page outbound edits rather than target-page recovery instructions.
4. By default, render only one grounded Section 10 instruction block per page. Additional blocks are allowed only when one paragraph cannot safely support all link work.
5. The output must stay implementation-ready and should prefer exact `FIND THIS TEXT` / `REPLACE WITH` instructions anchored to a real sentence on the current page.
6. Anchor text MUST be specific (the keyword phrase or service name), not "click here" or "learn more."
7. Never generate fake filler like "Learn more about our..." just to satisfy formatting.
8. Never place unresolved suggestions in hero copy, navigation, footer, or unrelated feature blocks.
8.5. Do not label PageRank/internal-link work as a problem on every target page. If the only safe implementation is to edit a different source page, render that source page as its own URL-level section or push it to a backlog/export; never place the edit under the target page.
8.6. Testimonials, reviews, quoted patient/customer proof, form copy, CTA modules, galleries, navigation, footer, and other protected/template modules are never eligible `FIND THIS TEXT` anchors for PageRank/internal-link insertion. If the only matching text is protected proof/review copy, suppress or quarantine the action instead of asking the implementer to edit it.
9. Every Section 10 block must end with a DB ID line so implementers can trace it.
9.5. Every Section 10 DB ID line, whether single or multi-ID, must receive the same light-blue background treatment in final document output.
10. If `link_from_suggestions` is empty for a low-PR service page, that's a tool failure — the `link-suggestions-coverage` hook will block delivery.

**For broken/placeholder links** (separate sub-block):
- **FIND:** `<a href="#">link text</a>`
- **REPLACE WITH:** `<a href="/actual-target/">link text</a>`

**IF page has high PR AND no link issues:** still render the merged section with a PASS line and `No new internal link actions needed on this page.`

---

## SECTION 11: IMAGE ISSUES (CONDITIONAL)

**Include IF:** any images missing alt text OR dimensions

**Format — clean list, NO pipe tables:**
Per image:
- **{filename}**
  - Current Alt: {alt or "empty"}
  - Suggested Alt: "{descriptive alt with attorney name, location, practice area}"
  - Fix: {missing width/height if applicable}

**IF all pass:** One line: "Images: PASS — {count} images, all have alt text and dimensions"

---

## SECTION 12: SCHEMA (ALWAYS)

**Output — SHORT summary only:**
- Current schema types + validation status
- Missing schema types needed (e.g., "Needs: LegalService + Attorney")
- Missing properties (e.g., "Missing: serviceArea, priceRange")
- **Action: exact prompt for complete schema JSON for implementation**

**NO full JSON-LD blocks in the doc.** Schema generation happens only through an exact extraction prompt.

---

## SECTION 13: OPEN GRAPH (CONDITIONAL)

**Include IF:** og:title or og:image missing → provide HTML block to add.

**IF present:** One line: "Open Graph: PASS"

---

## SECTION 14: GSC URL INSPECTION (ALWAYS)

**Clean text format:**
- Verdict, Coverage State, Robots.txt, Indexing State
- Last Crawl date + device
- Google vs User Canonical (flag mismatch)
- In Sitemap (flag if not)
- Mobile Usability, Rich Results

---

## SECTION 15: QRG ASSESSMENT (ALWAYS)

**Condensed format:**
- Overall score + rating
- **Passing:** one line listing all that passed
- **Failing:** each gets specific fix

**Example:**
```
QRG: 81/100 (Highly Meets)
Passing: MC Depth, Schema, Heading Structure, Image Alt, HTTPS ✓
Failing:
- Author Attribution (0/10) — Add "By [Attorney Name], Esq." below H1
- Published Date (0/10) — Add "Last Updated: [date]" + dateModified schema
```

---

## SECTION 16: GA4 TRAFFIC (ALWAYS)

**Per-page, last 30 days. Compare to site average.**

**Output:**
- Sessions, pageviews, avg time, bounce rate, top source — for THIS page
- Compare: "This page: 3 sessions/mo vs site avg 47 — 94% below average"

**If low (below site avg):** Flag urgent, tie to specific fixes: "Priority: fix title (Section 4) + add links (Section 10) to drive traffic"

**If adequate:** One line with the numbers.

---

## SECTION 17: REDIRECTS (CONDITIONAL)

**Include IF:** redirects point to/from this page.

**Format:** Bullet list — source → destination → fix.

**IF none:** Skip section.

---

## SECTION 18: CONTENT RELEVANCE (CONDITIONAL)

**IF score >= 8:** One line only: `Content Relevance: PASS ({score}/10)`

**IF score < 8 (HARD FORMAT — keep it short):**

```
### Section 18: Content Relevance

- Score: {score}/10
- Intent match: {intent}
- Primary keyword: {primary_keyword}
- Main gap: {one_line_gap_summary, max 180 chars}

**Recommendations:**
- {action 1 — specific, page-level, not generic}
- {action 2}
- {action 3}

DB ID: {content_relevance.id}
```

**Rules:**
- This section should be a **short summary**, not a long explanation block.
- Max **3 recommendations**. Never more. If the tool emits 5+, keep only the 3 most page-specific.
- Prefer the `content_relevance` row for score / intent / gap summary.
- Recommendation bullets may come from `content_relevance.recommendations_json` or matching `recommendations` rows from `content_relevance_analyzer`.
- Strip leading numbering (e.g., `23.`, `24.`) before rendering — those are task IDs, not part of the action text.
- No generic boilerplate unless the tool specifies what to add.
- **Always end with `DB ID:` line** so implementers can trace it.
- If no real gap data is available, omit the section entirely — do not fabricate.

---

## SECTION 19: E-E-A-T (ALWAYS)

Check these 4 items:
1. **Author Byline** — present? If not, exact text + location
2. **Published/Updated Date** — present? If not, format to add
3. **External Authority Citations** — count. If 0, provide 3-4 specific URLs
4. **Credentials** — bar number, education, associations for professionals

---

## SECTION 20: ABCD SCORE (CONDITIONAL)

**Condensed — same format as QRG:**
- Passing dimensions: one line
- Failing dimensions: each gets specific fix

**IF no data:** One line: "ABCD Score: NOT RUN"

---

## SECTION 21: LINGUISTIC CONTEXT (ALWAYS — MANDATORY)

- Coverage score + grade
- **IF grade < C:** Top 5-8 missing terms with sample sentences + WHERE to add
- **IF grade >= C:** Summary + 2-3 highest-value missing terms
- **ALWAYS end with:** exact prompt for the full linguistic context gap list.

**"NOT RUN" blocks delivery.**

---

## SECTION 29: LLM READABILITY (CONDITIONAL)

**Data source:** `hooks/llm-readability-check.py` + page content analysis

**Include IF:** page has LLM readability issues (grounding coverage ≤25%, low anchorable statements, self-containment failures, or DRY violations).

**Output:**
```
### Section 29: LLM Readability

- **Grounding coverage estimate:** ~25% (17,227 chars)
- **Anchorable statements:** 1

**Issues:**
- Grounding coverage: ~25% estimated (17,227 chars). Consider tightening content to improve LLM retrieval density.
- Section "Recovery Process": 3 sentences use "our team/clinic" without naming [REDACTED_NAME]
- Anchorable statements: 1 found (minimum 2). Page lacks self-contained, directly quotable sentences with named entities and concrete claims.
- DRY violation: "board-certified with 20+ years experience" repeated across 4 sections.
```

**Rules:**
- This section diagnoses whether page content works when AI systems chunk and retrieve it in isolation.
- Grounding coverage is based on Petrovic/DEJAN research: pages get ~380 words grounded regardless of length.
- Self-containment checks flag sections with unresolved pronouns, generic entity refs ("our team"), or cross-references that break when retrieved standalone.
- Anchorable statements are self-contained sentences with a named entity and concrete claim that an LLM can quote without needing surrounding context.
- DRY violations flag repeated claims across sections that waste grounding budget.
- Do NOT recommend rewriting content here — that belongs in Section 8. This section only diagnoses the LLM readability problem.

---

## SECTION 22: GEO SCORE (CONDITIONAL)

**Include IF:** geo_score < 50 (below average)

**Output — compact:**
- GEO Score: [X]/100 (Grade)
- Weakest dimension + one-line fix
- **IF score < 30:** flag as "Priority GEO fix"

**Do NOT list all 7 dimensions per page.** One score, one weakness, one fix.
End with: exact prompt for the full GEO breakdown.

---

## SECTION 23: THIN CONTENT FLAG (CONDITIONAL)

**Data source:** `thin_content` table

**Include IF:** page word_count < 300 (flagged by thin content detector)

**Output:**
- Current word count
- Why it's thin (boilerplate %, unique content %)
- Target word count (800+ for service pages, 1200+ for practice area pages)
- Specific expansion guidance: what topics/sections to add

**Example:**
```
THIN CONTENT: 302 words (target: 800+)
Expand with: detailed service description, process steps, FAQ section,
jurisdiction-specific information, case outcome examples
```

---

## SECTION 24: WIDGET/ELEMENTOR OPTIMIZATION (CONDITIONAL)

**Include IF:** widget_count > 20. Otherwise skip.

---

## SECTION 25: CONTENT DISPOSITION SUMMARY (CONDITIONAL)

**Include IF:** disposition is REWRITE, MERGE, REDIRECT, or PRUNE.
**IF KEEP:** Already in header. Skip.

---

## SECTION 26: PAGE CONSOLIDATION (CONDITIONAL)

**Data source:** `consolidation_recommendations` + `page_similarities` tables

**Include IF:** this page appears in any consolidation recommendation (merge or review) OR has an embedding similarity score >= 97% with another page.

**HARD RULES — DO NOT RELAX:**
1. **Embedding similarity threshold is 0.97+, not 0.90.** Same-domain pages naturally score 88-95% on embedding cosine because they share tone, entities, and domain vocabulary. A 92% match between the homepage and /about/ is NOT a duplicate — it's the floor for same-site content. Only 97%+ indicates meaningful content duplication.
2. **Dedupe by URL pair.** If a pair already appears in `consolidation_recommendations`, do NOT also render it from `page_similarities`. Use a set of sorted (url1, url2) pairs.
3. **Every entry must have a DB ID line.** Label the source table explicitly:
   - `DB ID (consolidation_recommendations): {id}`
   - `DB ID (page_similarities): {id}`
4. **Label the match type clearly:**
   - `{n}% content match` for rows from `consolidation_recommendations`
   - `{n}% embedding similarity` for rows from `page_similarities`
   - NEVER use the vague label "match" for both.
5. **Explainer line is mandatory** directly under the flag:
   > Note: 'match %' is content similarity from the consolidation analyzer. Embedding-only matches below 97% are excluded because same-site pages naturally score 88-95% due to shared tone, entities, and domain vocabulary.

**Output format:**
```
⚠️ CONSOLIDATION FLAG: This page has {count} near-duplicate(s).
Note: 'match %' is content similarity from the consolidation analyzer. Embedding-only matches below 97% are excluded because same-site pages naturally score 88-95% due to shared tone, entities, and domain vocabulary.

1. {n}% content match -> {other_url}
   Recommendation: {MERGE|REVIEW}
   Reason: {reason from DB}
   DB ID (consolidation_recommendations): {id}

2. {n}% embedding similarity -> {other_url}
   Recommendation: REVIEW (very high embedding score)
   DB ID (page_similarities): {id}
```

**For MERGE recommendations:**
- Keep the page with higher PageRank
- The absorbed page should 301 redirect to the keeper
- For REVIEW: note what makes the pages different (city, statute, intent, etc.)
- Soft-404 pages are pre-filtered by the tool

**IF no consolidation matches AND no embedding similarity >= 97%:** Skip section entirely.

---

## SECTION 27: PRIORITY SUMMARY (ALWAYS)

Clean list:
- **CRITICAL:** {tasks} — Section refs
- **HIGH:** {tasks} — Section refs
- **MEDIUM:** {tasks} — Section refs
- **LOW:** {tasks} — Section refs

Every task maps to a section. Every section with a recommendation appears here.

---

## SECTION 28: DATA SOURCE COVERAGE (ALWAYS)

List ALL DB tables queried for this page:
- ✅ = data exists and used
- ⚠️ = no data (with reason)

---

# PART C: FORMAT RULES

1. **NO pipe tables anywhere** — use clean text, bullet lists, or labeled lines
2. **NO full JSON-LD blocks** — schema section says what's needed + "ask [REDACTED_NAME]"
3. **NO em dashes** in any suggested content
4. **NO AI filler phrases** (enforced by content-quality-check hook)
5. **Homepage appears FIRST** in per-page sections
6. **Passing checks get ONE line** — detail only for failures
7. **Every suggestion references the primary keyword** from Section 1 and **entities** from Section 2
8. **DB IDs on every section** for traceability
9. **FIND/REPLACE format** for all content and link changes — exact text, not descriptions
10. **Images use list format** — never tables
11. **QRG/ABCD condensed** — passing in one line, failing with specific fixes
12. **PageSpeed is SITE-WIDE only** — no per-page PageSpeed section
13. **Entity analysis drives rewrites** — Section 2 feeds into Sections 4-8
14. **Semantic triples drive structure** — Section 2B feeds into Sections 4, 6, 7, 8. Missing triples become specific content additions.
15. **GA4 is per-page, last 30 days** — compare to site average, flag if low
16. **HARD RULE (V9.3 April 6, 2026):** No placeholder text in shipped docs. Banned patterns: '[Exact sentence not provided]', '[Use OpenAI-generated...]', '[Add anchor in relevant...]', '[TBD]'. Hook #28 (no-placeholder-text) blocks delivery if any found.

---

# PART D: HOOKS & VALIDATION

**Pre-delivery (all must pass):**
1. pipeline-completeness
2. client-validation
3. pre-delivery (claims vs crawl)
4. audit-checklist
5. h1-brand-check
6. no-jargon-check
7. no-summary-tasks
8. placement-check
9. no-raw-tables
10. source-completeness
11. content-quality-check
12. sitemap-coverage
13. doc-data-coverage
14. pagerank-recs
15. linguistic-context-required
16. keyword-target-required

**Post-tool validators (run after each pipeline tool):**
- Checks row count > 0
- Validates data matches correct domain
- Checks values are realistic (not placeholder)
- Flags suspiciously identical values across pages
- Logs to `tool_validation_log` table

---

# PART E: CRITICAL RULES

## NO FABRICATION
If DB returns 0 rows → say "DATA NOT FOUND". Never invent numbers.

## URL MATCHING
Always try both with and without trailing slash.

## DATA STALENESS
- Crawl > 6 weeks old → re-crawl
- GSC/GA4 > 4 weeks → re-pull
- Schema/PageSpeed > 4 weeks → re-check
