#!/usr/bin/env python3
"""
Example usage of crawl_dedup_filter.py
"""

import sys

sys.stdout.reconfigure(encoding='utf-8')
import os
sys.path.append(os.path.dirname(__file__))

from crawl_dedup_filter import filter_crawl_pages, get_redirect_tasks

# Example crawl data (simulated)
example_pages = [
    {'url': '[URL_REDACTED]', 'status_code': 301, 'redirect_to': '[URL_REDACTED]', 'content': ''},
    {'url': '[URL_REDACTED]', 'status_code': 200, 'content': 'Homepage content'},
    {'url': '[URL_REDACTED]', 'status_code': 200, 'content': 'Page content'},
    {'url': '[URL_REDACTED]', 'status_code': 200, 'content': 'Page content'},
    {'url': '[URL_REDACTED]', 'status_code': 301, 'redirect_to': '[URL_REDACTED]'},
    {'url': '[URL_REDACTED]', 'status_code': 200, 'content': 'New page content'},
    {'url': '[URL_REDACTED]', 'status_code': 404},
]

if __name__ == '__main__':
    print("Original pages:", len(example_pages))
    
    # Filter to get clean pages for downstream processing
    clean_pages = filter_crawl_pages(example_pages)
    print(f"Clean pages: {len(clean_pages)}")
    for page in clean_pages:
        print(f"  {page['url']}")
    
    # Get redirect chain recommendations
    redirect_tasks = get_redirect_tasks(example_pages)
    print(f"\\nRedirect tasks: {len(redirect_tasks)}")
    for task in redirect_tasks:
        print(f"  Fix: {task['source_url']} -> {task['destination_url']} ({task['hop_count']} hops)")