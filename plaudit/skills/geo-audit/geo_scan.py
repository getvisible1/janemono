"""
GEO Audit Scanner v2.0
======================
Scans crawl data for Generative Engine Optimization readiness.
Produces per-page GEO scores (0-100) and site-wide recommendations.

Based on:
- Princeton GEO study (arxiv.org/pdf/2311.09735) — citation/quote/stats +28-40%
- IJIRT GEO Framework (2024) — 7-dimension scoring model
- Zero LLM tokens — pure Python analysis

Usage:
    python skills/geo-audit/geo_scan.py --crawl <file_or_dir> --domain example.com [--output <json>] [--top N]

Scoring Dimensions (0-100 total):
1. Evidence & Citations (20 pts) — inline citations, verifiable stats, quotations
2. Entity Clarity & Topical Authority (20 pts) — brand mentions, expert names, topic clusters
3. Structured Data & Schema (15 pts) — FAQPage, Person, Organization, BreadcrumbList
4. Conversational & Answer-First (15 pts) — direct answers, question H2s, FAQ
5. Fluency & Readability (10 pts) — Flesch-Kincaid 8-12 grade level
6. AI Crawler Access & Attribution (10 pts) — robots.txt, llms.txt, canonical
7. Trust & Author Metadata (10 pts) — author bylines, credentials, dates, HTTPS

Negative Signals:
- Keyword stuffing (-5pts)
- AI bots blocked (-5pts)
- No author on YMYL (-3pts)
"""

import json
import sys
import os
import re
import argparse
import sqlite3
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse
from collections import Counter

# Try textstat for readability scoring
try:
    import textstat
    TEXTSTAT_AVAILABLE = True
except ImportError:
    TEXTSTAT_AVAILABLE = False
    print("textstat not available - using manual readability calculation", flush=True)

# ============================================================
# DATA LOADING
# ============================================================

def load_pages_from_file(crawl_file):
    """Load pages from single JSON file."""
    pages = []
    try:
        with open(crawl_file, "r", encoding="utf-8") as fh:
            data = json.load(fh)
            if isinstance(data, list):
                pages.extend(data)
            elif isinstance(data, dict):
                if "pages" in data:
                    pages.extend(data["pages"])
                elif "url" in data:  # Single page format
                    pages.append(data)
    except (json.JSONDecodeError, UnicodeDecodeError, FileNotFoundError) as e:
        print(f"Error loading {crawl_file}: {e}", flush=True)
    return pages


def load_pages_from_dir(crawl_dir):
    """Load pages from directory of JSON files."""
    pages = []
    crawl_path = Path(crawl_dir)
    for f in crawl_path.glob("*.json"):
        if f.name.startswith("_"):
            continue
        pages.extend(load_pages_from_file(f))
    return pages


def load_pages(crawl_input):
    """Load pages from file or directory."""
    if os.path.isfile(crawl_input):
        return load_pages_from_file(crawl_input)
    elif os.path.isdir(crawl_input):
        return load_pages_from_dir(crawl_input)
    else:
        print(f"Invalid crawl input: {crawl_input}", flush=True)
        return []


def fetch_robots_txt(domain):
    """Try to load robots.txt from domain."""
    try:
        import requests
        resp = requests.get(f"https://{domain}/robots.txt", timeout=10,
                          verify=False, headers={"User-Agent": "Mozilla/5.0"})
        if resp.status_code == 200:
            return resp.text
    except Exception as e:
        print(f"Could not fetch robots.txt: {e}", flush=True)
    return ""


def fetch_llms_txt(domain):
    """Check if llms.txt exists."""
    try:
        import requests
        resp = requests.get(f"https://{domain}/llms.txt", timeout=10,
                          verify=False, headers={"User-Agent": "Mozilla/5.0"})
        if resp.status_code == 200:
            return resp.text
    except Exception as e:
        pass
    return ""


# ============================================================
# DIMENSION 1: EVIDENCE & CITATIONS (20 points)
# ============================================================

