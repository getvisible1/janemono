#!/usr/bin/env python3
"""
Classic Entity Analyzer core.
Restores the original 4-toolbox behavior [REDACTED_NAME] remembers:
- Single Page
- Competitive Analysis
- Local Entities
- Machine ID Lookup

This is intentionally V2-style, with Wikidata-enhanced entity processing and
simple JSON-returning functions that a local server can call.
"""

from __future__ import annotations

import json
import math
import re
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import requests
import urllib3
from bs4 import BeautifulSoup

try:
    import entity_analyzer as audit_entity_engine
except ModuleNotFoundError:
    from tools import entity_analyzer as audit_entity_engine

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
sys.stdout.reconfigure(encoding="utf-8")

SOAX_PROXY = "http://package-255977-sessionid-DFTZqieJqn3xmdox-sessionlength-300:[EMAIL_REDACTED]:5000"
ALWAYS_PROXY = ["[REDACTED_NAME]company.com"]

WIKIDATA_API = "[URL_REDACTED]"
WIKIPEDIA_API = "[URL_REDACTED]"
NLP_URL = "[URL_REDACTED]"
CLASSIFY_URL = "[URL_REDACTED]"
KG_URL = "[URL_REDACTED]"
GEOCODE_URL = "[URL_REDACTED]"
PLACES_URL = "[URL_REDACTED]"

MAX_ENTITIES = 65
SKIP_TYPES = {"NUMBER", "PRICE", "DATE", "ADDRESS", "PHONE_NUMBER"}
TYPE_MAP = {
    "PERSON": "Person",
    "LOCATION": "Place",
    "ORGANIZATION": "Organization",
    "EVENT": "Event",
    "WORK_OF_ART": "Thing",
    "CONSUMER_GOOD": "Thing",
    "OTHER": "Thing",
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
    "step", "step 1", "step 2", "step 3", "success", "team", "visitor", "client",
    "letter", "state", "case", "collection", "office", "action", "goods", "sales",
    "page", "section", "list", "group", "number", "rate", "process", "practice",
    "approach", "method", "telephone call", "letter (alphabet)", "collector",
    "someone", "name", "inquiry", "partner", "location", "sale", "start",
}

NAV_JUNK_PATTERNS = re.compile(
    r'(about\s+partners|practice\s+areas|contact\s+articles|'
    r'fees\s+practice|areas\s+collections|areas\s+agreements|'
    r'buffalo\s+about|county\s+statewide|request\s+information|'
    r'cookie\s+consent|cookielawinfo)',
    re.I,
)

CONTENT_SELECTORS = [
    'main', 'article', '[role="main"]', '.entry-content',
    '.page-content', '.post-content', '.content-area',
    '#content', '#main-content', '.main-content', '.site-content',
]


def load_gcp_api_key() -> str:
    cred_path = Path(__file__).parent.parent / ".credentials"
    with open(cred_path, "r", encoding="utf-8") as f:
        for line in f:
            if line.strip().startswith("GCP_API_KEY="):
                return line.strip().split("=", 1)[1]
    raise RuntimeError("GCP_API_KEY not found in .credentials")


def load_audit_api_keys() -> tuple[str, str]:
    return audit_entity_engine.load_api_keys()


def needs_proxy(url: str) -> bool:
    return any(domain in url for domain in ALWAYS_PROXY)


def extract_text_from_html(html: str) -> str:
    soup = BeautifulSoup(html, "lxml")

    for tag in ["script", "style", "noscript", "svg", "iframe"]:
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

    for tag in ["nav", "footer"]:
        for el in content_el.find_all(tag):
            if content_el in el.descendants:
                continue
            el.decompose()

    text = content_el.get_text(separator=" ", strip=True)
    return re.sub(r"\s+", " ", text).strip()


