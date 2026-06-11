---
name: content-disposition-engine
description: Decision engine that synthesizes QRG, semantic, GEO, entity, and decay signals into page-level dispositions (keep/refresh/merge/redirect/prune/rewrite). Zero LLM tokens — pure Python synthesis of other tools' outputs. Use as the final step in Phase 2 of audit-gated-workflow to determine which pages get implementation recs vs which get merged/pruned.
---

# Content Disposition Engine

## Version
- **Current:** 2.0
- **Last Updated:** 2026-03-23
- **Status:** active — integrated into audit-gated-workflow Phase 2

### Changelog
- 2.0 (Mar 23) — Complete rebuild as decision engine. Zero LLM tokens. Synthesizes QRG + semantic + GEO + decay data. DB-first workflow.
- 1.1 (Feb 26) — Add content audit PROCESS.md playbook + upgrade decay_score.py (DEPRECATED)
- 1.0 (Feb 25) — Initial build (DEPRECATED)

## Core Function

**NOT a content audit.** This is a **decision engine** that consumes other tools' outputs and makes strategic "what to do with this page" decisions.

Replaces redundant quality scoring with a pure synthesis layer that:
1. Takes QRG scores (from `qrg_score.py`)
2. Takes semantic audit data (from semantic-seo-audit skill)
3. Takes GEO scores (from geo-audit skill)  
4. Takes entity analysis (from Phase 1)
5. Takes decay scoring (from GSC/GA4 data)
6. Applies disposition matrix
7. Outputs page-level dispositions + rationale

## Integration Point

**MANDATORY — Phase 2 final step in audit-gated-workflow.**

Must run LAST in Phase 2, after all other analysis steps. Consumes their outputs.

## Usage

```bash
python tools/content_disposition.py \
  --audit-id 27 \
  --crawl clients/crawl.json \
  --output clients/dispositions.json \
  [--gsc-data clients/gsc-page-date.json] \
  [--ga4-data clients/ga4-page-date.json] \
  [--campaign-id 1224813]
```

## Required Inputs

- `--audit-id N` — Audit ID in rankings.db (pulls QRG scores, semantic scores, GEO scores)
- `--crawl path` — Crawler JSON for page inventory and critical fail checks
- `--output path` — Output JSON path

## Optional Inputs

- `--gsc-data path` — GSC page+date JSON for decay scoring
- `--ga4-data path` — GA4 page+date JSON for trend confirmation
- `--campaign-id N` — Campaign ID for content uniqueness/consolidation data

## What It Does

### 1. Data Loading
- QRG scores from `qrg_scores` table (audit_id) — **MANDATORY**
- Semantic audit scores from `semantic_scores` table (if exists)
- GEO scores from `geo_scores` table (if exists)
- Content uniqueness from `content_uniqueness` table (campaign_id)
- Page consolidation from `consolidation_recommendations` table (campaign_id)
- URL cannibalization from `url_cannibalization` table (audit_id)

### 2. Decay Scoring (GSC Primary, GA4 Secondary)

**Maturity gates:**
- Pages < 30 days: exclude from scoring
- 30-90 days: quality-only mode (no decay scoring)
- 90-180 days: EWMA method (exponentially weighted moving average)
- 180+ days: linear regression slope (primary method)

**Slope thresholds:**
- `< -0.5`: critical_decay
- `-0.5 to -0.1`: moderate_decay  
- `-0.1 to +0.1`: stable
- `+0.1 to +0.5`: moderate_growth
- `> +0.5`: strong_growth

**Seasonal detection:** >50% clicks in 2-3 consecutive months → separate watchlist

**GA4 confirmation:** GSC decline + GA4 decline = confirmed decay signal

### 3. Disposition Matrix

| Decay | QRG High+ (56+) | QRG Medium (36-55) | QRG Low- (<36) |
|-------|------------------|--------------------|----------------|
| Critical decay | REFRESH (urgent) | REWRITE | PRUNE/REDIRECT |
| Moderate decay | REFRESH | REWRITE or MERGE | PRUNE |
| Stable | KEEP | REFRESH (low pri) | REWRITE |
| Growth | KEEP (protect) | REFRESH (optimize) | REWRITE |
| No data | Use QRG only | REFRESH | REWRITE |