def count_citations_and_evidence(page):
    """
    Count inline citations, verifiable statistics, and quotations.
    Scoring: 0 = 0pts, 1-2 = 8pts, 3-5 = 14pts, 6+ = 20pts
    """
    body = page.get("body_text", "") or page.get("text", "") or page.get("stripped_text", "") or ""
    if not body:
        return 0, {"citations": 0, "statistics": 0, "quotations": 0, "examples": []}
    
    citations = 0
    statistics = 0
    quotations = 0
    examples = []
    
    # Citation patterns
    citation_patterns = [
        r'according to [A-Z][^,\.]{3,}',  # "according to NAR"
        r'as reported by [A-Z][^,\.]{3,}',  # "as reported by Forbes"
        r'[A-Z][^,\.]{3,} states',  # "EPA states"
        r'per [A-Z][^,\.]{3,}',  # "per OSHA"
        r'[A-Z][^,\.]{3,} found that',  # "Harvard found that"
        r'research by [A-Z][^,\.]{3,}',  # "research by MIT"
        r'study by [A-Z][^,\.]{3,}',  # "study by Stanford"
    ]
    
    for pattern in citation_patterns:
        matches = re.findall(pattern, body, re.IGNORECASE)
        citations += len(matches)
        if matches:
            examples.extend(matches[:2])  # Sample examples
    
    # Statistics with context
    stat_patterns = [
        r'\d+[\.\,]?\d*\s*(?:%|percent|years|miles|dollars|\$|hours|minutes|sq\s*ft|feet|inches|homes|customers|clients|cases)',
        r'\$\d+[\.\,]?\d*(?:\s*(?:million|billion|thousand|k))?',
        r'\d+[\.\,]?\d*\s*(?:out of|of)\s*\d+',
        r'\d+[\.\,]?\d*\s*(?:times|x)\s*(?:more|less|faster|higher|lower)',
    ]
    
    for pattern in stat_patterns:
        matches = re.findall(pattern, body, re.IGNORECASE)
        statistics += len(matches)
        if matches:
            examples.extend(matches[:2])
    
    # Quotations (text in quotes attributed to someone)
    quote_patterns = [
        r'"[^"]{20,}"[^"]*(?:said|says|noted|explained|stated)',
        r'"[^"]{20,}"[^"]*(?:[A-Z][a-z]+\s+[A-Z][a-z]+)',  # "quote" Name Name
    ]
    
    for pattern in quote_patterns:
        matches = re.findall(pattern, body)
        quotations += len(matches)
        if matches:
            examples.extend([m[:50] + "..." for m in matches[:1]])
    
    total = citations + statistics + quotations
    
    if total == 0:
        score = 0
    elif total <= 2:
        score = 8
    elif total <= 5:
        score = 14
    else:
        score = 20
    
    details = {
        "citations": citations,
        "statistics": statistics,
        "quotations": quotations,
        "total_evidence": total,
        "examples": examples
    }
    
    return score, details


# ============================================================
# DIMENSION 2: ENTITY CLARITY & TOPICAL AUTHORITY (20 points)
# ============================================================

def count_entity_authority(page, domain):
    """
    Count brand mentions, expert names, internal links, schema entities.
    Scoring: brand mentions (0=0, 1-2=4, 3+=8) + expert name (0=0, present=4) + 
             internal links (0=0, 1-3=4, 4+=8)
    """
    body = page.get("body_text", "") or page.get("text", "") or page.get("stripped_text", "") or ""
    url = page.get("url", "")
    
    score = 0
    details = {"brand_mentions": 0, "expert_names": [], "internal_links": 0, "schema_entities": []}
    
    # Extract brand name from domain
    domain_parts = domain.replace("www.", "").split(".")
    potential_brands = []
    
    # Common patterns for extracting brand from domain
    if len(domain_parts) >= 2:
        main_part = domain_parts[0]
        # Split on common separators
        brand_candidates = re.split(r'[-_]', main_part)
        potential_brands.extend([b.title() for b in brand_candidates if len(b) > 2])
        potential_brands.append(main_part.title())
    
    # Count brand mentions in body text
    brand_count = 0
    for brand in potential_brands:
        if len(brand) > 2:
            # Case insensitive but require word boundaries
            pattern = r'\b' + re.escape(brand) + r'\b'
            matches = re.findall(pattern, body, re.IGNORECASE)
            brand_count += len(matches)
    
    details["brand_mentions"] = brand_count
    
    if brand_count == 0:
        pass  # 0 points
    elif brand_count <= 2:
        score += 4
    else:
        score += 8
    
    # Expert/professional names (Dr., Attorney, etc.)
    expert_patterns = [
        r'(?:Dr\.|Doctor|Attorney|Lawyer|CPA|MD|PhD|DDS|Esq\.)\s+([A-Z][a-z]+\s+[A-Z][a-z]+)',
        r'([A-Z][a-z]+\s+[A-Z][a-z]+),?\s+(?:MD|PhD|DDS|Esq\.)',
    ]
    
    experts = set()
    for pattern in expert_patterns:
        matches = re.findall(pattern, body)
        experts.update(matches)
    
    details["expert_names"] = list(experts)
    if experts:
        score += 4
    
    # Internal links (same domain)
    links = page.get("internal_links", []) or page.get("links", [])
    if isinstance(links, list):
        # Filter for same domain links
        same_domain_links = []
        for link in links:
            if isinstance(link, str):
                if domain in link:
                    same_domain_links.append(link)
            elif isinstance(link, dict) and link.get("href"):
                if domain in link["href"]:
                    same_domain_links.append(link["href"])
        
        internal_count = len(same_domain_links)
        details["internal_links"] = internal_count
        
        if internal_count == 0:
            pass  # 0 points
        elif internal_count <= 3:
            score += 4
        else:
            score += 8
    
    # Schema entities (Organization, Person, LocalBusiness)
    schemas = page.get("schema") or page.get("structured_data") or page.get("json_ld") or []
    if schemas:
        schema_str = json.dumps(schemas)
        entity_types = []
        
        if "Organization" in schema_str:
            entity_types.append("Organization")
        if "Person" in schema_str:
            entity_types.append("Person")
        if "LocalBusiness" in schema_str:
            entity_types.append("LocalBusiness")
        
        details["schema_entities"] = entity_types
    
    return min(score, 20), details


# ============================================================
# DIMENSION 3: STRUCTURED DATA & SCHEMA (15 points)
# ============================================================

SCHEMA_WEIGHTS = {
    "FAQPage": 4,
    "Person": 3,
    "Organization": 2,
    "LocalBusiness": 2,
    "BreadcrumbList": 2,
    "Article": 2,
    "BlogPosting": 2,
    "Speakable": 2,
}

