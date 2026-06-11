"""
Score pages for semantic triple usage.
Usage: python semantic_score.py <crawl_json> <brand_name> <location> --service-terms "term1,term2,term3" [--output scores.json] [--db-store] [--audit-id N] [--campaign-id N]

Client-agnostic. Works for any brand/service/location combination.

Scoring rubric (0-80):
- H1 Triple (15): service + location + keyword alignment in H1
- H2 Structure (20): topical H2s with service terms, diversity, proper length
- Body Content Triples (25): Brand+Service+Location patterns, answer-first, brand in opening
- Entity Associations (20): brand-service-location connections in content + schema

Grade scale: A (70+), B (55-69), C (40-54), D (25-39), F (<25)
"""
import json, sys, io, re, argparse, sqlite3
from collections import defaultdict

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace', line_buffering=True)

# Default boilerplate H2 patterns (CTAs, forms, nav)
BOILERPLATE_H2 = [
    'request information', 'call now', 'call today', 'contact us', 'contact',
    'get started', 'get a quote', 'free consultation', 'schedule', 'submit',
    'meet the team', 'meet the partners', 'our offices', 'our locations',
]


def extract_location(url, h1s, default_location):
    """Extract page-specific location from URL or H1, falling back to default."""
    # Try URL patterns: /city-service/ or /city-county-service/
    patterns = [
        r'/([a-z]+-[a-z]+(?:-[a-z]+)?)-(?:commercial-)?(?:collection|debt|attorney|lawyer)',
        r'/([a-z]+-[a-z]+(?:-[a-z]+)?)-county',
        r'/([a-z]+)-(?:commercial-)?(?:collection|debt|attorney|lawyer)',
    ]
    for pat in patterns:
        m = re.search(pat, url.lower())
        if m:
            loc = m.group(1).replace('-', ' ').title()
            # Clean up common suffixes
            for suffix in [' Commercial', ' Debt', ' Collection']:
                loc = loc.replace(suffix, '')
            if len(loc) > 3:
                return loc
    
    # Try H1
    for h1 in h1s:
        # Look for capitalized multi-word locations
        loc_match = re.search(r'((?:[A-Z][a-z]+\s?){1,3})(?:\s+(?:Collection|Debt|Attorney|Lawyer))', h1)
        if loc_match:
            return loc_match.group(1).strip()
    
    return default_location


def score_h1(h1s, location, service_terms, keywords, brand):
    """Score H1 for semantic triple quality (0-15)."""
    if not h1s:
        return 0, ["NO H1 TAG — critical SEO issue"]
    
    h1 = h1s[0]
    h1_lower = h1.lower()
    score = 0
    issues = []
    
    # Service term present? (5 pts)
    has_service = any(t in h1_lower for t in service_terms)
    if has_service:
        score += 5
    else:
        issues.append(f"H1 missing service term ({', '.join(service_terms[:3])})")
    
    # Location present? (5 pts)
    if location and location.lower() in h1_lower:
        score += 5
    elif location:
        issues.append(f"H1 missing location ({location})")
    
    # Keyword alignment — does H1 match a tracked keyword? (3 pts)
    if keywords:
        kw_in_h1 = any(kw.lower() in h1_lower for kw in keywords[:5])
        if kw_in_h1:
            score += 3
        else:
            issues.append("H1 doesn't match any top tracked keyword")
    else:
        score += 1  # No keywords to check
    
    # Length check — penalize too long (>10 words)
    word_count = len(h1.split())
    if word_count > 10:
        score -= 2
        issues.append(f"H1 too long ({word_count} words, target 4-8)")
    
    # Brand in H1 — note for competitor comparison (not always bad, but flag it)
    if brand.lower() in h1_lower:
        issues.append("H1 contains brand (competitor pattern: brand in body, not H1)")
    
    return max(min(score, 15), 0), issues


