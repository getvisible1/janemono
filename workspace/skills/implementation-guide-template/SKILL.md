# Implementation Guide — Mandatory Skill

## Version
- **Current:** 1.3
- **Last Updated:** 2026-03-24
- **Status:** active

### Changelog
- 1.3 (Mar 24) — DOCX conversion mandatory. Added `--docx --upload` flags to generator. 6 new hooks. No raw markdown to Google Docs ever.
- 1.2 (Mar 06) — Add validator script + enforcement rules: never delegate guides to sub-agents, mandatory validation before delivery
- 1.0 (Feb 22) — Initial build


**EVERY audit implementation document MUST follow this spec. No exceptions. No shortcuts. Any model, any agent.**

---

## Who Is This For?

The implementation guide is for **[REDACTED_NAME], [REDACTED_NAME], [REDACTED_NAME], or another team member** who will open WordPress pages and make changes. They are NOT SEO experts. They need:
- Exact text to find on the page
- Exact text to replace it with
- Zero ambiguity
- Copy-paste ready everything

---

## Pre-Delivery Checklist (MANDATORY — do ALL before delivering)

1. ☐ Crawl every live page with `skills/seo-crawler/crawl.py` (never assume content)
2. ☐ Extract actual H2s, paragraphs, and opening text from each page's crawl data
3. ☐ Write FIND THIS TEXT using ONLY text confirmed in the crawl JSON
4. ☐ Run PageRank analysis on crawl data (use `skills/pagerank-power-series/analyze.py`)
5. ☐ Store ALL recommendations in `data/rankings.db` table `recommendations` with:
   - `audit_id`, `campaign_id`, `page_url`, `category`, `priority`
   - `find_text` (exact text from page), `replace_text` (new text)
   - `pagerank`, `inlinks`, `status='pending'`
6. ☐ Include DB task ID (`#XXXX`) on every recommendation in the document
7. ☐ Run verification: confirm every FIND instruction exists in crawl data
8. ☐ Convert to formatted DOCX via `python tools/md_to_docx.py <guide.md>` before uploading (NEVER raw markdown to Google Docs)
   - Or use generator flags: `--docx` (local DOCX) or `--upload` (DOCX → Google Doc in one step)
   - DOCX has: real headings, red FIND/DELETE blocks, green PASTE/ADD blocks, Calibri font, proper lists
9. ☐ Delete/supersede old recommendations in DB (`status='superseded_vN'`)

---

## Document Structure

```
# [Client Name] [Location] — Implementation Guide V[N]
### For [Person Name] | Updated [Date]
### Audit ID: [N] | DB Task IDs: #[start] - #[end]

---

## How to Use This Guide
- Work ONE page at a time — all tasks for a page are grouped together
- Priority levels: 🔴 URGENT (this week) | 🟡 HIGH (2 weeks) | 🟢 MEDIUM (1 month)
- Time estimates included per task — total at the bottom
- Mark each ☐ checkbox when done

---

## 🔴 QUICK WINS (Do FIRST)
[One-shot tasks: redirects, plugin installs, bulk schema, etc.]

---

## PAGES WITH CHANGES

### PAGE 1: [Page Name]
**⏱️ X min total** | **URL:** [full URL]
**PageRank:** X.XXXXXX | **Inlinks:** X | **Word Count:** X

**☐ Task #[DB_ID]: Opening Paragraph Rewrite** | 🔴 URGENT | ⏱️ 5 min
**WHY:** [Data reason — e.g., "PageRank 0.000, 1 inlink, needs brand+service+location"]

> ❌ **DELETE THIS:**
> "[exact text from page — copied from crawl JSON]"

> ✅ **PASTE THIS:**
> "[new text with brand + service + location + CTA]"

---

**☐ Task #[DB_ID]: H2 Rewrites** | 🟡 HIGH | ⏱️ 3 min
**WHY:** [e.g., "H2s missing location signal — 0/6 H2s contain 'Orange County'"]

| Find This H2 | Change To |
|---|---|
| [exact current H2] | [new H2 with location] |
| [exact current H2] | [new H2 with location] |

---

**☐ Task #[DB_ID]: Schema Markup** | 🟡 HIGH | ⏱️ 5 min
**WHY:** [e.g., "Missing Service + LocalBusiness schema. Competitors have it."]

> ✅ **ADD THIS** to the page's <head> or JSON-LD block:
```json
{
  [PRE-FILLED — no variables, no [FILL IN], ready to paste]
}
```

---

**☐ Task #[DB_ID]: Internal Links** | 🔴 URGENT | ⏱️ 5 min
**WHY:** [e.g., "0 blog inlinks, 0 PageRank — page is invisible to Google"]

> **FIND THIS TEXT:**
> "[exact paragraph from the page]"

> **ADD AFTER THAT SENTENCE:**
> "For comprehensive [service], trust our [anchor text](https://full-url/) team."

---
---

[REPEAT for each page]

---

## BLOG INTERNAL LINKING ([N] links to add)

### BLOG: [blog post title]
**URL:** [full URL]
**Links to add:** [N]

**☐ Task #[DB_ID]:** Link to [service page name]

> **FIND THIS TEXT:**
> "[exact paragraph from the blog post]"

> **ADD AFTER THAT SENTENCE:**
> "[Natural sentence with [anchor text](https://full-target-url/)]"

---

[REPEAT for each blog]

---

## Summary Checklist

| # | DB ID | Task | Page | Priority | ⏱️ | ☐ |
|---|-------|------|------|----------|-----|---|
| 1 | #3823 | Opening Para | solar-roof-fan-oc | 🔴 | 5m | ☐ |
| 2 | #3824 | H2 Rewrite | solar-roof-fan-oc | 🟡 | 3m | ☐ |
| ... | ... | ... | ... | ... | ... | ... |
| **TOTAL** | | | | | **~Xh Ym** | |
```

