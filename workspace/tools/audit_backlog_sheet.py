"""
Audit Backlog Sheet Generator -- Export non-priority recs to Google Sheet

Creates a structured Google Sheet with all recommendations NOT in the Phase 1 implementation doc.
Organized by page type with dedicated tabs for structural issues.

Usage:
    # Create new sheet:
    python tools/audit_backlog_sheet.py --audit-id 37 --url-filter "/practice-areas/" --title "[REDACTED_NAME] Law - Audit Backlog (April 6, 2026)"

    # Update an existing sheet in place (URL stays stable):
    python tools/audit_backlog_sheet.py --audit-id 37 --url-filter "/practice-areas/" --update-existing 1DnR5Gy1ek-TMXd-2RYnKpSgH9o_I0F_YLMUFBwivgYs --title "[REDACTED_NAME] Law - Audit Backlog (April 6, 2026)"

    --url-filter: Pages matching this pattern are EXCLUDED (they're in the implementation doc)
    --update-existing SHEET_ID: Update an existing Google Sheet in place instead of creating new
    --title: New title (also used for Drive rename when --update-existing is set)

Tabs:
    1. Summary -- Recs by page type, priority, category
    2. Location Pages -- /locations/, /cities/, /criminal-defense-attorney-*/, geo
    3. Blog Posts -- /blog/, /articles/, /news/, /how-to/, /what-is/
    4. Other Pages -- Everything else (homepage, about, resources, legal, etc.)
    5. Cannibalization -- URL cannibalization conflicts
    6. Redirects -- Redirect chains
    7. Orphan Pages -- Pages with no internal links
    8. Thin Content -- Low word count / high boilerplate pages

Each per-page row now includes Crawl ID, ABCD ID, QRG ID for full DB traceability.
"""

import sys
import sqlite3
import json
import argparse
import os
import requests

sys.stdout.reconfigure(encoding='utf-8')

DB_PATH = 'data/rankings.db'
DEFAULT_FOLDER = '1EdfwB2d3Q3ORrAazlO4fallty9RVoo4H'  # [REDACTED_NAME] SEO


# ============================================================
# OAuth + sheet API helpers
# ============================================================

def get_access_token():
    """Refresh and return Google OAuth access token."""
    with open('google-oauth-token.json', 'r') as f:
        token_data = json.load(f)
    resp = requests.post('[URL_REDACTED]', data={
        'client_id': token_data['client_id'],
        'client_secret': token_data['client_secret'],
        'refresh_token': token_data['refresh_token'],
        'grant_type': 'refresh_token'
    })
    if resp.status_code != 200:
        print(f"Token refresh failed: {resp.status_code} {resp.text[:200]}")
        sys.exit(1)
    return resp.json()['access_token']


def create_sheet(access_token, title, folder_id, tab_names):
    """Create a NEW Google Sheet with named tabs and move it to folder."""
    sheets = [{'properties': {'title': name}} for name in tab_names]
    resp = requests.post(
        '[URL_REDACTED]',
        headers={'Authorization': f'Bearer {access_token}', 'Content-Type': 'application/json'},
        json={'properties': {'title': title}, 'sheets': sheets}
    )
    if resp.status_code != 200:
        print(f"Sheet creation failed: {resp.status_code} {resp.text[:200]}")
        sys.exit(1)
    spreadsheet_id = resp.json()['spreadsheetId']
    requests.patch(
        f'[URL_REDACTED]',
        headers={'Authorization': f'Bearer {access_token}'}
    )
    return spreadsheet_id


def get_existing_sheet_tabs(access_token, spreadsheet_id):
    """Return list of existing tab names + their sheetIds."""
    resp = requests.get(
        f'[URL_REDACTED]',
        headers={'Authorization': f'Bearer {access_token}'}
    )
    if resp.status_code != 200:
        print(f"Get sheet failed: {resp.status_code} {resp.text[:200]}")
        sys.exit(1)
    sheets = resp.json().get('sheets', [])
    return [(s['properties']['title'], s['properties']['sheetId']) for s in sheets]


