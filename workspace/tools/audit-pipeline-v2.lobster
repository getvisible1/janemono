name: seo-audit-pipeline-v2
description: Template-v2-first SEO audit workflow with [REDACTED_NAME] carry-forward rules, explicit data gates, and safer redirect/404 handling

# ============================================================
# HARD REWRITE REGENERATION CONTRACT — [REDACTED_NAME]/[REDACTED_NAME] 2026-05-11
# ============================================================
# When Lobster regenerates content, it must regenerate from the semantic source
# of truth, not from a generic SEO prompt and not from the rendered doc.
#
# Required regeneration order:
# 1. Read current page copy + full H1-H6 heading inventory from crawl_pages/raw_html.
# 2. Resolve the canonical editable page identity BEFORE writing any suggestion:
#    page URL, visible/current H1, approved H1 direction, title, selected keyword,
#    page role, client context, service/entity label, and intended implementation
#    location. Dirty URL slugs/nav labels/duplicated crawl fragments are not allowed
#    as suggestion subjects. If a label looks like "before and After Pics", duplicated
#    H1 text, lowercase slug text, or a nav/widget fragment, stop and repair the
#    source payload before generating suggestions.
# 3. Read entity guidance, entity gaps, semantic_triples, semantic rewrite briefs,
#    linguistic/context-map gaps, QRG/content relevance, and internal-link context.
# 4. Plan with the semantic-seo-audit skill rules: brand-service-location/entity
#    triples, Casey-style header hierarchy, modify-existing-first, and page-specific
#    body support.
# 5. Generate implementation-ready actions only: title/meta/H1/H2/opening/body
#    support/internal-link copy with exact FIND/REPLACE or explicit ADD placement.
#    Every semantic/body support item must be paste-ready copy grounded in the SEO
#    skill, semantic triples, entity/context gaps, and visible page copy. First try
#    to rewrite a relevant existing paragraph and store exact FIND/REPLACE text. If
#    no safe existing paragraph can be modified, store exact ADD copy plus exact
#    placement and the reason modify-existing failed. Never store a meta-instruction
#    like "Add one sentence explaining..." unless the section explicitly asks for a
#    planning note rather than implementation text.
# 6. Reject AI slop, generic consultant language, repeated page boilerplate,
#    industry contamination, fake claims, keyword glue, slug/nav-ish labels, or
#    headings that merely restate H1/title.
# 7. Check duplicate/conflicting output before doc generation: no repeated support
#    sentences across pages, no semantic support sentence already duplicated inside
#    opening copy, no generic "Brand provides X" filler when the page needs a
#    specific implementation sentence, and no dirty label strings in ADD/WHY/WHERE.
#    CRITICAL SAME-FIND RULE: if two Section 8 support items target the same FIND
#    paragraph, Lobster/materialization must merge them into ONE cumulative
#    FIND/REPLACE before rendering. The doc must never show parallel replacements
#    for the same current paragraph. A later semantic/support rewrite must include
#    all earlier additions for that FIND, or it is a blocker.
# 8. Regenerate at the source table/action layer, then rerun materialization,
#    enrichment, collision gates, rewrite-semantic-coverage, rewrite-duplicate-quality,
#    same-FIND semantic-content-collision-check, bad-label checks, run_hooks, and
#    doc_review.
# 9. Render Section 7 through the production H2 V5.3 + H3-H6 V4 decision layer:
#    keep the full H1-H6 crawl inventory for context, but Section 6 owns H1
#    implementation. H2 decisions must use the V5.3 sequence baked into
#    tools/generate_implementation_guide.py: detect/score H2s, classify why they
#    were flagged, then choose KEEP, REWRITE, ADD, SUPPRESS, or DEMOTE HEADER TAG.
#    Generic CTA/proof/navigation/template H2s like `Call Us`, `Request a
#    Consultation`, `Select Your Location`, and `WORDS FROM OUR FANS` must not be
#    blindly rewritten into fake topical sections. If a page has enough real
#    topical H2s, keep/suppress the noisy CTA. If H2 tags are being used as
#    styling/template blocks, emit `CONSIDER_DEMOTING_OR_REMOVING_HEADER_TAGS`
#    and recommend H5/styled paragraph/non-heading elements. Preserve valid
#    entity/product/supporting H2s even when they do not repeat the H1 wording,
#    and suppress unsupported high-risk topics like Recovery/Risks/Cost unless
#    body copy supports them.
#    After H2 V5.3, H3-H6 decisions must evaluate lower headings against the
#    future-state H2 map, not broken current parents. If a demoted/template H2
#    has strong semantic H3 children, preserve/reassign those children as a group
#    (`REVIEW_CHILDREN_OF_DEMOTED_H2_BLOCKS`) instead of rewriting them one by
#    one. Card/list/module labels such as Areas We Serve, video libraries,
#    service cards, and proposal/report cards should render as `KEEP_AS_CARD_TEXT`
#    or non-heading/styled text guidance, not noisy SEO rewrite tasks.
# 10. SW-2 cannibalization must use the strongest evidence source. If a focused
#    side-audit JSON exists at clients/**/client-cannibalization-report-data-audit{audit_id}.json
#    or clients/**/cannibalization-report-data-audit{audit_id}.json, render it in
#    readable tables: a side-audit metrics table and a Priority Side-Audit Conflicts
#    table with Keyword, Topic, Best Rank, Current/Observed Owner, and URL History.
#    Never dump nested Python/JSON/list/dict evidence into client-facing bullets.
#
# Definition of "full semantic rewrite workflow was used": semantic/entity/context
# source rows are operationalized into rendered Section 7 full heading inventory,
# one full H1-H6 header implementation matrix (rewrite, demote/card-text/group-review,
# or keep for every crawled heading), headline-formula H2-H6 rewrites where needed,
# and rendered Section 8 semantic/body support items.
# Merely collecting semantic_triples/page_entities/context_map_scores is not enough.
# Definition of "suggestions are ready to generate": canonical page identity has
# been resolved and validated first. No suggestion generation may start from a URL
# slug, nav label, hidden/widget heading, duplicated crawl H1, or renderer fallback
# guess. If the source payload is dirty, fix the source layer first; do not rely on
# the renderer or final DOCX QA to make bad suggestions look acceptable.

