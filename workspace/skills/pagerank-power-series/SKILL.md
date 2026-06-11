# PageRank Power Series - SEO Audit Tool

## Version
- **Current:** 1.2
- **Last Updated:** 2026-03-20
- **Status:** active

### Changelog
- 1.2 (Mar 20) — Content-only link mode (default), O(n³) equity flow fix, handle missing status field, zero-page warning
- 1.1 (Feb 24) — Auto-backup 2026-02-24
- 1.0 (Feb 20) — Initial build


A production-quality Python implementation of PageRank Power Series analysis for SEO audits, based on the mathematical framework from Boldi, Santini, and Vigna (2009).

## What It Does

This tool analyzes internal link structure using advanced PageRank computation to:

- **Compute accurate PageRank scores** using power series method with proper dangling node handling
- **Identify rank sinks** - pages hoarding equity with no outlinks
- **Detect fragile pages** - those highly sensitive to algorithm parameter changes
- **Simulate link additions** - test internal linking changes before implementation
- **Analyze equity flow** - visualize where PageRank is flowing, stuck, or leaking
- **Generate actionable recommendations** - specific SEO improvements based on analysis

## How It Fits Into the Audit Workflow

1. **Crawl**: Run `skills/seo-crawler/crawl.py` to collect site data
2. **Analyze**: Use this tool on the crawler output
3. **Recommend**: Generate specific internal linking recommendations
4. **Implement**: Make data-driven internal linking decisions

## Installation

```bash
cd skills/pagerank-power-series
pip install -r requirements.txt
```

## Input Formats

### Primary: SEO Crawler JSON
```bash
python analyze.py path/to/crawler-output.json
```

The tool automatically parses the internal link structure from our SEO crawler format.

### Alternative: Edge List CSV
```bash
python analyze.py links.csv --csv
```

CSV format (from_url, to_url):
```
[URL_REDACTED]
[URL_REDACTED]
[URL_REDACTED]
```

## Usage Examples

### Full Analysis (Content Links Only - Default)
```bash
python analyze.py client-site-crawl.json
```

### Full Analysis (All Links Including Nav/Footer)
```bash
python analyze.py client-site-crawl.json --all-links
```

### Top Pages Only
```bash
python analyze.py client-site-crawl.json --top 20
```

### Dangling Pages Report
```bash
python analyze.py client-site-crawl.json --dangling
```

### Fragile Pages Report
```bash
python analyze.py client-site-crawl.json --fragile
```

### Simulate Link Additions
```bash
python analyze.py client-site-crawl.json --simulate "page1->page2,page3->page4"
```

### Save Full Report
```bash
python analyze.py client-site-crawl.json --output pagerank-report.json
```

### Custom Parameters
```bash
python analyze.py client-site-crawl.json --alpha 0.9 --tol 1e-10 --max-iter 200
```

## Output Format

The tool produces comprehensive JSON reports with:

```json
{
  "summary": {
    "total_pages": 150,
    "dangling_pages": 12,
    "iterations": 45,
    "error_bound": 2.3e-9,
    "alpha": 0.85
  },
  "pages": [
    {
      "url": "[URL_REDACTED]",
      "rank": 0.125,
      "rank_percentile": 95.2,
      "inlinks": 25,
      "outlinks": 8,
      "is_dangling": false,
      "sensitivity": 0.012,
      "classification": "strong"
    }
  ],
  "dangling_pages": ["[URL_REDACTED]"],
  "rank_sinks": [{"url": "[URL_REDACTED]", "rank_hoarded": 0.045}],
  "fragile_pages": [{"url": "[URL_REDACTED]", "sensitivity": 0.087}],
  "recommendations": [
    {
      "type": "add_internal_link",
      "priority": "high",
      "description": "Dangling page hoarding 0.045 PageRank. Add outlinks to distribute equity.",
      "from_url": "[URL_REDACTED]",
      "to_url": "[URL_REDACTED]",
      "estimated_impact": 0.022
    }
  ]
}
```

## Algorithm Details

### PageRank Power Series
Based on: r(t+1) = α * r(t) * P + α * κ * u + (1-α) * v

- **α**: Damping factor (default: 0.85)
- **P**: Transition matrix (sparse for efficiency)
- **κ**: Total rank on dangling nodes
- **u**: Dangling node distribution
- **v**: Preference vector (uniform)

### Convergence
- Real error bound: ‖r(k) − r(k−1)‖₁ * α/(1−α)
- Configurable tolerance (default: 1e-8)
- Max iterations cap (default: 100)

## Technical Features

- **Sparse matrix operations** using scipy.sparse (handles thousands of pages)
- **Proper dangling node handling** with κ computation
- **Sensitivity analysis** to identify fragile pages
- **Link simulation** for testing changes before implementation
- **URL normalization** for consistent comparison
- **Edge case handling** (self-links, redirects, missing pages)

## Integration with SEO Crawler

The tool seamlessly integrates with our `skills/seo-crawler/crawl.py` output, automatically parsing:
- Internal link structure from `internal_links`
- Page URLs and status codes
- Normalized URL handling

## Performance

- Handles sites with 10,000+ pages efficiently
- Sparse matrix operations minimize memory usage
- Convergence typically in 20-50 iterations
- Parallelization-ready architecture

## Best Practices

1. **Run after comprehensive crawl** for accurate results
2. **Review rank sinks first** - these are quick wins
3. **Test simulations** before implementing major changes
4. **Monitor fragile pages** after site changes
5. **Use in combination** with other SEO metrics

## Dependencies

- numpy >= 1.21.0
- scipy >= 1.7.0
- Python 3.8+

This is a core tool for our SEO audit workflow - it provides mathematical rigor to internal linking analysis that goes far beyond basic link counting.