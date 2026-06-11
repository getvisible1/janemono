#!/usr/bin/env python3
"""
Content Rewriter — Generates actual FIND/REPLACE implementation text for every page.

⚠️  LEGAL-ONLY TOOL ⚠️
This tool is specifically designed for legal industry clients and contains
legal-specific prompts, terminology, and content patterns. It will hard-fail
if used on non-legal industry audits to prevent cross-contamination.

Uses GPT-4o-mini to read page content + diagnosis, then produces:
- H1 rewrite suggestion
- Meta description rewrite
- Title tag rewrite
- Body text FIND/REPLACE blocks (specific paragraphs to change)
- Missing semantic triple sentences to add (with WHERE placement)
- FAQ content to add

Writes to: content_rewrites table
"""
import sys, json, sqlite3, argparse, time, re, os
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

WORKSPACE = Path(__file__).resolve().parent.parent
DB_PATH = WORKSPACE / 'data' / 'rankings.db'

# Add workspace to path for imports
if str(WORKSPACE) not in sys.path:
    sys.path.insert(0, str(WORKSPACE))

def get_openai_key():
    cred_path = WORKSPACE / '.credentials'
    if cred_path.exists():
        for line in cred_path.read_text().splitlines():
            if line.startswith('OPENAI_API_KEY='):
                return line.split('=', 1)[1].strip()
    return os.environ.get('OPENAI_API_KEY', '')


def normalize_url_loose(url: str | None) -> str:
    value = (url or '').strip().rstrip('/')
    value = re.sub(r'^https?://(www\.)?', '', value, flags=re.I)
    return value.lower()


def _normalize_match_text(text: str | None) -> str:
    clean = text or ''
    clean = clean.replace('“', '"').replace('”', '"').replace('’', "'").replace('‘', "'")
    clean = re.sub(r'\s+', ' ', clean).strip().strip('"')
    return clean.lower()


def _page_grounding_corpus(page_data: dict | None) -> str:
    if not page_data:
        return ''
    parts: list[str] = []
    body_text = page_data.get('body_text') or ''
    if isinstance(body_text, str) and body_text.strip():
        parts.append(body_text)
    paragraphs = page_data.get('paragraphs') or []
    if isinstance(paragraphs, str):
        try:
            paragraphs = json.loads(paragraphs)
        except Exception:
            paragraphs = []
    if isinstance(paragraphs, list):
        parts.extend(str(p) for p in paragraphs if isinstance(p, str) and p.strip())
    return _normalize_match_text('\n'.join(parts))


def _is_grounded_in_page(find_text: str, page_data: dict | None) -> bool:
    candidate = _normalize_match_text(find_text)
    corpus = _page_grounding_corpus(page_data)
    return bool(candidate and corpus and candidate in corpus)


def call_openai(prompt, system_prompt, api_key):
    import requests
    r = requests.post('[URL_REDACTED]',
        headers={'Authorization': f'Bearer {api_key}', 'Content-Type': 'application/json'},
        json={
            'model': 'gpt-4o-mini',
            'messages': [
                {'role': 'system', 'content': system_prompt},
                {'role': 'user', 'content': prompt}
            ],
            'max_tokens': 3000,
            'temperature': 0.3
        }, timeout=60)
    r.raise_for_status()
    text = r.json()['choices'][0]['message']['content'].strip()
    if text.startswith('```'):
        text = re.sub(r'^```(?:json)?\s*', '', text)
        text = re.sub(r'\s*```$', '', text)
    return text


SYSTEM_PROMPT = """You are an expert SEO content writer for a criminal defense law firm.
Write like a real attorney's website — authoritative, specific, jurisdiction-aware.
NO AI slop. NO "navigating the complexities." NO "in today's digital landscape."
Use California Penal Code/Health & Safety Code citations where relevant.
Write for a real person facing charges who needs help NOW."""


