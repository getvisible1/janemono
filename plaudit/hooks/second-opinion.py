# HOOK MAINTENANCE RULE: When adding/modifying audit tools,
# check if this hook's checks need updating.
# Last reviewed: 2026-03-23

"""
Second Opinion Hook — AI peer review of audit findings before delivery

Pulls ALL audit findings from DB for a given audit_id, compresses them into 
a compact summary, sends to OpenAI gpt-4o-mini for critical review, and 
generates a structured report with agreements, disagreements, blind spots, 
contradictions, priority suggestions, quick wins, and risk warnings.

Usage:
  python hooks/second-opinion.py --audit-id N [--unified-gaps path/to/gaps.json] [--output path/to/report.md]

Output format: Structured markdown report with confidence score (0-10)
Exit codes: 0 if confidence >= 7, 1 if < 7 (flags for human review)
"""

import argparse
import json
import sqlite3
import sys

sys.stdout.reconfigure(encoding='utf-8')
import os
import re
from datetime import datetime
from pathlib import Path
import requests

# OpenAI API endpoint
OPENAI_URL = "[URL_REDACTED]"

def load_openai_key():
    """Load OpenAI API key from .credentials file"""
    cred_path = Path(__file__).parent.parent / ".credentials"
    openai_key = None
    
    try:
        with open(cred_path, "r") as f:
            for line in f:
                line_s = line.strip()
                if "sk-proj-" in line_s:
                    # Extract OpenAI key
                    if line_s.startswith("- API Key:"):
                        openai_key = line_s.split(":", 1)[1].strip()
                    elif line_s.startswith("sk-proj-"):
                        openai_key = line_s
                        break
    except FileNotFoundError:
        print("ERROR: .credentials file not found", file=sys.stderr)
        sys.exit(1)
    
    if not openai_key:
        print("ERROR: OpenAI API key not found in .credentials", file=sys.stderr)
        sys.exit(1)
    
    return openai_key

def call_openai(api_key, system_prompt, user_prompt):
    """Call OpenAI API with gpt-4o-mini"""
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }
    
    payload = {
        "model": "gpt-4o-mini",
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ],
        "max_tokens": 3000,
        "temperature": 0.3
    }
    
    try:
        response = requests.post(OPENAI_URL, headers=headers, json=payload, timeout=60)
        if response.status_code != 200:
            print(f"ERROR: OpenAI API returned {response.status_code}: {response.text}", file=sys.stderr)
            return None
        
        data = response.json()
        return data['choices'][0]['message']['content']
    
    except Exception as e:
        print(f"ERROR: OpenAI API call failed: {e}", file=sys.stderr)
        return None

def get_audit_domain(cursor, audit_id):
    """Get domain name for the audit"""
    cursor.execute("""
        SELECT c.domain 
        FROM audits a 
        JOIN clients c ON a.campaign_id = c.campaign_id 
        WHERE a.id = ?
    """, (audit_id,))
    row = cursor.fetchone()
    return row[0] if row else "unknown.com"

def get_content_dispositions(cursor, audit_id):
    """Get content disposition counts and examples"""
    try:
        cursor.execute("""
            SELECT disposition, COUNT(*) as count
            FROM content_dispositions
            WHERE audit_id = ?
            GROUP BY disposition
            ORDER BY count DESC
        """, (audit_id,))
        
        dispositions = {}
        total = 0
        for row in cursor.fetchall():
            dispositions[row[0]] = row[1]
            total += row[1]
        
        # Get worst pages for pruning/merging
        cursor.execute("""
            SELECT page_url, disposition, reason
            FROM content_dispositions
            WHERE audit_id = ? AND disposition IN ('prune', 'merge', 'redirect')
            ORDER BY disposition, page_url
            LIMIT 10
        """, (audit_id,))
        
        problem_pages = cursor.fetchall()
        
        return dispositions, total, problem_pages
    except Exception:
        return {}, 0, []

