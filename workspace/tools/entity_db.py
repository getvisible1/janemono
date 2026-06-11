#!/usr/bin/env python3
"""
Entity Database Helper - Support for v4 Entity Analyzer Output

Functions to save/load v4 entity analyzer output including domain graphs,
hierarchical entity data, and compatibility with existing page_entities structure.
"""

import sqlite3
import json
import time
from pathlib import Path
from typing import Dict, List, Optional, Any, Tuple
from datetime import datetime


def get_db_path() -> str:
    """Get the path to the rankings database."""
    workspace = Path(__file__).parent.parent
    return str(workspace / "data" / "rankings.db")


def ensure_v4_schema(db_path: str = None):
    """Ensure all v4 schema additions exist."""
    if not db_path:
        db_path = get_db_path()
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # Create domain_graphs table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS domain_graphs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            client_name TEXT NOT NULL,
            campaign_id INTEGER,
            domain TEXT NOT NULL,
            discovery_urls TEXT,  -- JSON array of URLs used for discovery
            graph_json TEXT NOT NULL,  -- Full cached graph JSON
            node_count INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # Create entity_hierarchy table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS entity_hierarchy (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            graph_id INTEGER NOT NULL,  -- FK to domain_graphs
            node_id TEXT NOT NULL,  -- GP_01, P_01, C_01
            node_name TEXT NOT NULL,
            level TEXT NOT NULL,  -- grandparent, parent, child
            parent_node_id TEXT,  -- FK within hierarchy
            edge_type TEXT,  -- is_a, part_of, related_to, provides, requires, etc.
            wikidata_qid TEXT,
            wikipedia_url TEXT,
            cross_reference TEXT,
            entity_status TEXT DEFAULT 'Unverified',  -- Verified/Unverified/Ambiguous
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (graph_id) REFERENCES domain_graphs(id)
        )
    ''')
    
    # Check existing columns in page_entities
    existing_columns = [row[1] for row in cursor.execute('PRAGMA table_info(page_entities)').fetchall()]
    
    # Add v4 columns to page_entities if they don't exist
    v4_columns = [
        ('hierarchy_level', 'TEXT'),
        ('graph_node_id', 'TEXT'),
        ('parent_node_id', 'TEXT'),
        ('wikidata_qid', 'TEXT'),
        ('cross_reference', 'TEXT'),
        ('analyzer_version', 'TEXT DEFAULT "v1"'),
        ('graph_id', 'INTEGER')
    ]
    
    for col_name, col_type in v4_columns:
        if col_name not in existing_columns:
            cursor.execute(f'ALTER TABLE page_entities ADD COLUMN {col_name} {col_type}')
            print(f"Added {col_name} to page_entities")
    
    # Check existing columns in entity_gaps
    existing_gaps_columns = [row[1] for row in cursor.execute('PRAGMA table_info(entity_gaps)').fetchall()]
    
    # Add v4 columns to entity_gaps if they don't exist
    gaps_v4_columns = [
        ('wikidata_qid', 'TEXT'),
        ('hierarchy_level', 'TEXT')
    ]
    
    for col_name, col_type in gaps_v4_columns:
        if col_name not in existing_gaps_columns:
            cursor.execute(f'ALTER TABLE entity_gaps ADD COLUMN {col_name} {col_type}')
            print(f"Added {col_name} to entity_gaps")
    
    conn.commit()
    conn.close()
    print("V4 schema ensured")


def save_domain_graph(client_name: str, domain: str, discovery_urls: List[str], 
                     graph_data: Dict, campaign_id: int = None) -> int:
    """
    Save domain graph to database.
    
    Returns:
        graph_id: ID of the saved graph
    """
    ensure_v4_schema()
    conn = sqlite3.connect(get_db_path())
    cursor = conn.cursor()
    
    # Calculate node count
    node_count = (
        len(graph_data.get('grandparent_nodes', [])) + 
        len(graph_data.get('parent_nodes', [])) + 
        len(graph_data.get('child_nodes', []))
    )
    
    # Insert domain graph
    cursor.execute('''
        INSERT INTO domain_graphs 
        (client_name, campaign_id, domain, discovery_urls, graph_json, node_count, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
    ''', (
        client_name,
        campaign_id,
        domain,
        json.dumps(discovery_urls),
        json.dumps(graph_data),
        node_count
    ))
    
    graph_id = cursor.lastrowid
    
    # Insert hierarchy nodes
    all_nodes = []
    
    # Add grandparent nodes
    for node in graph_data.get('grandparent_nodes', []):
        all_nodes.append((
            graph_id,
            node.get('id', ''),
            node.get('name', ''),
            'grandparent',
            None,  # No parent for grandparent
            node.get('edge_type', ''),
            node.get('qid', ''),
            node.get('wikipedia_url', ''),
            node.get('cross_reference', ''),
            node.get('status', 'Unverified')
        ))
    
    # Add parent nodes
    for node in graph_data.get('parent_nodes', []):
        all_nodes.append((
            graph_id,
            node.get('id', ''),
            node.get('name', ''),
            'parent',
            node.get('parent_id', ''),
            node.get('edge_type', ''),
            node.get('qid', ''),
            node.get('wikipedia_url', ''),
            node.get('cross_reference', ''),
            node.get('status', 'Unverified')
        ))
    
    # Add child nodes
    for node in graph_data.get('child_nodes', []):
        all_nodes.append((
            graph_id,
            node.get('id', ''),
            node.get('name', ''),
            'child',
            node.get('parent_id', ''),
            node.get('edge_type', ''),
            node.get('qid', ''),
            node.get('wikipedia_url', ''),
            node.get('cross_reference', ''),
            node.get('status', 'Unverified')
        ))
    
    cursor.executemany('''
        INSERT INTO entity_hierarchy 
        (graph_id, node_id, node_name, level, parent_node_id, edge_type, 
         wikidata_qid, wikipedia_url, cross_reference, entity_status)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', all_nodes)
    
    conn.commit()
    conn.close()
    
    print(f"Saved domain graph: {client_name} ({domain}) -> ID {graph_id}, {node_count} nodes")
    return graph_id


def load_domain_graph(client_name: str = None, campaign_id: int = None, 
                     domain: str = None) -> Optional[Dict]:
    """
    Load most recent domain graph for a client.
    
    Args:
        client_name: Client name
        campaign_id: Campaign ID (optional)
        domain: Domain (optional)
    
    Returns:
        Dictionary with graph data or None
    """
    ensure_v4_schema()
    conn = sqlite3.connect(get_db_path())
    cursor = conn.cursor()
    
    # Build query based on available filters
    where_clauses = []
    params = []
    
    if client_name:
        where_clauses.append("client_name = ?")
        params.append(client_name)
    
    if campaign_id:
        where_clauses.append("campaign_id = ?")
        params.append(campaign_id)
    
    if domain:
        where_clauses.append("domain = ?")
        params.append(domain)
    
    where_sql = " AND ".join(where_clauses) if where_clauses else "1=1"
    
    cursor.execute(f'''
        SELECT id, client_name, domain, discovery_urls, graph_json, node_count, created_at
        FROM domain_graphs 
        WHERE {where_sql}
        ORDER BY updated_at DESC 
        LIMIT 1
    ''', params)
    
    row = cursor.fetchone()
    conn.close()
    
    if not row:
        return None
    
    graph_id, client, domain, urls_json, graph_json, node_count, created = row
    
    return {
        'graph_id': graph_id,
        'client_name': client,
        'domain': domain,
        'discovery_urls': json.loads(urls_json),
        'graph': json.loads(graph_json),
        'node_count': node_count,
        'created_at': created
    }


def save_page_entities(page_url: str, entities: List[Dict], hierarchy: Dict = None, 
                      graph_id: int = None, audit_id: int = None, campaign_id: int = None,
                      analyzer_version: str = 'v4') -> int:
    """
    Save v4 entity output to page_entities table.
    
    Args:
        page_url: URL of the page
        entities: List of entities from v4 analyzer
        hierarchy: Hierarchy data (optional)
        graph_id: ID of domain graph (optional)
        audit_id: Audit ID (optional) 
        campaign_id: Campaign ID (optional)
        analyzer_version: Version tag
    
    Returns:
        Number of entities saved
    """
    ensure_v4_schema()
    conn = sqlite3.connect(get_db_path())
    cursor = conn.cursor()
    
    # Create run_id for this batch
    run_id = f"v4_{int(time.time())}"
    scan_date = datetime.now().isoformat()
    
    saved_count = 0
    
    # If we have entities with v4 format (from scan results)
    if entities and isinstance(entities[0], dict) and 'entity' in entities[0]:
        # V4 scan result format
        for entity_data in entities:
            # Extract v4-specific fields
            graph_node_id = entity_data.get('graph_node_id', '')
            hierarchy_level = entity_data.get('level', '')
            parent_node_id = entity_data.get('parent', '')
            cross_reference = entity_data.get('cross_reference', '')
            wikidata_qid = ''  # Populated later if available
            
            cursor.execute('''
                INSERT INTO page_entities 
                (run_id, scan_date, audit_id, page_url, entity_name, entity_type, 
                 mention_count, relevance_pct, wikipedia_url, related_words, 
                 hierarchy_level, graph_node_id, parent_node_id, wikidata_qid, 
                 cross_reference, analyzer_version, graph_id, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                run_id,
                scan_date,
                audit_id,
                page_url,
                entity_data.get('entity', ''),
                entity_data.get('type', ''),
                entity_data.get('count', 0),
                entity_data.get('salience', 0.0) * 100,  # Convert to percentage
                '',  # wikipedia_url 
                entity_data.get('entity', '').lower(),  # related_words
                hierarchy_level,
                graph_node_id,
                parent_node_id,
                wikidata_qid,
                cross_reference,
                analyzer_version,
                graph_id,
                scan_date
            ))
            saved_count += 1
            
    elif entities and isinstance(entities[0], dict) and 'name' in entities[0]:
        # V4 single-page format (backwards compatible)
        for entity_data in entities:
            cursor.execute('''
                INSERT INTO page_entities 
                (run_id, scan_date, audit_id, page_url, entity_name, entity_type, 
                 mention_count, relevance_pct, wikipedia_url, related_words, 
                 analyzer_version, graph_id, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                run_id,
                scan_date,
                audit_id,
                page_url,
                entity_data.get('entity', entity_data.get('name', '')),
                entity_data.get('type', ''),
                entity_data.get('count', 0),
                entity_data.get('relevance_pct', 0.0),
                entity_data.get('wikipedia_url', ''),
                entity_data.get('related_words', ''),
                analyzer_version,
                graph_id,
                scan_date
            ))
            saved_count += 1
    
    conn.commit()
    conn.close()
    
    print(f"Saved {saved_count} entities for {page_url}")
    return saved_count


def save_entity_scan_results(scan_results: List[Dict], graph_id: int, campaign_id: int = None) -> int:
    """
    Batch save results from a multi-page entity scan.
    
    Args:
        scan_results: List of page scan results from v4 analyzer
        graph_id: ID of the domain graph used
        campaign_id: Campaign ID (optional)
    
    Returns:
        Total number of entities saved
    """
    total_saved = 0
    
    for result in scan_results:
        page_url = result.get('url', '')
        entities = result.get('entities', [])
        
        if page_url and entities:
            count = save_page_entities(
                page_url=page_url,
                entities=entities,
                graph_id=graph_id,
                campaign_id=campaign_id,
                analyzer_version='v4'
            )
            total_saved += count
    
    print(f"Batch saved {total_saved} entities from {len(scan_results)} pages")
    return total_saved


def get_entity_overlap(campaign_id: int) -> List[Dict]:
    """
    Query page_entities to find entities appearing on multiple pages.
    
    Args:
        campaign_id: Campaign ID to filter by
    
    Returns:
        List of overlap data with entity names and page counts
    """
    ensure_v4_schema()
    conn = sqlite3.connect(get_db_path())
    cursor = conn.cursor()
    
    # Find entities that appear on multiple pages
    cursor.execute('''
        SELECT 
            entity_name,
            entity_type,
            COUNT(DISTINCT page_url) as page_count,
            GROUP_CONCAT(DISTINCT page_url) as pages,
            AVG(mention_count) as avg_mentions,
            MAX(mention_count) as max_mentions,
            AVG(relevance_pct) as avg_relevance
        FROM page_entities
        WHERE audit_id IN (
            SELECT id FROM audits WHERE campaign_id = ?
        )
        GROUP BY entity_name, entity_type
        HAVING page_count > 1
        ORDER BY page_count DESC, avg_relevance DESC
    ''', (campaign_id,))
    
    results = []
    for row in cursor.fetchall():
        results.append({
            'entity_name': row[0],
            'entity_type': row[1],
            'page_count': row[2],
            'pages': row[3].split(',') if row[3] else [],
            'avg_mentions': row[4],
            'max_mentions': row[5],
            'avg_relevance': row[6]
        })
    
    conn.close()
    return results


def get_page_distinctness(campaign_id: int) -> List[Dict]:
    """
    Calculate per-page distinctness scores (unique entities / total entities).
    
    Args:
        campaign_id: Campaign ID to analyze
    
    Returns:
        List of page distinctness data
    """
    ensure_v4_schema()
    conn = sqlite3.connect(get_db_path())
    cursor = conn.cursor()
    
    # Get entity counts per page
    cursor.execute('''
        SELECT 
            page_url,
            COUNT(*) as total_entities,
            COUNT(CASE 
                WHEN entity_name IN (
                    SELECT entity_name FROM page_entities pe2 
                    WHERE pe2.audit_id = pe.audit_id 
                    AND pe2.page_url != pe.page_url
                    GROUP BY entity_name HAVING COUNT(*) > 0
                ) THEN NULL ELSE 1 END
            ) as unique_entities
        FROM page_entities pe
        WHERE audit_id IN (
            SELECT id FROM audits WHERE campaign_id = ?
        )
        GROUP BY page_url
        ORDER BY page_url
    ''', (campaign_id,))
    
    results = []
    for row in cursor.fetchall():
        page_url = row[0]
        total = row[1]
        unique = row[2]
        
        distinctness_score = (unique / total) if total > 0 else 0
        
        results.append({
            'page_url': page_url,
            'total_entities': total,
            'unique_entities': unique,
            'distinctness_score': round(distinctness_score, 3)
        })
    
    conn.close()
    return results


def main():
    """Test the entity_db functions."""
    # Ensure schema is up to date
    ensure_v4_schema()
    
    # Load test data
    test_file = Path(__file__).parent.parent / "tmp" / "v4-test-[REDACTED_NAME].json"
    if not test_file.exists():
        print(f"Test file not found: {test_file}")
        return
    
    with open(test_file, 'r') as f:
        test_data = json.load(f)
    
    print("Testing entity_db functions...")
    
    # Test 1: Save hierarchy if present
    hierarchy = test_data.get('hierarchy')
    if hierarchy:
        print("\n1. Testing save_domain_graph...")
        graph_id = save_domain_graph(
            client_name="[REDACTED_NAME] Law",
            domain="[REDACTED_NAME]law.com",
            discovery_urls=[test_data['url']],
            graph_data=hierarchy,
            campaign_id=1619594  # Known [REDACTED_NAME] campaign ID
        )
        print(f"   Graph ID: {graph_id}")
    else:
        print("No hierarchy data found in test file")
        graph_id = None
    
    # Test 2: Save page entities
    print("\n2. Testing save_page_entities...")
    entities = test_data.get('entities', [])
    count = save_page_entities(
        page_url=test_data['url'],
        entities=entities,
        hierarchy=hierarchy,
        graph_id=graph_id,
        audit_id=999,  # Test audit ID
        analyzer_version='v4_test'
    )
    print(f"   Saved {count} entities")
    
    # Test 3: Load domain graph
    if graph_id:
        print("\n3. Testing load_domain_graph...")
        loaded = load_domain_graph(client_name="[REDACTED_NAME] Law")
        if loaded:
            print(f"   Loaded graph: {loaded['domain']} ({loaded['node_count']} nodes)")
            
            # Test 4: Verify hierarchy nodes are in entity_hierarchy
            print("\n4. Testing entity_hierarchy lookup...")
            conn = sqlite3.connect(get_db_path())
            cursor = conn.cursor()
            
            cursor.execute('''
                SELECT level, COUNT(*) 
                FROM entity_hierarchy 
                WHERE graph_id = ?
                GROUP BY level
            ''', (graph_id,))
            
            level_counts = dict(cursor.fetchall())
            conn.close()
            
            print(f"   Hierarchy node counts: {level_counts}")
        else:
            print("Failed to load domain graph")
    
    print("\nTest complete!")


if __name__ == "__main__":
    main()