#!/usr/bin/env python3
"""
PageRank Internal Linking Audit
Usage: python pagerank_audit.py <crawl_json> [--step filter|graph|pagerank|problems|recommend|simulate|all] [--output dir]

Filters crawl data, builds link graph, runs PageRank, identifies problems,
generates recommendations, and simulates improvements.
"""

import json, sys, os, re, argparse
from urllib.parse import urlparse
from collections import defaultdict

# ─── Step 1: Filter Crawl Data ─────────────────────────────────

# ─── Universal Exclusion Lists ──────────────────────────────
# These cover WordPress, WooCommerce, Shopify, Squarespace, Wix,
# and common CMS patterns. Applied during FILTER step (Step 1).

# URL patterns to exclude from analysis (substring match)
EXCLUDE_PATTERNS = [
    # Taxonomy / archive pages (thin, duplicate content)
    '/tag/', '/tags/', '/category/', '/categories/',
    '/topic/', '/topics/', '/archive/', '/archives/',
    # NOTE: /author/ and /page/ are kept in the graph (they pass link equity)
    # but classified as 'pagination' so they're excluded from targets/sources
    # Ecommerce (not SEO targets)
    '/cart/', '/checkout/', '/my-account/', '/account/',
    '/order/', '/orders/', '/wishlist/', '/compare/',
    '/tickets-checkout/', '/tickets-order/',
    '/product-category/', '/product-tag/',
    '/collections/',  # Shopify
    # CMS internals
    '/wp-admin/', '/wp-login/', '/wp-json/', '/wp-content/',
    '/feed/', '/xmlrpc', '/trackback/', '/embed/',
    '/amp/',  # AMP duplicates
    '?replytocom=', '?p=',  # WP query params
    # Search & utility
    '/search/', '/search?', '/?s=',
    '/404', '/sample-page/',
    # Multilingual duplicates
    '/en/', '/es/', '/fr/', '/de/',  # Remove if client is multilingual
]

# Exact paths to exclude (after lowering + stripping trailing slash)
EXCLUDE_EXACT = [
    '/cart', '/checkout', '/my-account', '/account',
    '/shop', '/store', '/wishlist', '/compare',
    '/search', '/feed', '/xmlrpc.php',
    '/wp-login.php', '/wp-signup.php',
]

# ─── Pages to never use as LINK SOURCES ─────────────────────
# These pages exist but shouldn't donate links (nobody reads them,
# Google knows they're boilerplate). Applied during RECOMMEND step (Step 5).
EXCLUDE_SOURCE_URL_PATTERNS = [
    '/privacy', '/terms', '/sitemap', '/404',
    '/sample-page', '/cookie', '/disclaimer',
    '/accessibility', '/legal', '/gdpr',
    '/cart', '/checkout', '/my-account',
    '/wp-admin', '/wp-login',
]

# Page types that should never be link TARGETS
EXCLUDE_TARGET_TYPES = {'ecommerce', 'utility', 'pagination', 'homepage'}

# Page types that should never be link SOURCES
EXCLUDE_SOURCE_TYPES = {'ecommerce', 'pagination', 'homepage'}

def should_exclude_url(url):
    """Check if URL matches any exclusion pattern."""
    parsed = urlparse(url)
    path = parsed.path.lower().rstrip('/')
    
    for pattern in EXCLUDE_PATTERNS:
        if pattern in path:
            return True
    for exact in EXCLUDE_EXACT:
        if path == exact:
            return True
    return False


def normalize_url(url, canonical_domain=None):
    """Normalize a URL: strip trailing slash, consolidate www/non-www.
    
    If canonical_domain is provided (e.g. 'www.rainmakingforlawyers.com'),
    all variants are mapped to that domain.
    """
    parsed = urlparse(url)
    host = parsed.netloc.lower()
    path = parsed.path.rstrip('/')
    
    if canonical_domain:
        # Map non-www to www or vice versa
        bare = host.replace('www.', '')
        canonical_bare = canonical_domain.replace('www.', '')
        if bare == canonical_bare:
            host = canonical_domain
    
    return f"{parsed.scheme}://{host}{path}"


def detect_canonical_domain(pages):
    """Detect whether the site uses www or non-www as canonical.
    
    Checks redirect chains: if non-www redirects to www, canonical is www.
    Also checks which version has more internal links pointing to it.
    """
    www_count = 0
    nonwww_count = 0
    
    for p in pages:
        url = p.get('url', '')
        chain = p.get('redirect_chain', [])
        
        # If this page redirected from non-www to www, www is canonical
        if chain:
            first = chain[0].get('url', '')
            last_url = chain[-1].get('url', '') if chain[-1].get('status') == 200 else url
            if 'www.' not in first and 'www.' in last_url:
                return last_url.split('/')[2]  # www.domain.com
            if 'www.' in first and 'www.' not in last_url:
                return last_url.split('/')[2]  # domain.com
        
        # Count link targets
        for link in p.get('internal_links', []):
            link_url = link.get('url', '') if isinstance(link, dict) else str(link)
            if 'www.' in link_url:
                www_count += 1
            else:
                nonwww_count += 1
    
    # Majority wins
    if www_count > nonwww_count:
        # Extract domain from first www URL
        for p in pages:
            parsed = urlparse(p.get('url', ''))
            if 'www.' in parsed.netloc:
                return parsed.netloc
    
    return None  # Can't determine, skip normalization


