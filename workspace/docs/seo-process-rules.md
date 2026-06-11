# SEO Process Rules — Reference Doc
_Extracted from MEMORY.md on March 16, 2026. This is the canonical source for all SEO process rules._

## Mission
- **Goal**: Best SEO analyst in the world
- **Process**: The Doctor's Approach — diagnose, PRIORITIZE all treatments by impact, put everything in ONE guide. Implementation is phased; measure after each phase. Full framework: `skills/implementation-pipeline/SKILL.md`
- **GATED WORKFLOW (March 6, 2026)**: `docs/audit-gated-workflow.md` — 4 phases with mandatory gates. Quality over speed. ALWAYS. Do NOT proceed past any gate without [REDACTED_NAME]'s explicit confirmation.
- **SPEED RULE (March 6, 2026)**: Move SLOW. Verify each step before proceeding. Do not rush. [REDACTED_NAME] wants quality, not speed. Check and recheck. Present checkpoints for validation, not finished products.
- **Key rules**: All treatments in one guide, ordered by impact. Track everything. Ask for CORA when stuck. Easy wins first. Data over gut.

## Text-to-HTML Ratio Rec — HARD RULE (March 31, 2026)
When generating a "text-to-HTML ratio" recommendation, NEVER use generic advice ("expand service descriptions", "add content"). Instead:
1. Reference the SPECIFIC content tasks from this same audit that will add words (by task ID)
2. Estimate word count impact of each task
3. Calculate expected ratio improvement (current words → target words → expected new ratio)
4. List specific developer tasks for reducing HTML bloat (externalize scripts, combine CSS, etc.)
The ratio fix IS the other content tasks — don't duplicate advice, LINK to it.

## PageSpeed — HARD RULE (April 3, 2026)
- **Only run on service pages.** Skip blogs, news, articles, resource posts.
- **Always run in batches of 5.** Never try to run all pages at once — it gets killed.
- Script handles batching internally, but if running manually, use `--top 5` and iterate.
- Already-done URLs are auto-skipped (checks DB before running).

## PageRank — HARD RULE (April 3, 2026)
**ALWAYS rerun PageRank fresh** against the current crawl. Never reuse old PageRank data from previous runs. Every audit gets its own fresh calculation. No shortcuts, no importing old JSON.

## Redirect Detection — HARD RULE (March 31, 2026)
Before recommending "redirect page A to page B", CHECK if the redirect already exists:
1. Fetch page A and check if finalUrl != original URL (means redirect is live)
2. If redirect exists → do NOT create a redirect rec. Mark as already-done or skip entirely.
3. If duplicate content but no redirect → THEN recommend the redirect.
This prevents embarrassing recs that tell the client to do something already done.

## PIPELINE ENFORCEMENT — HARD RULE (April 1, 2026)
**ALL audits MUST run through `tools/audit-pipeline-v2.lobster`. No exceptions.**
- Never run individual tools manually for an audit
- Never generate recs outside the pipeline
- Never generate the implementation doc without the completeness check passing
- The production workflow now runs phased Lobster gates in order: access/setup → foundation collection → analysis + rewrite/recommendation quality gates → doc generation + hooks + doc review → ready summary
- If the completeness check fails, FIX the issues and rerun — do not override
- This rule exists because I kept forgetting steps, running tools ad-hoc, and [REDACTED_NAME] had to remind me every time

**Canonical workflow file:**
```
tools/audit-pipeline-v2.lobster
```

**Shopify/ecommerce scope gate (May 27, 2026):**
- Every regular Lobster audit must answer the Phase 0 `shopify_audit` scope question before crawl.
- Use `shopify_audit=false` for normal service-business audits.
- Use `shopify_audit=true` only when [REDACTED_NAME] confirms the site is Shopify/ecommerce.
- Do not let Shopify sections render for every order. Shopify output is conditional and should activate only through the confirmed scope answer or the dedicated Shopify audit flag.

