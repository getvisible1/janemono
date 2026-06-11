#!/usr/bin/env python3
"""
Entity Analyzer V4 — Hybrid GFM + Google NLP Entity Analyzer.

3-tier architecture for scalable entity analysis:
  Tier 1: Domain Graph Discovery (GFM prompt via gpt-4o-mini)
  Tier 2: Page Scan (Google Cloud NLP, FREE)
  Tier 3: Gap Detection (lightweight LLM for unmapped entities)

Usage:
  python tools/entity_analyzer_v4.py discover --urls URL1 URL2 URL3 --cache graph.json
  python tools/entity_analyzer_v4.py scan --urls URL1 URL2 --cache graph.json
  python tools/entity_analyzer_v4.py full --urls URL1 URL2 URL3 URL4 URL5 --cache graph.json
  python tools/entity_analyzer_v4.py analyze --url URL  (single page, backwards compatible)
"""

import argparse
import json
import sys
import re
import math
import time
import random
import os
import requests
import sqlite3
from pathlib import Path
from datetime import date, datetime
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from difflib import SequenceMatcher
from urllib.parse import urlparse

try:
    from bs4 import BeautifulSoup
except ImportError:
    print("ERROR: pip install beautifulsoup4 lxml", file=sys.stderr)
    sys.exit(1)

import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# ─── Config ───
SOAX_PROXY = "http://package-255977-sessionid-DFTZqieJqn3xmdox-sessionlength-300:[EMAIL_REDACTED]:5000"
ALWAYS_PROXY = []

WIKIDATA_API = "[URL_REDACTED]"
WIKIPEDIA_API = "[URL_REDACTED]"
NLP_URL = "[URL_REDACTED]"
CLASSIFY_URL = "[URL_REDACTED]"
OPENAI_URL = "[URL_REDACTED]"
TEXTRAZOR_URL = "[URL_REDACTED]"

SKIP_TYPES = {"NUMBER", "PRICE", "DATE", "ADDRESS", "PHONE_NUMBER"}
TYPE_MAP = {
    "PERSON": "Person", "LOCATION": "Place", "ORGANIZATION": "Organization",
    "EVENT": "Event", "WORK_OF_ART": "Thing", "CONSUMER_GOOD": "Thing", "OTHER": "Thing",
}

STOP_ENTITIES = {
    "best", "free", "experience", "complete", "way", "time", "today", "year",
    "years", "day", "area", "place", "thing", "lot", "part", "type", "kind",
    "fact", "right", "left", "top", "end", "work", "need", "job", "more",
    "one", "click", "home", "skip", "content", "navigation", "share", "details",
    "brochure", "download", "specs", "videos", "cases", "estimate", "photos",
    "brands", "form", "terms", "copyright", "website", "newsletter", "something",
    "questions", "services", "product", "products", "projects", "materials",
    "our", "your", "their", "bet", "sense", "choice", "addition", "purpose",
    "look", "looking", "feel", "feeling", "user", "option", "result",
    "difference", "variety", "nation", "country", "element", "block",
    "company", "service", "strength", "rock", "sun", "screening",
    "installation", "government", "commercial", "investment", "resultant",
    "maintenance", "safety", "appeal", "damage", "solution",
    "cookie", "cookies", "consent", "all", "call", "article", "assistant",
    "functional", "functionalities", "performance", "advertisement",
    "browser", "browsing", "category", "description", "disclaimer",
    "feature", "necessary", "others", "preferences", "analytics",
    "step", "step 1", "step 2", "step 3",
    "success", "team", "visitor", "client", "letter", "state",
    "way", "case", "collection", "office", "action", "goods",
    "sales", "page", "section", "list", "group", "number",
    "rate", "process", "practice", "approach", "method",
    "telephone call", "assistant", "way (disambiguation)",
    "letter (alphabet)", "collector", "someone", "name", "inquiry",
    "partner", "location", "sale", "start",
}

STRUCTURAL_ENTITY_STOPS = {
    "testimonial", "testimonials", "insight", "insights",
    "leadership insights", "coaching services", "resources",
    "articles", "article", "blog", "channel",
}

LOW_SIGNAL_ROLE_STOPS = {
    "coach", "coaches", "athlete", "person", "people",
    "executive", "executives",
}

NAV_JUNK_PATTERNS = re.compile(
    r'(about\s+partners|practice\s+areas|contact\s+articles|'
    r'fees\s+practice|areas\s+collections|areas\s+agreements|'
    r'buffalo\s+about|county\s+statewide|request\s+information|'
    r'cookie\s+consent|cookielawinfo)', re.I
)

CONTENT_SELECTORS = [
    'main', 'article', '[role="main"]', '.entry-content',
    '.page-content', '.post-content', '.content-area',
    '#content', '#main-content', '.main-content', '.site-content',
]

# Optional crawl-backed text cache (avoids live fetch/403 issues)
CRAWL_TEXT_INDEX = {}


def _norm_url(u):
    if not u:
        return ''
    return u.strip().rstrip('/')


def load_crawl_text_index(crawl_path):
    """Load page text from crawl JSON for offline analysis."""
    global CRAWL_TEXT_INDEX
    CRAWL_TEXT_INDEX = {}
    try:
        with open(crawl_path, 'r', encoding='utf-8') as f:
            crawl = json.load(f)
        pages = crawl.get('pages', []) if isinstance(crawl, dict) else crawl
        for p in pages:
            url = p.get('url', '')
            if not url:
                continue
            text = p.get('body_text', '')
            if not text:
                paras = p.get('paragraphs', [])
                if isinstance(paras, list) and paras:
                    text = ' '.join([x for x in paras if isinstance(x, str)])
            if text and len(text.split()) >= 50:
                CRAWL_TEXT_INDEX[_norm_url(url)] = text
        print(f"Loaded crawl text cache: {len(CRAWL_TEXT_INDEX)} pages from {crawl_path}", file=sys.stderr)
    except Exception as e:
        print(f"[WARN] Failed to load crawl cache {crawl_path}: {e}", file=sys.stderr)


