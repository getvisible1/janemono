#!/usr/bin/env python3
"""
Audit Synthesis Engine - Rebuilt for Cross-Page Analysis
Generates specific cross-page recommendations by analyzing ALL DB tables.
Zero LLM tokens - pure data analysis.

Version History:
  V2.0  2026-03-30  Complete rebuild - specific cross-page analysis from ALL audit tables
  V1.0  2026-03-XX  Original broad-stroke synthesis
"""

import sys
import sqlite3
import json
import argparse
import h[REDACTED_NAME]b
from datetime import datetime
from collections import defaultdict, Counter
from urllib.parse import urlparse

sys.stdout.reconfigure(encoding='utf-8')

def create_dedup_hash(audit_id, page_url, check_name):
    """Create deduplication hash for recommendations"""
    combined = f"{audit_id}:{page_url}:{check_name}"
    return h[REDACTED_NAME]b.md5(combined.encode()).hexdigest()

def save_recommendation(cursor, audit_id, campaign_id, page_url, category, title, details, priority, source_tool, check_name):
    """Save recommendation to recommendations table with dedup"""
    if not cursor or not audit_id or not campaign_id:
        return False
        
    dedup_hash = create_dedup_hash(audit_id, page_url, check_name)
    
    # Check if similar rec already exists
    cursor.execute("SELECT id FROM recommendations WHERE dedup_hash = ?", (dedup_hash,))
    if cursor.fetchone():
        return False  # Skip duplicate
    
    cursor.execute("""
        INSERT INTO recommendations 
        (audit_id, campaign_id, page_url, category, title, details, priority, source_tool, dedup_hash)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (audit_id, campaign_id, page_url, category, title, details, priority, source_tool, dedup_hash))
    return True

class AuditSynthesisRebuilt:
    def __init__(self, db_path: str, audit_id: int):
        self.db_path = db_path
        self.audit_id = audit_id
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self.recommendations_generated = 0
        
        # Get campaign_id for this audit
        cursor = self.conn.cursor()
        cursor.execute("SELECT campaign_id FROM audits WHERE id = ?", (audit_id,))
        result = cursor.fetchone()
        self.campaign_id = result['campaign_id'] if result else None

    def check_url_cannibalization(self, cursor):
        """Generate specific cannibalization fix recommendations"""
        cursor.execute("""
            SELECT query, urls, conflict_type, severity, total_impressions, 
                   total_clicks, best_position, recommendation
            FROM url_cannibalization 
            WHERE audit_id = ?
        """, (self.audit_id,))
        
        for row in cursor:
            urls = row['urls'].split(',') if row['urls'] else []
            query = row['query']
            conflict_type = row['conflict_type']
            
            # Create recommendations for each URL involved
            for i, url in enumerate(urls):
                url = url.strip()
                if not url:
                    continue
                    
                if conflict_type == 'keyword_overlap':
                    if i == 0:  # First URL - make it the primary
                        title = f"Strengthen primary targeting for '{query}'"
                        details = f"WHAT: This page competes with {len(urls)-1} other pages for '{query}'\\nWHY: Keyword cannibalization splits ranking authority\\nHOW: Make this the primary page for '{query}' - optimize title/H1/content more specifically, add internal links from other pages"
                        priority = 'high'
                    else:  # Other URLs - differentiate or deoptimize
                        title = f"Differentiate from primary '{query}' page"
                        details = f"WHAT: This page cannibalizes '{query}' with primary page {urls[0]}\\nWHY: Multiple pages competing reduces both pages' rankings\\nHOW: Either redirect to primary page OR target different keyword variation (long-tail, location-specific, related term)"
                        priority = 'medium'
                else:
                    title = f"Resolve '{query}' cannibalization"
                    details = f"WHAT: Page has cannibalization conflict for '{query}' ({conflict_type})\\nWHY: Reduces ranking potential and confuses search engines\\nHOW: {row['recommendation']}"
                    priority = 'high'
                
                if save_recommendation(cursor, self.audit_id, self.campaign_id, url, 'cannibalization',
                                     title, details, priority, 'audit_synthesis', f'cannibalization_{query}'):
                    self.recommendations_generated += 1

    def check_redirect_chains(self, cursor):
        """Generate redirect chain fix recommendations"""
        try:
            cursor.execute("""
                SELECT source_url, final_url, hop_count
                FROM redirect_chains 
                WHERE audit_id = ? AND hop_count > 1
            """, (self.audit_id,))
            
            for row in cursor:
                source_url = row['source_url']
                hop_count = row['hop_count']
                final_url = row['final_url']
                
                title = f"Fix redirect chain ({hop_count} hops)"
                details = f"WHAT: URL redirects through {hop_count} steps before reaching final destination\\nWHY: Redirect chains slow down pages and dilute link equity\\nHOW: Update redirect to point directly to {final_url}"
                priority = 'high' if hop_count > 2 else 'medium'
                
                if save_recommendation(cursor, self.audit_id, self.campaign_id, source_url, 'redirects',
                                     title, details, priority, 'audit_synthesis', f'redirect_chain_{source_url}'):
                    self.recommendations_generated += 1
        except sqlite3.OperationalError:
            # Table doesn't exist
            pass

    def check_qrg_scores(self, cursor):
        """Generate E-E-A-T improvement recommendations"""
        cursor.execute("""
            SELECT url, total_score, pq_rating, word_count, site_wide_score, page_score
            FROM qrg_scores 
            WHERE audit_id = ? AND total_score < 70
            ORDER BY total_score ASC
        """, (self.audit_id,))
        
        for row in cursor:
            url = row['url']
            total_score = row['total_score']
            pq_rating = row['pq_rating']
            word_count = row['word_count']
            
            # Specific E-E-A-T improvements based on score
            if total_score < 50:
                title = "Major E-E-A-T improvements required"
                priority = 'critical'
                actions = [
                    "Add author bio with credentials",
                    "Include contact information and business details", 
                    "Add customer testimonials and reviews",
                    "Link to authoritative industry sources",
                    f"Expand content from {word_count} to 800+ words with detailed expertise"
                ]
            elif total_score < 60:
                title = "Strengthen E-E-A-T signals"  
                priority = 'high'
                actions = [
                    "Add more specific expertise details",
                    "Include recent updates/publication dates",
                    "Add FAQ section addressing common concerns",
                    f"Enhance content quality (current: {word_count} words)"
                ]
            else:
                title = "Minor E-E-A-T enhancements"
                priority = 'medium'
                actions = [
                    "Add more supporting evidence/statistics",
                    "Include additional expert insights",
                    "Strengthen trust signals"
                ]
            
            details = f"WHAT: QRG score is {total_score}/100 (rating: {pq_rating})\\nWHY: Low E-E-A-T scores hurt search rankings and user trust\\nHOW: {'; '.join(actions)}"
            
            if save_recommendation(cursor, self.audit_id, self.campaign_id, url, 'eeat',
                                 title, details, priority, 'audit_synthesis', f'qrg_score_{url}'):
                self.recommendations_generated += 1

    def check_geo_scores(self, cursor):
        """Generate AI readiness improvement recommendations"""
        try:
            cursor.execute("""
                SELECT page_url as url, overall_score, structured_data_score, direct_answer_score, 
                       entity_clarity_score, eeat_score, conversational_kw_score
                FROM geo_scores 
                WHERE audit_id = ? AND overall_score < 70
                ORDER BY overall_score ASC
            """, (self.audit_id,))
            
            for row in cursor:
                url = row['url']
                overall_score = row['overall_score']
                structured_score = row['structured_data_score']
                direct_answer_score = row['direct_answer_score']
                entity_score = row['entity_clarity_score']
                
                title = "Improve AI search readiness"
                actions = []
                
                if structured_score < 50:
                    actions.append("Add comprehensive JSON-LD schema markup")
                if direct_answer_score < 50:
                    actions.append("Format content for direct answers (lists, tables, clear definitions)")
                if entity_score < 50:
                    actions.append("Strengthen entity clarity (business name, location, services)")
                
                if not actions:
                    actions.append("Optimize for AI search visibility")
                
                priority = 'high' if overall_score < 50 else 'medium'
                details = f"WHAT: AI readiness score is {overall_score}/100\\nWHY: Poor AI readiness reduces visibility in AI search and voice queries\\nHOW: {'; '.join(actions)}"
                
                if save_recommendation(cursor, self.audit_id, self.campaign_id, url, 'geo_readiness',
                                     title, details, priority, 'audit_synthesis', f'geo_score_{url}'):
                    self.recommendations_generated += 1
        except sqlite3.OperationalError:
            # Table doesn't exist
            pass

    def check_page_entities(self, cursor):
        """Generate entity coverage gap recommendations"""
        try:
            # Find pages with poor entity coverage (group by page_url and count entities)
            cursor.execute("""
                SELECT page_url as url, COUNT(*) as entity_count, AVG(relevance_pct) as relevance_avg
                FROM page_entities 
                WHERE audit_id = ? 
                GROUP BY page_url
                HAVING entity_count < 5 OR relevance_avg < 30
            """, (self.audit_id,))
            
            for row in cursor:
                url = row['url']
                entity_count = row['entity_count']
                relevance_avg = row['relevance_avg']
                
                title = "Strengthen entity coverage"
                
                actions = []
                if entity_count < 5:
                    actions.append(f"Add more relevant entities (currently {entity_count}, target 8-10)")
                if relevance_avg < 30:
                    actions.append(f"Increase entity prominence (current relevance: {relevance_avg:.1f}%)")
                actions.append("Add specific business/service entity mentions throughout content")
                
                details = f"WHAT: Page has weak entity coverage\\nWHY: Strong entity signals improve topical relevance and rankings\\nHOW: {'; '.join(actions)}"
                priority = 'medium'
                
                if save_recommendation(cursor, self.audit_id, self.campaign_id, url, 'entity_alignment',
                                     title, details, priority, 'audit_synthesis', f'entity_coverage_{url}'):
                    self.recommendations_generated += 1
        except sqlite3.OperationalError:
            # Table doesn't exist
            pass

    def check_internal_link_equity(self, cursor):
        """Generate internal link equity improvement recommendations"""
        try:
            # Check orphan pages
            cursor.execute("""
                SELECT url, internal_links_count, in_sitemap, in_gsc
                FROM orphan_pages 
                WHERE audit_id = ?
            """, (self.audit_id,))
            
            for row in cursor:
                url = row['url']
                in_sitemap = row['in_sitemap']
                in_gsc = row['in_gsc']
                
                title = "Fix orphan page"
                if in_sitemap and in_gsc:
                    actions = "Add internal links from relevant category/service pages"
                elif not in_sitemap:
                    actions = "Add to XML sitemap AND create internal links"
                else:
                    actions = "Create internal links from relevant pages to improve discoverability"
                
                details = f"WHAT: Page has no internal links pointing to it\\nWHY: Orphan pages get no link equity and poor crawling\\nHOW: {actions}"
                priority = 'high'
                
                if save_recommendation(cursor, self.audit_id, self.campaign_id, url, 'internal_links',
                                     title, details, priority, 'audit_synthesis', f'orphan_{url}'):
                    self.recommendations_generated += 1
            
            # Check deep pages
            cursor.execute("""
                SELECT url, clicks_from_home, crawl_depth, internal_links_in, 
                       internal_links_out, pagerank_score, gsc_impressions
                FROM internal_link_depth 
                WHERE audit_id = ? AND clicks_from_home > 3
                ORDER BY clicks_from_home DESC
            """, (self.audit_id,))
            
            for row in cursor:
                url = row['url']
                clicks_from_home = row['clicks_from_home']
                links_in = row['internal_links_in']
                gsc_impressions = row['gsc_impressions'] or 0
                
                title = f"Improve internal link accessibility ({clicks_from_home} clicks from home)"
                
                if gsc_impressions > 500:  # High-traffic page buried deep
                    priority = 'high'
                    details = f"WHAT: High-traffic page ({gsc_impressions} impressions) is {clicks_from_home} clicks from homepage\\nWHY: Important pages should be easily accessible\\nHOW: Add direct links from homepage, main navigation, or category pages"
                else:
                    priority = 'medium'  
                    details = f"WHAT: Page is {clicks_from_home} clicks from homepage ({links_in} inbound links)\\nWHY: Deep pages get less crawl priority and link equity\\nHOW: Add shortcuts from relevant category pages or navigation"
                
                if save_recommendation(cursor, self.audit_id, self.campaign_id, url, 'internal_links',
                                     title, details, priority, 'audit_synthesis', f'deep_page_{url}'):
                    self.recommendations_generated += 1
        except sqlite3.OperationalError:
            # Table doesn't exist
            pass

    def check_content_dispositions(self, cursor):
        """Generate content disposition action recommendations"""
        try:
            cursor.execute("""
                SELECT url, disposition, disposition_reason, priority, target_url, 
                       qrg_score, decay_label
                FROM content_dispositions 
                WHERE audit_id = ? AND disposition != 'keep'
            """, (self.audit_id,))
            
            for row in cursor:
                url = row['url']
                disposition = row['disposition']
                disposition_reason = row['disposition_reason']
                target_url = row['target_url']
                qrg_score = row['qrg_score']
                
                if disposition == 'merge':
                    title = f"Merge content with {target_url}"
                    details = f"WHAT: Page marked for merging (QRG: {qrg_score})\\nWHY: {disposition_reason}\\nHOW: Combine best content from both pages, redirect this URL to {target_url}"
                    category = 'content_disposition'
                    
                elif disposition == 'rewrite':
                    title = "Complete content rewrite required"
                    details = f"WHAT: Page marked for full rewrite (QRG: {qrg_score})\\nWHY: {disposition_reason}\\nHOW: Create new content with better structure, more depth, improved E-E-A-T signals"
                    category = 'content_rewrite'
                    
                elif disposition == 'prune':
                    title = "Consider removing low-value page"
                    details = f"WHAT: Page marked for removal (QRG: {qrg_score})\\nWHY: {disposition_reason}\\nHOW: Redirect to relevant category page or remove entirely if no value"
                    category = 'content_disposition'
                    
                elif disposition == 'refresh':
                    title = "Refresh and update content"
                    details = f"WHAT: Page needs content refresh (QRG: {qrg_score})\\nWHY: {disposition_reason}\\nHOW: Update statistics, add recent information, improve sections without full rewrite"
                    category = 'content_refresh'
                
                else:
                    continue
                
                priority = row['priority'] if row['priority'] in ['critical', 'high', 'medium', 'low'] else 'medium'
                
                if save_recommendation(cursor, self.audit_id, self.campaign_id, url, category,
                                     title, details, priority, 'audit_synthesis', f'disposition_{disposition}_{url}'):
                    self.recommendations_generated += 1
        except sqlite3.OperationalError:
            # Table doesn't exist
            pass

    def check_schema_consistency(self, cursor):
        """Generate schema consistency recommendations"""
        try:
            cursor.execute("""
                SELECT url, schema_type, is_valid, errors, warnings
                FROM schema_validation 
                WHERE audit_id = ? AND is_valid = 0
            """, (self.audit_id,))
            
            for row in cursor:
                url = row['url']
                schema_type = row['schema_type']
                errors = row['errors']
                warnings = row['warnings']
                
                title = "Fix schema markup issues"
                actions = []
                
                if errors:
                    actions.append(f"Fix schema validation errors: {errors[:100]}...")
                
                if warnings:
                    actions.append(f"Address schema warnings: {warnings[:100]}...")
                
                if not actions:
                    actions.append(f"Fix {schema_type} schema markup validation issues")
                
                details = f"WHAT: Schema markup validation failed for {schema_type}\\nWHY: Invalid schema reduces rich snippet eligibility\\nHOW: {'; '.join(actions)}"
                priority = 'medium'
                
                if save_recommendation(cursor, self.audit_id, self.campaign_id, url, 'schema',
                                     title, details, priority, 'audit_synthesis', f'schema_validation_{url}'):
                    self.recommendations_generated += 1
        except sqlite3.OperationalError:
            # Table doesn't exist
            pass

    def check_backlink_profile(self, cursor):
        """Generate backlink profile improvement recommendations"""
        try:
            cursor.execute("""
                SELECT referring_domains, total_backlinks, toxic_pct
                FROM backlink_profile 
                WHERE audit_id = ? 
            """, (self.audit_id,))
            
            row = cursor.fetchone()
            if row:
                referring_domains = row['referring_domains'] or 0
                total_backlinks = row['total_backlinks'] or 0
                toxic_pct = row['toxic_pct'] or 0
                
                # Generate site-wide backlink recommendations (apply to homepage)
                cursor.execute("SELECT url FROM audits WHERE id = ?", (self.audit_id,))
                audit_row = cursor.fetchone()
                if audit_row:
                    homepage_url = audit_row['url'].rstrip('/') + '/'
                    
                    recommendations = []
                    
                    if referring_domains < 20:
                        title = f"Build backlink profile ({referring_domains} referring domains)"
                        details = f"WHAT: Only {referring_domains} referring domains linking to site\\nWHY: Low domain diversity hurts authority and rankings\\nHOW: Pursue guest posting, industry partnerships, local citations, resource page links"
                        priority = 'high'
                        recommendations.append((title, details, priority, 'backlinks'))
                    
                    if toxic_pct > 10:
                        title = f"Clean up toxic backlinks ({toxic_pct}% toxic)"
                        details = f"WHAT: {toxic_pct}% of backlinks are potentially toxic\\nWHY: Toxic links can harm search rankings\\nHOW: Review toxic links, attempt removal, submit disavow file to Google Search Console"
                        priority = 'high'
                        recommendations.append((title, details, priority, 'backlinks'))
                    
                    for title, details, priority, category in recommendations:
                        if save_recommendation(cursor, self.audit_id, self.campaign_id, homepage_url, category,
                                             title, details, priority, 'audit_synthesis', f'backlink_{category}_{homepage_url}'):
                            self.recommendations_generated += 1
        except sqlite3.OperationalError:
            # Table doesn't exist
            pass

    def check_topical_authority(self, cursor):
        """Generate topical authority improvement recommendations"""
        try:
            cursor.execute("""
                SELECT topic_cluster, page_count, content_depth, gap_details
                FROM topical_authority 
                WHERE audit_id = ? AND page_count < 3
            """, (self.audit_id,))
            
            # Apply to homepage as site-wide recommendations
            cursor.execute("SELECT url FROM audits WHERE id = ?", (self.audit_id,))
            audit_row = cursor.fetchone()
            if audit_row:
                homepage_url = audit_row['url'].rstrip('/') + '/'
                
                for row in cursor:
                    topic_cluster = row['topic_cluster']
                    page_count = row['page_count']
                    content_depth = row['content_depth']
                    gap_details = row['gap_details']
                    
                    title = f"Expand '{topic_cluster}' topical authority"
                    details = f"WHAT: Only {page_count} pages covering '{topic_cluster}' topic\\nWHY: Thin topical coverage reduces search authority\\nHOW: Create 3-5 additional pages covering {gap_details or 'related subtopics'}"
                    priority = 'medium'
                        
                    if save_recommendation(cursor, self.audit_id, self.campaign_id, homepage_url, 'content_strategy',
                                         title, details, priority, 'audit_synthesis', f'topical_authority_{topic_cluster}'):
                        self.recommendations_generated += 1
        except sqlite3.OperationalError:
            # Table doesn't exist
            pass

    def synthesize_audit(self):
        """Run all cross-page analysis and generate recommendations"""
        print(f"[REFRESH] Starting rebuilt audit synthesis for audit ID: {self.audit_id}")
        
        cursor = self.conn.cursor()
        
        # Run all cross-page checks
        print("[NOTE] Analyzing cannibalization conflicts...")
        self.check_url_cannibalization(cursor)
        
        print("[NOTE] Checking redirect chains...")
        self.check_redirect_chains(cursor)
        
        print("[NOTE] Analyzing E-E-A-T gaps...")
        self.check_qrg_scores(cursor)
        
        print("[NOTE] Checking GEO/AI readiness...")
        self.check_geo_scores(cursor)
        
        print("[NOTE] Analyzing entity coverage...")
        self.check_page_entities(cursor)
        
        print("[NOTE] Checking internal link equity...")
        self.check_internal_link_equity(cursor)
        
        print("[NOTE] Processing content dispositions...")
        self.check_content_dispositions(cursor)
        
        print("[NOTE] Validating schema consistency...")
        self.check_schema_consistency(cursor)
        
        print("[NOTE] Analyzing backlink profile...")
        self.check_backlink_profile(cursor)
        
        print("[NOTE] Checking topical authority...")
        self.check_topical_authority(cursor)
        
        self.conn.commit()
        
        print(f"\n[OK] Audit synthesis complete!")
        print(f"[FIX] Cross-page recommendations generated: {self.recommendations_generated}")
        
        return True

    def close(self):
        """Close database connection"""
        self.conn.close()

def main():
    parser = argparse.ArgumentParser(description="Audit Synthesis Engine v2.0 - Rebuilt for specific cross-page analysis")
    parser.add_argument("--audit-id", type=int, required=True, help="Audit ID to synthesize")
    parser.add_argument("--db", default="data/rankings.db", help="Database path")
    
    args = parser.parse_args()
    
    synthesizer = AuditSynthesisRebuilt(args.db, args.audit_id)
    
    try:
        success = synthesizer.synthesize_audit()
        
        if success:
            print("[OK] Synthesis completed successfully!")
        else:
            print("[FAIL] Synthesis failed")
            
    except Exception as e:
        print(f"[FAIL] Error during synthesis: {e}")
        import traceback
        traceback.print_exc()
        
    finally:
        synthesizer.close()

if __name__ == "__main__":
    main()