#!/usr/bin/env python3
"""
Content Recommendation Analyzer

Determines whether content recommendations should MODIFY existing page text (FIND/REPLACE)
or ADD new content based on crawl data analysis. Zero LLM tokens - pure Python.

Usage: python tools/content_rec_analyzer.py --audit-id 34 --crawl path/to/crawl.json
"""

import argparse
import json
import sqlite3
import re
from typing import Dict, List, Tuple, Optional
from urllib.parse import urlparse
import sys
import os

# Configure stdout encoding
sys.stdout.reconfigure(encoding='utf-8')

# Scoring thresholds
MODIFY_THRESHOLD = 0.3  # Above this score = MODIFY_EXISTING, below = ADD_NEW

def load_crawl_data(crawl_path: str) -> Dict:
    """Load crawl JSON data"""
    with open(crawl_path, 'r', encoding='utf-8') as f:
        return json.load(f)

def load_recommendations(audit_id: int, db_path: str = 'data/rankings.db') -> List[Dict]:
    """Load content recommendations from database"""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # Get content recommendations
    cursor.execute('''
        SELECT id, page_url, category, priority, title, details, find_text, replace_text, source_tool
        FROM recommendations 
        WHERE audit_id = ? AND category IN ("content", "content_body")
        ORDER BY id
    ''', (audit_id,))
    
    recommendations = []
    for row in cursor.fetchall():
        rec_id, page_url, category, priority, title, details, find_text, replace_text, source_tool = row
        recommendations.append({
            'id': rec_id,
            'page_url': page_url,
            'category': category,
            'priority': priority,
            'title': title,
            'details': details,
            'find_text': find_text,
            'replace_text': replace_text,
            'source_tool': source_tool
        })
    
    conn.close()
    return recommendations

def find_page_in_crawl(page_url: str, crawl_data: Dict) -> Optional[Dict]:
    """Find a specific page in crawl data by URL"""
    if not page_url:
        return None
        
    for page in crawl_data['pages']:
        if page['url'] == page_url:
            return page
    return None

def extract_key_entities(text: str) -> List[str]:
    """Extract key entities/concepts from recommendation text"""
    if not text:
        return []
    
    # Clean up text
    text = text.lower()
    
    # Extract important nouns and noun phrases
    # This is a simple keyword extraction - could be enhanced with NLP
    entities = []
    
    # Look for quoted terms (often entities)
    quoted_terms = re.findall(r'"([^"]+)"', text)
    entities.extend(quoted_terms)
    
    # Look for capitalized terms (brand names, places, etc.)
    cap_terms = re.findall(r'\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*\b', text)
    entities.extend([term.lower() for term in cap_terms])
    
    # Look for technical terms and important keywords
    # Common SEO/content entities
    seo_patterns = [
        r'\b(?:keyword|entity|brand|service|product|location|city|state)\b',
        r'\b(?:salesforce|automation|lending|compliance|verification)\b',
        r'\b(?:credit|check|patient|eligibility|document|payment)\b'
    ]
    
    for pattern in seo_patterns:
        matches = re.findall(pattern, text, re.IGNORECASE)
        entities.extend([match.lower() for match in matches])
    
    # Remove duplicates while preserving order
    unique_entities = []
    seen = set()
    for entity in entities:
        entity_clean = entity.strip()
        if entity_clean and entity_clean not in seen and len(entity_clean) > 2:
            unique_entities.append(entity_clean)
            seen.add(entity_clean)
    
    return unique_entities

