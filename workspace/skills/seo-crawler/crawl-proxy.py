"""
SEO Technical Crawler — Zero-LLM data collection
Modeled after Screaming Frog core features.
Crawls a site and saves raw technical SEO data for later analysis.

Usage: python crawl.py <domain> [--max-pages 50] [--output clients/] [--urls "url1,url2,url3"]
"""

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
from html.parser import HTMLParser
from datetime import datetime
from urllib.parse import urljoin, urlparse
import xml.etree.ElementTree as ET
from collections import Counter

try:
    from PIL import Image
except Exception:
    Image = None

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', line_buffering=True)

# ─── HTML Parser ───────────────────────────────────────────────

SKIP_TAGS = frozenset(['script', 'style', 'noscript', 'svg', 'path'])
NAV_TAGS = frozenset(['nav', 'footer', 'header'])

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
                self._in_link = True
                self._current_link = {
                    'href': href,
                    'text': '',
                    'rel': rel,
                    'nofollow': 'nofollow' in rel,
                    'target': attrs_dict.get('target', ''),
                    'title': attrs_dict.get('title', ''),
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
        # Skip region tracking
        if tag in SKIP_TAGS:
            self._skip_depth = max(0, self._skip_depth - 1)
            if tag == 'script' and self.in_json_ld:
                self.in_json_ld = False
                try:
                    self.json_ld.append(json.loads(self.json_ld_buf))
                except Exception:
                    if self.json_ld_buf.strip():
                        self.json_ld.append({'_raw': self.json_ld_buf[:500], '_error': 'parse failed'})
            return
        
        if tag in NAV_TAGS:
            self._nav_depth = max(0, self._nav_depth - 1)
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
            self._in_heading = None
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
        
        # Title / heading text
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
            full = urljoin(base_url, link['href'])
            parsed = urlparse(full)
            clean_netloc = parsed.netloc.replace('www.', '')
            entry = {
                'url': full,
                'anchor': link['text'],
                'rel': link['rel'],
                'nofollow': link['nofollow'],
            }
            if parsed.scheme in ('tel', 'mailto'):
                self.contact_links.append(entry)
            elif link['href'].startswith('#') or parsed.fragment:
                # keep placeholder/hash links visible for audits
                self.placeholder_links.append(entry)
                if self.domain in clean_netloc:
                    self.internal_links.append(entry)
            elif self.domain in clean_netloc:
                self.internal_links.append(entry)
            else:
                if parsed.scheme in ('http', 'https'):
                    self.external_links.append(entry)

    def get_body_text(self):
        return ' '.join(self.body_text_parts)

    def get_word_count(self):
        text = self.get_body_text()
        return len(text.split()) if text else 0


# ─── Fetch helpers ─────────────────────────────────────────────

CHROME_UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
GOOGLEBOT_UA = 'Mozilla/5.0 (compatible; Googlebot/2.1; +[URL_REDACTED])'

_active_ua = CHROME_UA
_RESOLVE_IMAGE_DIMENSIONS = False
_IMAGE_DIMENSIONS_MAX_PER_PAGE = 20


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


def fetch_url(url, timeout=15, follow_redirects=True):
    """Fetch a URL and return (status, headers, body, response_time, error, size, redirect_chain)"""
    start = time.time()
    redirect_chain = []
    
    # Use proxy if configured
    if _PROXY_URL:
        try:
            import requests
            proxies = {'http': _PROXY_URL, 'https': _PROXY_URL}
            response = requests.get(url, headers={'User-Agent': _active_ua}, proxies=proxies, timeout=timeout, allow_redirects=follow_redirects)
            
            # Build redirect chain from response history
            for resp in response.history:
                redirect_chain.append({'url': resp.url, 'status': resp.status_code, 'location': resp.headers.get('Location')})
            
            # Add final URL to redirect chain if redirected
            if redirect_chain and response.url != url:
                redirect_chain.append({'url': response.url, 'status': response.status_code, 'location': None})
            
            elapsed = time.time() - start
            return response.status_code, dict(response.headers), response.text, elapsed, None, len(response.content), redirect_chain
            
        except Exception as e:
            elapsed = time.time() - start
            return 0, {}, '', elapsed, str(e), 0, redirect_chain
    
    # Original urllib method for non-proxy requests
    try:
        ctx = ssl.create_default_context()
        try:
            import certifi
            ctx.load_verify_locations(certifi.where())
        except ImportError:
            pass
        
        # Build opener that tracks redirects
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
            # Fallback: disable verification (Windows cert store issues)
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
        
        # Add final URL to redirect chain if redirected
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
    """Fetch URL as bytes (for image dimension resolution)."""
    # Use proxy if configured
    if _PROXY_URL:
        try:
            import requests
            proxies = {'http': _PROXY_URL, 'https': _PROXY_URL}
            response = requests.get(url, headers={'User-Agent': _active_ua}, proxies=proxies, timeout=timeout)
            return response.status_code, dict(response.headers), response.content, None
        except Exception as e:
            return 0, {}, b'', str(e)
    
    # Original urllib method for non-proxy requests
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


def parse_sitemap(url, max_urls=10000):
    """Parse sitemap.xml and return list of URLs"""
    status, headers, body, _, error, _, _ = fetch_url(url)
    if status != 200 or not body:
        return {'found': False, 'error': error or f'Status {status}', 'urls': []}
    
    urls = []
    try:
        root = ET.fromstring(body)
        ns = {'sm': '[URL_REDACTED]'}
        
        # Check if it's a sitemap index
        sitemaps = root.findall('.//sm:sitemap/sm:loc', ns)
        if sitemaps:
            sub_urls = []
            for sm in sitemaps[:10]:
                sub_status, _, sub_body, _, _, _, _ = fetch_url(sm.text)
                if sub_status == 200 and sub_body:
                    try:
                        sub_root = ET.fromstring(sub_body)
                        for loc in sub_root.findall('.//sm:url/sm:loc', ns):
                            sub_urls.append(loc.text)
                    except Exception:
                        pass
            return {'found': True, 'type': 'sitemap_index', 'sub_sitemaps': len(sitemaps), 'urls': sub_urls[:max_urls], 'total_urls': len(sub_urls)}
        
        # Regular sitemap
        for url_elem in root.findall('.//sm:url', ns):
            loc = url_elem.find('sm:loc', ns)
            lastmod = url_elem.find('sm:lastmod', ns)
            if loc is not None:
                entry = {'loc': loc.text}
                if lastmod is not None:
                    entry['lastmod'] = lastmod.text
                urls.append(entry)
        
        return {'found': True, 'type': 'sitemap', 'urls': [u['loc'] for u in urls[:max_urls]], 'total_urls': len(urls), 'has_lastmod': any('lastmod' in u for u in urls)}
    except Exception as e:
        return {'found': False, 'error': str(e), 'raw_snippet': body[:500]}


def crawl_page(url, domain):
    """Crawl a single page and extract SEO data (Screaming Frog-style)"""
    status, headers, body, response_time, error, size, redirect_chain = fetch_url(url)
    
    result = {
        'url': url,
        'status': status,
        'response_time_s': round(response_time, 3),
        'size_bytes': size,
        'error': error,
    }
    
    # Redirect chain
    if redirect_chain:
        result['redirect_chain'] = redirect_chain
        result['final_url'] = redirect_chain[-1]['url'] if redirect_chain else url
    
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
        parser.canonical.rstrip('/') == url.rstrip('/')
    )
    
    # ─── Headings ───
    result['h1s'] = parser.h1s
    result['h1_count'] = len(parser.h1s)
    result['h2s'] = parser.h2s[:30]
    result['h2_count'] = len(parser.h2s)
    result['h3s'] = parser.h3s[:30]
    result['h3_count'] = len(parser.h3s)
    result['h4s'] = parser.h4s[:20]
    result['h4_count'] = len(parser.h4s)
    result['heading_sequence'] = parser.heading_sequence[:100]
    
    # ─── Body Text & Paragraphs ───
    body_text = parser.get_body_text()
    result['word_count'] = parser.get_word_count()
    
    # Fallback: if no <p> paragraphs extracted but page has body text,
    # reconstruct paragraphs from body_text_parts (handles pages built
    # with <span>/<div> instead of <p> tags, e.g. Adobe Muse exports)
    if not parser.paragraphs and parser.body_text_parts:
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
    
    result['paragraphs'] = parser.paragraphs[:30]  # Cap at 30 for JSON size
    result['paragraph_count'] = len(parser.paragraphs)
    result['sections'] = [
        {'h2': s['h2'], 'paragraphs': s['paragraphs'][:10]}
        for s in parser.sections[:15]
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
        u = link['url'].rstrip('/')
        if u not in internal_seen:
            internal_seen[u] = {'url': link['url'], 'anchors': [], 'nofollow': link['nofollow'], 'rels': []}
        if link['anchor']:
            internal_seen[u]['anchors'].append(link['anchor'])
        if link.get('rel'):
            internal_seen[u]['rels'].append(link['rel'])
    result['internal_links'] = list(internal_seen.values())[:100]
    result['internal_links_count'] = len(internal_seen)
    result['unique_internal_links'] = len(internal_seen)
    result['placeholder_links_count'] = len(parser.placeholder_links)
    result['contact_links'] = parser.contact_links[:50]
    result['contact_links_count'] = len(parser.contact_links)
    
    # ─── External Links (with anchor text) ───
    external_seen = {}
    for link in parser.external_links:
        u = link['url'].rstrip('/')
        if u not in external_seen:
            external_seen[u] = {'url': link['url'], 'anchors': [], 'nofollow': link['nofollow'], 'rels': []}
        if link['anchor']:
            external_seen[u]['anchors'].append(link['anchor'])
        if link.get('rel'):
            external_seen[u]['rels'].append(link['rel'])
    result['external_links'] = list(external_seen.values())[:50]
    result['external_links_count'] = len(external_seen)
    result['nofollow_links_count'] = sum(1 for l in parser.links if l.get('nofollow'))
    
    # ─── Images (full detail) ───
    images = parser.images[:100]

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
    arg_parser.add_argument('--proxy', default='', help='Proxy URL to use for requests')
    args = arg_parser.parse_args()
    
    global _active_ua, _RESOLVE_IMAGE_DIMENSIONS, _IMAGE_DIMENSIONS_MAX_PER_PAGE, _PROXY_URL
    robots_disallows = []  # initialized early for all code paths
    _RESOLVE_IMAGE_DIMENSIONS = bool(args.resolve_image_dimensions)
    _IMAGE_DIMENSIONS_MAX_PER_PAGE = max(1, int(args.image_dimensions_max_per_page or 20))
    _PROXY_URL = args.proxy
    if args.googlebot:
        _active_ua = GOOGLEBOT_UA
        print("*** GOOGLEBOT MODE: Emulating Googlebot/2.1 user-agent ***\n")
    if _PROXY_URL:
        print(f"*** PROXY MODE: Using proxy for requests ***\n")
    
    domain = args.domain.replace('https://', '').replace('http://', '').rstrip('/')
    base_url = f'https://{domain}'
    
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
        sitemap_url = f'{base_url}/sitemap.xml'
        if robots_body:
            for line in robots_body.split('\n'):
                if line.lower().strip().startswith('sitemap:'):
                    sitemap_url = line.split(':', 1)[1].strip()
                    break
        
        report['sitemap'] = parse_sitemap(sitemap_url)
        sitemap_urls = report['sitemap'].get('urls', []) if report['sitemap']['found'] else []
        print(f"  Found: {report['sitemap']['found']} | URLs: {report['sitemap'].get('total_urls', 0)}")
        
        # Try alt sitemaps if none found
        if not report['sitemap']['found']:
            for alt in [f'{base_url}/sitemap_index.xml', f'{base_url}/wp-sitemap.xml', f'{base_url}/post-sitemap.xml']:
                sm_result = parse_sitemap(alt)
                if sm_result['found']:
                    print(f"  Found alt sitemap: {alt} ({sm_result.get('total_urls', 0)} URLs)")
                    sitemap_urls = sm_result.get('urls', [])
                    report['sitemap_alt'] = {'url': alt, **sm_result}
                    break
        
        # Build seed URLs
        seed_urls = [base_url, f'{base_url}/']
        seed_urls.extend(sitemap_urls)
    
    # ─── Deduplicate queue ───
    seen = set()
    crawl_queue = []
    skip_exts = frozenset(['.jpg', '.jpeg', '.png', '.gif', '.svg', '.pdf', '.css', '.js', '.ico', '.woff', '.woff2', '.ttf', '.mp4', '.mp3', '.zip', '.xml', '.webp', '.avif'])
    # Permanent URL path blocklist — these are never real pages
    skip_paths = ['/cdn-cgi/', '/wp-admin/', '/wp-login', '/wp-includes/', '/wp-content/uploads/',
                  '/xmlrpc.php', '/wp-json/', '/.well-known/', '/feed/', '/trackback/']
    
    for url in seed_urls:
        parsed = urlparse(url)
        normalized = f"{parsed.scheme}://{parsed.netloc}{parsed.path}".rstrip('/')
        if any(parsed.path.lower().endswith(ext) for ext in skip_exts):
            continue
        if any(skip in parsed.path.lower() for skip in skip_paths):
            continue
        if normalized not in seen and domain.replace('www.', '') in parsed.netloc.replace('www.', ''):
            seen.add(normalized)
            crawl_queue.append(url)
    
    print(f"  Queue: {len(crawl_queue)} unique URLs")
    
    # ─── Resume mode ───
    pages = []
    if args.skip_urls_from and os.path.exists(args.skip_urls_from):
        prev = json.load(open(args.skip_urls_from, encoding='utf-8'))
        prev_pages = prev.get('pages', [])
        skip_set = set(p['url'].rstrip('/') for p in prev_pages)
        pages.extend(prev_pages)
        old_len = len(crawl_queue)
        crawl_queue = [u for u in crawl_queue if u.rstrip('/') not in skip_set]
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
        pages.append(page)
        sys.stdout.flush()
        
        # Checkpoint every 200 pages
        if len(pages) % 200 == 0:
            slug = domain.replace('.', '-')
            cp_dir = args.output if args.output else '.'
            os.makedirs(cp_dir, exist_ok=True)
            cp_path = os.path.join(cp_dir, f'{slug}-checkpoint-{len(pages)}.json')
            with open(cp_path, 'w', encoding='utf-8') as f:
                json.dump({'domain': domain, 'pages': pages, 'checkpoint': len(pages)}, f, ensure_ascii=False)
            print(f"    [CHECKPOINT] Saved {len(pages)} pages to {cp_path}")
        
        # Pause at 1000 pages to ask user if they want to continue
        if len(pages) == 1000 and len(crawl_queue) > crawl_idx:
            remaining_in_queue = len(crawl_queue) - crawl_idx
            print(f"\n    {'='*50}")
            print(f"    [PAUSE] Crawled 1000 pages. {remaining_in_queue} more URLs in queue.")
            print(f"    Continue crawling? (y/n, default: y)")
            print(f"    {'='*50}")
            try:
                answer = input("    > ").strip().lower()
                if answer == 'n' or answer == 'no':
                    print(f"    Stopping crawl at 1000 pages.")
                    break
                else:
                    print(f"    Continuing crawl...")
            except (EOFError, KeyboardInterrupt):
                # Non-interactive mode (piped/background) — continue automatically
                print(f"    [NON-INTERACTIVE] Continuing crawl automatically...")
        
        # Discover new internal links (only in full crawl mode)
        if not args.urls and page.get('internal_links'):
            for link in page['internal_links']:
                link_url = link['url'] if isinstance(link, dict) else link
                parsed = urlparse(link_url)
                normalized = f"{parsed.scheme}://{parsed.netloc}{parsed.path}".rstrip('/')
                if any(parsed.path.lower().endswith(ext) for ext in skip_exts):
                    continue
                if any(skip in parsed.path.lower() for skip in skip_paths):
                    continue
                if normalized not in seen and domain.replace('www.', '') in parsed.netloc.replace('www.', ''):
                    seen.add(normalized)
                    crawl_queue.append(link_url)
        
        time.sleep(args.delay)
    
    # Crawl sitemap-only pages (not discovered via links)
    if not args.urls and sitemap_urls:
        crawled_urls = set(p['url'].rstrip('/') for p in pages)
        sitemap_only = [u for u in sitemap_urls if u.rstrip('/') not in crawled_urls]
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
                pages.append(page)
                time.sleep(args.delay)
    
    report['pages'] = pages

    # ─── Mark pages found in sitemap ───
    if sitemap_urls:
        def _normalize_for_sitemap(url):
            """Normalize URL for sitemap matching: lowercase, strip www, strip trailing slash."""
            from urllib.parse import urlparse
            u = url.strip().lower()
            parsed = urlparse(u)
            host = parsed.netloc.replace('www.', '')
            path = parsed.path.rstrip('/') or '/'
            return f"{parsed.scheme}://{host}{path}"

        sitemap_normalized = set(_normalize_for_sitemap(u) for u in sitemap_urls)
        matched = 0
        for p in pages:
            if _normalize_for_sitemap(p['url']) in sitemap_normalized:
                p['in_sitemap'] = True
                matched += 1
            else:
                p['in_sitemap'] = False
        print(f"  Sitemap coverage: {matched}/{len(pages)} crawled pages found in sitemap")
    else:
        for p in pages:
            p['in_sitemap'] = False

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
    
    report['summary'] = {
        'pages_crawled': len(pages),
        'pages_ok': len(ok_pages),
        'pages_error': len([p for p in pages if p.get('status') != 200]),
        'pages_redirected': len([p for p in pages if p.get('redirect_chain')]),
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
    
    # ─── Save ───
    slug = domain.replace('.', '-')
    if args.output:
        os.makedirs(args.output, exist_ok=True)
        out_path = os.path.join(args.output, f'{slug}-crawl.json')
    else:
        out_path = f'{slug}-crawl.json'
    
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
    print(f"  Duplicates - Titles: {s['duplicate_titles']} | Meta desc: {s['duplicate_meta_descriptions']} | H1s: {s['duplicate_h1s']}")
    print(f"")
    print(f"IMAGES: {s['total_images']} total | Missing alt: {s['images_missing_alt']} | Missing dimensions: {s['images_missing_dimensions']} | Resolved natural dims: {s.get('images_resolved_dimensions', 0)} | Lazy: {s['images_lazy_loaded']}")
    print(f"LINKS: Avg internal: {s['avg_internal_links']} | Avg external: {s['avg_external_links']} | Nofollow: {s['total_nofollow_links']}")
    print(f"SCHEMA: {s['pages_with_schema']} pages with | {s['pages_without_schema']} without | Types: {', '.join(s['schema_types_found']) or 'none'}")
    print(f"")
    print(f"Output: {out_path}")
    print(f"{'='*60}")


if __name__ == '__main__':
    main()
