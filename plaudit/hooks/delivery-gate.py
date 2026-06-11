#!/usr/bin/env python3
"""
Delivery Gate Script - Runs all QA hooks in sequence and blocks delivery if any fail.

This script runs ALL 10 QA hooks in order and blocks delivery if ANY fail.
Auto-resolves paths from DB (crawl dir, guide file, domain) — no manual args needed.

Usage:
    python hooks/delivery-gate.py --audit-id N [--db data/rankings.db] [--guide path/to/guide.md] [--crawl path/to/crawl]

Exit codes:
    0 = APPROVED (all hooks passed)
    1 = BLOCKED (one or more hooks failed)
"""

import sys
import os
import subprocess
import sqlite3
import argparse
from datetime import datetime

# Add hooks directory to path to import audit_resolver
sys.path.insert(0, os.path.join(os.path.dirname(__file__)))

from audit_resolver import resolve_audit_paths, validate_paths

sys.stdout.reconfigure(encoding='utf-8')

# The 10 QA hooks in execution order
HOOKS = [
    {
        'name': 'pipeline-completeness.py',
        'script': 'hooks/pipeline-completeness.py',
        'args_template': ['--audit-id', '{audit_id}', '--audit-data-dir', '{audit_data_dir}']
    },
    {
        'name': 'client-validation.py', 
        'script': 'hooks/client-validation.py',
        'args_template': ['--audit-id', '{audit_id}']
    },
    {
        'name': 'pre-delivery.py',
        'script': 'hooks/pre-delivery.py', 
        'args_template': ['--audit-id', '{audit_id}']
    },
    {
        'name': 'audit-checklist.py',
        'script': 'hooks/audit-checklist.py',
        'args_template': ['--audit-id', '{audit_id}']
    },
    {
        'name': 'no-jargon-check.py',
        'script': 'hooks/no-jargon-check.py',
        'args_template': ['--audit-id', '{audit_id}']
    },
    {
        'name': 'no-summary-tasks.py',
        'script': 'hooks/no-summary-tasks.py',
        'args_template': ['--audit-id', '{audit_id}']
    },
    {
        'name': 'placement-check.py',
        'script': 'hooks/placement-check.py',
        'args_template': ['--audit-id', '{audit_id}']
    },
    {
        'name': 'no-raw-tables.py',
        'script': 'hooks/no-raw-tables.py',
        'args_template': ['--audit-id', '{audit_id}']
    },
    {
        'name': 'source-completeness.py',
        'script': 'hooks/source-completeness.py',
        'args_template': ['--audit-id', '{audit_id}']
    },
    {
        'name': 'add-ops-check.py',
        'script': 'hooks/add-ops-check.py',
        'args_template': ['--audit-id', '{audit_id}']
    }
]

def run_hook(hook, audit_id, paths, db_path):
    """Run a single hook and return result."""
    print(f"\n🔍 Running: {hook['name']}")
    
    # Build command arguments
    cmd = ['python', hook['script']]
    for arg in hook['args_template']:
        if arg.startswith('{') and arg.endswith('}'):
            # Template variable - substitute
            var_name = arg[1:-1]
            if var_name in paths:
                value = paths[var_name]
                if value:
                    cmd.append(str(value))
                else:
                    print(f"   ❌ ERROR: Missing required path '{var_name}' for {hook['name']}")
                    return {
                        'status': 'ERROR',
                        'exit_code': 99,
                        'output': f"Missing required path '{var_name}'"
                    }
            else:
                print(f"   ❌ ERROR: Unknown template variable '{var_name}' in {hook['name']}")
                return {
                    'status': 'ERROR',
                    'exit_code': 99,
                    'output': f"Unknown template variable '{var_name}'"
                }
        else:
            # Literal argument
            cmd.append(arg)
    
    # Run the hook
    try:
        result = subprocess.run(
            cmd, 
            capture_output=True, 
            text=True, 
            encoding='utf-8',
            errors='replace',  # Replace undecodable bytes
            timeout=60  # 1 minute timeout per hook
        )
        
        status = 'PASS' if result.returncode == 0 else 'FAIL'
        output = (result.stdout + '\n' + result.stderr).strip()
        
        print(f"   {'✅' if status == 'PASS' else '❌'} {status}: {hook['name']} (exit code {result.returncode})")
        if output and result.returncode != 0:
            # Show first few lines of error output
            lines = output.split('\n')[:3]
            for line in lines:
                print(f"      {line}")
        
        return {
            'status': status,
            'exit_code': result.returncode,
            'output': output
        }
        
    except subprocess.TimeoutExpired:
        print(f"   ❌ TIMEOUT: {hook['name']} exceeded 60 second limit")
        return {
            'status': 'TIMEOUT',
            'exit_code': 124,
            'output': 'Hook execution timed out after 60 seconds'
        }
    
    except Exception as e:
        print(f"   ❌ ERROR: Failed to run {hook['name']}: {e}")
        return {
            'status': 'ERROR', 
            'exit_code': 1,
            'output': f'Exception: {str(e)}'
        }