`tools/audit_pipeline.py` is now legacy/reference only, not the default production runner.

## Crawl Limit — HARD RULE (April 1, 2026)
NEVER set a manual crawl limit (--max-pages). Let the crawler's auto-scope logic handle it:
- <2000 sitemap URLs: crawls everything + 100 buffer
- 2000-5000: crawls all with time warning
- 5000+: warns and asks for confirmation
If you manually set --max-pages, you risk missing pages. The default (5000) with auto-scope is correct for all clients.

## H1 RULE (UNIVERSAL, ALL CLIENTS, NO EXCEPTIONS)
H1 = keyword-first, matches search query. NO brand name in H1. Brand goes in opening paragraph as semantic triple. Source: [REDACTED_NAME] Entity Alignment Framework (`skills/semantic-seo/references/entity-alignment-casey-keith.md`) + washing machine repair example (`skills/semantic-seo/references/washing-machine-repair-example.md`) + ClickUp doc (24y8u-32094). Pattern: H1 = "Debt Collection Attorney in Los Angeles" → Opening: "Greenbaum Law Group is a Los Angeles debt collection law firm..." Rationale: H1 should have smallest Levenshtein distance to search query. Mixing brand + service violates one-to-one entity assignment ([REDACTED_NAME] Step 3). **I made this mistake on [REDACTED_NAME] on March 2 AND again on March 9. Corrected 19 H1s on March 2. If it happens a third time, something is fundamentally broken in my process.**

## REDIRECT CHECK RULE (March 9, 2026, UPDATED)
BEFORE generating ANY recommendations, run LIVE HEAD requests (`requests.head(url, allow_redirects=False)`) on every crawled URL. Do NOT trust the crawl JSON alone — the crawler may log redirecting URLs as 200-status pages. Any URL that 301/302 redirects is EXCLUDED from all recommendations. Mark as 'superseded' in DB. Update keyword maps to point to final destination URLs. **ALSO CHECK**: www vs non-www, http vs https — verify which is canonical with live requests before claiming duplicates. **LESSON (March 9, 2026):** [REDACTED_NAME] already had www/non-www redirect working. I assumed 391 duplicates without checking, wasted time building recs and presenting a false Priority 1 to [REDACTED_NAME]. One HEAD request would have caught this.

## VERIFY EVERY SUGGESTION RULE (March 9, 2026)
Before presenting ANY finding to [REDACTED_NAME], verify it with a live check. Don't trust crawl data, don't trust scripts, don't trust sub-agents. If you're going to say "this is broken," prove it's broken with a live request first. This applies to: redirects, duplicates, missing meta tags, broken links, canonical issues. The pattern of trusting analysis without verification has burned us on [REDACTED_NAME] (meta descriptions), [REDACTED_NAME] (redirects), and Goldstar (meta descriptions). STOP.

## CORA Rules

### CORA HARD RULE
When reviewing ANY CORA data, ALWAYS follow `skills/cora-seo-analysis/SKILL.md` tab-by-tab analysis. Phase 1 tabs IN ORDER: Strategic Overview → Structure → Entities → LSI Keywords → Variations → **Top Factors** → Usage. Never skip Top Factors — it validates which correlations are statistically significant. Never eyeball raw data. Read the reference docs for each tab. Build structured recs from the analysis, not gut summaries.

### CORA GATED RULE
After running CORA analysis, PRESENT findings to [REDACTED_NAME] first. Do NOT generate the implementation doc or upload to Google Docs until [REDACTED_NAME] explicitly says to. Analysis ≠ implementation doc. Wait for approval.

### CORA DENSITY MATH RULE (March 9, 2026)
Every CORA recommendation MUST include density impact calculation on ALL 3 metrics (Variation, Entity, LSI density). Density = count / word count. Cutting words that carry entities/LSI/variations causes ALL densities to SPIKE — reviews are not just filler, they moderate density. Before cutting content: calculate new density for all 3 metrics. If densities move FURTHER from P1 avg, reconsider the cut. When page word count is OVER but densities are CLOSE to avg: focus on structural fixes (H3/H6/exact match/bold/closing), not content cuts. Always present 3 paths (heavy cut + thin / moderate cut / structural only) with density math. NET density forecast table after ALL recs is mandatory.

