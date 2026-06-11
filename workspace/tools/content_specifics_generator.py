#!/usr/bin/env python3
"""
Content Specifics Generator — Turns generic/directional SEO recs into specific,
implementable before/after content using LLM (Opus by default).

Usage:
  python tools/content_specifics_generator.py --audit-id 37 --domain [REDACTED_NAME]law.com \
    --crawl data/crawls/[REDACTED_NAME]-2026-03-31/[REDACTED_NAME]law-com-crawl.json \
    --url-filter "/practice-areas/" [--dry-run] [--pages 5] [--model anthropic/claude-opus-4-6]
"""
import json, sqlite3, argparse, sys, os, re, time
from collections import defaultdict
from urllib.parse import urlparse

sys.stdout.reconfigure(encoding='utf-8')

# ── AI Slop banned phrases ──────────────────────────────────────────────────
AI_SLOP_PHRASES = [
    "in today's digital landscape", "in today's competitive", "in the ever-evolving",
    "whether you're looking for", "our team of experienced", "we understand that",
    "we believe that", "navigating the complexities", "comprehensive approach",
    "cutting-edge", "state-of-the-art", "leverage our", "leveraging the",
    "it's important to note", "it is important to note", "in conclusion,",
    "at the end of the day", "look no further", "don't hesitate to",
    "we pride ourselves", "your trusted partner", "second to none",
    "one-stop shop", "holistic approach", "tailored solutions",
    "unparalleled expertise", "rest assured", "delve into",
    "navigating the", "understanding the intricacies", "in the realm of",
    "plays a crucial role", "serves as a testament", "it's worth noting",
    "ensuring comprehensive", "addressing the unique challenges",
    "providing value through", "experienced legal representation",
    "with expertise", "tailored to the specifics",
    "can include fines", "penalties can include",
]