def fetch_page_text(url: str) -> str | None:
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }
    proxies = {"http": SOAX_PROXY, "https": SOAX_PROXY}

    try:
        if needs_proxy(url):
            r = requests.get(url, headers=headers, timeout=30, verify=False, proxies=proxies)
        else:
            r = requests.get(url, headers=headers, timeout=20, verify=False)
            if r.status_code in (403, 503) or len(r.text) < 500:
                r = requests.get(url, headers=headers, timeout=30, verify=False, proxies=proxies)
        r.raise_for_status()
        return extract_text_from_html(r.text)
    except Exception:
        return None


def classify_page(api_key: str, text: str) -> dict[str, Any]:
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
            keywords.extend(
                [w for w in re.sub(r"/", " ", cat["name"].lower()).split() if len(w) > 2]
            )
        return {"categories": categories, "keywords": sorted(set(keywords))}
    except Exception:
        return {"categories": [], "keywords": []}


def analyze_entities_raw(api_key: str, text: str) -> list[dict[str, Any]] | None:
    payload = {
        "document": {"type": "PLAIN_TEXT", "content": text[:50000]},
        "encodingType": "UTF8",
    }
    r = requests.post(f"{NLP_URL}?key={api_key}", json=payload, timeout=60)
    if r.status_code != 200:
        return None
    return r.json().get("entities", [])


def wikidata_search(query: str, limit: int = 3) -> list[dict[str, str]]:
    try:
        params = {
            "action": "wbsearchentities",
            "format": "json",
            "language": "en",
            "search": query,
            "limit": limit,
        }
        r = requests.get(WIKIDATA_API, params=params, timeout=5, headers={"User-Agent": "[REDACTED_NAME]-SEO-Tool/1.0"})
        if r.status_code != 200:
            return []
        return [
            {"qid": item["id"], "label": item.get("label", ""), "description": item.get("description", "")}
            for item in r.json().get("search", [])
        ]
    except Exception:
        return []


def wikipedia_url_to_qid(wiki_url: str) -> str | None:
    try:
        title = wiki_url.split("/wiki/")[-1].replace("_", " ")
        params = {"action": "query", "format": "json", "titles": title, "prop": "pageprops"}
        r = requests.get(WIKIPEDIA_API, params=params, timeout=5, headers={"User-Agent": "[REDACTED_NAME]-SEO-Tool/1.0"})
        if r.status_code != 200:
            return None
        pages = r.json().get("query", {}).get("pages", {})
        for page in pages.values():
            qid = page.get("pageprops", {}).get("wikibase_item")
            if qid:
                return qid
    except Exception:
        return None
    return None


def wikipedia_search(query: str) -> dict[str, str] | None:
    try:
        params = {"action": "query", "list": "search", "srsearch": query, "srlimit": 3, "format": "json"}
        r = requests.get(WIKIPEDIA_API, params=params, timeout=5, headers={"User-Agent": "[REDACTED_NAME]-SEO-Tool/1.0"})
        if r.status_code != 200:
            return None
        results = r.json().get("query", {}).get("search", [])
        if not results:
            return None
        q = query.lower().rstrip("s")
        for result in results:
            title = result["title"]
            t = title.lower()
            if q == t or q == t.rstrip("s") or t == query.lower() or (t.startswith(q) and len(t) - len(q) <= 3):
                return {"name": title, "wikipedia_url": f"[URL_REDACTED]' ', '_')}"}
    except Exception:
        return None
    return None


def wikidata_get_entity(qid: str) -> dict[str, Any] | None:
    try:
        params = {
            "action": "wbgetentities",
            "format": "json",
            "ids": qid,
            "props": "aliases|labels|descriptions|claims|sitelinks",
            "languages": "en",
        }
        r = requests.get(WIKIDATA_API, params=params, timeout=5, headers={"User-Agent": "[REDACTED_NAME]-SEO-Tool/1.0"})
        if r.status_code != 200:
            return None
        source = r.json().get("entities", {}).get(qid)
        if not source:
            return None
        labels = source.get("labels", {})
        descriptions = source.get("descriptions", {})
        aliases = source.get("aliases", {}).get("en", [])
        sitelinks = source.get("sitelinks", {})
        wiki_url = ""
        if "enwiki" in sitelinks:
            wiki_title = sitelinks["enwiki"]["title"]
            wiki_url = f"[URL_REDACTED]' ', '_')}"
        claims = source.get("claims", {})
        google_id = ""
        for prop in ["P2671", "P646"]:
            if prop in claims:
                try:
                    google_id = claims[prop][0]["mainsnak"]["datavalue"]["value"]
                    break
                except Exception:
                    pass
        return {
            "qid": qid,
            "name": labels.get("en", {}).get("value", ""),
            "description": descriptions.get("en", {}).get("value", ""),
            "surface_forms": [a["value"] for a in aliases],
            "wikipedia_url": wiki_url,
            "google_id": google_id,
        }
    except Exception:
        return None


