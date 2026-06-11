# Content Disposition Engine — Operational Process

This document describes the operational process for running the Content Disposition Engine as the final step in Phase 2 of the audit workflow.

**NOT a standalone content audit.** This is a **decision synthesis engine** that consumes other tools' outputs.

## Prerequisites (Must Be Complete First)

### Phase 1 Data (Required)
- **Crawl data** (`crawl.json`) — page inventory, content structure, internal links
- **GSC page+date data** (optional) — for decay scoring
- **GA4 page+date data** (optional) — for trend confirmation
- **Content uniqueness check** (if campaign_id available) — duplicate detection
- **Page consolidation analysis** (if campaign_id available) — semantic similarity
- **Entity analysis** — feeds into content strategy (not used directly by disposition engine)

### Phase 2 Analysis (Required)
- **QRG audit** — MANDATORY, primary quality signal
- **Semantic audit** (optional) — entity-informed content analysis
- **GEO audit** (optional) — local SEO quality scoring
- **URL cannibalization check** (optional) — keyword competition detection

## 1. Data Collection Review

**The disposition engine does NOT collect new data.** It synthesizes existing data from:

| Source | Table | Purpose |
|--------|-------|---------|
| QRG audit | `qrg_scores` | Primary quality metric (0-100) |
| Semantic audit | `semantic_scores` | Entity coverage, triple scoring |
| GEO audit | `geo_scores` | Local SEO quality |
| Content uniqueness | `content_uniqueness` | Duplicate detection |
| Page consolidation | `consolidation_recommendations` | Blog post similarity |
| Cannibalization | `url_cannibalization` | Keyword competition |
| GSC data | JSON file | Decay scoring (clicks over time) |
| GA4 data | JSON file | Conversion protection, trend confirmation |

**If QRG scores are missing → STOP.** Cannot run without primary quality signal.

## 2. Data Merging (Automatic)

The tool automatically merges all available signals into a unified per-URL dataset:

| Field | Source | Default if Missing |
|-------|--------|--------------------|
| qrg_score | qrg_scores.total_score | Skip page |
| qrg_rating | qrg_scores.pq_rating | 'Unknown' |
| decay_slope | Calculated from GSC | 0.0 |
| decay_label | Calculated from GSC | 'no_data' |
| semantic_score | semantic_scores table | N/A |
| geo_score | geo_scores table | N/A |
| critical_fails | Crawl data analysis | [] |
| merge_target | Multiple sources | null |

## 3. Decay Scoring Algorithm

**Reuses logic from `scripts/decay_score.py` but integrated into main tool.**

### Step 3a: Page Age Determination
```
if page_age < 30 days: EXCLUDE entirely
if page_age < 90 days: quality_only mode (no decay scoring)
if page_age < 180 days: EWMA method 
if page_age >= 180 days: linear regression method
```

### Step 3b: Slope Calculation

**Linear regression (pages 180+ days old):**
- Calculate daily clicks trend over full data period
- Slope thresholds: critical_decay (<-0.5), moderate_decay (-0.5 to -0.1), stable (-0.1 to +0.1), moderate_growth (+0.1 to +0.5), strong_growth (>+0.5)

**EWMA method (pages 90-179 days old):**
- Exponentially weighted moving average with span=14 days
- Compare first 2-week average to last 2-week average
- Percentage change thresholds: early_decay (<-30%), early_warning (-30% to -10%), too_early (>-10%)

**Quality-only mode (pages 30-89 days old):**
- No decay scoring
- Use QRG score alone for disposition decision

**Too new (pages <30 days old):**
- Excluded from all analysis
- Cannot make reliable decisions on brand new content

### Step 3c: Seasonal Detection

Before applying decay scoring:
1. Group clicks by month across 12-month period
2. Check if >50% of annual clicks concentrated in 2-3 consecutive months
3. If yes: flag as seasonal, move to separate watchlist
4. Seasonal pages get different monitoring cadence (same-month YoY comparison)
5. Seasonal pages do NOT enter main disposition matrix

## 4. Quality Scoring Integration

**QRG scores are PRIMARY.** Other scores provide context but QRG drives decisions.

### QRG Band Classification
- **High:** 56-100 (above Medium threshold)
- **Medium:** 36-55 (threshold range)  
- **Low:** 0-35 (below threshold)

### Secondary Signals (If Available)
- **Semantic scores:** Entity coverage, triple presence
- **GEO scores:** Local SEO optimization level
- Used for disposition rationale, not matrix decisions

## 5. Disposition Matrix Application

**Core decision matrix:**

| Decay Status | QRG High (56+) | QRG Medium (36-55) | QRG Low (<36) |
|--------------|----------------|--------------------|-|
| **Critical decay** | REFRESH (urgent) | REWRITE | PRUNE or REDIRECT |
| **Moderate decay** | REFRESH | REWRITE or MERGE | PRUNE |
| **Stable** | KEEP | REFRESH (low priority) | REWRITE |
| **Growth** | KEEP (protect) | REFRESH (optimize) | REWRITE |
| **No data** | Use QRG only | REFRESH | REWRITE |

**Decision logic:**
1. Start with base disposition from matrix
2. Apply override rules (see Section 6)
3. Apply critical fail caps (see Section 7)  
4. Assign priority level (see Section 8)

## 6. Override Rules (Applied After Matrix)

### Merge Override
```
if (cannibalization_detected AND this_page_is_weaker) OR 
   (content_uniqueness > 90% duplicate) OR
   (page_consolidation > 85% similarity):
    disposition = MERGE
    priority = HIGH
```

