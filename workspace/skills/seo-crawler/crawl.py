"""

SEO Technical Crawler — Zero-LLM data collection

Modeled after Screaming Frog core features.

Crawls a site and saves raw technical SEO data for later analysis.



Usage: python crawl.py <domain> [--max-pages 50] [--output clients/] [--urls "url1,url2,url3"] [--render]



Version History:

  V1.0  2026-02-13  Original crawler (urllib, static HTML)

  V1.1  2026-02-16  --googlebot flag

  V1.2  2026-02-20  Better heading order, rels, contact links

  V1.3  2026-03-07  --resolve-image-dimensions flag

  V2.0  2026-03-10  requests.Session + UA rotation (stealth mode)

  V2.1  2026-03-13  --render flag (Playwright headless JS rendering, accordion expansion)

  V2.2  2026-03-18  HTML storage in separate database (data/crawl_data.db)

"""



__version__ = "2.2"



import urllib.request

import urllib.error

import json

import ssl

import sys

import io

import os

import re

import time

import socket

import argparse

import random

import warnings

import sqlite3

import gzip
import atexit

import uuid

import html

from html.parser import HTMLParser

from datetime import datetime

from urllib.parse import urljoin, urlparse

# URL normalization — strips www, forces https, etc.
# Module-level canonical domain — set by main crawl function after detection.
# Used by _normalize_url so all URL normalization respects www preference.
_canonical_domain = None

try:
    _script_dir = os.path.dirname(os.path.abspath(__file__))
    sys.path.insert(0, os.path.join(_script_dir, '..', '..'))
    from tools.url_utils import normalize_url as _raw_normalize_url, normalize_for_dedup as _dedup_url
    
    def _normalize_url(url):
        """Wrapper that passes module-level _canonical_domain to url_utils."""
        return _raw_normalize_url(url, canonical_domain=_canonical_domain)
    
except ImportError:
    def _normalize_url(url):
        """Normalize URL. If url_utils import failed, basic fallback.
        Respects _canonical_domain if set (www vs non-www)."""
        if not url or not isinstance(url, str):
            return url
        if _canonical_domain:
            # url_utils.normalize_url wasn't imported, do it inline
            from urllib.parse import urlparse as _up
            parsed = _up(url.strip())
            netloc = parsed.netloc.lower() if parsed.netloc else ''
            if not netloc:
                return url
            uses_www = _canonical_domain.startswith('www.')
            if uses_www:
                if not netloc.startswith('www.'):
                    netloc = f'www.{netloc}'
            else:
                if netloc.startswith('www.'):
                    netloc = netloc[4:]
            path = parsed.path or '/'
            result = f'https://{netloc}{path}'
            if parsed.query:
                result += f'?{parsed.query}'
            return result
        # No canonical detected yet — basic fallback
        if url and isinstance(url, str):
            url = url.replace('://www.', '://')
        return url
    def _dedup_url(url):
        """Fallback dedup: strip trailing slash for comparison only."""
        u = _normalize_url(url)
        if u and len(u) > 1 and u.endswith('/'):
            u = u.rstrip('/')
        return u

import xml.etree.ElementTree as ET

from collections import Counter



try:

    from curl_cffi import requests as _curl_cffi_requests

    _HAS_CURL_CFFI = True

except ImportError:

    _HAS_CURL_CFFI = False



try:

    import requests as _requests_lib

    _HAS_REQUESTS = True

except ImportError:

    _HAS_REQUESTS = False



try:

    from PIL import Image

except Exception:

    Image = None



# Suppress InsecureRequestWarning when SSL verification is disabled

warnings.filterwarnings('ignore', message='Unverified HTTPS request')



try:

    sys.stdout.reconfigure(encoding='utf-8')

except AttributeError:

    # Python < 3.7 fallback

    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', line_buffering=True)



# ─── HTML Parser ───────────────────────────────────────────────



SKIP_TAGS = frozenset(['script', 'style', 'noscript', 'svg', 'path'])

NAV_TAGS = frozenset(['nav', 'footer', 'header'])