def enrich_entity_with_wikidata(entity_name: str, wiki_url: str = "") -> dict[str, Any] | None:
    qid = wikipedia_url_to_qid(wiki_url) if wiki_url and "/wiki/" in wiki_url else None
    if not qid:
        wiki_result = wikipedia_search(entity_name)
        if wiki_result:
            qid = wikipedia_url_to_qid(wiki_result["wikipedia_url"])
            if not qid:
                return {
                    "qid": "",
                    "name": wiki_result["name"],
                    "description": "",
                    "surface_forms": [],
                    "wikipedia_url": wiki_result["wikipedia_url"],
                    "google_id": "",
                }
    if not qid:
        results = wikidata_search(entity_name, limit=5)
        name_lower = entity_name.lower().strip()
        for result in results:
            label_lower = result["label"].lower().strip()
            if label_lower == name_lower or label_lower.rstrip("s") == name_lower.rstrip("s"):
                qid = result["qid"]
                break
    if not qid:
        return None
    return wikidata_get_entity(qid)


def score_theme_relevance(entities: list[dict[str, Any]], classification: dict[str, Any]) -> list[dict[str, Any]]:
    if not entities:
        return entities
    core_names = [e["entity"].lower() for e in entities[:3]]
    core_types = list({e["type"] for e in entities[:5]})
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
        if idx < 3:
            theme = "core"
        elif entity["raw_salience"] >= 0.03:
            theme = "relevant"
        else:
            overlap = any(word in theme_words for word in name_words)
            type_match = entity["type"] in core_types
            has_wiki = bool(entity.get("wikipedia_url"))
            if overlap:
                theme = "relevant"
            elif type_match and has_wiki:
                theme = "relevant"
            elif entity["raw_salience"] < 0.005 and not overlap and not has_wiki:
                theme = "off-topic"
            else:
                theme = "unsure"
        scored.append({**entity, "theme": theme})
    return scored


