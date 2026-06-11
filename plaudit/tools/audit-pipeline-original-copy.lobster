name: seo-audit-pipeline
description: End-to-end SEO audit pipeline with approval gates between phases

args:
  domain:
    required: true
    description: "Domain to audit (e.g. example.com)"
  max_pages:
    default: 50
    description: "Maximum pages to crawl"
  client_name:
    required: true
    description: "Client name for audit ID"
  competitors:
    default: ""
    description: "Comma-separated competitor domains for entity analysis"

env:
  PYTHONPATH: "${PWD}"
  AUDIT_DOMAIN: "${domain}"
  CLIENT_NAME: "${client_name}"

steps:
  # PHASE 0: Client Verification + Setup
  - id: phase0_client_check
    command: python tools/client_verifier.py --domain ${domain} --client "${client_name}"
    description: "Verify client exists in database or collect details"
    approval: required
    condition: $phase0_client_check.exit_code == 2  # Exit code 2 means client not found

  # PHASE 0b: Access Verification (MANDATORY)
  - id: phase0_access_verification
    command: approve --prompt "PHASE 0 ACCESS CHECK: Confirm access for ${domain}. Do we have: 1) GSC access? 2) GA4 access? 3) WordPress credentials? 4) AA campaign? Reply with status for each." --buttons '[["All Access", "all_access"], ["No GSC/GA4", "no_analytics"], ["No WP", "no_wp"], ["None", "no_access"]]'
    description: "Verify access to all required services before audit"
    approval: required

  # PHASE 0c: Access Failure Gate (MANDATORY)
  - id: phase0_access_failure_gate
    command: approve --prompt "ACCESS FAILURE: GSC/GA4 tools failed with [EMAIL_REDACTED]. Options: 1) Try different credentials 2) Skip analytics tools 3) Pause audit. What should we do?" --buttons '[["Try Different Creds", "try_different"], ["Skip Analytics", "skip_analytics"], ["Pause Audit", "pause"]]'
    description: "Handle GSC/GA4 access failures with user guidance"
    approval: required
    condition: $phase1_analytics_tools.exit_code != 0  # Only trigger if analytics tools fail

  # PHASE 1: Domain Access + Crawl + URL Normalization
  - id: phase1_domain_check
    command: python tools/access_checker.py --domain ${domain}
    description: "Verify domain accessibility and robots.txt"
    condition: $phase0_access_verification.approved

  - id: phase1_crawl
    command: python skills/seo-crawler/crawl.py ${domain} --max-pages ${max_pages} --output crawl_${domain}.json --db-store
    description: "Crawl domain and store in database"
    condition: $phase1_access_check.exit_code == 0

  - id: phase1_url_normalize
    command: python hooks/url-normalize.py --audit-id crawl_${domain} --fix
    description: "Normalize all URLs in crawl data"
    condition: $phase1_crawl.exit_code == 0

  # PHASE 1: Data Verification Gate (MANDATORY)
  - id: phase1_verification
    command: python tools/verify_pipeline_output.py --audit-id crawl_${domain} --campaign-id ${campaign_id} --phase 1
    description: "Verify Phase 1 data collection is complete and in database"
    condition: $phase1_url_normalize.exit_code == 0
    failure_action: stop  # HARD STOP if verification fails

  - id: phase1_approval
    command: approve --prompt "Phase 1 complete and verified. Domain crawled with ${max_pages} page limit. URL normalization applied. All data collection verified in database. Proceed to Phase 2 analysis?" --preview-from-stdin --limit 5
    stdin: $phase1_verification.stdout
    approval: required
    condition: $phase1_verification.exit_code == 0  # Only proceed if verification passes

  # PHASE 2: Analysis Tools
  - id: phase2_technical_seo
    command: python tools/technical_seo_analyzer.py --crawl crawl_${domain}.json --db-store
    description: "Technical SEO analysis (meta, schema, headers, etc.)"
    condition: $phase1_approval.approved

  - id: phase1_qrg_scoring
    command: python tools/qrg_scorer.py --crawl crawl_${domain}.json --db-store
    description: "Quality Rater Guidelines scoring"
    condition: $phase0_approval.approved

  - id: phase1_internal_links
    command: python tools/internal_link_analyzer.py --crawl crawl_${domain}.json --db-store
    description: "Internal link depth and opportunity analysis"
    condition: $phase0_approval.approved

  - id: phase1_semantic_audit
    command: python skills/semantic-seo-audit/scripts/semantic_score.py --crawl crawl_${domain}.json --db-store
    description: "Semantic entity scoring and analysis"
    condition: $phase0_approval.approved

  - id: phase1_content_audit
    command: python tools/content_analyzer.py --crawl crawl_${domain}.json --db-store
    description: "Content quality and optimization analysis"
    condition: $phase0_approval.approved

  - id: phase1_competitor_gate
    command: approve --prompt "Phase 1 analysis complete. Confirm competitors for entity analysis: ${competitors}. Proceed with competitor entity analysis?" --preview-from-stdin --limit 3
    stdin: $phase1_semantic_audit.stdout
    approval: required
    condition: "${competitors}" != ""

  - id: phase1_entity_analysis
    command: python tools/entity_analyzer.py --urls ${domain} --competitors ${competitors} --db-store
    description: "Competitive entity gap analysis"
    condition: $phase1_competitor_gate.approved

  # PHASE 2: Synthesis + Deduplication
  - id: phase2_synthesis
    command: python tools/audit_synthesis.py --audit-id crawl_${domain} --db-store
    description: "Merge overlapping findings into unified recommendations"
    condition: $phase1_technical_seo.exit_code == 0 && $phase1_qrg_scoring.exit_code == 0

  - id: phase2_dedup_check
    command: python tools/db_utils.py --action validate_dedup --audit-id crawl_${domain}
    description: "Verify deduplication was applied correctly"
    condition: $phase2_synthesis.exit_code == 0

  # PHASE 2: Analysis Verification Gate (MANDATORY)
  - id: phase2_verification
    command: python tools/verify_pipeline_output.py --audit-id crawl_${domain} --campaign-id ${campaign_id} --phase 2
    description: "Verify Phase 2 analysis is complete and in database"
    condition: $phase2_dedup_check.exit_code == 0
    failure_action: stop  # HARD STOP if verification fails

  - id: phase2_approval
    command: approve --prompt "Phase 2 synthesis complete and verified. Recommendations merged and deduplicated. All analysis data verified in database. Proceed to Phase 3 quality gates?" --preview-from-stdin --limit 10
    stdin: $phase2_verification.stdout
    approval: required
    condition: $phase2_verification.exit_code == 0  # Only proceed if verification passes

  # PHASE 3: Hook Gates (Quality Control)
  - id: phase3_content_aware
    command: python hooks/content-aware-recs.py --audit-id crawl_${domain} --strict
    description: "Verify all recommendations have evidence from crawl data"
    condition: $phase2_approval.approved

  - id: phase3_no_duplicates
    command: python hooks/no-duplicate-page-recs.py --audit-id crawl_${domain} --strict
    description: "Block duplicate page recommendations"
    condition: $phase2_approval.approved

  - id: phase3_placement_check
    command: python hooks/placement-check.py --audit-id crawl_${domain} --strict
    description: "Verify internal link recommendations have placement context"
    condition: $phase2_approval.approved

  - id: phase3_pre_delivery
    command: python hooks/pre-delivery.py --audit-id crawl_${domain} --strict
    description: "Final cross-reference check of recommendations vs crawl"
    condition: $phase2_approval.approved

  - id: phase3_evidence_check
    command: python tools/evidence_check.py --audit-id crawl_${domain} --verify-all
    description: "Evidence-first verification of all claims"
    condition: $phase2_approval.approved

  # PHASE 3: Synthesis Verification Gate (MANDATORY) 
  - id: phase3_verification
    command: python tools/verify_pipeline_output.py --audit-id crawl_${domain} --campaign-id ${campaign_id} --phase 3
    description: "Verify Phase 3 synthesis is complete and in database"
    condition: $phase3_evidence_check.exit_code == 0
    failure_action: stop  # HARD STOP if verification fails

  - id: phase3_hooks_approval
    command: approve --prompt "Phase 3 quality gates passed and verified. All hooks validated recommendations against crawl data. Synthesis data verified in database. Proceed to Phase 4 document generation?" --preview-from-stdin --limit 5
    stdin: $phase3_verification.stdout
    approval: required
    condition: $phase3_verification.exit_code == 0  # Only proceed if verification passes

  # PHASE 4: Document Generation
  - id: phase4_generate_doc
    command: python tools/generate_implementation_guide.py --audit-id crawl_${domain} --crawl crawl_${domain}.json --client "${client_name}"
    description: "Generate implementation guide from recommendations table"
    condition: $phase3_hooks_approval.approved

  - id: phase4_upload_scope_gate
    command: approve --prompt "HARD RULE BEFORE ANY DRIVE UPLOAD OR DELIVERY: explicitly choose the upload scope for ${client_name}. Should we upload (1) the entire document, or (2) only the service and important pages? Do not upload anything until [REDACTED_NAME] answers this exact scope question." --preview-from-stdin --limit 8
    stdin: $phase3_verification.stdout
    approval: required
    description: "Mandatory upload-scope checkpoint. Never upload by default. [REDACTED_NAME] must explicitly choose full document vs service-and-important-pages-only."
    condition: $phase4_generate_doc.exit_code == 0

  - id: phase4_upload_gdrive
    command: python tools/upload_to_gdrive.py --file "${client_name}_Implementation_Guide.docx" --client "${client_name}"
    description: "Upload implementation guide to Google Drive"
    condition: $phase4_upload_scope_gate.approved

  # PHASE 4: Final Verification Gate (MANDATORY)
  - id: phase4_verification  
    command: python tools/verify_pipeline_output.py --audit-id crawl_${domain} --campaign-id ${campaign_id} --phase all
    description: "Final verification - all phases complete and documented"
    condition: $phase4_upload_gdrive.exit_code == 0
    failure_action: stop  # HARD STOP if verification fails

  - id: final_approval
    command: approve --prompt "Audit pipeline complete and fully verified! Implementation guide generated and uploaded to Google Drive. All data integrity checks passed. Send completion notification to [REDACTED_NAME]?" --preview-from-stdin --limit 3
    stdin: $phase4_verification.stdout
    approval: required
    condition: $phase4_verification.exit_code == 0  # Only proceed if verification passes

  # PHASE 5: Notification
  - id: notify_completion
    command: python tools/audit_notify.py --audit-id crawl_${domain} --client "${client_name}" --gdrive-url "$phase4_upload_gdrive.gdrive_url"
    description: "Send completion notification via Telegram"
    condition: $final_approval.approved