def generate_rewrites_for_page(page_data, diagnosis, api_key, site_urls=None):
    """Generate all content rewrites for a single page.
    
    site_urls: set of real site URLs the LLM is allowed to link to.
    """
    
    url = page_data['url']
    title = page_data.get('title', '')
    h1 = page_data.get('h1', '')
    meta = page_data.get('meta_description', '')
    body_preview = page_data.get('body_text', '')[:3000]
    word_count = page_data.get('word_count', 0)
    
    # Pull current H2 list (crawler emits h2s as a list)
    h2s_raw = page_data.get('h2s', [])
    if isinstance(h2s_raw, str):
        try:
            import json as _json
            h2s_raw = _json.loads(h2s_raw)
        except Exception:
            h2s_raw = [h.strip() for h in h2s_raw.split(',') if h.strip()]
    if not isinstance(h2s_raw, list):
        h2s_raw = []
    h2_list_text = '\n'.join(f'  {i+1}. {h2}' for i, h2 in enumerate(h2s_raw[:15])) if h2s_raw else '(none)'
    
    # Build a short list of relevant site URLs to offer as link targets.
    # Keep the list under ~60 URLs to control tokens.
    site_urls = site_urls or set()
    link_list = sorted(site_urls)[:80]
    link_list_text = "\n".join(f"- {u}" for u in link_list) if link_list else '(no internal URLs available)'
    
    # Build diagnosis summary
    diag_parts = []
    if diagnosis.get('missing_triples'):
        diag_parts.append(f"Missing semantic triples: {', '.join((t.get('triple_subject','?')+' -> '+t.get('triple_predicate','?')+' -> '+t.get('triple_object','?')) for t in diagnosis['missing_triples'][:5])}")
    if diagnosis.get('linguistic_gaps'):
        diag_parts.append(f"Missing linguistic terms: {', '.join(diagnosis['linguistic_gaps'][:10])}")
    if diagnosis.get('content_gaps'):
        diag_parts.append(f"Content gaps: {diagnosis['content_gaps']}")
    if diagnosis.get('disposition'):
        diag_parts.append(f"Disposition: {diagnosis['disposition']}")
    
    diag_text = '\n'.join(diag_parts) if diag_parts else 'General optimization needed'
    
    prompt = f"""Generate specific SEO content rewrites for this criminal defense law firm page.

URL: {url}
Current Title: {title}
Current H1: {h1}
Current H2s:
{h2_list_text}
Current Meta: {meta}
Word Count: {word_count}
Brand: [REDACTED_NAME] Law
Location: Los Angeles, California
Attorney: [REDACTED_NAME] [REDACTED_NAME]

Page Content Preview:
{body_preview}

Diagnosis:
{diag_text}

Allowed internal link target URLs (you MUST ONLY use URLs from this list for internal_links.target_url — do NOT invent URLs):
{link_list_text}

Return ONLY valid JSON with these fields:
{{
  "title_tag": {{
    "current": "{title}",
    "suggested": "new title under 60 chars with primary keyword + geo",
    "reasoning": "why"
  }},
  "meta_description": {{
    "current": "{meta}",
    "suggested": "new meta 150-160 chars with CTA and phone number [PHONE_REDACTED]",
    "reasoning": "why"
  }},
  "h1": {{
    "current": "{h1}",
    "suggested": "new H1 under 60 chars, NO brand name, primary service + location",
    "reasoning": "why"
  }},
  "h2_rewrites": [
    {{
      "current": "exact existing H2 text from the page",
      "suggested": "improved H2 with keyword/intent alignment, under 70 chars, NO brand name",
      "reasoning": "why this H2 needs rewriting (vague, missing keyword, wrong intent, etc.)"
    }}
  ],
  "body_rewrites": [
    {{
      "find": "exact paragraph or sentence from the current page to replace",
      "replace": "improved version with missing entities/triples woven in naturally",
      "reasoning": "what this fixes"
    }}
  ],
  "add_sections": [
    {{
      "heading": "New H2 heading to add",
      "content": "2-3 paragraph section to add under this heading",
      "placement": "After the H2 about [topic]",
      "reasoning": "adds missing triple/entity/FAQ"
    }}
  ],
  "internal_links": [
    {{
      "find": "exact sentence/paragraph on current page where link should be inserted",
      "anchor_text": "exact anchor text to hyperlink",
      "target_url": "https://[REDACTED_NAME]law.com/...",
      "replace": "same sentence but with anchor integrated naturally",
      "reasoning": "why this link helps"
    }}
  ],
  "semantic_triple_fixes": [
    {{
      "missing_triple": "subject -> predicate -> object",
      "find": "exact sentence near where to inject",
      "replace": "updated sentence including the triple",
      "placement": "where this should go"
    }}
  ]
}}

Rules:
- Title: under 60 chars. Primary keyword + Los Angeles. NO em dashes.
- Meta: 150-160 chars. Include phone [PHONE_REDACTED]. Include CTA.
- H1: under 60 chars. NO brand name. Service + location.
- H2 rewrites: ONLY suggest rewrites for H2s that are vague, missing the target keyword, or misaligned with search intent. Do NOT rewrite H2s that are already strong. "current" must match an existing H2 verbatim. If all H2s are already good, return an empty array [].
- Body rewrites: use EXACT text from the page as "find". New text must be better, not just different.
- Add sections: specific paragraphs, not generic "add more content"
- Internal links: target_url MUST be from the allowed list above. If no good target exists, omit the link.
- Internal links: anchor_text must NOT already appear verbatim in the "find" sentence — that's a no-op. Pick anchor text that's NEW information being added to the sentence.
- Internal links: the "find" sentence must be a complete, well-formed sentence copied from the page. Do not include trailing commas or truncated fragments.
- Triple fixes: MUST include explicit FIND/REPLACE sentence edits
- California Penal Code citations where relevant
- Write for someone facing charges, not an academic"""

    try:
        result = call_openai(prompt, SYSTEM_PROMPT, api_key)
        return json.loads(result)
    except Exception as e:
        print(f"  ERROR generating rewrites for {url}: {e}")
        return None