# ─── API Keys ───
def load_api_keys():
    cred_path = Path(__file__).parent.parent / ".credentials"
    gcp_key = os.getenv("GCP_API_KEY") or None
    openai_key = os.getenv("OPENAI_API_KEY") or None
    textrazor_key = os.getenv("TEXTRAZOR_API_KEY") or None
    if cred_path.exists():
        with open(cred_path, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                line_s = line.strip()
                if line_s.startswith("GCP_API_KEY=") and not gcp_key:
                    gcp_key = line_s.split("=", 1)[1]
                elif line_s.startswith("TEXTRAZOR_API_KEY=") and not textrazor_key:
                    textrazor_key = line_s.split("=", 1)[1]
                elif "sk-proj-" in line_s and not openai_key:
                    if line_s.startswith("- API Key:"):
                        openai_key = line_s.split(":", 1)[1].strip()
                    elif line_s.startswith("sk-proj-"):
                        openai_key = line_s
    return gcp_key, openai_key, textrazor_key


# ─── Text Extraction (from V2) ───
def extract_text_from_html(html):
    soup = BeautifulSoup(html, 'lxml')
    for tag in ['script', 'style', 'noscript', 'svg', 'iframe']:
        for el in soup.find_all(tag):
            el.decompose()
    content_el = None
    for selector in CONTENT_SELECTORS:
        found = soup.select_one(selector)
        if found and len(found.get_text(strip=True)) > 100:
            content_el = found
            break
    if not content_el:
        content_el = soup.body or soup
    for tag in ['nav', 'footer']:
        for el in content_el.find_all(tag):
            if content_el in el.descendants:
                continue
            el.decompose()
    text = content_el.get_text(separator=" ", strip=True)
    text = re.sub(r'\s+', ' ', text).strip()
    return text


def fetch_page_text(url):
    # Prefer crawl-backed text (offline, deterministic, avoids WAF blocks)
    cached = CRAWL_TEXT_INDEX.get(_norm_url(url))
    if cached:
        return cached

    ua_pool = [
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
        'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
    ]
    headers = {
        'User-Agent': random.choice(ua_pool),
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
        'Accept-Language': 'en-US,en;q=0.9',
    }
    use_proxy = any(domain in url for domain in ALWAYS_PROXY)
    proxies = {'http': SOAX_PROXY, 'https': SOAX_PROXY} if use_proxy else None
    try:
        r = requests.get(url, headers=headers, timeout=30, verify=False, proxies=proxies)
        if r.status_code == 403 and not use_proxy:
            print(f"  [403] Retrying with proxy...", file=sys.stderr)
            proxies = {'http': SOAX_PROXY, 'https': SOAX_PROXY}
            r = requests.get(url, headers=headers, timeout=30, verify=False, proxies=proxies)
        r.raise_for_status()
        return extract_text_from_html(r.text)
    except Exception as e:
        print(f"  [WARN] Failed to fetch {url}: {e}", file=sys.stderr)
        return None


# ─── Google NLP (from V2) ───
def analyze_entities_nlp(api_key, text):
    if len(text) > 50000:
        text = text[:50000]
    payload = {
        "document": {"type": "PLAIN_TEXT", "content": text},
        "encodingType": "UTF8"
    }
    r = requests.post(f"{NLP_URL}?key={api_key}", json=payload)
    if r.status_code != 200:
        print(f"  [ERROR] NLP API: {r.status_code} -- {r.text[:300]}", file=sys.stderr)
        return None
    return r.json().get("entities", [])


def analyze_entities_textrazor(api_key, text=None, url=None):
    if not api_key:
        return None
    payload = {
        "extractors": "entities,relations",
        "cleanup.mode": "cleanHTML",
        "cleanup.useMetadata": "true",
        "cleanup.returnCleaned": "false",
    }
    if url:
        payload["url"] = url
    elif text:
        if len(text) > 180000:
            text = text[:180000]
        payload["text"] = text
    else:
        return None

    headers = {
        "X-TextRazor-Key": api_key,
        "Accept-Encoding": "gzip",
    }
    try:
        r = requests.post(TEXTRAZOR_URL, headers=headers, data=payload, timeout=90)
        if r.status_code != 200:
            print(f"  [ERROR] TextRazor API: {r.status_code} -- {r.text[:300]}", file=sys.stderr)
            return None
        data = r.json()
        response = data.get("response", {}) if isinstance(data, dict) else {}
        if not response:
            return None
        return response
    except Exception as e:
        print(f"  [ERROR] TextRazor request failed: {e}", file=sys.stderr)
        return None


def _map_textrazor_type(entity):
    types = entity.get("type") or []
    lower = [str(t).lower() for t in types]
    if any("person" in t for t in lower):
        return "Person"
    if any("organization" in t or "company" in t or "business" in t for t in lower):
        return "Organization"
    if any("location" in t or "place" in t or "country" in t or "city" in t for t in lower):
        return "Place"
    if types:
        return str(types[0])
    return "Thing"


def filter_textrazor_entities(textrazor_response, text=""):
    if not textrazor_response:
        return []

    aggregated = {}
    for entity in textrazor_response.get("entities", []) or []:
        raw_name = (entity.get("entityEnglishId") or entity.get("entityId") or entity.get("matchedText") or "").strip()
        if not raw_name:
            continue
        name = re.sub(r'\s+', ' ', raw_name).strip()
        key = name.lower()
        if key in STOP_ENTITIES:
            continue
        if NAV_JUNK_PATTERNS.search(name):
            continue
        if len(name.split()) > 6 or len(name) <= 1:
            continue

        relevance = float(entity.get("relevanceScore", 0) or 0)
        confidence = float(entity.get("confidenceScore", 0) or 0)
        wiki_url = entity.get("wikiLink") or ""
        count = _surface_occurrence_count(text, entity.get("matchedText") or name) if text else 0
        count = max(count, 1)

        current = aggregated.get(key)
        payload = {
            "name": name,
            "type": _map_textrazor_type(entity),
            "count": count,
            "salience": max(relevance, confidence),
            "wiki_url": wiki_url,
        }
        if current:
            current["count"] = max(current["count"], payload["count"])
            current["salience"] = max(current["salience"], payload["salience"])
            if not current.get("wiki_url") and payload.get("wiki_url"):
                current["wiki_url"] = payload["wiki_url"]
        else:
            aggregated[key] = payload

    ranked = sorted(aggregated.values(), key=lambda x: (-x.get("count", 0), -x.get("salience", 0.0), x.get("name", "").lower()))
    return ranked


def filter_textrazor_relations(textrazor_response):
    if not textrazor_response:
        return []
    relations = []
    seen = set()
    for relation in textrazor_response.get("relations", []) or []:
        subject_words = relation.get("subjectWords") or []
        predicate_words = relation.get("predicateWords") or []
        object_words = relation.get("objectWords") or []
        subject = re.sub(r'\s+', ' ', ' '.join(subject_words)).strip()
        predicate = re.sub(r'\s+', ' ', ' '.join(predicate_words)).strip()
        obj = re.sub(r'\s+', ' ', ' '.join(object_words)).strip()
        confidence = float(relation.get("confidenceScore", 0) or 0)
        if not (subject and predicate and obj):
            continue
        if confidence < 0.1:
            continue
        key = (subject.lower(), predicate.lower(), obj.lower())
        if key in seen:
            continue
        seen.add(key)
        relations.append({
            "subject": subject,
            "predicate": predicate,
            "object": obj,
            "confidence": round(confidence, 4),
        })
    relations.sort(key=lambda x: -x["confidence"])
    return relations[:30]


def classify_page(api_key, text):
    if len(text.split()) < 200:
        return {"categories": [], "keywords": []}
    payload = {"document": {"type": "PLAIN_TEXT", "content": text[:50000]}}
    try:
        r = requests.post(f"{CLASSIFY_URL}?key={api_key}", json=payload, timeout=30)
        if r.status_code != 200:
            return {"categories": [], "keywords": []}
        data = r.json()
        categories = [
            {"name": c.get("name", ""), "confidence": round(c.get("confidence", 0) * 100)}
            for c in data.get("categories", [])
        ]
        keywords = []
        for cat in categories:
            keywords.extend([w for w in re.sub(r"/", " ", cat["name"].lower()).split() if len(w) > 2])
        return {"categories": categories, "keywords": sorted(set(keywords))}
    except Exception:
        return {"categories": [], "keywords": []}


def filter_nlp_entities(raw_entities):
    """Pre-filter NLP entities, return list of {name, type, count, salience}."""
    filtered = []
    for e in raw_entities:
        etype = e.get("type", "")
        name = e.get("name", "").strip()
        if etype in SKIP_TYPES:
            continue
        if re.search(r'[^\x00-\x7f]', name):
            continue
        if NAV_JUNK_PATTERNS.search(name):
            continue
        if len(name.split()) > 5:
            continue
        if len(name) <= 1:
            continue
        if name.lower() in STOP_ENTITIES:
            continue
        filtered.append({
            "name": name,
            "type": TYPE_MAP.get(etype, "Thing"),
            "count": len(e.get("mentions", [])),
            "salience": e.get("salience", 0),
            "wiki_url": e.get("metadata", {}).get("wikipedia_url", ""),
        })
    return filtered


def _tokenize_entity_name(name):
    return [t for t in re.findall(r"[a-z0-9]+", (name or "").lower()) if t]


def _calc_relevance_pct(value, max_value):
    if value <= 0 or max_value <= 0:
        return 0.0
    pct = round(math.sqrt(value / max_value) * 100)
    return float(max(pct, 3))


def score_theme_relevance(entities, classification):
    if not entities:
        return entities

    core_names = [e["entity"].lower() for e in entities[:3]]
    core_types = list({e.get("type") for e in entities[:5] if e.get("type")})
    theme_words = set()
    for name in core_names:
        for word in name.split():
            if len(word) > 2:
                theme_words.add(word)
    for word in classification.get("keywords", []):
        theme_words.add(word)

    scored = []
    for idx, entity in enumerate(entities):
        name_lower = entity["entity"].lower()
        name_words = name_lower.split()
        raw_salience = entity.get("raw_salience", 0.0)
        if idx < 3:
            theme = "core"
        elif raw_salience >= 0.03:
            theme = "relevant"
        else:
            overlap = any(word in theme_words for word in name_words)
            type_match = entity.get("type") in core_types
            has_wiki = bool(entity.get("wikipedia_url") or entity.get("qid"))
            if overlap:
                theme = "relevant"
            elif type_match and has_wiki:
                theme = "relevant"
            elif raw_salience < 0.005 and not overlap and not has_wiki:
                theme = "off-topic"
            else:
                theme = "unsure"
        scored.append({**entity, "theme": theme})
    return scored


def _derive_brand_tokens(graph):
    exact_names = set()
    brand_tokens = set()
    for node in graph.get("grandparent_nodes", []):
        if node.get("qid") or node.get("wikipedia_url"):
            name = (node.get("name") or "").strip().lower()
            if not name:
                continue
            exact_names.add(name)
            for token in _tokenize_entity_name(name):
                if len(token) >= 4:
                    brand_tokens.add(token)
    return exact_names, brand_tokens


def _surface_occurrence_count(text, phrase):
    if not text or not phrase:
        return 0
    try:
        return len(re.findall(rf"(?<!\w){re.escape(phrase)}(?!\w)", text, flags=re.I))
    except Exception:
        return 0


def _canonical_person_signals(entities, text):
    signals = []
    for entity in entities:
        if (entity.get("type") or "").lower() != "person":
            continue
        name = (entity.get("entity") or "").strip()
        tokens = _tokenize_entity_name(name)
        if len(tokens) < 2 or len(tokens) > 3:
            continue
        occurrences = _surface_occurrence_count(text, name)
        if occurrences >= 2 or entity.get("wikipedia_url") or entity.get("qid"):
            signals.append({
                "name": name.lower(),
                "tokens": tokens,
                "occurrences": occurrences,
            })
    return signals


def _looks_like_spliced_person_fragment(entity, canonical_people, text):
    if (entity.get("type") or "").lower() != "person":
        return False
    if entity.get("wikipedia_url") or entity.get("qid"):
        return False

    name = (entity.get("entity") or "").strip().lower()
    tokens = _tokenize_entity_name(name)
    if len(tokens) < 2:
        return False

    occurrences = _surface_occurrence_count(text, entity.get("entity", ""))
    if occurrences > 1:
        return False

    for canonical in canonical_people:
        if name == canonical["name"]:
            continue
        c_tokens = canonical["tokens"]
        if not c_tokens:
            continue
        shared = set(tokens) & set(c_tokens)
        if not shared:
            continue
        if canonical["name"] in name:
            continue
        if tokens[-1] == c_tokens[0] or tokens[0] == c_tokens[-1] or len(shared) == 1:
            return True
    return False


def build_single_page_entities_from_raw(filtered_nlp_entities, text):
    if not filtered_nlp_entities:
        return []

    ranked = sorted(filtered_nlp_entities, key=lambda x: (-x.get("count", 0), -x.get("salience", 0.0), x.get("name", "").lower()))
    max_sal = max((e.get("salience", 0.0) for e in ranked), default=0.0)
    entities = []
    for e in ranked[:65]:
        relevance_pct = _calc_relevance_pct(e.get("salience", 0.0), max_sal)
        entities.append({
            "entity": e.get("name", ""),
            "wikipedia_url": e.get("wiki_url", ""),
            "count": e.get("count", 0),
            "type": e.get("type", ""),
            "relevance": f"{relevance_pct}%",
            "relevance_pct": relevance_pct,
            "related_words": e.get("name", "").lower(),
            "qid": "",
            "raw_salience": e.get("salience", 0.0),
        })

    canonical_people = _canonical_person_signals(entities, text)
    brand_names = {c["name"] for c in canonical_people}
    brand_tokens = {token for c in canonical_people for token in c["tokens"] if len(token) >= 4}
    cleaned = []
    for entity in entities:
        name = (entity.get("entity") or "").strip()
        name_lower = name.lower()
        token_count = len(_tokenize_entity_name(name))
        occurrences = _surface_occurrence_count(text, name)
        count = int(entity.get("count", 0) or 0)
        has_wiki = bool(entity.get("wikipedia_url") or entity.get("qid"))
        entity_type = (entity.get("type") or "").lower()

        if name_lower in STOP_ENTITIES or name_lower in STRUCTURAL_ENTITY_STOPS:
            continue
        if token_count == 1 and name_lower in LOW_SIGNAL_ROLE_STOPS and count <= 3:
            continue
        if token_count == 1 and entity_type in {"thing", "event"} and not has_wiki:
            continue
        if token_count == 1 and name_lower not in {"ceo", "ceos"} and occurrences < 2 and count < 4 and not has_wiki:
            continue
        if token_count >= 2 and occurrences < 2 and not has_wiki:
            continue
        if occurrences <= 1 and count <= 1 and not has_wiki:
            continue
        if _is_brand_fragment_noise(name, brand_names, brand_tokens) and not has_wiki:
            continue
        if _looks_like_spliced_person_fragment(entity, canonical_people, text):
            continue
        cleaned.append(entity)

    return cleaned[:25]


def _is_brand_fragment_noise(entity_name, brand_names, brand_tokens):
    name = (entity_name or "").strip().lower()
    if not name or name in brand_names or not brand_tokens:
        return False
    tokens = _tokenize_entity_name(name)
    if len(tokens) < 2:
        return False
    overlaps = [t for t in tokens if t in brand_tokens]
    if not overlaps:
        return False
    non_brand = [t for t in tokens if t not in brand_tokens]
    if not non_brand:
        return False
    return True


def _is_single_page_entity_noise(entity, brand_names, brand_tokens):
    name = (entity.get("entity") or "").strip()
    if not name:
        return True

    name_lower = name.lower()
    tokens = _tokenize_entity_name(name)
    token_count = len(tokens)
    mention_count = int(entity.get("count", 0) or 0)
    raw_salience = float(entity.get("raw_salience", 0.0) or 0.0)
    entity_type = (entity.get("type") or "").lower()
    parent_name = (entity.get("parent_name") or "").strip().lower()
    cross_reference = (entity.get("cross_reference") or "").strip().lower()

    if name_lower in STOP_ENTITIES or name_lower in STRUCTURAL_ENTITY_STOPS:
        return True
    if parent_name == "testimonials" or "client feedback database" in cross_reference:
        return True
    if re.fullmatch(r"[A-Z\s]{4,}", name) and name_lower in STRUCTURAL_ENTITY_STOPS:
        return True
    if token_count == 1 and name_lower in LOW_SIGNAL_ROLE_STOPS and mention_count <= 3:
        return True
    if token_count == 1 and raw_salience < 0.02 and entity_type in {"thing", "event", "person"} and not (entity.get("wikipedia_url") or entity.get("qid")):
        return True
    if _is_brand_fragment_noise(name, brand_names, brand_tokens) and not (entity.get("wikipedia_url") or entity.get("qid")):
        return True
    if entity.get("theme") == "off-topic":
        return True
    return False


def build_single_page_entities_from_graph(scan_result, graph, classification, text=""):
    mapped = list(scan_result.get("entities", []) or [])
    if not mapped:
        return []

    max_signal = max((entity.get("salience", 0.0) for entity in mapped), default=0.0)
    entities = []
    for entity in mapped:
        relevance_pct = _calc_relevance_pct(entity.get("salience", 0.0), max_signal)
        entities.append({
            "entity": entity.get("entity", ""),
            "wikipedia_url": entity.get("wikipedia_url", ""),
            "count": entity.get("count", 0),
            "type": entity.get("type", ""),
            "relevance": f"{relevance_pct}%",
            "relevance_pct": relevance_pct,
            "related_words": entity.get("related_words", entity.get("entity", "").lower()),
            "qid": entity.get("qid", ""),
            "raw_salience": entity.get("salience", 0.0),
            "theme": entity.get("level", ""),
            "graph_node_id": entity.get("graph_node_id", ""),
            "hierarchy_level": entity.get("level", ""),
            "cross_reference": entity.get("cross_reference", ""),
            "parent_name": entity.get("parent_name", ""),
        })

    entities.sort(key=lambda x: (-x["count"], -x["relevance_pct"], x["entity"].lower()))
    themed = score_theme_relevance(entities, classification)
    brand_names, brand_tokens = _derive_brand_tokens(graph)
    canonical_people = _canonical_person_signals(themed, text)
    for canonical in canonical_people:
        brand_names.add(canonical["name"])
        for token in canonical["tokens"]:
            if len(token) >= 4:
                brand_tokens.add(token)
    filtered = [
        e for e in themed
        if not _is_single_page_entity_noise(e, brand_names, brand_tokens)
        and not _looks_like_spliced_person_fragment(e, canonical_people, text)
    ]

    if len(filtered) >= 3:
        return filtered[:65]
    return themed[:65]


# ─── Wikidata (from V2) ───
def wikidata_search(query, limit=3):
    try:
        params = {
            "action": "wbsearchentities", "format": "json",
            "language": "en", "search": query, "limit": limit,
        }
        r = requests.get(WIKIDATA_API, params=params, timeout=5,
                         headers={"User-Agent": "[REDACTED_NAME]-SEO-Tool/1.0"})
        if r.status_code != 200:
            return []
        results = r.json().get("search", [])
        return [{"qid": r["id"], "label": r.get("label", ""),
                 "description": r.get("description", "")} for r in results]
    except:
        return []


def wikidata_get_entity(qid):
    try:
        params = {
            "action": "wbgetentities", "format": "json", "ids": qid,
            "props": "aliases|labels|descriptions|sitelinks", "languages": "en",
        }
        r = requests.get(WIKIDATA_API, params=params, timeout=5,
                         headers={"User-Agent": "[REDACTED_NAME]-SEO-Tool/1.0"})
        if r.status_code != 200:
            return None
        entities = r.json().get("entities", {})
        if qid not in entities:
            return None
        source = entities[qid]
        name = source.get("labels", {}).get("en", {}).get("value", "")
        wiki_url = ""
        sitelinks = source.get("sitelinks", {})
        if "enwiki" in sitelinks:
            wiki_title = sitelinks["enwiki"]["title"]
            wiki_url = f"[URL_REDACTED]' ', '_')}"
        return {"qid": qid, "name": name, "wikipedia_url": wiki_url}
    except:
        return None


def wikipedia_url_to_qid(wiki_url):
    try:
        title = wiki_url.split("/wiki/")[-1].replace("_", " ")
        params = {"action": "query", "format": "json", "titles": title, "prop": "pageprops"}
        r = requests.get(WIKIPEDIA_API, params=params, timeout=5,
                         headers={"User-Agent": "[REDACTED_NAME]-SEO-Tool/1.0"})
        if r.status_code != 200:
            return None
        pages = r.json().get("query", {}).get("pages", {})
        for page in pages.values():
            qid = page.get("pageprops", {}).get("wikibase_item")
            if qid:
                return qid
        return None
    except:
        return None


def resolve_wikidata_qid(name, wiki_url=""):
    """Resolve a name to Wikidata QID + wikipedia_url."""
    qid = None
    if wiki_url and "/wiki/" in wiki_url:
        qid = wikipedia_url_to_qid(wiki_url)
    if not qid:
        results = wikidata_search(name, limit=5)
        if results:
            name_lower = name.lower().strip()
            for r in results:
                label_lower = r["label"].lower().strip()
                if label_lower == name_lower or label_lower.rstrip("s") == name_lower.rstrip("s"):
                    qid = r["qid"]
                    break
    if not qid:
        return None
    entity_data = wikidata_get_entity(qid)
    return entity_data


# ─── OpenAI Helper ───
def call_openai(openai_key, system_prompt, user_prompt, max_tokens=2000, json_mode=True):
    headers = {"Authorization": f"Bearer {openai_key}", "Content-Type": "application/json"}
    payload = {
        "model": "gpt-4o-mini",
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.1,
        "max_tokens": max_tokens,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    try:
        r = requests.post(OPENAI_URL, headers=headers, json=payload, timeout=60)
        if r.status_code != 200:
            print(f"  [ERROR] OpenAI API: {r.status_code} -- {r.text[:300]}", file=sys.stderr)
            return None
        content = r.json()["choices"][0]["message"]["content"].strip()
        if content.startswith("```json"):
            content = content[7:]
        if content.endswith("```"):
            content = content[:-3]
        return content.strip()
    except Exception as e:
        print(f"  [ERROR] OpenAI request failed: {e}", file=sys.stderr)
        return None


# ─── GFM Markdown Table Parser ───
def parse_gfm_table(text, expected_headers):
    """Parse a markdown table section into list of dicts.
    expected_headers: list of header names to look for (case-insensitive).
    Returns list of dicts with those keys.
    """
    rows = []
    lines = text.strip().split("\n")
    header_line = None
    header_indices = []

    for i, line in enumerate(lines):
        line = line.strip()
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.split("|")[1:-1]]  # split by |, drop empty first/last
        if not cells:
            continue

        # Check if this is a header row
        cells_lower = [c.lower().replace(" ", "_") for c in cells]
        matches = sum(1 for h in expected_headers if h.lower().replace(" ", "_") in cells_lower)
        if matches >= len(expected_headers) * 0.5:
            header_line = cells
            header_indices = list(range(len(cells)))
            continue

        # Skip separator lines (---|---|---)
        if header_line and all(re.match(r'^[-:]+$', c) for c in cells):
            continue

        # Data row
        if header_line and cells:
            row = {}
            for j, header in enumerate(header_line):
                key = header.strip().lower().replace(" ", "_")
                val = cells[j].strip() if j < len(cells) else ""
                row[key] = val
            rows.append(row)

    return rows


def parse_gfm_response(response_text):
    """Parse the full GFM LLM response into grandparent, parent, child node lists."""
    # Split into sections
    sections = re.split(r'##\s+', response_text)

    grandparent_nodes = []
    parent_nodes = []
    child_nodes = []

    for section in sections:
        section_lower = section.lower()
        if "grandparent" in section_lower:
            rows = parse_gfm_table(section, ["Node_ID", "Node_Name", "Entity_Status", "Source_Confidence", "Cross_Reference"])
            for r in rows:
                nid = r.get("node_id", "").strip()
                nname = r.get("node_name", "").strip()
                if nid and nname:
                    grandparent_nodes.append({
                        "id": nid,
                        "name": nname,
                        "status": r.get("entity_status", "Unverified"),
                        "confidence": r.get("source_confidence", ""),
                        "cross_reference": r.get("cross_reference", ""),
                    })
        elif "parent" in section_lower and "grandparent" not in section_lower:
            rows = parse_gfm_table(section, ["Node_ID", "Node_Name", "Parent_Node_ID", "Edge_Type", "Entity_Status"])
            for r in rows:
                nid = r.get("node_id", "").strip()
                nname = r.get("node_name", "").strip()
                if nid and nname:
                    parent_nodes.append({
                        "id": nid,
                        "name": nname,
                        "parent_id": r.get("parent_node_id", "").strip(),
                        "edge_type": r.get("edge_type", "related_to"),
                        "status": r.get("entity_status", "Unverified"),
                        "confidence": r.get("source_confidence", ""),
                        "cross_reference": r.get("cross_reference", ""),
                    })
        elif "child" in section_lower:
            rows = parse_gfm_table(section, ["Node_ID", "Node_Name", "Parent_Node_ID", "Edge_Type", "Entity_Status"])
            for r in rows:
                nid = r.get("node_id", "").strip()
                nname = r.get("node_name", "").strip()
                if nid and nname:
                    child_nodes.append({
                        "id": nid,
                        "name": nname,
                        "parent_id": r.get("parent_node_id", "").strip(),
                        "edge_type": r.get("edge_type", "related_to"),
                        "status": r.get("entity_status", "Unverified"),
                        "confidence": r.get("source_confidence", ""),
                        "cross_reference": r.get("cross_reference", ""),
                    })

    return grandparent_nodes, parent_nodes, child_nodes


# ═══════════════════════════════════════════════════════════════
# TIER 1: Domain Graph Discovery
# ═══════════════════════════════════════════════════════════════

GFM_PROMPT = """You are a knowledge graph specialist. Create structured entity tables using graph foundation model (GFM) principles for this web page.

PAGE CONTENT:
{page_text}

Create hierarchical entity tables:

## Grandparent Nodes (Domain Level)
| Node_ID | Node_Name | Entity_Status | Source_Confidence | Cross_Reference |

## Parent Nodes (Category Level)
| Node_ID | Node_Name | Parent_Node_ID | Edge_Type | Entity_Status | Source_Confidence | Cross_Reference |

## Child Nodes (Instance Level)
| Node_ID | Node_Name | Parent_Node_ID | Edge_Type | Entity_Status | Source_Confidence | Cross_Reference |

RULES:
- Node_ID format: GP_01, P_01, C_01
- Cross_Reference: real authority sources (industry standards, organizations, databases) — NOT Wikidata QIDs
- Entity_Status: Verified/Unverified/Ambiguous
- Edge_Type: is_a, part_of, related_to, provides, requires, improves, addresses, has_category
- Extract ALL meaningful entities actually discussed on the page
- Include industry-specific terminology and concepts
- Be thorough — capture the full scope of topics covered
- IMPORTANT: Include TECHNICAL TERMS, MATERIALS, COMPONENTS, and BUILDING SCIENCE concepts as Child Nodes
  Examples: vapor barrier, R-value, fiberglass, cellulose, spray foam, joists, rafters, drywall, HVAC, ductwork
  These go under the relevant Parent Node (e.g. "Vapor barrier" is a child of "Insulation Types")
- Include SPECIFIC LOCATIONS mentioned (cities, neighborhoods, regions) as Child Nodes under a "Service Areas" parent
- Include BRAND NAMES and PRODUCT NAMES mentioned on the page
- Include HEALTH/SAFETY concepts (mold, allergens, hantavirus, etc.) as children of relevant service nodes"""


def run_gfm_on_page(openai_key, url):
    """Run GFM prompt on a single page. Returns (gp_nodes, p_nodes, c_nodes) or None."""
    print(f"  [GFM] Fetching: {url}", file=sys.stderr)
    text = fetch_page_text(url)
    if not text:
        return None

    # Truncate to ~8000 words to capture full page content
    words = text.split()
    if len(words) > 4000:
        text = " ".join(words[:8000])

    prompt = GFM_PROMPT.replace("{page_text}", text)

    print(f"  [GFM] Running GFM prompt ({len(words)} words)...", file=sys.stderr)
    response = call_openai(
        openai_key,
        "You are a knowledge graph specialist. Output markdown tables only.",
        prompt,
        max_tokens=4000,
        json_mode=False  # We want markdown tables, not JSON
    )

    if not response:
        return None

    gp, p, c = parse_gfm_response(response)
    print(f"  [GFM] Parsed: {len(gp)} grandparent, {len(p)} parent, {len(c)} child nodes", file=sys.stderr)
    return gp, p, c


def merge_graphs(all_results):
    """Merge multiple GFM results into a single domain graph, deduplicating by name."""
    merged_gp = {}  # name_lower -> node
    merged_p = {}
    merged_c = {}

    gp_counter = 0
    p_counter = 0
    c_counter = 0

    # Maps old IDs to new IDs for relinking
    id_remap = {}

    for gp_nodes, p_nodes, c_nodes in all_results:
        # Merge grandparent nodes
        for node in gp_nodes:
            key = node["name"].lower().strip()
            if key not in merged_gp:
                gp_counter += 1
                new_id = f"GP_{gp_counter:02d}"
                id_remap[node["id"]] = new_id
                merged_gp[key] = {
                    "id": new_id,
                    "name": node["name"],
                    "status": node["status"],
                    "cross_reference": node.get("cross_reference", ""),
                }
            else:
                id_remap[node["id"]] = merged_gp[key]["id"]

        # Merge parent nodes
        for node in p_nodes:
            key = node["name"].lower().strip()
            parent_id = id_remap.get(node["parent_id"], node["parent_id"])
            if key not in merged_p:
                p_counter += 1
                new_id = f"P_{p_counter:02d}"
                id_remap[node["id"]] = new_id
                merged_p[key] = {
                    "id": new_id,
                    "name": node["name"],
                    "parent_id": parent_id,
                    "edge_type": node.get("edge_type", "related_to"),
                    "status": node["status"],
                    "cross_reference": node.get("cross_reference", ""),
                }
            else:
                id_remap[node["id"]] = merged_p[key]["id"]

        # Merge child nodes
        for node in c_nodes:
            key = node["name"].lower().strip()
            parent_id = id_remap.get(node["parent_id"], node["parent_id"])
            if key not in merged_c:
                c_counter += 1
                new_id = f"C_{c_counter:02d}"
                id_remap[node["id"]] = new_id
                merged_c[key] = {
                    "id": new_id,
                    "name": node["name"],
                    "parent_id": parent_id,
                    "edge_type": node.get("edge_type", "related_to"),
                    "status": node["status"],
                    "cross_reference": node.get("cross_reference", ""),
                }
            else:
                id_remap[node["id"]] = merged_c[key]["id"]

    return list(merged_gp.values()), list(merged_p.values()), list(merged_c.values())


def validate_with_wikidata(nodes):
    """Add QID + wikipedia_url to nodes via Wikidata. Returns updated nodes."""
    print(f"  [Wikidata] Validating {len(nodes)} nodes...", file=sys.stderr)
    
    def _resolve(node):
        result = resolve_wikidata_qid(node["name"])
        if result:
            node["qid"] = result.get("qid", "")
            node["wikipedia_url"] = result.get("wikipedia_url", "")
        else:
            node["qid"] = ""
            node["wikipedia_url"] = ""
        return node

    with ThreadPoolExecutor(max_workers=10) as pool:
        futures = {pool.submit(_resolve, n): n for n in nodes}
        for f in as_completed(futures):
            try:
                f.result()
            except:
                pass

    resolved = sum(1 for n in nodes if n.get("qid"))
    print(f"  [Wikidata] Resolved {resolved}/{len(nodes)} nodes", file=sys.stderr)
    return nodes


def discover_domain_graph(openai_key, urls, cache_path):
    """Tier 1: Run GFM on multiple pages, merge, validate, save."""
    print(f"\n{'='*60}", file=sys.stderr)
    print(f"TIER 1: Domain Graph Discovery ({len(urls)} URLs)", file=sys.stderr)
    print(f"{'='*60}", file=sys.stderr)

    all_results = []
    for url in urls:
        result = run_gfm_on_page(openai_key, url)
        if result:
            all_results.append(result)
        time.sleep(0.5)  # Rate limit

    if not all_results:
        print("ERROR: No pages could be analyzed", file=sys.stderr)
        return None

    # Merge
    print(f"\n  Merging {len(all_results)} page graphs...", file=sys.stderr)
    gp_nodes, p_nodes, c_nodes = merge_graphs(all_results)
    print(f"  Merged: {len(gp_nodes)} GP, {len(p_nodes)} P, {len(c_nodes)} C nodes", file=sys.stderr)

    # Wikidata validation for GP + P nodes only
    gp_nodes = validate_with_wikidata(gp_nodes)
    p_nodes = validate_with_wikidata(p_nodes)

    # Extract domain from first URL
    domain = urlparse(urls[0]).netloc.replace("www.", "")

    graph = {
        "domain": domain,
        "created": str(date.today()),
        "discovery_urls": urls,
        "grandparent_nodes": gp_nodes,
        "parent_nodes": p_nodes,
        "child_nodes": c_nodes,
    }

    # Save
    cache_file = Path(cache_path)
    cache_file.parent.mkdir(parents=True, exist_ok=True)
    with open(cache_file, "w", encoding="utf-8") as f:
        json.dump(graph, f, indent=2, ensure_ascii=False)
    print(f"\n  Domain graph saved to {cache_path}", file=sys.stderr)
    print(f"  Total nodes: {len(gp_nodes) + len(p_nodes) + len(c_nodes)}", file=sys.stderr)

    return graph


# ═══════════════════════════════════════════════════════════════
# TIER 2: Page Scan (NLP → Graph Mapping)
# ═══════════════════════════════════════════════════════════════

def simple_stem(word):
    """Very basic stemming: strip trailing s/es/ing/ed."""
    w = word.lower().strip()
    if w.endswith("ing") and len(w) > 5:
        return w[:-3]
    if w.endswith("ed") and len(w) > 4:
        return w[:-2]
    if w.endswith("ies") and len(w) > 4:
        return w[:-3] + "y"
    if w.endswith("es") and len(w) > 4:
        return w[:-2]
    if w.endswith("s") and len(w) > 3 and not w.endswith("ss"):
        return w[:-1]
    return w


def fuzzy_match_to_graph(entity_name, graph):
    """Try to match an NLP entity name to a graph node.
    Returns (node_id, level, node) or (None, None, None).
    """
    name_lower = entity_name.lower().strip()
    name_stem = simple_stem(name_lower)

    # Build lookup: all nodes with level info
    all_nodes = []
    for n in graph.get("grandparent_nodes", []):
        all_nodes.append((n, "grandparent"))
    for n in graph.get("parent_nodes", []):
        all_nodes.append((n, "parent"))
    for n in graph.get("child_nodes", []):
        all_nodes.append((n, "child"))

    best_match = None
    best_score = 0

    for node, level in all_nodes:
        node_name = node["name"].lower().strip()
        node_stem = simple_stem(node_name)

        # 1. Exact match (case-insensitive)
        if name_lower == node_name:
            return node["id"], level, node

        # 2. Stem match
        if name_stem == node_stem:
            return node["id"], level, node

        # 3. Substring containment (entity in node or node in entity)
        if len(name_lower) > 3 and name_lower in node_name:
            score = len(name_lower) / len(node_name)
            if score > best_score and score > 0.4:
                best_score = score
                best_match = (node["id"], level, node)
        elif len(node_name) > 3 and node_name in name_lower:
            score = len(node_name) / len(name_lower)
            if score > best_score and score > 0.4:
                best_score = score
                best_match = (node["id"], level, node)

        # 4. SequenceMatcher fuzzy
        ratio = SequenceMatcher(None, name_lower, node_name).ratio()
        if ratio > best_score and ratio > 0.7:
            best_score = ratio
            best_match = (node["id"], level, node)

    if best_match:
        return best_match

    return None, None, None


def _choose_better_graph_label(existing_name, candidate_name):
    existing = (existing_name or '').strip()
    candidate = (candidate_name or '').strip()
    if not existing:
        return candidate
    if not candidate:
        return existing
    if len(candidate.split()) > len(existing.split()):
        return candidate
    if len(candidate) > len(existing):
        return candidate
    return existing


def _merge_mapped_scan_entities(primary_entities, secondary_entities, primary_provider, secondary_provider):
    merged = {}
    order = []

    def _ingest(rows, provider_name):
        for row in rows or []:
            graph_node_id = row.get('graph_node_id')
            key = graph_node_id or _entity_merge_key(row.get('entity', ''))
            if not key:
                continue
            if key not in merged:
                item = dict(row)
                item['source_providers'] = [provider_name]
                merged[key] = item
                order.append(key)
                continue

            existing = merged[key]
            if provider_name not in existing['source_providers']:
                existing['source_providers'].append(provider_name)
            existing['count'] = max(int(existing.get('count', 0) or 0), int(row.get('count', 0) or 0))
            existing['salience'] = max(float(existing.get('salience', 0.0) or 0.0), float(row.get('salience', 0.0) or 0.0))
            existing['entity'] = _choose_better_graph_label(existing.get('entity', ''), row.get('entity', ''))
            if not existing.get('wikipedia_url') and row.get('wikipedia_url'):
                existing['wikipedia_url'] = row.get('wikipedia_url')
            if not existing.get('qid') and row.get('qid'):
                existing['qid'] = row.get('qid')
            if not existing.get('cross_reference') and row.get('cross_reference'):
                existing['cross_reference'] = row.get('cross_reference')

    _ingest(primary_entities, primary_provider)
    _ingest(secondary_entities, secondary_provider)

    rows = [merged[key] for key in order]
    for row in rows:
        row['support_score'] = len(row.get('source_providers', [])) + (1 if primary_provider in row.get('source_providers', []) else 0)
    rows.sort(key=lambda x: (-x.get('support_score', 0), -x.get('count', 0), -x.get('salience', 0.0), (x.get('entity') or '').lower()))
    return rows


def _merge_unmapped_scan_entities(primary_unmapped, secondary_unmapped):
    merged = {}
    for row in (primary_unmapped or []) + (secondary_unmapped or []):
        key = _entity_merge_key(row.get('name', ''))
        if not key:
            continue
        if key not in merged:
            merged[key] = dict(row)
        else:
            merged[key]['count'] = max(int(merged[key].get('count', 0) or 0), int(row.get('count', 0) or 0))
            merged[key]['salience'] = max(float(merged[key].get('salience', 0.0) or 0.0), float(row.get('salience', 0.0) or 0.0))
            if not merged[key].get('wiki_url') and row.get('wiki_url'):
                merged[key]['wiki_url'] = row.get('wiki_url')
    rows = list(merged.values())
    rows.sort(key=lambda x: (-x.get('count', 0), -x.get('salience', 0.0), (x.get('name') or '').lower()))
    return rows


def scan_page(gcp_key, openai_key, url, graph, entity_provider="gcp", textrazor_key=None):
    """Tier 2: Scan a page using the configured entity provider, map to cached graph."""
    print(f"\n  [SCAN] {url}", file=sys.stderr)
    text = fetch_page_text(url)
    if not text:
        return None

    word_count = len(text.split())
    mapped = []
    unmapped = []

    if entity_provider == "textrazor":
        print(f"  [SCAN] {word_count} words. Running TextRazor...", file=sys.stderr)
        raw = analyze_entities_textrazor(textrazor_key, text=text, url=url)
        if raw is None:
            return None
        filtered = filter_textrazor_entities(raw, text)
        print(f"  [SCAN] {len(filtered)} filtered entities from TextRazor", file=sys.stderr)
        mapped_result = map_filtered_entities_to_graph(filtered, graph)
        mapped = mapped_result.get("entities", [])
        unmapped = mapped_result.get("unmapped_entities", [])
    elif entity_provider == "combined":
        print(f"  [SCAN] {word_count} words. Running GCP + TextRazor...", file=sys.stderr)
        if not gcp_key and not textrazor_key:
            return None

        gcp_mapped = []
        gcp_unmapped = []
        tr_mapped = []
        tr_unmapped = []

        if gcp_key:
            gcp_raw = analyze_entities_nlp(gcp_key, text)
            if gcp_raw is None:
                return None
            gcp_filtered = filter_nlp_entities(gcp_raw)
            print(f"  [SCAN] {len(gcp_filtered)} filtered entities from NLP", file=sys.stderr)
            gcp_result = map_filtered_entities_to_graph(gcp_filtered, graph)
            gcp_mapped = gcp_result.get("entities", [])
            gcp_unmapped = gcp_result.get("unmapped_entities", [])

        if textrazor_key:
            tr_raw = analyze_entities_textrazor(textrazor_key, text=text, url=url)
            if tr_raw:
                tr_filtered = filter_textrazor_entities(tr_raw, text)
                print(f"  [SCAN] {len(tr_filtered)} filtered entities from TextRazor", file=sys.stderr)
                tr_result = map_filtered_entities_to_graph(tr_filtered, graph)
                tr_mapped = tr_result.get("entities", [])
                tr_unmapped = tr_result.get("unmapped_entities", [])

        if gcp_mapped or tr_mapped:
            mapped = _merge_mapped_scan_entities(gcp_mapped, tr_mapped, "gcp", "textrazor")
            unmapped = _merge_unmapped_scan_entities(gcp_unmapped, tr_unmapped)
        elif tr_mapped or tr_unmapped:
            mapped = tr_mapped
            unmapped = tr_unmapped
        else:
            mapped = gcp_mapped
            unmapped = gcp_unmapped
    else:
        print(f"  [SCAN] {word_count} words. Running NLP...", file=sys.stderr)
        raw = analyze_entities_nlp(gcp_key, text)
        if raw is None:
            return None

        filtered = filter_nlp_entities(raw)
        print(f"  [SCAN] {len(filtered)} filtered entities from NLP", file=sys.stderr)
        mapped_result = map_filtered_entities_to_graph(filtered, graph)
        mapped = mapped_result.get("entities", [])
        unmapped = mapped_result.get("unmapped_entities", [])

    print(f"  [SCAN] Mapped: {len(mapped)}, Unmapped: {len(unmapped)}", file=sys.stderr)

    # Tier 3: Gap detection — if >3 unmapped, classify via lightweight LLM
    updated_graph = False
    if len(unmapped) > 3 and openai_key:
        print(f"  [GAP] {len(unmapped)} unmapped entities — running gap detection...", file=sys.stderr)
        new_children = classify_unmapped_entities(openai_key, unmapped, graph)
        if new_children:
            for nc in new_children:
                graph["child_nodes"].append(nc)
            updated_graph = True
            print(f"  [GAP] Added {len(new_children)} new child nodes to graph", file=sys.stderr)

            # Re-map unmapped entities against updated graph
            still_unmapped = []
            for u in unmapped:
                node_id, level, node = fuzzy_match_to_graph(u["name"], graph)
                if node_id:
                    remap_parent = node.get("parent_id")
                    remap_parent_name = ""
                    if remap_parent:
                        for group in (graph.get("grandparent_nodes", []), graph.get("parent_nodes", []), graph.get("child_nodes", [])):
                            matched_parent = next((n for n in group if n.get("id") == remap_parent), None)
                            if matched_parent:
                                remap_parent_name = matched_parent.get("name", "")
                                break
                    mapped.append({
                        "entity": node["name"],
                        "graph_node_id": node_id,
                        "level": level,
                        "count": u["count"],
                        "salience": u["salience"],
                        "type": u["type"],
                        "parent": remap_parent,
                        "parent_name": remap_parent_name,
                        "children": [],
                        "cross_reference": node.get("cross_reference", ""),
                        "wikipedia_url": node.get("wikipedia_url", ""),
                        "qid": node.get("qid", ""),
                        "related_words": node["name"].lower(),
                    })
                else:
                    still_unmapped.append(u)
            unmapped = still_unmapped
            if entity_provider == "combined":
                mapped.sort(key=lambda x: (-x.get("support_score", 0), -x.get("count", 0), -x.get("salience", 0.0), (x.get("entity") or "").lower()))
            else:
                mapped.sort(key=lambda x: -x["count"])

    result = {
        "url": url,
        "word_count": word_count,
        "entities": mapped,
        "unmapped_entities": unmapped,
        "graph_updated": updated_graph,
        "provider": entity_provider,
    }

    return result


def map_filtered_entities_to_graph(filtered_entities, graph):
    mapped = []
    unmapped = []

    for e in filtered_entities:
        node_id, level, node = fuzzy_match_to_graph(e["name"], graph)
        if node_id:
            children = []
            for cn in graph.get("child_nodes", []):
                if cn.get("parent_id") == node_id:
                    children.append(cn["id"])
            for pn in graph.get("parent_nodes", []):
                if pn.get("parent_id") == node_id:
                    children.append(pn["id"])

            parent = node.get("parent_id") if level != "grandparent" else None
            parent_name = ""
            if parent:
                for group in (graph.get("grandparent_nodes", []), graph.get("parent_nodes", []), graph.get("child_nodes", [])):
                    matched_parent = next((n for n in group if n.get("id") == parent), None)
                    if matched_parent:
                        parent_name = matched_parent.get("name", "")
                        break

            mapped.append({
                "entity": node["name"],
                "graph_node_id": node_id,
                "level": level,
                "count": e.get("count", 0),
                "salience": round(float(e.get("salience", 0.0) or 0.0), 4),
                "type": e.get("type", "Thing"),
                "parent": parent,
                "parent_name": parent_name,
                "children": children,
                "cross_reference": node.get("cross_reference", ""),
                "wikipedia_url": node.get("wikipedia_url", "") or e.get("wiki_url", ""),
                "qid": node.get("qid", ""),
                "related_words": node["name"].lower(),
            })
        else:
            if float(e.get("salience", 0.0) or 0.0) > 0.001:
                unmapped.append({
                    "name": e.get("name", ""),
                    "count": e.get("count", 0),
                    "salience": round(float(e.get("salience", 0.0) or 0.0), 4),
                    "type": e.get("type", "Thing"),
                    "wiki_url": e.get("wiki_url", ""),
                })

    node_map = {}
    for m in mapped:
        nid = m["graph_node_id"]
        if nid in node_map:
            node_map[nid]["count"] += m["count"]
            node_map[nid]["salience"] = max(node_map[nid]["salience"], m["salience"])
        else:
            node_map[nid] = m
    mapped = sorted(node_map.values(), key=lambda x: (-x["count"], -x["salience"], x["entity"].lower()))

    return {
        "entities": mapped,
        "unmapped_entities": unmapped,
        "graph_updated": False,
    }


def _entity_merge_key(name):
    return re.sub(r'\s+', ' ', (name or '').strip().lower())


def _merge_entity_rows(primary_entities, secondary_entities, primary_provider, secondary_provider):
    merged = {}
    order = []

    def _ingest(rows, provider_name, is_primary=False):
        for row in rows or []:
            name = row.get("entity", "")
            key = _entity_merge_key(name)
            if not key:
                continue
            if key not in merged:
                item = dict(row)
                item["source_providers"] = [provider_name]
                item["support_score"] = 2 if is_primary else 1
                merged[key] = item
                order.append(key)
                continue

            existing = merged[key]
            if provider_name not in existing["source_providers"]:
                existing["source_providers"].append(provider_name)
            existing["support_score"] = len(existing["source_providers"]) + (1 if primary_provider in existing["source_providers"] else 0)
            existing["count"] = max(int(existing.get("count", 0) or 0), int(row.get("count", 0) or 0))
            existing["relevance_pct"] = max(float(existing.get("relevance_pct", 0) or 0), float(row.get("relevance_pct", 0) or 0))
            existing["raw_salience"] = max(float(existing.get("raw_salience", 0) or 0), float(row.get("raw_salience", 0) or 0))
            if not existing.get("wikipedia_url") and row.get("wikipedia_url"):
                existing["wikipedia_url"] = row.get("wikipedia_url")
            if not existing.get("qid") and row.get("qid"):
                existing["qid"] = row.get("qid")
            if not existing.get("type") and row.get("type"):
                existing["type"] = row.get("type")
            if row.get("theme") == "core":
                existing["theme"] = "core"

    _ingest(primary_entities, primary_provider, is_primary=True)
    _ingest(secondary_entities, secondary_provider, is_primary=False)

    rows = [merged[key] for key in order]
    rows.sort(key=lambda x: (-x.get("support_score", 0), -x.get("count", 0), -x.get("relevance_pct", 0), (x.get("entity") or "").lower()))
    return rows


# ═══════════════════════════════════════════════════════════════
# TIER 3: Gap Detection
# ═══════════════════════════════════════════════════════════════

def classify_unmapped_entities(openai_key, unmapped, graph):
    """Lightweight LLM call to classify unmapped entities into graph hierarchy."""
    # Get existing parent IDs for context
    parents = [f"{n['id']}: {n['name']}" for n in graph.get("parent_nodes", [])]
    gps = [f"{n['id']}: {n['name']}" for n in graph.get("grandparent_nodes", [])]

    entity_list = ", ".join([f"{u['name']} ({u['count']}x)" for u in unmapped[:20]])

    prompt = f"""Given these unmapped entities from a page scan, classify which ones should be added as child nodes to an existing knowledge graph.

EXISTING GRANDPARENT NODES: {'; '.join(gps[:10])}
EXISTING PARENT NODES: {'; '.join(parents[:20])}

UNMAPPED ENTITIES: {entity_list}

Return JSON:
{{
  "new_children": [
    {{"name": "Entity Name", "parent_id": "P_01", "edge_type": "addresses"}}
  ]
}}

RULES:
- Only include entities that are genuinely meaningful concepts (not generic words)
- parent_id must be an existing parent or grandparent node ID
- edge_type: is_a, part_of, related_to, provides, requires, improves, addresses
- Skip generic/noise entities
- Be conservative — only add clear fits"""

    response = call_openai(
        openai_key,
        "You classify entities into knowledge graph hierarchies. Return JSON only.",
        prompt,
        max_tokens=500,
        json_mode=True
    )

    if not response:
        return []

    try:
        data = json.loads(response)
        new_children = data.get("new_children", [])
        # Assign IDs
        existing_c = len(graph.get("child_nodes", []))
        result = []
        for i, nc in enumerate(new_children):
            result.append({
                "id": f"C_{existing_c + i + 1:02d}",
                "name": nc.get("name", ""),
                "parent_id": nc.get("parent_id", ""),
                "edge_type": nc.get("edge_type", "related_to"),
                "status": "Unverified",
                "cross_reference": "",
            })
        return result
    except json.JSONDecodeError:
        return []


# ═══════════════════════════════════════════════════════════════
# COMBINED MODES
# ═══════════════════════════════════════════════════════════════

def run_full(gcp_key, openai_key, urls, cache_path, entity_provider="gcp", textrazor_key=None):
    """Full mode: discover from first 5 URLs, then scan all."""
    discover_urls = urls[:5]
    graph = discover_domain_graph(openai_key, discover_urls, cache_path)
    if not graph:
        return None

    print(f"\n{'='*60}", file=sys.stderr)
    print(f"TIER 2: Page Scan ({len(urls)} URLs)", file=sys.stderr)
    print(f"{'='*60}", file=sys.stderr)

    results = []
    for url in urls:
        result = scan_page(gcp_key, openai_key, url, graph, entity_provider=entity_provider, textrazor_key=textrazor_key)
        if result:
            results.append(result)

    # Save updated graph if modified
    with open(cache_path, "w", encoding="utf-8") as f:
        json.dump(graph, f, indent=2, ensure_ascii=False)

    return {"graph": graph, "scan_results": results}


def run_scan(gcp_key, openai_key, urls, cache_path, entity_provider="gcp", textrazor_key=None):
    """Scan mode: load cached graph, scan pages."""
    cache_file = Path(cache_path)
    if not cache_file.exists():
        print(f"ERROR: Cache file not found: {cache_path}", file=sys.stderr)
        print("Run 'discover' first to build the domain graph.", file=sys.stderr)
        sys.exit(1)

    with open(cache_file, "r", encoding="utf-8") as f:
        graph = json.load(f)

    print(f"\n{'='*60}", file=sys.stderr)
    print(f"TIER 2: Page Scan ({len(urls)} URLs)", file=sys.stderr)
    print(f"Loaded graph: {len(graph.get('grandparent_nodes', []))} GP, "
          f"{len(graph.get('parent_nodes', []))} P, "
          f"{len(graph.get('child_nodes', []))} C nodes", file=sys.stderr)
    print(f"{'='*60}", file=sys.stderr)

    results = []
    for url in urls:
        result = scan_page(gcp_key, openai_key, url, graph, entity_provider=entity_provider, textrazor_key=textrazor_key)
        if result:
            results.append(result)

    # Save updated graph if modified
    any_updated = any(r.get("graph_updated") for r in results)
    if any_updated:
        with open(cache_path, "w", encoding="utf-8") as f:
            json.dump(graph, f, indent=2, ensure_ascii=False)
        print(f"\n  Graph updated and saved to {cache_path}", file=sys.stderr)

    return results


# ═══════════════════════════════════════════════════════════════
# BACKWARDS COMPATIBLE: Single Page Analysis (like V3)
# ═══════════════════════════════════════════════════════════════

def save_entities_to_db(audit_id, url, entities, db_path="data/rankings.db"):
    """Save entity analysis results to database."""
    if not audit_id or not entities:
        return
    
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        # Create table if not exists (defensive)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS page_entities (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                audit_id INTEGER,
                url TEXT,
                entity_name TEXT,
                entity_type TEXT,
                salience REAL,
                mention_count INTEGER,
                wikipedia_url TEXT,
                mid TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(audit_id, url, entity_name)
            )
        """)
        
        # Insert entities
        for entity in entities:
            cursor.execute("""
                INSERT OR REPLACE INTO page_entities 
                (audit_id, page_url, entity_name, entity_type, relevance_pct, mention_count, wikipedia_url, wikidata_qid, run_id, scan_date)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                audit_id,
                url,
                entity.get('entity', ''),
                entity.get('type', ''),
                entity.get('relevance_pct', 0),  # Keep as percentage
                entity.get('count', 0),
                entity.get('wikipedia_url', ''),
                entity.get('qid', ''),
                f"audit_{audit_id}",  # run_id
                datetime.now().isoformat()  # scan_date
            ))
        
        conn.commit()
        conn.close()
        print(f"  ✓ Saved {len(entities)} entities to database", file=sys.stderr)
    except Exception as e:
        print(f"  ✗ DB save error: {e}", file=sys.stderr)


