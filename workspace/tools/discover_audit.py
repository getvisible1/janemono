#!/usr/bin/env python3
"""
Google Discover Audit - Scores blog posts for Google Discover readiness.
Zero LLM tokens. Pure crawl data analysis.

Prefers canonical blog URLs from page_classifications (page_type='blog').
Falls back to blog_detection only when classifications are unavailable.
Checks: image width >= 1200px, headline engagement, content freshness,
article schema present, content length > 800 words.

Usage:
    python tools/discover_audit.py --audit-id N [--db data/rankings.db]
"""

import argparse
import json
import re
import sqlite3
import sys
from datetime import datetime, timedelta
from urllib.parse import urlparse

sys.stdout.reconfigure(encoding='utf-8')

ARCHIVE_PATH_HINTS = [
    '/author/', '/category/', '/categories/', '/tag/', '/tags/',
    '/feed/', '/page/'
]


def is_discover_post_url(url):
    path = (urlparse(url).path or '/').lower()
    if path in ('/blog', '/blog/', '/blogs', '/blogs/'):
        return False
    if any(hint in path for hint in ARCHIVE_PATH_HINTS):
        return False
    if re.search(r'/page/\d+/?$', path):
        return False
    return True


def score_discover_readiness(page):
    """
    Score a blog post for Google Discover readiness.
    Returns dict with individual scores and overall score.
    """
    url = page.get('url', '')
    title = (page.get('title') or '').strip()
    schema_json = page.get('schema_json', '')
    schema_types = page.get('schema_types', '') or ''
    raw_html = page.get('raw_html', '') or ''
    images = page.get('images', '') or ''
    word_count = page.get('word_count', 0) or 0

    scores = {
        'image_score': 0,
        'headline_score': 0,
        'freshness_score': 0,
        'schema_score': 0,
        'content_length_score': 0,
    }
    recommendations = []

    # ─── Image Score (25 points) ───
    large_image_found = False
    if images:
        try:
            # Parse images JSON if it's a string
            if isinstance(images, str):
                images_data = json.loads(images)
            else:
                images_data = images

            if isinstance(images_data, list):
                for img in images_data:
                    if isinstance(img, dict):
                        width = img.get('width', 0)
                        height = img.get('height', 0)
                        # Google Discover prefers 1200px+ width
                        if width >= 1200:
                            large_image_found = True
                            scores['image_score'] = 25
                            break
                        elif width >= 800:
                            scores['image_score'] = 15  # Partial credit
                        elif width >= 600:
                            scores['image_score'] = max(scores['image_score'], 10)
        except (json.JSONDecodeError, TypeError):
            pass

    if not large_image_found:
        if scores['image_score'] == 0:
            recommendations.append('Add high-resolution featured image (1200px+ width)')
        else:
            recommendations.append('Increase image width to 1200px+ for optimal Discover display')

    # ─── Headline Score (20 points) ───
    if title:
        title_len = len(title)
        words = title.split()
        word_count_title = len(words)

        # Optimal length: 6-12 words, 50-60 chars
        if 6 <= word_count_title <= 12 and 50 <= title_len <= 60:
            scores['headline_score'] = 20
        elif 4 <= word_count_title <= 15 and 40 <= title_len <= 70:
            scores['headline_score'] = 15
        elif word_count_title >= 3 and title_len >= 30:
            scores['headline_score'] = 10
        else:
            scores['headline_score'] = 5

        # Deductions for clickbait patterns
        clickbait_patterns = [
            r'\byou won\'t believe\b',
            r'\bshock\b.*\bstun\b',
            r'\bamaze\b.*\btrick\b',
            r'\bsecret\b.*\bdoctor\b',
            r'\b\d+\s+(weird|strange|shocking)\s+',
            r'\bthis\s+one\s+trick\b',
            r'\bhatehim\b|\bhate\s+her\b',
        ]

        for pattern in clickbait_patterns:
            if re.search(pattern, title.lower()):
                scores['headline_score'] = max(0, scores['headline_score'] - 10)
                recommendations.append('Remove clickbait language from headline')
                break

        # Bonus for question format (good for Discover)
        if title.strip().endswith('?'):
            scores['headline_score'] = min(20, scores['headline_score'] + 3)

        # Bonus for numbers (perform well)
        if re.search(r'\b\d+\b', title):
            scores['headline_score'] = min(20, scores['headline_score'] + 2)

    if scores['headline_score'] < 15:
        recommendations.append('Optimize headline length (6-12 words, 50-60 chars) and avoid clickbait')

    # ─── Freshness Score (20 points) ───
    date_published = None
    date_modified = None

    # Extract dates from schema
    if schema_json:
        try:
            schema_data = json.loads(schema_json) if isinstance(schema_json, str) else schema_json
            if isinstance(schema_data, list):
                for item in schema_data:
                    if isinstance(item, dict):
                        if 'datePublished' in item:
                            date_published = item['datePublished']
                        if 'dateModified' in item:
                            date_modified = item['dateModified']
        except (json.JSONDecodeError, TypeError):
            pass

    # Calculate freshness
    now = datetime.now()
    freshness_days = None

    # Use dateModified if available, otherwise datePublished
    target_date = date_modified or date_published
    if target_date:
        try:
            # Parse ISO date
            if 'T' in target_date:
                parsed_date = datetime.fromisoformat(target_date.replace('Z', '+00:00'))
            else:
                parsed_date = datetime.fromisoformat(target_date)
            freshness_days = (now - parsed_date).days
        except (ValueError, TypeError):
            pass

    if freshness_days is not None:
        if freshness_days <= 7:
            scores['freshness_score'] = 20  # Fresh content
        elif freshness_days <= 30:
            scores['freshness_score'] = 15
        elif freshness_days <= 90:
            scores['freshness_score'] = 10
        elif freshness_days <= 365:
            scores['freshness_score'] = 5
        else:
            scores['freshness_score'] = 0
            recommendations.append('Consider updating content with fresh information and dateModified')
    else:
        scores['freshness_score'] = 0
        recommendations.append('Add datePublished and dateModified to article schema')

    # ─── Schema Score (15 points) ───
    has_article_schema = 'Article' in schema_types or 'BlogPosting' in schema_types or 'NewsArticle' in schema_types

    if has_article_schema:
        scores['schema_score'] = 10

        # Check for enhanced schema elements
        if schema_json:
            try:
                schema_data = json.loads(schema_json) if isinstance(schema_json, str) else schema_json
                if isinstance(schema_data, list):
                    for item in schema_data:
                        if isinstance(item, dict):
                            schema_bonus = 0
                            # Author
                            if 'author' in item:
                                schema_bonus += 2
                            # Publisher
                            if 'publisher' in item:
                                schema_bonus += 2
                            # Image
                            if 'image' in item:
                                schema_bonus += 1
                            scores['schema_score'] = min(15, scores['schema_score'] + schema_bonus)
                            break
            except (json.JSONDecodeError, TypeError):
                pass
    else:
        recommendations.append('Add Article or BlogPosting schema markup')

    if scores['schema_score'] < 15:
        recommendations.append('Enhance schema with author, publisher, and image properties')

    # ─── Content Length Score (20 points) ───
    if word_count >= 1500:
        scores['content_length_score'] = 20
    elif word_count >= 1000:
        scores['content_length_score'] = 15
    elif word_count >= 800:
        scores['content_length_score'] = 10
    elif word_count >= 500:
        scores['content_length_score'] = 5
    else:
        scores['content_length_score'] = 0
        recommendations.append(f'Increase content length to 800+ words (current: {word_count})')

    if word_count < 800 and word_count >= 500:
        recommendations.append(f'Consider expanding content to 800+ words (current: {word_count})')

    # ─── Calculate Overall Score ───
    overall_score = sum(scores.values())

    # Overall recommendations based on score
    if overall_score >= 80:
        pass  # Excellent, no overall rec needed
    elif overall_score >= 60:
        recommendations.append('Good Discover readiness - implement remaining optimizations')
    elif overall_score >= 40:
        recommendations.append('Moderate Discover potential - focus on top-priority fixes')
    else:
        recommendations.append('Poor Discover readiness - requires significant optimization')

    return {
        'overall_score': overall_score,
        'image_score': scores['image_score'],
        'headline_score': scores['headline_score'],
        'freshness_score': scores['freshness_score'],
        'schema_score': scores['schema_score'],
        'content_length_score': scores['content_length_score'],
        'recommendations': '; '.join(recommendations) if recommendations else 'No issues found',
    }


