#!/usr/bin/env python3
"""
PageRank Power Series CLI for SEO Audits
Analyze internal link structure and PageRank distribution
"""

import argparse
import json
import sys
import os
import sqlite3
from datetime import datetime
import numpy as np
from typing import Dict, List, Tuple, Optional
from pagerank import PageRankPowerSeries


def load_crawler_json(file_path: str) -> Dict:
    """Load SEO crawler JSON output"""
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        print(f"Error: File not found: {file_path}")
        sys.exit(1)
    except json.JSONDecodeError:
        print(f"Error: Invalid JSON in file: {file_path}")
        sys.exit(1)


def load_edge_list_csv(file_path: str) -> List[Tuple[str, str]]:
    """Load edge list from CSV file"""
    edges = []
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            for line_num, line in enumerate(f, 1):
                line = line.strip()
                if line and not line.startswith('#'):
                    parts = line.split(',', 1)
                    if len(parts) == 2:
                        from_url, to_url = parts[0].strip(), parts[1].strip()
                        if from_url and to_url:
                            edges.append((from_url, to_url))
                    else:
                        print(f"Warning: Invalid line {line_num}: {line}")
        return edges
    except FileNotFoundError:
        print(f"Error: File not found: {file_path}")
        sys.exit(1)


def parse_simulation_links(sim_str: str) -> List[Tuple[str, str]]:
    """Parse simulation links from string format"""
    links = []
    if not sim_str:
        return links
    
    for link_pair in sim_str.split(','):
        link_pair = link_pair.strip()
        if '->' in link_pair:
            parts = link_pair.split('->', 1)
            from_url, to_url = parts[0].strip(), parts[1].strip()
            if from_url and to_url:
                links.append((from_url, to_url))
        else:
            print(f"Warning: Invalid link format: {link_pair}")
    
    return links


def save_pagerank_to_db(audit_id, pagerank_scores, inlink_counts, outlink_counts, db_path="data/rankings.db"):
    """Save PageRank scores to database."""
    if not audit_id or not pagerank_scores:
        return
    
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        # Create table if not exists (defensive)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS pagerank_scores (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                audit_id INTEGER,
                url TEXT,
                pagerank REAL,
                inlinks INTEGER,
                outlinks INTEGER,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(audit_id, url)
            )
        """)
        
        # Insert PageRank scores
        for url, pagerank in pagerank_scores.items():
            inlinks = inlink_counts.get(url, 0)
            outlinks = outlink_counts.get(url, 0)
            
            cursor.execute("""
                INSERT OR REPLACE INTO pagerank_scores 
                (audit_id, url, pagerank, inlinks, outlinks, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                audit_id,
                url,
                pagerank,
                inlinks,
                outlinks,
                datetime.now().isoformat()
            ))
        
        conn.commit()
        conn.close()
        print(f"Saved {len(pagerank_scores)} PageRank scores to database")
    except Exception as e:
        print(f"DB save error: {e}")


def generate_report(pagerank_calc: PageRankPowerSeries, 
                   pagerank_scores: Dict[str, float],
                   sensitivity: Dict[str, float]) -> Dict:
    """Generate comprehensive SEO report"""
    n = pagerank_calc.P.shape[0] if pagerank_calc.P is not None else 0
    
    # Calculate percentiles
    ranks = list(pagerank_scores.values())
    if ranks:
        sorted_ranks = sorted(ranks)
        percentiles = {}
        for url, rank in pagerank_scores.items():
            idx = sorted_ranks.index(rank)
            percentiles[url] = (idx / len(ranks)) * 100
    else:
        percentiles = {}
    
    # Get inlink and outlink counts
    inlink_counts = {}
    outlink_counts = {}
    
    if pagerank_calc.P is not None:
        for i in range(n):
            url = pagerank_calc.idx_to_url[i]
            outlink_counts[url] = pagerank_calc.P[i].nnz
            inlink_counts[url] = pagerank_calc.P[:, i].nnz
    
    # Build pages array
    pages = []
    for url, rank in pagerank_scores.items():
        is_dangling = url in pagerank_calc.get_dangling_nodes()
        sens = sensitivity.get(url, 0.0)
        
        # Classify stability
        if sens > np.percentile(list(sensitivity.values()), 90):
            classification = "fragile"
        elif sens > np.percentile(list(sensitivity.values()), 75):
            classification = "moderate"
        else:
            classification = "strong"
        
        pages.append({
            'url': url,
            'rank': float(rank),
            'rank_percentile': float(percentiles.get(url, 0.0)),
            'inlinks': int(inlink_counts.get(url, 0)),
            'outlinks': int(outlink_counts.get(url, 0)),
            'is_dangling': bool(is_dangling),
            'sensitivity': float(sens),
            'classification': classification
        })
    
    # Get rank sinks and fragile pages
    rank_sinks = pagerank_calc.get_rank_sinks(pagerank_scores)
    fragile_pages = []
    for page in pages:
        if page['classification'] == 'fragile' and page['sensitivity'] > 0:
            fragile_pages.append({
                'url': page['url'],
                'sensitivity': page['sensitivity']
            })
    
    # Generate recommendations
    recommendations = pagerank_calc.generate_recommendations(pagerank_scores, sensitivity)
    
    return {
        'summary': {
            'total_pages': n,
            'dangling_pages': len(pagerank_calc.get_dangling_nodes()),
            'iterations': pagerank_calc.iterations,
            'error_bound': float(pagerank_calc.error_bound),
            'alpha': float(pagerank_calc.alpha),
            'link_mode': getattr(pagerank_calc, '_link_mode', 'unknown'),
        },
        'pages': sorted(pages, key=lambda x: x['rank'], reverse=True),
        'dangling_pages': pagerank_calc.get_dangling_nodes(),
        'rank_sinks': rank_sinks,
        'fragile_pages': sorted(fragile_pages, key=lambda x: x['sensitivity'], reverse=True),
        'recommendations': recommendations
    }


