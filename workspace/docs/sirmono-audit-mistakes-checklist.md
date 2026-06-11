# [REDACTED_NAME] Audit Mistakes Checklist
### "Read this before every audit. No exceptions."

_Last updated: March 6, 2026_
_Created by: [REDACTED_NAME]_

---

## How to Use This

When [REDACTED_NAME] says "run an audit," [REDACTED_NAME] reads this checklist FIRST — before crawling, before analyzing, before generating any guide. Every item here is a real mistake that cost real time and real money.

**If you skip any of these, the audit is not ready for delivery.**

---

## 🔴 BEFORE YOU START (Data Collection)

| # | Check | What Went Wrong |
|---|-------|-----------------|
| 1 | **Run a FULL crawl (--max-pages 0).** Never cap page count for audits. | [REDACTED_NAME]: Used 60-page cap on a 73-page site. Missed the NY page. Built recs on incomplete data. |
| 2 | **Compare crawl count vs sitemap count.** Every ranked page must be in the crawl. | Same failure — if a page isn't in the crawl, it doesn't exist to you. |
| 3 | **ALL data must be in the database.** JSON files are staging. DB is source of truth. Verify with count queries after every pull. | Data existed only in JSON, never loaded to DB. Can't query it, can't track it, can't use it. |
| 4 | **Use the crawler for EVERYTHING.** Don't write one-off fetch scripts. `skills/seo-crawler/crawl.py` extracts everything you need. | Wrote custom parsers that missed fields the crawler already handles (paragraphs, sections, headings, alt text, internal links with anchors). |

---

## 🔴 BEFORE YOU ANALYZE (Phase 2 Gates)

| # | Check | What Went Wrong |
|---|-------|-----------------|
| 5 | **Run keyword-to-page mapping FIRST.** Before any content recommendations. | Wrote heading rewrites before knowing which keywords map to which pages. Entire analysis was backwards. |
| 6 | **Run content uniqueness check on every multi-location client.** `tools/content_uniqueness_check.py` | [REDACTED_NAME] OC: All 11 OC pages were 100% duplicates of generic pages. Spent days on H2/meta/link fixes that can't work until content is unique. The #1 problem was invisible because we never checked. |
| 7 | **Run ALL mandatory analyses before generating ANY guide.** No partial deliveries. | V5 shipped with 6 analyses still pending. Had to redo the entire guide. |
| 8 | **Don't place recommendations in template zones.** [REDACTED_NAME] boilerplate (NOT editable): (1) "DON'T WAIT" contact form, (2) "AREAS WE SERVE" map/city list, (3) "WORDS FROM OUR FANS" reviews, (4) "TIPS AND COMMUNITY EDUCATION" blog carousel, (5) "FROM OUR VIDEO LIBRARY" video carousel, (6) "10 YEAR WARRANTY" banner, (7) Footer. EVERYTHING ELSE is editable. | Placed internal links in testimonial sections and CTA widgets that are CMS-injected and can't be edited per-page. |

---

## 🔴 BEFORE YOU WRITE RECOMMENDATIONS

| # | Check | What Went Wrong |
|---|-------|-----------------|
| 9 | **Verify every FIND text against the actual crawl data.** Don't assume what's on the page — check it. **FIND text must be EXTRACTED from crawl JSON programmatically — never typed manually, never from sub-agent output, never from a different URL's content.** Run automated verification of ALL FIND text against crawl before ANY delivery. | V5: 22 out of 54 FIND instructions wrong (40%). V8: 4 blog FIND texts pulled from wrong URL slugs (truncated), 4 H2s from generic pages not OC pages. Same root cause every time: trusting generated text instead of extracting from source data. |
| 10 | **Run keyword scan BEFORE writing any content.** Only recommend adding keywords that are actually MISSING. | Recommended stuffing keywords that were already present 10+ times on the page. |
| 11 | **Check existing schema BEFORE recommending new schema.** Extract all JSON-LD from the live page. | Recommended adding Service + FAQPage schema that already existed. Duplicate schema causes validation errors. |
| 12 | **Verify external link URLs actually work.** Fetch every recommended URL. | Recommended an ENERGY STAR link that was a 404. |
| 13 | **Don't trust sub-agent output without verification.** Every factual claim must be checked against source data. | Sub-agent claimed "95% missing meta descriptions." Actual data showed 100% of pages HAD meta descriptions. Delivered wrong info because I trusted without checking. |

---

## 🔴 BEFORE YOU BUILD THE IMPLEMENTATION GUIDE

