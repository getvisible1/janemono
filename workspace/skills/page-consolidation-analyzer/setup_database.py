"""
Setup database tables for Page Consolidation Analyzer
"""
import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'data', 'rankings.db')

def setup_consolidation_tables():
    """Add page consolidation tables to rankings.db"""
    conn = sqlite3.connect(DB_PATH)
    
    # Create the new tables
    conn.executescript("""
        -- Page embeddings and metadata
        CREATE TABLE IF NOT EXISTS page_embeddings (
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
        CREATE TABLE IF NOT EXISTS page_similarities (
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
        CREATE TABLE IF NOT EXISTS consolidation_recommendations (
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

        -- Indexes for performance
        CREATE INDEX IF NOT EXISTS idx_page_embeddings_campaign ON page_embeddings(campaign_id);
        CREATE INDEX IF NOT EXISTS idx_page_embeddings_url ON page_embeddings(url);
        CREATE INDEX IF NOT EXISTS idx_page_similarities_campaign ON page_similarities(campaign_id);
        CREATE INDEX IF NOT EXISTS idx_page_similarities_score ON page_similarities(similarity_score DESC);
        CREATE INDEX IF NOT EXISTS idx_consolidation_recs_campaign ON consolidation_recommendations(campaign_id);
        CREATE INDEX IF NOT EXISTS idx_consolidation_recs_status ON consolidation_recommendations(status);
    """)
    
    conn.commit()
    conn.close()
    print("Database tables created successfully!")

if __name__ == "__main__":
    setup_consolidation_tables()
    
    # Verify tables were created
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE '%consolidation%' OR name LIKE '%embedding%' OR name LIKE '%similarities%'")
    tables = cursor.fetchall()
    print("Created tables:")
    for table in tables:
        print(f"   - {table[0]}")
    conn.close()