def ensure_tabs_exist(access_token, spreadsheet_id, tab_names):
    """Add any missing tabs to an existing sheet."""
    existing = {name for name, _ in get_existing_sheet_tabs(access_token, spreadsheet_id)}
    requests_to_add = []
    for name in tab_names:
        if name not in existing:
            requests_to_add.append({'addSheet': {'properties': {'title': name}}})
    if requests_to_add:
        resp = requests.post(
            f'[URL_REDACTED]',
            headers={'Authorization': f'Bearer {access_token}', 'Content-Type': 'application/json'},
            json={'requests': requests_to_add}
        )
        if resp.status_code != 200:
            print(f"Tab creation failed: {resp.status_code} {resp.text[:200]}")


def clear_tab(access_token, spreadsheet_id, tab_name):
    """Wipe a tab clean before re-writing."""
    range_name = f"'{tab_name}'!A:Z"
    resp = requests.post(
        f'[URL_REDACTED]',
        headers={'Authorization': f'Bearer {access_token}', 'Content-Type': 'application/json'},
        json={}
    )
    if resp.status_code != 200:
        print(f"  WARN: clear_tab {tab_name} returned {resp.status_code}")


def write_tab(access_token, spreadsheet_id, tab_name, rows):
    """Write rows to a tab. First row should already be headers."""
    if not rows:
        return
    for i in range(0, len(rows), 1000):
        chunk = rows[i:i+1000]
        range_end = f"'{tab_name}'!A{i+1}"
        resp = requests.post(
            f'[URL_REDACTED]',
            headers={'Authorization': f'Bearer {access_token}', 'Content-Type': 'application/json'},
            json={'values': chunk}
        )
        if resp.status_code != 200:
            print(f"  WARN: Write to {tab_name} failed at row {i}: {resp.status_code} {resp.text[:200]}")


def rename_sheet(access_token, spreadsheet_id, new_title):
    """Rename the spreadsheet via Drive API."""
    resp = requests.patch(
        f'[URL_REDACTED]',
        headers={'Authorization': f'Bearer {access_token}', 'Content-Type': 'application/json'},
        json={'name': new_title}
    )
    if resp.status_code not in (200, 204):
        print(f"  WARN: rename returned {resp.status_code}")


# ============================================================
# URL classification
# ============================================================

def classify_url(url):
    """Classify a URL into page type. [REDACTED_NAME] + GV-friendly heuristics."""
    url_lower = (url or '').lower()
    if not url_lower:
        return 'other'
    if any(p in url_lower for p in ['/blog/', '/articles/', '/news/', '/how-to-', '/what-is-', '/california-penal-code', '/california-vehicle-code']):
        return 'blog'
    # [REDACTED_NAME] uses /criminal-defense-attorney-{city}/ format
    if any(p in url_lower for p in ['/location', '/cities/', '/areas-served/', '/service-area', '/criminal-defense-attorney-', '/lawyer-', '/attorney-']):
        # but ONLY if it's not the general practice area page
        if '/practice-areas/' not in url_lower:
            return 'location'
    return 'other'


# ============================================================
# DB ID cross-references (looks up crawl_pages, abcd_scores, qrg_scores per URL)
# ============================================================

