#!/usr/bin/env python3
"""
crawl_dedup_filter.py - Utility to filter crawl data for downstream audit tools

Ensures only final destination pages (status 200) are processed, removes duplicates
and intermediate redirects.

Usage:
    from tools.crawl_dedup_filter import filter_crawl_pages, get_redirect_tasks
"""

import re
from urllib.parse import urlparse, urlunparse
from typing import List, Dict, Set, Optional


def normalize_url(url: str) -> str:
    """
    Normalize URL for comparison:
    - Convert to lowercase
    - Remove fragment (#)
    - Standardize trailing slash behavior
    """
    parsed = urlparse(url.lower())
    
    # Remove fragment
    parsed = parsed._replace(fragment='')
    
    # Convert back to string
    normalized = urlunparse(parsed)
    
    return normalized


def get_url_variants(url: str) -> List[str]:
    """
    Get all possible variants of a URL for deduplication:
    - www vs non-www
    - http vs https  
    - trailing slash vs no trailing slash
    """
    parsed = urlparse(url.lower())
    variants = []
    
    # www vs non-www variants
    hostnames = []
    if parsed.hostname.startswith('www.'):
        hostnames.append(parsed.hostname)  # www version
        hostnames.append(parsed.hostname[4:])  # non-www version
    else:
        hostnames.append(parsed.hostname)  # non-www version
        hostnames.append(f'www.{parsed.hostname}')  # www version
    
    # http vs https variants
    schemes = ['http', 'https']
    
    # trailing slash variants
    paths = []
    if parsed.path.endswith('/') and len(parsed.path) > 1:
        paths.append(parsed.path)  # with slash
        paths.append(parsed.path.rstrip('/'))  # without slash
    else:
        paths.append(parsed.path)  # without slash
        if parsed.path != '/':
            paths.append(f'{parsed.path}/')  # with slash
    
    # Generate all combinations
    for scheme in schemes:
        for hostname in hostnames:
            for path in paths:
                variant_parsed = parsed._replace(
                    scheme=scheme,
                    netloc=hostname + (f':{parsed.port}' if parsed.port else ''),
                    path=path
                )
                variants.append(urlunparse(variant_parsed))
    
    return list(set(variants))


def build_redirect_chains(pages: List[Dict]) -> Dict[str, Dict]:
    """
    Build redirect chain mapping from crawl data.
    Returns dict with final destinations and chain info.
    """
    # Create URL to page mapping
    url_to_page = {normalize_url(page['url']): page for page in pages}
    
    # Track redirect chains
    chains = {}
    visited = set()
    
    for page in pages:
        if page['status_code'] not in [301, 302, 307, 308]:
            continue
            
        url = normalize_url(page['url'])
        if url in visited:
            continue
            
        # Follow the redirect chain
        chain = []
        current_url = url
        hop_count = 0
        
        while current_url and hop_count < 10:  # Prevent infinite loops
            if current_url in [normalize_url(p['url']) for p in chain]:
                break  # Circular redirect
                
            current_page = url_to_page.get(current_url)
            if not current_page:
                break
                
            chain.append(current_page)
            
            if current_page['status_code'] in [301, 302, 307, 308]:
                redirect_to = current_page.get('redirect_to')
                if redirect_to:
                    current_url = normalize_url(redirect_to)
                    hop_count += 1
                else:
                    break
            else:
                break
        
        # Mark all URLs in chain as visited
        for page_in_chain in chain:
            visited.add(normalize_url(page_in_chain['url']))
        
        # Store chain info if we have a valid chain
        if len(chain) > 1:
            source_url = chain[0]['url']
            final_page = chain[-1]
            
            chains[source_url] = {
                'chain': chain,
                'final_destination': final_page,
                'hop_count': len(chain) - 1,
                'source_url': source_url,
                'destination_url': final_page['url']
            }
    
    return chains