def score_paragraph_match(paragraph: str, entities: List[str], h2_context: str = "") -> float:
    """Score how well a paragraph matches the recommendation entities"""
    if not paragraph or not entities:
        return 0.0
    
    paragraph_lower = paragraph.lower()
    h2_lower = h2_context.lower() if h2_context else ""
    
    score = 0.0
    
    for entity in entities:
        entity_lower = entity.lower()
        
        # Exact match in paragraph (higher weight)
        if entity_lower in paragraph_lower:
            score += 1.0
        
        # Partial word matches
        entity_words = entity_lower.split()
        if len(entity_words) > 1:
            # Multi-word entity - check if all words appear
            all_words_present = all(word in paragraph_lower for word in entity_words)
            if all_words_present:
                score += 0.8
        else:
            # Single word entity - check for word boundaries
            word_pattern = r'\b' + re.escape(entity_lower) + r'\b'
            if re.search(word_pattern, paragraph_lower):
                score += 0.6
        
        # H2 context bonus (if entity matches section topic)
        if h2_lower and entity_lower in h2_lower:
            score += 0.5
    
    # Normalize by number of entities
    if entities:
        score = score / len(entities)
    
    return min(score, 1.0)  # Cap at 1.0

def analyze_recommendation_disposition(rec: Dict, page_data: Dict, audit_metadata: Dict = None) -> Dict:
    """Analyze a single recommendation and determine disposition with semantic triple validation"""
    entities = extract_key_entities(rec['details'])
    
    # Extract semantic triple components
    brand = audit_metadata.get('brand', '') if audit_metadata else ''
    location = audit_metadata.get('location', '') if audit_metadata else ''
    service_keyword = extract_primary_service_keyword(rec['details'], rec['page_url'])
    
    # Initialize semantic triple validation results
    semantic_validation = {
        'opening_paragraph_triple': {'has_brand': False, 'has_service': False, 'has_location': False, 'valid': False},
        'h1_validation': {'has_brand': False, 'has_service': False, 'valid': False, 'violation': None}
    }
    
    if not page_data or not entities:
        return {
            **rec,
            'disposition': 'ADD_NEW',
            'match_score': 0.0,
            'matched_section': None,
            'find_text': None,
            'replace_text': None,
            'add_text': rec['details'],
            'where': 'Add new paragraph at end of content',
            'entities_extracted': entities,
            'analysis_note': 'No page data or entities found',
            'semantic_validation': semantic_validation,
            'brand': brand,
            'service_keyword': service_keyword,
            'location': location
        }
    
    # Validate semantic triple for opening paragraph and H1
    if page_data.get('paragraphs'):
        first_paragraph = page_data['paragraphs'][0] if page_data['paragraphs'] else ''
        semantic_validation['opening_paragraph_triple'] = validate_semantic_triple_opening_paragraph(
            first_paragraph, brand, service_keyword, location
        )
    
    if page_data.get('h1'):
        semantic_validation['h1_validation'] = validate_h1_no_brand(
            page_data['h1'], brand, service_keyword
        )
    
    best_match_score = 0.0
    best_match_paragraph = None
    best_match_section = None
    best_match_section_index = None
    
    # Analyze sections (grouped by H2 headings)
    sections = page_data.get('sections', [])
    
    for section_idx, section in enumerate(sections):
        h2_heading = section.get('h2', '')
        section_paragraphs = section.get('paragraphs', [])
        
        # Check if recommendation explicitly mentions this H2
        h2_mentioned_in_rec = False
        if h2_heading and h2_heading.lower() in rec['details'].lower():
            h2_mentioned_in_rec = True
        
        for paragraph in section_paragraphs:
            if not paragraph:
                continue
                
            score = score_paragraph_match(paragraph, entities, h2_heading)
            
            # Boost score if H2 is explicitly mentioned in recommendation
            if h2_mentioned_in_rec:
                score += 0.3
            
            if score > best_match_score:
                best_match_score = score
                best_match_paragraph = paragraph
                best_match_section = h2_heading
                best_match_section_index = section_idx
    
    # Also check individual paragraphs (not in sections)
    all_paragraphs = page_data.get('paragraphs', [])
    for paragraph in all_paragraphs:
        if not paragraph:
            continue
            
        score = score_paragraph_match(paragraph, entities)
        
        if score > best_match_score:
            best_match_score = score
            best_match_paragraph = paragraph
            best_match_section = '__general__'
            best_match_section_index = None
    
    # Determine disposition
    if best_match_score > MODIFY_THRESHOLD:
        disposition = 'MODIFY_EXISTING'
        
        # Create improved paragraph by weaving in the recommendation
        improved_paragraph = create_improved_paragraph(best_match_paragraph, rec['details'], entities)
        
        result = {
            **rec,
            'disposition': disposition,
            'match_score': best_match_score,
            'matched_section': best_match_section,
            'find_text': best_match_paragraph,
            'replace_text': improved_paragraph,
            'add_text': None,
            'where': None,
            'entities_extracted': entities,
            'analysis_note': f'Found {best_match_score:.2f} match in existing content',
            'semantic_validation': semantic_validation,
            'brand': brand,
            'service_keyword': service_keyword,
            'location': location
        }
    else:
        disposition = 'ADD_NEW'
        
        # Determine where to add new content
        if best_match_section and best_match_section != '__general__':
            where = f'Add to section "{best_match_section}"'
        else:
            where = 'Add new paragraph at end of content'
        
        result = {
            **rec,
            'disposition': disposition,
            'match_score': best_match_score,
            'matched_section': best_match_section,
            'find_text': None,
            'replace_text': None,
            'add_text': rec['details'],
            'where': where,
            'entities_extracted': entities,
            'analysis_note': f'Low match score {best_match_score:.2f}, requires new content',
            'semantic_validation': semantic_validation,
            'brand': brand,
            'service_keyword': service_keyword,
            'location': location
        }
    
    return result

