#!/usr/bin/env python3
"""
Implementation Guide Generator v4 — March 26, 2026
====================================================
Follows docs/implementation-guide-rules.md EXACTLY.

Primary source: recommendations table (NOT audit_synthesis).
Every rec shows: [DB #ID], FIND/REPLACE with markers, source tool footnote,
priority badge, time estimate, tier (READY/BLOCKED/SITE-WIDE).

Usage:
    python tools/generate_implementation_guide_v4.py --audit-id 37 --output path/guide.md
"""
import sqlite3, sys, os, json, argparse
from datetime import datetime
from collections import defaultdict

sys.stdout.reconfigure(encoding='utf-8')

def norm_url(url):
    if not url: return ''
    return url.rstrip('/').replace('://www.', '://')

def get_score(c, table, url_col, score_col, audit_id, url):
    for u in [url, url + '/', url.rstrip('/')]:
        try:
            row = c.execute(f"SELECT {score_col} FROM {table} WHERE audit_id=? AND {url_col}=?", (audit_id, u)).fetchone()
            if row: return row[0]
        except: pass
    return None

def get_multi(c, table, url_col, cols, audit_id, url):
    for u in [url, url + '/', url.rstrip('/')]:
        try:
            row = c.execute(f"SELECT {','.join(cols)} FROM {table} WHERE audit_id=? AND {url_col}=?", (audit_id, u)).fetchone()
            if row: return row
        except: pass
    return None

TIME_MAP = {
    'opening_para': 10, 'technical_seo': 5, 'internal_links': 5,
    'cannibalization': 15, 'redirects': 3, 'schema': 20,
    'geo_readiness': 15, 'eeat': 20, 'content_quality': 30,
}

def priority_badge(p):
    p = (p or 'medium').lower()
    if p in ('critical','urgent'): return '🔴 CRITICAL'
    if p == 'high': return '🔴 HIGH'
    return '🟡 MEDIUM'

