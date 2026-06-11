#!/usr/bin/env python3
"""
Content Relevance Analyzer for SEO Audits

Analyzes page content against GSC query data to identify content gaps and
generate specific recommendations for improving content relevance.
"""

import argparse
import json
import os
import sqlite3
import sys
import time
from datetime import datetime
from urllib.parse import urlparse
import openai
import h[REDACTED_NAME]b

try:
    from industry_validator import resolve_industry_for_audit, validate_tool_industry, enforce_generated_fields
except ImportError:
    sys.path.append(os.path.dirname(os.path.abspath(__file__)))
    from industry_validator import resolve_industry_for_audit, validate_tool_industry, enforce_generated_fields


sys.stdout.reconfigure(encoding='utf-8', line_buffering=True)

RELEVANT_PAGE_TYPES = {'home', 'homepage', 'service', 'service_page', 'service_location', 'geo_service_page', 'blog', 'resource'}
EXCLUDED_SUBTYPES = {
    'blog_hub', 'author_archive', 'category_archive', 'tag_archive', 'archive',
    'about', 'contact', 'terms_policy', 'utility', 'placeholder', 'junk'
}


def normalize_url_for_match(url):
    parsed = urlparse((url or '').strip())
    host = (parsed.netloc or '').lower()
    if host.startswith('www.'):
        host = host[4:]
    path = parsed.path or '/'
    if path != '/' and path.endswith('/'):
        path = path[:-1]
    return f"{host}{path}"


def load_credentials():
    """Load OpenAI API key from credentials file or environment."""
    openai_key = None

    # Try credentials file first
    if os.path.exists('.credentials'):
        try:
            with open('.credentials', 'r', encoding='utf-8') as f:
                content = f.read()

                # Find OpenAI section and extract key
                in_openai_section = False
                for line in content.split('\n'):
                    line = line.strip()
                    if line.startswith('## OpenAI'):
                        in_openai_section = True
                        continue
                    elif line.startswith('##') and in_openai_section:
                        # End of OpenAI section
                        break
                    elif in_openai_section and line.startswith('- API Key:'):
                        openai_key = line.split(':', 1)[1].strip()
                        break

        except Exception as e:
            print(f"Warning: Could not read .credentials file: {e}")

    # Fall back to environment variable
    if not openai_key:
        openai_key = os.getenv('OPENAI_API_KEY')

    if not openai_key:
        raise ValueError("No OpenAI API key found. Check .credentials file or OPENAI_API_KEY environment variable.")

    return openai_key


