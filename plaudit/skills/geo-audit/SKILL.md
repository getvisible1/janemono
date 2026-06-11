# GEO Audit — Generative Engine Optimization

## Version
- **Current:** 2.0
- **Last Updated:** 2026-03-20
- **Status:** active

### Changelog
- 2.0 (Mar 20) — Complete rewrite based on Princeton GEO study and IJIRT framework
- 1.0 (Mar 07) — Initial build


_Assess how well a site is optimized for AI search engines (ChatGPT, Perplexity, Google AI Overviews, Claude)._

## WHEN TO USE
- Every client audit (run alongside technical SEO and semantic analysis)
- When a client asks about AI search visibility
- When checking why a competitor shows up in ChatGPT but client doesn't

## WHEN NOT TO USE
- Not a standalone service yet — always pairs with traditional SEO audit
- Don't run the AI visibility test (manual) without [REDACTED_NAME]'s approval (uses browser time)

## INPUT
- Crawl data JSON (from seo-crawler) — single file or directory
- Client domain
- Practice areas / key services (for YMYL detection)
- Target city/market

## OUTPUT
- GEO score (0-100) per page
- Site-wide GEO readiness report
- Research-backed recommendations organized by priority
- Detailed dimension breakdown
- Top/bottom performing pages

## Scoring v2.0 (0-100 per page)

Based on Princeton GEO study findings and IJIRT framework:

| Dimension | Points | Research Foundation |
|-----------|--------|-------------------|
| Evidence & Citations | 20 | **Top factor** — citations +28%, statistics +33%, quotations +40% (Princeton) |
| Entity Clarity & Authority | 20 | Brand mentions, expert names, topic clusters, schema entities |
| Structured Data & Schema | 15 | FAQPage (4pts), Person (3pts), Organization/BreadcrumbList (2pts each) |
| Conversational & Answer-First | 15 | Direct answers <60 words, question H2s, FAQ sections |
| Fluency & Readability | 10 | Flesch-Kincaid 8-12 grade level ideal (+29% visibility) |
| AI Crawler Access & Attribution | 10 | robots.txt, llms.txt, canonical tags |
| Trust & Author Metadata | 10 | Author bylines, credentials, publish dates, HTTPS |

### Negative Signals (deductions)
- Keyword stuffing >3% density: **-5pts** (research shows negative effect)
- AI bots explicitly blocked: **-5pts** 
- No author on YMYL pages: **-3pts**

### Grade Scale
- 80-100: A (GEO Ready)
- 60-79: B (Good foundation, minor gaps) 
- 40-59: C (Significant gaps)
- 20-39: D (Major rework needed)
- 0-19: F (Not optimized for AI search at all)

## How To Run

### Automated scan (new v2.0 interface):
```bash
# Single crawl file
python skills/geo-audit/geo_scan.py --crawl path/to/crawl.json --domain example.com

# Crawl directory  
python skills/geo-audit/geo_scan.py --crawl-dir clients/<client>-crawl-<date> --domain example.com

# With custom output and top count
python skills/geo-audit/geo_scan.py --crawl <file_or_dir> --domain example.com --output results.json --top 10
```

### Manual AI visibility test (browser required):
Ask these prompts in ChatGPT, Perplexity, and Google AI:
1. "Who is the best [service] in [city]?"
2. "What [service] company should I hire in [city]?"
3. "[Service] near [city] recommendations"
Record: cited? position? competitors mentioned?

## Research Sources

**Princeton GEO Study (2023)**
- URL: [URL_REDACTED]
- Key finding: Quotation addition (+40%), statistics (+33%), fluency optimization (+29%)
- Keyword stuffing: negative effect vs baseline
- Domain-specific: legal favors citations, health favors numeric data

**IJIRT GEO Framework (2024)**  
- URL: [URL_REDACTED]
- 7-dimension scoring model with evidence-based weights
- 30-40% relative increases in generative inclusion

## Integration with Audit Framework
- Runs in Phase 2 (Analysis), after crawl and before recommendations  
- GEO score appears alongside semantic score in audit deliverable
- Evidence-based recommendations get priority in implementation guide
- Track GEO score improvements over time in rankings.db (future)
