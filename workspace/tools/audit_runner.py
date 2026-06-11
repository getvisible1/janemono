#!/usr/bin/env python3
"""
Audit Runner v2.1 (2026-03-23)
Orchestrates complete audit workflow — loads steps from audit_registry.json (single source of truth)
"""

import sys
import os
import argparse
import sqlite3
import uuid
import subprocess
import time
import json
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any

# Ensure UTF-8 encoding
sys.stdout.reconfigure(encoding='utf-8')

# Load steps from audit_registry.json (single source of truth)
# Managed by tools/pipeline_manager.py — do NOT hardcode steps here
def _load_steps_from_registry():
    """Load audit steps from audit_registry.json"""
    registry_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'audit_registry.json')
    if not os.path.exists(registry_path):
        # Fallback: check workspace root
        registry_path = os.path.join(os.getcwd(), 'audit_registry.json')
    
    if not os.path.exists(registry_path):
        print(f"[FAIL] FATAL: audit_registry.json not found. Run: python tools/pipeline_manager.py validate")
        sys.exit(1)
    
    with open(registry_path, 'r', encoding='utf-8') as f:
        registry = json.load(f)
    
    # Convert registry format to runner format, only active steps
    steps = []
    for i, step in enumerate(registry.get('steps', []), 1):
        if not step.get('active', True):
            continue
        steps.append({
            'name': step['name'],
            'phase': step.get('phase', 1),
            'display_name': step['display_name'],
            'order': step.get('order', i),
            'time_estimate_min': step.get('time_estimate_min', 5),
            'required': step.get('required', True),
            'depends_on': step.get('depends_on', []),
            'command': step.get('command'),
            'execution': step.get('execution', 'subprocess'),
        })
    
    return sorted(steps, key=lambda x: x['order'])

STEPS = _load_steps_from_registry()