def process_entities_v2(raw_entities: list[dict[str, Any]]) -> list[dict[str, Any]]:
    raw_entities = sorted(raw_entities, key=lambda x: x.get("salience", 0), reverse=True)

    filtered = []
    for entity in raw_entities:
        etype = entity.get("type", "")
        name = entity.get("name", "").strip()
        if etype in SKIP_TYPES:
            continue
        if re.search(r"[^\x00-\x7f]", name):
            continue
        if NAV_JUNK_PATTERNS.search(name):
            continue
        if len(name.split()) > 4 or len(name) <= 1:
            continue
        if name.lower() in STOP_ENTITIES:
            continue
        filtered.append(entity)

    unique_names = {}
    for entity in filtered:
        wiki_url = entity.get("metadata", {}).get("wikipedia_url", "")
        name = entity.get("name", "").strip()
        key = wiki_url if wiki_url else name.lower()
        if key not in unique_names:
            unique_names[key] = {"name": name, "wiki_url": wiki_url}

    wikidata_cache: dict[str, dict[str, Any]] = {}
    lookup_items = list(unique_names.items())[:80]
    with ThreadPoolExecutor(max_workers=15) as pool:
        futures = {pool.submit(enrich_entity_with_wikidata, info["name"], info["wiki_url"]): key for key, info in lookup_items}
        for future in as_completed(futures):
            key = futures[future]
            try:
                result = future.result()
                if result:
                    wikidata_cache[key] = result
            except Exception:
                pass

    qid_groups: dict[str, dict[str, Any]] = defaultdict(lambda: {
        "name": "",
        "type": "",
        "salience": 0.0,
        "mentions": 0,
        "wikipedia_url": "",
        "qid": "",
        "surface_forms": set(),
        "page_mentions": set(),
    })

    for entity in filtered:
        name = entity.get("name", "").strip()
        wiki_url = entity.get("metadata", {}).get("wikipedia_url", "")
        lookup_key = wiki_url if wiki_url else name.lower()
        wd = wikidata_cache.get(lookup_key)
        group_key = wd["qid"] if wd and wd.get("qid") else (wiki_url if wiki_url else f"name:{name.lower()}")
        group = qid_groups[group_key]

        if not group["name"]:
            if wd and wd.get("name"):
                group["name"] = wd["name"]
            elif wiki_url and "/wiki/" in wiki_url:
                group["name"] = wiki_url.split("/wiki/")[-1].replace("_", " ")
            else:
                group["name"] = name
            group["type"] = TYPE_MAP.get(entity.get("type", ""), "Thing")
            if wd:
                group["wikipedia_url"] = wd.get("wikipedia_url", "") or wiki_url
                group["qid"] = wd.get("qid", "")
                for sf in wd.get("surface_forms", []):
                    group["surface_forms"].add(sf.lower())
            else:
                group["wikipedia_url"] = wiki_url

        group["salience"] += entity.get("salience", 0)
        group["mentions"] += len(entity.get("mentions", []))
        for mention in entity.get("mentions", []):
            word = mention.get("text", {}).get("content", "").strip()
            if word:
                group["page_mentions"].add(word.lower())

    raw_list = []
    for group in qid_groups.values():
        canon_name = group["name"].lower()
        base_name = re.sub(r"\s*\(.*\)", "", canon_name).strip()
        if base_name in STOP_ENTITIES or canon_name in STOP_ENTITIES:
            continue

        related = set()
        for mention in group["page_mentions"]:
            if mention != canon_name and mention != base_name:
                related.add(mention)
        for sf in group["surface_forms"]:
            if sf == canon_name or sf == base_name:
                continue
            if len(sf) > 40 or len(sf.split()) > 4:
                continue
            canon_words = set(canon_name.split())
            sf_words = set(sf.split())
            if canon_words & sf_words or len(sf_words) <= 2:
                related.add(sf)

        raw_list.append({
            "entity": group["name"],
            "count": group["mentions"],
            "type": group["type"],
            "raw_salience": group["salience"],
            "related_words": sorted(related),
            "wikipedia_url": group["wikipedia_url"],
            "qid": group["qid"],
        })

    raw_list.sort(key=lambda x: x["raw_salience"], reverse=True)
    raw_list = raw_list[:MAX_ENTITIES]
    max_sal = raw_list[0]["raw_salience"] if raw_list else 1
    max_sal = max(max_sal, 1)

    entities = []
    for item in raw_list:
        sal = item["raw_salience"]
        relevance_pct = round(math.sqrt(sal / max_sal) * 100) if sal > 0 else 0
        relevance_pct = max(relevance_pct, 3) if sal > 0 else 0
        entities.append({
            "entity": item["entity"],
            "count": item["count"],
            "type": item["type"],
            "relevance": f"{relevance_pct}%",
            "relevance_pct": float(relevance_pct),
            "related_words": item["related_words"],
            "wikipedia_url": item["wikipedia_url"],
            "qid": item["qid"],
            "raw_salience": item["raw_salience"],
        })

    entities.sort(key=lambda x: (-x["count"], -x["relevance_pct"]))
    return entities


def _calc_relevance_pct(value: float, max_value: float) -> float:
    if value <= 0 or max_value <= 0:
        return 0.0
    pct = round(math.sqrt(value / max_value) * 100)
    return float(max(pct, 3))


def _theme_from_level(level: str | None) -> str:
    return {
        "grandparent": "core",
        "parent": "relevant",
        "child": "relevant",
    }.get(level or "", "unsure")