def load_crawl_data(crawl_path):
    """Load crawl JSON data and return pages dict."""
    print(f"Loading crawl data from: {crawl_path}")

    with open(crawl_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    pages = data.get('pages', [])
    if isinstance(pages, list):
        # Convert list to dict keyed by URL
        pages_dict = {page['url']: page for page in pages}
    else:
        pages_dict = pages

    print(f"Loaded {len(pages_dict)} pages from crawl data")
    return pages_dict


def get_gsc_queries_for_page(conn, audit_id, domain, page_url):
    """Get GSC queries for a specific page, sorted by clicks + impressions."""

    # First try with audit_id
    cursor = conn.execute("""
        SELECT query, clicks, impressions, ctr, position
        FROM gsc_query_data
        WHERE audit_id = ? AND url = ?
        ORDER BY (clicks + impressions) DESC
        LIMIT 10
    """, (audit_id, page_url))

    queries = cursor.fetchall()

    # If no results with audit_id, try matching by domain
    if not queries:
        cursor = conn.execute("""
            SELECT query, clicks, impressions, ctr, position
            FROM gsc_query_data
            WHERE url = ? OR url LIKE ?
            ORDER BY (clicks + impressions) DESC
            LIMIT 10
        """, (page_url, f"%{domain}%"))

        queries = cursor.fetchall()

    return queries


def infer_service_area(url, industry='general'):
    """Infer the service area from URL path based on industry context."""
    path = urlparse(url).path.lower()
    
    # Industry-specific service patterns
    if industry == 'legal':
        # Legal practice areas
        if 'dui' in path or 'dwi' in path:
            return 'DUI/DWI Defense'
        elif 'domestic' in path and 'violence' in path:
            return 'Domestic Violence Defense'
        elif 'drug' in path or 'narcotic' in path:
            return 'Drug Crime Defense'
        elif 'theft' in path or 'robbery' in path or 'burglary' in path:
            return 'Theft Crime Defense'
        elif 'assault' in path or 'battery' in path:
            return 'Assault & Battery Defense'
        elif 'expungement' in path or 'record' in path:
            return 'Criminal Record Expungement'
        elif 'federal' in path:
            return 'Federal Criminal Defense'
        elif 'white-collar' in path or 'fraud' in path:
            return 'White Collar Crime Defense'
        elif 'probation' in path:
            return 'Probation Violation Defense'
        elif 'appeal' in path:
            return 'Criminal Appeals'
        else:
            parts = [p for p in path.split('/') if p and p not in ['practice-areas', 'services']]
            if parts:
                return parts[0].replace('-', ' ').title()
            return 'Legal Services'
            
    elif industry == 'healthcare':
        # Healthcare service areas
        if 'hormone' in path or 'menopause' in path:
            return 'Hormone Therapy'
        elif 'pcos' in path:
            return 'PCOS Treatment'
        elif 'gynecology' in path or 'obgyn' in path:
            return 'Gynecological Services'
        elif 'wellness' in path:
            return 'Women\'s Wellness'
        else:
            parts = [p for p in path.split('/') if p and p not in ['services', 'treatments']]
            if parts:
                return parts[0].replace('-', ' ').title()
            return 'Medical Services'
            
    elif industry == 'construction':
        # Construction service areas
        if 'fence' in path or 'fencing' in path:
            return 'Fencing Services'
        elif 'wall' in path or 'retaining' in path:
            return 'Wall Construction'
        elif 'precast' in path:
            return 'Precast Solutions'
        else:
            parts = [p for p in path.split('/') if p and p not in ['services', 'projects']]
            if parts:
                return parts[0].replace('-', ' ').title()
            return 'Construction Services'
            
    elif industry == 'pool_services':
        # Pool service areas
        if 'cleaning' in path:
            return 'Pool Cleaning'
        elif 'maintenance' in path:
            return 'Pool Maintenance'
        elif 'repair' in path:
            return 'Pool Repair'
        else:
            parts = [p for p in path.split('/') if p and p not in ['services']]
            if parts:
                return parts[0].replace('-', ' ').title()
            return 'Pool Services'

    elif industry == 'coaching':
        if 'ceo' in path:
            return 'CEO Coaching'
        elif 'executive' in path:
            return 'Executive Coaching'
        elif 'founder' in path:
            return 'Founder Coaching'
        else:
            parts = [p for p in path.split('/') if p and p not in ['services', 'coaching', 'blog']]
            if parts:
                return parts[0].replace('-', ' ').title()
            return 'Leadership Coaching'
    
    # Generic fallback
    parts = [p for p in path.split('/') if p and p not in ['services', 'about', 'contact']]
    if parts:
        return parts[0].replace('-', ' ').title()
    return 'Core Services'


def analyze_content_relevance(openai_client, page_url, page_title, content_text, queries, service_area, industry):
    """Use OpenAI to analyze content relevance and generate recommendations based on industry context."""

    # Prepare query data for prompt
    query_text = ""
    if queries:
        query_text = "\nTop search queries for this page:\n"
        for i, (query, clicks, impressions, ctr, position) in enumerate(queries, 1):
            query_text += f"{i}. '{query}' - {clicks} clicks, {impressions} impressions, pos {position:.1f}\n"
    else:
        query_text = "\nNo GSC query data available for this page."

    # Industry-specific analysis prompts
    if industry == 'legal':
        industry_context = "You are an expert SEO content analyst specializing in legal websites."
        industry_requirements = """
   For legal pages, always check for:
   - Specific statute references and legal code citations
   - Penalty information (jail time, fines, probation terms)
   - Defense strategies and possible defenses
   - Court procedures and legal process
   - Jurisdiction-specific details
   - Real consequences and outcomes"""
        example_good = "Add a penalties section covering misdemeanor (up to 1 year county jail) vs felony charges (2-4 years state prison) for domestic violence under PC 273.5"
        
    elif industry == 'healthcare':
        industry_context = "You are an expert SEO content analyst specializing in healthcare websites."
        industry_requirements = """
   For healthcare pages, always check for:
   - Treatment options and procedures
   - Symptoms and diagnostic criteria
   - Patient preparation and aftercare
   - Insurance and cost information
   - Credentials and qualifications
   - Evidence-based medical information"""
        example_good = "Add detailed information about hormone testing procedures, including FSH, LH, and estrogen levels for menopause diagnosis"
        
    elif industry == 'construction':
        industry_context = "You are an expert SEO content analyst specializing in construction industry websites."
        industry_requirements = """
   For construction pages, always check for:
   - Materials and specifications
   - Installation process and timeline
   - Permits and regulations
   - Warranty and maintenance information
   - Project examples and case studies
   - Safety and compliance details"""
        example_good = "Add section on permit requirements for retaining walls over 4 feet in height, including engineering specifications"
        
    elif industry == 'pool_services':
        industry_context = "You are an expert SEO content analyst specializing in pool service websites."
        industry_requirements = """
   For pool service pages, always check for:
   - Service frequency and scheduling
   - Chemical balancing and water testing
   - Equipment maintenance procedures
   - Seasonal care requirements
   - Pricing and service packages
   - Emergency and repair services"""
        example_good = "Add details about weekly chemical testing including chlorine, pH, alkalinity, and cyanuric acid levels"

    elif industry == 'coaching':
        industry_context = "You are an expert SEO content analyst specializing in executive and CEO coaching websites."
        industry_requirements = """
   For coaching pages, always check for:
   - The specific audience fit (CEO, founder, executive team, board-facing leader)
   - The business problems the coaching solves
   - The coaching process, cadence, and engagement format
   - Credibility signals such as operator experience, outcomes, or leadership context
   - Decision-making, team alignment, scaling, or transition scenarios
   - Clear outcomes without generic self-help fluff"""
        example_good = "Add a section explaining how CEO coaching helps with board communication, leadership-team alignment, and high-stakes decision-making during growth stages"

    else:
        industry_context = "You are an expert SEO content analyst."
        industry_requirements = """
   For service pages, always check for:
   - Service descriptions and benefits
   - Process and methodology
   - Qualifications and experience
   - Pricing and packages
   - Customer testimonials
   - Contact and booking information"""
        example_good = "Add section detailing the step-by-step service process with timeline expectations"

    # Create analysis prompt
    prompt = f"""
{industry_context} Analyze this page for content relevance in the {industry} industry.

Page URL: {page_url}
Page Title: {page_title}
Service Area: {service_area}
{query_text}

Page Content (first 3000 characters):
{content_text[:3000]}

Please analyze this page and provide:

1. RELEVANCE SCORE (1-10): How well does the content match the search queries and expected industry information?
   - 1-3: Poor relevance, major gaps
   - 4-6: Moderate relevance, some gaps
   - 7-10: Good relevance, minor or no gaps

2. SEARCH INTENT MATCH: Does the content match the search intent (informational/transactional/navigational)?

3. CONTENT GAPS: What specific information is missing that searchers expect?
{industry_requirements}

4. SPECIFIC RECOMMENDATIONS (3-5 actionable items):
   Each recommendation must be SPECIFIC and actionable, not generic.

   GOOD: "{example_good}"

   BAD: "Add more relevant content" or "Improve content quality"

Format your response as JSON:
{{
  "relevance_score": 7,
  "search_intent_match": "Informational - users seeking to understand {service_area.lower()}",
  "content_gaps": "Missing specific information about [specific gaps]",
  "primary_keyword": "{service_area.lower()}",
  "recommendations": [
    "Recommendation 1 with specific details",
    "Recommendation 2 with actionable steps",
    "Recommendation 3 with measurable outcomes"
  ]
}}
"""

    try:
        response = openai_client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
            response_format={"type": "json_object"}
        )

        result_text = response.choices[0].message.content

        # Try to parse JSON response
        if result_text.startswith('```json'):
            result_text = result_text.split('```json')[1].split('```')[0].strip()
        elif result_text.startswith('```'):
            result_text = result_text.split('```')[1].split('```')[0].strip()

        result = json.loads(result_text)
        return result

    except json.JSONDecodeError as e:
        print(f"Error parsing JSON response: {e}")
        print(f"Raw response: {result_text}")
        # Return default structure
        return {
            "relevance_score": 5,
            "search_intent_match": "Unable to analyze",
            "content_gaps": "Analysis failed due to JSON parsing error",
            "primary_keyword": "unknown",
            "recommendations": ["Manual review needed - automated analysis failed"]
        }
    except Exception as e:
        print(f"Error in OpenAI API call: {e}")
        return {
            "relevance_score": 5,
            "search_intent_match": "Unable to analyze",
            "content_gaps": f"Analysis failed: {str(e)}",
            "primary_keyword": "unknown",
            "recommendations": ["Manual review needed - API error"]
        }


