# QRG Page Quality Scorer

A zero-token tool that scores web pages using Google's Quality Rater Guidelines (QRG) Page Quality scale (Lowest → Highest).

## What it does

- Analyzes SEO crawler JSON data to score pages on Google's Page Quality scale
- Splits checks into site-wide (run once across all pages) + per-page checks
- Uses crawler data directly - no LLM tokens required
- Supports YMYL (Your Money or Your Life) sites with stricter scoring
- Outputs detailed markdown reports + structured JSON data

## Usage

```bash
python skills/content-auditing-qrg/qrg_score.py \
  --crawl path/to/crawl-dir \
  --output report.md \
  [--json output.json] \
  [--ymyl] \
  [--industry law|medical|ecommerce|home-services|general]
```

## Input Requirements

Takes SEO crawler JSON as input (from our `seo-crawler` skill). The crawler JSON should contain pages with these fields:
- `url`, `status_code`, `title`, `meta_description`, `h1s`, `canonical`
- `headings` array, `internal_links`, `external_links`, `images`
- `schema_markup` (JSON-LD data), `word_count`, `paragraphs`

## Scoring System

### Site-wide Score (0-30 points)
- About page: 5 pts
- Contact page: 5 pts  
- Privacy policy: 3 pts
- Terms/refund: 3 pts
- HTTPS: 5 pts
- NAP consistency: 4 pts
- Schema coverage: 5 pts

### Per-page Score (0-70 points)
- MC depth (word count): 0-15 pts
- Schema markup: 0-10 pts
- Author/date: 0-8 pts (4 each)
- Heading structure: 0-7 pts
- Image alt coverage: 0-5 pts
- Internal links: 0-8 pts
- External links: 0-5 pts
- Contact signals: 0-5 pts
- Title/H1 quality: 0-7 pts

### Total Score → PQ Rating
- 0-20: Lowest
- 21-35: Low  
- 36-55: Medium
- 56-75: High
- 76-100: Highest

### YMYL Modifiers
When `--ymyl` flag is used:
- Author/credentials worth double points
- Missing policies = automatic cap at Medium
- No schema = cap at Low+

## Example Test

```bash
python skills/content-auditing-qrg/qrg_score.py \
  --crawl clients/attic-oc-crawl-2026-03-04-full/ \
  --ymyl --industry home-services \
  --output tmp/qrg-test-attic.md \
  --json tmp/qrg-test-attic.json
```

## Output

**Markdown report** includes:
- Site-wide score breakdown
- Individual page scores with detailed check results
- Issues and recommendations for each page
- Summary statistics

**JSON output** (optional) provides:
- All scoring data in structured format
- Perfect for database storage or further processing
- Includes site-wide data, page breakdowns, and summary stats