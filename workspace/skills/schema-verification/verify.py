"""
Schema Verification Tool — Check schema markup on crawled pages.
Zero-LLM structural checks for JSON-LD markup found on live pages.

Usage: python verify.py --crawl <crawl.json> --audit-id N [--campaign-id N] [--client name]
"""
import json, sys, os, re, argparse, sqlite3
from pathlib import Path
sys.stdout.reconfigure(encoding='utf-8')

try:
    from curl_cffi import requests as _curl_cffi_requests
    _HAS_CURL_CFFI = True
except ImportError:
    _HAS_CURL_CFFI = False

def load_schemas(schema_dir):
    """Load all JSON files from directory"""
    schemas = {}
    for fname in sorted(os.listdir(schema_dir)):
        if not fname.endswith('.json'):
            continue
        fpath = os.path.join(schema_dir, fname)
        try:
            with open(fpath, 'r', encoding='utf-8') as f:
                data = json.load(f)
            schemas[fname] = data
        except json.JSONDecodeError as e:
            schemas[fname] = {'_PARSE_ERROR': str(e)}
    return schemas


def find_all(obj, key_name, results=None):
    """Recursively find all values for a given key"""
    if results is None:
        results = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == key_name:
                results.append(v)
            find_all(v, key_name, results)
    elif isinstance(obj, list):
        for item in obj:
            find_all(item, key_name, results)
    return results


def find_entities(obj, results=None, path=""):
    """Find all typed entities in the schema"""
    if results is None:
        results = []
    if isinstance(obj, dict):
        if '@type' in obj:
            results.append({
                'type': obj['@type'],
                'name': obj.get('name', ''),
                'id': obj.get('@id', ''),
                'path': path,
                'obj': obj
            })
        for k, v in obj.items():
            find_entities(v, results, path + "." + k)
    elif isinstance(obj, list):
        for i, item in enumerate(obj):
            find_entities(item, results, "{}[{}]".format(path, i))
    return results


