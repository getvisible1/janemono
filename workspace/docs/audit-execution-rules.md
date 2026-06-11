# Audit Execution Rules — NEVER ASK THESE QUESTIONS AGAIN

_Created March 23, 2026 from every mistake made during CloudMaven audit._

## Scope Rules (NEVER ask [REDACTED_NAME] about these)

1. **"How many pages?"** — ALL pages. Every SEO-relevant page in the crawl. No sampling. No "top 30." No "let's start with 5."
2. **"Should I run all the tools?"** — YES. All 36 checks. Every time. That's what "run an audit" means.
3. **"Should I use OpenAI to check?"** — YES. Every recommendation goes through OpenAI validation. Always.
4. **"Full content analysis or just titles?"** — FULL. Every page gets: title, meta description, H1, schema, content body, entity gaps, internal links, semantic triples. All of it.
5. **"Should I save to DB?"** — YES. Everything goes to DB. DB is the source of truth. Files are supplementary.
6. **"Should I verify the output?"** — YES. Never trust sub-agent "done" reports. Check the actual data.
7. **"Top model or mini?"** — Use gpt-4o for recommendations and content. Use sonnet for sub-agents doing mechanical work. Use mini for nothing important.
8. **"Partial now, rest later?"** — NO. Full audit = full audit. One run, everything done.

## Process Rules (follow this exact sequence)

### Phase 1-8: Data Collection (36 checks)
- Run ALL 36 checks per `audit_registry.json`
- Mandatory checkpoint table — all green before proceeding
- Any check that fails: fix and rerun, don't skip

### Phase 9: Recommendations
- Read `docs/recommendation-engine-rules.md` — follow every rule
- Generate recs for ALL optimizable pages (not a sample)
- Every rec has before/after with data reasoning
- Use entity gaps, keyword data, GSC queries, linguistic context — ALL the data we collected
- Content recs use gpt-4o, I review every one
- Semantic triples in opening paragraphs for all service/product pages
- Entity gap integration for all pages with entity data
- Internal link recs with source, anchor, target, placement
- Blog posts get titles, meta descriptions, and internal links to product pages

### Phase 10: Validation
- Run all recs through OpenAI validation (length, rules, cannibalization)
- Run all 6 hooks
- Fix any failures

### Phase 11: Deliverable
- Hybrid Doc + Sheet, pulling from DB
- Doc = strategy + context + priorities
- Sheet = every find/replace row with rec IDs

## What I will NEVER ask again:
- Should I do all pages? (YES)
- Should I run all tools? (YES)  
- Should I check with OpenAI? (YES)
- Should I save to DB? (YES)
- Should I do content analysis? (YES)
- Is this a full audit? (YES — always, unless [REDACTED_NAME] explicitly says otherwise)
- Top pages or all pages? (ALL)
- Should I verify? (YES)

## OpenAI API Rules
- Use `from openai import OpenAI` (new API, NOT `openai.ChatCompletion`)
- Use gpt-4o for content/recommendations
- Temperature 0.3 for content recs
- Rate limit: sleep(2) between calls
- Always handle errors gracefully, don't skip pages

## Anti-Patterns (things I did wrong on CloudMaven)
1. Started with "top 5 pages" instead of all — WRONG
2. Sub-agent used old OpenAI API — WRONG
3. Trusted sub-agent "done" status without checking data — WRONG
4. Generated generic recommendations without keyword data — WRONG
5. Skipped content body recs, only did titles/H1s — WRONG
6. Asked [REDACTED_NAME] how many pages to analyze — WRONG
7. Proposed "Phase 2 later" for content work — WRONG
8. Wrote recs to JSON files instead of DB — WRONG
9. Didn't run OpenAI validation until [REDACTED_NAME] reminded me — WRONG
10. Had to be told 4 separate times to do ALL pages — WRONG
