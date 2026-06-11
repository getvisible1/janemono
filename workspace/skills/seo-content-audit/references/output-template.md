# Content Disposition Engine Output Template

## JSON Output Structure

```json
{
  "audit_id": 27,
  "domain": "client.com",
  "run_date": "2026-03-23",
  "summary": {
    "total_pages": 45,
    "dispositions": {
      "keep": 20,
      "refresh": 15, 
      "rewrite": 6,
      "merge": 2,
      "prune": 1,
      "redirect": 1
    },
    "avg_qrg": 58.3,
    "decay_available": true,
    "pages_with_critical_decay": 4,
    "seasonal_watchlist": 3
  },
  "pages": [
    {
      "url": "[URL_REDACTED]",
      "disposition": "refresh",
      "disposition_reason": "Moderate decay (-0.3 clicks/day); QRG: 72/100 (High); Authority signals weak",
      "decay": {
        "label": "moderate_decay",
        "slope": -0.3,
        "method": "linear",
        "seasonal": false,
        "ga4_confirmed": true
      },
      "qrg": {
        "score": 72,
        "rating": "High"
      },
      "critical_fails": [],
      "merge_target": null,
      "priority": "medium"
    }
  ],
  "seasonal_watchlist": [
    {
      "url": "[URL_REDACTED]",
      "disposition": "keep",
      "disposition_reason": "Seasonal traffic pattern detected; QRG: 84/100 (High)",
      "decay": {
        "label": "seasonal",
        "seasonal": true
      },
      "qrg": {
        "score": 84,
        "rating": "High"
      },
      "critical_fails": [],
      "merge_target": null,
      "priority": "low"
    }
  ]
}
```

## Database Storage Schema

### content_dispositions Table
```sql
CREATE TABLE content_dispositions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    audit_id INTEGER,
    campaign_id INTEGER,
    url TEXT,
    disposition TEXT,  -- keep/refresh/merge/redirect/prune/rewrite
    disposition_reason TEXT,
    decay_label TEXT,  -- critical_decay/moderate_decay/stable/moderate_growth/strong_growth/no_data
    decay_slope REAL,
    decay_method TEXT,  -- linear/ewma/too_new/no_data
    seasonal INTEGER DEFAULT 0,
    qrg_score REAL,
    qrg_rating TEXT,
    has_critical_fail INTEGER DEFAULT 0,
    critical_fail_reasons TEXT,  -- JSON array
    merge_target_url TEXT,  -- if disposition=merge, where to merge to
    priority TEXT,  -- high/medium/low
    ga4_confirmed INTEGER,  -- 1 if GA4 confirms GSC signal
    created_at TEXT DEFAULT (datetime('now'))
);
```

## Implementation Guide Integration

### Disposition Banner Format

**For KEEP/REFRESH pages:**
```
📊 DISPOSITION: REFRESH | Decay: moderate (-0.3 clicks/day) | QRG: 68/100 (High)
WHY: Losing ~9 clicks/month over 6 months. Content quality solid but authority signals weak.
```

**For MERGE/PRUNE/REDIRECT pages:**
```
📊 DISPOSITION: MERGE → /stronger-page/ | Decay: critical (-1.2/day) | QRG: 42/100 (Medium)

[DB #XXXX] 301 Redirect
ACTION: 301 redirect this URL → /stronger-page/. Salvage unique content sections first.
WHY: Page losing 36 clicks/month with below-threshold quality. Stronger page targets same keyword cluster.
Priority: 🔴 | ⏱️ 20 min
STATUS: READY

--- NO FURTHER RECS — PAGE IS BEING RETIRED ---
```

**For REWRITE pages:**
```
📊 DISPOSITION: REWRITE | Decay: critical (-0.8/day) | QRG: 35/100 (Low)

[DB #XXXX] Full Content Rewrite
ACTION: Complete rewrite of page content. Current content fails critical quality threshold.
WHY: Critical decay + quality below Medium. Granular fixes won't save this — needs fresh content.
Priority: 🔴 | ⏱️ 2-3 hours
STATUS: BLOCKED — needs content brief + writer assignment

--- GRANULAR RECS SKIPPED — FULL REWRITE SUPERSEDES ---
```

### Disposition Summary Table
```markdown
## Content Disposition Summary
| Disposition | Count | Action |
|-------------|-------|--------|
| Keep | 20 | Full implementation recs below |
| Refresh | 15 | Full recs, flagged priority |
| Rewrite | 6 | Content rewrite only |
| Merge | 2 | 301 redirect + content salvage |
| Prune | 1 | Remove (410 Gone) |
| Redirect | 1 | 301 redirect |
| Seasonal | 3 | Separate monitoring cadence |
```

## Recommendation Generation

Each disposition generates corresponding DB recommendations:

- **MERGE:** category='content_disposition', subcategory='merge', details='301 redirect to [target]. Salvage unique content first.'
- **PRUNE:** category='content_disposition', subcategory='prune', details='Remove page, return 410 Gone.'
- **REDIRECT:** category='content_disposition', subcategory='redirect', details='301 redirect to stronger alternative.'
- **REWRITE:** category='content_disposition', subcategory='rewrite', details='Full content rewrite needed. [reasons]'
- **REFRESH:** category='content_disposition', subcategory='refresh', details='Content refresh: [specific issues from QRG/decay]'
- **KEEP:** No recommendation generated (nothing to do)

## Integration Points

1. **Phase 2 Gate Summary:** Include disposition counts in audit diagnosis
2. **Phase 3 Pre-step:** Check dispositions before writing any page recs
3. **Implementation Guide:** Show disposition banners at top of each page section
4. **Quality Gates:** Verify all pages have dispositions before Phase 3