def analyze_single_v4(gcp_key, openai_key, url, audit_id=None, db_path="data/rankings.db", entity_provider="gcp", textrazor_key=None):
    """Single page analysis — backwards compatible with V3 output format.
    Runs GFM + NLP + Wikidata on one page, returns flat entity list + hierarchy.
    """
    print(f"\n{'='*60}", file=sys.stderr)
    print(f"V4 Single Page Analysis", file=sys.stderr)
    print(f"{'='*60}", file=sys.stderr)

    # Step 1: Fetch page
    text = fetch_page_text(url)
    if not text:
        return None
    word_count = len(text.split())
    classification = classify_page(gcp_key, text) if gcp_key else {"categories": [], "keywords": []}

    # Step 2: Run GFM for hierarchy
    gfm_result = run_gfm_on_page(openai_key, url)

    # Step 3: Run NLP for counts
    raw = None
    filtered = []
    relations = []
    provider_version = "v4_hybrid"
    secondary_provider_entities = []
    secondary_provider_used = []
    if entity_provider == "textrazor":
        raw = analyze_entities_textrazor(textrazor_key, text=text, url=url)
        if raw is None:
            return None
        filtered = filter_textrazor_entities(raw, text)
        relations = filter_textrazor_relations(raw)
        provider_version = "v4_textrazor_preview"
    elif entity_provider == "combined":
        provider_version = "v4_combined_preview"
        if not textrazor_key and not gcp_key:
            return None

        if textrazor_key:
            raw = analyze_entities_textrazor(textrazor_key, text=text, url=url)
            if raw:
                filtered = filter_textrazor_entities(raw, text)
                relations = filter_textrazor_relations(raw)
                secondary_provider_used.append("textrazor")

        if gcp_key:
            gcp_raw = analyze_entities_nlp(gcp_key, text)
            if gcp_raw is None:
                return None
            raw = gcp_raw
            filtered = filter_nlp_entities(gcp_raw)
            secondary_provider_used.insert(0, "gcp")
        elif not filtered:
            return None
    else:
        raw = analyze_entities_nlp(gcp_key, text)
        if raw is None:
            return None
        filtered = filter_nlp_entities(raw)

    # Step 4: If GFM worked, build mini graph and map
    hierarchy = None
    graph = None
    if gfm_result:
        gp, p, c = gfm_result
        # Validate top nodes with Wikidata
        gp = validate_with_wikidata(gp)
        p = validate_with_wikidata(p)

        hierarchy = {
            "grandparent_nodes": gp,
            "parent_nodes": p,
            "child_nodes": c,
        }
        graph = {
            "domain": urlparse(url).netloc.replace("www.", ""),
            "created": str(date.today()),
            "discovery_urls": [url],
            "grandparent_nodes": gp,
            "parent_nodes": p,
            "child_nodes": c,
        }

    # Step 5: Build entity list (prefer graph-mapped entities, fallback to raw provider output)
    entities = []
    if graph and entity_provider == "gcp":
        scan_result = scan_page(gcp_key, openai_key, url, graph)
        if scan_result and scan_result.get("entities"):
            entities = build_single_page_entities_from_graph(scan_result, graph, classification, text)
    elif graph and entity_provider == "textrazor":
        scan_result = map_filtered_entities_to_graph(filtered, graph)
        if scan_result and scan_result.get("entities"):
            entities = build_single_page_entities_from_graph(scan_result, graph, classification, text)
    elif graph and entity_provider == "combined":
        if gcp_key:
            scan_result = scan_page(gcp_key, openai_key, url, graph)
            if scan_result and scan_result.get("entities"):
                entities = build_single_page_entities_from_graph(scan_result, graph, classification, text)
        if textrazor_key and raw and isinstance(raw, dict):
            textrazor_filtered = filter_textrazor_entities(raw, text) if not secondary_provider_entities else []
            if not textrazor_filtered and textrazor_key:
                textrazor_raw = analyze_entities_textrazor(textrazor_key, text=text, url=url)
                textrazor_filtered = filter_textrazor_entities(textrazor_raw, text) if textrazor_raw else []
            tr_scan_result = map_filtered_entities_to_graph(textrazor_filtered, graph)
            if tr_scan_result and tr_scan_result.get("entities"):
                secondary_provider_entities = build_single_page_entities_from_graph(tr_scan_result, graph, classification, text)
        entities = _merge_entity_rows(entities, secondary_provider_entities, "gcp", "textrazor") if entities or secondary_provider_entities else []

    raw_clean_entities = build_single_page_entities_from_raw(filtered, text)
    if entities and entity_provider == "gcp":
        seen = {((e.get("entity") or "").strip().lower()) for e in entities}
        for raw_entity in raw_clean_entities:
            key = ((raw_entity.get("entity") or "").strip().lower())
            if key in seen:
                continue
            entities.append(raw_entity)
            seen.add(key)
        entities.sort(key=lambda x: (-x.get("count", 0), -x.get("relevance_pct", 0), (x.get("entity") or "").lower()))
        entities = entities[:65]
    elif entities and entity_provider == "textrazor":
        entities = entities[:40]
    elif entity_provider == "combined":
        if not entities:
            entities = raw_clean_entities
        for entity in entities:
            if "source_providers" not in entity:
                entity["source_providers"] = secondary_provider_used[:] if secondary_provider_used else ["textrazor"]
                entity["support_score"] = len(entity["source_providers"])
        entities = entities[:50]

    if not entities:
        entities = raw_clean_entities

    result = {
        "type": "single_page_entity_analysis",
        "url": url,
        "word_count": word_count,
        "total_raw_entities": len(raw.get("entities", [])) if isinstance(raw, dict) else len(raw),
        "entity_count": len(entities),
        "version": provider_version,
        "provider": entity_provider,
        "entities": entities,
        "classification": classification,
    }
    if hierarchy:
        result["hierarchy"] = hierarchy
    if relations:
        result["relations"] = relations
    if entity_provider == "combined":
        result["providers_used"] = secondary_provider_used or (["textrazor"] if textrazor_key else [])

    # Save to database if audit_id provided
    if audit_id:
        save_entities_to_db(audit_id, url, entities, db_path)

    return result