def verify_schemas(schemas, wikidata_q=None, gmb_phones=None):
    """Run all structural verification checks"""
    issues = []  # (severity, file, message)
    
    # ── Check 1: Valid JSON ──
    for fname, data in schemas.items():
        if '_PARSE_ERROR' in data:
            issues.append(('CRITICAL', fname, 'Invalid JSON: {}'.format(data['_PARSE_ERROR'])))
    
    # ── Check 2: Basic JSON-LD structure ──
    for fname, data in schemas.items():
        if '_PARSE_ERROR' in data:
            continue
        if '@context' not in data and '@graph' not in data:
            issues.append(('CRITICAL', fname, 'Missing @context — not valid JSON-LD'))
        if '@graph' in data:
            if not isinstance(data['@graph'], list):
                issues.append(('CRITICAL', fname, '@graph must be an array'))
    
    # ── Check 3: Org name consistency ──
    org_names = {}
    for fname, data in schemas.items():
        if '_PARSE_ERROR' in data:
            continue
        entities = find_entities(data)
        for e in entities:
            t = str(e['type'])
            if any(x in t for x in ['Organization', 'HomeAndConstruction', 'LocalBusiness']):
                name = e['name']
                if name:
                    org_names.setdefault(name, []).append(fname)
    
    # Check if main org name varies
    main_names = [n for n in org_names if '[REDACTED_NAME] Company' in n and ' - ' not in n]
    if len(set(main_names)) > 1:
        issues.append(('CRITICAL', 'ALL', 'Inconsistent org names: {}'.format(main_names)))
    
    # ── Check 4: Phone format consistency ──
    for fname, data in schemas.items():
        if '_PARSE_ERROR' in data:
            continue
        phones = find_all(data, 'telephone')
        for phone in phones:
            if isinstance(phone, str) and phone:
                if not re.match(r'^\+1\d{10}$', phone):
                    issues.append(('WARNING', fname, 'Phone not in +1XXXXXXXXXX format: {}'.format(phone)))
    
    # ── Check 5: GBP phone verification ──
    if gmb_phones:
        for fname, data in schemas.items():
            if '_PARSE_ERROR' in data:
                continue
            entities = find_entities(data)
            for e in entities:
                t = str(e['type'])
                if any(x in t for x in ['HomeAndConstruction', 'LocalBusiness']):
                    tel = e['obj'].get('telephone', '')
                    name = e.get('name', '')
                    # Match location name to GMB data
                    for loc, gmb_phone in gmb_phones.items():
                        if loc.lower() in name.lower() or loc.lower() in fname.lower():
                            if tel and tel != gmb_phone:
                                issues.append(('CRITICAL', fname, 
                                    'Phone mismatch for {}: schema={} GMB={}'.format(loc, tel, gmb_phone)))
    
    # ── Check 6: Wikidata in sameAs ──
    if wikidata_q:
        wikidata_url = '[URL_REDACTED]'.format(wikidata_q)
        for fname, data in schemas.items():
            if '_PARSE_ERROR' in data:
                continue
            entities = find_entities(data)
            has_org = False
            has_wikidata = False
            for e in entities:
                t = str(e['type'])
                if any(x in t for x in ['Organization', 'HomeAndConstruction']):
                    has_org = True
                    sameas = e['obj'].get('sameAs', [])
                    if isinstance(sameas, list) and wikidata_url in sameas:
                        has_wikidata = True
                    elif isinstance(sameas, str) and wikidata_url == sameas:
                        has_wikidata = True
            if has_org and not has_wikidata:
                # Skip pages that don't have a full org entity (e.g. location hub with only ItemList)
                has_full_org = any(
                    any(x in str(e['type']) for x in ['HomeAndConstruction', 'Organization'])
                    and e['obj'].get('url')
                    for e in entities
                )
                if has_full_org:
                    issues.append(('CRITICAL', fname, 'Missing Wikidata {} in sameAs'.format(wikidata_q)))
    
    # ── Check 7: WebPage has name ──
    for fname, data in schemas.items():
        if '_PARSE_ERROR' in data:
            continue
        entities = find_entities(data)
        for e in entities:
            if e['type'] == 'WebPage' and not e['name']:
                issues.append(('WARNING', fname, 'WebPage entity missing name'))
    
    # ── Check 8: Business entities have telephone ──
    for fname, data in schemas.items():
        if '_PARSE_ERROR' in data:
            continue
        entities = find_entities(data)
        for e in entities:
            t = str(e['type'])
            if any(x in t for x in ['HomeAndConstruction']) and 'sub' not in e['path'].lower():
                if 'telephone' not in e['obj']:
                    issues.append(('WARNING', fname, '{} missing telephone'.format(t[:30])))
    
    # ── Check 9: http vs https ──
    for fname, data in schemas.items():
        if '_PARSE_ERROR' in data:
            continue
        content = json.dumps(data)
        http_refs = re.findall(r'http://(?:en\.wikipedia|www\.wikidata)', content)
        if http_refs:
            issues.append(('WARNING', fname, 'HTTP links found (should be HTTPS): {}'.format(http_refs)))
    
    # ── Check 10: LIVE URL verification ──
    # Every URL referencing the client's domain must return 200
    # This is the #1 quality gate — no deploying schema with dead URLs
    if _HAS_CURL_CFFI:
        checked_urls = set()
        for fname, data in schemas.items():
            if '_PARSE_ERROR' in data:
                continue
            content = json.dumps(data)
            # Find all URLs on the client's OWN domain only (strip #fragments and query params)
            # Skip external domains (wikidata, linkedin, yelp, etc.) — they block HEAD requests
            all_urls = re.findall(r'https?://www\.[a-z0-9-]+\.[a-z]+/[^"#?]*', content)
            # Identify client domain from first org URL
            if not hasattr(verify_schemas, '_client_domain'):
                for e in find_entities(data):
                    url = e['obj'].get('url', '')
                    if url and 'http' in url:
                        verify_schemas._client_domain = re.match(r'https?://[^/]+', url)
                        if verify_schemas._client_domain:
                            verify_schemas._client_domain = verify_schemas._client_domain.group(0)
                        break
            client_domain = getattr(verify_schemas, '_client_domain', None)
            domain_urls = [u for u in all_urls if client_domain and u.startswith(client_domain)]
            for url in domain_urls:
                url = url.rstrip('/')
                if url in checked_urls or '/wp-content/' in url:
                    continue
                if not url.endswith(('.json', '.xml', '.svg', '.png', '.jpg', '.webp')):
                    checked_urls.add(url)
        
        if checked_urls:
            print("  Live-checking {} unique URLs...".format(len(checked_urls)))
            for url in sorted(checked_urls):
                try:
                    resp = _curl_cffi_requests.head(
                        url + '/', impersonate='chrome', timeout=10, 
                        allow_redirects=True, verify=False
                    )
                    if resp.status_code == 404:
                        issues.append(('CRITICAL', 'ALL', 
                            'URL returns 404: {} — schema references a page that does not exist'.format(url)))
                    elif resp.status_code >= 400:
                        issues.append(('WARNING', 'ALL',
                            'URL returns {}: {}'.format(resp.status_code, url)))
                except Exception as e:
                    issues.append(('WARNING', 'ALL', 
                        'Could not verify URL {}: {}'.format(url, str(e)[:60])))
    
    # ── Check 11: Logo consistency ──
    logos = {}
    for fname, data in schemas.items():
        if '_PARSE_ERROR' in data:
            continue
        logo_vals = find_all(data, 'logo')
        for l in logo_vals:
            if isinstance(l, str):
                logos.setdefault(l, []).append(fname)
    if len(logos) > 1:
        issues.append(('INFO', 'ALL', 'Multiple logo URLs found: {}'.format(list(logos.keys()))))
    
    # ── Check 11: Founder vs Employee consistency ──
    for fname, data in schemas.items():
        if '_PARSE_ERROR' in data:
            continue
        content = json.dumps(data)
        employees = find_all(data, 'employee')
        for emp_list in employees:
            if isinstance(emp_list, list):
                for emp in emp_list:
                    if isinstance(emp, dict) and 'founder' in emp.get('jobTitle', '').lower():
                        issues.append(('WARNING', fname, 
                            'Founder "{}" listed as employee, should be in founder array'.format(emp.get('name'))))
            elif isinstance(emp_list, dict):
                if 'founder' in emp_list.get('jobTitle', '').lower():
                    issues.append(('WARNING', fname,
                        'Founder "{}" listed as employee'.format(emp_list.get('name'))))
    
    return issues


