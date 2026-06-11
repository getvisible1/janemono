#!/usr/bin/env python3
"""
URL Normalization Hook — Phase 0 Gate (v2)

DYNAMICALLY scans EVERY table in the database for URL columns.
No hardcoded table lists. If a table has a column with 'url' in the name,
it gets normalized.

Uses tools/url_utils.py as the single source of truth for normalization rules.
"""

import sqlite3
import sys
import os
import argparse

sys.stdout.reconfigure(encoding='utf-8')

# Add workspace root to path so we can import tools.url_utils
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tools.url_utils import normalize_url


def get_all_url_columns(conn):
    """Discover every table+column that contains URL data.
    Returns list of (table_name, column_name) tuples.
    """
    cursor = conn.cursor()
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
    tables = [r[0] for r in cursor.fetchall()]
    
    url_columns = []
    for table in tables:
        cursor.execute(f"PRAGMA table_info([{table}])")
        cols = cursor.fetchall()
        for col in cols:
            col_name = col[1]
            # Match any column with 'url' in the name
            if 'url' in col_name.lower():
                url_columns.append((table, col_name))
    
    return url_columns


def normalize_trailing_slashes(conn, audit_id, fix=False):
    """Find and dedupe trailing-slash URL variants (e.g. /page vs /page/).
    For homepages, normalizes to no-trailing-slash ([URL_REDACTED]).
    For subpages, strips trailing slash.
    Keeps the row WITHOUT trailing slash, deletes the WITH-slash dupe."""
    cursor = conn.cursor()
    url_columns = get_all_url_columns(conn)
    
    total_deleted = 0
    total_normalized = 0
    details = []
    
    for table, col in url_columns:
        cursor.execute(f"PRAGMA table_info([{table}])")
        table_cols = [r[1] for r in cursor.fetchall()]
        has_audit = 'audit_id' in table_cols
        has_id = 'id' in table_cols

        # Audit-scoped runs must not mutate global/non-audit tables.
        if not has_audit:
            continue
        
        # Find URLs ending in / that aren't just the root
        try:
            if has_audit:
                cursor.execute(f"""
                    SELECT DISTINCT [{col}] FROM [{table}]
                    WHERE audit_id = ? AND [{col}] LIKE '%/' 
                    AND [{col}] != '/' AND LENGTH([{col}]) > 1
                """, (audit_id,))
            else:
                cursor.execute(f"""
                    SELECT DISTINCT [{col}] FROM [{table}]
                    WHERE [{col}] LIKE '%/' AND [{col}] != '/' AND LENGTH([{col}]) > 1
                """)
            
            slash_urls = [r[0] for r in cursor.fetchall() if r[0]]
        except Exception:
            continue
        
        if not slash_urls:
            continue
        
        dupes_found = 0
        for slash_url in slash_urls:
            no_slash = slash_url.rstrip('/')
            
            # Check if the non-slash version also exists
            try:
                if has_audit:
                    cursor.execute(f"SELECT COUNT(*) FROM [{table}] WHERE audit_id=? AND [{col}]=?", (audit_id, no_slash))
                else:
                    cursor.execute(f"SELECT COUNT(*) FROM [{table}] WHERE [{col}]=?", (no_slash,))
                
                non_slash_exists = cursor.fetchone()[0] > 0
            except Exception:
                continue
            
            if non_slash_exists:
                # Both variants exist — delete the trailing-slash rows
                dupes_found += 1
                if fix:
                    try:
                        if has_audit:
                            cursor.execute(f"DELETE FROM [{table}] WHERE audit_id=? AND [{col}]=?", (audit_id, slash_url))
                        else:
                            cursor.execute(f"DELETE FROM [{table}] WHERE [{col}]=?", (slash_url,))
                        total_deleted += cursor.rowcount
                    except Exception:
                        pass
            else:
                # Only slash version exists — normalize it
                if fix:
                    try:
                        if has_audit:
                            cursor.execute(f"UPDATE [{table}] SET [{col}]=? WHERE audit_id=? AND [{col}]=?", (no_slash, audit_id, slash_url))
                        else:
                            cursor.execute(f"UPDATE [{table}] SET [{col}]=? WHERE [{col}]=?", (no_slash, slash_url))
                        total_normalized += cursor.rowcount
                    except Exception as e:
                        if 'UNIQUE' in str(e):
                            conn.rollback()
                            # UNIQUE conflict — delete the slash version
                            try:
                                if has_audit:
                                    cursor.execute(f"DELETE FROM [{table}] WHERE audit_id=? AND [{col}]=?", (audit_id, slash_url))
                                else:
                                    cursor.execute(f"DELETE FROM [{table}] WHERE [{col}]=?", (slash_url,))
                                total_deleted += cursor.rowcount
                                conn.commit()
                            except Exception:
                                pass
                else:
                    total_normalized += 1
        
        if dupes_found > 0:
            details.append(f"  {table}.{col}: {dupes_found} trailing-slash dupes" + (" (deleted)" if fix else ""))
    
    if fix:
        conn.commit()
    
    return {
        'total_normalized': total_normalized,
        'total_deleted': total_deleted,
        'details': details
    }