def print_human_summary(report: Dict, top_n: int = 10, link_mode: str = None) -> None:
    """Print human-readable summary"""
    summary = report['summary']
    pages = report['pages']
    
    print("\n" + "="*80)
    print("PAGERANK POWER SERIES ANALYSIS")
    print("="*80)
    print(f"Total pages analyzed: {summary['total_pages']}")
    print(f"Dangling pages: {summary['dangling_pages']}")
    print(f"Iterations: {summary['iterations']}")
    print(f"Error bound: {summary['error_bound']:.2e}")
    print(f"Alpha (damping factor): {summary['alpha']}")
    if link_mode:
        print(f"Link mode: {link_mode}")
    
    print(f"\nTop {top_n} pages by PageRank:")
    print("-" * 100)
    print(f"{'Rank':<8} {'PageRank':<10} {'Inlinks':<8} {'Outlinks':<8} {'Dangling':<8} {'Stability':<10} URL")
    print("-" * 100)
    
    for i, page in enumerate(pages[:top_n]):
        print(f"#{i+1:<7} {page['rank']:<10.6f} {page['inlinks']:<8} {page['outlinks']:<8} "
              f"{'Yes' if page['is_dangling'] else 'No':<8} {page['classification']:<10} {page['url'][:60]}{'...' if len(page['url']) > 60 else ''}")
    
    # Show rank sinks
    if report['rank_sinks']:
        print(f"\nTop rank sinks (dangling pages hoarding equity):")
        print("-" * 60)
        for sink in report['rank_sinks'][:5]:
            print(f"  {sink['rank_hoarded']:.6f} - {sink['url'][:70]}{'...' if len(sink['url']) > 70 else ''}")
    
    # Show fragile pages
    if report['fragile_pages']:
        print(f"\nTop fragile pages (high sensitivity to alpha changes):")
        print("-" * 70)
        for fragile in report['fragile_pages'][:5]:
            print(f"  {fragile['sensitivity']:.6f} - {fragile['url'][:65]}{'...' if len(fragile['url']) > 65 else ''}")
    
    # Show recommendations
    if report['recommendations']:
        print(f"\nTop recommendations:")
        print("-" * 80)
        for rec in report['recommendations'][:5]:
            print(f"[{rec['priority'].upper()}] {rec['type']}:")
            print(f"  {rec['description']}")
            if rec['from_url'] and rec['to_url']:
                print(f"  From: {rec['from_url'][:50]}{'...' if len(rec['from_url']) > 50 else ''}")
                print(f"  To:   {rec['to_url'][:50]}{'...' if len(rec['to_url']) > 50 else ''}")
            elif rec['from_url']:
                print(f"  Page: {rec['from_url'][:50]}{'...' if len(rec['from_url']) > 50 else ''}")
            print(f"  Estimated impact: {rec['estimated_impact']:.6f}")
            print()


