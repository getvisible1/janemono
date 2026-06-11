#!/usr/bin/env python3
"""Build a focused cannibalization + migration clarity report.

Inputs: AA rankings JSON, crawl JSON, GSC data already in rankings.db.
Outputs: Markdown, JSON summary, optional polished DOCX.
"""
import argparse, json, sqlite3, re, struct, zlib, random
from pathlib import Path
from urllib.parse import urlparse
from collections import Counter, defaultdict
from datetime import datetime


def args():
    p=argparse.ArgumentParser()
    p.add_argument('--audit-id', type=int, required=True)
    p.add_argument('--campaign-id', required=True)
    p.add_argument('--domain', required=True)
    p.add_argument('--old-domain', default='')
    p.add_argument('--client-name', required=True)
    p.add_argument('--crawl', required=True)
    p.add_argument('--rankings', required=True)
    p.add_argument('--output-dir', required=True)
    p.add_argument('--db', default='data/rankings.db')
    p.add_argument('--polished-docx', action='store_true')
    return p.parse_args()


def host(u): return urlparse(u or '').netloc.lower().replace('www.','')
def path(u): return (urlparse(u or '').path or '/').rstrip('/') + '/'
def clean_url(u):
    p=urlparse(u or '')
    if not p.netloc: return u or ''
    return f"https://{p.netloc.lower().replace('www.','')}{(p.path or '/').rstrip() or '/'}".rstrip('/')+'/'

def rank(v): return 'NR' if v in (None,0,'0','') else f'#{v}'

def topic(kw):
    k=(kw or '').lower()
    rules=[('bartholin','Bartholin Cyst'),('clitoral','Clitoral Hood Reduction'),('hymen','Hymenoplasty'),('lighten','Intimate Lightening / Bleaching'),('bleach','Intimate Lightening / Bleaching'),('labia puff','Labia Puffing'),('labial puff','Labia Puffing'),('labiaplasty','Labiaplasty'),('labia','Labiaplasty'),('perine','Perineoplasty'),('mons','Monsplasty'),('vaginoplasty','Vaginoplasty'),('vaginal rejuven','Vaginal Rejuvenation'),('vaginal tighten','Vaginal Tightening'),('votiva','Vaginal Rejuvenation'),('thermiva','Vaginal Rejuvenation'),('femilift','Vaginal Rejuvenation')]
    for needle,label in rules:
        if needle in k: return label
    if 'near me' in k or 'cost' in k: return 'Commercial Modifier Terms'
    return 'Other'

def intent(url):
    u=(url or '').lower()
    if '/tag/' in u or '/category/' in u: return 'tag/category archive'
    if any(x in u for x in ['/service','/services/','/cosmetic','/procedure','/treatment','/surgery','/laser-procedures/','/med-spa/']): return 'service/procedure page'
    if u.rstrip('/') in ('https://'+host(u), 'http://'+host(u)): return 'homepage'
    return 'blog/supporting page'


def load_json(p): return json.loads(Path(p).read_text(encoding='utf-8'))

def gsc_overlap(db, audit_id):
    con=sqlite3.connect(db); con.row_factory=sqlite3.Row
    cols=[r['name'] for r in con.execute('PRAGMA table_info(gsc_query_data)')]
    if not cols: return {'queries_total':0,'cannibalization_queries':0,'top_issues':[]}
    qcol='query' if 'query' in cols else 'keyword'
    urlcol='url' if 'url' in cols else ('page' if 'page' in cols else 'page_url')
    poscol='position' if 'position' in cols else 'avg_position'
    rows=con.execute(f"SELECT {qcol} q,{urlcol} url,SUM(clicks) clicks,SUM(impressions) impressions,AVG({poscol}) position FROM gsc_query_data WHERE audit_id=? GROUP BY {qcol},{urlcol} HAVING impressions>0",(audit_id,)).fetchall()
    byq=defaultdict(list)
    for r in rows:
        q=(r['q'] or '').strip().lower()
        if q and r['url']: byq[q].append(dict(r))
    issues=[]
    for q,arr in byq.items():
        arr=[a for a in arr if a['impressions']>=5 or a['clicks']>0]
        if len(arr)<2: continue
        arr=sorted(arr,key=lambda x:(x['clicks'],x['impressions']), reverse=True)
        if arr[1]['impressions']>=10 or arr[1]['clicks']>0:
            issues.append({'query':q,'pages':len(arr),'clicks':sum(a['clicks'] for a in arr),'impressions':sum(a['impressions'] for a in arr),'urls':arr[:8]})
    issues.sort(key=lambda x:(x['clicks'],x['impressions'],x['pages']), reverse=True)
    return {'queries_total':len(byq),'cannibalization_queries':len(issues),'top_issues':issues[:60]}


