#!/usr/bin/env python3
"""
QRG Page Quality Scorer

Takes SEO crawler JSON as input and scores each page on Google's Page Quality scale (Lowest → Highest).
Splits into site-wide checks (run once) + per-page checks. Zero tokens - uses crawler data directly.

Usage:
    python qrg_score.py --crawl path/to/crawl-dir --output report.md [--json output.json] [--ymyl] [--industry law|medical|ecommerce|home-services|general|coaching]
"""

import sys
import os
import json
import argparse
import re
from datetime import datetime
from urllib.parse import urlparse
from pathlib import Path

# Windows UTF-8 compatibility
if sys.stdout.encoding != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8')


class QRGScorer:
    def __init__(self, ymyl=False, industry='general'):
        self.ymyl = ymyl
        self.industry = industry
        self.site_data = {}
        self.pages = []
        self.domain = None

    def load_crawl_data(self, crawl_path):
        """Load crawler JSON data from directory or file"""
        crawl_path = Path(crawl_path)

        if crawl_path.is_dir():
            # Look for JSON files in directory
            json_files = list(crawl_path.glob('*.json'))
            if not json_files:
                raise ValueError(f"No JSON files found in {crawl_path}")
            crawl_file = json_files[0]  # Take first JSON file
        else:
            crawl_file = crawl_path

        print(f"Loading crawl data from: {crawl_file}", flush=True)

        with open(crawl_file, 'r', encoding='utf-8') as f:
            data = json.load(f)

        self.domain = data.get('domain', '')
        self.pages = data.get('pages', [])

        print(f"Loaded {len(self.pages)} pages for domain: {self.domain}", flush=True)
        return data

    def _live_check_url(self, url):
        """Quick HEAD request to check if a URL exists (200/301/302 = exists)"""
        import urllib.request, ssl
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        try:
            req = urllib.request.Request(url, method='HEAD', headers={
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
            })
            resp = urllib.request.urlopen(req, context=ctx, timeout=5)
            return resp.status in (200, 301, 302)
        except Exception:
            return False

    def _check_policy_page(self, label, crawl_patterns, live_paths, urls, url_paths, points):
        """Check for a policy/trust page in crawl data first, then fall back to live URL checks"""
        # First check crawl data
        found = any(any(pattern in path for pattern in crawl_patterns) for path in url_paths)
        found_url = next((url for url, path in zip(urls, url_paths)
                         if any(pattern in path for pattern in crawl_patterns)), None)
        source = 'crawl'

        # If not in crawl, try live URL checks
        if not found and self.domain:
            base = f"https://{self.domain}"
            for live_path in live_paths:
                test_url = base + live_path
                if self._live_check_url(test_url):
                    found = True
                    found_url = test_url
                    source = 'live'
                    break

        return {'found': found, 'url': found_url, 'points': points if found else 0, 'source': source}

    def check_site_wide(self):
        """Run site-wide checks across all pages (crawl data + live URL fallback)"""
        print("Running site-wide checks...", flush=True)

        urls = [page.get('url', '') for page in self.pages]
        url_paths = [urlparse(url).path.lower() for url in urls]

        # Also check internal links from all crawled pages for policy URLs
        all_internal_hrefs = set()
        for page in self.pages:
            for link in page.get('internal_links', []):
                href = link.get('href', '')
                if href:
                    all_internal_hrefs.add(urlparse(href).path.lower())

        combined_paths = list(set(url_paths) | all_internal_hrefs)

        site_score = 0
        site_checks = {}

        # 1. About page (5 pts)
        result = self._check_policy_page('about',
            ['/about', '/about-us', '/company/about', '/about-us/', '/company/about-'],
            ['/about', '/about-us', '/about-us/', '/company/about-attic-projects/'],
            urls, combined_paths, 5)
        site_checks['about_page'] = result
        site_score += result['points']

        # 2. Contact page (5 pts)
        result = self._check_policy_page('contact',
            ['/contact', '/contact-us', '/contact-us/', '/contact/'],
            ['/contact', '/contact-us', '/contact-us/', '/company/contact-us/'],
            urls, combined_paths, 5)
        site_checks['contact_page'] = result
        site_score += result['points']

        # 3. Privacy policy (3 pts)
        result = self._check_policy_page('privacy',
            ['/privacy', '/privacy-policy', '/privacy-policy/', '/legal/privacy'],
            ['/privacy-policy', '/privacy-policy/', '/resources/privacy-policy/'],
            urls, combined_paths, 3)
        site_checks['privacy_policy'] = result
        site_score += result['points']

        # 4. Terms/refund policy (3 pts)
        result = self._check_policy_page('terms',
            ['/terms', '/terms-of-service', '/refund', '/return-policy', '/terms/', '/legal/terms', '/warranty'],
            ['/terms', '/terms-of-service/', '/resources/warranty/'],
            urls, combined_paths, 3)
        site_checks['terms_policy'] = result
        site_score += result['points']

        # 5. HTTPS (5 pts)
        https_count = sum(1 for url in urls if url.startswith('https://'))
        https_all = https_count == len(urls) if urls else False
        site_checks['https'] = {'all_https': https_all, 'https_count': https_count, 'total_pages': len(urls), 'points': 5 if https_all else 0}
        site_score += 5 if https_all else 0

        # 6. NAP consistency (4 pts) - Check phone numbers and addresses
        phone_numbers = set()
        addresses = set()

        for page in self.pages:
            # Extract phone numbers from contact links and body text
            contact_links = page.get('contact_links', [])
            for link in contact_links:
                if link.get('href', '').startswith('tel:'):
                    phone = re.sub(r'[^\d]', '', link['href'].replace('tel:', ''))
                    if len(phone) >= 10:
                        phone_numbers.add(phone[-10:])  # Last 10 digits

            # Look for address patterns in text (basic patterns)
            paragraphs = page.get('paragraphs', [])
            for para in paragraphs:
                text = para if isinstance(para, str) else para.get('text', '')
                # Simple address pattern - could be enhanced
                if any(word in text.lower() for word in ['street', 'avenue', 'road', 'drive', 'blvd', 'ave', 'st.']):
                    addresses.add(text.strip()[:100])  # First 100 chars as identifier

        nap_consistent = len(phone_numbers) <= 1 and len(addresses) <= 2  # Allow some variation
        site_checks['nap_consistency'] = {
            'consistent': nap_consistent,
            'phone_numbers': list(phone_numbers),
            'addresses': len(addresses),
            'points': 4 if nap_consistent else 0
        }
        site_score += 4 if nap_consistent else 0

        # 7. Schema coverage (5 pts)
        pages_with_schema = sum(1 for page in self.pages if page.get('schema_types'))
        schema_coverage = (pages_with_schema / len(self.pages)) * 100 if self.pages else 0
        schema_points = min(5, int(schema_coverage / 20))  # 1 point per 20% coverage
        site_checks['schema_coverage'] = {
            'coverage_percent': schema_coverage,
            'pages_with_schema': pages_with_schema,
            'total_pages': len(self.pages),
            'points': schema_points
        }
        site_score += schema_points

        self.site_data = {
            'score': site_score,
            'max_score': 30,
            'checks': site_checks
        }

        return self.site_data

    def score_page(self, page):
        """Score individual page"""
        url = page.get('url', '')
        score = 0
        checks = {}

        # 1. MC Depth (0-15 pts) - Weighted rubric: word count, subtopics, specifics/examples, FAQ/Q&A
        word_count = page.get('word_count', 0)
        headings = page.get('heading_sequence', [])
        paragraphs = page.get('paragraphs', [])

        # Word count component (0-6 pts)
        if word_count >= 2500:
            word_points = 6  # Comprehensive
        elif word_count >= 1500:
            word_points = 4  # Substantial
        elif word_count >= 800:
            word_points = 3  # Moderate
        elif word_count >= 300:
            word_points = 1  # Thin
        else:
            word_points = 0  # Very thin

        # Subtopic coverage (0-4 pts) - Count H2/H3 headings as subtopics
        h2_h3_count = sum(1 for h in headings if h.get('level') in ['h2', 'h3'])
        if h2_h3_count >= 8:
            subtopic_points = 4
        elif h2_h3_count >= 5:
            subtopic_points = 3
        elif h2_h3_count >= 3:
            subtopic_points = 2
        elif h2_h3_count >= 1:
            subtopic_points = 1
        else:
            subtopic_points = 0

        # Specifics/examples (0-3 pts) - Look for specific patterns
        specifics_count = 0
        example_patterns = [r'\bfor example\b', r'\bsuch as\b', r'\bincluding\b', r'\be\.g\.\b',
                          r'\bspecifically\b', r'\bnamely\b', r'\$[0-9,]+', r'\b[0-9]+%\b']

        for para in paragraphs:
            text = para if isinstance(para, str) else para.get('text', '')
            for pattern in example_patterns:
                if re.search(pattern, text, re.IGNORECASE):
                    specifics_count += 1
                    break  # Only count once per paragraph

        if specifics_count >= 8:
            specifics_points = 3
        elif specifics_count >= 4:
            specifics_points = 2
        elif specifics_count >= 1:
            specifics_points = 1
        else:
            specifics_points = 0

        # FAQ/Q&A content (0-2 pts) - Look for question patterns
        faq_count = 0
        question_patterns = [r'\?', r'\bwhat\s', r'\bhow\s', r'\bwhy\s', r'\bwhen\s', r'\bwhere\s',
                           r'\bfaq\b', r'\bfrequently asked\b']

        for para in paragraphs:
            text = para if isinstance(para, str) else para.get('text', '')
            for pattern in question_patterns:
                if re.search(pattern, text, re.IGNORECASE):
                    faq_count += 1
                    break  # Only count once per paragraph

        # Also check headings for question patterns
        for heading in headings:
            heading_text = heading.get('text', '')
            if any(re.search(pattern, heading_text, re.IGNORECASE) for pattern in question_patterns):
                faq_count += 1

        if faq_count >= 5:
            faq_points = 2
        elif faq_count >= 2:
            faq_points = 1
        else:
            faq_points = 0

        mc_points = word_points + subtopic_points + specifics_points + faq_points

        checks['mc_depth'] = {
            'word_count': word_count,
            'word_points': word_points,
            'subtopics': h2_h3_count,
            'subtopic_points': subtopic_points,
            'specifics_count': specifics_count,
            'specifics_points': specifics_points,
            'faq_count': faq_count,
            'faq_points': faq_points,
            'total_points': mc_points,
            'category': 'comprehensive' if mc_points >= 12 else
                       'substantial' if mc_points >= 9 else
                       'moderate' if mc_points >= 5 else
                       'thin' if mc_points >= 2 else 'very_thin',
            'points': mc_points
        }
        score += mc_points

        # 2. Schema markup (0-10 pts)
        schema_types = page.get('schema_types', [])
        schema_count = len(schema_types) if schema_types else 0

        if schema_count >= 3:
            schema_points = 10
        elif schema_count >= 2:
            schema_points = 7
        elif schema_count >= 1:
            schema_points = 4
        else:
            schema_points = 0

        checks['schema'] = {
            'types': schema_types,
            'count': schema_count,
            'points': schema_points
        }
        score += schema_points

        # 3. Author byline (0-4 pts) - Only for blog pages
        paragraphs = page.get('paragraphs', [])
        json_ld = page.get('json_ld', [])
        author_found = False

        # Detect page type
        from urllib.parse import urlparse
        page_path = urlparse(url).path.lower()
        is_blog_page = '/blog/' in page_path or '/news/' in page_path or '/articles/' in page_path

        if is_blog_page:
            for para in paragraphs:
                text = (para if isinstance(para, str) else para.get('text', '')).lower()
                if any(pattern in text for pattern in ['by ', 'author:', 'written by', 'posted by']):
                    author_found = True
                    break

            # Also check schema for author
            json_ld = page.get('json_ld', [])
            schema_author = any('author' in str(schema).lower() for schema in json_ld)

            author_points = 4 if (author_found or schema_author) else 0
        else:
            # Non-blog pages don't need author bylines
            schema_author = False
            author_points = 4  # Give points for not being a blog

        checks['author'] = {
            'found': author_found or schema_author,
            'in_text': author_found,
            'in_schema': schema_author,
            'points': author_points,
            'page_type': 'blog' if is_blog_page else 'non-blog'
        }
        score += author_points

        # 4. Date published (0-4 pts)
        date_found = False
        # Check schema for datePublished
        for schema in json_ld:
            if isinstance(schema, dict) and ('datePublished' in schema or 'dateCreated' in schema):
                date_found = True
                break

        # Check for date patterns in text
        if not date_found:
            for para in paragraphs:
                text = para if isinstance(para, str) else para.get('text', '')
                # Look for date patterns
                if re.search(r'\b\d{1,2}[/-]\d{1,2}[/-]\d{4}\b|\b\w+ \d{1,2}, \d{4}\b', text):
                    date_found = True
                    break

        date_points = 4 if date_found else 0
        checks['date_published'] = {
            'found': date_found,
            'points': date_points
        }
        score += date_points

        # 5. Heading structure (0-7 pts)
        headings = page.get('heading_sequence', [])
        h1_count = page.get('h1_count', 0)

        heading_issues = []
        if h1_count != 1:
            heading_issues.append(f"Wrong H1 count: {h1_count}")

        # Check for proper hierarchy and empty headings
        prev_level = 0
        for heading in headings:
            level = int(heading.get('level', 'h1')[1])  # Extract number from h1, h2, etc.
            text = heading.get('text', '').strip()

            if not text:
                heading_issues.append("Empty heading found")

            if level > prev_level + 1:
                heading_issues.append(f"Skipped heading level: {heading['level']}")

            prev_level = level

        heading_points = max(0, 7 - len(heading_issues))
        checks['heading_structure'] = {
            'h1_count': h1_count,
            'issues': heading_issues,
            'points': heading_points
        }
        score += heading_points

        # 6. Image alt coverage (0-5 pts)
        images = page.get('images', [])
        images_count = len(images)
        images_missing_alt = page.get('images_missing_alt', 0)

        if images_count > 0:
            alt_coverage = ((images_count - images_missing_alt) / images_count) * 100
            alt_points = min(5, int(alt_coverage / 20))  # 1 point per 20% coverage
        else:
            alt_coverage = 100  # No images = perfect coverage
            alt_points = 5

        checks['image_alt'] = {
            'total_images': images_count,
            'missing_alt': images_missing_alt,
            'coverage_percent': alt_coverage,
            'points': alt_points
        }
        score += alt_points

        # 7. Internal links (0-8 pts)
        internal_links_count = page.get('internal_links_count', 0)

        if internal_links_count >= 10:
            internal_points = 8
        elif internal_links_count >= 5:
            internal_points = 6
        elif internal_links_count >= 2:
            internal_points = 4
        else:
            internal_points = 0  # Orphan page

        checks['internal_links'] = {
            'count': internal_links_count,
            'orphan': internal_links_count < 2,
            'points': internal_points
        }
        score += internal_points

        # 8. External/source links (0-5 pts)
        external_links_count = page.get('external_links_count', 0)

        if external_links_count >= 5:
            external_points = 5
        elif external_links_count >= 3:
            external_points = 4
        elif external_links_count >= 1:
            external_points = 2
        else:
            external_points = 0

        checks['external_links'] = {
            'count': external_links_count,
            'points': external_points
        }
        score += external_points

        # 9. Contact signals (0-5 pts)
        contact_links_count = page.get('contact_links_count', 0)

        # Also check for phone/email patterns in text
        contact_signals = contact_links_count
        for para in paragraphs:
            text = para if isinstance(para, str) else para.get('text', '')
            if re.search(r'\b\d{3}[.-]\d{3}[.-]\d{4}\b|\(\d{3}\)\s*\d{3}[.-]\d{4}', text):
                contact_signals += 1
            if re.search(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b', text):
                contact_signals += 1

        contact_points = min(5, contact_signals)
        checks['contact_signals'] = {
            'contact_links': contact_links_count,
            'total_signals': contact_signals,
            'points': contact_points
        }
        score += contact_points

        # 10. Title/H1 quality (0-7 pts)
        title = page.get('title', '').strip()
        h1s = page.get('h1s', [])
        h1 = h1s[0] if h1s else ''

        title_h1_issues = []
        if not title:
            title_h1_issues.append("Missing title")
        if not h1:
            title_h1_issues.append("Missing H1")
        if len(title) > 60:
            title_h1_issues.append("Title too long")
        if len(title) < 30:
            title_h1_issues.append("Title too short")

        # Check if title and H1 are related (simple word overlap check)
        if title and h1:
            title_words = set(title.lower().split())
            h1_words = set(h1.lower().split())
            common_words = title_words.intersection(h1_words)
            if len(common_words) < 2:
                title_h1_issues.append("Title and H1 not aligned")

        title_h1_points = max(0, 7 - len(title_h1_issues))
        checks['title_h1'] = {
            'title': title,
            'title_length': len(title),
            'h1': h1,
            'issues': title_h1_issues,
            'points': title_h1_points
        }
        score += title_h1_points

        # Zero-word sanity check
        if word_count == 0 and page.get('status_code') == 200:
            # This page likely has crawl data issues
            score = 0
            checks['crawl_data_suspect'] = True

        # YMYL adjustments
        if self.ymyl:
            # Double author/credentials weight
            if 'author' in checks:
                author_bonus = checks['author']['points']
                score += author_bonus
                checks['author']['ymyl_bonus'] = author_bonus

            # Cap at Medium if missing policies
            if (not self.site_data['checks']['privacy_policy']['found'] or
                not self.site_data['checks']['terms_policy']['found']):
                max_total = 55  # Medium cap
                total_with_site = score + self.site_data['score']
                if total_with_site > max_total:
                    score = max_total - self.site_data['score']
                    checks['ymyl_policy_cap'] = True

            # Cap at Low+ if no schema
            if not schema_types:
                max_total = 35  # Low+ cap
                total_with_site = score + self.site_data['score']
                if total_with_site > max_total:
                    score = max_total - self.site_data['score']
                    checks['ymyl_schema_cap'] = True

        return {
            'url': url,
            'score': score,
            'max_score': 70,
            'checks': checks
        }

    def get_pq_rating(self, total_score):
        """Convert total score to Page Quality rating"""
        if total_score >= 76:
            return "Highest"
        elif total_score >= 56:
            return "High"
        elif total_score >= 36:
            return "Medium"
        elif total_score >= 21:
            return "Low"
        else:
            return "Lowest"

    def generate_report(self, output_file, json_file=None):
        """Generate markdown and optional JSON report"""

        # Score all pages
        page_scores = []
        for page in self.pages:
            page_score = self.score_page(page)

            # Data suspect check: if page score is 0 (all metrics zero/missing),
            # the crawler likely failed to extract content. Don't add site-wide
            # score - flag it instead of generating misleading scores.
            if page_score['score'] == 0:
                page_score['data_suspect'] = True
                total_score = 0
            else:
                page_score['data_suspect'] = False
                total_score = page_score['score'] + self.site_data['score']

            page_score['total_score'] = total_score
            page_score['pq_rating'] = self.get_pq_rating(total_score)
            page_scores.append(page_score)

        # Sort by score (worst to best)
        page_scores.sort(key=lambda x: x['total_score'])

        # Calculate summary stats
        avg_score = sum(ps['total_score'] for ps in page_scores) / len(page_scores) if page_scores else 0
        avg_rating = self.get_pq_rating(avg_score)

        best_page = page_scores[-1] if page_scores else None
        worst_page = page_scores[0] if page_scores else None

        critical_issues = sum(1 for ps in page_scores if ps['total_score'] < 36)  # Medium and below

        # Generate markdown report
        report = f"""# QRG Page Quality Audit: {self.domain}
Date: {datetime.now().strftime('%Y-%m-%d')}
Industry: {self.industry}
YMYL: {'yes' if self.ymyl else 'no'}

## Site-Wide Score: {self.site_data['score']}/{self.site_data['max_score']} - {self.get_pq_rating(self.site_data['score'])}
"""

        # Site-wide checks
        checks = self.site_data['checks']
        report += f"- About page: {'✅' if checks['about_page']['found'] else '❌'}"
        if checks['about_page']['url']:
            report += f" {checks['about_page']['url']}"
        report += "\n"

        report += f"- Contact page: {'✅' if checks['contact_page']['found'] else '❌'}"
        if checks['contact_page']['url']:
            report += f" {checks['contact_page']['url']}"
        report += "\n"

        report += f"- Privacy policy: {'✅' if checks['privacy_policy']['found'] else '❌'}"
        if checks['privacy_policy']['url']:
            report += f" {checks['privacy_policy']['url']}"
        report += "\n"

        report += f"- Terms/refund: {'✅' if checks['terms_policy']['found'] else '❌'}"
        if checks['terms_policy']['url']:
            report += f" {checks['terms_policy']['url']}"
        report += "\n"

        report += f"- HTTPS: {'✅' if checks['https']['all_https'] else '❌'}"
        if not checks['https']['all_https']:
            report += f" ({checks['https']['https_count']}/{checks['https']['total_pages']} pages)"
        report += "\n"

        report += f"- NAP consistency: {'✅' if checks['nap_consistency']['consistent'] else '❌'}"
        if not checks['nap_consistency']['consistent']:
            report += f" ({len(checks['nap_consistency']['phone_numbers'])} phone numbers, {checks['nap_consistency']['addresses']} addresses)"
        report += "\n"

        report += f"- Schema coverage: {checks['schema_coverage']['coverage_percent']:.1f}% of pages\n"

        report += "\n## Page Scores (sorted worst to best)\n\n"

        # Individual page scores
        for page_score in page_scores:
            url = page_score['url']
            total = page_score['total_score']
            rating = page_score['pq_rating']

            report += f"### {url} - Score: {total}/100 - {rating}\n\n"
            report += "| Check | Score | Details |\n"
            report += "|-------|-------|---------|\n"

            for check_name, check_data in page_score['checks'].items():
                if check_name.endswith('_cap') or check_name.endswith('_bonus'):
                    continue  # Skip YMYL modifiers in table

                score_text = f"{check_data.get('points', 0)}"

                if check_name == 'mc_depth':
                    max_points = 15
                    details = f"{check_data['word_count']} words, {check_data['subtopics']} subtopics, {check_data['specifics_count']} specifics, {check_data['faq_count']} Q&A ({check_data['category']})"
                elif check_name == 'schema':
                    max_points = 10
                    details = f"{', '.join(check_data['types']) if check_data['types'] else 'None'}"
                elif check_name == 'author':
                    max_points = 4
                    details = "found" if check_data['found'] else "not found"
                    if self.ymyl and check_data.get('ymyl_bonus'):
                        score_text += f"+{check_data['ymyl_bonus']} (YMYL)"
                elif check_name == 'date_published':
                    max_points = 4
                    details = "found" if check_data['found'] else "not found"
                elif check_name == 'heading_structure':
                    max_points = 7
                    details = f"H1 count: {check_data['h1_count']}, Issues: {len(check_data['issues'])}"
                elif check_name == 'image_alt':
                    max_points = 5
                    details = f"{check_data['coverage_percent']:.1f}% coverage ({check_data['total_images']} images)"
                elif check_name == 'internal_links':
                    max_points = 8
                    details = f"{check_data['count']} links"
                    if check_data['orphan']:
                        details += " (orphan)"
                elif check_name == 'external_links':
                    max_points = 5
                    details = f"{check_data['count']} links"
                elif check_name == 'contact_signals':
                    max_points = 5
                    details = f"{check_data['total_signals']} signals"
                elif check_name == 'title_h1':
                    max_points = 7
                    details = f"Title: {check_data['title_length']} chars, Issues: {len(check_data['issues'])}"
                else:
                    max_points = "?"
                    details = str(check_data)

                report += f"| {check_name.replace('_', ' ').title()} | {score_text}/{max_points} | {details} |\n"

            # Issues and recommendations
            issues = []
            recommendations = []

            for check_name, check_data in page_score['checks'].items():
                if check_name == 'mc_depth' and check_data['points'] < 9:
                    category = check_data['category']
                    issues.append(f"Insufficient content depth ({category})")
                    recs = []
                    if check_data['word_points'] < 4:
                        recs.append(f"expand to {1500 if check_data['word_count'] < 800 else 2500}+ words")
                    if check_data['subtopic_points'] < 3:
                        recs.append(f"add {5 - check_data['subtopics']} more H2/H3 subtopics")
                    if check_data['specifics_points'] < 2:
                        recs.append("add specific examples, statistics, or data")
                    if check_data['faq_points'] < 1:
                        recs.append("add FAQ section or Q&A content")
                    recommendations.append(f"MC depth: {', '.join(recs)}")
                elif check_name == 'schema' and not check_data['types']:
                    issues.append("No schema markup")
                    recommendations.append("Add relevant schema markup (Organization, Service, etc.)")
                elif check_name == 'author' and not check_data['found']:
                    issues.append("Missing author byline")
                    recommendations.append("Add author information")
                elif check_name == 'heading_structure' and check_data['issues']:
                    issues.extend(check_data['issues'])
                    recommendations.append("Fix heading structure issues")
                elif check_name == 'internal_links' and check_data['orphan']:
                    issues.append("Orphan page (few internal links)")
                    recommendations.append("Add more internal links to this page")
                elif check_name == 'image_alt' and check_data['coverage_percent'] < 80:
                    issues.append(f"Poor image alt coverage ({check_data['coverage_percent']:.1f}%)")
                    recommendations.append("Add alt text to all images")

            if 'ymyl_policy_cap' in page_score['checks']:
                issues.append("YMYL site missing required policies")
            if 'ymyl_schema_cap' in page_score['checks']:
                issues.append("YMYL site with no schema markup")

            if issues:
                report += f"\n**Issues:** {'; '.join(issues)}\n"
            if recommendations:
                report += f"**Recommendations:** {'; '.join(recommendations)}\n"

            report += "\n"

        # Summary
        best_info = f"{best_page['url']} ({best_page['total_score']}/100 - {best_page['pq_rating']})" if best_page else 'N/A'
        worst_info = f"{worst_page['url']} ({worst_page['total_score']}/100 - {worst_page['pq_rating']})" if worst_page else 'N/A'

        report += f"""## Summary
- Pages audited: {len(page_scores)}
- Average PQ: {avg_rating} ({avg_score:.1f}/100)
- Highest: {best_info}
- Lowest: {worst_info}
- Critical issues: {critical_issues} pages below Medium quality
"""

        # Write markdown report
        with open(output_file, 'w', encoding='utf-8') as f:
            f.write(report)

        print(f"Markdown report written to: {output_file}", flush=True)

        # Write JSON if requested
        if json_file:
            json_data = {
                'domain': self.domain,
                'audit_date': datetime.now().isoformat(),
                'industry': self.industry,
                'ymyl': self.ymyl,
                'site_wide': self.site_data,
                'pages': page_scores,
                'summary': {
                    'total_pages': len(page_scores),
                    'average_score': avg_score,
                    'average_rating': avg_rating,
                    'best_page': best_page,
                    'worst_page': worst_page,
                    'critical_issues': critical_issues
                }
            }

            with open(json_file, 'w', encoding='utf-8') as f:
                json.dump(json_data, f, indent=2, ensure_ascii=False)

            print(f"JSON report written to: {json_file}", flush=True)

        return {
            'total_pages': len(page_scores),
            'average_score': avg_score,
            'average_rating': avg_rating,
            'critical_issues': critical_issues
        }


def main():
    parser = argparse.ArgumentParser(description='QRG Page Quality Scorer')
    parser.add_argument('--crawl', required=True, help='Path to crawler output directory or JSON file')
    parser.add_argument('--output', required=True, help='Markdown report output path')
    parser.add_argument('--json', help='Optional JSON output path')
    parser.add_argument('--ymyl', action='store_true', help='Flag for YMYL site (raises thresholds)')
    parser.add_argument('--industry', choices=['law', 'medical', 'ecommerce', 'home-services', 'general', 'coaching'],
                       default='general', help='Industry context for scoring')

    args = parser.parse_args()

    try:
        # Initialize scorer
        scorer = QRGScorer(ymyl=args.ymyl, industry=args.industry)

        # Load crawl data
        scorer.load_crawl_data(args.crawl)

        # Run site-wide checks
        scorer.check_site_wide()

        # Generate reports
        summary = scorer.generate_report(args.output, args.json)

        # Print summary
        print(f"\n=== QRG SCORING COMPLETE ===", flush=True)
        print(f"Domain: {scorer.domain}", flush=True)
        print(f"Pages audited: {summary['total_pages']}", flush=True)
        print(f"Average PQ rating: {summary['average_rating']} ({summary['average_score']:.1f}/100)", flush=True)
        print(f"Critical issues: {summary['critical_issues']} pages", flush=True)
        print(f"Report saved to: {args.output}", flush=True)
        if args.json:
            print(f"JSON data saved to: {args.json}", flush=True)

    except Exception as e:
        print(f"Error: {e}", flush=True)
        sys.exit(1)


if __name__ == '__main__':
    main()