def _related_words_from_graph_entity(entity: dict[str, Any], graph_index: dict[str, dict[str, Any]]) -> list[str]:
    related: list[str] = []
    parent_id = entity.get("parent")
    if parent_id and parent_id in graph_index:
        related.append(graph_index[parent_id]["name"].lower())
    for child_id in entity.get("children", [])[:6]:
        child = graph_index.get(child_id)
        if child:
            related.append(child["name"].lower())
    if not related and entity.get("entity"):
        related.append(entity["entity"].lower())
    seen = set()
    deduped = []
    for item in related:
        if item not in seen:
            seen.add(item)
            deduped.append(item)
    return deduped


def _build_graph_index(graph: dict[str, Any]) -> dict[str, dict[str, Any]]:
    idx = {}
    for group in ("grandparent_nodes", "parent_nodes", "child_nodes"):
        for node in graph.get(group, []):
            idx[node["id"]] = node
    return idx


def _audit_single_result(url: str) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]] | None:
    gcp_key, openai_key = load_audit_api_keys()
    text = audit_entity_engine.fetch_page_text(url)
    if not text:
        return None
    with TemporaryDirectory(prefix="entity-classic-single-") as tmpdir:
        graph_path = str(Path(tmpdir) / "entity-graph.json")
        graph = audit_entity_engine.discover_domain_graph(openai_key, [url], graph_path)
        if not graph:
            return None
        scan = audit_entity_engine.scan_page(gcp_key, openai_key, url, graph)
    if not scan:
        return None
    classification = classify_page(gcp_key, text)
    return graph, scan, classification


def _format_single_entities(scan: dict[str, Any], graph: dict[str, Any], classification: dict[str, Any]) -> list[dict[str, Any]]:
    graph_index = _build_graph_index(graph)
    merged: dict[str, dict[str, Any]] = {}
    for entity in scan.get("entities", []):
        node_id = entity.get("graph_node_id") or entity.get("entity", "").lower()
        existing = merged.get(node_id)
        if existing:
            existing["count"] += entity.get("count", 0)
            existing["raw_salience"] = max(existing["raw_salience"], entity.get("salience", 0.0))
            existing["related_words"] = sorted(set(existing["related_words"]) | set(_related_words_from_graph_entity(entity, graph_index)))
            continue

        node = graph_index.get(entity.get("graph_node_id"), {})
        merged[node_id] = {
            "entity": entity.get("entity", ""),
            "count": entity.get("count", 0),
            "type": entity.get("type", "Thing"),
            "related_words": _related_words_from_graph_entity(entity, graph_index),
            "wikipedia_url": node.get("wikipedia_url", ""),
            "qid": node.get("qid", ""),
            "raw_salience": entity.get("salience", 0.0),
            "theme": _theme_from_level(entity.get("level")),
            "hierarchy_level": entity.get("level", ""),
            "graph_node_id": entity.get("graph_node_id", ""),
            "cross_reference": entity.get("cross_reference", ""),
        }

    max_signal = max((entity.get("raw_salience", 0.0) for entity in merged.values()), default=0.0)
    entities = []
    for entity in merged.values():
        relevance_pct = _calc_relevance_pct(entity.get("raw_salience", 0.0), max_signal)
        entities.append({
            **entity,
            "relevance": f"{relevance_pct}%",
            "relevance_pct": relevance_pct,
        })
    entities.sort(key=lambda x: (-x["count"], -x["relevance_pct"], x["entity"].lower()))
    return score_theme_relevance(entities, classification)


def analyze_single(url: str) -> dict[str, Any] | None:
    audit_result = _audit_single_result(url)
    if not audit_result:
        return None
    graph, scan, classification = audit_result
    entities = _format_single_entities(scan, graph, classification)
    return {
        "type": "single_page_entity_analysis",
        "url": url,
        "word_count": scan.get("word_count", 0),
        "entity_count": len(entities),
        "entities": entities,
        "classification": classification,
        "hierarchy": {
            "grandparent_nodes": graph.get("grandparent_nodes", []),
            "parent_nodes": graph.get("parent_nodes", []),
            "child_nodes": graph.get("child_nodes", []),
        },
        "version": "classic_ui_audit_engine",
    }