### Prune Protection
```
if (disposition == PRUNE) AND (ga4_conversions > 0):
    disposition = REFRESH  # Never prune converting pages
    priority = HIGH
```

### YMYL Heightened Scrutiny
```
if (is_ymyl_page) AND (disposition in [PRUNE, REDIRECT]):
    # Require manual review before pruning authoritative content
    priority = HIGH
    add_note = "YMYL page - verify before removal"
```

### Zero Traffic + Low Quality
```
if (zero_clicks_90_days) AND (qrg_score < 36) AND (ga4_conversions == 0):
    disposition = PRUNE
    priority = HIGH
```

## 7. Critical Fail Checks (Zero-Token)

**Based on crawl data only. No LLM analysis.**

### Thin Content Check
```python
word_count = len(page_data.get('text', '').split())
if word_count < 300:
    critical_fails.append('thin_content')
```

### Orphan Page Check
```python
internal_links = len(page_data.get('internal_links', []))
if internal_links == 0:
    critical_fails.append('orphan_page')
```

### Missing YMYL Disclaimer Check
```python
is_ymyl = any(term in title.lower() or term in text.lower() 
              for term in ['attorney', 'lawyer', 'legal', 'medical', 'doctor'])
              
if is_ymyl:
    has_disclaimer = any(term in text.lower() 
                        for term in ['disclaimer', 'not legal advice', 'consult'])
    if not has_disclaimer:
        critical_fails.append('missing_ymyl_disclaimer')
```

### Critical Fail Impact
```
if critical_fails AND disposition in [KEEP, REFRESH]:
    disposition = REWRITE  # Cap at rewrite minimum
```

## 8. Prioritization Logic

```python
def determine_priority(disposition, decay_label, qrg_score, ga4_conversions):
    if disposition in ['prune', 'redirect']:
        return 'high'  # Remove bad pages quickly
    
    if decay_label == 'critical_decay':
        return 'high'
    
    if disposition == 'merge':
        return 'high'  # Resolve cannibalization
    
    if ga4_conversions > 0:
        return 'high'  # Prioritize converting pages
    
    if qrg_score < 36:
        return 'high' if disposition == 'rewrite' else 'medium'
    
    if disposition == 'rewrite':
        return 'medium'
    
    if disposition == 'refresh' and decay_label in ['moderate_decay', 'critical_decay']:
        return 'medium'
    
    return 'low'
```

## 9. Database Storage

### content_dispositions Table
```sql
CREATE TABLE content_dispositions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    audit_id INTEGER,
    campaign_id INTEGER,
    url TEXT,
    disposition TEXT,  -- keep/refresh/merge/redirect/prune/rewrite
    disposition_reason TEXT,
    decay_label TEXT,
    decay_slope REAL,
    decay_method TEXT,
    seasonal INTEGER DEFAULT 0,
    qrg_score REAL,
    qrg_rating TEXT,
    has_critical_fail INTEGER DEFAULT 0,
    critical_fail_reasons TEXT,  -- JSON array
    merge_target_url TEXT,
    priority TEXT,
    ga4_confirmed INTEGER,
    created_at TEXT DEFAULT (datetime('now'))
);
```

### Recommendations Generation
Each disposition (except KEEP) generates a recommendation in the `recommendations` table:

- **MERGE:** category='content_disposition', subcategory='merge', details='301 redirect to [target]'
- **PRUNE:** category='content_disposition', subcategory='prune', details='Remove page, return 410 Gone'
- **REDIRECT:** category='content_disposition', subcategory='redirect', details='301 redirect to stronger alternative'
- **REWRITE:** category='content_disposition', subcategory='rewrite', details='Full content rewrite needed'
- **REFRESH:** category='content_disposition', subcategory='refresh', details='Content refresh: [specific issues]'

## 10. Output Generation

### JSON Output Structure
```json
{
  "audit_id": 27,
  "domain": "client.com",
  "run_date": "2026-03-23",
  "summary": {
    "total_pages": 45,
    "dispositions": {"keep": 20, "refresh": 15, "rewrite": 6, "merge": 2, "prune": 2},
    "avg_qrg": 58.3,
    "decay_available": true,
    "pages_with_critical_decay": 4,
    "seasonal_watchlist": 3
  },
  "pages": [...],
  "seasonal_watchlist": [...]
}
```

## 11. Quality Assurance

### Pre-Run Checks
- QRG scores table exists and has data for audit_id
- Crawl JSON file exists and is valid
- Optional data files exist if specified

### Post-Run Verification
- All crawled pages have dispositions (or were excluded for valid reasons)
- Database transactions completed successfully  
- Recommendation counts match disposition counts
- No orphaned or duplicate recommendations

### Integration Test
- Run on known client data
- Verify disposition decisions make sense
- Check that Phase 3 implementation guide reads disposition data correctly

## 12. Troubleshooting

**"No QRG scores found"**
- Verify audit_id is correct
- Check that QRG audit completed successfully
- Look for typos in database connection

**"All pages showing disposition 'keep'"**
- Check if decay data is loading (GSC file path correct?)
- Verify QRG scores are realistic (not all 100/100)
- Look for bugs in disposition matrix logic

**"Database connection failed"**
- Check data/rankings.db file exists
- Verify database permissions
- Look for database lock issues

**"Seasonal watchlist empty but expected seasonal traffic"**
- Check GSC data covers full 12-month period
- Verify seasonal detection thresholds (>50% in 2-3 months)
- Look for data formatting issues (date field names)

---

**Remember: This tool synthesizes decisions. It does not generate content or write recommendations. That happens in Phase 3 implementation guide generation.**