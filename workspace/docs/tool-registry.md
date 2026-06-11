# Tool Registry — Exact Invocation Reference
_Auto-generated. Check --help before writing scripts._

## tools/content_uniqueness_check.py
```
usage: content_uniqueness_check.py [-h] --audit-id AUDIT_ID
                                   --campaign-id CAMPAIGN_ID --crawl CRAWL
                                   --client CLIENT [--db DB] [--limit LIMIT]
                                   [--boilerplate-threshold BOILERPLATE_THRESHOLD]

Content Uniqueness Check — TF-IDF duplicate detection

options:
  -h, --help            show this help message and exit
  --audit-id AUDIT_ID
  --campaign-id CAMPAIGN_ID
  --crawl CRAWL         Path to crawl JSON
  --client CLIENT
  --db DB
  --limit LIMIT         Limit number of pages for testing
  --boilerplate-threshold BOILERPLATE_THRESHOLD
                        Boilerplate detection threshold
```

## tools/technical_seo_check.py
```
usage: technical_seo_check.py [-h] --crawl CRAWL [--output OUTPUT]
                              [--json JSON] [--audit-id AUDIT_ID] [--db DB]
                              [--campaign-id CAMPAIGN_ID] [--client CLIENT]

Technical SEO Checker - Zero-token analysis of crawler data

options:
  -h, --help            show this help message and exit
  --crawl CRAWL         Path to crawl JSON file
  --output OUTPUT       Output markdown report path
  --json JSON           Output JSON report path
  --audit-id AUDIT_ID   Audit ID for database storage
  --db DB               Database path
  --campaign-id CAMPAIGN_ID
                        Campaign ID (for audit framework compatibility)
  --client CLIENT       Client name (for audit framework compatibility)
```

## tools/content_disposition.py
```
usage: content_disposition.py [-h] --audit-id AUDIT_ID
                              --campaign-id CAMPAIGN_ID --crawl CRAWL
                              --client CLIENT [--db DB] [--gsc-data GSC_DATA]
                              [--ga4-data GA4_DATA] [--pagerank PAGERANK]
                              [--unified-gaps UNIFIED_GAPS]

Content Disposition Engine — zero LLM token decision engine

options:
  -h, --help            show this help message and exit
  --audit-id AUDIT_ID
  --campaign-id CAMPAIGN_ID
  --crawl CRAWL         Path to crawl JSON
  --client CLIENT
  --db DB
  --gsc-data GSC_DATA   Path to GSC page+date JSON
  --ga4-data GA4_DATA   Path to GA4 page+date JSON
  --pagerank PAGERANK   Path to PageRank JSON
  --unified-gaps UNIFIED_GAPS
                        Path to unified gaps JSON
```

## tools/entity_analyzer.py
```
usage: entity_analyzer.py [-h] {discover,scan,full,analyze} ...

Entity Analyzer V4 � Hybrid GFM + NLP

positional arguments:
  {discover,scan,full,analyze}
    discover            Tier 1: Build domain graph from representative URLs
    scan                Tier 2: Scan pages against cached domain graph
    full                Combined: discover + scan all URLs
    analyze             Single page analysis (V3-compatible)

options:
  -h, --help            show this help message and exit
```

## tools/pagespeed_check.py
```
usage: pagespeed_check.py [-h] [--crawl CRAWL] [--url URL] [--top TOP] [--all]
                          [--audit-id AUDIT_ID] [--output OUTPUT] [--db DB]
                          [--batch-size BATCH_SIZE]
                          [--campaign-id CAMPAIGN_ID] [--client CLIENT]

PageSpeed Insights API Checker for SEO audits

options:
  -h, --help            show this help message and exit
  --crawl CRAWL         Path to crawl JSON file
  --url URL             Single URL to check
  --top TOP             Check top N pages (default: 30)
  --all                 Check all pages in crawl
  --audit-id AUDIT_ID   Audit ID for database storage
  --output OUTPUT       Output JSON file path
  --db DB               Database path
  --batch-size BATCH_SIZE
                        Batch size for rate limiting (default: 20)
  --campaign-id CAMPAIGN_ID
                        Campaign ID (for audit framework compatibility)
  --client CLIENT       Client name (for audit framework compatibility)
```

