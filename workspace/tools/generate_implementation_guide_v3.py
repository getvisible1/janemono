"""
Implementation Guide Generator v3

Outputs a clear, page-by-page work order:
- Each page shows exactly what to change
- H1: current → new
- Meta title: current → new  
- Opening paragraph: current → new
- H2 changes listed in order
- Content additions
- Technical fixes

No task IDs in the main flow (moved to appendix).
"""

import sqlite3, json, argparse, sys, os, re
from datetime import datetime
from collections import defaultdict

sys.stdout.reconfigure(encoding='utf-8')

def load_json(path):
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)

def find_page(pages, url):
    for p in pages:
        if p.get('url', '') == url:
            return p
    url_norm = url.rstrip('/')
    for p in pages:
        p_url = p.get('url', '').rstrip('/')
        if p_url == url_norm:
            return p
        if p_url.replace('://www.', '://') == url_norm.replace('://www.', '://'):
            return p
    return None

PRIORITY_BADGES = {
    'high': '🔴 HIGH', 'medium': '🟡 MEDIUM', 'low': '🟢 LOW', 'optional': '🔵 SUGGESTED'
}

CATEGORY_LABELS = {
    'technical': 'Technical SEO',
    'cannibalization': 'Keyword Cannibalization',
    'html_rebuild': 'HTML Page Rebuild',
    'keyword_presence': 'Missing Keywords',
    'keyword_stuffing': 'Keyword Over-Optimization',
    'semantic_content': 'Content',
    'geo_readiness': 'AI Search / GEO',
    'eeat_expertise': 'E-E-A-T',
    'eeat_authority': 'E-E-A-T',
    'eeat_experience': 'E-E-A-T',
    'eeat_trust': 'E-E-A-T',
    'internal_linking': 'Internal Linking',
    'keyword_gap': 'Keyword Tracking',
    'unmapped_content': 'Unmapped Content',
    'backlink_gap': 'Backlink Strategy',
    'backlink_profile': 'Backlink Strategy',
    'backlink_analysis': 'Backlink Strategy',
}

TIME_ESTIMATES = {
    'technical': 10, 'cannibalization': 15, 'html_rebuild': 30,
    'keyword_presence': 5, 'keyword_stuffing': 5, 'semantic_content': 10,
    'geo_readiness': 10, 'eeat_expertise': 15, 'eeat_authority': 15,
    'eeat_experience': 15, 'eeat_trust': 10, 'internal_linking': 5,
    'keyword_gap': 2, 'unmapped_content': 5, 'backlink_gap': 10,
    'backlink_profile': 5, 'backlink_analysis': 5,
}

def clean_details(details):
    if not details:
        return ''
    details = re.sub(r'\s*\[(?:SUPERSEDED|BLOCKED|DEDUP|CONSOLIDATED):.*?\]', '', details)
    # Remove the old CURRENT/SUGGESTED lines that conflict with actual FIND/REPLACE
    details = re.sub(r'CURRENT:.*?\n', '', details)
    details = re.sub(r'SUGGESTED:.*?\n', '', details)
    return details.strip()

