#!/usr/bin/env python3
"""
Hook #26: abcd-specific-recs.py
Scans abcd_scores recommendation columns for banned generic phrases.
"""

import argparse
import sqlite3
import os
import sys
import re


def main():
    parser = argparse.ArgumentParser(description="Check ABCD recommendations for banned generic phrases")
    parser.add_argument("--audit-id", type=int, required=True, help="Audit ID")
    parser.add_argument("--db", default="data/rankings.db", help="Database path")
    args = parser.parse_args()

    if not os.path.exists(args.db):
        print(f"[ERROR] Database not found: {args.db}")
        return 1

    # Banned phrases (case insensitive)
    banned_phrases = [
        'add more content',
        'improve writing',
        'consider adding',
        'you should',
        'add power words',
        'create excitement',
        'add transform discover'
    ]

    try:
        conn = sqlite3.connect(args.db)
        cursor = conn.cursor()
        
        # Get ABCD scores with recommendations
        cursor.execute("""
            SELECT id, url, attention_recommendations, branding_recommendations, 
                   connection_recommendations, direction_recommendations 
            FROM abcd_scores 
            WHERE audit_id = ?
        """, (args.audit_id,))
        
        rows = cursor.fetchall()
        conn.close()
        
        if not rows:
            print(f"[INFO] No ABCD scores found for audit_id {args.audit_id}")
            return 0
        
        failures = []
        
        for row in rows:
            id_val, url, attention_recs, branding_recs, connection_recs, direction_recs = row
            
            # Check each recommendation column
            columns = {
                'attention_recommendations': attention_recs,
                'branding_recommendations': branding_recs,
                'connection_recommendations': connection_recs,
                'direction_recommendations': direction_recs
            }
            
            for column_name, content in columns.items():
                if content:
                    content_lower = content.lower()
                    for phrase in banned_phrases:
                        if phrase in content_lower:
                            failures.append((id_val, url, column_name, phrase))
        
        if failures:
            print("[ERROR] Found banned generic phrases in ABCD recommendations:")
            for id_val, url, column, phrase in failures:
                print(f"  ID {id_val} ({url}) - {column}: contains '{phrase}'")
            return 1
        else:
            print(f"[OK] No banned generic phrases found in {len(rows)} ABCD recommendation sets")
            return 0
        
    except Exception as e:
        print(f"[ERROR] Database query failed: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())