def count_schema_types(page):
    """
    Check for GEO-relevant schema types with specific weights.
    Cap at 15 points.
    """
    schemas = page.get("schema") or page.get("structured_data") or page.get("json_ld") or []
    
    if not schemas:
        return 0, {"found_types": [], "missing_recommended": list(SCHEMA_WEIGHTS.keys())}
    
    schema_str = json.dumps(schemas) if schemas else ""
    
    score = 0
    found_types = []
    
    for schema_type, points in SCHEMA_WEIGHTS.items():
        if schema_type in schema_str:
            score += points
            found_types.append(schema_type)
    
    missing = [t for t in SCHEMA_WEIGHTS.keys() if t not in found_types]
    
    details = {
        "found_types": found_types,
        "missing_recommended": missing
    }
    
    return min(score, 15), details


# ============================================================
# DIMENSION 4: CONVERSATIONAL & ANSWER-FIRST (15 points)
# ============================================================

def check_conversational_structure(page):
    """
    Check first paragraph length, question-based H2s, and FAQ sections.
    """
    score = 0
    details = {"first_para_length": None, "question_h2s": 0, "has_faq": False}
    
    # Check first paragraph
    paragraphs = page.get("paragraphs", [])
    body_text = page.get("body_text", "") or page.get("text", "") or page.get("stripped_text", "")
    
    if paragraphs and len(paragraphs) > 0:
        first_para = paragraphs[0] if isinstance(paragraphs[0], str) else str(paragraphs[0])
        word_count = len(first_para.split())
        details["first_para_length"] = word_count
        
        if word_count <= 60:
            score += 5
        elif word_count <= 100:
            score += 3
    elif body_text:
        # Extract first paragraph from body text
        sentences = re.split(r'[.!?]+', body_text[:500])
        if sentences:
            first_chunk = '. '.join(sentences[:2])
            word_count = len(first_chunk.split())
            details["first_para_length"] = word_count
            
            if word_count <= 60:
                score += 5
            elif word_count <= 100:
                score += 3
    
    # Question-based H2s
    h2s = page.get("h2s", [])
    question_count = 0
    
    if isinstance(h2s, list):
        for h2 in h2s:
            h2_text = h2 if isinstance(h2, str) else str(h2)
            # Check for question words or question marks
            if ("?" in h2_text or 
                any(h2_text.lower().startswith(w) for w in 
                    ["what ", "how ", "why ", "when ", "where ", "who ", "can ", 
                     "do ", "does ", "is ", "are ", "should ", "will ", "would "])):
                question_count += 1
    
    details["question_h2s"] = question_count
    
    if question_count >= 3:
        score += 5
    elif question_count >= 1:
        score += 3
    
    # FAQ section detection
    if isinstance(h2s, list):
        for h2 in h2s:
            h2_text = h2 if isinstance(h2, str) else str(h2)
            if any(term in h2_text.lower() for term in 
                   ["faq", "frequently asked", "common question", "questions and answers"]):
                details["has_faq"] = True
                score += 5
                break
    
    return min(score, 15), details


# ============================================================
# DIMENSION 5: FLUENCY & READABILITY (10 points)
# ============================================================

def calculate_readability(page):
    """
    Calculate Flesch-Kincaid grade level. Ideal range 8-12 = 10pts.
    """
    body = page.get("body_text", "") or page.get("text", "") or page.get("stripped_text", "")
    
    if not body:
        return 0, {"grade_level": None, "method": "no_content"}
    
    # Clean text for analysis
    clean_text = re.sub(r'[^\w\s\.\!\?]', ' ', body)
    clean_text = re.sub(r'\s+', ' ', clean_text).strip()
    
    if len(clean_text) < 100:
        return 0, {"grade_level": None, "method": "text_too_short"}
    
    if TEXTSTAT_AVAILABLE:
        try:
            grade_level = textstat.flesch_kincaid().grade
            details = {"grade_level": grade_level, "method": "textstat"}
        except:
            grade_level = None
            details = {"grade_level": None, "method": "textstat_failed"}
    else:
        # Fallback: simple sentence length analysis
        sentences = re.split(r'[.!?]+', clean_text)
        sentences = [s.strip() for s in sentences if len(s.strip()) > 3]
        
        if sentences:
            avg_words_per_sentence = sum(len(s.split()) for s in sentences) / len(sentences)
            
            # Rough mapping: 15-20 words = grade 8-12
            if 15 <= avg_words_per_sentence <= 20:
                grade_level = 10  # Good range
            elif 10 <= avg_words_per_sentence <= 25:
                grade_level = 8   # Acceptable range
            else:
                grade_level = 6 if avg_words_per_sentence < 10 else 14
            
            details = {"grade_level": grade_level, "method": "manual_sentence_length",
                      "avg_words_per_sentence": avg_words_per_sentence}
        else:
            grade_level = None
            details = {"grade_level": None, "method": "no_sentences"}
    
    if grade_level is None:
        return 0, details
    
    # Score based on grade level
    if 8 <= grade_level <= 12:
        score = 10
    elif 6 <= grade_level <= 7 or 13 <= grade_level <= 14:
        score = 7
    else:
        score = 4
    
    return score, details