def analyze_rankings(aa, domain, old_domain):
    issues=[]; old_obs=[]; dupe=[]; kw_entries=defaultdict(list)
    for r in aa.get('rankings',[]):
        kw=r.get('keyword','')
        kw_entries[kw.lower()].append(r)
        uniq=[]; seen=set()
        for d in r.get('daily_data',[]):
            u=d.get('google_ranking_url')
            if not u: continue
            if old_domain and old_domain in u: old_obs.append({'keyword':kw,'date':d.get('date'),'rank':d.get('google_ranking'),'url':u})
            key=(host(u), path(u))
            if key in seen: continue
            seen.add(key); uniq.append({'date':d.get('date'),'rank':d.get('google_ranking'),'url':u,'host':host(u),'path':path(u)})
        if len(uniq)>=2:
            new_paths={x['path'] for x in uniq if x['host']==domain.replace('www.','')}
            old_paths={x['path'] for x in uniq if old_domain and x['host']==old_domain.replace('www.','')}
            all_paths={x['path'] for x in uniq}
            issues.append({'keyword':kw,'topic':topic(kw),'best_rank':r.get('best_google_rank'),'current_url':r.get('google_url'),'urls':uniq,'true_same_domain':len(new_paths)>=2,'migration_only':bool(old_paths and new_paths and len(all_paths)==1)})
    for kw,rows in kw_entries.items():
        urls=sorted({r.get('google_url') for r in rows if r.get('google_url')})
        if len(rows)>1 and len(urls)>1: dupe.append({'keyword':kw,'entries':len(rows),'urls':urls,'topic':topic(kw)})
    def score(i):
        s=0
        if i['true_same_domain']: s+=1000
        if i['migration_only']: s-=500
        if i['topic']!='Other': s+=300
        br=i.get('best_rank') or 999
        s+=max(0,120-br)
        return s
    issues.sort(key=score, reverse=True)
    return issues, old_obs, dupe