# ─── CLI ───
def main():
    parser = argparse.ArgumentParser(description="Entity Analyzer V4 — Hybrid GFM + NLP")
    sub = parser.add_subparsers(dest="command")

    # discover
    p = sub.add_parser("discover", help="Tier 1: Build domain graph from representative URLs")
    p.add_argument("--urls", nargs="+", required=True, help="3-5 representative URLs")
    p.add_argument("--cache", required=True, help="Path to save domain graph JSON")
    p.add_argument("--crawl", help="Optional crawl JSON path for offline text")

    # scan
    p = sub.add_parser("scan", help="Tier 2: Scan pages against cached domain graph")
    p.add_argument("--urls", nargs="+", required=True, help="URLs to scan")
    p.add_argument("--cache", required=True, help="Path to cached domain graph JSON")
    p.add_argument("--output", "-o", help="Save results to JSON")
    p.add_argument("--crawl", help="Optional crawl JSON path for offline text")
    p.add_argument("--entity-provider", choices=["gcp", "textrazor", "combined"], default="gcp", help="Entity extraction provider to use for scan mode")

    # full
    p = sub.add_parser("full", help="Combined: discover + scan all URLs")
    p.add_argument("--urls", nargs="+", required=True, help="URLs (first 5 for discovery)")
    p.add_argument("--cache", required=True, help="Path to save domain graph JSON")
    p.add_argument("--output", "-o", help="Save results to JSON")
    p.add_argument("--crawl", help="Optional crawl JSON path for offline text")
    p.add_argument("--entity-provider", choices=["gcp", "textrazor", "combined"], default="gcp", help="Entity extraction provider to use for full-mode scan phase")

    # analyze (backwards compatible)
    p = sub.add_parser("analyze", help="Single page analysis (V3-compatible)")
    p.add_argument("--url", required=True)
    p.add_argument("--output", "-o")
    p.add_argument("--audit-id", type=int, help="Audit ID for database storage")
    p.add_argument("--db", default="data/rankings.db", help="Database path")
    p.add_argument("--entity-provider", choices=["gcp", "textrazor", "combined", "compare"], default="gcp", help="Entity extraction provider to use for analyze mode")

    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        sys.exit(1)

    gcp_key, openai_key, textrazor_key = load_api_keys()

    # Optional offline mode: use text from crawl JSON instead of live fetching
    if getattr(args, 'crawl', None):
        load_crawl_text_index(args.crawl)

    if args.command == "discover":
        if not openai_key:
            print("ERROR: OpenAI API key not found for discover", file=sys.stderr)
            sys.exit(1)
        result = discover_domain_graph(openai_key, args.urls, args.cache)
        if result:
            print(json.dumps(result, indent=2, ensure_ascii=False))

    elif args.command == "scan":
        if args.entity_provider == "gcp" and not gcp_key:
            print("ERROR: GCP_API_KEY not found for scan --entity-provider gcp", file=sys.stderr)
            sys.exit(1)
        if args.entity_provider == "textrazor" and not textrazor_key:
            print("ERROR: TEXTRAZOR_API_KEY not found for scan --entity-provider textrazor", file=sys.stderr)
            sys.exit(1)
        if args.entity_provider == "combined" and not (gcp_key or textrazor_key):
            print("ERROR: Neither GCP_API_KEY nor TEXTRAZOR_API_KEY found for scan --entity-provider combined", file=sys.stderr)
            sys.exit(1)
        results = run_scan(gcp_key, openai_key, args.urls, args.cache, entity_provider=args.entity_provider, textrazor_key=textrazor_key)
        if results:
            output = json.dumps(results, indent=2, ensure_ascii=False)
            print(output)
            if args.output:
                with open(args.output, "w", encoding="utf-8") as f:
                    f.write(output)
                print(f"\n  Saved to {args.output}", file=sys.stderr)

    elif args.command == "full":
        if not openai_key:
            print("ERROR: OpenAI API key not found for full", file=sys.stderr)
            sys.exit(1)
        if args.entity_provider == "gcp" and not gcp_key:
            print("ERROR: GCP_API_KEY not found for full --entity-provider gcp", file=sys.stderr)
            sys.exit(1)
        if args.entity_provider == "textrazor" and not textrazor_key:
            print("ERROR: TEXTRAZOR_API_KEY not found for full --entity-provider textrazor", file=sys.stderr)
            sys.exit(1)
        if args.entity_provider == "combined" and not (gcp_key or textrazor_key):
            print("ERROR: Neither GCP_API_KEY nor TEXTRAZOR_API_KEY found for full --entity-provider combined", file=sys.stderr)
            sys.exit(1)
        result = run_full(gcp_key, openai_key, args.urls, args.cache, entity_provider=args.entity_provider, textrazor_key=textrazor_key)
        if result:
            output = json.dumps(result, indent=2, ensure_ascii=False)
            print(output)
            if args.output:
                with open(args.output, "w", encoding="utf-8") as f:
                    f.write(output)
                print(f"\n  Saved to {args.output}", file=sys.stderr)

    elif args.command == "analyze":
        if args.entity_provider == "compare":
            compare_result = {
                "type": "single_page_entity_analysis_compare",
                "url": args.url,
                "version": "v4_provider_compare",
                "providers": {},
            }
            if gcp_key:
                compare_result["providers"]["gcp"] = analyze_single_v4(gcp_key, openai_key, args.url, None, args.db, entity_provider="gcp", textrazor_key=textrazor_key)
            else:
                compare_result["providers"]["gcp"] = {"available": False, "error": "GCP_API_KEY not configured"}
            if textrazor_key:
                compare_result["providers"]["textrazor"] = analyze_single_v4(gcp_key, openai_key, args.url, None, args.db, entity_provider="textrazor", textrazor_key=textrazor_key)
            else:
                compare_result["providers"]["textrazor"] = {"available": False, "error": "TEXTRAZOR_API_KEY not configured"}
            result = compare_result
        else:
            if args.entity_provider == "gcp" and not gcp_key:
                print("ERROR: GCP_API_KEY not found for analyze --entity-provider gcp", file=sys.stderr)
                sys.exit(1)
            if args.entity_provider == "textrazor" and not textrazor_key:
                print("ERROR: TEXTRAZOR_API_KEY not found for analyze --entity-provider textrazor", file=sys.stderr)
                sys.exit(1)
            if args.entity_provider == "combined" and not (gcp_key or textrazor_key):
                print("ERROR: Neither GCP_API_KEY nor TEXTRAZOR_API_KEY found for analyze --entity-provider combined", file=sys.stderr)
                sys.exit(1)
            result = analyze_single_v4(gcp_key, openai_key, args.url, args.audit_id, args.db, entity_provider=args.entity_provider, textrazor_key=textrazor_key)
        if result:
            output = json.dumps(result, indent=2, ensure_ascii=False)
            print(output)
            if args.output:
                with open(args.output, "w", encoding="utf-8") as f:
                    f.write(output)
                print(f"\n  Saved to {args.output}", file=sys.stderr)
        else:
            sys.exit(1)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding='utf-8')
    main()
