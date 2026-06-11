#!/usr/bin/env python3
"""
LEGACY UNIVERSAL AUDIT PIPELINE — kept as a reference/fallback script.
The canonical production audit workflow now lives in tools/audit-pipeline-v2.lobster.

Usage:
    python tools/audit_pipeline.py --audit-id 37 --campaign-id 1619594 --domain [REDACTED_NAME]law.com \
        --crawl data/crawls/[REDACTED_NAME]-2026-03-31/[REDACTED_NAME]law-com-crawl.json \
        --client "[REDACTED_NAME] Law" --location "Los Angeles" --industry law

Phases:
    1. Data collection (crawl validation + URL normalization)
    2. Analysis tools (all 20+ tools)
    3. Phase 2 gate (validate data quality)
    4. Rec generation (H1, H2, semantic triples, interlinks, schema, thin content, etc.)
    4.5. Rec enrichment
    4.55. Rec spot check (sample every source_tool, validate quality)
    4.6. H1/H2/H3/H4 Rewrite Generation (reads page content, matches tone, semantic SEO)
    5. Post-rec cleanup
    6. Completeness check
    7. Pre-doc quality gate (8 structural checks on DB recs)
    8. Doc review (structural pattern review — strategic review done by main agent)

CONTENT WRITING RULES (MANDATORY — NO EXCEPTIONS):
    Every LLM-generated content in this pipeline MUST:
    1. Import tools/content_writing_rules.py and use CONTENT_WRITING_SYSTEM_PROMPT
    2. Read the actual page content (500+ chars) to match voice and tone
    3. Apply semantic SEO (entity salience, natural keywords, topical relevance)
    4. Run validate_content() on output before saving to DB
    5. Never produce AI slop (banned phrases in content_writing_rules.py)
    
    This applies to: H1s, H2s, FAQs, meta descriptions, opening paragraphs,
    section rewrites, and ANY other content written for client pages.
    
    Source of truth: tools/content_writing_rules.py
"""
import subprocess, sys, os, sqlite3, json, time, argparse, h[REDACTED_NAME]b
from collections import defaultdict
from urllib.parse import urlparse

sys.stdout.reconfigure(encoding='utf-8')

# Ensure workspace is in path for imports
workspace = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if workspace not in sys.path:
    sys.path.insert(0, workspace)

# Import industry validation
try:
    from tools.industry_validator import validate_tool_industry, resolve_industry_for_audit
except ImportError:
    print("WARNING: Could not import industry_validator. Industry validation disabled.")
    def validate_tool_industry(*args, **kwargs):
        return True, ""
    def resolve_industry_for_audit(db_path, audit_id, industry='', **kwargs):
        return industry or 'general'

from tools.industry_validator import resolve_industry_for_audit

def run_tool(name, cmd, timeout=300):
    """Run a tool and return status."""
    print(f"\n{'='*60}")
    print(f"RUNNING: {name}")
    print(f"{'='*60}")
    try:
        result = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout,
                                env={**os.environ, 'PYTHONIOENCODING': 'utf-8'})
        output = result.stdout + result.stderr
        lines = output.strip().split('\n')
        for line in lines[-5:]:
            print(f"  {line}")
        status = 'ok' if result.returncode == 0 else 'error'
        print(f"  STATUS: {status}")
        return status, output
    except subprocess.TimeoutExpired:
        print(f"  TIMEOUT")
        return 'timeout', ''
    except Exception as e:
        print(f"  ERROR: {e}")
        return 'error', str(e)


def classify_pages(crawl_data, domain):
    """Classify pages into practice/service, articles, core."""
    pages = [p for p in crawl_data['pages'] if not p.get('is_redirect') and p.get('status') == 200]
    
    categories = {'service': [], 'article': [], 'core': [], 'other': []}
    core_slugs = ['', 'about', 'contact', 'contact-us', 'terms-of-use', 'privacy-policy', 
                  'terms-and-conditions', 'sitemap']
    service_indicators = ['/practice-areas/', '/services/', '/our-services/', '/what-we-do/']
    
    for p in pages:
        url = p['url']
        path = url.replace(f'https://{domain}/', '').replace(f'https://www.{domain}/', '').rstrip('/')
        url_lower = url.lower()
        
        if any(ind in url_lower for ind in service_indicators):
            categories['service'].append(p)
        elif path in core_slugs:
            categories['core'].append(p)
        elif path and '/' not in path:
            # Root-level page with long slug = likely article/blog
            categories['article'].append(p)
        else:
            categories['other'].append(p)
    
    return categories, pages


def generate_rec_hash(audit_id, page_url, title, category=''):
    hash_input = f"{audit_id}|{(page_url or '').lower().rstrip('/')}|{(title or '')}|{(category or '')}"
    return h[REDACTED_NAME]b.sha256(hash_input.encode()).hexdigest()[:16]


def safe_add_rec(conn, audit_id, campaign_id, url, title, details, category, priority, tool):
    """Validate + dedup + insert rec."""
    c = conn.cursor()
    
    # Junk URL check
    junk = ['/cdn-cgi/', '/wp-admin/', '/wp-login', '/hub', '/sample-page', '/email-protection']
    if any(j in (url or '').lower() for j in junk):
        return False
    
    # Vague phrase check
    vague = ['expand service descriptions', 'add customer pain points', 'major content overhaul needed',
             'improve content quality', 'add more content', 'optimize for seo']
    if any(v in (details or '').lower() for v in vague):
        return False
    
    # Dedup
    rec_hash = generate_rec_hash(audit_id, url, title, category)
    c.execute("SELECT 1 FROM recommendations WHERE rec_hash=?", (rec_hash,))
    if c.fetchone():
        return False
    
    c.execute("""INSERT INTO recommendations 
                 (audit_id, campaign_id, page_url, title, details, category, priority, source_tool, status, rec_hash)
                 VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?)""",
              (audit_id, campaign_id, url, title, details, category, priority, tool, rec_hash))
    conn.commit()
    return True


def phase_gate(conn, audit_id, phase, crawl_path=None):
    """Run phase gate. Returns (pass, errors)."""
    c = conn.cursor()
    errors = []
    
    if phase == 2:
        required = {'technical_seo_checks': 10, 'qrg_scores': 5, 'abcd_scores': 5,
                     'content_dispositions': 5, 'pagerank_scores': 5, 'internal_link_depth': 5}
        for table, min_rows in required.items():
            try:
                c.execute(f"SELECT COUNT(*) FROM {table} WHERE audit_id=?", (audit_id,))
                count = c.fetchone()[0]
                if count < min_rows:
                    errors.append(f"{table}: {count} rows (need {min_rows}+)")
            except:
                errors.append(f"{table}: query failed")
        
        # PageRank variation
        c.execute("SELECT pagerank_score FROM pagerank_scores WHERE audit_id=?", (audit_id,))
        scores = [r[0] for r in c.fetchall()]
        if scores and len(set(round(s, 6) for s in scores)) < 5:
            errors.append("PageRank lacks variation")
    
    elif phase == 3:
        c.execute("SELECT COUNT(*) FROM recommendations WHERE audit_id=?", (audit_id,))
        if c.fetchone()[0] == 0:
            errors.append("Zero recommendations")
        
        # Junk URL check
        for pattern in ['/cdn-cgi/', '/wp-admin/', '/hub', '/sample-page']:
            c.execute("SELECT COUNT(*) FROM recommendations WHERE audit_id=? AND page_url LIKE ?",
                      (audit_id, f'%{pattern}%'))
            if c.fetchone()[0] > 0:
                errors.append(f"Junk URL recs found: {pattern}")
    
    passed = len(errors) == 0
    return passed, errors