def filter_pages(pages):
    """Filter to analysable pages only: 200 OK, indexable, not excluded."""
    filtered = []
    excluded = defaultdict(int)
    
    for p in pages:
        url = p.get('url', '')
        status = p.get('status', 0)
        
        # Non-200
        if status != 200:
            excluded[f'non_200 (status {status})'] += 1
            continue
        
        # Noindex
        if p.get('is_noindex', False):
            excluded['noindex'] += 1
            continue
        
        # Nofollow (page-level)
        if p.get('is_nofollow', False):
            excluded['nofollow'] += 1
            continue
        
        # Robots blocked
        if p.get('blocked_by_robots', False):
            excluded['robots_blocked'] += 1
            continue
        
        # URL pattern exclusions
        if should_exclude_url(url):
            excluded['url_pattern'] += 1
            continue
        
        filtered.append(p)
    
    # ─── Deduplicate www/non-www (and redirect duplicates) ───
    canonical = detect_canonical_domain(pages)
    if canonical:
        seen_normalized = {}
        deduped = []
        dupes_removed = 0
        for p in filtered:
            norm = normalize_url(p['url'], canonical)
            if norm in seen_normalized:
                dupes_removed += 1
                # Keep the one with more content (higher word count)
                existing = seen_normalized[norm]
                if p.get('word_count', 0) > existing.get('word_count', 0):
                    deduped.remove(existing)
                    deduped.append(p)
                    seen_normalized[norm] = p
            else:
                seen_normalized[norm] = p
                deduped.append(p)
        
        if dupes_removed:
            excluded['www_duplicate'] = dupes_removed
            filtered = deduped
    
    return filtered, dict(excluded)


# ─── Step 2: Build Link Graph ─────────────────────────────────

def build_link_graph(filtered_pages, canonical_domain=None):
    """Build adjacency list and anchor text map from filtered pages."""
    # Set of valid URLs (normalized)
    valid_urls = set()
    url_to_page = {}
    for p in filtered_pages:
        norm = normalize_url(p['url'], canonical_domain) if canonical_domain else p['url'].rstrip('/')
        valid_urls.add(norm)
        url_to_page[norm] = p
    
    # Build graph: source -> [(target, anchor_text), ...]
    graph = defaultdict(list)
    anchor_map = {}  # (source, target) -> [anchor_texts]
    
    for p in filtered_pages:
        source = normalize_url(p['url'], canonical_domain) if canonical_domain else p['url'].rstrip('/')
        links = p.get('internal_links', [])
        seen_targets = set()
        
        for link in links:
            if isinstance(link, dict):
                target_url = link.get('url', '').rstrip('/')
                anchor = link.get('anchor_text', '').strip()
                nofollow = link.get('nofollow', False)
            else:
                target_url = str(link).rstrip('/')
                anchor = ''
                nofollow = False
            
            if nofollow:
                continue
            
            # Normalize target (including www/non-www consolidation)
            if canonical_domain:
                target_norm = normalize_url(target_url, canonical_domain)
            else:
                parsed = urlparse(target_url)
                target_norm = f"{parsed.scheme}://{parsed.netloc}{parsed.path}".rstrip('/')
            
            if target_norm in valid_urls and target_norm != source and target_norm not in seen_targets:
                seen_targets.add(target_norm)
                graph[source].append(target_norm)
                key = (source, target_norm)
                if key not in anchor_map:
                    anchor_map[key] = []
                if anchor:
                    anchor_map[key].append(anchor)
    
    # Compute inlinks
    inlinks = defaultdict(list)
    for source, targets in graph.items():
        for target in targets:
            inlinks[target].append(source)
    
    # Find orphans and dead-ends
    orphans = [url for url in valid_urls if len(inlinks.get(url, [])) == 0]
    dead_ends = [url for url in valid_urls if len(graph.get(url, [])) == 0]
    
    return {
        'graph': dict(graph),
        'inlinks': {k: v for k, v in inlinks.items()},
        'anchor_map': {f"{k[0]}|{k[1]}": v for k, v in anchor_map.items()},
        'valid_urls': list(valid_urls),
        'url_to_page': url_to_page,
        'orphans': sorted(orphans),
        'dead_ends': sorted(dead_ends),
        'stats': {
            'nodes': len(valid_urls),
            'edges': sum(len(v) for v in graph.values()),
            'orphan_count': len(orphans),
            'dead_end_count': len(dead_ends),
        }
    }


# ─── Step 3: Run PageRank ─────────────────────────────────────