def save_rewrites(conn, audit_id, url, rewrites, page_data=None):
    """Save rewrites to content_rewrites table."""
    c = conn.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS content_rewrites (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        audit_id INTEGER, campaign_id INTEGER, page_url TEXT, element_type TEXT,
        current_content TEXT, suggested_content TEXT, reasoning TEXT,
        source_skill TEXT, created_at TEXT DEFAULT (datetime('now'))
    )""")
    
    saved = 0
    
    # Title
    if rewrites.get('title_tag', {}).get('suggested'):
        t = rewrites['title_tag']
        c.execute("""INSERT OR REPLACE INTO content_rewrites 
            (audit_id, page_url, element_type, current_content, suggested_content, reasoning, source_skill)
            VALUES (?, ?, 'title', ?, ?, ?, 'content_rewriter')""",
            (audit_id, url, t.get('current', ''), t['suggested'], t.get('reasoning', '')))
        saved += 1
    
    # Meta
    if rewrites.get('meta_description', {}).get('suggested'):
        m = rewrites['meta_description']
        c.execute("""INSERT OR REPLACE INTO content_rewrites 
            (audit_id, page_url, element_type, current_content, suggested_content, reasoning, source_skill)
            VALUES (?, ?, 'meta_description', ?, ?, ?, 'content_rewriter')""",
            (audit_id, url, m.get('current', ''), m['suggested'], m.get('reasoning', '')))
        saved += 1
    
    # H1
    if rewrites.get('h1', {}).get('suggested'):
        h = rewrites['h1']
        c.execute("""INSERT OR REPLACE INTO content_rewrites 
            (audit_id, page_url, element_type, current_content, suggested_content, reasoning, source_skill)
            VALUES (?, ?, 'h1', ?, ?, ?, 'content_rewriter')""",
            (audit_id, url, h.get('current', ''), h['suggested'], h.get('reasoning', '')))
        saved += 1
    
    # H2 rewrites — only those with valid current+suggested AND non-trivial change
    h2_rows = [
        h for h in (rewrites.get('h2_rewrites') or [])
        if h.get('current') and h.get('suggested') and h.get('current').strip() != h.get('suggested').strip()
    ]
    if h2_rows:
        # Aggregate to one row (same pattern as body/internal_link)
        current_blob = "\n\n".join([f"H2 #{i+1} CURRENT: {h['current']}" for i, h in enumerate(h2_rows[:8])])
        suggest_blob = "\n\n".join([f"H2 #{i+1} SUGGESTED: {h['suggested']}" for i, h in enumerate(h2_rows[:8])])
        reason_blob = " | ".join([h.get('reasoning', '') for h in h2_rows[:8] if h.get('reasoning')])
        c.execute("""INSERT OR REPLACE INTO content_rewrites
            (audit_id, page_url, element_type, current_content, suggested_content, reasoning, source_skill)
            VALUES (?, ?, 'h2', ?, ?, ?, 'content_rewriter')""",
            (audit_id, url, current_blob, suggest_blob, reason_blob))
        saved += 1
    
    # Body rewrites (FIND/REPLACE) — aggregate to one row due table unique constraint
    body_rows = [br for br in rewrites.get('body_rewrites', []) if br.get('find') and br.get('replace')]
    if body_rows:
        current_blob = "\n\n".join([f"FIND #{i+1}: {br['find']}" for i, br in enumerate(body_rows[:5])])
        suggest_blob = "\n\n".join([f"REPLACE #{i+1}: {br['replace']}" for i, br in enumerate(body_rows[:5])])
        reason_blob = " | ".join([br.get('reasoning','') for br in body_rows[:5] if br.get('reasoning')])
        c.execute("""INSERT OR REPLACE INTO content_rewrites 
            (audit_id, page_url, element_type, current_content, suggested_content, reasoning, source_skill)
            VALUES (?, ?, 'body', ?, ?, ?, 'content_rewriter')""",
            (audit_id, url, current_blob, suggest_blob, reason_blob))
        saved += 1
    
    # Add sections — aggregate to one row
    section_rows = [sec for sec in rewrites.get('add_sections', []) if sec.get('content')]
    if section_rows:
        suggest_blob = "\n\n".join([f"{sec.get('heading','Section')}\n{sec.get('content','')}" for sec in section_rows[:3]])
        reason_blob = " | ".join([f"{sec.get('reasoning','')} (Placement: {sec.get('placement','')})" for sec in section_rows[:3]])
        c.execute("""INSERT OR REPLACE INTO content_rewrites 
            (audit_id, page_url, element_type, suggested_content, reasoning, source_skill)
            VALUES (?, ?, 'section', ?, ?, 'content_rewriter')""",
            (audit_id, url, suggest_blob, reason_blob))
        saved += 1

    # Internal link insertions (explicit before/after) — aggregate to one row
    # VALIDATION: drop links whose source sentence is not grounded in the page,
    # whose target doesn't exist on the site, or whose anchor is already present.
    raw_link_rows = [lk for lk in rewrites.get('internal_links', []) if lk.get('find') and lk.get('replace')]
    valid_site_urls = getattr(save_rewrites, '_valid_urls', None) or set()
    
    def _normalize(u):
        if not u:
            return ''
        u = u.strip().rstrip('/').lower()
        return u.replace('://www.', '://')
    
    normalized_valid = {_normalize(u) for u in valid_site_urls}
    
    link_rows = []
    for lk in raw_link_rows:
        target = (lk.get('target_url') or '').strip()
        anchor = (lk.get('anchor_text') or '').strip()
        find_text = (lk.get('find') or '').strip()
        
        # Rule 1: find sentence must appear on the current page
        if not _is_grounded_in_page(find_text, page_data):
            print(f"    [drop] ungrounded source sentence: '{find_text[:80]}'")
            continue

        # Rule 2: target URL must exist on site (if we have the validation set)
        if normalized_valid and _normalize(target) not in normalized_valid:
            print(f"    [drop] invalid target URL: {target}")
            continue
        
        # Rule 3: anchor text must not already appear verbatim in the find sentence
        if anchor and anchor.lower() in find_text.lower():
            print(f"    [drop] anchor '{anchor}' already in source sentence")
            continue
        
        # Rule 4: find sentence must look like a real sentence (min length, end punctuation)
        if len(find_text) < 20 or not find_text.endswith(('.', '!', '?', '”', '"')):
            print(f"    [drop] malformed find sentence: '{find_text[:60]}'")
            continue
        
        link_rows.append(lk)
    
    if link_rows:
        current_blob = "\n\n".join([f"FIND #{i+1}: {lk['find']}" for i, lk in enumerate(link_rows[:5])])
        suggest_blob = "\n\n".join([f"REPLACE #{i+1}: {lk['replace']}" for i, lk in enumerate(link_rows[:5])])
        reason_parts = []
        for lk in link_rows[:5]:
            reason_parts.append(f"{lk.get('reasoning','')} | Anchor: {lk.get('anchor_text','')} | Target: {lk.get('target_url','')}")
        reason_blob = " || ".join(reason_parts)
        c.execute("""INSERT OR REPLACE INTO content_rewrites
            (audit_id, page_url, element_type, current_content, suggested_content, reasoning, source_skill)
            VALUES (?, ?, 'internal_link', ?, ?, ?, 'content_rewriter')""",
            (audit_id, url, current_blob, suggest_blob, reason_blob))
        saved += 1

    # Semantic triple fixes with exact sentence replacements — aggregate to one row
    triple_rows = [tf for tf in rewrites.get('semantic_triple_fixes', []) if tf.get('find') and tf.get('replace')]
    if triple_rows:
        current_blob = "\n\n".join([f"FIND #{i+1}: {tf['find']}" for i, tf in enumerate(triple_rows[:5])])
        suggest_blob = "\n\n".join([f"REPLACE #{i+1}: {tf['replace']}" for i, tf in enumerate(triple_rows[:5])])
        reason_blob = " || ".join([f"{tf.get('missing_triple','')} | Placement: {tf.get('placement','')}" for tf in triple_rows[:5]])
        c.execute("""INSERT OR REPLACE INTO content_rewrites
            (audit_id, page_url, element_type, current_content, suggested_content, reasoning, source_skill)
            VALUES (?, ?, 'triple_fix', ?, ?, ?, 'content_rewriter')""",
            (audit_id, url, current_blob, suggest_blob, reason_blob))
        saved += 1
    
    conn.commit()
    return saved


def main():
    parser = argparse.ArgumentParser(description='Content Rewriter (LEGAL-ONLY TOOL)')
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--crawl', required=True)
    parser.add_argument('--brand', default='[REDACTED_NAME] Law')
    parser.add_argument('--db', default=str(DB_PATH))
    parser.add_argument('--chunk', type=int, default=10, help='Pages per run (0=all)')
    parser.add_argument('--url-filter', default='', help='Only process URLs containing this fragment (homepage always included)')
    parser.add_argument('--fresh', action='store_true', help='Wipe existing rewrites')
    args = parser.parse_args()
    
    # HARD BLOCK: Legal-only tool validation
    sys.path.append(str(WORKSPACE / 'tools'))
    try:
        from industry_validator import resolve_industry_for_audit, validate_tool_industry

        industry = resolve_industry_for_audit(args.db, args.audit_id, crawl_path=args.crawl)
        is_valid, error_msg = validate_tool_industry('content_rewriter', industry, args.audit_id)
        
        if not is_valid:
            print(f"\n{'='*60}")
            print("❌ TOOL BLOCKED - INDUSTRY MISMATCH")
            print(f"{'='*60}")
            print(error_msg)
            print("\nThis tool contains legal-specific prompts and content patterns.")
            print("Using it on non-legal clients would contaminate content with legal terminology.")
            print(f"\nCurrent audit industry: {industry}")
            print("Required industry: legal")
            print(f"\nTo use this tool, the client must be classified as 'legal' industry in the database.")
            print(f"{'='*60}")
            sys.exit(1)
            
        print(f"✅ Industry validation passed: {industry}")
        
    except ImportError as e:
        print(f"ERROR: Could not import industry_validator: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"ERROR: Industry validation failed: {e}")
        sys.exit(1)
    
    api_key = get_openai_key()
    if not api_key:
        print("ERROR: No OpenAI API key")
        sys.exit(1)
    
    # Load crawl
    with open(args.crawl, encoding='utf-8') as f:
        crawl = json.load(f)
    pages = {normalize_url_loose(p['url']): p for p in crawl.get('pages', []) if p.get('url')}
    
    # Full set of real site URLs (for link-target validation)
    all_site_urls = {p['url'] for p in crawl.get('pages', []) if p.get('url')}
    # Attach to save_rewrites so the validation step can see it
    save_rewrites._valid_urls = all_site_urls
    
    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    
    # Get service pages
    c.execute("SELECT url FROM page_classifications WHERE audit_id=? AND page_type IN ('service','service_page','service_location','geo_service_page','home','homepage')",
              (args.audit_id,))
    service_urls = []
    seen_service_urls = set()
    for row in c.fetchall():
        url = row['url']
        norm = normalize_url_loose(url)
        if norm in seen_service_urls:
            continue
        seen_service_urls.add(norm)
        service_urls.append(url)
    if args.url_filter:
        filtered = [u for u in service_urls if args.url_filter in u]
        # Always keep homepage
        home = [u for u in service_urls if normalize_url_loose(u).count('/') <= 1]
        for h in home:
            if h not in filtered:
                filtered.insert(0, h)
        service_urls = filtered
    
    if args.fresh:
        conn.execute("DELETE FROM content_rewrites WHERE audit_id=?", (args.audit_id,))
        conn.commit()
        already_done = set()
    else:
        c.execute("SELECT DISTINCT page_url FROM content_rewrites WHERE audit_id=?", (args.audit_id,))
        already_done = set(normalize_url_loose(r['page_url']) for r in c.fetchall())

    remaining = [u for u in service_urls if normalize_url_loose(u) not in already_done and normalize_url_loose(u) in pages]
    if args.chunk > 0:
        remaining = remaining[:args.chunk]
    
    print(f"Content Rewriter")
    print(f"  Audit: {args.audit_id}")
    print(f"  Service pages: {len(service_urls)}")
    print(f"  Already done: {len(already_done)}")
    print(f"  This run: {len(remaining)}")
    
    total_saved = 0
    for i, url in enumerate(remaining):
        page = pages[normalize_url_loose(url)]
        print(f"  [{len(already_done)+i+1}/{len(service_urls)}] {url[-50:]}...", end='', flush=True)
        
        # Build diagnosis from DB
        diagnosis = {}
        
        # Missing triples
        c.execute("SELECT triple_subject, triple_predicate, triple_object FROM semantic_triples WHERE audit_id=? AND url=? AND status='missing'",
                  (args.audit_id, url))
        diagnosis['missing_triples'] = [dict(r) for r in c.fetchall()]
        
        # Linguistic gaps
        c.execute("""SELECT g.term FROM context_map_gaps g 
            JOIN context_map_scores s ON g.score_id=s.id 
            WHERE s.audit_id=? AND s.page_url=? LIMIT 10""", (args.audit_id, url))
        diagnosis['linguistic_gaps'] = [r['term'] for r in c.fetchall()]
        
        # Content relevance
        c.execute("SELECT content_gaps FROM content_relevance WHERE audit_id=? AND page_url=?", (args.audit_id, url))
        cr = c.fetchone()
        if cr and cr['content_gaps']:
            diagnosis['content_gaps'] = cr['content_gaps']
        
        # Disposition
        c.execute("SELECT disposition FROM content_dispositions WHERE audit_id=? AND url=?", (args.audit_id, url))
        d = c.fetchone()
        if d:
            diagnosis['disposition'] = d['disposition']
        
        # Generate (pass site URLs so LLM only suggests real links)
        rewrites = generate_rewrites_for_page(page, diagnosis, api_key, site_urls=all_site_urls)
        if rewrites:
            saved = save_rewrites(conn, args.audit_id, url, rewrites, page)
            total_saved += saved
            print(f" {saved} rewrites saved")
        else:
            print(f" SKIP")
        
        time.sleep(0.3)
    
    print(f"\nDone. {total_saved} total rewrites saved for {len(remaining)} pages.")
    
    # Summary
    c.execute("SELECT element_type, COUNT(*) FROM content_rewrites WHERE audit_id=? GROUP BY element_type", (args.audit_id,))
    for r in c.fetchall():
        print(f"  {r[0]}: {r[1]}")
    
    conn.close()


if __name__ == '__main__':
    main()