def main():
    parser = argparse.ArgumentParser(description='PageRank Power Series Analysis for SEO')
    parser.add_argument('input_file', help='Input file (crawler JSON or edge list CSV)')
    parser.add_argument('--alpha', type=float, default=0.85, help='Damping factor (default: 0.85)')
    parser.add_argument('--tol', type=float, default=1e-8, help='Convergence tolerance (default: 1e-8)')
    parser.add_argument('--max-iter', type=int, default=100, help='Max iterations (default: 100)')
    parser.add_argument('--output', help='Output JSON file (optional)')
    parser.add_argument('--simulate', help='Simulate link additions (format: "url1->url2,url3->url4")')
    parser.add_argument('--top', type=int, default=10, help='Show top N pages (default: 10)')
    parser.add_argument('--dangling', action='store_true', help='Show only dangling pages')
    parser.add_argument('--fragile', action='store_true', help='Show only fragile pages')
    parser.add_argument('--csv', action='store_true', help='Input is edge list CSV instead of crawler JSON')
    parser.add_argument('--content-only', action='store_true', default=True, help='Use content-only links (default)')
    parser.add_argument('--all-links', action='store_true', help='Use all internal links including nav/footer')
    parser.add_argument('--audit-id', type=int, help='Audit ID for database storage')
    parser.add_argument('--db', default='data/rankings.db', help='Database path')
    
    args = parser.parse_args()
    
    # Determine link mode
    content_only = not args.all_links  # Default is content_only=True unless --all-links is specified
    
    # Initialize PageRank calculator
    pagerank_calc = PageRankPowerSeries(alpha=args.alpha, tol=args.tol, max_iter=args.max_iter)
    
    # Load input data
    if args.csv:
        edges = load_edge_list_csv(args.input_file)
        pagerank_calc.build_from_edge_list(edges)
    else:
        crawler_data = load_crawler_json(args.input_file)
        pagerank_calc.build_from_crawler_json(crawler_data, content_only=content_only)
    
    # Check if graph was built successfully
    if pagerank_calc.P is None or pagerank_calc.P.shape[0] == 0:
        print("No valid pages found. Analysis terminated.")
        return
        
    # Compute PageRank
    pagerank_scores = pagerank_calc.compute_pagerank()
    
    # Compute sensitivity
    sensitivity = pagerank_calc.compute_sensitivity()
    
    # Handle simulation if requested
    if args.simulate:
        simulation_links = parse_simulation_links(args.simulate)
        if simulation_links:
            print(f"Simulating {len(simulation_links)} link additions...")
            deltas = pagerank_calc.simulate_link_addition(simulation_links, pagerank_scores)
            
            print("\nSimulation Results:")
            print("=" * 80)
            print(f"{'Delta':<10} {'New Rank':<10} {'Original':<10} {'URL'}")
            print("-" * 80)
            
            # Sort by absolute delta
            sorted_deltas = sorted(deltas.items(), key=lambda x: abs(x[1]), reverse=True)
            
            for url, delta in sorted_deltas[:args.top]:
                if abs(delta) > 1e-8:  # Only show meaningful changes
                    original = pagerank_scores.get(url, 0.0)
                    new_rank = original + delta
                    print(f"{delta:+.6f} {new_rank:<10.6f} {original:<10.6f} {url[:60]}{'...' if len(url) > 60 else ''}")
            
            # Show summary of simulation
            positive_changes = sum(1 for d in deltas.values() if d > 0)
            negative_changes = sum(1 for d in deltas.values() if d < 0)
            total_change = sum(deltas.values())
            
            print(f"\nSummary: {positive_changes} pages gained rank, {negative_changes} pages lost rank")
            print(f"Net change: {total_change:+.6f}")
            
            if args.output:
                sim_report = {
                    'simulation_links': simulation_links,
                    'deltas': {url: float(delta) for url, delta in deltas.items()},
                    'summary': {
                        'positive_changes': positive_changes,
                        'negative_changes': negative_changes,
                        'total_change': float(total_change)
                    }
                }
                with open(args.output, 'w', encoding='utf-8') as f:
                    json.dump(sim_report, f, indent=2)
            
            return
    
    # Generate full report
    report = generate_report(pagerank_calc, pagerank_scores, sensitivity)
    
    # Save to database if audit_id provided
    if args.audit_id:
        # Get inlink/outlink counts from pagerank_calc
        inlink_counts = {}
        outlink_counts = {}
        if pagerank_calc.P is not None:
            n = pagerank_calc.P.shape[0]
            for i in range(n):
                url = pagerank_calc.idx_to_url[i]
                outlink_counts[url] = pagerank_calc.P[i].nnz
                inlink_counts[url] = pagerank_calc.P[:, i].nnz
        
        save_pagerank_to_db(args.audit_id, pagerank_scores, inlink_counts, outlink_counts, args.db)
    
    # Handle filtered output requests
    if args.dangling:
        print("Dangling pages (no outlinks):")
        print("-" * 80)
        for url in report['dangling_pages']:
            rank = next((p['rank'] for p in report['pages'] if p['url'] == url), 0.0)
            print(f"{rank:.6f} - {url}")
        return
    
    if args.fragile:
        print("Fragile pages (high sensitivity to alpha changes):")
        print("-" * 80)
        for fragile in report['fragile_pages']:
            print(f"{fragile['sensitivity']:.6f} - {fragile['url']}")
        return
    
    # Get link mode from the calculator (reflects actual mode used, including template filter)
    link_mode = getattr(pagerank_calc, '_link_mode', 'content-only' if content_only else 'all-links')
    
    # Print human-readable summary
    print_human_summary(report, args.top, link_mode)
    
    # Save JSON output if requested
    if args.output:
        with open(args.output, 'w', encoding='utf-8') as f:
            json.dump(report, f, indent=2)
        print(f"\nFull report saved to: {args.output}")


if __name__ == '__main__':
    import numpy as np  # Import here to avoid dependency issues
    sys.stdout.reconfigure(encoding='utf-8')
    main()