## tools/ranking_gap_analyzer.py
```
usage: ranking_gap_analyzer.py [-h] --campaign CAMPAIGN [--output OUTPUT]
                               [--cannibalization]

Analyze ranking gaps for SEO campaigns

options:
  -h, --help           show this help message and exit
  --campaign CAMPAIGN  Campaign ID to analyze
  --output OUTPUT      Output markdown file path (optional)
  --cannibalization    Run GSC URL cannibalization analysis only
```

## tools/entity_gap_analyzer.py
```
Traceback (most recent call last):
  File "C:\Users\1099\.openclaw\workspace\tools/entity_gap_analyzer.py", line 37, in <module>
    from entity_analyzer import load_api_key, analyze_competitive, analyze_single
ImportError: cannot import name 'load_api_key' from 'entity_analyzer' (C:\Users\1099\.openclaw\workspace\tools\entity_analyzer.py). Did you mean: 'load_api_keys'?
```

## tools/widget_detector.py
```
usage: widget_detector.py [-h] --audit-id AUDIT_ID --campaign-id CAMPAIGN_ID
                          --crawl CRAWL --client CLIENT [--db DB]
                          [--output OUTPUT]

Framework-agnostic widget content detector

options:
  -h, --help            show this help message and exit
  --audit-id AUDIT_ID
  --campaign-id CAMPAIGN_ID
  --crawl CRAWL         Path to crawl JSON
  --client CLIENT
  --db DB
  --output OUTPUT       Output JSON file path
```

## tools/qrg_to_db.py
```
usage: qrg_to_db.py [-h] --json JSON --audit-id AUDIT_ID
                    [--campaign-id CAMPAIGN_ID] [--db DB]

Import QRG JSON data into database

options:
  -h, --help            show this help message and exit
  --json JSON           Path to QRG JSON output file
  --audit-id AUDIT_ID   Audit ID to associate data with
  --campaign-id CAMPAIGN_ID
                        Campaign ID (optional, will lookup from audit if not
                        provided)
  --db DB               Database path
```

## tools/gsc_pull_to_db.py
```
usage: gsc_pull_to_db.py [-h] --client CLIENT [--months MONTHS]
                         [--start START] [--end END] [--active-only]
                         [--status] [--incremental] [--full]
                         [--search-type SEARCH_TYPE] [--max-rows MAX_ROWS]
                         [--also-json ALSO_JSON]

GSC Pull-to-DB with active page filtering

options:
  -h, --help            show this help message and exit
  --client CLIENT       Client key from gsc-sites.json
  --months MONTHS       Months of data to pull (default: 16)
  --start START         Start date YYYY-MM-DD (overrides --months)
  --end END             End date YYYY-MM-DD (default: yesterday)
  --active-only         After pull, show only active audit pages
  --status              Show what's in DB, don't pull
  --incremental         Only pull dates after latest in DB
  --full                Pull full range even if data exists
  --search-type SEARCH_TYPE
                        GSC search type: web (organic), image, video, news,
                        discover (default: web)
  --max-rows MAX_ROWS   Max rows to fetch (default: 10000). Use 0 for
                        unlimited.
  --also-json ALSO_JSON
                        Also save raw JSON to this path
```