def run_pagerank(graph_data, damping=0.85, max_iter=100):
    """Run PageRank using NetworkX."""
    try:
        import networkx as nx
    except ImportError:
        print("ERROR: networkx required. Install: pip install networkx")
        sys.exit(1)
    
    G = nx.DiGraph()
    G.add_nodes_from(graph_data['valid_urls'])
    
    for source, targets in graph_data['graph'].items():
        for target in targets:
            G.add_edge(source, target)
    
    pr = nx.pagerank(G, alpha=damping, max_iter=max_iter)
    
    # Build ranked list
    ranked = []
    for url in graph_data['valid_urls']:
        page = graph_data['url_to_page'].get(url, {})
        inlink_count = len(graph_data['inlinks'].get(url, []))
        outlink_count = len(graph_data['graph'].get(url, []))
        
        ranked.append({
            'url': url,
            'pagerank': pr.get(url, 0),
            'inlinks': inlink_count,
            'outlinks': outlink_count,
            'title': page.get('title', ''),
            'word_count': page.get('word_count', 0),
            'top_linkers': graph_data['inlinks'].get(url, [])[:5],
        })
    
    ranked.sort(key=lambda x: x['pagerank'], reverse=True)
    
    # Classify pages
    scores = [r['pagerank'] for r in ranked]
    if scores:
        p90 = sorted(scores)[int(len(scores) * 0.9)]
        p25 = sorted(scores)[int(len(scores) * 0.25)]
    else:
        p90 = p25 = 0
    
    for r in ranked:
        if r['pagerank'] >= p90:
            r['equity_class'] = 'rich'
        elif r['pagerank'] <= p25:
            r['equity_class'] = 'starved'
        else:
            r['equity_class'] = 'normal'
    
    return {
        'rankings': ranked,
        'pagerank_scores': pr,
        'stats': {
            'total_pages': len(ranked),
            'avg_pagerank': sum(scores) / len(scores) if scores else 0,
            'max_pagerank': max(scores) if scores else 0,
            'min_pagerank': min(scores) if scores else 0,
            'p90_threshold': p90,
            'p25_threshold': p25,
            'equity_rich_count': len([r for r in ranked if r['equity_class'] == 'rich']),
            'equity_starved_count': len([r for r in ranked if r['equity_class'] == 'starved']),
        }
    }


# ─── Step 4: Identify Problems ────────────────────────────────

def classify_page_type(url, page_data=None):
    """Classify a URL as service, blog, utility, or ecommerce.
    
    Uses URL patterns first, then falls back to page content signals.
    Pass page_data (crawl dict) for smarter classification.
    """
    path = urlparse(url).path.lower().rstrip('/')
    parts = [p for p in path.split('/') if p]
    
    if len(parts) == 0:
        return 'homepage'
    
    # ─── Ecommerce (never target these) ───
    ecommerce_patterns = [
        '/cart', '/checkout', '/my-account', '/account',
        '/shop', '/store', '/tickets-', '/product-category',
        '/product-tag', '/wishlist', '/compare', '/order',
        '/collections',  # Shopify
        '/add-to-cart', '/buy-now',
    ]
    for pat in ecommerce_patterns:
        if pat in path:
            return 'ecommerce'
    
    # ─── Utility (real pages but not SEO link targets) ───
    utility_patterns = [
        '/about', '/contact', '/team', '/staff', '/our-team',
        '/privacy', '/terms', '/sitemap', '/sitemap.xml', '/legal', '/disclaimer',
        '/cookie', '/gdpr', '/accessibility',
        '/events', '/event/', '/our-clients', '/testimonials',
        '/search', '/404', '/sample-page',
        '/careers', '/jobs', '/faq',
    ]
    for pat in utility_patterns:
        if pat in path:
            return 'utility'
    
    # ─── Author/pagination pages ───
    if '/author/' in path or '/page/' in path:
        return 'pagination'
    
    # ─── Explicit service paths ───
    service_dirs = ['services', 'service', 'practice-areas', 'practice-area',
                    'what-we-do', 'solutions', 'consulting']
    if any(p in parts for p in service_dirs):
        return 'service'
    
    # ─── Explicit blog paths ───
    blog_dirs = ['blog', 'news', 'articles', 'posts', 'insights', 'resources']
    if any(p in parts for p in blog_dirs):
        return 'blog'
    
    # ─── Content-based classification (if page_data available) ───
    if page_data:
        word_count = page_data.get('word_count', 0)
        title = (page_data.get('title') or '').lower()
        h1s = page_data.get('h1s', [])
        
        # Blog signals: high word count (articles are long), date-like patterns in URL
        has_date = bool(re.search(r'20\d{2}', path))
        
        # Service pages tend to be shorter, use action words
        service_words = ['consulting', 'services', 'pricing', 'hire', 'work with',
                        'our approach', 'how we help', 'what we offer']
        title_is_service = any(w in title for w in service_words)
        
        if has_date:
            return 'blog'
        if title_is_service:
            return 'service'
        if word_count > 800:
            return 'blog'  # Long content = likely blog
        if word_count > 0 and word_count < 300 and len(parts) == 1:
            return 'service'  # Short landing page
    
    # ─── URL heuristic fallback ───
    if len(parts) == 1:
        slug = parts[0]
        dashes = slug.count('-')
        # Very long slugs with many words = blog post title
        if dashes >= 6:
            return 'blog'
        # Short slugs = likely service/landing
        elif dashes <= 2:
            return 'service'
    
    return 'blog'  # Default for unknown deep paths


