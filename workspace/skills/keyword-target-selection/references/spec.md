# Keyword Target Selection Spec

## Goal
Pick what each page should rank for before generating H1s, titles, metas, and rewrite recommendations.

## Core problem
Weak rewrite output can happen when the system leans too hard on the slug or current H1.

Example:
- weak: `Teacher Certification Defense in California`
- better target family from data:
  - `teacher credential defense`
  - `teacher license defense lawyer`
  - `teacher license defense attorneys`

## Source-of-truth order
1. **Agency Analytics rankings**
2. **GSC query data for the exact URL**
3. **Actual page content**: title, H1, headings, intro/body copy, and service/procedure/entity focus
4. **GA4 page value/context**
5. **Google Ads API** only as fallback / enrichment

## Candidate scoring factors
Each phrase family should be scored on:
1. demand
2. traction
3. commercial / legal intent fit
4. page fit from URL/title/H1/meta and body-content support
5. cannibalization risk

## Google Ads API role
Use Google Ads only when:
- GSC is thin
- AA is missing or weak
- multiple families need tie-breaking

Preferred endpoint:
- `GenerateKeywordHistoricalMetrics`

Desired fields:
- avg monthly searches
- monthly search volume trend
- competition
- competition index
- low top-of-page bid
- high top-of-page bid

## Output per page
- `primary_keyword_target`
- `secondary_keyword_targets`
- `source_signals_used`
- `preferred_h1_phrase`
- `preferred_title_phrase`
- `selection_reason`

## Proposed storage
### `keyword_volume_metrics`
Suggested columns:
- `audit_id`
- `campaign_id`
- `page_url`
- `keyword_phrase`
- `source`
- `avg_monthly_searches`
- `competition`
- `competition_index`
- `low_top_of_page_bid_micros`
- `high_top_of_page_bid_micros`
- `monthly_volumes_json`
- `language_code`
- `geo_target`
- `pulled_at`

### `page_keyword_targets`
Suggested columns:
- `audit_id`
- `campaign_id`
- `page_url`
- `primary_keyword_target`
- `secondary_keywords_json`
- `source_signals_json`
- `preferred_h1_phrase`
- `preferred_title_phrase`
- `selection_reason`
- `created_at`
- `updated_at`

## Existing tools
- `tools/page_keyword_target_selector.py`
  - current state: GSC + AA first
  - can now read stored Google Ads fallback/enrichment metrics from `keyword_volume_metrics`
- `tools/google_ads_keyword_metrics.py`
  - pulls/stores historical metrics for fallback keyword enrichment when needed

## Integration targets
After selection, feed the chosen targets into:
- `tools/rewrite_generator.py`
- `tools/semantic_rewrite_planner.py`
- `tools/materialize_semantic_actions.py`

## First build order
1. prove Google Ads API access works
2. build keyword metrics proof script for sample phrases
3. store fallback metrics in DB
4. extend or pair with the page keyword target selector
5. feed selected targets into H1/title generation
