"""
Category Expansion Engine
Extends keyword-page-mapper by clustering unmapped keywords, scraping competitor
structure, and generating new page recommendations.

Usage:
  # From existing keyword mapping
  python category_expansion.py --campaign 855934 --crawl clients/crawl.json --competitors "competitor1.com,competitor2.com"

  # From existing mapping JSON
  python category_expansion.py --mapping clients/855934-keyword-mapping.json --crawl clients/crawl.json --competitors "competitor1.com,competitor2.com"

  # With GSC data for extra keyword discovery
  python category_expansion.py --campaign 855934 --crawl clients/crawl.json --competitors "comp1.com" --gsc-client clientname

Output: JSON with new page recommendations + DB storage
"""

import json, sqlite3, argparse, sys, os, re, math
from datetime import datetime
from urllib.parse import urlparse, urljoin
from collections import defaultdict, Counter

sys.stdout.reconfigure(encoding='utf-8')

DB_PATH = os.path.join(os.path.dirname(__file__), '..', '..', 'data', 'rankings.db')
ANALYTICS_DB = os.path.join(os.path.dirname(__file__), '..', '..', 'data', 'analytics.db')

# ── Helpers ────────────────────────────────────────────────────────────

def normalize_url(url):
    if not url:
        return ''
    url = url.lower().rstrip('/')
    url = re.sub(r'^https?://(www\.)?', '', url)
    return url

def slugify(text):
    s = text.strip().lower()
    s = re.sub(r'[^a-z0-9\s-]', '', s)
    s = re.sub(r'\s+', '-', s)
    return s[:80]

def extract_domain(url):
    return urlparse(url if '://' in url else f'https://{url}').netloc.lower().replace('www.', '')

# ── Step 1: Gather Unmapped / Gap Keywords ─────────────────────────────