class DBIDLookup:
    """Pre-load DB IDs for fast per-URL lookup. Tries audit_id as int and str."""
    def __init__(self, conn, audit_id):
        self.crawl = {}
        self.abcd = {}
        self.qrg = {}
        for aid in (audit_id, str(audit_id)):
            try:
                for r in conn.execute("SELECT id, url FROM crawl_pages WHERE audit_id=?", (aid,)).fetchall():
                    if r[1] and r[1] not in self.crawl:
                        self.crawl[r[1].rstrip('/').lower()] = r[0]
            except Exception:
                pass
        try:
            for r in conn.execute("SELECT id, url FROM abcd_scores WHERE audit_id=?", (audit_id,)).fetchall():
                if r[1] and r[1] not in self.abcd:
                    self.abcd[r[1].rstrip('/').lower()] = r[0]
        except Exception:
            pass
        try:
            for r in conn.execute("SELECT id, url FROM qrg_scores WHERE audit_id=?", (audit_id,)).fetchall():
                if r[1] and r[1] not in self.qrg:
                    self.qrg[r[1].rstrip('/').lower()] = r[0]
        except Exception:
            pass

    def get(self, url):
        if not url:
            return ('', '', '')
        key = url.rstrip('/').lower()
        return (self.crawl.get(key, ''), self.abcd.get(key, ''), self.qrg.get(key, ''))


# ============================================================
# Tab builders
# ============================================================

def build_summary_rows(conn, audit_id, url_filter):
    rows = [['Category', 'Count', 'Description']]

    # By page type
    rows.append(['', '', ''])
    rows.append(['PAGE TYPE BREAKDOWN', '', ''])
    type_counts = {}
    recs = conn.execute(
        "SELECT page_url FROM recommendations WHERE audit_id=? AND status='pending'",
        (audit_id,)
    ).fetchall()
    for r in recs:
        url = r[0] or ''
        if url_filter and url_filter in url:
            continue
        ptype = classify_url(url)
        type_counts[ptype] = type_counts.get(ptype, 0) + 1
    for ptype, count in sorted(type_counts.items(), key=lambda x: -x[1]):
        rows.append([ptype.title(), str(count), f'Pending recommendations for {ptype} pages'])

    # By priority
    rows.append(['', '', ''])
    rows.append(['PRIORITY BREAKDOWN', '', ''])
    priorities = conn.execute("""
        SELECT priority, COUNT(*) FROM recommendations
        WHERE audit_id=? AND status='pending' AND (page_url NOT LIKE ? OR page_url IS NULL)
        GROUP BY priority ORDER BY COUNT(*) DESC
    """, (audit_id, f'%{url_filter}%' if url_filter else '%NOMATCH%')).fetchall()
    for p in priorities:
        rows.append([p[0] or 'unset', str(p[1]), ''])

    # By category
    rows.append(['', '', ''])
    rows.append(['CATEGORY BREAKDOWN', '', ''])
    categories = conn.execute("""
        SELECT category, COUNT(*) FROM recommendations
        WHERE audit_id=? AND status='pending' AND (page_url NOT LIKE ? OR page_url IS NULL)
        GROUP BY category ORDER BY COUNT(*) DESC
    """, (audit_id, f'%{url_filter}%' if url_filter else '%NOMATCH%')).fetchall()
    for c in categories:
        rows.append([c[0] or 'unset', str(c[1]), ''])

    # Structural issues
    rows.append(['', '', ''])
    rows.append(['STRUCTURAL ISSUES', '', ''])
    for table, label in [('url_cannibalization', 'Cannibalization conflicts'),
                          ('redirect_chains', 'Redirect chains'),
                          ('orphan_pages', 'Orphan pages'),
                          ('thin_content', 'Thin content pages')]:
        try:
            count = conn.execute(f"SELECT COUNT(*) FROM {table} WHERE audit_id=?", (audit_id,)).fetchone()[0]
            rows.append([label, str(count), ''])
        except Exception:
            pass

    return rows