## tools/gsc_smart_pull.py
```
usage: gsc_smart_pull.py [-h] [--client CLIENT] [--all] [--days DAYS]
                         [--max-rows MAX_ROWS] [--migrate]
                         [--audit-id AUDIT_ID] [--campaign-id CAMPAIGN_ID]
                         [--crawl CRAWL] [--db DB]

GSC Smart Pull — consolidated data with delta tracking

options:
  -h, --help            show this help message and exit
  --client CLIENT       Client name or campaign_id (partial match)
  --all                 Pull all clients
  --days DAYS           Days of data to pull (default: 28)
  --max-rows MAX_ROWS   Max rows per pull (default: 10000)
  --migrate             Migrate existing analytics.db gsc_data into
                        consolidated tables
  --audit-id AUDIT_ID   Audit ID for framework integration
  --campaign-id CAMPAIGN_ID
                        Campaign ID (for audit framework compatibility)
  --crawl CRAWL         Path to crawl JSON (for audit framework compatibility)
  --db DB               Database path (default: data/rankings.db)
```

## tools/ga4_pull_to_db.py
```
usage: ga4_pull_to_db.py [-h] --client CLIENT [--months MONTHS]
                         [--start START] [--end END] [--status]
                         [--active-only] [--channel CHANNEL]
                         [--max-rows MAX_ROWS] [--audit-id AUDIT_ID]
                         [--campaign-id CAMPAIGN_ID] [--crawl CRAWL] [--db DB]

GA4 Pull-to-DB

options:
  -h, --help            show this help message and exit
  --client CLIENT
  --months MONTHS
  --start START         YYYY-MM-DD
  --end END             YYYY-MM-DD
  --status
  --active-only
  --channel CHANNEL     Channel filter (default: 'Organic Search'). Use 'all'
                        for no filter.
  --max-rows MAX_ROWS   Max rows to fetch (default: 10000). Use 0 for
                        unlimited.
  --audit-id AUDIT_ID   Audit ID for framework integration
  --campaign-id CAMPAIGN_ID
                        Campaign ID (for audit framework compatibility)
  --crawl CRAWL         Path to crawl JSON (for audit framework compatibility)
  --db DB               Database path (default: data/rankings.db)
```

## skills/seo-crawler/crawl.py
```
usage: crawl.py [-h] [--max-pages MAX_PAGES] [--output OUTPUT]
                [--skip-urls-from SKIP_URLS_FROM] [--googlebot] [--urls URLS]
                [--delay DELAY] [--resolve-image-dimensions]
                [--image-dimensions-max-per-page IMAGE_DIMENSIONS_MAX_PER_PAGE]
                [--render] [--auto-scope] [--force-full] [--no-html]
                domain

SEO Technical Crawler

positional arguments:
  domain                Domain to crawl (e.g. example.com)

options:
  -h, --help            show this help message and exit
  --max-pages MAX_PAGES
                        Max pages to crawl (default: 5000)
  --output OUTPUT       Output directory (default: current dir)
  --skip-urls-from SKIP_URLS_FROM
                        JSON file with pages already crawled (resume mode)
  --googlebot           Emulate Googlebot user-agent
  --urls URLS           Comma-separated list of specific URLs to crawl
  --delay DELAY         Delay between requests in seconds (default: 0.25)
  --resolve-image-dimensions
                        Resolve natural image dimensions for images missing
                        width/height
  --image-dimensions-max-per-page IMAGE_DIMENSIONS_MAX_PER_PAGE
                        Max missing-dimension images to resolve per page
                        (default: 20)
  --render              Use headless browser (Playwright) to render JS before
                        parsing. Required for accordion/tab/dynamic content.
  --auto-scope          Auto-
```

## skills/geo-audit/geo_scan.py
```
textstat not available - using manual readability calculation
usage: geo_scan.py [-h] (--crawl CRAWL | --crawl-dir CRAWL_DIR)
                   --domain DOMAIN [--output OUTPUT] [--top TOP] [--all-pages]

GEO Audit Scanner v2.0

options:
  -h, --help            show this help message and exit
  --crawl CRAWL         Path to crawl JSON file
  --crawl-dir CRAWL_DIR
                        Path to crawl data directory
  --domain DOMAIN       Domain name for robots.txt check
  --output OUTPUT       Output JSON file path (optional)
  --top TOP             Number of top/bottom pages to show (default: 5)
  --all-pages           Score ALL pages (skip auto-filter for
                        tag/archive/utility pages)
```

