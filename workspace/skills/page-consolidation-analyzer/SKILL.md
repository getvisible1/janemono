# Page Consolidation Analyzer

## Version
- **Current:** 1.0
- **Last Updated:** 2026-02-24
- **Status:** active

### Changelog
- 1.0 (Feb 24) — Initial build


**Purpose:** Identify pages that should be merged based on content similarity, keyword overlap, and ranking performance.

## Database Schema

### New Tables

```sql
-- Page embeddings and metadata
CREATE TABLE page_embeddings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id INTEGER NOT NULL,
    url TEXT NOT NULL,
    page_title TEXT,
    word_count INTEGER,
    embedding BLOB,  -- Stored as compressed numpy array
    embedding_model TEXT DEFAULT 'gemini-embedding-001',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(campaign_id, url)
);

-- Page similarity scores
CREATE TABLE page_similarities (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id INTEGER NOT NULL,
    page1_url TEXT NOT NULL,
    page2_url TEXT NOT NULL,
    similarity_score REAL NOT NULL,  -- 0.0 to 1.0
    content_overlap_pct REAL,        -- % of content that overlaps
    keyword_overlap_count INTEGER,   -- Number of shared target keywords
    serp_overlap_count INTEGER,      -- Number of SERPs both pages appear in
    analyzed_at TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(campaign_id, page1_url, page2_url)
);

-- Consolidation recommendations  
CREATE TABLE consolidation_recommendations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id INTEGER NOT NULL,
    primary_url TEXT NOT NULL,       -- Keep this page
    secondary_url TEXT NOT NULL,     -- Merge this page into primary
    similarity_score REAL NOT NULL,
    recommendation_type TEXT NOT NULL, -- 'merge', 'differentiate', 'review'
    confidence_score REAL,           -- 0.0 to 1.0 confidence in recommendation
    reason TEXT,                     -- Why this recommendation was made
    ranking_primary TEXT,            -- AA ranking data for primary page
    ranking_secondary TEXT,          -- AA ranking data for secondary page
    serp_analysis TEXT,              -- JSON of SERP overlap findings
    status TEXT DEFAULT 'pending',   -- 'pending', 'approved', 'rejected', 'implemented'
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    reviewed_by TEXT,
    reviewed_at TEXT
);
```

## Crawler Integration Points

### 1. Content Analysis Phase
- Extract main content text (remove nav, footer, sidebar)
- Calculate word count and content hash
- Generate Gemini embedding for main content

### 2. Similarity Detection Phase  
- Compare all page pairs using cosine similarity
- Flag pairs with >0.75 similarity score
- Calculate content overlap percentage

### 3. SERP Analysis Phase
- Extract target keywords from page content  
- Search Google for each keyword
- Check which pages from same domain appear in results
- Count SERP overlaps between page pairs

### 4. AA Rankings Integration
- Pull ranking data for similar pages
- Compare performance (which page ranks better)
- Factor into consolidation decision

### 5. Recommendation Engine
- Combine similarity + SERP + ranking data
- Generate consolidation recommendations
- Store in database for review

## API Integration

### Gemini Embeddings API
```python
import google.generativeai as genai

def get_page_embedding(content_text):
    """Generate embedding for page content using Gemini."""
    response = genai.embed_content(
        model="models/text-embedding-004",
        content=content_text,
        task_type="retrieval_document"
    )
    return response['embedding']

def calculate_similarity(embedding1, embedding2):
    """Calculate cosine similarity between embeddings."""
    import numpy as np
    return np.dot(embedding1, embedding2) / (
        np.linalg.norm(embedding1) * np.linalg.norm(embedding2)
    )
```

## Decision Matrix

| Similarity Score | SERP Overlap | Ranking Performance | Recommendation |
|-----------------|--------------|-------------------|----------------|
| >0.9 | High | One clearly wins | **MERGE** - Consolidate to winner |
| >0.8 | High | Similar performance | **MERGE** - Consolidate to stronger |
| >0.8 | Low | Different keywords | **DIFFERENTIATE** - Optimize separately |
| 0.6-0.8 | Medium | One wins | **REVIEW** - Manual decision needed |
| <0.6 | Any | Any | **KEEP SEPARATE** - Sufficiently different |

## Output Format

### Audit Integration
```markdown
## 🔄 Page Consolidation Analysis

### High-Confidence Merge Recommendations
1. **Merge: /attic-sanitation → /attic-cleaning**
   - Similarity: 0.94 (94% content overlap)
   - SERP overlap: 8/10 keywords
   - Performance: attic-cleaning ranks better (avg pos 15 vs 23)
   - Impact: Consolidate authority, eliminate cannibalization

2. **Merge: /services/duct-cleaning → /air-duct-cleaning**
   - Similarity: 0.89 (89% content overlap)  
   - SERP overlap: 6/8 keywords
   - Performance: air-duct-cleaning has more backlinks

### Review Needed
1. **Review: /crawl-space-cleaning vs /crawl-space-encapsulation**
   - Similarity: 0.72 (borderline)
   - Different target keywords but some overlap
   - Manual review recommended
```

## Implementation Steps

1. **Database setup** - Add tables to rankings.db
2. **Gemini API integration** - Set up embedding generation
3. **Crawler enhancement** - Add similarity analysis phase
4. **SERP checking** - Browser automation for keyword overlap
5. **Recommendation engine** - Decision logic implementation
6. **Audit integration** - Output formatting in existing audit reports

## Configuration

```python
# Similarity thresholds
SIMILARITY_THRESHOLD_MERGE = 0.85      # Auto-recommend merge
SIMILARITY_THRESHOLD_REVIEW = 0.70     # Flag for manual review
SIMILARITY_THRESHOLD_IGNORE = 0.60     # Below this, keep separate

# SERP overlap thresholds
SERP_OVERLAP_HIGH = 0.70              # 70%+ shared SERP presence
SERP_OVERLAP_MEDIUM = 0.40            # 40-70% shared SERP presence

# Content analysis
MIN_WORD_COUNT = 200                  # Skip thin pages
MAX_PAGES_TO_ANALYZE = 1000          # Performance limit
```

## Usage

### Standalone Analysis
```bash
python skills/page-consolidation-analyzer/analyze.py --domain [REDACTED_NAME]company.com --output consolidation-report.json
```

### Integrated with Crawler
```bash
python skills/seo-crawler/crawl.py [REDACTED_NAME]company.com --include-consolidation-analysis --max-pages 500
```

The analysis results are stored in the database and included in audit reports automatically.