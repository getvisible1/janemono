name: cannibalization-side-audit
description: Focused keyword cannibalization and migration-clarity side audit. Produces a client-presentable cannibalization report without requiring the full implementation-audit pipeline.

args:
  audit_id:
    required: true
    description: "Existing audit ID in rankings.db"
  domain:
    required: true
    description: "Current/new client domain, e.g. [REDACTED_NAME].com"
  old_domain:
    default: ""
    description: "Optional migrated/old domain to separate migration lag from true cannibalization"
  client_name:
    required: true
    description: "Human-readable client name"
  client_key:
    default: ""
    description: "GSC/GA4 client key when available"
  campaign_id:
    required: true
    description: "Agency Analytics campaign ID"
  rankings_days:
    default: 90
    description: "AA rankings date window"
  max_pages:
    default: 0
    description: "Crawl page limit; 0 means full crawl"
  output_dir:
    default: "clients/${domain}-cannibalization-side-audit"
    description: "Output folder for crawl/rankings/report files"
  crawl_path:
    default: "${output_dir}/${domain}-crawl.json"
    description: "Crawl JSON path"
  rankings_output:
    default: "${output_dir}/aa-rankings-${rankings_days}d.json"
    description: "AA rankings JSON output"
  report_docx:
    default: "true"
    description: "Generate DOCX report with the side-report builder"

env:
  PYTHONPATH: "${PWD}"
  AUDIT_ID: "${audit_id}"
  AUDIT_DOMAIN: "${domain}"
  OLD_DOMAIN: "${old_domain}"
  CLIENT_NAME: "${client_name}"
  CLIENT_KEY: "${client_key}"
  CAMPAIGN_ID: "${campaign_id}"

steps:
  - id: prepare_output_dir
    command: python -c "from pathlib import Path; Path('${output_dir}').mkdir(parents=True, exist_ok=True); print('${output_dir}')"
    description: "Create output directory for focused cannibalization side audit artifacts"

  - id: validate_audit
    command: python tools/ensure_audit.py --audit-id ${audit_id} --campaign-id ${campaign_id} --domain ${domain}
    description: "Validate the audit record before collection"
    condition: $prepare_output_dir.stdout != null

  - id: crawl_current_domain
    command: python skills/seo-crawler/crawl.py ${domain} --max-pages ${max_pages} --output ${crawl_path} --store-html
    description: "Fresh crawl for page titles, H1s, service/blog/archive classification hints, and internal context"
    condition: $validate_audit.stdout != null

  - id: import_crawl
    command: python tools/import_crawl.py --audit-id ${audit_id} --crawl ${crawl_path} --domain ${domain} --campaign-id ${campaign_id}
    description: "Import crawl to DB so validators and downstream tools can reference audit-scoped pages"
    condition: $crawl_current_domain.stdout != null

  - id: url_normalize
    command: python hooks/url-normalize.py --audit-id ${audit_id} --fix
    description: "Normalize imported audit URLs before comparing ranking and GSC rows"
    condition: $import_crawl.stdout != null

  - id: pull_gsc
    command: python tools/gsc_smart_pull.py --audit-id ${audit_id} --campaign-id ${campaign_id} --db data/rankings.db --max-rows 500000
    description: "Pull Search Console query/page data for multi-URL overlap detection"
    condition: $url_normalize.stdout != null

  - id: pull_ga4_optional
    command: python tools/ga4_pull_to_db.py --client ${client_key} --audit-id ${audit_id} --campaign-id ${campaign_id} --crawl ${crawl_path} --max-rows 0
    description: "Optional GA4 pull for context. Cannibalization report can still be useful if this fails or client_key is blank."
    condition: $url_normalize.stdout != null && "${client_key}" != ""

  - id: pull_aa_rankings
    command: python skills/aa-ranking-pull/pull_rankings.py --campaign ${campaign_id} --campaign-id ${campaign_id} --days ${rankings_days} --audit-id ${audit_id} --client-name "${client_name}" --domain ${domain} --output ${rankings_output}
    description: "Pull AA rankings to both DB and JSON for URL-swap analysis"
    condition: $url_normalize.stdout != null

  - id: keyword_page_mapper
    command: python skills/keyword-page-mapper/map_keywords.py --audit-id ${audit_id} --campaign-id ${campaign_id} --crawl ${crawl_path} --client "${client_name}" --rankings ${rankings_output} --db data/rankings.db
    description: "Map tracked keywords to likely target/ranking pages. Treat tag/archive matches as evidence, not automatic truth."
    condition: $pull_gsc.stdout != null && $pull_aa_rankings.stdout != null

  - id: db_cannibalization_detector
    command: python tools/cannibalization_detector.py --audit-id ${audit_id} --campaign-id ${campaign_id} --crawl ${crawl_path} --client "${client_name}"
    description: "Store GSC-derived cannibalization clusters in DB"
    condition: $pull_gsc.stdout != null

  - id: build_side_report
    command: python skills/cannibalization-side-audit/scripts/build_cannibalization_report.py --audit-id ${audit_id} --campaign-id ${campaign_id} --domain ${domain} --old-domain ${old_domain} --client-name "${client_name}" --crawl ${crawl_path} --rankings ${rankings_output} --output-dir ${output_dir} --polished-docx
    description: "Build client-presentable cannibalization/migration clarity report"
    condition: $keyword_page_mapper.stdout != null && $db_cannibalization_detector.stdout != null

  - id: docx_style_gate
    command: python hooks/docx-style-gate.py --audit-id ${audit_id} --file ${output_dir}/cannibalization-report-audit${audit_id}.docx
    description: "Verify the generated DOCX is styled enough for client presentation"
    condition: $build_side_report.stdout != null && "${report_docx}" == "true"

  - id: side_audit_complete
    command: python -c "print('Cannibalization side audit complete. Report folder: ${output_dir}')"
    description: "Completion marker. Full audit hooks are intentionally not run because this side audit is not a full implementation audit."
    condition: $build_side_report.stdout != null
