"""
Hook: content-rec-tags-required.py
Verifies content recommendations have MODIFY/ADD_NEW disposition tags.
FAIL if any content rec is missing the required disposition.
"""
import sys
import sqlite3
import argparse

sys.stdout.reconfigure(encoding='utf-8')

def main():
    parser = argparse.ArgumentParser(description='Content Rec Tags Required Check')
    parser.add_argument('file', help='Implementation guide markdown file (unused)')
    parser.add_argument('--audit-id', type=int, required=True)
    parser.add_argument('--db', default='data/rankings.db')
    args = parser.parse_args()

    conn = sqlite3.connect(args.db)

    try:
        # Find content-type recommendations missing MODIFY/ADD_NEW disposition
        missing = conn.execute("""
            SELECT id, page_url, rec_type, description 
            FROM recommendations 
            WHERE audit_id=? 
              AND rec_type IN ('content_rewrite', 'section_rewrite', 'content_improvement', 'content_optimization')
              AND (disposition IS NULL 
                   OR disposition NOT IN ('MODIFY', 'ADD_NEW'))
        """, (args.audit_id,)).fetchall()
        
        if missing:
            print(f"FAIL: {len(missing)} content recommendations missing MODIFY/ADD_NEW disposition:")
            for rec_id, url, rec_type, desc in missing:
                print(f"  • Rec #{rec_id} ({rec_type}): {url} - {desc[:80]}...")
            print("\nEnsure content_rec_analyzer.py ran before delivery.")
            sys.exit(1)
        else:
            # Check if we have any content recs at all
            total_content = conn.execute("""
                SELECT COUNT(*) FROM recommendations 
                WHERE audit_id=? 
                  AND rec_type IN ('content_rewrite', 'section_rewrite', 'content_improvement', 'content_optimization')
            """, (args.audit_id,)).fetchone()[0]
            
            if total_content > 0:
                print(f"PASS: All {total_content} content recommendations have proper disposition tags")
            else:
                print("PASS: No content recommendations to check")
            sys.exit(0)
            
    except Exception as e:
        print(f"FAIL: Cannot check recommendations table: {e}")
        sys.exit(1)
    finally:
        conn.close()

if __name__ == '__main__':
    main()