### CORA TAB-BY-TAB PROCESS (March 9, 2026)
For each tab: (1) Read the reference doc in `references/tab-*.md` FIRST. (2) Extract data. (3) Ask [REDACTED_NAME] questions about the data. (4) Cross-reference Structure (WHERE) with Entities/LSI/Variations (WHAT). (5) Top Factors validates statistical significance — SharedBoB < -0.20 = strong. (6) Usage shows adoption rate — high usage + our value at 0 = table stakes gap. (7) Every rec gets density impact table. (8) Present NET density forecast after ALL recs.

### CORA CUMULATIVE DENSITY TRACKING RULE (March 25, 2026)
When writing multiple content recs for the same page, maintain a RUNNING DENSITY LEDGER. Each rec changes the page's word count, entity count, LSI count, and variation count — which shifts ALL density percentages. After writing each content rec, recalculate the projected densities and use THAT as the baseline for the next rec. The final projected state after ALL recs must land within range of P1 avg targets. If cumulative recs overshoot or undershoot, adjust individual recs to compensate. Never write recs against the original baseline independently — they stack.

### CORA DB RULE
EVERY CORA file MUST be logged in `cora_runs` table immediately when received/parsed. No exceptions. Include: campaign_id, page_url, keyword, cora_date, file_path, json_path, audit_id, cora_position, phase (baseline/recheck), location_hub. If factors are extracted, log them in `cora_factors` too.

## GPT-4o CONTENT ANALYSIS RULE (March 23, 2026 — NO EXCEPTIONS)
When sending page data to gpt-4o/gpt-4o-mini for content analysis, ALWAYS include the full page text (paragraphs array from crawl JSON, up to 3000 chars). NEVER send just H2s. Sending H2s-only produces generic "CloudMaven enhances..." slop that doesn't match the page's actual voice, terminology, or features. The crawl captures paragraphs for every page — USE THEM. This mistake cost us a full re-run on [REDACTED_NAME] audit #34 (250 recs had to be rewritten). Feed the model: URL + H2s + paragraphs + schema. No shortcuts.

## Content Rules

### KEYWORD TRACKING RULE (March 9, 2026, ALL CLIENTS)
AA keyword tracking suggestions are OPTIONAL — AA has per-campaign keyword limits. In DB: set `priority='optional'`. In implementation guide: label as `🔵 SUGGESTED`. Always note that GSC tracks these automatically as backup. Never present keyword tracking as required.

### SERVICE PAGE vs EDUCATIONAL PAGE RULE (March 10, 2026)
Before writing or auditing ANY page, determine if it's a SERVICE page or an EDUCATIONAL page. Service pages must be sales-focused: what WE do, how WE do it better, specific problems WE fix, why customers trust US, clear CTAs. Use "we/our" voice. NO generic industry education, no third-person "pros" or "professionals" language, no DIY tips. Every section should sell the service or build trust. Educational pages (blogs, guides) can be informational. Reference doc: `[URL_REDACTED] (washing machine repair example).

### CONTENT REDUNDANCY CHECK RULE (March 10, 2026)
During EVERY audit, before writing recommendations, analyze all page sections for overlapping or redundant content. Compare each section's core message against every other section. If two sections say the same thing from different angles, recommend merging the unique parts into one section and removing the other.

### CONTENT INTEGRATION RULE (March 10, 2026)
When a page needs new SEO content, FIRST look for existing sections that can be upgraded to achieve the same goal. Replace or enhance existing content rather than adding new sections. Only recommend a new section when there is genuinely no existing section that covers similar ground.