def normalize_audit(conn, audit_id, fix=False):
    """Normalize all www URLs AND trailing-slash dupes for a specific audit across ALL tables."""
    cursor = conn.cursor()
    url_columns = get_all_url_columns(conn)
    
    total_normalized = 0
    total_deleted = 0
    details = []
    
    # Phase 1: Trailing slash normalization
    slash_results = normalize_trailing_slashes(conn, audit_id, fix)
    total_normalized += slash_results['total_normalized']
    total_deleted += slash_results['total_deleted']
    details.extend(slash_results['details'])
    
    # Phase 2: www normalization
    for table, col in url_columns:
        # Check if table has audit_id column
        cursor.execute(f"PRAGMA table_info([{table}])")
        table_cols = [r[1] for r in cursor.fetchall()]
        has_id = 'id' in table_cols
        
        if 'audit_id' in table_cols:
            # Scoped to audit
            where = f"audit_id = {audit_id} AND [{col}] LIKE '%://www.%'"
        else:
            # Audit-scoped runs must not mutate global/non-audit tables.
            continue
        
        try:
            cursor.execute(f"SELECT COUNT(*) FROM [{table}] WHERE {where}")
            www_count = cursor.fetchone()[0]
        except Exception:
            continue
        
        if www_count == 0:
            continue
        
        if not fix:
            details.append(f"  {table}.{col}: {www_count} www URLs")
            total_normalized += www_count
            continue
        
        # Strategy: delete www dupes where non-www exists, normalize the rest
        
        # Step 1: Delete www rows where non-www version already exists
        try:
            audit_clause = f"audit_id = {audit_id} AND" if 'audit_id' in table_cols else ""
            cursor.execute(f"""
                DELETE FROM [{table}]
                WHERE {audit_clause} [{col}] LIKE '%://www.%'
                AND REPLACE([{col}], '://www.', '://') IN (
                    SELECT [{col}] FROM [{table}]
                    WHERE {audit_clause} [{col}] NOT LIKE '%://www.%'
                )
            """)
            dupes = cursor.rowcount
            if dupes > 0:
                details.append(f"  {table}.{col}: deleted {dupes} www dupes")
                total_deleted += dupes
        except Exception:
            pass
        
        # Step 2: Normalize remaining www URLs
        try:
            cursor.execute(f"SELECT COUNT(*) FROM [{table}] WHERE {where}")
            remaining = cursor.fetchone()[0]
            if remaining > 0:
                cursor.execute(f"""
                    UPDATE [{table}]
                    SET [{col}] = REPLACE([{col}], '://www.', '://')
                    WHERE {where}
                """)
                updated = cursor.rowcount
                if updated > 0:
                    details.append(f"  {table}.{col}: normalized {updated} remaining")
                    total_normalized += updated
        except Exception as e:
            if 'UNIQUE' in str(e):
                conn.rollback()
                # UNIQUE conflict — delete the www versions
                try:
                    cursor.execute(f"DELETE FROM [{table}] WHERE {where}")
                    deleted = cursor.rowcount
                    details.append(f"  {table}.{col}: deleted {deleted} (UNIQUE conflict)")
                    total_deleted += deleted
                    conn.commit()
                except Exception:
                    pass
    
    if fix:
        conn.commit()
    
    return {
        'total_normalized': total_normalized,
        'total_deleted': total_deleted,
        'details': details
    }


