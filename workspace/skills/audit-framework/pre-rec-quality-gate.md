# Pre-Recommendation Quality Gate

**MANDATORY: Run this checklist before writing ANY recommendation. No exceptions.**

Every recommendation we produce gets implemented by a human team member who spends real time on it. Wrong recs waste hours of human labor, erode trust, and can actively harm rankings. This gate exists because we've shipped bad recs multiple times by skipping verification steps that already existed in our skills.

---

## The Core Problem This Solves

We have good skills. We skip them under context pressure. This gate is the enforcement mechanism — a single checklist that forces us to stop and verify before every rec goes into a doc or DB.

**Rule: No recommendation enters the database or implementation doc without passing ALL applicable checks below.**

---

## GATE 1: Data Verification (Every Rec)

Before writing ANY recommendation, regardless of type:

- [ ] **Full crawl exists?** Was the site crawled with `--max-pages 0`? If not, flag ALL recs as LOW CONFIDENCE. (Lesson: Newport Beach orphan false positive from 60-page partial crawl)
- [ ] **Live page checked?** Fetch the actual live page (use SOAX proxy if blocked). Never write recs based solely on crawl data — pages change.
- [ ] **Redirect chain checked?** Before flagging canonical issues, check `redirect_chain` field. 301s are not canonical mismatches. (Lesson: [REDACTED_NAME] trucking page)
- [ ] **Data is in the DB?** All source data (crawl, rankings, GSC, GA4) must be in the database, not just JSON files. Verify with count queries.

---

## GATE 2: Category-Specific Checks

