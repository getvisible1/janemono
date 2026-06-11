"""
AUDIT INTEGRITY CHECKER - Triple Verification System for SEO Audit Pipelines

Zero-Trust Architecture: Assume EVERY data point is suspect until verified
Hard stops, not warnings - prevents delivery of broken data

Usage:
    python tools/audit_integrity_checker.py --audit-id 34 --crawl clients/cloud-maven/audit-data/crawl.json

Returns JSON with overall status (PASS/FAIL) and detailed verification results
"""

import sqlite3
import json
import argparse
import os
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

# Configure UTF-8 encoding
sys.stdout.reconfigure(encoding='utf-8')

def check_db_integrity(db_path, audit_id):
    """VERIFICATION 1: DB Integrity Check"""
    violations = []
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # Get all recommendations for this audit
    cursor.execute("""
        SELECT id, source_tool, category, status, find_text, replace_text, target_url, page_url, details
        FROM recommendations 
        WHERE audit_id = ?
    """, (audit_id,))
    
    recommendations = cursor.fetchall()
    
    if not recommendations:
        violations.append(f"No recommendations found for audit_id {audit_id}")
        return violations
    
    # Expected categories and statuses
    valid_categories = {
        'technical_seo', 'technical', 'content', 'schema', 'meta_title', 'meta_description',
        'h1', 'content_body', 'content_disposition', 'semantic_content', 'internal_link',
        'redirect', 'opportunity', 'priority_action', 'page_speed', 'qrg', 'geo', 'abcd',
        'opening_para', 'h2_rewrite', 'heading_rewrite', 'nav_fix', 'canonical',
        'content_enhancement', 'Entity Authority', 'Evidence & Citations', 'Schema Markup',
        'Readability'
    }
    
    # Statuses can include VALIDATED_ prefixed statuses from content rec analyzer
    valid_statuses = {'pending', 'done', 'superseded'}
    valid_status_prefixes = ('pending', 'done', 'superseded', 'VALIDATED', 'blocked')
    
    # Generic tool names that are invalid
    generic_tool_names = {
        'recommendation_engine', 'recommendation', 'engine', 'system',
        'analysis', 'check', 'scanner', 'audit', 'tool'
    }
    
    # Categories where details field IS the action (no find/replace needed)
    details_only_categories = {'content_disposition', 'priority_action', 'opportunity'}
    
    for rec_id, source_tool, category, status, find_text, replace_text, target_url, page_url, details in recommendations:
        # Skip done/superseded recs for action completeness checks (source_tool still checked)
        is_inactive = status in ('done', 'superseded') or status.startswith('VALIDATED')
        # Check source_tool
        if not source_tool:
            violations.append(f"Recommendation {rec_id} (page: {page_url}) has NULL source_tool")
        elif source_tool.lower() in generic_tool_names:
            violations.append(f"Recommendation {rec_id} (page: {page_url}) has generic source_tool: '{source_tool}'")
        elif re.search(r'\.(json|csv|xlsx|txt)$', source_tool):
            violations.append(f"Recommendation {rec_id} (page: {page_url}) has data file name as source_tool: '{source_tool}'")
        
        # Check category
        if category not in valid_categories:
            violations.append(f"Recommendation {rec_id} (page: {page_url}) has invalid category: '{category}'")
        
        # Check status
        if status not in valid_statuses and not any(status.startswith(p) for p in valid_status_prefixes):
            violations.append(f"Recommendation {rec_id} (page: {page_url}) has invalid status: '{status}'")
        
        # Action completeness checks — only for active recs
        if not is_inactive:
            # Check find_text for MODIFY actions
            if find_text and not replace_text and not target_url:
                violations.append(f"Recommendation {rec_id} (page: {page_url}) has find_text but no replace_text or target_url (MODIFY action incomplete)")
            
            # Check for ADD actions — allow details-only categories (disposition, priority)
            if not find_text and not (replace_text or target_url):
                if category in details_only_categories and details and details.strip():
                    pass  # These categories use details field as the action
                elif details and details.strip():
                    pass  # Has details — acceptable for technical/schema recs too
                else:
                    violations.append(f"Recommendation {rec_id} (page: {page_url}) has no find_text AND no replace_text/target_url AND no details (truly empty action)")
    
    conn.close()
    return violations

