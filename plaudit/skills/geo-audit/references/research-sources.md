# GEO Audit — Research Sources
_Collected March 20, 2026. Use these to rebuild the scoring model._

## Paper 1: Princeton GEO Study (Aggarwal et al., 2023)
- **URL:** [URL_REDACTED]
- **Key finding:** Ranked 9 optimization methods by effectiveness on generative engine visibility
- **Top methods (Position-Adjusted Word Count increase):**
  1. Quotation Addition: +40%
  2. Statistics Addition: +33%
  3. Fluency Optimization: +29%
  4. Cite Sources: +28%
- **Keyword stuffing:** NEGATIVE effect — worse than baseline
- **Best combination:** Fluency + Statistics (+5-6% over single method)
- **Lower-ranked sites benefit MORE:** rank-5 sites got +115% from citations
- **Domain-specific:** Legal = citations/numbers, Health = numeric data, Opinion = authoritative tone + stats
- **Validated on:** Perplexity.ai (trends confirmed)

## Paper 2: IJIRT GEO Framework (2024)
- **URL:** [URL_REDACTED]
- **Key finding:** Proposed 7-dimension scoring framework with weights
- **Suggested weights:**
  - Structured Data & Machine-Readable Markup: 15%
  - Evidence & Citation Quality: 20%
  - Entity Clarity & Topical Authority: 20%
  - Conversational & Q/A Alignment: 15%
  - Trust, Attribution & Author Metadata: 10%
  - Machine-Readable Attribution Controls: 10%
  - Monitoring & Measurability: 10%
- **Cited ~30-40% relative increases** in generative inclusion for GEO-optimized content

## What Our Current Tool Checks vs What Research Says

### Currently checking (in geo_scan.py):
- AI Crawler Access (robots.txt) — NOT in research as a major factor
- Answer-First Structure (FAQ, first para) — PARTIALLY matches Conversational alignment
- Schema GEO Coverage — matches Structured Data dimension
- Freshness Signals — minor factor in both papers
- Content Extractability — PARTIALLY matches, but misses citations/stats/quotes
- Entity Consistency — matches Entity dimension but implementation is broken

### NOT checking but research says is critical:
- **Inline citations in body text** (top 4 method, +28%)
- **Verifiable statistics with sources** (top 4 method, +33%)
- **Quotations from authoritative sources** (top method, +40%)
- **Fluency/readability score** (+29%)
- **Keyword stuffing detection** (negative signal)
- **Author byline with credentials**
- **Topic cluster depth / internal linking**
- **Monitoring instrumentation** (tracking AI citations)

## Rebuild Plan (when ready)
1. Redesign scoring around research-backed dimensions
2. Add citation/statistic/quotation detection (the top 3 proven methods)
3. Add fluency scoring
4. Wire in entity analyzer v4 data for Entity dimension
5. Add keyword stuffing as negative signal
6. Keep 0-100 scale ([REDACTED_NAME]'s decision March 20)
7. Domain-specific weight adjustments (legal vs medical vs e-commerce)
