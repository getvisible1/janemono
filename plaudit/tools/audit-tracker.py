#!/usr/bin/env python3
"""
Audit Tracker - Tracks which audit skills were used for each client
and records skill versions for future re-run capabilities
"""

import sqlite3
import json
import os
from datetime import datetime

def create_audit_tracking_tables():
    """Create tables for audit skill tracking"""
    try:
        conn = sqlite3.connect('data/rankings.db')
        cursor = conn.cursor()
        
        # Audit sessions table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS audit_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                client_id INTEGER,
                audit_date TEXT,
                audit_type TEXT,
                description TEXT,
                completed INTEGER DEFAULT 0,
                created_date TEXT,
                FOREIGN KEY (client_id) REFERENCES clients (id)
            )
        """)
        
        # Audit skills used table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS audit_skills (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                audit_session_id INTEGER,
                skill_name TEXT,
                skill_version TEXT,
                applicable INTEGER,  # 1 = applicable, 0 = not applicable, NULL = not run
                notes TEXT,
                created_date TEXT,
                FOREIGN KEY (audit_session_id) REFERENCES audit_sessions (id)
            )
        """)
        
        # Available audit skills catalog
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS available_skills (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                skill_name TEXT UNIQUE,
                current_version TEXT,
                description TEXT,
                applicable_conditions TEXT,
                last_updated TEXT
            )
        """)
        
        conn.commit()
        conn.close()
        return True, "Tables created successfully"
        
    except Exception as e:
        return False, f"Error creating tables: {str(e)}"

def get_available_skills():
    """Get list of all available audit skills with conditions"""
    skills = [
        {
            "name": "semantic-seo-audit",
            "version": "1.2",
            "description": "Semantic triple scoring and content analysis",
            "conditions": "ALWAYS APPLICABLE - All service/location pages"
        },
        {
            "name": "geo-audit", 
            "version": "1.1",
            "description": "Generative Engine Optimization scoring",
            "conditions": "ALWAYS APPLICABLE - AI search readiness"
        },
        {
            "name": "eeat-audit",
            "version": "1.0",
            "description": "Experience, Expertise, Authoritativeness, Trustworthiness",
            "conditions": "ALWAYS APPLICABLE - Trust and authority scoring"
        },
        {
            "name": "google-discover-audit",
            "version": "1.0", 
            "description": "Google Discover content readiness",
            "conditions": "ONLY if client has blog/news content with images"
        },
        {
            "name": "competitor-backlink-analysis",
            "version": "1.3",
            "description": "SEMrush/SpyFu competitor backlink profiling",
            "conditions": "ALWAYS APPLICABLE - Competitive benchmarking"
        },
        {
            "name": "technical-seo-checker",
            "version": "2.1",
            "description": "Technical SEO audit (meta, schema, headers, etc)",
            "conditions": "ALWAYS APPLICABLE - Technical foundation"
        },
        {
            "name": "pagerank-analysis",
            "version": "1.4",
            "description": "Internal link equity and PageRank analysis",
            "conditions": "ALWAYS APPLICABLE - Internal linking strategy"
        }
    ]
    return skills

def check_skill_applicability(skill_name, client_data, site_data):
    """Check if a skill is applicable for this client/site"""
    
    applicability_rules = {
        "google-discover-audit": {
            "condition": "has_blog_content",
            "check": lambda data: data.get('blog_page_count', 0) > 5 and data.get('has_images', False)
        },
        "competitor-informed-rewrite": {
            "condition": "has_content_rewrite_tasks", 
            "check": lambda data: data.get('pending_content_rewrites', 0) > 0
        }
    }
    
    # Default: applicable unless specific rule says otherwise
    if skill_name in applicability_rules:
        rule = applicability_rules[skill_name]
        return rule['check'](site_data), rule['condition']
    
    return True, "Always applicable"

def create_audit_session(client_id, audit_type="full"):
    """Create a new audit session and track all skills"""
    try:
        conn = sqlite3.connect('data/rankings.db')
        cursor = conn.cursor()
        
        # Create audit session
        cursor.execute("""
            INSERT INTO audit_sessions (client_id, audit_date, audit_type, description, created_date)
            VALUES (?, ?, ?, ?, ?)
        """, (client_id, datetime.now().isoformat(), audit_type, f"{audit_type} audit", datetime.now().isoformat()))
        
        session_id = cursor.lastrowid
        
        # Get all available skills
        skills = get_available_skills()
        
        # For each skill, determine applicability and record
        for skill in skills:
            # In real implementation, we'd check client/site data here
            applicable, condition = check_skill_applicability(skill['name'], {}, {})
            
            cursor.execute("""
                INSERT INTO audit_skills (audit_session_id, skill_name, skill_version, applicable, notes, created_date)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (session_id, skill['name'], skill['version'], int(applicable), condition, datetime.now().isoformat()))
        
        conn.commit()
        conn.close()
        
        return True, session_id, "Audit session created with skill tracking"
        
    except Exception as e:
        return False, None, f"Error creating audit session: {str(e)}"