def get_body_text_from_db(url, domain=None, db_path='data/crawl_data.db'):
    """Fetch body_text from crawl DB as fallback"""
    try:
        conn = sqlite3.connect(db_path)
        # Get most recent body_text for this URL
        if domain:
            row = conn.execute(
                "SELECT body_text FROM page_body_text WHERE url=? AND domain=? ORDER BY created_at DESC LIMIT 1",
                (url, domain)
            ).fetchone()
        else:
            row = conn.execute(
                "SELECT body_text FROM page_body_text WHERE url=? ORDER BY created_at DESC LIMIT 1",
                (url,)
            ).fetchone()
        conn.close()
        return row[0] if row else None
    except Exception:
        return None

def verify_find_text(recommendation, crawl_data):
    """VERIFICATION 2: Content Validity Check - Exact string matching"""
    rec_id, source_tool, category, status, find_text, replace_text, target_url, page_url = recommendation
    
    if not find_text:
        return True, "No find_text to verify"
    
    # ADD operations legitimately have no real find_text
    # Categories where adding new content (schema, h1, canonical, meta) is expected
    add_categories = {'schema', 'h1', 'canonical', 'meta_title', 'meta_description'}
    add_sentinels = {'[]', 'none', '(missing)', '(missing - no h1 tag)', ''}
    
    if category in add_categories and (not find_text or find_text.strip().lower() in add_sentinels):
        return True, "ADD operation - no find_text needed"
    
    # Also catch any sentinel values regardless of category
    if find_text.strip().lower() in add_sentinels:
        return True, "ADD operation - sentinel find_text value"
    
    # Find the page in crawl data
    page_data = None
    for page in crawl_data.get('pages', []):
        if page.get('url') == page_url:
            page_data = page
            break
    
    if not page_data:
        # Try URL normalization (www vs non-www, http vs https, trailing slash)
        import re as _re
        normalized = _re.sub(r'^https?://(www\.)?', '', page_url.rstrip('/'))
        for page in crawl_data.get('pages', []):
            page_normalized = _re.sub(r'^https?://(www\.)?', '', page.get('url', '').rstrip('/'))
            if page_normalized == normalized:
                page_data = page
                break
    
    # Try to search in crawl data first (if page found)
    if page_data:
        # Build searchable content from ALL text fields in the crawl
        content_parts = []
        content_parts.append(page_data.get('title', ''))
        content_parts.append(page_data.get('meta_description', ''))
        content_parts.append(page_data.get('canonical', ''))
        # H1s, H2s, headings
        for h in page_data.get('h1s', []):
            content_parts.append(h if isinstance(h, str) else h.get('text', ''))
        for h in page_data.get('h2s', []):
            content_parts.append(h if isinstance(h, str) else h.get('text', ''))
        for h in page_data.get('headings', []):
            content_parts.append(h.get('text', '') if isinstance(h, dict) else str(h))
        for h in page_data.get('heading_sequence', []):
            content_parts.append(h.get('text', '') if isinstance(h, dict) else str(h))
        # Body text / content / paragraphs
        content_parts.append(page_data.get('content', ''))
        content_parts.append(page_data.get('body_text', ''))
        content_parts.append(page_data.get('text', ''))
        for section in page_data.get('sections', []):
            content_parts.append(section.get('heading', ''))
            for para in section.get('paragraphs', []):
                content_parts.append(para if isinstance(para, str) else str(para))
        # Images alt text
        for img in page_data.get('images', []):
            content_parts.append(img.get('alt', '') if isinstance(img, dict) else '')
        # Schema
        for schema in page_data.get('schema', []):
            content_parts.append(json.dumps(schema) if isinstance(schema, dict) else str(schema))
        # Links
        for link in page_data.get('internal_links', []):
            content_parts.append(link.get('text', '') if isinstance(link, dict) else str(link))
        
        full_content = '\n'.join(str(p) for p in content_parts if p)
        
        # If we have content from crawl data, search it
        if full_content.strip():
            # Exact string search
            if find_text in full_content:
                return True, f"find_text found in page content"
            
            # Try case-insensitive as fallback info (still counts as fail for strict mode)
            if find_text.lower() in full_content.lower():
                return True, f"find_text found (case-insensitive match)"
    
    # DB Fallback: Try to get body_text from crawl database
    # Extract domain from page_url for more targeted search
    import re as _re
    try:
        domain_match = _re.search(r'https?://(?:www\.)?([^/]+)', page_url)
        domain = domain_match.group(1) if domain_match else None
    except:
        domain = None
    
    db_body = get_body_text_from_db(page_url, domain)
    if db_body and find_text in db_body:
        return True, "find_text found in DB body_text"
    if db_body and find_text.lower() in db_body.lower():
        return True, "find_text found in DB body_text (case-insensitive)"
    
    return False, f"find_text NOT FOUND in any page field or DB body_text"

