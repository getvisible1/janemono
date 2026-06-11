#!/usr/bin/env python3
"""
Audit Progress Tracker - Visual audit progress tracker that sends Telegram status updates
showing all tools and their completion state.

Usage:
    python tools/audit_progress_tracker.py init --audit-id 37 --client "[REDACTED_NAME] Law" --domain [REDACTED_NAME]law.com
    python tools/audit_progress_tracker.py update --audit-id 37 --tool 1 --status done --result "512 pages"
    python tools/audit_progress_tracker.py status --audit-id 37
"""

import argparse
import sqlite3
import sys

sys.stdout.reconfigure(encoding='utf-8')
from datetime import datetime, timezone
from pathlib import Path

# Add workspace root to path for imports
workspace_root = Path(__file__).parent.parent
sys.path.insert(0, str(workspace_root))

DB_PATH = "data/rankings.db"

# Tool definitions with phases
AUDIT_TOOLS = {
    # Phase 1 - Data Collection
    1: {"name": "Site Crawler", "phase": "Phase 1 - Data Collection", "is_gate": False},
    2: {"name": "Blog Identifier", "phase": "Phase 1 - Data Collection", "is_gate": False},
    3: {"name": "Technical SEO Check", "phase": "Phase 1 - Data Collection", "is_gate": False},
    4: {"name": "AA Rankings Pull", "phase": "Phase 1 - Data Collection", "is_gate": False},
    5: {"name": "GSC Pull", "phase": "Phase 1 - Data Collection", "is_gate": False},
    6: {"name": "GSC URL Inspection", "phase": "Phase 1 - Data Collection", "is_gate": False},
    7: {"name": "GA4 Pull", "phase": "Phase 1 - Data Collection", "is_gate": False},
    
    # Phase 2 - Page Analysis
    8: {"name": "PageSpeed Check", "phase": "Phase 2 - Page Analysis", "is_gate": False},
    9: {"name": "Schema Verification", "phase": "Phase 2 - Page Analysis", "is_gate": False},
    10: {"name": "Widget Detection", "phase": "Phase 2 - Page Analysis", "is_gate": False},
    11: {"name": "Thin Content Filter", "phase": "Phase 2 - Page Analysis", "is_gate": False},
    12: {"name": "Redirect Dedup", "phase": "Phase 2 - Page Analysis", "is_gate": False},
    13: {"name": "Sitemap Check", "phase": "Phase 2 - Page Analysis", "is_gate": False},
    14: {"name": "Orphan Page Detection", "phase": "Phase 2 - Page Analysis", "is_gate": False},
    15: {"name": "Internal Link Depth", "phase": "Phase 2 - Page Analysis", "is_gate": False},
    16: {"name": "PageRank Power Series", "phase": "Phase 2 - Page Analysis", "is_gate": False},
    17: {"name": "Content Uniqueness", "phase": "Phase 2 - Page Analysis", "is_gate": False},
    
    # Phase 3 - Keyword & Entity
    18: {"name": "Keyword Page Mapper", "phase": "Phase 3 - Keyword & Entity", "is_gate": True},
    19: {"name": "Competitor SERP", "phase": "Phase 3 - Keyword & Entity", "is_gate": True},
    20: {"name": "Entity Analysis", "phase": "Phase 3 - Keyword & Entity", "is_gate": False},
    21: {"name": "Entity Focus Check", "phase": "Phase 3 - Keyword & Entity", "is_gate": False},
    
    # Phase 4 - Content & Quality
    22: {"name": "Semantic SEO Audit", "phase": "Phase 4 - Content & Quality", "is_gate": False},
    23: {"name": "QRG/E-E-A-T + About Page", "phase": "Phase 4 - Content & Quality", "is_gate": False},
    24: {"name": "GEO Audit", "phase": "Phase 4 - Content & Quality", "is_gate": False},
    25: {"name": "ABCD Creative", "phase": "Phase 4 - Content & Quality", "is_gate": False},
    26: {"name": "Google Discover", "phase": "Phase 4 - Content & Quality", "is_gate": False},
    27: {"name": "URL Cannibalization", "phase": "Phase 4 - Content & Quality", "is_gate": False},
    28: {"name": "Topical Authority", "phase": "Phase 4 - Content & Quality", "is_gate": False},
    29: {"name": "Page Consolidation", "phase": "Phase 4 - Content & Quality", "is_gate": False},
    
    # Phase 5 - Synthesis & Output
    30: {"name": "Content Disposition Engine", "phase": "Phase 5 - Synthesis & Output", "is_gate": False},
    31: {"name": "Content Rec Analyzer", "phase": "Phase 5 - Synthesis & Output", "is_gate": False},
    32: {"name": "Style Profile Analysis", "phase": "Phase 5 - Synthesis & Output", "is_gate": False},
    33: {"name": "Semantic Triple Validation", "phase": "Phase 5 - Synthesis & Output", "is_gate": False},
    34: {"name": "AI Slop Check", "phase": "Phase 5 - Synthesis & Output", "is_gate": False},
    35: {"name": "Synthesis Pass", "phase": "Phase 5 - Synthesis & Output", "is_gate": True},
}