# ============================================================
# DIMENSION 6: AI CRAWLER ACCESS & ATTRIBUTION (10 points)
# ============================================================

AI_BOTS = ["GPTBot", "ClaudeBot", "PerplexityBot", "Googlebot-Extended",
           "ChatGPT-User", "anthropic-ai", "cohere-ai", "Google-Extended"]

def check_ai_access_attribution(page, robots_txt, llms_txt, domain):
    """
    Check robots.txt for AI bot access, llms.txt presence, canonical tags.
    """
    score = 0
    details = {"blocked_bots": [], "allowed_bots": [], "has_llms_txt": False, 
               "has_canonical": False, "robots_note": ""}
    
    # Check robots.txt
    if not robots_txt:
        # No robots.txt = all bots allowed
        score += 6
        details["allowed_bots"] = AI_BOTS
        details["robots_note"] = "No robots.txt found - all bots allowed by default"
    else:
        blocked_bots = []
        
        # Parse robots.txt properly
        lines = robots_txt.split('\n')
        current_user_agents = []
        
        for line in lines:
            line = line.strip()
            if not line or line.startswith('#'):
                continue
                
            if line.lower().startswith('user-agent:'):
                agent = line.split(':', 1)[1].strip()
                current_user_agents = [agent]
            elif line.lower().startswith('disallow:'):
                disallow_path = line.split(':', 1)[1].strip()
                if disallow_path == '/':  # Complete block
                    for agent in current_user_agents:
                        if agent == '*':  # Wildcard affects all bots
                            blocked_bots.extend([bot for bot in AI_BOTS if bot not in blocked_bots])
                        elif agent in AI_BOTS:
                            blocked_bots.append(agent)
        
        details["blocked_bots"] = list(set(blocked_bots))
        details["allowed_bots"] = [bot for bot in AI_BOTS if bot not in blocked_bots]
        
        blocked_count = len(blocked_bots)
        if blocked_count == 0:
            score += 6
        elif blocked_count <= 2:
            score += 3
        else:
            score += 0
    
    # llms.txt bonus
    if llms_txt:
        score += 2
        details["has_llms_txt"] = True
    
    # Canonical tag
    canonical = page.get("canonical") or page.get("canonical_url")
    if canonical and canonical.startswith(('http://', 'https://')):
        score += 2
        details["has_canonical"] = True
    
    return min(score, 10), details


# ============================================================
# DIMENSION 7: TRUST & AUTHOR METADATA (10 points)
# ============================================================

def check_trust_metadata(page):
    """
    Check for author names, credentials, publish dates, HTTPS.
    """
    score = 0
    details = {"author_visible": False, "author_credentials": False, 
               "publish_date": False, "last_updated": False, "is_https": False}
    
    body = page.get("body_text", "") or page.get("text", "") or page.get("stripped_text", "")
    url = page.get("url", "")
    
    # HTTPS check
    if url.startswith("https://"):
        score += 1
        details["is_https"] = True
    
    # Author visible on page
    author_patterns = [
        r'by\s+([A-Z][a-z]+\s+[A-Z][a-z]+)',
        r'author[:\s]+([A-Z][a-z]+\s+[A-Z][a-z]+)',
        r'written by\s+([A-Z][a-z]+\s+[A-Z][a-z]+)',
    ]
    
    for pattern in author_patterns:
        if re.search(pattern, body, re.IGNORECASE):
            score += 3
            details["author_visible"] = True
            break
    
    # Check schema for author
    schemas = page.get("schema") or page.get("structured_data") or page.get("json_ld") or []
    schema_str = json.dumps(schemas) if schemas else ""
    
    if '"author"' in schema_str or '"Person"' in schema_str:
        if not details["author_visible"]:  # Only add if not already counted
            score += 3
            details["author_visible"] = True
    
    # Author credentials in schema
    credential_fields = ["jobTitle", "alumniOf", "qualification", "hasCredential"]
    if any(field in schema_str for field in credential_fields):
        score += 2
        details["author_credentials"] = True
    
    # Publish date
    if '"datePublished"' in schema_str:
        score += 2
        details["publish_date"] = True
    
    # Last updated
    if '"dateModified"' in schema_str or re.search(r'last updated|updated on|last modified', body, re.IGNORECASE):
        score += 2
        details["last_updated"] = True
    
    return min(score, 10), details


# ============================================================
# NEGATIVE SIGNALS
# ============================================================

def detect_keyword_stuffing(page):
    """
    Detect if any word appears > 3% density (keyword stuffing).
    """
    body = page.get("body_text", "") or page.get("text", "") or page.get("stripped_text", "")
    
    if not body:
        return False, {}
    
    # Clean and tokenize
    clean_text = re.sub(r'[^\w\s]', ' ', body.lower())
    words = clean_text.split()
    
    if len(words) < 50:  # Too short to analyze
        return False, {"total_words": len(words), "note": "text_too_short"}
    
    # Count words (exclude common stop words)
    stop_words = {'the', 'a', 'an', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for', 
                  'of', 'with', 'by', 'is', 'are', 'was', 'were', 'be', 'been', 'have', 
                  'has', 'had', 'do', 'does', 'did', 'will', 'would', 'should', 'could',
                  'this', 'that', 'these', 'those', 'i', 'you', 'he', 'she', 'it', 'we', 
                  'they', 'me', 'him', 'her', 'us', 'them'}
    
    content_words = [w for w in words if w not in stop_words and len(w) > 2]
    word_counts = Counter(content_words)
    
    total_content_words = len(content_words)
    stuffed_words = []
    
    for word, count in word_counts.items():
        density = count / total_content_words
        if density > 0.03:  # > 3%
            stuffed_words.append((word, count, round(density * 100, 1)))
    
    details = {
        "total_words": len(words),
        "content_words": total_content_words,
        "stuffed_words": stuffed_words
    }
    
    return len(stuffed_words) > 0, details