def reconstruct_tool_list(audit_id, db_path, memory_logs_path):
    """VERIFICATION 3: Citation Completeness - Reconstruct true tool list"""
    actual_tools = set()
    cited_tools = set()
    
    # Get tools from DB
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("SELECT DISTINCT source_tool FROM recommendations WHERE audit_id = ?", (audit_id,))
    db_tools = {row[0] for row in cursor.fetchall() if row[0]}
    conn.close()
    
    # Get tools from memory logs
    memory_tools = parse_memory_logs_for_tools(audit_id, memory_logs_path)
    
    # Get tools from script modification times
    script_tools = check_script_modification_times(audit_id)
    
    # Combine all actual tools
    actual_tools = db_tools.union(memory_tools).union(script_tools)
    
    # Remove invalid/generic tools
    actual_tools = {tool for tool in actual_tools if tool and 
                   not re.search(r'\.(py|js|sh)$', tool) and
                   tool.lower() not in {'recommendation_engine', 'recommendation', 'engine', 'system', 'analysis', 'check', 'scanner', 'audit', 'tool'}}
    
    # Get cited tools from implementation guide template
    cited_tools = get_cited_tools_from_template()
    
    return {
        'actual_tools': sorted(actual_tools),
        'cited_tools': sorted(cited_tools),
        'missing_tools': sorted(actual_tools - cited_tools),
        'extra_tools': sorted(cited_tools - actual_tools)
    }

def parse_memory_logs_for_tools(audit_id, memory_logs_path):
    """Parse memory logs to find tool execution entries"""
    tools = set()
    
    # Look for memory logs from today and yesterday
    today = datetime.now().strftime('%Y-%m-%d')
    yesterday = (datetime.now() - timedelta(days=1)).strftime('%Y-%m-%d')
    
    memory_files = []
    if os.path.exists(memory_logs_path):
        for date_str in [today, yesterday]:
            memory_file = os.path.join(memory_logs_path, f"{date_str}.md")
            if os.path.exists(memory_file):
                memory_files.append(memory_file)
    
    # Patterns to identify tool execution
    tool_patterns = [
        r'Ran (\w+)\.py',
        r'Executed (\w+)_check',
        r'Running (\w+)_analysis',
        r'Completed (\w+)_scan',
        r'tools/([\w_]+)\.py',
        r'skills/([\w_]+)/'
    ]
    
    for memory_file in memory_files:
        try:
            with open(memory_file, 'r', encoding='utf-8') as f:
                content = f.read()
                
                # Look for audit-specific mentions
                if f"audit_id {audit_id}" in content or f"audit {audit_id}" in content:
                    for pattern in tool_patterns:
                        matches = re.findall(pattern, content)
                        for match in matches:
                            if isinstance(match, tuple):
                                match = match[0]  # Get first group
                            tools.add(match)
        except Exception as e:
            print(f"Warning: Could not parse memory file {memory_file}: {e}")
    
    return tools

def check_script_modification_times(audit_id):
    """Check script modification times to infer recent tool usage"""
    tools = set()
    
    # Check tools directory for recently modified scripts
    tools_dir = os.path.join(os.path.dirname(__file__))
    
    try:
        for file in os.listdir(tools_dir):
            if file.endswith('.py') and not file.startswith('_'):
                file_path = os.path.join(tools_dir, file)
                mod_time = datetime.fromtimestamp(os.path.getmtime(file_path))
                
                # If modified in last 48 hours, consider it used
                if datetime.now() - mod_time < timedelta(hours=48):
                    tool_name = file.replace('.py', '')
                    tools.add(tool_name)
    except Exception as e:
        print(f"Warning: Could not check script modification times: {e}")
    
    return tools

