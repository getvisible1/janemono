#!/usr/bin/env python3
"""
Hook #25: redirect-coverage.py
Checks redirect_chains table for the audit. INFORMATIONAL only (does not block).
"""

import argparse
import sqlite3
import os
import sys


def main():
    parser = argparse.ArgumentParser(description="Check redirect coverage for audit")
    parser.add_argument("--audit-id", type=int, required=True, help="Audit ID")
    parser.add_argument("--db", default="data/rankings.db", help="Database path")
    args = parser.parse_args()

    if not os.path.exists(args.db):
        print(f"[WARN] Database not found: {args.db}")
        return 0

    try:
        conn = sqlite3.connect(args.db)
        cursor = conn.cursor()
        
        # Check redirect_chains table
        cursor.execute("""
            SELECT COUNT(*), SUM(CASE WHEN hop_count > 1 THEN 1 ELSE 0 END) 
            FROM redirect_chains 
            WHERE audit_id = ?
        """, (args.audit_id,))
        
        result = cursor.fetchone()
        total_redirects = result[0] if result[0] else 0
        multi_hop_redirects = result[1] if result[1] else 0
        
        conn.close()
        
        if total_redirects == 0:
            print("[WARN] No redirect data — verify redirect_checker.py ran")
        elif multi_hop_redirects == 0:
            print("[OK] No multi-hop redirects detected")
            print(f"Total redirects found: {total_redirects}")
        else:
            print(f"[INFO] Found {multi_hop_redirects} multi-hop redirect chains out of {total_redirects} total redirects")
        
        return 0
        
    except Exception as e:
        print(f"[WARN] Database query failed: {e}")
        return 0


if __name__ == "__main__":
    sys.exit(main())