# QRG Page Quality Scorer

## Version
- **Current:** 2.0
- **Last Updated:** 2026-03-23
- **Status:** active

### Changelog
- 2.0 (Mar 23) — Complete rewrite for zero-token QRG scorer with DB integration
- 1.0 (Feb 20) — Initial LLM-based approach (deprecated)

## 1.0 Objective
This skill provides zero-token Page Quality scoring based on Google's Search Quality Raters Guidelines (QRG). It analyzes crawler data to score pages on the Lowest → Highest quality scale and generates actionable recommendations.

## 2.0 Core Tool: qrg_score.py

### 2.1 What It Does
- **Zero tokens** — Pure Python analysis, no LLM calls
- Reads SEO crawler JSON data as input
- Scores each page on Google's PQ scale: Lowest/Low/Medium/High/Highest (0-100 points)
- Splits scoring into **site-wide checks** (0-30 points) + **per-page checks** (0-70 points)
- Outputs markdown report + optional JSON data
- YMYL mode for high-stakes content (law, medical, financial)
- Industry-specific scoring adjustments

### 2.2 Usage
```bash
python skills/content-auditing-qrg/qrg_score.py \
  --crawl <path-to-crawler-output> \
  --output <client>-qrg.md \
  --json <client>-qrg.json \
  [--ymyl] \
  [--industry law|medical|ecommerce|home-services|general]
```

### 2.3 Scoring Framework

#### Site-Wide Checks (0-30 points, same for all pages):
1. **About page** (5 pts) — Comprehensive company info
2. **Contact page** (5 pts) — Multiple contact methods
3. **Privacy policy** (4 pts) — Required for trust
4. **Terms of service** (4 pts) — Legal protection
5. **HTTPS** (3 pts) — Security baseline
6. **NAP consistency** (4 pts) — Name, Address, Phone alignment
7. **Schema coverage** (5 pts) — Structured data across site

#### Per-Page Checks (0-70 points):
1. **MC depth** (15 pts) — Main content word count (300+ words, 800+ for YMYL)
2. **Schema markup** (10 pts) — Page-level structured data
3. **Author byline** (8 pts) — Clear attribution (16 pts for YMYL)
4. **Date published** (6 pts) — Content freshness signals (12 pts for YMYL)
5. **Heading structure** (7 pts) — Proper H1-H6 hierarchy
6. **Image alt text** (8 pts) — Alt coverage >80%
7. **Internal links** (6 pts) — Adequate internal linking
8. **External links** (4 pts) — Outbound references
9. **Contact signals** (3 pts) — Phone, email, contact info
10. **Title/H1 quality** (7 pts) — Optimization and uniqueness

#### YMYL Adjustments:
- Doubles weight for **author** and **date** checks
- Caps total score at 70% if missing privacy policy or terms
- Caps total score at 60% if no schema markup present
- Higher word count threshold (800+ vs 300+)

#### Industry Modes:
- **Law/Medical**: Automatic YMYL mode, stricter thresholds
- **Ecommerce**: Enhanced schema requirements
- **Home Services**: NAP consistency emphasis
- **General**: Standard scoring

### 2.4 Integration Points

#### Phase 2 Step 9 of Audit Workflow:
```bash
# Run QRG scorer (mandatory)
python skills/content-auditing-qrg/qrg_score.py \
  --crawl crawl-data.json \
  --output client-qrg.md \
  --json client-qrg.json \
  --ymyl \
  --industry law

# Import to database
python tools/qrg_to_db.py \
  --json client-qrg.json \
  --audit-id 123
```

#### DB Storage:
- Page scores → `qrg_scores` table
- Failing checks → `recommendations` table (category='qrg')
- Auto-generates actionable rec items with proper tiers

#### Implementation Guide Integration:
- Per-page QRG scores show in implementation guide
- Links to specific DB recommendation IDs
- Tier classification: READY vs BLOCKED

## 3.0 Recommendation Generation

### 3.1 Automatic DB Recommendations
The `qrg_to_db.py` tool converts failing QRG checks into structured recommendations:

#### Priority Mapping:
- **Critical**: Missing author/date on YMYL, image alt <50%
- **High**: Thin content (<300 words), missing trust pages
- **Medium**: Schema gaps, heading issues, contact signals
- **Low**: External links, date on non-YMYL

#### Tier Classification:
- **READY**: Alt text, headings, internal links, content expansion
- **BLOCKED**: Author bios, date fields, schema implementation, trust pages

#### Categories Generated:
- `category = 'qrg'`
- `subcategory` = check name (image_alt, author, schema, etc.)
- Human-readable `title` and `details`
- Links to implementation guide sections

### 3.2 Site-Wide Recommendations
- Missing About/Contact/Privacy/Terms pages
- NAP consistency issues across site
- Schema coverage improvements
- HTTPS implementation

## 4.0 YMYL Requirements

**Always use `--ymyl` flag for:**
- Law firms and legal services
- Medical practices and healthcare
- Financial services and advice
- Any content that impacts health, safety, or finances

**YMYL scoring changes:**
- Author weight: 8 pts → 16 pts
- Date weight: 6 pts → 12 pts
- Score caps if missing policies or schema
- Higher content depth requirements

## 5.0 Integration with Audit Framework

### 5.1 Execution Order
1. **Phase 1**: Run SEO crawler, collect page data
2. **Phase 2 Step 9**: Run QRG scorer on crawler output
3. **Import**: Store scores and generate recommendations in DB
4. **Phase 3**: Implementation guide includes QRG sections

### 5.2 Output Files
- `client-qrg.md` — Human-readable report
- `client-qrg.json` — Machine-readable data
- DB entries in `qrg_scores` and `recommendations`
- Integration with implementation guide

### 5.3 Quality Gates
- Gate 2 summary includes: "QRG / E-E-A-T: Avg score X/100 (Y rating), Z pages below Medium"
- Critical QRG issues block audit completion
- YMYL sites require all trust pages before go-live

## 6.0 Client Communication

### 6.1 Explaining QRG Scores
- **80-100 (Highest)**: Excellent quality, Google quality rater would rate highly
- **60-79 (High)**: Good quality with minor improvements needed
- **40-59 (Medium)**: Acceptable baseline, several quality issues to address
- **20-39 (Low)**: Poor quality, multiple serious issues
- **0-19 (Lowest)**: Very poor quality, major overhaul needed

### 6.2 YMYL Messaging
"Your site handles [law/medical/financial] content, which Google considers 'Your Money or Your Life' (YMYL). These pages are held to the highest quality standards and require strong expertise, authoritativeness, and trust signals."

---
*This skill integrates with the full audit workflow and generates zero-token quality assessments based on Google's Search Quality Raters Guidelines.*