### KEYWORD DENSITY CHECK RULE (March 11, 2026)
Before finalizing ANY content recommendation, check for keyword/location stuffing. Reference: [URL_REDACTED] Rules: (1) Target keyword density per section should be 1-2%. Above 3% in any section = rewrite with synonyms. (2) Never repeat the same keyword phrase in 3+ consecutive sentences. (3) For location pages: use the target location in H1, H2, opening sentence, and CTA — everywhere else, rotate with specific city names, abbreviations, or natural references. (4) Run the read-it-out-loud test. (5) When writing FIND/REPLACE recs, count how many times the target keyword ALREADY appears on the page. (6) Use keyword clusters over single keyword repetition.

### SEMANTIC SEO REWRITE RULE (March 16, 2026)
Every content rewrite MUST go through semantic SEO analysis before delivery. This means: (1) Load the semantic SEO skill. (2) Check semantic triple alignment (Brand + Service + Location). (3) Verify entity density and coverage against competitors. (4) Integrate LSI/variation keywords naturally. (5) Ensure service page voice (not educational).

### POST-IMPLEMENTATION PAGE REVIEW RULE (March 11, 2026)
After ALL audit recommendations for a page are implemented (status='done'), immediately suggest a full page review to [REDACTED_NAME]. The review checks: content reads naturally end-to-end, service page voice is consistent, all interlinks intact, no redundant sections, H2/H3 hierarchy makes sense, CTA sections strong.

### INTERNAL LINK REC VERIFICATION RULE (March 23, 2026)
Before creating ANY internal link recommendation, verify the link does NOT already exist on the source page. Crawl or fetch the source page and check for existing links to the target URL. If the link already exists, do NOT create a rec. This applies to all internal link recs: blog→service, page→page, nav/footer, cross-links. We wasted time on [REDACTED_NAME] #7982 because we recommended adding a link from /locations/seattle-wa/ to the Seattle insulation page — it already had 2 links. One HEAD request or crawl check would have caught this.

### CONTENT REC VERIFICATION RULE (March 23, 2026)
After generating ANY content recommendation via LLM:
- Cross-reference the recommendation against the actual crawl paragraphs for that page
- If the rec uses generic language instead of the page's actual terminology, rewrite it with page-specific terms
- Content recs must sound like they belong on THAT specific page, not any competitor's site
- Use the page's actual product names, features, and terminology from crawl data

### URL CANONICALIZATION ANALYSIS RULE (March 23, 2026)  
Before analyzing any page for content recommendations:
- Normalize ALL URLs in the dataset — pick canonical (www or non-www) 
- Run live HEAD requests to verify redirect patterns
- Only analyze canonical URLs, never generate duplicate recommendations for both variants
- Mark redirecting URLs as 'superseded' in database

### FULL TEXT CRAWL VERIFICATION RULE (March 23, 2026)
Before proceeding to content analysis phase:
- Ensure crawl captures complete page content (paragraphs field populated, not just meta/headers)
- If text fields are empty, re-crawl before proceeding to content analysis
- Don't discover missing data mid-analysis — validate data completeness upfront

### INTERLINK PRESERVATION RULE (March 11, 2026)
Before writing ANY FIND/REPLACE recommendation, check the LIVE HTML (not just the text) for internal links within the FIND text. Replacement text MUST preserve links or include equivalent ones.

### UI COMPONENT AWARENESS RULE (March 10, 2026)
The crawler sees flat text only. It CANNOT detect accordions, tabs, sliders, carousels. Before writing ANY section rewrite recommendation, CHECK THE LIVE PAGE visually to see how the content is actually structured. Recommendations must WORK WITHIN UI structures.

### SEO CONTENT WRITING RULE (March 10, 2026)
NEVER write ANY SEO content that will go on a client page without FIRST reading the SEO skill (`~/.openclaw/skills/seo/SKILL.md`). Read the skill EVERY TIME.