## skills/content-auditing-qrg/qrg_score.py
```
usage: qrg_score.py [-h] --crawl CRAWL --output OUTPUT [--json JSON] [--ymyl]
                    [--industry {law,medical,ecommerce,home-services,general}]

QRG Page Quality Scorer

options:
  -h, --help            show this help message and exit
  --crawl CRAWL         Path to crawler output directory or JSON file
  --output OUTPUT       Markdown report output path
  --json JSON           Optional JSON output path
  --ymyl                Flag for YMYL site (raises thresholds)
  --industry {law,medical,ecommerce,home-services,general}
                        Industry context for scoring
```

## skills/pagerank-power-series/analyze.py
```
usage: analyze.py [-h] [--alpha ALPHA] [--tol TOL] [--max-iter MAX_ITER]
                  [--output OUTPUT] [--simulate SIMULATE] [--top TOP]
                  [--dangling] [--fragile] [--csv] [--content-only]
                  [--all-links]
                  input_file

PageRank Power Series Analysis for SEO

positional arguments:
  input_file           Input file (crawler JSON or edge list CSV)

options:
  -h, --help           show this help message and exit
  --alpha ALPHA        Damping factor (default: 0.85)
  --tol TOL            Convergence tolerance (default: 1e-8)
  --max-iter MAX_ITER  Max iterations (default: 100)
  --output OUTPUT      Output JSON file (optional)
  --simulate SIMULATE  Simulate link additions (format:
                       "url1->url2,url3->url4")
  --top TOP            Show top N pages (default: 10)
  --dangling           Show only dangling pages
  --fragile            Show only fragile pages
  --csv                Input is edge list CSV instead of crawler JSON
  --content-only       Use content-only links (default)
  --all-links          Use all internal links including nav/footer
```

## skills/page-consolidation-analyzer/analyzer.py
```
Testing Page Consolidation Analyzer...
Analyzing 2 pages for consolidation...
After filtering thin pages: 2 pages
Processing 1/2: [URL_REDACTED]
Processing 2/2: [URL_REDACTED]

Generated 1 recommendations:
- MERGE: [URL_REDACTED] -> [URL_REDACTED]
  Similarity: 0.975 | Confidence: 0.950
  Reason: High content similarity (0.975). Pages likely cover same topic and should be consolidated.
```

## skills/blog-identification/blog_identifier.py
```
usage: blog_identifier.py [-h] --audit-id AUDIT_ID --campaign-id CAMPAIGN_ID
                          --crawl CRAWL --client CLIENT [--db DB]
                          [--output OUTPUT]

Blog Content Identifier — intelligent blog post detection

options:
  -h, --help            show this help message and exit
  --audit-id AUDIT_ID
  --campaign-id CAMPAIGN_ID
  --crawl CRAWL         Path to crawl JSON
  --client CLIENT
  --db DB
  --output OUTPUT       Output file for JSON results
```


# Database Column Reference

## recommendations
`id (INTEGER), audit_id (INTEGER), campaign_id (INTEGER), page_url (TEXT), category (TEXT), priority (TEXT), title (TEXT), details (TEXT), find_text (TEXT), replace_text (TEXT), target_url (TEXT), source_url (TEXT), pagerank (REAL), inlinks (INTEGER), status (TEXT), done_date (TEXT), done_by (TEXT), verified_date (TEXT), ranking_before (TEXT), ranking_after (TEXT), created_at (TEXT), updated_at (TEXT), original_content (TEXT), expected_content (TEXT), verification_method (TEXT), skills_used (TEXT), model_used (TEXT), heading_level (TEXT), done_at (TEXT), clickup_task_id (TEXT), source_tool (TEXT)`