def get_qrg_scores(cursor, audit_id):
    """Get QRG score stats and lowest pages"""
    try:
        cursor.execute("""
            SELECT AVG(score), COUNT(*), MIN(score), MAX(score)
            FROM qrg_scores
            WHERE audit_id = ?
        """, (audit_id,))
        
        row = cursor.fetchone()
        if not row or row[0] is None:
            return None, []
        
        avg_score, count, min_score, max_score = row
        
        # Get lowest scoring pages
        cursor.execute("""
            SELECT page_url, score
            FROM qrg_scores
            WHERE audit_id = ?
            ORDER BY score ASC
            LIMIT 5
        """, (audit_id,))
        
        lowest_pages = cursor.fetchall()
        
        return {
            'avg': round(avg_score, 1),
            'count': count,
            'min': min_score,
            'max': max_score,
            'tier': 'High' if avg_score >= 70 else 'Medium' if avg_score >= 40 else 'Low'
        }, lowest_pages
    except Exception:
        return None, []

def get_technical_issues(cursor, audit_id):
    """Get technical SEO issues by priority"""
    try:
        # This table might not exist in all DBs, so handle gracefully
        cursor.execute("""
            SELECT priority, COUNT(*) as count
            FROM recommendations
            WHERE audit_id = ? AND category LIKE '%technical%'
            GROUP BY priority
            ORDER BY 
                CASE priority 
                    WHEN 'critical' THEN 1
                    WHEN 'emergency' THEN 1  
                    WHEN 'high' THEN 2
                    WHEN 'medium' THEN 3
                    WHEN 'low' THEN 4
                    ELSE 5
                END
        """, (audit_id,))
        
        tech_issues = {}
        for row in cursor.fetchall():
            tech_issues[row[0]] = row[1]
        
        # Get top technical issue types
        cursor.execute("""
            SELECT title, COUNT(*) as count
            FROM recommendations
            WHERE audit_id = ? AND category LIKE '%technical%'
            GROUP BY title
            ORDER BY count DESC
            LIMIT 5
        """, (audit_id,))
        
        top_issues = cursor.fetchall()
        
        return tech_issues, top_issues
    except Exception:
        return {}, []

def get_recommendations_summary(cursor, audit_id):
    """Get recommendation counts by category and priority"""
    try:
        cursor.execute("""
            SELECT category, priority, COUNT(*) as count
            FROM recommendations
            WHERE audit_id = ?
            GROUP BY category, priority
        """, (audit_id,))
        
        by_category = {}
        by_priority = {}
        total = 0
        
        for row in cursor.fetchall():
            category, priority, count = row
            
            if category not in by_category:
                by_category[category] = 0
            by_category[category] += count
            
            if priority not in by_priority:
                by_priority[priority] = 0
            by_priority[priority] += count
            
            total += count
        
        return {
            'total': total,
            'by_category': by_category,
            'by_priority': by_priority
        }
    except Exception:
        return {'total': 0, 'by_category': {}, 'by_priority': {}}

def get_entity_stats(cursor, audit_id):
    """Get entity analysis stats if available"""
    try:
        cursor.execute("""
            SELECT AVG(connectivity_pct), COUNT(DISTINCT page_url)
            FROM entity_gaps
            WHERE audit_id = ?
        """, (audit_id,))
        
        row = cursor.fetchone()
        if row and row[0] is not None:
            return {
                'avg_connectivity': round(row[0], 1),
                'pages_analyzed': row[1]
            }
    except Exception:
        pass
    return None

def get_cannibalization_issues(cursor, audit_id):
    """Get keyword cannibalization pairs"""
    try:
        cursor.execute("""
            SELECT keyword_phrase, COUNT(*) as competing_pages
            FROM url_cannibalization
            WHERE audit_id = ?
            GROUP BY keyword_phrase
            HAVING COUNT(*) > 1
            ORDER BY COUNT(*) DESC
            LIMIT 5
        """, (audit_id,))
        
        return cursor.fetchall()
    except Exception:
        return []

def load_unified_gaps(gaps_path):
    """Load unified gap analysis if provided"""
    if not gaps_path or not os.path.exists(gaps_path):
        return None
    
    try:
        with open(gaps_path, 'r') as f:
            data = json.load(f)
            if 'critical_gaps' in data:
                return len(data['critical_gaps'])
    except Exception:
        pass
    return None

