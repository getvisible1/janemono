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


def emit_summary(tool_name, audit_id, rows, status='ok', error=None):
    """Print JSON summary as last line — runner reads this."""
    summary = {
        'tool': tool_name,
        'audit_id': audit_id,
        'rows_inserted': rows,
        'status': status
    }
    if error:
        summary['error'] = error
    print(json.dumps(summary))


def create_dedup_hash(audit_id, page_url, check_name):
    """Create deduplication hash for recommendations"""
    combined = f"{audit_id}:{page_url}:{check_name}"
    return h[REDACTED_NAME]b.md5(combined.encode()).hexdigest()

def save_recommendation(conn, audit_id, campaign_id, page_url, category, title, details, priority, source_tool, check_name, junk_urls=None):
    """Save recommendation to recommendations table with dedup. Skips junk URLs.
    Uses conn (connection) instead of cursor to avoid interfering with open read cursors."""
    if not conn or not audit_id or not campaign_id:
        return False

    # Skip junk pages
    if junk_urls and page_url in junk_urls:
        return False
    junk_patterns = ['/cdn-cgi/', '/wp-admin/', '/wp-login', '/wp-includes/']
    if any(p in (page_url or '') for p in junk_patterns):
        return False

    dedup_hash = create_dedup_hash(audit_id, page_url, check_name)

    # Use a fresh cursor for dedup check + insert
    wc = conn.cursor()
    wc.execute("SELECT id FROM recommendations WHERE dedup_hash = ?", (dedup_hash,))
    if wc.fetchone():
        return False  # Skip duplicate

    wc.execute("""
        INSERT INTO recommendations
        (audit_id, campaign_id, page_url, category, title, details, priority, source_tool, dedup_hash)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (audit_id, campaign_id, page_url, category, title, details, priority, source_tool, dedup_hash))
    return True

class AuditSynthesisRebuilt:
    def __init__(self, db_path: str, audit_id: int, domain: str = None):
        self.db_path = db_path
        self.audit_id = audit_id
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self.recommendations_generated = 0
        self.skipped_checks = []

        # Get campaign_id for this audit
        cursor = self.conn.cursor()
        cursor.execute("SELECT campaign_id FROM audits WHERE id = ?", (audit_id,))
        result = cursor.fetchone()
        self.campaign_id = result['campaign_id'] if result else 0

        # Homepage URL for site-wide recs
        if domain:
            self.homepage_url = f"https://{domain}/"
        else:
            self.homepage_url = None

        if not self.campaign_id:
            print(f"  WARNING: No campaign_id found for audit {audit_id}. Recs may not save.")

        # Load junk page URLs from page_classifier (skip these in all checks)
        self.junk_urls = set()
        try:
            cursor.execute("SELECT url FROM page_classifications WHERE audit_id=? AND is_junk=1", (audit_id,))
            self.junk_urls = set(row['url'] for row in cursor.fetchall())
            if self.junk_urls:
                print(f"  [FILTER] Excluding {len(self.junk_urls)} classified junk pages from synthesis")
        except Exception:
            pass  # Table may not exist yet for older audits

    def _is_junk(self, url):
        """Check if a URL is classified as junk."""
        if url in self.junk_urls:
            return True
        # Also check common junk patterns as fallback
        junk_patterns = ['/cdn-cgi/', '/wp-admin/', '/wp-login', '/wp-includes/']
        return any(p in (url or '') for p in junk_patterns)

    def check_url_cannibalization(self, cursor):
        """Generate ONE consolidated recommendation per cannibalized keyword.
        URLs field is JSON array of objects: [{"url":"...","position":N,...}]
        Anchor-only variants (/#section) are collapsed to the base page.
        """
        # Cannibalization uses campaign_id (some rows have audit_id=NULL)
        cursor.execute("""
            SELECT query, urls, conflict_type, severity, total_impressions,
                   total_clicks, best_position, recommendation
            FROM url_cannibalization
            WHERE campaign_id = ? OR audit_id = ?
        """, (self.campaign_id, self.audit_id))

        seen_queries = set()
        for row in cursor:
            query = row['query']
            # Deduplicate - same query can appear multiple times in DB
            if query in seen_queries:
                continue
            seen_queries.add(query)

            conflict_type = row['conflict_type']

            # Parse URLs - handle JSON array or comma-separated
            raw_urls = row['urls'] or ''
            parsed_urls = []
            try:
                url_objects = json.loads(raw_urls)
                if isinstance(url_objects, list):
                    for obj in url_objects:
                        if isinstance(obj, dict) and 'url' in obj:
                            parsed_urls.append(obj['url'])
                        elif isinstance(obj, str):
                            parsed_urls.append(obj)
            except (json.JSONDecodeError, TypeError):
                # Fallback: comma-separated plain URLs
                parsed_urls = [u.strip() for u in raw_urls.split(',') if u.strip().startswith('http')]

            if not parsed_urls:
                continue

            # Collapse anchor-only URLs to base page (/#section → /)
            real_pages = set()
            for url in parsed_urls:
                from urllib.parse import urlparse as _urlparse
                p = _urlparse(url)
                base = f"{p.scheme}://{p.netloc}{p.path}"
                real_pages.add(base.rstrip('/') or base)

            real_pages = sorted(real_pages)
            if len(real_pages) < 2:
                continue  # Not real cannibalization if all anchors on same page

            # ONE consolidated rec - assign to the best-ranking page
            primary = real_pages[0]
            others = real_pages[1:]
            others_list = '\n'.join(f'  - {u}' for u in others)

            title = f"Resolve '{query}' cannibalization ({len(real_pages)} pages)"
            details = (
                f"WHAT: {len(real_pages)} pages compete for '{query}'\n"
                f"WHY: Keyword cannibalization splits ranking authority - Google can't decide which page to rank\n"
                f"HOW: Designate {primary} as the primary page. For the other pages:\n{others_list}\n"
                f"Either (a) add canonical to primary, (b) differentiate with unique keyword targets, "
                f"or (c) redirect if the page adds no unique value."
            )
            priority = 'high'

            if save_recommendation(self.conn, self.audit_id, self.campaign_id, primary, 'cannibalization',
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

                if save_recommendation(self.conn, self.audit_id, self.campaign_id, source_url, 'redirects',
                                     title, details, priority, 'audit_synthesis', f'redirect_chain_{source_url}'):
                    self.recommendations_generated += 1
        except sqlite3.OperationalError as e:
            self.skipped_checks.append(str(e)[:60])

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

            if save_recommendation(self.conn, self.audit_id, self.campaign_id, url, 'eeat',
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
                    actions.append("Add JSON-LD schema markup for the page's actual content")
                if direct_answer_score < 50:
                    actions.append("Format content for direct answers (lists, tables, clear definitions)")
                if entity_score < 50:
                    actions.append("Strengthen entity clarity (business name, location, services)")

                if not actions:
                    actions.append("Optimize for AI search visibility")

                priority = 'high' if overall_score < 50 else 'medium'
                details = f"WHAT: AI readiness score is {overall_score}/100\\nWHY: Poor AI readiness reduces visibility in AI search and voice queries\\nHOW: {'; '.join(actions)}"

                if save_recommendation(self.conn, self.audit_id, self.campaign_id, url, 'geo_readiness',
                                     title, details, priority, 'audit_synthesis', f'geo_score_{url}'):
                    self.recommendations_generated += 1
        except sqlite3.OperationalError as e:
            self.skipped_checks.append(str(e)[:60])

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

                if save_recommendation(self.conn, self.audit_id, self.campaign_id, url, 'entity_alignment',
                                     title, details, priority, 'audit_synthesis', f'entity_coverage_{url}'):
                    self.recommendations_generated += 1
        except sqlite3.OperationalError as e:
            self.skipped_checks.append(str(e)[:60])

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

                if save_recommendation(self.conn, self.audit_id, self.campaign_id, url, 'internal_links',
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

                if save_recommendation(self.conn, self.audit_id, self.campaign_id, url, 'internal_links',
                                     title, details, priority, 'audit_synthesis', f'deep_page_{url}'):
                    self.recommendations_generated += 1
        except sqlite3.OperationalError as e:
            self.skipped_checks.append(str(e)[:60])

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

                if save_recommendation(self.conn, self.audit_id, self.campaign_id, url, category,
                                     title, details, priority, 'audit_synthesis', f'disposition_{disposition}_{url}'):
                    self.recommendations_generated += 1
        except sqlite3.OperationalError as e:
            self.skipped_checks.append(str(e)[:60])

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

                if save_recommendation(self.conn, self.audit_id, self.campaign_id, url, 'schema',
                                     title, details, priority, 'audit_synthesis', f'schema_validation_{url}'):
                    self.recommendations_generated += 1
        except sqlite3.OperationalError as e:
            self.skipped_checks.append(str(e)[:60])

    def check_backlink_profile(self, cursor):
        """Generate backlink profile improvement recommendations"""
        try:
            cursor.execute("""
                SELECT referring_domains, total_backlinks, toxic_pct
                FROM backlink_profile
                WHERE audit_id = ?
            """, (self.audit_id,))

            row = cursor.fetchone()
            if row and self.homepage_url:
                referring_domains = row['referring_domains'] or 0
                total_backlinks = row['total_backlinks'] or 0
                toxic_pct = row['toxic_pct'] or 0

                homepage_url = self.homepage_url
                if True:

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
                        if save_recommendation(self.conn, self.audit_id, self.campaign_id, homepage_url, category,
                                             title, details, priority, 'audit_synthesis', f'backlink_{category}_{homepage_url}'):
                            self.recommendations_generated += 1
        except sqlite3.OperationalError as e:
            self.skipped_checks.append(str(e)[:60])

    def check_topical_authority(self, cursor):
        """Generate topical authority improvement recommendations"""
        try:
            if not self.homepage_url:
                return
            homepage_url = self.homepage_url

            cursor.execute("""
                SELECT topic_cluster, page_count, content_depth, gap_details
                FROM topical_authority
                WHERE audit_id = ? AND page_count < 3
            """, (self.audit_id,))

            for row in cursor:
                    topic_cluster = row['topic_cluster']
                    page_count = row['page_count']
                    content_depth = row['content_depth']
                    gap_details = row['gap_details']

                    title = f"Expand '{topic_cluster}' topical authority"
                    details = f"WHAT: Only {page_count} pages covering '{topic_cluster}' topic\\nWHY: Thin topical coverage reduces search authority\\nHOW: Create 3-5 additional pages covering {gap_details or 'related subtopics'}"
                    priority = 'medium'

                    if save_recommendation(self.conn, self.audit_id, self.campaign_id, homepage_url, 'content_strategy',
                                         title, details, priority, 'audit_synthesis', f'topical_authority_{topic_cluster}'):
                        self.recommendations_generated += 1
        except sqlite3.OperationalError as e:
            self.skipped_checks.append(str(e)[:60])

    def check_linguistic_context(self, cursor):
        """Generate recs for pages with low linguistic context scores."""
        try:
            cursor.execute("""
                SELECT page_url, overall_score, grade, found, total
                FROM context_map_scores WHERE audit_id=? AND overall_score < 40
                ORDER BY overall_score ASC
            """, (self.audit_id,))
            for row in cursor:
                url, score, grade, found, total = row['page_url'], row['overall_score'], row['grade'], row['found'], row['total']
                title = f"Improve linguistic context coverage ({score}% - Grade {grade})"
                details = (f"WHAT: Only {found}/{total} expected linguistic elements found on page\n"
                          f"WHY: Pages missing expected industry terminology rank lower for topic relevance\n"
                          f"HOW: Add missing terms from context map. Message @[REDACTED_NAME] on Slack for full gap list.")
                priority = 'high' if score < 25 else 'medium'
                save_recommendation(self.conn, self.audit_id, self.campaign_id, url, 'linguistic_context',
                                  title, details, priority, 'audit_synthesis', f'linguistic_{url}')
                self.recommendations_generated += 1
        except sqlite3.OperationalError as e:
            self.skipped_checks.append(f'linguistic_context: {str(e)[:60]}')

    def check_semantic_triples(self, cursor):
        """Generate recs for pages with missing semantic triples."""
        try:
            cursor.execute("""
                SELECT url, COUNT(*) as missing_count
                FROM semantic_triples WHERE audit_id=? AND status='missing'
                GROUP BY url ORDER BY missing_count DESC
            """, (self.audit_id,))
            for row in cursor:
                url, missing = row['url'], row['missing_count']
                title = f"Add {missing} missing semantic triples"
                details = (f"WHAT: {missing} expected brand/service/location triples not found on page\n"
                          f"WHY: Missing triples weaken entity relationships and topical authority\n"
                          f"HOW: Add brand+service+location statements. Message @[REDACTED_NAME] on Slack for specific triples.")
                priority = 'high' if missing > 3 else 'medium'
                save_recommendation(self.conn, self.audit_id, self.campaign_id, url, 'semantic_triples',
                                  title, details, priority, 'audit_synthesis', f'triples_{url}')
                self.recommendations_generated += 1
        except sqlite3.OperationalError as e:
            self.skipped_checks.append(f'semantic_triples: {str(e)[:60]}')

    def check_discover_readiness(self, cursor):
        """Generate recs for blog posts with poor Discover scores."""
        try:
            cursor.execute("""
                SELECT page_url, overall_score, image_score, headline_score, 
                       freshness_score, schema_score, content_length_score, recommendations
                FROM discover_scores WHERE audit_id=? AND overall_score < 50
                ORDER BY overall_score ASC
            """, (self.audit_id,))
            for row in cursor:
                url = row['page_url']
                score = row['overall_score']
                recs_text = row['recommendations'] or ''
                title = f"Improve Discover readiness ({score}/100)"
                details = (f"WHAT: Blog post scores {score}/100 for Google Discover eligibility\n"
                          f"WHY: Low Discover readiness means missing potential traffic from Google's feed\n"
                          f"HOW: {recs_text[:200]}")
                priority = 'medium'
                save_recommendation(self.conn, self.audit_id, self.campaign_id, url, 'discover_readiness',
                                  title, details, priority, 'audit_synthesis', f'discover_{url}')
                self.recommendations_generated += 1
        except sqlite3.OperationalError as e:
            self.skipped_checks.append(f'discover: {str(e)[:60]}')

    def check_gsc_indexing(self, cursor):
        """Generate recs for pages with indexing issues."""
        try:
            cursor.execute("""
                SELECT url, coverage_state, indexing_state, last_crawl_time
                FROM url_inspections WHERE campaign_id=?
                AND coverage_state NOT IN ('Submitted and indexed')
                AND coverage_state NOT LIKE '%redirect%'
            """, (self.campaign_id,))
            for row in cursor:
                url = row['url']
                coverage = row['coverage_state']
                indexing = row['indexing_state']
                if 'not indexed' in (coverage or '').lower():
                    title = f"Fix indexing: {coverage}"
                    details = (f"WHAT: Google reports page as '{coverage}'\n"
                              f"WHY: Non-indexed pages get zero organic traffic\n"
                              f"HOW: Check content quality, internal links, and submit for re-indexing via GSC")
                    priority = 'high'
                elif 'unknown' in (coverage or '').lower():
                    title = "Page unknown to Google"
                    details = (f"WHAT: Google has never seen this URL\n"
                              f"WHY: Page won't appear in search results until discovered and indexed\n"
                              f"HOW: Add internal links, include in XML sitemap, submit via GSC")
                    priority = 'high'
                elif 'noindex' in (coverage or '').lower():
                    title = "Page blocked by noindex tag"
                    details = (f"WHAT: Page has noindex directive preventing indexing\n"
                              f"WHY: Intentional noindex is fine, but verify this page SHOULD be excluded\n"
                              f"HOW: If page should be indexed, remove noindex meta tag or HTTP header")
                    priority = 'medium'
                else:
                    continue
                save_recommendation(self.conn, self.audit_id, self.campaign_id, url, 'indexing',
                                  title, details, priority, 'audit_synthesis', f'gsc_{coverage}_{url}')
                self.recommendations_generated += 1
        except sqlite3.OperationalError as e:
            self.skipped_checks.append(f'gsc_indexing: {str(e)[:60]}')

    def check_pagerank_issues(self, cursor):
        """Generate recs for pages with PageRank problems."""
        try:
            cursor.execute("""
                SELECT url, pagerank_score, inlinks, outlinks, is_dangling
                FROM pagerank_scores WHERE audit_id=? AND is_dangling=1
            """, (self.audit_id,))
            for row in cursor:
                url = row['url']
                title = "Fix dangling page (no outbound links)"
                details = (f"WHAT: Page has {row['inlinks']} inbound links but 0 outbound links\n"
                          f"WHY: Dangling pages hoard PageRank instead of distributing it to related pages\n"
                          f"HOW: Add 3-5 contextual internal links to related service/practice pages")
                priority = 'medium'
                save_recommendation(self.conn, self.audit_id, self.campaign_id, url, 'internal_links',
                                  title, details, priority, 'audit_synthesis', f'dangling_{url}')
                self.recommendations_generated += 1
        except sqlite3.OperationalError as e:
            self.skipped_checks.append(f'pagerank: {str(e)[:60]}')

    def check_pagespeed_issues(self, cursor):
        """Generate recs for slow pages."""
        try:
            cursor.execute("""
                SELECT url, mobile_performance, lcp_ms, cls, tbt_ms
                FROM pagespeed_scores WHERE audit_id=? AND mobile_performance < 50
                ORDER BY mobile_performance ASC
            """, (self.audit_id,))
            for row in cursor:
                url = row['url']
                mobile = row['mobile_performance']
                lcp = row['lcp_ms']
                actions = []
                if lcp and lcp > 4000:
                    actions.append(f"Reduce LCP from {lcp/1000:.1f}s to under 2.5s (optimize images, server response)")
                if row['cls'] and row['cls'] > 0.1:
                    actions.append(f"Fix CLS of {row['cls']:.3f} (add image dimensions, avoid layout shifts)")
                if row['tbt_ms'] and row['tbt_ms'] > 300:
                    actions.append(f"Reduce TBT from {row['tbt_ms']:.0f}ms (defer non-critical JS)")
                if not actions:
                    actions.append("Optimize page load performance")
                title = f"Fix page speed (mobile: {mobile}/100)"
                details = (f"WHAT: Mobile performance score is {mobile}/100\n"
                          f"WHY: Slow pages hurt rankings and user experience\n"
                          f"HOW: {'; '.join(actions)}")
                priority = 'high' if mobile < 30 else 'medium'
                save_recommendation(self.conn, self.audit_id, self.campaign_id, url, 'pagespeed',
                                  title, details, priority, 'audit_synthesis', f'pagespeed_{url}')
                self.recommendations_generated += 1
        except sqlite3.OperationalError as e:
            self.skipped_checks.append(f'pagespeed: {str(e)[:60]}')

    def check_thin_content(self, cursor):
        """Generate recs for thin content pages."""
        try:
            cursor.execute("""
                SELECT url, word_count, recommendation as reason
                FROM thin_content WHERE audit_id=?
            """, (self.audit_id,))
            for row in cursor:
                url = row['url']
                wc = row['word_count'] or 0
                title = f"Expand thin content ({wc} words)"
                details = (f"WHAT: Page has only {wc} words of content\n"
                          f"WHY: Thin content signals low value to Google and hurts rankings\n"
                          f"HOW: Expand to 800+ words with detailed, expert content covering the topic thoroughly")
                priority = 'high'
                save_recommendation(self.conn, self.audit_id, self.campaign_id, url, 'thin_content',
                                  title, details, priority, 'audit_synthesis', f'thin_{url}')
                self.recommendations_generated += 1
        except sqlite3.OperationalError as e:
            self.skipped_checks.append(f'thin_content: {str(e)[:60]}')

    def check_sitemap_gaps(self, cursor):
        """Generate recs from sitemap analysis data."""
        try:
            cursor.execute("""
                SELECT domain, total_sitemap_urls, important_crawled_not_in_sitemap, 
                       urls_in_sitemap_not_crawled, notes
                FROM sitemap_analysis WHERE audit_id=?
            """, (self.audit_id,))
            row = cursor.fetchone()
            if row and self.homepage_url:
                missing_from_sitemap = row['important_crawled_not_in_sitemap'] or 0
                in_sitemap_not_crawled = row['urls_in_sitemap_not_crawled'] or 0
                
                if missing_from_sitemap and str(missing_from_sitemap) != '0':
                    title = "Add important pages to XML sitemap"
                    details = (f"WHAT: {missing_from_sitemap} crawled pages are not in the sitemap\n"
                              f"WHY: Sitemap helps Google discover and prioritize pages for crawling\n"
                              f"HOW: Add missing URLs to sitemap.xml")
                    save_recommendation(self.conn, self.audit_id, self.campaign_id, self.homepage_url, 'sitemap',
                                      title, details, 'medium', 'audit_synthesis', 'sitemap_missing')
                    self.recommendations_generated += 1
                
                if in_sitemap_not_crawled and str(in_sitemap_not_crawled) != '0':
                    title = "Clean up sitemap (contains non-crawlable URLs)"
                    details = (f"WHAT: {in_sitemap_not_crawled} sitemap URLs couldn't be crawled\n"
                              f"WHY: Stale sitemap entries waste crawl budget\n"
                              f"HOW: Remove non-existent or redirecting URLs from sitemap.xml")
                    save_recommendation(self.conn, self.audit_id, self.campaign_id, self.homepage_url, 'sitemap',
                                      title, details, 'low', 'audit_synthesis', 'sitemap_stale')
                    self.recommendations_generated += 1
        except sqlite3.OperationalError as e:
            self.skipped_checks.append(f'sitemap: {str(e)[:60]}')

    def check_cannibalization_from_campaign(self, cursor):
        """Generate cannibalization recs using campaign_id (fixes empty urls JSON issue)."""
        try:
            cursor.execute("""
                SELECT query, url_count, severity, total_impressions, best_position
                FROM url_cannibalization 
                WHERE campaign_id=? AND severity='high' AND url_count >= 2
                ORDER BY total_impressions DESC
                LIMIT 50
            """, (self.campaign_id,))
            for row in cursor:
                query = row['query']
                url_count = row['url_count']
                impressions = row['total_impressions']
                position = row['best_position']
                if not self.homepage_url:
                    continue
                title = f"Resolve '{query}' cannibalization ({url_count} pages)"
                details = (f"WHAT: {url_count} pages compete for '{query}' ({impressions} impressions, best pos {position})\n"
                          f"WHY: Keyword cannibalization splits ranking authority\n"
                          f"HOW: Designate one primary page, differentiate or redirect the others. Message @[REDACTED_NAME] for full URL list.")
                priority = 'high'
                save_recommendation(self.conn, self.audit_id, self.campaign_id, self.homepage_url, 'cannibalization',
                                  title, details, priority, 'audit_synthesis', f'cannibal_{query}')
                self.recommendations_generated += 1
        except sqlite3.OperationalError as e:
            self.skipped_checks.append(f'cannibalization: {str(e)[:60]}')

    def check_page_consolidation(self, cursor):
        """Generate recs for pages flagged for merge/redirect."""
        try:
            cursor.execute("""
                SELECT primary_url, secondary_url, similarity_score, recommendation_type, reason
                FROM consolidation_recommendations
                WHERE audit_id=? AND recommendation_type IN ('merge', 'redirect')
                ORDER BY similarity_score DESC
            """, (self.audit_id,))
            for row in cursor:
                primary = row['primary_url']
                secondary = row['secondary_url']
                rec_type = row['recommendation_type']
                similarity = row['similarity_score']
                reason = row['reason'] or ''
                if rec_type == 'merge':
                    title = f"Merge with {secondary[-40:]}"
                    details = (f"WHAT: Pages are {similarity}% similar\n"
                              f"WHY: {reason or 'Duplicate/near-duplicate content splits ranking authority'}\n"
                              f"HOW: Combine best content into primary page, 301 redirect secondary to primary")
                else:
                    title = f"Redirect to {primary[-40:]}"
                    details = (f"WHAT: Pages are {similarity}% similar\n"
                              f"WHY: {reason or 'True duplicate — redirect to canonical version'}\n"
                              f"HOW: Implement 301 redirect from {secondary} to {primary}")
                priority = 'high' if similarity and similarity > 90 else 'medium'
                save_recommendation(self.conn, self.audit_id, self.campaign_id, secondary, 'consolidation',
                                  title, details, priority, 'audit_synthesis', f'consolidate_{secondary}')
                self.recommendations_generated += 1
        except sqlite3.OperationalError as e:
            self.skipped_checks.append(f'consolidation: {str(e)[:60]}')

    def check_competitor_gaps(self, cursor):
        """Generate site-wide rec comparing client vs competitors."""
        try:
            if not self.homepage_url:
                return
            cursor.execute("""
                SELECT domain, authority_score, organic_keywords, organic_traffic, backlinks, referring_domains, is_client
                FROM competitor_overview WHERE audit_id=?
                ORDER BY is_client DESC, organic_traffic DESC
            """, (self.audit_id,))
            rows = cursor.fetchall()
            if len(rows) < 2:
                return
            client = rows[0]
            competitors = rows[1:]
            gaps = []
            for comp in competitors:
                if (comp['authority_score'] or 0) > (client['authority_score'] or 0):
                    gaps.append(f"{comp['domain']} has AS {comp['authority_score']} vs your {client['authority_score']}")
                if (comp['organic_traffic'] or 0) > (client['organic_traffic'] or 0) * 2:
                    gaps.append(f"{comp['domain']} has {comp['organic_traffic']} traffic vs your {client['organic_traffic']}")
            if gaps:
                title = f"Close competitive gaps ({len(competitors)} competitors analyzed)"
                details = (f"WHAT: Client trails competitors in key metrics\n"
                          f"WHY: {'; '.join(gaps[:5])}\n"
                          f"HOW: Focus on backlink acquisition, content expansion, and authority building")
                save_recommendation(self.conn, self.audit_id, self.campaign_id, self.homepage_url, 'competitor_gap',
                                  title, details, 'high', 'audit_synthesis', 'competitor_overview')
                self.recommendations_generated += 1
        except sqlite3.OperationalError as e:
            self.skipped_checks.append(f'competitor: {str(e)[:60]}')

    def check_pagerank_low_service(self, cursor):
        """Flag service pages with very low PageRank."""
        try:
            # Get median PageRank for reference
            cursor.execute("""
                SELECT url, pagerank_score, inlinks
                FROM pagerank_scores WHERE audit_id=?
                AND url IN (SELECT url FROM page_classifications WHERE audit_id=? AND page_type IN ('service_page','geo_service_page','homepage'))
                AND pagerank_score < 0.001
                ORDER BY pagerank_score ASC
            """, (self.audit_id, self.audit_id))
            for row in cursor:
                url = row['url']
                pr = row['pagerank_score'] or 0
                inlinks = row['inlinks'] or 0
                title = f"Boost PageRank (score: {pr:.6f}, {inlinks} inlinks)"
                details = (f"WHAT: Service page has very low PageRank ({pr:.6f}) with only {inlinks} internal links\n"
                          f"WHY: Low PageRank means Google sees this page as low-authority\n"
                          f"HOW: Add internal links from high-authority pages (homepage, top service pages)")
                priority = 'medium'
                save_recommendation(self.conn, self.audit_id, self.campaign_id, url, 'internal_links',
                                  title, details, priority, 'audit_synthesis', f'low_pr_{url}')
                self.recommendations_generated += 1
        except sqlite3.OperationalError as e:
            self.skipped_checks.append(f'pagerank_low: {str(e)[:60]}')

    def check_schema_missing_types(self, cursor):
        """Flag service pages with only BreadcrumbList schema (no service-specific schema)."""
        try:
            cursor.execute("""
                SELECT sv.url, sv.schema_type
                FROM schema_validation sv
                JOIN page_classifications pc ON sv.url = pc.url AND pc.audit_id = sv.audit_id
                WHERE sv.audit_id=? AND pc.page_type IN ('service_page','geo_service_page')
                AND (sv.schema_type = 'BreadcrumbList' OR sv.schema_type = ', BreadcrumbList' OR sv.schema_type IS NULL OR sv.schema_type = '')
            """, (self.audit_id,))
            for row in cursor:
                url = row['url']
                title = "Add service-specific schema markup"
                details = (f"WHAT: Service page only has BreadcrumbList schema\n"
                          f"WHY: Missing LegalService/Service schema reduces rich snippet eligibility\n"
                          f"HOW: Add LegalService JSON-LD with attorney name, location, practice area, contact info")
                priority = 'medium'
                save_recommendation(self.conn, self.audit_id, self.campaign_id, url, 'schema',
                                  title, details, priority, 'audit_synthesis', f'schema_missing_{url}')
                self.recommendations_generated += 1
        except sqlite3.OperationalError as e:
            self.skipped_checks.append(f'schema_missing: {str(e)[:60]}')

    def check_qrg_specific_failures(self, cursor):
        """Generate recs for specific QRG check failures even on high-scoring pages."""
        try:
            import json as _json
            cursor.execute("""
                SELECT url, total_score, checks_json
                FROM qrg_scores WHERE audit_id=? AND checks_json IS NOT NULL
            """, (self.audit_id,))
            for row in cursor:
                url = row['url']
                try:
                    checks = _json.loads(row['checks_json'])
                except:
                    continue
                # Check for author missing
                author = checks.get('author', {})
                if not author.get('found', True):
                    title = "Add author attribution"
                    details = (f"WHAT: No author byline found on page\n"
                              f"WHY: Author attribution is a key E-E-A-T signal, especially for YMYL content\n"
                              f"HOW: Add 'By [Attorney Name], Esq.' below H1 + Person schema")
                    save_recommendation(self.conn, self.audit_id, self.campaign_id, url, 'eeat',
                                      title, details, 'medium', 'audit_synthesis', f'qrg_author_{url}')
                    self.recommendations_generated += 1
                # Check for date missing
                date_pub = checks.get('date_published', {})
                if not date_pub.get('found', True):
                    title = "Add publication/update date"
                    details = (f"WHAT: No published or updated date found\n"
                              f"WHY: Content freshness signals matter for ranking and user trust\n"
                              f"HOW: Add 'Last Updated: [date]' visible on page + dateModified in schema")
                    save_recommendation(self.conn, self.audit_id, self.campaign_id, url, 'eeat',
                                      title, details, 'low', 'audit_synthesis', f'qrg_date_{url}')
                    self.recommendations_generated += 1
        except sqlite3.OperationalError as e:
            self.skipped_checks.append(f'qrg_specific: {str(e)[:60]}')

    def synthesize_audit(self):
        """Run all cross-page analysis and generate recommendations"""
        print(f"[REFRESH] Starting rebuilt audit synthesis for audit ID: {self.audit_id}")
        
        # Use separate cursors for reading and writing to avoid cursor interference
        cursor = self.conn.cursor()  # For reading
        self.write_cursor = self.conn.cursor()  # For writing

        # Run all cross-page checks
        print("[NOTE] Analyzing cannibalization conflicts...")
        self.check_url_cannibalization(cursor)
        self.check_cannibalization_from_campaign(self.conn.cursor())

        print("[NOTE] Checking redirect chains...")
        self.check_redirect_chains(cursor)

        print("[NOTE] Analyzing E-E-A-T gaps...")
        self.check_qrg_scores(self.conn.cursor())

        print("[NOTE] Checking GEO/AI readiness...")
        self.check_geo_scores(self.conn.cursor())

        print("[NOTE] Analyzing entity coverage...")
        self.check_page_entities(self.conn.cursor())

        print("[NOTE] Checking internal link equity...")
        self.check_internal_link_equity(self.conn.cursor())

        print("[NOTE] Processing content dispositions...")
        self.check_content_dispositions(self.conn.cursor())

        print("[NOTE] Validating schema consistency...")
        self.check_schema_consistency(self.conn.cursor())

        print("[NOTE] Analyzing backlink profile...")
        self.check_backlink_profile(self.conn.cursor())

        print("[NOTE] Checking topical authority...")
        self.check_topical_authority(self.conn.cursor())

        print("[NOTE] Checking linguistic context gaps...")
        self.check_linguistic_context(self.conn.cursor())

        print("[NOTE] Checking semantic triple gaps...")
        self.check_semantic_triples(self.conn.cursor())

        print("[NOTE] Checking Discover readiness...")
        self.check_discover_readiness(self.conn.cursor())

        print("[NOTE] Checking GSC indexing issues...")
        self.check_gsc_indexing(self.conn.cursor())

        print("[NOTE] Checking PageRank issues...")
        self.check_pagerank_issues(self.conn.cursor())

        print("[NOTE] Checking PageSpeed issues...")
        self.check_pagespeed_issues(self.conn.cursor())

        print("[NOTE] Checking thin content...")
        self.check_thin_content(self.conn.cursor())

        print("[NOTE] Checking sitemap gaps...")
        self.check_sitemap_gaps(self.conn.cursor())

        print("[NOTE] Checking page consolidation...")
        self.check_page_consolidation(self.conn.cursor())

        print("[NOTE] Checking competitor gaps...")
        self.check_competitor_gaps(self.conn.cursor())

        print("[NOTE] Checking low PageRank service pages...")
        self.check_pagerank_low_service(self.conn.cursor())

        print("[NOTE] Checking missing schema types...")
        self.check_schema_missing_types(self.conn.cursor())

        print("[NOTE] Checking specific QRG failures...")
        self.check_qrg_specific_failures(self.conn.cursor())

        self.conn.commit()

        # Count recs by category
        cat_cursor = self.conn.cursor()
        cat_cursor.execute("""
            SELECT category, COUNT(*) FROM recommendations
            WHERE audit_id=? AND source_tool='audit_synthesis'
            GROUP BY category ORDER BY COUNT(*) DESC
        """, (self.audit_id,))

        print(f"\n[OK] Audit synthesis complete!")
        print(f"[FIX] Cross-page recommendations generated: {self.recommendations_generated}")
        print(f"\nBy category:")
        for row in cat_cursor:
            print(f"  {row[0]}: {row[1]}")

        if self.skipped_checks:
            print(f"\nSkipped checks (missing tables): {', '.join(self.skipped_checks)}")

        return True

    def close(self):
        """Close database connection"""
        self.conn.close()

def main():
    parser = argparse.ArgumentParser(description="Audit Synthesis Engine v2.0 - Rebuilt for specific cross-page analysis")
    parser.add_argument("--audit-id", type=int, required=True, help="Audit ID to synthesize")
    parser.add_argument("--domain", default=None, help="Client domain for site-wide recs (e.g., [REDACTED_NAME]law.com)")
    parser.add_argument("--db", default="data/rankings.db", help="Database path")

    args = parser.parse_args()

    synthesizer = AuditSynthesisRebuilt(args.db, args.audit_id, args.domain)

    try:
        success = synthesizer.synthesize_audit()

        if success:
            print("[OK] Synthesis completed successfully!")
            cur = synthesizer.conn.cursor()
            cur.execute("SELECT COUNT(*) FROM recommendations WHERE audit_id = ? AND source_tool = 'audit_synthesis'", (args.audit_id,))
            rows = cur.fetchone()[0]
            emit_summary('audit_synthesis', args.audit_id, rows)
        else:
            print("[FAIL] Synthesis failed")
            emit_summary('audit_synthesis', args.audit_id, 0, 'error', 'Synthesis failed')

    except Exception as e:
        print(f"[FAIL] Error during synthesis: {e}")
        import traceback
        traceback.print_exc()
        emit_summary('audit_synthesis', args.audit_id, 0, 'error', str(e))

    finally:
        synthesizer.close()

if __name__ == "__main__":
    main()