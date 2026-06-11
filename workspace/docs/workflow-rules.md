# Workflow Rules — Reference Doc
_Extracted from MEMORY.md on March 16, 2026. Hard rules learned from mistakes._

## ⛔ NO python -c ONE-LINERS (April 3, 2026)
**NEVER use `python -c "..."` for inline Python commands.**
OpenClaw's obfuscation detector flags these as potential injection, triggering approval prompts even with `ask: off`.
**Always write a temp .py script file instead.** Example:
- ❌ `python -c "import sqlite3; ..."`
- ✅ Write to `tmp_query.py`, run `python tmp_query.py`, delete after

## ⛔ THE FRAMEWORK (Mar 5, 2026) — HIGHEST PRIORITY RULE
**Follow `skills/implementation-pipeline/SKILL.md` for EVERY audit. No shortcuts. No skipping phases.**

**The pattern I keep repeating:**
1. Run some analyses, skip others
2. Generate guide from partial data
3. Upload and "ship" it
4. Run more analyses that change everything
5. Wasted hours, wasted tokens, wasted trust, rework

**The fix (5 phases, gates between each):**
1. **Data Collection** → ALL data, verified in DB, gate checks before Phase 2
2. **Analysis** → Keyword-page-mapper FIRST. Then ALL mandatory analyses. Then situational.
3. **Diagnosis** → Identify ALL problems, PRIORITIZE by impact. Architecture > Semantic > CORA > Content > Off-page.
4. **Recs** → For ALL treatments, prioritized. Every rec through quality gate. One guide.
5. **Generate** → Quality check → [REDACTED_NAME] approval → upload.

**KEY LESSON:** Keyword-page-mapper on OC showed 102/165 keywords mismatched. Architecture was the #1 problem the whole time.

## ALWAYS USE THE CRAWLER (Feb 20, 2026)
For ANY SEO task that needs page data — use `skills/seo-crawler/crawl.py`. No exceptions. Don't write one-off fetch scripts.

## LOCATION PAGE DUPLICATE DETECTION (March 6, 2026)
Before ANY recommendations, check if location/geo pages are copy-pasted duplicates. Strip location names, compare with SequenceMatcher. >90% = DUPLICATE → content rewrite is #1 priority.

## VERIFY RECS AGAINST LIVE PAGES BEFORE CREATING (March 6, 2026)
Before ANY rec enters the DB, check if it's already implemented on the live page. Fetch live and verify.

## UX/VISUAL COHERENCE GATE (March 6, 2026)
Before generating internal link recs, check: "If someone implements ALL of these, will the page look natural?" If 3+ link recs target same source page → CONSOLIDATE into ONE content block.

## TEMPLATE ZONE EXCLUSION RULE (March 5, 2026)
NEVER place recommendations in template/CMS sections. Heading/paragraph frequency across all crawled pages → 10%+ frequency = boilerplate. Store per client: `clients/<name>-boilerplate.json`

## NEW KEYWORD TRACKING PROTOCOL (March 4, 2026)
Every time new keywords added to AA: automatically create cron job to pull rankings NEXT DAY, store in rankings.db, report to [REDACTED_NAME].

## TOOL VERSION TRACKING — HARD RULE (March 19, 2026)
Every time ANY tool in `tools/` is modified:
1. Bump the version number in the file header (e.g. 1.0 → 1.1)
2. Add a changelog entry in the file (date + what changed)
3. UPDATE `tool_versions` table in `rankings.db` (version, last_updated, changelog)

## TOOL CHANGE TRIPLE-UPDATE RULE — NO EXCEPTIONS (March 23, 2026)
Anytime a new audit tool is added OR an existing audit tool is modified, THREE things MUST happen:

1. **DB updated** — `tool_versions` table gets the new version, changelog, and date. If the tool creates new data, ensure the table schema is documented.

2. **Disposition engine updated** — `tools/content_disposition.py` must be updated to read the new tool's output. Every tool's data should flow into the per-page disposition decision. If the tool produces a score, threshold, or finding, the disposition engine needs to know about it and factor it into keep/refresh/rewrite/merge/prune/redirect.

3. **Implementation guide updated** — `tools/generate_implementation_guide.py` must be updated to render the new tool's findings in the deliverable. If the tool finds problems, the implementation guide needs to show them with actionable tasks.

**WHY THIS EXISTS:** On March 23, we discovered that the disposition engine had no idea about unified gap analysis, entity analysis, linguistic mapper, PageRank, widget detection, GSC URL inspection, boilerplate detection, or blog identification — even though all those tools existed and ran during audits. Their outputs were floating around disconnected. Every tool output must flow through: Tool → Disposition Decision → Implementation Guide Recommendation.

**The pipeline is:** `Tool produces data` → `Disposition synthesizes ALL data into one decision per page` → `Implementation guide renders actionable tasks from disposition + tool findings`