def identify_problems(graph_data, pr_data):
    """Identify internal linking problems."""
    problems = []
    
    # Classify pages (using page data for smarter classification)
    url_to_page = graph_data.get('url_to_page', {})
    page_types = {}
    for r in pr_data['rankings']:
        page_data = url_to_page.get(r['url'].rstrip('/'), {})
        page_types[r['url']] = classify_page_type(r['url'], page_data)
    
    # 1. Orphan pages
    for url in graph_data['orphans']:
        ptype = page_types.get(url, 'unknown')
        problems.append({
            'type': 'orphan',
            'severity': 'critical' if ptype == 'service' else 'high',
            'url': url,
            'page_type': ptype,
            'description': f'Zero inlinks — completely orphaned {ptype} page',
        })
    
    # 2. Equity imbalance
    service_prs = [r['pagerank'] for r in pr_data['rankings'] if page_types.get(r['url']) == 'service']
    blog_prs = [r['pagerank'] for r in pr_data['rankings'] if page_types.get(r['url']) == 'blog']
    
    if service_prs and blog_prs:
        avg_service = sum(service_prs) / len(service_prs)
        avg_blog = sum(blog_prs) / len(blog_prs)
        if avg_blog > avg_service * 1.5:
            problems.append({
                'type': 'equity_imbalance',
                'severity': 'critical',
                'description': f'Blog posts avg PR ({avg_blog:.6f}) is {avg_blog/avg_service:.1f}x higher than service pages ({avg_service:.6f})',
                'avg_service_pr': avg_service,
                'avg_blog_pr': avg_blog,
            })
    
    # 3. Starved service pages (have inlinks but very low PR relative to avg)
    avg_pr = pr_data['stats']['avg_pagerank']
    for r in pr_data['rankings']:
        ptype = page_types.get(r['url'], 'unknown')
        if ptype == 'service' and r['pagerank'] < avg_pr * 0.5 and r['url'] not in graph_data['orphans']:
            problems.append({
                'type': 'starved_service',
                'severity': 'high',
                'url': r['url'],
                'pagerank': r['pagerank'],
                'inlinks': r['inlinks'],
                'description': f'Service page with only {r["inlinks"]} inlinks, PR {r["pagerank"]:.6f} (avg: {avg_pr:.6f})',
            })
    
    # 4. Dead-end pages (no outbound internal links — not passing equity)
    for url in graph_data['dead_ends']:
        pr_score = next((r['pagerank'] for r in pr_data['rankings'] if r['url'] == url), 0)
        if pr_score > avg_pr:  # Only flag if the page has equity to give
            problems.append({
                'type': 'dead_end',
                'severity': 'medium',
                'url': url,
                'pagerank': pr_score,
                'description': f'High-equity page ({pr_score:.6f}) with zero outbound internal links — hoarding equity',
            })
    
    # Sort by severity
    severity_order = {'critical': 0, 'high': 1, 'medium': 2, 'low': 3}
    problems.sort(key=lambda x: severity_order.get(x.get('severity', 'low'), 3))
    
    # Summary
    type_counts = defaultdict(int)
    for p in problems:
        type_counts[p['type']] += 1
    
    return {
        'problems': problems,
        'summary': dict(type_counts),
        'page_types': page_types,
        'type_counts': {
            'service': len([v for v in page_types.values() if v == 'service']),
            'blog': len([v for v in page_types.values() if v == 'blog']),
            'utility': len([v for v in page_types.values() if v == 'utility']),
            'homepage': len([v for v in page_types.values() if v == 'homepage']),
        }
    }


# ─── Step 5: Generate Recommendations ─────────────────────────

def generate_recommendations(graph_data, pr_data, problem_data, max_links_per_target=5):
    """Generate link recommendations for starved/orphan pages."""
    rankings = {r['url']: r for r in pr_data['rankings']}
    page_types = problem_data['page_types']
    existing_links = set()
    
    # Build set of existing links
    for source, targets in graph_data['graph'].items():
        for target in targets:
            existing_links.add((source, target))
    
    recommendations = []
    
    # Use module-level constants for target/source exclusions
    
    # Get target pages: service pages first, then orphan blogs
    targets = []
    
    # Priority 1: Orphan service pages
    for p in problem_data['problems']:
        if p['type'] == 'orphan' and p.get('page_type') == 'service':
            if p.get('page_type') not in EXCLUDE_TARGET_TYPES:
                targets.append(('critical', p['url']))
    
    # Priority 2: Starved service pages
    for p in problem_data['problems']:
        if p['type'] == 'starved_service':
            if page_types.get(p['url']) not in EXCLUDE_TARGET_TYPES:
                targets.append(('high', p['url']))
    
    # Priority 3: All other service pages below average PR
    avg_pr = pr_data['stats']['avg_pagerank']
    for r in pr_data['rankings']:
        url = r['url']
        if page_types.get(url) == 'service' and r['pagerank'] < avg_pr:
            if not any(t[1] == url for t in targets):
                targets.append(('medium', url))
    
    # Priority 4: Orphan blog posts (not ecommerce/utility/pagination)
    for p in problem_data['problems']:
        if p['type'] == 'orphan' and p.get('page_type') == 'blog':
            if p.get('page_type') not in EXCLUDE_TARGET_TYPES:
                targets.append(('low', p['url']))
    
    # For each target, find best source pages
    for priority, target_url in targets:
        target_info = rankings.get(target_url, {})
        target_title = target_info.get('title', '')
        
        # Use module-level EXCLUDE_SOURCE_TYPES and EXCLUDE_SOURCE_URL_PATTERNS
        
        # Find candidate sources: high PR pages that don't already link to target
        candidates = []
        for r in pr_data['rankings']:
            source_url = r['url']
            if source_url == target_url:
                continue
            if (source_url, target_url) in existing_links:
                continue
            
            # Skip bad source types
            source_type = page_types.get(source_url, 'unknown')
            if source_type in EXCLUDE_SOURCE_TYPES:
                continue
            
            # Skip utility pages that aren't real content
            source_path = urlparse(source_url).path.lower()
            if any(pat in source_path for pat in EXCLUDE_SOURCE_URL_PATTERNS):
                continue
            
            # Score: PageRank of source (higher = better equity donor)
            # Bonus for topically relevant sources (blog > utility)
            score = r['pagerank']
            if source_type == 'blog':
                score *= 1.2  # Prefer blog posts as sources (topical relevance)
            elif source_type == 'utility':
                score *= 0.5  # Deprioritize utility pages
            
            candidates.append({
                'url': source_url,
                'pagerank': r['pagerank'],
                'score': score,
                'title': r['title'],
                'page_type': source_type,
            })
        
        # Sort by score (PR * type bonus) descending
        candidates.sort(key=lambda x: x['score'], reverse=True)
        
        # Generate varied anchor texts for this target
        anchor_variations = generate_anchor_variations(target_url, target_title, count=max_links_per_target)
        
        # Take top N
        for i, cand in enumerate(candidates[:max_links_per_target]):
            anchor = anchor_variations[i] if i < len(anchor_variations) else anchor_variations[0]
            
            recommendations.append({
                'source_url': cand['url'],
                'source_title': cand['title'],
                'source_pagerank': cand['pagerank'],
                'source_type': cand['page_type'],
                'target_url': target_url,
                'target_title': target_title,
                'target_type': page_types.get(target_url, 'unknown'),
                'anchor_text': anchor,
                'priority': priority,
                'current_target_pr': target_info.get('pagerank', 0),
                'current_target_inlinks': target_info.get('inlinks', 0),
            })
    
    return recommendations


