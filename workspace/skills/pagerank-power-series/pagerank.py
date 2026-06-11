"""
PageRank Power Series Implementation for SEO Audits
Based on Boldi, Santini, and Vigna (2009) mathematical framework
"""

import numpy as np
from scipy import sparse
from typing import Dict, List, Tuple, Optional, Union
import json
import warnings
import argparse
import sqlite3
from datetime import datetime


class PageRankPowerSeries:
    """
    PageRank Power Series computation with SEO-specific analysis
    """
    
    def __init__(self, alpha: float = 0.85, tol: float = 1e-8, max_iter: int = 100):
        """
        Initialize PageRank calculator
        
        Args:
            alpha: Damping factor (default: 0.85)
            tol: Convergence tolerance (default: 1e-8)
            max_iter: Maximum iterations (default: 100)
        """
        self.alpha = alpha
        self.tol = tol
        self.max_iter = max_iter
        self.url_to_idx: Dict[str, int] = {}
        self.idx_to_url: Dict[int, str] = {}
        self.P: sparse.csr_matrix = None  # Transition matrix
        self.u: np.ndarray = None  # Dangling node distribution
        self.v: np.ndarray = None  # Preference vector
        self.r: np.ndarray = None  # PageRank vector
        self.kappa: float = 0.0  # Total rank on dangling nodes
        self.iterations: int = 0
        self.error_bound: float = 0.0
        
    def _normalize_url(self, url: str) -> str:
        """Normalize URL for consistent comparison — collapses www/non-www, http/https.
        PRESERVES trailing slashes to match the live site's canonical form."""
        url = url.strip()
        # Force https
        if url.startswith('http://'):
            url = 'https://' + url[7:]
        # Strip www (lowercase domain only)
        from urllib.parse import urlparse
        parsed = urlparse(url)
        netloc = parsed.netloc.lower().replace('www.', '', 1) if parsed.netloc.lower().startswith('www.') else parsed.netloc.lower()
        path = parsed.path or '/'
        result = f'https://{netloc}{path}'
        # Strip fragments and query params
        result = result.split('#')[0].split('?')[0]
        return result
    
    def _dedup_url(self, url: str) -> str:
        """Normalize URL for dedup comparison only — strips trailing slash."""
        u = self._normalize_url(url)
        if u and len(u) > 1 and u.endswith('/'):
            u = u.rstrip('/')
        return u
        
    def _detect_template_links(self, pages: List[Dict], threshold: float = 0.8) -> set:
        """
        Detect template/nav links by finding link targets that appear on most pages.
        A link target appearing on 80%+ of pages is almost certainly nav/footer/sidebar.
        
        Args:
            pages: List of page dicts from crawler
            threshold: Fraction of pages a link must appear on to be considered template (default 0.8)
            
        Returns:
            Set of normalized URLs that are template links
        """
        from collections import Counter
        total = len(pages)
        if total == 0:
            return set()
        
        target_counts = Counter()
        for p in pages:
            targets_on_page = set()
            for link in p.get('internal_links', []):
                url = link.get('url', '') if isinstance(link, dict) else link
                norm = self._dedup_url(url.split('#')[0].split('?')[0])
                targets_on_page.add(norm)
            for target in targets_on_page:
                target_counts[target] += 1
        
        template_urls = {url for url, count in target_counts.items() if count >= total * threshold}
        return template_urls
    
    def build_from_crawler_json(self, crawler_data: Dict, content_only: bool = True) -> None:
        """
        Build PageRank graph from SEO crawler JSON output
        
        Args:
            crawler_data: JSON data from skills/seo-crawler/crawl.py
            content_only: If True, filter out template/nav links.
                         First tries internal_links_in_content field.
                         If that's empty/missing, detects template links by frequency
                         (links appearing on 80%+ of pages = nav/footer).
        """
        pages = crawler_data.get('pages', [])
        
        # Filter out redirect stubs — check both is_redirect flag and redirect_chain length
        def _is_redirect(page):
            if page.get('is_redirect', False):
                return True
            chain = page.get('redirect_chain') or []
            if isinstance(chain, list) and len(chain) > 1:
                return True
            return False
        pages = [p for p in pages if not _is_redirect(p)]
        
        # Create URL mapping - handle missing status field
        if pages and 'status' in pages[0]:
            valid_pages = [p for p in pages if p.get('status') == 200]
        else:
            # No status field - treat all pages as valid
            valid_pages = pages
        
        n = len(valid_pages)
        
        # Add zero-page warning
        if n == 0:
            print("WARNING: 0 pages loaded. Check that crawl JSON has 'pages' array with 'status': 200 or content data.")
            return
        
        # Check if internal_links_in_content is actually populated
        has_content_links = False
        if content_only:
            for p in valid_pages[:10]:  # Sample first 10
                ilc = p.get('internal_links_in_content')
                if isinstance(ilc, list) and len(ilc) > 0:
                    has_content_links = True
                    break
        
        # Detect template links if content_only mode but no content link field
        template_links = set()
        self._link_mode = "all-links"
        if content_only:
            if has_content_links:
                self._link_mode = "content-only (internal_links_in_content)"
            else:
                template_links = self._detect_template_links(valid_pages)
                self._link_mode = f"content-only (template filter: {len(template_links)} nav links excluded)"
        
        self.url_to_idx = {}  # dedup key -> index
        self.idx_to_url = {}  # index -> display URL (with slash)
        self._dedup_to_display = {}  # dedup key -> display URL
        
        for i, page in enumerate(valid_pages):
            display_url = self._normalize_url(page['url'])
            dedup_key = self._dedup_url(page['url'])
            self.url_to_idx[dedup_key] = i
            self.idx_to_url[i] = display_url
            self._dedup_to_display[dedup_key] = display_url
        
        # Build adjacency matrix
        rows, cols, data = [], [], []
        outlink_counts = np.zeros(n)
        
        for i, page in enumerate(valid_pages):
            dedup_key = self._dedup_url(page['url'])
            
            # Choose link source
            if content_only and has_content_links:
                outlinks = page.get('internal_links_in_content', []) or []
            else:
                outlinks = page.get('internal_links', []) or []
            
            # Count valid outlinks (excluding self-links and non-crawled pages)
            valid_outlinks = []
            for outlink in outlinks:
                # Handle both formats: dict with 'url' key or plain string
                if isinstance(outlink, dict):
                    outlink_url = outlink.get('url', '')
                else:
                    outlink_url = outlink
                
                dedup_outlink = self._dedup_url(outlink_url.split('#')[0].split('?')[0])
                
                # Skip template/nav links when in content-only mode
                if content_only and not has_content_links and dedup_outlink in template_links:
                    continue
                    
                if (dedup_outlink != dedup_key and 
                    dedup_outlink in self.url_to_idx and
                    self.url_to_idx[dedup_outlink] != i):  # Avoid self-links
                    valid_outlinks.append(dedup_outlink)
            
            outlink_count = len(valid_outlinks)
            outlink_counts[i] = outlink_count
            
            if outlink_count > 0:
                # Distribute weight equally among outlinks
                weight = 1.0 / outlink_count
                for outlink in valid_outlinks:
                    j = self.url_to_idx[outlink]
                    rows.append(i)
                    cols.append(j)
                    data.append(weight)
        
        # Build sparse transition matrix
        if rows:
            self.P = sparse.csr_matrix((data, (rows, cols)), shape=(n, n))
        else:
            self.P = sparse.csr_matrix((n, n))
        
        # Dangling node distribution (u)
        dangling_mask = (outlink_counts == 0)
        self.u = dangling_mask.astype(float)
        if self.u.sum() > 0:
            self.u /= self.u.sum()
        
        # Uniform preference vector (v)
        self.v = np.ones(n) / n
        
    def build_from_edge_list(self, edges: List[Tuple[str, str]]) -> None:
        """
        Build PageRank graph from edge list
        
        Args:
            edges: List of (from_url, to_url) tuples
        """
        # Get all unique URLs
        all_urls = set()
        for from_url, to_url in edges:
            all_urls.add(self._dedup_url(from_url))
            all_urls.add(self._dedup_url(to_url))
        
        n = len(all_urls)
        self.url_to_idx = {url: i for i, url in enumerate(sorted(all_urls))}
        self.idx_to_url = {i: url for url, i in self.url_to_idx.items()}
        
        # Build adjacency matrix
        rows, cols, data = [], [], []
        outlink_counts = np.zeros(n)
        
        for from_url, to_url in edges:
            from_norm = self._dedup_url(from_url)
            to_norm = self._dedup_url(to_url)
            
            if from_norm in self.url_to_idx and to_norm in self.url_to_idx:
                i = self.url_to_idx[from_norm]
                j = self.url_to_idx[to_norm]
                
                # Don't count self-links for outlink count
                if i != j:
                    rows.append(i)
                    cols.append(j)
                    data.append(1.0)  # Will normalize later
                    outlink_counts[i] += 1
        
        # Normalize weights
        if rows:
            normalized_data = []
            for idx, (i, j, weight) in enumerate(zip(rows, cols, data)):
                if outlink_counts[i] > 0:
                    normalized_data.append(weight / outlink_counts[i])
                else:
                    normalized_data.append(0.0)
            
            self.P = sparse.csr_matrix((normalized_data, (rows, cols)), shape=(n, n))
        else:
            self.P = sparse.csr_matrix((n, n))
        
        # Dangling node distribution (u)
        dangling_mask = (outlink_counts == 0)
        self.u = dangling_mask.astype(float)
        if self.u.sum() > 0:
            self.u /= self.u.sum()
        
        # Uniform preference vector (v)
        self.v = np.ones(n) / n
    
    def compute_pagerank(self) -> Dict[str, float]:
        """
        Compute PageRank using power series method
        
        Returns:
            Dictionary mapping URLs to PageRank scores
        """
        if self.P is None:
            raise ValueError("Graph not built. Call build_from_crawler_json or build_from_edge_list first.")
        
        n = self.P.shape[0]
        self.r = np.ones(n) / n  # Initial uniform distribution
        
        for k in range(self.max_iter):
            r_prev = self.r.copy()
            
            # Compute κ (total rank on dangling nodes)
            self.kappa = np.dot(self.r, self.u)
            
            # PageRank update: r(t+1) = α * r(t) * P + α * κ * u + (1-α) * v
            self.r = self.alpha * (self.r @ self.P + self.kappa * self.u) + (1 - self.alpha) * self.v
            
            # Check convergence
            delta = np.linalg.norm(self.r - r_prev, 1)
            self.error_bound = delta * self.alpha / (1 - self.alpha)
            
            if self.error_bound < self.tol:
                self.iterations = k + 1
                break
        else:
            self.iterations = self.max_iter
            warnings.warn(f"PageRank did not converge after {self.max_iter} iterations. Error bound: {self.error_bound:.2e}")
        
        # Convert to URL mapping
        pagerank_scores = {}
        for i in range(n):
            url = self.idx_to_url[i]
            pagerank_scores[url] = float(self.r[i])
        
        return pagerank_scores
    
    def get_dangling_nodes(self) -> List[str]:
        """Get list of dangling nodes (pages with no outlinks)"""
        if self.P is None:
            raise ValueError("Graph not built.")
        
        dangling_nodes = []
        for i in range(self.P.shape[0]):
            if self.u[i] > 0:  # This indicates dangling node
                dangling_nodes.append(self.idx_to_url[i])
        
        return dangling_nodes
    
    def get_rank_sinks(self, pagerank_scores: Dict[str, float]) -> List[Dict[str, Union[str, float]]]:
        """
        Identify rank sinks (dangling nodes hoarding significant rank)
        
        Args:
            pagerank_scores: PageRank scores from compute_pagerank()
            
        Returns:
            List of dictionaries with url and rank_hoarded
        """
        dangling_nodes = self.get_dangling_nodes()
        rank_sinks = []
        
        for url in dangling_nodes:
            rank = pagerank_scores.get(url, 0.0)
            if rank > 0:
                rank_sinks.append({
                    'url': url,
                    'rank_hoarded': rank
                })
        
        # Sort by rank hoarded (descending)
        rank_sinks.sort(key=lambda x: x['rank_hoarded'], reverse=True)
        return rank_sinks
    
    def compute_sensitivity(self, delta_alpha: float = 0.01) -> Dict[str, float]:
        """
        Compute sensitivity of PageRank to changes in alpha
        
        Args:
            delta_alpha: Small change in alpha for finite difference
            
        Returns:
            Dictionary mapping URLs to sensitivity scores
        """
        if self.r is None:
            raise ValueError("PageRank not computed. Call compute_pagerank() first.")
        
        # Save current state
        original_alpha = self.alpha
        original_r = self.r.copy()
        
        # Compute PageRank with slightly different alpha
        self.alpha = original_alpha + delta_alpha
        r_plus = self.compute_pagerank()
        
        # Restore original state
        self.alpha = original_alpha
        self.r = original_r
        
        # Compute sensitivity as absolute change per unit alpha
        sensitivity = {}
        for url in r_plus:
            delta_r = abs(r_plus[url] - original_r[self.url_to_idx[self._dedup_url(url)]])
            sensitivity[url] = delta_r / delta_alpha
        
        return sensitivity
    
    def simulate_link_addition(self, new_links: List[Tuple[str, str]], 
                              pagerank_scores: Dict[str, float]) -> Dict[str, float]:
        """
        Simulate adding new links and compute PageRank delta
        
        Args:
            new_links: List of (from_url, to_url) tuples to add
            pagerank_scores: Original PageRank scores
            
        Returns:
            Dictionary mapping URLs to change in PageRank
        """
        if self.P is None:
            raise ValueError("Graph not built.")
        
        # Save original state
        original_P = self.P.copy()
        original_u = self.u.copy()
        original_outlink_counts = np.array([self.P[i].nnz for i in range(self.P.shape[0])])
        
        # Apply link additions
        rows, cols, data = [], [], []
        
        # Copy existing links
        existing_rows, existing_cols = self.P.nonzero()
        for i, j in zip(existing_rows, existing_cols):
            rows.append(i)
            cols.append(j)
            data.append(self.P[i, j])
        
        # Add new links
        modified_outlinks = set()
        for from_url, to_url in new_links:
            from_norm = self._dedup_url(from_url)
            to_norm = self._dedup_url(to_url)
            
            if from_norm in self.url_to_idx and to_norm in self.url_to_idx:
                i = self.url_to_idx[from_norm]
                j = self.url_to_idx[to_norm]
                
                # Don't add self-links
                if i != j:
                    rows.append(i)
                    cols.append(j)
                    data.append(1.0)  # Will normalize
                    modified_outlinks.add(i)
        
        # Rebuild transition matrix with normalized weights
        if rows:
            # Count outlinks for each node
            outlink_counts = np.zeros(self.P.shape[0])
            for i in rows:
                outlink_counts[i] += 1
            
            # Normalize weights
            normalized_data = []
            for idx, (i, j, weight) in enumerate(zip(rows, cols, data)):
                if outlink_counts[i] > 0:
                    normalized_data.append(weight / outlink_counts[i])
                else:
                    normalized_data.append(0.0)
            
            self.P = sparse.csr_matrix((normalized_data, (rows, cols)), shape=self.P.shape)
        
        # Update dangling node distribution
        new_dangling_mask = (outlink_counts == 0)
        self.u = new_dangling_mask.astype(float)
        if self.u.sum() > 0:
            self.u /= self.u.sum()
        
        # Recompute PageRank
        new_pagerank = self.compute_pagerank()
        
        # Compute deltas
        deltas = {}
        for url in new_pagerank:
            original_rank = pagerank_scores.get(url, 0.0)
            new_rank = new_pagerank[url]
            deltas[url] = new_rank - original_rank
        
        # Restore original state
        self.P = original_P
        self.u = original_u
        self.r = None  # Force recomputation if needed
        
        return deltas
    
    def get_link_equity_flow(self, pagerank_scores: Dict[str, float]) -> Dict[str, List[Dict]]:
        """
        Analyze where PageRank is flowing, stuck, or leaking
        
        Args:
            pagerank_scores: PageRank scores from compute_pagerank()
            
        Returns:
            Dictionary with flow analysis for each page
        """
        if self.P is None:
            raise ValueError("Graph not built.")
        
        flow_analysis = {}
        n = self.P.shape[0]
        
        for i in range(n):
            url = self.idx_to_url[i]
            rank = pagerank_scores.get(url, 0.0)
            
            # Get outlinks and their weights - use sparse matrix iteration
            outlinks = []
            for j in self.P[i].nonzero()[1]:  # Only iterate over non-zero columns
                weight = self.P[i, j]
                outlinks.append({
                    'to_url': self.idx_to_url[j],
                    'weight': float(weight),
                    'equity_flow': float(rank * weight * self.alpha)
                })
            
            # Get inlinks - use sparse matrix iteration
            inlinks = []
            for j in self.P[:, i].nonzero()[0]:  # Only iterate over non-zero rows
                weight = self.P[j, i]
                inlinks.append({
                    'from_url': self.idx_to_url[j],
                    'weight': float(weight),
                    'equity_received': float(pagerank_scores.get(self.idx_to_url[j], 0.0) * weight * self.alpha)
                })
            
            flow_analysis[url] = {
                'rank': float(rank),
                'outlinks_count': len(outlinks),
                'inlinks_count': len(inlinks),
                'is_dangling': bool(self.u[i] > 0),
                'outlinks': outlinks,
                'inlinks': inlinks,
                'total_equity_outflow': float(sum(link['equity_flow'] for link in outlinks)),
                'total_equity_inflow': float(sum(link['equity_received'] for link in inlinks)),
                'net_equity_flow': float(rank - sum(link['equity_received'] for link in inlinks))
            }
        
        return flow_analysis
    
    def generate_recommendations(self, pagerank_scores: Dict[str, float], 
                               sensitivity: Dict[str, float]) -> List[Dict]:
        """
        Generate SEO recommendations based on PageRank analysis
        
        Args:
            pagerank_scores: PageRank scores
            sensitivity: Sensitivity scores from compute_sensitivity()
            
        Returns:
            List of recommendation dictionaries
        """
        recommendations = []
        n = self.P.shape[0]
        
        # Analyze dangling nodes
        dangling_nodes = self.get_dangling_nodes()
        rank_sinks = self.get_rank_sinks(pagerank_scores)
        
        for sink in rank_sinks[:5]:  # Top 5 rank sinks
            if sink['rank_hoarded'] > 0.01:  # Significant rank hoarded
                recommendations.append({
                    'type': 'fix_dangling',
                    'priority': 'high',
                    'description': f"Dangling page hoarding {sink['rank_hoarded']:.3f} PageRank. Add outlinks to distribute equity.",
                    'from_url': sink['url'],
                    'to_url': None,
                    'estimated_impact': sink['rank_hoarded'] * 0.5  # Estimate 50% redistribution
                })
        
        # Analyze fragile pages (high sensitivity)
        fragile_pages = []
        for url, sens in sensitivity.items():
            if sens > np.percentile(list(sensitivity.values()), 90):  # Top 10% sensitive
                fragile_pages.append((url, sens))
        
        fragile_pages.sort(key=lambda x: x[1], reverse=True)
        
        for url, sens in fragile_pages[:5]:
            recommendations.append({
                'type': 'diversify_links',
                'priority': 'medium',
                'description': f"Page has fragile rank (sensitivity: {sens:.3f}). Diversify link profile for stability.",
                'from_url': url,
                'to_url': None,
                'estimated_impact': sens * 0.1  # Small improvement estimate
            })
        
        # Identify pages that could benefit from more internal links
        pages_with_low_inlinks = []
        for i in range(n):
            url = self.idx_to_url[i]
            inlink_count = self.P[:, i].nnz  # Number of inlinks
            if inlink_count < 3 and pagerank_scores.get(url, 0.0) > 0:  # Few inlinks but has rank
                pages_with_low_inlinks.append((url, inlink_count, pagerank_scores[url]))
        
        pages_with_low_inlinks.sort(key=lambda x: x[2], reverse=True)  # Sort by rank
        
        for url, inlink_count, rank in pages_with_low_inlinks[:3]:
            # Find good candidate pages to link from (high rank, many outlinks)
            candidate_pages = []
            for j in range(n):
                if self.P[j, self.url_to_idx[self._dedup_url(url)]] == 0:  # Not already linked
                    outlink_count = self.P[j].nnz
                    if outlink_count < 20:  # Not too many outlinks already
                        candidate_pages.append((self.idx_to_url[j], pagerank_scores[self.idx_to_url[j]], outlink_count))
            
            if candidate_pages:
                candidate_pages.sort(key=lambda x: x[1], reverse=True)  # Sort by rank
                from_url = candidate_pages[0][0]
                
                recommendations.append({
                    'type': 'add_internal_link',
                    'priority': 'medium',
                    'description': f"Page has only {inlink_count} inlinks but {rank:.3f} PageRank. Add link from {from_url}.",
                    'from_url': from_url,
                    'to_url': url,
                    'estimated_impact': rank * 0.1  # Rough estimate
                })
        
        return recommendations