# ═══════════════════════════════════════════════════════════
# PHASE 4: REC GENERATION — ALL TOOLS
# This is the part that was missing. Every tool with data
# MUST produce recs. No exceptions.
# ═══════════════════════════════════════════════════════════

def generate_h1_recs(conn, audit_id, campaign_id, crawl_data, domain, brand, location):
    """H1 analysis — check every page for H1 issues."""
    added = 0
    for p in crawl_data['pages']:
        if p.get('is_redirect') or p.get('status', 200) != 200:
            continue
        url = p['url']
        h1 = p.get('h1s', [''])[0] if p.get('h1s') else ''
        h1_lower = h1.lower()
        
        if not h1:
            if safe_add_rec(conn, audit_id, campaign_id, url, 'Add missing H1 tag',
                f'WHAT: Page has no H1 tag\n'
                f'WHY: H1 is the strongest on-page ranking signal. Missing H1 = invisible to Google.\n'
                f'HOW: Add H1 with primary keyword + location.',
                'h1_rewrite', 'high', 'h1_analysis'):
                added += 1
        elif brand.lower().split()[0] in h1_lower:  # Brand in H1
            if safe_add_rec(conn, audit_id, campaign_id, url,
                f'Remove brand from H1: {h1[:50]}',
                f'WHAT: H1 contains brand name\n'
                f'WHY: Brand goes in opening paragraph as semantic triple, not H1. H1 should be keyword-first.\n'
                f'CURRENT TEXT:\n"{h1}"\n'
                f'SUGGESTED: Remove brand, keep service keyword + location.\n'
                f'WHAT CHANGED:\n- Removed brand from H1\n- H1 now matches search query format',
                'h1_rewrite', 'high', 'h1_analysis'):
                added += 1
        elif len(h1) > 70:
            if safe_add_rec(conn, audit_id, campaign_id, url,
                f'Shorten H1 ({len(h1)} chars): {h1[:40]}...',
                f'WHAT: H1 is {len(h1)} characters — over 70 char max\n'
                f'WHY: Long H1s get truncated and dilute keyword focus.\n'
                f'CURRENT TEXT:\n"{h1}"\n'
                f'SUGGESTED: Shorten to under 70 chars, keep primary keyword + location.',
                'h1_rewrite', 'medium', 'h1_analysis'):
                added += 1
    return added


def generate_semantic_recs(conn, audit_id, campaign_id, crawl_data, brand, location, categories):
    """Semantic triple analysis — check sections for brand+service+location."""
    added = 0
    from tools.rec_filter import classify_section
    
    for p in categories.get('service', []):
        url = p['url']
        sections = p.get('sections', [])
        
        for sec in sections:
            h2 = sec.get('h2', '')
            if not h2 or h2 == '__intro__':
                continue
            
            paras = sec.get('paragraphs', [])
            word_count = sum(len(para.split()) for para in paras)
            full_text = ' '.join(paras).lower()
            
            section_info = classify_section(h2, full_text, word_count)
            if not section_info['allow_triple']:
                continue
            
            has_brand = brand.lower().split()[0] in full_text
            
            if not has_brand and word_count > 50:
                path_parts = url.split('/')
                service = path_parts[-2] if len(path_parts) > 1 else path_parts[-1]
                service = service.replace('-', ' ').title()
                
                # Get first sentence of section for FIND/REPLACE
                first_para = paras[0] if paras else ''
                first_sentence = first_para.split('.')[0] + '.' if '.' in first_para else first_para[:100]
                
                # Build brand triple sentence
                triple_sentence = f'{brand} provides experienced {service.lower()} defense in {location}, protecting clients\' rights throughout California.'
                
                if safe_add_rec(conn, audit_id, campaign_id, url,
                    f'Add brand triple to "{h2[:40]}" section',
                    f'WHAT: Add brand+service+location triple to the "{h2}" section\n'
                    f'WHY: This section has {word_count} words but never mentions "{brand}" by name. '
                    f'Google\'s NLP can\'t connect this content to the {brand} brand entity. '
                    f'A semantic triple explicitly links brand → service → location.\n'
                    f'CURRENT TEXT:\n"{first_sentence[:150]}"\n\n'
                    f'REPLACE WITH:\n"{triple_sentence} {first_sentence[:150]}"\n\n'
                    f'WHAT CHANGED:\n'
                    f'- Added "{brand}" (brand entity) at start\n'
                    f'- Connected to specific service ({service})\n'
                    f'- Added "{location}" (location entity)\n'
                    f'- Kept original content after the triple\n'
                    f'- Result: Google extracts {brand} → {service} → {location}',
                    'content_rewrite', 'high', 'semantic_analysis'):
                    added += 1
    return added


def generate_interlink_recs(conn, audit_id, campaign_id, crawl_data, brand, categories):
    """Interlink analysis — find missing in-body cross-links."""
    added = 0
    pages = crawl_data['pages']
    
    # Build body link map
    link_map = {}
    for p in pages:
        body_links = set()
        for link in p.get('internal_links', []):
            if 'body' in link.get('locations', []):
                body_links.add(link.get('url', '').rstrip('/').lower())
        link_map[p['url']] = body_links
    
    # Service page cross-links
    service_pages = categories.get('service', [])
    for p in service_pages:
        url = p['url']
        body_links = link_map.get(url, set())
        
        # Find RELATED pages (same parent category, not random)
        parts = url.rstrip('/').split('/')
        if len(parts) < 2: continue
        
        # Get this page's category from URL structure
        path_after_practice = url.split('/practice-areas/')[-1] if '/practice-areas/' in url else ''
        category_parts = path_after_practice.rstrip('/').split('/')
        page_category = category_parts[0] if category_parts else ''
        
        # Find siblings in SAME category only
        siblings = []
        for sp in service_pages:
            if sp['url'] == url: continue
            sp_path = sp['url'].split('/practice-areas/')[-1] if '/practice-areas/' in sp['url'] else ''
            sp_category = sp_path.rstrip('/').split('/')[0] if sp_path else ''
            if sp_category == page_category and sp_category:
                siblings.append(sp)
        
        for sib in siblings[:3]:
            sib_url = sib['url']
            if sib_url.rstrip('/').lower() not in body_links:
                sib_name = sib_url.rstrip('/').split('/')[-1].replace('-', ' ').title()
                
                if safe_add_rec(conn, audit_id, campaign_id, url,
                    f'Add in-body link to {sib_name}',
                    f'WHAT: Add contextual in-body link from this page to {sib_url}\n'
                    f'WHY: Sibling service pages should cross-link to strengthen topical cluster. '
                    f'Currently no in-body link exists.\n'
                    f'WHERE: In the body content, within a relevant paragraph\n'
                    f'SUGGESTED: "If you are also facing {sib_name.lower()} charges, '
                    f'{brand}\'s <a href="{sib_url}">{sib_name.lower()} defense attorneys</a> can help."\n'
                    f'ANCHOR TEXT: "{sib_name.lower()} defense attorneys"\n'
                    f'TARGET: {sib_url}',
                    'internal_links', 'medium', 'interlink_analysis'):
                    added += 1
    
    # Article → service page links
    for p in categories.get('article', [])[:100]:
        url = p['url']
        body_links = link_map.get(url, set())
        title = (p.get('title', '') + ' ' + (p.get('h1s', [''])[0] if p.get('h1s') else '')).lower()
        
        # Check if article links to ANY service page
        links_to_service = any(sib_url.rstrip('/').lower() in body_links for sib in service_pages for sib_url in [sib['url']])
        
        if not links_to_service and service_pages:
            # Find best matching service page
            best_match = None
            for sp in service_pages:
                sp_name = sp['url'].rstrip('/').split('/')[-1].replace('-', ' ')
                if sp_name and any(word in title for word in sp_name.split() if len(word) > 4):
                    best_match = sp
                    break
            
            if best_match:
                sp_url = best_match['url']
                sp_name = sp_url.rstrip('/').split('/')[-1].replace('-', ' ').title()
                
                if safe_add_rec(conn, audit_id, campaign_id, url,
                    f'Add link to {sp_name} practice area',
                    f'WHAT: Add contextual link to the {sp_name} practice area page\n'
                    f'WHY: Article discusses related topics but has no link to the service page. '
                    f'Links from articles pass equity to service pages.\n'
                    f'WHERE: End of article, before CTA\n'
                    f'SUGGESTED: "For legal representation, contact '
                    f'<a href="{sp_url}">{brand}\'s {sp_name.lower()} defense team</a>."\n'
                    f'ANCHOR TEXT: "{brand}\'s {sp_name.lower()} defense team"\n'
                    f'TARGET: {sp_url}',
                    'internal_links', 'medium', 'interlink_analysis'):
                    added += 1
    
    return added


