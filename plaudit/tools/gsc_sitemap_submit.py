#!/usr/bin/env python3
"""
GSC Sitemap Submit/List Tool — Submit and manage sitemaps via Google Search Console API

Features:
  submit          Submit sitemaps for one property (auto-discovers from sitemap_index.xml)
  submit-all      Submit sitemaps for ALL properties under an account
  list            List current sitemaps for a property
  properties      List all properties accessible by an account

Usage Examples:
  # Submit all sitemaps for one property (auto-discovers from sitemap_index.xml)
  python tools/gsc_sitemap_submit.py submit --account abc-ladezign --property "https://www.[REDACTED_NAME]company.com/"
  
  # Submit a specific sitemap URL
  python tools/gsc_sitemap_submit.py submit --account abc-ladezign --property "https://www.[REDACTED_NAME]company.com/" --sitemap "https://www.[REDACTED_NAME]company.com/post-sitemap.xml"
  
  # List current sitemaps for a property
  python tools/gsc_sitemap_submit.py list --account abc-ladezign --property "https://www.[REDACTED_NAME]company.com/"
  
  # List all properties accessible by an account
  python tools/gsc_sitemap_submit.py properties --account abc-ladezign
  
  # Submit sitemaps for ALL properties under an account (be careful!)
  python tools/gsc_sitemap_submit.py submit-all --account abc-ladezign

Auth: 
  - Uses existing OAuth tokens from secrets/ folder (e.g. abc-ladezign.json)
  - Imports get_access_token() from tools/url_inspection.py (no duplicate auth logic)
  - REQUIRES 'webmasters' scope (not webmasters.readonly) for submissions
  
Error Handling:
  - 204/200: Success/already exists
  - 403: Permission denied (check scopes)
  - 404: Property not found
  - Firewall blocks: Auto-retries with SOAX proxy
  - Graceful sitemap fetch failures (tries www/non-www variants)

Rate Limits: 
  - No specific limits documented for sitemap submission API
  - Tool includes 0.5s delays between submissions
  - Token refresh every 50 properties for long runs
"""

import argparse, json, os, sys, time
import urllib.request, urllib.parse, urllib.error
import xml.etree.ElementTree as ET
import requests
from datetime import datetime
from pathlib import Path
import urllib3

# Disable SSL warnings for Windows cert issues
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# Import auth function from existing tool
sys.path.append(str(Path(__file__).parent))
from url_inspection import get_access_token

sys.stdout.reconfigure(encoding='utf-8')

WORKSPACE = Path(__file__).resolve().parent.parent
SECRETS = [REDACTED]

# SOAX proxy for firewall-blocked sites
SOAX_PROXY = "http://package-255977-sessionid-DFTZqieJqn3xmdox-sessionlength-300:[EMAIL_REDACTED]:5000"

def check_account_scopes(account_name):
    """Check if account has the required webmasters scope for sitemap submission"""
    token_file = SECRETS / f'{account_name}.json'
    if not token_file.exists():
        return
    
    try:
        with open(token_file) as f:
            tokens = json.load(f)
        
        scopes = tokens.get('scopes', [])
        has_write_scope = any('webmasters' in scope and 'readonly' not in scope for scope in scopes)
        
        if not has_write_scope:
            print('[WARN]  WARNING: Account may not have write permissions for sitemap submission.')
            print('   Current scopes:', ', '.join(scopes))
            print('   Required scope: [URL_REDACTED]')
            print('   To fix: Re-run google_oauth_login.py with webmasters scope')
            print()
            
    except Exception:
        # If we can't read the file, just continue
        pass