def create_improved_paragraph(original: str, recommendation: str, entities: List[str]) -> str:
    """Create improved paragraph by weaving recommendation into existing text"""
    if not original or not recommendation:
        return original
    
    # Simple approach: if the recommendation contains specific additions,
    # try to integrate them naturally
    
    # If recommendation says "add X", "include Y", "mention Z", etc.
    addition_patterns = [
        r'add\s+([^.]+)',
        r'include\s+([^.]+)',
        r'mention\s+([^.]+)',
        r'incorporate\s+([^.]+)',
        r'reference\s+([^.]+)'
    ]
    
    additions = []
    for pattern in addition_patterns:
        matches = re.findall(pattern, recommendation.lower())
        additions.extend(matches)
    
    if additions:
        # Append the key additions to the original paragraph
        addition_text = '. '.join([f"Additionally, {add.strip()}" for add in additions[:2]])  # Limit to avoid clutter
        improved = f"{original.rstrip('.')}. {addition_text}."
    else:
        # Fallback: append a summary of the recommendation
        improved = f"{original.rstrip('.')}. {recommendation}."
    
    return improved

def load_audit_metadata(audit_id: int, db_path: str = 'data/rankings.db') -> Dict[str, str]:
    """Load audit metadata including brand, primary service keywords, location."""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # Try to get audit metadata from audits table
    cursor.execute('''
        SELECT client_name, domain, primary_location FROM audits WHERE id = ?
    ''', (audit_id,))
    
    result = cursor.fetchone()
    metadata = {}
    
    if result:
        client_name, domain, location = result
        metadata['brand'] = client_name or ''
        metadata['domain'] = domain or ''
        metadata['location'] = location or ''
    
    # Try to get more specific info from recommendations or other sources
    cursor.execute('''
        SELECT DISTINCT page_url FROM recommendations WHERE audit_id = ? LIMIT 1
    ''', (audit_id,))
    
    sample_url = cursor.fetchone()
    if sample_url:
        sample_url = sample_url[0]
        # Extract domain from URL if not in metadata
        if not metadata.get('domain') and sample_url:
            from urllib.parse import urlparse
            parsed = urlparse(sample_url)
            metadata['domain'] = parsed.netloc
    
    conn.close()
    
    # Try to infer brand from domain if not available
    if not metadata.get('brand') and metadata.get('domain'):
        # Simple heuristic: extract company name from domain
        domain = metadata['domain'].replace('www.', '').replace('.com', '').replace('.org', '').replace('.net', '')
        # Convert to title case
        metadata['brand'] = ' '.join(word.capitalize() for word in domain.split('.')[0].split('-'))
    
    return metadata

