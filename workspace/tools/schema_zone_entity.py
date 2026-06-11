#!/usr/bin/env python3
"""
Schema.zone Entity Analysis — CLI tool for SEO entity gap analysis.

Usage:
  Single page:     python tools/schema_zone_entity.py --target URL
  Competitive:     python tools/schema_zone_entity.py --target URL --competitors URL1 URL2 URL3 URL4
  
Credits: 1 per URL analyzed. Single = 1 credit. Competitive with 4 = 5 credits.

Output: JSON to stdout. Also saves to --output path if specified.

Requirements: curl_cffi (pip install curl_cffi)
"""

import argparse
import json
import sys

sys.stdout.reconfigure(encoding='utf-8')
import re
from pathlib import Path
from html.parser import HTMLParser

try:
    from curl_cffi import requests as cffi_requests
except ImportError:
    print("ERROR: curl_cffi required. Install with: python -m pip install curl_cffi", file=sys.stderr)
    sys.exit(1)

# Schema.zone API endpoints
BASE_URL = "[URL_REDACTED]"
LOGIN_URL = f"{BASE_URL}/wp-login.php"
LOGIN_PAGE = f"{BASE_URL}/login/"
SINGLE_URL = f"{BASE_URL}/entities/analyzeSingleUrl.php"
COMPETITIVE_URL = f"{BASE_URL}/entities/analyze.php"
VALIDATE_URL = f"{BASE_URL}/entities/validateUrl.php"


def load_credentials():
    """Load schema.zone credentials from .credentials file."""
    cred_path = Path(__file__).parent.parent / ".credentials"
    user = password = None
    with open(cred_path, "r") as f:
        for line in f:
            line = line.strip()
            if line.startswith("SCHEMA_ZONE_USER="):
                user = line.split("=", 1)[1]
            elif line.startswith("SCHEMA_ZONE_PASS="):
                password = line.split("=", 1)[1]
    if not user or not password:
        print("ERROR: Schema.zone credentials not found in .credentials", file=sys.stderr)
        sys.exit(1)
    return user, password


def login(session, user, password):
    """Login to schema.zone via WordPress. Uses curl_cffi Chrome impersonation to bypass WAF."""
    # Get login page first (sets cookies)
    session.get(LOGIN_PAGE)
    
    # POST login
    resp = session.post(LOGIN_URL, data={
        "log": user,
        "pwd": password,
        "wp-submit": "Log In",
        "redirect_to": f"{BASE_URL}/account/",
        "testcookie": "1"
    }, allow_redirects=True)
    
    has_auth = any("wordpress_logged_in" in k for k in session.cookies.get_dict())
    if not has_auth:
        print(f"ERROR: Login failed (status {resp.status_code})", file=sys.stderr)
        sys.exit(1)
    
    print(f"✓ Logged in as {user}", file=sys.stderr)


def validate_url(session, url):
    """Validate a URL returns 200 via schema.zone's validator."""
    resp = session.post(VALIDATE_URL, data={"url": url})
    try:
        data = resp.json()
        code = str(data.get("httpCode", ""))
        if code != "200":
            print(f"⚠ Validation failed: {url} → {code}", file=sys.stderr)
            return False
        return True
    except Exception as e:
        print(f"⚠ Validation error: {url} → {e}", file=sys.stderr)
        return False


class EntityTableParser(HTMLParser):
    """Parse schema.zone HTML entity tables into structured data."""
    
    def __init__(self):
        super().__init__()
        self.rows = []
        self.current_row = []
        self.current_cell = ""
        self.in_td = False
        self.in_tbody = False
        self.headers = []
        self.in_th = False
        self.in_thead = False
    
    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.current_row = []
            self.current_cell = ""
        elif tag == "td":
            self.in_td = True
            self.current_cell = ""
        elif tag == "th":
            self.in_th = True
            self.current_cell = ""
    
    def handle_endtag(self, tag):
        if tag == "td":
            self.in_td = False
            self.current_row.append(self.current_cell.strip())
        elif tag == "th":
            self.in_th = False
            self.current_row.append(self.current_cell.strip())
        elif tag == "tr":
            if self.current_row:
                self.rows.append(self.current_row)
    
    def handle_data(self, data):
        if self.in_td:
            self.current_cell += data
        elif self.in_th:
            self.current_cell += data


def parse_single_table(html):
    """Parse single-page entity analysis HTML into list of entity dicts."""
    if not html:
        return []
    
    parser = EntityTableParser()
    parser.feed(html)
    
    entities = []
    for row in parser.rows:
        if len(row) >= 4:
            entity = {"entity": row[0]}
            # Count
            try:
                entity["count"] = int(row[1])
            except (ValueError, IndexError):
                entity["count"] = row[1] if len(row) > 1 else ""
            # Type
            entity["type"] = row[2] if len(row) > 2 else ""
            # Relevance
            rel = row[3] if len(row) > 3 else ""
            entity["relevance"] = rel
            if "%" in rel:
                try:
                    entity["relevance_pct"] = float(rel.replace("%", ""))
                except ValueError:
                    pass
            # Related words
            entity["related_words"] = row[4] if len(row) > 4 else ""
            entities.append(entity)
    
    return entities