## qrg_scores
`id (INTEGER), audit_id (INTEGER), url (TEXT), total_score (REAL), pq_rating (TEXT), site_wide_score (REAL), page_score (REAL), checks_json (TEXT), site_wide_json (TEXT), word_count (INTEGER), schema_count (INTEGER), author_found (INTEGER), date_found (INTEGER), alt_coverage (REAL), internal_links (INTEGER), external_links (INTEGER), ymyl (INTEGER), industry (TEXT), created_at (TEXT), score (INTEGER), category (TEXT), details (TEXT)`

## geo_scores
`id (INTEGER), audit_id (INTEGER), campaign_id (INTEGER), page_url (TEXT), overall_score (INTEGER), structured_data_score (INTEGER), direct_answer_score (INTEGER), entity_clarity_score (INTEGER), eeat_score (INTEGER), conversational_kw_score (INTEGER), citation_worthiness_score (INTEGER), content_structure_score (INTEGER), notes (TEXT), created_at (TIMESTAMP)`

## content_dispositions
`id (INTEGER), audit_id (INTEGER), campaign_id (INTEGER), url (TEXT), disposition (TEXT), disposition_reason (TEXT), decay_label (TEXT), decay_slope (REAL), decay_method (TEXT), seasonal (INTEGER), qrg_score (REAL), qrg_rating (TEXT), has_critical_fail (INTEGER), critical_fail_reasons (TEXT), merge_target_url (TEXT), priority (TEXT), ga4_confirmed (INTEGER), created_at (TEXT), reason (TEXT), target_url (TEXT)`

## pagerank_scores
`id (INTEGER), client (TEXT), campaign_id (INTEGER), url (TEXT), pagerank_score (REAL), inlinks (INTEGER), outlinks (INTEGER), is_dangling (INTEGER), classification (TEXT), sensitivity (REAL), analysis_date (TEXT), audit_id (INTEGER)`

## technical_seo_checks
`id (INTEGER), audit_id (INTEGER), url (TEXT), check_name (TEXT), severity (TEXT), status (TEXT), detail (TEXT), current_value (TEXT), created_at (TEXT), check_type (TEXT), details (TEXT), recommendation (TEXT)`

## url_cannibalization
`id (INTEGER), campaign_id (INTEGER), query (TEXT), url_count (INTEGER), urls (TEXT), conflict_type (TEXT), severity (TEXT), total_impressions (INTEGER), total_clicks (INTEGER), best_position (REAL), recommendation (TEXT), scan_date (TEXT), created_at (TIMESTAMP), audit_id (INTEGER)`

## abcd_scores
`id (INTEGER), audit_id (INTEGER), url (TEXT), attention_rule (REAL), attention_llm (REAL), attention_total (REAL), branding_rule (REAL), branding_llm (REAL), branding_total (REAL), connection_rule (REAL), connection_llm (REAL), connection_total (REAL), direction_rule (REAL), direction_llm (REAL), direction_total (REAL), total_score (REAL), grade (TEXT), attention_evidence (TEXT), attention_working (TEXT), attention_recommendations (TEXT), branding_evidence (TEXT), branding_working (TEXT), branding_recommendations (TEXT), connection_evidence (TEXT), connection_working (TEXT), connection_recommendations (TEXT), direction_evidence (TEXT), direction_working (TEXT), direction_recommendations (TEXT), scan_date (TEXT)`

## schema_validation
`id (INTEGER), audit_id (INTEGER), url (TEXT), schema_type (TEXT), is_valid (INTEGER), errors (TEXT), warnings (TEXT), current_markup (TEXT), recommended_markup (TEXT), created_at (TEXT)`

## orphan_pages
`id (INTEGER), audit_id (INTEGER), url (TEXT), found_in (TEXT), internal_links_count (INTEGER), in_sitemap (INTEGER), in_gsc (INTEGER), recommendation (TEXT), created_at (TEXT)`

## internal_link_depth
`id (INTEGER), audit_id (INTEGER), url (TEXT), clicks_from_home (INTEGER), crawl_depth (INTEGER), internal_links_in (INTEGER), internal_links_out (INTEGER), recommendation (TEXT), created_at (TEXT)`