def validate_semantic_triple_opening_paragraph(text: str, brand: str, service_keyword: str, location: str) -> Dict[str, bool]:
    """
    Validate that opening paragraph contains semantic triple: [Brand] + [Service] + [Location]
    Returns dict with presence flags for each component.
    """
    if not text:
        return {'has_brand': False, 'has_service': False, 'has_location': False, 'valid': False}
    
    text_lower = text.lower()
    
    # Check brand presence
    has_brand = False
    if brand:
        brand_lower = brand.lower()
        # Check for exact match or word boundaries
        brand_pattern = r'\b' + re.escape(brand_lower) + r'\b'
        has_brand = bool(re.search(brand_pattern, text_lower))
    
    # Check service keyword presence
    has_service = False
    if service_keyword:
        service_lower = service_keyword.lower()
        # Check for exact match or word boundaries
        service_pattern = r'\b' + re.escape(service_lower) + r'\b'
        has_service = bool(re.search(service_pattern, text_lower))
    
    # Check location presence
    has_location = False
    if location:
        location_lower = location.lower()
        # Check for exact match or word boundaries
        location_pattern = r'\b' + re.escape(location_lower) + r'\b'
        has_location = bool(re.search(location_pattern, text_lower))
    
    valid = has_brand and has_service and has_location
    
    return {
        'has_brand': has_brand,
        'has_service': has_service,
        'has_location': has_location,
        'valid': valid
    }

def validate_h1_no_brand(text: str, brand: str, service_keyword: str) -> Dict[str, any]:
    """
    Validate that H1 contains service keyword but NOT brand name.
    Returns dict with validation results.
    """
    if not text:
        return {'has_brand': False, 'has_service': False, 'valid': False, 'violation': 'No H1 text'}
    
    text_lower = text.lower()
    
    # Check brand presence (should be False)
    has_brand = False
    if brand:
        brand_lower = brand.lower()
        brand_pattern = r'\b' + re.escape(brand_lower) + r'\b'
        has_brand = bool(re.search(brand_pattern, text_lower))
    
    # Check service keyword presence (should be True)
    has_service = False
    if service_keyword:
        service_lower = service_keyword.lower()
        service_pattern = r'\b' + re.escape(service_lower) + r'\b'
        has_service = bool(re.search(service_pattern, text_lower))
    
    # Valid = has service AND no brand
    valid = has_service and not has_brand
    
    violation = None
    if has_brand and not has_service:
        violation = 'Has brand but missing service keyword'
    elif has_brand and has_service:
        violation = 'Contains brand name (should be in opening paragraph only)'
    elif not has_service:
        violation = 'Missing primary service keyword'
    
    return {
        'has_brand': has_brand,
        'has_service': has_service,
        'valid': valid,
        'violation': violation
    }

