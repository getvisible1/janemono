# Disposition Framework

**NOTE:** Quality scoring has been moved to QRG audit tool (`qrg_score.py`). This file now contains only disposition mapping and priority model.

## Disposition Mapping

Content dispositions are determined by QRG score bands + decay signals:

| Decay Status | QRG High+ (56+) | QRG Medium (36-55) | QRG Low- (<36) |
|--------------|------------------|--------------------|-|
| **Critical decay** | REFRESH (urgent) | REWRITE | PRUNE or REDIRECT |
| **Moderate decay** | REFRESH | REWRITE or MERGE | PRUNE |
| **Stable** | KEEP | REFRESH (low priority) | REWRITE |
| **Growth** | KEEP (protect) | REFRESH (optimize) | REWRITE |
| **No data** | Use QRG only | REFRESH | REWRITE |

## Override Rules

- **Cannibalization detected:** MERGE weaker into stronger
- **Content uniqueness >90%:** MERGE
- **Page consolidation >85% similarity:** MERGE  
- **Zero clicks + QRG <36 + no conversions:** PRUNE
- **GA4 conversions >0:** Never PRUNE, minimum REFRESH
- **YMYL page:** Heightened scrutiny before PRUNE/REDIRECT

## Disposition Definitions

- **Keep:** Score high, still relevant, no significant issues
- **Refresh:** Good asset but stale/under-optimized  
- **Rewrite:** Core topic valuable but execution weak
- **Merge:** Overlap with another stronger page
- **Redirect:** Low-value duplicate with target replacement
- **Prune:** No value, no strategic need, no redirect benefit

## Priority Model

Priority determination uses weighted factors:

| Factor | Weight | Description |
|--------|--------|-------------|
| Disposition urgency | 40% | PRUNE/MERGE = high, REWRITE = medium |
| Decay severity | 25% | Critical decay = high priority |
| Conversions | 20% | Converting pages = high priority |
| QRG quality band | 15% | Low quality = higher priority |

**Priority labels:**
- **High:** PRUNE, REDIRECT, MERGE, critical decay, conversions >0
- **Medium:** REWRITE, moderate decay with refresh
- **Low:** KEEP, REFRESH stable pages

## Seasonal Handling

Pages with >50% annual clicks in 2-3 consecutive months are flagged as **seasonal** and moved to separate watchlist.

Seasonal pages use same-month year-over-year comparison instead of linear slope decay scoring.