def parse_distribution_html(html):
    """Parse competitive entity distribution HTML table."""
    if not html:
        return []
    
    parser = EntityTableParser()
    parser.feed(html)
    
    entities = []
    for row in parser.rows:
        if len(row) >= 2:
            entity = {"entity": row[0]}
            # Remaining columns are T, 1, 2, 3, 4 (target + competitor counts)
            for i, val in enumerate(row[1:]):
                col_name = "target" if i == 0 else f"competitor_{i}"
                v = val.strip()
                if v == "-" or v == "":
                    entity[col_name] = 0
                elif v == "ERROR" or v == "X":
                    entity[col_name] = v
                else:
                    try:
                        entity[col_name] = int(v)
                    except ValueError:
                        try:
                            entity[col_name] = float(v)
                        except ValueError:
                            entity[col_name] = v
            entities.append(entity)
    
    return entities


def parse_corpus_html(html):
    """Parse corpus entities table (found in 2+ documents)."""
    if not html:
        return []
    
    parser = EntityTableParser()
    parser.feed(html)
    
    entities = []
    for row in parser.rows:
        if len(row) >= 4:
            entity = {
                "entity": row[0],
                "avg_count": float(row[1]) if row[1] else 0,
                "max_count": float(row[2]) if row[2] else 0,
                "target_delta": float(row[3]) if row[3] else 0,
                "related_words": row[4] if len(row) > 4 else ""
            }
            entities.append(entity)
    
    return entities


def analyze_single(session, target_url):
    """Run single page entity analysis."""
    print(f"→ Analyzing: {target_url}", file=sys.stderr)
    
    resp = session.post(SINGLE_URL, data={"targetUrl": target_url})
    
    try:
        data = resp.json()
    except Exception:
        print(f"ERROR: Non-JSON response ({resp.status_code}): {resp.text[:300]}", file=sys.stderr)
        return None
    
    if "errors" in data:
        print(f"ERROR from API: {data['errors']}", file=sys.stderr)
        return None
    
    entities = parse_single_table(data.get("entityTable", ""))
    
    return {
        "type": "single_page_entity_analysis",
        "target_url": target_url,
        "credits_remaining": data.get("credits"),
        "entity_count": len(entities),
        "entities": entities
    }


def analyze_competitive(session, target_url, competitor_urls):
    """Run competitive entity analysis."""
    all_urls = [target_url] + competitor_urls
    print(f"→ Validating {len(all_urls)} URLs...", file=sys.stderr)
    
    failed = []
    for url in all_urls:
        if not validate_url(session, url):
            failed.append(url)
    
    if failed:
        print(f"ERROR: These URLs failed validation: {failed}", file=sys.stderr)
        print("Proceeding anyway — schema.zone may still analyze accessible pages.", file=sys.stderr)
    
    print(f"→ Competitive analysis: {target_url} vs {len(competitor_urls)} competitors", file=sys.stderr)
    
    resp = session.post(COMPETITIVE_URL, data={
        "targetUrl": target_url,
        "corpusUrls": json.dumps(competitor_urls)
    })
    
    try:
        data = resp.json()
    except Exception:
        print(f"ERROR: Non-JSON response ({resp.status_code}): {resp.text[:300]}", file=sys.stderr)
        return None
    
    if "errors" in data:
        print(f"ERROR from API: {data['errors']}", file=sys.stderr)
        return None
    
    distribution = parse_distribution_html(data.get("entityDistributionTable", ""))
    corpus = parse_corpus_html(data.get("corpusTable", ""))
    
    return {
        "type": "competitive_entity_analysis",
        "target_url": target_url,
        "competitor_urls": competitor_urls,
        "credits_remaining": data.get("credits"),
        "distribution_count": len(distribution),
        "corpus_count": len(corpus),
        "entity_distribution": distribution,
        "corpus_entities": corpus,
        "chart_data": data.get("chartData")
    }


def main():
    parser = argparse.ArgumentParser(description="Schema.zone Entity Analysis CLI")
    parser.add_argument("--target", required=True, help="Target URL to analyze")
    parser.add_argument("--competitors", nargs="*", help="Competitor URLs (up to 4 recommended)")
    parser.add_argument("--output", "-o", help="Save JSON output to file")
    parser.add_argument("--validate-only", action="store_true", help="Only validate URLs, don't analyze")
    
    args = parser.parse_args()
    
    user, password = load_credentials()
    session = cffi_requests.Session(impersonate="chrome")
    login(session, user, password)
    
    if args.validate_only:
        ok = validate_url(session, args.target)
        result = {"url": args.target, "valid": ok}
        print(json.dumps(result))
        return
    
    if args.competitors:
        result = analyze_competitive(session, args.target, args.competitors)
    else:
        result = analyze_single(session, args.target)
    
    if result is None:
        sys.exit(1)
    
    output = json.dumps(result, indent=2, ensure_ascii=False)
    print(output)
    
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(output)
        print(f"\n✓ Saved to {args.output}", file=sys.stderr)
    
    # Summary
    creds = result.get("credits_remaining", "?")
    if result["type"] == "single_page_entity_analysis":
        print(f"\n✓ {result['entity_count']} entities found. Credits: {creds}", file=sys.stderr)
    else:
        print(f"\n✓ Distribution: {result['distribution_count']} entities. Corpus: {result['corpus_count']}. Credits: {creds}", file=sys.stderr)


if __name__ == "__main__":
    main()