def detect_ymyl_page(page):
    """
    Detect if page is YMYL (Your Money Your Life) based on keywords.
    """
    url = page.get("url", "")
    h1s = page.get("h1s", [])
    h1_text = " ".join(h1s) if isinstance(h1s, list) else str(h1s)
    
    ymyl_keywords = [
        # Legal
        'attorney', 'lawyer', 'legal', 'law', 'lawsuit', 'litigation', 'divorce', 'custody',
        'criminal', 'defense', 'injury', 'accident', 'malpractice', 'court',
        # Medical
        'doctor', 'medical', 'health', 'treatment', 'diagnosis', 'surgery', 'medicine',
        'clinic', 'hospital', 'physician', 'therapy', 'disease', 'symptom',
        # Financial
        'investment', 'financial', 'loan', 'mortgage', 'insurance', 'tax', 'bankruptcy',
        'credit', 'debt', 'finance', 'money', 'bank', 'wealth', 'retirement'
    ]
    
    text_to_check = (url + " " + h1_text).lower()
    
    for keyword in ymyl_keywords:
        if keyword in text_to_check:
            return True, {"keyword_found": keyword}
    
    return False, {}


# ============================================================
# MAIN SCANNER
# ============================================================

SKIP_URL_PATTERNS = [
    r'/tag/', r'/tags/', r'/category/', r'/categories/',
    r'/author/', r'/authors/',
    r'/page/\d', r'/feed/', r'/rss/',
    r'/wp-admin/', r'/wp-login', r'/wp-json/',
    r'/cart/', r'/checkout/', r'/my-account/',
    r'/privacy-policy', r'/privacy\.', r'/terms-of-service', r'/terms-and-conditions',
    r'/cookie-policy', r'/disclaimer',
    r'/contact-us', r'/contact/', r'/contact$',
    r'/thank-you', r'/thank_you', r'/thanks',
    r'/search/', r'/404',
    r'/join-our-team', r'/careers', r'/jobs/',
    r'/financing', r'/get-a-free',
    r'/sitemap', r'/xmlrpc',
    r'\.pdf$', r'\.xml$', r'\.txt$',
]

# Date archive patterns: /2024/, /2025/01/, etc.
DATE_ARCHIVE_PATTERN = re.compile(r'/\d{4}/(\d{2}/)?(\d{2}/)?$')


def should_skip_page(url):
    """Auto-filter pages that don't need GEO scoring."""
    url_lower = url.lower()
    for pattern in SKIP_URL_PATTERNS:
        if re.search(pattern, url_lower):
            return True
    if DATE_ARCHIVE_PATTERN.search(url_lower):
        return True
    return False


def scan_page(page, robots_score_data, all_pages, domain):
    """Score a single page across all 7 dimensions."""
    url = page.get("url", "unknown")
    
    # Skip non-HTML pages
    if not page.get("is_html", True):
        return None
    
    # Skip non-indexable pages
    if page.get("is_noindex", False):
        return None
    
    # Auto-filter utility/archive/tag pages
    if should_skip_page(url):
        return None
    
    scores = {}
    
    # Dimension 1: Evidence & Citations (20 pts)
    s, d = count_citations_and_evidence(page)
    scores["evidence_citations"] = {"score": s, "max": 20, "details": d}
    
    # Dimension 2: Entity Clarity & Topical Authority (20 pts)
    s, d = count_entity_authority(page, domain)
    scores["entity_authority"] = {"score": s, "max": 20, "details": d}
    
    # Dimension 3: Structured Data & Schema (15 pts)
    s, d = count_schema_types(page)
    scores["structured_data"] = {"score": s, "max": 15, "details": d}
    
    # Dimension 4: Conversational & Answer-First (15 pts)
    s, d = check_conversational_structure(page)
    scores["conversational"] = {"score": s, "max": 15, "details": d}
    
    # Dimension 5: Fluency & Readability (10 pts)
    s, d = calculate_readability(page)
    scores["readability"] = {"score": s, "max": 10, "details": d}
    
    # Dimension 6: AI Crawler Access & Attribution (10 pts) - site-wide
    scores["ai_access"] = {"score": robots_score_data["score"], "max": 10, 
                          "details": robots_score_data["details"]}
    
    # Dimension 7: Trust & Author Metadata (10 pts)
    s, d = check_trust_metadata(page)
    scores["trust_metadata"] = {"score": s, "max": 10, "details": d}
    
    # Calculate base total
    total = sum(v["score"] for v in scores.values())
    
    # Negative signals (deductions)
    negative_details = {}
    
    # Keyword stuffing (-5pts)
    is_stuffed, stuff_details = detect_keyword_stuffing(page)
    if is_stuffed:
        total -= 5
        negative_details["keyword_stuffing"] = stuff_details
    
    # AI bots explicitly blocked (-5pts, additional to losing access points)
    if robots_score_data["details"].get("blocked_bots"):
        total -= 5
        negative_details["ai_bots_blocked"] = robots_score_data["details"]["blocked_bots"]
    
    # No author on YMYL page (-3pts)
    is_ymyl, ymyl_details = detect_ymyl_page(page)
    if is_ymyl and not scores["trust_metadata"]["details"]["author_visible"]:
        total -= 3
        negative_details["no_author_ymyl"] = ymyl_details
    
    # Ensure total doesn't go below 0
    total = max(0, total)
    
    # Grade
    if total >= 80: grade = "A"
    elif total >= 60: grade = "B"
    elif total >= 40: grade = "C"
    elif total >= 20: grade = "D"
    else: grade = "F"
    
    return {
        "url": url,
        "geo_score": total,
        "geo_grade": grade,
        "scores": scores,
        "negative_signals": negative_details
    }