def extract_primary_service_keyword(recommendation_text: str, page_url: str) -> str:
    """
    Extract primary service keyword from recommendation text or URL.
    Simple heuristic-based extraction.
    """
    if not recommendation_text and not page_url:
        return ''
    
    text = (recommendation_text or '') + ' ' + (page_url or '')
    text_lower = text.lower()
    
    # Common service keywords in SEO recommendations
    service_patterns = [
        r'\b(law|legal|attorney|lawyer|litigation|defense)\b',
        r'\b(lending|loan|credit|mortgage|finance|financial)\b',
        r'\b(medical|healthcare|clinic|doctor|physician|treatment)\b',
        r'\b(consulting|advisory|business|management|strategy)\b',
        r'\b(insurance|coverage|policy|claim|protection)\b',
        r'\b(real estate|property|home|housing|realty)\b',
        r'\b(marketing|advertising|digital|seo|optimization)\b',
        r'\b(technology|software|it|tech|development)\b',
        r'\b(construction|building|contractor|renovation)\b',
        r'\b(automotive|car|vehicle|auto|repair)\b'
    ]
    
    for pattern in service_patterns:
        matches = re.findall(pattern, text_lower)
        if matches:
            return matches[0]  # Return first match
    
    # Fallback: try to extract from URL path
    if page_url:
        path_parts = page_url.split('/')
        for part in path_parts:
            if len(part) > 3 and part not in ['www', 'com', 'org', 'net', 'https', 'http']:
                # Clean up URL part
                clean_part = re.sub(r'[^a-zA-Z]', ' ', part).strip()
                if clean_part and len(clean_part) > 3:
                    return clean_part.split()[0]  # Return first word
    
    return ''

def save_enriched_recommendations(enriched_recs: List[Dict], output_path: str):
    """Save enriched recommendations to JSON file"""
    output = {
        'analysis_date': '2026-03-24T16:10:00Z',
        'analyzer_version': '1.0',
        'threshold_used': MODIFY_THRESHOLD,
        'total_recommendations': len(enriched_recs),
        'modify_existing_count': sum(1 for r in enriched_recs if r['disposition'] == 'MODIFY_EXISTING'),
        'add_new_count': sum(1 for r in enriched_recs if r['disposition'] == 'ADD_NEW'),
        'recommendations': enriched_recs
    }
    
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