def build_consistency_matrix(schemas):
    """Build a consistency matrix showing key fields across all files"""
    matrix = []
    for fname, data in schemas.items():
        if '_PARSE_ERROR' in data:
            matrix.append({'file': fname, 'error': 'PARSE ERROR'})
            continue
        
        entities = find_entities(data)
        org_name = ''
        telephone = ''
        has_wikidata = False
        has_webpage_name = False
        logo = ''
        
        for e in entities:
            t = str(e['type'])
            if any(x in t for x in ['Organization', 'HomeAndConstruction', 'LocalBusiness']) and 'Government' not in t and ' - ' not in e.get('name', ''):
                org_name = e['name']
                telephone = e['obj'].get('telephone', '')
                sameas = e['obj'].get('sameAs', [])
                if isinstance(sameas, list):
                    has_wikidata = any('wikidata.org' in str(s) for s in sameas)
                logo = e['obj'].get('logo', '')
            if e['type'] == 'WebPage':
                has_webpage_name = bool(e['name'])
        
        matrix.append({
            'file': fname,
            'org_name': org_name[:30],
            'telephone': telephone,
            'wikidata': 'YES' if has_wikidata else 'NO',
            'webpage_name': 'YES' if has_webpage_name else 'NO',
        })
    
    return matrix