_REMOVED_HARDCODED_STEPS = [
    # Phase 1: Data Collection (parallel where possible)
    {
        'name': 'crawl',
        'phase': 1,
        'display_name': 'Full site crawl',
        'order': 1,
        'time_estimate_min': 15,
        'required': True,
        'depends_on': [],
        'command': 'python skills/seo-crawler/crawl.py {domain} --max-pages 0 --output {crawl_path}'
    },
    {
        'name': 'gsc_pull',
        'phase': 1,
        'display_name': 'GSC data pull',
        'order': 2,
        'time_estimate_min': 2,
        'required': True,
        'depends_on': [],
        'command': 'python tools/gsc_smart_pull.py --client {client} --max-rows 500000'
    },
    {
        'name': 'ga4_pull',
        'phase': 1,
        'display_name': 'GA4 traffic pull',
        'order': 3,
        'time_estimate_min': 2,
        'required': False,
        'depends_on': [],
        'command': 'python tools/ga4_pull_to_db.py --client {client} --months 3'
    },
    {
        'name': 'aa_rankings',
        'phase': 1,
        'display_name': 'AA rankings pull',
        'order': 4,
        'time_estimate_min': 2,
        'required': True,
        'depends_on': [],
        'command': 'python skills/aa-ranking-pull/pull_rankings.py --campaign {campaign_id}'
    },
    {
        'name': 'pagespeed',
        'phase': 1,
        'display_name': 'PageSpeed / Core Web Vitals',
        'order': 5,
        'time_estimate_min': 30,
        'required': True,
        'depends_on': ['crawl'],
        'command': 'python tools/pagespeed_check.py --crawl {crawl_path} --top 30 --audit-id {audit_id} --output {output_dir}/{client}-pagespeed.json'
    },
    
    # Phase 2: Technical Analysis
    {
        'name': 'technical_seo',
        'phase': 2,
        'display_name': 'Technical SEO check',
        'order': 6,
        'time_estimate_min': 3,
        'required': True,
        'depends_on': ['crawl'],
        'command': 'python tools/technical_seo_check.py --crawl {crawl_path} --audit-id {audit_id} --client {client}'
    },
    {
        'name': 'schema_verification',
        'phase': 2,
        'display_name': 'Schema verification',
        'order': 7,
        'time_estimate_min': 3,
        'required': True,
        'depends_on': ['crawl'],
        'command': 'python skills/schema-verification/verify_schema.py --crawl {crawl_path} --audit-id {audit_id}'
    },
    {
        'name': 'redirect_check',
        'phase': 2,
        'display_name': 'Redirect check',
        'order': 8,
        'time_estimate_min': 5,
        'required': True,
        'depends_on': ['crawl'],
        'command': 'python tools/redirect_analyzer.py --crawl {crawl_path} --audit-id {audit_id} --client {client}'
    },
    {
        'name': 'redirect_mapper',
        'phase': 2,
        'display_name': 'Redirect mapper',
        'order': 9,
        'time_estimate_min': 3,
        'required': True,
        'depends_on': ['crawl'],
        'command': 'python tools/redirect_mapper.py --crawl {crawl_path} --audit-id {audit_id} --client {client}'
    },
    {
        'name': 'sitemap_audit',
        'phase': 2,
        'display_name': 'Sitemap audit',
        'order': 10,
        'time_estimate_min': 2,
        'required': True,
        'depends_on': ['crawl'],
        'command': None,  # Derived from crawl data — analyze sitemap vs crawled vs indexed URLs
        'execution': 'llm'
    },
    {
        'name': 'image_optimization',
        'phase': 2,
        'display_name': 'Image optimization audit',
        'order': 11,
        'time_estimate_min': 3,
        'required': True,
        'depends_on': ['crawl'],
        'command': None,  # Derived from crawl data — file sizes, formats, alt text, lazy loading
        'execution': 'llm'
    },
    {
        'name': 'gsc_url_inspection',
        'phase': 2,
        'display_name': 'GSC URL inspection',
        'order': 12,
        'time_estimate_min': 45,
        'required': False,
        'depends_on': ['crawl'],
        'command': 'python skills/gsc-url-inspection/gsc_inspect.py --domain {domain} --property {gsc_property} --campaign-id {campaign_id} --account {gsc_account} --crawl {crawl_path}'
    },
    
    # Phase 3: Content & Structure Analysis
    {
        'name': 'content_uniqueness',
        'phase': 3,
        'display_name': 'Content uniqueness check',
        'order': 13,
        'time_estimate_min': 3,
        'required': True,
        'depends_on': ['crawl'],
        'command': 'python tools/content_uniqueness_check.py --crawl {crawl_path} --client {client} --campaign-id {campaign_id}'
    },
    {
        'name': 'thin_content',
        'phase': 3,
        'display_name': 'Thin content detection',
        'order': 14,
        'time_estimate_min': 2,
        'required': True,
        'depends_on': ['crawl'],
        'command': None,  # Analyze crawl data for pages <300 words, high boilerplate ratio
        'execution': 'llm'
    },
    {
        'name': 'content_freshness',
        'phase': 3,
        'display_name': 'Content freshness / decay',
        'order': 15,
        'time_estimate_min': 3,
        'required': True,
        'depends_on': ['crawl', 'gsc_pull'],
        'command': None,  # Cross-reference last-modified headers with GSC impression trends
        'execution': 'llm'
    },
    {
        'name': 'blog_detection',
        'phase': 3,
        'display_name': 'Blog detection',
        'order': 16,
        'time_estimate_min': 2,
        'required': True,
        'depends_on': ['crawl'],
        'command': 'python skills/blog-identification/detect_blog.py --crawl {crawl_path} --audit-id {audit_id} --client {client}'
    },
    {
        'name': 'widget_detection',
        'phase': 3,
        'display_name': 'Widget detection',
        'order': 17,
        'time_estimate_min': 2,
        'required': True,
        'depends_on': ['crawl'],
        'command': 'python tools/widget_detector.py --crawl {crawl_path} --audit-id {audit_id} --client {client}'
    },
    {
        'name': 'content_disposition',
        'phase': 3,
        'display_name': 'Content disposition',
        'order': 18,
        'time_estimate_min': 5,
        'required': True,
        'depends_on': ['crawl', 'content_uniqueness'],
        'command': 'python tools/content_disposition.py --crawl {crawl_path} --audit-id {audit_id} --client {client}'
    },
    {
        'name': 'discover_audit',
        'phase': 3,
        'display_name': 'Google Discover audit',
        'order': 19,
        'time_estimate_min': 5,
        'required': True,
        'depends_on': ['crawl'],
        'command': None,  # Uses discover audit skill — needs LLM analysis
        'execution': 'llm'
    },
    
    # Phase 4: Keyword & Ranking Analysis
    {
        'name': 'keyword_mapping',
        'phase': 4,
        'display_name': 'Keyword mapping',
        'order': 20,
        'time_estimate_min': 5,
        'required': True,
        'depends_on': ['crawl', 'gsc_pull', 'aa_rankings'],
        'command': 'python skills/keyword-page-mapper/map_keywords.py --crawl {crawl_path} --audit-id {audit_id} --client {client} --campaign-id {campaign_id}'
    },
    {
        'name': 'cannibalization',
        'phase': 4,
        'display_name': 'Cannibalization check',
        'order': 21,
        'time_estimate_min': 3,
        'required': True,
        'depends_on': ['keyword_mapping'],
        'command': None,  # Derived from keyword mapping — pages competing for same terms
        'execution': 'llm'
    },
    {
        'name': 'consolidation',
        'phase': 4,
        'display_name': 'Consolidation analysis',
        'order': 22,
        'time_estimate_min': 3,
        'required': True,
        'depends_on': ['cannibalization', 'content_uniqueness'],
        'command': 'python skills/page-consolidation-analyzer/analyze.py --crawl {crawl_path} --audit-id {audit_id} --client {client}'
    },
    {
        'name': 'featured_snippets',
        'phase': 4,
        'display_name': 'Featured snippet opportunities',
        'order': 23,
        'time_estimate_min': 3,
        'required': True,
        'depends_on': ['gsc_pull', 'aa_rankings'],
        'command': None,  # Analyze GSC data for pages ranking 2-10 with P0 formatting potential
        'execution': 'llm'
    },
    
    # Phase 5: Entity & Semantic Analysis
    {
        'name': 'entity_analysis',
        'phase': 5,
        'display_name': 'Entity analysis',
        'order': 24,
        'time_estimate_min': 15,
        'required': True,
        'depends_on': ['crawl'],
        'command': 'python tools/entity_analyzer.py full --urls {top_urls} --cache {output_dir}/{client}-entity-graph.json --output {output_dir}/{client}-entities.json'
    },
    {
        'name': 'semantic_audit',
        'phase': 5,
        'display_name': 'Semantic audit',
        'order': 25,
        'time_estimate_min': 15,
        'required': True,
        'depends_on': ['crawl', 'entity_analysis'],
        'command': None,  # LLM-driven semantic audit — triples, entity coverage, brand signals
        'execution': 'llm'
    },
    {
        'name': 'linguistic_context',
        'phase': 5,
        'display_name': 'Linguistic context map',
        'order': 26,
        'time_estimate_min': 10,
        'required': True,
        'depends_on': ['crawl'],
        'command': 'python tools/linguistic_context_mapper.py --crawl {crawl_path} --audit-id {audit_id} --client {client}'
    },
    {
        'name': 'topical_authority',
        'phase': 5,
        'display_name': 'Topical authority mapping',
        'order': 27,
        'time_estimate_min': 5,
        'required': True,
        'depends_on': ['crawl', 'keyword_mapping'],
        'command': None,  # Analyze hub/spoke content architecture, topic cluster coverage
        'execution': 'llm'
    },
    
    # Phase 6: Link & Architecture Analysis
    {
        'name': 'pagerank',
        'phase': 6,
        'display_name': 'PageRank / internal link equity',
        'order': 28,
        'time_estimate_min': 5,
        'required': True,
        'depends_on': ['crawl'],
        'command': 'python skills/pagerank-power-series/pagerank.py --crawl {crawl_path} --audit-id {audit_id} --output {output_dir}/{client}-pagerank.json'
    },
    {
        'name': 'internal_link_depth',
        'phase': 6,
        'display_name': 'Internal link depth analysis',
        'order': 29,
        'time_estimate_min': 3,
        'required': True,
        'depends_on': ['crawl'],
        'command': None,  # Analyze crawl graph for pages >3 clicks from homepage
        'execution': 'llm'
    },
    {
        'name': 'orphan_pages',
        'phase': 6,
        'display_name': 'Orphan page detection',
        'order': 30,
        'time_estimate_min': 3,
        'required': True,
        'depends_on': ['crawl', 'gsc_pull'],
        'command': None,  # Cross-reference sitemap + crawl + GSC for pages with zero internal links
        'execution': 'llm'
    },
    {
        'name': 'backlink_profile',
        'phase': 6,
        'display_name': 'Backlink profile analysis',
        'order': 31,
        'time_estimate_min': 5,
        'required': True,
        'depends_on': ['aa_rankings'],
        'command': None,  # Pull AA backlink data, analyze anchor distribution, toxic %, referring domains
        'execution': 'llm'
    },
    
    # Phase 7: Quality & Scoring
    {
        'name': 'qrg_scoring',
        'phase': 7,
        'display_name': 'QRG scoring',
        'order': 32,
        'time_estimate_min': 10,
        'required': True,
        'depends_on': ['crawl'],
        'command': None,  # LLM-driven E-E-A-T scoring per page
        'execution': 'llm'
    },
    {
        'name': 'geo_scoring',
        'phase': 7,
        'display_name': 'GEO scoring',
        'order': 33,
        'time_estimate_min': 10,
        'required': True,
        'depends_on': ['crawl'],
        'command': None,  # LLM-driven generative search readiness scoring
        'execution': 'llm'
    },
    {
        'name': 'abcd_scoring',
        'phase': 7,
        'display_name': 'ABCD creative scorer',
        'order': 34,
        'time_estimate_min': 5,
        'required': False,
        'depends_on': ['crawl'],
        'command': 'python tools/abcd_scorer.py --crawl {crawl_path} --audit-id {audit_id} --client {client}'
    },
    {
        'name': 'unified_gap',
        'phase': 7,
        'display_name': 'Unified gap analysis',
        'order': 35,
        'time_estimate_min': 5,
        'required': True,
        'depends_on': ['keyword_mapping', 'entity_analysis', 'semantic_audit', 'pagerank'],
        'command': 'python tools/unified_gap_analyzer.py --crawl {crawl_path} --audit-id {audit_id} --client {client} --campaign-id {campaign_id}'
    },
    
    # Phase 8: Competitive Context
    {
        'name': 'competitor_serp',
        'phase': 8,
        'display_name': 'Competitor SERP analysis',
        'order': 36,
        'time_estimate_min': 10,
        'required': True,
        'depends_on': ['keyword_mapping'],
        'command': None,  # SERP scraping + ranking data — who owns positions 1-5
        'execution': 'llm'
    },
]  # End of removed hardcoded steps — kept as dead code reference, not used

