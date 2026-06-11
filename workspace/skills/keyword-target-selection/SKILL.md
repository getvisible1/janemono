---
name: keyword-target-selection
description: Choose what each page should rank for before generating H1s, titles, metas, and rewrite recommendations. Uses GSC and Agency Analytics as the primary source of truth, with Google Ads API keyword metrics as fallback or enrichment when live performance data is thin. Use when [REDACTED_NAME] wants the Google API search-volume tool, keyword target selection, page-level keyword family decisions, or stronger data-backed H1/title targets instead of slug-literal phrasing.
---

# Keyword Target Selection

## Purpose
Use this skill to answer one question:

**What should this page rank for before we write anything?**

This skill exists to stop rewrite tools from defaulting to weak slug-literal phrasing when GSC and Agency Analytics already show a better keyword family.

## When to use
- [REDACTED_NAME] asks for the Google API search-volume tool
- We need page-level primary and secondary keyword targets
- H1/title rewrites are drifting toward weaker slug phrases
- We need Google Ads API search-volume tie-breaking when GSC + AA are thin

## Hard rules
- Start with **GSC + Agency Analytics first**
- Use **Google Ads API only as fallback / enrichment**
- Do not let raw slug wording win by default
- The output must pick a **keyword family**, not just a single raw phrase
- Tie the chosen family to page fit, demand, traction, and commercial intent

## Workflow
1. Read `references/workflow.md`
2. Read `references/spec.md` for scoring, storage, and source-of-truth order
3. If [REDACTED_NAME] wants an example, read `references/example.md`
4. Use existing tool `tools/page_keyword_target_selector.py` for the current selector layer
5. Use `tools/google_ads_keyword_metrics.py` to pull/store Google Ads fallback metrics when needed
6. Keep any integration GSC-first and AA-second, with Google Ads only as tie-breaker/enrichment

## Output style
- Short and direct
- Per page, return:
  - `primary_keyword_target`
  - `secondary_keyword_targets`
  - `preferred_h1_phrase`
  - `preferred_title_phrase`
  - `selection_reason`
- Call out clearly if Google Ads data was used only as fallback / enrichment

## Current state
- `tools/page_keyword_target_selector.py` exists and uses GSC + AA first
- `tools/google_ads_keyword_metrics.py` now exists as the standalone Google Ads historical-metrics puller
- Selector support for Google Ads stays fallback/enrichment only, using stored `keyword_volume_metrics` rows when live GSC + AA signals are thin
- This skill remains the standalone home for the Google Ads enrichment layer before later Lobster integration

## Files
- `references/workflow.md`
- `references/spec.md`
- `references/example.md`