def build_md(a, aa, crawl, gsc, issues, old_obs, dupe, outdir):
    topic_counts=Counter(i['topic'] for i in issues)
    true_counts=Counter(i['topic'] for i in issues if i['true_same_domain'])
    true_issues=[i for i in issues if i['true_same_domain']]
    migration=[i for i in issues if i['migration_only']]
    redirects_note='Not checked in this script run.'
    lines=[]
    lines += [f'# Keyword Cannibalization & Migration Clarity Report','',f'Client: {a.client_name}',f'Website reviewed: https://{a.domain}/']
    if a.old_domain: lines.append(f'Migration context: Old domain `{a.old_domain}` → new domain `{a.domain}`')
    prepared = datetime.now().strftime('%B %d, %Y').replace(' 0', ' ')
    lines += [f'Audit ID: {a.audit_id}',f'Prepared: {prepared}','', '## Executive Summary','', '**Summary:** Cannibalization is creating mixed keyword ownership across high-value topics. The report separates true same-domain conflicts from old-domain/reporting lag so the fix list stays accurate.','', 'The opportunity is to clarify which page owns each commercial keyword, then retarget supporting articles so they reinforce the owner page instead of competing with it.','', '## Data Sources Used','', f'- Agency Analytics keyword rankings: {len(aa.get("rankings",[]))} tracked keywords.', f'- Google Search Console: {gsc["queries_total"]:,} queries reviewed for page/query overlap.', f'- Full crawl: {len(crawl.get("pages",[])):,} pages from `{a.domain}`.', '', '## SW-2: Keyword Cannibalization Summary','', '**Summary:** Prioritize same-domain URL conflicts and GSC multi-URL queries. Old-domain rows should be normalized before being treated as content cannibalization.','', f'- Total AA tracked keywords reviewed: {len(aa.get("rankings",[]))}', f'- Keywords with URL swapping: {len(issues)}', f'- Likely same-domain conflicts: {len(true_issues)}', f'- Old-domain/reporting-lag cases: {len(migration)}', f'- Old-domain ranking observations: {len(old_obs)}', f'- GSC multi-URL queries: {gsc["cannibalization_queries"]}', f'- Duplicate AA keyword rows with different current URLs: {len(dupe)}', '', '### Topic Areas With the Most URL Swapping','']
    for t,n in topic_counts.most_common(12): lines.append(f'- **{t}:** {n} URL-swapping keywords; {true_counts.get(t,0)} likely same-domain conflicts.')
    lines += ['', '## Priority Conflict Groups','']
    by_topic=defaultdict(list)
    for i in issues: by_topic[i['topic']].append(i)
    for idx,(t,arr) in enumerate(sorted(by_topic.items(), key=lambda kv: len(kv[1]), reverse=True)[:10],1):
        lines += [f'### {idx}. {t}','', '**What is happening:** Multiple URLs are eligible for related queries in this topic area. Assign one owner page and retarget supporting content to narrower long-tail intent.','', '**AA ranking evidence:**']
        for ex in arr[:4]:
            ctype='Same-domain conflict' if ex['true_same_domain'] else ('Old-domain/reporting lag' if ex['migration_only'] else 'Mixed ownership / needs normalization')
            lines.append(f'- Keyword: **{ex["keyword"]}** — {ctype}; best rank {rank(ex.get("best_rank"))}')
            for u in ex['urls'][:4]: lines.append(f'  - {u["date"]}: {rank(u["rank"])} — {u["url"]} ({intent(u["url"])})')
        lines += ['', '**Recommended fix:** Pick the best service/procedure page as the owner, retarget blog/support/archive URLs away from the exact commercial phrase, and add consistent internal links back to the owner page.', '']
    lines += ['## GSC Multi-URL Query Evidence','', '**Summary:** These rows show where Google served impressions to more than one URL for the same query. This is strong evidence for page-ownership cleanup.','']
    for item in gsc['top_issues'][:25]:
        lines.append(f'### {item["query"]}')
        lines.append(f'- {item["pages"]} URLs, {item["impressions"]} impressions, {item["clicks"]} clicks')
        for u in item['urls'][:5]: lines.append(f'  - {u["url"]} — {u["impressions"]} impressions, {u["clicks"]} clicks, avg position {u["position"]:.1f}')
        lines.append('')
    lines += ['## Recommended Implementation Plan','', '1. Choose canonical owner pages for each commercial topic family.', '2. Retarget supporting content to narrower informational modifiers.', '3. Strengthen internal links from support pages to owner pages.', '4. Noindex/de-emphasize tag/category archives if they compete for service terms.', '5. Normalize old-domain observations to final new-domain URLs before final scoring.', '', '## Full Detail Retrieval Prompt','', f'**Type exactly:** `@[REDACTED_NAME] send me the full keyword cannibalization rows for {a.client_name} audit {a.audit_id}.`','']
    md=outdir/f'cannibalization-report-audit{a.audit_id}.md'
    md.write_text('\n'.join(lines), encoding='utf-8')
    summary={'audit_id':a.audit_id,'campaign_id':a.campaign_id,'aa_keywords':len(aa.get('rankings',[])),'url_swap_keywords':len(issues),'true_same_domain_conflicts':len(true_issues),'migration_or_reporting_lag_cases':len(migration),'old_domain_observations':len(old_obs),'gsc_multi_url_queries':gsc['cannibalization_queries'],'duplicate_keyword_conflicts':len(dupe),'topic_counts':dict(topic_counts),'true_topic_counts':dict(true_counts),'top_conflicts':issues[:50]}
    js=outdir/f'cannibalization-report-data-audit{a.audit_id}.json'
    js.write_text(json.dumps(summary,indent=2), encoding='utf-8')
    return md, js, summary


