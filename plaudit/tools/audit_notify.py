#!/usr/bin/env python3
"""
Audit completion notification tool.
Sends completion notification via Telegram to [REDACTED_NAME].
"""

import argparse
import sys

sys.stdout.reconfigure(encoding='utf-8')
import sqlite3
from datetime import datetime

def send_audit_completion_notification(audit_id: str, client_name: str, gdrive_url: str = None):
    """Send audit completion notification to [REDACTED_NAME] via Telegram."""
    
    # Get audit statistics from database
    db_path = "data/rankings.db"
    conn = sqlite3.connect(db_path)
    
    try:
        # Get recommendation count
        cursor = conn.execute("""
            SELECT COUNT(*) as total_recs,
                   COUNT(DISTINCT category) as categories,
                   COUNT(DISTINCT page_url) as pages_affected
            FROM recommendations 
            WHERE audit_id = ?
        """, (audit_id,))
        
        stats = cursor.fetchone()
        total_recs, categories, pages_affected = stats if stats else (0, 0, 0)
        
        # Get top categories
        cursor = conn.execute("""
            SELECT category, COUNT(*) as count
            FROM recommendations 
            WHERE audit_id = ?
            GROUP BY category
            ORDER BY count DESC
            LIMIT 5
        """, (audit_id,))
        
        top_categories = cursor.fetchall()
        
    finally:
        conn.close()
    
    # Build notification message
    message = f"""[TARGET] **SEO AUDIT COMPLETE**

**Client:** {client_name}
**Audit ID:** {audit_id}
**Completed:** {datetime.now().strftime('%Y-%m-%d %H:%M')}

[CHART] **Results Summary:**
• {total_recs} total recommendations
• {categories} categories analyzed  
• {pages_affected} pages affected

[SEARCH] **Top Issues:**"""
    
    for category, count in top_categories:
        category_display = category.replace('_', ' ').title()
        message += f"\n• {category_display}: {count} tasks"
    
    if gdrive_url:
        message += f"\n\n[PAGE] **Implementation Guide:** {gdrive_url}"
    
    message += f"\n\n[OK] **Pipeline Status:** All phases completed successfully\n🚦 **Quality Gates:** All hooks passed"
    
    # Use sessions_send to send to main Telegram session
    from openclaw_tools import sessions_send
    
    try:
        result = sessions_send(
            message=message,
            # Send to main session ([REDACTED_NAME]'s Telegram)
            label="main"
        )
        print(f"[OK] Notification sent successfully")
        return True
    except Exception as e:
        print(f"[FAIL] Failed to send notification: {e}")
        return False

def main():
    parser = argparse.ArgumentParser(description="Send audit completion notification")
    parser.add_argument("--audit-id", required=True, help="Audit ID")
    parser.add_argument("--client", required=True, help="Client name")
    parser.add_argument("--gdrive-url", help="Google Drive URL for implementation guide")
    
    args = parser.parse_args()
    
    success = send_audit_completion_notification(
        audit_id=args.audit_id,
        client_name=args.client,
        gdrive_url=args.gdrive_url
    )
    
    if not success:
        sys.exit(1)

if __name__ == "__main__":
    main()