def fetch_sitemap_with_fallback(property_url, use_proxy=False):
    """
    Fetch sitemap_index.xml or sitemap.xml from property URL.
    Try multiple common locations and handle firewall blocks.
    """
    sitemap_urls = [
        f"{property_url.rstrip('/')}/sitemap_index.xml",
        f"{property_url.rstrip('/')}/sitemap.xml",
        f"{property_url.rstrip('/')}/wp-sitemap.xml"
    ]
    
    # Try www variant if not already www
    if not property_url.startswith('https://www.'):
        www_url = property_url.replace('https://', 'https://www.')
        sitemap_urls.extend([
            f"{www_url.rstrip('/')}/sitemap_index.xml",
            f"{www_url.rstrip('/')}/sitemap.xml",
            f"{www_url.rstrip('/')}/wp-sitemap.xml"
        ])
    
    # Try non-www variant if currently www
    if property_url.startswith('https://www.'):
        non_www_url = property_url.replace('https://www.', 'https://')
        sitemap_urls.extend([
            f"{non_www_url.rstrip('/')}/sitemap_index.xml",
            f"{non_www_url.rstrip('/')}/sitemap.xml",
            f"{non_www_url.rstrip('/')}/wp-sitemap.xml"
        ])
    
    proxies = {'http': SOAX_PROXY, 'https': SOAX_PROXY} if use_proxy else None
    
    for sitemap_url in sitemap_urls:
        try:
            print(f'  Trying {sitemap_url}...', end=' ', flush=True)
            
            response = requests.get(
                sitemap_url, 
                timeout=30, 
                verify=False,  # Windows cert issues
                proxies=proxies,
                headers={'User-Agent': 'Mozilla/5.0 (compatible; [REDACTED_NAME]-GSC/1.0)'}
            )
            
            if response.status_code == 200:
                print('[OK] Found')
                return sitemap_url, response.content
            elif response.status_code == 403:
                print('[LOCK] Blocked (403)')
                if not use_proxy:
                    print(f'  Retrying with proxy...')
                    return fetch_sitemap_with_fallback(property_url, use_proxy=True)
            else:
                print(f'[FAIL] {response.status_code}')
                
        except requests.exceptions.RequestException as e:
            print(f'[FAIL] Error: {e}')
            continue
    
    print(f'  [FAIL] No sitemap found for {property_url}')
    return None, None

def parse_sitemap_urls(sitemap_content):
    """
    Parse XML sitemap content and extract all sitemap URLs.
    Handles both sitemap index files and regular sitemaps.
    """
    try:
        root = ET.fromstring(sitemap_content)
        urls = []
        
        # Handle sitemap index (contains references to other sitemaps)
        for elem in root.findall('.//{[URL_REDACTED]'):
            loc = elem.find('{[URL_REDACTED]')
            if loc is not None:
                urls.append(loc.text.strip())
        
        # Handle regular sitemap (contains page URLs)
        for elem in root.findall('.//{[URL_REDACTED]'):
            loc = elem.find('{[URL_REDACTED]')
            if loc is not None:
                # This is a page URL, not a sitemap URL - skip for our purposes
                pass
        
        return urls
        
    except ET.ParseError as e:
        print(f'  [FAIL] XML parse error: {e}')
        return []

def submit_sitemap(access_token, site_url, sitemap_url):
    """
    Submit a single sitemap to GSC API.
    
    API: PUT [URL_REDACTED]
    Returns: 204 on success, 200 on already exists
    """
    # URL encode both site and sitemap URLs
    encoded_site = urllib.parse.quote(site_url, safe='')
    encoded_sitemap = urllib.parse.quote(sitemap_url, safe='')
    
    api_url = f'[URL_REDACTED]'
    
    req = urllib.request.Request(api_url, method='PUT', headers={
        'Authorization': f'Bearer {access_token}',
        'Content-Type': 'application/json'
    })
    
    try:
        resp = urllib.request.urlopen(req, timeout=30)
        return resp.getcode(), 'Success'
        
    except urllib.error.HTTPError as e:
        error_body = e.read().decode('utf-8', errors='ignore')
        
        # Check for insufficient scope error and provide helpful message
        if e.code == 403 and 'ACCESS_TOKEN_SCOPE_INSUFFICIENT' in error_body:
            return e.code, 'INSUFFICIENT_SCOPE: Need webmasters scope (not webmasters.readonly)'
        
        return e.code, error_body
        
    except Exception as e:
        return 0, str(e)