args:
  audit_id:
    required: true
    description: "Existing audit ID in rankings.db"
  domain:
    required: true
    description: "Client domain (e.g. example.com)"
  client_name:
    required: true
    description: "Human-readable client name"
  client_key:
    required: true
    description: "Client key used by GSC/GA4 pull scripts"
  campaign_id:
    required: true
    description: "Agency Analytics campaign ID"
  brand:
    required: true
    description: "Canonical brand name for doc checks"
  location:
    default: ""
    description: "Primary market/location used by semantic analysis"
  service_terms:
    default: ""
    description: "Comma-separated core service terms for semantic scoring"
  service_area:
    default: ""
    description: "Service area / market coverage notes for rewrite and scope planning"
  priority_pages:
    default: ""
    description: "Comma-separated priority URLs or path patterns [REDACTED_NAME]/client specifically cares about"
  exclusions:
    default: ""
    description: "Comma-separated URLs/page types/sections to exclude from implementation planning"
  cms_status:
    default: ""
    description: "Known CMS/WordPress access/status notes for implementation planning"
  shopify_audit:
    default: "ask"
    description: "Phase 0 Shopify/ecommerce scope answer. Set true only when [REDACTED_NAME] confirms the site is Shopify/ecommerce; set false for regular audits. Default ask blocks collection until answered."
  audit_intake_confirmed:
    default: "false"
    description: "Set true only after [REDACTED_NAME] confirms the Phase 0 intake packet. Default false blocks before live data pulls."
  audit_intake_output:
    default: "clients/${domain}-audit-intake-packet.json"
    description: "Persisted Phase 0 intake questionnaire packet for [REDACTED_NAME] confirmation before live access checks."
  client_context_output:
    default: "clients/${domain}-client-context.json"
    description: "Persisted client intake context used by Phase 2/3 semantic and implementation planning"
  location_model_output:
    default: "clients/${domain}-location-model.json"
    description: "Phase 0/1 persisted client/page location-scope model used by keyword, rewrite, semantic, and implementation planning"
  allow_generic_client_context:
    default: "false"
    description: "Set true only for non-local/exploratory audits where location/service terms/general industry are intentionally blank"
  max_pages:
    default: 500
    description: "Maximum pages to crawl"
  crawl_path:
    default: "clients/${domain}-crawl.json"
    description: "Crawler JSON output path"
  crawl_dir:
    default: "${crawl_path}"
    description: "Crawl JSON/artifact path passed to run_hooks for crawl-aware hook validation"
  crawl_compare_output:
    default: "clients/${domain}-crawl-canonical-compare.json"
    description: "Pre-normalization crawl host/canonical comparison output"
  pagerank_output:
    default: "clients/${domain}-pagerank.json"
    description: "PageRank JSON output path"
  entity_cache:
    default: "clients/${domain}-entity-graph.json"
    description: "Domain graph cache path for entity discovery"
  entity_output:
    default: "clients/${domain}-entity-analysis.json"
    description: "Entity analysis output path"
  entity_seed_urls:
    default: ""
    description: "Space-separated representative URLs for entity graph discovery"
  competitors:
    default: ""
    description: "Optional competitor URLs/domains for later competitive analysis"
  objectives:
    default: ""
    description: "Semicolon-separated audit objectives, optionally with locations/query hints. Example: local_store_traffic|Hermosa Beach|coffee shop hermosa beach;ecommerce_sales"
  output_md:
    default: "clients/${domain}-implementation-v2.md"
    description: "Generated implementation guide markdown path"
  include_all_pages:
    default: "false"
    description: "Set to true to generate the full-site doc instead of homepage + priority pages"
  industry:
    default: "general"
    description: "Industry context for QRG scoring"
  rankings_days:
    default: 30
    description: "Days of Agency Analytics rankings history to pull"
  action_scope_mode:
    default: "service_pages"
    description: "Scope mode for implementation action generation"
  action_budget_mode:
    default: "full"
    description: "Budget mode for implementation action generation"
  action_rewrite_depth:
    default: "standard"
    description: "Rewrite depth for implementation action generation. Regardless of depth, Lobster must use semantic triples/entity/context guidance, modify-existing-first, no-AI-slop validation, and duplicate checks before doc generation."
  spot_check_samples:
    default: 3
    description: "Samples per source_tool for recommendation spot checks"
  pagespeed_top_n:
    default: 10
    description: "Limit PageSpeed pulls to homepage + top classified service pages"
  pagespeed_batch_size:
    default: 2
    description: "Batch size for PageSpeed throttling"
  pagespeed_request_delay:
    default: 10
    description: "Seconds to wait between PageSpeed API pulls"
  abcd_mode_flag:
    default: "--rules-only"
    description: "Optional flag for ABCD scoring mode. Default keeps Lobster proof runs in fast rules-only mode; set empty string for full LLM scoring."
  keyword_targets_output:
    default: "clients/${domain}-keyword-target-quality-gate.md"
    description: "Markdown QA export showing selected/abstained page keyword targets before rewrite planning"
  keyword_ads_fallback_output:
    default: "clients/${domain}-keyword-ads-fallback.json"
    description: "JSON export of Google Ads fallback/enrichment calls for abstained keyword-target pages"
  keyword_ads_sleep_seconds:
    default: 5
    description: "Seconds to wait between Google Ads historical-metrics requests to avoid account-level 429s"
  confusion_sweep_pre_suggestion_output:
    default: "clients/audit-logs/${domain}-audit-${audit_id}-confusion-sweep-pre-suggestion.json"
    description: "Source-layer confusion sweep report before smart suggestion generation starts"
  confusion_sweep_generated_source_output:
    default: "clients/audit-logs/${domain}-audit-${audit_id}-confusion-sweep-generated-source.json"
    description: "Source-layer confusion sweep report after generated actions/rewrites are materialized"

env:
  PYTHONPATH: "${PWD}"
  AUDIT_ID: "${audit_id}"
  AUDIT_DOMAIN: "${domain}"
  CLIENT_NAME: "${client_name}"
  CLIENT_KEY: "${client_key}"
  CAMPAIGN_ID: "${campaign_id}"
  BRAND: "${brand}"
  LOCATION: "${location}"
  SERVICE_TERMS: "${service_terms}"
  SERVICE_AREA: "${service_area}"
  PRIORITY_PAGES: "${priority_pages}"
  EXCLUSIONS: "${exclusions}"
  CMS_STATUS: "${cms_status}"
  SHOPIFY_AUDIT: "${shopify_audit}"
  AUDIT_INTAKE_CONFIRMED: "${audit_intake_confirmed}"
  INDUSTRY: "${industry}"
  OBJECTIVES: "${objectives}"