### H1 / Title Tag / Meta Description Recs
- [ ] **H1 = keyword-first, NO brand.** Brand goes in opening paragraph. Minimize Levenshtein distance to search query. (Lesson: 19 [REDACTED_NAME] H1s had brand prefix)
- [ ] **Competitive SERP check done?** Search the target keyword. Check top 3 organic competitors' H1, opening paragraph, H2 structure. Save to `clients/{client}-competitive-analysis.json`. Data over gut. (Lesson: Competitive analysis confirmed keyword-first H1 approach)
- [ ] **Title tags: does domain contain brand?** If not (e.g., [REDACTED_NAME].com doesn't say "Greenbaum"), KEEP brand in title tag after pipe for SERP CTR. If domain IS the brand, brand in title may be redundant.
- [ ] **Read `skills/semantic-seo/SKILL.md` H1 Hard Rules section** before writing.

### Content Rewrites (Opening Paragraphs, Section Rewrites, CTAs)
- [ ] **Read the "Never Freestyle" rule.** Always analyze the existing page voice/tone FIRST. Match sentence rhythm, punctuation style, reading level, formatting patterns.
- [ ] **No em dashes (—).** Use commas, periods, or rewrite. Check every sentence.
- [ ] **No AI-sounding patterns.** Read the rewrite out loud. If it sounds robotic, rewrite it. No "furthermore," "it's important to note," "in today's digital landscape," etc.
- [ ] **Keyword scan done?** Run `keyword_scan.py` on the page. Only recommend adding keywords that are actually MISSING. Don't stuff what's already there.
- [ ] **Anti-stuffing check:** No exact keyword phrase more than 2-3x per page. Primary keywords in title + H1 + opening para. Distribute secondary keywords across H2s. Target 2-5% density, never exceed. (Source: SEMrush + SE Ranking guidelines in MEMORY.md)
- [ ] **Brand triple in opening paragraph?** Every service/location page needs: "[Brand] is a [location] [service] [business type] that [action]." This is where brand entity lives — NOT in H1. (Lesson: [REDACTED_NAME] one-to-one entity assignment)
- [ ] **Read `skills/semantic-seo-audit/references/triple-rewrite-guide.md`** for opening paragraph template and body content triple injection patterns.

### Schema Recs
- [ ] **Extract existing schema FIRST.** Fetch live page, parse ALL `<script type="application/ld+json">` blocks, list every @type with key properties. (Lesson: Item 15 recommended duplicate Service + FAQPage schema that already existed)
- [ ] **Follow CORA skill Schema Audit Steps 1-4** (`skills/cora-seo-analysis/SKILL.md`, line 162+). Compare CORA recommendations against what already exists. Mark each as ALREADY HAVE / MISSING / PARTIAL.
- [ ] **Only recommend what's actually missing.** Duplicate schema types cause validation errors and confuse Google.
- [ ] **Generate ready-to-use JSON-LD** with actual business data from the page, not placeholder text.

### Internal Link Recs
- [ ] **PageRank data available?** Check the PageRank analysis for the page. Know which pages need equity and which are donating.
- [ ] **Exact sentence-level placement.** Never just "add a link to X." Always: FIND THIS TEXT → REPLACE WITH [linked version]. Crawl the live page to get current text.
- [ ] **Cross-reference with other recs.** If a CORA rec or content rewrite touches the same section, flag the conflict. Don't let one rec break another.
- [ ] **Verify target page exists.** Fetch the target URL. If it 404s or redirects, don't recommend linking to it.
- [ ] **UX/Visual Coherence Check (MANDATORY when 3+ links target same source page):**
  - Ask: "If someone implements ALL of these recs, will the page look natural?"
  - If 3+ link recs point FROM the same source page, CONSOLIDATE into ONE content block rec with contextual copy woven around the links. Do NOT generate individual "add a link to X" recs.
  - Hub/parent pages get a **services section rec** (one H2 + 2-3 paragraphs with links in natural flow), not individual link-per-line recs.
  - Screenshot or render-check the target page layout before writing placement recs. Imagine the final rendered page.
  - **Lesson (Mar 6, 2026):** 11 individual hub-to-service link recs on the OC hub page would have created 11 "learn more about..." lines. Consolidated into one services section with contextual copy instead.

### External Link Recs
- [ ] **Verify every URL resolves.** Fetch each recommended external link. Check for 200 status. (Lesson: ENERGY STAR link was 404)
- [ ] **Don't replace internal links.** If adding an external link to a section that has an internal link, add alongside — don't swap. Flag the conflict for [REDACTED_NAME]. (Lesson: EPA mold link replaced an existing internal link)
- [ ] **Use authoritative sources.** .gov, .edu, established industry sources. No random blogs.

### CORA Implementation Recs
- [ ] **Cross-reference against ALL other audit items.** CORA recs can conflict with PageRank, internal linking, and content recs. Check each:
  - Does this CORA rec add an external link? → Check if it replaces an internal link
  - Does this CORA rec change heading structure? → Check PageRank-driven internal linking recs
  - Does this CORA rec rewrite content? → Check if that section has anchor text from the PageRank audit
- [ ] **CORA usually supersedes, but NOT always.** When it would break high-value internal links or PageRank flow, flag it and ask [REDACTED_NAME].
- [ ] **Schema gate applies.** See Schema Recs section above.

### Cannibalization / Merge Recs
- [ ] **Gemini embeddings run?** Calculate pairwise cosine similarity on all pages. Use 0.85+ threshold for actionable merges.
- [ ] **Cross-reference AA rankings.** Do the similar pages rank for the same keywords? That's cannibalization. Do they rank for different keywords? Maybe they should stay separate.
- [ ] **Check page traffic before recommending merges.** Don't merge a page that gets significant traffic into another page without flagging it.

### Redirect Recs
- [ ] **CHECK IF REDIRECT ALREADY EXISTS.** Request the source URL with `allow_redirects=False`. If it already 301s/302s to the target, DO NOT create the rec. (Lesson Mar 6, 2026: Both OC redirect recs were already implemented before the audit — wasted implementation slots.)
- [ ] **Verify the page is actually broken/removed.** Don't recommend redirecting a live, functioning page unless it's intentional consolidation.
- [ ] **Check what links TO the redirected page.** Those inlinks will pass through the redirect — is that desirable?
- [ ] **Check redirect_chain** on both source and target pages.

---

## GATE 3: Writing Quality (Every Content Rec)

After drafting any content recommendation:

- [ ] **Read it out loud.** Does it sound like a human wrote it? If not, rewrite.
- [ ] **No em dashes.** Search for — in your output. Replace with commas, periods, or restructure.
- [ ] **No AI clichés.** No "In today's," "It's important to note," "Furthermore," "comprehensive," "cutting-edge," "leverage," "navigate the complexities."
- [ ] **Matches page voice?** Compare your rewrite against 3-4 existing paragraphs on the page. Match their sentence length, tone, vocabulary level.
- [ ] **Entity focus is clean?** Does the rec introduce entities that belong to a DIFFERENT page? (Lesson: [REDACTED_NAME] removed "crawl space contractor" from attic cleaning page because crawl space has its own page — good entity alignment)
- [ ] **FIND/REPLACE format?** Every content rec must have exact FIND THIS TEXT and REPLACE WITH THIS TEXT. No vague "rewrite the section about X."

---

## GATE 4: Cross-Reference & Conflict Check (Every Rec)

- [ ] **Does this rec conflict with another rec?** Check all pending recs for the same page. Two recs touching the same section = conflict. Resolve before adding.
- [ ] **Does this rec supersede an existing rec?** If so, mark the old one as `superseded` in the DB with a note pointing to the new rec.
- [ ] **DB ID assigned?** Every rec must have a DB ID before going into an implementation doc. Format: "### #[DB_ID]: [Title]"
- [ ] **Implementation doc updated?** If the rec changes something already in a published implementation doc, flag that the doc needs updating.

---

## GATE 5: Final Sanity Check

Before submitting the rec to [REDACTED_NAME] or adding to an implementation doc:

- [ ] **Would I bet $100 this is correct?** If not, what's the uncertainty? Flag it.
- [ ] **Is this the simplest version?** Don't over-engineer. If the fix is "add 2 words to the H1," say that. Don't wrap it in a 500-word explanation.
- [ ] **Does [REDACTED_NAME] need to approve this before implementation?** Content changes, schema changes, page merges = YES. Fixing a typo in a meta description = probably not, but still document it.

---

## When a Gate Fails

If ANY check fails:
1. **STOP.** Do not write the rec.
2. **Fix the gap.** Run the missing analysis, fetch the live page, check the data.
3. **Re-run the gate.** All checks must pass.
4. **If you can't fix it** (e.g., need CORA data that doesn't exist), flag it to [REDACTED_NAME]: "I can't verify X because Y. Want me to proceed with a caveat, or wait?"