def get_unmapped_keywords(mapping_path=None, campaign_id=None, db_path=DB_PATH):
    """Get all UNMAPPED and NOT_RANKING keywords from keyword-page-mapper output."""
    unmapped = []

    if mapping_path and os.path.exists(mapping_path):
        with open(mapping_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        for m in data.get('mappings', []):
            if m.get('status') in ('unmapped', 'not_ranking'):
                unmapped.append({
                    'keyword': m['keyword'],
                    'volume': m.get('volume', 0) or 0,
                    'rank': m.get('google_rank', 0) or 0,
                    'ranking_url': m.get('ranking_url', ''),
                    'status': m['status'],
                })
    elif campaign_id:
        db = sqlite3.connect(db_path)
        rows = db.execute("""
            SELECT keyword, volume, google_rank, ranking_url, status
            FROM keyword_page_map
            WHERE campaign_id=? AND status IN ('unmapped', 'not_ranking')
            ORDER BY volume DESC
        """, (campaign_id,)).fetchall()
        for kw, vol, rank, url, status in rows:
            unmapped.append({
                'keyword': kw,
                'volume': vol or 0,
                'rank': rank or 0,
                'ranking_url': url or '',
                'status': status,
            })

    return unmapped

def get_gsc_gap_keywords(client_name, db_path=ANALYTICS_DB, min_impressions=50, max_ctr=0.02):
    """Find GSC keywords with high impressions but low CTR = demand without good pages."""
    gaps = []
    if not os.path.exists(db_path):
        return gaps
    try:
        db = sqlite3.connect(db_path)
        rows = db.execute("""
            SELECT keyword, SUM(impressions) as total_imp, 
                   SUM(clicks) as total_clicks,
                   AVG(position) as avg_pos
            FROM gsc_keywords
            WHERE client=? AND impressions > 0
            GROUP BY keyword
            HAVING total_imp >= ? AND (CAST(total_clicks AS FLOAT) / total_imp) < ?
            ORDER BY total_imp DESC
            LIMIT 200
        """, (client_name, min_impressions, max_ctr)).fetchall()
        for kw, imp, clicks, pos in rows:
            gaps.append({
                'keyword': kw,
                'impressions': imp,
                'clicks': clicks or 0,
                'avg_position': round(pos, 1) if pos else 0,
                'ctr': round(clicks / imp * 100, 2) if imp else 0,
                'source': 'gsc_gap',
            })
    except Exception as e:
        print(f"  GSC gap query error: {e}")
    return gaps


# ── Step 2: Keyword Clustering ─────────────────────────────────────────

def tokenize(text):
    """Simple word tokenizer."""
    return set(re.findall(r'[a-z]{2,}', text.lower()))

def jaccard_similarity(set_a, set_b):
    if not set_a or not set_b:
        return 0
    intersection = set_a & set_b
    union = set_a | set_b
    return len(intersection) / len(union)

def cluster_keywords(keywords, similarity_threshold=0.35):
    """
    Cluster keywords by word overlap (Jaccard similarity).
    Returns list of clusters, each with keywords + combined volume.
    """
    if not keywords:
        return []

    # Tokenize all keywords
    items = []
    for kw_data in keywords:
        kw = kw_data['keyword']
        tokens = tokenize(kw)
        items.append({'data': kw_data, 'tokens': tokens, 'assigned': False})

    clusters = []

    # Sort by volume desc — high volume keywords seed clusters
    items.sort(key=lambda x: -(x['data'].get('volume', 0) or x['data'].get('impressions', 0) or 0))

    for i, item in enumerate(items):
        if item['assigned']:
            continue

        # Start new cluster with this keyword as seed
        cluster = {
            'seed': item['data']['keyword'],
            'keywords': [item['data']],
            'tokens': set(item['tokens']),
        }
        item['assigned'] = True

        # Find similar unassigned keywords
        for j, other in enumerate(items):
            if other['assigned'] or i == j:
                continue
            sim = jaccard_similarity(item['tokens'], other['tokens'])
            if sim >= similarity_threshold:
                cluster['keywords'].append(other['data'])
                cluster['tokens'] |= other['tokens']
                other['assigned'] = True

        clusters.append(cluster)

    # Enrich clusters with metadata
    enriched = []
    for c in clusters:
        total_volume = sum(k.get('volume', 0) or k.get('impressions', 0) or 0 for k in c['keywords'])
        enriched.append({
            'seed_keyword': c['seed'],
            'keywords': [k['keyword'] for k in c['keywords']],
            'keyword_count': len(c['keywords']),
            'total_volume': total_volume,
            'avg_volume': round(total_volume / len(c['keywords'])) if c['keywords'] else 0,
            'keyword_data': c['keywords'],
            'common_words': list(c['tokens']),
        })

    # Sort by total volume
    enriched.sort(key=lambda x: -x['total_volume'])
    return enriched


# ── Step 3: Intent Classification ──────────────────────────────────────

COMMERCIAL_SIGNALS = [
    'service', 'company', 'contractor', 'cost', 'price', 'pricing', 'hire',
    'buy', 'near me', 'best', 'top', 'professional', 'quote', 'estimate',
    'affordable', 'cheap', 'repair', 'install', 'installation', 'removal',
    'attorney', 'lawyer', 'doctor', 'clinic', 'firm', 'agency',
]
INFORMATIONAL_SIGNALS = [
    'how to', 'what is', 'why', 'guide', 'tips', 'tutorial', 'diy',
    'difference between', 'vs', 'versus', 'signs of', 'symptoms',
    'causes', 'benefits', 'pros and cons', 'meaning', 'definition',
]
COMPARISON_SIGNALS = [
    'vs', 'versus', 'compared', 'comparison', 'better', 'or',
    'difference', 'which is',
]
LOCAL_SIGNALS = [
    'near me', 'in my area', 'local', 'nearby',
]

def classify_intent(keyword):
    """Classify keyword intent as commercial/informational/comparison/local."""
    kw = keyword.lower()

    # Check comparison first (most specific)
    if any(sig in kw for sig in COMPARISON_SIGNALS):
        return 'comparison'

    # Check local
    if any(sig in kw for sig in LOCAL_SIGNALS):
        return 'local_commercial'

    # Check informational
    if any(sig in kw for sig in INFORMATIONAL_SIGNALS):
        return 'informational'

    # Check commercial
    if any(sig in kw for sig in COMMERCIAL_SIGNALS):
        return 'commercial'

    # Default: if it has a location, it's likely commercial
    # Otherwise informational
    return 'commercial'  # conservative default for service businesses

def classify_cluster(cluster):
    """Classify an entire cluster by majority intent of its keywords."""
    intents = Counter()
    for kw in cluster['keywords']:
        intent = classify_intent(kw)
        intents[intent] += 1
    cluster['intent'] = intents.most_common(1)[0][0]
    cluster['intent_breakdown'] = dict(intents)
    return cluster


# ── Step 4: Competitor Structure Scraping ──────────────────────────────

def scrape_competitor_structure(competitor_domain, crawl_json_path=None):
    """
    Extract category/service page structure from a competitor.
    Uses existing crawl JSON if available, otherwise returns empty.
    For live scraping, use seo-crawler externally first.
    """
    pages = []
    if crawl_json_path and os.path.exists(crawl_json_path):
        with open(crawl_json_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        raw_pages = data.get('pages', data.get('results', data)) if isinstance(data, dict) else data
        for p in raw_pages:
            url = p.get('url', '')
            if extract_domain(url) == extract_domain(competitor_domain):
                pages.append({
                    'url': url,
                    'title': p.get('title', ''),
                    'h1': p.get('h1', ''),
                    'path': urlparse(url).path,
                    'depth': len([s for s in urlparse(url).path.split('/') if s]),
                })
    return pages

def extract_competitor_categories(competitor_pages):
    """Extract category structure from competitor pages by analyzing URL paths."""
    categories = defaultdict(list)
    for page in competitor_pages:
        path = page.get('path', '').strip('/')
        parts = path.split('/')
        if len(parts) >= 1:
            # First path segment = top-level category
            category = parts[0]
            if category and category not in ('blog', 'about', 'contact', 'privacy', 'terms',
                                              'sitemap', 'wp-content', 'wp-admin', 'tag', 'author'):
                categories[category].append({
                    'url': page['url'],
                    'title': page.get('title', ''),
                    'h1': page.get('h1', ''),
                    'subcategory': '/'.join(parts[1:]) if len(parts) > 1 else '',
                })
    return dict(categories)

def diff_competitor_categories(our_categories, competitor_categories, competitor_domain):
    """Find categories/pages competitors have that we don't."""
    our_slugs = set()
    for cat, pages in our_categories.items():
        our_slugs.add(cat.lower())
        for p in pages:
            subcat = p.get('subcategory', '')
            if subcat:
                our_slugs.add(f"{cat}/{subcat}".lower())

    gaps = []
    for cat, pages in competitor_categories.items():
        cat_lower = cat.lower()
        if cat_lower not in our_slugs:
            gaps.append({
                'type': 'missing_category',
                'category': cat,
                'competitor': competitor_domain,
                'competitor_pages': len(pages),
                'example_titles': [p['title'] for p in pages[:5]],
                'example_h1s': [p['h1'] for p in pages[:5] if p.get('h1')],
            })
        else:
            # Check for missing subcategories
            for p in pages:
                subcat = p.get('subcategory', '')
                if subcat:
                    full_path = f"{cat}/{subcat}".lower()
                    if full_path not in our_slugs:
                        gaps.append({
                            'type': 'missing_subcategory',
                            'category': cat,
                            'subcategory': subcat,
                            'competitor': competitor_domain,
                            'competitor_title': p.get('title', ''),
                            'competitor_h1': p.get('h1', ''),
                        })

    return gaps


# ── Step 5: New Page Recommendation Generator ─────────────────────────

def find_best_parent_page(cluster, existing_pages):
    """Find the best existing page to serve as parent hub for a new page."""
    cluster_tokens = set()
    for kw in cluster['keywords']:
        cluster_tokens |= tokenize(kw)

    best_page = None
    best_score = 0

    for page in existing_pages:
        h1 = page.get('h1', '') or ''
        title = page.get('title', '') or ''
        url = page.get('url', '')
        page_tokens = tokenize(f"{h1} {title} {url}")

        score = jaccard_similarity(cluster_tokens, page_tokens)
        if score > best_score:
            best_score = score
            best_page = url

    return best_page, round(best_score, 2)

def find_sibling_pages(cluster, existing_pages, max_siblings=5):
    """Find existing pages that should cross-link with the new page."""
    cluster_tokens = set()
    for kw in cluster['keywords']:
        cluster_tokens |= tokenize(kw)

    scored = []
    for page in existing_pages:
        h1 = page.get('h1', '') or ''
        title = page.get('title', '') or ''
        url = page.get('url', '')
        page_tokens = tokenize(f"{h1} {title}")

        score = jaccard_similarity(cluster_tokens, page_tokens)
        if score > 0.15:
            scored.append({'url': url, 'title': title or h1, 'similarity': round(score, 2)})

    scored.sort(key=lambda x: -x['similarity'])
    return scored[:max_siblings]

def generate_recommendations(clusters, existing_pages, site_domain, competitor_gaps=None):
    """Generate new page recommendations from clustered gaps."""
    recommendations = []

    for i, cluster in enumerate(clusters):
        if cluster['total_volume'] < 10 and cluster['keyword_count'] < 2:
            continue  # Skip tiny single-keyword low-volume clusters

        seed = cluster['seed_keyword']
        intent = cluster.get('intent', 'commercial')

        # Generate URL
        if intent == 'informational':
            url_prefix = '/blog/'
        else:
            url_prefix = '/services/'
        recommended_url = f"https://{site_domain}{url_prefix}{slugify(seed)}/"

        # Generate H1 (keyword-first, no brand)
        h1 = seed.title()

        # Find parent + siblings
        parent_url, parent_sim = find_best_parent_page(cluster, existing_pages)
        siblings = find_sibling_pages(cluster, existing_pages)

        # Word count target based on intent
        if intent == 'informational':
            word_target = '1500-2500'
        elif intent == 'comparison':
            word_target = '1200-2000'
        else:
            word_target = '800-1500'

        # Priority score: volume * keyword_count * intent_weight
        intent_weight = {'commercial': 1.5, 'local_commercial': 1.8, 'comparison': 1.2, 'informational': 0.8}
        priority_score = round(
            cluster['total_volume'] * math.log2(max(cluster['keyword_count'], 1) + 1) *
            intent_weight.get(intent, 1.0)
        )

        rec = {
            'rank': i + 1,
            'priority_score': priority_score,
            'recommended_url': recommended_url,
            'h1': h1,
            'intent': intent,
            'target_keywords': cluster['keywords'][:10],
            'keyword_count': cluster['keyword_count'],
            'total_search_volume': cluster['total_volume'],
            'avg_volume': cluster['avg_volume'],
            'word_count_target': word_target,
            'parent_hub': parent_url,
            'parent_similarity': parent_sim,
            'sibling_pages': siblings,
            'seed_keyword': seed,
        }
        recommendations.append(rec)

    # Add competitor-only gaps
    if competitor_gaps:
        for gap in competitor_gaps:
            if gap['type'] == 'missing_category':
                rec = {
                    'rank': len(recommendations) + 1,
                    'priority_score': gap.get('competitor_pages', 1) * 50,
                    'source': 'competitor_gap',
                    'recommended_url': f"https://{site_domain}/{slugify(gap['category'])}/",
                    'h1': gap['category'].replace('-', ' ').title(),
                    'intent': 'commercial',
                    'competitor': gap['competitor'],
                    'competitor_pages_in_category': gap['competitor_pages'],
                    'example_titles': gap.get('example_titles', []),
                    'target_keywords': [],
                    'keyword_count': 0,
                    'total_search_volume': 0,
                    'word_count_target': '800-1500',
                    'parent_hub': None,
                    'sibling_pages': [],
                }
                recommendations.append(rec)

    # Sort by priority score
    recommendations.sort(key=lambda x: -x.get('priority_score', 0))
    for i, rec in enumerate(recommendations):
        rec['rank'] = i + 1

    return recommendations


# ── Step 6: DB Storage ─────────────────────────────────────────────────

def store_recommendations(recommendations, campaign_id, db_path=DB_PATH):
    """Store recommendations in rankings.db."""
    db = sqlite3.connect(db_path)
    db.execute("""CREATE TABLE IF NOT EXISTS category_expansion_recs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        campaign_id INTEGER,
        rank INTEGER,
        priority_score INTEGER,
        recommended_url TEXT,
        h1 TEXT,
        intent TEXT,
        target_keywords TEXT,
        keyword_count INTEGER,
        total_search_volume INTEGER,
        word_count_target TEXT,
        parent_hub TEXT,
        sibling_pages TEXT,
        source TEXT DEFAULT 'keyword_gap',
        status TEXT DEFAULT 'recommended',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""")

    # Clear old recs for this campaign
    db.execute("DELETE FROM category_expansion_recs WHERE campaign_id=?", (campaign_id,))

    for rec in recommendations:
        db.execute("""INSERT INTO category_expansion_recs
            (campaign_id, rank, priority_score, recommended_url, h1, intent,
             target_keywords, keyword_count, total_search_volume, word_count_target,
             parent_hub, sibling_pages, source)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (campaign_id, rec['rank'], rec.get('priority_score', 0),
             rec['recommended_url'], rec['h1'], rec['intent'],
             json.dumps(rec.get('target_keywords', [])),
             rec.get('keyword_count', 0), rec.get('total_search_volume', 0),
             rec.get('word_count_target', ''), rec.get('parent_hub', ''),
             json.dumps(rec.get('sibling_pages', [])),
             rec.get('source', 'keyword_gap')))

    db.commit()
    print(f"\nStored {len(recommendations)} recommendations in DB (category_expansion_recs)")


# ── Main ───────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description='Category Expansion Engine')
    parser.add_argument('--campaign', type=int, required=True, help='AA campaign ID')
    parser.add_argument('--crawl', required=True, help='Path to OUR site crawl JSON')
    parser.add_argument('--mapping', help='Path to existing keyword mapping JSON')
    parser.add_argument('--competitors', help='Comma-separated competitor domains')
    parser.add_argument('--competitor-crawls', help='Comma-separated paths to competitor crawl JSONs')
    parser.add_argument('--gsc-client', help='GSC client name for gap keyword discovery')
    parser.add_argument('--similarity', type=float, default=0.35, help='Clustering similarity threshold')
    parser.add_argument('--output', help='Output JSON path')
    parser.add_argument('--db', default=DB_PATH, help='Path to rankings.db')
    parser.add_argument('--force', action='store_true', help='Override minimum crawl size check (NOT recommended)')
    args = parser.parse_args()

    site_domain = ''

    # Load our crawl
    print(f"Loading site crawl: {args.crawl}")
    with open(args.crawl, 'r', encoding='utf-8') as f:
        crawl_data = json.load(f)
    if isinstance(crawl_data, dict):
        our_pages = crawl_data.get('pages', crawl_data.get('results', []))
    else:
        our_pages = crawl_data
    print(f"  {len(our_pages)} pages")

    # FULL CRAWL GATE — require minimum page count to avoid false positives
    MIN_PAGES_FOR_EXPANSION = 100
    if len(our_pages) < MIN_PAGES_FOR_EXPANSION and not args.force:
        print(f"\n  *** CRAWL TOO SMALL ({len(our_pages)} pages) ***")
        print(f"  Category expansion requires a FULL site crawl (min {MIN_PAGES_FOR_EXPANSION} pages).")
        print(f"  A partial/scoped crawl will produce false positives — pages that")
        print(f"  exist on the site but weren't in the crawl will be flagged as gaps.")
        print(f"  ")
        print(f"  Run a full crawl first:")
        print(f"    python skills/seo-crawler/crawl.py <domain> --max-pages 0")
        print(f"  ")
        print(f"  Or use --force to override this check (NOT recommended).")
        return

    # Extract domain
    if our_pages:
        site_domain = extract_domain(our_pages[0].get('url', ''))
        print(f"  Domain: {site_domain}")

    # Step 1: Get unmapped keywords
    print(f"\n--- STEP 1: Gathering gap keywords ---")
    unmapped = get_unmapped_keywords(
        mapping_path=args.mapping,
        campaign_id=args.campaign,
        db_path=args.db
    )
    print(f"  {len(unmapped)} unmapped/not-ranking keywords from keyword mapper")

    # Add GSC gaps
    gsc_gaps = []
    if args.gsc_client:
        gsc_gaps = get_gsc_gap_keywords(args.gsc_client)
        print(f"  {len(gsc_gaps)} high-impression low-CTR keywords from GSC")
        # Merge (avoid duplicates)
        existing_kws = {k['keyword'].lower() for k in unmapped}
        for g in gsc_gaps:
            if g['keyword'].lower() not in existing_kws:
                unmapped.append({
                    'keyword': g['keyword'],
                    'volume': g['impressions'],  # Use impressions as volume proxy
                    'rank': 0,
                    'ranking_url': '',
                    'status': 'gsc_gap',
                })

    total_gaps = len(unmapped)
    print(f"  Total gap keywords: {total_gaps}")

    if total_gaps == 0:
        print("\nNo gap keywords found. Either keyword-page-mapper hasn't been run or all keywords are mapped.")
        return

    # Step 2: Cluster keywords
    print(f"\n--- STEP 2: Clustering keywords (threshold: {args.similarity}) ---")
    clusters = cluster_keywords(unmapped, similarity_threshold=args.similarity)
    print(f"  {len(clusters)} clusters formed")

    # Classify intent
    for c in clusters:
        classify_cluster(c)

    # Print top clusters
    print(f"\n  Top clusters by volume:")
    for c in clusters[:15]:
        kw_preview = ', '.join(c['keywords'][:3])
        if len(c['keywords']) > 3:
            kw_preview += f" +{len(c['keywords'])-3} more"
        print(f"    [{c['intent']:15s}] vol:{c['total_volume']:5d} ({c['keyword_count']} kws) | {kw_preview}")

    # Step 3: Competitor structure analysis
    competitor_gaps = []
    if args.competitors:
        print(f"\n--- STEP 3: Competitor structure analysis ---")
        our_categories = extract_competitor_categories([
            {'url': p.get('url', ''), 'title': p.get('title', ''), 'h1': p.get('h1', ''),
             'path': urlparse(p.get('url', '')).path,
             'depth': len([s for s in urlparse(p.get('url', '')).path.split('/') if s])}
            for p in our_pages
        ])
        print(f"  Our categories: {list(our_categories.keys())[:10]}")

        comp_domains = [d.strip() for d in args.competitors.split(',')]
        comp_crawl_paths = []
        if args.competitor_crawls:
            comp_crawl_paths = [p.strip() for p in args.competitor_crawls.split(',')]

        for i, comp_domain in enumerate(comp_domains):
            crawl_path = comp_crawl_paths[i] if i < len(comp_crawl_paths) else None
            if crawl_path:
                print(f"\n  Analyzing competitor: {comp_domain}")
                comp_pages = scrape_competitor_structure(comp_domain, crawl_path)
                comp_categories = extract_competitor_categories(comp_pages)
                print(f"    Categories: {list(comp_categories.keys())[:10]}")
                gaps = diff_competitor_categories(our_categories, comp_categories, comp_domain)
                competitor_gaps.extend(gaps)
                print(f"    Gaps found: {len(gaps)}")
            else:
                print(f"\n  Skipping {comp_domain} (no crawl JSON provided — run seo-crawler on it first)")

    # Step 4: Generate recommendations
    print(f"\n--- STEP 4: Generating new page recommendations ---")
    recommendations = generate_recommendations(
        clusters, our_pages, site_domain, competitor_gaps
    )
    print(f"  {len(recommendations)} page recommendations generated")

    # Print top recommendations
    print(f"\n{'='*70}")
    print(f"  TOP NEW PAGE RECOMMENDATIONS")
    print(f"{'='*70}")
    for rec in recommendations[:20]:
        source = rec.get('source', 'keyword_gap')
        print(f"\n  #{rec['rank']} [Priority: {rec.get('priority_score', 0)}] [{rec['intent']}]")
        print(f"    URL: {rec['recommended_url']}")
        print(f"    H1:  {rec['h1']}")
        if rec.get('target_keywords'):
            print(f"    Keywords ({rec['keyword_count']}): {', '.join(rec['target_keywords'][:5])}")
        print(f"    Volume: {rec.get('total_search_volume', 0)} | Words: {rec.get('word_count_target', 'N/A')}")
        if rec.get('parent_hub'):
            print(f"    Parent hub: {rec['parent_hub']}")
        if rec.get('sibling_pages'):
            print(f"    Siblings: {len(rec['sibling_pages'])} pages")
        if source == 'competitor_gap':
            print(f"    Source: Competitor gap ({rec.get('competitor', '')})")

    # Intent summary
    intent_counts = Counter(r['intent'] for r in recommendations)
    print(f"\n  Intent breakdown:")
    for intent, count in intent_counts.most_common():
        print(f"    {intent}: {count} pages")

    # Save output
    output_path = args.output or f"clients/{args.campaign}-category-expansion-{datetime.now().strftime('%Y-%m-%d')}.json"
    output_data = {
        'campaign_id': args.campaign,
        'site_domain': site_domain,
        'generated_at': datetime.now().isoformat(),
        'stats': {
            'total_gap_keywords': total_gaps,
            'clusters_formed': len(clusters),
            'recommendations': len(recommendations),
            'intent_breakdown': dict(intent_counts),
        },
        'recommendations': recommendations,
        'clusters': clusters[:50],  # Top 50 clusters for reference
    }
    os.makedirs(os.path.dirname(output_path) or '.', exist_ok=True)
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(output_data, f, indent=2, ensure_ascii=False)
    print(f"\nSaved to {output_path}")

    # Store in DB
    store_recommendations(recommendations, args.campaign, args.db)

    print(f"\nDone! Run implementation guide generator to turn these into work orders.")


if __name__ == '__main__':
    main()