def tier_label(cat, find_text, replace_text):
    if cat in ('schema', 'geo_readiness', 'eeat'):
        return 'SITE-WIDE'
    if find_text and replace_text:
        return 'READY'
    if find_text:
        return 'READY'
    return 'BLOCKED'

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--db', default='data/rankings.db')
    parser.add_argument('--analytics-db', default='data/analytics.db')
    parser.add_argument('--url-filter', default=None)
    args = parser.parse_args()

    AID = args.audit_id
    c = sqlite3.connect(args.db)
    c.row_factory = sqlite3.Row
    
    # Analytics DB
    try:
        adb = sqlite3.connect(args.analytics_db)
        adb.row_factory = sqlite3.Row
    except:
        adb = None

    # ── Load audit info ──
    audit = dict(c.execute("SELECT * FROM audits WHERE id=?", (AID,)).fetchone())
    cid = audit['campaign_id']
    client_row = c.execute("SELECT name, domain FROM clients WHERE campaign_id=?", (cid,)).fetchone()
    client = dict(client_row) if client_row else {'name': f'Campaign {cid}', 'domain': 'unknown'}
    domain = client['domain']
    
    print(f"Generating for {client['name']} ({domain}), audit {AID}")

    # ── Load ALL recommendations ──
    recs = [dict(r) for r in c.execute(
        "SELECT * FROM recommendations WHERE audit_id=? ORDER BY page_url, "
        "CASE priority WHEN 'critical' THEN 1 WHEN 'high' THEN 2 WHEN 'medium' THEN 3 ELSE 4 END, id",
        (AID,)
    ).fetchall()]
    
    if args.url_filter:
        recs = [r for r in recs if args.url_filter in (r.get('page_url') or '')]
    
    print(f"  {len(recs)} recommendations loaded")

    # ── Build source tool footnote map ──
    tools_used = set()
    for r in recs:
        st = r.get('source_tool') or r.get('category', 'unknown')
        tools_used.add(st)
    tool_footnotes = {t: i+1 for i, t in enumerate(sorted(tools_used))}

    # ── Group recs by page ──
    page_recs = defaultdict(list)
    site_wide_recs = []
    for r in recs:
        url = r.get('page_url', '') or ''
        cat = r.get('category', '')
        if cat in ('schema', 'geo_readiness', 'eeat') or not url:
            site_wide_recs.append(r)
        else:
            page_recs[url].append(r)

    # ── Load dispositions ──
    disps = {}
    for row in c.execute("SELECT url, disposition FROM content_dispositions WHERE audit_id=?", (AID,)).fetchall():
        disps[row['url']] = row['disposition']
        disps[norm_url(row['url'])] = row['disposition']

    # ── Load scores for diagnostics ──
    def safe_avg(table, col):
        try:
            r = c.execute(f"SELECT AVG({col}) FROM {table} WHERE audit_id=?", (AID,)).fetchone()
            return r[0] if r and r[0] else None
        except: return None
    
    def safe_count(table):
        try:
            return c.execute(f"SELECT COUNT(*) FROM {table} WHERE audit_id=?", (AID,)).fetchone()[0]
        except: return 0

    # ══════════════════════════════════════════
    # BUILD DOCUMENT
    # ══════════════════════════════════════════
    doc = []

    # ── DATABASE TRACKING ──
    doc.append(f"# {client['name']} — SEO Implementation Guide")
    doc.append(f"*Generated: {datetime.now().strftime('%B %d, %Y')}*\n")
    doc.append("## Database Tracking")
    doc.append(f"- **Audit ID:** {AID}")
    doc.append(f"- **Campaign ID:** {cid}")
    doc.append(f"- **Domain:** {domain}")
    doc.append(f"- **Total Recommendations:** {len(recs)}")
    doc.append(f"- **DB ID Range:** #{recs[0]['id']} – #{recs[-1]['id']}" if recs else "")
    doc.append("")

    # ── IMPLEMENTATION STATUS ──
    doc.append("## Implementation Status\n")
    doc.append("| DB ID | Page | Task | Priority | Status |")
    doc.append("|-------|------|------|----------|--------|")
    for r in recs[:50]:  # First 50 for top of doc
        path = (r.get('page_url') or '').replace(f'https://{domain}', '')[:40]
        doc.append(f"| #{r['id']} | {path} | {r.get('title','')[:40]} | {r.get('priority','medium')} | PENDING |")
    if len(recs) > 50:
        doc.append(f"| ... | ... | *{len(recs)-50} more items* | ... | ... |")
    doc.append("")

    # ── BACKGROUND ──
    doc.append("---\n## Background\n")
    doc.append(f"This implementation guide covers the full SEO audit for {client['name']} ({domain}).")
    doc.append(f"The audit analyzed {safe_count('crawl_pages')} pages using {len(tool_footnotes)} analysis tools.")
    doc.append(f"{len(recs)} individual recommendations have been generated, each with a database ID for tracking.")
    doc.append(f"Tasks are organized by page so the implementation team can work through one URL at a time.\n")

    # ── EXECUTIVE SUMMARY / DIAGNOSTICS ──
    doc.append("---\n## Diagnostic Summary\n")
    
    crawl_count = safe_count('crawl_pages')
    doc.append(f"### Crawl: {crawl_count} pages")
    
    # QRG
    qrg_avg = safe_avg('qrg_scores', 'total_score')
    qrg_count = safe_count('qrg_scores')
    if qrg_avg: doc.append(f"### QRG / E-E-A-T: {qrg_avg:.0f}/100 avg ({qrg_count} pages)")
    
    # GEO
    geo_avg = safe_avg('geo_audit_results', 'geo_score')
    geo_count = safe_count('geo_audit_results')
    if geo_avg: doc.append(f"### GEO / AI Readiness: {geo_avg:.0f}/100 avg ({geo_count} pages)")
    
    # ABCD
    abcd_avg = safe_avg('abcd_scores', 'total_score')
    if abcd_avg:
        att = safe_avg('abcd_scores', 'attention_total')
        bra = safe_avg('abcd_scores', 'branding_total')
        con = safe_avg('abcd_scores', 'connection_total')
        dir_ = safe_avg('abcd_scores', 'direction_total')
        doc.append(f"### ABCD Creative: {abcd_avg:.1f}/20 avg (A:{att:.1f} B:{bra:.1f} C:{con:.1f} D:{dir_:.1f})")
    
    # PageRank
    pr_count = safe_count('pagerank_scores')
    dangling = 0
    try: dangling = c.execute("SELECT COUNT(*) FROM pagerank_scores WHERE audit_id=? AND is_dangling=1", (AID,)).fetchone()[0]
    except: pass
    orphans = safe_count('orphan_pages')
    doc.append(f"### Architecture: {pr_count} pages scored, {dangling} dangling (equity sinks), {orphans} orphans")
    
    # Internal link depth
    ild_count = safe_count('internal_link_depth')
    deep = 0
    try: deep = c.execute("SELECT COUNT(*) FROM internal_link_depth WHERE audit_id=? AND clicks_from_home > 3", (AID,)).fetchone()[0]
    except: pass
    doc.append(f"### Internal Link Depth: {ild_count} pages, {deep} deeper than 3 clicks")
    
    # Cannibalization
    canib = safe_count('url_cannibalization')
    canib_crit = 0
    try: canib_crit = c.execute("SELECT COUNT(*) FROM url_cannibalization WHERE audit_id=? AND severity='critical'", (AID,)).fetchone()[0]
    except: pass
    doc.append(f"### Cannibalization: {canib} conflicts ({canib_crit} critical)")
    
    # Dispositions
    disp_counts = c.execute("SELECT disposition, COUNT(*) FROM content_dispositions WHERE audit_id=? GROUP BY disposition ORDER BY COUNT(*) DESC", (AID,)).fetchall()
    disp_str = ', '.join(f"{d[0]}: {d[1]}" for d in disp_counts)
    doc.append(f"### Dispositions: {disp_str}")
    
    # Redirects
    redir = safe_count('redirect_chains')
    doc.append(f"### Redirects: {redir} chains")
    
    # Schema
    schema_count = safe_count('schema_validation')
    doc.append(f"### Schema: {schema_count} pages checked")
    
    # Entity
    entity_count = safe_count('page_entities')
    doc.append(f"### Entities: {entity_count} pages analyzed")
    
    # Widget
    widget_count = safe_count('widget_detection')
    doc.append(f"### Widgets: {widget_count} pages checked")
    
    # Keywords
    kw_count = safe_count('keyword_page_map')
    doc.append(f"### Keyword Map: {kw_count} keywords mapped")
    
    # Competitors
    comp_count = safe_count('competitor_serp')
    doc.append(f"### Competitors: {comp_count} pages analyzed")
    
    # GSC + GA4
    if adb:
        try:
            gsc_kw = adb.execute("SELECT COUNT(*) FROM gsc_keywords WHERE campaign_id=?", (cid,)).fetchone()[0]
            gsc_pages = adb.execute("SELECT COUNT(*) FROM gsc_pages WHERE campaign_id=?", (cid,)).fetchone()[0]
            doc.append(f"### GSC: {gsc_kw} keywords, {gsc_pages} pages")
        except: pass
        try:
            ga4 = adb.execute("SELECT COUNT(*) FROM ga4_data WHERE campaign_id=?", (cid,)).fetchone()[0]
            doc.append(f"### GA4: {ga4} data points")
        except: pass

    # Rec summary
    doc.append(f"\n### Recommendation Breakdown")
    by_cat = c.execute("SELECT category, COUNT(*) FROM recommendations WHERE audit_id=? GROUP BY category ORDER BY COUNT(*) DESC", (AID,)).fetchall()
    for cat, cnt in by_cat:
        doc.append(f"- {cat}: {cnt}")
    
    by_pri = c.execute("SELECT priority, COUNT(*) FROM recommendations WHERE audit_id=? GROUP BY priority", (AID,)).fetchall()
    for pri, cnt in by_pri:
        doc.append(f"- {pri}: {cnt}")

    # ── SITE-WIDE RECOMMENDATIONS ──
    if site_wide_recs:
        doc.append(f"\n---\n## Site-Wide Recommendations\n")
        for r in site_wide_recs:
            fn = tool_footnotes.get(r.get('source_tool') or r.get('category',''), 0)
            badge = priority_badge(r.get('priority'))
            time_est = TIME_MAP.get(r.get('category',''), 10)
            
            doc.append(f"☐ [DB #{r['id']}] **{r.get('title','')}** [{fn}] | {badge} | [TIME] {time_est} min | SITE-WIDE\n")
            if r.get('details'):
                doc.append(f"{r['details']}\n")
            if r.get('replace_text'):
                doc.append(f"[OK] **IMPLEMENT:**")
                doc.append(f"{r['replace_text']}\n")
            doc.append("---\n")

    # ── PER-PAGE RECOMMENDATIONS ──
    doc.append(f"\n---\n## Per-Page Implementation Tasks\n")
    doc.append(f"*{len(page_recs)} pages with recommendations.*\n")
    
    total_time = 0
    for page_url in sorted(page_recs.keys()):
        precs = page_recs[page_url]
        path = page_url.replace(f'https://{domain}', '') or '/'
        
        # Get page scores
        pr = get_score(c, 'pagerank_scores', 'url', 'pagerank_score', AID, page_url)
        pr_in = get_score(c, 'pagerank_scores', 'url', 'inlinks', AID, page_url)
        pr_out = get_score(c, 'pagerank_scores', 'url', 'outlinks', AID, page_url)
        qrg = get_score(c, 'qrg_scores', 'url', 'total_score', AID, page_url)
        geo = get_score(c, 'geo_audit_results', 'url', 'geo_score', AID, page_url)
        abcd = get_score(c, 'abcd_scores', 'url', 'total_score', AID, page_url)
        
        # Disposition
        disp_val = disps.get(page_url) or disps.get(norm_url(page_url)) or 'unknown'
        
        # Target keyword
        kw = None
        for u in [page_url, page_url + '/', page_url.rstrip('/')]:
            try:
                k = c.execute("SELECT keyword_phrase FROM keyword_page_map WHERE audit_id=? AND target_url=?", (AID, u)).fetchone()
                if k: kw = k[0]; break
            except: pass
        
        # Page header
        doc.append(f"### {page_url}\n")
        
        meta = []
        meta.append(f"**Disposition:** {disp_val.upper()}")
        if pr is not None: meta.append(f"**PR:** {pr:.4f} (in:{pr_in} out:{pr_out})")
        if qrg is not None: meta.append(f"**QRG:** {qrg:.0f}")
        if geo is not None: meta.append(f"**GEO:** {geo:.0f}")
        if abcd is not None: meta.append(f"**ABCD:** {abcd:.0f}")
        if kw: meta.append(f"**Keyword:** {kw}")
        doc.append(" | ".join(meta) + "\n")
        
        # Get crawl data for current state
        crawl = get_multi(c, 'crawl_pages', 'url', ['title', 'meta_description', 'h1', 'word_count'], AID, page_url)
        if crawl:
            doc.append(f"**Current Title:** {crawl[0] or 'MISSING'}")
            doc.append(f"**Current H1:** {crawl[2] or 'MISSING'}")
            doc.append(f"**Word Count:** {crawl[3] or 'N/A'}\n")
        
        page_time = 0
        current_cat = None
        seen = set()
        
        for r in precs:
            cat = r.get('category', '')
            rid = r['id']
            title = r.get('title', '')
            details = r.get('details', '')
            find = r.get('find_text', '')
            replace = r.get('replace_text', '')
            target = r.get('target_url', '')
            source = r.get('source_url', '')
            pri = r.get('priority', 'medium')
            src_tool = r.get('source_tool') or cat
            
            # Dedup only exact same rec ID (not by title — same title on different pages is fine)
            if rid in seen: continue
            seen.add(rid)
            
            # Category subheading
            cat_labels = {
                'opening_para': 'Content — Opening Paragraph',
                'technical_seo': 'Technical SEO',
                'internal_links': 'Internal Links',
                'cannibalization': 'Cannibalization',
                'redirects': 'Redirects',
            }
            if cat != current_cat:
                doc.append(f"\n#### {cat_labels.get(cat, cat.replace('_',' ').title())}\n")
                current_cat = cat
            
            fn = tool_footnotes.get(src_tool, 0)
            badge = priority_badge(pri)
            time_est = TIME_MAP.get(cat, 10)
            page_time += time_est
            tier = tier_label(cat, find, replace)
            
            # Task line
            doc.append(f"☐ [DB #{rid}] **{title}** [{fn}] | {badge} | [TIME] {time_est} min | {tier}\n")
            
            # FIND/REPLACE
            if cat == 'opening_para' and find and replace:
                doc.append(f"[FAIL] **FIND THIS TEXT:**")
                doc.append(f"{find}\n")
                doc.append(f"[OK] **REPLACE WITH:**")
                doc.append(f"{replace}\n")
            elif cat == 'redirects' and find and replace:
                doc.append(f"[FAIL] **FIND:** `{find}`")
                doc.append(f"[OK] **REPLACE:** `{replace}`\n")
            elif cat == 'internal_links' and replace:
                if find:
                    doc.append(f"**WHERE:** {find}\n")
                doc.append(f"[OK] **ADD THESE LINKS:**")
                doc.append(f"{replace}\n")
                if target:
                    tgt = str(target).replace('www.[REDACTED_NAME]law.com', '[REDACTED_NAME]law.com')
                    doc.append(f"**Targets:** {tgt}\n")
            elif cat == 'technical_seo' and find:
                doc.append(f"[FAIL] **CURRENT:** {find}\n")
                if details:
                    doc.append(f"**ACTION:** {details}\n")
            elif cat == 'cannibalization' and find:
                doc.append(f"[FAIL] **CURRENT:** {find}\n")
                if details:
                    doc.append(f"**FIX:** {details}\n")
            else:
                if details:
                    doc.append(f"{details}\n")
            
            doc.append("---\n")
        
        total_time += page_time
        doc.append(f"**Page Total: [TIME] {page_time} min**\n")

    # ── MONITORING PLAN ──
    doc.append(f"\n---\n## Monitoring Plan\n")
    doc.append("- **Week 1-2:** Implement high priority technical SEO fixes + opening paragraph rewrites")
    doc.append("- **Week 3-4:** Internal link restructuring (equity sinks + orphan pages)")
    doc.append("- **Week 5-6:** Cannibalization resolution + schema deployment")
    doc.append("- **Week 7-8:** GEO/AI readiness + E-E-A-T improvements")
    doc.append("- **Week 9+:** Monitor rankings in AA, re-crawl to verify changes\n")

    # ── SOURCES (footnotes) ──
    doc.append(f"\n---\n## Sources\n")
    for tool, fn in sorted(tool_footnotes.items(), key=lambda x: x[1]):
        count = sum(1 for r in recs if (r.get('source_tool') or r.get('category','')) == tool)
        doc.append(f"[{fn}] **{tool}** — {count} recommendations")

    # ── QUICK REFERENCE ──
    doc.append(f"\n---\n## Quick Reference\n")
    doc.append(f"- **Domain:** {domain}")
    doc.append(f"- **Audit ID:** {AID}")
    doc.append(f"- **Campaign ID:** {cid}")
    doc.append(f"- **Total Tasks:** {len(recs)}")
    doc.append(f"- **Estimated Time:** {total_time} min ({total_time//60}h {total_time%60}m)")
    doc.append(f"- **DB ID Range:** #{recs[0]['id']} – #{recs[-1]['id']}" if recs else "")

    # ── WRITE ──
    content = '\n'.join(doc)
    os.makedirs(os.path.dirname(args.output) or '.', exist_ok=True)
    with open(args.output, 'w', encoding='utf-8') as f:
        f.write(content)
    
    print(f"[OK] Generated: {args.output}")
    print(f"   Size: {len(content)//1024} KB")
    print(f"   Pages: {len(page_recs)}")
    print(f"   Tasks: {len(recs)}")
    print(f"   FIND/REPLACE: {sum(1 for r in recs if r.get('find_text'))}")
    print(f"   Time: {total_time} min ({total_time//60}h)")

if __name__ == '__main__':
    main()