def store_results(audit_id, results, db_path):
    """Store hook results in database."""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    timestamp = datetime.now().isoformat()
    
    # Clear any previous results for this audit
    cursor.execute("DELETE FROM delivery_gate_runs WHERE audit_id = ?", (audit_id,))
    
    # Store new results
    for hook_name, result in results.items():
        cursor.execute("""
            INSERT INTO delivery_gate_runs (audit_id, hook_name, status, output, timestamp, exit_code)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (audit_id, hook_name, result['status'], result['output'], timestamp, result['exit_code']))
    
    conn.commit()
    conn.close()

def print_summary_table(results):
    """Print a summary table of all hook results."""
    print(f"\n📊 DELIVERY GATE SUMMARY")
    print(f"=" * 60)
    
    passed = sum(1 for r in results.values() if r['status'] == 'PASS')
    total = len(results)
    
    print(f"Status: {passed}/{total} hooks passed")
    print()
    
    # Table header
    print(f"{'Hook':<30} {'Status':<10} {'Exit Code':<10}")
    print("-" * 60)
    
    # Table rows
    for hook_name, result in results.items():
        status_icon = {'PASS': '✅', 'FAIL': '❌', 'ERROR': '💥', 'TIMEOUT': '⏰'}
        icon = status_icon.get(result['status'], '❓')
        print(f"{hook_name[:29]:<30} {icon} {result['status']:<7} {result['exit_code']:<10}")
    
    print()

def main():
    parser = argparse.ArgumentParser(description='Run all QA hooks for audit delivery gate')
    parser.add_argument('--audit-id', type=int, required=True, help='Audit ID to run hooks for')
    parser.add_argument('--db', default='data/rankings.db', help='Database path')
    parser.add_argument('--guide', help='Override guide file path')
    parser.add_argument('--crawl', help='Override crawl directory path')
    args = parser.parse_args()
    
    print(f"🚪 DELIVERY GATE - Audit {args.audit_id}")
    print(f"=" * 60)
    
    # Resolve paths
    try:
        paths = resolve_audit_paths(args.audit_id, args.db)
        
        # Apply overrides
        if args.guide:
            paths['guide_path'] = args.guide
        if args.crawl:
            paths['crawl_dir'] = args.crawl
        
        print(f"Domain: {paths['domain']}")
        print(f"Guide: {paths['guide_path'] or 'NOT FOUND'}")  
        print(f"Crawl: {paths['crawl_dir'] or 'NOT FOUND'}")
        print(f"Audit Data: {paths['audit_data_dir'] or 'NOT FOUND'}")
        
        # Validate paths
        issues = validate_paths(paths)
        if issues:
            print(f"\n❌ PATH VALIDATION FAILED:")
            for issue in issues:
                print(f"  • {issue}")
            return 1
        
    except Exception as e:
        print(f"❌ ERROR: Could not resolve paths: {e}")
        return 1
    
    # Run all hooks
    results = {}
    failed_hooks = []
    
    for hook in HOOKS:
        result = run_hook(hook, args.audit_id, paths, args.db)
        results[hook['name']] = result
        
        if result['status'] != 'PASS':
            failed_hooks.append(hook['name'])
    
    # Store results in database
    store_results(args.audit_id, results, args.db)
    
    # Print summary
    print_summary_table(results)
    
    # Final verdict
    if failed_hooks:
        print(f"🚫 DELIVERY BLOCKED")
        print(f"Failed hooks ({len(failed_hooks)}): {', '.join(failed_hooks)}")
        print()
        print("Fix the above issues and re-run delivery gate before generating deliverables.")
        return 1
    else:
        print(f"✅ DELIVERY APPROVED")
        print(f"All {len(HOOKS)} QA hooks passed. Safe to generate deliverables.")
        return 0

if __name__ == '__main__':
    sys.exit(main())