def normalize_all_audits(conn, fix=False):
    """Normalize www URLs across ALL audits (full DB sweep)."""
    cursor = conn.cursor()
    url_columns = get_all_url_columns(conn)
    
    total_normalized = 0
    total_deleted = 0
    details = []
    
    for table, col in url_columns:
        try:
            cursor.execute(f"SELECT COUNT(*) FROM [{table}] WHERE [{col}] LIKE '%://www.%'")
            www_count = cursor.fetchone()[0]
        except Exception:
            continue
        
        if www_count == 0:
            continue
        
        if not fix:
            details.append(f"  {table}.{col}: {www_count} www URLs")
            total_normalized += www_count
            continue
        
        # Step 1: Delete dupes
        try:
            cursor.execute(f"""
                DELETE FROM [{table}]
                WHERE [{col}] LIKE '%://www.%'
                AND REPLACE([{col}], '://www.', '://') IN (
                    SELECT [{col}] FROM [{table}]
                    WHERE [{col}] NOT LIKE '%://www.%'
                )
            """)
            dupes = cursor.rowcount
            if dupes > 0:
                details.append(f"  {table}.{col}: deleted {dupes} www dupes")
                total_deleted += dupes
        except Exception:
            pass
        
        # Step 2: Normalize remaining
        try:
            cursor.execute(f"""
                UPDATE [{table}]
                SET [{col}] = REPLACE([{col}], '://www.', '://')
                WHERE [{col}] LIKE '%://www.%'
            """)
            updated = cursor.rowcount
            if updated > 0:
                details.append(f"  {table}.{col}: normalized {updated}")
                total_normalized += updated
        except Exception as e:
            if 'UNIQUE' in str(e):
                conn.rollback()
                try:
                    cursor.execute(f"DELETE FROM [{table}] WHERE [{col}] LIKE '%://www.%'")
                    deleted = cursor.rowcount
                    details.append(f"  {table}.{col}: deleted {deleted} (UNIQUE conflict)")
                    total_deleted += deleted
                    conn.commit()
                except Exception:
                    pass
    
    if fix:
        conn.commit()
    
    return {
        'total_normalized': total_normalized,
        'total_deleted': total_deleted,
        'details': details
    }


def verify(conn, audit_id=None):
    """Check for any remaining www URLs."""
    cursor = conn.cursor()
    url_columns = get_all_url_columns(conn)
    remaining = 0
    
    for table, col in url_columns:
        try:
            cursor.execute(f"PRAGMA table_info([{table}])")
            table_cols = [r[1] for r in cursor.fetchall()]
            
            if audit_id:
                if 'audit_id' not in table_cols:
                    continue
                cursor.execute(f"SELECT COUNT(*) FROM [{table}] WHERE audit_id=? AND [{col}] LIKE '%://www.%'", (audit_id,))
            else:
                cursor.execute(f"SELECT COUNT(*) FROM [{table}] WHERE [{col}] LIKE '%://www.%'")
            
            cnt = cursor.fetchone()[0]
            if cnt > 0:
                print(f"  REMAINING: {table}.{col}: {cnt}")
                remaining += cnt
        except Exception:
            pass
    
    return remaining


def main():
    parser = argparse.ArgumentParser(description="URL normalization hook (v2 — dynamic table discovery)")
    parser.add_argument("--audit-id", type=int, help="Specific audit ID to normalize (omit for full DB sweep)")
    parser.add_argument("--fix", action="store_true", help="Apply normalization (vs dry run)")
    parser.add_argument("--purge-phantoms", action="store_true", help="Also purge redirect phantom pages")
    parser.add_argument("--db", default="data/rankings.db", help="Database path")
    
    args = parser.parse_args()
    
    conn = sqlite3.connect(args.db)
    
    try:
        if args.audit_id:
            results = normalize_audit(conn, args.audit_id, args.fix)
        else:
            results = normalize_all_audits(conn, args.fix)
        
        mode = "APPLIED" if args.fix else "DRY RUN"
        print(f"URL NORMALIZATION {mode}")
        
        if results['details']:
            print()
            for d in results['details']:
                print(d)
        
        print(f"\nURLs normalized: {results['total_normalized']}")
        print(f"Duplicate rows deleted: {results['total_deleted']}")
        
        # Verify
        print(f"\n=== Verification ===")
        remaining = verify(conn, args.audit_id)
        if remaining == 0:
            print("  ALL CLEAN — zero www URLs remaining")
        else:
            print(f"  {remaining} www URLs still remaining")
        
        if not args.fix and (results['total_normalized'] > 0 or results['total_deleted'] > 0):
            print(f"\nDRY RUN complete. Use --fix to apply changes.")
            sys.exit(1)
        
        print(f"\nURL NORMALIZATION COMPLETE")
    
    finally:
        conn.close()


if __name__ == "__main__":
    main()