def create_table():
    """Create the audit_progress table if it doesn't exist."""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS audit_progress (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            audit_id INTEGER NOT NULL,
            tool_number INTEGER NOT NULL,
            tool_name TEXT NOT NULL,
            phase TEXT NOT NULL,
            status TEXT DEFAULT 'pending',
            result_summary TEXT,
            started_at TEXT,
            completed_at TEXT,
            is_gate BOOLEAN DEFAULT 0,
            gate_status TEXT,
            UNIQUE(audit_id, tool_number)
        )
    """)
    
    conn.commit()
    conn.close()

def init_audit(audit_id, client_name, domain):
    """Initialize a new audit with all 32 tools as 'pending'."""
    create_table()
    
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # Clear any existing entries for this audit
    cursor.execute("DELETE FROM audit_progress WHERE audit_id = ?", (audit_id,))
    
    # Insert all 32 tools as pending
    for tool_num, tool_info in AUDIT_TOOLS.items():
        cursor.execute("""
            INSERT INTO audit_progress 
            (audit_id, tool_number, tool_name, phase, status, is_gate) 
            VALUES (?, ?, ?, ?, 'pending', ?)
        """, (
            audit_id, 
            tool_num, 
            tool_info["name"], 
            tool_info["phase"],
            tool_info["is_gate"]
        ))
    
    conn.commit()
    conn.close()
    
    print(f"SUCCESS: Initialized audit {audit_id} for {client_name} ({domain}) with 32 tools")

def update_tool(audit_id, tool_number, status, result_summary=None):
    """Update a single tool's status."""
    create_table()
    
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # Get current timestamp
    now = datetime.now(timezone.utc).isoformat()
    
    # Update fields based on status
    update_fields = ["status = ?"]
    update_values = [status]
    
    if result_summary:
        update_fields.append("result_summary = ?")
        update_values.append(result_summary)
    
    if status == "running":
        update_fields.append("started_at = ?")
        update_values.append(now)
    elif status in ("done", "failed", "skipped"):
        update_fields.append("completed_at = ?")
        update_values.append(now)
    
    # Add audit_id and tool_number for WHERE clause
    update_values.extend([audit_id, tool_number])
    
    query = f"""
        UPDATE audit_progress 
        SET {', '.join(update_fields)}
        WHERE audit_id = ? AND tool_number = ?
    """
    
    cursor.execute(query, update_values)
    
    if cursor.rowcount == 0:
        print(f"ERROR: Tool {tool_number} not found for audit {audit_id}")
        conn.close()
        return False
    
    conn.commit()
    conn.close()
    
    # Get tool name for feedback
    tool_name = AUDIT_TOOLS.get(tool_number, {}).get("name", f"Tool {tool_number}")
    print(f"SUCCESS: Updated {tool_name} (#{tool_number}) to '{status}'" + 
          (f" with result: {result_summary}" if result_summary else ""))
    
    return True