def generate_recommendations(results):
    """Generate top recommendations based on common issues."""
    recommendations = []
    total_pages = len(results)
    
    if total_pages == 0:
        return recommendations
    
    # Check evidence & citations coverage
    low_evidence = sum(1 for r in results if r["scores"]["evidence_citations"]["score"] < 10)
    if low_evidence / total_pages > 0.7:
        recommendations.append({
            "priority": "HIGH",
            "category": "Evidence & Citations",
            "issue": f"{low_evidence}/{total_pages} pages lack citations, statistics, or quotations",
            "action": "Add inline citations (\"according to [Source]\"), verifiable statistics with sources, and expert quotations to content",
            "estimated_impact": "Up to +28-40% generative visibility (Princeton study)"
        })
    
    # Check entity authority
    low_entity = sum(1 for r in results if r["scores"]["entity_authority"]["score"] < 10)
    if low_entity / total_pages > 0.6:
        recommendations.append({
            "priority": "HIGH", 
            "category": "Entity Authority",
            "issue": f"{low_entity}/{total_pages} pages have weak brand/expert entity signals",
            "action": "Increase brand name mentions, add expert bylines with credentials, build topic cluster internal links",
            "estimated_impact": "Stronger topical authority signals for AI engines"
        })
    
    # Check FAQ coverage
    no_faq = sum(1 for r in results if not r["scores"]["conversational"]["details"].get("has_faq"))
    if no_faq / total_pages > 0.8:
        recommendations.append({
            "priority": "MEDIUM",
            "category": "Conversational Structure", 
            "issue": f"{no_faq}/{total_pages} pages lack FAQ sections",
            "action": "Add FAQ sections with schema markup to all service/practice area pages",
            "estimated_impact": "AI engines heavily favor Q&A formatted content"
        })
    
    # Check schema gaps
    all_missing_schema = {}
    for r in results:
        for missing in r["scores"]["structured_data"]["details"].get("missing_recommended", []):
            all_missing_schema[missing] = all_missing_schema.get(missing, 0) + 1
    
    if all_missing_schema:
        top_missing = sorted(all_missing_schema.items(), key=lambda x: -x[1])[:3]
        missing_text = ", ".join([f"{schema} (missing on {count} pages)" for schema, count in top_missing])
        recommendations.append({
            "priority": "MEDIUM",
            "category": "Schema Markup",
            "issue": f"Common schema gaps: {missing_text}",
            "action": "Implement missing schema types, especially FAQPage and Person markup",
            "estimated_impact": "Better structured data extraction for AI responses"
        })
    
    # Check readability
    poor_readability = sum(1 for r in results if r["scores"]["readability"]["score"] < 7)
    if poor_readability / total_pages > 0.5:
        recommendations.append({
            "priority": "MEDIUM",
            "category": "Readability",
            "issue": f"{poor_readability}/{total_pages} pages have poor readability scores",
            "action": "Optimize for Flesch-Kincaid grade 8-12 range: shorter sentences, simpler words",
            "estimated_impact": "Up to +29% generative visibility (fluency optimization)"
        })
    
    # Check AI access
    if results[0]["scores"]["ai_access"]["details"].get("blocked_bots"):
        recommendations.append({
            "priority": "CRITICAL",
            "category": "AI Access",
            "issue": "AI crawlers blocked in robots.txt",
            "action": "Remove Disallow: / rules for GPTBot, ClaudeBot, PerplexityBot",
            "estimated_impact": "Essential for any AI search visibility"
        })
    
    # Check keyword stuffing
    stuffed_pages = sum(1 for r in results if "keyword_stuffing" in r["negative_signals"])
    if stuffed_pages > 0:
        recommendations.append({
            "priority": "HIGH",
            "category": "Content Quality",
            "issue": f"{stuffed_pages} pages detected with keyword stuffing",
            "action": "Reduce keyword density below 3% - rewrite over-optimized content naturally",
            "estimated_impact": "Prevent negative ranking signals (-5pt penalty per page)"
        })
    
    return recommendations