# ── Statute map ─────────────────────────────────────────────────────────────
STATUTE_MAP = {
    'dui': [('Vehicle Code § 23152', '[URL_REDACTED]'),
            ('Vehicle Code § 23153', '[URL_REDACTED]')],
    'domestic-violence': [('Penal Code § 273.5', '[URL_REDACTED]'),
                          ('Penal Code § 243(e)(1)', '[URL_REDACTED]')],
    'child-abduction': [('Penal Code § 278', '[URL_REDACTED]')],
    'child-abuse': [('Penal Code § 273d', '[URL_REDACTED]')],
    'child-endangerment': [('Penal Code § 273a', '[URL_REDACTED]')],
    'child-neglect': [('Penal Code § 270', '[URL_REDACTED]')],
    'crimes-against-children': [('Penal Code § 273d', '[URL_REDACTED]')],
    'elder-abuse': [('Penal Code § 368', '[URL_REDACTED]')],
    'driving-crimes': [('Vehicle Code § 23152', '[URL_REDACTED]')],
    'driving-with-suspended-or-revoked-license': [('Vehicle Code § 14601', '[URL_REDACTED]')],
    'drug-crimes': [('Health & Safety Code § 11350', '[URL_REDACTED]')],
    'drug-possession': [('Health & Safety Code § 11350', '[URL_REDACTED]'),
                        ('Health & Safety Code § 11377', '[URL_REDACTED]')],
    'methamphetamines': [('Health & Safety Code § 11377', '[URL_REDACTED]'),
                         ('Health & Safety Code § 11378', '[URL_REDACTED]')],
    'sale-of-a-controlled-substance-methamphetamines': [('Health & Safety Code § 11379', '[URL_REDACTED]')],
    'possession-of-methamphetamines': [('Health & Safety Code § 11377', '[URL_REDACTED]')],
    'expungement': [('Penal Code § 1203.4', '[URL_REDACTED]')],
    'personal-injury': [('CCP § 335.1', '[URL_REDACTED]')],
    'auto-accident-lawyer': [('CCP § 335.1', '[URL_REDACTED]'),
                              ('Vehicle Code § 16000', '[URL_REDACTED]')],
    'car-accident-lawyer': [('CCP § 335.1', '[URL_REDACTED]')],
    'slip-and-fall-lawyer': [('Civil Code § 1714', '[URL_REDACTED]')],
    'wrongful-death-lawyer': [('CCP § 377.60', '[URL_REDACTED]')],
    'restraining-orders': [('Family Code § 6300', '[URL_REDACTED]'),
                           ('CCP § 527.6', '[URL_REDACTED]')],
    'sex-crimes': [('Penal Code § 261', '[URL_REDACTED]')],
    'child-pornography': [('Penal Code § 311', '[URL_REDACTED]')],
    'internet-sex-crimes': [('Penal Code § 288.3', '[URL_REDACTED]')],
    'pimping-and-pandering': [('Penal Code § 266h', '[URL_REDACTED]'),
                               ('Penal Code § 266i', '[URL_REDACTED]')],
    'prostitution': [('Penal Code § 647(b)', '[URL_REDACTED]')],
    'rape': [('Penal Code § 261', '[URL_REDACTED]'),
             ('Penal Code § 264', '[URL_REDACTED]')],
    'sexual-abuse': [('Penal Code § 243.4', '[URL_REDACTED]')],
    'sexual-assault': [('Penal Code § 243.4', '[URL_REDACTED]')],
    'theft-crimes': [('Penal Code § 484', '[URL_REDACTED]')],
    'auto-theft': [('Penal Code § 487(d)(1)', '[URL_REDACTED]'),
                    ('Vehicle Code § 10851', '[URL_REDACTED]')],
    'embezzlement': [('Penal Code § 503', '[URL_REDACTED]'),
                     ('Penal Code § 504', '[URL_REDACTED]')],
    'grand-theft': [('Penal Code § 487', '[URL_REDACTED]')],
    'identity-theft': [('Penal Code § 530.5', '[URL_REDACTED]')],
    'petty-theft': [('Penal Code § 484', '[URL_REDACTED]'),
                    ('Penal Code § 488', '[URL_REDACTED]')],
    'robbery': [('Penal Code § 211', '[URL_REDACTED]')],
    'violent-crimes': [('Penal Code § 245', '[URL_REDACTED]')],
    'gun-crime-lawyer': [('Penal Code § 25850', '[URL_REDACTED]'),
                          ('Penal Code § 29800', '[URL_REDACTED]')],
    'kidnapping': [('Penal Code § 207', '[URL_REDACTED]')],
    'white-collar-crimes': [('Penal Code § 532', '[URL_REDACTED]')],
    'bank-fraud': [('18 U.S.C. § 1344', '[URL_REDACTED]')],
    'blackmail': [('Penal Code § 518', '[URL_REDACTED]'),
                  ('Penal Code § 519', '[URL_REDACTED]')],
    'bribery': [('Penal Code § 67', '[URL_REDACTED]'),
                ('Penal Code § 68', '[URL_REDACTED]')],
    'forgery': [('Penal Code § 470', '[URL_REDACTED]')],
    'fraud': [('Penal Code § 532', '[URL_REDACTED]')],
}

# ── Source tools we process ─────────────────────────────────────────────────
PROCESSABLE_TOOLS = [
    'semantic_analysis', 'geo_audit', 'qrg_scoring',
    'h1_analysis', 'content_disposition_analysis',
]

# ── System prompt ───────────────────────────────────────────────────────────
SYSTEM_PROMPT = """You are an expert SEO content writer for law firm service pages. You produce content that goes DIRECTLY on the page — not suggestions, not summaries, but actual final copy.

SEMANTIC SEO RULES (mandatory — violating these = rejection):
- Brand triple pattern: "[Brand] is a [location] [service] firm/attorney that [action verb]..."
- Entity+Property+Value in every brand mention
- At least 1 brand triple per 200 words of body content
- H1 = keyword-first, NO brand name ever. Brand goes in opening paragraph only.
- Service page voice: direct, authoritative, sales-focused. NOT educational, NOT third-person.
- Match the existing page's tone and reading level exactly.

CONTENT QUALITY RULES:
- Cite actual California statutes by number (e.g., "Under Penal Code § 503...")
- Use "{brand_name}" naturally — not "our firm", "our team", or generic "we"
- FAQ answers must be jurisdiction-specific to California
- Every sentence must add legal information or actionable guidance — zero filler
- Internal link anchors must use keyword-rich text, never "click here" or "learn more"

BANNED PHRASES (if any appear in your output, it will be rejected and regenerated):
{banned_list}

TONE GUIDE: Match this voice sample from the existing page:
\"\"\"{tone_sample}\"\"\"

Write content that sounds like it was written by the same author as the sample above."""


