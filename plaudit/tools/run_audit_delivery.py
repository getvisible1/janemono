#!/usr/bin/env python3
"""
Audit Delivery Orchestrator
===========================
One command, full pipeline from audit data to implementation document.

Usage:
    python tools/run_audit_delivery.py --audit-id 38
"""

import sqlite3
import argparse
import sys
import subprocess
import os
from datetime import datetime
from pathlib import Path

# Ensure UTF-8 output
sys.stdout.reconfigure(encoding='utf-8')

def main():
    parser = argparse.ArgumentParser(description='Run complete audit delivery pipeline')
    parser.add_argument('--audit-id', type=int, required=True, help='Audit ID')
    parser.add_argument('--db', default='data/rankings.db', help='Database path')
    parser.add_argument('--output-dir', help='Override output directory')
    parser.add_argument('--force', action='store_true', help='Force regeneration of recommendations')
    args = parser.parse_args()
    
    print(f"🚀 Starting audit delivery pipeline for audit {args.audit_id}")
    print(f"   Database: {args.db}")
    print(f"   Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print()
    
    try:
        # Step 0: Validate audit exists and get basic info
        print("Step 0: Validating audit...")
        audit_info = validate_audit(args.db, args.audit_id)
        campaign_id = audit_info['campaign_id']
        domain = audit_info['domain']
        
        print(f"  ✅ Audit {args.audit_id} found")
        print(f"  📊 Campaign ID: {campaign_id}")
        print(f"  🌐 Domain: {domain}")
        
        # Determine output directory
        if args.output_dir:
            output_dir = args.output_dir
        else:
            date_str = datetime.now().strftime('%Y-%m-%d')
            output_dir = f"clients/{domain}-audit-{date_str}"
        
        print(f"  📁 Output directory: {output_dir}")
        os.makedirs(output_dir, exist_ok=True)
        
        # Step 1: URL Normalize + Phantom Purge
        print("\\nStep 1: URL normalization and phantom purge...")
        run_url_normalize(args.audit_id)
        
        # Step 2: Client Validation (optional)
        print("\\nStep 2: Client validation...")
        run_client_validation(args.audit_id, domain)
        
        # Step 3: Pipeline Completeness Check (warning only)
        print("\\nStep 3: Pipeline completeness check...")
        run_pipeline_completeness(args.audit_id)
        
        # Step 4: Re-run audit synthesis
        print("\\nStep 4: Re-running audit synthesis...")
        run_audit_synthesis(args.audit_id, campaign_id, args.db)
        
        # Step 5: Populate recommendations (THE BIG ONE)
        print("\\nStep 5: Populating recommendations...")
        run_populate_recommendations(args.audit_id, args.db, args.force)
        
        # Step 6: Generate implementation guide
        print("\\nStep 6: Generating implementation guide...")
        md_output = os.path.join(output_dir, 'implementation-guide.md')
        run_generate_implementation_guide(args.audit_id, md_output, args.db)
        
        # Step 7: Run quality hooks
        print("\\nStep 7: Running quality hooks...")
        run_quality_hooks(md_output, args.audit_id)
        
        # Step 8: Convert to DOCX
        print("\\nStep 8: Converting to DOCX...")
        docx_output = os.path.join(output_dir, 'implementation-guide.docx')
        run_md_to_docx(md_output, docx_output)
        
        # Step 9: Generate summary
        print("\\nStep 9: Final summary...")
        generate_final_summary(args.audit_id, output_dir, md_output, docx_output)
        
        print("\\n🎉 AUDIT DELIVERY COMPLETE! 🎉")
        print(f"   📁 Output directory: {output_dir}")
        print(f"   📄 Markdown guide: {md_output}")
        print(f"   📋 Word document: {docx_output}")
        
        return 0
        
    except Exception as e:
        print(f"\\n❌ PIPELINE FAILED: {e}")
        import traceback
        traceback.print_exc()
        return 1

def validate_audit(db_path, audit_id):
    """Validate audit exists and get basic info"""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    # Get audit info
    cursor.execute("SELECT * FROM audits WHERE id = ?", (audit_id,))
    audit = cursor.fetchone()
    if not audit:
        conn.close()
        raise ValueError(f"Audit {audit_id} not found in database")
    
    campaign_id = audit['campaign_id']
    
    # Get domain
    cursor.execute("SELECT domain FROM clients WHERE campaign_id = ?", (campaign_id,))
    client_row = cursor.fetchone()
    
    if client_row:
        domain = client_row[0]
    else:
        # Extract from crawl_pages
        cursor.execute("""
            SELECT url FROM crawl_pages 
            WHERE audit_id = ? AND url LIKE 'http%' 
            LIMIT 1
        """, (str(audit_id),))
        url_row = cursor.fetchone()
        
        if url_row:
            url = url_row[0]
            domain = url.split('//')[1].split('/')[0].replace('www.', '')
        else:
            domain = 'unknown.com'
    
    # Check tool_runs
    cursor.execute("SELECT COUNT(*) FROM tool_runs WHERE audit_id = ?", (audit_id,))
    tool_count = cursor.fetchone()[0]
    
    conn.close()
    
    if tool_count == 0:
        raise ValueError(f"No tool runs found for audit {audit_id}")
    
    print(f"  🔧 {tool_count} tools ran for this audit")
    
    return {
        'id': audit_id,
        'campaign_id': campaign_id,
        'domain': domain,
        'tool_count': tool_count
    }

def run_subprocess(cmd, step_name, fail_fast=True, cwd=None):
    """Run subprocess with error handling"""
    print(f"  🏃 Running: {' '.join(cmd)}")
    
    try:
        result = subprocess.run(
            cmd, 
            capture_output=True, 
            text=True, 
            cwd=cwd,
            encoding='utf-8'
        )
        
        if result.returncode == 0:
            print(f"  ✅ {step_name} completed successfully")
            if result.stdout.strip():
                # Print last few lines of output
                stdout_lines = result.stdout.strip().split('\\n')
                for line in stdout_lines[-5:]:
                    if line.strip():
                        print(f"     {line}")
        else:
            print(f"  ❌ {step_name} failed (exit code {result.returncode})")
            if result.stderr:
                print(f"     Error: {result.stderr.strip()}")
            if result.stdout:
                print(f"     Output: {result.stdout.strip()}")
            
            if fail_fast:
                raise subprocess.SubprocessError(f"{step_name} failed: {result.stderr}")
            else:
                print(f"  ⚠️  Continuing despite {step_name} failure...")
        
        return result
        
    except FileNotFoundError:
        if fail_fast:
            raise FileNotFoundError(f"Command not found: {cmd[0]}")
        else:
            print(f"  ⚠️  {step_name} script not found, skipping...")
            return None

def run_url_normalize(audit_id):
    """Step 1: URL normalize + phantom purge"""
    cmd = ['python', 'hooks/url-normalize.py', '--audit-id', str(audit_id), '--fix']
    run_subprocess(cmd, "URL normalization", fail_fast=False)

def run_client_validation(audit_id, domain):
    """Step 2: Client validation"""
    cmd = ['python', 'hooks/client-validation.py', '--audit-id', str(audit_id), '--domain', domain]
    run_subprocess(cmd, "Client validation", fail_fast=False)

def run_pipeline_completeness(audit_id):
    """Step 3: Pipeline completeness check"""
    cmd = ['python', 'hooks/pipeline-completeness.py', '--audit-id', str(audit_id)]
    run_subprocess(cmd, "Pipeline completeness", fail_fast=False)

def run_audit_synthesis(audit_id, campaign_id, db_path):
    """Step 4: Re-run audit synthesis"""
    cmd = ['python', 'tools/audit_synthesis.py', '--audit-id', str(audit_id), '--campaign-id', str(campaign_id)]
    if db_path != 'data/rankings.db':
        cmd.extend(['--db', db_path])
    run_subprocess(cmd, "Audit synthesis", fail_fast=True)

def run_populate_recommendations(audit_id, db_path, force):
    """Step 5: Populate recommendations"""
    cmd = ['python', 'tools/populate_recommendations.py', '--audit-id', str(audit_id), '--db', db_path]
    if force:
        cmd.append('--force')
    run_subprocess(cmd, "Recommendation population", fail_fast=True)

def run_generate_implementation_guide(audit_id, output_path, db_path):
    """Step 6: Generate implementation guide"""
    cmd = ['python', 'tools/generate_implementation_guide.py', 
           '--audit-id', str(audit_id), 
           '--output', output_path, 
           '--db', db_path]
    run_subprocess(cmd, "Implementation guide generation", fail_fast=True)

def run_quality_hooks(md_file, audit_id):
    """Step 7: Run quality hooks"""
    # placement-check.py takes --file FILE
    hook_path = 'hooks/placement-check.py'
    if os.path.exists(hook_path):
        cmd = ['python', hook_path, '--file', md_file]
        run_subprocess(cmd, f"Quality hook: placement-check.py", fail_fast=False)
    
    # source-completeness.py needs --audit-id and --audit-data-dir
    hook_path = 'hooks/source-completeness.py'
    if os.path.exists(hook_path):
        # Use current directory as audit-data-dir (or derive from audit)
        cmd = ['python', hook_path, md_file, '--audit-id', str(audit_id), '--audit-data-dir', '.']
        run_subprocess(cmd, f"Quality hook: source-completeness.py", fail_fast=False)
    
    # pre-delivery.py needs --crawl-dir
    hook_path = 'hooks/pre-delivery.py'
    if os.path.exists(hook_path):
        # Use current directory as crawl-dir (or derive from audit)
        cmd = ['python', hook_path, '--crawl-dir', '.', '--audit-id', str(audit_id)]
        run_subprocess(cmd, f"Quality hook: pre-delivery.py", fail_fast=False)
    
    # Other hooks that take simple file arguments
    simple_hooks = ['no-jargon-check.py', 'no-raw-tables.py']
    
    for hook in simple_hooks:
        hook_path = f'hooks/{hook}'
        if os.path.exists(hook_path):
            cmd = ['python', hook_path, md_file]
            run_subprocess(cmd, f"Quality hook: {hook}", fail_fast=False)
        else:
            print(f"  ⚠️  Quality hook not found: {hook_path}, skipping...")

def run_md_to_docx(md_input, docx_output):
    """Step 8: Convert markdown to DOCX"""
    cmd = ['python', 'tools/md_to_docx.py', md_input, '--output', docx_output]
    run_subprocess(cmd, "Markdown to DOCX conversion", fail_fast=True)

def generate_final_summary(audit_id, output_dir, md_file, docx_file):
    """Step 9: Generate final summary"""
    
    # Count recommendations
    rec_count = 0
    if os.path.exists(md_file):
        with open(md_file, 'r', encoding='utf-8') as f:
            content = f.read()
            rec_count = content.count('###') - content.count('####')  # Rough count
    
    # File sizes
    md_size = os.path.getsize(md_file) if os.path.exists(md_file) else 0
    docx_size = os.path.getsize(docx_file) if os.path.exists(docx_file) else 0
    
    print(f"  📊 Implementation guide stats:")
    print(f"     {rec_count} recommendations")
    print(f"     {md_size:,} bytes (markdown)")
    print(f"     {docx_size:,} bytes (DOCX)")
    
    # Print first 100 lines of markdown for verification
    if os.path.exists(md_file):
        print(f"\\n  👀 First 100 lines of generated guide:")
        print(f"     (File: {md_file})")
        print("     " + "="*50)
        
        with open(md_file, 'r', encoding='utf-8') as f:
            lines = f.readlines()
            for i, line in enumerate(lines[:100]):
                print(f"     {line.rstrip()}")
                if i == 99 and len(lines) > 100:
                    print(f"     ... ({len(lines)} total lines)")
        
        print("     " + "="*50)

if __name__ == '__main__':
    sys.exit(main())