def generate_anchor_variations(url, title, count=5):
    """Generate multiple varied anchor text options for a target URL.
    
    Returns a list of unique anchor texts so each link to the same target
    uses different wording. Natural language, not keyword-stuffed.
    """
    variations = []
    
    # Clean title
    clean_title = ''
    if title:
        clean_title = re.sub(r'\s*[-|~]\s*(Rain\s*Making|RMFL).*$', '', title, flags=re.IGNORECASE).strip()
    
    # URL slug as fallback
    path = urlparse(url).path.strip('/')
    slug = path.split('/')[-1] if '/' in path else path
    slug_text = slug.replace('-', ' ')
    
    if clean_title:
        # Variation 1: Full title (trimmed)
        if len(clean_title) <= 60:
            variations.append(clean_title)
        else:
            for sep in [' - ', ': ', ' | ']:
                if sep in clean_title:
                    variations.append(clean_title.split(sep)[0].strip())
                    break
            else:
                variations.append(clean_title[:55].rsplit(' ', 1)[0])
        
        # Variation 2: Shorter version — first key phrase
        words = clean_title.split()
        if len(words) > 4:
            # Take first 3-4 meaningful words
            short = ' '.join(words[:4])
            if short not in variations:
                variations.append(short)
        
        # Variation 3: "about [topic]" or "learn about [topic]"
        if len(words) >= 2:
            topic = ' '.join(words[:3]).lower()
            about_var = f"more about {topic}"
            if about_var not in variations:
                variations.append(about_var)
        
        # Variation 4: Action-oriented — "read our guide on..." or "explore..."
        if len(words) >= 2:
            topic = ' '.join(words[:4]).lower()
            action_var = f"explore {topic}"
            if action_var not in variations:
                variations.append(action_var)
        
        # Variation 5: Slug-based (different wording)
        if slug_text and slug_text.title() not in variations:
            variations.append(slug_text.title())
    
    else:
        # No title — generate from slug
        variations.append(slug_text.title())
        variations.append(f"our {slug_text} page")
        variations.append(f"learn about {slug_text}")
        variations.append(slug_text)
        variations.append(f"read more on {slug_text}")
    
    # Ensure we have enough, pad with numbered variants
    while len(variations) < count:
        variations.append(f"{slug_text} overview" if len(variations) % 2 == 0 else slug_text.title())
    
    # Deduplicate while preserving order
    seen = set()
    unique = []
    for v in variations:
        v_lower = v.lower().strip()
        if v_lower not in seen and v.strip():
            seen.add(v_lower)
            unique.append(v.strip())
    
    return unique[:count]


# ─── Step 6: Simulate New PageRank ────────────────────────────

def simulate_pagerank(graph_data, recommendations, damping=0.85, max_iter=100):
    """Add recommended links and rerun PageRank. Return before/after comparison."""
    try:
        import networkx as nx
    except ImportError:
        print("ERROR: networkx required")
        sys.exit(1)
    
    # Build original graph
    G_before = nx.DiGraph()
    G_before.add_nodes_from(graph_data['valid_urls'])
    for source, targets in graph_data['graph'].items():
        for target in targets:
            G_before.add_edge(source, target)
    
    pr_before = nx.pagerank(G_before, alpha=damping, max_iter=max_iter)
    
    # Build new graph with recommendations
    G_after = G_before.copy()
    links_added = 0
    for rec in recommendations:
        src = rec['source_url']
        tgt = rec['target_url']
        if not G_after.has_edge(src, tgt):
            G_after.add_edge(src, tgt)
            links_added += 1
    
    pr_after = nx.pagerank(G_after, alpha=damping, max_iter=max_iter)
    
    # Compare
    comparison = []
    for url in graph_data['valid_urls']:
        before = pr_before.get(url, 0)
        after = pr_after.get(url, 0)
        change = after - before
        pct_change = ((after - before) / before * 100) if before > 0 else 0
        
        comparison.append({
            'url': url,
            'pr_before': before,
            'pr_after': after,
            'pr_change': change,
            'pct_change': round(pct_change, 1),
        })
    
    comparison.sort(key=lambda x: x['pct_change'], reverse=True)
    
    # Rank changes
    ranked_before = sorted(graph_data['valid_urls'], key=lambda u: pr_before.get(u, 0), reverse=True)
    ranked_after = sorted(graph_data['valid_urls'], key=lambda u: pr_after.get(u, 0), reverse=True)
    
    rank_before_map = {url: i+1 for i, url in enumerate(ranked_before)}
    rank_after_map = {url: i+1 for i, url in enumerate(ranked_after)}
    
    for c in comparison:
        c['rank_before'] = rank_before_map.get(c['url'], 0)
        c['rank_after'] = rank_after_map.get(c['url'], 0)
        c['rank_change'] = c['rank_before'] - c['rank_after']  # positive = improved
    
    return {
        'links_added': links_added,
        'comparison': comparison,
        'top_improvers': [c for c in comparison if c['pct_change'] > 0][:20],
        'top_losers': [c for c in sorted(comparison, key=lambda x: x['pct_change'])][:10],
    }