def get_progress_message(audit_id):
    """Generate a formatted Telegram progress message."""
    create_table()
    
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # Get audit info from the audits table
    cursor.execute("""
        SELECT c.name, c.domain 
        FROM audits a 
        JOIN clients c ON a.campaign_id = c.campaign_id 
        WHERE a.id = ?
    """, (audit_id,))
    audit_info = cursor.fetchone()
    
    if not audit_info:
        # Fallback - try to get from audit_progress
        cursor.execute("SELECT COUNT(*) FROM audit_progress WHERE audit_id = ?", (audit_id,))
        if cursor.fetchone()[0] == 0:
            conn.close()
            return f"ERROR: Audit {audit_id} not found"
        client_name = f"Audit {audit_id}"
        domain = "unknown"
    else:
        client_name, domain = audit_info
    
    # Get all tools progress
    cursor.execute("""
        SELECT tool_number, tool_name, phase, status, result_summary, is_gate, gate_status
        FROM audit_progress 
        WHERE audit_id = ? 
        ORDER BY tool_number
    """, (audit_id,))
    
    tools = cursor.fetchall()
    conn.close()
    
    if not tools:
        return f"ERROR: No tools found for audit {audit_id}"
    
    # Count progress
    total_tools = len(tools)
    completed_tools = len([t for t in tools if t[3] in ("done", "skipped")])
    
    # Build message
    message_lines = [
        f"AUDIT: {client_name} ({domain})",
        f"Progress: {completed_tools}/{total_tools}",
        ""
    ]
    
    # Group by phase
    current_phase = None
    for tool_number, tool_name, phase, status, result_summary, is_gate, gate_status in tools:
        
        # Phase header
        if phase != current_phase:
            if current_phase is not None:
                message_lines.append("")  # Add blank line between phases
            message_lines.append(phase)
            current_phase = phase
        
        # Status icon
        if status == "pending":
            icon = " -- "
        elif status == "running":
            icon = " RUN "
        elif status == "done":
            icon = "DONE"
        elif status == "failed":
            icon = "FAIL"
        elif status == "skipped":
            icon = "SKIP"
        else:
            icon = " ?? "
        
        # Gate handling
        if is_gate and status == "pending":
            icon = "GATE"
            if gate_status:
                icon = f"GATE - {gate_status.upper()}"
        
        # Build tool line
        tool_line = f" {icon}  {tool_number:2d}. {tool_name}"
        
        if result_summary and status == "done":
            tool_line += f" - {result_summary}"
        elif status == "running":
            tool_line += " - running..."
        elif status == "failed":
            tool_line += " - FAILED"
        elif is_gate and status == "pending":
            tool_line += " - WAITING"
        
        message_lines.append(tool_line)
    
    return "\n".join(message_lines)

def get_confirmation_message(audit_id):
    """Generate a confirmation message before starting the audit."""
    create_table()
    
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # Get audit info
    cursor.execute("""
        SELECT c.name, c.domain 
        FROM audits a 
        JOIN clients c ON a.campaign_id = c.campaign_id 
        WHERE a.id = ?
    """, (audit_id,))
    audit_info = cursor.fetchone()
    
    if not audit_info:
        client_name = f"Audit {audit_id}"
        domain = "unknown"
    else:
        client_name, domain = audit_info
    
    conn.close()
    
    message_lines = [
        f"AUDIT CONFIRMATION: {client_name} ({domain})",
        "",
        "About to run 32-step audit process:",
        "",
        "Phase 1 - Data Collection (7 tools)",
        "Phase 2 - Page Analysis (10 tools)", 
        "Phase 3 - Keyword & Entity (4 tools, 2 gates)",
        "Phase 4 - Content & Quality (8 tools)",
        "Phase 5 - Synthesis & Output (3 tools, 1 gate)",
        "",
        "WARNING: This will take 2-4 hours to complete",
        "WARNING: You'll be prompted at 3 confirmation gates",
        "",
        "Ready to proceed? Reply YES to start."
    ]
    
    return "\n".join(message_lines)

def get_status(audit_id):
    """Print current audit status to console."""
    message = get_progress_message(audit_id)
    print(message)

def main():
    parser = argparse.ArgumentParser(description="Audit Progress Tracker")
    subparsers = parser.add_subparsers(dest="command", help="Commands")
    
    # Init command
    init_parser = subparsers.add_parser("init", help="Initialize a new audit")
    init_parser.add_argument("--audit-id", type=int, required=True, help="Audit ID")
    init_parser.add_argument("--client", required=True, help="Client name")
    init_parser.add_argument("--domain", required=True, help="Domain name")
    
    # Update command
    update_parser = subparsers.add_parser("update", help="Update tool status")
    update_parser.add_argument("--audit-id", type=int, required=True, help="Audit ID")
    update_parser.add_argument("--tool", type=int, required=True, help="Tool number (1-32)")
    update_parser.add_argument("--status", required=True, 
                             choices=["pending", "running", "done", "failed", "skipped"],
                             help="Tool status")
    update_parser.add_argument("--result", help="Result summary")
    
    # Status command
    status_parser = subparsers.add_parser("status", help="Show audit status")
    status_parser.add_argument("--audit-id", type=int, required=True, help="Audit ID")
    
    # Confirmation command
    confirm_parser = subparsers.add_parser("confirm", help="Show confirmation message")
    confirm_parser.add_argument("--audit-id", type=int, required=True, help="Audit ID")
    
    args = parser.parse_args()
    
    if args.command == "init":
        init_audit(args.audit_id, args.client, args.domain)
    elif args.command == "update":
        update_tool(args.audit_id, args.tool, args.status, args.result)
    elif args.command == "status":
        get_status(args.audit_id)
    elif args.command == "confirm":
        message = get_confirmation_message(args.audit_id)
        print(message)
    else:
        parser.print_help()

if __name__ == "__main__":
    main()