def get_recs_for_type(conn, audit_id, url_filter, page_type, dbids):
    """Per-page recommendations with DB ID cross-refs."""
    headers = ['Rec ID', 'Priority', 'Page URL', 'Category', 'Task Title', 'Details/Action',
               'Source Tool', 'Status', 'Crawl ID', 'ABCD ID', 'QRG ID']
    rows = [headers]

    recs = conn.execute("""
        SELECT id, priority, page_url, category, title, details, source_tool, status
        FROM recommendations WHERE audit_id=? AND status='pending'
        ORDER BY
            CASE priority WHEN 'emergency' THEN 1 WHEN 'critical' THEN 2 WHEN 'high' THEN 3 WHEN 'medium' THEN 4 ELSE 5 END,
            page_url, category
    """, (audit_id,)).fetchall()

    for r in recs:
        url = r[2] or ''
        if url_filter and url_filter in url:
            continue
        if classify_url(url) != page_type:
            continue
        crawl_id, abcd_id, qrg_id = dbids.get(url)
        rows.append([
            str(r[0]),
            r[1] or 'medium',
            url,
            r[3] or '',
            (r[4] or '')[:200],
            (r[5] or '')[:500],
            r[6] or '',
            r[7] or 'pending',
            str(crawl_id) if crawl_id != '' else '',
            str(abcd_id) if abcd_id != '' else '',
            str(qrg_id) if qrg_id != '' else '',
        ])

    return rows


def get_cannibalization_rows(conn, audit_id):
    headers = ['Query', 'URL Count', 'URLs', 'Severity', 'Best Position', 'Recommendation', 'Cannibalization ID']
    rows = [headers]
    try:
        data = conn.execute("""
            SELECT id, query, url_count, urls, severity, best_position
            FROM url_cannibalization WHERE audit_id=?
            ORDER BY url_count DESC
        """, (audit_id,)).fetchall()
    except Exception as e:
        print(f"  WARN cannibalization query failed: {e}")
        return rows
    for r in data:
        rows.append([
            r[1] or '',
            str(r[2] or ''),
            r[3] or '',
            r[4] or '',
            str(r[5] or ''),
            'See doc for fix priority',
            str(r[0])
        ])
    return rows


def get_redirects_rows(conn, audit_id):
    headers = ['Source URL', 'Final URL', 'Hops', 'Severity', 'Recommendation', 'Redirect ID']
    rows = [headers]
    try:
        data = conn.execute("""
            SELECT id, source_url, final_url, hop_count, severity
            FROM redirect_chains WHERE audit_id=?
            ORDER BY hop_count DESC
        """, (audit_id,)).fetchall()
    except Exception as e:
        print(f"  WARN redirect query failed: {e}")
        return rows
    for r in data:
        hops = r[3] or 1
        rec = 'Multi-hop chain - flatten to single redirect' if hops > 1 else 'OK'
        rows.append([r[1] or '', r[2] or '', str(hops), r[4] or '', rec, str(r[0])])
    return rows


def get_orphan_rows(conn, audit_id, dbids):
    headers = ['URL', 'Internal Links In', 'Recommendation', 'Crawl ID']
    rows = [headers]
    try:
        # Use internal_link_depth table since orphan_pages may not exist
        data = conn.execute("""
            SELECT url, internal_links_in
            FROM internal_link_depth
            WHERE audit_id=? AND (is_orphan=1 OR internal_links_in=0)
            ORDER BY internal_links_in ASC
        """, (audit_id,)).fetchall()
    except Exception as e:
        print(f"  WARN orphan query failed: {e}")
        return rows
    for r in data:
        url = r[0] or ''
        crawl_id, _, _ = dbids.get(url)
        rows.append([
            url,
            str(r[1] or 0),
            'Add 3-5 contextual inbound links from related pages',
            str(crawl_id) if crawl_id != '' else ''
        ])
    return rows


def get_thin_content_rows(conn, audit_id, dbids):
    headers = ['URL', 'Word Count', 'Recommendation', 'Crawl ID', 'ABCD ID']
    rows = [headers]
    try:
        # Try thin_content table first
        data = conn.execute("""
            SELECT url, word_count, recommendation
            FROM thin_content WHERE audit_id=?
        """, (audit_id,)).fetchall()
    except Exception:
        # Fall back to crawl_pages with low word count
        try:
            data = conn.execute("""
                SELECT url, word_count, 'Expand to 800+ words' as recommendation
                FROM crawl_pages
                WHERE audit_id=? AND word_count < 300 AND word_count IS NOT NULL
                ORDER BY word_count ASC
            """, (str(audit_id),)).fetchall()
        except Exception as e:
            print(f"  WARN thin content fallback failed: {e}")
            return rows
    for r in data:
        url = r[0] or ''
        crawl_id, abcd_id, _ = dbids.get(url)
        rows.append([
            url,
            str(r[1] or 0),
            r[2] or 'Expand content to 800+ words',
            str(crawl_id) if crawl_id != '' else '',
            str(abcd_id) if abcd_id != '' else ''
        ])
    return rows