## widget_detection
`id (INTEGER), audit_id (INTEGER), url (TEXT), page_builder (TEXT), widgets_found (INTEGER), widget_data (TEXT), recommendation (TEXT), scan_date (TEXT), created_at (TIMESTAMP)`

## pagespeed_scores
`id (INTEGER), audit_id (INTEGER), url (TEXT), mobile_performance (REAL), desktop_performance (REAL), lcp_ms (REAL), cls (REAL), tbt_ms (REAL), opportunities (TEXT), created_at (TEXT)`

## page_entities
`id (INTEGER), run_id (TEXT), scan_date (TEXT), audit_id (INTEGER), page_url (TEXT), entity_name (TEXT), entity_type (TEXT), mention_count (INTEGER), relevance_pct (REAL), wikipedia_url (TEXT), mid (TEXT), related_words (TEXT), word_count (INTEGER), created_at (TEXT), hierarchy_level (TEXT), graph_node_id (TEXT), parent_node_id (TEXT), wikidata_qid (TEXT), cross_reference (TEXT), analyzer_version (TEXT), graph_id (INTEGER)`

## entity_gaps
`id (INTEGER), run_id (TEXT), scan_date (TEXT), audit_id (INTEGER), page_url (TEXT), entity_name (TEXT), entity_type (TEXT), gap_type (TEXT), target_count (INTEGER), competitor_avg_count (REAL), competitor_max_count (INTEGER), target_relevance (REAL), competitor_avg_relevance (REAL), delta (REAL), found_in_competitors (INTEGER), wikipedia_url (TEXT), related_words (TEXT), competitor_urls (TEXT), created_at (TEXT), wikidata_qid (TEXT), hierarchy_level (TEXT)`

## entity_page_focus
`id (INTEGER), campaign_id (INTEGER), url (TEXT), primary_entity (TEXT), primary_salience (REAL), location_modifier (TEXT), focus_score (INTEGER), focus_label (TEXT), content_who (INTEGER), content_what (INTEGER), content_when (INTEGER), content_why (INTEGER), content_how (INTEGER), content_completeness (INTEGER), scan_date (TEXT), created_at (TIMESTAMP)`

## entity_cannibalization
`id (INTEGER), campaign_id (INTEGER), primary_entity (TEXT), page_a_url (TEXT), page_a_salience (REAL), page_b_url (TEXT), page_b_salience (REAL), location (TEXT), cannibalization_type (TEXT), severity (TEXT), recommendation (TEXT), scan_date (TEXT), created_at (TIMESTAMP)`

## consolidation_recommendations
`id (INTEGER), campaign_id (INTEGER), primary_url (TEXT), secondary_url (TEXT), similarity_score (REAL), recommendation_type (TEXT), confidence_score (REAL), reason (TEXT), ranking_primary (TEXT), ranking_secondary (TEXT), serp_analysis (TEXT), status (TEXT), created_at (TEXT), reviewed_by (TEXT), reviewed_at (TEXT), audit_id (INTEGER)`

## content_uniqueness
`id (INTEGER), campaign_id (TEXT), client_name (TEXT), url_a (TEXT), url_b (TEXT), body_similarity (REAL), h2_similarity (REAL), title_similarity (REAL), word_count_a (INTEGER), word_count_b (INTEGER), url_group (TEXT), verdict (TEXT), scan_date (TEXT), crawl_path (TEXT), audit_id (INTEGER)`

## blog_detection
`id (INTEGER), domain (TEXT), url (TEXT), classification (TEXT), score (REAL), signals (TEXT), scan_date (TEXT), created_at (TIMESTAMP), audit_id (INTEGER)`

## context_maps
`id (INTEGER), industry (TEXT), service (TEXT), location (TEXT), map_json (TEXT), model_used (TEXT), tokens_used (INTEGER), element_count (INTEGER), generated_at (TIMESTAMP), version (INTEGER), audit_id (INTEGER)`