def _compute_link_counts(pr: PageRankPowerSeries) -> Tuple[np.ndarray, np.ndarray]:
    """Return (inlinks, outlinks) counts from the transition matrix."""
    if pr.P is None:
        return np.array([]), np.array([])
    outlinks = pr.P.getnnz(axis=1)
    inlinks = pr.P.getnnz(axis=0)
    return inlinks, outlinks


def run_cli():
    parser = argparse.ArgumentParser(description="PageRank CLI — compute and store internal PageRank scores")
    parser.add_argument("--crawl", required=True, help="Path to crawl JSON")
    parser.add_argument("--audit-id", type=int, required=True)
    parser.add_argument("--output", required=True, help="Path to output JSON")
    parser.add_argument("--db", default="data/rankings.db")
    parser.add_argument("--client", default=None)
    parser.add_argument("--campaign-id", type=int, default=None)
    parser.add_argument("--all-links", action="store_true", help="Use all internal links (not content-only)")
    args = parser.parse_args()

    with open(args.crawl, "r", encoding="utf-8") as f:
        crawl = json.load(f)

    pr = PageRankPowerSeries()
    pr.build_from_crawler_json(crawl, content_only=not args.all_links)
    scores = pr.compute_pagerank()

    inlinks, outlinks = _compute_link_counts(pr)

    rows = []
    for idx, url in pr.idx_to_url.items():
        pr_score = float(scores.get(url, 0)) if scores else 0.0
        in_count = int(inlinks[idx]) if len(inlinks) else 0
        out_count = int(outlinks[idx]) if len(outlinks) else 0
        rows.append({
            "url": url,
            "pagerank_score": pr_score,
            "inlinks": in_count,
            "outlinks": out_count,
            "is_dangling": 1 if out_count == 0 else 0,
        })

    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(rows, f, indent=2)

    conn = sqlite3.connect(args.db)
    cur = conn.cursor()
    cur.execute("DELETE FROM pagerank_scores WHERE audit_id=?", (args.audit_id,))
    for r in rows:
        cur.execute(
            """
            INSERT INTO pagerank_scores
            (client, campaign_id, url, pagerank_score, pagerank, inlinks, outlinks, is_dangling, analysis_date, audit_id, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                args.client,
                args.campaign_id,
                r["url"],
                r["pagerank_score"],
                r["pagerank_score"],
                r["inlinks"],
                r["outlinks"],
                r["is_dangling"],
                datetime.now().date().isoformat(),
                args.audit_id,
                datetime.now().isoformat(timespec="seconds"),
            ),
        )
    conn.commit()
    conn.close()

    print(f"[OK] PageRank complete — {len(rows)} rows written")
    print(json.dumps({"tool": "pagerank", "audit_id": args.audit_id, "rows_inserted": len(rows), "status": "ok"}))


if __name__ == "__main__":
    run_cli()