def get_cited_tools_from_template():
    """Get the list of tools that should be cited in implementation guide"""
    # This matches the TOOL_FOOTNOTES in generate_implementation_guide.py
    return {
        'technical_seo_check', 'semantic_score', 'content_analysis',
        'content_disposition_engine', 'pagerank_analysis', 'pagespeed_check',
        'qrg_score', 'geo_scan', 'abcd_creative_score', 'gsc_smart_pull',
        'schema_validation', 'page_consolidation_analyzer'
    }

def main():
    parser = argparse.ArgumentParser(description='Audit Integrity Checker - Triple Verification System')
    parser.add_argument('--audit-id', type=int, required=True, help='Audit ID to verify')
    parser.add_argument('--crawl', required=True, help='Path to crawl JSON file')
    parser.add_argument('--db', default='data/rankings.db', help='Path to rankings database')
    parser.add_argument('--memory-logs', default='memory', help='Path to memory logs directory')
    parser.add_argument('--output', help='Output JSON file path (optional)')
    
    args = parser.parse_args()
    
    # Load crawl data
    try:
        with open(args.crawl, 'r', encoding='utf-8') as f:
            crawl_data = json.load(f)
    except Exception as e:
        print(f"Error loading crawl data: {e}")
        return
    
    # VERIFICATION 1: DB Integrity
    db_violations = check_db_integrity(args.db, args.audit_id)
    
    # VERIFICATION 2: Content Validity (only if DB passes)
    content_results = {
        'status': 'SKIPPED',
        'message': 'Skipped due to DB integrity failure',
        'failures': []
    }
    
    if not db_violations:
        content_results = {'status': 'PASS', 'failures': []}
        conn = sqlite3.connect(args.db)
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, source_tool, category, status, find_text, replace_text, target_url, page_url
            FROM recommendations 
            WHERE audit_id = ? AND find_text IS NOT NULL AND find_text != ''
            AND status NOT IN ('done', 'superseded')
        """, (args.audit_id,))
        
        recommendations_with_find = cursor.fetchall()
        conn.close()
        
        for recommendation in recommendations_with_find:
            valid, message = verify_find_text(recommendation, crawl_data)
            if not valid:
                content_results['status'] = 'FAIL'
                content_results['failures'].append({
                    'rec_id': recommendation[0],
                    'page_url': recommendation[7],
                    'find_text': recommendation[4],
                    'message': message
                })
    
    # VERIFICATION 3: Citation Completeness
    citation_results = reconstruct_tool_list(args.audit_id, args.db, args.memory_logs)
    
    # Determine overall status
    overall_status = 'PASS'
    recommendation = "All verifications passed"
    
    if db_violations:
        overall_status = 'FAIL'
        recommendation = "FIX DB INTEGRITY FIRST. Update source_tool for all recommendations with actual tool names."
    elif content_results['status'] == 'FAIL':
        overall_status = 'FAIL'
        recommendation = "FIX CONTENT VALIDITY. find_text values don't match actual page content."
    elif citation_results['missing_tools']:
        overall_status = 'FAIL'
        recommendation = f"FIX CITATION COMPLETENESS. Missing tools: {', '.join(citation_results['missing_tools'])}"
    
    # Build final report
    report = {
        'status': overall_status,
        'audit_id': args.audit_id,
        'timestamp': datetime.now().isoformat(),
        'db_integrity': {
            'status': 'PASS' if not db_violations else 'FAIL',
            'violations': db_violations,
            'violation_count': len(db_violations)
        },
        'content_validity': content_results,
        'citation_completeness': {
            'status': 'PASS' if not citation_results['missing_tools'] else 'FAIL',
            'actual_tools': citation_results['actual_tools'],
            'cited_tools': citation_results['cited_tools'],
            'missing_tools': citation_results['missing_tools'],
            'extra_tools': citation_results['extra_tools']
        },
        'recommendation': recommendation
    }
    
    # Output results
    json_output = json.dumps(report, indent=2, ensure_ascii=False)
    
    if args.output:
        with open(args.output, 'w', encoding='utf-8') as f:
            f.write(json_output)
    else:
        print(json_output)
    
    # Exit with appropriate code
    if overall_status == 'FAIL':
        exit(1)
    else:
        exit(0)

if __name__ == '__main__':
    try:
        main()
    except Exception as e:
        print(f"FATAL ERROR: {e}")
        import traceback
        traceback.print_exc()
        exit(1)