class AuditRunner:
    def __init__(self, db_path: str = 'data/rankings.db'):
        self.db_path = db_path
        self.init_database()
        
    def init_database(self):
        """Initialize the audit_runs table"""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS audit_runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT NOT NULL,
                    audit_id TEXT NOT NULL,
                    client_name TEXT NOT NULL,
                    campaign_id TEXT,
                    step_name TEXT NOT NULL,
                    step_order INTEGER NOT NULL,
                    phase INTEGER NOT NULL,
                    status TEXT DEFAULT 'pending',
                    started_at TEXT,
                    completed_at TEXT,
                    duration_seconds REAL,
                    error_message TEXT,
                    output_summary TEXT,
                    created_at TEXT DEFAULT (datetime('now'))
                )
            """)
            conn.commit()

    def ensure_tool_runs_table(self):
        """Ensure tool_runs table has timing fields for start/end tracking."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS tool_runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    audit_id INTEGER,
                    tool_name TEXT,
                    status TEXT,
                    rows_produced INTEGER,
                    started_at TEXT,
                    completed_at TEXT,
                    notes TEXT,
                    campaign_id INTEGER,
                    expected_rows INTEGER,
                    phase TEXT,
                    verification_time TEXT
                )
            """)

            # Add any missing columns defensively
            existing = {row[1] for row in conn.execute("PRAGMA table_info(tool_runs)")}
            needed = {
                "started_at": "TEXT",
                "completed_at": "TEXT",
                "notes": "TEXT",
                "campaign_id": "INTEGER",
                "expected_rows": "INTEGER",
                "phase": "TEXT",
                "verification_time": "TEXT",
            }
            for col, col_type in needed.items():
                if col not in existing:
                    try:
                        conn.execute(f"ALTER TABLE tool_runs ADD COLUMN {col} {col_type}")
                    except sqlite3.Error:
                        pass
            conn.commit()

    def log_tool_run_start(self, audit_id: int, campaign_id: int, tool_name: str, phase: int) -> Optional[int]:
        """Insert a tool_runs row when a step starts; returns row id."""
        try:
            self.ensure_tool_runs_table()
            with sqlite3.connect(self.db_path) as conn:
                cur = conn.execute(
                    """
                    INSERT INTO tool_runs (audit_id, campaign_id, tool_name, status, started_at, phase)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        audit_id,
                        campaign_id,
                        tool_name,
                        "running",
                        datetime.now().isoformat(timespec="seconds"),
                        str(phase),
                    ),
                )
                conn.commit()
                return cur.lastrowid
        except Exception:
            return None

    def log_tool_run_end(self, row_id: Optional[int], status: str, rows_produced: Optional[int], notes: Optional[str] = None):
        """Update tool_runs row with end time + results."""
        if not row_id:
            return
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                UPDATE tool_runs
                SET status = ?, rows_produced = ?, completed_at = ?, notes = ?
                WHERE id = ?
                """,
                (
                    status,
                    rows_produced,
                    datetime.now().isoformat(timespec="seconds"),
                    notes,
                    row_id,
                ),
            )
            conn.commit()
    
    def get_latest_run(self, client_name: str) -> Optional[str]:
        """Get the latest run_id for a client"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute("""
                SELECT run_id FROM audit_runs 
                WHERE client_name = ? 
                ORDER BY created_at DESC 
                LIMIT 1
            """, (client_name,))
            row = cursor.fetchone()
            return row[0] if row else None
    
    def get_run_status(self, run_id: str) -> List[Dict[str, Any]]:
        """Get status of all steps in a run"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute("""
                SELECT step_name, step_order, phase, status, started_at, completed_at, duration_seconds, error_message
                FROM audit_runs 
                WHERE run_id = ? 
                ORDER BY step_order
            """, (run_id,))
            
            columns = [desc[0] for desc in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]
    
    def update_step_status(self, run_id: str, step_name: str, status: str, 
                          started_at: str = None, completed_at: str = None, 
                          duration_seconds: float = None, error_message: str = None,
                          output_summary: str = None):
        """Update step status in database"""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                UPDATE audit_runs 
                SET status = ?, started_at = ?, completed_at = ?, 
                    duration_seconds = ?, error_message = ?, output_summary = ?
                WHERE run_id = ? AND step_name = ?
            """, (status, started_at, completed_at, duration_seconds, 
                  error_message, output_summary, run_id, step_name))
            conn.commit()
    
    def create_run(self, client_name: str, campaign_id: str, audit_id: str, skip_steps: List[str] = None) -> str:
        """Create a new audit run with all steps"""
        run_id = str(uuid.uuid4())[:8]
        skip_steps = skip_steps or []
        
        with sqlite3.connect(self.db_path) as conn:
            for step in STEPS:
                status = 'skipped' if step['name'] in skip_steps else 'pending'
                conn.execute("""
                    INSERT INTO audit_runs (run_id, audit_id, client_name, campaign_id, step_name, step_order, phase, status)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, (run_id, audit_id, client_name, campaign_id, step['name'], step['order'], step['phase'], status))
            conn.commit()
        
        return run_id
    
    def show_plan(self, client_name: str, campaign_id: str, audit_id: str, skip_steps: List[str] = None):
        """Show execution plan with time estimates grouped by phase"""
        skip_steps = skip_steps or []
        total_time = 0
        
        print(f"\n[TARGET] AUDIT EXECUTION PLAN: {client_name}")
        print(f"Campaign ID: {campaign_id}")
        print(f"Audit ID: {audit_id}")
        print("═" * 70)
        
        # Group by phases
        phases = {}
        for step in STEPS:
            if step['phase'] not in phases:
                phases[step['phase']] = []
            phases[step['phase']].append(step)
        
        phase_names = {
            1: "Phase 1: Data Collection",
            2: "Phase 2: Technical Analysis", 
            3: "Phase 3: Content & Structure Analysis",
            4: "Phase 4: Keyword & Ranking Analysis",
            5: "Phase 5: Entity & Semantic Analysis",
            6: "Phase 6: Link & Architecture Analysis",
            7: "Phase 7: Quality & Scoring",
            8: "Phase 8: Competitive Context"
        }
        
        for phase_num in sorted(phases.keys()):
            print(f"\n[LIST] {phase_names[phase_num]}")
            print("─" * 40)
            
            for step in sorted(phases[phase_num], key=lambda x: x['order']):
                status_icon = "⏭️" if step['name'] in skip_steps else "⏳"
                required_text = "REQUIRED" if step['required'] else "optional"
                deps_text = f" (depends: {', '.join(step['depends_on'])})" if step['depends_on'] else ""
                execution_text = f" [LLM]" if step.get('execution') == 'llm' else ""
                
                if step['name'] not in skip_steps:
                    total_time += step['time_estimate_min']
                
                print(f"{status_icon} Step {step['order']:2d}: {step['display_name']:<30} (~{step['time_estimate_min']:2d} min) [{required_text}]{execution_text}{deps_text}")
        
        print("\n" + "═" * 70)
        print(f"[CHART] Total estimated time: {total_time} minutes ({total_time/60:.1f} hours)")
        if skip_steps:
            print(f"🚫 Skipping steps: {', '.join(skip_steps)}")
        print()
    
    def show_status(self, client_name: str):
        """Show status of latest audit run grouped by phase"""
        run_id = self.get_latest_run(client_name)
        if not run_id:
            print(f"[FAIL] No audit runs found for {client_name}")
            return
        
        steps = self.get_run_status(run_id)
        if not steps:
            print(f"[FAIL] No steps found for run {run_id}")
            return
        
        print(f"\n[LIST] AUDIT STATUS: {client_name} (run {run_id})")
        print("═" * 70)
        
        # Group by phases
        phases = {}
        for step in steps:
            if step['phase'] not in phases:
                phases[step['phase']] = []
            phases[step['phase']].append(step)
        
        phase_names = {
            1: "Phase 1: Data Collection",
            2: "Phase 2: Technical Analysis", 
            3: "Phase 3: Content & Structure Analysis",
            4: "Phase 4: Keyword & Ranking Analysis",
            5: "Phase 5: Entity & Semantic Analysis",
            6: "Phase 6: Link & Architecture Analysis",
            7: "Phase 7: Quality & Scoring",
            8: "Phase 8: Competitive Context"
        }
        
        for phase_num in sorted(phases.keys()):
            print(f"\n[LIST] {phase_names[phase_num]}")
            print("─" * 40)
            
            for step in sorted(phases[phase_num], key=lambda x: x['step_order']):
                status = step['status']
                step_name = next(s['display_name'] for s in STEPS if s['name'] == step['step_name'])
                
                if status == 'completed':
                    duration = f"({step['duration_seconds']:.0f}s)" if step['duration_seconds'] else ""
                    print(f"[OK] {step_name:<30} completed  {duration}")
                elif status == 'running':
                    started = datetime.fromisoformat(step['started_at']) if step['started_at'] else datetime.now()
                    elapsed = datetime.now() - started
                    print(f"[REFRESH] {step_name:<30} running    (started {elapsed.total_seconds()/60:.0f}m ago)")
                elif status == 'failed':
                    print(f"[FAIL] {step_name:<30} failed     ({step['error_message'][:30] if step['error_message'] else 'unknown error'})")
                elif status == 'skipped':
                    print(f"⏭️ {step_name:<30} skipped")
                else:  # pending
                    print(f"⏳ {step_name:<30} pending")
        
        print()
    
    def check_dependencies(self, step_name: str, run_id: str) -> bool:
        """Check if all dependencies for a step are completed"""
        step = next(s for s in STEPS if s['name'] == step_name)
        if not step['depends_on']:
            return True
        
        with sqlite3.connect(self.db_path) as conn:
            for dep in step['depends_on']:
                cursor = conn.execute("""
                    SELECT status FROM audit_runs 
                    WHERE run_id = ? AND step_name = ?
                """, (run_id, dep))
                row = cursor.fetchone()
                if not row or row[0] != 'completed':
                    return False
        return True
    
    def get_template_vars(self, client_name: str, campaign_id: str, audit_id: str) -> Dict[str, str]:
        """Get template variables for command substitution"""
        # Try to read client context first
        context_path = f"clients/{client_name}/CONTEXT.md"
        domain = None
        gsc_property = None
        gsc_account = None
        
        if os.path.exists(context_path):
            try:
                with open(context_path, 'r', encoding='utf-8') as f:
                    content = f.read()
                    # Extract domain from context (basic parsing)
                    for line in content.split('\n'):
                        if 'domain:' in line.lower():
                            domain = line.split(':', 1)[1].strip()
                        elif 'gsc_property:' in line.lower():
                            gsc_property = line.split(':', 1)[1].strip()
                        elif 'gsc_account:' in line.lower():
                            gsc_account = line.split(':', 1)[1].strip()
            except Exception as e:
                print(f"Warning: Could not read context file {context_path}: {e}")
        
        # Try client_config DB table if context file didn't provide domain
        if not domain:
            try:
                with sqlite3.connect(self.db_path) as conn:
                    cursor = conn.execute("""
                        SELECT config_value FROM client_config 
                        WHERE client_name = ? AND config_key = 'domain'
                    """, (client_name,))
                    row = cursor.fetchone()
                    if row:
                        domain = row[0]
            except Exception:
                pass  # Table might not exist
        
        # Fallbacks
        if not domain:
            domain = f"{client_name.replace('-', '')}.com"
        if not gsc_property:
            gsc_property = f"https://{domain}/"
        if not gsc_account:
            gsc_account = 'default'
        
        # Set up paths
        output_dir = f"clients/{client_name}/audit-data"
        crawl_path = f"{output_dir}/{client_name}-audit-crawl.json"
        
        # Create output directory if it doesn't exist
        os.makedirs(output_dir, exist_ok=True)
        
        return {
            'client': client_name,
            'campaign_id': campaign_id,
            'audit_id': audit_id,
            'domain': domain,
            'output_dir': output_dir,
            'crawl_path': crawl_path,
            'gsc_property': gsc_property,
            'gsc_account': gsc_account,
            'top_urls': 'placeholder'  # Will be populated from crawl data
        }
    
    def execute_step(self, step: Dict[str, Any], run_id: str, template_vars: Dict[str, str]) -> bool:
        """Execute a single step"""
        step_name = step['name']
        print(f"\n[REFRESH] Starting: {step['display_name']}", flush=True)
        
        # Update status to running
        start_time = datetime.now()
        self.update_step_status(run_id, step_name, 'running', 
                               started_at=start_time.isoformat())

        run_log_id = self.log_tool_run_start(
            audit_id=int(template_vars.get('audit_id')),
            campaign_id=int(template_vars.get('campaign_id')),
            tool_name=step_name,
            phase=step.get('phase', 1),
        )
        
        try:
            if step['command']:
                # Execute command via subprocess (PowerShell-compatible)
                command = step['command'].format(**template_vars)
                print(f"   Command: {command}", flush=True)
                
                # Use semicolon for chaining instead of &&
                result = subprocess.run(command, shell=True, capture_output=True, 
                                      text=True, cwd=os.getcwd())
                
                if result.returncode == 0:
                    # Parse JSON summary from last line of stdout (interface standard)
                    end_time = datetime.now()
                    duration = (end_time - start_time).total_seconds()
                    
                    status = 'completed'
                    rows_inserted = None
                    error_message = None
                    
                    if result.stdout.strip():
                        lines = result.stdout.strip().split('\n')
                        last_line = lines[-1].strip()
                        
                        try:
                            # Try to parse JSON summary
                            summary = json.loads(last_line)
                            rows_inserted = summary.get('rows_inserted', 0)
                            summary_status = summary.get('status', 'ok')
                            
                            # Check for failure conditions per interface standard
                            if rows_inserted == 0 or summary_status == 'error':
                                status = 'failed'
                                error_message = summary.get('error', 'No rows inserted or status error')
                                print(f"[FAIL] Tool reported failure: {error_message}", flush=True)
                            else:
                                print(f"[OK] Tool success: {rows_inserted} rows inserted", flush=True)
                                
                        except (json.JSONDecodeError, ValueError):
                            # Not a JSON summary - treat as legacy tool
                            print(f"[OK] Legacy tool (no JSON summary)", flush=True)
                    
                    output_summary = f"Exit code: {result.returncode}"
                    if rows_inserted is not None:
                        output_summary += f" | Rows: {rows_inserted}"
                    if result.stdout.strip():
                        output_summary += f" | Output: {result.stdout[:100]}..."
                    
                    self.update_step_status(run_id, step_name, status,
                                          completed_at=end_time.isoformat(),
                                          duration_seconds=duration,
                                          output_summary=output_summary,
                                          error_message=error_message)
                    
                    if status == 'completed':
                        self.log_tool_run_end(run_log_id, 'completed', rows_inserted)
                        print(f"[OK] Step completed in {duration:.0f}s", flush=True)
                        return True
                    else:
                        self.log_tool_run_end(run_log_id, 'failed', rows_inserted, error_message)
                        print(f"[FAIL] Step failed despite exit code 0: {error_message}", flush=True)
                        return False
                else:
                    # Command failed
                    error_msg = f"Exit code: {result.returncode}"
                    if result.stderr.strip():
                        error_msg += f" | {result.stderr[:200]}"
                    
                    self.update_step_status(run_id, step_name, 'failed',
                                          error_message=error_msg)

                    self.log_tool_run_end(run_log_id, 'failed', None, error_msg)
                    
                    print(f"[FAIL] Command failed: {error_msg}", flush=True)
                    print("   Continuing to next step...", flush=True)
                    return False
            else:
                # LLM-driven step - mark for manual analysis
                execution_type = step.get('execution', 'manual')
                if execution_type == 'llm':
                    print(f"   [LLM ANALYSIS REQUIRED] {step_name} — flagged for LLM-driven analysis", flush=True)
                    status_msg = "LLM analysis required"
                else:
                    print(f"   [MANUAL] {step_name} — manual implementation needed", flush=True)
                    status_msg = "Manual step - implementation needed"
                
                end_time = datetime.now()
                duration = (end_time - start_time).total_seconds()
                self.update_step_status(run_id, step_name, 'skipped',
                                      completed_at=end_time.isoformat(),
                                      duration_seconds=duration,
                                      output_summary=status_msg)

                self.log_tool_run_end(run_log_id, 'skipped', None, status_msg)
                
                return True
                
        except Exception as e:
            # Unexpected error
            error_msg = f"Exception: {str(e)[:200]}"
            self.update_step_status(run_id, step_name, 'failed',
                                  error_message=error_msg)

            self.log_tool_run_end(run_log_id, 'failed', None, error_msg)
            
            print(f"[FAIL] Unexpected error: {error_msg}", flush=True)
            print("   Continuing to next step...", flush=True)
            return False
    
    def run_audit(self, client_name: str, campaign_id: str, audit_id: str, skip_steps: List[str] = None, resume: bool = False):
        """Execute the full audit workflow"""
        skip_steps = skip_steps or []
        
        if resume:
            run_id = self.get_latest_run(client_name)
            if not run_id:
                print(f"[FAIL] No previous runs found for {client_name}")
                return
            print(f"[REFRESH] Resuming audit run: {run_id}")
        else:
            # Create new run
            run_id = self.create_run(client_name, campaign_id, audit_id, skip_steps)
            print(f"[ROCKET] Created new audit run: {run_id}")
        
        # Get template variables
        template_vars = self.get_template_vars(client_name, campaign_id, audit_id)
        
        # Get current step states
        step_states = {s['step_name']: s for s in self.get_run_status(run_id)}
        
        # Execute steps in order
        completed_steps = 0
        total_steps = len([s for s in STEPS if s['name'] not in skip_steps])
        
        for step in sorted(STEPS, key=lambda x: x['order']):
            step_name = step['name']
            current_status = step_states.get(step_name, {}).get('status', 'pending')
            
            # Skip if already completed or explicitly skipped
            if current_status in ['completed', 'skipped']:
                if current_status == 'completed':
                    completed_steps += 1
                continue
            
            # Check dependencies
            if not self.check_dependencies(step_name, run_id):
                print(f"⏳ Skipping {step['display_name']} - dependencies not met")
                continue
            
            # Execute step
            success = self.execute_step(step, run_id, template_vars)
            
            if success and step['name'] not in skip_steps:
                completed_steps += 1
                
                # Show progress
                remaining_steps = [s for s in STEPS[STEPS.index(step)+1:] 
                                 if s['name'] not in skip_steps and 
                                 step_states.get(s['name'], {}).get('status', 'pending') == 'pending']
                
                if remaining_steps:
                    next_step = remaining_steps[0]
                    print(f"[UP] Progress: {completed_steps}/{total_steps} steps complete. Next: {next_step['display_name']} (~{next_step['time_estimate_min']} min)", flush=True)
                else:
                    print(f"[UP] Progress: {completed_steps}/{total_steps} steps complete.", flush=True)
            
            # No interactive prompts - just log and continue on failure
        
        print(f"\n[PARTY] Audit run {run_id} completed!")
        
        # Generate checkpoint table (mandatory per interface standard)
        self.generate_checkpoint_table(audit_id, client_name)
        
        print(f"[CHART] Final status:")
        self.show_status(client_name)

    def generate_checkpoint_table(self, audit_id: str, client_name: str):
        """Generate checkpoint table showing all 36 checks with DB row counts"""
        print("\n" + "="*80)
        print("AUDIT CHECKPOINT TABLE (Interface Standard v1.0)")
        print("="*80)
        print(f"Client: {client_name} | Audit ID: {audit_id}")
        print(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print()
        
        # Load registry for table mapping
        registry_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'audit_registry.json')
        if os.path.exists(registry_path):
            with open(registry_path, 'r', encoding='utf-8') as f:
                registry = json.load(f)
        else:
            print("[FAIL] Could not load audit_registry.json for table mapping")
            return
        
        # Create step to table mapping
        step_to_table = {}
        for step in registry.get('steps', []):
            step_to_table[step['name']] = step.get('db_table', 'unknown')
        
        print(f"{'#':<3} | {'Check':<30} | {'DB Table':<25} | {'Rows':<6} | {'Status':<12}")
        print("-" * 80)
        
        failed_checks = []
        cannot_collect = []
        
        with sqlite3.connect(self.db_path) as conn:
            for i, step in enumerate(STEPS, 1):
                step_name = step['name']
                display_name = step['display_name']
                table_name = step_to_table.get(step_name, 'unknown')
                
                # Get row count from DB
                try:
                    if table_name != 'unknown':
                        cursor = conn.execute(f"SELECT COUNT(*) FROM {table_name} WHERE audit_id = ?", (audit_id,))
                        row_count = cursor.fetchone()[0]
                    else:
                        row_count = 0
                except Exception:
                    row_count = 0
                
                # Determine status
                if row_count > 0:
                    status = "OK"
                elif step.get('required', True):
                    # Check if this step failed in execution
                    try:
                        cursor = conn.execute("""
                            SELECT status FROM audit_runs 
                            WHERE audit_id = ? AND step_name = ?
                            ORDER BY started_at DESC LIMIT 1
                        """, (audit_id, step_name))
                        run_status = cursor.fetchone()
                        if run_status and run_status[0] == 'failed':
                            status = "FAILED"
                            failed_checks.append(f"{display_name} ({table_name})")
                        else:
                            status = "NOT_IN_DB"
                    except Exception:
                        status = "NOT_IN_DB"
                else:
                    status = "CANNOT_COLLECT"
                    cannot_collect.append(f"{display_name} (optional)")
                
                print(f"{i:<3} | {display_name[:30]:<30} | {table_name[:25]:<25} | {row_count:<6} | {status}")
        
        print("-" * 80)
        
        # Summary and warnings
        total_checks = len(STEPS)
        ok_checks = len([s for s in STEPS if step_to_table.get(s['name']) != 'unknown'])
        failed_count = len(failed_checks)
        
        print(f"SUMMARY: {total_checks} total checks")
        if failed_count > 0:
            print(f"[FAIL] {failed_count} FAILED checks - BLOCKING deliverable generation!")
            for check in failed_checks:
                print(f"   - {check}")
        
        if cannot_collect:
            print(f"[WARN] {len(cannot_collect)} checks cannot collect data (optional or missing tools):")
            for check in cannot_collect:
                print(f"   - {check}")
        
        if failed_count == 0:
            print("[OK] All required checks passed - deliverable generation ALLOWED")
        
        print("="*80)

def update_tool_versions():
    """Update tool_versions table with this script"""
    try:
        with sqlite3.connect('data/rankings.db') as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS tool_versions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tool_name TEXT NOT NULL,
                    version TEXT NOT NULL,
                    description TEXT,
                    updated_at TEXT DEFAULT (datetime('now'))
                )
            """)
            
            # Insert or update this tool's version
            conn.execute("""
                INSERT OR REPLACE INTO tool_versions (tool_name, version, description)
                VALUES ('audit_runner', '2.0', 'Complete 36-step audit workflow orchestrator')
            """)
            conn.commit()
    except Exception as e:
        print(f"Warning: Could not update tool_versions: {e}")