def generate_orphan_recs(conn, audit_id, campaign_id):
    """Orphan page recs."""
    added = 0
    c = conn.cursor()
    c.execute("SELECT * FROM orphan_pages WHERE audit_id=?", (audit_id,))
    for row in c.fetchall():
        url = row[2] if len(row) > 2 else ''  # url column
        if not url or any(j in url for j in ['/cdn-cgi/', '/wp-admin/', '/hub']): continue
        
        if safe_add_rec(conn, audit_id, campaign_id, url,
            'Fix orphan page — no internal links pointing here',
            f'WHAT: Page has 0 internal links pointing to it\n'
            f'WHY: Orphan pages get no link equity and may not be indexed.\n'
            f'HOW: Add 2-3 internal links from related content and navigation.',
            'internal_links', 'high', 'orphan_detection'):
            added += 1
    return added


def generate_cannibalization_recs(conn, audit_id, campaign_id, domain):
    """Cannibalization recs from url_cannibalization table."""
    added = 0
    c = conn.cursor()
    c.execute("""SELECT query, urls, url_count FROM url_cannibalization 
                 WHERE audit_id=? AND urls LIKE ? AND url_count > 1
                 ORDER BY url_count DESC LIMIT 50""", (audit_id, f'%{domain}%'))
    
    for row in c.fetchall():
        keyword = row[0]
        urls_str = row[1] or ''
        count = row[2] or 0
        if count > 5: continue
        
        url_parts = [u.strip().split(' (pos')[0] for u in urls_str.split(' | ')]
        url_parts = [u for u in url_parts if domain in u]
        if len(url_parts) < 2: continue
        
        primary = sorted(url_parts, key=len)[0]
        others = [u for u in url_parts if u != primary][:3]
        
        if safe_add_rec(conn, audit_id, campaign_id, primary,
            f'Fix cannibalization: "{keyword}" ({count} pages)',
            f'WHAT: {count} pages compete for "{keyword}"\n'
            f'WHY: Multiple pages targeting same keyword splits ranking signals.\n'
            f'PRIMARY: {primary}\n'
            f'COMPETING:\n' + '\n'.join(f'  - {u}' for u in others) + '\n'
            f'OPTIONS: Differentiate H1/titles, consolidate, or add canonical.',
            'cannibalization', 'medium', 'cannibalization_analysis'):
            added += 1
    return added


def generate_pagespeed_recs(conn, audit_id, campaign_id):
    """PageSpeed recs."""
    added = 0
    seen_urls = set()  # Deduplicate by normalized URL
    c = conn.cursor()
    c.execute("SELECT * FROM pagespeed_scores WHERE audit_id=?", (audit_id,))
    cols = [d[0] for d in c.description] if c.description else []
    
    for row in c.fetchall():
        row_dict = dict(zip(cols, row)) if cols else {}
        url = row_dict.get('url', row_dict.get('page_url', ''))
        if not url: continue
        # Normalize URL to prevent dupes (trailing slash)
        url_norm = url.rstrip('/') + '/'
        if url_norm in seen_urls: continue
        seen_urls.add(url_norm)
        url = url_norm
        
        mobile = row_dict.get('mobile_performance', row_dict.get('mobile_score', row_dict.get('performance_score', 0))) or 0
        lcp = row_dict.get('lcp_ms', row_dict.get('lcp', row_dict.get('largest_contentful_paint', 0))) or 0
        cls_val = row_dict.get('cls', row_dict.get('cumulative_layout_shift', 0)) or 0
        
        issues = []
        if mobile < 50: issues.append(f'Mobile score {mobile}/100')
        if lcp > 2500: issues.append(f'LCP {lcp}ms (>2500)')
        if cls_val > 0.25: issues.append(f'CLS {cls_val} (>0.25)')
        
        if issues:
            if safe_add_rec(conn, audit_id, campaign_id, url,
                f'Fix PageSpeed (mobile: {mobile}/100)',
                f'WHAT: {len(issues)} Core Web Vitals issues\n'
                f'WHY: Poor CWV directly impacts rankings.\n'
                f'ISSUES:\n' + '\n'.join(f'  - {i}' for i in issues) + '\n'
                f'FIX: Optimize images (WebP), defer JS, add width/height to elements.',
                'pagespeed', 'medium', 'pagespeed_analysis'):
                added += 1
    return added


def generate_pagerank_recs(conn, audit_id, campaign_id, brand, location):
    """Low PageRank recs for service pages."""
    added = 0
    c = conn.cursor()
    c.execute("""SELECT url, pagerank_score FROM pagerank_scores 
                 WHERE audit_id=? ORDER BY pagerank_score ASC LIMIT 20""", (audit_id,))
    
    for row in c.fetchall():
        url, score = row
        if score < 0.003:
            service = url.rstrip('/').split('/')[-1].replace('-', ' ').title()
            if safe_add_rec(conn, audit_id, campaign_id, url,
                f'Boost link equity (PageRank {score:.4f})',
                f'WHAT: Very low internal link equity (PageRank {score:.6f})\n'
                f'WHY: Few internal links = Google deprioritizes this page.\n'
                f'HOW: Add 3-5 internal links from related articles, parent category, and homepage.\n'
                f'Use anchor text: "{service.lower()} attorney {location}"',
                'internal_links', 'high', 'pagerank_analysis'):
                added += 1
    return added


