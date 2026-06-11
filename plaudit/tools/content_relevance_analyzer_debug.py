#!/usr/bin/env python3
"""
Content Relevance Analyzer - Debug Version
Tests with limited pages and verbose output
"""

import argparse
import json
import os
import sqlite3
import time
from datetime import datetime
from urllib.parse import urlparse
import openai
import h[REDACTED_NAME]b


def load_credentials():
    """Load OpenAI API key from credentials file."""
    with open('.credentials', 'r', encoding='utf-8') as f:
        content = f.read()
        in_openai_section = False
        for line in content.split('\n'):
            line = line.strip()
            if line.startswith('## OpenAI'):
                in_openai_section = True
                continue
            elif line.startswith('##') and in_openai_section:
                break
            elif in_openai_section and line.startswith('- API Key:'):
                return line.split(':', 1)[1].strip()
    return None


def main():
    print("Content Relevance Analyzer - Debug Version")
    print("=" * 50)
    
    # Load API key
    api_key = load_credentials()
    if not api_key:
        print("ERROR: No OpenAI API key found")
        return 1
        
    client = openai.OpenAI(api_key=api_key)
    print("[OK] OpenAI API key loaded")
    
    # Load crawl data
    crawl_path = 'clients/[REDACTED_NAME]-audit-2026-03-25/[REDACTED_NAME]law-crawl.json/[REDACTED_NAME]law-com-crawl.json'
    
    with open(crawl_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    pages = {page['url']: page for page in data['pages']}
    print(f"[OK] Loaded {len(pages)} pages from crawl")
    
    # Filter to practice-areas pages, limit to first 3 for testing
    practice_pages = {url: data for url, data in pages.items() if '/practice-areas/' in url}
    practice_pages = dict(list(practice_pages.items())[:3])  # First 3 only
    
    print(f"[OK] Testing with {len(practice_pages)} practice-area pages:")
    for url in practice_pages.keys():
        print(f"  - {url}")
    
    # Connect to database
    conn = sqlite3.connect('data/rankings.db')
    print("[OK] Connected to database")
    
    # Create table
    conn.execute("""
        CREATE TABLE IF NOT EXISTS content_relevance_debug (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            audit_id INTEGER,
            page_url TEXT,
            relevance_score INTEGER,
            recommendations TEXT,
            created_at TEXT
        )
    """)
    
    # Process each page
    for i, (page_url, page_data) in enumerate(practice_pages.items(), 1):
        print(f"\n[{i}/3] Processing: {page_url}")
        
        content_text = page_data.get('body_text', '')
        page_title = page_data.get('title', '')
        
        if not content_text:
            print("  [SKIP] No body text")
            continue
            
        print(f"  Title: {page_title}")
        print(f"  Content: {len(content_text)} chars")
        
        # Get GSC queries
        queries = conn.execute("""
            SELECT query, clicks, impressions 
            FROM gsc_query_data 
            WHERE audit_id = 37 AND url = ?
            LIMIT 5
        """, (page_url,)).fetchall()
        
        print(f"  GSC queries: {len(queries)}")
        
        # Build prompt
        query_text = ""
        if queries:
            query_text = "\\nTop queries:\\n"
            for query, clicks, impressions in queries[:3]:
                query_text += f"- '{query}' ({clicks} clicks, {impressions} impressions)\\n"
        else:
            query_text = "\\nNo GSC data available.\\n"
        
        prompt = f"""Analyze this legal practice page for SEO content relevance.

URL: {page_url}
Title: {page_title}
{query_text}

Content preview (first 1500 chars):
{content_text[:1500]}

Rate relevance 1-10 and give 2-3 specific recommendations as JSON:
{{"relevance_score": 7, "recommendations": ["Add penalty details", "Include defense strategies"]}}"""

        print("  [API] Calling OpenAI...")
        
        try:
            response = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3,
                max_tokens=500
            )
            
            result_text = response.choices[0].message.content
            print(f"  [API] Response received ({len(result_text)} chars)")
            
            # Parse JSON
            if '```json' in result_text:
                result_text = result_text.split('```json')[1].split('```')[0].strip()
            elif '```' in result_text:
                result_text = result_text.split('```')[1].split('```')[0].strip()
            
            result = json.loads(result_text)
            score = result.get('relevance_score', 0)
            recommendations = result.get('recommendations', [])
            
            print(f"  [RESULT] Score: {score}/10, Recommendations: {len(recommendations)}")
            
            # Save to database
            conn.execute("""
                INSERT INTO content_relevance_debug 
                (audit_id, page_url, relevance_score, recommendations, created_at)
                VALUES (?, ?, ?, ?, ?)
            """, (
                37,
                page_url,
                score,
                json.dumps(recommendations),
                datetime.now().isoformat()
            ))
            conn.commit()
            
            print("  [DB] Saved to database")
            
        except json.JSONDecodeError as e:
            print(f"  [ERROR] JSON parse error: {e}")
            print(f"  Raw response: {result_text[:200]}...")
        except Exception as e:
            print(f"  [ERROR] API call failed: {e}")
        
        print("  [DELAY] Waiting 1s...")
        time.sleep(1)
    
    print("\n" + "=" * 50)
    print("DEBUG TEST COMPLETE")
    
    # Show results
    results = conn.execute("""
        SELECT page_url, relevance_score, recommendations 
        FROM content_relevance_debug 
        WHERE audit_id = 37 
        ORDER BY id DESC 
        LIMIT 10
    """).fetchall()
    
    print(f"\nSaved {len(results)} results:")
    for url, score, recs_json in results:
        recs = json.loads(recs_json)
        print(f"  {score}/10 - {url}")
        for rec in recs[:2]:
            print(f"    • {rec}")
    
    conn.close()
    return 0


if __name__ == '__main__':
    exit(main())