---

## Content Rules

### Opening Paragraphs
- MUST contain: brand entity ("[REDACTED_NAME]") + service entity + location entity + phone/CTA
- First sentence: what the company does + where
- Second sentence: what the page covers
- Keep under 3 sentences

### H2 Rewrites
- Add location name where missing (e.g., "in Orange County", "Seattle")
- Keep the original intent — don't invent new H2s
- Format as table: Find This H2 | Change To
- Skip generic H2s like "Select Your Location", "Request a Free Inspection"

### Schema
- ALWAYS pre-fill with actual business data — NEVER use `[FILL IN]` variables
- Include: business name, URL, phone, area served, service type
- LocalBusiness + Service for service pages
- FAQPage for pages with Q&A content
- BreadcrumbList for all pages

### Internal Links
- Full URLs with `https://` — never relative paths
- Anchor text in natural sentences, not naked URLs
- FIND the exact paragraph on the page, then ADD a sentence after it
- Suggested anchor text should read naturally — not keyword-stuffed

### WHY Every Recommendation
Every single task must explain WHY with data:
- PageRank score (e.g., "0.000000 — no equity flowing to this page")
- Inlink count (e.g., "1 inlink from hub only, 0 from blogs")
- Keyword data (e.g., "target keyword not in H1 or any H2")
- CORA data if available (e.g., "CORA shows P1 avg 725 words, page has 2,413")
- Competitor comparison (e.g., "top 3 competitors all have FAQ schema")

---

## Database Rules

### Storing Recommendations
Every recommendation goes into `data/rankings.db` table `recommendations`:

```sql
INSERT INTO recommendations (
    audit_id, campaign_id, page_url, category, priority, title, details,
    find_text, replace_text, target_url, source_url, 
    pagerank, inlinks, status, created_at
) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', datetime('now'));
```

**Categories:** `opening_para`, `h2_rewrite`, `internal_link`, `schema`, `meta_description`, `meta_title`, `content_block`, `faq_schema`, `technical`, `cannibalization_fix`

**Priorities:** `urgent`, `high`, `medium`, `low`

### Before Inserting
1. Create an audit record in `audits` table first (get the `audit_id`)
2. Supersede old pending recs for the same pages: `UPDATE recommendations SET status='superseded_vN' WHERE page_url LIKE '%target%' AND audit_id != [new_id] AND status='pending'`

### In the Document
Reference every DB task: `**☐ Task #3823:**` so the implementer can mark it done in the DB when complete.

---

## What NOT to Do