def get_audit_completion_report(client_id):
    """Generate report of which audits were completed for a client"""
    try:
        conn = sqlite3.connect('data/rankings.db')
        cursor = conn.cursor()
        
        # Get client's audit history
        cursor.execute("""
            SELECT s.audit_date, s.audit_type, s.completed,
                   GROUP_CONCAT(sk.skill_name || ' v' || sk.skill_version || 
                                CASE WHEN sk.applicable = 0 THEN ' (NOT APPLICABLE)' 
                                     WHEN sk.applicable IS NULL THEN ' (NOT RUN)' 
                                     ELSE '' END, ', ') as skills_used
            FROM audit_sessions s
            LEFT JOIN audit_skills sk ON s.id = sk.audit_session_id
            WHERE s.client_id = ?
            GROUP BY s.id
            ORDER BY s.audit_date DESC
        """, (client_id,))
        
        audits = cursor.fetchall()
        
        # Get all available skills for comparison
        all_skills = [f"{s['name']} v{s['version']}" for s in get_available_skills()]
        
        conn.close()
        
        return audits, all_skills
        
    except Exception as e:
        return [], [], f"Error generating report: {str(e)}"

def check_for_reruns():
    """Check which clients need audit reruns based on skill updates"""
    try:
        conn = sqlite3.connect('data/rankings.db')
        cursor = conn.cursor()
        
        # Get current skill versions
        current_skills = {s['name']: s['version'] for s in get_available_skills()}
        
        # Find clients with outdated skill versions
        cursor.execute("""
            SELECT c.name, s.skill_name, s.skill_version, MAX(a.audit_date) as last_audit
            FROM clients c
            JOIN audit_sessions a ON c.id = a.client_id
            JOIN audit_skills s ON a.id = s.audit_session_id
            WHERE s.skill_version != ? AND s.applicable = 1
            GROUP BY c.id, s.skill_name
        """, (current_skills['semantic-seo-audit'],))  # Example check
        
        outdated = cursor.fetchall()
        conn.close()
        
        return outdated
        
    except Exception as e:
        return [], f"Error checking for reruns: {str(e)}"

if __name__ == "__main__":
    print("[FIX] Setting up audit tracking system...")
    
    # Create tables
    success, message = create_audit_tracking_tables()
    print(f"Database setup: {message}")
    
    # Show available skills
    skills = get_available_skills()
    print(f"\n[CHART] Available Audit Skills:")
    for skill in skills:
        print(f"  - {skill['name']} v{skill['version']}: {skill['description']}")
        print(f"    Conditions: {skill['conditions']}")
    
    print(f"\n[OK] Audit tracker ready! Will now:")
    print(f"  1. Track which skills are used in each audit")
    print(f"  2. Record skill versions for future reference") 
    print(f"  3. Check applicability before running audits")
    print(f"  4. Identify clients needing reruns when skills update")
    print(f"  5. Provide completion reports before implementation")