def generate_audit_summary(cursor, audit_id, gaps_path=None):
    """Generate compact audit summary for AI review"""
    domain = get_audit_domain(cursor, audit_id)
    
    # Get all the data
    dispositions, total_pages, problem_pages = get_content_dispositions(cursor, audit_id)
    qrg_stats, low_qrg_pages = get_qrg_scores(cursor, audit_id)
    tech_issues, top_tech_issues = get_technical_issues(cursor, audit_id)
    recs_summary = get_recommendations_summary(cursor, audit_id)
    entity_stats = get_entity_stats(cursor, audit_id)
    cannibalization = get_cannibalization_issues(cursor, audit_id)
    
    # Build summary
    summary = f"SITE: {domain} ({total_pages} pages)\n\n"
    
    # Dispositions
    if dispositions:
        disp_parts = []
        for disp, count in dispositions.items():
            disp_parts.append(f"{count} {disp}")
        summary += f"DISPOSITIONS: {', '.join(disp_parts)}\n"
        
        if problem_pages:
            summary += f"Problem pages: {len([p for p in problem_pages if p[1] in ['prune', 'merge']])}\n"
    
    # QRG scores
    if qrg_stats:
        summary += f"\nQRG: avg {qrg_stats['avg']}/100 ({qrg_stats['tier']})"
        if low_qrg_pages:
            worst_score = low_qrg_pages[0][1]
            summary += f". {len([p for p in low_qrg_pages if p[1] < 30])} pages below 30 (Low)"
            summary += f". Worst: {low_qrg_pages[0][0]} ({worst_score}/100)"
        summary += "\n"
    
    # Technical issues
    if tech_issues:
        tech_parts = []
        for priority, count in tech_issues.items():
            tech_parts.append(f"{count} {priority}")
        summary += f"TECHNICAL: {', '.join(tech_parts)}\n"
        
        if top_tech_issues:
            summary += f"Top: {', '.join([f'{t[0]} ({t[1]})' for t in top_tech_issues[:3]])}\n"
    
    # Entity analysis
    if entity_stats:
        summary += f"ENTITIES: {entity_stats['avg_connectivity']}% connectivity"
        summary += f". {entity_stats['pages_analyzed']} pages analyzed\n"
    
    # Gaps (if provided)
    critical_gaps = load_unified_gaps(gaps_path)
    if critical_gaps:
        summary += f"GAPS: {critical_gaps} critical concept gaps identified\n"
    
    # Cannibalization
    if cannibalization:
        summary += f"CANNIBALIZATION: {len(cannibalization)} keyword groups competing\n"
    
    # Recommendations
    if recs_summary['total'] > 0:
        summary += f"\nRECOMMENDATIONS: {recs_summary['total']} total"
        
        # Priority breakdown
        if recs_summary['by_priority']:
            priority_parts = []
            for priority in ['critical', 'emergency', 'high', 'medium', 'low']:
                if priority in recs_summary['by_priority']:
                    count = recs_summary['by_priority'][priority]
                    priority_parts.append(f"{count} {priority}")
            if priority_parts:
                summary += f" ({', '.join(priority_parts)})"
        
        # Top categories
        if recs_summary['by_category']:
            top_cats = sorted(recs_summary['by_category'].items(), key=lambda x: x[1], reverse=True)[:3]
            cat_parts = [f"{cat} ({count})" for cat, count in top_cats]
            summary += f"\nTop categories: {', '.join(cat_parts)}\n"
    
    # Our priority order (simplified example)
    priority_order = []
    if 'prune' in dispositions and dispositions['prune'] > 0:
        priority_order.append(f"1. Fix {dispositions['prune']} prune pages (remove)")
    if 'merge' in dispositions and dispositions['merge'] > 0:
        priority_order.append(f"2. Fix {dispositions['merge']} merge pairs (301 redirects)")
    if 'rewrite' in dispositions and dispositions['rewrite'] > 0:
        priority_order.append(f"3. Rewrite {dispositions['rewrite']} pages (low QRG scores)")
    if tech_issues:
        total_tech = sum(tech_issues.values())
        priority_order.append(f"4. Technical quick wins ({total_tech} issues)")
    
    if priority_order:
        summary += f"\nOUR PRIORITY ORDER:\n"
        summary += "\n".join(priority_order)
    
    return summary

def parse_ai_response(response_text):
    """Parse AI response and extract confidence score"""
    confidence_score = 7  # Default
    
    # Look for confidence score
    confidence_match = re.search(r'confidence\s*score[:\s]*(\d+)/10', response_text, re.IGNORECASE)
    if confidence_match:
        confidence_score = int(confidence_match.group(1))
    
    return response_text, confidence_score