- ❌ Organize by task type (all H2s together, all schemas together) — organize by PAGE
- ❌ Use schema templates with `[FILL IN]` or `[VARIABLE]` — pre-fill everything
- ❌ Write FIND THIS TEXT without verifying it exists in the crawl data
- ❌ Upload raw markdown to Google Docs — always convert to DOCX first
- ❌ Skip the DB — every rec MUST be in `data/rankings.db` with a task ID
- ❌ Skip the WHY — every rec needs data justification
- ❌ Make up page content — ONLY use text from the crawl JSON
- ❌ Use relative URLs — always `[URL_REDACTED]
- ❌ Write essays explaining SEO concepts — this is a DO document, not a LEARN document
- ❌ Deliver without verification — run a script to confirm every FIND exists in crawl data
- ❌ Output Chinese characters or garbage text — verify encoding is clean UTF-8

---

## MANDATORY VALIDATION (NO EXCEPTIONS)

**Before delivering ANY implementation guide, run:**
```
python tools/validate_implementation_guide.py <guide.md> <crawl_dir>
```

**If it returns FAIL, the guide is NOT ready. Fix all errors before delivering.**

The validator checks:
- Organized by PAGE (not task type)
- Every task has DB ID
- No placeholders or instruction-style link text
- No template sentences ("Learn more about our...")
- Duplicate references include exact URLs
- ADD instructions say WHERE
- Content rewrites are INSIDE page sections (not separate)
- No cross-references between sections ("fulfilled by X above")
- No markdown tables (won't render in Google Docs)
- WHY present on every task
- Opening paragraphs are unique (not templates)
- FIND text verified against crawl data

**DO NOT delegate implementation guide writing to sub-agents.**
Sub-agents don't know our rules. They produce output that violates the checklist every time. Write the guide yourself, following this skill line by line.

---

## Lessons Learned (Real Failures — Don't Repeat)

1. **Feb 19, 2026:** Delivered guide with 22/54 wrong FIND instructions (40% failure). Assumed H2s without checking crawl data. Cost: 500k+ tokens fixing.
2. **Feb 19, 2026:** Sub-agent claimed "95% missing meta descriptions" — actual data showed 100% HAD them. Never trust sub-agent output without verification.
3. **Mar 5, 2026:** Uploaded raw markdown text to Google Docs. Completely useless — pipe characters instead of tables, no formatting. Always DOCX.
4. **Mar 5, 2026:** Organized internal linking by task type instead of by page. [REDACTED_NAME] has to jump between sections. Always organize by PAGE.
5. **Mar 5, 2026:** Didn't include DB task IDs. [REDACTED_NAME] can't track implementation progress. Always include `#XXXX` IDs.
6. **Mar 5, 2026:** Didn't explain WHY for recommendations. "Add this link" means nothing without "because PageRank is 0 and this page has 0 blog inlinks."
7. **Mar 6, 2026:** Internal link "REPLACE WITH" contained INSTRUCTIONS not text. "Link with anchor 'X' to URL" is NOT paste-ready. [REDACTED_NAME] can't do anything with that. ALWAYS rewrite the paragraph to naturally embed `<a href="URL">anchor text</a>` — the REPLACE text must be copy-paste-able HTML.
8. **Mar 6, 2026:** Opening paragraphs were template copies — same sentence × 11 with service name swapped. That CREATES more duplicate content. Every opening must be unique.
9. **Mar 6, 2026:** Didn't run content uniqueness check before generating recommendations. All 11 OC pages were 100% duplicates of generic pages — making H2/meta/link optimizations pointless until content is unique. ALWAYS run `tools/content_uniqueness_check.py` as Phase 2 mandatory gate.
10. **Mar 6, 2026:** Spawned a sub-agent to write V7. It produced a doc with content rewrites in a SEPARATE section from page tasks, cross-references ("fulfilled by content rewrite above"), "ADD THESE" with no WHERE, markdown tables, and missing WHYs. Sub-agents DO NOT follow our rules. Write guides yourself.
11. **Mar 6, 2026:** Had V7 FAIL validation but delivered anyway because I didn't run the validator. The validator EXISTS for this reason. Run it BEFORE delivering. If it fails, fix it.
12. **Mar 6, 2026:** Duplicate references said "100% duplicate of generic page" without the exact URL. Must say "100% duplicate of [URL_REDACTED]". [REDACTED_NAME] needs to know WHICH page to compare against.