def list_sitemaps(access_token, site_url):
    """
    List sitemaps for a property.
    
    API: GET [URL_REDACTED]
    """
    encoded_site = urllib.parse.quote(site_url, safe='')
    api_url = f'[URL_REDACTED]'
    
    req = urllib.request.Request(api_url, headers={
        'Authorization': f'Bearer {access_token}'
    })
    
    try:
        resp = urllib.request.urlopen(req, timeout=30)
        data = json.loads(resp.read())
        return data.get('sitemap', [])
        
    except urllib.error.HTTPError as e:
        error_body = e.read().decode('utf-8', errors='ignore')
        print(f'  [FAIL] API error {e.code}: {error_body}')
        return []
        
    except Exception as e:
        print(f'  [FAIL] Request failed: {e}')
        return []

def list_properties(access_token):
    """
    List all properties accessible by the account.
    
    API: GET [URL_REDACTED]
    """
    api_url = '[URL_REDACTED]'
    
    req = urllib.request.Request(api_url, headers={
        'Authorization': f'Bearer {access_token}'
    })
    
    try:
        resp = urllib.request.urlopen(req, timeout=30)
        data = json.loads(resp.read())
        return data.get('siteEntry', [])
        
    except urllib.error.HTTPError as e:
        error_body = e.read().decode('utf-8', errors='ignore')
        print(f'[FAIL] API error {e.code}: {error_body}')
        return []
        
    except Exception as e:
        print(f'[FAIL] Request failed: {e}')
        return []

def cmd_submit(args):
    """Submit sitemaps for one property (auto-discover or specific sitemap)"""
    print(f'GSC SITEMAP SUBMIT: {args.property}')
    print(f'Account: {args.account}')
    print(f'Time: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}')
    print()
    
    # Check if account has write scopes
    check_account_scopes(args.account)
    
    # Get access token
    access_token = get_access_token(args.account)
    if not access_token:
        return
    
    sitemaps_to_submit = []
    
    if args.sitemap:
        # Submit specific sitemap
        print(f'Submitting specific sitemap: {args.sitemap}')
        sitemaps_to_submit = [args.sitemap]
    else:
        # Auto-discover from sitemap_index.xml
        print(f'Auto-discovering sitemaps from sitemap_index.xml...')
        
        sitemap_url, sitemap_content = fetch_sitemap_with_fallback(args.property)
        if not sitemap_content:
            print('[FAIL] Could not fetch sitemap index')
            return
        
        # Parse sitemap index for sub-sitemaps
        sub_sitemaps = parse_sitemap_urls(sitemap_content)
        
        # Include the main sitemap index itself
        sitemaps_to_submit.append(sitemap_url)
        sitemaps_to_submit.extend(sub_sitemaps)
        
        print(f'Found {len(sitemaps_to_submit)} sitemaps to submit')
        for sitemap in sitemaps_to_submit:
            print(f'  - {sitemap}')
        print()
    
    if not sitemaps_to_submit:
        print('[FAIL] No sitemaps to submit')
        return
    
    # Submit each sitemap
    results = {'submitted': 0, 'already_exists': 0, 'failed': 0, 'errors': []}
    
    for i, sitemap in enumerate(sitemaps_to_submit):
        print(f'[{i+1}/{len(sitemaps_to_submit)}] Submitting {sitemap}...', end=' ', flush=True)
        
        status_code, response = submit_sitemap(access_token, args.property, sitemap)
        
        if status_code == 204:
            print('[OK] Submitted')
            results['submitted'] += 1
        elif status_code == 200:
            print('[OK] Already exists')
            results['already_exists'] += 1
        elif status_code == 404:
            print('[FAIL] Property not found')
            results['failed'] += 1
            results['errors'].append(f'{sitemap}: Property not found')
        elif status_code == 403:
            print('[FAIL] No access')
            results['failed'] += 1
            results['errors'].append(f'{sitemap}: Permission denied')
        else:
            print(f'[FAIL] Error {status_code}')
            results['failed'] += 1
            results['errors'].append(f'{sitemap}: {status_code} - {response}')
        
        # Brief delay to avoid hitting rate limits
        time.sleep(0.5)
    
    # Summary
    print()
    print(f'SUBMISSION SUMMARY:')
    print(f'[OK] New submissions: {results["submitted"]}')
    print(f'[OK] Already existed: {results["already_exists"]}')
    print(f'[FAIL] Failed: {results["failed"]}')
    
    if results['errors']:
        print()
        print('ERRORS:')
        for error in results['errors']:
            print(f'  {error}')

