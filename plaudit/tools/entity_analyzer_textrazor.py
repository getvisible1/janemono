#!/usr/bin/env python3
"""
Entity Analyzer with TextRazor — Alternative version using TextRazor API instead of GCP NLP.

Maintains same interface as entity_analyzer.py for easy comparison.
Usage identical to the original tool.
"""

import argparse
import json
import sys
import re
import time
import requests
from pathlib import Path
from collections import defaultdict
from urllib.parse import urlparse

try:
    from bs4 import BeautifulSoup
except ImportError:
    print("ERROR: pip install beautifulsoup4 lxml", file=sys.stderr)
    sys.exit(1)

# TextRazor API configuration
TEXTRAZOR_API_KEY = [REDACTED]
TEXTRAZOR_URL = "[URL_REDACTED]"

# Same config as original tool for consistency
SKIP_TYPES = {"NUMBER", "PRICE", "DATE", "ADDRESS", "PHONE_NUMBER"}
STOP_ENTITIES = {
    "best", "free", "experience", "complete", "way", "time", "today", "year",
    "years", "day", "area", "place", "thing", "lot", "part", "type", "kind",
    # ... (same stop list as original)
}

CONTENT_SELECTORS = [
    'main', 'article', '[role="main"]', '.entry-content',
    '.page-content', '.post-content', '.content-area',
    '#content', '#main-content', '.main-content', '.site-content',
]

def _norm_url(u):
    if not u:
        return ''
    return u.strip().rstrip('/')

def extract_page_text(url):
    """Extract clean text content from a web page - same as original"""
    try:
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        }
        response = requests.get(url, headers=headers, timeout=30)
        response.raise_for_status()
        
        soup = BeautifulSoup(response.content, 'lxml')
        
        # Remove unwanted elements
        for element in soup(['script', 'style', 'nav', 'footer', 'header', 'aside']):
            element.decompose()
        
        # Extract text from content areas
        text_parts = []
        for selector in CONTENT_SELECTORS:
            elements = soup.select(selector)
            for element in elements:
                text_parts.append(element.get_text(separator=' ', strip=True))
        
        # Fallback to body if no content areas found
        if not text_parts:
            body = soup.find('body')
            if body:
                text_parts.append(body.get_text(separator=' ', strip=True))
        
        return ' '.join(text_parts)
    
    except Exception as e:
        print(f"Error extracting text from {url}: {e}", file=sys.stderr)
        return ""

def textrazor_analyze(text):
    """Analyze text using TextRazor API"""
    headers = {
        "x-textrazor-key": TEXTRAZOR_API_KEY,
        "Content-Type": "application/x-www-form-urlencoded"
    }
    
    payload = {
        "text": text,
        "extractors": "entities,relations",
        "cleanup.mode": "cleanHTML",
        "cleanup.returnCleaned": "false",
        "entities.filterFreebaseTypes": "/location,/organization,/person,/business"
    }
    
    try:
        response = requests.post(TEXTRAZOR_URL, headers=headers, data=payload, timeout=60)
        response.raise_for_status()
        return response.json()
    except Exception as e:
        print(f"TextRazor API error: {e}", file=sys.stderr)
        return None

def process_textrazor_results(razor_data, url):
    """Process TextRazor results into our standard entity format"""
    if not razor_data or 'response' not in razor_data:
        return []
    
    entities = []
    response = razor_data['response']
    
    # Extract entities
    if 'entities' in response:
        for entity in response['entities']:
            entity_id = entity.get('entityId', '')
            confidence = entity.get('confidenceScore', 0)
            
            # Filter out low confidence and stop entities
            if (confidence < 0.3 or 
                entity_id.lower() in STOP_ENTITIES or 
                any(bad in entity_id.lower() for bad in ['http', 'www', '.com'])):
                continue
            
            # Map to our standard format
            entities.append({
                'name': entity_id,
                'type': 'UNKNOWN',  # TextRazor doesn't provide clean types like GCP
                'salience': confidence,
                'mentions': [{'text': {'content': entity_id}}],
                'metadata': {'source': 'textrazor', 'confidence': confidence}
            })
    
    # Extract relations (this is where TextRazor shines)
    relations = []
    if 'relations' in response:
        for relation in response.get('relations', []):
            if relation.get('predicateWords'):
                relations.append({
                    'subject': relation.get('subjectWords', [''])[0],
                    'predicate': ' '.join(relation.get('predicateWords', [])),
                    'object': relation.get('objectWords', [''])[0],
                    'confidence': relation.get('confidenceScore', 0)
                })
    
    return {
        'entities': entities,
        'relations': relations,
        'url': url,
        'timestamp': time.time(),
        'provider': 'textrazor'
    }

def analyze_url(url):
    """Analyze a single URL with TextRazor"""
    print(f"Analyzing: {url}", file=sys.stderr)
    
    # Extract page text
    text = extract_page_text(url)
    if not text or len(text) < 100:
        print(f"Warning: insufficient text from {url}", file=sys.stderr)
        return None
    
    # Send to TextRazor
    razor_data = textrazor_analyze(text)
    if not razor_data:
        return None
    
    # Process results
    return process_textrazor_results(razor_data, url)

def main():
    """Main function with same interface as original entity_analyzer.py"""
    parser = argparse.ArgumentParser(description='Entity Analyzer with TextRazor')
    parser.add_argument('--url', help='Single URL to analyze')
    parser.add_argument('--urls', nargs='+', help='Multiple URLs to analyze')
    parser.add_argument('--output', help='Output JSON file path')
    parser.add_argument('--verbose', action='store_true', help='Verbose output')
    
    args = parser.parse_args()
    
    # Collect URLs to process
    urls = []
    if args.url:
        urls.append(args.url)
    if args.urls:
        urls.extend(args.urls)
    
    if not urls:
        print("Error: No URLs provided. Use --url or --urls", file=sys.stderr)
        sys.exit(1)
    
    # Process each URL
    results = []
    for url in urls:
        normalized_url = _norm_url(url)
        result = analyze_url(normalized_url)
        if result:
            results.append(result)
    
    # Output results
    output_data = {
        'version': 'textrazor-1.0',
        'timestamp': time.time(),
        'results': results
    }
    
    if args.output:
        with open(args.output, 'w', encoding='utf-8') as f:
            json.dump(output_data, f, indent=2, ensure_ascii=False)
        print(f"Results saved to {args.output}", file=sys.stderr)
    else:
        print(json.dumps(output_data, indent=2, ensure_ascii=False))

if __name__ == "__main__":
    main()