def create_content_relevance_table(conn):
    """Create content_relevance table if it doesn't exist."""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS content_relevance (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            audit_id INTEGER NOT NULL,
            page_url TEXT NOT NULL,
            primary_keyword TEXT,
            relevance_score INTEGER,
            content_gaps TEXT,
            search_intent_match TEXT,
            recommendations_json TEXT,
            created_at TEXT DEFAULT (datetime('now'))
        )
    """)
    conn.commit()


def load_relevant_audit_urls(conn, audit_id):
    rows = conn.execute(
        """
        SELECT url, page_type, COALESCE(sub_type, '')
        FROM page_classifications
        WHERE audit_id = ?
        """,
        (audit_id,)
    ).fetchall()

    allowed = set()
    for url, page_type, sub_type in rows:
        if page_type not in RELEVANT_PAGE_TYPES:
            continue
        if sub_type in EXCLUDED_SUBTYPES:
            continue
        allowed.add(normalize_url_for_match(url))
    return allowed


def clear_existing_audit_rows(conn, audit_id):
    conn.execute("DELETE FROM content_relevance WHERE audit_id = ?", (audit_id,))
    conn.execute(
        "DELETE FROM recommendations WHERE audit_id = ? AND source_tool = ?",
        (audit_id, 'content_relevance_analyzer')
    )
    conn.commit()


def save_analysis_to_db(conn, audit_id, campaign_id, page_url, analysis, pagerank_score=None, industry='general'):
    """Save analysis results to database."""

    enforce_generated_fields(
        industry,
        'content_relevance_analyzer',
        primary_keyword=analysis.get('primary_keyword', ''),
        content_gaps=analysis.get('content_gaps', ''),
        search_intent_match=analysis.get('search_intent_match', ''),
        recommendations=' '.join(analysis.get('recommendations', []) or []),
    )

    conn.execute(
        "DELETE FROM content_relevance WHERE audit_id = ? AND page_url = ?",
        (audit_id, page_url)
    )
    conn.execute(
        "DELETE FROM recommendations WHERE audit_id = ? AND page_url = ? AND source_tool = ?",
        (audit_id, page_url, 'content_relevance_analyzer')
    )

    conn.execute("""
        INSERT INTO content_relevance
        (audit_id, page_url, primary_keyword, relevance_score, content_gaps, search_intent_match, recommendations_json)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (
        audit_id,
        page_url,
        analysis.get('primary_keyword', ''),
        analysis.get('relevance_score', 5),
        analysis.get('content_gaps', ''),
        analysis.get('search_intent_match', ''),
        json.dumps(analysis.get('recommendations', []))
    ))

    # Insert recommendations into recommendations table
    recommendations = analysis.get('recommendations', [])
    score = analysis.get('relevance_score', 5)

    # Determine priority based on score
    if score <= 3:
        priority = 'high'
    elif score <= 6:
        priority = 'medium'
    else:
        priority = 'low'

    # Create deduplication hash
    for i, rec in enumerate(recommendations):
        rec_content = f"{page_url}_{rec}_{analysis.get('primary_keyword', '')}"
        rec_hash = h[REDACTED_NAME]b.md5(rec_content.encode()).hexdigest()

        # Check if this recommendation already exists
        existing = conn.execute(
            "SELECT id FROM recommendations WHERE audit_id = ? AND rec_hash = ? AND source_tool = ?",
            (audit_id, rec_hash, 'content_relevance_analyzer')
        ).fetchone()

        if existing:
            print(f"  Skipping duplicate recommendation: {rec[:60]}...")
            continue

        conn.execute("""
            INSERT INTO recommendations
            (audit_id, campaign_id, page_url, category, priority, title, details,
             pagerank, source_tool, rec_hash, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            audit_id,
            campaign_id,
            page_url,
            'content_relevance',
            priority,
            f"Content Gap #{i+1}: {analysis.get('primary_keyword', 'Unknown Topic')}",
            rec,
            pagerank_score or 0.0,
            'content_relevance_analyzer',
            rec_hash,
            datetime.now().isoformat()
        ))

    conn.commit()


def get_pagerank_score(conn, audit_id, page_url):
    """Get PageRank score for a page."""
    cursor = conn.execute("""
        SELECT pagerank_score
        FROM pagerank_scores
        WHERE audit_id = ? AND url = ?
    """, (audit_id, page_url))

    result = cursor.fetchone()
    return result[0] if result else None


def main():
    parser = argparse.ArgumentParser(description='Analyze content relevance for SEO audit')
    parser.add_argument('--audit-id', type=int, required=True, help='Audit ID')
    parser.add_argument('--domain', required=True, help='Domain name')
    parser.add_argument('--crawl', required=True, help='Path to crawl JSON file')
    parser.add_argument('--db', default='data/rankings.db', help='Path to rankings DB')
    parser.add_argument('--campaign-id', type=int, default=0, help='Campaign ID for recommendation rows')
    parser.add_argument('--url-filter', help='URL filter (e.g., "/practice-areas/")')
    parser.add_argument('--limit', type=int, default=0, help='Max pages to analyze (0=all)')
    parser.add_argument('--industry', default='general', help='Override industry (auto-resolved when omitted or set to general)')

    args = parser.parse_args()

    industry = resolve_industry_for_audit(args.db, args.audit_id, args.industry, crawl_path=args.crawl)
    print(f"Resolved industry: {industry}")

    # Validate tool can run on this industry
    is_valid, error_msg = validate_tool_industry('content_relevance_analyzer', industry, args.audit_id)
    if not is_valid:
        print(f"ERROR: {error_msg}")
        return 1

    print("Content Relevance Analyzer for SEO Audits")
    print("=" * 50)

    # Load OpenAI API key
    try:
        api_key = load_credentials()
        openai_client = openai.OpenAI(api_key=api_key, timeout=60.0, max_retries=2)
        print("[OK] OpenAI API key loaded")
    except Exception as e:
        print(f"Error loading OpenAI credentials: {e}")
        return 1

    # Load crawl data
    try:
        pages_data = load_crawl_data(args.crawl)
        print(f"[OK] Loaded crawl data with {len(pages_data)} pages")
    except Exception as e:
        print(f"Error loading crawl data: {e}")
        return 1

    # Connect to database
    try:
        conn = sqlite3.connect(args.db)
        create_content_relevance_table(conn)
        clear_existing_audit_rows(conn, args.audit_id)
        print("[OK] Connected to database")
        print(f"[OK] Cleared prior content relevance rows for audit {args.audit_id}")
    except Exception as e:
        print(f"Error connecting to database: {e}")
        return 1

    try:
        relevant_urls = load_relevant_audit_urls(conn, args.audit_id)
        if relevant_urls:
            filtered_pages = {
                url: data for url, data in pages_data.items()
                if normalize_url_for_match(url) in relevant_urls
            }
            excluded = len(pages_data) - len(filtered_pages)
            print(f"[OK] Filtered to {len(filtered_pages)} classified relevant pages (excluded {excluded})")
            pages_data = filtered_pages
        else:
            print("[WARN] No page_classifications rows found, using crawl URLs as-is")
    except Exception as e:
        print(f"[WARN] Could not load page_classifications: {e}")

    # Filter pages if URL filter provided
    if args.url_filter:
        filtered_pages = {url: data for url, data in pages_data.items()
                         if args.url_filter in url}
        print(f"[OK] Filtered to {len(filtered_pages)} pages matching '{args.url_filter}'")
        pages_data = filtered_pages

    if not pages_data:
        print("No pages found to analyze!")
        return 1

    # Analyze each page
    results = {
        'total_pages': len(pages_data),
        'analyzed': 0,
        'scores': [],
        'priorities': {'high': 0, 'medium': 0, 'low': 0},
        'errors': 0
    }

    print(f"\nAnalyzing {len(pages_data)} pages...")
    print("-" * 50)

    for i, (page_url, page_data) in enumerate(pages_data.items(), 1):
        if args.limit and i > args.limit:
            print(f"\nReached --limit {args.limit}, stopping.")
            break
        print(f"\n[{i}/{len(pages_data)}] Analyzing: {page_url}")

        # Get page content
        content_text = page_data.get('body_text', '')
        if not content_text:
            print("  ⚠️ No body text found, skipping")
            results['errors'] += 1
            continue

        page_title = page_data.get('title', '')
        service_area = infer_service_area(page_url, industry)

        print(f"  Service Area: {service_area}")
        print(f"  Industry: {industry}")
        print(f"  Content Length: {len(content_text)} chars")

        # Get GSC queries
        queries = get_gsc_queries_for_page(conn, args.audit_id, args.domain, page_url)
        print(f"  GSC Queries: {len(queries)} found")

        if queries:
            top_query = queries[0][0]  # First query text
            print(f"  Top Query: '{top_query}'")

        # Get PageRank score for prioritization
        pagerank_score = get_pagerank_score(conn, args.audit_id, page_url)

        # Analyze content relevance
        try:
            analysis = analyze_content_relevance(
                openai_client, page_url, page_title, content_text,
                queries, service_area, industry
            )

            score = analysis.get('relevance_score', 5)
            recommendations = analysis.get('recommendations', [])

            print(f"  Relevance Score: {score}/10")
            print(f"  Recommendations: {len(recommendations)}")

            # Determine priority
            if score <= 3:
                priority = 'high'
            elif score <= 6:
                priority = 'medium'
            else:
                priority = 'low'

            results['priorities'][priority] += 1
            results['scores'].append(score)
            results['analyzed'] += 1

            # Save to database
            save_analysis_to_db(
                conn,
                args.audit_id,
                args.campaign_id,
                page_url,
                analysis,
                pagerank_score,
                industry=industry,
            )

            print(f"  Priority: {priority.upper()}")
            print(f"  [OK] Saved to database")

        except Exception as e:
            print(f"  [ERROR] Analysis error: {e}")
            results['errors'] += 1

        # Rate limiting - small delay between API calls
        time.sleep(0.5)

    # Print summary
    print("\n" + "=" * 50)
    print("ANALYSIS COMPLETE")
    print("=" * 50)
    print(f"Total Pages: {results['total_pages']}")
    print(f"Successfully Analyzed: {results['analyzed']}")
    print(f"Errors: {results['errors']}")

    if results['scores']:
        avg_score = sum(results['scores']) / len(results['scores'])
        print(f"Average Relevance Score: {avg_score:.1f}/10")

    print(f"\nPriority Breakdown:")
    print(f"  HIGH (scores 1-3): {results['priorities']['high']} pages")
    print(f"  MEDIUM (scores 4-6): {results['priorities']['medium']} pages")
    print(f"  LOW (scores 7-10): {results['priorities']['low']} pages")

    conn.close()
    return 0


if __name__ == '__main__':
    exit(main())