def create_table(db_path):
    """Create discover_scores table."""
    conn = sqlite3.connect(db_path)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS discover_scores (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            audit_id INTEGER NOT NULL,
            page_url TEXT NOT NULL,
            overall_score INTEGER,
            image_score INTEGER,
            headline_score INTEGER,
            freshness_score INTEGER,
            schema_score INTEGER,
            content_length_score INTEGER,
            recommendations TEXT,
            created_at TEXT DEFAULT (datetime('now')),
            UNIQUE(audit_id, page_url)
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_discover_audit ON discover_scores(audit_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_discover_score ON discover_scores(audit_id, overall_score)")
    conn.commit()
    conn.close()


def store_results(db_path, audit_id, results):
    """Store Discover scores in DB."""
    conn = sqlite3.connect(db_path)
    for result in results:
        score = result['overall_score']
        if score >= 80:
            band = 'excellent'
        elif score >= 60:
            band = 'good'
        elif score >= 40:
            band = 'fair'
        else:
            band = 'poor'

        conn.execute("""
            INSERT OR REPLACE INTO discover_scores 
            (audit_id, campaign_id, page_url, score, band, notes,
             overall_score, image_score, headline_score, freshness_score, 
             schema_score, content_length_score, recommendations)
            VALUES (?, 0, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            audit_id,
            result['url'],
            score,
            band,
            result['recommendations'],
            score,
            result['image_score'],
            result['headline_score'],
            result['freshness_score'],
            result['schema_score'],
            result['content_length_score'],
            result['recommendations']
        ))
    conn.commit()
    conn.close()


def main():
    parser = argparse.ArgumentParser(description='Google Discover Audit - score blog posts for Discover readiness')
    parser.add_argument('--audit-id', type=int, required=True, help='Audit ID')
    parser.add_argument('--db', default='data/rankings.db', help='Database path')
    parser.add_argument('--dry-run', action='store_true', help='Show results without writing to DB')
    args = parser.parse_args()

    print("GOOGLE DISCOVER AUDIT")
    print(f"  Audit ID: {args.audit_id}")
    print(f"  Database: {args.db}")
    print()

    # Create table if needed
    if not args.dry_run:
        create_table(args.db)

    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row

    def table_exists(name):
        row = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
            (name,)
        ).fetchone()
        return bool(row)

    pages = []
    source_table = None

    if table_exists('page_classifications'):
        cursor = conn.execute("""
            SELECT cp.url AS url, cp.title, cp.schema_json, cp.schema_types, cp.raw_html,
                   cp.images, cp.word_count
            FROM page_classifications pc
            JOIN crawl_pages cp
              ON pc.audit_id = cp.audit_id
             AND LOWER(RTRIM(REPLACE(REPLACE(pc.url, 'https://www.', 'https://'), 'http://www.', 'http://'), '/'))
                 = LOWER(RTRIM(REPLACE(REPLACE(cp.url, 'https://www.', 'https://'), 'http://www.', 'http://'), '/'))
            WHERE pc.audit_id = ?
              AND pc.page_type = 'blog'
              AND COALESCE(pc.sub_type, 'article') NOT IN ('blog_hub', 'author_archive', 'category_archive', 'tag_archive', 'archive')
              AND cp.status_code = 200
            ORDER BY cp.url
        """, (args.audit_id,))
        pages = cursor.fetchall()
        if pages:
            source_table = 'page_classifications'

    if not pages and table_exists('blog_detection'):
        cursor = conn.execute("""
            SELECT cp.url AS url, cp.title, cp.schema_json, cp.schema_types, cp.raw_html,
                   cp.images, cp.word_count
            FROM blog_detection bd
            JOIN crawl_pages cp
              ON bd.audit_id = cp.audit_id
             AND LOWER(RTRIM(REPLACE(REPLACE(bd.url, 'https://www.', 'https://'), 'http://www.', 'http://'), '/'))
                 = LOWER(RTRIM(REPLACE(REPLACE(cp.url, 'https://www.', 'https://'), 'http://www.', 'http://'), '/'))
            WHERE bd.audit_id = ? AND bd.is_blog = 1 AND cp.status_code = 200
            ORDER BY cp.url
        """, (args.audit_id,))
        pages = cursor.fetchall()
        if pages:
            source_table = 'blog_detection'

    conn.close()

    if not pages:
        print(f"No blog posts found for audit_id {args.audit_id}")
        print("Expected page_classifications with page_type='blog' or fallback blog_detection rows.")
        return 0

    prefilter_count = len(pages)
    pages = [page for page in pages if is_discover_post_url(page['url'])]
    filtered_count = prefilter_count - len(pages)

    if not pages:
        print(f"No Discover-eligible blog posts found for audit_id {args.audit_id}")
        print("Rows existed, but all matched archive/category/author/feed filters.")
        return 0

    print(f"  Source table: {source_table}")
    print(f"  Blog posts to analyze: {len(pages)}")
    if filtered_count:
        print(f"  Filtered archive-like URLs: {filtered_count}")
    print()

    # Score each blog post
    results = []
    score_distribution = {'excellent': 0, 'good': 0, 'fair': 0, 'poor': 0}

    for page in pages:
        # Convert row to dict
        page_dict = {
            'url': page['url'],
            'title': page['title'],
            'schema_json': page['schema_json'],
            'schema_types': page['schema_types'],
            'raw_html': page['raw_html'],
            'images': page['images'],
            'word_count': page['word_count'],
        }

        scoring = score_discover_readiness(page_dict)
        scoring['url'] = page['url']
        results.append(scoring)

        # Categorize score
        score = scoring['overall_score']
        if score >= 80:
            score_distribution['excellent'] += 1
        elif score >= 60:
            score_distribution['good'] += 1
        elif score >= 40:
            score_distribution['fair'] += 1
        else:
            score_distribution['poor'] += 1

    # Report results
    print(f"DISCOVER READINESS SCORES:")
    print(f"  Excellent (80-100): {score_distribution['excellent']}")
    print(f"  Good (60-79):       {score_distribution['good']}")
    print(f"  Fair (40-59):       {score_distribution['fair']}")
    print(f"  Poor (0-39):        {score_distribution['poor']}")
    print()

    # Show top issues
    all_recommendations = []
    for result in results:
        if result['recommendations'] and result['recommendations'] != 'No issues found':
            recs = result['recommendations'].split('; ')
            all_recommendations.extend(recs)

    if all_recommendations:
        rec_counts = {}
        for rec in all_recommendations:
            rec_counts[rec] = rec_counts.get(rec, 0) + 1

        print("TOP DISCOVER OPTIMIZATION OPPORTUNITIES:")
        sorted_recs = sorted(rec_counts.items(), key=lambda x: x[1], reverse=True)[:5]
        for rec, count in sorted_recs:
            print(f"  [{count} posts] {rec}")
        print()

    # Show detailed results for lowest scoring posts
    lowest_scoring = sorted(results, key=lambda x: x['overall_score'])[:5]
    if lowest_scoring:
        print("LOWEST SCORING POSTS:")
        for result in lowest_scoring:
            url_short = result['url'][:80]
            print(f"  [{result['overall_score']}/100] {url_short}")
            print(f"    Image: {result['image_score']}/25 | Headline: {result['headline_score']}/20")
            print(f"    Freshness: {result['freshness_score']}/20 | Schema: {result['schema_score']}/15 | Length: {result['content_length_score']}/20")
            if result['recommendations'] and result['recommendations'] != 'No issues found':
                print(f"    Issues: {result['recommendations'][:100]}...")
        print()

    if args.dry_run:
        print("DRY RUN - no changes made")
        return 0

    # Store results
    store_results(args.db, args.audit_id, results)
    print(f"✓ Stored {len(results)} Discover readiness scores in database")

    # Summary stats
    avg_score = sum(r['overall_score'] for r in results) / len(results)
    print(f"✓ Average Discover score: {avg_score:.1f}/100")

    return 0


if __name__ == '__main__':
    sys.exit(main())