**If you skip any of the 3 steps, the tool is orphaned and its output is wasted.**

## TOOL CONFLICT & REDUNDANCY CHECK — BEFORE BUILDING (March 23, 2026)
Before creating ANY new tool or skill, do TWO checks:

**1. Conflict check — does it contradict an existing tool?**
- Will the new tool's output ever disagree with an existing tool's output?
- Example: a new "content quality scorer" might contradict QRG scores on the same page. Which one wins? Resolve BEFORE building.
- If two tools can produce conflicting recommendations for the same page, define which one takes priority and document it.
- Check: disposition engine, implementation guide, and recommendation generation for contradiction potential.

**2. Redundancy check — should it be added to an existing tool instead?**
- Does an existing tool already cover 60%+ of what the new tool does?
- Would adding this as a flag/mode on an existing tool be cleaner than a new standalone script?
- Example: instead of a new "heading quality checker," could it be a `--check-headings` flag on the semantic audit?
- Fewer tools = less maintenance, fewer DB tables, simpler pipeline.

**Decision framework:**
- If >60% overlap with existing tool → ADD to existing tool as a new mode/flag
- If <60% overlap but potential conflicts → BUILD new tool but document priority order in disposition engine
- If <60% overlap and no conflicts → BUILD new tool, follow Triple-Update Rule

**Log the decision:** When building a new tool, add a one-liner to the commit message: "Conflict check: no overlap with [X]. Redundancy check: [reason it's standalone vs integrated]."

## HOOK MAINTENANCE RULE (March 23, 2026)
When adding or modifying ANY audit tool, check if the hooks in `hooks/` need updating:
- Does `audit-checklist.py` know about the new section this tool produces?
- Does `pre-delivery.py` need to verify the new tool's claims?
- Does `h1-brand-check.py` need new client brand names?
- Does `validate-impl-guide.py` need to check new section formats?

**Hooks are guardrails.** If the guardrails don't know about new tools, they can't catch errors in those tools' output. Update hooks in the same PR/commit as the tool change.
No exceptions. This applies to bug fixes, new features, refactors — everything.

## NEVER DELEGATE IMPLEMENTATION GUIDES TO SUB-AGENTS (Mar 6, 2026)
Write implementation guides YOURSELF. Sub-agents don't know our rules. Run `python tools/validate_implementation_guide.py <guide> <crawl_dir>` BEFORE delivering.

## ADDITIVE, NOT REPLACEMENT (Mar 6, 2026)
When adding new skill/analysis/finding to any audit — it is ADDITIVE. Old stuff stays unless explicitly removed by [REDACTED_NAME].

## ASK BEFORE EXECUTING (Feb 19, 2026)
ALWAYS present the plan to [REDACTED_NAME] and get approval BEFORE executing. Exception: simple questions/lookups.

## Agency Analytics API Rules

### PAGINATION FIX (2026-02-20)
`page` param is BROKEN. Use `offset` instead. `per_page: 50` + `offset: 0` → first 50, `offset: 50` → next 50.

### ALWAYS USE AAQL
- Endpoint: `POST [URL_REDACTED]
- Auth: `Basic base64(':API_KEY')` — key in `.credentials` as AA_API_KEY
- Provider: **`agency-analytics-v2`** for ALL assets
- **NEVER include `connector_type`**
- Read filters: **DICT-STYLE ONLY**: `[{"campaign_id": 1224813}]`
- Response fields: `keyword_phrase` (not `keyword`), location in `search_location.formatted_name`
- Windows stdout: ALWAYS `flush=True` on print()
- Use `urllib.request` with SSL CERT_NONE (not `requests`)

## GSC DATA — NEVER SUM FROM gsc_keywords (March 18, 2026)
**HARD RULE: When reporting GSC impressions or clicks, ALWAYS use the correct table:**
- **Site-wide totals** → `gsc_property_totals` table (pulled with no dimensions)
- **Page-level metrics** → `gsc_pages` table (pulled with page dimension only)
- **Keyword analysis only** → `gsc_keywords` table (page × query — for keyword-level insights ONLY)

**NEVER sum impressions from `gsc_keywords` and present as page or site totals.** GSC counts one page impression per query — if a page appears for 20 queries, summing gives 20x the real number. This caused the [REDACTED_NAME] PPT to show 450K+ impressions when the real number was much lower.

**Before ANY report/presentation uses GSC data, validate:**
1. Impressions source = `gsc_pages` or `gsc_property_totals` (NOT gsc_keywords SUM)
2. Clicks source = same rule
3. If building a slide/report with GSC metrics, explicitly note which table the data came from

## GOOGLE DOCS — PROPER FORMATTING + DATABASE (March 21, 2026)

### Formatting Rule — NO RAW MARKDOWN IN GOOGLE DOCS
**NEVER dump raw markdown into a Google Doc.** Markdown `#`, `**`, `---`, code blocks render as literal characters in Google Docs. They look like garbage.