def score_h2s(h2s, location, service_terms, keywords):
    """Score H2 structure for topical coverage and entity alignment (0-20)."""
    if not h2s:
        return 0, ["NO H2 TAGS — no content hierarchy for search engines"]
    
    score = 0
    issues = []
    
    # Filter boilerplate
    content_h2s = [h2 for h2 in h2s if not any(b in h2.lower() for b in BOILERPLATE_H2)]
    
    if not content_h2s:
        return 2, ["All H2s are boilerplate (CTAs/forms) — no topical headings"]
    
    # Count of meaningful H2s (5 pts)
    if len(content_h2s) >= 4:
        score += 5
    elif len(content_h2s) >= 2:
        score += 3
    else:
        score += 1
        issues.append(f"Only {len(content_h2s)} content H2(s) — need 3-4+ for proper structure")
    
    # Service terms in H2s (5 pts)
    service_h2s = sum(1 for h2 in content_h2s if any(t in h2.lower() for t in service_terms))
    if service_h2s >= 2:
        score += 5
    elif service_h2s >= 1:
        score += 3
    else:
        issues.append("H2s don't contain service terms — generic headings")
    
    # Location in H2s (3 pts)
    if location:
        loc_h2s = sum(1 for h2 in content_h2s if location.lower() in h2.lower())
        if loc_h2s >= 1:
            score += 3
        else:
            issues.append(f"No H2 mentions location ({location})")
    
    # H2 length quality (3 pts)
    long_h2s = sum(1 for h2 in content_h2s if len(h2.split()) > 12)
    if long_h2s == 0:
        score += 3
    else:
        issues.append(f"{long_h2s} H2(s) too long (>12 words) — aim for 4-8 words")
    
    # Topical diversity (4 pts)
    topic_signals = {
        'process': ['process', 'how', 'step', 'what happens'],
        'types': ['type', 'kind', 'handle', 'include', 'areas'],
        'why_us': ['why', 'experience', 'choose', 'trust', 'advantage'],
        'faq': ['faq', 'question', 'asked'],
        'cost': ['cost', 'fee', 'pricing', 'pay'],
        'local': ['city', 'county', 'area', 'region'] + ([location.lower()] if location else []),
    }
    found_topics = set()
    for h2 in content_h2s:
        h2_lower = h2.lower()
        for topic, signals in topic_signals.items():
            if any(s in h2_lower for s in signals):
                found_topics.add(topic)
    
    if len(found_topics) >= 3:
        score += 4
    elif len(found_topics) >= 2:
        score += 2
    else:
        issues.append("H2s lack topical diversity — cover process, types, why-us, FAQ")
    
    return min(score, 20), issues