def generate_redirect_recs(conn, audit_id, campaign_id, crawl_data=None):
    """Redirect chain recs: multi-hop + pages linking to redirect sources."""
    added = 0
    c = conn.cursor()
    
    # 1. Multi-hop chains
    c.execute("""SELECT DISTINCT source_url, final_url, hop_count, has_302, chain_json
                 FROM redirect_chains WHERE audit_id=? AND (hop_count >= 2 OR has_302 = 1)""", (audit_id,))
    seen = set()
    for row in c.fetchall():
        source, final, hops, has_302 = row[0], row[1], row[2], row[3]
        chain_json = row[4] if len(row) > 4 else '[]'
        key = (source, final)
        if key in seen: continue
        seen.add(key)
        
        chain = json.loads(chain_json or '[]')
        hop_detail = '\n'.join(f'  hop {i+1}: {h.get("status", "?")} -> {h.get("url", "?")[:70]}' for i, h in enumerate(chain))
        
        priority = 'high' if hops >= 3 else 'medium'
        if safe_add_rec(conn, audit_id, campaign_id, source,
            f'Fix {hops}-hop redirect chain',
            f'WHAT: Redirect from {source} to {final} takes {hops} hops\n'
            f'WHY: Each hop loses ~10% link equity. {hops}-hop chain loses ~{hops*10}%.'
            f'{" 302 redirects don\'t pass full equity — should be 301." if has_302 else ""}\n'
            f'CURRENT CHAIN:\n{hop_detail}\n\n'
            f'REPLACE WITH: Single 301 redirect:\n  {source} -> 301 -> {final}\n\n'
            f'HOW: Update redirect rule in .htaccess or WordPress redirect plugin.',
            'redirects', priority, 'redirect_analysis'):
            added += 1
    
    # 2. Pages linking to redirect sources (site-wide cleanup)
    if crawl_data:
        redirect_map = {}
        for ch in c.execute("SELECT source_url, final_url FROM redirect_chains WHERE audit_id=?", (audit_id,)).fetchall():
            redirect_map[ch[0].rstrip('/').lower()] = ch[1]
        
        source_link_counts = {}
        for p in crawl_data.get('pages', []):
            if p.get('is_redirect'): continue
            for link in p.get('internal_links', []):
                link_url = link.get('url', '').rstrip('/').lower()
                if link_url in redirect_map:
                    source_link_counts[link_url] = source_link_counts.get(link_url, 0) + 1
        
        for source_url, link_count in sorted(source_link_counts.items(), key=lambda x: x[1], reverse=True)[:20]:
            final_url = redirect_map[source_url]
            if safe_add_rec(conn, audit_id, campaign_id, 'https://' + source_url.split('://')[-1],
                f'Update {link_count} internal links pointing to redirect',
                f'WHAT: {link_count} pages link to {source_url} which redirects to {final_url}\n'
                f'WHY: Internal links to redirect URLs waste crawl budget and lose equity at each hop.\n'
                f'HOW: Find-and-replace across all pages:\n'
                f'  FIND: href="{source_url}"\n'
                f'  REPLACE: href="{final_url}"\n\n'
                f'WordPress method: Use Better Search Replace plugin to update all links at once.',
                'redirects', 'medium', 'redirect_analysis'):
                added += 1
    
    return added


def generate_thin_content_recs(conn, audit_id, campaign_id, brand):
    """Thin content expansion recs."""
    added = 0
    c = conn.cursor()
    c.execute("SELECT * FROM thin_content WHERE audit_id=?", (audit_id,))
    cols = [d[0] for d in c.description] if c.description else []
    
    for row in c.fetchall():
        row_dict = dict(zip(cols, row)) if cols else {}
        url = row_dict.get('url', row_dict.get('page_url', ''))
        wc = row_dict.get('word_count', 0)
        if not url or wc >= 300: continue
        slug = url.rstrip('/').split('/')[-1].replace('-', ' ').title()[:40]
        
        if safe_add_rec(conn, audit_id, campaign_id, url,
            f'Expand thin content ({wc} words)',
            f'WHAT: Page has only {wc} words — below 300 minimum\n'
            f'WHY: Thin content hurts rankings and may trigger Panda-style quality demotion.\n'
            f'CURRENT WORD COUNT: {wc}\n'
            f'TARGET: 800+ words for a practice area page\n'
            f'GAP: Need {max(0, 800 - wc)} more words\n\n'
            f'HOW: Add California-specific legal details, FAQ section (3-5 questions about {slug.lower()}), '
            f'case outcome examples, statutory references, and how {brand} handles these cases.',
            'thin_content', 'high', 'thin_content_analysis'):
            added += 1
    return added


def generate_schema_recs(conn, audit_id, campaign_id, crawl_data, domain):
    """Schema verification recs from schema_validation table."""
    added = 0
    c = conn.cursor()
    try:
        c.execute("SELECT * FROM schema_validation WHERE audit_id=?", (audit_id,))
    except:
        return 0
    cols = [d[0] for d in c.description] if c.description else []
    rows = [dict(zip(cols, r)) for r in c.fetchall()]
    
    by_url = {}
    for row in rows:
        url = row.get('page_url', row.get('url', ''))
        if not url or domain not in url: continue
        by_url.setdefault(url, []).append(row)
    
    for url, validations in by_url.items():
        errors = [v for v in validations if v.get('severity') == 'error' or v.get('is_valid') == 0]
        if errors:
            error_details = '\n'.join(f'  - {e.get("field", "unknown")}: {e.get("message", e.get("issue", "invalid"))[:80]}' for e in errors[:5])
            if safe_add_rec(conn, audit_id, campaign_id, url,
                f'Fix {len(errors)} schema errors',
                f'WHAT: {len(errors)} schema validation errors found\n'
                f'WHY: Invalid schema markup causes rich result ineligibility.\n'
                f'CURRENT ERRORS:\n{error_details}\n\n'
                f'HOW: Fix each field in the JSON-LD block. Test with Google Rich Results Test.',
                'technical_seo', 'high', 'schema_verification'):
                added += 1
    
    # Pages with no schema at all
    page_map = {p['url'].rstrip('/').lower().replace('://www.', '://'): p for p in crawl_data.get('pages', [])}
    for p in crawl_data.get('pages', []):
        if p.get('is_redirect'): continue
        if domain not in p['url']: continue
        schemas = p.get('schema_types', [])
        if not schemas:
            if safe_add_rec(conn, audit_id, campaign_id, p['url'],
                'Add JSON-LD schema markup',
                f'WHAT: No structured data found on this page\n'
                f'WHY: Schema markup enables rich results (stars, FAQs, breadcrumbs).\n'
                f'CURRENT: No JSON-LD detected\n\n'
                f'HOW: Add LegalService + Attorney schema with name, address, areaServed, knowsAbout.',
                'technical_seo', 'high', 'schema_verification'):
                added += 1
    return added


def generate_link_depth_recs(conn, audit_id, campaign_id):
    """Link depth + low-inlink recs."""
    added = 0
    c = conn.cursor()
    try:
        c.execute("SELECT url, clicks_from_home, internal_links_in FROM internal_link_depth WHERE audit_id=?", (audit_id,))
    except:
        return 0
    
    for url, depth, inlinks in c.fetchall():
        if '/wp-' in url or '/cdn-' in url: continue
        # Skip homepage — it IS the root, click depth is meaningless
        from urllib.parse import urlparse
        path = urlparse(url).path.rstrip('/')
        if not path or path == '': continue
        slug = url.rstrip('/').split('/')[-1].replace('-', ' ').title()[:40]
        
        if depth and depth >= 3:
            if safe_add_rec(conn, audit_id, campaign_id, url,
                f'Reduce click depth ({depth} clicks) — {slug}',
                f'WHAT: Page is {depth} clicks from homepage (target: ≤2)\n'
                f'WHY: Pages 3+ clicks deep get crawled less and rank worse.\n'
                f'CURRENT: {depth} clicks deep, {inlinks} inbound internal links\n\n'
                f'HOW: Add direct link from parent practice area category page.\n'
                f'  Suggested anchor text: "{slug.lower()}"',
                'internal_links', 'medium', 'link_depth_analysis'):
                added += 1
        
        if inlinks is not None and inlinks <= 2:
            if safe_add_rec(conn, audit_id, campaign_id, url,
                f'Boost internal links (only {inlinks} pointing here)',
                f'WHAT: Only {inlinks} internal link(s) point to this page\n'
                f'WHY: Pages with few internal links are seen as unimportant by Google.\n'
                f'CURRENT: {inlinks} inbound internal links, {depth} clicks from home\n\n'
                f'HOW: Add 3-5 contextual links from related practice area pages and blog posts.',
                'internal_links', 'medium', 'link_depth_analysis'):
                added += 1
    return added