def format_page_workorder(url, recs, page, pr):
    """Format a single page as a clear work order."""
    lines = []
    
    title = page.get('title', url)[:100] if page else url
    h1 = page.get('h1s', [''])[0] if page and page.get('h1s') else '(missing)'
    wc = page.get('word_count', 0) if page else 0
    
    lines.append(f"## {url}")
    lines.append("")
    lines.append(f"**Current Title:** {title}")
    lines.append(f"**Current H1:** {h1}")
    lines.append(f"**Words:** {wc} | **PageRank:** {pr:.6f}" if pr else f"**Words:** {wc}")
    
    # Get highest priority
    priorities = [(r.get('priority') or 'medium').lower() for r in recs]
    highest = 'high' if 'high' in priorities else ('medium' if 'medium' in priorities else 'low')
    badge = PRIORITY_BADGES.get(highest, '🟡 MEDIUM')
    total_time = sum(TIME_ESTIMATES.get(r['category'], 5) for r in recs)
    lines.append(f"**Priority:** {badge} | **Est. Time:** {total_time} min | **Tasks:** {len(recs)}")
    lines.append("")
    
    # Sort recs by type for logical ordering
    h1_recs = [r for r in recs if r.get('heading_level') == 'h1' or ('H1' in (r.get('title') or '') and 'H1' not in (r.get('title') or '').replace('H1', '', 1)[:1]) or 'Rewrite H1' in (r.get('title') or '')]
    meta_recs = [r for r in recs if 'meta' in (r.get('title') or '').lower() or 'title tag' in (r.get('title') or '').lower()]
    opening_recs = [r for r in recs if 'opening' in (r.get('title') or '').lower() or 'Opening paragraph' in (r.get('title') or '')]
    h2_recs = [r for r in recs if 'H2' in (r.get('title') or '') and r not in h1_recs]
    cannibal_recs = [r for r in recs if r['category'] == 'cannibalization']
    technical_recs = [r for r in recs if r['category'] == 'technical' and r not in meta_recs]
    rebuild_recs = [r for r in recs if r['category'] == 'html_rebuild']
    
    link_recs = [r for r in recs if r['category'] == 'internal_linking']
    kw_presence_recs = [r for r in recs if r['category'] == 'keyword_presence']
    kw_stuffing_recs = [r for r in recs if r['category'] == 'keyword_stuffing']
    
    # Everything else
    shown = set(id(r) for group in [h1_recs, meta_recs, opening_recs, h2_recs, cannibal_recs, technical_recs, rebuild_recs, link_recs, kw_presence_recs, kw_stuffing_recs] for r in group)
    other_recs = [r for r in recs if id(r) not in shown]
    
    # === CHANGES SECTION ===
    lines.append("### Changes")
    lines.append("")
    
    # 1. Meta title changes
    for r in meta_recs:
        if r.get('find_text') and r.get('replace_text'):
            lines.append(f"**Meta Title** (Task #{r['id']})")
            lines.append(f"- CHANGE FROM: `{r['find_text'].strip()[:200]}`")
            lines.append(f"- CHANGE TO: `{r['replace_text'].strip()[:200]}`")
            lines.append("")
    
    # 2. H1 changes
    for r in h1_recs:
        if r.get('find_text') and r.get('replace_text'):
            lines.append(f"**H1** (Task #{r['id']})")
            lines.append(f"- CHANGE FROM: `{r['find_text'].strip()[:200]}`")
            lines.append(f"- CHANGE TO: `{r['replace_text'].strip()[:200]}`")
            lines.append("")
        elif r.get('replace_text'):
            lines.append(f"**H1** (Task #{r['id']})")
            lines.append(f"- CHANGE TO: `{r['replace_text'].strip()[:200]}`")
            lines.append("")
    
    # 3. Opening paragraph
    for r in opening_recs:
        if r.get('find_text') and r.get('replace_text'):
            lines.append(f"**Opening Paragraph** (Task #{r['id']})")
            ft = r['find_text'].strip()
            rt = r['replace_text'].strip()
            if len(ft) > 150:
                lines.append(f"- FIND:")
                lines.append(f"```")
                lines.append(ft[:500])
                lines.append(f"```")
                lines.append(f"- REPLACE WITH:")
                lines.append(f"```")
                lines.append(rt[:1000])
                lines.append(f"```")
            else:
                lines.append(f"- FIND: `{ft}`")
                lines.append(f"- REPLACE WITH: `{rt[:300]}`")
            lines.append("")
    
    # 4. H2 changes
    if h2_recs:
        lines.append(f"**H2 Changes** ({len(h2_recs)} headings)")
        for r in h2_recs:
            if r.get('find_text') and r.get('replace_text'):
                lines.append(f"- CHANGE: `{r['find_text'].strip()[:150]}` → `{r['replace_text'].strip()[:150]}` (Task #{r['id']})")
            elif r.get('find_text'):
                lines.append(f"- CURRENT: `{r['find_text'].strip()[:150]}` — rewrite needed (Task #{r['id']})")
            elif r.get('replace_text'):
                lines.append(f"- ADD: `{r['replace_text'].strip()[:150]}` (Task #{r['id']})")
            else:
                details = clean_details(r.get('details', '') or r.get('title', ''))
                lines.append(f"- {details[:200]} (Task #{r['id']})")
        lines.append("")
    
    # 5. Cannibalization fixes
    for r in cannibal_recs:
        keyword_match = re.search(r'"([^"]+)"', r.get('title', ''))
        keyword = keyword_match.group(1) if keyword_match else 'unknown'
        lines.append(f"**Cannibalization Fix: \"{keyword}\"** (Task #{r['id']})")
        if r.get('replace_text'):
            rt = r['replace_text'].strip()
            if len(rt) > 200:
                lines.append(f"```")
                lines.append(rt[:2000])
                lines.append(f"```")
            else:
                lines.append(f"- {rt}")
        else:
            details = clean_details(r.get('details', ''))
            if details:
                lines.append(f"- {details[:500]}")
        lines.append("")
    
    # 6. HTML rebuild
    for r in rebuild_recs:
        lines.append(f"**HTML Rebuild Required** (Task #{r['id']})")
        if r.get('replace_text'):
            rt = r['replace_text'].strip()
            lines.append(f"```")
            lines.append(rt[:1500])
            lines.append(f"```")
        else:
            details = clean_details(r.get('details', ''))
            lines.append(f"- {details[:400]}")
        lines.append("")
    
    # 7. Technical fixes
    for r in technical_recs:
        lines.append(f"**Technical: {r.get('title', '')}** (Task #{r['id']})")
        if r.get('find_text') and r.get('replace_text'):
            lines.append(f"- CHANGE FROM: `{r['find_text'].strip()[:200]}`")
            lines.append(f"- CHANGE TO: `{r['replace_text'].strip()[:200]}`")
        else:
            details = clean_details(r.get('details', ''))
            if details:
                lines.append(f"- {details[:300]}")
        lines.append("")
    
    # 8. Internal links - explicit placement instructions
    if link_recs:
        lines.append(f"**Internal Links to Add** ({len(link_recs)} links)")
        for r in link_recs:
            source = r.get('source_url', '')
            target = r.get('target_url', url)
            anchor = ''
            details = r.get('details', '') or ''
            anchor_match = re.search(r'[Aa]nchor[:\s]*"([^"]+)"', details)
            if not anchor_match:
                anchor_match = re.search(r'[Aa]nchor[:\s]*([^.]+)', details)
            anchor = anchor_match.group(1).strip() if anchor_match else ''
            
            if source:
                lines.append(f"- **ON PAGE** `{source}`: ADD link to `{target}`")
                if anchor:
                    lines.append(f"  - Link text: \"{anchor}\"")
                    lines.append(f"  - HTML: `<a href=\"{target}\">{anchor}</a>`")
            else:
                lines.append(f"- ADD link pointing to this page")
                if anchor:
                    lines.append(f"  - Link text: \"{anchor}\"")
            lines.append(f"  - (Task #{r['id']})")
        lines.append("")
    
    # 9. Keyword presence - show which keywords to add and where
    for r in kw_presence_recs:
        title = r.get('title', '')
        details = clean_details(r.get('details', ''))
        lines.append(f"**Add Missing Keywords** (Task #{r['id']})")
        # Extract missing keyword list from details
        missing_match = re.search(r'Missing:\s*(.+?)(?:\.|Coverage|$)', details)
        if missing_match:
            keywords = missing_match.group(1).strip()
            lines.append(f"- Keywords to work into page content naturally: {keywords}")
        else:
            lines.append(f"- {details[:300]}")
        if r.get('find_text') and r.get('replace_text'):
            lines.append(f"- FIND:")
            lines.append(f"```")
            lines.append(r['find_text'].strip()[:500])
            lines.append(f"```")
            lines.append(f"- REPLACE WITH (incorporate missing keywords):")
            lines.append(f"```")
            lines.append(r['replace_text'].strip()[:1000])
            lines.append(f"```")
        lines.append("")
    
    # 10. Keyword stuffing - show which keywords to reduce
    for r in kw_stuffing_recs:
        details = clean_details(r.get('details', ''))
        lines.append(f"**Reduce Keyword Overuse** (Task #{r['id']})")
        # Extract overused keywords from details
        overused_match = re.search(r'Overused:\s*(.+?)(?:\n|$)', details)
        if overused_match:
            lines.append(f"- Overused keywords: {overused_match.group(1).strip()}")
        else:
            lines.append(f"- {details[:200]}")
        lines.append(f"- ACTION: Replace 2-3 instances of each overused keyword with synonyms")
        lines.append(f"- KEEP the keyword in: title tag, H1, opening paragraph, and 1 H2")
        lines.append(f"- Target: 2-5% density max, no back-to-back sentences with same keyword")
        lines.append("")
    
    # 11. Everything else
    for r in other_recs:
        cat_label = CATEGORY_LABELS.get(r['category'], r['category'])
        badge = PRIORITY_BADGES.get((r.get('priority') or 'medium').lower(), '🟡')
        lines.append(f"**{cat_label}: {r.get('title', '')}** (Task #{r['id']}) | {badge}")
        if r.get('find_text') and r.get('replace_text'):
            ft = r['find_text'].strip()
            rt = r['replace_text'].strip()
            if len(ft) > 150 or len(rt) > 150:
                lines.append(f"- FIND:")
                lines.append(f"```")
                lines.append(ft[:500])
                lines.append(f"```")
                lines.append(f"- REPLACE WITH:")
                lines.append(f"```")
                lines.append(rt[:1000])
                lines.append(f"```")
            else:
                lines.append(f"- FIND: `{ft}`")
                lines.append(f"- REPLACE WITH: `{rt}`")
        elif r.get('replace_text'):
            rt = r['replace_text'].strip()
            if len(rt) > 200:
                lines.append(f"```")
                lines.append(rt[:1500])
                lines.append(f"```")
            else:
                lines.append(f"- {rt}")
        else:
            details = clean_details(r.get('details', ''))
            if details:
                lines.append(f"- {details[:400]}")
        lines.append("")
    
    lines.append("---")
    lines.append("")
    return lines