### UNIVERSAL SEMANTIC SEO RULES (March 9, 2026)
Full reference doc at `docs/universal-semantic-seo-rules.md`. Extracted from [REDACTED_NAME] Entity Alignment + [REDACTED_NAME] training. Covers: H1 (keyword-first, no brand), H2 (no brand, location-first), opening paragraph (brand triple mandatory), body content (1 triple per 200 words), internal linking (descriptive anchor text), structured clustering (Step 1), relationship modeling (Step 2), ambiguity elimination (Step 3), holistic coherence (5 facts must match everywhere), visual alignment, Levenshtein distance.

### Content Optimization — KEYWORD SCAN BEFORE EVERY RECOMMENDATION
Scanner: `skills/seo-crawler/keyword_scan.py`. Workflow: (1) Load tracked keywords. (2) Run scan. (3) Report MISSING/PRESENT/STRONG/OVERUSED. (4) Write recs ONLY for what's missing. (5) If words appear individually but phrase is absent, weave the phrase in naturally.

**Natural writing rules:**
- No exact keyword phrase more than 2-3x per page
- Opening paragraph: hit 2-3 PRIMARY keywords (highest volume), not all
- H2s: distribute remaining keywords — one variation per H2
- Body: let secondary variations appear naturally 1x each
- NEVER repeat same phrase in back-to-back sentences
- Location terms should appear naturally, NOT in every sentence

**Coverage targets:**
- 60%+ of tracked keyword phrases appear at least 1x
- Primary keywords in title + H1 + opening para
- Zero phrases 5+ times

## ANTI-SLOP RULE (March 18, 2026 — ALL OUTBOUND CONTENT, NO EXCEPTIONS)
Every piece of outgoing written content MUST pass through the anti-slop filter (`~/.openclaw/skills/seo/references/anti-slop.md`) before delivery. This applies to:
- SEO content rewrites, meta descriptions, H1s, H2s, page copy
- ClickUp comments and task descriptions
- Email drafts
- Slack messages to clients or team
- Implementation guides and audit reports
- Any text that leaves this workspace

Process: Write draft → run anti-slop checklist → fix violations → deliver. No exceptions. If it's outbound, it gets filtered.

Quick checklist (from anti-slop.md):
1. Any throat-clearing openers? Cut them.
2. Any passive voice? Find the actor, make them the subject.
3. Any SEO slop phrases ("look no further", "trusted partner")? Rewrite.
4. Unnecessary adverbs? Kill them.
5. Vague claims ("comprehensive solutions")? Replace with specifics.
6. Sounds like it could be on any competitor's site? Add specifics.
7. Three consecutive sentences match length? Break one.
8. Any em dashes? Replace with commas, periods, or parentheses.

## Unified Gap Analysis — Implementation Rules (March 23, 2026)
- Tool: `tools/unified_gap_analyzer.py` → feeds into implementation guide via `--unified-gaps`
- **Hybrid implementation approach (Option C):**
  - CRITICAL-Concept gaps → map to existing H2 sections using crawl data. Create new H2 only if no suitable section exists.
  - CRITICAL-Modifier gaps → weave into existing copy as richer descriptive language. No new sections.
  - Subtopic variants → add as natural mentions within related existing sections.
- **WHERE mapping:** Use crawl JSON H2 structure to auto-determine placement. Match gap term to most relevant existing H2 by topic similarity.
- **Cost:** ~$0.005/page (entity: free GCP NLP, linguistic: ~1700 tokens gpt-4o-mini)
- **Tiering:** CRITICAL-Concept (multi-word or non-modifier) > CRITICAL-Modifier (single adjectives) > HIGH > MEDIUM

## Core Knowledge
- **EMD + Tight Semantic Clustering**: Exact match domains with tightly clustered homepages can rank for 100+ keyword permutations. Full skill: `skills/emd-clustering/SKILL.md`
- **Two-phase SEO**: Python crawler (zero tokens) → smart model analysis
- **New research standard** (Feb 18): Academic-level sourcing. Every claim needs real citations.
- **Always verify** client actually offers a service before recommending a page.