def generate_qrg_recs(conn, audit_id, campaign_id, domain):
    """QRG / E-E-A-T recs from qrg_scores table."""
    added = 0
    c = conn.cursor()
    try:
        c.execute("""SELECT url, total_score, pq_rating, word_count, schema_count, author_found, 
                     date_found, external_links, checks_json
                     FROM qrg_scores WHERE audit_id=? AND total_score < 60
                     ORDER BY total_score""", (audit_id,))
    except:
        return 0
    
    for row in c.fetchall():
        url, score, rating, wc, schemas, author, date_found, elinks, checks_json = row
        if domain not in (url or ''): continue
        
        issues = []
        try:
            checks = json.loads(checks_json) if checks_json else {}
            for check_name, check_data in checks.items():
                if isinstance(check_data, dict) and check_data.get('points', 10) == 0:
                    issues.append(f'{check_name.replace("_", " ").title()}: 0 points')
        except: pass
        
        issue_list = '\n'.join(f'  - {i}' for i in issues[:6]) if issues else '  (see checks_json for details)'
        
        if safe_add_rec(conn, audit_id, campaign_id, url,
            f'Improve quality score ({score:.0f}/100, rated {rating})',
            f'WHAT: Page quality score is {score:.0f}/100 (rating: {rating})\n'
            f'WHY: Low quality scores on YMYL (legal) pages directly hurt rankings.\n'
            f'CURRENT METRICS:\n'
            f'  Word count: {wc}\n  Schema types: {schemas}\n'
            f'  Author found: {"Yes" if author else "No"}\n'
            f'  Date published: {"Yes" if date_found else "No"}\n'
            f'  External links: {elinks}\n'
            f'FAILING CHECKS:\n{issue_list}\n\n'
            f'HOW: Fix each failing check — add author bio, published date, alt text, external authority links.',
            'eeat', 'high', 'qrg_scoring'):
            added += 1
    
    # No external links = no authority signals
    try:
        c.execute("""SELECT url FROM qrg_scores 
                     WHERE audit_id=? AND external_links = 0 AND url LIKE '%practice-areas%'""", (audit_id,))
        for (url,) in c.fetchall():
            if domain not in url: continue
            slug = url.rstrip('/').split('/')[-1].replace('-', ' ').title()[:40]
            if safe_add_rec(conn, audit_id, campaign_id, url,
                f'Add external authority links \u2014 {slug}',
                f'WHAT: Page has 0 external links\n'
                f'WHY: No authority signals. Google expects legal pages to cite statutes and bar associations.\n'
                f'CURRENT: 0 outbound links to authoritative sources\n\n'
                f'HOW: Add 2-3 links to California Penal Code (leginfo.legislature.ca.gov), '
                f'State Bar (calbar.ca.gov), relevant court records.',
                'eeat', 'medium', 'qrg_scoring'):
                added += 1
    except: pass
    
    # Specific E-E-A-T gap recs for ALL pages (including high scorers)
    try:
        c.execute("""SELECT DISTINCT url, total_score, author_found, date_found, 
                     external_links, word_count, checks_json
                     FROM qrg_scores WHERE audit_id=? AND total_score >= 60
                     ORDER BY total_score""", (audit_id,))
        seen_urls = set()
        for row in c.fetchall():
            url, score, author, date_found, elinks, wc, checks_json = row
            if domain not in (url or ''): continue
            if url in seen_urls: continue
            seen_urls.add(url)
            
            # Skip utility pages
            if any(p in (url or '') for p in ['/terms', '/privacy', '/contact', '/sitemap', '/404']):
                continue
            
            slug = url.rstrip('/').split('/')[-1].replace('-', ' ').title()[:40]
            
            # No author on YMYL page
            if not author:
                if safe_add_rec(conn, audit_id, campaign_id, url,
                    f'Add author byline with credentials \u2014 {slug}',
                    f'WHAT: No author attribution found on page\n'
                    f'WHY: E-E-A-T requires author expertise signals on YMYL (legal) pages. '
                    f'Google\'s quality raters check for author credentials.\n'
                    f'CURRENT: No author name, bio, or credentials visible\n\n'
                    f'HOW: Add attorney name + CA Bar number + practice area experience. '
                    f'Link to attorney bio page. Add Person schema with sameAs to bar profile.',
                    'eeat', 'medium', 'qrg_scoring'):
                    added += 1
            
            # No published date
            if not date_found:
                if safe_add_rec(conn, audit_id, campaign_id, url,
                    f'Add published/updated date \u2014 {slug}',
                    f'WHAT: No publication or last-updated date found\n'
                    f'WHY: Date signals freshness for legal content. Outdated legal info hurts trust.\n'
                    f'CURRENT: No visible date on page\n\n'
                    f'HOW: Add "Last updated: [date]" near top of content. '
                    f'Add dateModified to schema markup.',
                    'eeat', 'low', 'qrg_scoring'):
                    added += 1
            
            # No external links on content pages
            if (elinks or 0) == 0 and '/practice-areas/' in (url or ''):
                if safe_add_rec(conn, audit_id, campaign_id, url,
                    f'Add authority citations \u2014 {slug}',
                    f'WHAT: Page has 0 external links\n'
                    f'WHY: Legal pages without statute/authority citations lack credibility signals.\n'
                    f'CURRENT: No outbound links to authoritative sources\n\n'
                    f'HOW: Add 2-3 links to California Penal Code, State Bar, court resources.',
                    'eeat', 'medium', 'qrg_scoring'):
                    added += 1
            
            # Thin content on service pages
            if (wc or 0) < 500 and '/practice-areas/' in (url or ''):
                if safe_add_rec(conn, audit_id, campaign_id, url,
                    f'Expand thin content \u2014 {slug}',
                    f'WHAT: Only {wc or 0} words on a YMYL practice area page\n'
                    f'WHY: Thin legal pages cannot demonstrate expertise. '
                    f'Competitors average 1,500-2,500 words on similar pages.\n'
                    f'CURRENT: {wc or 0} words\n\n'
                    f'HOW: Add sections: legal definition, penalties, defense strategies, FAQ, '
                    f'case examples, and call-to-action.',
                    'content_quality', 'high', 'qrg_scoring'):
                    added += 1
    except: pass
    
    return added


def generate_abcd_recs(conn, audit_id, campaign_id, domain):
    """ABCD creative effectiveness recs."""
    added = 0
    c = conn.cursor()
    try:
        c.execute("SELECT * FROM abcd_scores WHERE audit_id=?", (audit_id,))
    except:
        return 0
    cols = [d[0] for d in c.description] if c.description else []
    
    for row in c.fetchall():
        row_dict = dict(zip(cols, row))
        url = row_dict.get('page_url', row_dict.get('url', ''))
        if not url or domain not in url: continue
        
        attract = row_dict.get('attention_total', row_dict.get('attract', 0))
        brand = row_dict.get('branding_total', row_dict.get('brand', 0))
        connect = row_dict.get('connection_total', row_dict.get('connect', 0))
        direct = row_dict.get('direction_total', row_dict.get('direct', 0))
        
        scores = [s for s in [attract, brand, connect, direct] if s is not None]
        if not scores: continue
        avg = sum(scores) / len(scores)
        
        if avg < 4:
            low_dims = []
            if attract and attract < 4: low_dims.append(f'Attention: {attract:.1f}/10 — needs stronger hook')
            if brand and brand < 4: low_dims.append(f'Branding: {brand:.1f}/10 — needs identity signals')
            if connect and connect < 4: low_dims.append(f'Connection: {connect:.1f}/10 — needs emotional elements')
            if direct and direct < 4: low_dims.append(f'Direction: {direct:.1f}/10 — needs clearer CTA')
            dim_list = '\n'.join(f'  - {d}' for d in low_dims)
            
            # Build specific HOW based on which dimensions are low
            how_parts = []
            if attract and attract < 4: how_parts.append('ATTRACT: Add a compelling opening hook — lead with the consequence or pain point the reader faces.')
            if brand and brand < 4: how_parts.append('BRAND: Add firm name in first paragraph + include credentials, case results, or years of experience.')
            if connect and connect < 4: how_parts.append('CONNECT: Add empathetic language and client-focused scenarios ("If you\'ve been charged with...").')
            if direct and direct < 4: how_parts.append('DIRECT: Add clear CTA above the fold — phone number, contact form link, or free consultation offer.')
            how_text = '\n'.join(f'  - {h}' for h in how_parts) if how_parts else 'Address each dimension.'
            
            if safe_add_rec(conn, audit_id, campaign_id, url,
                f'Improve content effectiveness (ABCD: {avg:.1f}/10)',
                f'WHAT: Content effectiveness score is {avg:.1f}/10\n'
                f'WHY: Low ABCD scores = page doesn\'t attract, brand, connect, or direct effectively.\n'
                f'CURRENT SCORES:\n{dim_list}\n\n'
                f'HOW:\n{how_text}',
                'content_quality', 'medium', 'abcd_scoring'):
                added += 1
    return added