**ALWAYS use Google Docs API formatting:**
- Headings → `updateParagraphStyle` with `namedStyleType: HEADING_1/HEADING_2/HEADING_3`
- Bold → `updateTextStyle` with `bold: true`
- Use `insertText` first, then apply formatting requests in the same batchUpdate
- Build a Python script (like `tmp/build_seattle_doc.py`) that inserts text + applies formatting programmatically
- Test by opening the doc after creation to verify it looks professional

**Why this rule exists:** [REDACTED_NAME] called out the implementation doc on March 21, 2026 because raw markdown was dumped as plain text. "I keep giving you the same trash." Never again.

### Database Tracking Rule
**HARD RULE: Every Google Doc created MUST be logged to `google_docs` table in rankings.db.**

Before uploading to Google Docs:
1. Insert into `google_docs` table: doc_id, doc_url, title, client_name, campaign_id, doc_type, drive_folder_id, description
2. If the doc has implementation items → create audit entry in `audits` table
3. Each action item → individual row in `recommendations` table with audit_id link
4. Link doc to audit: `related_audit_id` + `related_task_ids` in google_docs row
5. Add DB tracking header to the doc itself (audit ID, rec IDs, status)

**Doc types:** implementation_guide, seo_audit, ranking_report, content_brief, technical_fix
**Table schema:** google_docs (doc_id UNIQUE, doc_url, title, client_name, campaign_id, doc_type, drive_folder_id, description, related_audit_id, related_task_ids, status, created_at)

**Why:** [REDACTED_NAME] asked for this March 21 because docs were being created without tracking. No doc goes untracked. If it's in Google Drive, it's in the database.

## Model Usage
- **Opus** for direct [REDACTED_NAME] conversations + generating SEO recommendations
- **Crawler (zero tokens)** for data collection
- **Fireworks/DeepSeek** for routine background work (NOT for recommendations)

## TOKEN DISCIPLINE — DELEGATE INVESTIGATION (March 23, 2026)
Main session (Opus) is for: talking to [REDACTED_NAME], making decisions, quick lookups (< 3 tool calls).
Everything else gets spawned to Sonnet: diagnostics, multi-step investigation, data exploration, counting/auditing DB records, fixing batches of data. If you're about to run 3+ exploratory scripts to understand a problem, STOP — spawn a Sonnet sub-agent to investigate and report back. Opus tokens are expensive. Don't waste them on detective work.

## Sub-Agent Lessons
- Don't spawn for broad browser tasks (200k context limit from snapshot bloat)
- When a sub-agent fails, diagnose WHY before respawning
- Scope tasks tightly: exact data files, exact output format, exact success criteria

## DeepSeek Output — ALWAYS STRIP CHINESE TEXT
```python
import re
text = re.sub(r'[\u4e00-\u9fff\u3400-\u4dbf]+', '', text)
```

## Reports — VERIFY BEFORE DELIVERY
NEVER deliver without verifying every factual claim against source data. Sub-agent output is UNVERIFIED by default. If a sub-agent says "95% missing X" — CHECK IT.

## Broken Link Verification
- Browser-verify ALL HTTP errors before flagging
- Cloudflare 403s = "verify manually" not "broken"
- 404 Recovery: search site for article title, try URL transforms
- Broken link policy: flag within 2 months or don't bother

## ClickUp Rules
- Read full task context before commenting
- Always share task URL with [REDACTED_NAME]
- Never truncate URLs
- Use checklists (not subtasks) for [REDACTED_NAME]/[REDACTED_NAME] assignments
- @mentions: structured `comment` array with `{"type": "tag", "text": "@Full Name"}`
- Include full ClickUp URL when referencing any task
- Vendor backlink tasks: Assign [REDACTED_NAME] S, mention [REDACTED_NAME]. Add "links" tag + 3 min time tracking.

## Skill Management
- **EVERY new skill** must be logged in `data/rankings.db` tables `skill_registry` and `skill_changelog` at creation time
- **EVERY skill update** must be logged in `skill_changelog` with version bump, date, and description
- Update the version block in the skill's SKILL.md
- Update `skills/SKILL-INVENTORY.md` central inventory
- No skill goes untracked. If it exists, it's in the DB.

## Vendor Backlinks
- Verify link live → add to AA → ClickUp task → tag [REDACTED_NAME] S + [REDACTED_NAME]
- link_type: **Placement** (not Editorial)
- Notes format: "Tab name | Link added by [REDACTED_NAME]_date"
- ONE bulk email for broken links, not per-link
- Don't go further back than Jan 2025