def score_section_triples(sections, service_terms, brand, location):
    """Score content under each H2 for semantic triple presence (0-5 bonus).
    
    Checks that EVERY H2 section has at least one semantic triple in its body content.
    Returns score, issues list, and per-section detail.
    """
    if not sections:
        return 0, ["NO_SECTION_DATA — HTML may need rebuild or crawl didn't capture sections"], []
    
    brand_lower = brand.lower()
    brand_short = brand.split()[0].lower() if brand else ''
    action_verbs = r'(?:provides|offers|specializes|handles|represents|serves|delivers|recovers|collects|enforces|helps|assists|supports)'
    
    section_details = []
    sections_with_triples = 0
    sections_checked = 0
    issues = []
    
    for section in sections:
        h2 = section.get('h2', '')
        paras = section.get('paragraphs', [])
        section_text = ' '.join(paras).lower()
        word_count = len(section_text.split())
        
        # Skip boilerplate sections
        if any(b in h2.lower() for b in BOILERPLATE_H2):
            section_details.append({
                'h2': h2, 'status': 'SKIPPED_BOILERPLATE', 'has_triple': False,
                'word_count': word_count
            })
            continue
        
        if word_count < 20:
            section_details.append({
                'h2': h2, 'status': 'EMPTY_CTA_SECTION', 'has_triple': False,
                'word_count': word_count
            })
            if word_count > 0:
                issues.append(f"EMPTY_CTA_SECTION: H2 \"{h2[:40]}\" has only {word_count} words under it")
            continue
        
        sections_checked += 1
        
        # Check for semantic triples in section content
        triple_found = False
        
        # Pattern 1: Brand + action verb
        if re.search(rf'{re.escape(brand_lower)}\s+{action_verbs}', section_text):
            triple_found = True
        elif brand_short and re.search(rf'{re.escape(brand_short)}\s+{action_verbs}', section_text):
            triple_found = True
        # Pattern 2: Our/the firm/team + action verb
        elif re.search(rf'(?:our|the)\s+(?:firm|attorneys|lawyers|team|practice)\s+{action_verbs}', section_text):
            triple_found = True
        # Pattern 3: We + action verb + service term
        elif any(re.search(rf'we\s+{action_verbs}\s+\w*\s*{re.escape(t)}', section_text) for t in service_terms):
            triple_found = True
        
        # Check topic match — does content match the heading?
        h2_lower = h2.lower()
        h2_terms = set(re.findall(r'[a-z]{3,}', h2_lower))
        content_terms = set(re.findall(r'[a-z]{3,}', section_text[:500]))
        overlap = h2_terms & content_terms
        topic_match = len(overlap) >= max(1, len(h2_terms) // 3)
        
        # Check for generic content (>300 words, no brand/service/location)
        is_generic = (word_count > 300 and 
                      brand_lower not in section_text and 
                      (not brand_short or brand_short not in section_text) and
                      not any(t in section_text for t in service_terms))
        
        status = 'HAS_TRIPLE' if triple_found else 'MISSING_SECTION_TRIPLE'
        if not topic_match:
            status = 'TOPIC_MISMATCH'
        if is_generic:
            status = 'GENERIC_CONTENT'
        
        if triple_found:
            sections_with_triples += 1
        
        section_details.append({
            'h2': h2, 'status': status, 'has_triple': triple_found,
            'word_count': word_count, 'topic_match': topic_match
        })
        
        if not triple_found:
            issues.append(f"MISSING_SECTION_TRIPLE: \"{h2[:40]}\" ({word_count} words, no Brand+action+service)")
        if not topic_match:
            issues.append(f"TOPIC_MISMATCH: \"{h2[:40]}\" content doesn't match heading")
        if is_generic:
            issues.append(f"GENERIC_CONTENT: \"{h2[:40]}\" has {word_count} words but no brand/service/location")
    
    # Score: 5 pts based on triple coverage
    if sections_checked == 0:
        score = 0
    elif sections_with_triples / sections_checked >= 0.75:
        score = 5
    elif sections_with_triples / sections_checked >= 0.50:
        score = 3
    else:
        score = 0
        coverage_pct = int(100 * sections_with_triples / sections_checked) if sections_checked else 0
        issues.append(f"Low section triple coverage: {sections_with_triples}/{sections_checked} ({coverage_pct}%)")
    
    return score, issues, section_details


def score_body(paragraphs, location, service_terms, brand):
    """Score body content for semantic triple usage (0-25)."""
    if not paragraphs:
        return 0, ["NO BODY CONTENT extracted"]
    
    all_text = ' '.join(paragraphs).lower()
    brand_lower = brand.lower()
    brand_short = brand.split()[0].lower() if brand else ''
    score = 0
    issues = []
    
    # Brand entity mentioned in body? (5 pts)
    brand_count = all_text.count(brand_lower)
    if brand_short and brand_short != brand_lower:
        brand_count += all_text.count(brand_short)
    
    if brand_count >= 3:
        score += 5
    elif brand_count >= 1:
        score += 3
    else:
        issues.append("Brand entity not mentioned in body content")
    
    # Brand in first paragraph? (3 pts) — competitor best practice
    first_para = paragraphs[0].lower() if paragraphs else ''
    if brand_lower in first_para or (brand_short and brand_short in first_para):
        score += 3
    else:
        issues.append("Brand not in opening paragraph (best practice: brand in first sentence)")
    
    # Semantic triple patterns: Brand + action verb + service context (5 pts)
    action_verbs = 'provides|offers|specializes|handles|represents|serves|delivers|recovers|collects|enforces'
    triple_patterns = [
        rf'{re.escape(brand_lower)}.*(?:{action_verbs})',
        rf'{re.escape(brand_short)}.*(?:{action_verbs})' if brand_short else r'NOMATCH',
        rf'(?:our|the)\s+(?:firm|attorneys|lawyers|team).*(?:{action_verbs})',
    ]
    triple_count = sum(len(re.findall(p, all_text)) for p in triple_patterns)
    
    if triple_count >= 3:
        score += 5
    elif triple_count >= 1:
        score += 3
    else:
        issues.append(f"No semantic triples found ({brand} + action verb + service)")
    
    # Location mentioned in body? (4 pts)
    if location:
        loc_count = all_text.count(location.lower())
        if loc_count >= 5:
            score += 4
        elif loc_count >= 2:
            score += 2
        else:
            issues.append(f"Location ({location}) barely mentioned ({loc_count}x)")
    
    # Answer-first phrasing — do paragraphs lead with info? (4 pts)
    answer_starts = 0
    for para in paragraphs[:5]:
        p = para.lower().strip()
        if any(p.startswith(s) for s in [brand_lower, brand_short, 'our ', 'we ', 'the firm']):
            answer_starts += 1
        elif any(t in p[:60] for t in service_terms):
            answer_starts += 1
    
    if answer_starts >= 3:
        score += 4
    elif answer_starts >= 1:
        score += 2
    else:
        issues.append("Content buries the lede — doesn't lead with answers")
    
    # Category positioning language (4 pts)
    positioning_terms = ['leading', 'premier', 'top', 'experienced', 'trusted', 'recognized',
                         'established', 'reputable', 'award-winning', 'dedicated']
    has_positioning = any(t in all_text for t in positioning_terms)
    if has_positioning:
        score += 4
    else:
        issues.append("No category positioning language (leading/experienced/trusted)")
    
    return min(score, 25), issues


def score_entities(page, location, service_terms, brand):
    """Score entity associations: brand connected to service + location (0-20)."""
    all_text = ' '.join(page.get('paragraphs', [])).lower()
    schema = page.get('json_ld', [])
    brand_lower = brand.lower()
    brand_short = brand.split()[0].lower() if brand else ''
    score = 0
    issues = []
    
    # Schema has brand entity? (5 pts)
    schema_str = json.dumps(schema).lower()
    if brand_lower in schema_str or (brand_short and brand_short in schema_str):
        score += 5
    else:
        issues.append("Brand not in schema markup")
    
    # Schema has location? (3 pts)
    if location and location.lower() in schema_str:
        score += 3
    elif 'postaladdress' in schema_str:
        score += 2
    else:
        issues.append("Location not connected in schema")
    
    # Schema has service type? (4 pts)
    if any(t in schema_str for t in service_terms + ['service', 'provider']):
        score += 4
    else:
        issues.append("Service type not in schema")
    
    # Content connects brand + service + location in same sentence? (5 pts)
    sentences = re.split(r'[.!?]+', all_text)
    connected = 0
    for sent in sentences:
        has_brand = brand_lower in sent or brand_short in sent or 'our firm' in sent or 'our attorney' in sent
        has_service = any(t in sent for t in service_terms)
        has_location = location and location.lower() in sent if location else False
        if has_brand and has_service and has_location:
            connected += 1
    
    if connected >= 2:
        score += 5
    elif connected >= 1:
        score += 3
    else:
        issues.append("No sentence connects brand + service + location together")
    
    # AI-extractable: brand in first 500 chars with entity statement? (3 pts)
    if connected >= 1 and (brand_lower in all_text[:500] or brand_short in all_text[:500]):
        score += 3
    
    return min(score, 20), issues


def generate_rewrites(page, location, service_terms, keywords, brand, scores):
    """Generate specific rewrite recommendations for headings and opening paragraph."""
    rewrites = []
    h1s = page.get('h1s', [])
    h2s = page.get('h2s', [])
    paragraphs = page.get('paragraphs', [])
    
    # Primary service term for suggestions
    primary_service = service_terms[0] if service_terms else 'service'
    
    # H1 rewrite
    if not h1s:
        if location:
            rewrites.append({
                'type': 'H1',
                'current': 'MISSING',
                'suggested': f"{location} {primary_service.title()} | {brand}",
                'reason': 'No H1 tag exists — add keyword-first H1 with location'
            })
    elif scores['h1'] < 12:
        h1 = h1s[0]
        if location and keywords:
            # Use top keyword as basis
            best_kw = keywords[0].title()
            suggested = f"{location} {best_kw}" if location.lower() not in keywords[0].lower() else best_kw
            rewrites.append({
                'type': 'H1',
                'current': h1,
                'suggested': suggested,
                'reason': 'Keyword-first H1 with location (matches top competitor pattern)'
            })
    
    # H2 rewrites for weak headings
    content_h2s = [(i, h2) for i, h2 in enumerate(h2s) 
                   if not any(b in h2.lower() for b in BOILERPLATE_H2)]
    
    for i, h2 in content_h2s:
        words = len(h2.split())
        h2_lower = h2.lower()
        has_service = any(t in h2_lower for t in service_terms)
        
        if words > 12:
            shorter = h2.split(',')[0] if ',' in h2 else ' '.join(h2.split()[:8])
            rewrites.append({
                'type': f'H2[{i}]',
                'current': h2,
                'suggested': shorter,
                'reason': f'H2 too long ({words} words) — shorten to 6-8 words'
            })
        elif not has_service:
            rewrites.append({
                'type': f'H2[{i}]',
                'current': h2,
                'suggested': f'{h2} for {primary_service.title()}' if len(h2.split()) < 8 else h2,
                'reason': 'H2 is generic — add service context'
            })
    
    # Opening paragraph rewrite
    if paragraphs:
        first = paragraphs[0]
        brand_lower = brand.lower()
        brand_short = brand.split()[0].lower()
        if brand_lower not in first.lower() and brand_short not in first.lower():
            loc_str = f' in {location}' if location else ''
            rewrites.append({
                'type': 'Opening paragraph',
                'current': first[:150] + '...',
                'suggested': f'{brand} provides {primary_service}{loc_str}. [Rest of existing content]',
                'reason': 'Brand entity should appear in first sentence (competitor best practice)'
            })
    
    return rewrites


def score_page(page, brand, default_location, service_terms, keywords_by_url=None):
    """Score a single page across all semantic dimensions."""
    url = page.get('url', '')
    h1s = page.get('h1s', [])
    keywords = keywords_by_url.get(url, []) if keywords_by_url else []
    
    # Extract page-specific location
    location = extract_location(url, h1s, default_location)
    
    # Score each dimension
    h1_score, h1_issues = score_h1(h1s, location, service_terms, keywords, brand)
    h2_score, h2_issues = score_h2s(page.get('h2s', []), location, service_terms, keywords)
    body_score, body_issues = score_body(page.get('paragraphs', []), location, service_terms, brand)
    entity_score, entity_issues = score_entities(page, location, service_terms, brand)
    
    # Per-section triple check: content under each H2 must have semantic triples
    # Build sections from crawl data (h2 + paragraphs under it)
    sections = page.get('sections', [])
    if not sections and page.get('h2s') and page.get('paragraphs'):
        # Reconstruct sections from flat data if crawler didn't provide structured sections
        # This is a best-effort reconstruction — assign paragraphs to the last-seen H2
        h2s = page.get('h2s', [])
        all_paras = page.get('paragraphs', [])
        if h2s and all_paras:
            # Simple heuristic: split paragraphs roughly evenly across H2s
            # (accurate section-level mapping requires DOM-order crawl data)
            paras_per_h2 = max(1, len(all_paras) // max(len(h2s), 1))
            sections = []
            for i, h2 in enumerate(h2s):
                start = i * paras_per_h2
                end = start + paras_per_h2 if i < len(h2s) - 1 else len(all_paras)
                sections.append({'h2': h2, 'paragraphs': all_paras[start:end]})
    
    section_score, section_issues, section_details = score_section_triples(
        sections, service_terms, brand, location)
    
    # Total now includes section triple bonus (max 85 instead of 80)
    total = h1_score + h2_score + body_score + entity_score + section_score
    grade = 'A' if total >= 70 else 'B' if total >= 55 else 'C' if total >= 40 else 'D' if total >= 25 else 'F'
    
    scores_dict = {
        'h1': h1_score,
        'h2': h2_score,
        'body': body_score,
        'entity': entity_score,
        'section_triples': section_score,
    }
    
    # Generate rewrites
    rewrites = generate_rewrites(page, location, service_terms, keywords, brand, scores_dict)
    
    # Add section-level rewrites for sections missing triples
    primary_service = service_terms[0] if service_terms else 'service'
    for sd in section_details:
        if sd['status'] == 'MISSING_SECTION_TRIPLE' and sd['word_count'] > 50:
            loc_str = f' in {location}' if location else ''
            rewrites.append({
                'type': f'Section body under "{sd["h2"][:40]}"',
                'current': f'[{sd["word_count"]} words with no semantic triple]',
                'suggested': f'Add: "{brand} [action verb] [specific service]{loc_str}" within this section',
                'reason': f'Section has {sd["word_count"]} words but no Brand+action+service triple'
            })
        elif sd['status'] == 'GENERIC_CONTENT':
            rewrites.append({
                'type': f'Section body under "{sd["h2"][:40]}"',
                'current': f'[{sd["word_count"]} words, no brand/service/location mentions]',
                'suggested': f'Add brand entity ({brand}) and service terms throughout this section',
                'reason': 'Generic content — no entity connections'
            })
    
    all_issues = h1_issues + h2_issues + body_issues + entity_issues + section_issues
    
    return {
        'url': url,
        'location': location,
        'keyword_count': len(keywords),
        'word_count': page.get('word_count', 0),
        'h1': h1s[0] if h1s else '',
        'h2_count': len(page.get('h2s', [])),
        'scores': scores_dict,
        'total': total,
        'grade': grade,
        'issues': all_issues,
        'rewrites': rewrites,
        'section_details': section_details,
    }


def infer_service_terms_from_keywords(keywords_by_url, brand=''):
    stopwords = {
        'the', 'and', 'for', 'with', 'from', 'that', 'this', 'your', 'you', 'law', 'lawyer',
        'attorney', 'firm', 'group', 'legal', 'services', 'best', 'near', 'california'
    }
    for token in re.findall(r'[a-z]+', (brand or '').lower()):
        stopwords.add(token)

    counts = defaultdict(int)
    for phrases in keywords_by_url.values():
        for phrase in phrases:
            for token in re.findall(r'[a-z]{4,}', (phrase or '').lower()):
                if token in stopwords:
                    continue
                counts[token] += 1

    return [token for token, _count in sorted(counts.items(), key=lambda x: (-x[1], x[0]))[:8]]


def main():
    parser = argparse.ArgumentParser(description='Score pages for semantic triple usage (client-agnostic)')
    parser.add_argument('crawl_json', help='Crawl JSON file')
    parser.add_argument('brand', help='Brand name (e.g., "Greenbaum Law Group")')
    parser.add_argument('location', nargs='?', default='', help='Default location (e.g., "California")')
    parser.add_argument('--service-terms', default='', 
                        help='Comma-separated service terms (e.g., "collection,debt,attorney,judgment,enforcement,lawyer")')
    parser.add_argument('--output', '-o', default='semantic-scores.json', help='Output JSON file')
    parser.add_argument('--db-store', action='store_true', help='Store recommendations in rankings.db')
    parser.add_argument('--audit-id', type=int, help='Audit ID for DB storage')
    parser.add_argument('--campaign-id', type=int, help='Campaign ID for DB storage')
    parser.add_argument('--db-path', default='data/rankings.db', help='Path to rankings.db')
    parser.add_argument('--keyword-map-campaign', type=int, help='Campaign ID to load keyword-page mappings from DB')
    args = parser.parse_args()
    
    service_terms = [t.strip().lower() for t in args.service_terms.split(',') if t.strip()]
    default_location = (args.location or '').strip() or 'local area'

    # Load crawl data
    with open(args.crawl_json, 'r', encoding='utf-8') as f:
        data = json.load(f)
    pages = data.get('pages', data if isinstance(data, list) else [])
    
    # Load keyword-page mappings if campaign specified
    keywords_by_url = defaultdict(list)
    if args.keyword_map_campaign:
        conn = sqlite3.connect(args.db_path)
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute('SELECT target_url, keyword_phrase FROM keyword_page_map WHERE campaign_id=?',
                    (args.keyword_map_campaign,))
        for r in cur.fetchall():
            keywords_by_url[r['target_url']].append(r['keyword_phrase'])
        conn.close()
        print(f"Loaded keyword mappings: {sum(len(v) for v in keywords_by_url.values())} keywords across {len(keywords_by_url)} pages")

    if not service_terms:
        service_terms = infer_service_terms_from_keywords(keywords_by_url, args.brand)
        if service_terms:
            print(f"Inferred service terms from keyword mappings: {service_terms}")
        else:
            print("Warning: no service terms provided or inferred, continuing with empty service-term set")
    
    # Filter to content pages only
    skip_patterns = ['/category/', '/author/', '/tag/', '/page/', '/wp-admin/', 'wp-json', '/feed']
    content_pages = [p for p in pages 
                     if p.get('is_html', True) 
                     and p.get('word_count', 0) >= 200
                     and not any(s in p.get('url', '') for s in skip_patterns)]
    
    print(f"\nScoring {len(content_pages)} content pages (of {len(pages)} total)")
    print(f"Brand: {args.brand}")
    print(f"Default location: {default_location}")
    print(f"Service terms: {service_terms}")
    
    # Score all pages
    results = [score_page(p, args.brand, default_location, service_terms, keywords_by_url) 
               for p in content_pages]
    results.sort(key=lambda x: x['total'])
    
    # Print results
    print(f"\n{'='*80}")
    print(f"SEMANTIC CONTENT AUDIT RESULTS")
    print(f"{'='*80}")
    
    # Grade distribution
    grades = defaultdict(int)
    for r in results:
        grades[r['grade']] += 1
    
    avg = sum(r['total'] for r in results) / len(results) if results else 0
    print(f"\n  Pages scored: {len(results)}")
    print(f"  Average score: {avg:.1f}/85")
    print(f"  A (70+): {grades['A']} | B (55-69): {grades['B']} | C (40-54): {grades['C']} | D (25-39): {grades['D']} | F (<25): {grades['F']}")
    
    # Section triple coverage summary
    total_sections_checked = 0
    total_sections_with_triples = 0
    for r in results:
        for sd in r.get('section_details', []):
            if sd['status'] not in ('SKIPPED_BOILERPLATE', 'EMPTY_CTA_SECTION'):
                total_sections_checked += 1
                if sd.get('has_triple'):
                    total_sections_with_triples += 1
    if total_sections_checked > 0:
        pct = int(100 * total_sections_with_triples / total_sections_checked)
        print(f"\n  SECTION TRIPLE COVERAGE: {total_sections_with_triples}/{total_sections_checked} sections ({pct}%) have semantic triples in body content")
    
    # Worst pages
    print(f"\n  WORST 15 PAGES:")
    for r in results[:15]:
        s = r['scores']
        sec_str = f" Sec={s.get('section_triples', 0)}/5" if 'section_triples' in s else ""
        print(f"    [{r['grade']}] {r['total']}/85 | H1={s['h1']}/15 H2={s['h2']}/20 Body={s['body']}/25 Entity={s['entity']}/20{sec_str} | {r['url']}")
        if r['issues']:
            print(f"      Issues: {'; '.join(r['issues'][:3])}")
    
    # Tracked keyword pages
    kw_pages = [r for r in results if r['keyword_count'] > 0]
    if kw_pages:
        kw_pages.sort(key=lambda x: x['total'])
        print(f"\n  TRACKED KEYWORD PAGES:")
        for r in kw_pages:
            s = r['scores']
            print(f"    [{r['grade']}] {r['total']}/80 | {r['keyword_count']} KWs | {r['url']}")
            for rw in r['rewrites'][:2]:
                print(f"      {rw['type']}: \"{rw['current'][:50]}\" -> \"{rw['suggested'][:50]}\"")
    
    # Common issues
    issue_counts = defaultdict(int)
    for r in results:
        for iss in r['issues']:
            issue_counts[iss[:80]] += 1
    print(f"\n  TOP ISSUES:")
    for iss, count in sorted(issue_counts.items(), key=lambda x: -x[1])[:8]:
        print(f"    [{count}/{len(results)}] {iss}")
    
    # Save JSON
    with open(args.output, 'w', encoding='utf-8') as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    print(f"\n  Saved: {args.output}")
    
    # DISABLED (March 25, 2026): Semantic tool no longer generates individual recommendations.
    # Scores are written to qrg_scores table. Content recommendations come from the synthesis pass
    # (tools/audit_synthesis.py) which merges findings from ALL tools into unified recs.
    # See: docs/tool-output-classification.md — Tool #21 classified as "Diagnostic → Feeds Rewrites"
    if args.db_store and args.audit_id and args.campaign_id:
        print("  NOTE: Recommendation generation disabled. Scores stored in qrg_scores table.")
        print("  Content recs will be generated by synthesis pass (tools/audit_synthesis.py)")
    
    print(f"\n{'='*80}")
    print(f"DONE")
    print(f"{'='*80}")


if __name__ == '__main__':
    main()