def generate_topical_authority_recs(conn, audit_id, campaign_id, domain):
    """Topical authority gap recs."""
    added = 0
    c = conn.cursor()
    try:
        c.execute("SELECT topic_cluster, page_count, gap_details FROM topical_authority WHERE audit_id=?", (audit_id,))
    except:
        return 0
    
    for cluster, page_count, gap_details in c.fetchall():
        clean_cluster = cluster.replace('thin-', '').replace('-', ' ').title()
        # Assign to SITE-WIDE, not homepage — topic expansion is a content strategy task
        if safe_add_rec(conn, audit_id, campaign_id, 'SITE-WIDE',
            f'Expand "{clean_cluster}" topic cluster ({page_count} pages)',
            f'WHAT: "{clean_cluster}" cluster is thin — only {page_count} page(s)\n'
            f'WHY: {gap_details}\n'
            f'CURRENT: {page_count} pages covering this topic\n\n'
            f'HOW: Create supporting content pages (FAQ, process guide, legal guide). '
            f'Interlink all new pages to the main {clean_cluster.lower()} practice area page.',
            'content_addition', 'medium', 'topical_authority_analysis'):
            added += 1
    return added


def _content_disposition_how(disp, url, reason):
    """Generate specific HOW text for each disposition type."""
    slug = url.rstrip('/').split('/')[-1].replace('-', ' ')
    if disp == 'REDIRECT':
        return (f'Set up 301 redirect from {url} to the canonical page. '
                f'Update all internal links pointing here. Check GSC for indexed URL and request removal if needed.')
    elif disp == 'PRUNE':
        return (f'Remove this page (noindex + remove from sitemap). '
                f'If it has any backlinks or internal links, 301 redirect to the most relevant parent page. '
                f'Check GSC for any impressions before removing.')
    elif disp == 'MERGE':
        return (f'Merge this content into the stronger canonical page covering the same topic. '
                f'Move any unique paragraphs, stats, or FAQs to the target page. '
                f'301 redirect this URL to the merge target. Update internal links.')
    elif disp == 'REWRITE':
        return (f'Full content rewrite needed for "{slug}": '
                f'1) Research top 5 SERP competitors for the primary keyword. '
                f'2) Rebuild with proper H1/H2/H3 hierarchy matching search intent. '
                f'3) Add brand semantic triple ([REDACTED_NAME] Law + service + Los Angeles). '
                f'4) Include jurisdiction-specific details (CA penal codes, local courts). '
                f'5) Target 1500+ words for practice area pages, 800+ for location pages.')
    elif disp == 'REFRESH':
        return (f'Update existing content: add current year references, '
                f'refresh statistics and legal citations, add any new relevant FAQs. '
                f'Check if H1/meta still match current search intent. Add schema if missing.')
    else:
        return f'Review and take action based on disposition: {disp}. Reason: {reason}'


def generate_content_disposition_recs(conn, audit_id, campaign_id, domain):
    """Content disposition recs (redirect/prune/merge/rewrite)."""
    added = 0
    c = conn.cursor()
    try:
        c.execute("SELECT * FROM content_dispositions WHERE audit_id=?", (audit_id,))
    except:
        return 0
    cols = [d[0] for d in c.description] if c.description else []
    
    for row in c.fetchall():
        row_dict = dict(zip(cols, row))
        url = row_dict.get('page_url', row_dict.get('url', ''))
        disposition = row_dict.get('disposition', row_dict.get('action', ''))
        reason = row_dict.get('reason', row_dict.get('rationale', ''))
        if not url or domain not in url: continue
        if not disposition or disposition.lower() == 'keep': continue
        
        disp_upper = disposition.upper()
        title = row_dict.get('title', url.split('/')[-2][:30]) if row_dict.get('title') else url.rstrip('/').split('/')[-1][:30]
        priority = 'high' if disp_upper in ('REDIRECT', 'PRUNE', 'MERGE') else 'medium'
        
        if safe_add_rec(conn, audit_id, campaign_id, url,
            f'{disp_upper}: {title}',
            f'WHAT: Content disposition = {disp_upper}\n'
            f'WHY: {reason or "Page needs action based on quality/performance signals."}\n'
            f'CURRENT: {url}\n\n'
            f'HOW: {_content_disposition_how(disp_upper, url, reason)}',
            'content_disposition', priority, 'content_disposition_analysis'):
            added += 1
    return added


def generate_sitemap_recs(conn, audit_id, campaign_id, domain):
    """Sitemap audit recs."""
    added = 0
    c = conn.cursor()
    try:
        c.execute("SELECT important_crawled_not_in_sitemap, total_sitemap_urls FROM sitemap_analysis WHERE audit_id=?", (audit_id,))
    except:
        return 0
    row = c.fetchone()
    if not row: return 0
    
    missing_pages = json.loads(row[0]) if row[0] else []
    total = row[1]
    
    if missing_pages:
        missing_list = '\n'.join(f'  - {p[:70]}' for p in missing_pages[:10])
        if safe_add_rec(conn, audit_id, campaign_id, f'https://{domain}/sitemap_index.xml',
            f'Add {len(missing_pages)} missing pages to sitemap',
            f'WHAT: {len(missing_pages)} important crawled pages are missing from sitemap ({total} total)\n'
            f'WHY: Pages not in sitemap take longer to get indexed.\n'
            f'MISSING PAGES:\n{missing_list}\n\n'
            f'HOW: Regenerate sitemap in Yoast/RankMath. Resubmit in GSC.',
            'technical_seo', 'medium', 'sitemap_analysis'):
            added += 1
    return added


def generate_backlink_recs(conn, audit_id, campaign_id, domain):
    """Backlink profile recs."""
    added = 0
    c = conn.cursor()
    try:
        c.execute("SELECT * FROM backlink_profile WHERE audit_id=?", (audit_id,))
    except:
        return 0
    cols = [d[0] for d in c.description] if c.description else []
    rows = [dict(zip(cols, r)) for r in c.fetchall()]
    
    total_bl = sum(int(r.get('total_backlinks', 0) or 0) for r in rows)
    toxic = sum(float(r.get('toxic_pct', 0) or 0) for r in rows)
    
    if total_bl == 0:
        if safe_add_rec(conn, audit_id, campaign_id, f'https://{domain}/',
            'Backlink audit needed — AA API returned no data',
            f'WHAT: Agency Analytics API returned 0 backlinks for this domain\n'
            f'WHY: Likely an API/campaign config issue. Domain almost certainly has backlinks.\n'
            f'HOW: Check AA backlink module manually. If data exists, reconfigure API pull.',
            'technical_seo', 'medium', 'backlink_analysis'):
            added += 1
    elif toxic > 10:
        if safe_add_rec(conn, audit_id, campaign_id, f'https://{domain}/',
            f'Review toxic backlinks ({toxic:.0f}% toxic)',
            f'WHAT: {toxic:.0f}% of backlinks flagged as potentially toxic\n'
            f'WHY: Toxic backlinks can trigger penalties or algorithmic demotion.\n'
            f'HOW: Review in Ahrefs/SEMrush, create disavow file, submit via GSC.',
            'technical_seo', 'high', 'backlink_analysis'):
            added += 1
    return added