def make_docx(md_path, docx_path, summary):
    try:
        from docx import Document
        from docx.shared import Pt, RGBColor, Inches
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn
    except Exception as e:
        print('DOCX skipped:', e); return None

    def png_write(path, w, h, pixels):
        raw=bytearray()
        for y in range(h):
            raw.append(0)
            for r,g,b in pixels[y*w:(y+1)*w]: raw.extend([r,g,b])
        def chunk(t,d): return struct.pack('>I',len(d))+t+d+struct.pack('>I',zlib.crc32(t+d)&0xffffffff)
        path.write_bytes(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(bytes(raw),1))+chunk(b'IEND',b''))
    chart=docx_path.with_suffix('.summary-band.png')
    w,h=1400,360; pix=[]
    for y in range(h):
        for x in range(w):
            if y<230:
                r=25+random.randint(-5,5); g=78+int(35*x/w)+random.randint(-5,5); b=120+int(25*x/w)+random.randint(-5,5)
            else:
                r,g,b=246+random.randint(-3,3),249+random.randint(-3,3),252+random.randint(-3,3)
            pix.append((max(0,min(255,r)),max(0,min(255,g)),max(0,min(255,b))))
    png_write(chart,w,h,pix)

    doc=Document(); sec=doc.sections[0]; sec.top_margin=Inches(.6); sec.bottom_margin=Inches(.6); sec.left_margin=Inches(.65); sec.right_margin=Inches(.65)
    def shade(p, fill):
        shd=OxmlElement('w:shd'); shd.set(qn('w:fill'), fill); shd.set(qn('w:val'),'clear'); p.paragraph_format.element.get_or_add_pPr().append(shd)
    p=doc.add_paragraph(); p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    r=p.add_run('Keyword Cannibalization & Migration Clarity Report'); r.bold=True; r.font.size=Pt(20); r.font.color.rgb=RGBColor(31,78,121)
    doc.add_picture(str(chart), width=Inches(7.2))
    p=doc.add_paragraph(); shade(p,'EAF6EA'); p.add_run(f"Summary: {summary['url_swap_keywords']} keywords showed URL swapping; {summary['true_same_domain_conflicts']} likely same-domain conflicts; {summary['gsc_multi_url_queries']} GSC multi-URL queries.").bold=True
    # simple KPI table
    t=doc.add_table(rows=1, cols=4)
    vals=[('URL swapping',summary['url_swap_keywords']),('Same-domain',summary['true_same_domain_conflicts']),('Migration/reporting',summary['migration_or_reporting_lag_cases']),('GSC multi-URL',summary['gsc_multi_url_queries'])]
    for i,(lab,val) in enumerate(vals):
        c=t.cell(0,i); c.text=f'{val}\n{lab}'
    for line in md_path.read_text(encoding='utf-8').splitlines():
        if not line.strip(): continue
        if line.startswith('# '): doc.add_heading(line[2:],1)
        elif line.startswith('## '):
            p=doc.add_heading(line[3:],2); shade(p,'DDEBF7')
        elif line.startswith('### '):
            p=doc.add_heading(line[4:],3); shade(p,'EAF6EA')
        elif line.startswith('- '):
            p=doc.add_paragraph(line[2:].replace('**','').replace('`',''), style='List Bullet')
            if any(s in line.lower() for s in ['keyword:', 'recommended', 'urls', 'same-domain', 'migration']): shade(p,'EAF6EA')
        elif re.match(r'^\d+\. ', line): doc.add_paragraph(re.sub(r'^\d+\. ', '', line).replace('**',''), style='List Number')
        else:
            p=doc.add_paragraph(line.replace('**','').replace('`',''))
            if line.upper().startswith('**SUMMARY:**') or line.upper().startswith('SUMMARY:'): shade(p,'EAF6EA')
    doc.save(docx_path); return docx_path


def main():
    a=args(); outdir=Path(a.output_dir); outdir.mkdir(parents=True, exist_ok=True)
    aa=load_json(a.rankings); crawl=load_json(a.crawl); gsc=gsc_overlap(a.db,a.audit_id)
    issues, old_obs, dupe=analyze_rankings(aa, a.domain, a.old_domain)
    md, js, summary=build_md(a, aa, crawl, gsc, issues, old_obs, dupe, outdir)
    docx=None
    if a.polished_docx:
        docx=make_docx(md, outdir/f'cannibalization-report-audit{a.audit_id}.docx', summary)
    print(json.dumps({'tool':'cannibalization_side_report','audit_id':a.audit_id,'status':'ok','markdown':str(md),'json':str(js),'docx':str(docx) if docx else None,'summary':summary}, ensure_ascii=False))

if __name__=='__main__': main()