### 4. Override Rules

**Merge triggers:**
- Two pages cannibalize same keyword → MERGE weaker into stronger
- Content uniqueness >90% duplicate → MERGE  
- Page consolidation >85% similarity → MERGE

**Prune protections:**
- Zero clicks last 90 days + QRG < 36 → PRUNE
- Page has GA4 conversions → never PRUNE, minimum REFRESH
- YMYL page → heightened scrutiny before PRUNE/REDIRECT

### 5. Critical Fail Checks (Zero-Token)

Based on crawl data only:
- **Thin content:** <300 words with no practical value
- **Orphan pages:** 0 internal links  
- **Missing YMYL disclaimers:** Legal/medical pages without disclaimers

Critical fails cap disposition at REWRITE minimum.

### 6. Database Storage

**New table:** `content_dispositions`
- Stores all disposition decisions with rationale
- Links to audit_id and campaign_id
- Includes decay scores, QRG scores, critical fails, merge targets

**Recommendations generation:**
- MERGE → 301 redirect rec with target URL
- PRUNE → 410 Gone rec  
- REDIRECT → 301 redirect rec
- REWRITE → Full content rewrite rec
- REFRESH → Content refresh rec with specific issues
- KEEP → no rec generated

## Output Format

JSON with:
```json
{
  "audit_id": 27,
  "domain": "example.com", 
  "run_date": "2026-03-23",
  "summary": {
    "total_pages": 45,
    "dispositions": {"keep": 20, "refresh": 15, "rewrite": 6, "merge": 2, "prune": 2},
    "avg_qrg": 58.3,
    "decay_available": true,
    "pages_with_critical_decay": 4,
    "seasonal_watchlist": 3
  },
  "pages": [
    {
      "url": "[URL_REDACTED]",
      "disposition": "refresh",
      "disposition_reason": "Moderate decay (-0.3 clicks/day); QRG: 72/100 (High)",
      "decay": {"label": "moderate_decay", "slope": -0.3, "method": "linear"},
      "qrg": {"score": 72, "rating": "High"},
      "critical_fails": [],
      "merge_target": null,
      "priority": "medium"
    }
  ],
  "seasonal_watchlist": []
}
```

## Zero LLM Tokens

**Pure Python.** No API calls. No content generation.

Reads existing data, applies logic, outputs decisions. 

Content writing happens in Phase 3 implementation guide generation.

## Dependencies

**Required database tables:**
- `qrg_scores` (from QRG audit — mandatory)

**Optional database tables:**
- `semantic_scores` 
- `geo_scores`
- `content_uniqueness`
- `consolidation_recommendations`
- `url_cannibalization`

**Creates:**
- `content_dispositions` table
- `recommendations` records with category='content_disposition'

## When to Run

**Phase 2 final step only.** After:
- QRG audit (mandatory)
- Semantic audit (optional)
- GEO audit (optional)
- Entity analysis (Phase 1)
- URL cannibalization check (Phase 2)
- Content uniqueness check (Phase 1)
- Page consolidation analysis (Phase 1)

## Phase 3 Integration

Implementation guide generator (`tools/generate_implementation_guide.py`) reads disposition data and:

- **KEEP/REFRESH pages:** Generate full implementation recs
- **REWRITE pages:** Show content rewrite rec, skip granular fixes
- **MERGE/PRUNE/REDIRECT pages:** Show disposition rec only, NO other recs

This prevents wasting time writing meta/H1/schema recs for pages being retired.

## Quality Gates

- **Pre-run:** Verify QRG scores exist for audit_id
- **Post-run:** Verify all pages have dispositions
- **DB integrity:** Check recommendations table for orphaned records

## Error Handling

- Missing QRG scores: Skip page (required input)
- Missing decay data: Use quality-only mode
- Missing optional scores: Continue with available data
- Database errors: Fail loudly with clear error message

---

*This tool determines the strategic direction for every page. It's the synthesis layer that makes the "what to do" decision based on all available signals.*