def cmd_submit_all(args):
    """Submit sitemaps for ALL properties under an account"""
    print(f'GSC SITEMAP SUBMIT ALL: Account {args.account}')
    print(f'Time: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}')
    print()
    
    # Check if account has write scopes
    check_account_scopes(args.account)
    
    # Get access token
    access_token = get_access_token(args.account)
    if not access_token:
        return
    
    # Get all properties
    print('Fetching properties...')
    properties = list_properties(access_token)
    
    if not properties:
        print('[FAIL] No properties found or API error')
        return
    
    print(f'Found {len(properties)} properties:')
    for prop in properties:
        print(f'  - {prop.get("siteUrl", "Unknown")}')
    print()
    
    # Submit sitemaps for each property
    overall_results = {'properties': len(properties), 'submitted': 0, 'already_exists': 0, 'failed': 0, 'errors': []}
    
    for i, prop in enumerate(properties):
        site_url = prop.get('siteUrl', '')
        if not site_url:
            continue
            
        print(f'[{i+1}/{len(properties)}] Processing {site_url}...')
        
        # Auto-discover sitemaps for this property
        sitemap_url, sitemap_content = fetch_sitemap_with_fallback(site_url)
        if not sitemap_content:
            print(f'  [FAIL] No sitemap found for {site_url}')
            overall_results['failed'] += 1
            overall_results['errors'].append(f'{site_url}: No sitemap found')
            continue
        
        # Parse and submit
        sub_sitemaps = parse_sitemap_urls(sitemap_content)
        sitemaps_to_submit = [sitemap_url] + sub_sitemaps
        
        print(f'  Found {len(sitemaps_to_submit)} sitemaps')
        
        for sitemap in sitemaps_to_submit:
            print(f'    Submitting {sitemap}...', end=' ', flush=True)
            
            status_code, response = submit_sitemap(access_token, site_url, sitemap)
            
            if status_code == 204:
                print('[OK]')
                overall_results['submitted'] += 1
            elif status_code == 200:
                print('[OK] (exists)')
                overall_results['already_exists'] += 1
            else:
                print(f'[FAIL] {status_code}')
                overall_results['failed'] += 1
                overall_results['errors'].append(f'{site_url} - {sitemap}: {status_code}')
            
            time.sleep(0.5)  # Rate limiting
        
        print()
        
        # Token refresh every 50 minutes for long runs
        if i % 50 == 49:  # Every 50 properties
            print('Refreshing access token...')
            access_token = get_access_token(args.account)
            if not access_token:
                print('[FAIL] Token refresh failed, stopping')
                break
    
    # Final summary
    print('=' * 60)
    print(f'SUBMIT ALL SUMMARY:')
    print(f'Properties processed: {overall_results["properties"]}')
    print(f'[OK] New submissions: {overall_results["submitted"]}')
    print(f'[OK] Already existed: {overall_results["already_exists"]}')
    print(f'[FAIL] Failed: {overall_results["failed"]}')
    
    if overall_results['errors']:
        print()
        print('ERRORS:')
        for error in overall_results['errors'][:20]:  # Show first 20 errors
            print(f'  {error}')
        if len(overall_results['errors']) > 20:
            print(f'  ... and {len(overall_results["errors"]) - 20} more errors')