def generate_guide(args):
    print(f"Loading crawl: {args.crawl}")
    crawl = load_json(args.crawl)
    pages = crawl.get('pages', crawl if isinstance(crawl, list) else [])
    print(f"  {len(pages)} pages")
    
    print(f"Loading PageRank: {args.pagerank}")
    pr_data = load_json(args.pagerank)
    pr_lookup = {}
    for p in pr_data.get('pages', []):
        url = p.get('url', '')
        pr_lookup[url] = p.get('rank', p.get('pagerank', p.get('score', 0)))
        pr_lookup[url.rstrip('/')] = pr_lookup[url]
    
    print(f"Loading DB recs (audit_id={args.audit_id})")
    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    c.execute("""SELECT * FROM recommendations 
        WHERE audit_id=? AND status='pending' ORDER BY page_url, id""", (args.audit_id,))
    recs = [dict(r) for r in c.fetchall()]
    conn.close()
    print(f"  {len(recs)} pending recommendations")
    
    if not recs:
        print("  ERROR: No pending recs found!")
        return
    
    # Separate site-wide vs page-specific
    site_wide = []
    page_recs = defaultdict(list)
    
    for r in recs:
        url = r.get('page_url', '')
        if ('SITE-WIDE' in (r.get('title', '') or '').upper() or
            'site-wide' in url.lower() or
            url.rstrip('/') in (f'https://{args.domain}', f'https://www.{args.domain}', args.domain) or
            not url):
            site_wide.append(r)
        else:
            page_recs[url].append(r)
    
    # Stats
    task_ids = [r['id'] for r in recs]
    total_time = sum(TIME_ESTIMATES.get(r['category'], 5) for r in recs)
    hours = total_time // 60
    mins = total_time % 60
    
    # Build document
    doc = []
    
    # Header
    doc.append(f"# {args.client} — SEO Implementation Guide")
    doc.append("")
    doc.append(f"**Domain:** {args.domain}")
    doc.append(f"**Audit ID:** {args.audit_id} | **Generated:** {datetime.now().strftime('%B %d, %Y at %I:%M %p')}")
    doc.append(f"**Total Tasks:** {len(recs)} | **Estimated Time:** {hours}h {mins}m")
    doc.append(f"**Pages:** {len(page_recs)} pages + {len(site_wide)} site-wide tasks")
    doc.append("")
    doc.append("---")
    doc.append("")
    
    # How to use
    doc.append("## How to Use This Guide")
    doc.append("")
    doc.append("Each page section shows exactly what to change:")
    doc.append("- **CHANGE FROM / CHANGE TO** = swap this exact text")
    doc.append("- **FIND / REPLACE WITH** = search for this text in the CMS, replace it")
    doc.append("- **H1, H2, Meta Title** changes are labeled by element type")
    doc.append("- Pages are sorted by priority (highest impact first)")
    doc.append("- Site-wide and general suggestions are at the end")
    doc.append("- Priority: 🔴 HIGH (this week) | 🟡 MEDIUM (2 weeks) | 🟢 LOW (1 month) | 🔵 SUGGESTED (optional)")
    doc.append("- 🔵 SUGGESTED keyword tracking items are optional (AA has limits; GSC tracks as backup)")
    doc.append("")
    doc.append("---")
    doc.append("")
    
    # Executive summary
    doc.append("## Summary")
    doc.append("")
    cat_counts = defaultdict(int)
    for r in recs:
        cat_counts[r['category']] += 1
    
    doc.append(f"| Category | Count | Est. Time |")
    doc.append(f"|----------|------:|----------:|")
    for cat in ['technical','cannibalization','html_rebuild','keyword_presence','keyword_stuffing','semantic_content','geo_readiness','eeat_expertise','eeat_authority','eeat_experience','eeat_trust','internal_linking','keyword_gap','unmapped_content','backlink_gap']:
        if cat in cat_counts:
            t = cat_counts[cat] * TIME_ESTIMATES.get(cat, 5)
            doc.append(f"| {CATEGORY_LABELS.get(cat, cat)} | {cat_counts[cat]} | {t} min |")
    doc.append(f"| **TOTAL** | **{len(recs)}** | **{hours}h {mins}m** |")
    doc.append("")
    doc.append("---")
    doc.append("")
    
    # Sort pages by priority
    def page_sort_key(url):
        url_recs = page_recs[url]
        has_high = any((r.get('priority') or 'medium').lower() == 'high' for r in url_recs)
        has_medium = any((r.get('priority') or 'medium').lower() == 'medium' for r in url_recs)
        return (0 if has_high else (1 if has_medium else 2), -len(url_recs), url)
    
    sorted_urls = sorted(page_recs.keys(), key=page_sort_key)
    
    # Per-page work orders
    for url in sorted_urls:
        url_recs = page_recs[url]
        page = find_page(pages, url)
        pr = pr_lookup.get(url, pr_lookup.get(url.rstrip('/'), 0))
        doc.extend(format_page_workorder(url, url_recs, page, pr))
    
    # Site-wide at the end
    if site_wide:
        doc.append("## Site-Wide & General Suggestions")
        doc.append("")
        doc.append("*These are not tied to specific pages. Work on these after all per-page changes.*")
        doc.append("")
        
        for r in sorted(site_wide, key=lambda x: {'high':0,'medium':1,'low':2,'optional':3}.get((x.get('priority') or 'medium').lower(), 1)):
            cat_label = CATEGORY_LABELS.get(r['category'], r['category'])
            badge = PRIORITY_BADGES.get((r.get('priority') or 'medium').lower(), '🟡')
            doc.append(f"☐ **Task #{r['id']}** | {cat_label} | {badge}")
            doc.append(f"**{r['title']}**")
            doc.append("")
            details = clean_details(r.get('details', ''))
            if details:
                doc.append(f"{details[:500]}")
                doc.append("")
            doc.append("---")
            doc.append("")
    
    # Appendix
    doc.append("## Appendix: Full Task List")
    doc.append("")
    doc.append(f"| # | ID | Category | Priority | Page | Time |")
    doc.append(f"|---|-----|----------|----------|------|-----:|")
    for i, r in enumerate(recs, 1):
        page_short = r.get('page_url', '').split(args.domain)[-1][:40] if args.domain in r.get('page_url', '') else r.get('page_url', '')[:40]
        pri = (r.get('priority') or 'med')[:4]
        doc.append(f"| {i} | #{r['id']} | {r['category'][:15]} | {pri} | {page_short} | {TIME_ESTIMATES.get(r['category'], 5)}m |")
    doc.append("")
    
    output = '\n'.join(doc)
    with open(args.output, 'w', encoding='utf-8') as f:
        f.write(output)
    
    print(f"\n{'='*60}")
    print(f"GUIDE GENERATED (v3)")
    print(f"{'='*60}")
    print(f"  Output: {args.output}")
    print(f"  Total tasks: {len(recs)}")
    print(f"  Site-wide: {len(site_wide)}")
    print(f"  Per-page: {len(recs) - len(site_wide)} across {len(page_recs)} pages")
    print(f"  Estimated time: {hours}h {mins}m")
    print(f"  File size: {len(output):,} chars")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--crawl', required=True)
    parser.add_argument('--pagerank', required=True)
    parser.add_argument('--client', required=True)
    parser.add_argument('--domain', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--db', default='data/rankings.db')
    args = parser.parse_args()
    generate_guide(args)

if __name__ == '__main__':
    main()