def analyze_competitive(target_url: str, competitor_urls: list[str]) -> dict[str, Any] | None:
    urls = [target_url, *competitor_urls]
    gcp_key, openai_key = load_audit_api_keys()
    with TemporaryDirectory(prefix="entity-classic-") as tmpdir:
        graph_path = str(Path(tmpdir) / "entity-graph.json")
        graph = audit_entity_engine.discover_domain_graph(openai_key, urls[:5], graph_path)
        if not graph:
            return None

        page_scans = {}
        for url in urls:
            scan = audit_entity_engine.scan_page(gcp_key, openai_key, url, graph)
            if scan:
                page_scans[url] = scan

    target_scan = page_scans.get(target_url)
    competitor_scans = [page_scans[url] for url in competitor_urls if url in page_scans]
    if not target_scan or not competitor_scans:
        return None

    graph_index = _build_graph_index(graph)
    target_entities: dict[str, dict[str, Any]] = {}
    for entity in target_scan.get("entities", []):
        node_id = entity.get("graph_node_id")
        if not node_id:
            continue
        if node_id in target_entities:
            target_entities[node_id]["count"] = target_entities[node_id].get("count", 0) + entity.get("count", 0)
            target_entities[node_id]["salience"] = max(target_entities[node_id].get("salience", 0.0), entity.get("salience", 0.0))
        else:
            target_entities[node_id] = dict(entity)

    comp_data: dict[str, dict[str, Any]] = {}
    for scan in competitor_scans:
        per_page_counts: dict[str, dict[str, Any]] = {}
        for entity in scan.get("entities", []):
            node_id = entity.get("graph_node_id")
            if not node_id:
                continue
            bucket = per_page_counts.setdefault(node_id, {
                "name": entity.get("entity", ""),
                "type": entity.get("type", "Thing"),
                "count": 0,
            })
            bucket["count"] += entity.get("count", 0)
        for node_id, page_entity in per_page_counts.items():
            bucket = comp_data.setdefault(node_id, {
                "name": page_entity["name"],
                "type": page_entity["type"],
                "counts": [],
            })
            bucket["counts"].append(page_entity["count"])

    comparison = []
    for node_id in set(target_entities) | set(comp_data):
        target_entity = target_entities.get(node_id)
        comp_entity = comp_data.get(node_id)
        node = graph_index.get(node_id, {})
        target_count = target_entity.get("count", 0) if target_entity else 0
        comp_counts = comp_entity.get("counts", []) if comp_entity else []
        avg_count = round(sum(comp_counts) / len(comp_counts), 1) if comp_counts else 0
        max_count = max(comp_counts) if comp_counts else 0
        delta = round(avg_count - target_count, 1)
        gap = "missing" if target_count == 0 and avg_count > 0 else "under" if delta > 0 else "over" if delta < 0 else "even"
        comparison.append({
            "entity": node.get("name") or (target_entity or {}).get("entity") or (comp_entity or {}).get("name") or node_id,
            "type": node.get("type") or (target_entity or {}).get("type") or (comp_entity or {}).get("type") or "Thing",
            "target_count": target_count,
            "competitor_avg_count": avg_count,
            "competitor_max_count": max_count,
            "delta": delta,
            "gap_type": gap,
            "graph_node_id": node_id,
            "cross_reference": node.get("cross_reference", ""),
        })

    order = {"missing": 0, "under": 1, "over": 2, "even": 3}
    comparison.sort(key=lambda x: (order[x["gap_type"]], -abs(x["delta"]), x["entity"].lower()))
    summary = {
        "total_entities": len(comparison),
        "missing": sum(1 for c in comparison if c["gap_type"] == "missing"),
        "under": sum(1 for c in comparison if c["gap_type"] == "under"),
        "over": sum(1 for c in comparison if c["gap_type"] == "over"),
        "even": sum(1 for c in comparison if c["gap_type"] == "even"),
    }
    return {
        "type": "competitive_entity_analysis",
        "target_url": target_url,
        "competitor_urls": competitor_urls,
        "summary": summary,
        "entity_comparison": comparison,
        "version": "classic_ui_audit_engine",
    }