def cmd_list(args):
    """List current sitemaps for a property"""
    print(f'GSC SITEMAP LIST: {args.property}')
    print(f'Account: {args.account}')
    print()
    
    # Get access token
    access_token = get_access_token(args.account)
    if not access_token:
        return
    
    # Fetch sitemaps
    print('Fetching sitemap list...')
    sitemaps = list_sitemaps(access_token, args.property)
    
    if not sitemaps:
        print('[FAIL] No sitemaps found or API error')
        return
    
    print(f'Found {len(sitemaps)} sitemaps:')
    print()
    
    for i, sitemap in enumerate(sitemaps):
        path = sitemap.get('path', 'Unknown')
        last_submitted = sitemap.get('lastSubmitted', 'Never')
        last_downloaded = sitemap.get('lastDownloaded', 'Never')
        is_pending = sitemap.get('isPending', False)
        is_index = sitemap.get('isSitemapsIndex', False)
        sitemap_type = sitemap.get('type', 'Unknown')
        warnings = sitemap.get('warnings', 0)
        errors = sitemap.get('errors', 0)
        
        # Convert to int if they're strings
        try:
            warnings = int(warnings) if warnings else 0
        except (ValueError, TypeError):
            warnings = 0
            
        try:
            errors = int(errors) if errors else 0
        except (ValueError, TypeError):
            errors = 0
        
        print(f'[{i+1}] {path}')
        print(f'  Type: {sitemap_type}{"  (Index)" if is_index else ""}')
        print(f'  Last submitted: {last_submitted}')
        print(f'  Last downloaded: {last_downloaded}')
        print(f'  Status: {"Pending" if is_pending else "Processed"}')
        if warnings > 0:
            print(f'  [WARN] Warnings: {warnings}')
        if errors > 0:
            print(f'  [FAIL] Errors: {errors}')
        print()

def cmd_properties(args):
    """List all properties accessible by an account"""
    print(f'GSC PROPERTIES: Account {args.account}')
    print()
    
    # Get access token
    access_token = get_access_token(args.account)
    if not access_token:
        return
    
    # Fetch properties
    print('Fetching properties...')
    properties = list_properties(access_token)
    
    if not properties:
        print('[FAIL] No properties found or API error')
        return
    
    print(f'Found {len(properties)} properties:')
    print()
    
    for i, prop in enumerate(properties):
        site_url = prop.get('siteUrl', 'Unknown')
        permission = prop.get('permissionLevel', 'Unknown')
        
        print(f'[{i+1}] {site_url}')
        print(f'  Permission: {permission}')
        print()

def main():
    parser = argparse.ArgumentParser(description='GSC Sitemap Submit/List Tool')
    
    subparsers = parser.add_subparsers(dest='command', help='Available commands')
    
    # Submit command
    submit_parser = subparsers.add_parser('submit', help='Submit sitemaps for one property')
    submit_parser.add_argument('--account', required=True, help='Google account name (e.g. abc-ladezign)')
    submit_parser.add_argument('--property', required=True, help='GSC property URL')
    submit_parser.add_argument('--sitemap', help='Specific sitemap URL to submit (optional)')
    
    # Submit-all command
    submit_all_parser = subparsers.add_parser('submit-all', help='Submit sitemaps for ALL properties')
    submit_all_parser.add_argument('--account', required=True, help='Google account name')
    
    # List command
    list_parser = subparsers.add_parser('list', help='List current sitemaps for a property')
    list_parser.add_argument('--account', required=True, help='Google account name')
    list_parser.add_argument('--property', required=True, help='GSC property URL')
    
    # Properties command
    props_parser = subparsers.add_parser('properties', help='List all properties for account')
    props_parser.add_argument('--account', required=True, help='Google account name')
    
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        return
    
    # Route to command functions
    if args.command == 'submit':
        cmd_submit(args)
    elif args.command == 'submit-all':
        cmd_submit_all(args)
    elif args.command == 'list':
        cmd_list(args)
    elif args.command == 'properties':
        cmd_properties(args)

if __name__ == '__main__':
    main()