def main():
    parser = argparse.ArgumentParser(description='Universal SEO Audit Pipeline')
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--campaign-id', type=int, required=True)
    parser.add_argument('--domain', required=True)
    parser.add_argument('--crawl', required=True)
    parser.add_argument('--client', required=True)
    parser.add_argument('--location', default='')
    parser.add_argument('--industry', default='general')
    parser.add_argument('--db', default='data/rankings.db')
    parser.add_argument('--skip-tools', action='store_true', help='Skip tool execution, just generate recs')
    parser.add_argument('--skip-recs', action='store_true', help='Skip rec generation')
    args = parser.parse_args()
    
    print(f"\n{'='*60}")
    print(f"UNIVERSAL AUDIT PIPELINE")
    print(f"Client: {args.client} | Domain: {args.domain}")
    print(f"Audit: {args.audit_id} | Campaign: {args.campaign_id}")
    print(f"Location: {args.location} | Industry: {args.industry}")
    print(f"{'='*60}")

    args.industry = resolve_industry_for_audit(args.db, args.audit_id, args.industry, crawl_path=args.crawl)
    print(f"Resolved canonical industry: {args.industry}")
    
    # Load crawl
    crawl_data = json.load(open(args.crawl, 'r', encoding='utf-8'))
    categories, all_pages = classify_pages(crawl_data, args.domain)
    
    print(f"\nPages: {len(all_pages)} total")
    for cat, pages in categories.items():
        print(f"  {cat}: {len(pages)}")
    
    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row
    
    # ═══ PHASE 1: Tool Execution ═══
    if not args.skip_tools:
        print(f"\n{'='*60}")
        print("PHASE 1-2: TOOL EXECUTION")
        print(f"{'='*60}")
        
        A = f"--audit-id {args.audit_id}"
        ACC = f"--audit-id {args.audit_id} --campaign-id {args.campaign_id} --crawl {args.crawl} --client \"{args.client}\""
        
        # Industry validation and tool compatibility check
        industry_valid, industry_error = validate_tool_industry('audit_pipeline', args.industry, args.audit_id)
        if not industry_valid:
            print(f"PIPELINE BLOCKED: {industry_error}")
            return 1
        
        tools = [
            ('Industry Sync', f'python tools/industry_validator.py --audit-id {args.audit_id} --db {args.db} --crawl {args.crawl} --industry {args.industry} --sync-client-industry'),
            ('URL Normalize', f'python hooks/url-normalize.py {A} --fix'),
            ('Technical SEO', f'python tools/technical_seo_check.py {A} --crawl {args.crawl}'),
            ('Internal Links', f'python tools/internal_link_depth_checker.py {ACC}'),
            ('Orphan Detection', f'python tools/orphan_detector.py {ACC}'),
            ('Thin Content', f'python tools/thin_content_detector.py {ACC}'),
            ('Content Uniqueness', f'python tools/content_uniqueness_check.py {ACC}'),
            ('Cannibalization', f'python tools/cannibalization_detector.py {ACC}'),
            ('Widget Detection', f'python tools/widget_detector.py {ACC}'),
            ('Widget Tagger', f'python tools/widget_content_tagger.py {A} --crawl {args.crawl} --db'),
            ('Content Disposition', f'python tools/content_disposition.py {A}'),
            ('ABCD Scoring', f'python tools/abcd_scorer.py {ACC}'),
            ('QRG Scoring', f'python tools/qrg_scorer.py {ACC}'),
            ('GEO Scoring', f'python tools/geo_scorer.py {ACC}'),
            ('Topical Authority', f'python tools/topical_authority_mapper.py {ACC}'),
            ('Sitemap Audit', f'python tools/sitemap_auditor.py {ACC}'),
            ('Redirect Analysis', f'python tools/redirect_analyzer.py {ACC}'),
            ('Audit Synthesis', f'python tools/audit_synthesis.py {A}'),
            ('PageSpeed (top 20)', f'python tools/pagespeed_check.py {ACC} --top 20'),
        ]
        
        for name, cmd in tools:
            status, _ = run_tool(name, cmd)
        
        # PageRank (library, not CLI)
        print(f"\n{'='*60}")
        print("RUNNING: PageRank")
        print(f"{'='*60}")
        try:
            sys.path.insert(0, 'skills/pagerank-power-series')
            from pagerank import PageRankPowerSeries
            pr = PageRankPowerSeries()
            pr.build_from_crawler_json(crawl_data, content_only=False)
            scores = pr.compute_pagerank()
            c = conn.cursor()
            for url, score in scores.items():
                try:
                    c.execute("INSERT INTO pagerank_scores (audit_id, url, pagerank_score) VALUES (?, ?, ?)",
                              (args.audit_id, url, score))
                except: pass
            conn.commit()
            print(f"  Inserted {len(scores)} PageRank scores")
        except Exception as e:
            print(f"  PageRank error: {e}")
        
        # Phase 2 gate
        passed, errors = phase_gate(conn, args.audit_id, 2)
        print(f"\n{'='*60}")
        print(f"PHASE 2 GATE: {'PASSED' if passed else 'FAILED'}")
        if errors:
            for e in errors:
                print(f"  X {e}")
            if not passed:
                print("HALTING — fix data issues before proceeding")
                return 1
        print(f"{'='*60}")
    
    # ═══ PHASE 4: REC GENERATION ═══
    if not args.skip_recs:
        print(f"\n{'='*60}")
        print("PHASE 4: REC GENERATION (ALL TOOLS)")
        print(f"{'='*60}")
        
        results = {}
        results['h1'] = generate_h1_recs(conn, args.audit_id, args.campaign_id, crawl_data, args.domain, args.client, args.location)
        results['semantic'] = generate_semantic_recs(conn, args.audit_id, args.campaign_id, crawl_data, args.client, args.location, categories)
        results['interlinks'] = generate_interlink_recs(conn, args.audit_id, args.campaign_id, crawl_data, args.client, categories)
        results['orphans'] = generate_orphan_recs(conn, args.audit_id, args.campaign_id)
        results['cannibalization'] = generate_cannibalization_recs(conn, args.audit_id, args.campaign_id, args.domain)
        results['pagespeed'] = generate_pagespeed_recs(conn, args.audit_id, args.campaign_id)
        results['pagerank'] = generate_pagerank_recs(conn, args.audit_id, args.campaign_id, args.client, args.location)
        results['redirects'] = generate_redirect_recs(conn, args.audit_id, args.campaign_id, crawl_data)
        results['thin_content'] = generate_thin_content_recs(conn, args.audit_id, args.campaign_id, args.client)
        results['schema'] = generate_schema_recs(conn, args.audit_id, args.campaign_id, crawl_data, args.domain)
        results['link_depth'] = generate_link_depth_recs(conn, args.audit_id, args.campaign_id)
        results['qrg_eeat'] = generate_qrg_recs(conn, args.audit_id, args.campaign_id, args.domain)
        results['abcd'] = generate_abcd_recs(conn, args.audit_id, args.campaign_id, args.domain)
        results['topical_authority'] = generate_topical_authority_recs(conn, args.audit_id, args.campaign_id, args.domain)
        results['content_disposition'] = generate_content_disposition_recs(conn, args.audit_id, args.campaign_id, args.domain)
        results['sitemap'] = generate_sitemap_recs(conn, args.audit_id, args.campaign_id, args.domain)
        results['backlinks'] = generate_backlink_recs(conn, args.audit_id, args.campaign_id, args.domain)
        
        print(f"\nRec generation results:")
        total_added = 0
        for tool, count in results.items():
            print(f"  {tool}: +{count} recs")
            total_added += count
        print(f"  TOTAL NEW: {total_added}")
        
        # Phase 3 gate
        passed, errors = phase_gate(conn, args.audit_id, 3)
        print(f"\n{'='*60}")
        print(f"PHASE 3 GATE: {'PASSED' if passed else 'FAILED'}")
        if errors:
            for e in errors:
                print(f"  X {e}")
        print(f"{'='*60}")
    
    # ═══ PHASE 4.5: REC ENRICHMENT ═══
    print(f"\n{'='*60}")
    print("PHASE 4.5: REC ENRICHMENT")
    print(f"{'='*60}")
    enrich_cmd = f'python tools/rec_enricher.py --audit-id {args.audit_id} --crawl {args.crawl}'
    status, _ = run_tool('Rec Enricher', enrich_cmd)
    
    # ═══ PHASE 4.55: REC SPOT CHECK ═══
    print(f"\n{'='*60}")
    print("PHASE 4.55: REC SPOT CHECK")
    print(f"{'='*60}")
    print("Sampling recs from every source_tool to validate quality...")
    spot_cmd = (f'python tools/rec_spot_check.py --audit-id {args.audit_id} '
                f'--db {args.db} --domain {args.domain} --samples 3')
    status, output = run_tool('Rec Spot Check', spot_cmd)
    if status != 'ok':
        print("\n*** REC SPOT CHECK FAILED ***")
        print("Fix data quality issues BEFORE proceeding.")
        print("Re-run spot check after fixes: python tools/rec_spot_check.py ...")

    # ═══ PHASE 4.6: H1/H2 REWRITE GENERATION ═══
    print(f"\n{'='*60}")
    print("PHASE 4.6: H1/H2 REWRITE GENERATION")
    print(f"{'='*60}")
    h1_cmd = (f'python tools/h1_h2_rewriter.py --audit-id {args.audit_id} '
              f'--crawl {args.crawl} --db {args.db}')
    status, _ = run_tool('H1/H2 Rewriter', h1_cmd, timeout=600)
    if status != 'ok':
        print("  WARNING: H1/H2 rewriter had issues — doc may have generic heading recs")

    # ═══ PHASE 5: POST-REC CLEANUP ═══
    print(f"\n{'='*60}")
    print("PHASE 5: POST-REC CLEANUP")
    print(f"{'='*60}")
    cleanup_cmd = (f'python tools/post_rec_cleanup.py --audit-id {args.audit_id} '
                   f'--domain {args.domain} --crawl {args.crawl}')
    status, _ = run_tool('Post-Rec Cleanup', cleanup_cmd)
    
    # ═══ PHASE 6: COMPLETENESS CHECK ═══
    print(f"\n{'='*60}")
    print("PHASE 6: REC COMPLETENESS CHECK")
    print(f"{'='*60}")
    completeness_cmd = f'python tools/rec_completeness_check.py --audit-id {args.audit_id} --domain {args.domain}'
    status, _ = run_tool('Completeness Check', completeness_cmd)
    if status != 'ok':
        print("\n*** COMPLETENESS CHECK FAILED — Fix missing recs before generating doc ***")
    
    # ═══ PHASE 7: PRE-DOC QUALITY GATE ═══
    print(f"\n{'='*60}")
    print("PHASE 7: PRE-DOC QUALITY GATE")
    print(f"{'='*60}")
    industry_guard_cmd = f'python hooks/industry-consistency.py --audit-id {args.audit_id} --db {args.db} --crawl {args.crawl}'
    status, output = run_tool('Industry Consistency Gate', industry_guard_cmd)
    if status != 'ok':
        print("\n*** INDUSTRY CONSISTENCY GATE FAILED ***")
        print("Fix cross-industry contamination before generating the implementation doc.")
        return 1

    print("Validating all recs before doc generation...")
    print("Checks: vague recs, site-wide tagging, WHAT/WHY/HOW, duplicates,")
    print("        PageRank on interlinks, heading rewrites, redirect FIND/REPLACE,")
    print("        page type sanity")
    quality_cmd = f'python hooks/pre-doc-quality-gate.py --audit-id {args.audit_id} --db {args.db}'
    status, output = run_tool('Pre-Doc Quality Gate', quality_cmd)
    if status != 'ok':
        print("\n*** PRE-DOC QUALITY GATE FAILED ***")
        print("Fix issues above BEFORE generating implementation doc.")
        print("DO NOT generate doc until this gate passes.")
    else:
        print("\n✅ All quality checks passed. Safe to generate doc.")
        
        # Final industry validation before document generation
        print(f"\nFinal industry validation for {args.industry} compliance...")
        try:
            from hooks.industry_validation_hook import get_validation_report
            final_validation = get_validation_report(args.audit_id, args.db)
            
            if final_validation['overall_valid']:
                print(f"  ✅ Industry validation PASSED - Ready for document generation")
            else:
                print(f"  ⚠️ Industry validation FAILED - {final_validation['total_errors']} cross-industry errors")
                print(f"  Review contamination before document generation:")
                for error in (final_validation.get('recommendations_errors', []) + 
                             final_validation.get('content_rewrites_errors', []))[:3]:
                    print(f"    - {error}")
        except Exception as e:
            print(f"  ⚠️ Industry validation check failed: {e}")
    
    # ═══ PHASE 8: DOC REVIEW (OPUS QUALITY PASS) ═══
    # NOTE: This phase runs AFTER doc generation (manual step).
    # The pipeline stops here. To complete:
    #   1. Generate doc: python tools/generate_implementation_guide.py ...
    #   2. Convert to DOCX: python tools/md_to_docx.py ...
    #   3. Run review: python tools/doc_review.py --doc <path> --audit-id N
    #   4. If APPROVED → upload for [REDACTED_NAME]
    #   5. If NEEDS FIXES → fix and re-run review
    #   6. If NEEDS INPUT → ask [REDACTED_NAME] the flagged questions
    print(f"\n{'='*60}")
    print("PHASE 8: DOC REVIEW")
    print(f"{'='*60}")
    print("Pipeline data collection complete. Next steps:")
    print("  1. Generate doc: python tools/generate_implementation_guide.py ...")
    print("  2. Convert: python tools/md_to_docx.py ...")
    print("  3. Review: python tools/doc_review.py --doc <path> --audit-id N")
    print("  4. APPROVED → upload | NEEDS FIXES → fix | NEEDS INPUT → ask [REDACTED_NAME]")
    print("  DO NOT upload without review pass.")

    # ═══ FINAL SUMMARY ═══
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM recommendations WHERE audit_id=?", (args.audit_id,))
    total_recs = c.fetchone()[0]
    c.execute("SELECT COUNT(DISTINCT page_url) FROM recommendations WHERE audit_id=?", (args.audit_id,))
    pages_with_recs = c.fetchone()[0]
    c.execute("SELECT source_tool, COUNT(*) FROM recommendations WHERE audit_id=? GROUP BY source_tool ORDER BY COUNT(*) DESC", (args.audit_id,))
    by_tool = c.fetchall()
    
    print(f"\n{'='*60}")
    print("PIPELINE COMPLETE")
    print(f"{'='*60}")
    print(f"Total recommendations: {total_recs}")
    print(f"Pages with recs: {pages_with_recs}")
    print(f"\nBy source tool:")
    for tool, cnt in by_tool:
        print(f"  {tool or 'unknown':40} | {cnt}")
    
    print(f"\nIndustry: {args.industry}")
    print(f"Run validation report: python hooks/industry_validation_hook.py --audit-id {args.audit_id}")
    
    conn.close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
