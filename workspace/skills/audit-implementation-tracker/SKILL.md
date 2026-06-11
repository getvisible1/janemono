---
name: audit-implementation-tracker
description: Track SEO audit implementations and their ranking impact over time. Records what was changed (headers, meta descriptions, internal links, schema, content), when it was changed, and monitors keyword rankings weekly to measure impact. Use when implementing audit recommendations, tracking implementation progress, or checking if changes improved rankings. Works for any client.
---

# Audit Implementation Tracker

## Version
- **Current:** 1.0
- **Last Updated:** 2026-02-20
- **Status:** active

### Changelog
- 1.0 (Feb 20) — Initial build


## Purpose
Track the **specific changes made** to a client's site after an SEO audit, then monitor keyword rankings weekly to see if those changes are improving or hurting performance.

## File Structure
Each client gets a tracking file at:
```
clients/<client-slug>-implementation-tracker.md
```

## Tracker Format

```markdown
# [Client Name] — Audit Implementation Tracker

## Audit Info
- Audit delivered: [date]
- Audit report: [link to Google Doc or file path]
- ClickUp task: [task ID and URL]
- Key pages audited: [count]

## Implementation Log
Each entry records WHAT was changed, WHEN, and on WHICH pages.

### [Date] — [Description of changes]
**Changed by:** [Name]
**Pages affected:**
- [URL 1] — [what changed: e.g. "Added meta description", "Rewrote H1 with semantic triple", "Added 3 internal links"]
- [URL 2] — [what changed]

**Keywords to watch:**
- [keyword 1] (target page: [URL]) — baseline rank: [#] ([location])
- [keyword 2] (target page: [URL]) — baseline rank: [#] ([location])

---

## Weekly Ranking Snapshots
Pulled from Agency Analytics every Tuesday 9 AM PST.

### Week 0: [Audit date] — Baseline
| Keyword | Location | Google | Local | Target Page |
|---------|----------|--------|-------|-------------|
| ... | ... | ... | ... | ... |

### Week 1: [Date]
| Keyword | Location | Google (was→now) | Local (was→now) | Notes |
|---------|----------|------------------|-----------------|-------|
| ... | ... | ... | ... | ... |

**Summary:** [X improved, X declined, X unchanged]
**Impact assessment:** [Too early / Positive trend / No movement / Concerning]
```

## Workflow

### 1. After Audit Delivery
- Create the tracker file from this template
- Record baseline rankings for ALL keywords related to audited pages
- Pull from AA Rank Tracker (browser, openclaw profile)

### 2. After Each Implementation
- Add an implementation log entry with:
  - Date
  - Who made the changes
  - Exact pages and what changed on each
  - Which keywords should be affected
  - Baseline rank for those keywords at time of change

### 3. Weekly Ranking Check (Cron - Tuesdays 9 AM PST)
- Pull current rankings from AA for tracked keywords
- Compare to baseline AND to previous week
- Append new week section to tracker
- Flag keywords that moved 5+ positions (up or down)
- Send summary to [REDACTED_NAME] via Telegram

### 4. Monthly Assessment
- After 4 weeks of data, assess overall trend
- Identify which implementations had the most impact
- Flag implementations that may have hurt rankings
- Recommend next actions

## Implementation Categories
Track these types of changes:
- **Meta descriptions** — added or rewritten
- **H1/H2 headers** — rewritten with semantic triples
- **Internal links** — contextual body links added (not nav/template)
- **Schema markup** — added or fixed (LocalBusiness, Service, FAQ, etc.)
- **Content** — new content added, thin content expanded
- **Technical** — page speed, CLS, redirects, canonicals
- **Backlinks** — new backlinks acquired (from vendor or PR)
- **GBP** — Google Business Profile changes

## Cron Job Template
```
Name: [Client] Weekly Ranking Check
Schedule: 0 9 * * 2 (Tuesday 9 AM)
Timezone: America/Los_Angeles
Model: deepseek
Session: isolated
Delivery: announce

Prompt: Weekly [Client] ranking check. Open Agency Analytics in browser 
(openclaw profile), navigate to [Client] > Rank Tracker > Keywords. 
Capture all keywords for [locations]. Compare to baseline and previous 
week in clients/[client-slug]-implementation-tracker.md. Append new week 
section. Flag 5+ position changes. Send summary to [REDACTED_NAME].
```

## Rules
- **Every verification request = record it**: When [REDACTED_NAME] asks you to verify/check an implementation, ALWAYS record what changed, which pages, and when in: (1) the client tracker file, (2) ClickUp comment on the audit task, (3) daily memory file. This is mandatory.
- **Always record implementations BEFORE they happen** (or same day) so we have clean before/after data
- **AA ranking data lags** — Agency Analytics updates rankings every few days to once a week, so the "current" data may be 2-7 days old. Note this in weekly snapshots and don't panic over small movements that could be stale data. Look for trends over 2-3 weeks, not single data points.
- **Never skip a weekly check** — gaps in data make trend analysis useless
- **Track WHO made the change** — helps identify if certain implementers' work is more effective
- **Include the exact page URL** — not just "service pages" but the actual URLs
- **Note what was there before** — e.g. "H1 was 'Our Services' → changed to 'Seattle Attic Insulation Installation Services'"
