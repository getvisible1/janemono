#!/usr/bin/env python3
"""
Implementation Guide Generator V4 — Full Rebuild
=================================================
Follows docs/page-section-template-v2.md EXACTLY.

Root causes fixed:
  1. Dedup recs by page_url + category (keep highest priority)
  2. Content rewrites pulled from content_rewrites table
  3. Site-wide issues in Part A only, never repeated per-page
  4. Word count from crawl_pages ONLY (no text_ratio)
  5. Rec titles sanitized (no trailing quotes, URL artifacts)
  6. Specific data pulled from linguistic_context_gaps, semantic_triples, entity analysis

Usage:
    python tools/generate_implementation_guide.py --audit-id 37 --domain [REDACTED_NAME]law.com --output guide.md
    python tools/generate_implementation_guide.py --audit-id 37 --domain [REDACTED_NAME]law.com --output guide.md --url-filter "/practice-areas/"
"""

import sqlite3
import json
import argparse
import sys
import os
import re
import difflib
import html
from datetime import datetime
from collections import defaultdict, Counter
from pathlib import Path
from urllib.parse import urlparse

sys.stdout.reconfigure(encoding='utf-8')

# Package builder integration — optional, graceful fallback
try:
    from implementation_package_builder import (
        get_page_packages, normalize_url as pkg_normalize_url,
        render_action_md, FormattedAction, PagePackage,
        PRIORITY_ORDER as PKG_PRIORITY_ORDER,
    )
    HAS_PACKAGE_BUILDER = True
except ImportError:
    HAS_PACKAGE_BUILDER = False

try:
    from implementation_framework.section_renderers import (
        render_s10 as canonical_render_s10,
        render_s10_supplemental_plan as shared_s10_supplement,
    )
    HAS_CANONICAL_SECTION10 = True
except ImportError:
    try:
        from tools.implementation_framework.section_renderers import (
            render_s10 as canonical_render_s10,
            render_s10_supplemental_plan as shared_s10_supplement,
        )
        HAS_CANONICAL_SECTION10 = True
    except ImportError:
        HAS_CANONICAL_SECTION10 = False
        shared_s10_supplement = None

try:
    from future_state_page_composer import RewriteOperation, compose_operations
    HAS_FUTURE_STATE_COMPOSER = True
except ImportError:
    HAS_FUTURE_STATE_COMPOSER = False

# ═══════════════════════════════════════════════════════════════════
# CONSTANTS — site-wide categories that NEVER appear per-page
# ═══════════════════════════════════════════════════════════════════
SITE_WIDE_CATEGORIES = {
    'geo_readiness', 'discover_readiness', 'meta_tags',
}
SITE_WIDE_TITLE_KEYWORDS = [
    'og tag', 'open graph', 'html bloat', 'text-to-html', 'text_html_ratio',
    'pagespeed', 'page speed', 'reduce html', 'minify css',
    'externalize inline', 'unused css', 'og:title', 'og:image',
]
PRIORITY_ORDER = {'critical': 0, 'high': 1, 'medium': 2, 'low': 3}
ACTION_TYPE_PRIORITY = {
    'semantic_brief_title': 100,
    'semantic_brief_meta': 100,
    'semantic_brief_h1': 100,
    'semantic_brief_h2': 100,
    'semantic_brief_opening': 100,
    'semantic_brief_body': 100,
    'semantic_triple_add': 95,
    'qrg_triggered': 80,
    'opening_rewrite': 75,
    'meta_rewrite': 75,
    'heading_default': 70,
    'homepage_default': 70,
    'opening_default': 65,
    'existing_rewrite': 20,
}
LINK_TOPIC_STOPWORDS = {
    'the', 'and', 'for', 'with', 'from', 'that', 'this', 'into', 'your',
    'their', 'them', 'more', 'than', 'have', 'helps', 'help', 'provides',
    'provide', 'requires', 'require', 'services', 'service', 'page', 'pages',
    'guide', 'article', 'blog', 'post', 'resource', 'resources', 'related',
    'about', 'into', 'across', 'through', 'within', 'when', 'what', 'why',
    'how', 'who', 'where', 'can', 'will', 'are', 'is', 'of', 'to', 'in',
    'on', 'a', 'an'
}
GENERIC_LINK_TOPIC_TOKENS = [REDACTED]
    'license', 'licenses', 'defense', 'defences', 'lawyer', 'lawyers',
    'attorney', 'attorneys', 'legal', 'california', 'state', 'board',
    'boards', 'professional', 'professionals', 'disciplinary', 'discipline',
    'hearing', 'hearings', 'appeal', 'appeals', 'investigation', 'investigations',
    'proceeding', 'proceedings', 'case', 'cases', 'matter', 'matters', 'expert',
    'experts', 'experienced', 'overview', 'help', 'support',
    'medical', 'medicine', 'doctor', 'doctors', 'physician', 'physicians',
    'nurse', 'nurses', 'nursing', 'registered', 'vocational', 'teacher', 'teachers',
    'credential', 'credentials', 'child', 'care', 'childcare', 'pharmacy', 'pharmacist',
    'pharmacists', 'osteopathic', 'physical', 'occupational', 'therapist', 'therapists',
    'insurance', 'therapies', 'health', 'healthcare', 'program', 'department', 'services'
}
ISSUE_SIGNAL_TOKENS = [REDACTED]
    'accusation', 'accusations', 'allegation', 'allegations', 'appeal', 'appeals',
    'application', 'applications', 'conviction', 'convictions', 'criminal', 'crime',
    'denial', 'denials', 'disciplinary', 'discipline', 'dui', 'expungement', 'expunge',
    'fraud', 'hearing', 'hearings', 'investigation', 'investigations', 'malpractice',
    'misconduct', 'petition', 'probation', 'reinstatement', 'revocation', 'revocations',
    'revoked', 'seal', 'sealed', 'settlement', 'statement', 'suspension', 'suspended'
}
CONTEXT_ALIGNMENT_STOPWORDS = LINK_TOPIC_STOPWORDS | {
    'license', 'licenses', 'defense', 'defences', 'attorney', 'attorneys', 'lawyer', 'lawyers',
    'legal', 'california', 'state', 'board', 'boards', 'case', 'cases', 'study', 'studies',
    'professional', 'professionals', 'department', 'program', 'relief', 'post', 'issue', 'issues',
    'matter', 'matters', 'criminal', 'crime', 'conviction', 'convictions', 'dui', 'appeal', 'appeals',
    'application', 'applications', 'allegation', 'allegations', 'misconduct', 'discipline', 'disciplinary',
    'hearing', 'hearings', 'investigation', 'investigations', 'revocation', 'revocations', 'revoked',
    'probation', 'petition', 'reinstatement', 'accusation', 'accusations', 'denial', 'denials'
}
SOURCE_PARAGRAPH_REJECT_PATTERNS = [
    r'\bnavigating the complexities\b',
    r'\bnavigating the gauntlet\b',
    r'\bbest bet\b',
    r'\bwell-versed in the minutiae\b',
    r'\binside runnings\b',
    r'\bcomes in handy\b',
    r'\bexpert navigation\b',
]
CTA_TEMPLATE_PATTERNS = [
    r'call [REDACTED_NAME]',
    r'message us online',
    r'contact [REDACTED_NAME]',
    r'contact us',
    r'schedule (an )?(initial )?consultation',
    r'book a confidential consultation',
    r'confidential consultation',
    r'please don.t hesitate to reach out',
    r'reach out for a .*consultation',
    r'call us today',
    r'give us a call',
    r'quick, discreet, and confidential consultation',
    r'\(949\)\s*\d{3}-\d{4}',
]
PROMOTIONAL_CONTACT_PATTERNS = [
    r'contact (an? )?(experienced )?(professional )?license defense (attorney|lawyer|team|firm)',
    r'call (an? )?(experienced )?(professional )?license defense (attorney|lawyer|team|firm)',
    r'contact .*[REDACTED_NAME]',
    r'call .*[REDACTED_NAME]',
    r'should always contact',
    r'it.?s imperative to contact',
    r'it.?s crucial that you contact',
    r'the sooner you act',
    r'here to help',
    r'our team .* can help',
    r'like our team at [REDACTED_NAME]',
    r'work(ing)? with a license defense lawyer can help',
    r'contact an expert',
    r'call .* for advice',
    r'provide the guidance you need',
    r'we offer a consultation',
    r'we.?re here to support you',
    r'support you every step of the way',
    r'don.t delay in contact\w* us',
    r'contact\w* us for assistance',
]
INFORMATIONAL_BODY_PATTERNS = [
    r'\b(board|agency|commissioner|attorney general)\b',
    r'\b(accusation|investigation|hearing|appeal|petition|reinstatement)\b',
    r'\b(application|denial|complaint|probation|suspension|revocation)\b',
    r'\b(notice|deadline|evidence|conviction|disciplin(?:ary|e))\b',
    r'\b(allegations|proceedings|interview|settlement|report|audit)\b',
    r'\b(law|act|rules|regulations|requirements|process)\b',
]
PROMOTIONAL_ELIGIBILITY_PATTERNS = [
    r'\bcontact\b',
    r'\bcall\b',
    r'\breach out\b',
    r'\bmessage us\b',
    r'\bbook\b',
    r'\bschedule\b',
    r'\bconsultation\b',
    r'\b[REDACTED_NAME]\b',
    r'\bour team\b',
    r'\bhelp you\b',
    r'\bprotect your license\b',
    r'\bguidance you need\b',
    r'\bsupport you\b',
    r'\bget back to your career\b',
    r'\blicense defense (attorney|lawyer|team|firm)\b',
]
LINK_THEME_PATTERNS = [
    ('a related case study', [r'\bcase stud(?:y|ies)\b']),
    ('a related investigation issue', [r'\binvestigation\b', r'\binvestigations\b']),
    ('a related application denial issue', [r'\bapplication\b', r'\bapplications\b', r'\bdenial\b', r'\bdenied\b']),
    ('a related revocation matter', [r'\brevocation\b', r'\brevoke\b', r'\brevoked\b']),
    ('a related appeal', [r'\bappeal\b', r'\bappeals\b']),
    ('a related probation issue', [r'\bprobation\b', r'\bprobationary\b']),
    ('a related disciplinary matter', [r'\bdiscipline\b', r'\bdisciplinary\b', r'\baccusation\b', r'\baccusations\b']),
    ('a related hearing issue', [r'\bhearing\b', r'\bhearings\b']),
    ('a related criminal matter', [r'\bcriminal\b', r'\bconviction\b', r'\bconvictions\b', r'\bdui\b']),
]

# ═══════════════════════════════════════════════════════════════════
# URL UTILITIES
# ═══════════════════════════════════════════════════════════════════

def sanitize_url(url):
    if not url:
        return ''
    url = url.strip().rstrip('"\'\\ ')
    url = url.replace('"', '').replace("'", '')
    parts = url.split('://', 1)
    if len(parts) == 2:
        parts[1] = re.sub(r'/+', '/', parts[1])
        url = '://'.join(parts)
    return url

def normalize_url(url):
    if not url:
        return ''
    url = sanitize_url(url).lower().strip()
    if url.startswith('http://'):
        url = 'https://' + url[7:]
    if '://www.' in url:
        url = url.replace('://www.', '://')
    if url.endswith('/') and url.count('/') > 3:
        url = url.rstrip('/')
    return url

def url_variants(url):
    url = sanitize_url(url)
    v = {url, url.rstrip('/'), url.rstrip('/') + '/'}
    for u in list(v):
        if '://www.' in u:
            v.add(u.replace('://www.', '://'))
        elif '://' in u:
            v.add(u.replace('://', '://www.'))
    return list(v)


def canonical_page_key(url):
    """Canonical page identity for implementation rendering joins.

    Collapse slash/non-slash variants for the same page while preserving raw URL
    values elsewhere for redirect diagnostics and technical debugging.
    """
    n = normalize_url(url)
    if not n:
        return ''
    if n.endswith('/') and n.count('/') > 2:
        n = n.rstrip('/')
    return n


def build_legacy_section10_pages(all_pages, crawl_meta_by_key):
    pages = []
    for page in all_pages:
        page_url = sanitize_url(page[0])
        page_key = canonical_page_key(page_url)
        crawl_row = crawl_meta_by_key.get(page_key, {})
        pages.append({
            'url': page_url,
            'path': get_page_path(page_url),
            'crawl': {
                'title': crawl_row.get('title', '') or '',
                'h1': crawl_row.get('h1', '') or '',
            },
        })
    return pages

def get_page_path(url):
    if not url or not url.startswith('http'):
        return url or '/'
    try:
        return urlparse(url).path or '/'
    except:
        return '/'

def is_homepage(url):
    path = get_page_path(url)
    return path in ('/', '', '/home', '/index.html', '/index.php')

def page_type_bucket(page_type):
    pt = (page_type or '').strip().lower()
    if pt in ('homepage', 'home'):
        return 0
    if pt in ('service', 'service_page', 'service_location', 'geo_service_page'):
        return 1
    return 2


def load_json_container(value):
    if isinstance(value, (dict, list)):
        return value
    if not value:
        return {}
    try:
        return json.loads(value)
    except Exception:
        return {}


def impl_action_authority_score(row):
    action_type = (row.get('action_type', '') or '').strip().lower()
    score = ACTION_TYPE_PRIORITY.get(action_type, 0)

    source_tools = load_json_container(row.get('source_tools_json'))
    source_tokens = set()
    if isinstance(source_tools, dict):
        source_tokens.update(str(k).lower() for k in source_tools.keys())
        source_tokens.update(
            str(v).lower() for v in source_tools.values()
            if isinstance(v, (str, int, float))
        )
    elif isinstance(source_tools, list):
        source_tokens.update(str(v).lower() for v in source_tools if v is not None)

    if {'semantic_rewrite_briefs', 'semantic_rewrite_planner'} & source_tokens:
        score += 100
    if row.get('semantic_triple_applied'):
        score += 50
    if (row.get('replace_text') or row.get('suggested_text')):
        score += 10
    if (row.get('find_text') or row.get('current_text')):
        score += 5
    return score


def impl_action_sort_key(row):
    return (
        impl_action_authority_score(row),
        str(row.get('updated_at') or ''),
        str(row.get('created_at') or ''),
        int(row.get('id') or 0),
    )


def _is_verified_live_action(row):
    """True when an implementation action has already been verified on the live site."""
    return (row.get('status') or '').strip().lower() == 'verified_live'


def _render_verified_live_action(L, ia, label):
    """Render completed/live actions as evidence, not as pending implementation tasks."""
    L.append(f"- IMPLEMENTATION STATUS: Verified live — {label} already matches the approved recommendation.")
    live_value = sanitize_content(ia.get('suggested_text') or ia.get('replace_text') or '')
    if live_value:
        L.append(f"- VERIFIED LIVE VALUE: {live_value} ({len(live_value)} chars)")
    why = _normalize_reason_why(ia.get('reason_why', ''))
    if why:
        L.append(f"- WHY: {why}")
    L.append(f"- DB ID (implementation_actions): {ia.get('id', '')}")

# ═══════════════════════════════════════════════════════════════════
# SANITIZERS
# ═══════════════════════════════════════════════════════════════════

def sanitize_title(title):
    """Fix broken rec titles: trailing quotes, URL artifacts, em dashes."""
    if not title:
        return ''
    # Remove trailing quote marks
    title = title.rstrip('" \'')
    # Remove URL fragments that got concatenated
    title = re.sub(r'\s*[—-]\s*"?\s*https?://\S*', '', title)
    title = re.sub(r'\s*[—-]\s*"?\s*$', '', title)
    # Remove orphan quotes
    title = title.strip('" \'')
    # Replace em dashes with regular dashes
    title = title.replace('—', '-').replace('\u2014', '-')
    return title.strip()

def sanitize_content(text):
    """Sanitize content for delivery + hook safety."""
    if not text:
        return ''
    t = text.replace('—', '-').replace('\u2014', '-')
    # Hook-safe replacements for banned AI-slop phrases
    t = re.sub(r'\bwe understand that\b', 'you are dealing with', t, flags=re.IGNORECASE)
    t = re.sub(r'\bcomprehensive approach\b', 'focused defense strategy', t, flags=re.IGNORECASE)
    t = re.sub(r'\bour team of experienced\b', 'our', t, flags=re.IGNORECASE)
    t = re.sub(r'\bnavigating the complexities of\b', 'handling', t, flags=re.IGNORECASE)
    t = re.sub(r'\bnavigating the complexities\b', 'handling the details', t, flags=re.IGNORECASE)
    t = re.sub(r'\bnavigating these\b', 'handling these', t, flags=re.IGNORECASE)
    t = re.sub(r'\bnavigating the\b', 'handling the', t, flags=re.IGNORECASE)
    t = re.sub(r'\bdelve into\b', 'review', t, flags=re.IGNORECASE)
    t = re.sub(r'(?<![\w./-])www(?![\w./-])', '[REDACTED_NAME]', t, flags=re.IGNORECASE)
    return t


def _slug_to_label(slug):
    clean = re.sub(r'[-_]+', ' ', (slug or '').strip('/'))
    clean = re.sub(r'\s+', ' ', clean).strip()
    return clean.title() if clean else ''


def _page_label_for_fallback(path, title, h1, brand):
    if h1:
        return sanitize_title(h1)
    clean_title = sanitize_title(title or '')
    if brand:
        clean_title = re.sub(rf'\s*[|:-]\s*{re.escape(brand)}\s*$', '', clean_title, flags=re.IGNORECASE).strip()
    if clean_title:
        return clean_title
    slug = get_page_path(path).strip('/').split('/')[-1] if path else ''
    return _slug_to_label(slug)


def _looks_like_person_page(path, h1):
    slug = get_page_path(path).strip('/').split('/')[-1] if path else ''
    if not slug or '/' in slug:
        return False
    parts = [p for p in slug.split('-') if p]
    if len(parts) not in (2, 3) or not all(p.isalpha() for p in parts):
        return False
    label = sanitize_title(h1 or '')
    return bool(label and all(token[:1].isupper() for token in label.split()[:len(parts)]))


def _infer_role_from_meta(meta):
    text = sanitize_content(meta or '')
    patterns = [
        r'role as ([^.!]+?) at',
        r'meet [^,]+, ([^.!]+?) at',
        r'learn more about [^,]+ and (?:his|her|their) role as ([^.!]+?) at',
    ]
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            return match.group(1).strip().rstrip('!,.').title()
    return ''


def _fallback_title_suggestion(path, title, h1, meta, brand):
    path_value = get_page_path(path or '')
    label = _page_label_for_fallback(path_value, title, h1, brand)
    brand_value = brand or '[REDACTED_NAME]'
    lower_path = path_value.lower()
    if lower_path.startswith('/privacy-policy'):
        return f'Privacy Policy and Data Use Terms | {brand_value}'
    if lower_path.startswith('/terms-and-conditions'):
        return f'Terms and Conditions for Website Use | {brand_value}'
    if lower_path.startswith('/reviews') or 'testimonial' in label.lower():
        return f'Client Reviews and Testimonials | {brand_value}'
    if lower_path.startswith('/who-we-serve'):
        return f'Who {brand_value} Serves for License Defense Matters'
    if _looks_like_person_page(path_value, h1 or label):
        role = _infer_role_from_meta(meta)
        if role:
            return f'{label} | {role} | {brand_value}'
        return f'{label} | Team Member | {brand_value}'
    return f'{label} | {brand_value}' if label else sanitize_title(title or '')


def _fallback_meta_suggestion(path, title, h1, meta, brand):
    path_value = get_page_path(path or '')
    label = _page_label_for_fallback(path_value, title, h1, brand)
    brand_value = brand or '[REDACTED_NAME]'
    lower_path = path_value.lower()
    if lower_path.startswith('/privacy-policy'):
        return f"Read {brand_value}'s privacy policy covering data collection, cookies, and how to contact the firm with privacy questions."
    if lower_path.startswith('/terms-and-conditions'):
        return f'Review the website terms and conditions for {brand_value}, including site use, submissions, and contact details.'
    if lower_path.startswith('/reviews') or 'testimonial' in label.lower():
        return f'Read client reviews and representative outcomes for {brand_value}, then contact the firm to discuss your professional license matter.'
    if lower_path.startswith('/who-we-serve'):
        return f'See the professionals and license holders {brand_value} represents, and find the service page that matches your board or licensing issue.'
    if _looks_like_person_page(path_value, h1 or label):
        role = _infer_role_from_meta(meta) or 'team member'
        return f'Meet {label}, {role.lower()} at {brand_value}, and learn how {label.split()[0] if label else "they"} supports clients throughout the process.'
    if meta:
        return sanitize_content(meta)
    return f'Learn more about {label} at {brand_value}.' if label else f'Learn more about {brand_value}.'


def _fallback_content_addition(path, title, h1, brand, word_count):
    path_value = get_page_path(path or '')
    label = _page_label_for_fallback(path_value, title, h1, brand)
    lower_path = path_value.lower()
    if lower_path.startswith('/privacy-policy'):
        return {
            'approx_words': '120-180',
            'where': 'Add this near the top of the page, before the first policy subsection.',
            'what': 'Add a short overview that explains what the policy covers, who it applies to, the effective or last-updated date, and the best contact method for privacy questions.',
        }
    if lower_path.startswith('/terms-and-conditions'):
        return {
            'approx_words': '120-180',
            'where': 'Add this near the top of the page, before the detailed legal terms.',
            'what': 'Add a short summary explaining who the terms apply to, what site use or submissions they govern, and where users should go if they need legal help instead of policy details.',
        }
    if lower_path.startswith('/reviews') or 'testimonial' in label.lower():
        return {
            'approx_words': '120-180',
            'where': 'Add this before the first testimonial block.',
            'what': 'Add an intro that explains what types of matters these reviews relate to, why representative outcomes vary by case, and where readers should go next to see the related service pages or contact the firm.',
        }
    if lower_path.startswith('/who-we-serve'):
        return {
            'approx_words': '180-260',
            'where': 'Add this immediately below the H1 and before the audience list.',
            'what': 'Add a clear intro explaining the main professional groups the firm represents, the boards or agencies involved, and direct readers to the most relevant service pages for their license issue.',
        }
    if _looks_like_person_page(path_value, h1 or label):
        return {
            'approx_words': '180-260',
            'where': 'Add this below the current bio paragraph.',
            'what': f'Expand the {label or "team member"} bio with role responsibilities, years or scope of experience, how this person supports clients, and 2 to 3 concrete trust details that help visitors understand why this team member matters.',
        }
    target_words = '180-260' if int(word_count or 0) < 300 else '120-180'
    return {
        'approx_words': target_words,
        'where': 'Add this near the top of the page, before the closing CTA.',
        'what': f'Add a concrete section explaining who {label or "this page"} is for, what problem it helps solve, and the next step a visitor should take.',
    }

def _exact_prompt(audit_id, domain, request):
    client_label = (domain or '').replace('www.', '').strip() or 'this client'
    prompt = f"@[REDACTED_NAME] {request} for {client_label} audit {audit_id}."
    return f'Type exactly: `{prompt}`'

def _truncation_prompt(audit_id, domain, section_label, shown, total, last_db_id=None):
    remaining = max(int(total or 0) - int(shown or 0), 0)
    if remaining <= 0:
        return _exact_prompt(audit_id, domain, f"send me the full {section_label}")
    if last_db_id not in (None, '', 'N/A'):
        return _exact_prompt(audit_id, domain, f"send me the remaining {remaining} {section_label}, continuing after DB ID {last_db_id}")
    return _exact_prompt(audit_id, domain, f"send me the remaining {remaining} {section_label}")

def _full_section_prompt(audit_id, domain, section_label):
    return _exact_prompt(audit_id, domain, f"send me the full {section_label}")

def remove_brand_from_h1(h1, brand):
    """Strip brand name from H1 suggestions."""
    if not h1 or not brand:
        return h1
    # Remove brand at start or end
    patterns = [
        rf'^{re.escape(brand)}\s*[-|:]\s*',
        rf'\s*[-|:]\s*{re.escape(brand)}$',
        rf'^{re.escape(brand)}\s+',
    ]
    for p in patterns:
        h1 = re.sub(p, '', h1, flags=re.IGNORECASE)
    return h1.strip()


def _normalized_compare_text(text):
    clean = sanitize_content(text or '')
    clean = re.sub(r'\s+', ' ', clean).strip().strip('"')
    return clean.lower()


def _is_opening_paragraph_target(value):
    lower = _normalized_compare_text(value)
    return (
        'opening paragraph' in lower
        or 'opening body paragraph' in lower
        or 'first body paragraph' in lower
        or 'first 2 sentences' in lower
        or ('sentence 2' in lower and 'under the h1' in lower)
    )


def _texts_overlap(left, right):
    left_norm = _normalized_compare_text(left)
    right_norm = _normalized_compare_text(right)
    if not left_norm or not right_norm:
        return False
    return left_norm == right_norm or left_norm in right_norm or right_norm in left_norm


def _future_state_tokens(text):
    raw = _normalized_compare_text(text)
    return {
        token for token in re.findall(r'[a-z0-9]+', raw)
        if len(token) >= 4 and token not in LINK_TOPIC_STOPWORDS and token not in {'will', 'when', 'then', 'than', 'they', 'them', 'their', 'there', 'which'}
    }


def _future_state_bigrams(text):
    raw = _normalized_compare_text(text)
    tokens = [
        token for token in re.findall(r'[a-z0-9]+', raw)
        if len(token) >= 4 and token not in LINK_TOPIC_STOPWORDS and token not in {'will', 'when', 'then', 'than', 'they', 'them', 'their', 'there', 'which'}
    ]
    return {f'{left} {right}' for left, right in zip(tokens, tokens[1:])}


def _future_state_overlap(left, right):
    if _texts_overlap(left, right):
        return True
    left_tokens = _future_state_tokens(left)
    right_tokens = _future_state_tokens(right)
    if not left_tokens or not right_tokens:
        return False
    shared = left_tokens & right_tokens
    if len(shared) >= 5:
        return True
    if len(shared) >= 3 and (_future_state_bigrams(left) & _future_state_bigrams(right)):
        return True
    smaller = min(len(left_tokens), len(right_tokens))
    if smaller >= 6 and len(shared) >= 4 and (len(shared) / smaller) >= 0.67:
        return True
    return False


def _semantic_triple_conflicts_with_opening(triple_ia, opening_rows):
    triple_find = triple_ia.get('find_text') or triple_ia.get('current_text') or ''
    triple_replace = triple_ia.get('replace_text') or triple_ia.get('suggested_text') or ''
    triple_placement = triple_ia.get('placement') or ''
    for opening in opening_rows or []:
        opening_find = opening.get('find_text') or opening.get('current_text') or ''
        opening_replace = opening.get('replace_text') or opening.get('suggested_text') or ''
        opening_placement = opening.get('placement') or ''
        if _texts_overlap(triple_find, opening_find):
            return True
        if _texts_overlap(triple_replace, opening_replace):
            return True
        if _is_opening_paragraph_target(triple_placement) and _is_opening_paragraph_target(opening_placement):
            if not opening_find or not triple_find:
                return True
    return False


def _semantic_triple_conflicts_with_h1(triple_ia, h1_rows):
    triple_find = triple_ia.get('find_text') or triple_ia.get('current_text') or ''
    triple_replace = triple_ia.get('replace_text') or triple_ia.get('suggested_text') or ''
    for h1 in h1_rows or []:
        h1_text = h1.get('suggested_text') or h1.get('replace_text') or h1.get('current_text') or ''
        if _future_state_overlap(triple_find, h1_text):
            return True
        if _future_state_overlap(triple_replace, h1_text):
            return True
    return False


def _content_rewrite_conflicts_with_opening(rewrite_row, opening_rows):
    element_type = _normalized_compare_text(rewrite_row.get('element_type') or '')
    current = rewrite_row.get('current_content') or rewrite_row.get('find_text') or ''
    suggested = rewrite_row.get('suggested_content') or rewrite_row.get('replace_text') or ''
    reasoning = _normalized_compare_text(rewrite_row.get('reasoning') or rewrite_row.get('reason_why') or '')
    openingish = element_type in {'opening_para', 'opening_paragraph', 'opening'}
    opening_reason = 'opening paragraph' in reasoning or 'semantic brief opening' in reasoning

    for opening in opening_rows or []:
        opening_find = opening.get('find_text') or opening.get('current_text') or ''
        opening_replace = opening.get('replace_text') or opening.get('suggested_text') or ''
        if _future_state_overlap(current, opening_find) and _future_state_overlap(suggested, opening_replace):
            return True
        if openingish and (_future_state_overlap(current, opening_find) or _future_state_overlap(suggested, opening_replace)):
            return True
        if opening_reason and (_future_state_overlap(current, opening_find) or _future_state_overlap(suggested, opening_replace)):
            return True
    return False


def _parse_numbered_rewrite_parts(text, labels):
    raw = str(text or '')
    pattern = re.compile(rf'(?is)(?:^|\n)\s*(?:{"|".join(labels)})\s*#\s*(\d+)\s*:\s*')
    matches = list(pattern.finditer(raw))
    if not matches:
        return []
    parts = []
    for idx, match in enumerate(matches):
        start = match.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(raw)
        value = sanitize_content(raw[start:end]).strip().strip('"')
        parts.append({'num': match.group(1), 'text': value})
    return parts


def _bundle_content_rewrite_pairs(rewrite_row):
    current_parts = _parse_numbered_rewrite_parts(
        rewrite_row.get('current_content') or rewrite_row.get('find_text') or '',
        ['FIND', 'BEFORE'],
    )
    replace_parts = _parse_numbered_rewrite_parts(
        rewrite_row.get('suggested_content') or rewrite_row.get('replace_text') or '',
        ['REPLACE WITH', 'REPLACE', 'AFTER'],
    )
    if not current_parts or not replace_parts:
        return []

    replace_by_num = {part['num']: part['text'] for part in replace_parts if part.get('text')}
    pairs = []
    for part in current_parts:
        find_text = part.get('text') or ''
        replace_text = replace_by_num.get(part['num'], '')
        if not find_text and not replace_text:
            continue
        pairs.append({'num': part['num'], 'find': find_text, 'replace': replace_text})
    return pairs


def _bundled_pair_conflicts_with_opening(pair, opening_rows):
    for opening in opening_rows or []:
        opening_find = opening.get('find_text') or opening.get('current_text') or ''
        opening_replace = opening.get('replace_text') or opening.get('suggested_text') or ''
        if _future_state_overlap(pair.get('find', ''), opening_find):
            return True
        if _future_state_overlap(pair.get('replace', ''), opening_replace):
            return True
    return False


def _content_rewrite_conflicts_with_semantic_triple(rewrite_row, semantic_rows):
    current = rewrite_row.get('current_content') or rewrite_row.get('find_text') or ''
    suggested = rewrite_row.get('suggested_content') or rewrite_row.get('replace_text') or ''
    for triple in semantic_rows or []:
        triple_find = triple.get('find_text') or triple.get('current_text') or ''
        triple_replace = triple.get('replace_text') or triple.get('suggested_text') or ''
        if _future_state_overlap(current, triple_find):
            return True
        if _future_state_overlap(suggested, triple_replace):
            return True
    return False


def _content_rewrite_conflicts_with_h1(rewrite_row, h1_rows):
    current = rewrite_row.get('current_content') or rewrite_row.get('find_text') or ''
    suggested = rewrite_row.get('suggested_content') or rewrite_row.get('replace_text') or ''
    for h1 in h1_rows or []:
        h1_text = h1.get('suggested_text') or h1.get('replace_text') or h1.get('current_text') or ''
        if _future_state_overlap(current, h1_text):
            return True
        if _future_state_overlap(suggested, h1_text):
            return True
    return False


def _bundled_pair_conflicts_with_semantic_triple(pair, semantic_rows):
    for triple in semantic_rows or []:
        triple_find = triple.get('find_text') or triple.get('current_text') or ''
        triple_replace = triple.get('replace_text') or triple.get('suggested_text') or ''
        if _future_state_overlap(pair.get('find', ''), triple_find):
            return True
        if _future_state_overlap(pair.get('replace', ''), triple_replace):
            return True
    return False


def _bundled_pair_conflicts_with_h1(pair, h1_rows):
    for h1 in h1_rows or []:
        h1_text = h1.get('suggested_text') or h1.get('replace_text') or h1.get('current_text') or ''
        if _future_state_overlap(pair.get('find', ''), h1_text):
            return True
        if _future_state_overlap(pair.get('replace', ''), h1_text):
            return True
    return False


def _prepare_section8_content_rewrite(rewrite_row, opening_rows, semantic_rows=None, h1_rows=None):
    bundled_pairs = _bundle_content_rewrite_pairs(rewrite_row)
    if bundled_pairs:
        kept_pairs = [
            pair for pair in bundled_pairs
            if not _bundled_pair_conflicts_with_opening(pair, opening_rows)
            and not _bundled_pair_conflicts_with_semantic_triple(pair, semantic_rows or [])
            and not _bundled_pair_conflicts_with_h1(pair, h1_rows or [])
        ]
        if not kept_pairs:
            return None
        normalized = dict(rewrite_row)
        normalized['_rewrite_pairs'] = kept_pairs
        return normalized
    if _content_rewrite_conflicts_with_opening(rewrite_row, opening_rows):
        return None
    if _content_rewrite_conflicts_with_semantic_triple(rewrite_row, semantic_rows or []):
        return None
    if _content_rewrite_conflicts_with_h1(rewrite_row, h1_rows or []):
        return None
    return dict(rewrite_row)


def _section8_conflicts_with_future_state(candidate_text, future_state_texts):
    candidate = sanitize_content(str(candidate_text or ''))
    if not candidate:
        return False
    return any(_future_state_overlap(candidate, existing) for existing in future_state_texts if sanitize_content(existing))


def _remember_section8_future_state(future_state_texts, *texts):
    for text in texts:
        clean = sanitize_content(str(text or ''))
        if not clean:
            continue
        if any(sanitize_content(existing).lower() == clean.lower() for existing in future_state_texts):
            continue
        future_state_texts.append(clean)


def _append_sentences_after_first_sentence(paragraph, additions):
    """Return one replacement paragraph with semantic additions baked in.

    Support items that target the opening paragraph should not render as a
    second mysterious task. If the paragraph is already being rewritten, fold
    the semantic sentence(s) into that replacement text directly.
    """
    base = sanitize_content(paragraph or '')
    if not base:
        return base
    clean_additions = []
    for addition in additions or []:
        clean = sanitize_content(addition or '').strip().strip('"')
        if not clean:
            continue
        if clean.lower() in base.lower():
            continue
        if clean.lower() in {existing.lower() for existing in clean_additions}:
            continue
        clean_additions.append(clean)
    if not clean_additions:
        return base
    sentences = _split_sentences(base)
    insert_text = ' '.join(clean_additions)
    if sentences:
        first = sentences[0]
        remainder = base[len(first):].lstrip()
        return f"{first} {insert_text}" + (f" {remainder}" if remainder else '')
    return f"{base} {insert_text}"


def _fold_opening_targeted_support_items(opening_row, support_items):
    """Merge opening-targeted semantic ADDs into an opening rewrite row copy."""
    if not opening_row or not support_items:
        return opening_row, support_items, []
    mergeable = []
    remaining = []
    for item in support_items:
        if (
            item.get('kind') == 'semantic_triple'
            and not sanitize_content(item.get('find', ''))
            and sanitize_content(item.get('replace', ''))
            and _is_opening_paragraph_target(item.get('where', ''))
        ):
            mergeable.append(item)
        else:
            remaining.append(item)
    if not mergeable:
        return opening_row, support_items, []

    folded = dict(opening_row)
    base_replace = folded.get('replace_text') or folded.get('suggested_text') or ''
    additions = [item.get('replace', '') for item in mergeable]
    merged_replace = _append_sentences_after_first_sentence(base_replace, additions)
    folded['replace_text'] = merged_replace
    folded['suggested_text'] = merged_replace
    folded['_folded_semantic_support_ids'] = [item.get('db_id', '') for item in mergeable if item.get('db_id')]
    return folded, remaining, mergeable


def _build_section8_comprehensive_items(ia_h1_ready, ia_opening_ready, ia_semantic_ready, ia_content_ready, section_rw):
    future_state_texts = []
    if ia_h1_ready:
        _remember_section8_future_state(future_state_texts, ia_h1_ready[0].get('suggested_text', ''))
    if ia_opening_ready:
        opening = ia_opening_ready[0]
        _remember_section8_future_state(
            future_state_texts,
            opening.get('replace_text', '') or opening.get('suggested_text', ''),
        )

    support_items = []

    for ia in ia_semantic_ready:
        candidate = sanitize_content(ia.get('replace_text') or ia.get('suggested_text') or '')
        if not candidate or _section8_conflicts_with_future_state(candidate, future_state_texts):
            continue
        support_items.append({
            'kind': 'semantic_triple',
            'db_id': ia.get('id', ''),
            'title': ia.get('title', ''),
            'find': sanitize_content(ia.get('find_text') or ia.get('current_text') or ''),
            'replace': sanitize_content(ia.get('replace_text') or ia.get('suggested_text') or ''),
            'why': _normalize_reason_why(ia.get('reason_why', '')),
            'where': ia.get('placement', ''),
        })
        _remember_section8_future_state(future_state_texts, candidate)

    for ia in ia_content_ready:
        candidate = sanitize_content(ia.get('suggested_text') or '')
        if not candidate or _section8_conflicts_with_future_state(candidate, future_state_texts):
            continue
        problem, bullets = _format_content_addition(candidate, ia.get('reason_why', ''))
        support_items.append({
            'kind': 'content_addition',
            'db_id': ia.get('id', ''),
            'title': problem,
            'bullets': bullets,
            'where': ia.get('placement', ''),
            'why': _normalize_reason_why(ia.get('reason_why', '')),
        })
        _remember_section8_future_state(future_state_texts, candidate)

    for rw in section_rw:
        rewrite_pairs = rw.get('_rewrite_pairs') or []
        if rewrite_pairs:
            kept_pairs = []
            for pair in rewrite_pairs:
                pair_replace = sanitize_content(pair.get('replace', ''))
                if pair_replace and _section8_conflicts_with_future_state(pair_replace, future_state_texts):
                    continue
                kept_pairs.append({
                    'find': sanitize_content(pair.get('find', '')),
                    'replace': pair_replace,
                })
                _remember_section8_future_state(future_state_texts, pair_replace)
            if kept_pairs:
                support_items.append({
                    'kind': 'legacy_rewrite_pairs',
                    'db_id': rw.get('id', ''),
                    'pairs': kept_pairs,
                    'why': _normalize_reason_why(rw.get('reasoning', '')),
                })
            continue

        candidate = sanitize_content(rw.get('suggested_content') or rw.get('replace_text') or '')
        if not candidate or _section8_conflicts_with_future_state(candidate, future_state_texts):
            continue
        support_items.append({
            'kind': 'legacy_rewrite',
            'db_id': rw.get('id', ''),
            'find': sanitize_content(rw.get('current_content') or rw.get('find_text') or ''),
            'replace': candidate,
            'why': _normalize_reason_why(rw.get('reasoning', '')),
        })
        _remember_section8_future_state(future_state_texts, candidate)

    return future_state_texts, support_items


def _fallback_semantic_items_from_missing(triples_missing, crawl, limit=5):
    items = []
    for t in (triples_missing or [])[:limit]:
        subj = sanitize_content(t.get('triple_subject', '?'))
        pred = sanitize_content(t.get('triple_predicate', '?'))
        obj = sanitize_content(t.get('triple_object', '?'))
        if not subj or not pred or not obj:
            continue
        sentence = _semantic_support_sentence_from_triple(crawl or {}, subj, pred, obj)
        items.append({
            'id': t.get('id', ''),
            'title': f"Add semantic triple: {subj} -> {pred} -> {obj}",
            'replace_text': sentence,
            'suggested_text': sentence,
            'placement': _infer_triple_where(crawl or {}, subj, pred, obj),
            'reason_why': 'Semantic triple is missing from the page and should be implemented in body copy, not left as diagnostic only.',
        })
    return items


def _semantic_support_sentence_from_triple(crawl, subject, predicate, obj):
    """Turn a missing diagnostic triple into implementation-grade body copy.

    Avoid bare "Brand provides/offers X" and repeated service-area boilerplate.
    The output should be specific enough to survive duplicate/generic gates while
    still reflecting the semantic relation that was missing.
    """
    h1 = sanitize_content((crawl or {}).get('h1') or '')
    title = sanitize_content((crawl or {}).get('title') or '')
    page_label = _clean_semantic_support_label(remove_brand_from_h1(h1 or title, subject).strip(' |-') or sanitize_content(obj))
    raw_obj = sanitize_content(obj or page_label)
    subj = sanitize_content(subject)
    pred = sanitize_content(predicate).lower()
    service = raw_obj if pred in {'serves', 'is located in'} else _clean_semantic_support_label(raw_obj)
    service_lower = service[:1].lower() + service[1:] if service else 'this treatment'
    label_lower = page_label[:1].lower() + page_label[1:] if page_label else service_lower
    if re.search(r'\bbefore\s+and\s+after\s+photos\b', label_lower, flags=re.I):
        label_lower = 'before and after photos'

    if pred in {'provides', 'offers'}:
        return (
            f"Patients reviewing {label_lower} should see how {subj} evaluates candidacy, "
            f"treatment goals, realistic results, and expected recovery before recommending {service_lower}."
        )
    if pred in {'serves', 'is located in'}:
        return (
            f"In the {label_lower} overview, mention that patients from {service} can request a private consultation "
            f"for this specific concern with Dr. [REDACTED_NAME]."
        )
    if pred in {'helps', 'supports', 'assists'}:
        return (
            f"Add patient-focused copy explaining which symptoms, anatomy concerns, or quality-of-life goals make someone a fit for {label_lower}."
        )
    if pred in {'requires', 'involves'}:
        return (
            f"Expand the treatment explanation so it states that {label_lower} involves {service_lower}, including what the patient should expect during evaluation and planning."
        )
    if pred in {'improves', 'addresses', 'reduces'}:
        return (
            f"Tie the {label_lower} section to the patient outcome directly: explain how the treatment {pred} {service_lower} and when that outcome is realistic."
        )
    return (
        f"Add one page-specific sentence connecting {label_lower} to {service_lower}, patient evaluation, and the next consultation step."
    )


def _clean_semantic_support_label(text):
    label = sanitize_content(text or '')
    label = re.sub(r'\s+', ' ', label).strip(' -|:')
    # H1/title data can contain duplicated marketing tails; keep the service/topic core.
    label = re.sub(r'\s+by\s+Dr\.?\s+David\s+Ghozland.*$', '', label, flags=re.I).strip(' -|:')
    label = re.sub(r'\s+using\s+The\s+Intimate\s+Renewal.*$', '', label, flags=re.I).strip(' -|:')
    label = re.sub(r'\s+in\s+Orange\s+County\b.*$', '', label, flags=re.I).strip(' -|:')
    label = re.sub(r'\s+Orange\s+County\b.*$', '', label, flags=re.I).strip(' -|:')
    label = re.sub(r'\s+Los\s+Angeles\b.*$', '', label, flags=re.I).strip(' -|:')
    label = re.sub(r'^Orange\s+County\s+', '', label, flags=re.I).strip(' -|:')
    label = re.sub(r'^Los\s+Angeles\s+', '', label, flags=re.I).strip(' -|:')
    words = label.split()
    if len(words) % 2 == 0 and [w.lower() for w in words[:len(words)//2]] == [w.lower() for w in words[len(words)//2:]]:
        label = ' '.join(words[:len(words)//2]).strip(' -|:')
    if re.search(r'\bbefore\s+(?:&|and)\s+after\s+(?:pics?|pictures?)\b', label, flags=re.I):
        label = re.sub(r'\bbefore\s+(?:&|and)\s+after\s+(?:pics?|pictures?)\b', 'Before and After Photos', label, flags=re.I)
    words = label.split()
    if len(words) > 8:
        label = ' '.join(words[:8]).strip(' -|:')
    return label or 'this treatment'


def _sanitize_abcd_recommendation_for_doc(text):
    rec = sanitize_content(text or '')
    # ABCD scorer examples were originally law-firm flavored. Do not render legal
    # examples into medical/healthcare implementation docs.
    rec = re.sub(
        r"Example:\s*'A first-time DUI[^']*'",
        "Example: 'Patients dealing with discomfort, intimacy changes, or recovery questions need clear next-step guidance before booking a consultation.'",
        rec,
        flags=re.I,
    )
    return rec


def _fallback_h1_from_title_signal(ia_by_family, rewrites, page_recs, current_h1_display, brand):
    candidates = []

    content_plan = _parse_content_update_plan(ia_by_family)
    if content_plan:
        approved_h1 = sanitize_content((content_plan.get('payload', {}) or {}).get('approved_h1_direction', ''))
        if approved_h1:
            candidates.append(approved_h1)

    for ia in ia_by_family.get('title_rewrite', []):
        cand = sanitize_content(ia.get('suggested_text') or ia.get('replace_text') or '')
        if cand:
            candidates.append(cand)

    for rw in rewrites:
        if (rw.get('element_type', '') or '').lower() in ('title', 'title_tag'):
            cand = sanitize_content(rw.get('suggested_content') or rw.get('replace_text') or '')
            if cand:
                candidates.append(cand)

    for rec in page_recs:
        if (rec.get('category', '') or '').lower() == 'title_tag':
            cand = sanitize_content(rec.get('replace_text') or '')
            if cand:
                candidates.append(cand)

    for cand in candidates:
        normalized = remove_brand_from_h1(cand, brand).strip(' |-')
        if normalized and not _is_noop_rewrite(current_h1_display, normalized):
            return normalized, 'H1 should align to the approved title direction and semantic brief, not silently stay on a weaker variant.'

    return '', ''


def _parse_content_update_plan(ia_by_family):
    rows = ia_by_family.get('content_update_plan', []) or []
    for row in rows:
        raw = row.get('source_signals_json') or '{}'
        try:
            parsed = json.loads(raw) if isinstance(raw, str) else (raw or {})
        except Exception:
            parsed = {}
        if not isinstance(parsed, dict):
            continue
        if not parsed.get('opening_foundation') and not parsed.get('support_items'):
            continue
        return {
            'row': row,
            'payload': parsed,
        }
    return None


def _is_noop_rewrite(current_text, suggested_text):
    current = _normalized_compare_text(current_text)
    suggested = _normalized_compare_text(suggested_text)
    return bool(current and suggested and current == suggested)


def _dedupe_exact_semantic_triple_rows(rows):
    deduped = []
    seen = set()
    for ia in rows or []:
        key = (
            _normalized_compare_text(ia.get('find_text') or ia.get('current_text') or ''),
            _normalized_compare_text(ia.get('replace_text') or ia.get('suggested_text') or ''),
            _normalized_compare_text(ia.get('placement') or ''),
            _normalized_compare_text(ia.get('reason_why') or ''),
        )
        if key in seen:
            continue
        seen.add(key)
        deduped.append(ia)
    return deduped


def _format_semantic_triple_desc(value):
    parsed = value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except Exception:
            return sanitize_content(value)

    if isinstance(parsed, list):
        if len(parsed) >= 3 and not any(isinstance(item, (list, dict)) for item in parsed):
            return sanitize_content(' -> '.join(str(item) for item in parsed[:3]))
        rendered = []
        for item in parsed:
            if isinstance(item, list) and len(item) >= 3:
                rendered.append(sanitize_content(' -> '.join(str(part) for part in item[:3])))
            elif isinstance(item, dict):
                subj = item.get('subject') or item.get('triple_subject') or ''
                pred = item.get('predicate') or item.get('triple_predicate') or ''
                obj = item.get('object') or item.get('triple_object') or ''
                if subj or pred or obj:
                    rendered.append(sanitize_content(f'{subj} -> {pred} -> {obj}'))
        if rendered:
            preview = '; '.join(rendered[:3])
            if len(rendered) > 3:
                preview = f'{preview}; +{len(rendered) - 3} more'
            return preview

    return sanitize_content(str(value or ''))


def _semantic_triple_cell(value):
    return sanitize_content(str(value or 'Not captured')).replace('|', '\\|').replace('\n', '<br>')


def _semantic_triple_item_desc(item):
    """Return a clean human-readable triple description without raw JSON blobs."""
    if not item:
        return ''
    for key in ('semantic_triple_applied', 'triple', 'title', 'replace', 'replace_text', 'suggested_text'):
        val = item.get(key) if isinstance(item, dict) else None
        if val:
            desc = _format_semantic_triple_desc(val)
            if desc:
                # Strip implementation prefix; the routing table already explains the action.
                desc = re.sub(r'^Add semantic triple:\s*', '', desc, flags=re.IGNORECASE).strip()
                return desc
    db_id = item.get('db_id') or item.get('id') if isinstance(item, dict) else ''
    return f'DB ID {db_id}' if db_id else ''


def _append_semantic_routing_table(L, items, id_label='implementation_actions', limit=3, section8_label='Section 8'):
    """Render semantic triple routing compactly instead of raw JSON or duplicate instructions."""
    descs = []
    ids = []
    for item in (items or [])[:limit]:
        desc = _semantic_triple_item_desc(item)
        if desc:
            descs.append(desc)
        db_id = item.get('db_id') or item.get('id') if isinstance(item, dict) else ''
        if db_id:
            ids.append(str(db_id))
    L.append("**Semantic Triple Routing Summary:**")
    L.append("- **Action required here:** none — do not edit from Section 2B.")
    L.append(f"- **Where handled:** {section8_label} content implementation.")
    if descs:
        L.append(f"- **Relationships covered:** {'; '.join(descs[:limit])}")
    else:
        L.append("- **Relationships covered:** semantic relationship support folded into the content plan.")
    if len(items or []) > limit:
        L.append(f"- **Additional relationships:** {len(items) - limit} more remain in the source data/full export.")
    if ids:
        L.append(f"DB IDs ({id_label}): {', '.join(ids)}")
    else:
        L.append(f"DB/source: `{id_label}`")
    L.append("")


def _assert_no_semantic_triple_collisions(page_url, rows):
    grouped = defaultdict(lambda: {'replacements': set(), 'ids': []})
    for ia in rows or []:
        find_key = _normalized_compare_text(ia.get('find_text') or ia.get('current_text') or '')
        replace_key = _normalized_compare_text(ia.get('replace_text') or ia.get('suggested_text') or '')
        if not find_key or not replace_key:
            continue
        grouped[find_key]['replacements'].add(replace_key)
        grouped[find_key]['ids'].append(str(ia.get('id', '')))

    collisions = []
    for bucket in grouped.values():
        if len(bucket['replacements']) > 1:
            collisions.append(','.join(sorted(set(bucket['ids']))))

    if collisions:
        raise RuntimeError(
            f"Semantic triple render collision for {page_url}: same paragraph target has multiple competing replacements (implementation_actions IDs {', '.join(collisions)})"
        )


def _fallback_link_anchor_from_crawl(crawl_row):
    if not crawl_row:
        return ''
    h1 = sanitize_content(crawl_row.get('h1', '') or '')
    if h1:
        return h1
    title = sanitize_content((crawl_row.get('title', '') or '').split('|')[0].strip())
    return title


def _derive_homepage_link_suggestions(cur, audit_id, homepage_url, existing_body_targets, limit=5):
    if not is_homepage(homepage_url):
        return []

    existing = {normalize_url(url) for url in (existing_body_targets or set()) if url}
    homepage_norm = normalize_url(homepage_url)
    homepage_crawl = query_url(cur, "SELECT * FROM crawl_pages WHERE audit_id = ? AND url = ?", audit_id, homepage_url)
    homepage_body_paragraphs = _extract_body_paragraphs(homepage_crawl)
    service_types = {'service', 'service_page', 'service_location', 'geo_service_page'}
    priority_rank = {'HIGH': 0, 'MEDIUM': 1, 'LOW': 2}
    candidates = []

    rows = cur.execute(
        """
        SELECT url, pagerank_score, internal_links_in, clicks_from_home, priority
        FROM internal_link_depth
        WHERE audit_id = ?
        ORDER BY id
        """,
        (audit_id,),
    ).fetchall()

    for row in rows:
        target_url = row['url'] if isinstance(row, dict) else row[0]
        target_norm = normalize_url(target_url)
        if not target_norm or target_norm == homepage_norm or target_norm in existing:
            continue

        class_row = query_url(cur, "SELECT page_type FROM page_classifications WHERE audit_id = ? AND url = ?", audit_id, target_url)
        page_type = (class_row or {}).get('page_type', '') if class_row else ''
        if (page_type or '').strip().lower() not in service_types:
            continue

        crawl_row = query_url(cur, "SELECT * FROM crawl_pages WHERE audit_id = ? AND url = ?", str(audit_id), target_url)
        anchor_text = _fallback_link_anchor_from_crawl(crawl_row)
        if not anchor_text:
            continue
        topical_hint = 0
        if homepage_body_paragraphs:
            topical_hint = 1 if _should_render_internal_link_suggestion(anchor_text, get_page_path(target_url) or target_url, 1, homepage_body_paragraphs) else 0

        candidates.append({
            'url': target_url,
            'anchor_text': anchor_text,
            'pagerank_score': row['pagerank_score'] or 0,
            'topical_score': 1,
            'topical_hint': topical_hint,
            'reason': 'Homepage fallback suggestion for a priority service page that still needs stronger contextual support.',
            'priority_rank': priority_rank.get((row['priority'] or '').upper(), 3),
            'internal_links_in': row['internal_links_in'] or 0,
            'clicks_from_home': row['clicks_from_home'] or 0,
        })

    candidates.sort(key=lambda r: (
        -r['topical_hint'],
        r['priority_rank'],
        r['pagerank_score'],
        r['internal_links_in'],
        -r['clicks_from_home'],
        r['url'],
    ))
    return candidates[:limit]


def _extract_body_paragraphs(crawl_row):
    """Return plain body paragraphs from crawl data only, never full-page HTML."""
    if not crawl_row:
        return []
    paragraphs = crawl_row.get('paragraphs')
    if not paragraphs:
        return []
    try:
        parsed = json.loads(paragraphs) if isinstance(paragraphs, str) else paragraphs
    except Exception:
        parsed = []
    out = []
    if isinstance(parsed, list):
        for p in parsed:
            if isinstance(p, str):
                clean = re.sub(r'\s+', ' ', p).strip()
                if len(clean) >= 35:
                    if _is_cta_or_template_paragraph(clean):
                        continue
                    if _has_reject_source_language(clean):
                        continue
                    if not _is_informational_body_paragraph(clean):
                        continue
                    out.append(clean)
    return out


def _extract_legacy_find_blocks(text):
    raw = str(text or '').strip()
    if not raw:
        return []
    matches = re.findall(r'FIND\s*#\d+\s*:\s*(.*?)(?=\n\s*\n(?:FIND|REPLACE)\s*#\d+\s*:|\Z)', raw, flags=re.I | re.S)
    if matches:
        return [re.sub(r'\s+', ' ', m).strip().strip('"') for m in matches if re.sub(r'\s+', ' ', m).strip()]
    single = re.sub(r'^FIND\s*:?\s*', '', raw, flags=re.I)
    single = re.sub(r'\s+', ' ', single).strip().strip('"')
    return [single] if single else []


def _legacy_internal_link_row_is_grounded(row, crawl_row):
    body_paragraphs = _extract_body_paragraphs(crawl_row)
    if not body_paragraphs:
        return False
    source_units = []
    for para in body_paragraphs:
        source_units.append(_normalized_compare_text(para))
        source_units.extend(_normalized_compare_text(sent) for sent in _split_sentences(para))
    finds = _extract_legacy_find_blocks(row.get('find_text') or row.get('current_content') or '')
    if not finds:
        return False
    for find_text in finds:
        normalized_find = _normalized_compare_text(find_text)
        if not normalized_find:
            return False
        if not any(normalized_find == unit or normalized_find in unit for unit in source_units if unit):
            return False
    return True


def _is_cta_or_template_paragraph(text):
    lowered = re.sub(r'\s+', ' ', text or '').strip().lower()
    if not lowered:
        return False
    if any(re.search(pattern, lowered) for pattern in CTA_TEMPLATE_PATTERNS):
        return True
    if any(re.search(pattern, lowered) for pattern in PROMOTIONAL_CONTACT_PATTERNS):
        return True

    score = 0
    if re.search(r'\b(contact|call|reach out|message us|schedule|book)\b', lowered):
        score += 1
    if re.search(r'\b(consultation|attorney|lawyer|team|firm|counsel)\b', lowered):
        score += 1
    if re.search(r'\b[REDACTED_NAME]\b', lowered):
        score += 1
    if re.search(r'\b(help|protect your license|get help|here to help)\b', lowered):
        score += 1
    if re.search(r'\b(immediately|right away|as soon as|don.t hesitate|crucial|imperative)\b', lowered):
        score += 1
    return score >= 3


def _is_informational_body_paragraph(text):
    lowered = re.sub(r'\s+', ' ', text or '').strip().lower()
    if not lowered:
        return False
    if len(lowered) < 90:
        return False
    info_score = sum(1 for pattern in INFORMATIONAL_BODY_PATTERNS if re.search(pattern, lowered))
    promo_score = sum(1 for pattern in PROMOTIONAL_ELIGIBILITY_PATTERNS if re.search(pattern, lowered))
    sentence_count = len(re.findall(r'[.!?]+', lowered))
    if info_score == 0:
        return False
    if promo_score >= 2:
        return False
    if info_score >= 2:
        return True
    return info_score >= 1 and promo_score == 0 and sentence_count >= 2


def _split_sentences(text):
    if not text:
        return []
    parts = re.split(r'(?<=[.!?])\s+', re.sub(r'\s+', ' ', text).strip())
    return [p.strip() for p in parts if p and p.strip()]


def _triple_terms(subject, obj):
    stop = {
        'the', 'and', 'for', 'with', 'from', 'that', 'this', 'into', 'your',
        'their', 'them', 'more', 'than', 'have', 'helps', 'help', 'provides',
        'provide', 'requires', 'require', 'services', 'service', 'expertise',
        'leadership', 'clarity', 'control', 'regain', 'can', 'will', 'are',
        'is', 'of', 'to', 'in', 'on', 'a', 'an'
    }
    raw = re.findall(r"[A-Za-z0-9']+", f"{subject} {obj}".lower())
    terms = []
    for token in raw:
        if token in stop:
            continue
        if len(token) >= 4 or token in {'ceo', 'ceos', 'glenn'}:
            terms.append(token)
    expanded = []
    for term in terms:
        expanded.append(term)
        if term == 'coaching':
            expanded.append('coach')
        elif term == 'coach':
            expanded.append('coaching')
        elif term == 'ceo':
            expanded.append('ceos')
        elif term == 'ceos':
            expanded.append('ceo')
    return list(dict.fromkeys(expanded))


def _looks_like_bad_triple_anchor(text):
    lowered = (text or '').lower()
    bad_patterns = [
        'linkedin profile', 'youtube channel', 'skip to content',
        'interested in chatting', 'book a call', 'schedule a consultation'
    ]
    return any(p in lowered for p in bad_patterns)


def _score_triple_text(text, subject, obj, terms, context_terms=None):
    if not text:
        return -1
    lowered = text.lower()
    score = 0
    if _looks_like_bad_triple_anchor(text):
        score -= 10
    if subject and subject.lower() in lowered:
        score += 6
    if obj and obj.lower() in lowered:
        score += 7
    for term in terms:
        if term in lowered:
            score += 2
    for term in (context_terms or []):
        if term in lowered:
            score += 2
    return score


def _infer_triple_where(crawl_row, subject, predicate, obj):
    paragraphs = _extract_body_paragraphs(crawl_row)[:8]
    h1 = _clean_semantic_support_label(sanitize_content(((crawl_row or {}).get('h1') or '').strip()))
    terms = _triple_terms(subject, obj)
    context_terms = _triple_terms(h1, ((crawl_row or {}).get('title') or '').strip())

    best_para = None
    best_para_score = -1
    for idx, para in enumerate(paragraphs):
        score = _score_triple_text(para, subject, obj, terms, context_terms)
        score += max(0, 8 - idx)
        if score > best_para_score:
            best_para = para
            best_para_score = score

    if best_para:
        sentences = _split_sentences(best_para)
        best_sentence = None
        best_sentence_score = -1
        for idx, sentence in enumerate(sentences):
            score = _score_triple_text(sentence, subject, obj, terms, context_terms)
            score += max(0, 4 - idx)
            if score > best_sentence_score:
                best_sentence = sentence
                best_sentence_score = score
        if best_sentence:
            snippet = sanitize_content(best_sentence[:220])
            return f'Insert immediately after this sentence in the existing body copy: "{snippet}" Do not place it in the hero headline, nav, footer, or CTA block.'
        para_snippet = sanitize_content(best_para[:240])
        return f'Insert inside this existing body paragraph, ideally after the first sentence: "{para_snippet}" Do not place it in the hero headline, nav, footer, or CTA block.'

    if h1:
        return f'Add this as sentence 2 of the opening body paragraph directly under the H1 "{h1}". Do not place it in the hero headline, nav, footer, or CTA block.'
    return 'Add this as sentence 2 of the opening body paragraph on the page, not in the hero headline, nav, footer, or CTA block.'


def _build_contextual_link_html(anchor_text, target_path):
    anchor = sanitize_content((anchor_text or '').strip())
    href = sanitize_content((target_path or '').strip())
    if not anchor or not href:
        return ''
    return f'<a href="{href}">{anchor}</a>'


def _has_reject_source_language(text):
    lowered = (text or '').lower()
    if not lowered:
        return False
    return any(re.search(pattern, lowered) for pattern in SOURCE_PARAGRAPH_REJECT_PATTERNS)


def _link_topic_terms(anchor_text, target_path):
    raw = f"{anchor_text} {target_path.replace('-', ' ').replace('/', ' ')}"
    terms = []
    for token in re.findall(r"[A-Za-z0-9']+", raw.lower()):
        if token in LINK_TOPIC_STOPWORDS:
            continue
        if len(token) >= 3 or token in {'ceo', 'ceos', 'ai', 'saas'}:
            terms.append(token)
    return list(dict.fromkeys(terms))


def _specific_link_topic_terms(anchor_text, target_path):
    return [
        term for term in _link_topic_terms(anchor_text, target_path)
        if term not in GENERIC_LINK_TOPIC_TOKENS and len(term) >= 4
    ]


def _specific_link_topic_phrases(anchor_text, target_path):
    ordered = _specific_link_topic_terms(anchor_text, target_path)
    return [f'{left} {right}' for left, right in zip(ordered, ordered[1:])]


def _page_topic_tokens(*values):
    generic = GENERIC_LINK_TOPIC_TOKENS | {
        'california', 'attorney', 'attorneys', 'lawyer', 'lawyers',
        'defense', 'license', 'licenses', 'legal', 'board', 'professional',
        'service', 'services', 'page', 'pages'
    }
    ordered = []
    for value in values:
        for token in tokenize_for_match(value or ''):
            if len(token) < 4 or token in generic or token in STOPWORDS:
                continue
            if token not in ordered:
                ordered.append(token)
    return ordered


def _suggest_inbound_source_pages(cur, audit_id, page_url, title, h1, limit=3):
    target_norm = normalize_url(page_url)
    target_variants = {target_norm}
    if target_norm.endswith('/'):
        target_variants.add(target_norm.rstrip('/'))
    else:
        target_variants.add(target_norm + '/')

    suggestions = []
    seen_sources = set()

    placeholders = ','.join('?' for _ in target_variants)
    rows = cur.execute(
        f'''
        SELECT id, COALESCE(source_url, page_url) AS source_url, anchor_text, confidence
        FROM implementation_actions
        WHERE audit_id=?
          AND action_family='internal_link_add'
          AND target_url IN ({placeholders})
        ORDER BY COALESCE(confidence, 0) DESC, id ASC
        ''',
        (audit_id, *target_variants),
    ).fetchall()
    for row in rows:
        source_url = normalize_url((row['source_url'] or '').strip())
        if not source_url or source_url == target_norm or source_url in seen_sources:
            continue
        suggestions.append({
            'source_url': source_url,
            'anchor_text': row['anchor_text'] or '',
            'db_id': row['id'],
            'kind': 'implementation_actions',
        })
        seen_sources.add(source_url)
        if len(suggestions) >= limit:
            return suggestions

    target_tokens = set(_page_topic_tokens(get_page_path(page_url), title, h1))
    pr_rows = cur.execute(
        '''
        SELECT url, COALESCE(pagerank, pagerank_score, 0) AS pr
        FROM pagerank_scores
        WHERE audit_id=? AND url IS NOT NULL AND COALESCE(pagerank, pagerank_score, 0) > 0
        ORDER BY COALESCE(pagerank, pagerank_score, 0) DESC
        LIMIT 20
        ''',
        (audit_id,),
    ).fetchall()

    ranked = []
    for row in pr_rows:
        source_url = normalize_url((row['url'] or '').strip())
        if not source_url or source_url == target_norm or source_url in seen_sources:
            continue
        source_tokens = set(_page_topic_tokens(get_page_path(source_url)))
        overlap = len(target_tokens & source_tokens)
        ranked.append(((overlap, float(row['pr'] or 0)), source_url))

    ranked.sort(key=lambda item: (item[0][0], item[0][1]), reverse=True)
    for (_, _), source_url in ranked:
        suggestions.append({
            'source_url': source_url,
            'anchor_text': '',
            'db_id': None,
            'kind': 'heuristic',
        })
        seen_sources.add(source_url)
        if len(suggestions) >= limit:
            break

    return suggestions


def _should_render_internal_link_suggestion(anchor_text, target_path, topical_score, body_paragraphs):
    try:
        topical = float(topical_score or 0)
    except Exception:
        topical = 0.0

    specific_terms = _specific_link_topic_terms(anchor_text, target_path)
    specific_phrases = _specific_link_topic_phrases(anchor_text, target_path)
    if not specific_terms:
        return False

    for para in body_paragraphs or []:
        lowered = para.lower()
        if any(phrase in lowered for phrase in specific_phrases):
            return True
        matched_terms = [term for term in specific_terms if re.search(rf'\b{re.escape(term)}\b', lowered)]
        if len(matched_terms) >= min(2, len(specific_terms)):
            return True
    return False


def _display_link_anchor(anchor_text, target_path):
    raw = (anchor_text or '').strip()
    if '|' in raw:
        raw = raw.split('|', 1)[0].strip()
    if not raw:
        raw = target_path.strip('/').split('/')[-1].replace('-', ' ')
    keep = {
        'ceo': 'CEO', 'ceos': 'CEOs', 'ai': 'AI', 'saas': 'SaaS',
        'b2b': 'B2B', 'faq': 'FAQ',
    }
    words = []
    for word in re.split(r'\s+', raw):
        clean = word.strip()
        if not clean:
            continue
        key = re.sub(r'[^a-z0-9]', '', clean.lower())
        if key in keep:
            words.append(keep[key])
        elif clean.isupper() and len(clean) <= 4:
            words.append(clean)
        else:
            words.append(clean.capitalize())
    return ' '.join(words).strip() or 'Related Resource'


def _score_link_sentence(sentence, anchor_text, target_path):
    lowered = (sentence or '').lower()
    if not lowered:
        return -1
    anchor_lower = (anchor_text or '').strip().lower()
    score = 0
    if anchor_lower and anchor_lower in lowered:
        score += 12
    for term in _link_topic_terms(anchor_text, target_path):
        if term in lowered:
            score += 2
    if any(bad in lowered for bad in ['skip to content', 'linkedin profile', 'youtube channel']):
        score -= 8
    return score


def _find_best_link_paragraph(paragraphs, anchor_text, target_path=''):
    anchor = (anchor_text or '').strip()
    if not anchor:
        return None
    best = None
    best_score = -1
    for para in paragraphs:
        for sentence in _split_sentences(para) or [para]:
            score = _score_link_sentence(sentence, anchor, target_path)
            if score > best_score:
                best_score = score
                best = {
                    'paragraph': para,
                    'sentence': sentence,
                    'score': score,
                    'exact_anchor': bool(anchor.lower() in sentence.lower()),
                }
    return best if best and best_score >= 0 else None


def _build_internal_link_sentence(anchor_text, target_path):
    display_anchor = _display_link_anchor(anchor_text, target_path)
    linked_html = _build_contextual_link_html(display_anchor, target_path)
    if not linked_html:
        return ''
    return f'See {linked_html} for related guidance on this issue.'


def _issue_link_terms(anchor_text, target_path):
    return {
        token for token in _specific_link_topic_terms(anchor_text, target_path)
        if token in ISSUE_SIGNAL_TOKENS
    }


def _source_target_alignment_terms(source_path, anchor_text, target_path):
    synonym_map = {
        'credential': 'certification',
        'credentials': 'certification',
        'certified': 'certification',
        'therapists': 'therapist',
        'teachers': 'teacher',
        'pharmacists': 'pharmacist',
        'dentists': 'dentist',
    }

    def _normalize_alignment_token(token):
        token = (token or '').lower()
        if token in synonym_map:
            token = synonym_map[token]
        elif token.endswith('ies') and len(token) > 4:
            token = token[:-3] + 'y'
        elif token.endswith('s') and len(token) > 4:
            token = token[:-1]
        return synonym_map.get(token, token)

    source_terms = {
        _normalize_alignment_token(token)
        for token in re.findall(r"[A-Za-z0-9']+", source_path.replace('-', ' ').replace('/', ' ').lower())
        if token not in CONTEXT_ALIGNMENT_STOPWORDS and len(token) >= 4
    }
    target_terms = {
        _normalize_alignment_token(token)
        for token in re.findall(r"[A-Za-z0-9']+", f'{anchor_text} {target_path.replace("-", " ").replace("/", " ")}'.lower())
        if token not in CONTEXT_ALIGNMENT_STOPWORDS and len(token) >= 4
    }
    return source_terms & target_terms


def _theme_labels(text):
    lowered = sanitize_content(text or '').lower()
    hits = set()
    if not lowered:
        return hits
    for label, patterns in LINK_THEME_PATTERNS:
        if all(re.search(pattern, lowered) for pattern in patterns):
            hits.add(label)
            continue
        if any(re.search(pattern, lowered) for pattern in patterns):
            hits.add(label)
    return hits


def _supports_new_contextual_sentence(sentence, anchor_text, target_path):
    sentence_tokens = set(re.findall(r"[a-z0-9']+", (sentence or '').lower()))
    specific_overlap = set(_specific_link_topic_terms(anchor_text, target_path)) & sentence_tokens
    issue_overlap = _issue_link_terms(anchor_text, target_path) & sentence_tokens
    theme_overlap = _theme_labels(sentence) & _theme_labels(f'{anchor_text} {target_path.replace("-", " ")}')
    return bool(issue_overlap), specific_overlap, theme_overlap


def _build_contextual_link_plan(paragraphs, anchor_text, target_path, source_path=''):
    match = _find_best_link_paragraph(paragraphs, anchor_text, target_path)
    if not match:
        return None

    paragraph = match['paragraph']
    sentence = match['sentence']
    anchor = (anchor_text or '').strip()
    linked_html = _build_contextual_link_html(anchor, target_path)
    if match.get('exact_anchor') and linked_html:
        pattern = re.compile(re.escape(anchor), re.IGNORECASE)
        replace_text = pattern.sub(linked_html, paragraph, count=1)
        return {
            'decision': 'LINK EXISTING TEXT',
            'find_text': paragraph,
            'replace_text': replace_text,
            'html': linked_html,
            'where': f'Within this existing body sentence: "{sanitize_content(sentence[:240])}"',
            'evidence': sentence,
        }

    if _is_cta_or_template_paragraph(sentence) or _has_reject_source_language(sentence):
        return None
    alignment_terms = _source_target_alignment_terms(source_path, anchor_text, target_path) if source_path and source_path not in {'/'} else set()
    if source_path and source_path not in {'/'} and not alignment_terms:
        return None
    supported, _, theme_overlap = _supports_new_contextual_sentence(sentence, anchor_text, target_path)
    sentence_tokens = set(re.findall(r"[a-z0-9']+", sentence.lower()))
    aligned_sentence_terms = alignment_terms & sentence_tokens
    case_study_source = '/case-stud' in (source_path or '')
    if not supported and not (source_path == '/' and (match.get('score') or 0) >= 2):
        if not aligned_sentence_terms:
            return None
        if not (case_study_source or len(aligned_sentence_terms) >= 2 or (match.get('score') or 0) >= 4):
            return None
    add_sentence = _build_internal_link_sentence(anchor_text, target_path)
    if not add_sentence:
        return None
    if 'a related case study' in theme_overlap:
        add_sentence = add_sentence.replace('related guidance on this issue', 'a related case study')
    else:
        for label, _ in LINK_THEME_PATTERNS:
            if label in theme_overlap:
                add_sentence = add_sentence.replace('related guidance on this issue', label)
                break
    return {
        'decision': 'ADD THIS NEW SENTENCE',
        'add_text': add_sentence,
        'where': f'Immediately after this sentence: "{sanitize_content(sentence[:240])}"',
        'evidence': sentence,
    }


def _materialized_link_plan(ia, body_paragraphs, target_path):
    raw = ia.get('source_signals_json')
    try:
        signals = json.loads(raw) if isinstance(raw, str) else (raw or {})
    except Exception:
        signals = {}
    stored_find = sanitize_content(ia.get('find_text') or '')
    stored_replace = sanitize_content(ia.get('replace_text') or '')
    add_text = sanitize_content(signals.get('add_text') or ia.get('suggested_text') or '')
    where = signals.get('where') or ia.get('placement') or ''
    evidence = sanitize_content(signals.get('evidence') or ia.get('current_text') or '')
    if stored_find and stored_replace:
        decision = 'EXPAND EXISTING TEXT + ADD LINK' if signals.get('match_type') == 'one_word_upgrade' else 'LINK EXISTING TEXT'
        return {
            'decision': decision,
            'find_text': stored_find,
            'replace_text': stored_replace,
            'where': where,
            'evidence': evidence or stored_find,
        }
    if add_text:
        return {
            'decision': 'ADD THIS NEW SENTENCE',
            'add_text': add_text,
            'where': where,
            'evidence': evidence,
        }
    return _build_contextual_link_plan(body_paragraphs, ia.get('anchor_text', '') or '', target_path, get_page_path(ia.get('page_url', '') or ''))


def _inject_contextual_link(paragraph, anchor_text, target_path):
    if not paragraph or not anchor_text or not target_path:
        return None
    plan = _build_contextual_link_plan([paragraph], anchor_text, target_path)
    if plan and plan.get('decision') == 'LINK EXISTING TEXT':
        return plan
    return None


def _existing_body_link_targets(crawl_row):
    """Return normalized targets already linked in body content."""
    if not crawl_row:
        return set()
    raw_links = crawl_row.get('internal_links')
    if not raw_links:
        return set()
    try:
        parsed = json.loads(raw_links) if isinstance(raw_links, str) else raw_links
    except Exception:
        parsed = []
    out = set()
    if not isinstance(parsed, list):
        return out
    for link in parsed:
        if isinstance(link, dict):
            locations = link.get('locations', []) or []
            if locations and 'body' not in locations:
                continue
            target = link.get('url') or link.get('href') or ''
        else:
            target = str(link)
        norm = normalize_url(target)
        if norm:
            out.add(norm)
    return out

# ═══════════════════════════════════════════════════════════════════
# DB QUERY HELPERS
# ═══════════════════════════════════════════════════════════════════

def query_url(cur, sql, audit_id, url, extra_params=None):
    for v in url_variants(url):
        params = [audit_id, v] + (extra_params or [])
        cur.execute(sql, params)
        result = cur.fetchone()
        if result:
            return dict(result)
    return None

def query_url_all(cur, sql, audit_id, url, extra_params=None):
    results = []
    seen = set()
    for v in url_variants(url):
        params = [audit_id, v] + (extra_params or [])
        cur.execute(sql, params)
        for row in cur.fetchall():
            row_dict = dict(row)
            key = str(row_dict.get('id', '')) or str(row_dict)
            if key not in seen:
                seen.add(key)
                results.append(row_dict)
    return results


def _selected_page_keyword_target(cur, audit_id, page_url):
    return query_url(
        cur,
        "SELECT * FROM page_keyword_targets WHERE audit_id = ? AND page_url = ? ORDER BY updated_at DESC, id DESC LIMIT 1",
        audit_id,
        page_url,
    )


def _load_keyword_target_signals(row):
    if not row:
        return {}
    raw = row.get('source_signals_json') or '{}'
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _future_state_rewrites(audit_id, page_url, rewrites):
    """Collapse raw content_rewrites into the page's resolved future state."""
    if not HAS_FUTURE_STATE_COMPOSER or not rewrites:
        return rewrites
    by_id = {str(r.get("id")): dict(r) for r in rewrites if r.get("id") is not None}
    operations = [
        RewriteOperation(
            source_table="content_rewrites",
            row_id=r.get("id", idx),
            page_url=r.get("page_url") or page_url,
            element=r.get("element_type") or "content_rewrite",
            find_text=r.get("current_content") or "",
            replace_text=r.get("suggested_content") or "",
            source_label=r.get("source_skill") or "",
        )
        for idx, r in enumerate(rewrites, 1)
    ]
    result = compose_operations(int(audit_id), operations)
    collapsed = []
    for item in result.items:
        first_label = item.source_rows[0] if item.source_rows else ""
        first_id = first_label.split(":", 1)[1] if ":" in first_label else ""
        row = by_id.get(first_id, dict(rewrites[0]))
        row = dict(row)
        row["page_url"] = item.page_url or row.get("page_url") or page_url
        row["element_type"] = item.element or row.get("element_type")
        row["current_content"] = item.find_text or row.get("current_content") or ""
        row["suggested_content"] = item.replace_text
        if item.merged:
            row["_future_state_source_rows"] = item.source_rows
            row["_future_state_merged"] = True
        collapsed.append(row)
    collapsed.sort(key=lambda r: (str(r.get("element_type") or ""), -(int(r.get("id") or 0))))
    return collapsed


SEMANTIC_H2_WEAK_PREFIXES = (
    'unlock ', 'request ', 'contact ', 'call ', 'schedule ', 'book ',
    'discover ', 'learn ', 'why choose '
)

SEMANTIC_H2_WEAK_FRAGMENTS = {
    'unlock your future', 'request a consultation', 'contact us', 'call today',
    'free consultation', 'featured in', 'why choose us', 'learn more'
}


def _semantic_brief_h2_targets(semantic_brief):
    raw = semantic_brief.get('h2_sections_json') if semantic_brief else ''
    try:
        items = json.loads(raw) if raw else []
    except Exception:
        items = []
    cleaned = []
    seen = set()
    for item in items:
        text = sanitize_content(item or '').strip()
        text = re.sub(r'^Navigating the\s+', 'Navigating ', text, flags=re.IGNORECASE)
        text = re.sub(r'\bthe complexities of\b', '', text, flags=re.IGNORECASE)
        text = re.sub(r'\s{2,}', ' ', text).strip(' -:')
        lower = text.lower()
        if not text:
            continue
        if any(lower.startswith(prefix) for prefix in SEMANTIC_H2_WEAK_PREFIXES):
            continue
        if any(fragment in lower for fragment in SEMANTIC_H2_WEAK_FRAGMENTS):
            continue
        if lower in seen:
            continue
        seen.add(lower)
        cleaned.append(text)
    return cleaned if len(cleaned) >= 1 else []


def _jsonish_text_list(value):
    """Return a clean list from crawler JSON/list/comma heading fields."""
    if not value:
        return []
    if isinstance(value, list):
        raw_items = value
    else:
        text = str(value or '').strip()
        try:
            parsed = json.loads(text) if text.startswith('[') else None
        except Exception:
            parsed = None
        raw_items = parsed if isinstance(parsed, list) else text.split(',')
    items = []
    for item in raw_items:
        clean = sanitize_content(str(item or ''))
        clean = re.sub(r'\s+', ' ', clean).strip()
        if clean:
            items.append(clean)
    return items


def _strip_html_text(value):
    text = re.sub(r'(?is)<script[^>]*>.*?</script>', ' ', str(value or ''))
    text = re.sub(r'(?is)<style[^>]*>.*?</style>', ' ', text)
    text = re.sub(r'(?s)<[^>]+>', ' ', text)
    text = html.unescape(text)
    text = sanitize_content(text)
    return re.sub(r'\s+', ' ', text).strip()


def _clean_crawl_heading_display(text):
    """Clean crawler extraction artifacts while preserving the visible heading wording."""
    heading = re.sub(r'\s+', ' ', sanitize_content(text or '')).strip(' -|:')
    words = heading.split()
    if len(words) % 2 == 0 and [w.lower() for w in words[:len(words)//2]] == [w.lower() for w in words[len(words)//2:]]:
        heading = ' '.join(words[:len(words)//2]).strip(' -|:')
    return heading


def _display_entity_item(value):
    """Render entity-guidance list items that may be stored as strings or JSON objects."""
    if isinstance(value, dict):
        for key in ('entity', 'name', 'label', 'text', 'term', 'value'):
            if value.get(key):
                return sanitize_content(str(value.get(key)))
        return sanitize_content(json.dumps(value, ensure_ascii=False))
    return sanitize_content(str(value or ''))


def _display_entity_list(values, limit):
    return [item for item in (_display_entity_item(v) for v in (values or [])[:limit]) if item]


def _extract_heading_inventory(crawl):
    """Extract all available H1-H6 headings for a page, preserving raw HTML order when possible."""
    crawl = crawl or {}
    raw_html = crawl.get('raw_html') or ''
    inventory = []
    if raw_html:
        for match in re.finditer(r'(?is)<h([1-6])\b[^>]*>(.*?)</h\1>', raw_html):
            text = _clean_crawl_heading_display(_strip_html_text(match.group(2)))
            if text:
                inventory.append({'level': int(match.group(1)), 'text': text, 'source': 'raw_html'})
    if inventory:
        return inventory

    h1 = _clean_crawl_heading_display(crawl.get('h1') or '')
    if h1:
        inventory.append({'level': 1, 'text': h1, 'source': 'crawl_pages.h1'})
    for h2 in _jsonish_text_list(crawl.get('h2s')):
        inventory.append({'level': 2, 'text': h2, 'source': 'crawl_pages.h2s'})
    for h3 in _jsonish_text_list(crawl.get('h3s')):
        inventory.append({'level': 3, 'text': h3, 'source': 'crawl_pages.h3s'})
    return inventory


GENERIC_HEADING_FRAGMENTS = {
    'welcome to our page', 'welcome', 'request a consultation', 'schedule a consultation',
    'contact us', 'what happens next', 'learn more', 'read more', 'explore our services',
    'services', 'procedures', 'what patients say', 'testimonials', 'about us',
    'why choose us', 'why choose', 'is this you?', 'now offering telehealth appointments',
}


V53_TEMPLATE_NAV_H2 = {'select your location'}
V53_TEMPLATE_PROOF_H2 = {
    'words from our fans', 'wall of love', 'all services are covered by our 10 year warranty!',
}
V53_TEMPLATE_CTA_H2 = {
    'request a consultation', 'call us today', "don't wait. we offer free inspections!",
    'don’t wait. we offer free inspections!', 'schedule your free estimate', 'book online',
}
V53_GENERIC_STYLE_H2_PATTERNS = [
    'is this you', 'what patients say', 'what happens next', 'now offering', 'our services',
    'what you get', 'words from our fans', 'wall of love', 'select your location',
    'leaving it to the professionals', 'grab a', 'contact ', 'schedule your',
    'request a', 'call us',
]
V53_HIGH_RISK_H2_TERMS = {
    'recovery', 'risk', 'risks', 'cost', 'price', 'pricing', 'candidate', 'candidates',
    'lab', 'follow-up', 'followup', 'downtime', 'anesthesia', 'infection', 'complications',
}
V53_ENTITY_EQUIV = {
    'clitoropexy': {'clitoral', 'hood', 'reduction'},
    'perineal': {'perineoplasty', 'perineum'},
    'dyspareunia': {'painful', 'intercourse', 'vaginal', 'loosening'},
    'votiva': {'laser', 'vaginal', 'rejuvenation', 'rf'},
    'aviva': {'laser', 'labiaplasty', 'radiofrequency'},
    'hrt': {'hormone', 'replacement', 'therapy'},
    'grommet': {'grommets'},
    'snap': {'snaps'},
}
V53_PROTECTED_H2_TERMS = set(V53_ENTITY_EQUIV) | {
    'bartholin', 'co2', 'votiva', 'aviva', 'dyspareunia', 'clitoropexy', 'perineal',
    'perineum', 'ghozland', 'grommet', 'grommets', 'snaps', 'snap', 'fastener',
    'rivets', 'eyelet',
}


def _v53_heading_words(text):
    return [
        w for w in re.findall(r'[a-zA-Z][a-zA-Z\-]{2,}', (text or '').lower())
        if w not in LINK_TOPIC_STOPWORDS
    ]


def _v53_heading_page_type(page_url):
    lower = (page_url or '').lower()
    parsed = urlparse(lower)
    path = parsed.path.strip('/')
    if not path:
        return 'homepage'
    if '/blog/' in lower or '/legal-articles/' in lower or '/legal-questions/' in lower:
        return 'blog_article'
    if 'goldstartool' in lower and any(x in lower for x in ('grommet', 'snap', 'tool')):
        return 'category'
    if '/locations/' in lower or '/areas-we-serve/' in lower:
        return 'location'
    if '/services/' in lower or '/practice-areas/' in lower or '/cosmetic-gyn/' in lower:
        return 'service'
    return 'other'


def _v53_is_template_h2(text):
    lower = _normalize_h2_compare(text)
    no_punct = re.sub(r'[^a-z0-9\s]+', '', lower)
    no_punct = re.sub(r'\s+', ' ', no_punct).strip()
    return (
        lower in V53_TEMPLATE_NAV_H2
        or lower in V53_TEMPLATE_PROOF_H2
        or lower in V53_TEMPLATE_CTA_H2
        or no_punct in V53_TEMPLATE_NAV_H2
        or no_punct in V53_TEMPLATE_PROOF_H2
        or no_punct in V53_TEMPLATE_CTA_H2
        or _is_template_h2_heading(text)
    )


def _v53_is_category_entity_h2(text, page_url):
    if _v53_heading_page_type(page_url) != 'category':
        return False
    tokens = set(_v53_heading_words(text))
    product_terms = {
        'grommet', 'grommets', 'snap', 'snaps', 'fastener', 'fasteners',
        'rivet', 'rivets', 'eyelet', 'eyelets', 'tools',
    }
    return bool(tokens & product_terms)


def _v53_h2_bucket(text):
    x = (text or '').lower()
    if any(p in x for p in ['book', 'schedule', 'consultation', 'contact', 'request', 'estimate', 'free inspection', 'start your']):
        return 'transactional/contact'
    if any(p in x for p in ['what is', 'explained', 'understanding', 'about ', 'guide to', 'faq', 'frequently asked', 'anatomy']):
        return 'informational/learning'
    if any(p in x for p in ['causes', 'forms', 'symptoms', 'problems', 'issues', 'painful', 'tight', 'cyst', 'concerns', 'signs', 'risks', 'pests', 'rodents']):
        return 'problem/condition'
    if any(p in x for p in ['types of', 'options', 'categories', 'services by', 'procedures', 'treatment options', 'tools', 'grommets', 'snaps', 'fasteners', 'rivets']):
        return 'service-options/entities'
    if any(p in x for p in ['what to expect', 'process', 'procedure', 'treatment', 'works', 'approach', 'recovery', 'install', 'installation', 'removing', 'upgrade', 'increase']):
        return 'process/treatment'
    if any(p in x for p in ['candidate', 'right for you', 'who needs', 'who is', 'homeowners', 'where can you use']):
        return 'qualification/fit'
    if any(p in x for p in ['why choose', 'trust', 'testimonials', 'reviews', 'fans', 'sets us apart', 'warranty', 'dr.', 'ghozland', 'orange county', 'los angeles', 'seattle', 'santa ana']):
        return 'trust/proof/local'
    return 'unclear/general'


def _v53_h2_supports_h1_entity(text, h1_text):
    h2_words = set(_v53_heading_words(text))
    base = set(_v53_heading_words(h1_text))
    if h2_words & base:
        return True
    for term, equivalents in V53_ENTITY_EQUIV.items():
        if term in h2_words and equivalents & base:
            return True
    return False


def _v53_is_demote_h2_candidate(text, page_url='', h1_text=''):
    lower = _normalize_h2_compare(text)
    bucket = _v53_h2_bucket(text)
    if _v53_is_category_entity_h2(text, page_url):
        return False
    if _v53_h2_supports_h1_entity(text, h1_text):
        return False
    if _v53_is_template_h2(text):
        return True
    if lower in GENERIC_HEADING_FRAGMENTS:
        return True
    if any(p in lower for p in V53_GENERIC_STYLE_H2_PATTERNS):
        return True
    if len(_v53_heading_words(text)) <= 1 and bucket != 'informational/learning' and _v53_heading_page_type(page_url) != 'category':
        return True
    if bucket == 'unclear/general' and len(_v53_heading_words(text)) <= 4:
        return True
    return False


def _v53_heading_demote_gate(heading_inventory, page_url='', h1_text=''):
    h2_items = [h for h in (heading_inventory or []) if int(h.get('level') or 0) == 2]
    total = len(h2_items)
    if total < 4:
        return None
    non_structural = [h for h in h2_items if _v53_is_demote_h2_candidate(h.get('text', ''), page_url, h1_text)]
    template_count = sum(1 for h in non_structural if _v53_is_template_h2(h.get('text', '')))
    generic_count = len(non_structural) - template_count
    ratio = len(non_structural) / max(total, 1)
    page_type = _v53_heading_page_type(page_url)
    if page_type == 'blog_article':
        # Blog/article H2s can be short, numbered, or conversational by design. Only fire
        # the demotion gate for repeated global/template blocks, not topical article sections.
        should_fire = template_count >= 3
    elif page_type == 'other':
        # Unknown page types get the conservative rule: only repeated global/template H2s
        # trigger demotion, because short topical H2s are common on articles and resources.
        should_fire = template_count >= 3
    else:
        should_fire = len(non_structural) >= 3 and (ratio >= 0.35 or generic_count >= 3)
    if not should_fire:
        return None
    examples = [sanitize_content(h.get('text', '')) for h in non_structural[:6] if h.get('text')]
    return {
        'flag': 'heading_tag_misuse_pattern',
        'decision': 'CONSIDER_DEMOTING_OR_REMOVING_HEADER_TAGS',
        'examples': examples,
        'example_keys': {_normalize_h2_compare(x) for x in examples},
        'why': (
            f"{len(non_structural)} of {total} H2s look like template, CTA, proof, navigation, "
            "or styled microcopy rather than real topical sections. Consider converting those "
            "headings to H5, styled paragraph text, or non-heading elements, and reserve H2 tags "
            "for primary page sections."
        ),
        'counts': {
            'total_h2s': total,
            'non_structural_h2s': len(non_structural),
            'generic_h2s': generic_count,
            'template_h2s': template_count,
            'non_structural_ratio': round(ratio, 2),
        },
    }


def _v53_body_has_term(body_text, term):
    body = (body_text or '').lower()
    return term in body or (term.endswith('s') and term[:-1] in body) or ((not term.endswith('s')) and f'{term}s' in body)


def _v53_h2_rewrite_is_safe(current_h2, proposed_h2, page_h1='', body_text=''):
    current = sanitize_content(current_h2 or '')
    proposed = sanitize_content(proposed_h2 or '')
    if not current or not proposed or _is_noop_rewrite(current, proposed):
        return True, ''
    if _normalize_h2_compare(proposed) == _normalize_h2_compare(page_h1):
        return False, 'suppressed because proposed H2 repeats the page H1.'
    proposed_words = set(_v53_heading_words(proposed))
    current_words = set(_v53_heading_words(current))
    high_risk_added = sorted(
        t for t in (proposed_words - current_words)
        if t in V53_HIGH_RISK_H2_TERMS and not _v53_body_has_term(body_text, t)
    )
    if high_risk_added:
        return False, 'suppressed because proposed H2 adds unsupported high-risk topic(s): ' + ', '.join(high_risk_added)
    for term in current_words:
        if term not in V53_PROTECTED_H2_TERMS:
            continue
        equivalents = V53_ENTITY_EQUIV.get(term, set())
        if term not in proposed_words and not (equivalents & proposed_words):
            return False, f'suppressed because proposed H2 drops protected entity term: {term}.'
    return True, ''


H36_ENTITY_TERMS = set(
    'labiaplasty vaginoplasty clitoral hood reduction clitoropexy perineoplasty perineal vaginal rejuvenation '
    'monsplasty hymenoplasty barbie bartholin cyst votiva thermiva aviva hormone hrt botox filler menopause '
    'dyspareunia intimacy wellness laser skin bleaching pigmentation hyperpigmentation pelvic floor labia labial '
    'vulva vulvar ghozland gel gels cream creams pellet pellets treatment treatments attic insulation removal '
    'cleaning cleanup crawl space rodent proofing mold remediation sanitation radiant barrier air sealing cellulose '
    'fiberglass legal license professional licensing nursing medical dental real estate contractor board accusation '
    'defense appeal reinstatement disciplinary investigation fastener fasteners grommet grommets snap snaps rivet rivets'
    .split()
)
H36_PROCESS_TERMS = set(
    'procedure process treatment recovery timeline expect steps aftercare results preparation preparing surgery surgical '
    'repair healing photos before after consultation anesthesia downtime install installation removal cleaning cleanup '
    'remediation proofing inspection defense hearing appeal investigation reinstatement accusation complaint application renewal'
    .split()
)
H36_QUALIFY_TERMS = set('candidate right fit eligibility who ideal suitable symptoms concerns causes benefits requirements qualifies need needs'.split())
H36_COMPARE_TERMS = set('types options difference compare versus vs alternatives categories services procedures plans packages'.split())
H36_TEMPLATE_EXACT = {
    'request a consultation', 'schedule a consultation', 'book a consultation', 'contact us', 'call us',
    'call us today', 'what happens next', 'what patients say', 'patient testimonials', 'testimonials',
    'select your location', 'words from our fans', 'featured in', 'read more', 'learn more', 'related posts',
    'share this post', 'now offering telehealth appointments', 'wall of love',
    'california professionals: request a consultation', 'california professionals request a consultation',
    'professionals we have helped',
}
H36_TEMPLATE_PHRASES = [
    'free inspection', '10 year warranty', 'covered by our warranty', 'follow us', 'submit form',
    'schedule your free', 'get a free', 'continue reading',
]
H36_MODULE_LABEL_EXACT = {
    'areas we serve', 'from our video library', 'video library', 'customized proposal',
    'comprehensive inspection report', 'industry leading 10-year warranty protection',
    'trusted by 15,000+ homeowners, local businesses, and market leaders',
    'find the ideal branch nearest you', 'other attic services we offer', 'other crawl space services we offer',
    '[REDACTED_NAME] tips and community education', 'applications', 'criminal defense for professionals',
    'defense of accusations', 'defense of license', 'denial of application', 'investigations',
    'reinstatement of license', 'our areas of expertise', 'professionals we have helped',
}
H36_MODULE_LABEL_PHRASES = [
    'areas we serve', 'video library', 'other attic services', 'other crawl space services',
    'tips and community education', 'trusted by', 'market leaders', 'free inspections',
    'warranty protection', 'nearest you', 'customized proposal', 'inspection report',
]


def _h36_tokens(text):
    return set(_v53_heading_words(text))


def _h36_labels(text):
    lower = _normalize_h2_compare(text)
    tokens = _h36_tokens(text)
    labels = []
    if lower in H36_TEMPLATE_EXACT or any(p in lower for p in H36_TEMPLATE_PHRASES):
        labels.append('TEMPLATE')
    if tokens & H36_ENTITY_TERMS:
        labels.append('ENTITY')
    if tokens & H36_PROCESS_TERMS or any(p in lower for p in ('what to expect', 'before and after')):
        labels.append('PROCESS')
    if tokens & H36_QUALIFY_TERMS or any(p in lower for p in ('right for you', 'who is', 'who needs', 'do i need')):
        labels.append('QUALIFY')
    if tokens & H36_COMPARE_TERMS or any(p in lower for p in ('which is', 'difference between')):
        labels.append('COMPARE')
    if any(p in lower for p in ('what is', 'how ', 'why ', 'faq', 'questions', 'can i', 'do i', 'will i')):
        labels.append('LEARN')
    if any(p in lower for p in ('orange county', 'los angeles', 'seattle', 'santa ana', 'california', 'near me')):
        labels.append('FIND')
    if any(p in lower for p in ('book', 'schedule', 'consultation', 'appointment', 'contact', 'call', 'free estimate', 'inspection')) and 'TEMPLATE' not in labels:
        labels.append('BOOK')
    return labels or ['SUPPORTING_DETAIL']


def _h36_is_module_label(text):
    lower = _normalize_h2_compare(text)
    return lower in H36_MODULE_LABEL_EXACT or any(p in lower for p in H36_MODULE_LABEL_PHRASES)


def _h36_module_label_action(text):
    lower = _normalize_h2_compare(text)
    if lower in H36_TEMPLATE_EXACT or any(p in lower for p in H36_TEMPLATE_PHRASES):
        return 'REMOVE_HEADER_TAG', 'Convert to styled paragraph/card/CTA text or a non-heading element.', 'Template/CTA/proof/navigation text, not a semantic subsection.'
    if _h36_is_module_label(text):
        return 'KEEP_AS_CARD_TEXT', 'Keep as card/list/module label or convert to styled text; do not rewrite as an SEO subsection.', 'Module/card/list label rather than an editorial H3-H6 section.'
    return None, None, None


def _h36_is_strong_semantic_child(text):
    labels = _h36_labels(text)
    tokens = _h36_tokens(text)
    if 'TEMPLATE' in labels:
        return False
    if any(x in labels for x in ('ENTITY', 'PROCESS', 'QUALIFY', 'COMPARE', 'LEARN', 'FIND')):
        return True
    return len(tokens) >= 2 and len(_normalize_h2_compare(text)) >= 12


def _h36_is_card_list_child(text):
    labels = _h36_labels(text)
    tokens = _h36_tokens(text)
    return _h36_is_module_label(text) or ('ENTITY' in labels) or (len(tokens) <= 4 and ('SUPPORTING_DETAIL' in labels or 'PROCESS' in labels))


def _h36_direct_child_h3s(heading_inventory, h2_index):
    children = []
    base_level = int(heading_inventory[h2_index].get('level') or 0)
    for item in heading_inventory[h2_index + 1:]:
        level = int(item.get('level') or 0)
        if level <= base_level:
            break
        if level == 3:
            text = sanitize_content(item.get('text') or '')
            if text:
                children.append(text)
    return children


def _h36_child_guard_decision(h2_text, child_texts):
    strong = [c for c in child_texts if _h36_is_strong_semantic_child(c)]
    if len(strong) < 2:
        return {'guarded': False, 'demote': None, 'action': '', 'why': '', 'strong_children': strong[:8]}
    lower = _normalize_h2_compare(h2_text)
    h2_labels = _h36_labels(h2_text)
    if lower in H36_TEMPLATE_EXACT or 'TEMPLATE' in h2_labels:
        return {
            'guarded': True,
            'demote': True,
            'action': 'REVIEW_CHILDREN_OF_DEMOTED_H2_BLOCKS',
            'why': f'H2 is template/global, but {len(strong)} semantic H3 children should be preserved or reassigned as a group.',
            'strong_children': strong[:8],
        }
    return {
        'guarded': True,
        'demote': False,
        'action': 'REVIEW_PARENT_H2_LABEL' if len(_h36_tokens(h2_text)) <= 3 else 'REWRITE_PARENT_H2',
        'why': f'H2 looked generic/demotable, but has {len(strong)} strong semantic H3 children; review the parent label instead of demoting the whole structure.',
        'strong_children': strong[:8],
    }


def _h36_build_h2_status(heading_inventory, page_url='', h1_text=''):
    status = {}
    page_actions = []
    page_gate = _v53_heading_demote_gate(heading_inventory, page_url, h1_text)
    demote_keys = set(page_gate.get('example_keys', set())) if page_gate else set()
    for idx, item in enumerate(heading_inventory or []):
        if int(item.get('level') or 0) != 2:
            continue
        text = sanitize_content(item.get('text') or '')
        key = _normalize_h2_compare(text)
        children = _h36_direct_child_h3s(heading_inventory, idx)
        raw_demotable = (key in H36_TEMPLATE_EXACT) or any(p in key for p in H36_TEMPLATE_PHRASES) or key in demote_keys
        if not raw_demotable and _v53_is_demote_h2_candidate(text, page_url, h1_text) and len([c for c in children if _h36_is_strong_semantic_child(c)]) >= 2:
            raw_demotable = True
        guard = _h36_child_guard_decision(text, children) if raw_demotable else {'guarded': False, 'demote': False, 'action': '', 'why': '', 'strong_children': []}
        demoted = bool(raw_demotable) if not guard.get('guarded') else bool(guard.get('demote'))
        status[idx] = {'text': text, 'raw_demotable': raw_demotable, 'demoted': demoted, 'guard': guard, 'children': children}
        if raw_demotable and guard.get('guarded') and guard.get('action') in ('REVIEW_PARENT_H2_LABEL', 'REWRITE_PARENT_H2'):
            page_actions.append({
                'action': guard['action'],
                'level': 2,
                'text': text,
                'recommendation': 'Keep this as a real parent section, but rewrite/review the H2 label so it clearly describes its semantic H3 children.',
                'why': guard['why'],
                'examples': guard.get('strong_children', []),
            })
    return status, page_actions


def _h36_nearest_future_parent(stack):
    for level in (4, 3, 2):
        if stack.get(level) and not stack[level].get('demoted'):
            return stack[level]
    return None


def _h36_supports_parent(child, parent_text):
    child_tokens = _h36_tokens(child)
    parent_tokens = _h36_tokens(parent_text or '')
    if child_tokens & parent_tokens:
        return True
    if child_tokens & H36_ENTITY_TERMS:
        return True
    return any(x in _h36_labels(child) for x in ('ENTITY', 'PROCESS', 'QUALIFY', 'COMPARE', 'LEARN', 'FIND'))


def _h36_evaluate_heading_inventory(heading_inventory, page_url='', h1_text=''):
    h2_status, page_actions = _h36_build_h2_status(heading_inventory or [], page_url, h1_text)
    stack = {}
    items_by_pos = {}
    orphan_h3 = []
    demoted_parent_children = []
    demote_h2_keys = set()
    guarded_h2s = []
    for pos, item in enumerate(heading_inventory or [], 1):
        level = int(item.get('level') or 0)
        text = sanitize_content(item.get('text') or '')
        if not text:
            continue
        if level == 1:
            stack = {1: {'text': text, 'demoted': False}}
            continue
        if level == 2:
            st = h2_status.get(pos - 1, {})
            demoted = bool(st.get('demoted'))
            if demoted:
                demote_h2_keys.add(_normalize_h2_compare(text))
            if st.get('guard', {}).get('guarded'):
                guarded_h2s.append({'h2': text, **st.get('guard', {})})
            stack[2] = {'text': text, 'demoted': demoted, 'guarded': st.get('guard', {}).get('guarded', False)}
            for k in list(stack):
                if k > 2:
                    del stack[k]
            continue
        if level < 3:
            continue
        labels = _h36_labels(text)
        raw_parent = stack.get(level - 1) or stack.get(2) or stack.get(1)
        future_parent = _h36_nearest_future_parent(stack)
        action = 'KEEP'
        replacement = 'KEEP AS-IS'
        why = 'Supports the final parent/future section.'
        module_action, module_rec, module_why = _h36_module_label_action(text)
        if raw_parent and raw_parent.get('demoted'):
            if module_action == 'REMOVE_HEADER_TAG':
                action, replacement, why = module_action, module_rec, module_why
            elif _h36_is_card_list_child(text) or _h36_is_strong_semantic_child(text):
                action = 'GROUP_WITH_TEMPLATE_BLOCK_REVIEW'
                replacement = 'Preserve as card/list/subsection text or move the group under a real topical H2; do not rewrite this heading alone.'
                why = f'Current parent H2 "{raw_parent.get("text", "")}" is demoted, but this child has semantic/card value.'
                demoted_parent_children.append(text)
            else:
                action = 'REASSIGN_TO_REAL_PARENT_H2'
                replacement = 'Move under the closest real topical H2 or add a new H2 parent before this subsection.'
                why = f'Current parent H2 "{raw_parent.get("text", "")}" is demoted.'
        elif module_action:
            action, replacement, why = module_action, module_rec, module_why
        elif level == 3 and not stack.get(2):
            orphan_h3.append(text)
            action = 'KEEP_AFTER_PARENT_H2_FIX'
            replacement = 'Keep as H3 after adding/rewriting parent H2 groups.'
            why = 'H3 appears before any H2; valid supporting detail needs a parent H2 group.'
        elif future_parent and not _h36_supports_parent(text, future_parent.get('text', '')):
            if labels == ['SUPPORTING_DETAIL'] and len(_h36_tokens(text)) <= 2:
                action = 'REWRITE'
                replacement = 'Rewrite as a clearer question/entity label tied to the parent H2.'
                why = f'Weak standalone detail under final parent: {future_parent.get("text", "")}'
        prev_level = int((heading_inventory[pos - 2] or {}).get('level') or 0) if pos >= 2 else 0
        if prev_level and level > prev_level + 1:
            action = 'ADD_MISSING_PARENT_LEVEL'
            replacement = f'Add/interpose H{prev_level + 1}, or demote this H{level}.'
            why = f'Skipped hierarchy H{prev_level} to H{level}.'
        if 'TEMPLATE' in labels:
            action = 'REMOVE_HEADER_TAG'
            replacement = 'Convert to styled paragraph/card/CTA text or a non-heading element.'
            why = 'Template/CTA/proof/navigation text, not a semantic subsection.'
        items_by_pos[pos] = {
            'action': action,
            'replacement': replacement,
            'why': why,
            'labels': labels,
            'raw_parent': raw_parent.get('text', '') if raw_parent else '',
            'future_parent': future_parent.get('text', '') if future_parent else '',
        }
        stack[level] = {'text': text, 'demoted': False}
        for k in list(stack):
            if k > level:
                del stack[k]
    if len(orphan_h3) >= 3:
        page_actions.append({
            'action': 'ADD_PARENT_H2_GROUPS',
            'level': 2,
            'text': '',
            'recommendation': 'Add/rewrite H2 parent sections so existing H3s sit under clear search-intent sections.',
            'why': f'{len(orphan_h3)} H3s appear before any real H2; fix parent structure once rather than rewriting each H3.',
            'examples': orphan_h3[:8],
        })
    if len(demoted_parent_children) >= 3:
        page_actions.append({
            'action': 'REVIEW_CHILDREN_OF_DEMOTED_H2_BLOCKS',
            'level': 3,
            'text': '',
            'recommendation': 'When demoting template H2 blocks, review child H3s as a group. Keep valid service/entity card labels as card text or move the group under a new topical H2.',
            'why': f'{len(demoted_parent_children)} H3s sit under H2s that are demoted after the child-heading guard.',
            'examples': demoted_parent_children[:8],
        })
    return {
        'items_by_pos': items_by_pos,
        'page_actions': page_actions,
        'demote_h2_keys': demote_h2_keys,
        'guarded_h2s': guarded_h2s,
    }


def _heading_targets_from_semantic_sources(semantic_brief, entity_guidance, triples_missing, kw_map):
    targets = []
    targets.extend(_semantic_brief_h2_targets(semantic_brief) or [])
    if entity_guidance:
        recommended = load_json_container(entity_guidance.get('recommended_h2_themes_json'))
        if isinstance(recommended, list):
            targets.extend(str(x) for x in recommended if str(x or '').strip())
    # Missing triples become body/header direction when no richer brief exists.
    for t in (triples_missing or [])[:4]:
        subj = sanitize_content(t.get('triple_subject', ''))
        pred = sanitize_content(t.get('triple_predicate', ''))
        obj = sanitize_content(t.get('triple_object', ''))
        if not (subj and pred and obj):
            continue
        if pred.lower() in ('provides', 'offers'):
            targets.append(f'{obj} at {subj}')
        elif pred.lower() in ('serves', 'is located in'):
            targets.append(f'{subj} Service Area')
        elif pred.lower() in ('requires', 'involves'):
            targets.append(f'How {subj} Works')
        elif pred.lower() == 'helps':
            targets.append(f'Who {subj} Helps')
    for row in (kw_map or [])[:2]:
        kw = sanitize_content(row.get('keyword_phrase', ''))
        if kw:
            targets.append(kw.title())
    cleaned = []
    seen = set()
    for target in targets:
        text = sanitize_content(str(target or ''))
        text = re.sub(r'\s+', ' ', text).strip(' -:')
        if not text or len(text) < 8:
            continue
        lower = text.lower()
        if lower in seen:
            continue
        seen.add(lower)
        cleaned.append(text)
    return cleaned[:6]


def _heading_review_suggestions(inventory, semantic_targets=None):
    suggestions = []
    levels = [h['level'] for h in inventory or []]
    texts = [h['text'] for h in inventory or []]
    h1_count = levels.count(1)
    h2_count = levels.count(2)
    if h1_count == 0:
        suggestions.append('Add one visible H1 that states the page topic clearly.')
    elif h1_count > 1:
        suggestions.append(f'Reduce to one visible H1; this crawl found {h1_count} H1 headings.')
    if h2_count == 0:
        suggestions.append('Add H2s for the major subtopics instead of relying on body copy only.')
    # Heading level skips, e.g. H2 -> H4.
    prev = None
    for level in levels:
        if prev is not None and level > prev + 1:
            suggestions.append(f'Fix skipped heading level H{prev} -> H{level}; add/interpose the missing H{prev + 1} structure.')
            break
        prev = level
    counts = Counter(t.lower() for t in texts)
    dupes = [t for t, c in counts.items() if c > 1 and len(t) > 5]
    if dupes:
        suggestions.append(f'Rewrite duplicate headings so each section has a unique job: {", ".join(dupes[:3])}.')
    generic_hits = []
    for text in texts:
        lower = text.lower().strip()
        if lower in GENERIC_HEADING_FRAGMENTS or any(lower == frag for frag in GENERIC_HEADING_FRAGMENTS):
            generic_hits.append(text)
    if generic_hits:
        suggestions.append(f'Replace generic/template headings with page-specific H2/H3s: {", ".join(generic_hits[:5])}.')
    existing_lower = ' | '.join(t.lower() for t in texts)
    missing_targets = [t for t in (semantic_targets or []) if t.lower() not in existing_lower]
    if missing_targets:
        suggestions.append(f'Add or rewrite headings to cover semantic targets: {", ".join(missing_targets[:4])}.')
    return suggestions[:8]


def _clean_ai_slop_display_text(text):
    clean = sanitize_content(text or '').strip()
    clean = re.sub(r'Navigating the complexities of\s+', 'Handling ', clean, flags=re.IGNORECASE)
    clean = re.sub(r'^Navigating the\s+', 'Navigating ', clean, flags=re.IGNORECASE)
    clean = re.sub(r'\s{2,}', ' ', clean)
    return clean.strip()


def _semantic_brief_requires_opening_action(semantic_brief):
    if not semantic_brief:
        return False
    for key in ('opening_brand_triple_json', 'planned_triples_json'):
        raw = semantic_brief.get(key) or ''
        if raw and raw not in ('[]', '{}'):
            return True
    return False


def _semantic_brief_has_planned_triples(semantic_brief):
    if not semantic_brief:
        return False
    raw = semantic_brief.get('planned_triples_json') or ''
    try:
        items = json.loads(raw) if raw else []
    except Exception:
        items = []
    for item in items:
        if not isinstance(item, dict):
            continue
        if any(str(item.get(key) or '').strip() for key in ('subject', 'predicate', 'object', 'sample_text')):
            return True
    return False


def _action_row_uses_semantic_brief(row):
    source_tools = load_json_container((row or {}).get('source_tools_json'))
    if isinstance(source_tools, dict):
        if 'semantic_rewrite_briefs' in source_tools:
            return True
        planner = str(source_tools.get('planner') or '').strip().lower()
        if planner == 'semantic_rewrite_planner':
            return True
    if isinstance(source_tools, list):
        lowered = {str(v).strip().lower() for v in source_tools if v is not None}
        if 'semantic_rewrite_briefs' in lowered or 'semantic_rewrite_planner' in lowered:
            return True
    raw = str((row or {}).get('source_tools_json') or '').lower()
    return 'semantic_rewrite_briefs' in raw or 'semantic_rewrite_planner' in raw


def _has_renderable_semantic_action(rows, require_before=False, allow_placement=False):
    for row in rows or []:
        if not _action_row_uses_semantic_brief(row):
            continue
        after = (row.get('suggested_text') or row.get('replace_text') or '').strip()
        before = (row.get('current_text') or row.get('find_text') or '').strip()
        placement = (row.get('placement') or '').strip()
        if after and (not require_before or before or (allow_placement and placement)):
            return True
    return False


def _assert_semantic_render_contract(page_url, semantic_brief, ia_by_family, crawl):
    if not semantic_brief:
        return
    failures = []

    current_title = sanitize_content(crawl.get('title', '') or '')
    current_meta = sanitize_content(crawl.get('meta_description', '') or '')
    current_h1 = sanitize_content(crawl.get('h1', '') or '')

    for label, brief_key, current_value, family in [
        ('title', 'title_suggestion', current_title, 'title_rewrite'),
        ('meta description', 'meta_suggestion', current_meta, 'meta_rewrite'),
        ('H1', 'h1_suggestion', current_h1, 'h1_rewrite'),
    ]:
        expected = sanitize_content(semantic_brief.get(brief_key, '') or '')
        if expected and not _is_noop_rewrite(current_value, expected):
            if not _has_renderable_semantic_action(ia_by_family.get(family, [])):
                failures.append(f'semantic brief has a {label} suggestion but no renderable {family} payload sourced from the semantic brief')

    h2_targets = _semantic_brief_h2_targets(semantic_brief)
    crawl_h2s = crawl.get('h2s', '') or ''
    has_crawl_h2s = bool(str(crawl_h2s).strip())
    if h2_targets:
        ia_h2 = ia_by_family.get('h2_rewrite', [])
        if not ia_h2:
            failures.append(f'semantic brief has {len(h2_targets)} H2 targets but no h2_rewrite action')
        else:
            ready = False
            for ia in ia_h2:
                if not _action_row_uses_semantic_brief(ia):
                    continue
                after = (ia.get('suggested_text') or ia.get('replace_text') or '').strip()
                before = (ia.get('current_text') or ia.get('find_text') or '').strip()
                if after and (before or has_crawl_h2s):
                    ready = True
                    break
            if not ready:
                failures.append('semantic brief H2 targets exist but no renderable semantic-brief h2_rewrite payload was found')
    if _semantic_brief_requires_opening_action(semantic_brief):
        ia_opening = ia_by_family.get('opening_paragraph_rewrite', [])
        if not ia_opening:
            failures.append('semantic brief expects an opening paragraph action but none was materialized')
        elif not _has_renderable_semantic_action(ia_opening, require_before=True, allow_placement=True):
            failures.append('opening paragraph action exists but has no renderable semantic-brief implementation payload')

    if _semantic_brief_has_planned_triples(semantic_brief):
        ia_triples = ia_by_family.get('semantic_triple_add', [])
        if not ia_triples:
            failures.append('semantic brief planned triples exist but no semantic_triple_add actions were materialized')
        else:
            triple_ready = False
            for ia in ia_triples:
                if not _action_row_uses_semantic_brief(ia):
                    continue
                if (ia.get('find_text') and ia.get('replace_text')) or (ia.get('suggested_text') or '').strip():
                    triple_ready = True
                    break
            if not triple_ready:
                failures.append('semantic brief planned triples exist but no renderable semantic_triple_add payload sourced from the semantic brief was found')
    if failures:
        raise RuntimeError(f"Semantic render contract failed for {page_url}: {'; '.join(failures)}")

def is_site_wide_rec(rec):
    """Return True if this rec is a site-wide issue that belongs in Part A."""
    cat = (rec.get('category', '') or '').lower()
    if cat in SITE_WIDE_CATEGORIES:
        return True
    title = (rec.get('title', '') or '').lower()
    for kw in SITE_WIDE_TITLE_KEYWORDS:
        if kw in title:
            return True
    return False

def dedup_recs(recs):
    """Dedup recommendations by canonical page identity + category, keeping highest priority."""
    groups = defaultdict(list)
    for r in recs:
        key = (canonical_page_key(r.get('page_url', '')), r.get('category', ''))
        groups[key].append(r)
    deduped = []
    for key, group in groups.items():
        # Sort by priority (critical > high > medium > low)
        group.sort(key=lambda x: PRIORITY_ORDER.get((x.get('priority', '') or '').lower(), 9))
        deduped.append(group[0])
    return deduped

def fmt(val, fallback='DATA NOT FOUND'):
    """Format a value for display, returning fallback if empty/None."""
    if val is None or val == '' or val == 0:
        return fallback
    return str(val)

# ═══════════════════════════════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════════════════════════════

SHOPIFY_PAGE_TYPES = {
    'ecommerce_product', 'ecommerce_category', 'ecommerce_collection',
    'product', 'collection', 'category', 'shopify_product', 'shopify_collection',
}
SHOPIFY_MARKER_TERMS = (
    'shopify', 'ecommerce', 'e-commerce', 'product page', 'collection page',
    'collections/', 'products/', 'metafield', 'variant', 'product schema',
    'shop all', 'search & discovery', 'golden prompt',
)
SHOPIFY_OUTPUT_BUCKETS = [
    ('Duplicate / Index Bloat', ('duplicate', 'canonical', 'search index', 'tag', 'filter', 'sort', 'variant', 'pagination', 'shop all')),
    ('Template Sampling / Crawlability', ('template', 'crawl', 'sitemap', 'robots', 'theme', 'app bloat', 'page speed')),
    ('Collection Opportunity Inventory', ('collection opportunity', 'collection', 'category', 'inventory fit', 'product inventory', 'handle')),
    ('Metafield / Product Facts', ('metafield', 'product fact', 'attribute', 'filter', 'schema mismatch', 'compatibility', 'ingredients', 'pack size')),
    ('Core AI Search Visibility', ('ai', 'geo', 'golden prompt', 'chatgpt', 'perplexity', 'gemini', 'citation', 'source-of-truth')),
]
SHOPIFY_TEMPLATE_COMPONENT_ORDER = {
    'Theme head / SEO snippet': 0,
    'Product page template': 1,
    'Collection page template': 2,
    'Collection filters / facets': 3,
    'Header / navigation / mega menu': 4,
    'Product-card / promo-badge snippets': 5,
    'Cart drawer / modal': 6,
    'App embeds / third-party widgets': 7,
}


def _shopify_text_blob(row):
    values = []
    for key in (
        'title', 'category', 'recommendation', 'description', 'details', 'impact',
        'how_to_fix', 'source_tool', 'action_family', 'action_type', 'reason_why',
        'implementation_notes', 'page_url', 'target_url', 'source_url',
    ):
        val = row.get(key) if isinstance(row, dict) else None
        if val:
            values.append(str(val))
    return ' '.join(values).lower()


def detect_shopify_context(cur, audit_id, explicit=False):
    """Return Shopify activation evidence for conditional ecommerce doc output."""
    context = {
        'active': bool(explicit),
        'explicit': bool(explicit),
        'product_urls': 0,
        'collection_urls': 0,
        'cart_urls': 0,
        'shopify_page_types': 0,
        'shopify_recommendations': 0,
        'trigger': 'explicit --shopify flag' if explicit else '',
    }

    try:
        cur.execute("SELECT url FROM crawl_pages WHERE audit_id = ?", (audit_id,))
        urls = [str(r[0] or '').lower() for r in cur.fetchall()]
        context['product_urls'] = sum('/products/' in u for u in urls)
        context['collection_urls'] = sum('/collections/' in u for u in urls)
        context['cart_urls'] = sum('/cart' in u or '/checkouts/' in u for u in urls)
    except Exception:
        pass

    try:
        cur.execute("SELECT page_type FROM page_classifications WHERE audit_id = ?", (audit_id,))
        context['shopify_page_types'] = sum(
            str(r[0] or '').strip().lower() in SHOPIFY_PAGE_TYPES
            for r in cur.fetchall()
        )
    except Exception:
        pass

    try:
        cur.execute(
            "SELECT title, category, recommendation, source_tool, page_url FROM recommendations WHERE audit_id = ?",
            (audit_id,),
        )
        rec_rows = [dict(r) for r in cur.fetchall()]
        context['shopify_recommendations'] = sum(
            any(term in _shopify_text_blob(r) for term in SHOPIFY_MARKER_TERMS)
            for r in rec_rows
        )
    except Exception:
        pass

    if not context['active']:
        if context['product_urls'] >= 2 and context['collection_urls'] >= 1:
            context['active'] = True
            context['trigger'] = 'Shopify-style product and collection URLs found in crawl'
        elif context['collection_urls'] >= 3 and context['shopify_page_types'] >= 2:
            context['active'] = True
            context['trigger'] = 'collection URLs plus ecommerce page classifications found'
        elif context['shopify_page_types'] >= 3:
            context['active'] = True
            context['trigger'] = 'ecommerce product/collection page classifications found'
        elif context['shopify_recommendations'] >= 2:
            context['active'] = True
            context['trigger'] = 'Shopify/ecommerce recommendation data found'

    return context


def _shopify_bucket_for_item(row):
    blob = _shopify_text_blob(row)
    for label, terms in SHOPIFY_OUTPUT_BUCKETS:
        if any(term in blob for term in terms):
            return label
    if any(term in blob for term in SHOPIFY_MARKER_TERMS):
        return 'Other Shopify / Ecommerce'
    return ''


def _shopify_template_worklist_actions(rows):
    actions = []
    for row in rows or []:
        if not isinstance(row, dict) or row.get('action_family') != 'shopify_template_worklist':
            continue
        try:
            signals = json.loads(row.get('source_signals_json') or '{}')
        except Exception:
            signals = {}
        component = signals.get('component_name') or str(row.get('title') or '').replace('SHOP-1 Template Worklist:', '').strip()
        if not component:
            continue
        actions.append({
            'component': component,
            'surface': signals.get('likely_shopify_edit_surface') or row.get('placement') or '',
            'work_to_fix': signals.get('work_to_fix') or row.get('suggested_text') or '',
            'specific_fixes': signals.get('specific_fixes') or [],
            'evidence_buckets': signals.get('evidence_buckets') or [],
            'evidence_counts': signals.get('evidence_counts') or {},
            'db_id': row.get('id'),
        })
    actions.sort(key=lambda r: (SHOPIFY_TEMPLATE_COMPONENT_ORDER.get(r.get('component'), 999), str(r.get('component') or '')))
    return actions


def _render_shopify_template_worklist(buckets, worklist_actions=None):
    def count(label):
        if worklist_actions:
            counts = worklist_actions[0].get('evidence_counts') or {}
            return int(counts.get(label, 0) or 0)
        return len(buckets.get(label, []))

    rows = worklist_actions or [
        {
            'component': 'Theme head / SEO snippet',
            'surface': '`layout/theme.liquid`, SEO/meta snippet, or SEO app settings',
            'work_to_fix': 'Open Graph tags, canonical/index controls, schema base pattern',
            'evidence_buckets': ['Duplicate / Index Bloat', 'Core AI Search Visibility', 'Other Shopify / Ecommerce'],
        },
        {
            'component': 'Product page template',
            'surface': '`templates/product*.json`, `sections/main-product.liquid`, product detail snippets',
            'work_to_fix': 'Product facts/metafields, Product schema, crawlable product-copy bloat',
            'evidence_buckets': ['Template Sampling / Crawlability', 'Core AI Search Visibility', 'Other Shopify / Ecommerce'],
        },
        {
            'component': 'Collection page template',
            'surface': '`templates/collection*.json`, collection grid/intro sections',
            'work_to_fix': 'Collection intro copy, FAQ/support blocks, internal-link blocks, thin collection pages',
            'evidence_buckets': ['Collection Opportunity Inventory', 'Core AI Search Visibility'],
        },
        {
            'component': 'Collection filters / facets',
            'surface': 'filter sidebar/facet snippets or Shopify Search & Discovery output',
            'work_to_fix': 'Filter labels such as `Coffee Type` and `Brew Method` rendered as H3/H4 headings',
            'evidence_buckets': ['Template Sampling / Crawlability'],
        },
        {
            'component': 'Header / navigation / mega menu',
            'surface': '`sections/header.liquid`, mega-menu/navigation snippets',
            'work_to_fix': 'Navigation labels such as `Shop Coffee` and `Shop Merch` rendered as crawlable headings',
            'evidence_buckets': ['Template Sampling / Crawlability'],
        },
        {
            'component': 'Product-card / promo-badge snippets',
            'surface': '`snippets/card-product.liquid`, featured-product/featured-collection sections',
            'work_to_fix': 'Repeated badges or card labels such as `Best Seller` rendered as page headings',
            'evidence_buckets': ['Template Sampling / Crawlability'],
        },
        {
            'component': 'Cart drawer / modal',
            'surface': '`snippets/cart-drawer.liquid`, cart drawer/modal section',
            'work_to_fix': 'Drawer labels such as `Your cart is empty` rendered as crawlable headings',
            'evidence_buckets': ['Template Sampling / Crawlability'],
        },
        {
            'component': 'App embeds / third-party widgets',
            'surface': 'theme app embeds, app blocks, duplicated mobile/desktop sections',
            'work_to_fix': 'Hidden or repeated markup that inflates crawl noise across product and collection pages',
            'evidence_buckets': ['Template Sampling / Crawlability', 'Other Shopify / Ecommerce'],
        },
    ]

    L = [
        '**Template/component worklist (do this first):**',
        "_This is the developer's map of where the Shopify work lives. Lobster materializes these rows before rendering; verify the exact active-theme filenames in Shopify before editing, because themes rename Liquid sections/snippets._",
        '',
    ]
    for idx, row in enumerate(rows, 1):
        evidence = row.get('evidence_buckets') or []
        evidence_text = ', '.join(str(item) for item in evidence) if isinstance(evidence, list) else str(evidence)
        L.append(f"{idx}. **{row.get('component')}**")
        L.append(f"   - Likely Shopify edit surface: {row.get('surface')}")
        L.append(f"   - What to fix there: {row.get('work_to_fix')}")
        specific_fixes = row.get('specific_fixes') or []
        if specific_fixes:
            L.append("   - Specific fixes:")
            for fix in specific_fixes[:8]:
                L.append(f"     - **{fix.get('label')}**")
                L.append(f"       - Current heading/tag pattern: {fix.get('current_heading_pattern')}")
                L.append(f"       - Replace with: {fix.get('replace_with')}")
                L.append(f"       - Why: {fix.get('why')}")
                if fix.get('occurrences'):
                    L.append(f"       - Seen: {fix.get('occurrences')} occurrence(s)")
                if fix.get('sample_urls'):
                    L.append(f"       - Sample affected URLs: {', '.join(str(u) for u in fix.get('sample_urls')[:5])}")
        L.append(f"   - Evidence bucket to request/check: {evidence_text}")
        if row.get('db_id'):
            L.append(f"   - Source action DB ID: implementation_actions:{row.get('db_id')}")
    L.append('')
    L.append('**Evidence counts behind the worklist:**')
    for label, _terms in SHOPIFY_OUTPUT_BUCKETS + [('Other Shopify / Ecommerce', ())]:
        L.append(f'- {label}: {count(label)} item(s)')
    L.append('')
    return L


def build_shopify_output_section(shopify_context, recs, impl_actions, audit_id, domain):
    """Render conditional Shopify implementation-output section."""
    if not shopify_context.get('active'):
        return []

    worklist_actions = _shopify_template_worklist_actions(impl_actions or [])
    buckets = defaultdict(list)
    for rec in recs or []:
        bucket = _shopify_bucket_for_item(rec)
        if bucket:
            buckets[bucket].append(('recommendations', rec))
    for action in impl_actions or []:
        if action.get('action_family') == 'shopify_template_worklist':
            continue
        bucket = _shopify_bucket_for_item(action)
        if bucket:
            buckets[bucket].append(('implementation_actions', action))

    L = ["## SHOP-1: Shopify Ecommerce Audit Add-On", ""]
    L.append(
        "**Summary:** Shopify/ecommerce mode is active for this audit. Render ecommerce findings here only when the site is confirmed Shopify/ecommerce, so service-business implementation docs do not inherit product, collection, or metafield sections."
    )
    L.append("")
    L.append("**Activation evidence:**")
    L.append(f"- Trigger: {shopify_context.get('trigger') or 'Shopify/ecommerce context detected'}")
    L.append(f"- Product URLs found: {shopify_context.get('product_urls', 0)}")
    L.append(f"- Collection URLs found: {shopify_context.get('collection_urls', 0)}")
    L.append(f"- Cart/checkout URLs found: {shopify_context.get('cart_urls', 0)}")
    L.append(f"- Ecommerce page classifications found: {shopify_context.get('shopify_page_types', 0)}")
    L.append("")

    L.append("**Developer handoff summary:**")
    L.append(
        "This section turns the Shopify audit evidence into a short list of changes for the developer to review. "
        "Do not treat the raw evidence counts as separate tasks. First verify which items are possible in the current Shopify theme, app stack, SEO app, and Shopify admin settings; then implement the confirmed changes."
    )
    L.append("")
    L.extend(_render_shopify_template_worklist(buckets, worklist_actions))

    L.append("**Actionable Shopify Fix Plan:**")
    L.append("_Use these grouped implementation actions first. The evidence lists are available from @[REDACTED_NAME], but the developer handoff should stay focused on the confirmed changes below._")
    L.append("")
    L.extend([
        "**1. Clean up duplicate and low-value Shopify URLs**",
        "- Shopify can create extra URLs for the same or low-value content, such as filtered collections, search pages, sort URLs, tag pages, paginated collection pages, duplicate shop-all collections, cart/utility pages, or product URLs that appear in more than one path.",
        "- Why it matters: These URLs can waste crawl budget, split internal link value, and make Google choose the wrong version of a product or collection page.",
        "- Verify first: Check whether the affected URLs are indexable, self-canonical, in the sitemap, internally linked, or receiving GSC impressions. Do not noindex or canonicalize anything until the developer confirms the URL type and Shopify/SEO-app control available.",
        "- Developer change after verification: Keep one clean canonical URL for each product or collection. Noindex, canonicalize, remove from sitemap, or remove internal links to low-value duplicate URLs where the Shopify theme, SEO app, or admin settings allow it.",
        "- QA: Re-crawl the examples and confirm the duplicate/utility URLs no longer look like independent SEO landing pages.",
        "",
        "**2. Clean up Shopify theme/template crawl noise**",
        "- Product, collection, cart, filter, and navigation components are creating repeated crawlable markup that does not help the actual page content.",
        "- Why it matters: The audit can see repeated UI labels, hidden drawer content, duplicated mobile/desktop markup, unused app blocks, and template labels as if they are page content. That makes the page look noisier than it really is.",
        "- Verify first: Identify which Liquid sections/snippets or app embeds create the repeated markup. Confirm whether each item can be changed in the theme, app settings, or Shopify Search & Discovery settings.",
        "- Developer change after verification: Remove unused app embeds, lazy-load optional widgets, reduce duplicated hidden markup, and change UI labels that are using heading tags into non-heading markup while preserving the visible design.",
        "- QA: Re-crawl representative product, collection, cart/drawer, and navigation states and confirm repeated UI labels no longer appear as SEO headings/content.",
        "",
        "**3. Make priority collection pages useful landing pages**",
        "- Some collection pages are mostly product grids with very little buyer guidance or category context.",
        "- Why it matters: A collection page needs enough visible text to explain what the collection is, who it is for, how to choose, and which related products or collections matter.",
        "- Verify first: Confirm which collections are business priorities and whether the theme supports editable collection intro copy, rich text blocks, FAQs, and internal-link sections.",
        "- Developer change after verification: Add editable collection copy blocks, FAQ/support blocks, and internal links to priority collections. Keep the copy specific to the collection instead of generic SEO filler.",
        "- QA: Confirm priority collection pages have unique visible copy, clean headings, useful internal links, and no template-only text pretending to be page content.",
        "",
        "**4. Verify product facts before adding metafield recommendations**",
        "- Product facts such as roast level, flavor notes, origin, format, subscription details, shipping, and availability may not be stored or displayed consistently.",
        "- Why it matters: These facts help buyers decide, help collection filters work, support Product schema, and give search/AI systems a clearer source of truth.",
        "- Verify first: Pull or review Shopify product/metafield data before writing exact product-fact changes. Do not invent facts that are not visible or confirmed by the client.",
        "- Developer change after verification: Add or complete useful product metafields, render them in visible product detail sections, and use the same confirmed facts in schema, product cards, filters, or comparison modules where appropriate.",
        "- QA: Sample product pages should show confirmed product facts in visible copy and, when appropriate, matching schema.",
        "",
        "**5. Add clearer ecommerce/entity context where pages are thin**",
        "- Some Shopify pages do not clearly explain the brand, product category, location context, or buyer intent in visible text.",
        "- Why it matters: Google and AI search systems need clear source-of-truth content. Product grids and hidden metadata alone are not enough.",
        "- Verify first: Check which product, collection, location, and blog templates are thin and which pages are priority for search or sales.",
        "- Developer/content change after verification: Add short, visible, page-specific context blocks that explain Goodboybob, the coffee/category, location/store context where relevant, and product/category differentiators.",
        "- QA: Re-run the audit or spot-check the priority pages to confirm the new text is visible, specific, and not generic boilerplate.",
        "",
    ])

    shown_any = False
    L.append("**Full affected URL lists**")
    L.append("_The full URL lists are intentionally not dumped into the implementation doc. Ask @[REDACTED_NAME] for the specific list when the developer is ready to verify that change type._")
    for label, _terms in SHOPIFY_OUTPUT_BUCKETS + [('Other Shopify / Ecommerce', ())]:
        items = buckets.get(label, [])
        if not items:
            continue
        shown_any = True
        prompt_label = label.lower().replace("/", "and")
        L.append(f"- {label}: type exactly `@[REDACTED_NAME] send me the full {prompt_label} Shopify evidence list for {domain} audit {audit_id}.`")
    if shown_any:
        L.append("")

    if not shown_any:
        L.append("No Shopify-specific recommendation/action rows were found yet. Run the Shopify module checks before final generation: duplicate-pattern detector, template sampling, collection opportunity inventory, metafield audit system, and core AI search visibility.")
        L.append("")

    return L


def build_obj1_objective_fit(cur, audit_id, campaign_id):
    """Render DB-backed audit objective checks and recommendations."""
    try:
        cur.execute(
            "SELECT * FROM audit_objectives WHERE audit_id = ? AND campaign_id = ? ORDER BY priority, id",
            (audit_id, campaign_id),
        )
        objectives = [dict(r) for r in cur.fetchall()]
        cur.execute(
            "SELECT * FROM objective_checks WHERE audit_id = ? AND campaign_id = ? ORDER BY objective_type, check_key",
            (audit_id, campaign_id),
        )
        checks = [dict(r) for r in cur.fetchall()]
        cur.execute(
            """SELECT * FROM objective_recommendations
               WHERE audit_id = ? AND campaign_id = ?
               ORDER BY CASE severity WHEN 'high' THEN 1 WHEN 'medium' THEN 2 ELSE 3 END, id""",
            (audit_id, campaign_id),
        )
        recs = [dict(r) for r in cur.fetchall()]
    except sqlite3.OperationalError:
        return []

    if not objectives and not checks and not recs:
        return []

    L = ["## OBJ-1: Objective Fit", ""]
    L.append(
        "> **Summary:** This section ties the audit back to the client's stated business objectives. If the site does not support an objective, the audit must show the missing evidence and provide objective-specific recommendations."
    )
    L.append("")

    if objectives:
        L.append("**Declared Objectives**")
        for obj in objectives:
            label = sanitize_title(obj.get("objective_label") or obj.get("objective_type") or "Objective")
            typ = obj.get("objective_type") or "objective"
            priority = obj.get("priority") or ""
            L.append(f"- P{priority}: {label} (`{typ}`)")
        L.append("")

    checks_by_type = defaultdict(list)
    for check in checks:
        checks_by_type[check.get("objective_type") or "objective"].append(check)
    if checks_by_type:
        L.append("**Objective Checks**")
        for objective_type, rows in checks_by_type.items():
            L.append(f"- `{objective_type}`:")
            for row in rows:
                status = str(row.get("status") or "info").upper()
                score = row.get("score")
                score_text = f", score {float(score):.0f}/100" if score is not None else ""
                summary = row.get("summary") or row.get("check_key") or "Objective check completed."
                L.append(f"  - {status}{score_text}: {summary}")
        L.append("")

    if recs:
        L.append("**Recommendations When Objective Support Is Missing**")
        for rec in recs[:8]:
            severity = str(rec.get("severity") or "medium").upper()
            title = sanitize_title(rec.get("title") or "Objective recommendation")
            target = rec.get("target_url") or ""
            target_text = f" Target: `{get_page_path(target)}`." if target else ""
            recommendation = (rec.get("recommendation") or "").strip()
            db_id = rec.get("id", "")
            L.append(f"- **{severity}: {title}**{target_text} {recommendation} (DB ID: {db_id}, `objective_recommendations`)")
        if len(recs) > 8:
            last_id = recs[7].get("id", "")
            L.append(f"- Showing 8 of {len(recs)}. {_truncation_prompt(audit_id, '', 'objective recommendations', 8, len(recs), last_id)}")
        L.append("")

    L.extend(["", "---", ""])
    return L


def main():
    parser = argparse.ArgumentParser(description='Generate implementation guide V4')
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--domain', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--url-filter', help='Filter to URL pattern')
    parser.add_argument('--all', action='store_true', default=False, help='Include ALL pages. Without this, only homepage + /practice-areas/ pages are included. Requires --confirm-all to actually take effect.')
    parser.add_argument('--confirm-all', action='store_true', default=False, help='Confirm that --all is intentional. Without this, --all is silently downgraded to default page scope.')
    parser.add_argument('--shopify', action='store_true', default=False,
                        help='Force conditional Shopify/ecommerce implementation output sections. Otherwise auto-detect from crawl/page/recommendation data.')
    parser.add_argument('--pipeline', action='store_true', default=False,
                        help='Use the new contract-driven pipeline (V5). Default: legacy V4.')
    parser.add_argument('--validate', action='store_true', default=False,
                        help='Run template compliance validation (pipeline mode only)')
    parser.add_argument('--docx', action='store_true', default=False,
                        help='Also generate DOCX output (pipeline mode only)')
    args = parser.parse_args()

    # ═══════════════════════════════════════════════════════════════
    # HARD GATE: --all requires explicit confirmation via --confirm-all.
    # Without --confirm-all, --all is silently downgraded to default
    # (homepage + priority service pages) and a warning is printed.
    # This prevents accidental 1000+ page doc generation.
    # ═══════════════════════════════════════════════════════════════
    if getattr(args, 'all', False) and not getattr(args, 'confirm_all', False):
        print('⛔ BLOCKED: --all flag used without --confirm-all.')
        print('   The --all flag generates docs for ALL crawled pages (1000+).')
        print('   If you really want this, add --confirm-all.')
        print('   Downgrading to default: homepage + priority service pages only.')
        args.all = False

    # ═══ NEW PIPELINE PATH (V5) ═══
    if args.pipeline:
        try:
            from implementation_framework.pipeline import run as pipeline_run
        except ImportError:
            sys.path.insert(0, os.path.dirname(__file__))
            from implementation_framework.pipeline import run as pipeline_run

        result = pipeline_run(
            audit_id=args.audit_id,
            domain=args.domain,
            output_path=args.output,
            db_path='data/rankings.db',
            url_filter=args.url_filter,
            include_all=getattr(args, 'all', False),
            shopify=getattr(args, 'shopify', False),
            skip_validation=not args.validate,
            docx=args.docx,
        )
        return 0 if result.success else 1

    # ═══ LEGACY PATH (V4) ═══

    print(f"Generating implementation guide V4 for audit {args.audit_id} on {args.domain}...")

    conn = sqlite3.connect('data/rankings.db')
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    # Verify audit
    cur.execute("SELECT * FROM audits WHERE id = ?", (args.audit_id,))
    audit = cur.fetchone()
    if not audit:
        print(f"ERROR: Audit {args.audit_id} not found")
        return 1
    audit = dict(audit)
    campaign_id = audit['campaign_id']

    # Get client info
    cur.execute("SELECT * FROM clients WHERE campaign_id = ?", (campaign_id,))
    client = cur.fetchone()
    client_name = dict(client)['name'] if client else args.domain
    domain = dict(client)['domain'] if client else args.domain

    # Get brand name from titles
    cur.execute("SELECT title FROM crawl_pages WHERE audit_id = ? AND title IS NOT NULL AND title != '' LIMIT 50",
                (str(args.audit_id),))
    titles = [r[0] for r in cur.fetchall() if r[0]]
    brand = client_name
    for sep in ['|', '\u2014', ' - ']:
        suffixes = [t.split(sep)[-1].strip() for t in titles if sep in t]
        if suffixes:
            counts = Counter(suffixes)
            brand = counts.most_common(1)[0][0]
            break

    print(f"  Client: {client_name} | Brand: {brand} | Domain: {domain}")

    # Get all pages by PageRank
    # Use COALESCE — canonical column is `pagerank`, `pagerank_score` is legacy/alt.
    cur.execute("""SELECT url, COALESCE(pagerank, pagerank_score, 0) AS pr, inlinks, outlinks 
                   FROM pagerank_scores WHERE audit_id = ? ORDER BY pr DESC""",
                (args.audit_id,))
    raw_pages = cur.fetchall()

    # Dedup by normalized URL
    seen = {}
    for p in raw_pages:
        n = canonical_page_key(sanitize_url(p[0]))
        if n not in seen or (p[1] or 0) > (seen[n][1] or 0):
            seen[n] = p
    cur.execute("SELECT url, page_type FROM page_classifications WHERE audit_id = ?", (args.audit_id,))
    page_type_map = {canonical_page_key(r[0]): (r[1] or '') for r in cur.fetchall()}

    # HARD RULE: Order pages as homepage first, then service/core pages,
    # then other approved top-level pages.
    all_pages = sorted(
        seen.values(),
        key=lambda p: (
            0 if is_homepage(p[0]) else page_type_bucket(page_type_map.get(canonical_page_key(p[0]))),
            get_page_path(p[0]),
            p[0],
        )
    )

    # HARD RULE: Default to homepage + primary service pages only unless --all is passed.
    # Exclude blogs/resources/supporting pages from the main doc by default.
    if not getattr(args, 'all', False) and not args.url_filter:
        cur.execute("SELECT DISTINCT url FROM page_classifications WHERE audit_id = ? AND LOWER(COALESCE(page_type, '')) IN ('service', 'service_page', 'service_location', 'geo_service_page', 'homepage', 'home')", (args.audit_id,))
        primary_urls = set(canonical_page_key(r[0]) for r in cur.fetchall())

        excluded_urls = set()
        try:
            cur.execute("SELECT DISTINCT url FROM blog_detection WHERE audit_id = ? AND COALESCE(is_blog, 0) = 1", (args.audit_id,))
            excluded_urls.update(canonical_page_key(r[0]) for r in cur.fetchall())
        except Exception:
            pass

        cur.execute("SELECT DISTINCT url FROM page_classifications WHERE audit_id = ? AND LOWER(COALESCE(page_type, '')) IN ('blog', 'article', 'resource', 'news')", (args.audit_id,))
        excluded_urls.update(canonical_page_key(r[0]) for r in cur.fetchall())

        if primary_urls:
            all_pages = [
                p for p in all_pages
                if (canonical_page_key(p[0]) in primary_urls or is_homepage(p[0]))
                and canonical_page_key(p[0]) not in excluded_urls
            ]
            print(f'⚠️ Defaulting to service pages only ({len(all_pages)} pages). Use --all to include everything.')
        else:
            print('⚠️ No page_classifications found — including all pages. Run page_classifier.py first for proper filtering.')

    # Always preserve homepage even when URL filtering is applied
    homepage_pages = [p for p in all_pages if is_homepage(p[0])]
    if args.url_filter:
        filtered = [p for p in all_pages if args.url_filter in p[0]]
        for hp in homepage_pages:
            if hp not in filtered:
                filtered.insert(0, hp)
        all_pages = filtered

    total_pages = len(all_pages)
    print(f"  Pages: {total_pages}")

    selected_page_keys = {canonical_page_key(p[0]) for p in all_pages}

    cur.execute("SELECT url, title, h1, paragraphs FROM crawl_pages WHERE audit_id = ?", (str(args.audit_id),))
    crawl_meta_rows = [dict(r) for r in cur.fetchall()]
    crawl_meta_by_key = {canonical_page_key(r.get('url', '')): r for r in crawl_meta_rows if r.get('url')}

    cur.execute("SELECT url, COALESCE(pagerank, pagerank_score, 0) AS pagerank FROM pagerank_scores WHERE audit_id = ?", (args.audit_id,))
    pagerank_meta_by_key = {
        canonical_page_key(r[0]): (r[1] or 0)
        for r in cur.fetchall()
        if r[0]
    }

    cur.execute("SELECT url, internal_links_in, clicks_from_home FROM internal_link_depth WHERE audit_id = ?", (args.audit_id,))
    link_depth_meta_by_key = {
        canonical_page_key(r[0]): {'internal_links_in': r[1] or 0, 'clicks_from_home': r[2] or 0}
        for r in cur.fetchall()
        if r[0]
    }

    def build_section10_meta_rows(urls=None):
        rows = []
        keys = [canonical_page_key(url) for url in urls] if urls else list(crawl_meta_by_key.keys())
        seen_keys = set()
        for key in keys:
            if not key or key in seen_keys:
                continue
            seen_keys.add(key)
            crawl_row = crawl_meta_by_key.get(key)
            if not crawl_row:
                continue
            link_row = link_depth_meta_by_key.get(key, {})
            rows.append({
                'url': crawl_row.get('url', ''),
                'title': crawl_row.get('title', '') or '',
                'h1': crawl_row.get('h1', '') or '',
                'paragraphs': crawl_row.get('paragraphs', '') or '',
                'pagerank': pagerank_meta_by_key.get(key, 0) or 0,
                'page_type': page_type_map.get(key, '') or '',
                'internal_links_in': link_row.get('internal_links_in', 0) or 0,
                'clicks_from_home': link_row.get('clicks_from_home', 0) or 0,
                'priority': 'HIGH' if key in selected_page_keys else 'MEDIUM',
            })
        return rows

    section10_doc_pages_meta = build_section10_meta_rows([p[0] for p in all_pages])
    section10_source_pages_meta = build_section10_meta_rows()

    # Preload all recs and dedup
    cur.execute("SELECT * FROM recommendations WHERE audit_id = ? AND status = 'pending'",
                (args.audit_id,))
    all_recs_raw = [dict(r) for r in cur.fetchall()]
    # Separate site-wide vs per-page
    site_wide_recs = [r for r in all_recs_raw if is_site_wide_rec(r)]
    per_page_recs_raw = [r for r in all_recs_raw if not is_site_wide_rec(r)]
    per_page_recs = dedup_recs(per_page_recs_raw)
    print(f"  Recs total: {len(all_recs_raw)} | Site-wide: {len(site_wide_recs)} | Per-page (deduped): {len(per_page_recs)}")

    def resolved_lookup_keys(url):
        n = canonical_page_key(url)
        if not n:
            return []
        keys = {n}
        raw = normalize_url(url)
        if raw:
            keys.add(raw)
            keys.add(raw.rstrip('/'))
            keys.add(raw.rstrip('/') + '/')
        return [k for k in keys if k]

    # Build indexed lookup by normalized/resolved URL
    recs_by_url = defaultdict(list)
    for r in per_page_recs:
        for nurl in resolved_lookup_keys(r.get('page_url', '')):
            recs_by_url[nurl].append(r)

    # ═══ PRELOAD IMPLEMENTATION ACTIONS (preferred source when available) ═══
    impl_actions_by_url = defaultdict(list)
    impl_actions_by_target = defaultdict(list)
    try:
        cur.execute("SELECT * FROM implementation_actions WHERE audit_id = ? AND status IN ('planned', 'approved', 'pending', 'verified_live')",
                    (args.audit_id,))
        all_impl_actions = [dict(r) for r in cur.fetchall()]
        for ia in all_impl_actions:
            for nurl in resolved_lookup_keys(ia.get('page_url', '')):
                impl_actions_by_url[nurl].append(ia)
            for nurl in resolved_lookup_keys(ia.get('target_url', '')):
                impl_actions_by_target[nurl].append(ia)
        for nurl in impl_actions_by_url:
            impl_actions_by_url[nurl].sort(key=impl_action_sort_key, reverse=True)
        for nurl in impl_actions_by_target:
            impl_actions_by_target[nurl].sort(key=impl_action_sort_key, reverse=True)
        print(f"  Implementation actions: {len(all_impl_actions)} rows ({len(impl_actions_by_url)} pages)")
    except Exception:
        all_impl_actions = []
        print("  Implementation actions: table not found (legacy mode)")

    # ═══ LOAD PACKAGED DATA (preferred for formatted actions) ═══
    packaged_by_url = {}  # normalized_url → PagePackage
    pkg_stats = {}
    if HAS_PACKAGE_BUILDER:
        try:
            pkg_data = get_page_packages('data/rankings.db', args.audit_id)
            pkg_stats = pkg_data.get("stats", {})
            for pkg_list in (pkg_data["doc_pages"], pkg_data["sheet_pages"], pkg_data["sitewide_pages"]):
                for pkg in pkg_list:
                    for nurl in resolved_lookup_keys(pkg.url):
                        packaged_by_url[nurl] = pkg
            total_pkg_actions = sum(len(p.actions) for p in packaged_by_url.values())
            print(f"  Packaged actions: {total_pkg_actions} formatted, {pkg_stats.get('suppressed', 0)} suppressed")
        except Exception as e:
            print(f"  Package builder: skipped ({e})")
    else:
        print("  Package builder: not available (fallback to raw actions)")

    # ═══ BUILD DOCUMENT ═══
    lines = []
    task_counter = [0]
    all_tasks = []
    prefix = client_name.split()[0].upper()[:3]

    def add(text=''):
        lines.append(text)

    def task(priority, title, section):
        task_counter[0] += 1
        tid = f"{prefix}-{task_counter[0]:03d}"
        all_tasks.append({'id': tid, 'priority': priority, 'title': sanitize_title(title), 'section': section})
        return tid

    # ═══ DOCUMENT HEADER ═══
    # Use current date for the guide (not the audit creation date)
    date_display = datetime.now().strftime('%B %d, %Y')

    # Prefer real domain over args.domain if available from DB
    display_domain = domain or args.domain
    display_name = client_name if client_name and client_name != args.domain else display_domain

    add(f"# SEO Implementation Guide — {display_name}")
    add()
    add(f"- **Domain:** {display_domain}")
    add(f"- **Client:** {display_name}")
    add(f"- **Date:** {date_display}")
    add(f"- **Pages Analyzed:** {total_pages}")
    add(f"- **Total Recommendations:** {len(per_page_recs)} per-page + {len(site_wide_recs)} site-wide")
    add()
    add("---")
    add()

    # ══════════════════════════════════════════════════════════
    # PART A: SITE-WIDE SECTIONS
    # ══════════════════════════════════════════════════════════
    add("# PART A: SITE-WIDE SECTIONS")
    add()

    # SW-1: COMPETITOR OVERVIEW
    lines.extend(build_sw1_competitor(cur, args.audit_id, domain))

    # OBJ-1: OBJECTIVE FIT
    lines.extend(build_obj1_objective_fit(cur, args.audit_id, campaign_id))

    # SW-2: CANNIBALIZATION
    lines.extend(build_sw2_cannibalization(cur, args.audit_id, campaign_id, domain))

    # SW-3: SITE-WIDE SCHEMA
    lines.extend(build_sw3_schema(cur, args.audit_id, domain))

    # SW-4: SITEMAP STATUS
    lines.extend(build_sw4_sitemap(cur, args.audit_id))

    # SW-5: REDIRECT SUMMARY
    lines.extend(build_sw5_redirects(cur, args.audit_id, domain))

    # SW-6: SITE-WIDE PAGESPEED
    lines.extend(build_sw6_pagespeed(cur, args.audit_id))

    # SW-7: DISCOVER READINESS
    lines.extend(build_sw7_discover(cur, args.audit_id, domain))

    # SW-8: GEO READINESS
    lines.extend(build_sw8_geo(cur, args.audit_id, domain))

    # SW-9: TOPICAL AUTHORITY GAPS
    lines.extend(build_sw9_topical(cur, args.audit_id, domain))

    # Site-wide recs from recommendations table — ONE-PARAGRAPH summary, not bullet lists
    if site_wide_recs:
        import re
        sw_groups = defaultdict(list)
        for r in site_wide_recs:
            sw_groups[sanitize_title(r.get('title', 'Unnamed'))].append(r)
        
        # Consolidate similar titles (e.g. "Improve Discover readiness (42/100)" + "(45/100)" → one entry)
        consolidated = {}
        for title, group in sw_groups.items():
            base = re.sub(r'\s*\([^)]*\d+/\d+[^)]*\)\s*$', '', title).strip()
            base = re.sub(r'\s*\(mobile:[^)]*\)\s*$', '', base).strip()
            if base not in consolidated:
                consolidated[base] = []
            consolidated[base].extend(group)
        
        # Build inline summary fragments: "Discover readiness (118 pages, scores 10-48/100)"
        fragments = []
        for base_title, group in consolidated.items():
            pages_affected = len(set(r.get('page_url', '') for r in group))
            scores = []
            for r in group:
                t = sanitize_title(r.get('title', ''))
                m = re.search(r'\((\d+)/\d+\)', t)
                if m:
                    scores.append(int(m.group(1)))
            # Strip leading verb prefixes ("Add", "Improve", "Fix") for cleaner summary
            short = re.sub(r'^(Add|Improve|Fix|Reduce|Increase)\s+', '', base_title, flags=re.IGNORECASE)
            short = short[0].lower() + short[1:] if short else base_title
            if scores and len(scores) > 1:
                fragments.append(f"{short} ({pages_affected} pages, scores {min(scores)}-{max(scores)}/100)")
            else:
                fragments.append(f"{short} ({pages_affected} pages)")
        
        add(f"## SW-10: Site-Wide Template Issues ({len(fragments)} fixes)")
        add()
        if len(fragments) == 1:
            add(f"One issue affects the site at the template/theme level: {fragments[0]}. Fix once at the template level — no per-page work required.")
        else:
            joined = ', '.join(fragments[:-1]) + ', and ' + fragments[-1]
            add(f"{len(fragments)} issues affect most/all pages and should be fixed once at the theme/template level: {joined}. All fixes are template-level — no per-page work required.")
        add()

    # SW-10A: hidden/source-only headings from crawl source code
    sw10a_lines = build_sw10a_hidden_content(domain)
    print(f'  SW-10A: {len(sw10a_lines)} lines generated')
    lines.extend(sw10a_lines)

    # Conditional Shopify/ecommerce output. This must never render for normal
    # service-business audits unless Shopify is explicitly forced or strongly
    # detected from crawl/page/recommendation data.
    shopify_context = detect_shopify_context(cur, args.audit_id, explicit=getattr(args, 'shopify', False))
    shopify_lines = build_shopify_output_section(shopify_context, all_recs_raw, all_impl_actions, args.audit_id, domain)
    if shopify_lines:
        print(f"  Shopify module: active ({shopify_context.get('trigger')})")
        lines.extend(shopify_lines)
    else:
        print("  Shopify module: inactive")

    add("---")
    add()

    # ══════════════════════════════════════════════════════════
    # PART B: PER-PAGE SECTIONS
    # ══════════════════════════════════════════════════════════
    add("# PART B: PER-PAGE SECTIONS")
    add()

    for idx, page in enumerate(all_pages):
        page_url = sanitize_url(page[0])
        pagerank = page[1] or 0
        page_recs = recs_by_url.get(normalize_url(page_url), [])
        page_impl_actions = impl_actions_by_url.get(normalize_url(page_url), [])
        # Fallback: also check canonical_page_key in case trailing-slash mismatch
        if not page_impl_actions:
            page_impl_actions = impl_actions_by_url.get(canonical_page_key(page_url), [])
        page_target_impl_actions = impl_actions_by_target.get(normalize_url(page_url), [])
        if not page_target_impl_actions:
            page_target_impl_actions = impl_actions_by_target.get(canonical_page_key(page_url), [])
        page_pkg = packaged_by_url.get(normalize_url(page_url))

        page_lines = build_page_section(
            cur, args.audit_id, campaign_id, domain, brand, client_name,
            page_url, pagerank, page_recs, task,
            page_rank_num=idx + 1, total_pages=total_pages,
            impl_actions=page_impl_actions,
            page_package=page_pkg,
            section10_doc_pages_meta=section10_doc_pages_meta,
            section10_source_pages_meta=section10_source_pages_meta,
            section10_target_impl_actions=page_target_impl_actions,
        )
        lines.extend(page_lines)

    # ══════════════════════════════════════════════════════════
    # IMPLEMENTATION CHECKLIST (sorted by priority)
    # ══════════════════════════════════════════════════════════
    if all_tasks:
        add("---")
        add()
        add("# Implementation Checklist")
        add()
        for p in ['CRITICAL', 'HIGH', 'MEDIUM', 'LOW']:
            tasks = [t for t in all_tasks if t['priority'].upper() == p]
            if tasks:
                add(f"## {p} Priority ({len(tasks)} tasks)")
                add()
                for t in tasks:
                    add(f"- [ ] {t['id']}: {t['title']} (Section {t['section']})")
                add()

    # ═══ SOURCES SECTION ═══
    add()
    add("---")
    add()
    add("## Data Sources")
    add()
    cur.execute("SELECT DISTINCT source_tool FROM recommendations WHERE audit_id=? AND source_tool IS NOT NULL", (args.audit_id,))
    source_tools = sorted(set(r[0] for r in cur.fetchall()))
    # Include important upstream tools that populate core audit tables even
    # when they do not emit recommendation rows directly.
    upstream_tool_checks = [
        ('page_classifications', 'page_classifier'),
        ('url_inspections', 'url_inspection'),
        ('page_entities', 'entity_analyzer'),
        ('geo_scores', 'geo_scan'),
        ('pagerank_scores', 'pagerank_analysis'),
        ('abcd_scores', 'abcd_creative_score'),
        ('shopify_ai_visibility_prompts', 'shopify_ai_visibility_source_landscape'),
    ]
    for table_name, tool_name in upstream_tool_checks:
        try:
            cur.execute(f"SELECT 1 FROM {table_name} WHERE audit_id=? LIMIT 1", (args.audit_id,))
            if cur.fetchone():
                source_tools.append(tool_name)
        except Exception:
            pass
    # Include source tools from implementation_actions
    for ia in all_impl_actions:
        try:
            tools_json = ia.get('source_tools_json', '[]') or '[]'
            for t in json.loads(tools_json):
                source_tools.append(t)
        except Exception:
            pass
    source_tools = sorted(set(source_tools))
    for tool in source_tools:
        add(f"- {tool}")
    if all_impl_actions:
        add(f"- implementation_action_framework ({len(all_impl_actions)} actions)")
    add()
    add(f"*Generated {datetime.now().strftime('%Y-%m-%d %H:%M')} - Implementation Guide Generator V4*")

    # ═══ WRITE ═══
    os.makedirs(os.path.dirname(args.output) or '.', exist_ok=True)
    with open(args.output, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))

    print(f"\n{'='*60}")
    print(f"WRITTEN: {args.output}")
    print(f"  Lines: {len(lines)}")
    print(f"  Tasks: {len(all_tasks)}")
    print(f"  Pages: {total_pages}")
    print(f"{'='*60}")

    # Self-validation
    print(f"\nSELF-VALIDATION:")
    checks = [
        ('Duplicate recs removed', len(all_recs_raw) - len(per_page_recs) - len(site_wide_recs)),
        ('Site-wide recs in Part A', len(site_wide_recs)),
        ('Per-page recs (deduped)', len(per_page_recs)),
        ('No pipe tables in tasks', not any('|' in l and '---' in lines[i+1] if i+1 < len(lines) else False for i, l in enumerate(lines) if 'Task' in l)),
    ]
    for label, val in checks:
        print(f"  {label}: {val}")

    # Package builder stats
    if pkg_stats:
        print(f"\nPACKAGE BUILDER:")
        print(f"  Total input actions: {pkg_stats.get('total_actions_input', 0)}")
        print(f"  Formatted actions: {pkg_stats.get('total_formatted', 0)}")
        print(f"  Suppressed: {pkg_stats.get('suppressed', 0)}")
        print(f"  Doc pages: {pkg_stats.get('doc_pages', 0)} ({pkg_stats.get('doc_actions', 0)} actions)")
        print(f"  Sheet pages: {pkg_stats.get('sheet_pages', 0)} ({pkg_stats.get('sheet_actions', 0)} actions)")
        print(f"  Sitewide actions: {pkg_stats.get('sitewide_actions', 0)}")

    # Data coverage
    print(f"\nDATA COVERAGE:")
    tables_to_check = [
        ('crawl_pages', 'Crawl'), ('pagerank_scores', 'PageRank'),
        ('recommendations', 'Recs'), ('content_rewrites', 'Content Rewrites'),
        ('keyword_page_map', 'Keyword Map'), ('page_entities', 'Entities'),
        ('semantic_triples', 'Triples'), ('context_map_scores', 'Linguistic Context'),
        ('geo_scores', 'GEO'), ('qrg_scores', 'QRG'), ('abcd_scores', 'ABCD'),
        ('content_dispositions', 'Dispositions'), ('schema_validation', 'Schema'),
        ('pagespeed_scores', 'PageSpeed'), ('internal_link_depth', 'Link Depth'),
        ('consolidation_recommendations', 'Consolidation'), ('thin_content', 'Thin Content'),
        ('competitor_overview', 'Competitors'), ('url_cannibalization', 'Cannibalization'),
        ('topical_authority', 'Topical Auth'), ('discover_scores', 'Discover'),
        ('sitemap_analysis', 'Sitemap'), ('redirect_chains', 'Redirects'),
        ('content_relevance', 'Content Relevance'), ('ga4_metrics', 'GA4'),
    ]
    for tbl, label in tables_to_check:
        try:
            cur.execute(f"SELECT COUNT(*) FROM {tbl} WHERE audit_id = ? OR audit_id = ?",
                        (args.audit_id, str(args.audit_id)))
            count = cur.fetchone()[0]
            icon = '\u2705' if count > 0 else '\u26a0\ufe0f'
            print(f"  {icon} {label}: {count}")
        except:
            try:
                cur.execute(f"SELECT COUNT(*) FROM {tbl}")
                count = cur.fetchone()[0]
                print(f"  \u2753 {label}: {count} (no audit_id filter)")
            except:
                print(f"  \u274c {label}: TABLE ERROR")

    conn.close()
    return 0


# ══════════════════════════════════════════════════════════════════
# PART A BUILDERS
# ══════════════════════════════════════════════════════════════════

def build_sw1_competitor(cur, audit_id, domain):
    L = ["## SW-1: Competitor Overview", ""]
    cur.execute("SELECT * FROM competitor_overview WHERE audit_id = ? ORDER BY is_client DESC, organic_traffic DESC",
                (audit_id,))
    rows = [dict(r) for r in cur.fetchall()]
    if not rows:
        L.append("DATA NOT FOUND - competitor_overview table empty for this audit.")
        L.extend(["", "---", ""])
        return L

    client_row = [r for r in rows if r.get('is_client')]
    competitor_rows = [r for r in rows if not r.get('is_client')]

    # Summary list (no pipe tables)
    for r in rows:
        marker = " (CLIENT)" if r.get('is_client') else ""
        L.append(f"- **{r['domain']}**{marker}")
        L.append(f"  - Backlinks: {r.get('backlinks', 0):,} | Referring Domains: {r.get('referring_domains', 0):,}")
        L.append(f"  - Authority Score: {r.get('authority_score', 'N/A')} | DA: {r.get('domain_authority', 'N/A')}")
        L.append(f"  - Organic Keywords: {r.get('organic_keywords', 0):,} | Est. Traffic: {r.get('organic_traffic', 0):,}/mo")

    if client_row and competitor_rows:
        c = client_row[0]
        biggest = max(competitor_rows, key=lambda x: x.get('referring_domains', 0))
        L.append("")
        L.append(f"**Gap Analysis:** {domain} has {c.get('referring_domains', 0)} referring domains vs "
                 f"{biggest['domain']}'s {biggest.get('referring_domains', 0)}. "
                 f"Need {biggest.get('referring_domains', 0) - c.get('referring_domains', 0)} more referring domains to close the gap.")

    L.extend(["", "---", ""])
    return L


def _load_side_cannibalization_data(audit_id):
    """Load focused side-audit cannibalization data when the DB detector has no rows.

    The full audit renderer's `url_cannibalization` table can be empty when the
    focused side-audit stored the stronger AA/GSC/migration-separation evidence
    as a client report JSON. In that case, SW-2 must not render a false clean bill
    of health.
    """
    patterns = [
        f"clients/**/client-cannibalization-report-data-audit{audit_id}.json",
        f"clients/**/cannibalization-report-data-audit{audit_id}.json",
    ]
    for pattern in patterns:
        for path in Path('.').glob(pattern):
            try:
                data = json.loads(path.read_text(encoding='utf-8'))
            except Exception:
                continue
            if int(data.get('audit_id', -1)) == int(audit_id):
                return data
    return None


def _side_cannibalization_has_evidence(data):
    if not data:
        return False
    for key in (
        'true_same_domain_conflicts',
        'gsc_multi_url_queries',
        'duplicate_aa_keyword_conflicts',
        'url_swap_keywords',
    ):
        try:
            if int(data.get(key) or 0) > 0:
                return True
        except (TypeError, ValueError):
            continue
    return False


def _md_table_cell(value):
    text = sanitize_content(str(value or '')).replace('|', '/')
    return re.sub(r'\s+', ' ', text).strip()


def _short_url_for_table(url):
    text = _md_table_cell(url)
    if not text:
        return '—'
    try:
        parsed = urlparse(text)
    except Exception:
        return text[:90] + ('...' if len(text) > 90 else '')
    if parsed.netloc:
        short = f"{parsed.netloc}{parsed.path or '/'}"
        if parsed.query:
            short += '?...'
        return short[:90] + ('...' if len(short) > 90 else '')
    return text[:90] + ('...' if len(text) > 90 else '')


def _format_conflict_history_for_table(item, limit=4):
    urls = item.get('urls') if isinstance(item, dict) else []
    if not isinstance(urls, list) or not urls:
        fallback = item.get('evidence') or item.get('secondary_url') or item.get('current_url') if isinstance(item, dict) else ''
        return _short_url_for_table(fallback)
    parts = []
    for row in urls[:limit]:
        if not isinstance(row, dict):
            parts.append(_short_url_for_table(row))
            continue
        date = _md_table_cell(row.get('date')) or 'date n/a'
        rank = _md_table_cell(row.get('rank')) or 'n/a'
        parts.append(f"{date}: #{rank} -> {_short_url_for_table(row.get('clean') or row.get('url'))}")
    if len(urls) > limit:
        parts.append(f"+{len(urls) - limit} more")
    return '<br>'.join(parts)


def _append_side_cannibalization_tables(L, side_data, max_conflicts=10):
    source = _md_table_cell(side_data.get('_source_path') or side_data.get('source_path'))
    if source:
        L.append(f"**Side-audit source:** `{source}`")
        L.append('')
    L.append('**Side-audit metrics:**')
    L.append('')
    L.append('| Metric | Count |')
    L.append('|---|---:|')
    metrics = [
        ('True same-domain conflicts', side_data.get('true_same_domain_conflicts', 0)),
        ('Migration/reporting-only cases', side_data.get('migration_only_cases', 0)),
        ('AA URL-swapping keywords', f"{side_data.get('url_swap_keywords', 0)}/{side_data.get('aa_keywords', 0)}"),
        ('Old-domain observations', side_data.get('old_domain_observations', 0)),
        ('GSC multi-URL queries', side_data.get('gsc_multi_url_queries', 0)),
        ('Duplicate AA keyword conflicts', side_data.get('duplicate_aa_keyword_conflicts', 0)),
    ]
    for label, value in metrics:
        L.append(f"| {_md_table_cell(label)} | {_md_table_cell(value)} |")
    top_conflicts = [c for c in side_data.get('top_conflicts', []) if isinstance(c, dict) and c.get('true_same_domain')]
    if not top_conflicts:
        return
    L.append('')
    L.append('**Priority side-audit conflicts:**')
    L.append('')
    L.append('| Keyword | Topic | Best Rank | Current / Observed Owner | URL History |')
    L.append('|---|---|---:|---|---|')
    for c in top_conflicts[:max_conflicts]:
        keyword = _md_table_cell(c.get('keyword') or c.get('query') or 'Conflict')
        topic = _md_table_cell(c.get('topic') or 'Uncategorized')
        best_rank = _md_table_cell(c.get('best_rank') or 'N/A')
        current_url = _short_url_for_table(c.get('current_url') or c.get('primary_url'))
        history = _format_conflict_history_for_table(c)
        L.append(f"| {keyword} | {topic} | {best_rank} | {current_url} | {history} |")


def _render_side_cannibalization_summary(L, side_data):
    true_conflicts = side_data.get('true_same_domain_conflicts', 0)
    migration_only = side_data.get('migration_only_cases', 0)
    url_swaps = side_data.get('url_swap_keywords', 0)
    aa_keywords = side_data.get('aa_keywords', 0)
    old_domain = side_data.get('old_domain_observations', 0)
    gsc_multi = side_data.get('gsc_multi_url_queries', 0)
    dupes = side_data.get('duplicate_aa_keyword_conflicts', 0)
    L.append(
        "> **Summary:** Keyword ownership needs cleanup. The cannibalization/migration evidence found "
        f"{true_conflicts} likely same-domain conflicts after separating {migration_only} migration/reporting-lag cases. "
        "Use this to assign one owner page per commercial query and retarget supporting URLs."
    )
    L.append("")
    if aa_keywords:
        L.append(f"- **AA URL swapping:** {url_swaps}/{aa_keywords} tracked keywords showed URL swapping over the reviewed period.")
    L.append(f"- **Likely same-domain conflicts:** {true_conflicts}")
    L.append(f"- **Migration/reporting-only cases:** {migration_only}")
    L.append(f"- **Old-domain observations:** {old_domain}")
    L.append(f"- **GSC multi-URL queries:** {gsc_multi}")
    L.append(f"- **Duplicate AA keyword rows with different current URLs:** {dupes}")
    L.append("")

    _append_side_cannibalization_tables(L, side_data)
    L.append("")
    L.append("Use the dedicated cannibalization side report for the full query/page evidence and recommendations.")
    L.extend(["", "---", ""])
    return L


def _get_url_cannibalization_rows(cur, audit_id, campaign_id, limit=20):
    cur.execute("""SELECT * FROM url_cannibalization
                   WHERE (audit_id = ? OR campaign_id = ?) AND url_count >= 2
                   ORDER BY url_count DESC LIMIT ?""",
                (audit_id, campaign_id, limit))
    return [dict(r) for r in cur.fetchall()]


def _get_keyword_map_cannibalization_rows(cur, audit_id, campaign_id, limit=10):
    """Last-resort SW-2 evidence.

    keyword_page_map can over-detect tag/archive matches, so this is intentionally
    used only after side-audit evidence and url_cannibalization rows are absent.
    """
    cur.execute("""SELECT keyword_phrase, target_url, ranking_url, COUNT(*) AS cnt, MIN(id) AS first_id
                   FROM keyword_page_map
                   WHERE (audit_id = ? OR campaign_id = ?)
                     AND cannibalization = 1
                     AND COALESCE(target_url, '') != ''
                     AND COALESCE(ranking_url, '') != ''
                     AND target_url != ranking_url
                   GROUP BY keyword_phrase, target_url, ranking_url
                   ORDER BY cnt DESC, keyword_phrase ASC
                   LIMIT ?""",
                (audit_id, campaign_id, limit))
    return [dict(r) for r in cur.fetchall()]


def build_sw2_cannibalization(cur, audit_id, campaign_id, domain=''):
    L = ["## SW-2: Keyword Cannibalization Summary", ""]

    # Evidence order matters:
    # 1) Focused side-audit JSON is strongest when present because it separates
    #    AA URL swapping, GSC multi-URL queries, duplicate AA rows, and
    #    old-domain migration/reporting lag.
    # 2) url_cannibalization is the standard DB-backed GSC conflict table.
    # 3) keyword_page_map cannibalization flags are useful as a weak fallback,
    #    but can over-detect tag/archive URL matches, so present them cautiously.
    side_data = _load_side_cannibalization_data(audit_id)
    if _side_cannibalization_has_evidence(side_data):
        return _render_side_cannibalization_summary(L, side_data)

    rows = _get_url_cannibalization_rows(cur, audit_id, campaign_id)
    if not rows:
        kw_rows = _get_keyword_map_cannibalization_rows(cur, audit_id, campaign_id)
        if kw_rows:
            L.append("> **Summary:** Potential keyword ownership conflicts were found in the keyword-page map. Treat these as review items because mapper rows can over-detect tag/archive matches, but do not render this as a clean bill of health.")
            L.append("")
            L.append(f"**Potential keyword-page map conflicts found:** {len(kw_rows)} shown")
            for i, r in enumerate(kw_rows, 1):
                L.append(f"{i}. **\"{r.get('keyword_phrase', '')}\"**")
                L.append(f"   - Intended/target URL: {r.get('target_url')}")
                L.append(f"   - Ranking/competing URL: {r.get('ranking_url')}")
                L.append(f"   - DB ID: {r.get('first_id')}")
            L.extend(["", "---", ""])
            return L
        L.append("No keyword cannibalization conflicts detected.")
        L.extend(["", "---", ""])
        return L

    # Get total
    cur.execute("SELECT COUNT(*) FROM url_cannibalization WHERE (audit_id = ? OR campaign_id = ?) AND url_count >= 2",
                (audit_id, campaign_id))
    total = cur.fetchone()[0]

    L.append(f"**Total conflicts found:** {total}")
    L.append("")

    shown = min(len(rows), 10)
    for i, r in enumerate(rows[:shown], 1):
        L.append(f"{i}. **\"{r['query']}\"** - {r['url_count']} URLs competing")
        urls_str = r.get('urls', '')
        if urls_str:
            for url_part in urls_str.split(' | ')[:3]:
                L.append(f"   - {url_part.strip()}")
        if r.get('recommendation'):
            L.append(f"   - Recommendation: {r['recommendation']}")
        L.append(f"   - DB ID: {r['id']}")

    if total > shown:
        L.append("")
        last_id = rows[shown - 1].get('id') if shown else None
        L.append(f"Showing {shown} of {total} conflicts. {_truncation_prompt(audit_id, domain, 'keyword cannibalization conflicts', shown, total, last_id)}")

    L.extend(["", "---", ""])
    return L


def build_sw3_schema(cur, audit_id, domain=''):
    L = ["## SW-3: Site-Wide Schema Issues", ""]
    cur.execute("""SELECT schema_type, is_valid, COUNT(*) as cnt 
                   FROM schema_validation WHERE audit_id = ?
                   GROUP BY schema_type, is_valid ORDER BY cnt DESC""",
                (audit_id,))
    rows = [dict(r) for r in cur.fetchall()]
    if not rows:
        L.append("DATA NOT FOUND")
        L.extend(["", "---", ""])
        return L

    # Count pages missing schema entirely
    cur.execute("SELECT COUNT(*) FROM schema_validation WHERE audit_id = ? AND (schema_type = 'none' OR schema_type IS NULL)",
                (audit_id,))
    missing = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM schema_validation WHERE audit_id = ? AND is_valid = 0",
                (audit_id,))
    invalid = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM schema_validation WHERE audit_id = ?", (audit_id,))
    total = cur.fetchone()[0]

    if missing:
        L.append(f"- **{missing} of {total} pages** have no schema markup")
    if invalid:
        L.append(f"- **{invalid} pages** have invalid schema")

    # Type distribution - normalize multi-value schema_type fields
    type_counts = defaultdict(int)
    for r in rows:
        st = r.get('schema_type', 'none') or 'none'
        if st != 'none':
            # Split comma-separated types
            for part in st.split(','):
                part = part.strip()
                if part:
                    type_counts[part] += r['cnt']
    if type_counts:
        top_types = sorted(type_counts.items(), key=lambda x: -x[1])[:10]
        L.append(f"- Schema types found: {', '.join(f'{k} ({v})' for k, v in top_types)}")

    L.append("")
    L.append(f"**Action:** {_full_section_prompt(audit_id, domain, 'site-wide schema rows and implementation-ready schema markup')} ")

    L.extend(["", "---", ""])
    return L


def build_sw4_sitemap(cur, audit_id):
    L = ["## SW-4: Sitemap Status", ""]
    cur.execute("SELECT * FROM sitemap_analysis WHERE audit_id = ?", (audit_id,))
    row = cur.fetchone()
    if not row:
        L.append("DATA NOT FOUND")
        L.extend(["", "---", ""])
        return L
    row = dict(row)
    found = row.get('sitemap_found', False)
    L.append(f"- **Sitemap Found:** {'Yes' if found else 'NO - CRITICAL'}")
    L.append(f"- **Total URLs in Sitemap:** {row.get('total_sitemap_urls', 0)}")
    if row.get('urls_in_sitemap_not_crawled'):
        L.append(f"- **In Sitemap but Not Crawled:** {row['urls_in_sitemap_not_crawled']}")
    if row.get('important_crawled_not_in_sitemap'):
        L.append(f"- **Important Pages NOT in Sitemap:** {row['important_crawled_not_in_sitemap']}")
    if row.get('sub_sitemaps_found'):
        L.append(f"- **Sub-sitemaps:** {row['sub_sitemaps_found']}")
    L.append(f"- DB ID: {row['id']}")

    L.extend(["", "---", ""])
    return L


def _norm_link_url(url):
    """Normalize crawl/redirect URLs for matching, preserving enough path fidelity."""
    if not url:
        return ''
    url = str(url).strip()
    if not url:
        return ''
    parsed = urlparse(url)
    if parsed.scheme and parsed.netloc:
        base = f"{parsed.scheme.lower()}://{parsed.netloc.lower()}{parsed.path or '/'}"
    else:
        base = parsed.path or url
    if not base.endswith('/') and '.' not in base.rsplit('/', 1)[-1]:
        base += '/'
    return base.rstrip('/') + ('/' if not base.endswith('/') and '.' not in base.rsplit('/', 1)[-1] else '')


def _relative_link_url(url):
    if not url:
        return ''
    parsed = urlparse(str(url).strip())
    path = parsed.path or str(url).strip()
    if not path.startswith('/'):
        path = '/' + path
    if not path.endswith('/') and '.' not in path.rsplit('/', 1)[-1]:
        path += '/'
    return path


def _find_crawl_json_for_domain(domain):
    """Find the crawl JSON generated during Phase 1; do not recrawl."""
    domain = (domain or '').replace('https://', '').replace('http://', '').strip('/').lower()
    candidates = []
    if domain:
        candidates.extend([
            Path('clients') / f'{domain}-crawl.json',
            Path('output') / f'{domain}-crawl.json',
            Path('data') / f'{domain}-crawl.json',
        ])
    candidates.extend(sorted(Path('clients').glob(f'*{domain}*crawl*.json')) if domain else [])
    candidates.extend(sorted(Path('clients').glob(f'**/*{domain}*crawl*.json')) if domain else [])
    candidates.extend(sorted(Path('output').glob(f'*{domain}*crawl*.json')) if domain else [])
    candidates.extend(sorted(Path('output').glob(f'**/*{domain}*crawl*.json')) if domain else [])
    existing = [c for c in candidates if c.exists() and 'checkpoint' not in str(c).lower()]
    if not existing:
        existing = [c for c in candidates if c.exists()]
    if not existing:
        return None
    exact_name = f'{domain}-crawl.json'
    exact = [c for c in existing if c.name.lower() == exact_name]
    if exact:
        return max(exact, key=lambda x: x.stat().st_mtime)
    primary = [c for c in existing if 'canonical' not in c.name.lower() and 'compare' not in c.name.lower()]
    if primary:
        return max(primary, key=lambda x: x.stat().st_mtime)
    return max(existing, key=lambda x: x.stat().st_mtime)


def _load_redirect_link_context(domain):
    """Build target URL -> where/anchor/location context from stored crawl JSON."""
    crawl_path = _find_crawl_json_for_domain(domain)
    if not crawl_path:
        return {}, None
    try:
        crawl = json.loads(crawl_path.read_text(encoding='utf-8'))
    except Exception:
        return {}, str(crawl_path)

    pages = crawl.get('pages') or []
    ctx = defaultdict(lambda: {
        'source_pages': set(),
        'examples': [],
        'locations': Counter(),
        'anchors': Counter(),
    })

    for page in pages:
        source_url = page.get('url') or page.get('page_url') or ''
        for link in page.get('internal_links') or []:
            if isinstance(link, str):
                target_url = link
                anchors = []
                locations = []
            elif isinstance(link, dict):
                target_url = link.get('url') or link.get('href') or link.get('target_url') or link.get('target') or ''
                anchors = link.get('anchors') or link.get('anchor_texts') or []
                if isinstance(anchors, str):
                    anchors = [anchors]
                single_anchor = link.get('anchor') or link.get('text') or link.get('anchor_text')
                if single_anchor:
                    anchors = list(anchors) + [single_anchor]
                locations = link.get('locations') or link.get('location') or []
                if isinstance(locations, str):
                    locations = [locations]
            else:
                continue

            if not target_url:
                continue
            keys = {_norm_link_url(target_url), _relative_link_url(target_url)}
            for key in [k for k in keys if k]:
                rec = ctx[key]
                rec['source_pages'].add(source_url)
                if len(rec['examples']) < 5 and source_url:
                    rec['examples'].append(source_url)
                for loc in locations or ['unknown']:
                    rec['locations'][str(loc).lower()] += 1
                for anchor in anchors:
                    anchor = (anchor or '').strip()
                    if anchor:
                        rec['anchors'][anchor] += 1

    # Convert sets/counters into stable plain dicts for rendering.
    plain = {}
    for key, rec in ctx.items():
        plain[key] = {
            'source_pages': sorted(rec['source_pages']),
            'examples': rec['examples'],
            'locations': rec['locations'],
            'anchors': rec['anchors'],
        }
    return plain, str(crawl_path)


def _detect_hidden_source_headings(domain):
    crawl_path = _find_crawl_json_for_domain(domain)
    if not crawl_path:
        return [], None
    try:
        crawl = json.loads(crawl_path.read_text(encoding='utf-8'))
    except Exception:
        return [], str(crawl_path)
    pages = crawl.get('pages') or (crawl if isinstance(crawl, list) else [])
    suspicious = {
        'welcome to our page',
        'please verify your age to enter',
        'age verification',
        'verify your age',
        'cookie settings',
        'privacy preferences',
    }
    issues = []
    for page in pages:
        url = sanitize_url(page.get('url') or page.get('page_url') or '')
        for item in page.get('hidden_heading_candidates') or []:
            text = sanitize_content(item.get('text') or '')
            if text:
                issues.append({'url': url, 'level': item.get('level', ''), 'text': text, 'source': 'crawler_hidden_heading_candidates'})
        if not page.get('hidden_heading_candidates'):
            for heading in page.get('heading_sequence') or []:
                text = sanitize_content(heading.get('text') or '')
                if text.lower() in suspicious:
                    issues.append({'url': url, 'level': heading.get('level', ''), 'text': text, 'source': 'legacy_heading_text_fallback'})
    return issues, str(crawl_path)


def build_sw10a_hidden_content(domain):
    issues, crawl_path = _detect_hidden_source_headings(domain)
    if not issues:
        return []
    affected = sorted({i.get('url') for i in issues if i.get('url')})
    hidden_texts = sorted({i.get('text') for i in issues if i.get('text')})
    L = ["## SW-10A: Hidden / Source-Only Content Alert", ""]
    L.append(
        f"{len(issues)} hidden/source-only heading candidates were found in the crawl source code across {len(affected)} pages. "
        "These headings may come from modal, age-gate, template, or overlay markup and should not be treated as visible page content."
    )
    L.append("")
    if hidden_texts:
        L.append(f"**Hidden text found in source code:** {', '.join(hidden_texts[:5])}")
        L.append("")
    L.append("**Action:** Remove this found in the source code from the template/modal markup, or hide it from crawlable heading structure so Google and audit tools do not treat it as page content.")
    L.append("")
    L.append("**Sample affected URLs:**")
    for url in affected[:10]:
        L.append(f"- {url}")
    if len(affected) > 10:
        L.append(f"- Plus {len(affected) - 10} additional URLs in the crawl export.")
    if crawl_path:
        L.append(f"- Source crawl artifact: `{crawl_path}`")
    L.append("")
    return L


def _redirect_chain_items(row):
    try:
        return json.loads(row.get('chain_json') or '[]')
    except Exception:
        return []


def _is_self_redirect_loop(row):
    chain = _redirect_chain_items(row)
    urls = set()
    redirect_steps = 0
    for item in chain:
        status = item.get('status')
        url = _norm_link_url(item.get('url'))
        loc = _norm_link_url(item.get('location'))
        if url:
            urls.add(url)
        if loc:
            urls.add(loc)
        if status in (301, 302, 303, 307, 308):
            redirect_steps += 1
    if redirect_steps > 1 and len(urls) == 1:
        return True
    source = _norm_link_url(row.get('source_url'))
    final = _norm_link_url(row.get('final_url'))
    return bool(source and final and source == final and (row.get('hop_count') or 0) > 1)


def _redirect_status_text(row):
    try:
        codes = json.loads(row.get('status_codes') or '[]')
    except Exception:
        codes = []
    hop_count = row.get('hop_count') or (len(codes) if codes else 1)
    if _is_self_redirect_loop(row):
        code_text = codes[0] if codes else '3xx'
        return f"Self-redirect loop — repeated {code_text} to the same URL; crawler stopped after {hop_count} recorded hop{'s' if hop_count != 1 else ''}."
    if codes:
        return f"{hop_count} hop{'s' if hop_count != 1 else ''} ({' -> '.join(map(str, codes))})"
    return f"{hop_count} hop{'s' if hop_count != 1 else ''}"


def _redirect_path_text(row):
    chain = _redirect_chain_items(row)
    if _is_self_redirect_loop(row):
        url = row.get('source_url') or row.get('final_url') or 'Unknown URL'
        return f"{url} → same URL repeatedly"
    steps = []
    for item in chain:
        status = item.get('status')
        url = item.get('url')
        loc = item.get('location')
        if status in (301, 302, 303, 307, 308) and url and loc:
            steps.append(f"{status}: {url} → {loc}")
    if not steps and row.get('source_url') and row.get('final_url'):
        steps.append(f"{row.get('source_url')} → {row.get('final_url')}")
    if len(steps) > 3:
        return '<br>'.join(steps[:3] + [f"... {len(steps) - 3} more steps in `redirect_chains.chain_json`"])
    return '<br>'.join(steps) if steps else 'Not captured'


def _redirect_context_for_row(row, link_context):
    keys = [_norm_link_url(row.get('source_url')), _relative_link_url(row.get('source_url'))]
    for key in keys:
        if key and key in link_context:
            return link_context[key]
    return None


def _format_counter(counter, limit=3):
    if not counter:
        return 'Not captured'
    return ', '.join(f"{k} ({v})" for k, v in counter.most_common(limit))


def _classify_redirect_fix_scope(ctx):
    if not ctx:
        return 'Unknown — inspect the source URL manually.'
    page_count = len(ctx.get('source_pages') or [])
    locs = ctx.get('locations') or Counter()
    if locs.get('footer', 0) and page_count >= 5:
        return 'Global footer/template fix — update once in the footer/template.'
    if (locs.get('nav', 0) or locs.get('header', 0)) and page_count >= 5:
        return 'Global navigation/template fix — update once in the menu/header template.'
    if locs.get('body', 0) and page_count <= 3:
        return 'Single-page body-content fix — edit the source page content directly.'
    if page_count >= 5:
        return 'Likely template/shared-module fix — confirm the repeated site element before editing.'
    return 'Page-level link fix — update the link on the listed source page.'


def _table_cell(value):
    value = str(value or 'Not captured')
    return value.replace('|', '\\|').replace('\n', '<br>')


def _render_redirect_table(L, row, ctx, include_action=False):
    source_pages = (ctx or {}).get('source_pages') or []
    examples = (ctx or {}).get('examples') or []
    example = examples[0] if examples else (source_pages[0] if source_pages else 'Not found in stored crawl links')
    page_count = len(source_pages)
    found_note = f"`{example}`"
    if page_count > 1:
        found_note += f" — example page; found on {page_count} crawled pages"
    loc_text = _format_counter((ctx or {}).get('locations'))
    anchor_text = _format_counter((ctx or {}).get('anchors'))
    scope = _classify_redirect_fix_scope(ctx)

    L.append('| Field | Value |')
    L.append('|---|---|')
    L.append(f"| DB ID | `{row.get('id')}` (`redirect_chains`) |")
    L.append(f"| Found on page | {_table_cell(found_note)} |")
    L.append(f"| Link location | {_table_cell(loc_text)} |")
    L.append(f"| Anchor text | {_table_cell(anchor_text)} |")
    L.append(f"| Fix scope | {_table_cell(scope)} |")
    L.append(f"| Bad linked URL | `{_table_cell(row.get('source_url', '?'))}` |")
    if _is_self_redirect_loop(row):
        L.append("| Redirect target | Same URL — self-redirect loop |")
    else:
        L.append(f"| Redirect target | `{_table_cell(row.get('final_url', '?'))}` |")
    L.append(f"| Redirect path | {_table_cell(_redirect_path_text(row))} |")
    L.append(f"| Hops/statuses | {_table_cell(_redirect_status_text(row))} |")
    L.append(f"| Severity / equity risk | {_table_cell(row.get('severity', 'N/A'))} / {_table_cell(row.get('equity_risk', 'N/A'))} |")
    if include_action:
        action = row.get('recommendation') or 'Update internal links to the final destination and remove unnecessary redirect hops.'
        L.append(f"| Action | {_table_cell(action)} |")


def build_sw5_redirects(cur, audit_id, domain=None):
    L = ["## SW-5: Redirect Summary", ""]

    cur.execute("""SELECT * FROM redirect_chains WHERE audit_id = ? ORDER BY hop_count DESC""",
                (audit_id,))
    rows = [dict(r) for r in cur.fetchall()]
    multi_hop = [r for r in rows if (r.get('hop_count', 1) or 1) > 1]
    link_context, crawl_path = _load_redirect_link_context(domain)

    simple_redirect_count = 0
    broken_4xx_count = 0
    broken_404_count = 0
    broken_rows = []

    try:
        cur.execute(
            """SELECT COUNT(*) FROM crawl_pages
                   WHERE audit_id = ? AND status IN (301,302,307,308)""",
            (audit_id,)
        )
        simple_redirect_count = int(cur.fetchone()[0] or 0)
    except Exception:
        simple_redirect_count = 0

    try:
        cur.execute(
            """SELECT COUNT(*) FROM crawl_pages
                   WHERE audit_id = ? AND status BETWEEN 400 AND 499""",
            (audit_id,)
        )
        broken_4xx_count = int(cur.fetchone()[0] or 0)

        cur.execute(
            """SELECT COUNT(*) FROM crawl_pages
                   WHERE audit_id = ? AND status = 404""",
            (audit_id,)
        )
        broken_404_count = int(cur.fetchone()[0] or 0)

        cur.execute(
            """SELECT id, url, status FROM crawl_pages
                   WHERE audit_id = ? AND status BETWEEN 400 AND 499
                   ORDER BY status DESC, url ASC
                   LIMIT 10""",
            (audit_id,)
        )
        broken_rows = [dict(r) for r in cur.fetchall()]
    except Exception:
        broken_4xx_count = 0
        broken_404_count = 0
        broken_rows = []

    if not rows and simple_redirect_count == 0 and broken_4xx_count == 0:
        L.append("No redirect chains, simple redirects, or broken 4xx URLs found in the current audit data.")
        L.extend(["", "---", ""])
        return L

    L.append("> **Summary:** Redirect chains need a site-wide callout because they are easy to miss inside per-page sections. For implementation, each redirect item must show where the link was found, the link location, anchor text, fix scope, redirect URL, destination, hop/status detail, severity, equity risk, and the table-qualified `redirect_chains` DB ID.")
    L.append("")
    L.append(f"- **Simple redirects found (3xx crawl responses):** {simple_redirect_count}")
    L.append(f"- **Redirect chain entries:** {len(rows)}")
    L.append(f"- **Multi-hop chains (>1 hop):** {len(multi_hop)}")
    L.append(f"- **Broken 4xx URLs:** {broken_4xx_count}")
    L.append(f"- **Broken 404 URLs:** {broken_404_count}")
    if crawl_path:
        L.append(f"- **Link-source data:** Loaded from stored crawl artifact `{crawl_path}`")
    else:
        L.append("- **Link-source data:** Not found in stored crawl artifacts; source-page/location fields may require manual lookup.")
    L.append("")

    if rows:
        critical_rows = [r for r in rows if str(r.get('severity', '')).lower() in {'critical', 'high'} or (r.get('hop_count') or 1) > 1]
        if critical_rows:
            L.append("### Fix first")
            L.append("")
            for r in critical_rows[:5]:
                ctx = _redirect_context_for_row(r, link_context)
                L.append(f"**DB ID {r.get('id')} — {str(r.get('severity') or 'N/A').upper()} redirect issue**")
                L.append("")
                _render_redirect_table(L, r, ctx, include_action=True)
                L.append("")

        L.append("### Redirect chain inventory")
        L.append("")
        for r in rows[:5]:
            ctx = _redirect_context_for_row(r, link_context)
            L.append(f"**DB ID {r.get('id')}**")
            L.append("")
            _render_redirect_table(L, r, ctx, include_action=False)
            L.append("")
        if len(rows) > 5:
            L.append("**Full redirect export available on request: ask [REDACTED_NAME] for the complete `redirect_chains` export for this audit.**")
            L.append("")
    else:
        L.append("No redirect chains or loops were recorded in `redirect_chains`.")
        L.append("")

    if broken_rows:
        L.append("### Broken URL details")
        L.append("")
        for i, r in enumerate(broken_rows, 1):
            L.append(f"{i}. {r.get('url', '?')} ({r.get('status', 'N/A')})")
            L.append(f"   - DB ID: {r.get('id', 'N/A')} (`crawl_pages`)")
        L.append("")

    L.extend(["---", ""])
    return L

def build_sw6_pagespeed(cur, audit_id):
    L = ["## SW-6: Site-Wide PageSpeed", ""]
    cur.execute("""SELECT AVG(mobile_performance) as avg_mobile, AVG(desktop_performance) as avg_desktop,
                          AVG(lcp_ms) as avg_lcp, MIN(mobile_performance) as worst_mobile,
                          COUNT(*) as total
                   FROM pagespeed_scores WHERE audit_id = ?""", (audit_id,))
    row = cur.fetchone()
    if not row or row[0] is None:
        L.append("DATA NOT FOUND")
        L.extend(["", "---", ""])
        return L

    L.append(f"- **Site Average:** Mobile {row[0]:.0f}/100, Desktop {row[1]:.0f}/100")
    L.append(f"- **Average LCP:** {row[2]:.0f}ms")
    L.append(f"- **Pages measured:** {row[4]}")
    L.append("")

    # Global issues - count common opportunity types
    cur.execute("SELECT opportunities FROM pagespeed_scores WHERE audit_id = ? AND opportunities IS NOT NULL",
                (audit_id,))
    opp_counts = Counter()
    for r in cur.fetchall():
        try:
            opps = json.loads(r[0] or '[]')
            for opp in opps:
                if isinstance(opp, dict):
                    opp_counts[opp.get('title', 'Unknown')] += 1
        except:
            pass
    if opp_counts:
        L.append("**Global Issues (affecting multiple pages):**")
        for title, count in opp_counts.most_common(8):
            L.append(f"- {title}: {count} pages affected")
        L.append("")

    # Worst 5 pages
    cur.execute("""SELECT url, mobile_performance, lcp_ms 
                   FROM pagespeed_scores WHERE audit_id = ?
                   ORDER BY lcp_ms DESC LIMIT 5""", (audit_id,))
    worst = cur.fetchall()
    if worst:
        L.append("**Worst 5 Pages by LCP:**")
        for w in worst:
            L.append(f"- {get_page_path(w[0])}: Mobile {w[1] or 0:.0f}/100, LCP {w[2] or 0:.0f}ms")

    L.append("")
    L.append("**Per-page sections do NOT include PageSpeed.** It is a site-wide problem.")
    L.extend(["", "---", ""])
    return L


def build_sw7_discover(cur, audit_id, domain=''):
    L = ["## SW-7: Discover Readiness", ""]
    cur.execute("""SELECT * FROM discover_scores WHERE audit_id = ? ORDER BY overall_score ASC""",
                (audit_id,))
    rows = [dict(r) for r in cur.fetchall()]
    if not rows:
        L.append("No Discover data found for this audit.")
        L.extend(["", "---", ""])
        return L

    # Check if these are blog posts via blog_detection
    blog_urls = set()
    cur.execute("SELECT url FROM blog_detection WHERE audit_id = ? AND is_blog = 1", (audit_id,))
    blog_urls = {r[0] for r in cur.fetchall()}

    blog_discover = [r for r in rows if r['page_url'] in blog_urls]
    target = blog_discover if blog_discover else rows

    avg_score = sum(r.get('overall_score', 0) or 0 for r in target) / len(target) if target else 0
    poor = [r for r in target if (r.get('band', '') or '').lower() == 'poor']

    L.append(f"- **Pages scored:** {len(target)} {'(blog posts)' if blog_discover else '(all pages)'}")
    L.append(f"- **Average Discover score:** {avg_score:.0f}/100")
    L.append(f"- **Poor readiness:** {len(poor)} pages")
    L.append("")

    # Show worst 5
    for r in target[:5]:
        L.append(f"- **{get_page_path(r['page_url'])}**: Score {r.get('overall_score', 0)}/100 ({r.get('band', 'N/A')})")
        L.append(f"  - Image: {r.get('image_score', 0)}/100 | Headline: {r.get('headline_score', 0)}/100 | Freshness: {r.get('freshness_score', 0)}/100")

    if len(target) > 5:
        L.append("")
        last_id = target[4].get('id') if len(target) >= 5 else None
        L.append(f"Showing 5 of {len(target)}. {_truncation_prompt(audit_id, domain, 'Discover readiness rows', 5, len(target), last_id)}")

    L.extend(["", "---", ""])
    return L


def build_sw8_geo(cur, audit_id, domain=''):
    L = ["## SW-8: GEO Readiness - AI Search Visibility", ""]
    cur.execute("""SELECT overall_score FROM geo_scores WHERE audit_id = ?""", (audit_id,))
    rows = [r[0] for r in cur.fetchall()]
    if not rows:
        L.append("DATA NOT FOUND")
        L.extend(["", "---", ""])
        return L

    avg = sum(rows) / len(rows)
    grades = Counter()
    for s in rows:
        if s >= 80: grades['A'] += 1
        elif s >= 60: grades['B'] += 1
        elif s >= 40: grades['C'] += 1
        elif s >= 20: grades['D'] += 1
        else: grades['F'] += 1

    L.append(f"- **Average GEO Score:** {avg:.0f}/100")
    L.append(f"- **Grade Distribution:** " + ', '.join(f"{g}: {c}" for g, c in sorted(grades.items())))
    L.append(f"- **Pages scored:** {len(rows)}")

    # Check AI crawler access from any geo_scores notes
    cur.execute("SELECT notes FROM geo_scores WHERE audit_id = ? AND notes IS NOT NULL LIMIT 1", (audit_id,))
    sample = cur.fetchone()
    if sample and sample[0]:
        try:
            notes = json.loads(sample[0])
            ai_access = notes.get('ai_access', {}).get('details', {})
            blocked = ai_access.get('blocked_bots', [])
            allowed = ai_access.get('allowed_bots', [])
            has_llms = ai_access.get('has_llms_txt', False)
            L.append("")
            L.append("**AI Crawler Access:**")
            if blocked:
                L.append(f"- Blocked: {', '.join(blocked)}")
            if allowed:
                L.append(f"- Allowed: {', '.join(allowed)}")
            L.append(f"- llms.txt: {'Present' if has_llms else 'Not found'}")
        except:
            pass

    L.append("")
    L.append(f"Per-page GEO scores are NOT listed here. {_full_section_prompt(audit_id, domain, 'full SW-8 GEO score rows with dimension breakdowns')}")

    L.extend(["", "---", ""])
    return L


def build_sw9_topical(cur, audit_id, domain=''):
    L = ["## SW-9: Topical Authority Gaps", ""]
    cur.execute("""SELECT * FROM topical_authority WHERE audit_id = ? ORDER BY priority DESC""",
                (audit_id,))
    rows = [dict(r) for r in cur.fetchall()]
    if not rows:
        L.append("No topical authority gaps detected.")
        L.extend(["", "---", ""])
        return L

    weak = [r for r in rows if (r.get('page_count', 0) or 0) < 3]
    if not weak:
        L.append("All topic clusters have adequate coverage (3+ pages each).")
        L.extend(["", "---", ""])
        return L

    L.append(f"**{len(weak)} topic clusters with weak coverage (<3 pages):**")
    L.append("")
    for i, r in enumerate(weak[:10], 1):
        cluster = r.get('topic_cluster', 'Unknown')
        pages = r.get('page_count', 0)
        gap_details = r.get('gap_details', '')
        gap_type = r.get('gap_type', '')
        prio = 'HIGH' if r.get('priority', 0) > 50 else 'MEDIUM'
        L.append(f"{i}. **\"{cluster}\"** - {pages} pages covering this cluster ({prio} priority)")
        if gap_details:
            L.append(f"   {gap_details}")
        L.append(f"   DB ID: {r['id']}")

    if len(weak) > 10:
        L.append("")
        last_id = weak[9].get('id') if len(weak) >= 10 else None
        L.append(f"Showing 10 of {len(weak)}. {_truncation_prompt(audit_id, domain, 'topical authority rows', 10, len(weak), last_id)}")

    L.extend(["", "---", ""])
    return L


# ══════════════════════════════════════════════════════════════════
# PER-PAGE SECTION BUILDER
# ══════════════════════════════════════════════════════════════════

def build_page_section(cur, audit_id, campaign_id, domain, brand, client_name,
                       page_url, pagerank, page_recs, task_fn,
                       page_rank_num=1, total_pages=1, impl_actions=None,
                       page_package=None, section10_doc_pages_meta=None,
                       section10_source_pages_meta=None,
                       section10_target_impl_actions=None):
    L = []
    path = get_page_path(page_url)
    aid = str(audit_id)

    # ═══ GROUP IMPLEMENTATION ACTIONS BY FAMILY ═══
    ia_by_family = defaultdict(list)
    for ia in (impl_actions or []):
        ia_by_family[ia.get('action_family', '')].append(ia)
    for family in ia_by_family:
        ia_by_family[family].sort(key=impl_action_sort_key, reverse=True)
    ia_by_family['semantic_triple_add'] = _dedupe_exact_semantic_triple_rows(ia_by_family.get('semantic_triple_add', []))
    _assert_no_semantic_triple_collisions(page_url, ia_by_family.get('semantic_triple_add', []))

    # ═══ GROUP PACKAGED ACTIONS BY FAMILY ═══
    pkg_by_family = defaultdict(list)
    if page_package and HAS_PACKAGE_BUILDER:
        for fa in page_package.actions:
            pkg_by_family[fa.action_family].append(fa)

    # ═══ CRAWL DATA (word_count source of truth) ═══
    crawl = query_url(cur, "SELECT * FROM crawl_pages WHERE audit_id = ? AND url = ?", aid, page_url)
    if not crawl:
        return L  # Skip if no crawl

    title = crawl.get('title', '') or ''
    h1 = crawl.get('h1', '') or ''
    meta = crawl.get('meta_description', '') or ''
    word_count = crawl.get('word_count', 0) or 0  # ONLY source of word count

    # Link depth
    ld = query_url(cur, "SELECT * FROM internal_link_depth WHERE audit_id = ? AND url = ?", audit_id, page_url)
    links_in = ld.get('internal_links_in', 0) if ld else 0
    depth = ld.get('clicks_from_home', 0) if ld else 0
    
    # PageRank row for DB ID
    pagerank_row = query_url(cur, "SELECT * FROM pagerank_scores WHERE audit_id = ? AND url = ?", audit_id, page_url)

    # Schema
    schema = query_url(cur, "SELECT * FROM schema_validation WHERE audit_id = ? AND url = ?", audit_id, page_url)
    schema_types = schema.get('schema_type', 'None') if schema else 'None'

    # QRG
    qrg = query_url(cur, "SELECT * FROM qrg_scores WHERE audit_id = ? AND url = ?", audit_id, page_url)
    qrg_score = qrg.get('total_score', 0) if qrg else 0
    qrg_rating = qrg.get('pq_rating', 'Unknown') if qrg else 'Unknown'

    # Disposition
    disp = query_url(cur, "SELECT * FROM content_dispositions WHERE audit_id = ? AND url = ?", audit_id, page_url)
    disposition = (disp.get('disposition', 'N/A') if disp else 'N/A').upper()
    disp_reason = disp.get('disposition_reason', '') if disp else ''

    # Content rewrites
    rewrites = query_url_all(cur, "SELECT * FROM content_rewrites WHERE audit_id = ? AND page_url = ?",
                             audit_id, page_url)
    # Also try campaign_id
    if not rewrites:
        rewrites = query_url_all(cur, "SELECT * FROM content_rewrites WHERE campaign_id = ? AND page_url = ?",
                                 campaign_id, page_url)
    rewrites = _future_state_rewrites(audit_id, page_url, rewrites)
    semantic_brief = query_url(cur, "SELECT * FROM semantic_rewrite_briefs WHERE audit_id = ? AND page_url = ?",
                               audit_id, page_url)
    _assert_semantic_render_contract(page_url, semantic_brief, ia_by_family, crawl)

    # Keyword map
    selected_keyword_target = _selected_page_keyword_target(cur, audit_id, page_url)
    # Primary: by audit_id. Secondary: by campaign_id (fallback for unscoped rows).
    # Always merge both sources so we don't miss keywords.
    kw_map_audit = query_url_all(cur, "SELECT * FROM keyword_page_map WHERE audit_id = ? AND target_url = ?",
                           audit_id, page_url)
    kw_map_campaign = []
    for v in url_variants(page_url):
        cur.execute("SELECT * FROM keyword_page_map WHERE campaign_id = ? AND target_url = ?",
                    (campaign_id, v))
        kw_map_campaign.extend([dict(r) for r in cur.fetchall()])
    # Merge, dedup by id
    seen_ids = set()
    kw_map = []
    for row in (kw_map_audit + kw_map_campaign):
        rid = row.get('id')
        if rid is not None and rid not in seen_ids:
            seen_ids.add(rid)
            kw_map.append(row)

    # ═══════════════════════════════════════════════════════
    # SECTION 0: PAGE HEADER (no pipe tables)
    # ═══════════════════════════════════════════════════════
    L.append(f"## {path}")
    L.append("")
    L.append(f"URL: {page_url}")
    L.append(f"Title: {title} ({len(title)} chars)")
    L.append(f"H1: {h1}")
    L.append(f"Meta: {meta[:120]}{'...' if len(meta) > 120 else ''} ({len(meta)} chars)")
    L.append(f"Word Count: {word_count:,} | PageRank: {pagerank:.6f} (rank #{page_rank_num}/{total_pages}) | Links In: {links_in} | Depth: {depth} click{'s' if depth != 1 else ''}")
    L.append(f"Schema: {schema_types} | QRG: {qrg_score}/100 ({qrg_rating})")
    header_disp = 'Substantial rewrite recommended' if disposition == 'REWRITE' else disposition.title() if disposition not in ('N/A', 'UNKNOWN') else disposition
    clean_header_reason = ''
    if disp_reason:
        clean_header_reason = sanitize_content(disp_reason).replace('Major content overhaul needed', 'This page needs substantial content improvement')
    L.append(f"Content Disposition: {header_disp}" + (f' - "{clean_header_reason}"' if clean_header_reason else ''))
    L.append("")

    # ═══════════════════════════════════════════════════════
    # SECTION 1: KEYWORD TARGET
    # ═══════════════════════════════════════════════════════
    L.append("### Section 1: Keyword Target")
    L.append("")
    if selected_keyword_target:
        primary_kw = selected_keyword_target.get('primary_keyword_target') or 'N/A'
        L.append(f"- **Primary Keyword:** \"{primary_kw}\"")
        if selected_keyword_target.get('preferred_h1_phrase'):
            L.append(f"- **Preferred H1 Phrase:** \"{selected_keyword_target.get('preferred_h1_phrase')}\"")
        if selected_keyword_target.get('preferred_title_phrase'):
            L.append(f"- **Preferred Title Phrase:** \"{selected_keyword_target.get('preferred_title_phrase')}\"")

        signals = _load_keyword_target_signals(selected_keyword_target)
        top_candidates = signals.get('top_candidates') if isinstance(signals, dict) else []
        if isinstance(top_candidates, list) and top_candidates:
            top = top_candidates[0] if isinstance(top_candidates[0], dict) else {}
            if top:
                metric_bits = []
                if top.get('aa_best_google_rank'):
                    metric_bits.append(f"Google rank {top.get('aa_best_google_rank')} (Agency Analytics)")
                if top.get('gsc_best_position'):
                    metric_bits.append(f"GSC position {round(float(top.get('gsc_best_position')), 1)}")
                if top.get('gsc_clicks') is not None or top.get('gsc_impressions') is not None:
                    metric_bits.append(f"{int(top.get('gsc_clicks') or 0)} clicks | {int(top.get('gsc_impressions') or 0)} impressions")
                if metric_bits:
                    L.append(f"- **Evidence:** {'; '.join(metric_bits)}")
            secondary_candidates = [
                item.get('phrase') for item in top_candidates[1:4]
                if isinstance(item, dict) and item.get('phrase')
            ]
            if secondary_candidates:
                L.append(f"- **Secondary Keywords:** {', '.join(f'\"{s}\"' for s in secondary_candidates)}")
        elif selected_keyword_target.get('secondary_keywords_json'):
            try:
                secondary_candidates = json.loads(selected_keyword_target.get('secondary_keywords_json') or '[]')
            except Exception:
                secondary_candidates = []
            if secondary_candidates:
                L.append(f"- **Secondary Keywords:** {', '.join(f'\"{s}\"' for s in secondary_candidates[:3])}")

        reason = selected_keyword_target.get('selection_reason') or 'Selected by page_keyword_target_selector from AA/GSC page evidence.'
        L.append(f"- **Selection Reason:** {reason}")
        L.append("- **Cannibalization:** See SW-2")
        L.append(f"DB ID (page_keyword_targets): {selected_keyword_target.get('id', 'N/A')}")
    elif kw_map:
        primary = kw_map[0]
        primary_kw = primary.get('keyword_phrase', 'N/A')
        L.append(f"- **Primary Keyword:** \"{primary_kw}\"")

        # Ranking from AA rankings table via keyword_id
        kw_id = primary.get('keyword_id')
        if kw_id:
            cur.execute("""SELECT google_rank FROM rankings
                           WHERE audit_id = ? AND keyword_id = ?
                           ORDER BY date DESC LIMIT 1""", (audit_id, kw_id))
            rr = cur.fetchone()
            if rr and rr[0] is not None:
                L.append(f"- **Current Ranking:** #{rr[0]} (Agency Analytics)")

        # GSC query fallback/validation
        gsc = query_url_all(cur,
            "SELECT rowid AS id, query, clicks, impressions, position FROM gsc_keywords WHERE campaign_id = ? AND url = ? ORDER BY impressions DESC LIMIT 1",
            campaign_id, page_url)
        if gsc:
            g = gsc[0]
            L.append(f"- **GSC Position:** {round(g.get('position', 0), 1)} (\"{g.get('query','')}\" | {g.get('clicks',0)} clicks | {g.get('impressions',0)} impressions)")

        secondaries = [k.get('keyword_phrase', '') for k in kw_map[1:4] if k.get('keyword_phrase')]
        if secondaries:
            L.append(f"- **Secondary Keywords:** {', '.join(f'\"{s}\"' for s in secondaries)}")
        cannibal = [k for k in kw_map if k.get('cannibalization')]
        if cannibal:
            for c in cannibal:
                L.append(f"- **Cannibalization:** Warning - competing with {c.get('ranking_url', '?')} for \"{c.get('keyword_phrase', '')}\" - see SW-2")
        else:
            L.append("- **Cannibalization:** None")

        # DB ID for keyword_page_map
        L.append(f"DB ID (keyword_page_map): {kw_map[0].get('id', 'N/A')}")
    else:
        # Fallback: derive target keyword from GSC for this URL
        gsc = query_url_all(cur,
            "SELECT rowid AS id, query, clicks, impressions, position FROM gsc_keywords WHERE campaign_id = ? AND url = ? ORDER BY impressions DESC LIMIT 4",
            campaign_id, page_url)
        if gsc:
            top = gsc[0]
            L.append(f"- **Primary Keyword:** \"{top.get('query','N/A')}\"")
            L.append(f"- **GSC Position:** {round(top.get('position', 0), 1)} ({top.get('clicks',0)} clicks | {top.get('impressions',0)} impressions)")
            sec = [x.get('query','') for x in gsc[1:4] if x.get('query')]
            if sec:
                L.append(f"- **Secondary Keywords (GSC):** {', '.join(f'\"{s}\"' for s in sec)}")
            L.append("- **Cannibalization:** See SW-2")
            L.append("*Source: GSC query data*")
            L.append(f"DB ID (gsc_keywords): {top.get('id', 'N/A')}")
        else:
            L.append("- **Primary Keyword:** No tracked keywords or GSC data for this URL")
            L.append("DB ID (keyword_page_map): no-row")
    L.append("")

    # ═══════════════════════════════════════════════════════
    # SECTION 2: ENTITY ANALYSIS
    # ═══════════════════════════════════════════════════════
    L.append("### Section 2: Entity Analysis")
    L.append("")
    entities = query_url_all(cur, "SELECT * FROM page_entities WHERE audit_id = ? AND page_url = ?",
                             audit_id, page_url)
    entity_gaps = query_url_all(cur, "SELECT * FROM entity_gaps WHERE audit_id = ? AND page_url = ?",
                                audit_id, page_url)
    entity_guidance = query_url(cur, "SELECT * FROM page_entity_guidance WHERE audit_id = ? AND page_url = ?",
                                audit_id, page_url)

    if entity_guidance:
        primary_entities = load_json_container(entity_guidance.get('primary_entities_json'))
        supporting_entities = load_json_container(entity_guidance.get('supporting_entities_json'))
        excluded_entities = load_json_container(entity_guidance.get('excluded_entities_json'))
        approved_verbs = load_json_container(entity_guidance.get('approved_verbs_json'))
        recommended_h2s = load_json_container(entity_guidance.get('recommended_h2_themes_json'))
        L.append("**Entity Direction:**")
        if isinstance(primary_entities, list) and primary_entities:
            L.append(f"- Primary entities: {', '.join(_display_entity_list(primary_entities, 5))}")
        if isinstance(supporting_entities, list) and supporting_entities:
            L.append(f"- Supporting entities: {', '.join(_display_entity_list(supporting_entities, 6))}")
        if isinstance(excluded_entities, list) and excluded_entities:
            L.append(f"- Avoid/downweight: {', '.join(_display_entity_list(excluded_entities, 5))}")
        if isinstance(approved_verbs, list) and approved_verbs:
            L.append(f"- Approved verbs: {', '.join(_display_entity_list(approved_verbs, 6))}")
        if isinstance(recommended_h2s, list) and recommended_h2s:
            L.append(f"- Recommended H2 themes: {', '.join(_display_entity_list(recommended_h2s, 5))}")
        rewrite_focus = sanitize_content(entity_guidance.get('rewrite_focus', '')[:260])
        if rewrite_focus:
            L.append(f"- Rewrite focus: {rewrite_focus}")
        L.append(f"DB ID (page_entity_guidance): {entity_guidance.get('id', 'N/A')}")
        L.append("")

    if semantic_brief:
        L.append("**Semantic Brief Direction (default source for Sections 4-8 when present):**")
        primary_entity = sanitize_content(semantic_brief.get('primary_entity', '') or '')
        page_role = sanitize_content(semantic_brief.get('page_role', '') or '')
        page_archetype = sanitize_content(semantic_brief.get('page_archetype', '') or '')
        differentiator = sanitize_content(semantic_brief.get('differentiator', '') or '')
        if primary_entity:
            L.append(f"- Primary entity: {primary_entity}")
        role_bits = [bit for bit in [page_role, page_archetype] if bit]
        if role_bits:
            L.append(f"- Page role: {' | '.join(role_bits)}")
        if differentiator:
            L.append(f"- Differentiator: {differentiator}")
        opening_triple = _format_semantic_triple_desc(semantic_brief.get('opening_brand_triple_json', '') or '')
        if opening_triple:
            L.append(f"- Opening brand triple: {opening_triple}")
        planned_preview = _format_semantic_triple_desc(semantic_brief.get('planned_triples_json', '') or '')
        if planned_preview:
            L.append(f"- Planned triples: {planned_preview}")
        header_targets = _semantic_brief_h2_targets(semantic_brief)
        if header_targets:
            L.append(f"- Casey-style H2 targets: {', '.join(header_targets[:5])}")
        L.append(f"DB ID (semantic_rewrite_briefs): {semantic_brief.get('id', 'N/A')}")
        L.append("")

    if entities:
        # Dedup entities by name (keep highest salience)
        ent_seen = {}
        for e in entities:
            name = e.get('entity_name', '').lower()
            if name not in ent_seen or (e.get('relevance_pct', 0) or 0) > (ent_seen[name].get('relevance_pct', 0) or 0):
                ent_seen[name] = e
        entities = sorted(ent_seen.values(), key=lambda e: e.get('relevance_pct', 0) or 0, reverse=True)
        L.append("**Entities Found (top 10 by salience):**")
        for e in entities[:10]:
            rel = e.get('relevance_pct', 0) or 0
            L.append(f"- {e.get('entity_name', '?')} ({e.get('entity_type', '?')}) - {rel:.1%} salience, {e.get('mention_count', 0)} mentions")
        L.append("")

    if entity_gaps:
        L.append("**Missing Entities:**")
        for eg in entity_gaps[:8]:
            L.append(f"- **{eg.get('entity_name', '?')}** ({eg.get('entity_type', '?')}) - competitors avg {eg.get('competitor_avg_count', 0):.1f} mentions")
            if eg.get('related_words'):
                L.append(f"  - Related: {eg['related_words'][:100]}")
        if len(entity_gaps) > 8:
            last_id = entity_gaps[7].get('id') if len(entity_gaps) >= 8 else None
            L.append(f"  {_truncation_prompt(audit_id, domain, 'missing entity rows', 8, len(entity_gaps), last_id)}")
        L.append("")
    elif not entities:
        L.append("Entity data: NOT RUN for this page")
        L.append("")
    
    # DB ID for Section 2
    if entities:
        L.append(f"DB ID (page_entities): {entities[0].get('id', 'N/A')}")
    elif not entity_guidance:
        L.append("Entity guidance: NOT RUN for this page")
    L.append("")

    # ═══════════════════════════════════════════════════════
    # SECTION 2B: SEMANTIC TRIPLES
    # ═══════════════════════════════════════════════════════
    L.append("### Section 2B: Semantic Relationship Check")
    L.append("")
    triples_present = query_url_all(cur,
        "SELECT * FROM semantic_triples WHERE audit_id = ? AND url = ? AND status = 'present'",
        audit_id, page_url)
    triples_missing = query_url_all(cur,
        "SELECT * FROM semantic_triples WHERE audit_id = ? AND url = ? AND status = 'missing'",
        audit_id, page_url)

    if triples_present:
        L.append("**Diagnostic relationships found (top 5):**")
        for t in triples_present[:5]:
            src = t.get('source', 'body')
            L.append(f"- [{src}] {t.get('triple_subject', '?')} -> {t.get('triple_predicate', '?')} -> {t.get('triple_object', '?')}")
        if len(triples_present) > 5:
            L.append(f"- Showing 5 of {len(triples_present)} diagnostic relationships. Remaining rows stay in `semantic_triples`.")
        L.append("")

    # Semantic triple implementation — three sources, in priority order:
    # 1. implementation_actions with semantic_triple_add family (preferred)
    # 2. content_rewrites with element_type triple_fix/semantic_triple (legacy AI-generated)
    # 3. Fallback template from semantic_triples table missing rows
    ia_opening = ia_by_family.get('opening_paragraph_rewrite', [])
    content_plan = _parse_content_update_plan(ia_by_family)
    plan_semantic_items = []
    if content_plan:
        plan_semantic_items = [
            item for item in (content_plan.get('payload', {}).get('support_items') or [])
            if item.get('kind') == 'semantic_triple'
        ]
    if plan_semantic_items:
        plan_row = content_plan.get('row', {}) if isinstance(content_plan, dict) else {}
        L.append("**Semantic Triple Implementation Routing:**")
        L.append(f"- {len(plan_semantic_items)} semantic-triple implementation item(s) are being folded into Section 8 as one comprehensive content implementation plan.")
        L.append("- **Action required here:** none. Do not make separate edits from Section 2B; use Section 8 so content changes do not overlap.")
        L.append("")
        _append_semantic_routing_table(L, plan_semantic_items, id_label='implementation_actions', section8_label='Section 8')
        L.append("")
    else:
        ia_triples = [
            ia for ia in ia_by_family.get('semantic_triple_add', [])
            if not _semantic_triple_conflicts_with_opening(ia, ia_opening)
        ]
        triple_fix_rw = [r for r in rewrites if (r.get('element_type', '') or '').lower() in ('triple_fix', 'semantic_triple')]

        # Only show semantic triple actions that have real implementation text
        # (find/replace pairs or concrete suggested_text), not WHAT/WHY/HOW blobs
        ia_triples_ready = []
        for ia in ia_triples:
            if ia.get('find_text') and ia.get('replace_text'):
                ia_triples_ready.append(ia)
            elif ia.get('suggested_text'):
                sug = (ia['suggested_text'] or '').strip().upper()
                # Skip diagnostic blobs
                if not sug.startswith('WHAT:') and not sug.startswith('WHY:'):
                    ia_triples_ready.append(ia)

        if ia_triples_ready:
            L.append("**Semantic Triple Implementation Routing:**")
            L.append(f"- {len(ia_triples_ready)} semantic-triple implementation item(s) are being folded into Section 8 as one comprehensive content implementation plan.")
            L.append("- **Action required here:** none. Do not make separate edits from Section 2B; use Section 8 so content changes do not overlap.")
            L.append("")
            _append_semantic_routing_table(L, ia_triples_ready, id_label='implementation_actions', section8_label='Section 8')
            L.append("")
        elif ia_triples:
            L.append(f"_Semantic triple actions identified ({len(ia_triples)}) but none have concrete implementation text yet. See backlog sheet._")
            L.append("")
        elif triples_missing:
            fallback_semantic_items = _fallback_semantic_items_from_missing(triples_missing, crawl)
            if fallback_semantic_items:
                L.append("**Semantic Triple Implementation Routing:**")
                L.append(f"- {len(fallback_semantic_items)} missing semantic triple(s) are being forced into Section 8 as implementation-ready content support.")
                L.append("- **Action required here:** none. Do not make separate edits from Section 2B; use Section 8 so content changes do not overlap.")
                L.append("")
                _append_semantic_routing_table(L, fallback_semantic_items, id_label='semantic_triples', section8_label='Section 8')
                L.append("")
            else:
                L.append("**Triples Missing (with implementation text):**")
                if triple_fix_rw:
                    for tf in triple_fix_rw[:5]:
                        find_text = sanitize_content((tf.get('find_text') or tf.get('current_content') or '')[:260])
                        repl_text = sanitize_content((tf.get('replace_text') or tf.get('suggested_content') or '')[:360])
                        if find_text:
                            L.append(f"- **FIND:** \"{find_text}\"")
                        if repl_text and find_text:
                            L.append(f"  **REPLACE WITH:** \"{repl_text}\"")
                        elif repl_text:
                            L.append(f"  **ADD THIS SENTENCE:** \"{repl_text}\"")
                        if tf.get('placement'):
                            L.append(f"  Placement: {sanitize_content(tf.get('placement',''))}")
                        elif repl_text:
                            L.append("  Placement: Add this into the most relevant existing body paragraph, not the hero headline, nav, footer, or CTA block.")
                        triple_why = _normalize_reason_why(tf.get('reasoning', '')[:180])
                        if triple_why:
                            L.append(f"  Triple: {triple_why}")
                        L.append(f"  DB ID (content_rewrites): {tf.get('id', '')}")
                    if len(triple_fix_rw) > 5:
                        last_id = triple_fix_rw[4].get('id') if len(triple_fix_rw) >= 5 else None
                        L.append(f"  Showing 5 of {len(triple_fix_rw)} fixes. {_truncation_prompt(audit_id, domain, 'semantic triple fixes', 5, len(triple_fix_rw), last_id)}")
                else:
                    for t in triples_missing[:5]:
                        subj = sanitize_content(t.get('triple_subject', '?'))
                        pred = sanitize_content(t.get('triple_predicate', '?'))
                        obj = sanitize_content(t.get('triple_object', '?'))
                        L.append(f"- **Missing triple:** {subj} -> {pred} -> {obj}")
                        L.append(f"  ADD THIS SENTENCE: \"{subj} {pred} {obj}.\"")
                        L.append(f"  Placement: {_infer_triple_where(crawl, subj, pred, obj)}")
                        L.append(f"  DB ID (semantic_triples): {t.get('id', '')}")
                L.append("")
        elif not triples_present:
            L.append("Semantic triples: NOT RUN for this page")
            L.append("")

    # ═══════════════════════════════════════════════════════
    # SECTION 3: CRITICAL ISSUES
    # ═══════════════════════════════════════════════════════
    criticals = []

    # URL inspection (aggregate all URL variants to avoid false negatives)
    url_insp_rows = []
    for v in url_variants(page_url):
        cur.execute("SELECT * FROM url_inspections WHERE url = ? AND (campaign_id = ? OR audit_id = ?)",
                    (v, str(campaign_id), audit_id))
        for rr in cur.fetchall():
            url_insp_rows.append(dict(rr))

    url_insp = url_insp_rows[0] if url_insp_rows else None
    # SITEMAP truth source (preferred over URL inspection flags)
    sitemap_missing = None
    cur.execute("SELECT sitemap_found, important_crawled_not_in_sitemap FROM sitemap_analysis WHERE (campaign_id = ? OR audit_id = ?) ORDER BY id DESC LIMIT 1",
                (campaign_id, audit_id))
    sm_row = cur.fetchone()
    if sm_row:
        sm = dict(sm_row)
        missing_list = []
        try:
            missing_list = json.loads(sm.get('important_crawled_not_in_sitemap') or '[]')
        except Exception:
            missing_list = []
        pnorm = normalize_url(page_url).rstrip('/')
        missing_norm = {normalize_url(u).rstrip('/') for u in missing_list}
        if sm.get('sitemap_found'):
            sitemap_missing = pnorm in missing_norm

    if url_insp_rows:
        cov_values = [(r.get('coverage_state', '') or '').lower() for r in url_insp_rows]
        if any(('not indexed' in c or 'unknown' in c) for c in cov_values):
            criticals.append(f"PAGE NOT INDEXED - Coverage: {url_insp.get('coverage_state', 'unknown')}")

        def _is_no(v):
            s = str(v).strip().lower()
            return s in ('0', 'false', 'no', 'n')

        in_sitemap_vals = [r.get('in_sitemap') for r in url_insp_rows]
        # Only flag if BOTH sources agree it's missing.
        if in_sitemap_vals and all(_is_no(v) for v in in_sitemap_vals if v is not None) and sitemap_missing is True:
            criticals.append("NOT IN SITEMAP")
    if crawl.get('status_code', 200) != 200:
        criticals.append(f"NON-200 STATUS: {crawl.get('status_code')}")

    if criticals:
        L.append("### Section 3: Critical Issues")
        L.append("")
        for i, c in enumerate(criticals, 1):
            tid = task_fn('CRITICAL', f"{c} - {path}", 3)
            L.append(f"{i}. **{tid}:** {c} - IMMEDIATE FIX REQUIRED")
        L.append("")

    # ═══════════════════════════════════════════════════════
    # SECTION 4: TITLE TAG
    # ═══════════════════════════════════════════════════════
    current_title_display = sanitize_content(title)
    L.append("### Section 4: Title Tag")
    L.append("")
    L.append(f"- CURRENT: {current_title_display} ({len(current_title_display)} chars)")
    ia_title = ia_by_family.get('title_rewrite', [])
    title_rw = [r for r in rewrites if (r.get('element_type', '') or '').lower() in ('title', 'title_tag')]
    title_recs = [r for r in page_recs if r.get('category', '') == 'title_tag']
    if ia_title and ia_title[0].get('suggested_text'):
        ia = ia_title[0]
        suggested = sanitize_content(ia['suggested_text'])
        if _is_verified_live_action(ia):
            _render_verified_live_action(L, ia, 'Title tag')
        elif _is_noop_rewrite(current_title_display, suggested):
            L.append("- No change recommended. Current title tag is acceptable as-is and does not need implementation.")
        else:
            L.append(f"- AFTER: {suggested} ({len(suggested)} chars)")
            why = _normalize_reason_why(ia.get('reason_why', ''))
            if why:
                L.append(f"- WHY: {why}")
            if ia.get('find_text') and ia.get('replace_text'):
                L.append(f"- FIND: \"{sanitize_content(ia['find_text'])}\"")
                L.append(f"- REPLACE WITH: \"{sanitize_content(ia['replace_text'])}\"")
            prio = (ia.get('priority', 'medium') or 'medium').upper()
            tid = task_fn(prio, f"Update title tag - {path}", 4)
            L.append(f"- Task: {tid} | DB ID (implementation_actions): {ia.get('id', '')}")
    elif title_rw:
        suggested = sanitize_content(title_rw[0].get('suggested_content', ''))
        if _is_noop_rewrite(current_title_display, suggested):
            L.append("- No change recommended. Current title tag is acceptable as-is and does not need implementation.")
        else:
            L.append(f"- SUGGESTED: {suggested} ({len(suggested)} chars)")
            L.append(f"- WHY: {_normalize_reason_why(title_rw[0].get('reasoning', ''))}")
            tid = task_fn('MEDIUM', f"Update title tag - {path}", 4)
            L.append(f"- Task: {tid} | DB ID (content_rewrites): {title_rw[0].get('id', '')}")
    elif title_recs:
        tr = title_recs[0]
        repl = sanitize_content(tr.get('replace_text', '') or '')
        if not repl:
            repl = sanitize_content(_fallback_title_suggestion(page_url, title, h1, meta, brand))
        if repl and _is_noop_rewrite(current_title_display, repl):
            L.append("- No change recommended. Current title tag is acceptable as-is and does not need implementation.")
        else:
            if repl:
                L.append(f"- SUGGESTED: {repl} ({len(repl)} chars)")
            L.append(f"- WHY: {sanitize_title(tr.get('title', ''))}")
            tid = task_fn('MEDIUM', f"Update title tag - {path}", 4)
            L.append(f"- Task: {tid} | DB ID (recommendations): {tr.get('id', '')}")
    else:
        L.append("- STATUS: No changes needed")
    L.append("")

    # ═══════════════════════════════════════════════════════
    # SECTION 5: META DESCRIPTION
    # ═══════════════════════════════════════════════════════
    current_meta_display = sanitize_content(meta)
    L.append("### Section 5: Meta Description")
    L.append("")
    L.append(f"- CURRENT: {current_meta_display} ({len(current_meta_display)} chars)")
    ia_meta = ia_by_family.get('meta_rewrite', [])
    meta_rw = [r for r in rewrites if (r.get('element_type', '') or '').lower() in ('meta', 'meta_description')]
    meta_recs = [r for r in page_recs if r.get('category', '') == 'meta_description']
    if ia_meta and ia_meta[0].get('suggested_text'):
        ia = ia_meta[0]
        suggested = sanitize_content(ia['suggested_text'])
        if _is_verified_live_action(ia):
            _render_verified_live_action(L, ia, 'Meta description')
        elif _is_noop_rewrite(current_meta_display, suggested):
            L.append("- No change recommended. Current meta description is acceptable as-is and does not need implementation.")
        else:
            L.append(f"- AFTER: {suggested} ({len(suggested)} chars)")
            why = _normalize_reason_why(ia.get('reason_why', ''))
            if why:
                L.append(f"- WHY: {why}")
            if ia.get('find_text') and ia.get('replace_text'):
                L.append(f"- FIND: \"{sanitize_content(ia['find_text'])}\"")
                L.append(f"- REPLACE WITH: \"{sanitize_content(ia['replace_text'])}\"")
            prio = (ia.get('priority', 'medium') or 'medium').upper()
            tid = task_fn(prio, f"Update meta description - {path}", 5)
            L.append(f"- Task: {tid} | DB ID (implementation_actions): {ia.get('id', '')}")
    elif meta_rw:
        suggested = sanitize_content(meta_rw[0].get('suggested_content', ''))
        if _is_noop_rewrite(current_meta_display, suggested):
            L.append("- No change recommended. Current meta description is acceptable as-is and does not need implementation.")
        else:
            L.append(f"- SUGGESTED: {suggested} ({len(suggested)} chars)")
            L.append(f"- WHY: {_normalize_reason_why(meta_rw[0].get('reasoning', ''))}")
            tid = task_fn('MEDIUM', f"Update meta description - {path}", 5)
            L.append(f"- Task: {tid} | DB ID (content_rewrites): {meta_rw[0].get('id', '')}")
    elif meta_recs:
        mr = meta_recs[0]
        repl = sanitize_content(mr.get('replace_text', '') or '')
        if not repl:
            repl = sanitize_content(_fallback_meta_suggestion(page_url, title, h1, meta, brand))
        if repl and _is_noop_rewrite(current_meta_display, repl):
            L.append("- No change recommended. Current meta description is acceptable as-is and does not need implementation.")
        else:
            if repl:
                L.append(f"- SUGGESTED: {repl} ({len(repl)} chars)")
            L.append(f"- WHY: {sanitize_title(mr.get('title', ''))}")
            tid = task_fn('MEDIUM', f"Update meta description - {path}", 5)
            L.append(f"- Task: {tid} | DB ID (recommendations): {mr.get('id', '')}")
    else:
        L.append("- STATUS: No changes needed")
    L.append("")

    # ═══════════════════════════════════════════════════════
    # SECTION 6: H1
    # ═══════════════════════════════════════════════════════
    current_h1_display = sanitize_content(h1)
    L.append("### Section 6: H1")
    L.append("")
    L.append(f"- CURRENT: {current_h1_display} ({len(current_h1_display)} chars)")
    h1_matrix_after = ''
    h1_matrix_source = ''
    h1_matrix_why = ''
    ia_h1 = ia_by_family.get('h1_rewrite', [])
    h1_rw = [r for r in rewrites if (r.get('element_type', '') or '').lower() == 'h1']
    h1_recs = [r for r in page_recs if r.get('category', '') == 'h1_optimization']
    if ia_h1 and ia_h1[0].get('suggested_text'):
        ia = ia_h1[0]
        suggested = remove_brand_from_h1(sanitize_content(ia['suggested_text']), brand)
        if _is_verified_live_action(ia):
            h1_matrix_after = suggested
            h1_matrix_source = f"implementation_actions:{ia.get('id', '')}:verified_live"
            h1_matrix_why = _normalize_reason_why(ia.get('reason_why', '')) or 'Verified live implementation already matches the approved H1 recommendation.'
            _render_verified_live_action(L, ia, 'H1')
        elif _is_noop_rewrite(current_h1_display, suggested):
            L.append("- No change recommended. Current H1 is acceptable as-is and does not need implementation.")
        else:
            h1_matrix_after = suggested
            h1_matrix_source = f"implementation_actions:{ia.get('id', '')}"
            h1_matrix_why = _normalize_reason_why(ia.get('reason_why', ''))
            L.append(f"- AFTER: {suggested} ({len(suggested)} chars)")
            why = h1_matrix_why
            if why:
                L.append(f"- WHY: {why}")
            if ia.get('find_text') and ia.get('replace_text'):
                L.append(f"- FIND: \"{sanitize_content(ia['find_text'])}\"")
                L.append(f"- REPLACE WITH: \"{remove_brand_from_h1(sanitize_content(ia['replace_text']), brand)}\"")
            prio = (ia.get('priority', 'medium') or 'medium').upper()
            tid = task_fn(prio, f"Update H1 - {path}", 6)
            L.append(f"- Task: {tid} | DB ID (implementation_actions): {ia.get('id', '')}")
    elif h1_rw:
        suggested = remove_brand_from_h1(sanitize_content(h1_rw[0].get('suggested_content', '')), brand)
        if _is_noop_rewrite(current_h1_display, suggested):
            L.append("- No change recommended. Current H1 is acceptable as-is and does not need implementation.")
        else:
            h1_matrix_after = suggested
            h1_matrix_source = f"content_rewrites:{h1_rw[0].get('id', '')}"
            h1_matrix_why = _normalize_reason_why(h1_rw[0].get('reasoning', ''))
            L.append(f"- SUGGESTED: {suggested} ({len(suggested)} chars)")
            L.append(f"- WHY: {h1_matrix_why}")
            tid = task_fn('MEDIUM', f"Update H1 - {path}", 6)
            L.append(f"- Task: {tid} | DB ID (content_rewrites): {h1_rw[0].get('id', '')}")
    elif h1_recs:
        hr = h1_recs[0]
        repl = hr.get('replace_text', '') or ''
        if repl:
            repl = remove_brand_from_h1(sanitize_content(repl), brand)
        if repl and _is_noop_rewrite(current_h1_display, repl):
            L.append("- No change recommended. Current H1 is acceptable as-is and does not need implementation.")
        else:
            if repl:
                h1_matrix_after = repl
                h1_matrix_source = f"recommendations:{hr.get('id', '')}"
                h1_matrix_why = sanitize_title(hr.get('title', ''))
                L.append(f"- SUGGESTED: {repl} ({len(repl)} chars)")
            L.append(f"- WHY: {sanitize_title(hr.get('title', ''))}")
            tid = task_fn('MEDIUM', f"Update H1 - {path}", 6)
            L.append(f"- Task: {tid} | DB ID (recommendations): {hr.get('id', '')}")
    else:
        fallback_h1, fallback_why = _fallback_h1_from_title_signal(ia_by_family, rewrites, page_recs, current_h1_display, brand)
        if fallback_h1:
            h1_matrix_after = fallback_h1
            h1_matrix_source = 'fallback:title-signal'
            h1_matrix_why = fallback_why
            L.append(f"- AFTER: {fallback_h1} ({len(fallback_h1)} chars)")
            L.append(f"- WHY: {fallback_why}")
            tid = task_fn('MEDIUM', f"Update H1 - {path}", 6)
            L.append(f"- Task: {tid}")
        else:
            L.append("- STATUS: No changes needed")
    L.append("")

    # ═══════════════════════════════════════════════════════
    # SECTION 7: H2 STRUCTURE
    # ═══════════════════════════════════════════════════════
    L.append("### Section 7: H2 Structure")
    L.append("")
    h2_rw = [r for r in rewrites if (r.get('element_type', '') or '').lower() == 'h2']
    current_h2s = crawl.get('h2s', '') or ''
    crawl_id = crawl.get('id', '')

    heading_inventory = _extract_heading_inventory(crawl)
    semantic_heading_targets = _heading_targets_from_semantic_sources(
        semantic_brief,
        entity_guidance,
        triples_missing,
        kw_map,
    )
    heading_suggestions = _heading_review_suggestions(heading_inventory, semantic_heading_targets)
    page_body_text = _strip_html_text(crawl.get('raw_html') or crawl.get('body_text') or crawl.get('text') or '')
    demote_gate = _v53_heading_demote_gate(heading_inventory, page_url, current_h1_display)
    demote_h2_keys = set(demote_gate.get('example_keys', set())) if demote_gate else set()
    h36_eval = _h36_evaluate_heading_inventory(heading_inventory, page_url, current_h1_display)
    demote_h2_keys.update(h36_eval.get('demote_h2_keys', set()))

    if heading_inventory:
        L.append("**Full Heading Inventory (H1-H6 from crawl):**")
        for i, item in enumerate(heading_inventory, 1):
            L.append(f"- {i}. H{item['level']}: {item['text']}")
        L.append(f"DB ID (crawl_pages): {crawl_id}")
        L.append("")
    else:
        L.append("**Full Heading Inventory (H1-H6 from crawl):** NOT FOUND")
        L.append(f"DB ID (crawl_pages): {crawl_id}")
        L.append("")

    if heading_suggestions:
        L.append("**Header Review Suggestions:**")
        for suggestion in heading_suggestions:
            L.append(f"- {suggestion}")
        L.append("")

    if demote_gate:
        L.append("**Heading Tag Misuse Gate:**")
        L.append(f"- ACTION: {demote_gate['decision']}")
        L.append(f"- WHY: {demote_gate['why']}")
        if demote_gate.get('examples'):
            L.append("- Review these H2 tags for demotion/removal: " + "; ".join(f'\"{x}\"' for x in demote_gate['examples']))
        counts = demote_gate.get('counts') or {}
        if counts:
            L.append(f"- COUNTS: {counts.get('non_structural_h2s', 0)} non-structural of {counts.get('total_h2s', 0)} H2s ({counts.get('non_structural_ratio', 0)} ratio)")
        L.append("")

    if h36_eval.get('guarded_h2s'):
        L.append("**H3-H6 Child-Heading Guard:**")
        L.append("_Lower headings were evaluated against the future-state H2 map, not blindly against broken/template parent headings._")
        for guarded in h36_eval.get('guarded_h2s', [])[:5]:
            L.append(f"- H2: \"{guarded.get('h2', '')}\" → {guarded.get('action', '')}")
            L.append(f"  - WHY: {guarded.get('why', '')}")
            if guarded.get('strong_children'):
                L.append("  - CHILD EXAMPLES: " + "; ".join(f'\"{x}\"' for x in guarded.get('strong_children', [])[:6]))
        L.append("")

    parsed_h2s = []
    if current_h2s:
        try:
            parsed_h2s = json.loads(current_h2s) if current_h2s.startswith('[') else [h.strip() for h in current_h2s.split(',')]
        except:
            parsed_h2s = [h.strip() for h in current_h2s.split(',') if h.strip()]
    
    display_h2s = _filter_template_h2_strings(parsed_h2s)

    if display_h2s:
        L.append("**Current Editable H2s (template/global headings filtered):**")
        for i, h2 in enumerate(display_h2s[:20], 1):
            if isinstance(h2, str):
                L.append(f"- H2 {i}: {h2}")
        L.append(f"DB ID (crawl_pages): {crawl_id}")
        L.append("")

    ia_h2 = ia_by_family.get('h2_rewrite', [])
    ia_h2_verified_live = [ia for ia in ia_h2 if _is_verified_live_action(ia)]
    # Only show H2 rewrites that have real BEFORE + AFTER text AND actually change something
    ia_h2_ready = []
    h2_rewrite_lookup = {}
    for ia in ia_h2:
        if _is_verified_live_action(ia):
            continue
        after = (ia.get('suggested_text') or ia.get('replace_text') or '').strip()
        before = (ia.get('current_text') or ia.get('find_text') or '').strip()
        if not before and parsed_h2s:
            before = '\n'.join(parsed_h2s).strip()
        current_items = _filter_template_h2_strings(_parse_current_h2_block(before)) if before else []
        proposed_items = _filter_template_h2_plan(_parse_h2_plan(after)) if after else []
        pair_objects = _h2_rewrite_pair_objects(current_items, proposed_items)
        if after and proposed_items and pair_objects:
            safe_pair_count = 0
            for pair in pair_objects:
                safe, unsafe_reason = _v53_h2_rewrite_is_safe(pair.get('find', ''), pair.get('replace', ''), current_h1_display, page_body_text)
                if not safe:
                    continue
                safe_pair_count += 1
                h2_rewrite_lookup[_normalize_h2_compare(pair['find'])] = {
                    'replace': pair['replace'],
                    'source': f"implementation_actions:{ia.get('id', '')}",
                    'why': _normalize_reason_why(ia.get('reason_why', '')),
                }
            if safe_pair_count:
                ia_h2_ready.append(ia)
    if not h2_rewrite_lookup and h2_rw:
        for rw in h2_rw:
            current = rw.get('current_content', '') or '\n'.join(display_h2s)
            suggested = sanitize_content(rw.get('suggested_content', ''))
            current_items = _filter_template_h2_strings(_parse_current_h2_block(current))
            proposed_items = _filter_template_h2_plan(_parse_h2_plan(suggested))
            for pair in _h2_rewrite_pair_objects(current_items, proposed_items):
                safe, unsafe_reason = _v53_h2_rewrite_is_safe(pair.get('find', ''), pair.get('replace', ''), current_h1_display, page_body_text)
                if not safe:
                    continue
                h2_rewrite_lookup[_normalize_h2_compare(pair['find'])] = {
                    'replace': pair['replace'],
                    'source': f"content_rewrites:{rw.get('id', '')}",
                    'why': _normalize_reason_why(rw.get('reasoning', '')),
                }

    if heading_inventory:
        L.append("**Full H1-H6 Header Implementation Matrix:**")
        L.append("_Every crawled heading is listed below with a rewrite, demotion/card-text instruction, grouped review instruction, or explicit keep-as-is decision._")
        for page_action in h36_eval.get('page_actions', []):
            L.append(f"- PAGE ACTION: {page_action.get('action', '')}")
            L.append(f"  - RECOMMENDATION: {page_action.get('recommendation', '')}")
            L.append(f"  - WHY: {page_action.get('why', '')}")
            if page_action.get('examples'):
                L.append("  - EXAMPLES: " + "; ".join(f'\"{x}\"' for x in page_action.get('examples', [])[:8]))
            L.append(f"  - SOURCE: crawl_pages:{crawl_id}:h3-h6-v4-structure-guard")
        for i, item in enumerate(heading_inventory, 1):
            level = int(item.get('level') or 0)
            current_heading = sanitize_content(item.get('text') or '')
            action = 'KEEP'
            replacement = current_heading
            source = f"crawl_pages:{crawl_id}"
            why = 'No change recommended; heading is retained as-is.'
            if level == 1 and h1_matrix_after and not _is_noop_rewrite(current_heading, h1_matrix_after):
                action = 'REWRITE'
                replacement = h1_matrix_after
                source = h1_matrix_source or source
                why = h1_matrix_why or 'H1 rewrite aligns the page topic with the approved keyword/entity direction.'
            elif level == 2:
                if _normalize_h2_compare(current_heading) in demote_h2_keys:
                    action = 'DEMOTE HEADER TAG'
                    replacement = 'Convert this H2 to H5, styled paragraph text, or a non-heading element.'
                    source = f"crawl_pages:{crawl_id}:v5.3-heading-tag-misuse-gate+h3-h6-child-guard"
                    why = 'This H2 appears to be template, CTA, proof, navigation, or styled microcopy rather than a real topical page section.'
                else:
                    matched = h2_rewrite_lookup.get(_normalize_h2_compare(current_heading))
                if action != 'DEMOTE HEADER TAG' and matched and matched.get('replace') and not _is_noop_rewrite(current_heading, matched.get('replace')):
                    action = 'REWRITE'
                    replacement = matched.get('replace')
                    source = matched.get('source') or source
                    why = matched.get('why') or 'H2 rewrite improves page-specific topical structure.'
            elif level >= 3:
                h36_item = h36_eval.get('items_by_pos', {}).get(i)
                if h36_item and h36_item.get('action') not in ('KEEP', 'KEEP_AFTER_PARENT_H2_FIX', 'GROUP_WITH_TEMPLATE_BLOCK_REVIEW'):
                    action = h36_item.get('action') or 'KEEP'
                    replacement = h36_item.get('replacement') or 'KEEP AS-IS'
                    source = f"crawl_pages:{crawl_id}:h3-h6-v4-structure-guard"
                    why = h36_item.get('why') or 'H3-H6 structure decision from future-state parent map.'
            L.append(f"- H{level} #{i} | ACTION: {action}")
            L.append(f"  - CURRENT: \"{current_heading}\"")
            if action == 'REWRITE':
                L.append(f"  - REPLACE WITH: \"{replacement}\"")
            elif action in ('DEMOTE HEADER TAG', 'REMOVE_HEADER_TAG', 'KEEP_AS_CARD_TEXT', 'REASSIGN_TO_REAL_PARENT_H2', 'ADD_MISSING_PARENT_LEVEL', 'GROUP_WITH_TEMPLATE_BLOCK_REVIEW'):
                L.append(f"  - REPLACE WITH: {replacement}")
            else:
                L.append("  - REPLACE WITH: KEEP AS-IS")
            if action != 'KEEP':
                L.append(f"  - WHY: {why}")
            L.append(f"  - SOURCE: {source}")
        L.append("")
    else:
        L.append("**Full H1-H6 Header Implementation Matrix:** NOT FOUND — no crawl heading inventory available for this page.")
        L.append("")

    if ia_h2_verified_live:
        L.append("**Verified Live H2 Implementations:**")
        for ia in ia_h2_verified_live[:10]:
            before = sanitize_content(ia.get('current_text') or ia.get('find_text') or '')
            after = sanitize_content(ia.get('suggested_text') or ia.get('replace_text') or '')
            if before:
                L.append(f"> **WAS:** \"{before}\"")
            if after:
                L.append(f"> **VERIFIED LIVE:** \"{after}\"")
            why = _normalize_reason_why(ia.get('reason_why', ''))
            if why:
                L.append(f"> **WHY:** {why}")
            L.append(f"> DB ID (implementation_actions): {ia.get('id', '')}")
            L.append("")

    if ia_h2_ready:
        L.append("**H2 Changes:**")
        for i, ia in enumerate(ia_h2_ready[:10], 1):
            current = ia.get('current_text', '') or ia.get('find_text', '') or '\n'.join(parsed_h2s)
            suggested = sanitize_content(ia.get('suggested_text', '') or ia.get('replace_text', '') or '')
            current_items = _parse_current_h2_block(current)
            proposed_items = _parse_h2_plan(suggested)
            L.append(f"**{i}.** H2 Rewrite:")
            pair_lines = _render_h2_rewrite_pairs(current_items, proposed_items, current_h1_display, page_body_text)
            if pair_lines:
                L.extend(pair_lines)
            elif proposed_items and not current_items:
                for proposed in proposed_items:
                    L.append(f"> **ADD THIS NEW H2:** \"{proposed}\"")
            elif current_items:
                L.append(f"> **FIND THIS H2 BLOCK:** \"{current}\"")
                L.append(f"> **REPLACE WITH THIS H2 PLAN:** \"{suggested}\"")
            else:
                L.append(f"> **REPLACE WITH THIS H2 PLAN:** \"{suggested}\"")
            why = _normalize_reason_why(ia.get('reason_why', ''))
            if why:
                L.append(f"> **WHY:** {why}")
            if ia.get('placement'):
                L.append(f"> **WHERE:** {ia.get('placement', '')}")
            if ia.get('keyword_target'):
                L.append(f"> **KEYWORD:** {ia['keyword_target']}")
            L.append(f"> DB ID (implementation_actions): {ia.get('id', '')}")
            L.append("")
        if len(ia_h2_ready) > 10:
            last_id = ia_h2_ready[9].get('id') if len(ia_h2_ready) >= 10 else None
            L.append(f"Showing 10 of {len(ia_h2_ready)} H2 rewrites. {_truncation_prompt(audit_id, domain, 'H2 rewrite rows', 10, len(ia_h2_ready), last_id)}")
            L.append("")
        prio = (ia_h2_ready[0].get('priority', 'medium') or 'medium').upper()
        tid = task_fn(prio, f"Update H2 structure ({len(ia_h2_ready)} changes) - {path}", 7)
        L.append(f"- Task: {tid}")
        L.append("")
    elif h2_rw:
        h2_block = []
        for rw in h2_rw:
            current = rw.get('current_content', '') or '\n'.join(display_h2s)
            suggested = sanitize_content(rw.get('suggested_content', ''))
            current_items = _filter_template_h2_strings(_parse_current_h2_block(current))
            proposed_items = _filter_template_h2_plan(_parse_h2_plan(suggested))
            pair_lines = _render_h2_rewrite_pairs(current_items, proposed_items, current_h1_display, page_body_text)
            if not pair_lines:
                continue
            h2_block.extend(pair_lines)
            why = _normalize_reason_why(rw.get('reasoning', ''))
            if why:
                h2_block.append(f"> **WHY:** {why}")
            h2_block.append(f"> DB ID (content_rewrites): {rw.get('id', '')}")
        if h2_block:
            L.append("**H2 Changes:**")
            L.extend(h2_block)
            tid = task_fn('MEDIUM', f"Update H2 structure - {path}", 7)
            L.append(f"- Task: {tid}")
            L.append("")
        else:
            L.append("_No concrete H2 rewrite instructions remain after filtering template/global headings._")
            L.append("")
    elif ia_h2:
        # Only demote to backlog if there is truly no legacy rewrite fallback.
        L.append(f"_H2 rewrites identified ({len(ia_h2)}) but none have concrete replacement text yet. See backlog sheet._")
        L.append("")
    elif display_h2s:
        # H2s exist but no rewrite recs — explain why
        L.append("_No H2 rewrites suggested for this page — H2 structure looks adequate. To force regeneration, rerun `tools/content_rewriter.py` for this URL._")
        L.append("")
    else:
        L.append("No H2s found on page. Consider adding topical H2 structure.")
        L.append(f"DB ID (crawl_pages): {crawl_id}")
        L.append("")

    # ═══════════════════════════════════════════════════════
    # SECTION 8: CONTENT CHANGES
    # ═══════════════════════════════════════════════════════
    content_rel = query_url(cur, "SELECT * FROM content_relevance WHERE audit_id = ? AND page_url = ?",
                            audit_id, page_url)
    rel_score = content_rel.get('relevance_score', 10) if content_rel else 10
    content_recs = [
        r for r in page_recs
        if r.get('category', '') in ('content_quality', 'content_rewrite', 'content_relevance', 'content_refresh', 'content_strategy')
        and _is_displayable_content_rec(r, crawl, content_rel)
    ]
    ia_opening = ia_by_family.get('opening_paragraph_rewrite', [])
    ia_h1 = ia_by_family.get('h1_rewrite', [])
    ia_semantic = [
        ia for ia in ia_by_family.get('semantic_triple_add', [])
        if not _semantic_triple_conflicts_with_opening(ia, ia_opening)
        and not _semantic_triple_conflicts_with_h1(ia, ia_h1)
    ]
    section_rw = []
    for r in rewrites:
        if (r.get('element_type', '') or '').lower() in ('h1', 'h2', 'title', 'meta_description', 'meta', 'title_tag', 'internal_link', 'triple_fix', 'semantic_triple'):
            continue
        normalized_rw = _prepare_section8_content_rewrite(r, ia_opening, ia_semantic, ia_h1)
        if normalized_rw:
            section_rw.append(normalized_rw)
    ia_content_add = ia_by_family.get('content_addition', [])
    needs_content = (disposition in ('REWRITE', 'REFRESH') or rel_score < 8 or word_count < 800)

    if needs_content or content_recs or ia_opening or ia_content_add:
        L.append("### Section 8: Content Changes")
        L.append("")

        content_plan = _parse_content_update_plan(ia_by_family)
        if content_plan:
            plan_row = content_plan.get('row', {})
            plan_payload = content_plan.get('payload', {})
            opening = plan_payload.get('opening_foundation') or {}
            support_items = plan_payload.get('support_items') or []
            approved_h1 = sanitize_content(plan_payload.get('approved_h1_direction', ''))

            L.append("**1. Comprehensive Content Implementation:**")
            if approved_h1:
                L.append(f"- Approved H1 direction: \"{approved_h1[:220]}{'...' if len(approved_h1) > 220 else ''}\"")
            # Fold opening-targeted semantic support items into the opening replacement
            folded_support_ids = []
            if opening.get('replace') and support_items:
                remaining_support = []
                opening_replace_text = opening.get('replace', '')
                for item in support_items:
                    if (item.get('kind') == 'semantic_triple'
                            and not item.get('find')
                            and item.get('replace')
                            and _is_opening_paragraph_target(item.get('where', ''))):
                        triple_text = item['replace'].rstrip('.')
                        if triple_text.lower() not in opening_replace_text.lower():
                            # Find the best insertion point (after first sentence)
                            first_period = opening_replace_text.find('. ')
                            if first_period > 0:
                                opening_replace_text = (opening_replace_text[:first_period + 2]
                                                        + triple_text + '. '
                                                        + opening_replace_text[first_period + 2:])
                            else:
                                opening_replace_text = opening_replace_text.rstrip('.') + '. ' + triple_text + '.'
                        folded_support_ids.append(item.get('db_id', ''))
                    else:
                        remaining_support.append(item)
                opening['replace'] = opening_replace_text
                support_items = remaining_support

            if opening.get('find') or opening.get('replace'):
                L.append("- Opening foundation:")
                if opening.get('find'):
                    opening_find = sanitize_content(opening.get('find', ''))
                    L.append(f"  - FIND: \"{opening_find[:300]}{'...' if len(opening_find) > 300 else ''}\"")
                if opening.get('replace'):
                    opening_replace = sanitize_content(opening.get('replace', ''))
                    L.append(f"  - REPLACE WITH: \"{opening_replace[:500]}{'...' if len(opening_replace) > 500 else ''}\"")
                if opening.get('why'):
                    L.append(f"  - WHY: {_normalize_reason_why(opening.get('why', ''))}")
                if folded_support_ids:
                    L.append(f"  - Semantic support folded into this replacement: DB ID(s) {', '.join(str(x) for x in folded_support_ids)}")
                if opening.get('where'):
                    L.append(f"  - WHERE: {opening.get('where', '')}")
                if opening.get('db_id'):
                    L.append(f"  - DB ID: {opening.get('db_id', '')}")

            if support_items:
                L.append("- Fold these supporting changes into the same implementation pass:")
                label_map = {
                    'semantic_triple': 'Semantic Support',
                    'content_addition': 'Content Addition',
                    'legacy_rewrite': 'Body Rewrite',
                    'legacy_rewrite_pairs': 'Bundled Body Rewrite',
                }
                for i, item in enumerate(support_items[:6], 1):
                    L.append(f"  - Support Item {i} ({label_map.get(item.get('kind', ''), 'Content Support')}):")
                    if item.get('kind') == 'content_addition':
                        L.append(f"    - Problem: {item.get('title', '')}")
                        for bullet in item.get('bullets', [])[:5]:
                            bullet_text = str(bullet)
                            L.append(f"    - Add: {bullet_text[:260]}{'...' if len(bullet_text) > 260 else ''}")
                    elif item.get('kind') == 'legacy_rewrite_pairs':
                        for pair_idx, pair in enumerate(item.get('pairs', [])[:4], 1):
                            if pair.get('find'):
                                pair_find = sanitize_content(pair['find'])
                                L.append(f"    - FIND #{pair_idx}: \"{pair_find[:300]}{'...' if len(pair_find) > 300 else ''}\"")
                            if pair.get('replace'):
                                pair_replace = sanitize_content(pair['replace'])
                                L.append(f"    - REPLACE WITH #{pair_idx}: \"{pair_replace[:500]}{'...' if len(pair_replace) > 500 else ''}\"")
                    else:
                        if item.get('find'):
                            item_find = sanitize_content(item['find'])
                            L.append(f"    - FIND: \"{item_find[:300]}{'...' if len(item_find) > 300 else ''}\"")
                        if item.get('replace'):
                            item_replace = sanitize_content(item['replace'])
                            prefix = 'ADD' if item.get('kind') == 'semantic_triple' and not item.get('find') else 'REPLACE WITH'
                            L.append(f"    - {prefix}: \"{item_replace[:500]}{'...' if len(item_replace) > 500 else ''}\"")
                    if item.get('why'):
                        L.append(f"    - WHY: {_normalize_reason_why(item.get('why', ''))}")
                    if item.get('where'):
                        L.append(f"    - WHERE: {item.get('where', '')}")
                    if item.get('db_id'):
                        L.append(f"    - DB ID: {item.get('db_id', '')}")
                if len(support_items) > 6:
                    L.append(f"  - Showing 6 of {len(support_items)} support items. Keep the rest in the same coordinated rewrite pass.")

            excluded = plan_payload.get('excluded_for_ai_slop') or []
            if excluded:
                L.append(f"- AI-slop filter: {len(excluded)} candidate item(s) were excluded before this plan was stored in the database.")
            L.append("")
            tid = task_fn('HIGH', f"Comprehensive content implementation - {path}", 8)
            L.append(f"- Task: {tid}")
            L.append(f"- DB ID (implementation_actions): {plan_row.get('id', '')}")
            L.append("")
            needs_content = False
            content_recs = []
            ia_opening = []
            ia_semantic = []
            ia_content_add = []
            section_rw = []

        if needs_content and not content_recs and not ia_opening:
            if word_count < 800:
                L.append(f"- Thin content: {word_count} words. Target 800+ for service pages.")
                tid = task_fn('HIGH', f"Expand thin content ({word_count} words) - {path}", 8)
                L.append(f"- Task: {tid}")
            elif rel_score < 8:
                L.append(f"- Content relevance: {rel_score}/10 - needs improvement")
                tid = task_fn('MEDIUM', f"Improve content relevance ({rel_score}/10) - {path}", 8)
                L.append(f"- Task: {tid}")
            L.append("")

        # Opening paragraph rewrites — only show if they have real BEFORE + AFTER text
        primary_keyword = (content_rel or {}).get('primary_keyword', '') if content_rel else ''
        ia_opening_ready = [ia for ia in ia_opening
                           if (ia.get('suggested_text') or ia.get('replace_text'))
                           and (ia.get('current_text') or ia.get('find_text'))
                           and _opening_rewrite_is_displayable(
                               ia.get('suggested_text', '') or ia.get('replace_text', ''),
                               brand,
                               primary_keyword,
                           )]
        ia_h1_ready = [ia for ia in ia_h1 if (ia.get('suggested_text') or ia.get('replace_text'))]

        # Content addition actions — only show those with real implementation text
        ia_content_ready = []
        for ia in ia_content_add:
            sug = (ia.get('suggested_text') or '').strip()
            if not sug:
                continue
            upper_sug = sug.upper()
            # Skip WHAT/WHY/HOW diagnostic blobs
            if upper_sug.startswith('WHAT:') or upper_sug.startswith('WHY:'):
                continue
            # Skip placeholders
            if sug.startswith('[PHASE2:') or sug in ('TBD', 'N/A', 'None'):
                continue
            ia_content_ready.append(ia)

        fallback_semantic_items = []
        if not content_plan and not ia_semantic:
            fallback_semantic_items = _fallback_semantic_items_from_missing(triples_missing, crawl)

        _, support_items = _build_section8_comprehensive_items(
            ia_h1_ready,
            ia_opening_ready,
            ia_semantic + fallback_semantic_items,
            ia_content_ready,
            section_rw,
        )

        # Source-of-truth visibility guard: if semantic triples exist but were
        # suppressed because they overlap the opening paragraph future-state,
        # still render them as coordinated support items. The editor needs to
        # see which semantic relationships must survive the rewrite pass.
        if fallback_semantic_items and len(support_items) < 2:
            existing_ids = {str(item.get('db_id', '')) for item in support_items}
            for semantic_item in fallback_semantic_items:
                sid = str(semantic_item.get('id', ''))
                if sid in existing_ids:
                    continue
                support_items.append({
                    'kind': 'semantic_triple',
                    'db_id': semantic_item.get('id', ''),
                    'title': semantic_item.get('title', ''),
                    'find': '',
                    'replace': sanitize_content(semantic_item.get('replace_text') or semantic_item.get('suggested_text') or ''),
                    'why': _normalize_reason_why(semantic_item.get('reason_why', '')),
                    'where': semantic_item.get('placement', '') or 'Fold into the nearest relevant body section during the same rewrite pass.',
                })
                existing_ids.add(sid)
                if len(support_items) >= 4:
                    break

        folded_support_ids = []
        if ia_opening_ready:
            folded_opening, support_items, _folded_items = _fold_opening_targeted_support_items(ia_opening_ready[0], support_items)
            if folded_opening:
                ia_opening_ready = [folded_opening] + ia_opening_ready[1:]
                folded_support_ids = folded_opening.get('_folded_semantic_support_ids', []) or []

        if ia_opening_ready or support_items:
            L.append("**1. Comprehensive Content Implementation:**")
            if ia_h1_ready:
                approved_h1 = sanitize_content(ia_h1_ready[0].get('suggested_text', ''))
                if approved_h1:
                    L.append(f"- Approved H1 direction: \"{approved_h1[:220]}{'...' if len(approved_h1) > 220 else ''}\"")
            if ia_opening_ready:
                opening = ia_opening_ready[0]
                ct = sanitize_content(opening.get('current_text', '') or opening.get('find_text', ''))
                st = sanitize_content(opening.get('suggested_text', '') or opening.get('replace_text', ''))
                L.append("- Opening foundation:")
                L.append(f"  - FIND: \"{ct[:300]}{'...' if len(ct) > 300 else ''}\"")
                L.append(f"  - REPLACE WITH: \"{st[:500]}{'...' if len(st) > 500 else ''}\"")
                why = _normalize_reason_why(opening.get('reason_why', ''))
                if why and not why.upper().startswith('WHAT:'):
                    L.append(f"  - WHY: {why}")
                if folded_support_ids:
                    L.append(f"  - Semantic support folded into this replacement: DB ID(s) {', '.join(str(x) for x in folded_support_ids)}")
                if opening.get('placement'):
                    L.append(f"  - WHERE: {opening.get('placement', '')}")
                L.append(f"  - DB ID: {opening.get('id', '')}")

            if support_items:
                L.append("- Fold these supporting changes into the same implementation pass:")
                label_map = {
                    'semantic_triple': 'Semantic Support',
                    'content_addition': 'Content Addition',
                    'legacy_rewrite': 'Body Rewrite',
                    'legacy_rewrite_pairs': 'Bundled Body Rewrite',
                }
                for i, item in enumerate(support_items[:6], 1):
                    L.append(f"  - Support Item {i} ({label_map.get(item['kind'], 'Content Support')}):")
                    if item['kind'] == 'content_addition':
                        L.append(f"    - Problem: {item.get('title', '')}")
                        for bullet in item.get('bullets', [])[:5]:
                            L.append(f"    - Add: {bullet[:260]}{'...' if len(bullet) > 260 else ''}")
                    elif item['kind'] == 'legacy_rewrite_pairs':
                        for pair_idx, pair in enumerate(item.get('pairs', [])[:4], 1):
                            if pair.get('find'):
                                L.append(f"    - FIND #{pair_idx}: \"{pair['find'][:300]}{'...' if len(pair['find']) > 300 else ''}\"")
                            if pair.get('replace'):
                                L.append(f"    - REPLACE WITH #{pair_idx}: \"{pair['replace'][:500]}{'...' if len(pair['replace']) > 500 else ''}\"")
                    else:
                        if item.get('find'):
                            L.append(f"    - FIND: \"{item['find'][:300]}{'...' if len(item['find']) > 300 else ''}\"")
                        if item.get('replace'):
                            prefix = 'ADD' if item['kind'] == 'semantic_triple' and not item.get('find') else 'REPLACE WITH'
                            L.append(f"    - {prefix}: \"{item['replace'][:500]}{'...' if len(item['replace']) > 500 else ''}\"")
                    if item.get('why'):
                        L.append(f"    - WHY: {item['why']}")
                    if item.get('where'):
                        L.append(f"    - WHERE: {item['where']}")
                    L.append(f"    - DB ID: {item.get('db_id', '')}")
                if len(support_items) > 6:
                    L.append(f"  - Showing 6 of {len(support_items)} support items. Keep the rest in the same coordinated rewrite pass.")
            L.append("")
            prio = (ia_opening_ready[0].get('priority', 'high') if ia_opening_ready else 'high') or 'high'
            tid = task_fn(str(prio).upper(), f"Comprehensive content implementation - {path}", 8)
            L.append(f"- Task: {tid}")
            L.append("")

        # Content recs (specific, not generic)
        specific_recs = [r for r in content_recs if _is_displayable_content_rec(r, crawl, content_rel)]
        if specific_recs:
            for cr in specific_recs[:5]:
                if (cr.get('category', '') or '').lower() == 'content_strategy':
                    L.extend(_format_content_strategy_rec(cur, audit_id, cr))
                else:
                    L.append(f"- **{sanitize_title(cr.get('title', ''))}**")
                    details = cr.get('details', '')
                    how = _extract_how(details)
                    how_clean = sanitize_content(how[:300]) if how else ''
                    if how_clean:
                        how_clean = how_clean.replace('Create new content with better structure, more depth, improved E-E-A-T signals', 'Rewrite the page with stronger structure, deeper topic coverage, and clearer trust signals')
                        how_clean = re.sub(r'^HOW:\s*', '', how_clean, flags=re.IGNORECASE)
                        L.append(f"  What you need to do: {how_clean}")
                    L.append(f"  DB ID: {cr.get('id', '')}")
            if not (ia_opening_ready or support_items):
                tid = task_fn('MEDIUM', f"Content improvements - {path}", 8)
                L.append(f"- Task: {tid}")
                L.append("")

        content_has_renderable_payload = bool(ia_opening_ready or support_items or specific_recs)
        if needs_content and not content_has_renderable_payload:
            fallback_source = next((r for r in content_recs if r.get('id')), None)
            fallback = _fallback_content_addition(page_url, title, h1, brand, word_count)
            L.append("**Content Addition (Fallback):**")
            L.append("- Problem: This page still needs an implementation-ready content update, but the audit only produced generic refresh guidance.")
            if fallback.get('approx_words'):
                L.append(f"- Add approximately: {fallback['approx_words']} words")
            if fallback.get('where'):
                L.append(f"- Where: {fallback['where']}")
            if fallback.get('what'):
                L.append(f"- What you need to do: {sanitize_content(fallback['what'])}")
            if fallback_source:
                L.append(f"- DB ID: {fallback_source.get('id', '')}")
            L.append("")
            tid = task_fn('MEDIUM', f"Fallback content addition - {path}", 8)
            L.append(f"- Task: {tid}")
            L.append("")
        elif content_recs and not (ia_opening_ready or support_items):
            strategy_recs = [r for r in content_recs if (r.get('category', '') or '').lower() == 'content_strategy']
            if strategy_recs:
                for cr in strategy_recs[:3]:
                    L.extend(_format_content_strategy_rec(cur, audit_id, cr))
                L.append("")
            else:
                L.append("- Generic refresh recommendation detected in DB, but no concrete rewrite rows were generated.")
                L.append("- Run `tools/content_rewriter.py` to produce exact FIND/REPLACE body edits before implementation.")
                for cr in content_recs[:3]:
                    L.append(f"  DB ID: {cr.get('id', '')} | {sanitize_title(cr.get('title', ''))}")
                L.append("")
    else:
        L.append("### Section 8: Content Changes")
        L.append("")
        L.append(f"Content: PASS - {word_count:,} words, relevance {rel_score}/10, disposition {disposition}")
        L.append("")

    # ═══════════════════════════════════════════════════════
    # SECTION 10: PAGERANK + INTERNAL LINKS
    # ═══════════════════════════════════════════════════════
    if HAS_CANONICAL_SECTION10:
        class _LegacySection10Context:
            def __init__(self):
                self.audit_id = audit_id
                self.domain = domain
                self.brand = brand
                self.client_name = client_name or domain
                self.total_pages = total_pages

            def task(self, priority, title, section):
                return task_fn(priority, title, section)

        section10_data = {
            '_ia_by_family': ia_by_family,
            '_rewrites': rewrites,
            '_recs': page_recs,
            'crawl': crawl,
            'link_depth': ld or {},
            'pagerank_row': pagerank_row or {},
            '_path': path,
            '_url': page_url,
            '_pagerank': pagerank,
            '_page_rank_num': page_rank_num,
            '_all_pages_meta': section10_doc_pages_meta or [],
            '_all_source_pages_meta': section10_source_pages_meta or section10_doc_pages_meta or [],
            '_impl_actions_targeting_this_page': section10_target_impl_actions or [],
        }
        L.extend(canonical_render_s10(None, section10_data, _LegacySection10Context()))
    else:
        L.append("### Section 10: PageRank + Internal Links")
        L.append("")
        L.append("Section 10 canonical renderer unavailable in this environment.")
        L.append("")

    # ═══════════════════════════════════════════════════════
    # SECTION 11: IMAGE ISSUES
    # ═══════════════════════════════════════════════════════
    img_recs = [r for r in page_recs if r.get('category', '') == 'images']
    images_count = crawl.get('images_count', 0) or 0
    images_missing_alt = crawl.get('images_missing_alt', 0) or 0

    if images_missing_alt > 0 or img_recs:
        L.append("### Section 11: Image Issues")
        L.append("")
        if images_missing_alt > 0:
            L.append(f"- {images_missing_alt} of {images_count} images missing alt text")
        for ir in img_recs[:5]:
            L.append(f"- {sanitize_title(ir.get('title', ''))}")
            L.append(f"  DB ID: {ir.get('id', '')}")
        tid = task_fn('MEDIUM', f"Fix image issues - {path}", 11)
        L.append(f"- Task: {tid}")
        L.append("")
    else:
        L.append("### Section 11: Image Issues")
        L.append("")
        L.append(f"Images: PASS - {images_count} images, all have alt text and dimensions")
        L.append("")

    # ═══════════════════════════════════════════════════════
    # SECTION 12: SCHEMA
    # ═══════════════════════════════════════════════════════
    L.append("### Section 12: Schema")
    L.append("")
    ia_schema = ia_by_family.get('service_schema_add', [])
    schema_recs = [r for r in page_recs if r.get('category', '') == 'schema']
    if schema:
        is_valid = schema.get('is_valid', 0)
        errors = schema.get('errors', '') or ''
        L.append(f"- Current schema types: {schema_types}")
        L.append(f"- Validation status: {'Valid' if is_valid else 'Invalid/Missing'}")
        if errors:
            L.append(f"- Missing properties / errors: {sanitize_content(errors[:200])}")
        elif schema_recs:
            L.append(f"- Missing schema types needed: {', '.join(sanitize_title(sr.get('title', '')) for sr in schema_recs[:3])}")
        else:
            L.append("- Missing properties: none surfaced in current validation output")
        L.append(f"- **Action:** {_full_section_prompt(audit_id, domain, 'complete schema JSON for implementation')} ")
    else:
        L.append("- Current schema types: None")
        if schema_recs:
            L.append(f"- Missing schema types needed: {', '.join(sanitize_title(sr.get('title', '')) for sr in schema_recs[:3])}")
        else:
            L.append("- Missing schema types needed: review page type and required schema")
        L.append(f"- **Action:** {_full_section_prompt(audit_id, domain, 'complete schema JSON for implementation')} ")

    # DB ID for Section 12
    if schema:
        L.append(f"DB ID (schema_validation): {schema.get('id', 'N/A')}")
    L.append("")

    # ═══════════════════════════════════════════════════════
    # SECTION 13: OPEN GRAPH
    # ═══════════════════════════════════════════════════════
    og_check = query_url(cur, """SELECT * FROM technical_seo_checks 
                                  WHERE audit_id = ? AND url = ? AND check_name = 'og_tags'""",
                         audit_id, page_url)
    if og_check and og_check.get('status') in ('fail', 'error'):
        L.append("### Section 13: Open Graph")
        L.append("")
        L.append("- OG tags missing. See SW-10 for site-wide fix.")
        L.append("")
    # If pass, one line handled inline
    else:
        L.append("### Section 13: Open Graph")
        L.append("")
        L.append("Open Graph: PASS")
        L.append("")

    # ═══════════════════════════════════════════════════════
    # SECTION 14: GSC URL INSPECTION
    # ═══════════════════════════════════════════════════════
    L.append("### Section 14: GSC URL Inspection")
    L.append("")
    if url_insp:
        L.append(f"- Verdict: {url_insp.get('verdict', 'N/A')}")
        L.append(f"- Coverage State: {url_insp.get('coverage_state', 'N/A')}")
        L.append(f"- Robots.txt: {url_insp.get('robots_txt_state', 'N/A')}")
        L.append(f"- Indexing State: {url_insp.get('indexing_state', 'N/A')}")
        L.append(f"- Last Crawl: {url_insp.get('last_crawl_time', 'N/A')} ({url_insp.get('crawled_as', 'N/A')})")
        google_can = url_insp.get('google_canonical', '') or ''
        user_can = url_insp.get('user_canonical', '') or ''
        L.append(f"- Google Canonical: {google_can or 'N/A'}")
        L.append(f"- User Canonical: {user_can or 'N/A'}")
        if google_can and user_can and normalize_url(google_can) != normalize_url(user_can):
            L.append(f"  - **MISMATCH** - Google canonical differs from user canonical!")
        in_sitemap_val = url_insp.get('in_sitemap')
        in_sitemap_text = 'Unknown'
        if in_sitemap_val not in (None, '', 'UNKNOWN'):
            sval = str(in_sitemap_val).strip().lower()
            in_sitemap_text = 'Yes' if sval in ('1', 'true', 'yes', 'y') else 'No'
        if sitemap_missing is True:
            in_sitemap_text = 'No'
        elif sitemap_missing is False:
            in_sitemap_text = 'Yes'
        L.append(f"- In Sitemap: {in_sitemap_text}")
        L.append(f"- Mobile Usability: {url_insp.get('mobile_verdict', 'N/A')}")
        L.append(f"- Rich Results: {url_insp.get('rich_results_verdict', 'N/A')}")
        L.append(f"- DB ID: {url_insp.get('id', '')}")
    else:
        L.append("GSC URL Inspection: No matched inspection row found for this page yet")
    L.append("")

    # ═══════════════════════════════════════════════════════
    # SECTION 15: QRG ASSESSMENT
    # ═══════════════════════════════════════════════════════
    L.append("### Section 15: QRG Assessment")
    L.append("")
    if qrg:
        L.append(f"**QRG Score: {qrg_score}/100 ({qrg_rating})**")
        L.append("")
        L.append("_QRG = Search Quality Rater Guidelines. Each check below is 0-10._")
        checks_json = qrg.get('checks_json', '{}') or '{}'
        try:
            checks = json.loads(checks_json)
            # Per-check max scores from skills/content-auditing-qrg/qrg_score.py
            QRG_MAX = {
                'mc_depth': 15, 'schema': 10, 'author': 4, 'date_published': 4,
                'date_modified': 3, 'heading_structure': 7, 'image_alt': 5,
                'internal_links': 8, 'external_links': 5, 'contact_signals': 5,
                'title_h1': 7, 'word_count': 5, 'mobile_friendly': 3, 'https': 2,
                'eat_signals': 10, 'ymyl_handling': 5,
            }
            passing = []
            failing = []
            for ck, cv in checks.items():
                if not isinstance(cv, dict):
                    continue
                pts = cv.get('points')
                if pts is None:
                    pts = cv.get('score', cv.get('value', 0))
                try:
                    pts = float(pts)
                except Exception:
                    pts = 0
                mx = QRG_MAX.get(ck, 10)
                # Passing if scored >=60% of max
                if pts >= mx * 0.6:
                    passing.append((ck, pts, mx))
                else:
                    failing.append((ck, pts, mx))
            if passing:
                pass_str = ', '.join(f"{ck.replace('_',' ').title()} ({pts:g}/{mx})" for ck, pts, mx in passing)
                L.append(f"Passing: {pass_str} \u2713")
            if failing:
                L.append("Failing:")
                for f_name, pts, mx in failing:
                    readable = f_name.replace('_', ' ').title()
                    QRG_GLOSSARY = {
                        'mc_depth': 'Main Content Depth — thoroughness of the page\'s core topic coverage (word count, sub-topics, examples).',
                        'main_content_depth': 'Main Content Depth — thoroughness of the page\'s core topic coverage.',
                        'schema': 'Schema Markup — JSON-LD structured data telling Google what type of page this is.',
                        'author': 'Author Byline — named expert with credentials shown on the page (E-E-A-T).',
                        'date_published': 'Publication Date — when the content was first published.',
                        'date_modified': 'Last Updated Date — timestamp showing the page is actively maintained.',
                        'heading_structure': 'Heading Structure — logical H1→H2→H3 hierarchy.',
                        'image_alt': 'Image Alt Text — descriptive alt attributes on images.',
                        'internal_links': 'Internal Links — contextual links to related pages on the same site.',
                        'external_links': 'External Citations — outbound links to authoritative sources.',
                        'contact_signals': 'Contact Information — phone, address, email visible on the page.',
                        'title_h1': 'Title/H1 Match — page title and H1 are consistent and contain the target keyword.',
                        'word_count': 'Word Count — page has enough content to be substantial.',
                        'eat_signals': 'E-E-A-T Signals — Experience, Expertise, Authoritativeness, Trustworthiness markers.',
                        'ymyl_handling': 'YMYL Handling — trust safeguards for legal/medical/financial pages.',
                    }
                    explanation = QRG_GLOSSARY.get(f_name.lower().strip(), 'needs fix')
                    L.append(f"- **{readable} ({pts:g}/{mx}):** {explanation}")
        except:
            pass
        L.append("")
        L.append(f"DB ID (qrg_scores): {qrg.get('id', '')}")
    else:
        L.append("QRG: NOT RUN for this page")
    L.append("")

    # ═══════════════════════════════════════════════════════
    # SECTION 16: GA4 TRAFFIC
    # ═══════════════════════════════════════════════════════
    L.append("### Section 16: GA4 Traffic")
    L.append("")
    # GA4 stores URLs as PATHS only (e.g. "/practice-areas/foo/"), with mixed trailing slash.
    # Generator passes full https:// URL, so we must also try path variants.
    ga4 = query_url_all(cur, "SELECT * FROM ga4_metrics WHERE audit_id = ? AND url = ?", audit_id, page_url)
    if not ga4:
        # Path fallback: with and without trailing slash
        try:
            from urllib.parse import urlparse as _up
            path = _up(page_url).path or '/'
        except Exception:
            path = page_url
        path_variants = {path, path.rstrip('/') or '/', path.rstrip('/') + '/'}
        for pv in path_variants:
            cur.execute("SELECT * FROM ga4_metrics WHERE audit_id = ? AND url = ?", (audit_id, pv))
            rows = [dict(r) for r in cur.fetchall()]
            if rows:
                ga4 = rows
                break
    if ga4:
        total_sessions = sum(g.get('sessions', 0) or 0 for g in ga4)
        total_pvs = sum(g.get('pageviews', 0) or 0 for g in ga4)
        # Site avg
        cur.execute("SELECT AVG(sessions) FROM (SELECT url, SUM(sessions) as sessions FROM ga4_metrics WHERE audit_id = ? GROUP BY url)",
                    (audit_id,))
        avg_row = cur.fetchone()
        site_avg = avg_row[0] if avg_row and avg_row[0] else 0

        # Build date range + months span
        starts = [g.get('period_start') for g in ga4 if g.get('period_start')]
        ends = [g.get('period_end') for g in ga4 if g.get('period_end')]
        date_range = ''
        months = 0
        if starts and ends:
            from datetime import datetime as _dt
            try:
                d_start = _dt.fromisoformat(min(starts))
                d_end = _dt.fromisoformat(max(ends))
                months = max(1, round((d_end - d_start).days / 30.44, 1))
                date_range = f" over {months} months ({min(starts)} \u2192 {max(ends)})"
            except Exception:
                date_range = f" ({min(starts)} \u2192 {max(ends)})"
        
        monthly_avg = (total_sessions / months) if months else 0
        L.append(f"- Total Sessions: {total_sessions} | Pageviews: {total_pvs}{date_range}")
        L.append(f"- Monthly average: {monthly_avg:.1f} sessions/mo")
        
        if site_avg > 0:
            site_monthly = (site_avg / months) if months else site_avg
            pct = ((total_sessions - site_avg) / site_avg * 100) if site_avg else 0
            if total_sessions < site_avg:
                L.append(f"- Site average per page (same period): {site_avg:.0f} sessions ({site_monthly:.1f}/mo)")
                L.append(f"- This page is {abs(pct):.0f}% below site average")
                L.append(f"- Priority: fix title (Section 4) + add links (Section 10) to drive traffic")
            else:
                L.append(f"- Site average per page (same period): {site_avg:.0f} sessions ({site_monthly:.1f}/mo)")
                L.append(f"- This page is {abs(pct):.0f}% above site average")
    else:
        L.append("GA4 metrics not found for this page.")
    L.append("")

    # ═══════════════════════════════════════════════════════
    # SECTION 17: REDIRECTS
    # ═══════════════════════════════════════════════════════
    redirects = []
    for v in url_variants(page_url):
        cur.execute("SELECT * FROM redirect_chains WHERE audit_id = ? AND (source_url = ? OR final_url = ?)",
                    (audit_id, v, v))
        for r in cur.fetchall():
            redirects.append(dict(r))
        if redirects:
            break

    if redirects:
        L.append("### Section 17: Redirects")
        L.append("")
        for rd in redirects[:5]:
            hops = rd.get('hop_count', 1) or 1
            L.append(f"- {rd.get('source_url', '?')} -> {rd.get('final_url', '?')} ({hops} hops)")
            L.append(f"  DB ID: {rd['id']}")
        L.append(f"DB ID (redirect_chains): {redirects[0].get('id', 'N/A')}")
        if any(rd.get('hop_count', 1) > 1 for rd in redirects):
            tid = task_fn('HIGH', f"Fix redirect chain - {path}", 17)
            L.append(f"- Task: {tid}")
        L.append("")

    # ═══════════════════════════════════════════════════════
    # SECTION 18: CONTENT RELEVANCE
    # ═══════════════════════════════════════════════════════
    if content_rel and rel_score < 8:
        L.append("### Section 18: Content Relevance")
        L.append("")
        L.append(f"- Score: {rel_score}/10")
        L.append(f"- Intent match: {content_rel.get('search_intent_match', 'N/A')}")
        L.append(f"- Primary keyword: {content_rel.get('primary_keyword', 'N/A')}")
        gaps = content_rel.get('content_gaps', '')
        if gaps and not _is_offtopic_legal_text(gaps, crawl, content_rel):
            L.append(f"- Main gap: {sanitize_content(gaps[:180])}")
        
        actions = []
        try:
            cr_recs = json.loads(content_rel.get('recommendations_json', '[]') or '[]')
            for rec in cr_recs:
                txt = sanitize_content(str(rec)[:220]).strip()
                txt = re.sub(r'^\s*\d+[\.)]\s*', '', txt)
                if _is_offtopic_legal_text(txt, crawl, content_rel):
                    continue
                if txt and txt not in actions:
                    actions.append(txt)
        except:
            pass

        if not actions:
            for rec in page_recs:
                if rec.get('source_tool') != 'content_relevance_analyzer':
                    continue
                if rec.get('category') not in ('content_relevance', 'content_quality', 'content_refresh', 'content_strategy'):
                    continue
                txt = sanitize_content((rec.get('details') or rec.get('title') or '')[:220]).strip()
                txt = re.sub(r'^\s*\d+[\.)]\s*', '', txt)
                if _is_offtopic_legal_text(txt, crawl, content_rel):
                    continue
                if txt and txt not in actions:
                    actions.append(txt)
        
        if actions:
            L.append("")
            L.append("**Recommendations:**")
            for a in actions[:3]:
                L.append(f"- {a}")
        
        L.append("")
        L.append(f"DB ID: {content_rel.get('id', '')}")
        L.append("")
    elif content_rel:
        L.append("### Section 18: Content Relevance")
        L.append("")
        L.append(f"Content Relevance: PASS ({rel_score}/10)")
        L.append("")

    # ═══════════════════════════════════════════════════════
    # SECTION 19: E-E-A-T
    # ═══════════════════════════════════════════════════════
    L.append("### Section 19: E-E-A-T")
    L.append("")
    eeat_recs = [r for r in page_recs if r.get('category', '') == 'eeat']
    eeat_actions = ia_by_family.get('eeat_signal', [])
    author_found = qrg.get('author_found', 0) if qrg else 0
    date_found = qrg.get('date_found', 0) if qrg else 0
    ext_links = crawl.get('external_links_count', 0) or 0

    byline_action = next((ia for ia in eeat_actions if (ia.get('eeat_type') or '').lower() == 'author_byline'), None)
    trust_action = next((ia for ia in eeat_actions if (ia.get('eeat_type') or '').lower() == 'trust_credentials'), None)
    schema_action = next((ia for ia in eeat_actions if (ia.get('eeat_type') or '').lower() == 'schema'), None)

    if author_found:
        L.append("1. **Author Byline** - Present")
    elif byline_action and byline_action.get('suggested_text'):
        L.append(f"1. **Author Byline** - Missing. Add: {sanitize_content(byline_action.get('suggested_text', '')[:220])}")
        if byline_action.get('placement'):
            L.append(f"   Location: {byline_action.get('placement', '')}")
        L.append(f"   DB ID (implementation_actions): {byline_action.get('id', '')}")
    else:
        L.append("1. **Author Byline** - Missing. Add exact byline under H1.")

    if date_found:
        L.append("2. **Published/Updated Date** - Present")
    elif byline_action and byline_action.get('suggested_text'):
        L.append("2. **Published/Updated Date** - Missing. Include a visible last updated date with the byline block.")
    else:
        L.append("2. **Published/Updated Date** - Missing. Add a visible Last Updated date near the top of the page.")

    if ext_links > 0:
        L.append(f"3. **External Authority Citations** - {ext_links} found")
    else:
        L.append("3. **External Authority Citations** - 0 found. Add 3-4 authoritative source URLs relevant to this page topic.")

    if trust_action and trust_action.get('replace_text'):
        L.append(f"4. **Credentials / Trust Signals** - Add this trust credential sentence: {sanitize_content(trust_action.get('replace_text', '')[:260])}")
        if trust_action.get('placement'):
            L.append(f"   Location: {trust_action.get('placement', '')}")
        L.append(f"   DB ID (implementation_actions): {trust_action.get('id', '')}")
    else:
        L.append("4. **Credentials** - Check for credentials, certifications, associations, and trust signals relevant to this page.")

    if eeat_recs:
        L.append("")
        L.append("**Additional E-E-A-T Fixes:**")
        for er in eeat_recs[:3]:
            title = sanitize_title(er.get('title', ''))
            details = sanitize_content(_extract_how(er.get('details', '') or ''))
            if title.lower() == 'minor e-e-a-t enhancements':
                L.append("- Add supporting evidence, expert insight, and stronger trust signals on this page.")
            else:
                L.append(f"- {title}")
            if details:
                L.append(f"  Suggested detail: {details[:220]}")
            L.append(f"  DB ID: {er.get('id', '')}")
        tid = task_fn('MEDIUM', f"E-E-A-T improvements - {path}", 19)
        L.append(f"- Task: {tid}")
    elif eeat_actions:
        tid = task_fn('MEDIUM', f"E-E-A-T improvements - {path}", 19)
        L.append("")
        L.append(f"- Task: {tid}")
    L.append("")

    # ═══════════════════════════════════════════════════════
    # SECTION 20: ABCD SCORE
    # ═══════════════════════════════════════════════════════
    abcd = query_url(cur, "SELECT * FROM abcd_scores WHERE audit_id = ? AND url = ?", audit_id, page_url)
    if abcd:
        L.append("### Section 20: ABCD Score")
        L.append("")
        total_abcd = abcd.get('total_score', 0) or 0
        grade = abcd.get('grade', 'N/A')
        L.append(f"ABCD: {total_abcd}/100 ({grade})")
        dims = ['attention', 'branding', 'connection', 'direction']
        passing_dims = []
        failing_dims = []
        for d in dims:
            score = abcd.get(f'{d}_total', 0) or 0
            if score >= 15:
                passing_dims.append(f"{d.title()}: {score}")
            else:
                failing_dims.append((d.title(), score, abcd.get(f'{d}_recommendations', '') or ''))
        if passing_dims:
            L.append(f"Passing: {', '.join(passing_dims)}")
        for fd, fs, fr in failing_dims:
            fix = _sanitize_abcd_recommendation_for_doc(fr)[:150] if fr else 'Needs improvement'
            L.append(f"- {fd} ({fs}/25) - {fix}")
        L.append("")
    else:
        L.append("### Section 20: ABCD Score")
        L.append("")
        L.append("ABCD Score: NOT RUN")
        L.append("")
    
    # DB ID for Section 20
    if abcd:
        L.append(f"DB ID (abcd_scores): {abcd.get('id', 'N/A')}")
    L.append("")

    # ═══════════════════════════════════════════════════════
    # SECTION 21: LINGUISTIC CONTEXT
    # ═══════════════════════════════════════════════════════
    L.append("### Section 21: Linguistic Context")
    L.append("")
    ctx_score = query_url(cur, "SELECT * FROM context_map_scores WHERE audit_id = ? AND page_url = ?",
                          audit_id, page_url)
    if ctx_score:
        overall = ctx_score.get('overall_score', 0) or 0
        grade = ctx_score.get('grade', 'N/A')
        found = ctx_score.get('found', 0) or 0
        total = ctx_score.get('total', 0) or 0
        score_id = ctx_score.get('id', '')
        category_scores_raw = ctx_score.get('category_scores', '') or '{}'
        weak_categories = []
        try:
            parsed_scores = json.loads(category_scores_raw) if isinstance(category_scores_raw, str) else category_scores_raw
            if isinstance(parsed_scores, dict):
                for cat_name, cat_data in parsed_scores.items():
                    pct = cat_data.get('coverage_pct', 100) if isinstance(cat_data, dict) else 100
                    weak_categories.append((cat_name, pct))
                weak_categories.sort(key=lambda x: x[1])
        except Exception:
            weak_categories = []

        L.append(f"- Overall score: {overall:.0f}%")
        L.append(f"- Grade: {grade}")
        L.append(f"- Coverage: {found}/{total} linguistic elements found")
        if str(grade).upper() in ('D', 'F'):
            page_slug = page_url.rstrip('/').split('/')[-1]
            L.append(f"- {page_slug} page semantic gaps: missing terms and sample usage listed below.")
        if weak_categories:
            pretty = []
            for cat_name, pct in weak_categories[:3]:
                pretty.append(f"{cat_name.replace('_', ' ').title()} ({pct:.0f}%)")
            L.append(f"- Weak categories: {', '.join(pretty)}")

        # Get gaps from context_map_gaps via score_id
        if score_id:
            cur.execute("""SELECT * FROM context_map_gaps WHERE score_id = ? AND status = 'pending'
                          ORDER BY priority ASC""", (score_id,))
            gaps = [dict(r) for r in cur.fetchall()]
        else:
            gaps = []

        show_count = 8 if grade in ('D', 'F') else 3
        if gaps:
            L.append("")
            L.append(f"**Missing Terms (top {min(show_count, len(gaps))}):**")
            for g in gaps[:show_count]:
                L.append(f"- **\"{g.get('term', '?')}\"** ({g.get('category', '')})")
                sample = _clean_ai_slop_display_text(g.get('sample_sentence', ''))
                if sample:
                    L.append(f"  Sample: \"{sample[:200]}\"")
                L.append(f"  DB ID: {g.get('id', '')}")

        L.append("")
        L.append(f"- DB ID (context_map_scores): {score_id}")
        last_id = gaps[show_count - 1].get('id') if gaps and len(gaps) >= show_count else (gaps[-1].get('id') if gaps else None)
        L.append(f"{_truncation_prompt(audit_id, domain, 'linguistic context gap rows', min(show_count, len(gaps)), len(gaps), last_id) if gaps else _full_section_prompt(audit_id, domain, 'linguistic context gap rows')}")
    else:
        L.append("Linguistic Context data not found for this page.")
    L.append("")

    # ═══════════════════════════════════════════════════════
    # SECTION 22: GEO SCORE (conditional: < 50)
    # ═══════════════════════════════════════════════════════
    geo = query_url(cur, "SELECT * FROM geo_scores WHERE audit_id = ? AND page_url = ?",
                    audit_id, page_url)
    if geo:
        geo_score = geo.get('overall_score', 100) or 100
        if geo_score < 50:
            L.append("### Section 22: GEO Score")
            L.append("")
            L.append(f"- GEO Score: {geo_score}/100")

            # Find weakest dimension from notes JSON
            notes_json = geo.get('notes', '') or ''
            weakest = None
            try:
                notes = json.loads(notes_json)
                dims = {}
                for key in ['evidence_citations', 'entity_authority', 'structured_data',
                             'conversational', 'readability', 'ai_access', 'trust_metadata']:
                    if key in notes:
                        d = notes[key]
                        dims[key] = d.get('score', 0) / max(d.get('max', 1), 1) * 100
                if dims:
                    weakest_key = min(dims, key=dims.get)
                    weakest = (weakest_key.replace('_', ' ').title(), dims[weakest_key])
            except:
                pass

            if weakest:
                L.append(f"- Weakest: {weakest[0]} ({weakest[1]:.0f}%)")
            if geo_score < 30:
                L.append("- **Priority GEO fix**")
            L.append(f"- DB ID: {geo.get('id', '')}")
            L.append(f"- {_full_section_prompt(audit_id, domain, 'full GEO breakdown for this page')}")
            L.append("")

    # ═══════════════════════════════════════════════════════
    # SECTION 23: THIN CONTENT (conditional)
    # ═══════════════════════════════════════════════════════
    thin = query_url(cur, "SELECT * FROM thin_content WHERE audit_id = ? AND url = ?",
                     audit_id, page_url)
    if thin:
        L.append("### Section 23: Thin Content Flag")
        L.append("")
        L.append(f"- THIN CONTENT: {thin.get('word_count', 0)} words (target: 800+)")
        L.append(f"- Boilerplate: {thin.get('boilerplate_pct', 0)}% | Unique: {thin.get('unique_content_pct', 0)}%")
        rec = thin.get('recommendation', '')
        if rec:
            L.append(f"- Recommendation: {sanitize_content(rec)}")
        L.append(f"- DB ID: {thin.get('id', '')}")
        tid = task_fn('HIGH', f"Fix thin content ({thin.get('word_count', 0)} words) - {path}", 23)
        L.append(f"- Task: {tid}")
        L.append("")

    # ═══════════════════════════════════════════════════════
    # SECTION 24: WIDGET/ELEMENTOR (conditional: >20 widgets)
    # ═══════════════════════════════════════════════════════
    widget = query_url(cur, "SELECT * FROM widget_detection WHERE audit_id = ? AND url = ?",
                       audit_id, page_url)
    if widget and (widget.get('widgets_found', 0) or 0) > 20:
        L.append("### Section 24: Widget/Elementor Optimization")
        L.append("")
        L.append(f"- Page builder: {widget.get('page_builder', 'Unknown')}")
        L.append(f"- Widgets found: {widget.get('widgets_found', 0)}")
        rec = widget.get('recommendation', '')
        if rec:
            L.append(f"- {sanitize_content(rec)}")
        L.append(f"- DB ID: {widget.get('id', '')}")
        tid = task_fn('LOW', f"Reduce widget count - {path}", 24)
        L.append(f"- Task: {tid}")
        L.append("")

    # ═══════════════════════════════════════════════════════
    # SECTION 25: CONTENT DISPOSITION SUMMARY (conditional)
    # ═══════════════════════════════════════════════════════
    if disposition in ('REWRITE', 'MERGE', 'REDIRECT', 'PRUNE'):
        L.append("### Section 25: Content Disposition")
        L.append("")
        display_disposition = 'Substantial rewrite recommended' if disposition == 'REWRITE' else disposition.title()
        L.append(f"- Disposition: **{display_disposition}**")
        if disp_reason:
            clean_reason = sanitize_content(disp_reason)
            clean_reason = clean_reason.replace('Major content overhaul needed', 'This page needs substantial content improvement')
            L.append(f"- Reason: {clean_reason}")
        if disposition == 'MERGE' and disp:
            merge_target = disp.get('merge_target_url', '') or disp.get('target_url', '')
            if merge_target:
                L.append(f"- Merge target: {merge_target}")
        L.append(f"- DB ID: {disp.get('id', '') if disp else ''}")
        L.append("")

    # ═══════════════════════════════════════════════════════
    # SECTION 26: PAGE CONSOLIDATION (conditional)
    # ═══════════════════════════════════════════════════════
    consol = []
    for v in url_variants(page_url):
        cur.execute("""SELECT * FROM consolidation_recommendations 
                       WHERE audit_id = ? AND (primary_url = ? OR secondary_url = ?)
                       AND recommendation_type IN ('merge', 'review')
                       ORDER BY similarity_score DESC""",
                    (audit_id, v, v))
        for r in cur.fetchall():
            consol.append(dict(r))
        if consol:
            break

    # Also check page_similarities — but only treat 97%+ as real near-duplicates.
    # Embedding cosine similarity is naturally high (88-95%) for same-domain pages
    # with similar tone/entities. The meaningful threshold for "this is literally a duplicate"
    # is 0.97+, not 0.90.
    DUPLICATE_EMBEDDING_THRESHOLD = 0.97
    sims = []
    for v in url_variants(page_url):
        cur.execute("""SELECT * FROM page_similarities 
                       WHERE audit_id = ? AND (page1_url = ? OR page2_url = ?) AND similarity_score >= ?
                       ORDER BY similarity_score DESC""",
                    (audit_id, v, v, DUPLICATE_EMBEDDING_THRESHOLD))
        for r in cur.fetchall():
            sims.append(dict(r))
        if sims:
            break
    
    # Deduplicate: if a URL pair is already in `consol`, don't show it again from `sims`.
    consol_pairs = set()
    for c in consol:
        pair = tuple(sorted([
            normalize_url(c.get('primary_url', '') or ''),
            normalize_url(c.get('secondary_url', '') or ''),
        ]))
        consol_pairs.add(pair)
    
    sims_unique = []
    for s in sims:
        pair = tuple(sorted([
            normalize_url(s.get('page1_url', '') or ''),
            normalize_url(s.get('page2_url', '') or ''),
        ]))
        if pair not in consol_pairs:
            sims_unique.append(s)
            consol_pairs.add(pair)

    if consol or sims_unique:
        L.append("### Section 26: Page Consolidation")
        L.append("")
        total_matches = len(consol) + len(sims_unique)
        L.append(f"CONSOLIDATION FLAG: This page has {total_matches} near-duplicate(s).")
        L.append("Note: 'match %' is content similarity from the consolidation analyzer. Embedding-only matches below 97% are excluded because same-site pages naturally score 88-95% due to shared tone, entities, and domain vocabulary.")
        L.append("")

        shown = 0
        for i, c in enumerate(consol[:5], 1):
            other = c['secondary_url'] if normalize_url(c['primary_url']) == normalize_url(page_url) else c['primary_url']
            L.append(f"{i}. {c.get('similarity_score', 0)*100:.0f}% content match -> {get_page_path(other)}")
            L.append(f"   Recommendation: {c.get('recommendation_type', 'review').upper()}")
            reason = sanitize_content(c.get('reason', ''))[:200]
            if reason:
                L.append(f"   Reason: {reason}")
            L.append(f"   DB ID (consolidation_recommendations): {c.get('id', '')}")
            shown = i

        for j, s in enumerate(sims_unique[:3], shown + 1):
            other = s['page2_url'] if normalize_url(s['page1_url']) == normalize_url(page_url) else s['page1_url']
            L.append(f"{j}. {s.get('similarity_score', 0)*100:.0f}% embedding similarity -> {get_page_path(other)}")
            L.append(f"   Recommendation: REVIEW (very high embedding score)")
            L.append(f"   DB ID (page_similarities): {s.get('id', '')}")

        if total_matches > 8:
            shown_matches = min(total_matches, 8)
            last_id = None
            if shown_matches:
                if shown_matches <= len(consol):
                    last_id = consol[shown_matches - 1].get('id')
                elif sims_unique:
                    sim_index = shown_matches - len(consol) - 1
                    if 0 <= sim_index < len(sims_unique):
                        last_id = sims_unique[sim_index].get('id')
            L.append(f"\nShowing top matches. {_truncation_prompt(audit_id, domain, 'page consolidation matches', shown_matches, total_matches, last_id)}")
        L.append("")

    # ═══════════════════════════════════════════════════════
    # SECTION 27: PRIORITY SUMMARY
    # ═══════════════════════════════════════════════════════
    page_tasks = [t for t in [] ]  # We'll build from the task log
    # Actually collect from the page_recs
    L.append("### Section 27: Priority Summary")
    L.append("")
    # Group recs by priority
    by_prio = defaultdict(list)
    filtered_page_recs = [r for r in page_recs if _is_displayable_content_rec(r, crawl, content_rel)]
    for r in filtered_page_recs:
        p = (r.get('priority', '') or 'medium').upper()
        by_prio[p].append(sanitize_title(r.get('title', 'Unnamed')))
    for p in ['CRITICAL', 'HIGH', 'MEDIUM', 'LOW']:
        items = by_prio.get(p, [])
        if items:
            cleaned_items = []
            for item in items[:5]:
                item = item.replace('Minor E-E-A-T enhancements', 'Add stronger E-E-A-T signals')
                item = item.replace('Complete content rewrite required', 'Targeted content overhaul needed')
                cleaned_items.append(item)
            L.append(f"- **{p}:** {', '.join(cleaned_items)}" + (f' (+{len(items)-5} more)' if len(items) > 5 else ''))
    if not by_prio:
        L.append("- No outstanding recommendations for this page")
    L.append("")

    # ═══════════════════════════════════════════════════════
    # SECTION 28: DATA SOURCE COVERAGE
    # ═══════════════════════════════════════════════════════
    # Three status types:
    #   DATA PRESENT  — table ran and has data for this page
    #   NOT APPLICABLE — filter-only table (empty row = page passed the filter, no data expected)
    #   NO DATA       — tool should have run but didn't
    L.append("### Section 28: Data Source Coverage")
    L.append("")
    
    # PageRank check: pagerank column may be tiny but still valid (e.g. 0.00036)
    # so we check if we have a row at all, not just pagerank > 0
    has_pagerank_row = False
    for v in url_variants(page_url):
        if cur.execute("SELECT 1 FROM pagerank_scores WHERE audit_id=? AND url=?", (audit_id, v)).fetchone():
            has_pagerank_row = True
            break
    
    # GA4 check: stores URLs as paths, not full URLs
    page_path = get_page_path(page_url)
    has_ga4 = False
    if ga4:
        has_ga4 = True
    else:
        # Re-check using path form
        if cur.execute("SELECT 1 FROM ga4_metrics WHERE audit_id=? AND url=?", (audit_id, page_path)).fetchone():
            has_ga4 = True
    
    # FILTER_ONLY tables: absence means the page passed the filter — NOT a data gap
    # - thin_content: only rows for thin pages
    # - consolidation_recommendations: only rows for near-duplicate pairs
    # - entity_gaps: only rows for pages with entity gaps
    # - keyword_page_map: only for tracked keywords, not every page has one
    # - url_inspections: runs on subset of pages (GSC limited)
    filter_only_tables = {'thin_content', 'consolidation_recommendations', 'entity_gaps',
                          'keyword_page_map', 'url_inspections'}
    
    sources = [
        ('crawl_pages', bool(crawl), 'data'),
        ('pagerank_scores', has_pagerank_row, 'data'),
        ('keyword_page_map', bool(kw_map), 'filter'),
        ('page_entities', bool(entities), 'data'),
        ('entity_gaps', bool(entity_gaps), 'filter'),
        ('semantic_triples', bool(triples_present or triples_missing), 'data'),
        ('content_rewrites', bool(rewrites), 'data'),
        ('recommendations', bool(page_recs), 'data'),
        ('schema_validation', bool(schema), 'data'),
        ('qrg_scores', bool(qrg), 'data'),
        ('abcd_scores', bool(abcd), 'data'),
        ('content_dispositions', bool(disp), 'data'),
        ('content_relevance', bool(content_rel), 'data'),
        ('context_map_scores', bool(ctx_score), 'data'),
        ('geo_scores', bool(geo), 'data'),
        ('url_inspections', bool(url_insp), 'filter'),
        ('ga4_metrics', has_ga4, 'data'),
        ('internal_link_depth', bool(ld), 'data'),
        ('consolidation_recommendations', bool(consol), 'filter'),
        ('thin_content', bool(thin), 'filter'),
        ('implementation_actions', bool(impl_actions), 'filter'),
    ]
    for table, has_data, kind in sources:
        if has_data:
            if table == 'implementation_actions' and impl_actions:
                families_present = sorted(set(ia.get('action_family', '?') for ia in impl_actions))
                L.append(f"- \u2705 {table} ({len(impl_actions)} actions: {', '.join(families_present)})")
            else:
                L.append(f"- \u2705 {table}")
        elif kind == 'filter':
            L.append(f"- \u2705 {table} (filter-only: page not flagged)")
        else:
            L.append(f"- \u26a0\ufe0f {table} (missing — tool did not run for this page)")
    L.append("")

    L.extend(["---", ""])
    return L


# ═══════════════════════════════════════════════════════════════════
# HELPERS
# ═══════════════════════════════════════════════════════════════════

def _extract_how(details):
    """Extract HOW section from WHAT/WHY/HOW formatted details."""
    if not details:
        return ''
    how_match = re.search(r'HOW:\s*(.*?)(?:\n(?:WHAT|WHY):|$)', details, re.DOTALL | re.IGNORECASE)
    if how_match:
        how = how_match.group(1).strip()
        how = re.sub(r'^\s*\u2022\s*', '', how, flags=re.MULTILINE)
        if len(how) > 400:
            how = how[:397] + '...'
        return how
    clean = details.replace('WHAT:', '').replace('WHY:', '').replace('HOW:', '').strip()
    if len(clean) > 200:
        clean = clean[:197] + '...'
    return clean


def _find_candidate_pages_for_keywords(cur, audit_id, keywords):
    """Return candidate existing pages that plausibly cover the given keywords."""
    candidates = []
    seen = set()
    for kw in keywords:
        slug_kw = kw.lower().replace(' ', '-')
        rows = cur.execute(
            """
            SELECT DISTINCT cp.url, cp.title, cp.h1, pc.page_type,
                   CASE
                     WHEN lower(cp.url) LIKE '%' || ? || '%' THEN 3
                     WHEN lower(cp.title) LIKE '%' || ? || '%' THEN 2
                     WHEN lower(cp.h1) LIKE '%' || ? || '%' THEN 2
                     WHEN lower(cp.paragraphs) LIKE '%' || ? || '%' THEN 1
                     WHEN lower(cp.meta_description) LIKE '%' || ? || '%' THEN 1
                     ELSE 0
                   END AS match_score
            FROM crawl_pages cp
            LEFT JOIN page_classifications pc
              ON pc.audit_id = cp.audit_id AND pc.url = cp.url
            WHERE cp.audit_id = ?
              AND (
                lower(cp.url) LIKE '%' || ? || '%'
                OR lower(cp.title) LIKE '%' || ? || '%'
                OR lower(cp.h1) LIKE '%' || ? || '%'
                OR lower(cp.paragraphs) LIKE '%' || ? || '%'
                OR lower(cp.meta_description) LIKE '%' || ? || '%'
              )
            ORDER BY match_score DESC, cp.url
            LIMIT 5
            """,
            (slug_kw, kw.lower(), kw.lower(), kw.lower(), kw.lower(), audit_id, slug_kw, kw.lower(), kw.lower(), kw.lower(), kw.lower())
        ).fetchall()
        for row in rows:
            d = dict(row)
            key = d.get('url')
            if key and key not in seen:
                seen.add(key)
                candidates.append(d)
    return candidates


def _extract_keyword_list(text):
    if not text:
        return []
    m = re.search(r'keywords?[^:]*:\s*(.+)$', text, re.IGNORECASE)
    if not m:
        return []
    tail = m.group(1).strip()
    parts = [p.strip().strip('.').strip('"') for p in tail.split(',')]
    return [p for p in parts if p]


def _format_content_strategy_rec(cur, audit_id, rec):
    """Render topical/content-strategy recs with candidate-page verification before new-page creation."""
    title = sanitize_title(rec.get('title', ''))
    details = rec.get('details', '') or ''
    how = _extract_how(details)
    how_clean = sanitize_content(how)

    weak_or_existing = any(token in title.lower() for token in ('weak-page-', 'rank-boost-', 'ctr-')) or 'url:' in details.lower()
    explicit_missing = any(token in details.lower() for token in ('no target page', 'mapped to non-existent pages', 'no dedicated page ranks'))
    keywords = _extract_keyword_list(how_clean)
    candidates = _find_candidate_pages_for_keywords(cur, audit_id, keywords) if keywords else []

    lines = [f"- **{title}**"]

    if weak_or_existing:
        lines.append("  Strengthen or retarget the existing relevant page before considering any new page creation.")
        if how_clean:
            lines.append(f"  Evidence: {how_clean[:300]}")
    elif explicit_missing and candidates:
        best = candidates[0]
        page_type = best.get('page_type') or 'unclassified page'
        lines.append(f"  Existing candidate found: {best.get('url')} ({page_type}). Review this page before creating anything new.")
        if how_clean:
            lines.append(f"  Evidence: {how_clean[:300]}")
    elif explicit_missing:
        lines.append("  No direct candidate service/product page was found by slug, title, H1, body, or meta match. Consider a new page only if manual review also finds no viable existing target.")
        if how_clean:
            lines.append(f"  Evidence: {how_clean[:300]}")
    else:
        if how_clean:
            lines.append(f"  {how_clean[:300]}")

    lines.append(f"  DB ID: {rec.get('id', '')}")
    return lines


def _page_context_blob(crawl_row, content_rel=None):
    crawl_row = crawl_row or {}
    parts = [
        crawl_row.get('url', ''),
        crawl_row.get('title', ''),
        crawl_row.get('h1', ''),
        crawl_row.get('meta_description', ''),
    ]
    if content_rel:
        parts.append(content_rel.get('primary_keyword', ''))
    return ' '.join(str(p or '') for p in parts).lower()


def _is_offtopic_legal_text(text, crawl_row=None, content_rel=None):
    lowered = (text or '').lower()
    legal_markers = [
        'criminal defense', 'criminal case', 'criminal charges', 'arraignment',
        'plea bargaining', 'trial procedures', 'shareholder lawsuits',
        'fiduciary duty', 'law firm', 'attorney', 'legal process',
        'legal issues', 'legal disputes', 'ethical considerations',
    ]
    broad_legal_terms = [
        ' legal ', ' compliance', ' contracts', ' contract ', ' corporate governance',
        ' regulations', ' regulatory', ' liabilities', ' lawsuit', ' lawsuits',
    ]
    has_legal_signal = any(m in lowered for m in legal_markers) or any(t in f' {lowered} ' for t in broad_legal_terms)
    if not has_legal_signal:
        return False
    context = _page_context_blob(crawl_row, content_rel)
    valid_context_terms = [
        'law', 'legal', 'attorney', 'criminal', 'defense', 'compliance',
        'regulation', 'contract', 'governance', 'litigation', 'lawsuit',
    ]
    return not any(term in context for term in valid_context_terms)


def _is_displayable_content_rec(rec, crawl_row=None, content_rel=None):
    if _is_generic_rec(rec):
        return False
    text = ' '.join([
        str(rec.get('title', '') or ''),
        str(rec.get('details', '') or ''),
        str(rec.get('replace_text', '') or ''),
    ])
    if (rec.get('source_tool') == 'content_relevance_analyzer' or (rec.get('category') or '') == 'content_relevance') and _is_offtopic_legal_text(text, crawl_row, content_rel):
        return False
    return True


def _parse_h2_plan(text):
    raw = (text or '').strip()
    if not raw:
        return []
    if not re.search(r'##\s*H2:\s*', raw, flags=re.IGNORECASE):
        fallback_lines = [line.strip().strip('"') for line in raw.splitlines() if line.strip()]
        return [{'title': sanitize_content(line), 'brief': '', 'words': ''} for line in fallback_lines if sanitize_content(line)]
    items = []
    normalized = re.sub(r'\s+', ' ', raw)
    parts = re.split(r'##\s*H2:\s*', normalized, flags=re.IGNORECASE)
    for block in parts[1:]:
        block = block.strip()
        title_part, brief_part = block, ''
        word_target = ''
        title_part = re.split(r'\bBRIEF:|\bWORDS?:|\bINCLUDE:', block, 1, flags=re.IGNORECASE)[0]
        brief_match = re.search(r'\bBRIEF:(.*?)(?=\bWORDS?:|\bINCLUDE:|$)', block, flags=re.IGNORECASE)
        if brief_match:
            brief_part = brief_match.group(1).strip()
        words_match = re.search(r'\bWORDS?:(.*?)(?=\bINCLUDE:|$)', block, flags=re.IGNORECASE)
        if words_match:
            word_target = words_match.group(1).strip()
        brief_clean = brief_part.strip()
        title_clean = sanitize_content(title_part.strip().strip('"'))
        if title_clean:
            items.append({
                'title': title_clean,
                'brief': sanitize_content(brief_clean),
                'words': sanitize_content(word_target),
            })
    return items


def _parse_current_h2_block(text):
    raw = (text or '').strip()
    if not raw:
        return []
    lines = [re.sub(r'^[-*\d.)\s]+', '', line).strip(' "') for line in raw.splitlines()]
    return [line for line in lines if line]


def _normalize_h2_compare(text):
    clean = sanitize_content(text or '')
    clean = re.sub(r'\s+', ' ', clean).strip(' "')
    return clean.lower()


TEMPLATE_H2_HEADINGS = {
    'california professionals: request a consultation',
    'california professionals request a consultation',
    'featured in',
    'professionals we have helped',
    'professionals we have helped',
    'our areas of expertise',
}


def _is_template_h2_heading(text):
    normalized = _normalize_h2_compare(text)
    normalized_no_punct = re.sub(r'[^a-z0-9\s]+', '', normalized)
    normalized_no_punct = re.sub(r'\s+', ' ', normalized_no_punct).strip()
    return (
        normalized in TEMPLATE_H2_HEADINGS
        or normalized_no_punct in TEMPLATE_H2_HEADINGS
        or normalized in V53_TEMPLATE_NAV_H2
        or normalized in V53_TEMPLATE_PROOF_H2
        or normalized in V53_TEMPLATE_CTA_H2
        or normalized_no_punct in V53_TEMPLATE_NAV_H2
        or normalized_no_punct in V53_TEMPLATE_PROOF_H2
        or normalized_no_punct in V53_TEMPLATE_CTA_H2
    )


def _filter_template_h2_strings(items):
    return [item for item in (items or []) if not _is_template_h2_heading(item)]


def _filter_template_h2_plan(items):
    return [item for item in (items or []) if not _is_template_h2_heading((item or {}).get('title', ''))]


def _h2_rewrite_pair_objects(current_items, proposed_items):
    current_clean = _filter_template_h2_strings([sanitize_content(item).strip() for item in (current_items or []) if sanitize_content(item).strip()])
    proposed_clean = [sanitize_content((item or {}).get('title', '')).strip() for item in _filter_template_h2_plan(proposed_items or []) if sanitize_content((item or {}).get('title', '')).strip()]
    if not current_clean and not proposed_clean:
        return []

    matcher = difflib.SequenceMatcher(
        a=[_normalize_h2_compare(item) for item in current_clean],
        b=[_normalize_h2_compare(item) for item in proposed_clean],
    )
    pairs = []

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == 'equal':
            continue

        before_chunk = current_clean[i1:i2]
        after_chunk = proposed_clean[j1:j2]
        pair_count = min(len(before_chunk), len(after_chunk))

        for idx in range(pair_count):
            before = before_chunk[idx]
            after = after_chunk[idx]
            if _normalize_h2_compare(before) == _normalize_h2_compare(after):
                continue
            pairs.append({'kind': 'replace', 'find': before, 'replace': after})

        # Keep additions explicit in the detailed H2 block. They do not map to a current heading row.
        for after in after_chunk[pair_count:]:
            pairs.append({'kind': 'add', 'find': '', 'replace': after})

    return pairs


def _render_h2_rewrite_pairs(current_items, proposed_items, page_h1='', body_text=''):
    lines = []
    change_num = 1
    for pair in _h2_rewrite_pair_objects(current_items, proposed_items):
        safe, unsafe_reason = _v53_h2_rewrite_is_safe(pair.get('find', ''), pair.get('replace', ''), page_h1, body_text)
        if not safe:
            lines.append(f"> **SUPPRESSED UNSAFE H2 CHANGE:** \"{pair.get('find', '')}\" → \"{pair.get('replace', '')}\"")
            lines.append(f"> **WHY:** {unsafe_reason}")
            continue
        if pair.get('kind') == 'replace':
            lines.append(f"> **{change_num}. FIND THIS H2:** \"{pair['find']}\"")
            lines.append(f"> **REPLACE WITH THIS H2:** \"{pair['replace']}\"")
        elif pair.get('kind') == 'add':
            lines.append(f"> **{change_num}. ADD THIS NEW H2:** \"{pair['replace']}\"")
        change_num += 1
    return lines


BAD_REWRITE_PATTERNS = [
    r"unlock your",
    r"competitive landscape",
    r"personalized approach",
    r"leadership journey",
    r"reach new heights",
    r"thrive in today'?s",
    r"world-class",
]


def _keyword_token_overlap(text, keyword):
    text_tokens = {t for t in re.findall(r"[a-z0-9]+", (text or '').lower()) if len(t) >= 3}
    keyword_tokens = {t for t in re.findall(r"[a-z0-9]+", (keyword or '').lower()) if len(t) >= 3}
    keyword_tokens -= {'service', 'services', 'page', 'pages'}
    if not keyword_tokens:
        return True
    return len(text_tokens & keyword_tokens) >= max(1, min(2, len(keyword_tokens)))


def _opening_rewrite_is_displayable(rewrite_text, brand, primary_keyword=''):
    lowered = (rewrite_text or '').lower()
    if not lowered:
        return False
    if brand and brand.lower() not in lowered:
        return False
    if primary_keyword and not _keyword_token_overlap(lowered, primary_keyword):
        return False
    return not any(re.search(pattern, lowered) for pattern in BAD_REWRITE_PATTERNS)


def _normalize_reason_why(reason):
    reason_clean = sanitize_content(reason or '')
    if not reason_clean:
        return ''
    lower = reason_clean.lower()
    if 'h2 content plan' in lower or 'section briefs' in lower or 'word counts' in lower or 'entity targets' in lower:
        return 'SEO H2 rewrite to simplify the heading structure and align the section topics with page intent.'
    if 'llm-generated meta with cta + benefit' in lower:
        return 'SEO meta description rewrite to improve keyword alignment, click appeal, and search intent match.'
    if 'llm-generated keyword-first h1' in lower or 'keyword-first h1' in lower:
        return 'SEO H1 rewrite to put the main topic up front and make the page intent clearer.'
    if 'keyword-first' in lower:
        return 'SEO rewrite to lead with the main topic and make the page intent clearer in search results.'
    if 'llm-generated opening with brand semantic triple' in lower:
        return 'SEO rewrite to strengthen the brand-service semantic triple and align the opening with the target keyword.'
    if 'pagerank math selected' in lower or 'contextual equity' in lower:
        return 'This page has a related in-body context for the target topic, but it does not yet include a grounded internal link there.'
    if 'no safe exact body-text match' in lower or 'no safe exact in-content match' in lower:
        return 'The current body copy does not contain a clean in-text reference for this link yet, so the link needs a more specific contextual placement.'
    if any(token in lower for token in ['openai api', 'gpt-4', 'gpt-5', 'llm-generated', 'llm generated']):
        return 'SEO rewrite generated to improve topical alignment, clarity, and page intent match.'
    return reason_clean

def _is_generic_rec(rec):
    """Return True if this is a generic/filler recommendation."""
    title = (rec.get('title', '') or '').lower()
    generic_phrases = [
        'add faq section',
        'add content sections',
        'add content section: faq',
        'reduce html bloat',
        'add og tags',
        'open graph',
        'text-to-html ratio',
        'minify css',
        'externalize inline',
        'expand ',
    ]
    for phrase in generic_phrases:
        if phrase in title:
            return True
    return False


if __name__ == '__main__':
    sys.exit(main())