## context_map_scores
`id (INTEGER), map_id (INTEGER), audit_id (INTEGER), campaign_id (INTEGER), page_url (TEXT), overall_score (REAL), grade (TEXT), found (INTEGER), total (INTEGER), word_count (INTEGER), category_scores (TEXT), scored_at (TIMESTAMP)`

## context_map_gaps
`id (INTEGER), score_id (INTEGER), category (TEXT), term (TEXT), sample_sentence (TEXT), priority (INTEGER), status (TEXT), implemented_at (TIMESTAMP), implementation_note (TEXT)`

## gsc_query_data
`id (INTEGER), audit_id (INTEGER), url (TEXT), query (TEXT), clicks (INTEGER), impressions (INTEGER), ctr (REAL), position (REAL), period_start (TEXT), period_end (TEXT), created_at (TEXT)`

## ga4_metrics
`id (INTEGER), audit_id (INTEGER), url (TEXT), sessions (INTEGER), pageviews (INTEGER), avg_time_on_page (REAL), bounce_rate (REAL), source_medium (TEXT), period_start (TEXT), period_end (TEXT), created_at (TEXT)`

## crawl_sessions
`id (INTEGER), campaign_id (INTEGER), domain (TEXT), crawl_date (TEXT), total_pages (INTEGER), crawl_file_path (TEXT), crawl_type (TEXT), notes (TEXT), created_at (TEXT)`

## audits
`id (INTEGER), campaign_id (INTEGER), audit_date (TEXT), audit_type (TEXT), doc_url (TEXT), impl_doc_url (TEXT), notes (TEXT), created_at (TEXT), skills_used (TEXT), model_used (TEXT), primary_clickup_task_id (TEXT), primary_clickup_task_url (TEXT), implementation_status (TEXT), waiting_on (TEXT), blocking_reason (TEXT), next_action (TEXT), last_touched_at (TEXT)`

## clients
`campaign_id (INTEGER), name (TEXT), domain (TEXT), added_at (TEXT), industry (TEXT), business_type (TEXT), business_description (TEXT), target_audience (TEXT), service_areas (TEXT), key_services (TEXT), competitors (TEXT), goals (TEXT), pain_points (TEXT), budget_notes (TEXT), communication_style (TEXT), decision_maker (TEXT), primary_contact (TEXT), contact_email (TEXT), contact_phone (TEXT), onboarded_date (TEXT), aa_campaign_id (TEXT), clickup_folder_id (TEXT), gsc_property (TEXT), ga4_property_id (TEXT), google_account (TEXT), notes (TEXT), updated_at (TIMESTAMP)`

## google_docs
`id (INTEGER), doc_id (TEXT), doc_url (TEXT), title (TEXT), client_name (TEXT), campaign_id (INTEGER), doc_type (TEXT), drive_folder_id (TEXT), description (TEXT), related_audit_id (INTEGER), related_task_ids (TEXT), status (TEXT), created_at (TEXT), updated_at (TEXT)`

## keyword_page_map
`id (INTEGER), campaign_id (INTEGER), keyword_id (INTEGER), keyword_phrase (TEXT), target_url (TEXT), ranking_url (TEXT), cannibalization (INTEGER), mapped_date (TEXT), notes (TEXT), audit_id (INTEGER)`

## discover_scores
`id (INTEGER), campaign_id (INTEGER), audit_id (INTEGER), page_url (TEXT), score (INTEGER), band (TEXT), notes (TEXT), created_at (TEXT)`

## page_embeddings
`id (INTEGER), campaign_id (INTEGER), url (TEXT), page_title (TEXT), word_count (INTEGER), embedding (BLOB), embedding_model (TEXT), created_at (TEXT)`

## page_similarities
`id (INTEGER), campaign_id (INTEGER), page1_url (TEXT), page2_url (TEXT), similarity_score (REAL), content_overlap_pct (REAL), keyword_overlap_count (INTEGER), serp_overlap_count (INTEGER), analyzed_at (TEXT)`