# ─── Step 8: Implementation Guide ─────────────────────────────

def build_implementation_entries(recommendations, url_to_page):
    """Generate FIND/REPLACE implementation entries from recommendations."""
    entries = []
    
    # Group by source page
    by_source = defaultdict(list)
    for rec in recommendations:
        by_source[rec['source_url']].append(rec)
    
    for source_url, recs in by_source.items():
        page = url_to_page.get(source_url.rstrip('/'), {})
        paragraphs = page.get('paragraphs', [])
        
        for rec in recs:
            anchor = rec['anchor_text']
            target = rec['target_url']
            
            # Try to find a paragraph that contains words from the anchor
            anchor_words = set(anchor.lower().split())
            best_para = None
            best_score = 0
            
            for para in paragraphs:
                para_lower = para.lower()
                score = sum(1 for w in anchor_words if w in para_lower)
                if score > best_score and len(para) > 50:
                    best_score = score
                    best_para = para
            
            if best_para:
                # Find the best insertion point — a sentence that's topically relevant
                find_text = best_para[:200] if len(best_para) > 200 else best_para
                replace_text = find_text  # Will need manual link insertion
                
                entries.append({
                    'source_url': source_url,
                    'source_title': rec.get('source_title', ''),
                    'target_url': target,
                    'target_title': rec.get('target_title', ''),
                    'anchor_text': anchor,
                    'find_text': find_text,
                    'priority': rec.get('priority', 'medium'),
                    'category': 'internal_link',
                    'source_pagerank': rec.get('source_pagerank', 0),
                })
            else:
                # No matching paragraph — still create the rec without FIND text
                entries.append({
                    'source_url': source_url,
                    'source_title': rec.get('source_title', ''),
                    'target_url': target,
                    'target_title': rec.get('target_title', ''),
                    'anchor_text': anchor,
                    'find_text': '[NO MATCHING PARAGRAPH — manual placement needed]',
                    'priority': rec.get('priority', 'medium'),
                    'category': 'internal_link',
                    'source_pagerank': rec.get('source_pagerank', 0),
                })
    
    return entries