def filter_crawl_pages(pages: List[Dict]) -> List[Dict]:
    """
    Filter crawl pages to only include final destination pages (status 200)
    and remove duplicates.
    
    Args:
        pages: List of crawl page dicts with 'url', 'status_code', etc.
        
    Returns:
        List of unique, live pages (status 200 only)
    """
    if not pages:
        return []
    
    # Step 1: Only keep status 200 pages
    live_pages = [page for page in pages if page.get('status_code') == 200]
    
    # Step 2: Build redirect chains to identify final destinations
    redirect_chains = build_redirect_chains(pages)
    
    # Step 3: Remove pages that are intermediate redirects
    # A page is intermediate if it appears as a non-final page in any redirect chain
    intermediate_urls = set()
    for chain_info in redirect_chains.values():
        chain = chain_info['chain']
        # All but the last page in chain are intermediate
        for page in chain[:-1]:
            intermediate_urls.add(normalize_url(page['url']))
    
    # Filter out intermediate pages
    final_pages = [
        page for page in live_pages 
        if normalize_url(page['url']) not in intermediate_urls
    ]
    
    # Step 4: Deduplicate similar URLs
    unique_pages = []
    processed_variants = set()
    
    for page in final_pages:
        url = page['url']
        normalized = normalize_url(url)
        
        if normalized in processed_variants:
            continue
            
        # Get all variants of this URL
        variants = get_url_variants(url)
        variant_pages = []
        
        # Find all pages that match any variant
        for other_page in final_pages:
            other_normalized = normalize_url(other_page['url'])
            if other_normalized in [normalize_url(v) for v in variants]:
                variant_pages.append(other_page)
        
        if not variant_pages:
            continue
            
        # Choose the best variant based on preference rules
        best_page = choose_best_variant(variant_pages)
        
        if best_page:
            unique_pages.append(best_page)
            
            # Mark all variants as processed
            for variant_page in variant_pages:
                processed_variants.add(normalize_url(variant_page['url']))
    
    return unique_pages


def choose_best_variant(variant_pages: List[Dict]) -> Optional[Dict]:
    """
    Choose the best variant from a list of duplicate pages based on:
    1. HTTPS over HTTP
    2. Non-www over www
    3. Most content (if available)
    4. Alphabetical as tiebreaker
    """
    if not variant_pages:
        return None
        
    if len(variant_pages) == 1:
        return variant_pages[0]
    
    # Sort by preference criteria
    def sort_key(page):
        parsed = urlparse(page['url'].lower())
        
        # Prefer HTTPS (0 = https, 1 = http)
        scheme_score = 0 if parsed.scheme == 'https' else 1
        
        # Prefer non-www (0 = non-www, 1 = www)
        www_score = 0 if not parsed.hostname.startswith('www.') else 1
        
        # Prefer more content (negative because we want higher content first)
        content_score = -(len(page.get('content', '')) or 0)
        
        # Alphabetical tiebreaker
        url_score = page['url'].lower()
        
        return (scheme_score, www_score, content_score, url_score)
    
    sorted_pages = sorted(variant_pages, key=sort_key)
    return sorted_pages[0]


def get_redirect_tasks(pages: List[Dict]) -> List[Dict]:
    """
    Identify redirect chains with 2+ hops that need fixing.
    
    Args:
        pages: List of crawl page dicts
        
    Returns:
        List of dicts with redirect chain tasks:
        {
            'source_url': str,
            'destination_url': str, 
            'hop_count': int,
            'recommendation': str
        }
    """
    redirect_chains = build_redirect_chains(pages)
    
    tasks = []
    for chain_info in redirect_chains.values():
        if chain_info['hop_count'] >= 2:  # 2+ hops
            tasks.append({
                'source_url': chain_info['source_url'],
                'destination_url': chain_info['destination_url'],
                'hop_count': chain_info['hop_count'],
                'recommendation': 'Fix redirect chain to single 301'
            })
    
    return tasks


if __name__ == '__main__':
    # Basic test when run directly
    test_pages = [
        {'url': '[URL_REDACTED]', 'status_code': 301, 'redirect_to': '[URL_REDACTED]'},
        {'url': '[URL_REDACTED]', 'status_code': 200, 'content': 'Homepage content'},
        {'url': '[URL_REDACTED]', 'status_code': 200, 'content': 'Page content'},
        {'url': '[URL_REDACTED]', 'status_code': 200, 'content': 'Page content'},
        {'url': '[URL_REDACTED]', 'status_code': 301, 'redirect_to': '[URL_REDACTED]'},
        {'url': '[URL_REDACTED]', 'status_code': 200, 'content': 'New page'},
        {'url': '[URL_REDACTED]', 'status_code': 404},
    ]
    
    print("Testing filter_crawl_pages...")
    filtered = filter_crawl_pages(test_pages)
    print(f"Filtered {len(test_pages)} pages down to {len(filtered)} unique live pages:")
    for page in filtered:
        print(f"  {page['url']} (status: {page['status_code']})")
    
    print("\nTesting get_redirect_tasks...")
    tasks = get_redirect_tasks(test_pages)
    print(f"Found {len(tasks)} redirect tasks:")
    for task in tasks:
        print(f"  {task['source_url']} -> {task['destination_url']} ({task['hop_count']} hops)")