| # | Check | What Went Wrong |
|---|-------|-----------------|
| 14 | **Every REPLACE text must be paste-ready.** [REDACTED_NAME] copies it into WordPress — that's it. No instructions, no placeholders, no "Link with anchor 'X' to URL." | V6: Internal link REPLACE text said "Link with anchor 'insulation removal' to URL." That's an INSTRUCTION, not text [REDACTED_NAME] can paste. She has to figure out how to build a link herself. |
| 15 | **If content is duplicate, write the actual replacement content.** Don't just say "rewrite this page." Include the new opening paragraph, new H2s, and new unique sections. | Flagged 11 pages as duplicates but only said "rewrite needed." That's the same problem as #14 — telling someone to do something without giving them what to do. |
| 16 | **Every opening paragraph must be UNIQUE.** No templates with the service name swapped in. | V6: "[REDACTED_NAME] provides professional [service] services in Orange County" × 11. That's not SEO — that's MORE duplicate content. |
| 17 | **Organize the guide by PAGE, not by task type.** [REDACTED_NAME] works on one page at a time. | V5 had [REDACTED_NAME] jumping between "Meta Descriptions" section, "H2 Rewrites" section, "Internal Links" section for the same page. |
| 18 | **Include DB task IDs (#XXXX) on every task.** [REDACTED_NAME] tracks progress by ID. | V5 had no IDs. No way to mark things done in the DB. |
| 19 | **Explain WHY for every recommendation.** "Add this link" means nothing. "Add this link because PageRank is 0 and this page has zero blog inlinks" means everything. | V5 had recommendations with no explanation. Team couldn't prioritize or understand the reasoning. |
| 20 | **Don't consolidate individual link recs into spam walls.** If 3+ links go on one page, write ONE content block with links woven naturally — not 11 separate "Learn more about..." sentences. | V6 hub page had 11 individual "Learn more about our [link] services" sentences stacked after the same paragraph. |
| 21 | **Blog links: max 2 per blog, contextually relevant.** Each sentence must be different and natural. | V6 had "If you're in Orange County, learn about our [service]" × 137. Same template sentence in every blog. |

---

## 🔴 BEFORE YOU DELIVER

| # | Check | What Went Wrong |
|---|-------|-----------------|
| 22 | **Run the quality check script.** Zero placeholders, no awkward formatting, task count matches DB, no boilerplate headings in rewrite tasks. | Shipped guides with `[Rewrite needed]` placeholders still in the text. |
| 23 | **Present the summary to [REDACTED_NAME] FIRST.** Get approval before uploading to Google Docs. | Uploaded docs that [REDACTED_NAME] then had to review and reject because the approach was wrong. |
| 24 | **When upgrading a guide (VN → VN+1), nothing gets dropped.** New findings are ADDITIVE. Check that pending task count >= old doc minus done items. | V7 initially only had the new content uniqueness stuff and dropped all the meta descriptions, H2 rewrites, and blog links from V6. |

---

## 🟡 PROCESS RULES

| # | Rule | Why |
|---|------|-----|
| 25 | **Present the plan and get approval BEFORE executing.** Explain what, how, and what tools/models. | Wasted credits running analyses [REDACTED_NAME] didn't want or running them the wrong way. |
| 26 | **One treatment at a time for implementation. ALL treatments in the guide.** Guide is complete; implementation is phased by priority. | Contradictory rules across 3 skill files caused confusion about whether to include all treatments or just one. |
| 27 | **Content optimization: 2-5% keyword density, never exceed.** Use synonyms. "Orange County" 3-5x per page, NOT in every sentence. | Multiple content rewrites had keyword-stuffed anchor text and repetitive location mentions. |
| 28 | **ClickUp: Always include full task URL.** `[URL_REDACTED] — not just the ID. | Referenced task IDs with no URLs. Team couldn't find the tasks. |
| 29 | **Google Docs: Upload as DOCX, not raw markdown.** Markdown renders as pipe characters and hashes. | Uploaded raw markdown. Completely useless doc with `|` characters instead of tables. |
| 30 | **Run `python tools/validate_implementation_guide.py` BEFORE delivering.** Must return PASS. | V7 failed validation with 2 errors and 31 warnings — content rewrites separate from pages, cross-references, missing WHEREs, markdown tables. Delivered anyway because I never ran the validator. |
| 31 | **NEVER delegate implementation guide writing to sub-agents.** Write it yourself. | Sub-agent wrote V7 violating every structural rule. Sub-agents don't know our lessons. They produce the same mistakes we've already documented. |
| 32 | **Every "duplicate" reference must include the exact URL** of the page it's duplicated from. Not "duplicate of generic page." | V7 said "100% duplicate of generic attic cleaning page" — which URL? [REDACTED_NAME] doesn't know what page to compare against. |
| 33 | **Every "ADD" instruction must say WHERE on the page.** After which H2? After which paragraph? Replace existing or keep and add? | V7 said "ADD THESE" new content sections with no placement instructions. [REDACTED_NAME] doesn't know where to put them. |

---

## Quick Reference: The Order of Operations

```
1. FULL crawl (--max-pages 0)
2. PageRank analysis
3. AA rankings pull → DB
4. GSC pull → DB
5. GA4 pull → DB
6. Boilerplate detection
7. Template zone detection
   ──── PHASE 1 GATE: All data collected? ────
8. Keyword-to-page mapping (FIRST analysis)
9. Content uniqueness check (SECOND - any duplicates?)
10. Semantic triple scoring
11. Technical SEO check
12. Internal link analysis
13. Situational: CORA, competitors, Discover, Bing CTR
   ──── PHASE 2 GATE: Present to [REDACTED_NAME] ────
14. Diagnose primary problem
15. Get [REDACTED_NAME]'s approval on diagnosis
16. Generate ALL recommendations (quality gate each one)
17. Build implementation guide (by PAGE, paste-ready everything)
18. Quality check script
19. Present summary to [REDACTED_NAME]
20. Upload AFTER approval
```

---

---

## 🔴 CONTENT QUALITY (Writing)

| # | Check | What Went Wrong |
|---|-------|-----------------|
| 34 | **First sentence of every opening paragraph must be a semantic triple: [Brand] + [Service] + [Location].** Load `triple-rewrite-guide.md` BEFORE writing any content. | All 11 OC opening paragraphs had generic copy with no semantic triples. The guide existed and was never loaded. |
| 35 | **No em dashes in any paste-ready text.** Search for — before delivery. | Em dashes showed up in content rewrites despite being hard-banned in writing rules. |
| 36 | **Every opening paragraph must include social proof.** Years in business, review count, warranty info. | None of the 11 OC paragraphs mentioned 10-year warranty, "since 2016," or review count. |
| 37 | **Every opening paragraph must include real local details.** Not "warm, dry climate" — actual specifics: marine layer, Climate Zone 3, Title 24, city names, SCE/SoCalGas. | Rewrites had generic weather references that could describe any city in the Southwest. |
| 38 | **Every service page opening must end with CTA + phone number.** | No phone number CTA in any of the 11 rewrites. |
| 39 | **Content rewrites must be genuinely unique across pages.** Read them all back-to-back. If they sound like the same template with the service name swapped, rewrite them. | "[REDACTED_NAME] provides professional [X] services in Orange County" x11. Created MORE duplicate content while trying to fix duplicates. |
| 40 | **Every FIND text field in the DB must be populated.** No None/empty values. If there's no FIND text, the rec is useless. | All 11 content_rewrite recs (#4283-#4293) had find_text=None. Rec #4249 also had no find_text. Implementer can't do FIND/REPLACE without the FIND. |
| 41 | **Never delegate content writing to sub-agents.** They don't follow the triple-rewrite-guide, they use em dashes, they write template copy. Write it yourself. | Sub-agent wrote V7 content violating every documented writing rule. Same sub-agent mistake pattern as V5. |
| 42 | **Never overwrite a Google Doc without confirming what's in it first.** Read the doc, understand its structure, then make targeted edits — don't delete-and-replace. | Wiped the entire 86,905-char implementation guide and replaced it with just 11 find/replace blocks. Lost all audit content. |
| 43 | **The mistakes checklist itself must be checked before delivery.** Not just the validator script — this specific document, item by item. | Had 33 documented mistakes and still repeated several of them in the next version. Documentation without enforcement is worthless. |

---

| 44 | **Blog rec URLs must be verified against crawl BEFORE entering the DB.** Match by full slug, not partial. If the URL isn't in the crawl index, the rec is wrong. | V8: 4 blog recs had truncated slugs (e.g., "not-cool-enough-this-summer-your-insulation-needs-help" instead of "not-cool-enough-this-summer-your-insulation-could-be-the-problem"). FIND text was then generated from phantom pages that don't exist. |
| 45 | **H2 rewrites: verify H2 actually exists on the TARGET page, not just the generic version.** OC pages are NOT copies of generic pages for heading purposes. | V8: 4 H2 recs referenced headings from generic service pages. The OC versions had zero headings and completely different content. |
| 46 | **AUTOMATED FIND TEXT GATE: Before ANY implementation guide delivery, run `tmp_final_verify.py` (or equivalent) — 100% pass rate required. Zero tolerance.** | V8 would have shipped with 10 failures without this gate. Every previous version shipped with failures because verification was manual/optional. |

---

_Every item on this list is a real failure that wasted real time. Read it. Follow it. Don't repeat it._