def find_local_entities(city: str, types: list[str] | None = None, radius_miles: int = 10) -> dict[str, Any] | None:
    api_key = load_gcp_api_key()
    geo = requests.get(GEOCODE_URL, params={"address": city, "key": api_key}, timeout=30).json()
    if geo.get("status") != "OK":
        return None

    loc = geo["results"][0]["geometry"]["location"]
    addr = geo["results"][0]["formatted_address"]
    radius_meters = radius_miles * 1609
    search_types = types or [
        "university", "park", "museum", "hospital", "stadium", "church",
        "school", "library", "fire_station", "police", "courthouse",
        "city_hall", "airport", "train_station", "zoo", "tourist_attraction",
        "shopping_mall",
    ]

    all_pois: dict[str, dict[str, Any]] = {}
    for place_type in search_types:
        data = requests.get(
            PLACES_URL,
            params={
                "location": f"{loc['lat']},{loc['lng']}",
                "radius": radius_meters,
                "type": place_type,
                "key": api_key,
            },
            timeout=30,
        ).json()
        if data.get("status") == "OK":
            for place in data.get("results", []):
                pid = place["place_id"]
                if pid not in all_pois:
                    all_pois[pid] = {
                        "name": place.get("name", ""),
                        "types": place.get("types", []),
                        "address": place.get("vicinity", ""),
                        "rating": place.get("rating"),
                        "reviews": place.get("user_ratings_total", 0),
                    }

    pois = sorted(all_pois.values(), key=lambda x: x.get("reviews", 0), reverse=True)
    return {
        "type": "local_entity_search",
        "city": city,
        "formatted_address": addr,
        "radius_miles": radius_miles,
        "lat": loc["lat"],
        "lng": loc["lng"],
        "pois": pois,
    }


def lookup_entity(query: str, limit: int = 10) -> dict[str, Any] | None:
    api_key = load_gcp_api_key()
    r = requests.get(KG_URL, params={"query": query, "key": api_key, "limit": limit}, timeout=30)
    if r.status_code != 200:
        return None
    data = r.json()
    entities = []
    for item in data.get("itemListElement", []):
        result = item.get("result", {})
        detail = result.get("detailedDescription", {})
        entities.append({
            "name": result.get("name", ""),
            "mid": result.get("@id", "").replace("kg:", ""),
            "types": result.get("@type", []),
            "description": result.get("description", ""),
            "detailed_description": detail.get("articleBody", ""),
            "url": detail.get("url", ""),
            "score": item.get("resultScore", 0),
        })
    return {"type": "knowledge_graph_lookup", "query": query, "result_count": len(entities), "entities": entities}


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Classic Entity Analyzer")
    sub = parser.add_subparsers(dest="command")

    analyze_parser = sub.add_parser("analyze")
    analyze_parser.add_argument("--url", required=True)
    analyze_parser.add_argument("--competitors", nargs="*")

    local_parser = sub.add_parser("local")
    local_parser.add_argument("--city", required=True)
    local_parser.add_argument("--types")
    local_parser.add_argument("--radius", type=int, default=10)

    lookup_parser = sub.add_parser("lookup")
    lookup_parser.add_argument("--query", required=True)
    lookup_parser.add_argument("--limit", type=int, default=10)

    args = parser.parse_args()
    if args.command == "analyze":
        result = analyze_competitive(args.url, args.competitors or []) if args.competitors else analyze_single(args.url)
    elif args.command == "local":
        result = find_local_entities(args.city, args.types.split(",") if args.types else None, args.radius)
    elif args.command == "lookup":
        result = lookup_entity(args.query, args.limit)
    else:
        parser.print_help()
        raise SystemExit(1)

    if result is None:
        raise SystemExit(1)
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
