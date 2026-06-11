#!/usr/bin/env python3
"""Build site-level and page-level entity guidance for audit rewrite planning.

Version: 1.0
Changelog:
  1.0 (2026-04-20) - Initial build. Deterministic site/page entity guidance
  from keyword targets, page entities, entity gaps, and page context. Writes
  site_entity_profiles and page_entity_guidance for Lobster + semantic brief use.
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
from collections import Counter, defaultdict
from typing import Any
from urllib.parse import urlparse

DB_PATH = 'data/rankings.db'
PLANNER_VERSION = '1.0'

try:
    from page_keyword_target_selector import get_keyword_target, smart_title_case, url_variants
except ImportError:  # pragma: no cover
    get_keyword_target = None

    def smart_title_case(text: str) -> str:
        return ' '.join(word.capitalize() for word in str(text or '').split())

    def url_variants(url: str) -> list[str]:
        value = normalize_url(url)
        return [value] if value else []


BANNED_VERBS = [
    'optimize', 'enhance', 'leverage', 'maximize', 'revolutionize',
    'elevate', 'supercharge', 'transform', 'synergize'
]

GENERIC_NOISE_ENTITIES = {
    'home', 'homepage', 'contact', 'privacy policy', 'terms of service', 'service',
    'services', 'company', 'business', 'client', 'clients', 'team', 'staff'
}

STOP_TOKENS = [REDACTED]
    'the', 'and', 'for', 'with', 'from', 'that', 'this', 'your', 'you', 'our',
    'their', 'into', 'about', 'through', 'service', 'services', 'page', 'pages',
    'company', 'firm', 'law', 'legal', 'attorney', 'attorneys', 'lawyer', 'lawyers',
    'software', 'solutions', 'solution', 'system', 'systems', 'platform', 'platforms',
    'california', 'seattle', 'los', 'angeles', 'county', 'new', 'york', 'san', 'diego',
}

LEGAL_VERBS = ['defend', 'advise', 'investigate', 'respond to', 'litigate', 'protect', 'challenge', 'resolve']
HOME_SERVICE_VERBS = ['inspect', 'remove', 'seal', 'clean', 'sanitize', 'repair', 'replace', 'protect']
SAAS_VERBS = ['automate', 'streamline', 'manage', 'connect', 'verify', 'monitor', 'reduce', 'improve']
HEALTHCARE_VERBS = ['treat', 'diagnose', 'evaluate', 'manage', 'support', 'guide', 'address', 'relieve']
GENERAL_VERBS = ['provide', 'guide', 'address', 'solve', 'reduce', 'improve']


def get_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description='Build site/page entity influence guidance for an audit')
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--campaign-id', type=int, default=None)
    parser.add_argument('--db', default=DB_PATH)
    parser.add_argument('--url', action='append', default=[])
    parser.add_argument('--limit', type=int, default=0)
    parser.add_argument('--include-keep', action='store_true')
    parser.add_argument('--wipe-existing', action='store_true')
    parser.add_argument('--site-scope', default='service_pages')
    return parser.parse_args()


def normalize_url(url: str | None) -> str:
    value = (url or '').strip().rstrip('/')
    value = re.sub(r'^https?://(www\.)?', 'https://', value, flags=re.I)
    return value.lower()


def normalize_loose(url: str | None) -> str:
    value = (url or '').strip().rstrip('/').lower()
    value = re.sub(r'^https?://(www\.)?', '', value, flags=re.I)
    value = re.sub(r'^http://(www\.)?', '', value, flags=re.I)
    return value


def normalize_phrase(text: str | None) -> str:
    value = (text or '').strip().lower().replace('&', ' and ')
    value = re.sub(r'[^a-z0-9\s/-]', ' ', value)
    value = re.sub(r'\s+', ' ', value).strip(' -/')
    return value


def slug_to_phrase(text: str | None) -> str:
    return normalize_phrase((text or '').replace('-', ' ').replace('_', ' '))


def json_text(value: Any) -> str:
    return json.dumps(value if value is not None else [], ensure_ascii=False)


def create_tables(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS site_entity_profiles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            audit_id INTEGER NOT NULL,
            campaign_id INTEGER,
            site_scope TEXT DEFAULT 'service_pages',
            site_host TEXT,
            industry TEXT,
            page_count INTEGER DEFAULT 0,
            core_entities_json TEXT,
            supporting_entities_json TEXT,
            excluded_entities_json TEXT,
            approved_verbs_json TEXT,
            banned_verbs_json TEXT,
            service_keyword_families_json TEXT,
            notes_json TEXT,
            source_tools_json TEXT,
            planner_version TEXT,
            status TEXT DEFAULT 'planned',
            created_at TEXT DEFAULT (datetime('now')),
            updated_at TEXT DEFAULT (datetime('now')),
            UNIQUE(audit_id, site_scope)
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_site_entity_profiles_audit_scope ON site_entity_profiles(audit_id, site_scope)"
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS page_entity_guidance (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            audit_id INTEGER NOT NULL,
            campaign_id INTEGER,
            page_url TEXT NOT NULL,
            page_type TEXT,
            page_tier TEXT,
            site_profile_id INTEGER,
            primary_entities_json TEXT,
            supporting_entities_json TEXT,
            excluded_entities_json TEXT,
            approved_verbs_json TEXT,
            banned_verbs_json TEXT,
            recommended_h2_themes_json TEXT,
            rewrite_focus TEXT,
            entity_direction TEXT,
            source_signals_json TEXT,
            source_tools_json TEXT,
            planner_version TEXT,
            status TEXT DEFAULT 'planned',
            created_at TEXT DEFAULT (datetime('now')),
            updated_at TEXT DEFAULT (datetime('now')),
            UNIQUE(audit_id, page_url)
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_page_entity_guidance_audit_url ON page_entity_guidance(audit_id, page_url)"
    )
    conn.commit()


def get_campaign_id(conn: sqlite3.Connection, audit_id: int, explicit_campaign_id: int | None = None) -> int | None:
    if explicit_campaign_id:
        return explicit_campaign_id
    row = conn.execute('SELECT campaign_id FROM audits WHERE id = ?', (audit_id,)).fetchone()
    return row[0] if row else None


def get_target_urls(conn: sqlite3.Connection, audit_id: int, explicit_urls: list[str], limit: int = 0, include_keep: bool = False) -> list[str]:
    if explicit_urls:
        deduped: list[str] = []
        seen_explicit: set[str] = set()
        for url in explicit_urls:
            norm = normalize_loose(url)
            if not norm or norm in seen_explicit:
                continue
            seen_explicit.add(norm)
            deduped.append(url)
        return deduped[:limit] if limit else deduped
    rows = conn.execute(
        """
        SELECT DISTINCT url, page_type
        FROM page_classifications
        WHERE audit_id = ?
          AND page_type IN ('home','homepage','service','service_page','service_location','geo_service_page','product','product_page')
        ORDER BY CASE WHEN page_type IN ('home','homepage') THEN 0 ELSE 1 END, url
        """,
        (audit_id,),
    ).fetchall()
    dispositions = {}
    try:
        for row in conn.execute('SELECT url, disposition FROM content_dispositions WHERE audit_id = ?', (audit_id,)):
            dispositions[normalize_loose(row[0])] = (row[1] or '').strip().lower()
    except sqlite3.OperationalError:
        pass
    urls: list[str] = []
    seen: set[str] = set()
    for url, _page_type in rows:
        if not url:
            continue
        norm = normalize_loose(url)
        if not norm or norm in seen:
            continue
        seen.add(norm)
        path = urlparse(url).path.lower()
        if any(part in path for part in ('/privacy', '/terms', '/thank', '/feed', '/search', '/author/', '/tag/')):
            continue
        if not include_keep and dispositions.get(norm) in {'keep', 'merge', 'prune', 'redirect'}:
            continue
        urls.append(url)
        if limit and len(urls) >= limit:
            break
    return urls


def fetch_page_context(conn: sqlite3.Connection, audit_id: int, page_url: str) -> dict[str, Any]:
    variants = url_variants(page_url)
    placeholders = ','.join('?' for _ in variants) or '?'
    params = [audit_id, *variants] if variants else [audit_id, page_url]
    row = conn.execute(
        f"""
        SELECT url, title, h1, meta_description, h2s, h3s
        FROM crawl_pages
        WHERE audit_id = ? AND url IN ({placeholders})
        LIMIT 1
        """,
        params,
    ).fetchone()
    if not row:
        return {'url': page_url, 'title': '', 'h1': '', 'meta_description': '', 'h2s': [], 'h3s': []}
    return {
        'url': row[0] or page_url,
        'title': row[1] or '',
        'h1': row[2] or '',
        'meta_description': row[3] or '',
        'h2s': parse_jsonish_list(row[4]),
        'h3s': parse_jsonish_list(row[5]),
    }


def parse_jsonish_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    text = str(value).strip()
    if not text:
        return []
    if text.startswith('['):
        try:
            data = json.loads(text)
            if isinstance(data, list):
                return [str(item).strip() for item in data if str(item).strip()]
        except Exception:
            pass
    parts = re.split(r'[\n|]+', text)
    return [part.strip(' -•\t') for part in parts if part.strip(' -•\t')]


def get_page_type_and_tier(conn: sqlite3.Connection, audit_id: int, page_url: str) -> tuple[str, str]:
    norm = normalize_loose(page_url)
    page_type = 'service_page'
    page_tier = 'service'
    row = conn.execute(
        """
        SELECT page_type
        FROM page_classifications
        WHERE audit_id = ?
          AND REPLACE(REPLACE(LOWER(RTRIM(url, '/')), 'https://www.', ''), 'https://', '') = ?
        LIMIT 1
        """,
        (audit_id, norm),
    ).fetchone()
    if row and row[0]:
        page_type = row[0]
    row = conn.execute(
        """
        SELECT disposition
        FROM content_dispositions
        WHERE audit_id = ?
          AND REPLACE(REPLACE(LOWER(RTRIM(url, '/')), 'https://www.', ''), 'https://', '') = ?
        LIMIT 1
        """,
        (audit_id, norm),
    ).fetchone()
    disposition = (row[0] if row and row[0] else '').strip().lower()
    if page_type in {'home', 'homepage'}:
        page_tier = 'homepage'
    elif disposition in {'rewrite', 'refresh', 'improve'}:
        page_tier = 'priority'
    return page_type, page_tier


def safe_query(conn: sqlite3.Connection, sql: str, params: tuple[Any, ...]) -> list[sqlite3.Row]:
    try:
        return conn.execute(sql, params).fetchall()
    except sqlite3.OperationalError:
        return []


def get_page_entities(conn: sqlite3.Connection, audit_id: int, page_url: str) -> list[dict[str, Any]]:
    norm = normalize_loose(page_url)
    rows = safe_query(
        conn,
        """
        SELECT entity_name, entity_type, relevance_pct, mention_count
        FROM page_entities
        WHERE audit_id = ?
          AND REPLACE(REPLACE(LOWER(RTRIM(page_url, '/')), 'https://www.', ''), 'https://', '') = ?
        ORDER BY relevance_pct DESC, mention_count DESC
        """,
        (audit_id, norm),
    )
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for row in rows:
        name = normalize_phrase(row[0])
        if not name or name in seen:
            continue
        seen.add(name)
        out.append({
            'entity_name': row[0] or '',
            'entity_type': row[1] or '',
            'relevance_pct': float(row[2] or 0),
            'mention_count': int(row[3] or 0),
        })
    return out


def get_entity_gaps(conn: sqlite3.Connection, audit_id: int, page_url: str) -> list[dict[str, Any]]:
    norm = normalize_loose(page_url)
    rows = safe_query(
        conn,
        """
        SELECT entity_name, entity_type, competitor_avg_count, related_words, gap_type
        FROM entity_gaps
        WHERE audit_id = ?
          AND REPLACE(REPLACE(LOWER(RTRIM(page_url, '/')), 'https://www.', ''), 'https://', '') = ?
        ORDER BY competitor_avg_count DESC, entity_name ASC
        """,
        (audit_id, norm),
    )
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for row in rows:
        name = normalize_phrase(row[0])
        if not name or name in seen:
            continue
        seen.add(name)
        out.append({
            'entity_name': row[0] or '',
            'entity_type': row[1] or '',
            'competitor_avg_count': float(row[2] or 0),
            'related_words': row[3] or '',
            'gap_type': row[4] or '',
        })
    return out


def tokenize(text: str | None) -> set[str]:
    tokens = set()
    for token in normalize_phrase(text).split():
        if len(token) < 3 or token in STOP_TOKENS or token.isdigit():
            continue
        tokens.add(token)
    return tokens


def infer_brand(page_url: str, context: dict[str, Any]) -> str:
    title = (context.get('title') or '').strip()
    if '|' in title:
        tail = title.split('|')[-1].strip()
        if tail:
            return tail
    host = urlparse(page_url).netloc.lower().replace('www.', '')
    return smart_title_case(host.split('.')[0].replace('-', ' '))


def infer_vertical(texts: list[str]) -> str:
    haystack = ' '.join(texts).lower()
    if any(term in haystack for term in ('attorney', 'lawyer', 'litigation', 'defense', 'employment law', 'workers compensation')):
        return 'legal'
    if any(term in haystack for term in ('attic', 'insulation', 'crawl space', 'rodent', 'sanitation', 'cleaning', 'repair', 'hvac')):
        return 'home_service'
    if any(term in haystack for term in ('software', 'platform', 'loan servicing', 'salesforce', 'api', 'saas', 'automation')):
        return 'saas'
    if any(term in haystack for term in ('doctor', 'medical', 'patient', 'treatment', 'clinic', 'health')):
        return 'healthcare'
    return 'general'


def approved_verbs_for_vertical(vertical: str) -> list[str]:
    if vertical == 'legal':
        return LEGAL_VERBS
    if vertical == 'home_service':
        return HOME_SERVICE_VERBS
    if vertical == 'saas':
        return SAAS_VERBS
    if vertical == 'healthcare':
        return HEALTHCARE_VERBS
    return GENERAL_VERBS


def score_entity(name: str, page_tokens: set[str], site_tokens: set[str], row: dict[str, Any], brand: str) -> float:
    norm = normalize_phrase(name)
    if not norm:
        return -99
    score = float(row.get('relevance_pct') or row.get('competitor_avg_count') or 0) * 100
    mentions = float(row.get('mention_count') or 0)
    score += min(mentions * 2, 10)
    name_tokens = tokenize(norm)
    overlap_page = len(name_tokens & page_tokens)
    overlap_site = len(name_tokens & site_tokens)
    score += overlap_page * 12 + overlap_site * 4
    if normalize_phrase(brand) == norm:
        score -= 12
    if norm in GENERIC_NOISE_ENTITIES:
        score -= 18
    return score


def choose_primary_entities(target: dict[str, Any] | None, entities: list[dict[str, Any]], page_tokens: set[str], site_tokens: set[str], brand: str) -> list[str]:
    choices: list[str] = []
    if target:
        primary = target.get('primary_keyword_target') or target.get('preferred_h1_phrase') or ''
        if normalize_phrase(primary):
            choices.append(smart_title_case(primary))
    ranked = sorted(
        entities,
        key=lambda row: score_entity(row.get('entity_name', ''), page_tokens, site_tokens, row, brand),
        reverse=True,
    )
    for row in ranked:
        norm = normalize_phrase(row.get('entity_name', ''))
        name = smart_title_case(norm)
        if not name or norm in GENERIC_NOISE_ENTITIES:
            continue
        if name.lower() == normalize_phrase(brand):
            continue
        if name not in choices:
            choices.append(name)
        if len(choices) >= 4:
            break
    return choices[:4]


def choose_supporting_entities(entities: list[dict[str, Any]], gaps: list[dict[str, Any]], page_tokens: set[str], site_tokens: set[str], brand: str, primary_entities: list[str]) -> list[str]:
    pool: list[tuple[float, str]] = []
    primary_norm = {normalize_phrase(item) for item in primary_entities}
    for row in entities[:10]:
        name = row.get('entity_name', '')
        norm = normalize_phrase(name)
        if not norm or norm in GENERIC_NOISE_ENTITIES or norm in primary_norm or norm == normalize_phrase(brand):
            continue
        pool.append((score_entity(name, page_tokens, site_tokens, row, brand), smart_title_case(norm)))
    for row in gaps[:10]:
        name = row.get('entity_name', '')
        norm = normalize_phrase(name)
        if not norm or norm in GENERIC_NOISE_ENTITIES or norm in primary_norm:
            continue
        pool.append((score_entity(name, page_tokens, site_tokens, row, brand) + 8, smart_title_case(norm)))
    out: list[str] = []
    for _score, name in sorted(pool, key=lambda item: item[0], reverse=True):
        if name not in out:
            out.append(name)
        if len(out) >= 8:
            break
    return out


def choose_excluded_entities(entities: list[dict[str, Any]], gaps: list[dict[str, Any]], page_tokens: set[str], site_tokens: set[str], brand: str, primary_entities: list[str], supporting_entities: list[str]) -> list[str]:
    keep = {normalize_phrase(item) for item in [*primary_entities, *supporting_entities, brand] if item}
    out: list[str] = []
    for row in [*entities[:12], *gaps[:8]]:
        name = row.get('entity_name', '')
        norm = normalize_phrase(name)
        if not norm or norm in keep or norm in GENERIC_NOISE_ENTITIES:
            continue
        name_tokens = tokenize(norm)
        overlap = len(name_tokens & page_tokens)
        site_overlap = len(name_tokens & site_tokens)
        weak = float(row.get('relevance_pct') or 0) < 0.025 and float(row.get('competitor_avg_count') or 0) < 1.5
        if (not overlap and not site_overlap) or weak:
            pretty = smart_title_case(norm)
            if pretty not in out:
                out.append(pretty)
        if len(out) >= 5:
            break
    return out


def suggested_h2_themes(target: dict[str, Any] | None, gaps: list[dict[str, Any]], supporting_entities: list[str], existing_h2s: list[str]) -> list[str]:
    themes: list[str] = []
    if target:
        for kw in target.get('secondary_keyword_targets') or []:
            phrase = smart_title_case(normalize_phrase(kw))
            if phrase and phrase not in themes:
                themes.append(phrase)
    for row in gaps[:6]:
        phrase = smart_title_case(normalize_phrase(row.get('entity_name', '')))
        if phrase and phrase not in themes:
            themes.append(phrase)
    for phrase in supporting_entities[:6]:
        if phrase and phrase not in themes:
            themes.append(phrase)
    existing_norm = {normalize_phrase(item) for item in existing_h2s}
    clean = [theme for theme in themes if normalize_phrase(theme) not in existing_norm]
    return clean[:6]


def build_rewrite_focus(primary_entities: list[str], supporting_entities: list[str], excluded_entities: list[str], approved_verbs: list[str]) -> tuple[str, str]:
    primary_text = ', '.join(primary_entities[:3]) or 'the primary topic cluster'
    support_text = ', '.join(supporting_entities[:3]) or 'supporting subtopics already tied to the page intent'
    avoid_text = ', '.join(excluded_entities[:3]) or 'off-topic spillover entities'
    verb_text = ', '.join(approved_verbs[:4])
    focus = f"Center the rewrite on {primary_text}, support it with {support_text}, and avoid letting {avoid_text} take over the page."
    direction = f"Lead with {primary_text}. Use verbs like {verb_text}. Keep supporting entities tight and suppress side-topic drift."
    return focus, direction


def build_site_profile(conn: sqlite3.Connection, audit_id: int, campaign_id: int | None, urls: list[str]) -> tuple[int | None, dict[str, Any]]:
    keyword_counter: Counter[str] = Counter()
    entity_counter: Counter[str] = Counter()
    supportive_counter: Counter[str] = Counter()
    site_tokens: set[str] = set()
    vertical_texts: list[str] = []
    host = ''
    brand = ''

    for url in urls:
        context = fetch_page_context(conn, audit_id, url)
        if not host:
            host = urlparse(url).netloc.lower()
        if not brand:
            brand = infer_brand(url, context)
        vertical_texts.extend([context.get('title', ''), context.get('h1', ''), context.get('meta_description', '')])
        site_tokens.update(tokenize(context.get('title', '')))
        site_tokens.update(tokenize(context.get('h1', '')))
        site_tokens.update(tokenize(urlparse(url).path.replace('/', ' ')))
        if get_keyword_target is not None:
            target = get_keyword_target(conn, audit_id, url)
        else:
            target = None
        if target:
            primary = normalize_phrase(target.get('primary_keyword_target') or '')
            if primary:
                keyword_counter[smart_title_case(primary)] += 3
                site_tokens.update(tokenize(primary))
            for kw in target.get('secondary_keyword_targets') or []:
                kw_norm = normalize_phrase(kw)
                if kw_norm:
                    keyword_counter[smart_title_case(kw_norm)] += 1
        for row in get_page_entities(conn, audit_id, url)[:6]:
            norm = normalize_phrase(row.get('entity_name', ''))
            if not norm or norm in GENERIC_NOISE_ENTITIES or norm == normalize_phrase(brand):
                continue
            entity_counter[smart_title_case(norm)] += max(1, int((row.get('relevance_pct') or 0) * 10) + 1)
        for row in get_entity_gaps(conn, audit_id, url)[:4]:
            norm = normalize_phrase(row.get('entity_name', ''))
            if norm and norm not in GENERIC_NOISE_ENTITIES:
                supportive_counter[smart_title_case(norm)] += 1

    vertical = infer_vertical(vertical_texts + list(keyword_counter.keys()))
    approved_verbs = approved_verbs_for_vertical(vertical)
    core_entities = [name for name, _count in keyword_counter.most_common(8)]
    for name, _count in entity_counter.most_common(10):
        if name not in core_entities:
            core_entities.append(name)
        if len(core_entities) >= 12:
            break
    supporting_entities = []
    for name, _count in supportive_counter.most_common(10):
        if name not in supporting_entities and name not in core_entities:
            supporting_entities.append(name)
    excluded_entities: list[str] = []
    notes = [
        f"Vertical inferred as {vertical} from titles, H1s, URLs, and keyword targets.",
        'Use this site-level pool as the allowed entity source for page guidance, then narrow it per page.',
    ]
    source_tools = ['page_keyword_targets', 'page_entities', 'entity_gaps', 'crawl_pages']

    conn.execute(
        """
        INSERT INTO site_entity_profiles (
            audit_id, campaign_id, site_scope, site_host, industry, page_count,
            core_entities_json, supporting_entities_json, excluded_entities_json,
            approved_verbs_json, banned_verbs_json, service_keyword_families_json,
            notes_json, source_tools_json, planner_version, status, created_at, updated_at
        ) VALUES (?, ?, 'service_pages', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'planned', datetime('now'), datetime('now'))
        ON CONFLICT(audit_id, site_scope) DO UPDATE SET
            campaign_id=excluded.campaign_id,
            site_host=excluded.site_host,
            industry=excluded.industry,
            page_count=excluded.page_count,
            core_entities_json=excluded.core_entities_json,
            supporting_entities_json=excluded.supporting_entities_json,
            excluded_entities_json=excluded.excluded_entities_json,
            approved_verbs_json=excluded.approved_verbs_json,
            banned_verbs_json=excluded.banned_verbs_json,
            service_keyword_families_json=excluded.service_keyword_families_json,
            notes_json=excluded.notes_json,
            source_tools_json=excluded.source_tools_json,
            planner_version=excluded.planner_version,
            status='planned',
            updated_at=datetime('now')
        """,
        (
            audit_id, campaign_id, host, vertical, len(urls),
            json_text(core_entities), json_text(supporting_entities), json_text(excluded_entities),
            json_text(approved_verbs), json_text(BANNED_VERBS), json_text(core_entities[:8]),
            json_text(notes), json_text(source_tools), PLANNER_VERSION,
        ),
    )
    row = conn.execute(
        'SELECT id FROM site_entity_profiles WHERE audit_id = ? AND site_scope = ?',
        (audit_id, 'service_pages'),
    ).fetchone()
    profile_id = row[0] if row else None
    return profile_id, {
        'site_host': host,
        'industry': vertical,
        'core_entities': core_entities,
        'supporting_entities': supporting_entities,
        'excluded_entities': excluded_entities,
        'approved_verbs': approved_verbs,
        'banned_verbs': BANNED_VERBS,
        'site_tokens': sorted(site_tokens),
        'brand': brand,
    }


def upsert_page_guidance(
    conn: sqlite3.Connection,
    *,
    audit_id: int,
    campaign_id: int | None,
    page_url: str,
    page_type: str,
    page_tier: str,
    site_profile_id: int | None,
    primary_entities: list[str],
    supporting_entities: list[str],
    excluded_entities: list[str],
    approved_verbs: list[str],
    recommended_h2s: list[str],
    rewrite_focus: str,
    entity_direction: str,
    source_signals: dict[str, Any],
    source_tools: list[str],
) -> None:
    conn.execute(
        """
        INSERT INTO page_entity_guidance (
            audit_id, campaign_id, page_url, page_type, page_tier, site_profile_id,
            primary_entities_json, supporting_entities_json, excluded_entities_json,
            approved_verbs_json, banned_verbs_json, recommended_h2_themes_json,
            rewrite_focus, entity_direction, source_signals_json, source_tools_json,
            planner_version, status, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'planned', datetime('now'), datetime('now'))
        ON CONFLICT(audit_id, page_url) DO UPDATE SET
            campaign_id=excluded.campaign_id,
            page_type=excluded.page_type,
            page_tier=excluded.page_tier,
            site_profile_id=excluded.site_profile_id,
            primary_entities_json=excluded.primary_entities_json,
            supporting_entities_json=excluded.supporting_entities_json,
            excluded_entities_json=excluded.excluded_entities_json,
            approved_verbs_json=excluded.approved_verbs_json,
            banned_verbs_json=excluded.banned_verbs_json,
            recommended_h2_themes_json=excluded.recommended_h2_themes_json,
            rewrite_focus=excluded.rewrite_focus,
            entity_direction=excluded.entity_direction,
            source_signals_json=excluded.source_signals_json,
            source_tools_json=excluded.source_tools_json,
            planner_version=excluded.planner_version,
            status='planned',
            updated_at=datetime('now')
        """,
        (
            audit_id, campaign_id, page_url, page_type, page_tier, site_profile_id,
            json_text(primary_entities), json_text(supporting_entities), json_text(excluded_entities),
            json_text(approved_verbs), json_text(BANNED_VERBS), json_text(recommended_h2s),
            rewrite_focus, entity_direction, json_text(source_signals), json_text(source_tools),
            PLANNER_VERSION,
        ),
    )


def load_page_entity_guidance(conn: sqlite3.Connection, audit_id: int, page_url: str) -> dict[str, Any] | None:
    variants = url_variants(page_url)
    placeholders = ','.join('?' for _ in variants) or '?'
    params = [audit_id, *variants] if variants else [audit_id, page_url]
    cur = conn.execute(
        f'SELECT * FROM page_entity_guidance WHERE audit_id = ? AND page_url IN ({placeholders}) LIMIT 1',
        params,
    )
    row = cur.fetchone()
    if not row:
        return None
    if isinstance(row, sqlite3.Row):
        data = dict(row)
    else:
        columns = [col[0] for col in (cur.description or [])]
        data = dict(zip(columns, row))
    for field in (
        'primary_entities_json', 'supporting_entities_json', 'excluded_entities_json',
        'approved_verbs_json', 'banned_verbs_json', 'recommended_h2_themes_json',
        'source_signals_json', 'source_tools_json',
    ):
        try:
            data[field.replace('_json', '')] = json.loads(data.get(field) or '[]')
        except Exception:
            data[field.replace('_json', '')] = []
    return data


def main() -> int:
    args = get_args()
    conn = sqlite3.connect(args.db, timeout=60)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA busy_timeout = 60000')
    conn.execute('PRAGMA journal_mode = WAL')
    try:
        create_tables(conn)
        if args.wipe_existing:
            conn.execute('DELETE FROM page_entity_guidance WHERE audit_id = ?', (args.audit_id,))
            conn.execute('DELETE FROM site_entity_profiles WHERE audit_id = ?', (args.audit_id,))
            conn.commit()

        campaign_id = get_campaign_id(conn, args.audit_id, args.campaign_id)
        urls = get_target_urls(conn, args.audit_id, args.url, args.limit, include_keep=args.include_keep)
        if not urls:
            print(json.dumps({'audit_id': args.audit_id, 'stored': 0, 'status': 'no_urls'}))
            return 0

        site_profile_id, site_profile = build_site_profile(conn, args.audit_id, campaign_id, urls)
        site_tokens = set(site_profile.get('site_tokens') or [])
        brand = site_profile.get('brand') or ''
        approved_verbs = site_profile.get('approved_verbs') or GENERAL_VERBS

        stored = 0
        examples: list[dict[str, Any]] = []
        for page_url in urls:
            context = fetch_page_context(conn, args.audit_id, page_url)
            page_type, page_tier = get_page_type_and_tier(conn, args.audit_id, page_url)
            target = get_keyword_target(conn, args.audit_id, page_url) if get_keyword_target is not None else None
            entities = get_page_entities(conn, args.audit_id, page_url)
            gaps = get_entity_gaps(conn, args.audit_id, page_url)
            page_tokens = set()
            page_tokens.update(tokenize(context.get('title', '')))
            page_tokens.update(tokenize(context.get('h1', '')))
            page_tokens.update(tokenize(context.get('meta_description', '')))
            page_tokens.update(tokenize(urlparse(page_url).path.replace('/', ' ')))
            if target:
                page_tokens.update(tokenize(target.get('primary_keyword_target') or ''))
                for kw in target.get('secondary_keyword_targets') or []:
                    page_tokens.update(tokenize(kw))

            primary_entities = choose_primary_entities(target, entities, page_tokens, site_tokens, brand)
            supporting_entities = choose_supporting_entities(entities, gaps, page_tokens, site_tokens, brand, primary_entities)
            excluded_entities = choose_excluded_entities(entities, gaps, page_tokens, site_tokens, brand, primary_entities, supporting_entities)
            h2_themes = suggested_h2_themes(target, gaps, supporting_entities, context.get('h2s') or [])
            rewrite_focus, entity_direction = build_rewrite_focus(primary_entities, supporting_entities, excluded_entities, approved_verbs)
            source_signals = {
                'brand': brand,
                'title': context.get('title', ''),
                'h1': context.get('h1', ''),
                'meta_description': context.get('meta_description', ''),
                'primary_keyword_target': (target or {}).get('primary_keyword_target', ''),
                'secondary_keyword_targets': (target or {}).get('secondary_keyword_targets', []),
                'entity_count': len(entities),
                'gap_count': len(gaps),
                'site_industry': site_profile.get('industry', ''),
            }
            source_tools = ['page_entities', 'entity_gaps', 'crawl_pages', 'site_entity_profiles']
            if target:
                source_tools.append('page_keyword_targets')
            upsert_page_guidance(
                conn,
                audit_id=args.audit_id,
                campaign_id=campaign_id,
                page_url=page_url,
                page_type=page_type,
                page_tier=page_tier,
                site_profile_id=site_profile_id,
                primary_entities=primary_entities,
                supporting_entities=supporting_entities,
                excluded_entities=excluded_entities,
                approved_verbs=approved_verbs,
                recommended_h2s=h2_themes,
                rewrite_focus=rewrite_focus,
                entity_direction=entity_direction,
                source_signals=source_signals,
                source_tools=source_tools,
            )
            stored += 1
            if len(examples) < 5:
                examples.append({
                    'page_url': page_url,
                    'primary_entities': primary_entities[:3],
                    'supporting_entities': supporting_entities[:3],
                    'excluded_entities': excluded_entities[:3],
                })
        conn.commit()
        print(json.dumps({
            'audit_id': args.audit_id,
            'stored': stored,
            'site_profile': {
                'industry': site_profile.get('industry', ''),
                'core_entities': site_profile.get('core_entities', [])[:8],
                'approved_verbs': approved_verbs,
            },
            'examples': examples,
            'status': 'ok',
        }, ensure_ascii=False))
        return 0
    finally:
        conn.close()


if __name__ == '__main__':
    raise SystemExit(main())