# ============================================================
# Main
# ============================================================

def main():
    parser = argparse.ArgumentParser(description='Generate audit backlog Google Sheet')
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--url-filter', help='URL pattern to EXCLUDE (these are in the implementation doc)')
    parser.add_argument('--title', required=True, help='Google Sheet title')
    parser.add_argument('--folder', default=DEFAULT_FOLDER, help='Drive folder ID (only used when creating new sheet)')
    parser.add_argument('--update-existing', help='Spreadsheet ID to update IN PLACE instead of creating new')
    parser.add_argument('--db', default=DB_PATH)

    args = parser.parse_args()

    conn = sqlite3.connect(args.db)
    access_token = get_access_token()

    tab_names = ['Summary', 'Location Pages', 'Blog Posts', 'Other Pages',
                 'Cannibalization', 'Redirects', 'Orphan Pages', 'Thin Content']

    if args.update_existing:
        spreadsheet_id = args.update_existing
        print(f"Updating existing sheet in place: {spreadsheet_id}")
        ensure_tabs_exist(access_token, spreadsheet_id, tab_names)
        for name in tab_names:
            clear_tab(access_token, spreadsheet_id, name)
        rename_sheet(access_token, spreadsheet_id, args.title)
    else:
        print(f"Creating new Google Sheet: {args.title}")
        spreadsheet_id = create_sheet(access_token, args.title, args.folder, tab_names)
    print(f"Sheet: [URL_REDACTED]")

    # Pre-build DB ID lookup for performance
    print("  Building DB ID lookup...")
    dbids = DBIDLookup(conn, args.audit_id)
    print(f"    {len(dbids.crawl)} crawl_pages | {len(dbids.abcd)} abcd | {len(dbids.qrg)} qrg")

    # Summary
    print("  Writing Summary...")
    write_tab(access_token, spreadsheet_id, 'Summary', build_summary_rows(conn, args.audit_id, args.url_filter))

    # Per-page tabs
    for tab, ptype in [('Location Pages', 'location'), ('Blog Posts', 'blog'), ('Other Pages', 'other')]:
        print(f"  Writing {tab}...")
        rows = get_recs_for_type(conn, args.audit_id, args.url_filter, ptype, dbids)
        write_tab(access_token, spreadsheet_id, tab, rows)
        print(f"    {len(rows)-1} rows")

    # Structural tabs
    print("  Writing Cannibalization...")
    rows = get_cannibalization_rows(conn, args.audit_id)
    write_tab(access_token, spreadsheet_id, 'Cannibalization', rows)
    print(f"    {len(rows)-1} rows")

    print("  Writing Redirects...")
    rows = get_redirects_rows(conn, args.audit_id)
    write_tab(access_token, spreadsheet_id, 'Redirects', rows)
    print(f"    {len(rows)-1} rows")

    print("  Writing Orphan Pages...")
    rows = get_orphan_rows(conn, args.audit_id, dbids)
    write_tab(access_token, spreadsheet_id, 'Orphan Pages', rows)
    print(f"    {len(rows)-1} rows")

    print("  Writing Thin Content...")
    rows = get_thin_content_rows(conn, args.audit_id, dbids)
    write_tab(access_token, spreadsheet_id, 'Thin Content', rows)
    print(f"    {len(rows)-1} rows")

    conn.close()
    url = f"[URL_REDACTED]"
    print(f"\nDone! Sheet: {url}")
    return url


if __name__ == '__main__':
    main()