def load_crawl_data(crawl_path):
    """Load crawl JSON data"""
    try:
        with open(crawl_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        if 'pages' not in data:
            raise ValueError("Invalid crawl JSON: missing 'pages' array")
        
        print(f"✅ Loaded crawl data: {len(data['pages'])} pages")
        return data
    
    except Exception as e:
        print(f"❌ Error loading crawl data: {e}")
        sys.exit(1)

def analyze_page_schema(page):
    """Analyze schema markup on a single page"""
    # Skip redirect stub pages — they're not real pages
    if page.get('is_redirect'):
        return None
    # Skip pages with no content (likely soft redirects the crawler didn't catch)
    if (page.get('word_count', 0) or 0) < 10 and not page.get('json_ld') and not page.get('schema'):
        return None
    url = page['url']
    json_ld = page.get('json_ld', [])
    
    if not json_ld:
        return {
            'url': url,
            'schema_type': 'none',
            'is_valid': 0,
            'errors': 'No schema markup found',
            'warnings': '',
            'current_markup': '',
            'recommended_markup': ''
        }
    
    # Basic validation
    errors = []
    warnings = []
    schema_types = []
    
    # Fix double-bracket wrapping: [[{...}]] → [{...}]
    # Some sites (e.g. [REDACTED_NAME]) wrap schema in extra array layer
    unwrapped = []
    for item in json_ld:
        if isinstance(item, list):
            unwrapped.extend(item)
        else:
            unwrapped.append(item)
    json_ld = unwrapped
    
    for i, schema in enumerate(json_ld):
        if not isinstance(schema, dict):
            errors.append(f"Schema {i+1}: Not a valid JSON object")
            continue
        
        # Check for @context
        if '@context' not in schema:
            errors.append(f"Schema {i+1}: Missing @context")
        
        # Extract schema types
        schema_type = schema.get('@type', '')
        if isinstance(schema_type, list):
            schema_types.extend(schema_type)
        elif isinstance(schema_type, str):
            schema_types.append(schema_type)
        else:
            errors.append(f"Schema {i+1}: Invalid @type")
        
        # Check for required properties based on type
        if 'Organization' in str(schema_type) or 'LocalBusiness' in str(schema_type):
            if not schema.get('name'):
                errors.append(f"Schema {i+1}: Organization missing name")
            if not schema.get('url'):
                errors.append(f"Schema {i+1}: Organization missing url")
        
        if 'WebPage' in str(schema_type):
            if not schema.get('name'):
                warnings.append(f"Schema {i+1}: WebPage missing name")
    
    # Determine overall validation status
    is_valid = 1 if not errors else 0
    
    return {
        'url': url,
        'schema_type': ', '.join(set(schema_types)) if schema_types else 'unknown',
        'is_valid': is_valid,
        'errors': '; '.join(errors),
        'warnings': '; '.join(warnings),
        'current_markup': json.dumps(json_ld, separators=(',', ':'))[:1000],  # Truncate for DB
        'recommended_markup': ''  # Could be filled by recommendations
    }

def save_to_database(results, audit_id, db_path):
    """Save schema validation results to database"""
    try:
        conn = sqlite3.connect(db_path)
        
        # Insert results
        rows_inserted = 0
        for result in results:
            conn.execute("""
                INSERT OR IGNORE INTO schema_validation 
                (audit_id, url, schema_type, is_valid, errors, warnings, current_markup, recommended_markup)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                audit_id,
                result['url'],
                result['schema_type'],
                result['is_valid'],
                result['errors'],
                result['warnings'],
                result['current_markup'],
                result['recommended_markup']
            ))
            rows_inserted += 1
        
        conn.commit()
        conn.close()
        
        print(f"✅ Schema validation results saved to database (audit_id: {audit_id})")
        return rows_inserted
        
    except Exception as e:
        print(f"❌ Error saving to database: {e}")
        return 0

def print_summary(results):
    """Print validation summary"""
    total = len(results)
    no_schema = len([r for r in results if r['schema_type'] == 'none'])
    valid = len([r for r in results if r['is_valid'] == 1 and r['schema_type'] != 'none'])
    invalid = len([r for r in results if r['is_valid'] == 0 and r['schema_type'] != 'none'])
    
    print(f"\n📊 Schema Validation Summary:")
    print(f"   Total pages: {total}")
    print(f"   No schema: {no_schema} ({no_schema/total*100:.1f}%)")
    print(f"   Valid schema: {valid} ({valid/total*100:.1f}%)")
    print(f"   Invalid schema: {invalid} ({invalid/total*100:.1f}%)")
    
    if invalid > 0:
        print(f"\n❌ Pages with invalid schema:")
        for result in results[:10]:  # Show first 10
            if result['is_valid'] == 0 and result['schema_type'] != 'none':
                path = result['url'].split('/')[-1] or 'homepage'
                print(f"   • {path}: {result['errors'][:100]}...")

def main():
    parser = argparse.ArgumentParser(description='Schema Verification Tool')
    parser.add_argument('--crawl', required=True, help='Path to crawl JSON file')
    parser.add_argument('--audit-id', type=int, required=True, help='Audit ID')
    parser.add_argument('--campaign-id', help='Campaign ID (for audit framework compatibility)')
    parser.add_argument('--client', help='Client name (for audit framework compatibility)')
    parser.add_argument('--db', default='data/rankings.db', help='Database path')
    args = parser.parse_args()
    
    print("🔍 Schema Verification Tool")
    print(f"Analyzing crawl: {args.crawl}")
    
    # Load crawl data
    crawl_data = load_crawl_data(args.crawl)
    pages = crawl_data['pages']
    
    # Analyze each page (skip redirect stubs)
    results = []
    skipped = 0
    for page in pages:
        result = analyze_page_schema(page)
        if result is None:
            skipped += 1
            continue
        results.append(result)
    if skipped:
        print(f"  Skipped {skipped} redirect stub pages")
    
    # Print summary
    print_summary(results)
    
    # Save to database
    rows_inserted = save_to_database(results, args.audit_id, args.db)
    
    # Emit audit framework summary
    emit_summary('schema_verification', args.audit_id, rows_inserted)

def emit_summary(tool_name, audit_id, rows, status='ok', error=None):
    """Print JSON summary as last line — runner reads this."""
    summary = {
        'tool': tool_name,
        'audit_id': audit_id,
        'rows_inserted': rows,
        'status': status
    }
    if error:
        summary['error'] = error
    print(json.dumps(summary))


if __name__ == '__main__':
    sys.exit(main())