def generate_report(domain, audit_id, ai_response, confidence_score, output_path):
    """Generate final markdown report"""
    date_str = datetime.now().strftime("%Y-%m-%d")
    
    report = f"""# Second Opinion — AI Peer Review
## Audit ID: {audit_id} | Domain: {domain} | Date: {date_str}

{ai_response}

### Confidence Score: {confidence_score}/10
{f"**FLAG FOR REVIEW**: Low confidence score requires human validation before delivery." if confidence_score < 7 else "**READY FOR DELIVERY**: High confidence in audit completeness."}
"""
    
    # Save report
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(report)
    
    print(f"\n[SUCCESS] Second opinion report saved: {output_path}")
    print(f"[INFO] Confidence score: {confidence_score}/10")
    
    if confidence_score < 7:
        print("[WARNING] LOW CONFIDENCE - Manual review recommended before delivery")
    else:
        print("[SUCCESS] HIGH CONFIDENCE - Audit appears complete and accurate")
    
    return confidence_score

def main():
    parser = argparse.ArgumentParser(description="AI peer review of audit findings")
    parser.add_argument("--audit-id", type=int, required=True, help="Audit ID to review")
    parser.add_argument("--unified-gaps", help="Path to unified gaps JSON file")
    parser.add_argument("--output", help="Output path for report", 
                       default="data/second-opinions/audit-{audit_id}-review.md")
    
    args = parser.parse_args()
    
    # Format output path with audit ID
    if "{audit_id}" in args.output:
        args.output = args.output.format(audit_id=args.audit_id)
    
    # Load OpenAI API key
    api_key = load_openai_key()
    
    # Connect to database
    db_path = Path(__file__).parent.parent / "data" / "rankings.db"
    if not db_path.exists():
        print(f"ERROR: Database not found: {db_path}", file=sys.stderr)
        sys.exit(1)
    
    conn = sqlite3.connect(str(db_path))
    cursor = conn.cursor()
    
    try:
        # Verify audit exists
        cursor.execute("SELECT id FROM audits WHERE id = ?", (args.audit_id,))
        if not cursor.fetchone():
            print(f"ERROR: Audit ID {args.audit_id} not found", file=sys.stderr)
            sys.exit(1)
        
        # Generate audit summary
        print(f"[INFO] Analyzing audit {args.audit_id}...")
        summary = generate_audit_summary(cursor, args.audit_id, args.unified_gaps)
        
        print(f"[INFO] Generated summary ({len(summary)} chars)")
        
        # Prepare AI prompts
        system_prompt = """You are a senior SEO strategist reviewing another analyst's audit findings. 
Be critical but constructive. Your job is to:

1. VALIDATE: Are the dispositions correct? Would you change any keep→rewrite or rewrite→keep?
2. PRIORITIES: Is the priority order optimal? What would you reorder?
3. BLIND SPOTS: What common SEO issues are NOT mentioned that should be checked?
4. CONTRADICTIONS: Do any recommendations conflict with each other?
5. QUICK WINS: Are there easy wins being buried under lower-priority items?
6. RISK: Any recommendations that could hurt rankings if implemented wrong?

Be specific. Reference findings when possible. Don't be generic.
Format your response with clear section headers:
### Agreements (AI confirms our approach)
### Disagreements (investigate before delivery)
### Blind Spots (things we didn't check)
### Contradictions Found
### Priority Reordering Suggestions
### Quick Win Opportunities
### Risk Warnings

End with "### Confidence Score: X/10" where X is your overall confidence in the audit's completeness and accuracy (1-10)."""

        # Call AI
        print("[INFO] Getting AI peer review...")
        ai_response = call_openai(api_key, system_prompt, summary)
        
        if not ai_response:
            print("ERROR: Failed to get AI response", file=sys.stderr)
            sys.exit(1)
        
        # Parse response
        parsed_response, confidence_score = parse_ai_response(ai_response)
        
        # Generate report
        domain = get_audit_domain(cursor, args.audit_id)
        final_confidence = generate_report(domain, args.audit_id, parsed_response, confidence_score, args.output)
        
        # Exit with appropriate code
        sys.exit(0 if final_confidence >= 7 else 1)
    
    except Exception as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)
    
    finally:
        conn.close()

if __name__ == "__main__":
    main()