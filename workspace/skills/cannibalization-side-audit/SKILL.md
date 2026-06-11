---
name: cannibalization-side-audit
description: Run a focused, client-presentable keyword cannibalization and migration-clarity audit without requiring the full SEO implementation-audit pipeline. Use when [REDACTED_NAME] asks to check cannibalization, URL swapping, old-domain/new-domain migration overlap, keyword ownership confusion, service-page vs blog competition, or to produce a standalone cannibalization report/Lobster run.
---

# Cannibalization Side Audit

Use this when the goal is a **focused cannibalization report**, not a full implementation audit.

## What this produces

- AA tracked-keyword URL swapping over a date range.
- GSC query/page overlap where multiple URLs receive impressions for the same query.
- Old-domain/new-domain migration-lag separation when `old_domain` is provided.
- Duplicate AA keyword rows pointing to different URLs.
- Client-presentable Markdown + polished DOCX report.
- Optional Google Doc upload after [REDACTED_NAME] asks.

## Core rule

Do **not** present this as a complete SEO audit. It is a side diagnostic. Full audit hooks may fail because competitor/entity/ABCD/GEO/QRG/semantic-triple data are intentionally out of scope.

## Recommended Lobster file

Use:

```bash
openclaw lobster run tools/cannibalization-side-audit.lobster \
  --audit_id <ID> \
  --domain <new-domain.com> \
  --old_domain <old-domain.com> \
  --client_name "Client Name" \
  --client_key <gsc/ga4-client-key> \
  --campaign_id <AA_CAMPAIGN_ID> \
  --rankings_days 90 \
  --output_dir clients/<client>-cannibalization-YYYY-MM-DD
```

If the Lobster runner is unavailable, run the same steps manually from the file.

## Manual workflow

1. Create/validate audit ID.
2. Crawl the current domain with `skills/seo-crawler/crawl.py`.
3. Pull AA rankings to JSON and DB.
4. Pull GSC into DB.
5. Pull GA4 if available; it is useful context but not required for cannibalization.
6. Run keyword-page mapper.
7. Run `tools/cannibalization_detector.py` for DB-backed GSC clusters.
8. Run the side report builder:

```bash
python skills/cannibalization-side-audit/scripts/build_cannibalization_report.py \
  --audit-id <ID> \
  --campaign-id <AA_CAMPAIGN_ID> \
  --domain <new-domain.com> \
  --old-domain <old-domain.com> \
  --client-name "Client Name" \
  --crawl <crawl.json> \
  --rankings <aa-rankings.json> \
  --output-dir <folder> \
  --polished-docx
```

## Interpretation rules

- Separate **true same-domain cannibalization** from **migration/reporting lag**.
- If old and new URLs share the same path and redirects are healthy, classify as migration/reporting lag, not a content conflict.
- Prioritize conflicts where:
  - two or more **new-domain** URLs rank for the same AA keyword,
  - GSC shows multiple URLs getting impressions for the same query,
  - a blog/support page competes with a service/procedure page,
  - homepage/services hub competes with a procedure page.
- Treat tag/category/archive pages as suspect targets; verify before presenting them as intended owner pages.

## Output language

Client-safe framing:

> The sampled redirects appear healthy. The ranking opportunity is to clarify which page owns each commercial keyword and retarget supporting articles so they strengthen, rather than compete with, the owner page.

Avoid saying “migration is broken” unless redirect checks prove it.

## QA

Before sending:

- Verify report files exist.
- Run `hooks/docx-style-gate.py` on DOCX if generated.
- Confirm no vendor/internal names leaked.
- Record Google Doc upload in `google_docs` if uploaded.