---

## Quick Reference: Which Skill to Read

| Rec Category | Read FIRST | Key Section |
|---|---|---|
| H1 / Title / Meta | `skills/semantic-seo/SKILL.md` | H1 Hard Rules |
| Opening paragraph | `skills/semantic-seo-audit/references/triple-rewrite-guide.md` | Opening Paragraph Template |
| Content rewrite | Memory 2026-02-26 "Never Freestyle" + page voice analysis | Match live page tone |
| Schema | `skills/cora-seo-analysis/SKILL.md` | Schema Audit Steps 1-4 (line 162+) |
| Internal links | `skills/pagerank-power-series/SKILL.md` + live page crawl | Exact sentence placement |
| External links | Verify URLs resolve (fetch each one) | 200 status required |
| CORA items | `skills/cora-seo-analysis/SKILL.md` + cross-ref other recs | Full CORA process |
| Cannibalization | `skills/page-consolidation-analyzer/` | Gemini embeddings, 0.85+ threshold |
| E-E-A-T / QRG | `skills/content-auditing-qrg/SKILL.md` | E-E-A-T scoring framework |
| Keyword targeting | `skills/seo-crawler/keyword_scan.py` | Scan before recommending |

---

## Lessons That Created This Gate

Every check above exists because we shipped a bad rec. Here's the damage report:

1. **19 wrong H1s** ([REDACTED_NAME]) — brand in H1, should have been keyword-first. Hours of rework.
2. **Duplicate schema rec** ([REDACTED_NAME] Item 15) — recommended Service + FAQPage that already existed. Would have caused validation errors.
3. **404 external link** ([REDACTED_NAME] Item 12) — ENERGY STAR URL was broken. [REDACTED_NAME] caught it on the page.
4. **False orphan page** ([REDACTED_NAME] Newport Beach) — partial crawl missed the inlink. Wasted a rec slot.
5. **Canonical vs redirect confusion** ([REDACTED_NAME] trucking) — 301 redirect flagged as canonical mismatch.
6. **Em dashes in content** ([REDACTED_NAME] paragraph rewrite) — doesn't match page voice, AI tell.
7. **Internal link replaced by external link** ([REDACTED_NAME] Item 12) — EPA link swapped out an existing internal link.
8. **"Company contractor" awkward phrasing** ([REDACTED_NAME] Item 14) — freestyled content instead of reading it out loud.
9. **Crawl space mention on attic page** ([REDACTED_NAME] Item 14) — introduced entity from a different page's topic.
10. **Content recs without keyword scan** — recommended keywords that were already present. Stuffing risk.

Each of these cost real time — [REDACTED_NAME]'s time reviewing, team time implementing wrong things, our time redoing. This gate is the tax we pay upfront to avoid the much larger cost downstream.