# ── Helpers ─────────────────────────────────────────────────────────────────

def extract_topic_slug(url):
    """Extract the practice area topic from URL slug."""
    path = urlparse(url).path.rstrip('/')
    parts = [p for p in path.split('/') if p and p != 'practice-areas']
    return parts[-1] if parts else ''


def get_statutes_for_topic(topic_slug):
    """Look up statutes for a practice area topic."""
    if topic_slug in STATUTE_MAP:
        return STATUTE_MAP[topic_slug]
    # Try partial match
    for key, statutes in STATUTE_MAP.items():
        if key in topic_slug or topic_slug in key:
            return statutes
    return []


def validate_text(text, brand_name=None, is_h1=False):
    """Check generated text for AI slop. Returns (ok, issues)."""
    issues = []
    text_lower = text.lower()
    for phrase in AI_SLOP_PHRASES:
        if phrase in text_lower:
            issues.append(f"AI slop: '{phrase}'")
    if is_h1 and brand_name and brand_name.lower() in text.lower():
        issues.append(f"Brand '{brand_name}' found in H1")
    if not is_h1 and brand_name:
        # Brand triples should contain brand name
        pass  # checked per-rec type
    return len(issues) == 0, issues


def load_client_profile(context_path, domain):
    """Parse client CONTEXT.md for brand info."""
    profile = {
        'brand_name': domain,
        'attorney': 'Unknown',
        'phone': '',
        'location': '',
        'practice': '',
        'campaign_id': None,
    }
    if not os.path.exists(context_path):
        return profile
    
    with open(context_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # Parse key fields
    for line in content.split('\n'):
        line = line.strip()
        if line.startswith('- **Site**'):
            profile['domain'] = line.split(':',1)[-1].strip()
        elif line.startswith('- **AA Campaign**'):
            try: profile['campaign_id'] = int(line.split(':',1)[-1].strip())
            except: pass
        elif line.startswith('- **Practice**'):
            profile['practice'] = line.split(':',1)[-1].strip()
        elif line.startswith('- **Attorney**'):
            profile['attorney'] = line.split(':',1)[-1].strip()
        elif line.startswith('- **Phone**'):
            profile['phone'] = line.split(':',1)[-1].strip()
        elif line.startswith('- **Market**'):
            profile['location'] = line.split(':',1)[-1].strip()
    
    # Derive brand name from site name pattern
    if '[REDACTED_NAME]' in domain.lower():
        profile['brand_name'] = '[REDACTED_NAME] Law'
    
    return profile


def load_crawl_index(crawl_path):
    """Load crawl JSON and index pages by URL."""
    with open(crawl_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    pages = data.get('pages', [])
    index = {}
    for page in pages:
        url = page.get('url', '')
        # Normalize for lookup
        key = url.rstrip('/').replace('https://www.', 'https://').lower()
        index[key] = page
        # Also store with slash
        index[key + '/'] = page
    return index


def get_page_data(crawl_index, url):
    """Get crawl data for a URL with fuzzy matching."""
    key = url.rstrip('/').replace('https://www.', 'https://').lower()
    page = crawl_index.get(key) or crawl_index.get(key + '/')
    if page:
        return page
    # Fuzzy: try without scheme
    for k, v in crawl_index.items():
        if key.split('//', 1)[-1] in k:
            return v
    return None


def get_gsc_queries(conn, audit_id, url, limit=10):
    """Get top GSC queries for a page URL."""
    c = conn.cursor()
    # Try exact match first, then LIKE
    c.execute("""SELECT query, clicks, impressions, position 
        FROM gsc_query_data WHERE audit_id=? AND url=?
        ORDER BY impressions DESC LIMIT ?""", (audit_id, url, limit))
    rows = c.fetchall()
    if not rows:
        # Try without trailing slash
        c.execute("""SELECT query, clicks, impressions, position 
            FROM gsc_query_data WHERE audit_id=? AND url LIKE ?
            ORDER BY impressions DESC LIMIT ?""", (audit_id, f'%{urlparse(url).path}%', limit))
        rows = c.fetchall()
    return [{'query': r[0], 'clicks': r[1], 'impressions': r[2], 'position': r[3]} for r in rows]


def get_aa_keywords(conn, campaign_id, limit=20):
    """Get tracked AA keywords for client."""
    c = conn.cursor()
    c.execute("SELECT keyword_phrase FROM keywords WHERE campaign_id=? LIMIT ?", (campaign_id, limit))
    return [r[0] for r in c.fetchall()]


def classify_rec(rec):
    """Classify a rec into generation type."""
    title = rec['title'].lower()
    tool = rec['source_tool'] or ''
    
    if 'brand triple' in title and tool == 'semantic_analysis':
        return 'brand_triple'
    elif 'faq' in title and tool == 'geo_audit':
        return 'faq'
    elif 'author byline' in title and tool == 'qrg_scoring':
        return 'author_byline'
    elif 'authority citation' in title and tool == 'qrg_scoring':
        return 'authority_citations'
    elif tool == 'h1_analysis':
        return 'h1_rewrite'
    elif tool == 'content_disposition_analysis':
        return 'content_disposition'
    return 'skip'


def build_user_prompt(page_data, recs_by_type, gsc_queries, topic_slug, statutes, profile):
    """Build the per-page user prompt."""
    url = page_data.get('url', 'unknown')
    h1 = page_data.get('h1', '') or (page_data.get('h1s', [''])[0] if page_data.get('h1s') else '')
    h2s = page_data.get('h2s', [])
    paragraphs = page_data.get('paragraphs', [])
    body_excerpt = '\n'.join(paragraphs[:15])[:2000] if paragraphs else (page_data.get('body_text', '')[:2000])
    meta_desc = page_data.get('meta_description', '')
    
    gsc_text = '\n'.join([f"  - \"{q['query']}\" (pos {q['position']:.0f}, {q['impressions']} imp)" for q in gsc_queries[:10]])
    if not gsc_text:
        gsc_text = '  (no GSC data available — generate questions based on page topic)'
    
    statute_text = '\n'.join([f"  - {name}: {url}" for name, url in statutes])
    if not statute_text:
        statute_text = '  (no statutes mapped for this topic)'
    
    # Build rec list
    rec_instructions = []
    
    if 'brand_triple' in recs_by_type:
        sections = []
        for r in recs_by_type['brand_triple']:
            # Extract section name from title: "Add brand triple to "SECTION NAME" section"
            m = re.search(r'to (?:the )?"?(.+?)"?\s*section', r['title'], re.IGNORECASE)
            section_name = m.group(1) if m else r['title']
            sections.append({'rec_id': r['id'], 'section': section_name})
        rec_instructions.append(f"""
BRAND TRIPLES ({len(sections)} sections):
Generate 1 natural sentence per section weaving "{profile['brand_name']}" + service + "{profile['location']}".
Pattern: "{profile['brand_name']} [specific action verb] [specific legal situation from THIS section's content] in [specific court or jurisdiction]."
Place at END of the section's first or second paragraph — wherever it flows naturally.
Do NOT start with "At {profile['brand_name']}" or "Whether you...".

CRITICAL RULES FOR BRAND TRIPLES:
- Each sentence MUST be unique — do NOT use the same verb or structure twice on the same page
- Reference SPECIFIC details from the section (statute numbers, penalties, legal procedures mentioned)
- VARY your verbs: defended, secured dismissals for, challenged evidence in, negotiated reduced charges for, represented clients at arraignment for, filed motions to suppress in
- NEVER use generic filler like "ensuring comprehensive representation" or "addressing unique challenges"
- Each triple must contain at least one SPECIFIC legal detail from that section's existing content
Sections:
""" + '\n'.join([f"  - rec_id={s['rec_id']}: \"{s['section']}\"" for s in sections]))
    
    if 'faq' in recs_by_type:
        rec_instructions.append(f"""
FAQ SECTION (1 rec, rec_id={recs_by_type['faq'][0]['id']}):
Generate 4-5 Q&A pairs. Use GSC queries as questions when available.
Each answer: 2-4 sentences. Cite California statutes by number with SPECIFIC penalties (dollar amounts, jail time, probation length).
Voice: Direct, authoritative — "Under [Statute], a first offense carries [specific penalty]." 
NOT: "Understanding X can be complex..." or "penalties can include fines and probation" (too generic).
Every answer must have at least ONE specific number (dollar amount, years, months, statute number).
Also generate a complete FAQPage JSON-LD schema block.
""")
    
    if 'authority_citations' in recs_by_type:
        rec_instructions.append(f"""
AUTHORITY CITATIONS (1 rec, rec_id={recs_by_type['authority_citations'][0]['id']}):
Generate 2-3 external links to .gov/.edu authority sources.
For each: exact URL, anchor text, and WHERE in the existing body text to place it.
Find an existing sentence that mentions the legal concept and WRAP the statute reference in a hyperlink.
Do NOT just append the link at the end of a paragraph. Find the exact words in the existing text and make THOSE words the link.
Example: existing text says "under Penal Code 503" → wrap "Penal Code § 503" as the anchor linking to leginfo URL.
Available statutes for this topic:
{statute_text}
""")
    
    if 'h1_rewrite' in recs_by_type:
        # Build keyword context for H1 generation
        kw_hints = ''
        if gsc_queries:
            top_kws = [q['query'] for q in gsc_queries[:5]]
            kw_hints = f"\nGSC queries (what people search to find this page): {', '.join(top_kws)}"
        
        rec_instructions.append(f"""
H1 REWRITE (1 rec, rec_id={recs_by_type['h1_rewrite'][0]['id']}):
Current H1: "{h1}"
{kw_hints}

Generate a replacement H1 following these STRICT rules:
- Under 60 characters. No exceptions.
- Lead with the primary keyword/service entity. The keyword IS the subject.
- NEVER include brand/firm name.
- Match how people actually search — think: what would someone type into Google?
- For service pages: "[Service] Lawyer in [City]" or "[Service] Defense Attorney [City]"
- For statute pages: use the common charge name, NOT the statute number
  (e.g., "Mail Fraud Defense Lawyer" NOT "18 U.S.C. Section 1341")
- For blog/resource pages: specific topic, lead with what the reader wants
- For About pages: "Criminal Defense Attorney [City]" or similar
- BANNED: "Understanding...", "Overview of...", "A Guide to...", "Exploring..."
- BANNED: Just prepending "Los Angeles" to the URL slug — that is NOT an H1
- If the current H1 is already keyword-first, under 60 chars, and no brand — KEEP IT
")
    
    if 'author_byline' in recs_by_type:
        rec_instructions.append(f"""
AUTHOR BYLINE (1 rec, rec_id={recs_by_type['author_byline'][0]['id']}):
Generate HTML snippet with schema.org/Person markup for:
  Attorney: {profile['attorney']}
  Practice: {profile['practice']}
  Location: {profile['location']}
Placement: Below H1, above first body paragraph. Same on every page.
""")
    
    if 'content_disposition' in recs_by_type:
        for r in recs_by_type['content_disposition']:
            rec_instructions.append(f"""
CONTENT REWRITE (rec_id={r['id']}):
Title: {r['title']}
Details: {(r['details'] or '')[:300]}
Generate specific replacement paragraphs with SEO-grade legal content.
""")
    
    prompt = f"""PAGE: {url}
CURRENT H1: {h1}
META DESCRIPTION: {meta_desc}
HEADINGS: {json.dumps(h2s[:20])}
TOPIC: {topic_slug}

BODY TEXT (first 2000 chars):
{body_excerpt}

GSC QUERIES (what people search to find this page):
{gsc_text}

RELEVANT STATUTES:
{statute_text}

---

GENERATE SPECIFIC CONTENT FOR THESE RECOMMENDATIONS:
{''.join(rec_instructions)}

---

RESPOND IN VALID JSON (no markdown, no code fences):
{{
  "recs": [
    {{
      "rec_id": 12345,
      "type": "brand_triple|faq|authority_citations|h1_rewrite|author_byline|content_disposition",
      "where": "After the H2 'Section Name', end of first paragraph",
      "before_text": "exact current text or null if adding new content",
      "after_text": "exact replacement or addition text",
      "element_type": "body_paragraph|faq_section|schema_json|h1|meta_description|author_byline",
      "faq_schema": null
    }}
  ]
}}

For FAQ recs: put the Q&A HTML in after_text, and the JSON-LD schema in faq_schema.
For authority citations: put each link as a separate object in the recs array with the same rec_id.
For authority citation links: use markdown format [anchor text](URL), NOT [URL](anchor). Example: [Penal Code § 503](https://leginfo...).
For author byline: include specific credentials — years of experience, courts practiced in, case types handled. No generic "leading attorney" language.
"""
    return prompt


# ── Main ────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description='Generate specific content for generic SEO recs')
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--domain', required=True)
    parser.add_argument('--crawl', required=True, help='Path to crawl JSON')
    parser.add_argument('--context', default=None, help='Path to client CONTEXT.md')
    parser.add_argument('--url-filter', default='', help='URL path filter (e.g., /practice-areas/)')
    parser.add_argument('--db', default='data/rankings.db')
    parser.add_argument('--model', default='anthropic/claude-opus-4-6')
    parser.add_argument('--pages', type=int, default=0, help='Limit pages to process (0=all)')
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    
    # Import litellm and set API keys from .credentials if needed
    try:
        from litellm import completion
    except ImportError:
        print("ERROR: litellm not installed. Run: pip install litellm")
        sys.exit(1)
    
    # Load Anthropic API key from OpenClaw auth-profiles.json
    if not os.environ.get('ANTHROPIC_API_KEY'):
        auth_path = os.path.expanduser('~/.openclaw/agents/main/agent/auth-profiles.json')
        if os.path.exists(auth_path):
            try:
                with open(auth_path, 'r', encoding='utf-8') as f:
                    auth_data = json.load(f)
                for pname, profile in auth_data.get('profiles', {}).items():
                    if profile.get('provider') == 'anthropic' and profile.get('token'):
                        os.environ['ANTHROPIC_API_KEY'] = profile['token']
                        print(f"Loaded Anthropic key from auth profile: {pname}")
                        break
            except: pass
    
    # If no Anthropic key, fall back to OpenAI
    if 'anthropic' in args.model and not os.environ.get('ANTHROPIC_API_KEY'):
        print(f"WARNING: No ANTHROPIC_API_KEY found. Switching to openai/gpt-4o")
        args.model = 'openai/gpt-4o'
    
    # Step 0: Load client profile
    context_path = args.context or f'clients/{args.domain.split(".")[0]}/CONTEXT.md'
    # Try common paths
    for cp in [context_path, f'clients/[REDACTED_NAME]/CONTEXT.md', f'clients/{args.domain}/CONTEXT.md']:
        if os.path.exists(cp):
            context_path = cp
            break
    
    profile = load_client_profile(context_path, args.domain)
    print(f"Client: {profile['brand_name']} | Attorney: {profile['attorney']} | Location: {profile['location']}")
    print(f"Campaign ID: {profile['campaign_id']} | Model: {args.model}")
    
    # Load crawl
    print(f"Loading crawl: {args.crawl}")
    crawl_index = load_crawl_index(args.crawl)
    print(f"  Indexed {len(crawl_index)//2} pages")
    
    # Load AA keywords
    conn = sqlite3.connect(args.db)
    aa_keywords = get_aa_keywords(conn, profile['campaign_id']) if profile['campaign_id'] else []
    print(f"  AA keywords: {len(aa_keywords)}")
    
    # Step 1: Load recs grouped by page
    c = conn.cursor()
    filter_clause = f"AND r.page_url LIKE '%{args.url_filter}%'" if args.url_filter else ''
    tools_list = ','.join(f"'{t}'" for t in PROCESSABLE_TOOLS)
    
    c.execute(f"""SELECT r.id, r.page_url, r.title, r.details, r.source_tool, r.category, r.priority
        FROM recommendations r
        WHERE r.audit_id=? AND r.title NOT LIKE '[SITE-WIDE]%%'
        AND r.source_tool IN ({tools_list})
        {filter_clause}
        ORDER BY r.page_url, r.id""", (args.audit_id,))
    
    all_recs = c.fetchall()
    
    # Group by page
    page_recs = defaultdict(list)
    for rec_id, url, title, details, tool, cat, pri in all_recs:
        page_recs[url].append({
            'id': rec_id, 'url': url, 'title': title, 'details': details,
            'source_tool': tool, 'category': cat, 'priority': pri,
        })
    
    pages = sorted(page_recs.keys())
    if args.pages > 0:
        pages = pages[:args.pages]
    
    print(f"\nPages to process: {len(pages)} ({sum(len(page_recs[p]) for p in pages)} recs)")
    if args.dry_run:
        print("DRY RUN — no LLM calls, no DB writes\n")
    
    # Author byline — generate once
    author_byline_generated = None
    
    # Stats
    stats = {'pages': 0, 'recs_updated': 0, 'recs_skipped': 0, 'validation_fails': 0, 'errors': 0}
    
    # Step 2: Process each page
    for i, url in enumerate(pages, 1):
        recs = page_recs[url]
        short_url = url.replace(f'https://{args.domain}', '')
        topic_slug = extract_topic_slug(url)
        statutes = get_statutes_for_topic(topic_slug)
        
        # Classify recs
        recs_by_type = defaultdict(list)
        for r in recs:
            rtype = classify_rec(r)
            if rtype != 'skip':
                recs_by_type[rtype].append(r)
        
        if not recs_by_type:
            print(f"[{i}/{len(pages)}] {short_url} — 0 processable recs, skipping")
            continue
        
        type_summary = ', '.join(f"{len(v)} {k}" for k, v in recs_by_type.items())
        print(f"[{i}/{len(pages)}] {short_url} — {type_summary}")
        
        if args.dry_run:
            stats['pages'] += 1
            continue
        
        # Get page data from crawl
        page_data = get_page_data(crawl_index, url)
        if not page_data:
            print(f"  ! No crawl data found, skipping")
            stats['errors'] += 1
            continue
        
        # Get GSC queries
        gsc_queries = get_gsc_queries(conn, args.audit_id, url)
        
        # Build tone sample
        paragraphs = page_data.get('paragraphs', [])
        tone_sample = ' '.join(paragraphs[:3])[:500] if paragraphs else (page_data.get('body_text', '')[:500])
        
        # Build prompts
        banned_list = '\n'.join(f'- "{p}"' for p in AI_SLOP_PHRASES)
        system = SYSTEM_PROMPT.format(
            brand_name=profile['brand_name'],
            banned_list=banned_list,
            tone_sample=tone_sample,
        )
        user_prompt = build_user_prompt(page_data, recs_by_type, gsc_queries, topic_slug, statutes, profile)
        
        # LLM call with retry for rate limits
        max_retries = 3
        raw = None
        for attempt in range(max_retries):
            try:
                response = completion(
                    model=args.model,
                    messages=[
                        {"role": "system", "content": system},
                        {"role": "user", "content": user_prompt},
                    ],
                    temperature=0.3,
                    max_tokens=4000,
                )
                raw = response.choices[0].message.content.strip()
                break
            except Exception as e:
                err_str = str(e)
                if 'rate_limit' in err_str.lower() or '429' in err_str:
                    wait = (attempt + 1) * 15
                    print(f"  ! Rate limited, waiting {wait}s (attempt {attempt+1}/{max_retries})")
                    time.sleep(wait)
                else:
                    print(f"  ! LLM error: {e}")
                    break
        if raw is None:
            stats['errors'] += 1
            continue
        
        # Parse JSON response
        # Strip markdown code fences if present
        raw = re.sub(r'^```(?:json)?\s*', '', raw)
        raw = re.sub(r'\s*```$', '', raw)
        
        try:
            result = json.loads(raw)
        except json.JSONDecodeError as e:
            print(f"  ! JSON parse error: {e}")
            print(f"  ! Raw (first 300): {raw[:300]}")
            stats['errors'] += 1
            continue
        
        # Step 3: Validate and write
        gen_recs = result.get('recs', [])
        page_updated = 0
        page_failed = 0
        
        for gen in gen_recs:
            rec_id = gen.get('rec_id')
            after_text = gen.get('after_text', '')
            before_text = gen.get('before_text', '')
            where = gen.get('where', '')
            element_type = gen.get('element_type', 'body_paragraph')
            faq_schema = gen.get('faq_schema')
            rtype = gen.get('type', '')
            
            if not after_text:
                continue
            
            # Validate
            is_h1 = (rtype == 'h1_rewrite')
            ok, issues = validate_text(after_text, profile['brand_name'], is_h1)
            
            if not ok:
                print(f"  ! Validation failed for rec {rec_id}: {'; '.join(issues)}")
                stats['validation_fails'] += 1
                page_failed += 1
                continue
            
            # Additional validation: brand triples must contain brand name
            if rtype == 'brand_triple' and profile['brand_name'].lower() not in after_text.lower():
                print(f"  ! Brand triple missing brand name for rec {rec_id}")
                stats['validation_fails'] += 1
                page_failed += 1
                continue
            
            # Write to DB
            # 1. Update recommendation details
            specific_block = f"\n\n--- SPECIFIC CONTENT (generated) ---\nWHERE: {where}\nBEFORE: {before_text or 'NEW - no existing content'}\nAFTER: {after_text}"
            if faq_schema:
                specific_block += f"\nFAQ_SCHEMA: {json.dumps(faq_schema)}"
            
            c.execute("""UPDATE recommendations SET 
                details = COALESCE(details, '') || ?,
                find_text = ?,
                replace_text = ?
                WHERE id = ?""", (specific_block, before_text, after_text, rec_id))
            
            # 2. Insert content_rewrite
            c.execute("""INSERT OR REPLACE INTO content_rewrites 
                (audit_id, campaign_id, page_url, element_type, current_content, suggested_content, reasoning, source_skill)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'content_specifics_generator')""",
                (args.audit_id, profile['campaign_id'], url, element_type,
                 before_text or None, after_text, f"Type: {rtype}. {where}"))
            
            page_updated += 1
        
        conn.commit()
        stats['pages'] += 1
        stats['recs_updated'] += page_updated
        stats['recs_skipped'] += page_failed
        
        ok_mark = 'V' if page_failed == 0 else '!'
        print(f"  {ok_mark} {page_updated} recs written, {page_failed} failed validation")
        
        # Rate limit courtesy
        time.sleep(0.5)
    
    conn.close()
    
    # Summary
    print(f"\n{'='*60}")
    print(f"COMPLETE")
    print(f"  Pages processed: {stats['pages']}")
    print(f"  Recs updated: {stats['recs_updated']}")
    print(f"  Validation failures: {stats['validation_fails']}")
    print(f"  Errors: {stats['errors']}")
    if args.dry_run:
        print(f"  (DRY RUN — no changes written)")


if __name__ == '__main__':
    main()
