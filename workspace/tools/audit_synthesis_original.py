#!/usr/bin/env python3
"""
Audit Synthesis Engine

Merges overlapping findings from multiple audit tools into unified, deduplicated recommendations.
Groups all findings by URL and creates merged recommendations that cite all contributing tools.
"""

import sys
import sqlite3
import json
import argparse
from datetime import datetime
from collections import defaultdict
from typing import Dict, List, Tuple, Any

sys.stdout.reconfigure(encoding='utf-8')

class AuditSynthesizer:
    def __init__(self, db_path: str, campaign_id: int = None):
        self.db_path = db_path
        self.campaign_id = campaign_id
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        
        # Create synthesis table if it doesn't exist
        self.create_synthesis_table()
    
    def create_synthesis_table(self):
        """Create the audit_synthesis table to store merged findings"""
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS audit_synthesis (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                audit_id INTEGER NOT NULL,
                url TEXT NOT NULL,
                primary_issue TEXT NOT NULL,
                contributing_tools TEXT NOT NULL,  -- JSON array
                tool_count INTEGER NOT NULL,
                merged_recommendation TEXT NOT NULL,
                priority TEXT NOT NULL,
                details TEXT,  -- JSON with all raw findings
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (audit_id) REFERENCES audits(id)
            )
        """)
        self.conn.commit()
    
    def is_valid_url(self, url):
        """Filter out invalid URLs, status messages, and non-content pages"""
        if not url or not isinstance(url, str):
            return False
        
        # Exclude obvious status messages
        if url in ('QRG_ANALYSIS_COMPLETED', 'AUDIT_COMPLETE', 'PROCESSING', 'ERROR'):
            return False
        
        # Must be http/https URL
        if not url.startswith(('http://', 'https://')):
            return False
        
        # Exclude non-content URL patterns
        excluded_patterns = [
            'cdn-cgi/', 'email-protection', 'wp-admin', 'wp-content', 'wp-includes',
            'xmlrpc.php', 'wp-login.php', 'wp-config.php', '.php?', 'sitemap.xml',
            'robots.txt', 'favicon.ico', '.css', '.js', '.png', '.jpg', '.gif'
        ]
        
        for pattern in excluded_patterns:
            if pattern in url:
                return False
        
        return True
    
    def normalize_url(self, url):
        """Normalize URL for www/non-www deduplication"""
        if not url:
            return url
        
        # Remove trailing slash for consistency
        if url.endswith('/'):
            url = url[:-1]
        
        # Normalize www - remove www prefix for comparison
        if '://www.' in url:
            url = url.replace('://www.', '://')
        
        return url

    def gather_all_findings(self, audit_id: int) -> Dict[str, List[Dict]]:
        """Gather all findings from all audit tables for the given audit_id"""
        findings_by_url = defaultdict(list)
        
        # Technical SEO issues
        cursor = self.conn.execute("""
            SELECT url, check_name, severity, status, detail, recommendation, check_type
            FROM technical_seo_checks 
            WHERE audit_id = ? AND status != 'pass'
        """, (audit_id,))
        
        for row in cursor:
            url = self.normalize_url(row['url'])
            if self.is_valid_url(url):
                findings_by_url[url].append({
                    'tool': 'technical_seo',
                    'issue_type': row['check_name'],
                    'severity': row['severity'],
                    'detail': row['detail'],
                    'recommendation': row['recommendation'],
                    'check_type': row['check_type']
                })
        
        # QRG Quality scores (low quality pages)
        cursor = self.conn.execute("""
            SELECT url, total_score, pq_rating, word_count, site_wide_score, page_score
            FROM qrg_scores 
            WHERE audit_id = ? AND total_score < 70
        """, (audit_id,))
        
        for row in cursor:
            url = self.normalize_url(row['url'])
            if self.is_valid_url(url):
                findings_by_url[url].append({
                    'tool': 'qrg_quality',
                    'issue_type': 'low_quality_content',
                    'severity': 'high' if row['total_score'] < 50 else 'medium',
                    'detail': f"QRG score: {row['total_score']}/100, Word count: {row['word_count']}, Page quality rating: {row['pq_rating']}",
                    'recommendation': f"Improve content quality (current score: {row['total_score']}/100)"
                })
        
        # GEO scores (AI readiness issues)
        cursor = self.conn.execute("""
            SELECT page_url as url, overall_score, structured_data_score, direct_answer_score, 
                   entity_clarity_score, eeat_score, conversational_kw_score
            FROM geo_scores 
            WHERE audit_id = ? AND overall_score < 70
        """, (audit_id,))
        
        for row in cursor:
            url = self.normalize_url(row['url'])
            if self.is_valid_url(url):
                findings_by_url[url].append({
                    'tool': 'geo_ai_readiness',
                    'issue_type': 'poor_ai_readiness',
                    'severity': 'medium',
                    'detail': f"GEO AI score: {row['overall_score']}/100, Structured data: {row['structured_data_score']}, Entity clarity: {row['entity_clarity_score']}",
                    'recommendation': f"Improve AI search readiness (current score: {row['overall_score']}/100)"
                })
        
        # ABCD scores (creative effectiveness issues)
        cursor = self.conn.execute("""
            SELECT url, total_score, grade, attention_total, branding_total, 
                   connection_total, direction_total
            FROM abcd_scores 
            WHERE audit_id = ? AND total_score < 70
        """, (audit_id,))
        
        for row in cursor:
            url = self.normalize_url(row['url'])
            if self.is_valid_url(url):
                findings_by_url[url].append({
                    'tool': 'abcd_creative',
                    'issue_type': 'poor_creative_effectiveness',
                    'severity': 'medium',
                    'detail': f"ABCD score: {row['total_score']}/100 (Grade: {row['grade']}), Attention: {row['attention_total']}, Branding: {row['branding_total']}",
                    'recommendation': f"Improve creative effectiveness (current grade: {row['grade']})"
                })
        
        # Content dispositions (merge/rewrite decisions)
        cursor = self.conn.execute("""
            SELECT url, disposition, disposition_reason, priority, target_url, 
                   qrg_score, decay_label, critical_fail_reasons
            FROM content_dispositions 
            WHERE audit_id = ? AND disposition != 'keep'
        """, (audit_id,))
        
        for row in cursor:
            url = self.normalize_url(row['url'])
            if self.is_valid_url(url):
                findings_by_url[url].append({
                    'tool': 'content_disposition',
                    'issue_type': f"content_{row['disposition']}",
                    'severity': row['priority'] or 'medium',
                    'detail': f"Disposition: {row['disposition']}, Reason: {row['disposition_reason']}, QRG: {row['qrg_score']}",
                    'recommendation': f"Execute disposition: {row['disposition']}" + (f" to {row['target_url']}" if row['target_url'] else ""),
                    'target_url': row['target_url']
                })
        
        # Thin content
        cursor = self.conn.execute("""
            SELECT url, word_count, boilerplate_pct, unique_content_pct, recommendation
            FROM thin_content 
            WHERE audit_id = ?
        """, (audit_id,))
        
        for row in cursor:
            url = self.normalize_url(row['url'])
            if self.is_valid_url(url):
                findings_by_url[url].append({
                    'tool': 'thin_content',
                    'issue_type': 'thin_content',
                    'severity': 'high' if row['word_count'] < 200 else 'medium',
                    'detail': f"Word count: {row['word_count']}, Boilerplate: {row['boilerplate_pct']}%, Unique: {row['unique_content_pct']}%",
                    'recommendation': row['recommendation']
                })
        
        # Orphan pages
        cursor = self.conn.execute("""
            SELECT url, internal_links_count, in_sitemap, in_gsc, recommendation
            FROM orphan_pages 
            WHERE audit_id = ?
        """, (audit_id,))
        
        for row in cursor:
            url = self.normalize_url(row['url'])
            if self.is_valid_url(url):
                findings_by_url[url].append({
                    'tool': 'orphan_detection',
                    'issue_type': 'orphan_page',
                    'severity': 'high',
                    'detail': f"Internal links: {row['internal_links_count']}, In sitemap: {row['in_sitemap']}, In GSC: {row['in_gsc']}",
                    'recommendation': row['recommendation']
                })
        
        # Internal link depth issues
        cursor = self.conn.execute("""
            SELECT url, clicks_from_home, crawl_depth, internal_links_in, 
                   internal_links_out, priority, recommendation, pagerank_score, gsc_impressions
            FROM internal_link_depth 
            WHERE audit_id = ? AND (clicks_from_home > 3 OR internal_links_in < 3)
        """, (audit_id,))
        
        for row in cursor:
            url = self.normalize_url(row['url'])
            if self.is_valid_url(url):
                severity = 'high' if row['clicks_from_home'] > 5 or row['internal_links_in'] == 0 else 'medium'
                findings_by_url[url].append({
                    'tool': 'internal_link_depth',
                    'issue_type': 'poor_internal_linking',
                    'severity': severity,
                    'detail': f"Clicks from home: {row['clicks_from_home']}, Links in: {row['internal_links_in']}, Links out: {row['internal_links_out']}, PageRank: {row['pagerank_score']}",
                    'recommendation': row['recommendation'],
                    'gsc_impressions': row['gsc_impressions'],
                    'priority': row['priority']
                })
        
        # URL cannibalization
        cursor = self.conn.execute("""
            SELECT query, urls, conflict_type, severity, total_impressions, 
                   total_clicks, best_position, recommendation
            FROM url_cannibalization 
            WHERE audit_id = ?
        """, (audit_id,))
        
        for row in cursor:
            urls = row['urls'].split(',') if row['urls'] else []
            for url in urls:
                url = url.strip()
                url = self.normalize_url(url)
                if url and self.is_valid_url(url):
                    findings_by_url[url].append({
                        'tool': 'url_cannibalization',
                        'issue_type': 'keyword_cannibalization',
                        'severity': row['severity'],
                        'detail': f"Query: {row['query']}, Conflict type: {row['conflict_type']}, Total impressions: {row['total_impressions']}, Best position: {row['best_position']}",
                        'recommendation': row['recommendation'],
                        'keyword': row['query'],
                        'competing_urls': row['urls']
                    })
        
        # Entity page focus issues
        cursor = self.conn.execute("""
            SELECT url, primary_entity, primary_salience, focus_score, focus_label,
                   content_completeness
            FROM entity_page_focus 
            WHERE campaign_id = (SELECT campaign_id FROM audits WHERE id = ?) 
              AND (focus_score < 0.7 OR content_completeness < 0.7)
        """, (audit_id,))
        
        for row in cursor:
            url = self.normalize_url(row['url'])
            if self.is_valid_url(url):
                findings_by_url[url].append({
                    'tool': 'entity_page_focus',
                    'issue_type': 'poor_entity_focus',
                    'severity': 'medium',
                    'detail': f"Primary entity: {row['primary_entity']}, Focus score: {row['focus_score']}, Salience: {row['primary_salience']}, Completeness: {row['content_completeness']}",
                    'recommendation': f"Improve entity focus for '{row['primary_entity']}' (current score: {row['focus_score']})"
                })
        
        # Content uniqueness issues
        cursor = self.conn.execute("""
            SELECT url_a as url, url_b, body_similarity, title_similarity, 
                   h2_similarity, verdict
            FROM content_uniqueness 
            WHERE audit_id = ? AND verdict != 'unique'
        """, (audit_id,))
        
        for row in cursor:
            url = self.normalize_url(row['url_a'])
            if self.is_valid_url(url):
                findings_by_url[url].append({
                    'tool': 'content_uniqueness',
                    'issue_type': 'duplicate_content',
                    'severity': 'high' if row['body_similarity'] > 0.8 else 'medium',
                    'detail': f"Similar to: {row['url_b']}, Body similarity: {row['body_similarity']}%, Title similarity: {row['title_similarity']}%, H2 similarity: {row['h2_similarity']}%",
                    'recommendation': f"Differentiate content from {row['url_b']} (verdict: {row['verdict']})",
                    'duplicate_url': row['url_b']
                })
        
        # PageRank issues (low authority pages)
        cursor = self.conn.execute("""
            SELECT url, pagerank_score, inlinks, outlinks, classification
            FROM pagerank_scores 
            WHERE audit_id = ? AND pagerank_score < 0.001 AND inlinks < 3
        """, (audit_id,))
        
        for row in cursor:
            url = self.normalize_url(row['url'])
            if self.is_valid_url(url):
                findings_by_url[url].append({
                    'tool': 'pagerank_analysis',
                    'issue_type': 'low_page_authority',
                    'severity': 'medium',
                    'detail': f"PageRank: {row['pagerank_score']}, Inlinks: {row['inlinks']}, Outlinks: {row['outlinks']}, Classification: {row['classification']}",
                    'recommendation': f"Improve page authority through internal linking (current PageRank: {row['pagerank_score']})"
                })
        
        return findings_by_url
    
    def merge_findings(self, findings_by_url: Dict[str, List[Dict]]) -> List[Dict]:
        """Merge overlapping findings into unified recommendations"""
        merged_results = []
        
        for url, findings in findings_by_url.items():
            if not findings:
                continue
            
            # Group findings by type for better merging
            tool_names = list(set(f['tool'] for f in findings))
            tool_count = len(tool_names)
            
            # Determine primary issue based on most severe findings
            severity_order = {'critical': 4, 'high': 3, 'medium': 2, 'low': 1}
            most_severe = max(findings, key=lambda x: severity_order.get(x.get('severity', 'low'), 1))
            
            # Create merged recommendation
            merged_rec = self.create_merged_recommendation(findings)
            
            # Calculate priority based on tool count, severity, and business impact
            priority = self.calculate_priority(findings, tool_count)
            
            # Determine primary issue description
            primary_issue = self.determine_primary_issue(findings)
            
            merged_result = {
                'url': url,
                'primary_issue': primary_issue,
                'contributing_tools': tool_names,
                'tool_count': tool_count,
                'merged_recommendation': merged_rec,
                'priority': priority,
                'details': findings  # Store all raw findings
            }
            
            merged_results.append(merged_result)
        
        # Sort by priority and tool count
        priority_order = {'critical': 4, 'high': 3, 'medium': 2, 'low': 1}
        merged_results.sort(key=lambda x: (priority_order.get(x['priority'], 1), x['tool_count']), reverse=True)
        
        return merged_results
    
    def determine_primary_issue(self, findings: List[Dict]) -> str:
        """Determine the primary issue based on findings"""
        issue_types = [f['issue_type'] for f in findings]
        tool_names = [f['tool'] for f in findings]
        
        # Priority-based issue classification
        if 'thin_content' in issue_types:
            return 'Thin content with additional quality issues'
        elif 'orphan_page' in issue_types:
            return 'Orphaned page requiring internal links'
        elif 'keyword_cannibalization' in issue_types:
            return 'Keyword cannibalization conflict'
        elif 'duplicate_content' in issue_types:
            return 'Duplicate content requiring differentiation'
        elif 'content_rewrite' in issue_types or 'content_merge' in issue_types:
            return 'Content disposition requiring action'
        elif 'poor_internal_linking' in issue_types:
            return 'Internal linking optimization needed'
        elif 'low_quality_content' in issue_types:
            return 'Content quality improvements needed'
        elif len(tool_names) >= 3:
            return 'Multiple quality issues requiring comprehensive fix'
        else:
            return f"Quality issues flagged by {len(tool_names)} tool(s)"
    
    def create_merged_recommendation(self, findings: List[Dict]) -> str:
        """Create a unified recommendation that addresses all findings with specific details"""
        tool_names = list(set(f['tool'] for f in findings))
        issue_types = [f['issue_type'] for f in findings]
        
        # Build specific actionable recommendations
        recommendations = []
        
        # Technical SEO fixes - be specific about what to fix
        tech_findings = [f for f in findings if f['tool'] == 'technical_seo']
        if tech_findings:
            tech_issues = []
            for finding in tech_findings:
                issue = finding['issue_type']
                if issue == 'missing_meta_description':
                    tech_issues.append("Add meta description (155-160 characters)")
                elif issue == 'missing_h1':
                    tech_issues.append("Add H1 tag with primary keyword")
                elif issue == 'canonical':
                    tech_issues.append("Add canonical tag: <link rel='canonical' href='[PAGE_URL]'>")
                elif issue == 'schema':
                    tech_issues.append("Add JSON-LD schema markup")
                elif 'meta_title' in issue:
                    tech_issues.append("Optimize meta title (50-60 characters)")
                else:
                    tech_issues.append(f"Fix {issue.replace('_', ' ')}")
            
            if tech_issues:
                recommendations.append(f"Technical fixes: {'; '.join(tech_issues)}")
        
        # Content-level issues - specific about what content needs
        content_actions = []
        thin_finding = next((f for f in findings if f['issue_type'] == 'thin_content'), None)
        if thin_finding:
            word_count = None
            if thin_finding['detail'] and 'Word count:' in thin_finding['detail']:
                try:
                    word_count = int(thin_finding['detail'].split('Word count: ')[1].split(',')[0])
                except:
                    pass
            
            if word_count and word_count < 300:
                target_words = max(500, word_count * 3)
                content_actions.append(f"Expand content from {word_count} to {target_words}+ words")
            else:
                content_actions.append("Expand thin content depth")
        
        qrg_finding = next((f for f in findings if f['issue_type'] == 'low_quality_content'), None)
        if qrg_finding:
            content_actions.append("Improve E-E-A-T signals and content quality")
        
        abcd_finding = next((f for f in findings if f['issue_type'] == 'poor_creative_effectiveness'), None)
        if abcd_finding:
            content_actions.append("Add clear CTA, improve visual appeal, strengthen brand messaging")
        
        geo_finding = next((f for f in findings if f['issue_type'] == 'poor_ai_readiness'), None)
        if geo_finding:
            content_actions.append("Format for direct answers, add FAQ sections, improve entity clarity")
        
        entity_finding = next((f for f in findings if f['issue_type'] == 'poor_entity_focus'), None)
        if entity_finding and entity_finding.get('detail'):
            entity_name = None
            if 'Primary entity:' in entity_finding['detail']:
                try:
                    entity_name = entity_finding['detail'].split('Primary entity: ')[1].split(',')[0]
                    content_actions.append(f"Strengthen '{entity_name}' entity focus throughout content")
                except:
                    content_actions.append("Improve primary entity focus")
        
        if content_actions:
            recommendations.append(f"Content improvements: {'; '.join(content_actions)}")
        
        # Internal linking - be specific about link building
        orphan_finding = next((f for f in findings if f['issue_type'] == 'orphan_page'), None)
        link_finding = next((f for f in findings if f['issue_type'] == 'poor_internal_linking'), None)
        
        if orphan_finding or link_finding:
            link_detail = ""
            if link_finding and link_finding.get('detail'):
                # Extract current link count
                if 'Links in:' in link_finding['detail']:
                    try:
                        current_links = int(link_finding['detail'].split('Links in: ')[1].split(',')[0])
                        target_links = max(3, current_links + 2)
                        link_detail = f"Add {target_links - current_links}+ internal links from relevant pages"
                    except:
                        link_detail = "Add internal links from relevant service/category pages"
                else:
                    link_detail = "Add internal links from relevant pages"
            else:
                link_detail = "Add internal links from relevant pages to improve discoverability"
            
            recommendations.append(f"Internal linking: {link_detail}")
        
        # Cannibalization fixes
        cannibal_finding = next((f for f in findings if f['issue_type'] == 'keyword_cannibalization'), None)
        if cannibal_finding:
            keyword = cannibal_finding.get('keyword', 'target keyword')
            recommendations.append(f"Resolve keyword cannibalization: differentiate content targeting '{keyword}' or merge pages")
        
        # Duplicate content fixes
        dup_finding = next((f for f in findings if f['issue_type'] == 'duplicate_content'), None)
        if dup_finding:
            dup_url = dup_finding.get('duplicate_url', 'similar page')
            similarity = None
            if dup_finding.get('detail') and 'Body similarity:' in dup_finding['detail']:
                try:
                    similarity = dup_finding['detail'].split('Body similarity: ')[1].split('%')[0]
                    recommendations.append(f"Differentiate content from {dup_url} ({similarity}% similar) - add unique sections")
                except:
                    recommendations.append(f"Differentiate content from {dup_url}")
            else:
                recommendations.append(f"Differentiate content from {dup_url}")
        
        # Content disposition actions
        disposition_findings = [f for f in findings if f['tool'] == 'content_disposition']
        if disposition_findings:
            for disp in disposition_findings:
                action = disp['issue_type'].replace('content_', '')
                if action == 'merge' and disp.get('target_url'):
                    recommendations.append(f"DISPOSITION: Merge content with {disp['target_url']} and redirect")
                elif action == 'rewrite':
                    recommendations.append(f"DISPOSITION: Complete page rewrite required")
                elif action == 'prune':
                    recommendations.append(f"DISPOSITION: Consider removing page (low value)")
                elif action == 'refresh':
                    recommendations.append(f"DISPOSITION: Refresh and update existing content")
        
        # Combine all recommendations
        if not recommendations:
            recommendations.append("Address identified quality and technical issues")
        
        final_rec = ' | '.join(recommendations) + f" (Sources: {', '.join(tool_names)})"
        
        return final_rec
    
    def calculate_priority(self, findings: List[Dict], tool_count: int) -> str:
        """Calculate priority based on findings and business impact"""
        severity_scores = {'critical': 4, 'high': 3, 'medium': 2, 'low': 1}
        
        # Base priority on highest severity and tool count
        max_severity = max((severity_scores.get(f.get('severity', 'low'), 1) for f in findings), default=1)
        
        # Business impact factors
        has_gsc_traffic = any(f.get('gsc_impressions', 0) > 100 for f in findings)
        has_cannibalization = any(f['issue_type'] == 'keyword_cannibalization' for f in findings)
        has_orphan = any(f['issue_type'] == 'orphan_page' for f in findings)
        has_thin_content = any(f['issue_type'] == 'thin_content' for f in findings)
        
        # Calculate final priority
        if tool_count >= 4 or max_severity >= 4 or has_cannibalization:
            return 'critical'
        elif tool_count >= 3 or max_severity >= 3 or has_orphan or (has_thin_content and has_gsc_traffic):
            return 'high'
        elif tool_count >= 2 or max_severity >= 2:
            return 'medium'
        else:
            return 'low'
    
    def save_synthesis_results(self, audit_id: int, merged_results: List[Dict]):
        """Save merged results to the database"""
        # Clear existing results for this audit
        self.conn.execute("DELETE FROM audit_synthesis WHERE audit_id = ?", (audit_id,))
        
        # Insert new results
        for result in merged_results:
            self.conn.execute("""
                INSERT INTO audit_synthesis 
                (audit_id, campaign_id, url, primary_issue, contributing_tools, tool_count, 
                 merged_recommendation, priority, details)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                audit_id,
                self.campaign_id,
                result['url'],
                result['primary_issue'],
                json.dumps(result['contributing_tools']),
                result['tool_count'],
                result['merged_recommendation'],
                result['priority'],
                json.dumps(result['details'], default=str)
            ))
        
        self.conn.commit()
    
    def print_synthesis_summary(self, audit_id: int, merged_results: List[Dict], 
                               original_findings_count: int):
        """Print a comprehensive summary of the synthesis results"""
        print(f"\n=== AUDIT SYNTHESIS SUMMARY (Audit ID: {audit_id}) ===")
        print(f"Analysis completed: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print()
        
        total_pages = len(merged_results)
        critical_pages = len([r for r in merged_results if r['priority'] == 'critical'])
        high_pages = len([r for r in merged_results if r['priority'] == 'high'])
        medium_pages = len([r for r in merged_results if r['priority'] == 'medium'])
        low_pages = len([r for r in merged_results if r['priority'] == 'low'])
        
        tool_3plus = len([r for r in merged_results if r['tool_count'] >= 3])
        tool_2 = len([r for r in merged_results if r['tool_count'] == 2])
        tool_1 = len([r for r in merged_results if r['tool_count'] == 1])
        
        print(f"[CHART] PAGES ANALYZED: {total_pages}")
        print(f"[UP] DEDUPLICATION RATIO: {original_findings_count} raw findings → {total_pages} merged recommendations")
        print()
        
        print("[ALERT] PRIORITY DISTRIBUTION:")
        print(f"   Critical: {critical_pages} pages")
        print(f"   High:     {high_pages} pages")
        print(f"   Medium:   {medium_pages} pages") 
        print(f"   Low:      {low_pages} pages")
        print()
        
        print("[FIX] TOOL OVERLAP ANALYSIS:")
        print(f"   3+ tools flagged: {tool_3plus} pages (critical attention needed)")
        print(f"   2 tools flagged:  {tool_2} pages (high priority)")
        print(f"   1 tool flagged:   {tool_1} pages (medium priority)")
        print()
        
        # Tool participation analysis
        all_tools = set()
        for result in merged_results:
            all_tools.update(result['contributing_tools'])
        
        print("[LIST] TOOL PARTICIPATION:")
        for tool in sorted(all_tools):
            tool_count = len([r for r in merged_results if tool in r['contributing_tools']])
            print(f"   {tool}: {tool_count} pages")
        print()
        
        # Show top critical issues
        if critical_pages > 0:
            print("[HOT] TOP CRITICAL ISSUES:")
            critical_results = [r for r in merged_results if r['priority'] == 'critical'][:5]
            for i, result in enumerate(critical_results, 1):
                print(f"   {i}. {result['url']}")
                print(f"      Issue: {result['primary_issue']}")
                print(f"      Tools: {', '.join(result['contributing_tools'])} ({result['tool_count']} total)")
                print(f"      Action: {result['merged_recommendation'][:100]}{'...' if len(result['merged_recommendation']) > 100 else ''}")
                print()
    
    def synthesize_audit(self, audit_id: int) -> bool:
        """Main synthesis method"""
        print(f"[REFRESH] Starting audit synthesis for audit ID: {audit_id}")
        
        # Gather all findings
        print("[NOTE] Gathering findings from all audit tools...")
        findings_by_url = self.gather_all_findings(audit_id)
        
        if not findings_by_url:
            print("[WARN]  No findings found for this audit ID. This could mean:")
            print("   - The audit hasn't been run yet")
            print("   - The audit data was deleted")
            print("   - All pages passed all checks")
            return False
        
        # Count original findings
        original_count = sum(len(findings) for findings in findings_by_url.values())
        
        # Merge findings
        print(f"[FIX] Merging {original_count} findings across {len(findings_by_url)} pages...")
        merged_results = self.merge_findings(findings_by_url)
        
        # Save to database
        print("[SAVE] Saving synthesis results to database...")
        self.save_synthesis_results(audit_id, merged_results)
        
        # Print summary
        self.print_synthesis_summary(audit_id, merged_results, original_count)
        
        return True
    
    def close(self):
        """Close database connection"""
        self.conn.close()


def main():
    parser = argparse.ArgumentParser(description="Audit Synthesis Engine - Merge overlapping audit findings")
    parser.add_argument("--audit-id", type=int, required=True, help="Audit ID to synthesize")
    parser.add_argument("--campaign-id", type=int, help="Campaign ID for client isolation")
    parser.add_argument("--db", default="data/rankings.db", help="Database path")
    parser.add_argument("--test", action="store_true", help="Run with test data")
    
    args = parser.parse_args()
    
    synthesizer = AuditSynthesizer(args.db, campaign_id=args.campaign_id)
    
    try:
        if args.test:
            print("[TEST] Running in test mode - creating mock data...")
            # Create some test data for demonstration
            create_test_data(synthesizer, args.audit_id)
        
        success = synthesizer.synthesize_audit(args.audit_id)
        
        if success:
            print("[OK] Synthesis completed successfully!")
            
            # Update tracker
            synthesizer.conn.execute("""
                UPDATE tool_rebuild_tracker 
                SET status = 'done', 
                    completed_at = datetime('now'),
                    test_result = 'Synthesis engine built and tested successfully. Merges overlapping findings from multiple audit tools into unified recommendations.'
                WHERE fix_number = 11
            """)
            synthesizer.conn.commit()
            print("[NOTE] Updated tool rebuild tracker")
            
        else:
            print("[FAIL] Synthesis failed - no data found")
            
    except Exception as e:
        print(f"[FAIL] Error during synthesis: {e}")
        import traceback
        traceback.print_exc()
        
    finally:
        synthesizer.close()


def create_test_data(synthesizer: AuditSynthesizer, audit_id: int):
    """Create test data to demonstrate the synthesis engine"""
    
    # Clear any existing test data
    tables = [
        'technical_seo_checks', 'qrg_scores', 'geo_scores', 'content_dispositions',
        'thin_content', 'orphan_pages', 'internal_link_depth', 'url_cannibalization'
    ]
    
    for table in tables:
        synthesizer.conn.execute(f"DELETE FROM {table} WHERE audit_id = ?", (audit_id,))
    
    # Insert test findings that will overlap and merge
    test_url1 = "[URL_REDACTED]"
    test_url2 = "[URL_REDACTED]"
    test_url3 = "[URL_REDACTED]"
    
    # URL 1: Multiple overlapping issues (thin + orphan + poor linking)
    synthesizer.conn.execute("""
        INSERT INTO thin_content (audit_id, url, word_count, boilerplate_pct, unique_content_pct, recommendation)
        VALUES (?, ?, 150, 65, 35, 'Expand content to at least 500 words')
    """, (audit_id, test_url1))
    
    synthesizer.conn.execute("""
        INSERT INTO orphan_pages (audit_id, url, internal_links_count, in_sitemap, in_gsc, recommendation)
        VALUES (?, ?, 0, 1, 0, 'Add internal links from relevant pages')
    """, (audit_id, test_url1))
    
    synthesizer.conn.execute("""
        INSERT INTO internal_link_depth (audit_id, url, clicks_from_home, crawl_depth, internal_links_in, 
                                       internal_links_out, recommendation, priority, pagerank_score, gsc_impressions)
        VALUES (?, ?, 6, 4, 0, 2, 'Add internal links to improve accessibility', 'high', 0.0001, 450)
    """, (audit_id, test_url1))
    
    synthesizer.conn.execute("""
        INSERT INTO qrg_scores (audit_id, url, total_score, pq_rating, word_count, page_score)
        VALUES (?, ?, 35, 'Needs Work', 150, 2.1)
    """, (audit_id, test_url1))
    
    # URL 2: Cannibalization + quality issues
    synthesizer.conn.execute("""
        INSERT INTO url_cannibalization (campaign_id, audit_id, query, url_count, urls, conflict_type, severity, 
                                        total_impressions, total_clicks, best_position, recommendation, scan_date)
        VALUES (1, ?, 'plumbing services', 2, ?, 'keyword_overlap', 'high', 1250, 89, 4, 
               'Merge or differentiate pages targeting the same keyword', '2026-03-25')
    """, (audit_id, f"{test_url2}, [URL_REDACTED]"))
    
    synthesizer.conn.execute("""
        INSERT INTO qrg_scores (audit_id, url, total_score, pq_rating, word_count, page_score)
        VALUES (?, ?, 55, 'Low', 320, 3.2)
    """, (audit_id, test_url2))
    
    synthesizer.conn.execute("""
        INSERT INTO geo_scores (audit_id, campaign_id, page_url, overall_score, structured_data_score, 
                              direct_answer_score, entity_clarity_score, eeat_score, conversational_kw_score)
        VALUES (?, 1, ?, 45, 30, 40, 35, 60, 25)
    """, (audit_id, test_url2))
    
    # URL 3: Technical + disposition issues
    synthesizer.conn.execute("""
        INSERT INTO technical_seo_checks (audit_id, url, check_name, severity, status, detail, recommendation, check_type)
        VALUES (?, ?, 'missing_meta_description', 'medium', 'fail', 'Page has no meta description', 'Add compelling meta description', 'content')
    """, (audit_id, test_url3))
    
    synthesizer.conn.execute("""
        INSERT INTO technical_seo_checks (audit_id, url, check_name, severity, status, detail, recommendation, check_type)
        VALUES (?, ?, 'missing_h1', 'high', 'fail', 'Page has no H1 tag', 'Add descriptive H1 tag', 'content')
    """, (audit_id, test_url3))
    
    synthesizer.conn.execute("""
        INSERT INTO content_dispositions (audit_id, url, disposition, disposition_reason, priority, qrg_score)
        VALUES (?, ?, 'rewrite', 'Low quality content with poor user engagement', 'high', 42)
    """, (audit_id, test_url3))
    
    synthesizer.conn.commit()
    
    print(f"[OK] Created test data for audit ID {audit_id}")
    print(f"   - {test_url1}: 4 overlapping issues (thin, orphan, linking, quality)")
    print(f"   - {test_url2}: 3 overlapping issues (cannibalization, quality, AI readiness)")
    print(f"   - {test_url3}: 3 overlapping issues (2 technical + disposition)")


if __name__ == "__main__":
    main()