def main():
    parser = argparse.ArgumentParser(description='Audit Runner v2.0 - Complete 36-step audit workflow orchestrator')
    parser.add_argument('--client', required=True, help='Client name')
    parser.add_argument('--campaign-id', help='Campaign ID')
    parser.add_argument('--audit-id', help='Audit ID (auto-generated if not provided)')
    parser.add_argument('--output-dir', help='Output directory (default: clients/{client}/audit-data/)')
    parser.add_argument('--resume', action='store_true', help='Resume latest audit run')
    parser.add_argument('--status', action='store_true', help='Show status of latest audit run')
    parser.add_argument('--skip-step', action='append', help='Skip specific step(s)')
    
    args = parser.parse_args()
    
    # Initialize runner
    runner = AuditRunner()
    
    # Handle status command
    if args.status:
        runner.show_status(args.client)
        return
    
    # Generate audit ID if not provided
    audit_id = args.audit_id or str(uuid.uuid4())[:8]
    
    # Validate required args for execution
    if not args.resume and not args.campaign_id:
        print("[FAIL] --campaign-id is required for new audit runs")
        return
    
    skip_steps = args.skip_step or []
    
    # Show plan (no interactive prompts for sub-agent execution)
    if not args.resume:
        runner.show_plan(args.client, args.campaign_id, audit_id, skip_steps)
        print("[ROCKET] Starting audit execution (headless mode)...")
    
    # Execute audit
    runner.run_audit(args.client, args.campaign_id, audit_id, skip_steps, args.resume)
    
    # Update tool versions
    update_tool_versions()

if __name__ == '__main__':
    main()
