# Implementation Guide Quality Rules

*Permanent quality standards for implementation guide generation - March 27, 2026*

## MANDATORY FIXES APPLIED

### FIX 1: Individual Checklist Items (NO MEGA-TASKS)
- ❌ **BEFORE**: One giant task per page with everything mashed together
- ✅ **AFTER**: Each issue type gets its own separate task with checkbox
- **Examples of individual tasks:**
  - One task for meta title fix (5 min)
  - One task for meta description fix (5 min)
  - One task for canonical tag (2 min)
  - One task for H1 fix (3 min)
  - One task for schema markup (20 min)
  - One task for internal linking (5 min each)
  - One task for content rewrite (90 min)

### FIX 2: FIND/REPLACE with Current Content
- ❌ **BEFORE**: Generic placeholders like "[PAGE_URL]"
- ✅ **AFTER**: Pull actual current content from crawl_pages table
- **Required fields shown:**
  - Current meta title → show as CURRENT, suggest replacement
  - Current meta description → show as CURRENT, suggest replacement
  - Current H1 → show as CURRENT
  - Current word count → show exact number
  - Current schema types (or "None")
  - Current canonical (or "Missing")
  - Replace [PAGE_URL] placeholders with actual normalized URLs

### FIX 3: Smart Time Estimation
- ❌ **BEFORE**: Random or per-page time estimates
- ✅ **AFTER**: Time calculated PER individual task type
- **Time map:**
  - meta_title fix: 5 min
  - meta_description fix: 5 min
  - canonical tag: 2 min
  - h1 fix: 3 min
  - schema markup (new): 20 min
  - internal_link addition: 5 min each
  - content_expansion (thin → adequate): 45 min
  - content_rewrite (full rewrite): 90 min
  - orphan_page fix: 10 min
  - redirect fix: 5 min
  - image alt text: 3 min per image
- Page total = sum of individual tasks
- Guide total = sum of all pages

### FIX 4: Deduplication
- ❌ **BEFORE**: "Fix internal links; Fix internal links" appears twice
- ✅ **AFTER**: Deduplicate repeated instructions within tasks
- **Implementation**: `seen_tasks` set with (task_type, task_title) keys

### FIX 5: Quality Documentation
- This file documents permanent quality standards
- Any future changes to the generator must maintain these standards
- Pre-delivery checklist ensures quality before client delivery

## PRE-DELIVERY QUALITY CHECKLIST

Before delivering ANY implementation guide, verify:

### ✅ Individual Tasks Check
- [ ] Each page has multiple individual tasks, not one mega-task
- [ ] Each task has specific title (not "Address identified issues")
- [ ] Task types are granular (meta_title, canonical, schema_markup, etc.)
- [ ] No duplicate tasks within the same page

### ✅ Current Content Check
- [ ] Each page shows "Current Content Summary" with crawl data
- [ ] FIND/REPLACE sections show actual current content
- [ ] No [PAGE_URL] placeholders remain
- [ ] Normalized URLs are used consistently

### ✅ Time Estimation Check
- [ ] Each individual task shows realistic time estimate
- [ ] Time estimates follow the TASK_TIME_MAP standards
- [ ] Page totals sum individual task times
- [ ] Guide total sums all page totals

### ✅ Deduplication Check
- [ ] No repeated instructions within tasks
- [ ] No duplicate tasks with same (type, title)
- [ ] Clean, non-redundant task descriptions

## TECHNICAL IMPLEMENTATION NOTES

### Database Integration
- Primary source: `audit_synthesis` table (merged findings)
- Fallback source: `recommendations` table
- Current content from: `crawl_pages` table filtered by audit_id
- URL matching: exact → normalized → fuzzy matching

### Task Parsing Logic
- Parse JSON `raw_details` from synthesis
- Extract individual findings by tool type
- Map finding types to specific tasks
- Apply time estimates per task type
- Deduplicate at page level

### Quality Validation
- URL validation and normalization
- Current content loading with fallbacks
- Task deduplication with set-based checking
- Time estimation validation against map

## FUTURE MODIFICATIONS

Any developer modifying the implementation guide generator MUST:

1. **Preserve individual task granularity** - No regression to mega-tasks
2. **Maintain current content integration** - Must show actual FIND/REPLACE
3. **Keep smart time estimation** - Use task type → time mapping
4. **Ensure deduplication works** - No duplicate instructions
5. **Update this documentation** - Record any changes to standards

## VERSION HISTORY

- **v3.0 (March 27, 2026)**: PERMANENT QUALITY FIXES applied
  - Individual checklist items instead of mega-tasks
  - Current content integration from crawl_pages
  - Smart per-task time estimation
  - Deduplication of repeated instructions
  - Quality standards documentation

## VIOLATIONS TRACKING

If these quality standards are violated in future client deliveries:

1. **Document the violation** in this file
2. **Fix the underlying cause** in the code
3. **Regenerate the affected guide**
4. **Update tests** to prevent regression

These are PERMANENT fixes - not temporary patches.