steps:
  # ============================================================
  # Phase 0 — Access + scope confirmation
  # ============================================================
  - id: phase0_audit_record
    command: python tools/ensure_audit.py --audit-id ${audit_id} --campaign-id ${campaign_id} --domain ${domain}
    description: "Create or validate the audit record before any collection starts"

  - id: phase0_intake_packet
    command: python tools/audit_intake_packet.py --audit-id ${audit_id} --campaign-id ${campaign_id} --domain ${domain} --client-name "${client_name}" --client-key "${client_key}" --brand "${brand}" --location "${location}" --service-area "${service_area}" --service-terms "${service_terms}" --industry "${industry}" --competitors "${competitors}" --objectives "${objectives}" --priority-pages "${priority_pages}" --exclusions "${exclusions}" --cms-status "${cms_status}" --shopify-audit ${shopify_audit} --allow-generic-client-context ${allow_generic_client_context} --confirmed ${audit_intake_confirmed} --output ${audit_intake_output}
    description: "Mandatory Phase 0 intake questionnaire. Blocks every audit before live data pulls until [REDACTED_NAME] confirms client/context/CMS/Shopify scope fields."
    failure_action: stop
    condition: $phase0_audit_record.stdout != null

  - id: phase0_gsc_live_access
    command: python tools/gsc_smart_pull.py --client ${client_key} --audit-id ${audit_id} --campaign-id ${campaign_id} --days 7 --max-rows 1
    description: "Live-test GSC access by pulling a minimal row set with the maintained smart-pull path, not just a paper confirmation"
    condition: $phase0_intake_packet.stdout != null

  - id: phase0_ga4_live_access
    command: python tools/ga4_pull_to_db.py --client ${client_key} --months 1 --max-rows 1 --audit-id ${audit_id} --campaign-id ${campaign_id}
    description: "Live-test GA4 access by pulling a minimal row set, not just a paper confirmation"
    condition: $phase0_intake_packet.stdout != null

  - id: phase0_access_check
    command: python hooks/access-check.py --audit-id ${audit_id}
    description: "Verify the manual access ledger after the live GSC and GA4 probes and the documented WordPress state"
    condition: $phase0_gsc_live_access.stdout != null && $phase0_ga4_live_access.stdout != null

  - id: phase0_client_validation
    command: python hooks/client-validation.py --audit-id ${audit_id} --domain ${domain}
    description: "Block cross-client contamination before the run starts"
    condition: $phase0_access_check.stdout != null

  - id: phase0_client_context
    command: python tools/client_context_gate.py --audit-id ${audit_id} --domain ${domain} --client-name "${client_name}" --brand "${brand}" --location "${location}" --service-area "${service_area}" --service-terms "${service_terms}" --industry "${industry}" --competitors "${competitors}" --priority-pages "${priority_pages}" --exclusions "${exclusions}" --cms-status "${cms_status}" --output ${client_context_output} --allow-generic-value ${allow_generic_client_context}
    description: "Persist and validate client intake context before crawl: brand, location, service area, core services, industry, competitors, priority pages, exclusions, and CMS status"
    condition: $phase0_client_validation.stdout != null

  - id: phase0_objectives_schema
    command: python tools/audit_objectives_db.py ensure-schema
    description: "Verify DB-backed audit-objective tables are available before objectives are persisted."
    failure_action: stop
    condition: $phase0_client_context.stdout != null

  - id: phase0_objective_scope
    command: python tools/audit_objectives_db.py upsert-objectives --audit-id ${audit_id} --campaign-id ${campaign_id} --domain ${domain} --objectives "${objectives}" --source phase0_intake
    description: "Persist confirmed business objectives, such as local store traffic or ecommerce sales, so downstream checks and recommendations map back to client goals."
    failure_action: stop
    condition: $phase0_objectives_schema.stdout != null

  - id: phase0_shopify_scope
    command: python tools/shopify_scope_gate.py --audit-id ${audit_id} --campaign-id ${campaign_id} --domain ${domain} --shopify-audit ${shopify_audit}
    description: "Mandatory Phase 0 Shopify/ecommerce scope gate. Blocks regular Lobster runs until [REDACTED_NAME] answers whether Shopify/ecommerce applies, then stores the answer in shopify_audit_scope."
    failure_action: stop
    condition: $phase0_objective_scope.stdout != null

  - id: phase0_shopify_db_schema
    command: python tools/shopify_audit_db.py verify-schema
    description: "Verify dedicated Shopify/ecommerce evidence tables are available before any crawl or module-specific evidence collection."
    failure_action: stop
    condition: $phase0_shopify_scope.stdout != null

  - id: phase0_scope_gate
    approval: "Phase 0 passed for ${client_name}. Confirm client context before crawl: brand=${brand}; location=${location}; service_area=${service_area}; service_terms=${service_terms}; industry=${industry}; competitors=${competitors}; objectives=${objectives}; priority_pages=${priority_pages}; exclusions=${exclusions}; cms_status=${cms_status}; shopify_audit=${shopify_audit}. If Shopify/ecommerce scope or objectives are wrong, reject and rerun with corrected values. Proceed with crawl + collection?"
    stdin: $phase0_shopify_db_schema.stdout
    description: "Explicit user approval checkpoint between Phase 0 validation/client intake and the fresh crawl"
    condition: $phase0_shopify_db_schema.stdout != null

  # ============================================================
  # Phase 1 — Crawl + foundation data
  # ============================================================
  - id: phase1_crawl
    command: python skills/seo-crawler/crawl.py ${domain} --max-pages ${max_pages} --output ${crawl_path} --store-html
    description: "Fresh crawl required immediately after scope gate approval. Store raw HTML so Phase 2 widget/content taggers are not blind."
    condition: $phase0_scope_gate.approved

  - id: phase1_crawl_canonical_compare
    command: python tools/crawl_canonical_compare.py --crawl ${crawl_path} --domain ${domain} --output ${crawl_compare_output}
    description: "Inspect where the raw crawl actually resolved before normalization so AI and later tools can compare actual host state to the normalization target"
    condition: $phase1_crawl.stdout != null

  - id: phase1_sitemap_coverage
    command: python hooks/sitemap-coverage.py --audit-id ${audit_id} --domain ${domain} --crawl ${crawl_path} --fix
    description: "Validate the crawler-generated sitemap audit from crawl JSON and fail on any remaining sitemap issues"
    condition: $phase1_crawl_canonical_compare.stdout != null

  - id: phase1_import_crawl
    command: python tools/import_crawl.py --audit-id ${audit_id} --crawl ${crawl_path} --domain ${domain} --campaign-id ${campaign_id}
    description: "Import crawl data into crawl_pages for this audit before DB URL normalization runs"
    condition: $phase1_sitemap_coverage.stdout != null

  - id: phase1_industry_sync
    command: python tools/industry_validator.py --audit-id ${audit_id} --db data/rankings.db --crawl ${crawl_path} --industry ${industry} --sync-client-industry
    description: "Resolve canonical industry from client metadata + crawl context and sync it to clients.industry when a specific vertical is detected"
    condition: $phase1_import_crawl.stdout != null

  - id: phase1_url_normalize
    command: python hooks/url-normalize.py --audit-id ${audit_id} --fix
    description: "Normalize imported audit URLs in the DB after crawl comparison and import"
    condition: $phase1_import_crawl.stdout != null && $phase1_industry_sync.stdout != null

  - id: phase1_location_model
    command: python tools/client_location_model.py --audit-id ${audit_id} --context ${client_context_output} --output ${location_model_output}
    description: "Build the Phase 0/1 client and page location-scope model from crawl + context before keyword mapping, semantic scoring, rewrite planning, internal-link intent checks, or implementation actions can rely on geography. Multi-location homepages must not inherit a single city/county from audit args."
    condition: $phase1_url_normalize.stdout != null && $phase0_client_context.stdout != null

  - id: phase1_technical_seo
    command: python tools/technical_seo_check.py --crawl ${crawl_path} --audit-id ${audit_id} --campaign-id ${campaign_id}
    description: "Technical SEO checks from crawl data"
    condition: $phase1_import_crawl.stdout != null

  - id: phase1_schema
    command: python tools/schema_validator.py --audit-id ${audit_id} --crawl ${crawl_path}
    description: "Schema validation"
    condition: $phase1_import_crawl.stdout != null

  - id: phase1_pagerank
    command: python skills/pagerank-power-series/pagerank.py --crawl ${crawl_path} --audit-id ${audit_id} --output ${pagerank_output} --client ${client_key} --campaign-id ${campaign_id}
    description: "Compute internal PageRank from the crawl"
    condition: $phase1_import_crawl.stdout != null

  - id: phase1_internal_links
    command: python tools/internal_link_depth_checker.py --audit-id ${audit_id} --campaign-id ${campaign_id} --crawl ${crawl_path} --client ${client_key}
    description: "Internal link depth + recommendation inventory"
    condition: $phase1_import_crawl.stdout != null && $phase1_pagerank.stdout != null

  - id: phase1_materialize_internal_link_actions
    command: python tools/materialize_internal_link_actions.py --audit-id ${audit_id} --wipe-existing
    description: "Persist PageRank-driven internal link actions into implementation_actions as exact source-page edit directions: page_url/source_url is the page to edit, target_url is destination only, with anchor text plus FIND/REPLACE payload."
    condition: $phase1_internal_links.stdout != null && $phase1_import_crawl.stdout != null && $phase1_pagerank.stdout != null

  - id: phase1_pagerank_action_payload_contract
    command: python hooks/pagerank-action-payload-contract.py --audit-id ${audit_id}
    description: "Block Lobster before Phase 2 if PageRank/internal-link action rows are target-page problem notes instead of exact source-page FIND/REPLACE edit directions."
    failure_action: stop
    condition: $phase1_materialize_internal_link_actions.stdout != null

  - id: phase1_redirects
    command: python tools/redirect_analyzer.py --audit-id ${audit_id} --campaign-id ${campaign_id} --crawl ${crawl_path} --client ${client_key} --db-only
    description: "Store redirect chains from crawl data"
    condition: $phase1_import_crawl.stdout != null

  - id: phase1_sitemaps
    command: python tools/sitemap_checker.py --crawl ${crawl_path} --audit-id ${audit_id}
    description: "Store sitemap vs crawl mismatches"
    condition: $phase1_import_crawl.stdout != null

  - id: phase1_redirect_verification
    command: python tools/verify_redirects.py --audit-id ${audit_id} --fix
    description: "Verify redirect behavior with Googlebot UA"
    condition: $phase1_redirects.stdout != null

  - id: phase1_gsc
    command: python tools/gsc_smart_pull.py --audit-id ${audit_id} --campaign-id ${campaign_id} --db data/rankings.db --max-rows 500000
    description: "Pull GSC data into DB before analytics/orphan analysis"
    condition: $phase1_import_crawl.stdout != null

  - id: phase1_ga4
    command: python tools/ga4_pull_to_db.py --client ${client_key} --audit-id ${audit_id} --campaign-id ${campaign_id} --crawl ${crawl_path} --max-rows 0
    description: "Pull GA4 data into DB before analytics/orphan analysis"
    condition: $phase1_import_crawl.stdout != null

  - id: phase1_rankings
    command: python skills/aa-ranking-pull/pull_rankings.py --campaign ${campaign_id} --campaign-id ${campaign_id} --days ${rankings_days} --audit-id ${audit_id} --client-name ${client_key} --domain ${domain}
    description: "Pull Agency Analytics keyword rankings into DB before keyword mapping and downstream analysis"
    condition: $phase1_import_crawl.stdout != null

  - id: phase1_keyword_mapper
    command: python skills/keyword-page-mapper/map_keywords.py --audit-id ${audit_id} --campaign-id ${campaign_id} --crawl ${crawl_path} --client ${client_key} --db data/rankings.db
    description: "Map keywords to intended URLs using both AA rankings and GSC query data before analytics/smart analysis"
    condition: $phase1_import_crawl.stdout != null && $phase1_gsc.stdout != null && $phase1_rankings.stdout != null && $phase1_location_model.stdout != null

  - id: phase1_foundation_gate
    command: python tools/verify_pipeline_output.py --audit-id ${audit_id} --campaign-id ${campaign_id} --phase 1
    description: "Foundation gate before analytics/smart analysis"
    failure_action: stop
    condition: $phase1_redirect_verification.stdout != null && $phase1_pagerank.stdout != null && $phase1_internal_links.stdout != null && $phase1_import_crawl.stdout != null && $phase1_materialize_internal_link_actions.stdout != null && $phase1_pagerank_action_payload_contract.stdout != null && $phase1_gsc.stdout != null && $phase1_ga4.stdout != null && $phase1_rankings.stdout != null && $phase1_location_model.stdout != null && $phase1_keyword_mapper.stdout != null

  - id: phase1_confusion_sweep_pre_suggestion
    command: python tools/audit_confusion_sweep.py --audit-id ${audit_id} --db data/rankings.db --stage pre-suggestion --industry ${industry} --brand "${brand}" --crawl ${crawl_path} --output ${confusion_sweep_pre_suggestion_output}
    description: "Block smart suggestion generation if Phase 1 source rows already contain cross-client, cross-industry, keyword-target, protected-module, or stale renderable confusion risks"
    failure_action: stop
    condition: $phase1_foundation_gate.stdout != null

  - id: phase1_approval
    approval: "Phase 1 foundation is done for ${client_name}. Crawl, import, URL normalization, Phase 0/1 client/page location model, sitemap coverage, schema, internal links, DB-backed link materialization, PageRank, redirect verification, GSC data, GA4 data, AA rankings, keyword mapping, and the pre-suggestion confusion sweep are clean in DB. Proceed to analytics + smart analysis?"
    stdin: $phase1_confusion_sweep_pre_suggestion.stdout
    condition: $phase1_confusion_sweep_pre_suggestion.stdout != null

  # ============================================================
  # Phase 2 — Analytics + smart analysis
  # ============================================================
  - id: phase2_page_classification
    command: python tools/page_classifier.py --crawl ${crawl_path} --audit-id ${audit_id} --clean-recs
    description: "Classify service/product/blog/system pages"
    condition: $phase1_approval.approved

  - id: phase2_keyword_targets_initial
    command: python tools/page_keyword_target_selector.py --audit-id ${audit_id} --campaign-id ${campaign_id} --db data/rankings.db --wipe-existing
    description: "Initial GSC + AA keyword target selection. Abstention is allowed; stale/bad stored targets are cleared."
    condition: $phase2_page_classification.stdout != null && $phase1_gsc.stdout != null && $phase1_rankings.stdout != null

  - id: phase2_keyword_ads_fallback
    command: python tools/keyword_ads_fallback_enricher.py --audit-id ${audit_id} --campaign-id ${campaign_id} --db data/rankings.db --service-terms "${service_terms}" --sleep-seconds ${keyword_ads_sleep_seconds} --output ${keyword_ads_fallback_output}
    description: "Use Google Ads historical metrics only for pages that still abstained after GSC + AA selection, storing fallback/enrichment metrics per page"
    condition: $phase2_keyword_targets_initial.stdout != null

  - id: phase2_keyword_targets
    command: python tools/page_keyword_target_selector.py --audit-id ${audit_id} --campaign-id ${campaign_id} --db data/rankings.db --wipe-existing
    description: "Final keyword target selection after Google Ads fallback/enrichment. Downstream tools consume only this rerun."
    condition: $phase2_keyword_ads_fallback.stdout != null

  - id: phase2_keyword_target_quality
    command: python tools/keyword_target_quality_gate.py --audit-id ${audit_id} --domain ${domain} --db data/rankings.db --output ${keyword_targets_output}
    description: "Export keyword target QA and block only stale or untrusted selected targets before downstream rewrite/semantic planning"
    failure_action: stop
    condition: $phase2_keyword_targets.stdout != null

  - id: phase2_thin_content
    command: python tools/thin_content_detector.py --audit-id ${audit_id} --campaign-id ${campaign_id} --crawl ${crawl_path} --client ${client_key}
    description: "Thin content detection"
    condition: $phase1_approval.approved

  - id: phase2_orphans
    command: python tools/orphan_detector.py --audit-id ${audit_id} --campaign-id ${campaign_id} --crawl ${crawl_path} --client ${client_key}
    description: "Orphan page detection"
    condition: $phase1_approval.approved && $phase1_gsc.stdout != null && $phase1_ga4.stdout != null

  - id: phase2_pagespeed
    command: python tools/pagespeed_check.py --crawl ${crawl_path} --audit-id ${audit_id} --top ${pagespeed_top_n} --batch-size ${pagespeed_batch_size} --request-delay ${pagespeed_request_delay}
    description: "PageSpeed analysis on homepage + top classified service pages with low-concurrency throttling"
    condition: $phase2_orphans.stdout != null

  - id: phase2_backlinks_aa
    command: python tools/backlink_profiler.py --audit-id ${audit_id} --campaign-id ${campaign_id} --crawl ${crawl_path} --client ${client_key}
    description: "Backlink pull from Agency Analytics"
    condition: $phase1_approval.approved

  - id: phase2_backlinks_semrush
    command: python tools/semrush_backlink_pull.py --audit-id ${audit_id} --domain ${domain}
    description: "Backlink pull from SEMrush browser profile"
    condition: $phase1_approval.approved

  - id: phase2_competitor_overview
    command: python tools/semrush_competitor_overview.py --audit-id ${audit_id} --domain ${domain}
    description: "Collect direct-rendered SEMrush competitor overview data for the site-wide competitor section before doc generation"
    condition: $phase1_approval.approved

  - id: phase2_spyfu_competitor_overview
    command: python tools/spyfu_competitor_overview.py --audit-id ${audit_id} --domain ${domain}
    description: "Collect SpyFu competitor overview data as a second competitive source for the site-wide competitor section before doc generation"
    condition: $phase2_competitor_overview.stdout != null

  - id: phase2_url_inspection
    command: python tools/refresh_priority_url_inspections.py --audit-id ${audit_id} --client ${client_key} --top-blogs 10
    description: "Run GSC URL inspection on homepage, service pages, and top blogs instead of the full site"
    condition: $phase1_gsc.stdout != null

  - id: phase2_content_uniqueness
    command: python tools/content_uniqueness_check.py --audit-id ${audit_id} --campaign-id ${campaign_id} --crawl ${crawl_path} --client ${client_key}
    description: "Content uniqueness check"
    condition: $phase1_approval.approved

  - id: phase2_widget_detection
    command: python tools/widget_detector.py --audit-id ${audit_id} --campaign-id ${campaign_id} --crawl ${crawl_path} --client ${client_key} --db data/rankings.db
    description: "Detect widget-heavy content patterns that affect rewrite and remediation planning"
    condition: $phase1_approval.approved

  - id: phase2_widget_tagger
    command: python tools/widget_content_tagger.py --crawl ${crawl_path} --audit-id ${audit_id} --db
    description: "Persist widget-detection tags to DB for pipeline completeness and downstream filtering"
    condition: $phase2_widget_detection.stdout != null

  - id: phase2_entity_graph
    command: python tools/entity_analyzer.py full --urls ${entity_seed_urls} --cache ${entity_cache} --output ${entity_output} --crawl ${crawl_path}
    description: "Build domain entity graph from representative URLs when a seed set is explicitly wired through a supported gate"
    condition: false

  - id: phase2_page_entities_v4
    command: python tools/entity_analyzer_wrapper.py --audit-id ${audit_id} --campaign-id ${campaign_id} --crawl ${crawl_path} --client ${client_key} --db data/rankings.db --cache ${entity_cache} --top-blogs 10 --wipe-existing
    description: "Populate page_entities through the dedicated v4 wrapper so entity rows are rebuilt cleanly before gap analysis"
    condition: $phase1_approval.approved

  - id: phase2_entity_gaps
    command: python tools/entity_gap_analyzer.py --audit-id ${audit_id} --campaign ${campaign_id} --crawl ${crawl_path} --pagerank ${pagerank_output} --top-blogs 10 --skip-page-entities
    description: "Entity gap analysis using scoped audit pages plus top blogs, without letting legacy page-entity writes override the v4 wrapper output"
    condition: $phase1_pagerank.stdout != null && $phase2_page_entities_v4.stdout != null

  - id: phase2_entity_influence
    command: python tools/entity_influence_planner.py --audit-id ${audit_id} --campaign-id ${campaign_id} --db data/rankings.db --wipe-existing
    description: "Build site-level and page-level entity guidance after keyword targets and entity extraction, before semantic brief generation"
    condition: $phase2_keyword_target_quality.stdout != null && $phase2_page_entities_v4.stdout != null && $phase2_entity_gaps.stdout != null

  - id: phase2_semantic_score
    command: python skills/semantic-seo-audit/scripts/semantic_score.py ${crawl_path} "${brand}" "${location}" --service-terms "${service_terms}" --db-store --audit-id ${audit_id} --campaign-id ${campaign_id}
    description: "Semantic scoring and semantic recommendation generation"
    condition: $phase1_approval.approved

  - id: phase2_semantic_triples
    command: python tools/semantic_triple_extractor.py --audit-id ${audit_id} --crawl ${crawl_path} --brand "${brand}" --location "${location}"
    description: "Extract subject-predicate-object triples per page"
    condition: $phase2_semantic_score.stdout != null

  - id: phase2_qrg
    command: python tools/qrg_scorer.py --audit-id ${audit_id} --campaign-id ${campaign_id} --crawl ${crawl_path} --client ${client_key} --industry ${industry}
    description: "QRG / E-E-A-T scoring"
    condition: $phase1_approval.approved

  - id: phase2_abcd
    command: python tools/abcd_scorer.py --audit-id ${audit_id} --campaign-id ${campaign_id} --crawl ${crawl_path} --client ${client_key} ${abcd_mode_flag}
    description: "ABCD creative scoring"
    condition: $phase1_approval.approved

  - id: phase2_content_relevance
    command: python tools/content_relevance_analyzer.py --audit-id ${audit_id} --campaign-id ${campaign_id} --domain ${domain} --crawl ${crawl_path} --db data/rankings.db --industry ${industry}
    description: "Content relevance analysis"
    condition: $phase1_approval.approved

  - id: phase2_linguistic_context
    command: python tools/linguistic_context_mapper.py score --audit-id ${audit_id} --crawl ${crawl_path} --industry ${industry} --service "${service_terms}" --location "${location}" --top-blogs 10
    description: "Mandatory linguistic context scoring for the scoped audit URLs"
    condition: $phase1_approval.approved

  - id: phase2_cannibalization
    command: python tools/cannibalization_detector.py --audit-id ${audit_id} --campaign-id ${campaign_id} --crawl ${crawl_path} --client ${client_key}
    description: "Keyword cannibalization detection. SW-2 must prefer focused side-audit JSON when present and render side-audit metrics/conflicts as readable tables, never raw nested JSON/list/dict bullets."
    condition: $phase1_gsc.stdout != null

  - id: phase2_topical_authority
    command: python tools/topical_authority_mapper.py --audit-id ${audit_id} --campaign-id ${campaign_id} --crawl ${crawl_path} --client ${client_key}
    description: "Topical authority mapping"
    condition: $phase1_approval.approved

  - id: phase2_discover
    command: python tools/discover_audit.py --audit-id ${audit_id}
    description: "Discover readiness scoring for blog content"
    condition: $phase2_page_classification.stdout != null

  - id: phase2_geo
    command: python tools/geo_scorer.py --audit-id ${audit_id} --campaign-id ${campaign_id} --crawl ${crawl_path} --client ${client_key}
    description: "GEO / AI visibility scoring"
    condition: $phase1_approval.approved

  - id: phase2_competitor_serp
    command: python tools/competitor_serp_analyzer.py --audit-id ${audit_id} --campaign-id ${campaign_id} --crawl ${crawl_path} --client ${client_key}
    description: "Competitor SERP analysis"
    condition: $phase1_approval.approved

  - id: phase2_objective_fit
    command: python tools/objective_fit_checker.py --audit-id ${audit_id} --campaign-id ${campaign_id} --domain ${domain}
    description: "Evaluate declared audit objectives against collected evidence. Local-store objectives check location pages, local-discovery copy, local schema, and internal-link support, then write objective-mismatch recommendations."
    condition: $phase2_competitor_serp.stdout != null && $phase1_schema.stdout != null && $phase1_internal_links.stdout != null && $phase2_content_relevance.stdout != null

  - id: phase2_disposition
    command: python tools/content_disposition.py --audit-id ${audit_id}
    description: "Disposition engine for keep/refresh/rewrite/merge decisions"
    condition: $phase2_content_relevance.stdout != null && $phase2_qrg.stdout != null && $phase2_objective_fit.stdout != null

  - id: phase2_synthesis
    command: python tools/audit_synthesis.py --audit-id ${audit_id} --domain ${domain}
    description: "Cross-page synthesis and site-wide recommendation generation"
    condition: $phase2_disposition.stdout != null

  - id: phase2_semantic_brief_materialization
    command: python tools/materialize_semantic_briefs.py --audit-id ${audit_id} --campaign-id ${campaign_id} --db data/rankings.db --brand "${brand}" --service "${service_terms}" --wipe-existing
    description: "Persist semantic planner briefs for eligible actionable pages. Regeneration contract: briefs must consume current copy, canonical editable page identity, selected keyword/page role, entity guidance/gaps, semantic triples, context gaps, and SEO skill rules; no generic prompt-only rewrites and no dirty URL/nav/duplicated-H1 labels."
    condition: $phase2_synthesis.stdout != null && $phase2_linguistic_context.stdout != null && $phase2_semantic_triples.stdout != null && $phase2_entity_influence.stdout != null && $phase1_location_model.stdout != null

  - id: phase2_semantic_action_materialization
    command: python tools/materialize_semantic_actions.py --audit-id ${audit_id} --campaign-id ${campaign_id} --db data/rankings.db --wipe-existing
    description: "Map semantic briefs into implementation_actions rewrite families and semantic_triple_add rows. Actions must be implementation-ready, page-specific, modify-existing-first, based on canonical page/H1 context, and free of duplicate semantic support already present in opening/body copy. Do not write semantic support ADD text that is merely an instruction to add copy; write the actual copy."
    condition: $phase2_semantic_brief_materialization.stdout != null

  - id: phase2_action_orchestrator
    command: python tools/implementation_action_orchestrator.py --audit-id ${audit_id} --campaign-id ${campaign_id} --crawl ${crawl_path} --client ${client_key} --scope-mode ${action_scope_mode} --budget-mode ${action_budget_mode} --rewrite-depth ${action_rewrite_depth} --generation-provider claude_cli --rewrite-page-mode auto --force-rewrite-regeneration --execute
    description: "Generate normalized implementation_actions beyond internal links. Forced rewrite regeneration must use semantic triples/entity/context data, canonical editable page identity, the SEO/semantic skill rules, anti-AI-slop filters, full header inventory, full H1-H6 rewrite/keep matrix expectations, visible H3-H6 recommendation expectations, dirty-label rejection, actual-copy-not-meta-instruction validation, and duplicate checks before actions are allowed downstream."
    condition: $phase2_synthesis.stdout != null && $phase1_location_model.stdout != null

  - id: phase2_action_family_enrichment
    command: python tools/enrich_action_families.py --audit-id ${audit_id}
    description: "Fill missing actionable fields in generated implementation action families without creating duplicate/boilerplate page support. Enrichment must preserve source semantic triples, canonical H1/page identity, and modify-existing-first placement reasons; it must not invent support labels from URL slugs, nav text, or duplicated crawl H1 fragments."
    condition: $phase2_action_orchestrator.stdout != null && $phase2_semantic_action_materialization.stdout != null

  - id: phase2_h2_h1_distinctness_gate
    command: python hooks/h2-h1-distinctness.py --audit-id ${audit_id} --db data/rankings.db
    description: "Block downstream generation if H2 rewrite payloads merely restate the page H1/title instead of subdividing it into specific subtopics"
    failure_action: stop
    condition: $phase2_action_family_enrichment.stdout != null && $phase2_semantic_action_materialization.stdout != null

  - id: phase2_casey_defaults_gate
    command: python hooks/casey-defaults-required.py --audit-id ${audit_id}
    description: "Block downstream generation unless semantic briefs are the default source of truth for priority-page title/meta/H1/H2/opening/triple actions"
    failure_action: stop
    condition: $phase2_h2_h1_distinctness_gate.stdout != null && $phase2_semantic_action_materialization.stdout != null

  - id: phase2_rec_enrichment
    command: python tools/rec_enricher.py --audit-id ${audit_id} --crawl ${crawl_path} --db data/rankings.db
    description: "Enrich recommendations with crawl context before cleanup and quality gates"
    condition: $phase2_casey_defaults_gate.stdout != null

  - id: phase2_rec_spot_check
    command: python tools/rec_spot_check.py --audit-id ${audit_id} --db data/rankings.db --domain ${domain} --samples ${spot_check_samples}
    description: "Sample recommendations across source tools and block on obvious quality failures"
    failure_action: stop
    condition: $phase2_rec_enrichment.stdout != null

  - id: phase2_h1_h2_rewriter
    command: python tools/h1_h2_rewriter.py --audit-id ${audit_id} --crawl ${crawl_path} --db data/rankings.db
    description: "Generate heading rewrite payloads using the H2 V5.3 prompt rules: keep valid topical/entity H2s, ignore or demote CTA/template/proof/navigation H2s instead of fabricating topical rewrites, preserve product/entity terms, and avoid unsupported high-risk topics. Final Section 7 rendering is still controlled by tools/generate_implementation_guide.py's V5.3 decision layer."
    condition: $phase2_rec_spot_check.stdout != null

  - id: phase2_post_rec_cleanup
    command: python tools/post_rec_cleanup.py --audit-id ${audit_id} --domain ${domain} --crawl ${crawl_path} --db data/rankings.db
    description: "Run post-recommendation cleanup before completeness and doc-quality gates"
    condition: $phase2_h1_h2_rewriter.stdout != null

  - id: phase2_shopify_template_worklist
    command: python tools/materialize_shopify_template_worklist.py --audit-id ${audit_id} --campaign-id ${campaign_id} --domain ${domain}
    description: "Materialize SHOP-1 Shopify template/component worklist rows into implementation_actions before rendering. Lobster must own the developer template map at the source layer, not as a renderer patch."
    failure_action: stop
    condition: $phase2_post_rec_cleanup.stdout != null

  - id: phase2_shopify_template_worklist_contract
    command: python hooks/shopify-template-worklist-contract.py --audit-id ${audit_id}
    description: "Block Shopify Lobster runs unless the template/component worklist exists as source-layer implementation_actions rows with edit_surface, Liquid/theme surface, work-to-fix, and evidence-count payloads."
    failure_action: stop
    condition: $phase2_shopify_template_worklist.stdout != null

  - id: phase2_rec_completeness
    command: python tools/rec_completeness_check.py --audit-id ${audit_id} --domain ${domain} --db data/rankings.db
    description: "Block doc generation if recommendation coverage is incomplete"
    failure_action: stop
    condition: $phase2_post_rec_cleanup.stdout != null && $phase2_shopify_template_worklist_contract.stdout != null

  - id: phase2_modify_existing_first_gate
    command: python hooks/modify-existing-first.py --audit-id ${audit_id}
    description: "Block downstream generation if content actions skip modify-existing-first without explicit justification"
    failure_action: stop
    condition: $phase2_rec_completeness.stdout != null

  - id: phase2_rewrite_generation
    command: python tools/rewrite_generator.py --audit-id ${audit_id} --crawl ${crawl_path} --db data/rankings.db --industry ${industry}
    description: "Legacy compatibility rewrite pass for content_rewrites while the action-framework renderer finishes migration"
    condition: $phase2_modify_existing_first_gate.stdout != null

  - id: phase2_industry_consistency_gate
    command: python hooks/industry-consistency.py --audit-id ${audit_id} --db data/rankings.db --crawl ${crawl_path}
    description: "Block cross-industry contamination before rewrite/doc gates"
    failure_action: stop
    condition: $phase2_content_relevance.stdout != null && $phase2_rewrite_generation.stdout != null && $phase2_semantic_action_materialization.stdout != null && $phase2_action_family_enrichment.stdout != null && $phase2_modify_existing_first_gate.stdout != null

  - id: phase2_confusion_sweep_generated_source
    command: python tools/audit_confusion_sweep.py --audit-id ${audit_id} --db data/rankings.db --stage generated-source --industry ${industry} --brand "${brand}" --crawl ${crawl_path} --output ${confusion_sweep_generated_source_output}
    description: "Block doc-generation gates if generated source rows contain cross-client, cross-industry, keyword-target, protected-module, or stale renderable confusion risks"
    failure_action: stop
    condition: $phase2_industry_consistency_gate.stdout != null

  - id: phase2_rewrites_gate
    command: python hooks/rewrites-required.py --audit-id ${audit_id}
    description: "Block doc generation until rewrite coverage exists for priority pages"
    failure_action: stop
    condition: $phase2_confusion_sweep_generated_source.stdout != null

  - id: phase2_future_state_rewrite_composer_gate
    command: python hooks/future-state-rewrite-composer.py --audit-id ${audit_id} --db data/rankings.db
    description: "Block doc generation unless content_rewrites and implementation_actions compose into one cumulative future-state page model. Same-FIND suggestions must be merged or cumulative at the source layer before rendering."
    failure_action: stop
    condition: $phase2_rewrites_gate.stdout != null

  - id: phase2_triple_cascade_gate
    command: python hooks/triple-cascade-check.py --audit-id ${audit_id} --domain ${domain}
    description: "Block doc generation if service/home pages are missing semantic triples or semantic_triple_add coverage"
    failure_action: stop
    condition: $phase2_future_state_rewrite_composer_gate.stdout != null

  - id: phase2_semantic_collision_gate
    command: python hooks/semantic-triple-collision-check.py --audit-id ${audit_id}
    description: "Block doc generation if semantic materialization would create duplicate or competing same-paragraph replacements; repeating suggestions must be fixed at source, not cleaned in the rendered doc"
    failure_action: stop
    condition: $phase2_triple_cascade_gate.stdout != null

  - id: phase2_pre_doc_quality_gate
    command: python hooks/pre-doc-quality-gate.py --audit-id ${audit_id} --db data/rankings.db
    description: "Run the old pipeline's recommendation quality gate before Lobster doc generation"
    failure_action: stop
    condition: $phase2_semantic_collision_gate.stdout != null

  - id: phase2_competitor_data_gate
    command: python hooks/competitor-data-required.py --audit-id ${audit_id} --domain ${domain}
    description: "Blocking competitor-analysis gate: require SEMrush and SpyFu competitor overview rows before any implementation doc can be generated"
    failure_action: stop
    condition: $phase2_pre_doc_quality_gate.stdout != null && $phase2_competitor_overview.stdout != null && $phase2_spyfu_competitor_overview.stdout != null

  - id: phase2_data_gate
    command: python hooks/pipeline-completeness.py --audit-id ${audit_id}
    description: "DB completeness gate before document generation"
    failure_action: stop
    condition: $phase2_synthesis.stdout != null && $phase2_linguistic_context.stdout != null && $phase2_semantic_triples.stdout != null && $phase2_semantic_brief_materialization.stdout != null && $phase2_semantic_action_materialization.stdout != null && $phase2_url_inspection.stdout != null && $phase1_rankings.stdout != null && $phase2_backlinks_aa.stdout != null && $phase2_backlinks_semrush.stdout != null && $phase2_competitor_overview.stdout != null && $phase2_spyfu_competitor_overview.stdout != null && $phase2_objective_fit.stdout != null && $phase2_competitor_data_gate.stdout != null && $phase2_rewrites_gate.stdout != null && $phase2_future_state_rewrite_composer_gate.stdout != null && $phase2_triple_cascade_gate.stdout != null && $phase2_semantic_collision_gate.stdout != null && $phase2_pre_doc_quality_gate.stdout != null && $phase2_action_family_enrichment.stdout != null && $phase2_h2_h1_distinctness_gate.stdout != null && $phase2_page_entities_v4.stdout != null && $phase2_widget_tagger.stdout != null && $phase2_keyword_targets.stdout != null && $phase2_keyword_target_quality.stdout != null && $phase2_entity_influence.stdout != null && $phase2_industry_consistency_gate.stdout != null && $phase2_confusion_sweep_generated_source.stdout != null && $phase2_shopify_template_worklist_contract.stdout != null

  - id: phase2_link_duplicate_gate
    command: python hooks/link-no-duplicate.py --audit-id ${audit_id}
    description: "Block generation if internal link source data includes targets already linked in body content"
    failure_action: stop
    condition: $phase2_data_gate.stdout != null

  - id: phase2_verification
    command: python tools/verify_pipeline_output.py --audit-id ${audit_id} --campaign-id ${campaign_id} --phase 2
    description: "Verify Phase 2 analysis, including direct-rendered SEMrush and SpyFu competitor overview data, before document generation"
    failure_action: stop
    condition: $phase2_link_duplicate_gate.stdout != null && $phase2_competitor_overview.stdout != null && $phase2_spyfu_competitor_overview.stdout != null && $phase2_competitor_data_gate.stdout != null

  - id: phase2_approval
    approval: "Phase 2 analysis is complete for ${client_name}. This run now has AA rankings, page keyword targets with QA export/gate, a Phase 0/1 client/page location model, AA backlinks, SEMrush backlinks, SEMrush competitor overview data, SpyFu competitor overview data, v4 page entities or an explicit GCP-key-unavailable skip path, entity gaps or an explicit GCP-key-unavailable skip path, site/page entity guidance, widget detection tags, QRG, ABCD, semantic triples, linguistic context, semantic rewrite briefs, semantic implementation actions, H2/H1 distinctness validation so H2s subdivide rather than repeat H1s, Casey-default enforcement for priority-page title/meta/H1/H2/opening/triple payloads, recommendation enrichment, spot-check validation, heading rewrites, cleanup/completeness coverage, rewrite coverage, generated implementation actions in DB, Shopify template/component worklist rows materialized in implementation_actions when Shopify scope applies, source-level future-state rewrite composer validation, and a generated-source confusion sweep that blocks cross-client/cross-industry/stale-source/protected-module/keyword-target confusion before document generation. Rewrite regeneration must have used the semantic source-of-truth contract BEFORE suggestions were generated: current copy + canonical editable page identity/current H1/approved H1 + full headers + keyword/page role + page-owned location scope + entity/triple/context gaps + no-AI-slop SEO skill rules + dirty-label rejection + actual-copy-not-meta-instruction validation + duplicate checks + modify-existing-first placement. Direct-rendered site-wide competitor data and pre-doc recommendation quality have also been verified before doc generation. Proceed to v2 document generation?"
    stdin: $phase2_verification.stdout
    condition: $phase2_verification.stdout != null

  # ============================================================
  # Phase 3 — Template v2 document generation
  # ============================================================
  - id: phase3_refresh_priority_url_inspection
    command: python tools/refresh_priority_url_inspections.py --audit-id ${audit_id} --client ${client_key}
    description: "Refresh GSC URL Inspection data for the main-doc page set before generation"
    condition: $phase2_approval.approved

  - id: phase3_refresh_full_url_inspection
    command: python tools/refresh_priority_url_inspections.py --audit-id ${audit_id} --client ${client_key} --include-all
    description: "Refresh GSC URL Inspection data for the full doc page set before generation"
    condition: false

  - id: phase3_generate_priority_doc
    command: python tools/generate_implementation_guide.py --audit-id ${audit_id} --domain ${domain} --output ${output_md} --pipeline --validate --docx
    description: "Generate the template v2 implementation guide through the production renderer, including the H2 V5.3 Section 7 decision layer for H2 rewrite/suppress/demote handling."
    condition: $phase3_refresh_priority_url_inspection.stdout != null && "${shopify_audit}" != "true"

  - id: phase3_generate_priority_doc_shopify
    command: python tools/generate_implementation_guide.py --audit-id ${audit_id} --domain ${domain} --output ${output_md} --pipeline --validate --docx --shopify
    description: "Generate the template v2 implementation guide with the conditional Shopify/ecommerce add-on enabled because Phase 0 confirmed shopify_audit=true."
    condition: $phase3_refresh_priority_url_inspection.stdout != null && "${shopify_audit}" == "true"

  - id: phase3_generate_full_doc
    command: python tools/generate_implementation_guide.py --audit-id ${audit_id} --domain ${domain} --output ${output_md} --all --pipeline --validate --docx
    description: "Generate the template v2 full-site implementation guide through the production renderer, including the H2 V5.3 Section 7 decision layer for H2 rewrite/suppress/demote handling."
    condition: $phase3_refresh_full_url_inspection.stdout != null && "${shopify_audit}" != "true"

  - id: phase3_generate_full_doc_shopify
    command: python tools/generate_implementation_guide.py --audit-id ${audit_id} --domain ${domain} --output ${output_md} --all --pipeline --validate --docx --shopify
    description: "Generate the template v2 full-site implementation guide with the conditional Shopify/ecommerce add-on enabled because Phase 0 confirmed shopify_audit=true."
    condition: $phase3_refresh_full_url_inspection.stdout != null && "${shopify_audit}" == "true"

  - id: phase3_doc_output_guardrails
    command: python hooks/doc-output-guardrails.py ${output_md} --audit-id ${audit_id}
    description: "Block generic extraction CTAs, internal LLM phrasing, and generic internal-link fallback text before the full hook suite runs"
    failure_action: stop
    condition: $phase3_generate_priority_doc.stdout != null || $phase3_generate_full_doc.stdout != null || $phase3_generate_priority_doc_shopify.stdout != null || $phase3_generate_full_doc_shopify.stdout != null

  - id: phase3_opening_content_collision_gate
    command: python hooks/opening-content-collision-check.py --audit-file ${output_md} --audit-id ${audit_id}
    description: "Block rendered docs where Section 8 repeats the same opening paragraph rewrite as a legacy content rewrite"
    failure_action: stop
    condition: $phase3_doc_output_guardrails.stdout != null

  - id: phase3_semantic_content_collision_gate
    command: python hooks/semantic-content-collision-check.py --audit-file ${output_md} --audit-id ${audit_id}
    description: "Block rendered docs where Section 8 repeats or conflicts on the same paragraph, including Comprehensive Content Implementation support items with identical FIND text but different non-cumulative REPLACE WITH values"
    failure_action: stop
    condition: $phase3_opening_content_collision_gate.stdout != null

  - id: phase3_rewrite_semantic_coverage_gate
    command: python hooks/rewrite-semantic-coverage.py --audit-id ${audit_id} --file ${output_md}
    description: "Block rendered docs where semantic/entity/context rows were collected but not operationalized into full H1-H6 heading inventory, one full H1-H6 rewrite/keep implementation matrix, headline-formula H2-H6 rewrites where needed, and rich Section 8 semantic/body support items"
    failure_action: stop
    condition: $phase3_semantic_content_collision_gate.stdout != null

  - id: phase3_rewrite_duplicate_quality_gate
    command: python hooks/rewrite-duplicate-quality.py --audit-id ${audit_id} --file ${output_md}
    description: "Block templated or duplicate Section 8 semantic/body support: repeated service-area boilerplate, generic 'Brand provides X services' lines, and support items duplicated inside opening rewrites"
    failure_action: stop
    condition: $phase3_rewrite_semantic_coverage_gate.stdout != null

  - id: phase3_pagerank_examples_gate
    command: python hooks/pagerank-examples-required.py --audit-id ${audit_id} --file ${output_md}
    description: "Block generated docs unless every DB-backed PageRank/internal-link action has a visible source-page Link TO, anchor, FIND, and REPLACE implementation example"
    failure_action: stop
    condition: $phase3_rewrite_duplicate_quality_gate.stdout != null

  - id: phase3_h2_h6_decision_gate
    command: python hooks/h2-h6-decision-coverage.py --audit-id ${audit_id} --file ${output_md}
    description: "Block generated docs unless every crawled H2-H6 heading has a visible Section 7 keep/rewrite/demote/plan decision, with template lower headings demoted instead of kept as SEO headings"
    failure_action: stop
    condition: $phase3_pagerank_examples_gate.stdout != null

  - id: phase3_geo_content_quality_gate
    command: python hooks/geo-content-quality-gate.py --audit-id ${audit_id} --file ${output_md}
    description: "Block generated docs when content recommendations are not AI-answer/citation-ready or contain unsupported absolute claim language"
    failure_action: stop
    condition: $phase3_h2_h6_decision_gate.stdout != null

  - id: phase3_shopify_template_worklist_contract
    command: python hooks/shopify-template-worklist-contract.py --audit-id ${audit_id}
    description: "Re-check the source-layer Shopify template/component worklist immediately before the full delivery hook suite."
    failure_action: stop
    condition: $phase3_geo_content_quality_gate.stdout != null

  - id: phase3_hook_gate
    command: python tools/run_hooks.py --audit-id ${audit_id} --domain ${domain} --file ${output_md} --crawl-dir ${crawl_dir} --brand "${brand}"
    description: "Run the full pre-delivery hook suite on the generated markdown, including H2-H6 Suggestions expectations, per-heading H2-H6 decision coverage, PageRank/internal-link source-page FIND/REPLACE examples for every DB-backed action, SW-2 side-audit cannibalization consistency/readability expectations, rewrite-semantic-coverage, rewrite-duplicate-quality, same-FIND semantic support collision protection, opening-vs-content duplicate detection, semantic-vs-content duplicate detection, GEO/content quality checks for citation-ready answer copy and unsupported claim language, LLM readability checks (grounding coverage, self-containment, anchorable statements, DRY), and doc-payload coverage scoped to the packaged doc bucket instead of every crawled page"
    failure_action: stop
    condition: $phase3_h2_h6_decision_gate.stdout != null && $phase3_shopify_template_worklist_contract.stdout != null

  - id: phase3_doc_review
    command: python tools/doc_review.py --doc ${output_md} --audit-id ${audit_id} --db data/rankings.db --crawl ${crawl_path}
    description: "Run the old pipeline's document review pass before marking the doc ready"
    failure_action: stop
    condition: $phase3_hook_gate.stdout != null

  - id: phase3_final_gate
    approval: "Template v2 doc generation passed. Hooks and doc review ran on ${output_md}. This workflow assumes the [REDACTED_NAME] safeguards: no dirty intermediate export, no chain-only redirect claims, action-framework-aware coverage, homepage/root normalization, primary-doc page-type filtering, homepage/service/other page ordering, merged PageRank plus Internal Links section behavior, PageRank/internal-link source-page FIND/REPLACE examples for every DB-backed action, per-heading H2-H6 decision coverage with template lower headings demoted instead of kept as SEO headings, Shopify SHOP-1 template/component worklist materialized in implementation_actions before rendering when Shopify scope applies, fresh URL inspection data before doc generation, verified direct-rendered site-wide data like competitor overview before regen, SW-2 side-audit cannibalization evidence rendered as readable metrics/conflict tables instead of raw JSON bullets, Casey-style semantic briefs as the default source for key rewrite sections, latest-state rendering instead of stale first-row selection, Section 7 H2-H6 Suggestions with actionable recs first and no-change headings separated, no filler WHY/no REPLACE WITH KEEP AS-IS on no-change headings, headline-formula H2-H6 suggestions where rewrites are needed, source-layer same-FIND Section 8 support merging so repeated paragraph suggestions become one cumulative replacement, rendered same-FIND semantic-content-collision protection so parallel replacements for the same FIND fail before review, opening-vs-content collision protection so opening rewrites cannot echo again as legacy content rewrites, rewrite-semantic-coverage so full headers + Section 8 semantic/body support are actually rendered, rewrite-duplicate-quality so templated/repeated/generic support sentences fail before delivery, GEO/content quality gate so substantial generated content is answer-first/citation-ready and unsupported absolute claims are blocked, doc-payload coverage scoped to the real packaged doc bucket instead of every crawled page, and the old pipeline's pre-doc quality/doc-review passes. Mark the run ready for [REDACTED_NAME] review?"
    stdin: $phase3_doc_review.stdout
    condition: $phase3_doc_review.stdout != null

  - id: phase3_upload_scope_gate
    approval: "HARD RULE BEFORE ANY DRIVE UPLOAD OR DELIVERY: explicitly choose the upload scope for ${client_name}. Should we upload (1) the entire document, or (2) only the service and important pages? Do not upload anything until [REDACTED_NAME] answers this exact scope question."
    stdin: $phase3_hook_gate.stdout
    description: "Mandatory upload-scope checkpoint. Never upload by default. [REDACTED_NAME] must explicitly choose full document vs service-and-important-pages-only."
    condition: $phase3_final_gate.approved

  # ============================================================
  # Phase 4 — Ready state
  # ============================================================
  - id: phase4_ready_summary
    command: python tools/verify_pipeline_output.py --audit-id ${audit_id} --campaign-id ${campaign_id} --phase all
    description: "Final summary of pipeline state after doc + hooks"
    condition: $phase3_upload_scope_gate.approved
