# Database Architecture - SEO Audit Pipeline

## Overview

The SEO audit pipeline uses a **single database architecture** to prevent cross-client contamination and ensure data integrity.

## Database Structure

### Primary Database: `data/rankings.db`
- **Single source of truth** for all audit and ranking data
- Contains all migrated tables from the deprecated `analytics.db`
- Every table includes a `campaign_id` column for client data isolation

### Deprecated Database: `data/analytics.db` 
- **Kept as backup only** - do not use for new development
- Data has been migrated to `rankings.db`
- Will be removed in future cleanup

## Data Isolation Rules

### 🚨 MANDATORY: Campaign ID Filtering
**Every database query MUST filter by `campaign_id`** to prevent cross-client data leaks.

```sql
-- ✅ CORRECT: Always filter by campaign_id
SELECT * FROM gsc_keywords WHERE campaign_id = ? AND clicks > 100

-- ❌ WRONG: No campaign_id filter - will return data from all clients
SELECT * FROM gsc_keywords WHERE clicks > 100
```

### Campaign ID Enforcement
- All queries must include `WHERE campaign_id = ?`
- All inserts must include `campaign_id` in the data
- Use the shared database client (`tools/db_client.py`) to enforce this automatically

## Using the Database Client

### Import and Basic Usage
```python
from tools.db_client import get_connection, query, insert, execute

# Query with automatic campaign_id filtering
results = query("SELECT * FROM gsc_keywords", campaign_id=1224813)
results = query("SELECT * FROM gsc_keywords WHERE clicks > ?", campaign_id=1224813, params=[100])

# Insert with automatic campaign_id inclusion
data = {
    'url': '[URL_REDACTED]',
    'query': 'target keyword',
    'clicks': 50,
    'impressions': 1000
}
row_id = insert('gsc_keywords', data, campaign_id=1224813)

# Execute UPDATE/DELETE with automatic campaign_id filtering
affected = execute(
    "UPDATE gsc_keywords SET position = ? WHERE query = ?",
    campaign_id=1224813,
    params=[7.2, 'target keyword']
)
```

### Bulk Operations
```python
# Bulk insert multiple rows
keywords = [
    {'url': '[URL_REDACTED]', 'query': 'keyword1', 'clicks': 10},
    {'url': '[URL_REDACTED]', 'query': 'keyword2', 'clicks': 20},
]
count = bulk_insert('gsc_keywords', keywords, campaign_id=1224813)
```

### Raw Connection (Advanced)
```python
# For complex queries requiring raw connection
conn = get_connection(campaign_id=1224813)
try:
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM gsc_keywords WHERE campaign_id = ?", (1224813,))
    result = cursor.fetchone()
finally:
    conn.close()
```

## Key Tables (Post-Migration)

### GSC Data Tables (Migrated from analytics.db)
- **`gsc_keywords`** - Keyword-level GSC data (page + query dimensions)
- **`gsc_pages`** - Page-level GSC data (accurate impression counts)
- **`gsc_property_totals`** - Site-wide GSC totals (no dimensions)
- **`ga4_data`** - Google Analytics 4 metrics

### Core Audit Tables
- **`clients`** - Client configuration and metadata
- **`audits`** - Audit run tracking
- **`recommendations`** - SEO recommendations per audit
- **`crawl_pages`** - Technical crawl data
- **`rankings`** - Keyword ranking history

### Conditional Shopify/Ecommerce Tables
These tables are only populated when Phase 0 confirms a Shopify/ecommerce audit. They still include `campaign_id` and must be queried with both `audit_id` and `campaign_id`.

- **`shopify_audit_scope`** - Stores the Phase 0 Shopify/ecommerce answer, platform confidence, confirmation source, and evidence.
- **`shopify_module_runs`** - Tracks each Shopify module run as FULL DATA or CANNOT COLLECT, including source files and row counts.
- **`shopify_template_samples`** - Stores selected Shopify template/page samples and the evidence behind each sample.
- **`shopify_duplicate_patterns`** - Stores product-in-collection, shop-all, search, tag/filter/sort, pagination, canonical, noindex, and other duplicate/index-bloat evidence.
- **`shopify_collection_opportunities`** - Stores proposed collection/category opportunities, inventory fit, competitor examples, metadata directions, FAQs, internal links, metafields needed, priority, and routing.
- **`shopify_metafield_gaps`** - Stores product/category fact gaps, schema/filter alignment gaps, recommended namespace/key, display placement, and implementation routing.
- **`shopify_ai_visibility_prompts`** - Stores Golden Prompt monitoring evidence across AI/search source surfaces, citations, competitors, answer accuracy, owned-page gaps, and recommended corrections.

### Supporting Tables
- **`keywords`** - Target keyword lists per client
- **`pagerank_scores`** - Internal link authority metrics
- **`redirect_chains`** - Redirect analysis results
- Many others (see database schema for complete list)

## Safety Features

### Automatic Campaign ID Enforcement
The `db_client.py` module automatically:
- Adds `WHERE campaign_id = ?` to all SELECT queries
- Includes `campaign_id` in all INSERT statements  
- Validates that `campaign_id` is provided and not None
- Throws errors if `campaign_id` is missing

### Error Prevention
```python
# This will raise ValueError
query("SELECT * FROM gsc_keywords", campaign_id=None)  # Error!
insert('gsc_keywords', data, campaign_id=None)         # Error!
```

## Migration Status

✅ **Completed:**
- All analytics.db tables migrated to rankings.db
- Schema preserved exactly (CREATE TABLE IF NOT EXISTS)
- All data rows copied with duplicate protection
- Database client created with campaign_id enforcement

✅ **Updated Tools:**
- `tools/gsc_smart_pull.py` - Now writes to rankings.db
- `tools/competitor_serp_analyzer.py` - Queries rankings.db with campaign_id filter

🔄 **Next Steps:**
- Update remaining tools to use `db_client.py`
- Remove analytics.db references from other scripts
- Eventually remove analytics.db backup file

## Best Practices

1. **Always use db_client.py** for database operations
2. **Never write raw SQL without campaign_id filtering**
3. **Test queries with multiple campaign_ids** to ensure isolation
4. **Use transaction commits** for data consistency
5. **Handle database errors gracefully** with try/catch blocks

## Campaign ID Reference

Common campaign IDs for testing:
- [REDACTED_NAME]: `1224813`
- [REDACTED_NAME] Law: `1619594`
- (See `clients` table for complete list)

## Schema Evolution

When adding new tables:
1. Always include `campaign_id INTEGER NOT NULL` column
2. Create appropriate indexes on campaign_id
3. Use `db_client.py` for all operations
4. Document the table purpose and relationships

Example:
```sql
CREATE TABLE new_audit_table (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id INTEGER NOT NULL,
    url TEXT NOT NULL,
    metric_value REAL,
    created_at TEXT DEFAULT (datetime('now'))
);

CREATE INDEX idx_new_audit_campaign ON new_audit_table(campaign_id);
```

This architecture ensures data integrity, prevents client contamination, and provides a clean foundation for scaling the SEO audit pipeline.