def main():
    parser = argparse.ArgumentParser(description='Analyze content recommendations for MODIFY vs ADD disposition')
    parser.add_argument('--audit-id', type=int, required=True, help='Audit ID to analyze')
    parser.add_argument('--crawl', required=True, help='Path to crawl JSON file')
    parser.add_argument('--output', help='Output path for enriched recommendations (optional)')
    parser.add_argument('--db', default='data/rankings.db', help='Database path')
    
    args = parser.parse_args()
    
    # Load data
    print(f"Loading crawl data from {args.crawl}...")
    try:
        crawl_data = load_crawl_data(args.crawl)
        print(f"Loaded {len(crawl_data['pages'])} pages from crawl")
    except Exception as e:
        print(f"Error loading crawl data: {e}")
        sys.exit(1)
    
    print(f"Loading recommendations for audit ID {args.audit_id}...")
    try:
        recommendations = load_recommendations(args.audit_id, args.db)
        print(f"Loaded {len(recommendations)} content recommendations")
    except Exception as e:
        print(f"Error loading recommendations: {e}")
        sys.exit(1)
    
    if not recommendations:
        print("No content recommendations found for this audit ID")
        sys.exit(1)
    
    # Load audit metadata for semantic triple validation
    print(f"Loading audit metadata for semantic validation...")
    try:
        audit_metadata = load_audit_metadata(args.audit_id, args.db)
        print(f"Audit metadata: Brand='{audit_metadata.get('brand', 'N/A')}', Location='{audit_metadata.get('location', 'N/A')}'")
    except Exception as e:
        print(f"Warning: Could not load audit metadata: {e}")
        audit_metadata = {}
    
    # Analyze recommendations
    enriched_recommendations = []
    modify_count = 0
    add_count = 0
    semantic_violations = 0
    
    print("\\nAnalyzing recommendations...")
    for i, rec in enumerate(recommendations, 1):
        print(f"  Processing {i}/{len(recommendations)}: Rec #{rec['id']}")
        
        # Find corresponding page in crawl data
        page_data = find_page_in_crawl(rec['page_url'], crawl_data)
        
        # Analyze recommendation with semantic validation
        enriched_rec = analyze_recommendation_disposition(rec, page_data, audit_metadata)
        enriched_recommendations.append(enriched_rec)
        
        if enriched_rec['disposition'] == 'MODIFY_EXISTING':
            modify_count += 1
        else:
            add_count += 1
        
        # Count semantic violations
        semantic_val = enriched_rec.get('semantic_validation', {})
        opening_valid = semantic_val.get('opening_paragraph_triple', {}).get('valid', True)
        h1_valid = semantic_val.get('h1_validation', {}).get('valid', True)
        if not opening_valid or not h1_valid:
            semantic_violations += 1
    
    # Summary
    print(f"\\n=== ANALYSIS COMPLETE ===")
    print(f"Total recommendations analyzed: {len(recommendations)}")
    print(f"MODIFY_EXISTING: {modify_count} ({modify_count/len(recommendations)*100:.1f}%)")
    print(f"ADD_NEW: {add_count} ({add_count/len(recommendations)*100:.1f}%)")
    
    # Semantic validation summary
    print(f"\\n=== SEMANTIC TRIPLE VALIDATION ===")
    print(f"Pages with semantic violations: {semantic_violations}/{len(recommendations)} ({semantic_violations/len(recommendations)*100:.1f}%)")
    
    # Count specific violation types
    opening_violations = sum(1 for r in enriched_recommendations 
                           if not r.get('semantic_validation', {}).get('opening_paragraph_triple', {}).get('valid', True))
    h1_violations = sum(1 for r in enriched_recommendations 
                       if not r.get('semantic_validation', {}).get('h1_validation', {}).get('valid', True))
    
    print(f"Opening paragraph triple violations: {opening_violations}")
    print(f"H1 brand violations: {h1_violations}")
    
    if semantic_violations > 0:
        print("\\nSample semantic violations:")
        violation_samples = [r for r in enriched_recommendations 
                           if not r.get('semantic_validation', {}).get('opening_paragraph_triple', {}).get('valid', True) or
                              not r.get('semantic_validation', {}).get('h1_validation', {}).get('valid', True)][:3]
        
        for rec in violation_samples:
            semantic_val = rec.get('semantic_validation', {})
            opening = semantic_val.get('opening_paragraph_triple', {})
            h1_val = semantic_val.get('h1_validation', {})
            
            print(f"  URL: {rec['page_url']}")
            print(f"    Brand: {rec.get('brand', 'N/A')}, Service: {rec.get('service_keyword', 'N/A')}, Location: {rec.get('location', 'N/A')}")
            
            if not opening.get('valid', True):
                missing = [k for k, v in opening.items() if k.startswith('has_') and not v]
                print(f"    Opening paragraph missing: {', '.join(missing)}")
            
            if not h1_val.get('valid', True):
                print(f"    H1 issue: {h1_val.get('violation', 'Unknown')}")
            print()
    
    # Show sample results
    print(f"\\n=== SAMPLE RESULTS ===")
    for disposition_type in ['MODIFY_EXISTING', 'ADD_NEW']:
        samples = [r for r in enriched_recommendations if r['disposition'] == disposition_type][:2]
        
        print(f"\\n{disposition_type} samples:")
        for rec in samples:
            print(f"  Rec #{rec['id']} (score: {rec['match_score']:.2f})")
            print(f"    URL: {rec['page_url']}")
            print(f"    Section: {rec['matched_section']}")
            print(f"    Original: {rec['details'][:80]}...")
            if rec['disposition'] == 'MODIFY_EXISTING':
                print(f"    Find: {rec['find_text'][:60] if rec['find_text'] else 'None'}...")
            else:
                print(f"    Where: {rec['where']}")
            print()
    
    # Save output if requested
    if args.output:
        save_enriched_recommendations(enriched_recommendations, args.output)
        print(f"Enriched recommendations saved to {args.output}")
    
    # Clean up temp files
    for temp_file in ['temp_check.py', 'temp_db_check.py', 'temp_schema_check.py']:
        if os.path.exists(temp_file):
            os.remove(temp_file)

if __name__ == '__main__':
    main()