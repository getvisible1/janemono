# Implementation Doc Process — End to End

**This is the canonical process for generating a client implementation guide.**
Every session, every client, every time. No improvising.

## Prerequisites

Before starting, you need:
1. Completed audit in `data/rankings.db` with an audit_id
2. Crawl data in `clients/<client>-audit-YYYY-MM-DD/` directory
3. [REDACTED_NAME]'s approval to generate the doc (MEMORY.md rule: never generate without approval)

## Phase 0: Pre-Flight Checks

```bash
# 1. Verify pipeline completeness — are all tools' data in the DB?
python hooks/pipeline-completeness.py --audit-id <ID>

# 2. Verify client data integrity — no foreign URLs, correct campaign_id
python hooks/client-validation.py --audit-id <ID> --domain <domain.com>

# 3. Verify redirect data — Googlebot UA verification of all redirect chains
python tools/verify_redirects.py --audit-id <ID>
```

**GATE:** All 3 must pass. If pipeline-completeness shows missing tools, either run them or log skip reasons in `access_checks` table. If client-validation fails, fix DB contamination before proceeding.

## Phase 1: Data Pull

For each page in the doc, pull ALL data from these tables:
- crawl_pages, recommendations, gsc_query_data, pagerank_scores
- internal_link_depth, schema_validation, pagespeed_scores
- qrg_scores, content_dispositions, page_classifications
- blog_detection, url_inspections, ga4_metrics, widget_detection
- redirect_chains, content_relevance, entity_gaps, abcd_scores
- content_rewrites, topical_authority, sitemap_analysis
- backlink_profile (site-wide only)

**Script:** `python tools/pull_page_data.py --audit-id <ID> --url <URL>` (TODO: build this)

## Phase 2: Write the Doc

Use the framework: `docs/implementation-guide-framework.md`

**Structure:**
1. **Site-wide issues** → separate doc or top section
2. **Per-page sections** → one section per page, following the 18-section framework
3. **GSC data** → 1-2 line summary only, never list individual queries
4. **Every section** → stamp DB IDs for traceability
5. **Every content suggestion** → exact FIND → REPLACE text
6. **Every internal link rec** → current-page implementation-ready `Link TO` + anchor + exact `FIND THIS TEXT` + exact `REPLACE WITH` + `WHERE` + `WHY` + DB ID. If `implementation_actions.action_family='internal_link_add'` exists for a page, Section 10 must render the concrete FIND/REPLACE edit; never hide it behind “No new internal link actions needed.”
7. **Every explicit DB ID line** → render with the light-blue background treatment in final DOCX/Google Doc output so implementers can spot traceability rows instantly
8. **DOCX output** → must be produced by the styled `tools/md_to_docx.py` converter. The minimal/fallback converter is forbidden for delivery because it strips highlights.

**Content rules:**
- No em dashes in suggested content (use comma or period)
- No brand name in H1 suggestions (h1-brand-check)
- No AI slop (no-jargon-check)
- No bulk "fix N issues" tasks (no-summary-tasks)
- All content additions must specify WHERE on the page
- Modify existing copy first for body-content actions. Net-new copy is fallback-only and must carry an explicit why + exact placement.
- Section 7 H2 rewrites must render as explicit `FIND THIS H2` -> `REPLACE WITH THIS H2` mappings, not bulk H2 dumps. In DOCX, the `REPLACE WITH THIS H2` line should get the green highlight treatment.
- Every explicit `DB ID` / `DB IDs` line must get the light-blue highlight treatment in document output. This is a permanent formatting rule, not an optional polish pass.
- Final DOCX must pass `docx-style-gate.py`: blue DB-ID shading and green action/summary shading must exist. If the styled converter fails on a bad remote image, skip that image, never fall back to an unstyled document.
- New page recommendations are last resort only. Before recommending a new page, verify candidate existing URLs by slug, title, H1, body/paragraph text, meta description, and page type. If a viable existing page exists, recommend retargeting/strengthening it instead.

## Phase 3: Pre-Delivery Hooks

Run ALL hooks before uploading. Use the runner script:

```bash
python tools/run_hooks.py --audit-id <ID> --domain <domain.com> --file <path-to-doc.md> --crawl-dir <crawl-dir>
```

**Hook list and what they check:**

| Hook | What It Checks | Blocks On |
|------|---------------|-----------|
| pre-delivery.py | Factual claims match crawl data | Any mismatch |
| hidden-content-check.py | Hidden/modal/overlay source-code headings are detected and surfaced in SW-10A / Section 3B | Hidden source content exists but the audit doc does not alert [REDACTED_NAME] and say to remove it from source code |
| audit-checklist.py | All required sections present | Missing required section |
| h1-brand-check.py | No brand in H1 suggestions | Brand found in H1 |
| no-jargon-check.py | No AI slop or banned jargon | Jargon found |
| no-summary-tasks.py | No bulk tasks | Bulk task found |
| section10-actionability.py | DB-backed internal-link actions render as current-page FIND/REPLACE implementation edits | Section 10 says no action / lacks Link TO + anchor + FIND + REPLACE while internal-link actions exist |
| docx-style-gate.py | Final DOCX uses styled/highlighted template output | Missing DOCX, fallback/minimal DOCX, missing blue DB ID shading, or missing green action shading |
| placement-check.py | Content additions have WHERE | Missing placement |
| modify-existing-first.py | Body-content actions rewrote existing copy first, or recorded why add-new was unavoidable | Add-new without allowed justification |
| no-raw-tables.py | No pipe tables in task sections | Table found |
| source-completeness.py | All pipeline tools cited | Missing tool |
| content-quality-check.py | No em dashes, no AI patterns | Quality violation |
| pipeline-completeness.py | All tools ran | Missing tool data |
| client-validation.py | No foreign URLs, correct IDs | Contamination found |

**GATE:** ALL hooks must pass. Fix failures, re-run, repeat until clean.

## Phase 4: Convert and Upload

```bash
# Convert to DOCX (do NOT use --skip-gate-check)
python tools/md_to_docx.py "<path-to-doc.md>" --upload --title "<title>" --folder "<gdrive-folder-id>"
```

**NOTE:** `md_to_docx.py` has its own gate check. Do NOT pass `--skip-gate-check`. If it fails, the hooks above weren't all passing.

## Phase 5: Deliver to [REDACTED_NAME]

Send the Google Drive link. Wait for feedback. Do NOT send to client.

## Common Mistakes (Lessons Learned)

1. **Skipping hooks because "I'll fix it later"** → Never. Hooks exist because I've shipped bad data multiple times.
2. **Using --skip-gate-check** → Never. If the gate fails, the doc isn't ready.
3. **Trusting redirect data without Googlebot verification** → MalCare and other WAFs create fake redirects. Always verify.
4. **Writing content suggestions with em dashes** → content-quality-check catches these. Use commas.
5. **Listing every GSC query** → Nobody reads 60 rows. 1-2 line summary.
6. **Putting site-wide data on page-specific docs** → Causes duplication across pages. Separate doc.
7. **Not stamping DB IDs** → Makes it impossible to trace recommendations back to source data.
8. **Running entity analysis or content uniqueness and forgetting to check** → pipeline-completeness catches this.
9. **Letting Section 10 pass with DB IDs but no actual internal-link FIND/REPLACE edits** → Never. `section10-actionability.py` is blocking because this exact failure happened before: the doc looked green but implementers had no clear link instructions.
9. **Generating doc without [REDACTED_NAME]'s approval** → Hard rule in MEMORY.md. Always ask first.
10. **Having sub-agents generate docs** → They don't run hooks. Either run hooks after, or don't delegate doc generation.
