#!/usr/bin/env python3
"""
Example usage of PageRank Power Series tool
"""

import json
from pagerank import PageRankPowerSeries

def example_basic():
    """Basic usage example"""
    print("=== PageRank Power Series Example ===\n")
    
    # Load sample data
    with open('test_data/sample_crawler.json', 'r') as f:
        crawler_data = json.load(f)
    
    # Initialize calculator
    pagerank_calc = PageRankPowerSeries(alpha=0.85, tol=1e-8, max_iter=100)
    
    # Build graph from crawler data
    pagerank_calc.build_from_crawler_json(crawler_data)
    
    # Compute PageRank
    pagerank_scores = pagerank_calc.compute_pagerank()
    
    print("PageRank Scores:")
    print("-" * 60)
    for url, score in sorted(pagerank_scores.items(), key=lambda x: x[1], reverse=True):
        print(f"{score:.6f} - {url}")
    
    # Get dangling nodes
    dangling = pagerank_calc.get_dangling_nodes()
    print(f"\nDangling nodes: {dangling}")
    
    # Compute sensitivity
    sensitivity = pagerank_calc.compute_sensitivity()
    print("\nSensitivity Analysis:")
    print("-" * 60)
    for url, sens in sorted(sensitivity.items(), key=lambda x: x[1], reverse=True)[:3]:
        print(f"{sens:.6f} - {url}")

def example_simulation():
    """Link simulation example"""
    print("\n=== Link Simulation Example ===\n")
    
    with open('test_data/sample_crawler.json', 'r') as f:
        crawler_data = json.load(f)
    
    pagerank_calc = PageRankPowerSeries()
    pagerank_calc.build_from_crawler_json(crawler_data)
    pagerank_scores = pagerank_calc.compute_pagerank()
    
    # Simulate adding a link from contact page to about page
    new_links = [("[URL_REDACTED]", "[URL_REDACTED]")]
    
    deltas = pagerank_calc.simulate_link_addition(new_links, pagerank_scores)
    
    print("Simulation Results (adding contact->about link):")
    print("-" * 60)
    for url, delta in sorted(deltas.items(), key=lambda x: abs(x[1]), reverse=True):
        if abs(delta) > 1e-8:
            print(f"{delta:+.6f} - {url}")

if __name__ == "__main__":
    example_basic()
    example_simulation()