# ─── Main ──────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description='PageRank Internal Linking Audit')
    parser.add_argument('crawl_json', help='Path to crawl JSON file')
    parser.add_argument('--step', default='all', choices=['filter', 'graph', 'pagerank', 'problems', 'recommend', 'simulate', 'implement', 'all'],
                       help='Which step to run (default: all)')
    parser.add_argument('--output', default='', help='Output directory')
    parser.add_argument('--max-links', type=int, default=5, help='Max recommended links per target page')
    parser.add_argument('--damping', type=float, default=0.85, help='PageRank damping factor')
    args = parser.parse_args()
    
    # Load crawl data
    print(f"Loading crawl data from {args.crawl_json}...")
    with open(args.crawl_json, 'r', encoding='utf-8') as f:
        crawl = json.load(f)
    
    pages = crawl.get('pages', [])
    domain = crawl.get('domain', 'unknown')
    print(f"  Domain: {domain}")
    print(f"  Total pages in crawl: {len(pages)}")
    
    out_dir = args.output or '.'
    os.makedirs(out_dir, exist_ok=True)
    slug = domain.replace('.', '-')
    
    run_all = args.step == 'all'
    
    # ─── Step 1: Filter ───
    if run_all or args.step == 'filter':
        print(f"\n{'='*60}")
        print("STEP 1: FILTER CRAWL DATA")
        print(f"{'='*60}")
        
        filtered, excluded = filter_pages(pages)
        
        print(f"\n  KEPT: {len(filtered)} analysable pages")
        print(f"  EXCLUDED:")
        for reason, count in sorted(excluded.items(), key=lambda x: -x[1]):
            print(f"    {reason}: {count}")
        
        # Classify kept pages
        type_counts = defaultdict(int)
        for p in filtered:
            type_counts[classify_page_type(p['url'])] += 1
        
        print(f"\n  PAGE TYPES (kept):")
        for ptype, count in sorted(type_counts.items(), key=lambda x: -x[1]):
            print(f"    {ptype}: {count}")
        
        # Detect canonical domain for www normalization
        canonical_domain = detect_canonical_domain(pages)
        if canonical_domain:
            print(f"\n  Canonical domain detected: {canonical_domain}")
        
        # Save filtered data
        filter_path = os.path.join(out_dir, f'{slug}-filtered.json')
        with open(filter_path, 'w', encoding='utf-8') as f:
            json.dump({'domain': domain, 'canonical_domain': canonical_domain, 'pages': filtered, 'excluded': excluded}, f, indent=2, ensure_ascii=False)
        print(f"\n  Saved: {filter_path}")
    
    if not run_all and args.step == 'filter':
        return
    
    # ─── Step 2: Build Graph ───
    if run_all or args.step == 'graph':
        print(f"\n{'='*60}")
        print("STEP 2: BUILD LINK GRAPH")
        print(f"{'='*60}")
        
        if 'filtered' not in dir() or not filtered:
            filter_path = os.path.join(out_dir, f'{slug}-filtered.json')
            _fdata = json.load(open(filter_path, 'r', encoding='utf-8'))
            filtered = _fdata['pages']
            canonical_domain = _fdata.get('canonical_domain')
        
        graph_data = build_link_graph(filtered, canonical_domain=canonical_domain if 'canonical_domain' in dir() else None)
        
        print(f"\n  Nodes: {graph_data['stats']['nodes']}")
        print(f"  Edges: {graph_data['stats']['edges']}")
        print(f"  Orphan pages (0 inlinks): {graph_data['stats']['orphan_count']}")
        print(f"  Dead-end pages (0 outlinks): {graph_data['stats']['dead_end_count']}")
        
        if graph_data['orphans'][:5]:
            print(f"\n  Sample orphans:")
            for url in graph_data['orphans'][:5]:
                print(f"    {url}")
        
        # Save graph (without url_to_page to keep size reasonable)
        graph_save = {k: v for k, v in graph_data.items() if k != 'url_to_page'}
        graph_path = os.path.join(out_dir, f'{slug}-graph.json')
        with open(graph_path, 'w', encoding='utf-8') as f:
            json.dump(graph_save, f, indent=2, ensure_ascii=False)
        print(f"\n  Saved: {graph_path}")
    
    if not run_all and args.step == 'graph':
        return
    
    # ─── Step 3: PageRank ───
    if run_all or args.step == 'pagerank':
        print(f"\n{'='*60}")
        print("STEP 3: RUN PAGERANK")
        print(f"{'='*60}")
        
        if 'graph_data' not in dir():
            filter_path = os.path.join(out_dir, f'{slug}-filtered.json')
            _fdata = json.load(open(filter_path, 'r', encoding='utf-8'))
            filtered = _fdata['pages']
            canonical_domain = _fdata.get('canonical_domain')
            graph_data = build_link_graph(filtered, canonical_domain=canonical_domain)
        
        pr_data = run_pagerank(graph_data, damping=args.damping)
        
        print(f"\n  Total pages: {pr_data['stats']['total_pages']}")
        print(f"  Avg PageRank: {pr_data['stats']['avg_pagerank']:.6f}")
        print(f"  Max PageRank: {pr_data['stats']['max_pagerank']:.6f}")
        print(f"  Min PageRank: {pr_data['stats']['min_pagerank']:.6f}")
        print(f"  Equity-rich (top 10%): {pr_data['stats']['equity_rich_count']}")
        print(f"  Equity-starved (bottom 25%): {pr_data['stats']['equity_starved_count']}")
        
        print(f"\n  TOP 10 BY PAGERANK:")
        for i, r in enumerate(pr_data['rankings'][:10]):
            print(f"    #{i+1} PR={r['pagerank']:.6f} in={r['inlinks']} out={r['outlinks']} {r['url'][:70]}")
        
        print(f"\n  BOTTOM 10 BY PAGERANK:")
        for r in pr_data['rankings'][-10:]:
            print(f"    PR={r['pagerank']:.6f} in={r['inlinks']} out={r['outlinks']} {r['url'][:70]}")
        
        # Save
        pr_save = {k: v for k, v in pr_data.items() if k != 'pagerank_scores'}
        pr_path = os.path.join(out_dir, f'{slug}-pagerank.json')
        with open(pr_path, 'w', encoding='utf-8') as f:
            json.dump(pr_save, f, indent=2, ensure_ascii=False)
        print(f"\n  Saved: {pr_path}")
    
    if not run_all and args.step == 'pagerank':
        return
    
    # ─── Step 4: Problems ───
    if run_all or args.step == 'problems':
        print(f"\n{'='*60}")
        print("STEP 4: IDENTIFY PROBLEMS")
        print(f"{'='*60}")
        
        if 'pr_data' not in dir():
            filter_path = os.path.join(out_dir, f'{slug}-filtered.json')
            _fdata = json.load(open(filter_path, 'r', encoding='utf-8'))
            filtered = _fdata['pages']
            canonical_domain = _fdata.get('canonical_domain')
            graph_data = build_link_graph(filtered, canonical_domain=canonical_domain)
            pr_data = run_pagerank(graph_data, damping=args.damping)
        
        problem_data = identify_problems(graph_data, pr_data)
        
        print(f"\n  PAGE TYPE BREAKDOWN:")
        for ptype, count in sorted(problem_data['type_counts'].items(), key=lambda x: -x[1]):
            print(f"    {ptype}: {count}")
        
        print(f"\n  PROBLEMS FOUND: {len(problem_data['problems'])}")
        for ptype, count in sorted(problem_data['summary'].items(), key=lambda x: -x[1]):
            print(f"    {ptype}: {count}")
        
        print(f"\n  CRITICAL/HIGH PROBLEMS:")
        for p in problem_data['problems'][:15]:
            if p.get('severity') in ('critical', 'high'):
                print(f"    [{p['severity'].upper()}] {p['type']}: {p.get('url', '')[:60]} — {p['description'][:80]}")
        
        prob_path = os.path.join(out_dir, f'{slug}-problems.json')
        with open(prob_path, 'w', encoding='utf-8') as f:
            json.dump(problem_data, f, indent=2, ensure_ascii=False)
        print(f"\n  Saved: {prob_path}")
    
    if not run_all and args.step == 'problems':
        return
    
    # ─── Step 5: Recommendations ───
    if run_all or args.step == 'recommend':
        print(f"\n{'='*60}")
        print("STEP 5: GENERATE RECOMMENDATIONS")
        print(f"{'='*60}")
        
        if 'problem_data' not in dir():
            filter_path = os.path.join(out_dir, f'{slug}-filtered.json')
            _fdata = json.load(open(filter_path, 'r', encoding='utf-8'))
            filtered = _fdata['pages']
            canonical_domain = _fdata.get('canonical_domain')
            graph_data = build_link_graph(filtered, canonical_domain=canonical_domain)
            pr_data = run_pagerank(graph_data, damping=args.damping)
            problem_data = identify_problems(graph_data, pr_data)
        
        recommendations = generate_recommendations(graph_data, pr_data, problem_data, max_links_per_target=args.max_links)
        
        print(f"\n  Total recommendations: {len(recommendations)}")
        by_priority = defaultdict(int)
        by_target_type = defaultdict(int)
        for r in recommendations:
            by_priority[r['priority']] += 1
            by_target_type[r['target_type']] += 1
        
        print(f"  By priority: {dict(by_priority)}")
        print(f"  By target type: {dict(by_target_type)}")
        
        # Unique targets
        unique_targets = set(r['target_url'] for r in recommendations)
        print(f"  Unique target pages: {len(unique_targets)}")
        
        print(f"\n  SAMPLE RECOMMENDATIONS:")
        for r in recommendations[:10]:
            print(f"    [{r['priority']}] {r['source_url'][-40:]} -> {r['target_url'][-40:]}")
            print(f"           anchor: \"{r['anchor_text'][:50]}\"")
        
        rec_path = os.path.join(out_dir, f'{slug}-recommendations.json')
        with open(rec_path, 'w', encoding='utf-8') as f:
            json.dump(recommendations, f, indent=2, ensure_ascii=False)
        print(f"\n  Saved: {rec_path}")
    
    if not run_all and args.step == 'recommend':
        return
    
    # ─── Step 6: Simulate ───
    if run_all or args.step == 'simulate':
        print(f"\n{'='*60}")
        print("STEP 6: SIMULATE NEW PAGERANK")
        print(f"{'='*60}")
        
        if 'recommendations' not in dir():
            rec_path = os.path.join(out_dir, f'{slug}-recommendations.json')
            recommendations = json.load(open(rec_path, 'r', encoding='utf-8'))
            filter_path = os.path.join(out_dir, f'{slug}-filtered.json')
            _fdata = json.load(open(filter_path, 'r', encoding='utf-8'))
            filtered = _fdata['pages']
            canonical_domain = _fdata.get('canonical_domain')
            graph_data = build_link_graph(filtered, canonical_domain=canonical_domain)
        
        sim_data = simulate_pagerank(graph_data, recommendations, damping=args.damping)
        
        print(f"\n  Links added: {sim_data['links_added']}")
        print(f"\n  TOP IMPROVERS (predicted):")
        for c in sim_data['top_improvers'][:15]:
            print(f"    {c['url'][-55:]:55s} PR {c['pr_before']:.6f} -> {c['pr_after']:.6f} ({c['pct_change']:+.1f}%) rank #{c['rank_before']} -> #{c['rank_after']}")
        
        sim_path = os.path.join(out_dir, f'{slug}-simulation.json')
        with open(sim_path, 'w', encoding='utf-8') as f:
            json.dump(sim_data, f, indent=2, ensure_ascii=False)
        print(f"\n  Saved: {sim_path}")
    
    if not run_all and args.step == 'simulate':
        return
    
    # ─── Step 8: Implementation Guide ───
    if run_all or args.step == 'implement':
        print(f"\n{'='*60}")
        print("STEP 8: BUILD IMPLEMENTATION ENTRIES")
        print(f"{'='*60}")
        
        if 'recommendations' not in dir():
            rec_path = os.path.join(out_dir, f'{slug}-recommendations.json')
            recommendations = json.load(open(rec_path, 'r', encoding='utf-8'))
        
        if 'graph_data' not in dir():
            filter_path = os.path.join(out_dir, f'{slug}-filtered.json')
            _fdata = json.load(open(filter_path, 'r', encoding='utf-8'))
            filtered = _fdata['pages']
            canonical_domain = _fdata.get('canonical_domain')
            graph_data = build_link_graph(filtered, canonical_domain=canonical_domain)
        
        entries = build_implementation_entries(recommendations, graph_data.get('url_to_page', {}))
        
        with_find = [e for e in entries if '[NO MATCHING' not in e.get('find_text', '')]
        without_find = [e for e in entries if '[NO MATCHING' in e.get('find_text', '')]
        
        print(f"\n  Total entries: {len(entries)}")
        print(f"  With FIND TEXT: {len(with_find)}")
        print(f"  Manual placement needed: {len(without_find)}")
        
        impl_path = os.path.join(out_dir, f'{slug}-implementation.json')
        with open(impl_path, 'w', encoding='utf-8') as f:
            json.dump(entries, f, indent=2, ensure_ascii=False)
        print(f"\n  Saved: {impl_path}")
    
    print(f"\n{'='*60}")
    print("AUDIT COMPLETE")
    print(f"{'='*60}")
    print(f"Output directory: {out_dir}")
    print(f"Next: Review results, get approval, build Google Doc, store in DB")


if __name__ == '__main__':
    main()
