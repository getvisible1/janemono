# Audit Synthesis Engine

The `audit_synthesis.py` tool merges overlapping findings from multiple audit tools into unified, deduplicated recommendations. Instead of having 4 separate tasks for the same page flagged by different tools, you get ONE merged recommendation that cites all contributing tools.

## Usage

```bash
# Run synthesis on a completed audit
python tools/audit_synthesis.py --audit-id 42

# Test with mock data
python tools/audit_synthesis.py --audit-id 999 --test

# Use different database
python tools/audit_synthesis.py --audit-id 42 --db path/to/rankings.db
```

## What It Does

### 1. **Gathers Findings** from all audit tables:
- `technical_seo_checks` — meta tags, schema, headers
- `qrg_scores` — content quality (flags pages < 70/100)
- `geo_scores` — AI search readiness (flags pages < 70/100) 
- `abcd_scores` — creative effectiveness (flags pages < 70/100)
- `content_dispositions` — keep/rewrite/merge decisions
- `thin_content` — pages with insufficient content
- `orphan_pages` — pages with no internal links
- `internal_link_depth` — poorly linked pages
- `url_cannibalization` — keyword conflicts
- `entity_page_focus` — entity clarity issues
- `content_uniqueness` — duplicate content
- `pagerank_scores` — low authority pages

### 2. **Groups by URL** — All findings for the same page go together

### 3. **Creates Merged Recommendations**:

**Before Synthesis:**
- Technical SEO: "Fix missing meta description"
- QRG Quality: "Improve content quality (score: 45/100)"
- Thin Content: "Expand content to 500+ words"
- Orphan Detection: "Add internal links"

**After Synthesis:**
- **ONE recommendation**: "Rewrite content to expand content depth, improve content quality. Fix technical issues: missing meta description. Add internal links. (Flagged by: technical_seo, qrg_quality, thin_content, orphan_detection)"

### 4. **Calculates Priority**:
- **Critical**: 3+ tools OR keyword cannibalization OR orphan pages with traffic
- **High**: 2+ tools OR orphan pages OR thin content with traffic
- **Medium**: 1-2 tools with moderate severity
- **Low**: Minor single-tool issues

### 5. **Stores Results** in `audit_synthesis` table

## Output Examples

```
=== AUDIT SYNTHESIS SUMMARY (Audit ID: 42) ===
📊 PAGES ANALYZED: 89
📈 DEDUPLICATION RATIO: 1,247 raw findings → 89 merged recommendations

🚨 PRIORITY DISTRIBUTION:
   Critical: 12 pages
   High:     23 pages  
   Medium:   38 pages
   Low:      16 pages

🔧 TOOL OVERLAP ANALYSIS:
   3+ tools flagged: 18 pages (critical attention needed)
   2 tools flagged:  31 pages (high priority)
   1 tool flagged:   40 pages (medium priority)

🔥 TOP CRITICAL ISSUES:
   1. /practice-areas/criminal-defense
      Issue: Thin content with additional quality issues
      Tools: qrg_quality, thin_content, orphan_detection, technical_seo (4 total)
      Action: Rewrite content to expand content depth, improve content quality...
```

## Integration

The synthesis engine is designed to run **after** all other audit tools complete. It reads their results and creates the final implementation roadmap.

**Workflow:**
1. Run technical crawl → `technical_seo_checks`
2. Run QRG analysis → `qrg_scores` 
3. Run entity analysis → `entity_page_focus`
4. Run content disposition → `content_dispositions`
5. **Run synthesis** → `audit_synthesis` (final recommendations)

## Database Schema

The tool creates the `audit_synthesis` table:

```sql
CREATE TABLE audit_synthesis (
    id INTEGER PRIMARY KEY,
    audit_id INTEGER NOT NULL,
    url TEXT NOT NULL,
    primary_issue TEXT NOT NULL,
    contributing_tools TEXT NOT NULL,  -- JSON array
    tool_count INTEGER NOT NULL,
    merged_recommendation TEXT NOT NULL,
    priority TEXT NOT NULL,           -- critical/high/medium/low
    details TEXT,                     -- JSON with raw findings
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
```

## Benefits

1. **Eliminates Duplication**: 7,000+ raw findings → 100 actionable tasks
2. **Prioritizes by Impact**: Pages flagged by multiple tools get critical priority
3. **Contextual Recommendations**: Merges related issues into single fix
4. **Implementation Ready**: Each recommendation is actionable and complete
5. **Tool Attribution**: Shows which tools contributed to each finding

This transforms overwhelming audit data into a focused action plan.