VOID_TAGS = frozenset(['area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'param', 'source', 'track', 'wbr'])

HIDDEN_CONTAINER_KEYWORDS = frozenset([
    'age-gate', 'age_gate', 'agegate', 'modal', 'popup', 'pop-up', 'overlay',
    'cookie', 'consent', 'gdpr', 'recaptcha', 'captcha', 'lightbox', 'drawer',
    'offcanvas', 'off-canvas', 'screen-reader-response', 'sr-only',
])


def _hidden_context_reason(tag, attrs):

    """Return a reason when an element is likely hidden/non-content boilerplate.

    This intentionally catches both truly hidden elements (display:none,
    aria-hidden, hidden attr) and common overlay/modal containers such as age
    gates. Google can still see this source text, but downstream page-content
    recommendations should not treat it as the page's real H1/H2/body copy.
    """

    attrs = attrs or {}
    style = (attrs.get('style') or '').replace(' ', '').lower()
    if 'display:none' in style:
        return 'inline style display:none'
    if 'visibility:hidden' in style:
        return 'inline style visibility:hidden'
    if attrs.get('hidden') is not None:
        return 'hidden attribute'
    if str(attrs.get('aria-hidden', '')).lower() == 'true':
        return 'aria-hidden=true'

    ident = ' '.join(str(attrs.get(k, '')) for k in ('id', 'class', 'role', 'data-modal', 'data-popup')).lower()
    if any(keyword in ident for keyword in HIDDEN_CONTAINER_KEYWORDS):
        return 'overlay/modal/hidden-container keyword'
    return None



class SEOHTMLParser(HTMLParser):

    def __init__(self):

        super().__init__()

        # Title

        self.title = ''

        self.in_title = False

        # Meta

        self.meta_tags = []

        self.og_tags = {}

        self.canonical = None

        # Headings

        self.h1s = []

        self.h2s = []

        self.h3s = []

        self.h4s = []

        self.heading_sequence = []  # ordered [{level:'h2', text:'...'}]

        self._in_heading = None  # 'h1','h2','h3','h4' or None

        self.hidden_heading_candidates = []  # headings inside hidden/modal/overlay contexts

        # Hidden text can be nested inside an otherwise visible heading, e.g.
        # <h1><span class="sr-only">Hidden H1</span></h1>. Track those
        # fragments separately so they do not pollute the visible heading text.
        self._heading_hidden_text_parts = []

        self._heading_hidden_contexts = []

        self._hidden_depth = 0

        self._hidden_start_stack = []

        self._hidden_context_stack = []

        # Links

        self.links = []          # all links with anchor text

        self._in_link = False

        self._current_link = None

        # Images

        self.images = []

        # Scripts / styles

        self.scripts = []

        self.stylesheets = []

        self.hreflang = []

        # JSON-LD

        self.json_ld = []

        self.in_json_ld = False

        self.json_ld_buf = ''

        # Body text extraction

        self.paragraphs = []     # list of paragraph texts

        self._in_p = False

        self._p_text = ''

        # Full body text (excluding nav/footer/header/script/style)

        self.body_text_parts = []

        # Section mapping: which H2 each paragraph belongs under

        self._current_h2 = None

        self.sections = []       # [{h2: str, paragraphs: [str]}]

        # Skip tracking

        self._skip_depth = 0     # depth inside skip tags (script/style/svg)

        self._nav_depth = 0      # depth inside nav/footer/header

        self._nav_context = []   # stack tracking which nav tags we're in ('nav','header','footer')
        self._aside_depth = 0    # depth inside aside tags (sidebar context)

        # General text buffer

        self._current_text = ''

        # Domain for link classification

        self.domain = ''

        # Classified links

        self.internal_links = []   # [{url, anchor, rel, nofollow}]

        self.external_links = []   # [{url, anchor, rel, nofollow}]

        self.contact_links = []    # tel/mailto links

        self.placeholder_links = []  # # links



    def set_domain(self, domain):

        self.domain = domain.replace('www.', '')



    def handle_starttag(self, tag, attrs):

        attrs_dict = dict(attrs)

        hidden_reason = _hidden_context_reason(tag, attrs_dict)

        track_hidden_context = tag not in VOID_TAGS

        if track_hidden_context:

            self._hidden_start_stack.append(hidden_reason)

        if track_hidden_context and hidden_reason:

            self._hidden_depth += 1

            self._hidden_context_stack.append({

                'tag': tag,

                'id': attrs_dict.get('id', ''),

                'class': attrs_dict.get('class', ''),

                'reason': hidden_reason,

            })

        

        # Track skip regions

        if tag in SKIP_TAGS:

            self._skip_depth += 1

            # JSON-LD detection

            if tag == 'script' and attrs_dict.get('type') == 'application/ld+json':

                self.in_json_ld = True

                self.json_ld_buf = ''

            elif tag == 'script' and attrs_dict.get('src'):

                self.scripts.append(attrs_dict['src'])

            return

        

        if tag in NAV_TAGS:

            self._nav_depth += 1

            self._nav_context.append(tag)

            return

        

        if tag == 'aside':

            self._aside_depth += 1

            return

        

        if self._skip_depth > 0:

            return

        

        # Title

        if tag == 'title':

            self.in_title = True

            self._current_text = ''

        

        # Headings

        elif tag in ('h1', 'h2', 'h3', 'h4'):

            self._in_heading = tag

            self._current_text = ''

            self._heading_hidden_text_parts = []

            self._heading_hidden_contexts = []

        

        # Meta tags

        elif tag == 'meta':

            self.meta_tags.append(attrs_dict)

            prop = attrs_dict.get('property', '')

            if prop.startswith('og:'):

                self.og_tags[prop] = attrs_dict.get('content', '')

        

        # Link tags (stylesheets, canonical)

        elif tag == 'link':

            rel = attrs_dict.get('rel', '')

            href = attrs_dict.get('href', '')

            hreflang = attrs_dict.get('hreflang', '')

            if 'canonical' in rel:

                self.canonical = href

            if 'stylesheet' in rel and href:

                self.stylesheets.append(href)

            if 'alternate' in rel and hreflang and href:

                self.hreflang.append({'hreflang': hreflang, 'href': href})

        

        # Anchor tags

        elif tag == 'a':

            href = attrs_dict.get('href', '')

            if href and not href.startswith('javascript:'):

                rel = attrs_dict.get('rel', '')

                # Determine link location based on current context

                if self._nav_depth > 0 and self._nav_context:

                    # Inside nav/header/footer tags

                    if 'nav' in self._nav_context:

                        link_location = 'nav'

                    elif 'header' in self._nav_context:

                        link_location = 'header'

                    elif 'footer' in self._nav_context:

                        link_location = 'footer'

                    else:

                        link_location = self._nav_context[-1]  # fallback to last nav tag

                elif self._aside_depth > 0:

                    # Inside aside tag (sidebar)

                    link_location = 'sidebar'

                else:

                    # Main content area

                    link_location = 'body'

                

                self._in_link = True

                self._current_link = {

                    'href': href,

                    'text': '',

                    'rel': rel,

                    'nofollow': 'nofollow' in rel,

                    'target': attrs_dict.get('target', ''),

                    'title': attrs_dict.get('title', ''),

                    'location': link_location,

                }

        

        # Images

        elif tag == 'img':

            self.images.append({

                'src': attrs_dict.get('src', attrs_dict.get('data-src', '')),

                'alt': attrs_dict.get('alt', None),

                'title': attrs_dict.get('title', ''),

                'loading': attrs_dict.get('loading', ''),

                'width': attrs_dict.get('width', ''),

                'height': attrs_dict.get('height', ''),

            })

        

        # Paragraphs

        elif tag == 'p' and self._nav_depth == 0:

            self._in_p = True

            self._p_text = ''



    def handle_endtag(self, tag):

        closing_hidden_depth = self._hidden_depth

        hidden_reason = self._hidden_start_stack.pop() if self._hidden_start_stack else None

        if hidden_reason:

            self._hidden_depth = max(0, self._hidden_depth - 1)

            if self._hidden_context_stack:

                self._hidden_context_stack.pop()

        # Skip region tracking

        if tag in SKIP_TAGS:

            self._skip_depth = max(0, self._skip_depth - 1)

            if tag == 'script' and self.in_json_ld:

                self.in_json_ld = False

                try:

                    self.json_ld.append(json.loads(self.json_ld_buf))

                except Exception:

                    if self.json_ld_buf.strip():

                        self.json_ld.append({'_raw': self.json_ld_buf, '_error': 'parse failed'})

            return

        

        if tag in NAV_TAGS:

            self._nav_depth = max(0, self._nav_depth - 1)

            if self._nav_context:

                self._nav_context.pop()

            return

        

        if tag == 'aside':

            self._aside_depth = max(0, self._aside_depth - 1)

            return

        

        if self._skip_depth > 0:

            return

        

        # Title

        if tag == 'title' and self.in_title:

            self.in_title = False

            self.title = self._current_text.strip()

        

        # Headings

        elif tag in ('h1', 'h2', 'h3', 'h4') and self._in_heading == tag:

            text = ' '.join(self._current_text.split()).strip()

            hidden_text = ' '.join(''.join(self._heading_hidden_text_parts).split()).strip()

            hidden_context = self._heading_hidden_contexts[-1] if self._heading_hidden_contexts else {}

            self._in_heading = None

            self._heading_hidden_text_parts = []

            self._heading_hidden_contexts = []

            if hidden_text:

                self.hidden_heading_candidates.append({

                    'level': tag,

                    'text': hidden_text,

                    'reason': hidden_context.get('reason') or hidden_reason or 'hidden descendant',

                    'ancestor_tag': hidden_context.get('tag', ''),

                    'ancestor_id': hidden_context.get('id', ''),

                    'ancestor_class': hidden_context.get('class', ''),

                })

            if (self._hidden_depth > 0 or closing_hidden_depth > 0) and text:

                context = self._hidden_context_stack[-1] if self._hidden_context_stack else {}

                self.hidden_heading_candidates.append({

                    'level': tag,

                    'text': text,

                    'reason': context.get('reason') or hidden_reason or 'hidden ancestor',

                    'ancestor_tag': context.get('tag', ''),

                    'ancestor_id': context.get('id', ''),

                    'ancestor_class': context.get('class', ''),

                })

                return

            if not text:

                return

            if tag == 'h1':

                self.h1s.append(text)

            elif tag == 'h2':

                self.h2s.append(text)

                self._current_h2 = text

                self.sections.append({'h2': text, 'paragraphs': []})

            elif tag == 'h3':

                self.h3s.append(text)

            elif tag == 'h4':

                self.h4s.append(text)

            self.heading_sequence.append({'level': tag, 'text': text})

        

        # Links

        elif tag == 'a' and self._in_link and self._current_link:

            self._current_link['text'] = ' '.join(self._current_link['text'].split()).strip()

            self.links.append(self._current_link)

            self._in_link = False

            self._current_link = None

        

        # Paragraphs

        elif tag == 'p' and self._in_p:

            self._in_p = False

            text = ' '.join(self._p_text.split()).strip()

            if len(text) > 20:  # Skip trivially short paragraphs

                self.paragraphs.append(text)

                if self.sections:

                    self.sections[-1]['paragraphs'].append(text)

                elif self._current_h2 is None:

                    # Paragraphs before any H2 (intro)

                    if not self.sections or self.sections[0].get('h2') != '__intro__':

                        self.sections.insert(0, {'h2': '__intro__', 'paragraphs': []})

                    self.sections[0]['paragraphs'].append(text)



    def handle_data(self, data):

        # JSON-LD

        if self.in_json_ld:

            self.json_ld_buf += data

            return

        

        if self._skip_depth > 0:

            return

        

        if self._hidden_depth > 0:

            if self._in_heading:

                self._heading_hidden_text_parts.append(data)

                if self._hidden_context_stack:

                    self._heading_hidden_contexts.append(self._hidden_context_stack[-1].copy())

            return

        # Title / visible heading text

        if self.in_title or self._in_heading:

            self._current_text += data

        

        # Link anchor text

        if self._in_link and self._current_link:

            self._current_link['text'] += data

        

        # Paragraph text

        if self._in_p and self._nav_depth == 0:

            self._p_text += data

        

        # Body text (excluding nav/header/footer)

        if self._nav_depth == 0:

            stripped = data.strip()

            if stripped:

                self.body_text_parts.append(stripped)



    def classify_links(self, base_url):

        for link in self.links:

            href = self._sanitize_href(link.get('href', ''))

            if not href:

                continue

            full = urljoin(base_url, href)

            parsed = urlparse(full)

            clean_netloc = parsed.netloc.replace('www.', '')

            entry = {

                'url': full,

                'anchor': link['text'],

                'rel': link['rel'],

                'nofollow': link['nofollow'],

                'location': link.get('location', 'body'),

            }

            if parsed.scheme in ('tel', 'mailto'):

                self.contact_links.append(entry)

            elif href.startswith('#') or parsed.fragment:

                # keep placeholder/hash links visible for audits

                self.placeholder_links.append(entry)

                if self.domain in clean_netloc:

                    self.internal_links.append(entry)

            elif self.domain in clean_netloc:

                self.internal_links.append(entry)

            else:

                if parsed.scheme in ('http', 'https'):

                    self.external_links.append(entry)



    def _sanitize_href(self, href):

        """Normalize malformed href attributes before classification.

        This strips editor/plugin junk accidentally appended after the real URL,
        like tabs, quotes, or helper prose such as "Internal Link Suggestion...".
        """

        if not href or not isinstance(href, str):

            return ''

        href = html.unescape(href).strip()

        if not href:

            return ''

        href = href.replace('\r', ' ').replace('\n', ' ').replace('\t', ' ')

        href = href.split()[0]

        href = href.split('"', 1)[0].split("'", 1)[0]

        return href.strip()



    def get_body_text(self):

        return ' '.join(self.body_text_parts)



    def get_word_count(self):

        text = self.get_body_text()

        return len(text.split()) if text else 0





# ─── Fetch helpers ─────────────────────────────────────────────



CHROME_UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'

GOOGLEBOT_UA = 'Mozilla/5.0 (compatible; Googlebot/2.1; +[URL_REDACTED])'



# Realistic browser UA rotation pool (Reddit scraper pattern)

_UA_POOL = [

    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',

    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',

    'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:134.0) Gecko/20100101 Firefox/134.0',

    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:134.0) Gecko/20100101 Firefox/134.0',

    'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',

    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36',

]



_active_ua = CHROME_UA

_RESOLVE_IMAGE_DIMENSIONS = False

_IMAGE_DIMENSIONS_MAX_PER_PAGE = 20



# ─── Session-based HTTP layer (Reddit scraper pattern) ─────────

_session = None  # initialized in main() or on first use



def _get_session():

    """Get or create the persistent requests.Session with browser-like headers."""

    global _session

    if _session is None and _HAS_REQUESTS:

        _session = _requests_lib.Session()

        # Only advertise brotli if the decoder is available

        try:

            import brotli  # noqa: F401

            _accept_enc = 'gzip, deflate, br'

        except ImportError:

            _accept_enc = 'gzip, deflate'

        _session.headers.update({

            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8',

            'Accept-Language': 'en-US,en;q=0.9',

            'Accept-Encoding': _accept_enc,

            'Connection': 'keep-alive',

            'Upgrade-Insecure-Requests': '1',

            'Sec-Fetch-Dest': 'document',

            'Sec-Fetch-Mode': 'navigate',

            'Sec-Fetch-Site': 'none',

            'Sec-Fetch-User': '?1',

        })

    return _session



def _rotate_ua():

    """Pick a random UA from the pool (or use active_ua if Googlebot mode)."""

    if _active_ua == GOOGLEBOT_UA:

        return GOOGLEBOT_UA

    return random.choice(_UA_POOL)





def parse_robots_disallows(robots_body, user_agent='*'):

    """Parse robots.txt and return list of disallowed paths for given user-agent."""

    if not robots_body:

        return []

    disallows = []

    active = False

    for line in robots_body.split('\n'):

        line = line.split('#')[0].strip()  # Remove comments

        if line.lower().startswith('user-agent:'):

            ua = line.split(':', 1)[1].strip().lower()

            active = (ua == user_agent.lower() or ua == '*')

        elif active and line.lower().startswith('disallow:'):

            path = line.split(':', 1)[1].strip()

            if path:

                disallows.append(path)

    return disallows





def is_blocked_by_robots(url, disallowed_paths):

    """Check if a URL path matches any robots.txt Disallow rule."""

    parsed = urlparse(url)

    path = parsed.path

    for rule in disallowed_paths:

        if rule.endswith('*'):

            if path.startswith(rule[:-1]):

                return True

        elif path == rule or path.startswith(rule):

            return True

    return False





_RENDER_JS = False  # Set by --render flag

_pw_browser = None

_pw_playwright = None



def _get_rendered_html(url, timeout=30):

    """Use Playwright to get fully rendered HTML (after JS execution).

    Opens all accordions, expands all tabs, waits for dynamic content."""

    global _pw_browser, _pw_playwright

    try:

        if _pw_browser is None:

            from playwright.sync_api import sync_playwright

            _pw_playwright = sync_playwright().start()

            _pw_browser = _pw_playwright.chromium.launch(headless=True)

        

        page = _pw_browser.new_page(

            user_agent=_rotate_ua(),

            viewport={'width': 1920, 'height': 1080}

        )

        start = time.time()

        

        # Navigate and wait for network idle

        page.goto(url, wait_until='networkidle', timeout=timeout * 1000)

        

        # Expand all accordions/tabs — click anything that looks like an accordion trigger

        try:

            # Common accordion patterns: [data-toggle], [aria-expanded=false], .accordion-header, details>summary

            accordion_selectors = [

                '[data-toggle="collapse"]',

                '[aria-expanded="false"]',

                'button.accordion-button',

                '.accordion-header',

                '.accordion-trigger',

                'details:not([open]) > summary',

                '.tab-link:not(.active)',

                '.elementor-tab-title',  # Elementor accordions

                '.wp-block-details:not([open]) > summary',  # WP block

            ]

            for selector in accordion_selectors:

                elements = page.query_selector_all(selector)

                for el in elements[:50]:  # Cap at 50 to prevent infinite loops

                    try:

                        el.click()

                        page.wait_for_timeout(200)  # Brief pause for animation

                    except Exception:

                        pass

        except Exception:

            pass  # Accordion expansion is best-effort

        

        # Wait a moment for any final renders

        page.wait_for_timeout(500)

        

        # Get the full rendered HTML

        body = page.content()

        elapsed = time.time() - start

        

        # Get status from response

        page.close()

        

        return 200, {}, body, elapsed, None, len(body.encode('utf-8')), []

        

    except Exception as e:

        return 0, {}, '', 0, f"Render error: {str(e)}", 0, []



def fetch_url(url, timeout=15, follow_redirects=True):

    """Fetch a URL and return (status, headers, body, response_time, error, size, redirect_chain)

    

    Uses requests.Session with UA rotation and browser-like headers (Reddit scraper pattern).

    Falls back to urllib if requests is not available.

    """

    start = time.time()

    redirect_chain = []

    

    # ─── Top-tier: curl_cffi (Chrome TLS fingerprint — bypasses WAFs) ───

    # NOTE: curl_cffi does NOT populate resp.history even with allow_redirects=True.

    # We must manually follow redirects to capture the full chain.

    if _HAS_CURL_CFFI:

        try:

            ua = _rotate_ua()

            current_url = url

            max_hops = 10  # safety cap

            

            for _ in range(max_hops):

                resp = _curl_cffi_requests.get(

                    current_url, impersonate='chrome', timeout=timeout,

                    allow_redirects=False, verify=False

                )

                

                if resp.status_code in (301, 302, 303, 307, 308):

                    location = resp.headers.get('Location', resp.headers.get('location', ''))

                    if not location:

                        break

                    # Resolve relative redirects

                    if not location.startswith('http'):

                        from urllib.parse import urljoin

                        location = urljoin(current_url, location)

                    redirect_chain.append({

                        'url': current_url,

                        'status': resp.status_code,

                        'location': location,

                    })

                    current_url = location

                else:

                    # Final destination

                    if redirect_chain:

                        redirect_chain.append({'url': current_url, 'status': resp.status_code, 'location': None})

                    break

            

            elapsed = time.time() - start

            

            body_text = resp.text

            body_size = len(resp.content)

            # curl_cffi returns lowercase header keys; normalize to title-case for compatibility

            raw_headers = dict(resp.headers)

            headers = {}

            for k, v in raw_headers.items():

                # "content-type" -> "Content-Type", "x-cache" -> "X-Cache"

                headers['-'.join(part.capitalize() for part in k.split('-'))] = v

            

            return resp.status_code, headers, body_text, elapsed, None, body_size, redirect_chain

            

        except Exception as e:

            elapsed = time.time() - start

            return 0, {}, '', elapsed, str(e), 0, redirect_chain

    

    session = _get_session()

    

    # ─── Secondary: requests.Session (stealth mode) ───

    if session is not None:

        try:

            ua = _rotate_ua()

            session.headers['User-Agent'] = ua

            

            resp = session.get(url, timeout=timeout, verify=False, allow_redirects=follow_redirects)

            elapsed = time.time() - start

            

            # Build redirect chain from response history

            for r in resp.history:

                redirect_chain.append({

                    'url': r.url,

                    'status': r.status_code,

                    'location': r.headers.get('Location', '')

                })

            if redirect_chain:

                redirect_chain.append({'url': resp.url, 'status': resp.status_code, 'location': None})

            

            # Get body text (requests handles decompression automatically)

            body_text = resp.text

            body_size = len(resp.content)

            headers = dict(resp.headers)

            

            return resp.status_code, headers, body_text, elapsed, None, body_size, redirect_chain

            

        except Exception as e:

            elapsed = time.time() - start

            return 0, {}, '', elapsed, str(e), 0, redirect_chain

    

    # ─── Fallback: urllib (if requests not installed) ───

    try:

        ctx = ssl.create_default_context()

        try:

            import certifi

            ctx.load_verify_locations(certifi.where())

        except ImportError:

            pass

        

        class RedirectHandler(urllib.request.HTTPRedirectHandler):

            def redirect_request(self, req, fp, code, msg, headers, newurl):

                redirect_chain.append({'url': req.full_url, 'status': code, 'location': newurl})

                return super().redirect_request(req, fp, code, msg, headers, newurl)

        

        opener = urllib.request.build_opener(

            RedirectHandler,

            urllib.request.HTTPSHandler(context=ctx)

        )

        

        req = urllib.request.Request(url, headers={'User-Agent': _active_ua})

        try:

            resp = opener.open(req, timeout=timeout)

        except (ssl.SSLError, urllib.error.URLError) as ssl_err:

            if 'CERTIFICATE_VERIFY_FAILED' in str(ssl_err) or 'SSL' in str(ssl_err):

                ctx_nv = ssl.create_default_context()

                ctx_nv.check_hostname = False

                ctx_nv.verify_mode = ssl.CERT_NONE

                opener2 = urllib.request.build_opener(

                    RedirectHandler,

                    urllib.request.HTTPSHandler(context=ctx_nv)

                )

                resp = opener2.open(req, timeout=timeout)

            else:

                raise

        

        body = resp.read()

        elapsed = time.time() - start

        headers = dict(resp.headers)

        try:

            body_text = body.decode('utf-8', errors='replace')

        except Exception:

            body_text = ''

        

        if redirect_chain:

            redirect_chain.append({'url': resp.url, 'status': resp.status, 'location': None})

        

        return resp.status, headers, body_text, elapsed, None, len(body), redirect_chain

    

    except urllib.error.HTTPError as e:

        elapsed = time.time() - start

        return e.code, dict(e.headers) if e.headers else {}, '', elapsed, str(e), 0, redirect_chain

    except Exception as e:

        elapsed = time.time() - start

        return 0, {}, '', elapsed, str(e), 0, redirect_chain





def check_ssl(domain):

    """Check SSL certificate details"""

    try:

        ctx = ssl.create_default_context()

        with ctx.wrap_socket(socket.socket(), server_hostname=domain) as s:

            s.settimeout(10)

            s.connect((domain, 443))

            cert = s.getpeercert()

            return {

                'valid': True,

                'issuer': dict(x[0] for x in cert.get('issuer', [])),

                'subject': dict(x[0] for x in cert.get('subject', [])),

                'expires': cert.get('notAfter', ''),

                'san': [x[1] for x in cert.get('subjectAltName', [])]

            }

    except Exception as e:

        return {'valid': False, 'error': str(e)}





def fetch_binary_url(url, timeout=15):

    """Fetch URL as bytes (for image dimension resolution).

    

    Uses requests.Session when available, falls back to urllib.

    """

    session = _get_session()

    

    # ─── Primary: requests.Session ───

    if session is not None:

        try:

            session.headers['User-Agent'] = _rotate_ua()

            resp = session.get(url, timeout=timeout, verify=False)

            return resp.status_code, dict(resp.headers), resp.content, None

        except Exception as e:

            return 0, {}, b'', str(e)

    

    # ─── Fallback: urllib ───

    try:

        ctx = ssl.create_default_context()

        try:

            import certifi

            ctx.load_verify_locations(certifi.where())

        except ImportError:

            pass



        req = urllib.request.Request(url, headers={'User-Agent': _active_ua})

        try:

            resp = urllib.request.urlopen(req, timeout=timeout, context=ctx)

        except (ssl.SSLError, urllib.error.URLError) as ssl_err:

            if 'CERTIFICATE_VERIFY_FAILED' in str(ssl_err) or 'SSL' in str(ssl_err):

                ctx_nv = ssl.create_default_context()

                ctx_nv.check_hostname = False

                ctx_nv.verify_mode = ssl.CERT_NONE

                resp = urllib.request.urlopen(req, timeout=timeout, context=ctx_nv)

            else:

                raise

        data = resp.read()

        return resp.status, dict(resp.headers), data, None

    except Exception as e:

        return 0, {}, b'', str(e)





def parse_svg_dimensions(svg_bytes):

    """Parse width/height from SVG bytes via XML attrs or viewBox."""

    try:

        txt = svg_bytes.decode('utf-8', errors='ignore')

        root = ET.fromstring(txt)

        w = root.attrib.get('width')

        h = root.attrib.get('height')



        def _to_num(v):

            if not v:

                return None

            m = re.search(r'(\d+(?:\.\d+)?)', str(v))

            if not m:

                return None

            return int(float(m.group(1)))



        wi = _to_num(w)

        hi = _to_num(h)

        if wi and hi:

            return wi, hi



        vb = root.attrib.get('viewBox')

        if vb:

            parts = re.split(r'[\s,]+', vb.strip())

            if len(parts) == 4:

                try:

                    return int(float(parts[2])), int(float(parts[3]))

                except Exception:

                    pass

        return None, None

    except Exception:

        return None, None





def resolve_image_dimensions(image_url):

    """Resolve natural image dimensions for raster/SVG images."""

    status, headers, blob, err = fetch_binary_url(image_url)

    if status != 200 or not blob:

        return None, None, err or f'Status {status}'



    ctype = (headers.get('Content-Type', '') or '').lower()

    # SVG path

    if 'image/svg' in ctype or image_url.lower().endswith('.svg'):

        w, h = parse_svg_dimensions(blob)

        if w and h:

            return w, h, None

        return None, None, 'SVG dimensions not found'



    # Raster path via PIL

    if Image is None:

        return None, None, 'Pillow not installed'

    try:

        import io

        im = Image.open(io.BytesIO(blob))

        return int(im.width), int(im.height), None

    except Exception as e:

        return None, None, str(e)





def parse_sitemap(url, max_urls=10000, _seen=None, depth=0, max_depth=5):

    """Parse sitemap.xml and return list of URLs"""

    if _seen is None:
        _seen = set()

    if url in _seen:
        return {'found': True, 'type': 'duplicate_sitemap', 'urls': [], 'total_urls': 0}

    _seen.add(url)

    if depth > max_depth:
        return {'found': False, 'error': f'Max sitemap depth reached at {url}', 'urls': []}

    status, headers, body, _, error, _, _ = fetch_url(url)

    if status != 200 or not body:

        return {'found': False, 'url': url, 'error': error or f'Status {status}', 'urls': []}

    

    urls = []

    try:

        root = ET.fromstring(body)

        ns = {'sm': '[URL_REDACTED]'}

        

        # Check if it's a sitemap index

        sitemaps = root.findall('.//sm:sitemap/sm:loc', ns)

        if sitemaps:

            sub_urls = []

            parsed_sitemaps = []

            for sm in sitemaps:

                sm_url = sm.text.strip() if sm.text else ''

                if not sm_url:

                    continue

                if len(sub_urls) >= max_urls:

                    break

                sub_result = parse_sitemap(
                    sm_url,
                    max_urls=max_urls - len(sub_urls),
                    _seen=_seen,
                    depth=depth + 1,
                    max_depth=max_depth,
                )

                parsed_sitemaps.append({
                    'url': sm_url,
                    'found': sub_result.get('found', False),
                    'type': sub_result.get('type'),
                    'total_urls': sub_result.get('total_urls', len(sub_result.get('urls', []))),
                    'error': sub_result.get('error'),
                })

                sub_urls.extend(sub_result.get('urls', []))

            return {
                'found': True,
                'url': url,
                'type': 'sitemap_index',
                'sub_sitemaps': len(sitemaps),
                'parsed_sitemaps': parsed_sitemaps,
                'urls': sub_urls[:max_urls],
                'total_urls': len(sub_urls),
            }

        

        # Regular sitemap

        for url_elem in root.findall('.//sm:url', ns):

            loc = url_elem.find('sm:loc', ns)

            lastmod = url_elem.find('sm:lastmod', ns)

            if loc is not None:

                entry = {'loc': loc.text}

                if lastmod is not None:

                    entry['lastmod'] = lastmod.text

                urls.append(entry)

        

        return {'found': True, 'url': url, 'type': 'sitemap', 'urls': [u['loc'] for u in urls[:max_urls]], 'total_urls': len(urls), 'has_lastmod': any('lastmod' in u for u in urls)}

    except Exception as e:

        return {'found': False, 'error': str(e), 'raw_snippet': body[:500]}





def diagnose_redirect_chain(chain, original_url):

    """Diagnose a redirect chain for SEO problems.

    

    Returns a dict with:

      - hop_count: number of redirects (not counting final landing)

      - status_codes: list of HTTP status codes per hop

      - severity: 'ok' (1 hop) / 'warning' (2-3 hops) / 'critical' (4+ hops)

      - is_loop: True if redirect loop detected

      - has_mixed_types: True if chain mixes 301 and 302

      - has_302: True if any temporary redirects (link equity risk)

      - chain_patterns: list of detected patterns (http_to_https, www_to_nonwww, etc.)

      - equity_risk: 'none' / 'low' / 'medium' / 'high'

      - issues: list of human-readable issue descriptions

      - recommendation: what to fix

    """

    if not chain:

        return {'hop_count': 0, 'severity': 'none', 'issues': []}

    

    # Hops = all entries except the final landing page

    hops = [h for h in chain if h.get('location')]  # hops that redirect somewhere

    hop_count = len(hops)

    status_codes = [h['status'] for h in hops]

    

    issues = []

    chain_patterns = []

    

    # --- Detect redirect loop ---

    # Use exact URLs (don't strip trailing slash — that hides real differences)

    urls_seen = []

    is_loop = False

    for h in chain:

        u = h['url']

        if u in urls_seen:

            is_loop = True

            break

        urls_seen.append(u)

    

    if is_loop:

        issues.append('REDIRECT LOOP DETECTED — URL redirects back to itself. Google will abandon crawling.')

    

    # --- Severity based on hop count ---

    if hop_count == 0:

        severity = 'none'

    elif hop_count == 1:

        severity = 'ok'

    elif hop_count <= 3:

        severity = 'warning'

        issues.append(f'{hop_count} redirect hops — each hop wastes crawl budget and slows page load.')

    else:

        severity = 'critical'

        issues.append(f'{hop_count} redirect hops — Google follows max 5 hops per crawl attempt. Risk of incomplete crawling.')

    

    # --- Mixed 301/302 detection ---

    has_301 = any(s == 301 for s in status_codes)

    has_302 = any(s in (302, 307) for s in status_codes)

    has_mixed = has_301 and has_302

    

    if has_mixed:

        issues.append('Mixed 301 + 302 redirects in same chain — confuses search engines about permanence. Link equity may not pass correctly.')

    

    if has_302 and not has_mixed:

        issues.append('302 (temporary) redirect detected — search engines may not pass full PageRank. Use 301 if this is a permanent move.')

    

    # --- Detect chain patterns ---

    for h in hops:

        src = h['url']

        dst = h.get('location', '')

        if not dst:

            continue

        

        src_lower = src.lower()

        dst_lower = dst.lower()

        

        # http → https

        if src_lower.startswith('http://') and dst_lower.startswith('https://'):

            if 'http_to_https' not in chain_patterns:

                chain_patterns.append('http_to_https')

        

        # www → non-www or vice versa

        from urllib.parse import urlparse as _urlparse

        src_parsed = _urlparse(src)

        dst_parsed = _urlparse(dst)

        if src_parsed.netloc.startswith('www.') and not dst_parsed.netloc.startswith('www.'):

            if 'www_to_nonwww' not in chain_patterns:

                chain_patterns.append('www_to_nonwww')

        elif not src_parsed.netloc.startswith('www.') and dst_parsed.netloc.startswith('www.'):

            if 'nonwww_to_www' not in chain_patterns:

                chain_patterns.append('nonwww_to_www')

        

        # trailing slash normalization

        if src_parsed.path.rstrip('/') == dst_parsed.path.rstrip('/') and src_parsed.netloc == dst_parsed.netloc:

            if src_parsed.path != dst_parsed.path:

                if 'trailing_slash' not in chain_patterns:

                    chain_patterns.append('trailing_slash')

        

        # Different path = content migration / page move

        if src_parsed.path.rstrip('/') != dst_parsed.path.rstrip('/'):

            if 'content_move' not in chain_patterns:

                chain_patterns.append('content_move')

    

    if len(chain_patterns) > 1 and hop_count > 1:

        issues.append(f'Multi-pattern chain ({", ".join(chain_patterns)}) — these should be consolidated into a single direct redirect to the final URL.')

    

    # --- Link equity risk ---

    if is_loop:

        equity_risk = 'critical'

    elif has_mixed or hop_count >= 4:

        equity_risk = 'high'

    elif has_302 or hop_count >= 2:

        equity_risk = 'medium'

    elif hop_count == 1 and has_301:

        equity_risk = 'low'

    else:

        equity_risk = 'none'

    

    # --- Recommendation ---

    if is_loop:

        recommendation = 'URGENT: Fix redirect loop immediately. Remove circular redirect so URL resolves to a final page.'

    elif hop_count >= 2:

        final_url = chain[-1]['url'] if chain else original_url

        recommendation = f'Update redirect to point directly from {original_url} → {final_url} (eliminate intermediate hops).'

    elif has_302:

        recommendation = 'Change 302 to 301 if this is a permanent redirect, to ensure full PageRank transfer.'

    else:

        recommendation = None

    

    return {

        'hop_count': hop_count,

        'status_codes': status_codes,

        'severity': severity,

        'is_loop': is_loop,

        'has_mixed_types': has_mixed,

        'has_302': has_302,

        'chain_patterns': chain_patterns,

        'equity_risk': equity_risk,

        'issues': issues,

        'recommendation': recommendation,

    }





def crawl_page(url, domain):

    """Crawl a single page and extract SEO data (Screaming Frog-style)"""

    if _RENDER_JS:

        status, headers, body, response_time, error, size, redirect_chain = _get_rendered_html(url)

    else:

        status, headers, body, response_time, error, size, redirect_chain = fetch_url(url)

    

    result = {

        'url': _normalize_url(url),

        'status': status,

        'response_time_s': round(response_time, 3),

        'size_bytes': size,

        'error': error,

    }

    

    # Store raw HTML for later DB insertion (but don't include in JSON output)

    if status == 200 and body:

        result['_raw_html'] = body

    

    # Redirect chain + diagnosis

    if redirect_chain:

        result['redirect_chain'] = redirect_chain

        result['final_url'] = redirect_chain[-1]['url'] if redirect_chain else url

        result['redirect_diagnosis'] = diagnose_redirect_chain(redirect_chain, url)

    

    # Use final resolved URL as the stored URL when it's just a trailing slash redirect

    final_url = result.get('final_url', url)

    from urllib.parse import urlparse

    req_parsed = urlparse(url)

    final_parsed = urlparse(final_url)

    req_path = req_parsed.path.rstrip('/')

    final_path = final_parsed.path.rstrip('/')

    if final_url != url and req_path == final_path and req_parsed.netloc == final_parsed.netloc:

        # Trailing slash redirect — use the server's canonical URL

        result['url'] = _normalize_url(final_url)

    elif final_path and req_path and final_path != req_path and status == 200:

        result['is_redirect'] = True

        result['redirected_from'] = url

        result['redirected_to'] = final_url

    

    # CATCH-ALL: Any page with a multi-hop redirect chain is a redirect stub.

    # If we have 2+ hops, this URL resolved through at least one redirect.

    # Mark it as redirect and exclude from page analysis.

    redirect_chain = result.get('redirect_chain', [])

    if not result.get('is_redirect') and isinstance(redirect_chain, list) and len(redirect_chain) > 1:

        result['is_redirect'] = True

        result['redirect_reason'] = result.get('redirect_reason') or 'redirect_chain'

        result['redirected_from'] = redirect_chain[0].get('url', url)

        result['redirected_to'] = redirect_chain[-1].get('url', final_url)

        # Still return basic info but flag it — don't process as full page

        return result

    

    if status != 200 or not body:

        return result

    

    # Content type check

    content_type = headers.get('Content-Type', '')

    result['content_type'] = content_type

    if 'text/html' not in content_type.lower():

        result['is_html'] = False

        return result

    result['is_html'] = True

    

    # Parse HTML

    parser = SEOHTMLParser()

    parser.set_domain(domain)

    try:

        parser.feed(body)

        parser.classify_links(url)

    except Exception as e:

        result['parse_error'] = str(e)

        return result

    

    # ─── Title ───

    result['title'] = parser.title

    result['title_length'] = len(parser.title)

    result['title_pixel_width'] = None  # Would need font metrics

    

    # ─── Meta Description ───

    meta_desc = next((m.get('content', '') for m in parser.meta_tags if m.get('name', '').lower() == 'description'), '')

    result['meta_description'] = meta_desc

    result['meta_description_length'] = len(meta_desc)

    

    # ─── Meta Robots ───

    result['meta_robots'] = next((m.get('content', '') for m in parser.meta_tags if m.get('name', '').lower() == 'robots'), '')

    result['indexable'] = 'noindex' not in result['meta_robots'].lower() if result['meta_robots'] else True

    result['is_nofollow'] = 'nofollow' in result['meta_robots'].lower() if result['meta_robots'] else False

    result['is_noindex'] = 'noindex' in result['meta_robots'].lower() if result['meta_robots'] else False

    

    # ─── Index Status Summary ───

    # Computed later in main() after robots.txt check; initialize here

    result['index_status'] = 'indexable'  # default, may be overridden

    if result['is_noindex']:

        result['index_status'] = 'noindex'

    elif result['is_nofollow']:

        result['index_status'] = 'nofollow'

    

    # ─── Canonical ───

    result['canonical'] = parser.canonical

    result['self_referencing_canonical'] = (

        parser.canonical is not None and 

        _dedup_url(parser.canonical) == _dedup_url(url)

    )

    # Canonical mismatch = page serves content but canonical points elsewhere.

    # This is a duplicate the dev forgot to 301 redirect.

    # Mark as redirect so every downstream tool skips it automatically.

    if (not result.get('is_redirect')

            and parser.canonical

            and not result['self_referencing_canonical']

            and _dedup_url(parser.canonical) != _dedup_url(url)): 

        result['is_redirect'] = True

        result['redirect_reason'] = 'canonical_mismatch'

        result['redirected_from'] = url

        result['redirected_to'] = parser.canonical

    

    # ─── Headings ───

    result['h1s'] = parser.h1s

    result['h1_count'] = len(parser.h1s)

    result['h2s'] = parser.h2s

    result['h2_count'] = len(parser.h2s)

    result['h3s'] = parser.h3s

    result['h3_count'] = len(parser.h3s)

    result['h4s'] = parser.h4s

    result['h4_count'] = len(parser.h4s)

    result['heading_sequence'] = parser.heading_sequence

    result['hidden_heading_candidates'] = parser.hidden_heading_candidates

    result['hidden_heading_candidates_count'] = len(parser.hidden_heading_candidates)

    

    # ─── Body Text & Paragraphs ───

    body_text = parser.get_body_text()

    result['word_count'] = parser.get_word_count()

    result['body_text'] = body_text
    
    # ─── Crawler Sanity Gate ───
    # If word_count == 0 AND status_code == 200, this is suspect.
    # Retry once with SOAX proxy and re-parse.
    if result['word_count'] == 0 and status == 200:
        print(f"⚠️  Suspect crawl data: {url} returned 0 words on status 200. Retrying with proxy...")
        
        # Retry with SOAX proxy
        SOAX_PROXY_URL = "http://package-255977-sessionid-DFTZqieJqn3xmdox-sessionlength-300:[EMAIL_REDACTED]:5000"
        proxies = {
            'http': SOAX_PROXY_URL,
            'https': SOAX_PROXY_URL
        }
        
        try:
            import requests
            resp = requests.get(url, proxies=proxies, timeout=15, verify=False)
            if resp.status_code == 200 and resp.text:
                # Re-parse with proxy content
                proxy_parser = HTMLParser()
                proxy_parser.set_domain(domain)
                proxy_parser.feed(resp.text)
                proxy_word_count = proxy_parser.get_word_count()
                
                if proxy_word_count > 0:
                    print(f"✅ Proxy retry successful: {proxy_word_count} words found")
                    # Update results with proxy data
                    result['word_count'] = proxy_word_count
                    result['body_text'] = proxy_parser.get_body_text()
                    # Update other parser-dependent fields
                    result['h1s'] = proxy_parser.h1s
                    result['h1_count'] = len(proxy_parser.h1s)
                    result['h2s'] = proxy_parser.h2s
                    result['h2_count'] = len(proxy_parser.h2s)
                    result['h3s'] = proxy_parser.h3s
                    result['h3_count'] = len(proxy_parser.h3s)
                    result['h4s'] = proxy_parser.h4s
                    result['h4_count'] = len(proxy_parser.h4s)
                    result['heading_sequence'] = proxy_parser.heading_sequence
                    result['paragraphs'] = proxy_parser.paragraphs
                    # Store proxy HTML
                    if status == 200:
                        result['_raw_html'] = resp.text
                else:
                    print(f"⚠️  Proxy retry still returned 0 words")
                    result['crawl_suspect'] = True
            else:
                print(f"⚠️  Proxy retry failed: status {resp.status_code}")
                result['crawl_suspect'] = True
        except Exception as e:
            print(f"⚠️  Proxy retry error: {e}")
            result['crawl_suspect'] = True
    
        # If still 0 words after retry, mark as suspect
        if result['word_count'] == 0:
            result['crawl_suspect'] = True

    

    # Fallback: if no <p> paragraphs extracted but page has body text,

    # reconstruct paragraphs from body_text_parts (handles pages built

    # with <span>/<div> instead of <p> tags, e.g. Adobe Muse exports)

    if not result.get('crawl_suspect') and not parser.paragraphs and parser.body_text_parts:

        # Group consecutive text parts into paragraph-like chunks

        current_chunk = []

        fallback_paragraphs = []

        for part in parser.body_text_parts:

            current_chunk.append(part)

            # Split on sentence boundaries when chunk is long enough

            joined = ' '.join(current_chunk)

            if len(joined) > 200 and (part.endswith('.') or part.endswith('!') or part.endswith('?')):

                clean = ' '.join(joined.split()).strip()

                if len(clean) > 20:

                    fallback_paragraphs.append(clean)

                current_chunk = []

        # Don't forget the last chunk

        if current_chunk:

            joined = ' '.join(current_chunk)

            clean = ' '.join(joined.split()).strip()

            if len(clean) > 20:

                fallback_paragraphs.append(clean)

        parser.paragraphs = fallback_paragraphs

    

    result['paragraphs'] = parser.paragraphs

    result['paragraph_count'] = len(parser.paragraphs)

    result['sections'] = [

        {'h2': s['h2'], 'paragraphs': s['paragraphs']}

        for s in parser.sections

    ]

    

    # ─── Content-to-Code Ratio ───

    text_size = len(body_text.encode('utf-8', errors='ignore'))

    result['text_ratio'] = round(text_size / size * 100, 1) if size > 0 else 0

    

    # ─── Readability (simple) ───

    sentences = len(re.split(r'[.!?]+', body_text)) if body_text else 0

    result['avg_words_per_sentence'] = round(result['word_count'] / sentences, 1) if sentences > 0 else 0

    

    # ─── Internal Links (with anchor text) ───

    # Deduplicate but keep all anchor texts

    internal_seen = {}

    for link in parser.internal_links:

        u = _dedup_url(link['url'])

        if u not in internal_seen:

            internal_seen[u] = {'url': link['url'], 'anchors': [], 'nofollow': link['nofollow'], 'rels': [], 'locations': []}

        if link['anchor']:

            internal_seen[u]['anchors'].append(link['anchor'])

        if link.get('rel'):

            internal_seen[u]['rels'].append(link['rel'])

        loc = link.get('location', 'body')

        if loc not in internal_seen[u]['locations']:

            internal_seen[u]['locations'].append(loc)

    result['internal_links'] = list(internal_seen.values())

    result['internal_links_count'] = len(internal_seen)

    result['unique_internal_links'] = len(internal_seen)

    result['placeholder_links_count'] = len(parser.placeholder_links)

    result['contact_links'] = parser.contact_links

    result['contact_links_count'] = len(parser.contact_links)

    

    # ─── External Links (with anchor text) ───

    external_seen = {}

    for link in parser.external_links:

        u = _dedup_url(link['url'])

        if u not in external_seen:

            external_seen[u] = {'url': link['url'], 'anchors': [], 'nofollow': link['nofollow'], 'rels': [], 'locations': []}

        if link['anchor']:

            external_seen[u]['anchors'].append(link['anchor'])

        if link.get('rel'):

            external_seen[u]['rels'].append(link['rel'])

        loc = link.get('location', 'body')

        if loc not in external_seen[u]['locations']:

            external_seen[u]['locations'].append(loc)

    result['external_links'] = list(external_seen.values())

    result['external_links_count'] = len(external_seen)

    result['nofollow_links_count'] = sum(1 for l in parser.links if l.get('nofollow'))

    

    # ─── Link Location Summary ───

    link_locations = {}

    for link in parser.links:

        location = link.get('location', 'body')

        link_locations[location] = link_locations.get(location, 0) + 1

    result['link_locations'] = link_locations

    

    # ─── Images (full detail) ───

    images = parser.images



    # Optional natural dimension resolution (for missing html width/height)

    if _RESOLVE_IMAGE_DIMENSIONS:

        checked = 0

        for img in images:

            if checked >= _IMAGE_DIMENSIONS_MAX_PER_PAGE:

                break

            src = img.get('src', '')

            if not src:

                continue

            if img.get('width') and img.get('height'):

                continue

            full_src = urljoin(url, src)

            w, h, dim_err = resolve_image_dimensions(full_src)

            img['natural_width'] = w

            img['natural_height'] = h

            img['dimension_error'] = dim_err

            if w and h:

                img['suggested_attrs'] = f'width="{w}" height="{h}"'

            checked += 1



    result['images'] = images

    result['images_count'] = len(parser.images)

    result['images_missing_alt'] = sum(1 for img in parser.images if img['alt'] is None or img['alt'] == '')

    result['images_missing_dimensions'] = sum(1 for img in parser.images if not img['width'] or not img['height'])

    result['images_resolved_dimensions'] = sum(1 for img in images if img.get('natural_width') and img.get('natural_height'))

    result['images_lazy_loaded'] = sum(1 for img in parser.images if img.get('loading') == 'lazy')

    

    # ─── Schema / JSON-LD ───

    result['json_ld'] = parser.json_ld



    def _collect_schema_types(node, acc):

        if isinstance(node, dict):

            t = node.get('@type')

            if isinstance(t, str):

                acc.add(t)

            elif isinstance(t, list):

                for it in t:

                    if isinstance(it, str):

                        acc.add(it)

            for v in node.values():

                _collect_schema_types(v, acc)

        elif isinstance(node, list):

            for item in node:

                _collect_schema_types(item, acc)



    schema_types = set()

    for s in parser.json_ld:

        _collect_schema_types(s, schema_types)

    result['schema_types'] = sorted(schema_types)

    

    # ─── OG Tags / hreflang ───

    result['og_tags'] = parser.og_tags

    result['has_og_image'] = 'og:image' in parser.og_tags

    result['has_og_description'] = 'og:description' in parser.og_tags

    result['hreflang'] = parser.hreflang

    result['hreflang_count'] = len(parser.hreflang)

    

    # ─── Security Headers ───

    result['headers'] = {

        'content-type': headers.get('Content-Type', ''),

        'x-frame-options': headers.get('X-Frame-Options', ''),

        'x-content-type-options': headers.get('X-Content-Type-Options', ''),

        'x-xss-protection': headers.get('X-XSS-Protection', ''),

        'strict-transport-security': headers.get('Strict-Transport-Security', ''),

        'content-security-policy': (headers.get('Content-Security-Policy', '') or '')[:200],

        'referrer-policy': headers.get('Referrer-Policy', ''),

        'server': headers.get('Server', ''),

        'cache-control': headers.get('Cache-Control', ''),

    }

    

    # ─── Resources ───

    result['scripts_count'] = len(parser.scripts)

    result['stylesheets_count'] = len(parser.stylesheets)

    

    return result





# ─── Duplicate detection ───────────────────────────────────────



def find_duplicates(pages):

    """Find duplicate titles, meta descriptions, and H1s across pages"""

    title_map = {}

    meta_map = {}

    h1_map = {}

    

    for p in pages:

        if p.get('status') != 200:

            continue

        url = p['url']

        

        title = p.get('title', '').strip()

        if title:

            title_map.setdefault(title, []).append(url)

        

        meta = p.get('meta_description', '').strip()

        if meta:

            meta_map.setdefault(meta, []).append(url)

        

        h1 = p.get('h1s', [])

        if h1:

            h1_text = h1[0].strip()

            if h1_text:

                h1_map.setdefault(h1_text, []).append(url)

    

    return {

        'duplicate_titles': {k: v for k, v in title_map.items() if len(v) > 1},

        'duplicate_meta_descriptions': {k: v for k, v in meta_map.items() if len(v) > 1},

        'duplicate_h1s': {k: v for k, v in h1_map.items() if len(v) > 1},

    }





def _build_redirect_summary(pages):

    """Build site-wide redirect diagnosis summary."""

    redirected = [p for p in pages if p.get('redirect_chain')]

    if not redirected:

        return {

            'total_redirecting': 0,

            'severity_counts': {'ok': 0, 'warning': 0, 'critical': 0},

            'loops_detected': 0,

            'mixed_type_chains': 0,

            'has_302_chains': 0,

            'chains_by_hops': {},

            'patterns_found': [],

            'high_equity_risk': [],

            'all_chains': [],

        }

    

    severity_counts = {'ok': 0, 'warning': 0, 'critical': 0}

    loops = []

    mixed_chains = []

    chains_302 = []

    hops_dist = {}

    all_patterns = set()

    high_risk = []

    all_chains = []

    

    for p in redirected:

        diag = p.get('redirect_diagnosis', {})

        sev = diag.get('severity', 'ok')

        if sev in severity_counts:

            severity_counts[sev] += 1

        

        hops = diag.get('hop_count', 0)

        hops_dist[str(hops)] = hops_dist.get(str(hops), 0) + 1

        

        if diag.get('is_loop'):

            loops.append(p['url'])

        if diag.get('has_mixed_types'):

            mixed_chains.append(p['url'])

        if diag.get('has_302'):

            chains_302.append(p['url'])

        

        for pat in diag.get('chain_patterns', []):

            all_patterns.add(pat)

        

        if diag.get('equity_risk') in ('high', 'critical'):

            high_risk.append({

                'url': p['url'],

                'final_url': p.get('final_url', ''),

                'hops': hops,

                'risk': diag.get('equity_risk'),

                'issues': diag.get('issues', []),

                'recommendation': diag.get('recommendation'),

            })

        

        all_chains.append({

            'url': p['url'],

            'final_url': p.get('final_url', ''),

            'hops': hops,

            'status_codes': diag.get('status_codes', []),

            'severity': sev,

            'is_loop': diag.get('is_loop', False),

            'has_302': diag.get('has_302', False),

            'has_mixed_types': diag.get('has_mixed_types', False),

            'patterns': diag.get('chain_patterns', []),

            'equity_risk': diag.get('equity_risk', 'none'),

            'recommendation': diag.get('recommendation'),

        })

    

    return {

        'total_redirecting': len(redirected),

        'severity_counts': severity_counts,

        'loops_detected': len(loops),

        'loop_urls': loops,

        'mixed_type_chains': len(mixed_chains),

        'mixed_type_urls': mixed_chains,

        'has_302_chains': len(chains_302),

        'has_302_urls': chains_302,

        'chains_by_hops': hops_dist,

        'patterns_found': list(all_patterns),

        'high_equity_risk': high_risk,

        'all_chains': all_chains,

    }





# ─── URL Categorization & Bloat Detection ──────────────────────



def categorize_urls(urls, domain):

    """Categorize URLs by pattern to identify different content types"""

    if not urls:

        return {}

    

    categories = {

        'service_pages': [],

        'location_pages': [], 

        'blog_posts': [],

        'tag_pages': [],

        'pagination': [],

        'other': []

    }

    

    # URL patterns for categorization

    service_patterns = [

        r'/services?/',

        r'/our-services?/',

        r'/practice-areas?/',

        r'/what-we-do/',

        r'/solutions?/',

        r'/treatments?/',

        r'/procedures?/'

    ]

    

    location_patterns = [

        r'/locations?/',

        r'/areas?-we-serve/',

        r'/service-areas?/',

        r'/office/', 

        r'/branch/',

        r'/near-me/',

        r'/in-[a-z-]+/',

        r'[a-z-]+-location/',

        r'/cities?/',

        r'/regions?/'

    ]

    

    blog_patterns = [

        r'/blog/',

        r'/news/',

        r'/articles?/',

        r'/posts?/',

        r'/insights?/',

        r'/resources?/',

        r'/media/',

        r'/press/'

    ]

    

    tag_patterns = [

        r'/tags?/',

        r'/category/', 

        r'/categories/',

        r'/author/',

        r'/archives?/',

        r'/topic/',

        r'/subjects?/'

    ]

    

    pagination_patterns = [

        r'/page/\d+/',

        r'\?page=\d+',

        r'\?paged=\d+', 

        r'\?p=\d+',

        r'/\d+/?$'  # numeric pagination like /2/, /3/

    ]

    

    for url in urls:

        parsed = urlparse(url)

        path = parsed.path.lower()

        query = parsed.query.lower()

        full_url = f"{path}?{query}" if query else path

        

        categorized = False

        

        # Check pagination first (most specific)

        if any(re.search(pattern, full_url) for pattern in pagination_patterns):

            categories['pagination'].append(url)

            categorized = True

        # Check tag/category pages

        elif any(re.search(pattern, path) for pattern in tag_patterns):

            categories['tag_pages'].append(url)

            categorized = True

        # Check service pages

        elif any(re.search(pattern, path) for pattern in service_patterns):

            categories['service_pages'].append(url)

            categorized = True

        # Check location pages  

        elif any(re.search(pattern, path) for pattern in location_patterns):

            categories['location_pages'].append(url)

            categorized = True

        # Check blog posts

        elif any(re.search(pattern, path) for pattern in blog_patterns):

            categories['blog_posts'].append(url)

            categorized = True

        

        if not categorized:

            categories['other'].append(url)

    

    return categories


def dedupe_non_redirect_pages(pages):
    """Drop redirect stubs and duplicate URLs from page results."""
    seen_urls = set()
    clean_pages = []
    for page in pages:
        url = page.get('url', '')
        key = _dedup_url(url)
        if page.get('is_redirect') or not key or key in seen_urls:
            continue
        seen_urls.add(key)
        clean_pages.append(page)
    return clean_pages


def _redirect_source_url(page):
    chain = page.get('redirect_chain', []) or []
    if page.get('redirected_from'):
        return page.get('redirected_from')
    if chain:
        return chain[0].get('url') or page.get('url', '')
    return page.get('url', '')


def _redirect_final_url(page):
    chain = page.get('redirect_chain', []) or []
    if page.get('redirected_to'):
        return page.get('redirected_to')
    if page.get('final_url'):
        return page.get('final_url')
    if chain:
        return chain[-1].get('url') or page.get('url', '')
    return page.get('url', '')


def build_sitemap_audit(sitemap_urls, pages, redirects):
    """Classify sitemap URLs as real pages, redirects, or true misses."""
    normalized_sitemap = {}
    for url in sitemap_urls or []:
        key = _dedup_url(url)
        if key and key not in normalized_sitemap:
            normalized_sitemap[key] = url

    page_map = {}
    for page in pages or []:
        url = page.get('url', '')
        key = _dedup_url(url)
        if key and key not in page_map:
            page_map[key] = page

    redirect_source_map = {}
    redirect_final_map = {}
    for page in redirects or []:
        source_url = _redirect_source_url(page)
        final_url = _redirect_final_url(page)
        source_key = _dedup_url(source_url)
        final_key = _dedup_url(final_url)
        if source_key and source_key not in redirect_source_map:
            redirect_source_map[source_key] = {
                'url': source_url,
                'final_url': final_url,
                'status': page.get('status'),
                'reason': page.get('redirect_reason') or 'redirect',
            }
        if final_key:
            redirect_final_map.setdefault(final_key, []).append({
                'url': source_url,
                'final_url': final_url,
                'status': page.get('status'),
            })

    ok_pages = []
    redirecting_urls = []
    covered_by_final_only = []
    missing_urls = []

    for key, original_url in normalized_sitemap.items():
        if key in page_map:
            ok_pages.append(original_url)
            continue
        if key in redirect_source_map:
            redirecting_urls.append({
                'url': original_url,
                'final_url': redirect_source_map[key].get('final_url', ''),
                'status': redirect_source_map[key].get('status'),
                'reason': redirect_source_map[key].get('reason', 'redirect'),
            })
            continue
        if key in redirect_final_map:
            covered_by_final_only.append({
                'url': original_url,
                'final_matches': redirect_final_map[key],
            })
            continue
        missing_urls.append(original_url)

    sitemap_keys = set(normalized_sitemap.keys())
    crawled_not_in_sitemap = []
    extra_seen = set()
    for page in pages or []:
        url = page.get('url', '')
        key = _dedup_url(url)
        if key and key not in sitemap_keys and key not in extra_seen:
            extra_seen.add(key)
            crawled_not_in_sitemap.append(url)

    issue_count = len(redirecting_urls) + len(missing_urls)
    coverage_pct = ((len(normalized_sitemap) - issue_count) / len(normalized_sitemap) * 100) if normalized_sitemap else 100.0

    return {
        'total_urls': len(normalized_sitemap),
        'crawled_pages': len(page_map),
        'ok_pages': len(ok_pages),
        'redirecting_urls_count': len(redirecting_urls),
        'redirecting_urls': redirecting_urls,
        'covered_by_final_only_count': len(covered_by_final_only),
        'covered_by_final_only': covered_by_final_only,
        'missing_before_retry_count': len(missing_urls),
        'missing_before_retry': missing_urls,
        'missing_after_retry_count': len(missing_urls),
        'missing_after_retry': missing_urls,
        'crawled_not_in_sitemap_count': len(crawled_not_in_sitemap),
        'crawled_not_in_sitemap': crawled_not_in_sitemap,
        'coverage_pct': round(coverage_pct, 2),
    }


def retry_sitemap_missing_urls(missing_urls, domain, report, pages, delay=0.0):
    """Retry true sitemap misses as targeted crawler fetches."""
    if not missing_urls:
        return
    redirects = report.setdefault('redirects', [])
    print(f"\n  Sitemap retry: crawling {len(missing_urls)} missing sitemap URL(s)...")
    for idx, url in enumerate(missing_urls, 1):
        print(f"  [sitemap-retry {idx}/{len(missing_urls)}] {url[:80]}...")
        try:
            page = crawl_page(url, domain)
        except Exception as e:
            page = {'url': url, 'status': 0, 'error': str(e), 'response_time_s': 0}
        page['source'] = 'sitemap_retry'
        if page.get('is_redirect'):
            redirects.append(page)
        else:
            pages.append(page)
        time.sleep(delay)





def detect_bloat(crawl_queue, seen, domain):

    """Detect potential bloat patterns in discovered URLs"""

    if len(crawl_queue) < 50:

        return {}

    

    bloat_patterns = {}

    

    # Analyze URL patterns in the current queue

    tag_urls = []

    pagination_urls = []

    pattern_groups = {}

    

    for url in crawl_queue:

        parsed = urlparse(url)

        path = parsed.path.lower()

        query = parsed.query.lower()

        full_url = f"{path}?{query}" if query else path

        

        # Tag/category/author patterns

        if re.search(r'/tags?/|/category/|/categories/|/author/|/archives?/|/topic/', path):

            tag_urls.append(url)

        

        # Pagination patterns  

        if re.search(r'/page/\d+/|\?page=\d+|\?paged=\d+|\?p=\d+', full_url):

            pagination_urls.append(url)

        

        # Group by URL structure (path template)

        # Replace numeric/variable parts to find patterns

        pattern = re.sub(r'/\d+/', '/[ID]/', path)

        pattern = re.sub(r'/[^/]*-\d+/', '/[SLUG-ID]/', pattern)

        pattern = re.sub(r'/[a-z0-9-]{20,}/', '/[LONG-SLUG]/', pattern)

        

        if pattern not in pattern_groups:

            pattern_groups[pattern] = []

        pattern_groups[pattern].append(url)

    

    # Check for bloat thresholds

    if len(tag_urls) > 100:

        bloat_patterns['Tag/Category/Author pages'] = len(tag_urls)

    

    if len(pagination_urls) > 50:

        bloat_patterns['Pagination pages'] = len(pagination_urls)

    

    # Check for excessive URL patterns (same structure, different slugs)

    for pattern, urls in pattern_groups.items():

        if len(urls) > 200 and ('/tag/' in pattern or '/category/' in pattern or '/author/' in pattern):

            bloat_patterns[f'Pattern: {pattern}'] = len(urls)

    

    return bloat_patterns





# ─── HTML Storage Database Functions ────────────────────────────



def get_crawl_data_db_path():

    """Get the path to the crawl data database relative to workspace."""

    script_dir = os.path.dirname(os.path.abspath(__file__))

    workspace_dir = os.path.dirname(os.path.dirname(script_dir))

    return os.path.join(workspace_dir, 'data', 'crawl_data.db')



def create_html_storage_db(db_path):

    """Create the HTML storage database and tables if they don't exist."""

    os.makedirs(os.path.dirname(db_path), exist_ok=True)

    

    conn = sqlite3.connect(db_path, timeout=30)

    try:

        conn.execute('''
            INSERT INTO crawl_sessions (
                campaign_id, audit_id, domain, crawl_date, total_pages, total_errors, 
                duration_seconds, crawler_version, settings, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
        ''', (
            0, audit_id, domain, crawl_date, total_pages, total_errors,
            duration_seconds, __version__, settings
        ))

        

        conn.commit()

        return True

    except Exception as e:

        print(f"Warning: Failed to store session data: {e}")

        return False

    finally:

        conn.close()



def store_crawl_pages_data(audit_id, domain, crawl_date, pages, store_html=False):

    """Store all crawl page data in crawl_pages table using batch inserts."""

    db_path = get_rankings_db_path()

    if not os.path.exists(db_path):

        print(f"Warning: Rankings database not found at {db_path}")

        return 0

    

    if not pages:

        return 0

    

    conn = sqlite3.connect(db_path, timeout=30)

    stored_count = 0

    

    try:

        # Enable WAL mode + busy timeout for lock contention

        conn.execute('PRAGMA journal_mode=WAL')
        conn.execute('PRAGMA busy_timeout=30000')

        

        # Prepare batch data

        batch_data = []
        seen_unique_keys = set()

        for page in pages:

            if not page.get('url'):

                continue

            

            # Convert arrays to JSON strings

            h2s_json = json.dumps(page.get('h2s', []))

            h3s_json = json.dumps(page.get('h3s', []))

            paragraphs_json = json.dumps(page.get('paragraphs', []))

            internal_links_json = json.dumps(page.get('internal_links', []))

            external_links_json = json.dumps(page.get('external_links', []))

            images_json = json.dumps(page.get('images', []))

            schema_types_json = ','.join(page.get('schema_types', []))

            schema_json = json.dumps(page.get('json_ld', []))

            redirect_chain_json = json.dumps(page.get('redirect_chain', []))

            

            # Get raw HTML if storing it

            raw_html = page.get('_raw_html', '') if store_html else None

            

            normalized_url = _normalize_url(page.get('url', ''))
            unique_key = (domain.split('.')[0], normalized_url, crawl_date.split('T')[0])
            if unique_key in seen_unique_keys:
                continue
            seen_unique_keys.add(unique_key)

            batch_data.append((

                audit_id,

                crawl_date,

                normalized_url,

                page.get('status', 0),

                page.get('title', ''),

                page.get('meta_description', ''),

                page.get('h1s', [''])[0] if page.get('h1s') else '',  # First H1 only

                h2s_json,

                h3s_json,

                page.get('word_count', 0),

                paragraphs_json,

                internal_links_json,

                external_links_json,

                images_json,

                schema_types_json,

                schema_json,

                page.get('canonical', ''),

                page.get('meta_robots', ''),

                redirect_chain_json,

                page.get('response_time_s', 0.0),

                page.get('content_type', ''),

                raw_html,

                # Legacy fields for backward compatibility

                domain.split('.')[0],  # client

                None,  # campaign_id

                page.get('status', 0),  # status_code (legacy)

                page.get('response_time_s', 0.0),  # response_time (legacy)

                1 if page.get('indexable', True) else 0,  # indexable

                1 if page.get('is_noindex', False) else 0,  # noindex

                page.get('internal_links_count', 0),

                page.get('external_links_count', 0),

                page.get('images_count', 0),

                page.get('images_missing_alt', 0),

                crawl_date.split('T')[0]  # crawl_date (date only, legacy)

            ))

        

        # Replace this audit's crawl rows before inserting. crawl_pages also has a
        # legacy unique key on (client, url, crawl_date), so same-day recrawls can
        # otherwise fail before raw_html gets refreshed for downstream Phase 2 tools.
        conn.execute(
            'DELETE FROM crawl_pages WHERE audit_id = ? OR (client = ? AND crawl_date = ?)',
            (audit_id, domain.split('.')[0], crawl_date.split('T')[0])
        )

        # Batch insert - all columns in order

        insert_sql = '''            INSERT INTO crawl_pages (                audit_id, crawl_date_iso, url, status, title, meta_description, h1,                 h2s, h3s, word_count, paragraphs, internal_links, external_links,                 images, schema_types, schema_json, canonical, meta_robots,                 redirect_chain, response_time_s, content_type, raw_html,                client, campaign_id, status_code, response_time, indexable, noindex,                internal_links_count, external_links_count, images_count, images_missing_alt, crawl_date            ) VALUES (                ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,                ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?            )        '''

        

        conn.executemany(insert_sql, batch_data)

        

        stored_count = len(batch_data)

        conn.commit()

        return stored_count

        

    except Exception as e:

        print(f"Warning: Failed to store crawl pages data: {e}")

        return 0

    finally:

        conn.close()



# ─── Crawl Data DB Storage Functions ────────────────────────────



def get_rankings_db_path():

    """Get the path to the rankings database relative to workspace."""

    script_dir = os.path.dirname(os.path.abspath(__file__))

    workspace_dir = os.path.dirname(os.path.dirname(script_dir))

    return os.path.join(workspace_dir, 'data', 'rankings.db')



def store_crawl_session_data(audit_id, domain, crawl_date, total_pages, total_errors, duration_seconds, settings):

    """Store crawl session metadata in crawl_sessions table."""

    db_path = get_rankings_db_path()

    if not os.path.exists(db_path):

        print(f"Warning: Rankings database not found at {db_path}")

        return False

    

    conn = sqlite3.connect(db_path, timeout=30)

    try:

        # Enable WAL mode + busy timeout for lock contention

        conn.execute('PRAGMA journal_mode=WAL')
        conn.execute('PRAGMA busy_timeout=30000')

        

        conn.execute('''
            INSERT INTO crawl_sessions (
                campaign_id, audit_id, domain, crawl_date, total_pages, total_errors, 
                duration_seconds, crawler_version, settings, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
        ''', (
            0, audit_id, domain, crawl_date, total_pages, total_errors,
            duration_seconds, __version__, settings
        ))

        

        conn.commit()

        return True

    except Exception as e:

        print(f"Warning: Failed to store session data: {e}")

        return False

    finally:

        conn.close()



def store_crawl_pages_data(audit_id, domain, crawl_date, pages, store_html=False):

    """Store all crawl page data in crawl_pages table using batch inserts."""

    db_path = get_rankings_db_path()

    if not os.path.exists(db_path):

        print(f"Warning: Rankings database not found at {db_path}")

        return 0

    

    if not pages:

        return 0

    

    conn = sqlite3.connect(db_path, timeout=30)

    stored_count = 0

    

    try:

        # Enable WAL mode + busy timeout for lock contention

        conn.execute('PRAGMA journal_mode=WAL')
        conn.execute('PRAGMA busy_timeout=30000')

        

        # Prepare batch data

        batch_data = []
        seen_unique_keys = set()

        for page in pages:

            if not page.get('url'):

                continue

            

            # Convert arrays to JSON strings

            h2s_json = json.dumps(page.get('h2s', []))

            h3s_json = json.dumps(page.get('h3s', []))

            paragraphs_json = json.dumps(page.get('paragraphs', []))

            internal_links_json = json.dumps(page.get('internal_links', []))

            external_links_json = json.dumps(page.get('external_links', []))

            images_json = json.dumps(page.get('images', []))

            schema_types_json = ','.join(page.get('schema_types', []))

            schema_json = json.dumps(page.get('json_ld', []))

            redirect_chain_json = json.dumps(page.get('redirect_chain', []))

            

            # Get raw HTML if storing it

            raw_html = page.get('_raw_html', '') if store_html else None

            

            normalized_url = _normalize_url(page.get('url', ''))
            unique_key = (domain.split('.')[0], normalized_url, crawl_date.split('T')[0])
            if unique_key in seen_unique_keys:
                continue
            seen_unique_keys.add(unique_key)

            batch_data.append((

                audit_id,

                crawl_date,

                normalized_url,

                page.get('status', 0),

                page.get('title', ''),

                page.get('meta_description', ''),

                page.get('h1s', [''])[0] if page.get('h1s') else '',  # First H1 only

                h2s_json,

                h3s_json,

                page.get('word_count', 0),

                paragraphs_json,

                internal_links_json,

                external_links_json,

                images_json,

                schema_types_json,

                schema_json,

                page.get('canonical', ''),

                page.get('meta_robots', ''),

                redirect_chain_json,

                page.get('response_time_s', 0.0),

                page.get('content_type', ''),

                raw_html,

                # Legacy fields for backward compatibility

                domain.split('.')[0],  # client

                None,  # campaign_id

                page.get('status', 0),  # status_code (legacy)

                page.get('response_time_s', 0.0),  # response_time (legacy)

                1 if page.get('indexable', True) else 0,  # indexable

                1 if page.get('is_noindex', False) else 0,  # noindex

                page.get('internal_links_count', 0),

                page.get('external_links_count', 0),

                page.get('images_count', 0),

                page.get('images_missing_alt', 0),

                crawl_date.split('T')[0]  # crawl_date (date only, legacy)

            ))

        

        # Replace this audit's crawl rows before inserting. crawl_pages also has a
        # legacy unique key on (client, url, crawl_date), so same-day recrawls can
        # otherwise fail before raw_html gets refreshed for downstream Phase 2 tools.
        conn.execute(
            'DELETE FROM crawl_pages WHERE audit_id = ? OR (client = ? AND crawl_date = ?)',
            (audit_id, domain.split('.')[0], crawl_date.split('T')[0])
        )

        # Batch insert - all columns in order

        insert_sql = '''            INSERT INTO crawl_pages (                audit_id, crawl_date_iso, url, status, title, meta_description, h1,                 h2s, h3s, word_count, paragraphs, internal_links, external_links,                 images, schema_types, schema_json, canonical, meta_robots,                 redirect_chain, response_time_s, content_type, raw_html,                client, campaign_id, status_code, response_time, indexable, noindex,                internal_links_count, external_links_count, images_count, images_missing_alt, crawl_date            ) VALUES (                ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,                ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?            )        '''

        

        conn.executemany(insert_sql, batch_data)

        

        stored_count = len(batch_data)

        conn.commit()

        return stored_count

        

    except Exception as e:

        print(f"Warning: Failed to store crawl pages data: {e}")

        return 0

    finally:

        conn.close()





# ─── Main ──────────────────────────────────────────────────────



def main():

    arg_parser = argparse.ArgumentParser(description='SEO Technical Crawler')

    arg_parser.add_argument('domain', help='Domain to crawl (e.g. example.com)')

    arg_parser.add_argument('--max-pages', type=int, default=5000, help='Max pages to crawl (default: 5000)')

    arg_parser.add_argument('--output', default='', help='Output directory (default: current dir)')

    arg_parser.add_argument('--skip-urls-from', default='', help='JSON file with pages already crawled (resume mode)')

    arg_parser.add_argument('--googlebot', action='store_true', help='Emulate Googlebot user-agent')

    arg_parser.add_argument('--urls', default='', help='Comma-separated list of specific URLs to crawl')

    arg_parser.add_argument('--delay', type=float, default=0.25, help='Delay between requests in seconds (default: 0.25)')

    arg_parser.add_argument('--resolve-image-dimensions', action='store_true', help='Resolve natural image dimensions for images missing width/height')

    arg_parser.add_argument('--image-dimensions-max-per-page', type=int, default=20, help='Max missing-dimension images to resolve per page (default: 20)')

    arg_parser.add_argument('--render', action='store_true', help='Use headless browser (Playwright) to render JS before parsing. Required for accordion/tab/dynamic content.')

    arg_parser.add_argument('--auto-scope', action='store_true', help='Auto-detect site size and adjust crawl scope intelligently')

    arg_parser.add_argument('--force-full', action='store_true', help='Override size limits when using --auto-scope (crawl even if >5000 URLs)')

    arg_parser.add_argument('--no-html', action='store_true', help='Skip HTML storage (for quick crawls where raw HTML not needed)')

    arg_parser.add_argument('--audit-id', default='', help='Audit ID to associate with this crawl (for DB storage)')

    arg_parser.add_argument('--db', action='store_true', default=True, help='Store crawl data in database (default: True)')

    arg_parser.add_argument('--no-db', action='store_true', help='Skip database storage (only save JSON)')

    arg_parser.add_argument('--no-json', action='store_true', help='Skip JSON file output (DB becomes primary storage)')

    arg_parser.add_argument('--strict-sitemap', action='store_true', help='Exit non-zero when the crawler finds redirecting or missing sitemap URLs')

    arg_parser.add_argument('--store-html', action='store_true', help='Store raw HTML in database (may be large)')

    global _crawl_start_time

    _crawl_start_time = time.time()

    



    args = arg_parser.parse_args()

    

    global _active_ua, _RESOLVE_IMAGE_DIMENSIONS, _IMAGE_DIMENSIONS_MAX_PER_PAGE, _RENDER_JS

    robots_disallows = []  # initialized early for all code paths

    _RENDER_JS = bool(args.render)

    if _RENDER_JS:

        print("*** JS RENDER MODE: Using headless browser for full DOM (accordions, tabs, dynamic content) ***\n")

    _RESOLVE_IMAGE_DIMENSIONS = bool(args.resolve_image_dimensions)

    _IMAGE_DIMENSIONS_MAX_PER_PAGE = max(1, int(args.image_dimensions_max_per_page or 20))

    if args.googlebot:

        _active_ua = GOOGLEBOT_UA

        print("*** GOOGLEBOT MODE: Emulating Googlebot/2.1 user-agent ***\n")

    

    domain = args.domain.replace('https://', '').replace('http://', '').rstrip('/')
    # Strip www from input - canonical detection determines actual format
    domain_bare = domain.replace('www.', '')

    # === CANONICAL FORMAT DETECTION ===
    # Hit homepage to see where it redirects — determines www vs non-www
    _site_uses_www = False
    _site_uses_trailing_slash = True
    try:
        import requests as _req_detect
        _detect_resp = _req_detect.get(f'https://{domain_bare}/', allow_redirects=True, timeout=10, verify=False)
        _final = _detect_resp.url
        _final_parsed = urlparse(_final)
        _site_uses_www = _final_parsed.netloc.lower().startswith('www.')
        _site_uses_trailing_slash = _final.endswith('/')
        if _site_uses_www:
            domain = f'www.{domain_bare}'
        else:
            domain = domain_bare
        www_label = 'www' if _site_uses_www else 'non-www'
        slash_label = 'trailing /' if _site_uses_trailing_slash else 'no /'
        print(f"  Canonical: {www_label}, {slash_label}")

    except Exception as _e:
        print(f"  Warning: canonical detection failed: {_e}")
        domain = domain_bare

    base_url = f'https://{domain}'

    # Set module-level canonical domain so ALL _normalize_url calls respect it
    global _canonical_domain
    _canonical_domain = domain
    def _normalize_url(url):
        if not url or not isinstance(url, str):
            return url
        parsed = urlparse(url.strip())
        netloc = parsed.netloc.lower() if parsed.netloc else ''
        if domain_bare not in netloc.replace('www.', ''):
            return url
        if _site_uses_www:
            if not netloc.startswith('www.'):
                netloc = f'www.{netloc}'
        else:
            if netloc.startswith('www.'):
                netloc = netloc[4:]
        path = parsed.path or '/'
        result = f'https://{netloc}{path}'
        if parsed.query:
            result += f'?{parsed.query}'
        return result

    

    # Check crawl queue before starting

    try:

        from crawl_queue import acquire_lock, release_lock, update_progress

        is_audit = args.max_pages > 10 and not args.urls  # Single page strips don't need locks

        if is_audit:

            lock_result = acquire_lock(domain, crawl_type="audit", max_pages=args.max_pages)

            if lock_result.get('locked'):

                print(f"\n{'='*60}")

                print(f"QUEUE: {lock_result['message']}")

                print(f"{'='*60}\n")

                sys.exit(2)  # Exit code 2 = queued

            print(f"Crawl lock acquired. Estimated time: {lock_result.get('estimated_time', 'unknown')}")

            def _release_crawl_lock_on_exit():
                try:
                    release_lock(domain)
                except Exception:
                    pass

            atexit.register(_release_crawl_lock_on_exit)

        _queue_available = True

        _queue_is_audit = is_audit

    except ImportError:

        _queue_available = False

        _queue_is_audit = False

    

    print(f"{'='*60}")

    print(f"SEO CRAWL: {domain}")

    print(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    print(f"Max pages: {args.max_pages}")

    if _RESOLVE_IMAGE_DIMENSIONS:

        print(f"Image dimensions: resolve enabled (max {_IMAGE_DIMENSIONS_MAX_PER_PAGE} missing images/page)")

    if args.urls:

        print(f"Specific URLs: {len(args.urls.split(','))} URLs provided")

    print(f"{'='*60}\n")

    

    report = {

        'domain': domain,

        'base_url': base_url,

        'crawl_date': datetime.now().isoformat(),

        'max_pages': args.max_pages,

        'user_agent': _active_ua,

    }

    

    sitemap_urls = []

    

    # ─── Specific URLs mode ───

    if args.urls:

        seed_urls = [url.strip() for url in args.urls.split(',') if url.strip()]

        print(f"[1/3] Using {len(seed_urls)} provided URLs...")

        validated = []

        for url in seed_urls:

            parsed = urlparse(url)

            if domain.replace('www.', '') in parsed.netloc.replace('www.', ''):

                validated.append(url)

            else:

                print(f"  WARNING: {url} not on {domain} - skipping")

        seed_urls = validated

        report['mode'] = 'specific_urls'

        report['provided_urls'] = seed_urls

    

    # ─── Full crawl mode ───

    else:

        # 1. SSL

        print("[1/6] Checking SSL certificate...")

        report['ssl'] = check_ssl(domain)

        print(f"  SSL valid: {report['ssl'].get('valid', False)}")

        

        # 2. HTTP redirect

        print("[2/6] Checking HTTP redirect...")

        try:

            session = _get_session()

            if session is not None:

                session.headers['User-Agent'] = _rotate_ua()

                resp = session.head(f'http://{domain}', timeout=10, verify=False, allow_redirects=True)

                report['http_redirect'] = {'redirects_to_https': 'https' in resp.url, 'final_url': resp.url, 'status': resp.status_code}

            else:

                req = urllib.request.Request(f'http://{domain}', method='HEAD', headers={'User-Agent': _active_ua})

                ctx_nv = ssl.create_default_context()

                ctx_nv.check_hostname = False

                ctx_nv.verify_mode = ssl.CERT_NONE

                resp = urllib.request.urlopen(req, timeout=10, context=ctx_nv)

                report['http_redirect'] = {'redirects_to_https': 'https' in resp.url, 'final_url': resp.url, 'status': resp.status}

        except urllib.error.HTTPError as e:

            report['http_redirect'] = {'status': e.code, 'redirects_to_https': False}

        except Exception as e:

            report['http_redirect'] = {'error': str(e)}

        print(f"  HTTPS redirect: {report.get('http_redirect', {}).get('redirects_to_https', 'unknown')}")

        

        # 3. Robots.txt

        print("[3/6] Fetching robots.txt...")

        robots_status, _, robots_body, _, _, _, _ = fetch_url(f'{base_url}/robots.txt')

        report['robots_txt'] = {

            'found': robots_status == 200,

            'status': robots_status,

            'content': robots_body[:3000] if robots_body else '',

            'has_sitemap': 'sitemap' in robots_body.lower() if robots_body else False,

            'has_disallow': 'disallow' in robots_body.lower() if robots_body else False,

        }

        print(f"  Found: {report['robots_txt']['found']}")

        

        # 4. Sitemap

        print("[4/6] Parsing sitemap...")

        sitemap_candidates = []

        if robots_body:

            for line in robots_body.split('\n'):

                if line.lower().strip().startswith('sitemap:'):

                    sitemap_url = line.split(':', 1)[1].strip()

                    if sitemap_url and sitemap_url not in sitemap_candidates:

                        sitemap_candidates.append(sitemap_url)

        if not sitemap_candidates:

            sitemap_candidates.append(f'{base_url}/sitemap.xml')

        parsed_sitemaps = []

        sitemap_url_seen = set()

        primary_sitemap = None

        for sitemap_url in sitemap_candidates:

            sm_result = parse_sitemap(sitemap_url)

            parsed_sitemaps.append({'url': sitemap_url, **sm_result})

            if not sm_result.get('found'):

                continue

            if primary_sitemap is None:

                primary_sitemap = {'url': sitemap_url, **sm_result}

            for page_url in sm_result.get('urls', []):

                if page_url not in sitemap_url_seen:

                    sitemap_url_seen.add(page_url)

                    sitemap_urls.append(page_url)

        if primary_sitemap:

            report['sitemap'] = primary_sitemap

            report['sitemap']['sitemap_directives'] = sitemap_candidates

            report['sitemap']['parsed_sitemaps'] = parsed_sitemaps

            if len(parsed_sitemaps) > 1:

                report['sitemap']['type'] = 'sitemap_collection'

                report['sitemap']['total_urls'] = len(sitemap_urls)

                report['sitemap']['urls'] = sitemap_urls

        else:

            report['sitemap'] = parsed_sitemaps[0] if parsed_sitemaps else {'found': False, 'error': 'No sitemap candidates found', 'urls': []}

        print(f"  Found: {report['sitemap']['found']} | URLs: {report['sitemap'].get('total_urls', 0)} | Sitemap files checked: {len(parsed_sitemaps)}")

        

        # Try alt sitemaps if none found

        if not report['sitemap']['found']:

            for alt in [f'{base_url}/sitemap_index.xml', f'{base_url}/wp-sitemap.xml', f'{base_url}/post-sitemap.xml']:

                sm_result = parse_sitemap(alt)

                if sm_result['found']:

                    print(f"  Found alt sitemap: {alt} ({sm_result.get('total_urls', 0)} URLs)")

                    sitemap_urls = sm_result.get('urls', [])

                    report['sitemap_alt'] = {'url': alt, **sm_result}

                    break

        

        # ─── URL Categorization & Smart Scoping ───

        url_categories = {}

        if sitemap_urls and not args.urls:  # Skip categorization in specific URLs mode

            print("[4.1/6] Categorizing sitemap URLs...")

            url_categories = categorize_urls(sitemap_urls, domain)

            

            # Print breakdown

            print(f"  URL Categories:")

            print(f"    Service pages: {len(url_categories.get('service_pages', []))}")

            print(f"    Location pages: {len(url_categories.get('location_pages', []))}")

            print(f"    Blog posts: {len(url_categories.get('blog_posts', []))}")

            

            tag_count = len(url_categories.get('tag_pages', []))

            pagination_count = len(url_categories.get('pagination', []))

            if tag_count > 100:

                print(f"    Tag/Category/Author: {tag_count}  ⚠️ potential bloat")

            else:

                print(f"    Tag/Category/Author: {tag_count}")

            

            if pagination_count > 50:

                print(f"    Pagination: {pagination_count}  ⚠️ potential bloat")

            else:

                print(f"    Pagination: {pagination_count}")

            

            print(f"    Other: {len(url_categories.get('other', []))}")

            print(f"    Total: {len(sitemap_urls)}")

            

            # Smart max-pages decision

            total_urls = len(sitemap_urls)

            if args.auto_scope or args.max_pages == 5000:  # Default max_pages wasn't explicitly changed

                if total_urls < 2000:

                    # Small site: crawl everything with buffer

                    args.max_pages = total_urls + 100

                    print(f"  SMALL SITE: Auto-adjusting max-pages to {args.max_pages} (all URLs + buffer)")

                elif total_urls <= 5000:

                    # Medium site: crawl all with notice

                    args.max_pages = total_urls + 200

                    estimated_time = f"{total_urls // 240} hours" if total_urls > 1000 else f"{total_urls // 4} minutes"

                    print(f"  Site has {total_urls} URLs — crawling all. This may take {estimated_time}.")

                elif total_urls > 5000:

                    # Large site: warn and potentially stop

                    if not args.force_full:

                        print(f"\n  LARGE SITE: {total_urls} URLs detected. Breakdown above.")

                        print(f"  Stopping — override with --max-pages {total_urls} or --force-full")

                        if _queue_available and _queue_is_audit:

                            try:

                                from crawl_queue import release_lock

                                release_lock(domain)

                            except:

                                pass

                        sys.exit(3)

                    else:

                        args.max_pages = total_urls + 500

                        print(f"  LARGE SITE: {total_urls} URLs detected. --force-full enabled, proceeding with max-pages {args.max_pages}")

        

        report['url_categories'] = url_categories

        

        # Build seed URLs

        seed_urls = [base_url, f'{base_url}/']

        seed_urls.extend(sitemap_urls)

    

    # ─── Deduplicate queue ───

    seen = set()

    crawl_queue = []

    skip_exts = frozenset(['.jpg', '.jpeg', '.png', '.gif', '.svg', '.pdf', '.css', '.js', '.ico', '.woff', '.woff2', '.ttf', '.mp4', '.mp3', '.zip', '.xml', '.webp', '.avif'])

    

    for url in seed_urls:

        parsed = urlparse(url)

        normalized = _dedup_url(f"{parsed.scheme}://{parsed.netloc}{parsed.path}")

        if any(parsed.path.lower().endswith(ext) for ext in skip_exts):

            continue

        if normalized not in seen and domain.replace('www.', '') in parsed.netloc.replace('www.', ''):

            seen.add(normalized)

            crawl_queue.append(_normalize_url(url))

    

    print(f"  Queue: {len(crawl_queue)} unique URLs")

    

    # ─── Resume mode ───

    pages = []

    if args.skip_urls_from and os.path.exists(args.skip_urls_from):

        prev = json.load(open(args.skip_urls_from, encoding='utf-8'))

        prev_pages = prev.get('pages', [])

        skip_set = set(_dedup_url(p['url']) for p in prev_pages)

        pages.extend(prev_pages)

        old_len = len(crawl_queue)

        crawl_queue = [u for u in crawl_queue if _dedup_url(u) not in skip_set]

        seen.update(skip_set)

        print(f"  [RESUME] Loaded {len(prev_pages)} pages. Queue: {old_len} -> {len(crawl_queue)}")

    

    # ─── Parse robots.txt disallows ───

    robots_disallows = []

    if not args.urls and report.get('robots_txt', {}).get('content'):

        robots_disallows = parse_robots_disallows(report['robots_txt']['content'])

        if robots_disallows:

            print(f"  Robots.txt disallow rules: {len(robots_disallows)}")

            # Filter queue: remove URLs blocked by robots.txt

            pre_filter = len(crawl_queue)

            crawl_queue = [u for u in crawl_queue if not is_blocked_by_robots(u, robots_disallows)]

            blocked = pre_filter - len(crawl_queue)

            if blocked:

                print(f"  Removed {blocked} URLs blocked by robots.txt (queue: {pre_filter} -> {len(crawl_queue)})")

    

    # ─── Crawl ───

    step = 2 if args.urls else 5

    total_steps = 3 if args.urls else 6

    print(f"[{step}/{total_steps}] Crawling pages (max {args.max_pages})...")

    

    crawl_idx = 0

    _bloat_warned = False

    _last_bloat_check_size = len(crawl_queue)

    while crawl_idx < len(crawl_queue) and (args.max_pages <= 0 or len(pages) < args.max_pages):

        url = crawl_queue[crawl_idx]

        crawl_idx += 1

        remaining = min(len(crawl_queue), args.max_pages) if args.max_pages > 0 else len(crawl_queue)

        print(f"  [{len(pages)+1}/{remaining}] {url[:80]}...")

        

        try:

            page = crawl_page(url, domain)

        except Exception as e:

            print(f"    ERROR: {e}")

            page = {'url': url, 'status': 0, 'error': str(e), 'response_time_s': 0}

        # Mark taxonomy and pagination pages

        parsed_url = urlparse(url)

        path = parsed_url.path.lower()

        query = parsed_url.query.lower()

        full_url = f"{path}?{query}" if query else path

        

        if re.search(r'/tags?/|/category/|/categories/|/author/|/archives?/|/topic/', path):

            page['is_taxonomy'] = True

        

        if re.search(r'/page/\d+/|\?page=\d+|\?paged=\d+|\?p=\d+', full_url):

            page['is_pagination'] = True

        

        # Don't store redirect source URLs as pages — they pollute downstream tools
        if page.get('is_redirect'):
            # Store in redirects list only, not as a page
            if 'redirects' not in report:
                report['redirects'] = []
            report['redirects'].append(page)
        else:
            pages.append(page)

        sys.stdout.flush()

        

        # Checkpoint every 200 pages

        if len(pages) % 200 == 0:

            slug = domain.replace('.', '-')

            # Use directory of output file for checkpoints, not the file itself
            cp_dir = os.path.dirname(args.output) if args.output else '.'
            if not cp_dir:
                cp_dir = '.'
            cp_dir = os.path.join(cp_dir, 'checkpoints')

            os.makedirs(cp_dir, exist_ok=True)

            cp_path = os.path.join(cp_dir, f'{slug}-checkpoint-{len(pages)}.json')

            with open(cp_path, 'w', encoding='utf-8') as f:

                json.dump({'domain': domain, 'pages': pages, 'checkpoint': len(pages)}, f, ensure_ascii=False)

            print(f"    [CHECKPOINT] Saved {len(pages)} pages to {cp_path}")

        

        # Progress notice at 1000 pages (no pause for non-interactive mode)

        if len(pages) == 1000 and len(crawl_queue) > crawl_idx:

            remaining_in_queue = len(crawl_queue) - crawl_idx

            print(f"\n    [MILESTONE] Crawled 1000 pages. {remaining_in_queue} more URLs in queue. Continuing...")

        

        # Discover new internal links (only in full crawl mode)

        if not args.urls and page.get('internal_links'):

            for link in page['internal_links']:

                link_url = link['url'] if isinstance(link, dict) else link

                parsed = urlparse(link_url)

                normalized = _dedup_url(f"{parsed.scheme}://{parsed.netloc}{parsed.path}")

                if any(parsed.path.lower().endswith(ext) for ext in skip_exts):

                    continue

                if normalized not in seen and domain.replace('www.', '') in parsed.netloc.replace('www.', ''):

                    seen.add(normalized)

                    crawl_queue.append(_normalize_url(link_url))

        

        # Mid-crawl bloat detection (check every 50 new URLs discovered)

        if not args.urls and len(crawl_queue) > _last_bloat_check_size + 50:

            bloat_patterns = detect_bloat(crawl_queue, seen, domain)

            if bloat_patterns and not _bloat_warned:

                print(f"\n    ⚠️ BLOAT DETECTED:")

                for pattern, count in bloat_patterns.items():

                    print(f"      {pattern}: {count} URLs")

                print(f"    These are likely thin/duplicate pages.")

                print(f"    Continuing crawl but flagging these in output...\n")

                _bloat_warned = True

            _last_bloat_check_size = len(crawl_queue)

        

        time.sleep(args.delay)

    

    # Crawl sitemap-only pages (not discovered via links)

    if not args.urls and sitemap_urls:

        crawled_urls = set(_dedup_url(p['url']) for p in pages)

        sitemap_only = [_normalize_url(u) for u in sitemap_urls if _dedup_url(u) not in crawled_urls]

        if sitemap_only and (args.max_pages <= 0 or len(pages) < args.max_pages):

            remaining_slots = (args.max_pages - len(pages)) if args.max_pages > 0 else len(sitemap_only)

            to_crawl = sitemap_only[:remaining_slots]

            print(f"\n  Crawling {len(to_crawl)} sitemap-only pages...")

            for i, url in enumerate(to_crawl):

                print(f"  [sitemap-only {i+1}/{len(to_crawl)}] {url[:80]}...")

                try:

                    page = crawl_page(url, domain)

                except Exception as e:

                    page = {'url': url, 'status': 0, 'error': str(e), 'response_time_s': 0}

                page['source'] = 'sitemap_only'

                # Same redirect filter as main crawl loop

                if page.get('is_redirect'):

                    if 'redirects' not in report:

                        report['redirects'] = []

                    report['redirects'].append(page)

                else:

                    pages.append(page)

                time.sleep(args.delay)

    

    # Final safety: deduplicate pages and strip any that leaked through as redirects

    clean_pages = dedupe_non_redirect_pages(pages)

    if not args.urls and sitemap_urls:

        sitemap_audit = build_sitemap_audit(sitemap_urls, clean_pages, report.get('redirects', []))

        missing_before_retry = list(sitemap_audit.get('missing_before_retry', []))

        if missing_before_retry:

            retry_sitemap_missing_urls(missing_before_retry, domain, report, clean_pages, args.delay)

            clean_pages = dedupe_non_redirect_pages(clean_pages)

            sitemap_audit = build_sitemap_audit(sitemap_urls, clean_pages, report.get('redirects', []))

            sitemap_audit['retry_attempted'] = True

            sitemap_audit['retried_urls'] = missing_before_retry

        else:

            sitemap_audit['retry_attempted'] = False

            sitemap_audit['retried_urls'] = []

        report['sitemap_audit'] = sitemap_audit

    report['pages'] = clean_pages

    pages = clean_pages

    report['crawl_stats'] = {

        'total_discovered': len(crawl_queue),

        'sitemap_urls': len(sitemap_urls),

        'crawled': len(pages),

        'sitemap_only_pages': len([p for p in pages if p.get('source') == 'sitemap_only']),

    }

    

    # ─── Summary ───

    step_final = 3 if args.urls else 6

    print(f"[{step_final}/{total_steps}] Generating summary...")

    

    ok_pages = [p for p in pages if p.get('status') == 200]

    

    # ─── Mark robots.txt blocked pages ───

    if robots_disallows:

        for p in pages:

            if is_blocked_by_robots(p['url'], robots_disallows):

                p['blocked_by_robots'] = True

                p['index_status'] = 'blocked_by_robots'

    

    # ─── Index status counts ───

    status_counts = {

        'indexable': 0,

        'noindex': 0,

        'nofollow': 0,

        'blocked_by_robots': 0,

        'non_200': 0,

        'redirected': 0,

    }

    for p in pages:

        if p.get('redirect_chain'):

            status_counts['redirected'] += 1

        elif p.get('status') != 200:

            status_counts['non_200'] += 1

        elif p.get('blocked_by_robots'):

            status_counts['blocked_by_robots'] += 1

        elif p.get('is_noindex'):

            status_counts['noindex'] += 1

        elif p.get('is_nofollow'):

            status_counts['nofollow'] += 1

        else:

            status_counts['indexable'] += 1

    

    # Analysable pages = 200 OK, not noindex, not blocked by robots

    analysable_pages = [p for p in ok_pages if p.get('index_status') == 'indexable']

    

    # Duplicate detection

    duplicates = find_duplicates(ok_pages)

    report['duplicates'] = duplicates

    

    # Thin content detection (< 200 words)

    thin_pages = [{'url': p['url'], 'word_count': p.get('word_count', 0)} for p in ok_pages if p.get('word_count', 0) < 200]

    

    # Final bloat detection for report

    final_bloat_patterns = detect_bloat(crawl_queue, seen, domain) if not args.urls else {}

    bloat_urls = []

    if final_bloat_patterns:

        for url in crawl_queue:

            parsed = urlparse(url)

            path = parsed.path.lower()

            query = parsed.query.lower()

            full_url = f"{path}?{query}" if query else path

            

            if (re.search(r'/tags?/|/category/|/categories/|/author/|/archives?/', path) or

                re.search(r'/page/\d+/|\?page=\d+|\?paged=\d+|\?p=\d+', full_url)):

                bloat_urls.append(url)

    

    report['bloat_detection'] = {

        'patterns_found': final_bloat_patterns,

        'bloat_detected': bool(final_bloat_patterns),

        'bloat_urls': bloat_urls[:100]  # Limit to first 100 for report size

    }

    

    redirect_pages = report.get('redirects', [])
    redirect_input = pages + redirect_pages

    report['summary'] = {

        'pages_crawled': len(pages),

        'pages_ok': len(ok_pages),

        'pages_error': len([p for p in pages if p.get('status') != 200]),

        'pages_redirected': len(redirect_pages),

        # Redirect diagnosis

        'redirect_analysis': _build_redirect_summary(redirect_input),

        'index_status': status_counts,

        'pages_analysable': len(analysable_pages),

        'avg_response_time': round(sum(p.get('response_time_s', 0) for p in pages) / len(pages), 3) if pages else 0,

        'avg_word_count': round(sum(p.get('word_count', 0) for p in ok_pages) / len(ok_pages)) if ok_pages else 0,

        'avg_text_ratio': round(sum(p.get('text_ratio', 0) for p in ok_pages) / len(ok_pages), 1) if ok_pages else 0,

        'total_word_count': sum(p.get('word_count', 0) for p in ok_pages),

        # Content issues

        'thin_content_pages': len(thin_pages),

        'thin_content_urls': thin_pages[:20],

        'pages_missing_h1': len([p for p in ok_pages if not p.get('h1s')]),

        'pages_multiple_h1': len([p for p in ok_pages if p.get('h1_count', 0) > 1]),

        'pages_missing_title': len([p for p in ok_pages if not p.get('title')]),

        'pages_long_title': len([p for p in ok_pages if p.get('title_length', 0) > 60]),

        'pages_short_title': len([p for p in ok_pages if 0 < p.get('title_length', 0) < 30]),

        'pages_missing_meta_desc': len([p for p in ok_pages if not p.get('meta_description')]),

        'pages_long_meta_desc': len([p for p in ok_pages if p.get('meta_description_length', 0) > 160]),

        'pages_short_meta_desc': len([p for p in ok_pages if 0 < p.get('meta_description_length', 0) < 70]),

        'pages_missing_canonical': len([p for p in ok_pages if not p.get('canonical')]),

        'pages_noindex': len([p for p in ok_pages if not p.get('indexable', True)]),

        'pages_with_hidden_heading_candidates': len([p for p in ok_pages if p.get('hidden_heading_candidates')]),

        'hidden_heading_candidates': sum(p.get('hidden_heading_candidates_count', 0) for p in ok_pages),

        # Duplicates

        'duplicate_titles': len(duplicates.get('duplicate_titles', {})),

        'duplicate_meta_descriptions': len(duplicates.get('duplicate_meta_descriptions', {})),

        'duplicate_h1s': len(duplicates.get('duplicate_h1s', {})),

        # Images

        'total_images': sum(p.get('images_count', 0) for p in ok_pages),

        'images_missing_alt': sum(p.get('images_missing_alt', 0) for p in ok_pages),

        'images_missing_dimensions': sum(p.get('images_missing_dimensions', 0) for p in ok_pages),

        'images_resolved_dimensions': sum(p.get('images_resolved_dimensions', 0) for p in ok_pages),

        'images_lazy_loaded': sum(p.get('images_lazy_loaded', 0) for p in ok_pages),

        # Links

        'avg_internal_links': round(sum(p.get('internal_links_count', 0) for p in ok_pages) / len(ok_pages)) if ok_pages else 0,

        'avg_external_links': round(sum(p.get('external_links_count', 0) for p in ok_pages) / len(ok_pages)) if ok_pages else 0,

        'total_nofollow_links': sum(p.get('nofollow_links_count', 0) for p in ok_pages),

        # Schema

        'pages_with_schema': len([p for p in ok_pages if p.get('json_ld')]),

        'pages_without_schema': len([p for p in ok_pages if not p.get('json_ld')]),

        'schema_types_found': list(set(t for p in ok_pages for t in p.get('schema_types', []))),

        # Security

        'security_headers': {

            'hsts': len([p for p in ok_pages if p.get('headers', {}).get('strict-transport-security')]),

            'x_frame_options': len([p for p in ok_pages if p.get('headers', {}).get('x-frame-options')]),

            'x_content_type': len([p for p in ok_pages if p.get('headers', {}).get('x-content-type-options')]),

            'csp': len([p for p in ok_pages if p.get('headers', {}).get('content-security-policy')]),

        }

    }

    

    # ─── Database Storage (Primary) ───

    db_enabled = not getattr(args, 'no_db', False)

    # Always define audit_id before DB storage to avoid NameError in session logging
    audit_id = getattr(args, 'audit_id', '') or str(uuid.uuid4()).replace('-', '')[:8]

    if db_enabled:

        try:

            start_time = globals().get('_crawl_start_time', 0.0)

            crawl_date_iso = datetime.now().isoformat()

            duration_seconds = time.time() - start_time

            

            # Calculate totals

            total_pages = len(pages)

            total_errors = len([p for p in pages if p.get('status', 0) != 200])

            

            # Store session data

            settings = {

                'max_pages': args.max_pages,

                'googlebot': getattr(args, 'googlebot', False),

                'render': getattr(args, 'render', False),

                'resolve_image_dimensions': _RESOLVE_IMAGE_DIMENSIONS,

                'store_html': getattr(args, 'store_html', False)

            }

            settings_json = json.dumps(settings)

            

            session_stored = store_crawl_session_data(

                audit_id, domain, crawl_date_iso, total_pages, 

                total_errors, duration_seconds, settings_json

            )

            

            if session_stored:

                print(f"Stored crawl session (audit_id: {audit_id})", flush=True)

            

            # Store all page data

            store_html = getattr(args, 'store_html', False)

            pages_stored = store_crawl_pages_data(audit_id, domain, crawl_date_iso, pages, store_html)

            

            if pages_stored > 0:

                print(f"Stored {pages_stored} pages in rankings.db", flush=True)

                if store_html:

                    html_size_mb = sum(len(p.get('_raw_html', '')) for p in pages) / (1024 * 1024)

                    print(f"  Including raw HTML ({html_size_mb:.1f} MB)", flush=True)

            

        except Exception as e:

            print(f"Warning: Database storage failed: {e}", flush=True)

    

    # ─── Legacy HTML & Body Text Storage (Optional) ───

    if not args.no_html and db_enabled:

        # Only run this block if legacy helpers exist (avoid NameError)
        if 'store_html_data' not in globals() or 'store_body_text_data' not in globals():
            print("Warning: Legacy HTML/body storage helpers not available — skipping crawl_data.db writes", flush=True)
        else:
            try:

                # Generate unique crawl ID (first 8 chars of uuid4)

                crawl_id = str(uuid.uuid4()).replace('-', '')[:8]

                crawl_date = datetime.now().isoformat()

                

                # Create database and store HTML + body text

                db_path = get_crawl_data_db_path()

                create_html_storage_db(db_path)

                

                # Store HTML data

                stored_count, total_compressed_size = store_html_data(db_path, crawl_id, domain, crawl_date, pages)

                

                if stored_count > 0:

                    size_mb = total_compressed_size / (1024 * 1024)

                    print(f"Stored HTML for {stored_count} pages in crawl_data.db ({size_mb:.1f} MB compressed)", flush=True)

                    

                # Store body text data

                body_stored_count = store_body_text_data(db_path, crawl_id, domain, crawl_date, pages)

                

                if body_stored_count > 0:

                    print(f"Stored body text for {body_stored_count} pages in crawl_data.db", flush=True)

            except Exception as e:

                print(f"Warning: HTML/body text storage failed: {e}", flush=True)



    # ─── Remove raw HTML from pages before JSON output ───

    for page in pages:

        page.pop('_raw_html', None)

    

    # ─── Save JSON (Optional) ───

    if not getattr(args, 'no_json', False):

        slug = domain.replace('.', '-')

        if args.output:

            # --output can be a file path (ends with .json) or a directory

            if args.output.endswith('.json'):

                out_path = args.output

                parent_dir = os.path.dirname(out_path)

                if parent_dir:

                    os.makedirs(parent_dir, exist_ok=True)

            else:

                os.makedirs(args.output, exist_ok=True)

                out_path = os.path.join(args.output, f'{slug}-crawl.json')

        else:

            out_path = f'{slug}-crawl.json'

        

        os.makedirs(os.path.dirname(out_path) if os.path.dirname(out_path) else '.', exist_ok=True)

        with open(out_path, 'w', encoding='utf-8') as f:

            json.dump(report, f, indent=2, ensure_ascii=False)

        

    

    # ─── Report ───

    s = report['summary']

    print(f"\n{'='*60}")

    print(f"CRAWL COMPLETE")

    print(f"{'='*60}")

    print(f"Pages crawled: {s['pages_crawled']} | OK: {s['pages_ok']} | Errors: {s['pages_error']} | Redirected: {s['pages_redirected']}")

    print(f"Avg response: {s['avg_response_time']}s | Avg words: {s['avg_word_count']} | Avg text ratio: {s['avg_text_ratio']}%")

    print(f"")

    idx = s.get('index_status', {})

    print(f"INDEX STATUS:")

    print(f"  Indexable: {idx.get('indexable', 0)} | Noindex: {idx.get('noindex', 0)} | Nofollow: {idx.get('nofollow', 0)}")

    print(f"  Blocked by robots: {idx.get('blocked_by_robots', 0)} | Non-200: {idx.get('non_200', 0)} | Redirected: {idx.get('redirected', 0)}")

    print(f"  Analysable pages (200 + indexable): {s.get('pages_analysable', 0)}")

    print(f"")

    print(f"CONTENT ISSUES:")

    print(f"  Missing H1: {s['pages_missing_h1']} | Multiple H1: {s['pages_multiple_h1']}")

    print(f"  Missing title: {s['pages_missing_title']} | Long title: {s['pages_long_title']} | Short title: {s['pages_short_title']}")

    print(f"  Missing meta desc: {s['pages_missing_meta_desc']} | Long: {s['pages_long_meta_desc']} | Short: {s['pages_short_meta_desc']}")

    print(f"  Missing canonical: {s['pages_missing_canonical']} | Noindex: {s['pages_noindex']}")

    print(f"  Thin content (<200 words): {s['thin_content_pages']}")

    print(f"  Hidden heading candidates: {s.get('hidden_heading_candidates', 0)} on {s.get('pages_with_hidden_heading_candidates', 0)} pages")

    print(f"  Duplicates - Titles: {s['duplicate_titles']} | Meta desc: {s['duplicate_meta_descriptions']} | H1s: {s['duplicate_h1s']}")

    print(f"")

    print(f"IMAGES: {s['total_images']} total | Missing alt: {s['images_missing_alt']} | Missing dimensions: {s['images_missing_dimensions']} | Resolved natural dims: {s.get('images_resolved_dimensions', 0)} | Lazy: {s['images_lazy_loaded']}")

    print(f"LINKS: Avg internal: {s['avg_internal_links']} | Avg external: {s['avg_external_links']} | Nofollow: {s['total_nofollow_links']}")

    print(f"SCHEMA: {s['pages_with_schema']} pages with | {s['pages_without_schema']} without | Types: {', '.join(s['schema_types_found']) or 'none'}")

    

    # Redirect diagnosis report

    redir = s.get('redirect_analysis', {})

    if redir.get('total_redirecting', 0) > 0:

        print(f"")

        print(f"REDIRECT DIAGNOSIS:")

        print(f"  Total redirecting URLs: {redir['total_redirecting']}")

        sev = redir.get('severity_counts', {})

        print(f"  Severity: OK={sev.get('ok',0)} | Warning={sev.get('warning',0)} | Critical={sev.get('critical',0)}")

        print(f"  Chains by hops: {redir.get('chains_by_hops', {})}")

        if redir.get('loops_detected'):

            print(f"  🔴 LOOPS DETECTED: {redir['loops_detected']} — {redir.get('loop_urls', [])}")

        if redir.get('mixed_type_chains'):

            print(f"  ⚠️  Mixed 301+302 chains: {redir['mixed_type_chains']}")

        if redir.get('has_302_chains'):

            print(f"  ⚠️  302 (temp) redirects: {redir['has_302_chains']} — link equity at risk")

        if redir.get('patterns_found'):

            print(f"  Patterns: {', '.join(redir['patterns_found'])}")

        if redir.get('high_equity_risk'):

            print(f"  🔴 HIGH EQUITY RISK URLs:")

            for r in redir['high_equity_risk']:

                print(f"    {r['url']} → {r['final_url']} ({r['hops']} hops, {r['risk']} risk)")

                if r.get('recommendation'):

                    print(f"      Fix: {r['recommendation']}")

    sitemap_audit = report.get('sitemap_audit', {})

    if sitemap_audit:

        print(f"")

        print("SITEMAP AUDIT:")

        print(
            f"  Total URLs: {sitemap_audit.get('total_urls', 0)} | "
            f"OK pages: {sitemap_audit.get('ok_pages', 0)} | "
            f"Redirecting sitemap URLs: {sitemap_audit.get('redirecting_urls_count', 0)} | "
            f"True missing after retry: {sitemap_audit.get('missing_after_retry_count', 0)}"
        )

        print(
            f"  Covered by final only: {sitemap_audit.get('covered_by_final_only_count', 0)} | "
            f"Crawled not in sitemap: {sitemap_audit.get('crawled_not_in_sitemap_count', 0)} | "
            f"Coverage: {sitemap_audit.get('coverage_pct', 0)}%"
        )

        if sitemap_audit.get('retry_attempted'):
            print(f"  Retry attempted for {len(sitemap_audit.get('retried_urls', []))} sitemap URL(s)")

        redirecting_examples = sitemap_audit.get('redirecting_urls', [])[:5]
        if redirecting_examples:
            print("  Redirecting sitemap URLs (first 5):")
            for item in redirecting_examples:
                print(f"    {item.get('url', '')} -> {item.get('final_url', '')}")

        missing_examples = sitemap_audit.get('missing_after_retry', [])[:5]
        if missing_examples:
            print("  Missing after retry (first 5):")
            for url in missing_examples:
                print(f"    {url}")

    

    # Enhanced scope summary

    if not args.urls:  # Only show scope info for full crawls

        print(f"")

        print(f"SCOPE:")

        crawl_stats = report.get('crawl_stats', {})

        sitemap_count = crawl_stats.get('sitemap_urls', 0)

        discovered_count = crawl_stats.get('total_discovered', 0)

        crawled_count = crawl_stats.get('crawled', 0)

        print(f"  Sitemap URLs: {sitemap_count} | Discovered: {discovered_count} | Total crawled: {crawled_count}")

        

        # Show categorization if available

        cats = url_categories

        if cats:

            service_count = len(cats.get('service_pages', []))

            blog_count = len(cats.get('blog_posts', []))

            location_count = len(cats.get('location_pages', []))

            tag_count = len(cats.get('tag_pages', []))

            pagination_count = len(cats.get('pagination', []))

            other_count = len(cats.get('other', []))

            print(f"  Categories: Service={service_count} Blog={blog_count} Location={location_count} Tag/Cat={tag_count} Pagination={pagination_count} Other={other_count}")

        

        # Show bloat status

        bloat_info = report.get('bloat_detection', {})

        bloat_detected = "Yes" if bloat_info.get('bloat_detected') else "No"

        print(f"  Bloat detected: {bloat_detected}")

        

        if bloat_info.get('patterns_found'):

            print(f"    Bloat patterns: {', '.join(f'{k}={v}' for k, v in bloat_info['patterns_found'].items())}")

    

    print(f"")



    print(f"{'='*60}")

    if args.strict_sitemap:
        sitemap_summary = report.get('sitemap', {})
        if not sitemap_summary.get('found') or crawl_stats.get('sitemap_urls', 0) <= 0:
            print("STRICT SITEMAP CHECK FAILED: no sitemap URL evidence was collected")
            sys.exit(1)

        if report.get('sitemap_audit'):
            sitemap_audit = report['sitemap_audit']
            issue_count = sitemap_audit.get('redirecting_urls_count', 0) + sitemap_audit.get('missing_after_retry_count', 0)
            if issue_count:
                print("STRICT SITEMAP CHECK FAILED")
                sys.exit(1)





if __name__ == '__main__':

    main()