def save_geo_scores_to_db(audit_id, results, db_path="data/rankings.db", campaign_id=None):
    """Save GEO scores to database."""
    if not audit_id or not results:
        return
    
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        # Create table if not exists (defensive) - table already exists but just in case
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS geo_scores (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                audit_id INTEGER,
                url TEXT,
                geo_score INTEGER,
                local_signals TEXT,
                nap_consistency INTEGER,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(audit_id, url)
            )
        """)
        
        # Detect actual column names
        col_info = cursor.execute("PRAGMA table_info(geo_scores)").fetchall()
        col_names = {c[1] for c in col_info}
        url_col = 'page_url' if 'page_url' in col_names else 'url'
        score_col = 'overall_score' if 'overall_score' in col_names else 'geo_score'
        has_campaign = 'campaign_id' in col_names
        has_notes = 'notes' in col_names
        
        # Build dynamic INSERT
        for result in results:
            cols = ['audit_id', url_col, score_col, 'created_at']
            vals = [audit_id, result.get('url', ''), result.get('geo_score', 0), datetime.now().isoformat()]
            
            if has_campaign and campaign_id:
                cols.append('campaign_id')
                vals.append(campaign_id)
            if has_notes:
                cols.append('notes')
                vals.append(json.dumps(result.get('scores', {})))
            
            placeholders = ', '.join(['?' for _ in cols])
            col_str = ', '.join(cols)
            cursor.execute(f"INSERT OR REPLACE INTO geo_scores ({col_str}) VALUES ({placeholders})", vals)
        
        conn.commit()
        conn.close()
        print(f"   ✓ Saved {len(results)} GEO scores to database", flush=True)
    except Exception as e:
        print(f"   ✗ DB save error: {e}", flush=True)


def run_scan(crawl_input, domain, output_file=None, top_count=5, audit_id=None, db_path="data/rankings.db"):
    """Main scanner function."""
    print(f"GEO Audit Scanner v2.0", flush=True)
    print(f"   Crawl: {crawl_input}", flush=True)
    print(f"   Domain: {domain}", flush=True)
    print(f"{'='*70}", flush=True)
    
    # Load pages
    pages = load_pages(crawl_input)
    if not pages:
        print(f"No crawl data found in {crawl_input}", flush=True)
        return 1
    
    print(f"   Loaded {len(pages)} pages", flush=True)
    
    # Check site-wide factors
    print(f"\n--- AI Crawler Access & Attribution (site-wide) ---", flush=True)
    robots_txt = fetch_robots_txt(domain)
    llms_txt = fetch_llms_txt(domain)
    robots_score, robots_details = check_ai_access_attribution({}, robots_txt, llms_txt, domain)
    
    print(f"   Score: {robots_score}/10", flush=True)
    if robots_details.get("blocked_bots"):
        print(f"   BLOCKED: {', '.join(robots_details['blocked_bots'])}", flush=True)
    if robots_details.get("allowed_bots"):
        print(f"   Allowed: {', '.join(robots_details['allowed_bots'][:3])}{'...' if len(robots_details['allowed_bots']) > 3 else ''}", flush=True)
    print(f"   llms.txt: {'Found' if robots_details['has_llms_txt'] else 'NOT FOUND'}", flush=True)
    print(f"   Canonical tags: {'Generally present' if any('canonical' in str(p) for p in pages) else 'Check individual pages'}", flush=True)
    
    robots_score_data = {"score": robots_score, "details": robots_details}
    
    # Scan all pages
    print(f"\n--- Scanning Pages ---", flush=True)
    results = []
    
    for i, page in enumerate(pages):
        if (i + 1) % 10 == 0:
            print(f"   Processed {i + 1}/{len(pages)} pages...", flush=True)
        
        result = scan_page(page, robots_score_data, pages, domain)
        if result:
            results.append(result)
    
    if not results:
        print("No indexable HTML pages found", flush=True)
        return 1
    
    skipped = len(pages) - len(results) - sum(1 for p in pages if p.get("is_noindex", False) or not p.get("is_html", True))
    print(f"   Scored {len(results)} pages (filtered {skipped} tag/archive/utility pages)", flush=True)
    
    # Sort by score (best first for summary, worst first for recommendations)
    results.sort(key=lambda x: -x["geo_score"])
    
    # Calculate summary stats
    scores = [r["geo_score"] for r in results]
    avg_score = round(sum(scores) / len(scores), 1)
    
    # Grade distribution
    grade_counts = {}
    for r in results:
        g = r["geo_grade"]
        grade_counts[g] = grade_counts.get(g, 0) + 1
    
    # Dimension averages
    dimensions = [
        ("evidence_citations", "Evidence & Citations", 20),
        ("entity_authority", "Entity Authority", 20), 
        ("structured_data", "Schema Markup", 15),
        ("conversational", "Answer-First Structure", 15),
        ("readability", "Readability", 10),
        ("ai_access", "AI Access", 10),
        ("trust_metadata", "Trust & Metadata", 10)
    ]
    
    dim_averages = {}
    for dim_key, dim_label, dim_max in dimensions:
        dim_scores = [r["scores"][dim_key]["score"] for r in results if dim_key in r["scores"]]
        dim_avg = round(sum(dim_scores) / len(dim_scores), 1) if dim_scores else 0
        dim_averages[dim_key] = {"avg": dim_avg, "max": dim_max, "label": dim_label}
    
    # Generate recommendations
    recommendations = generate_recommendations(results)
    
    # Save to database if audit_id provided
    if audit_id:
        # Look up campaign_id from audits table
        try:
            _conn = sqlite3.connect(db_path)
            _row = _conn.execute("SELECT campaign_id FROM audits WHERE id=?", (audit_id,)).fetchone()
            _campaign_id = _row[0] if _row else None
            _conn.close()
        except Exception:
            _campaign_id = None
        save_geo_scores_to_db(audit_id, results, db_path, campaign_id=_campaign_id)
    
    # Print summary
    print(f"\n{'='*70}", flush=True)
    print(f"SITE-WIDE GEO SUMMARY", flush=True)
    print(f"{'='*70}", flush=True)
    print(f"   Pages scored: {len(results)}", flush=True)
    print(f"   Average GEO score: {avg_score}/100", flush=True)
    
    # Overall grade
    if avg_score >= 80: 
        overall_grade = "A (GEO Ready)"
    elif avg_score >= 60: 
        overall_grade = "B (Good foundation)"
    elif avg_score >= 40: 
        overall_grade = "C (Significant gaps)"
    elif avg_score >= 20: 
        overall_grade = "D (Major rework needed)"
    else: 
        overall_grade = "F (Not GEO optimized)"
    
    print(f"   Overall grade: {overall_grade}", flush=True)
    print(f"", flush=True)
    
    print(f"   Grade distribution:", flush=True)
    for grade in ["A", "B", "C", "D", "F"]:
        count = grade_counts.get(grade, 0)
        pct = round(count / len(results) * 100, 1) if results else 0
        bar = "#" * int(pct / 2)
        print(f"      {grade}: {count:3d} pages ({pct:4.1f}%) {bar}", flush=True)
    
    # Dimension breakdown
    print(f"\n--- Dimension Averages ---", flush=True)
    for dim_key, dim_data in dim_averages.items():
        print(f"   {dim_data['label']}: {dim_data['avg']}/{dim_data['max']}", flush=True)
    
    # Top recommendations
    print(f"\n--- TOP GEO RECOMMENDATIONS ---", flush=True)
    if recommendations:
        for i, rec in enumerate(recommendations, 1):
            print(f"   {i}. [{rec['priority']}] {rec['category']}", flush=True)
            print(f"      Issue: {rec['issue']}", flush=True)
            print(f"      Action: {rec['action']}", flush=True)
            print(f"      Impact: {rec['estimated_impact']}", flush=True)
            print(f"", flush=True)
    else:
        print(f"   No major issues detected. Focus on content optimization.", flush=True)
    
    # Top and bottom pages
    if top_count > 0:
        print(f"--- TOP {top_count} PAGES (highest scoring) ---", flush=True)
        for r in results[:top_count]:
            print(f"   {r['geo_score']}/100 ({r['geo_grade']}) — {r['url']}", flush=True)
        
        print(f"\n--- BOTTOM {top_count} PAGES (needs most work) ---", flush=True)
        bottom_results = sorted(results, key=lambda x: x["geo_score"])
        for r in bottom_results[:top_count]:
            print(f"   {r['geo_score']}/100 ({r['geo_grade']}) — {r['url']}", flush=True)
    
    # Save results
    if output_file or crawl_input:
        if not output_file:
            if os.path.isfile(crawl_input):
                base_dir = os.path.dirname(crawl_input)
                output_file = os.path.join(base_dir, "_geo_audit_v2.json")
            else:
                output_file = os.path.join(crawl_input, "_geo_audit_v2.json")
        
        try:
            output_data = {
                "version": "2.0",
                "domain": domain,
                "scan_date": None,  # Could add datetime.now() if needed
                "pages_scored": len(results),
                "avg_geo_score": avg_score,
                "overall_grade": overall_grade,
                "grade_distribution": grade_counts,
                "dimension_averages": dim_averages,
                "recommendations": recommendations,
                "ai_access_site_wide": robots_details,
                "results": results
            }
            
            with open(output_file, "w", encoding="utf-8") as f:
                json.dump(output_data, f, indent=2)
            
            print(f"\nFull results saved to: {output_file}", flush=True)
        except Exception as e:
            print(f"\nCould not save results: {e}", flush=True)
    
    return 0


if __name__ == "__main__":
    # Disable SSL warnings for Windows
    try:
        import urllib3
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    except ImportError:
        pass
    
    sys.stdout.reconfigure(encoding='utf-8')
    
    parser = argparse.ArgumentParser(description="GEO Audit Scanner v2.0")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--crawl", help="Path to crawl JSON file")
    group.add_argument("--crawl-dir", help="Path to crawl data directory")
    parser.add_argument("--domain", required=True, help="Domain name for robots.txt check")
    parser.add_argument("--output", help="Output JSON file path (optional)")
    parser.add_argument("--top", type=int, default=5, help="Number of top/bottom pages to show (default: 5)")
    parser.add_argument("--all-pages", action="store_true", help="Score ALL pages (skip auto-filter for tag/archive/utility pages)")
    parser.add_argument("--audit-id", type=int, help="Audit ID for database storage")
    parser.add_argument("--db", default="data/rankings.db", help="Database path")
    
    args = parser.parse_args()
    
    # Disable auto-filter if --all-pages
    if args.all_pages:
        SKIP_URL_PATTERNS.clear()
    
    crawl_input = args.crawl or args.crawl_dir
    exit_code = run_scan(crawl_input, args.domain, args.output, args.top, args.audit_id, args.db)
    sys.exit(exit_code)