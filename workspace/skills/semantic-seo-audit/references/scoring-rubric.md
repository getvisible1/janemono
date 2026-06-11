# Semantic Triple Scoring Rubric
_Updated March 20, 2026. Point allocations need external validation — treat as directional, not absolute._
_TODO: Research external data to validate or rework scoring weights._

## H1 Triple (0-15 pts)
- **15**: H1 has service + location, keyword-first, no brand — "Vein Closure Treatment in New York City"
- **10**: H1 has service + location but with filler — "What Attic Cleaning Services in Seattle Looks Like"
- **5**: H1 has service keyword only, no location — "Vein Closure Procedure"
- **0**: H1 generic or missing — "Welcome" / "Our Services"

**Rule:** H1 = keyword-first, NO brand. Brand in opening paragraph. Smallest Levenshtein distance to search query.

## H2 Triples (0-20 pts)
- **20**: 3+ H2s form semantic triples connecting entities (brand/service/location)
- **15**: 2 H2s connect entities
- **10**: 1 H2 connects entities
- **5**: H2s are descriptive but lack entity connections
- **0**: H2s purely generic ("Why Choose Us?", "Our Process", "Contact Us")

**Rules:**
- Brand in H2 is OK — use strategically in 1-2 H2s per page (not every H2)
- Keep concise — flag anything over 12 words as too long
- Skip boilerplate H2s (Warranty, Contact, etc.)

Generic H2s to flag: "Why Choose Us", "Our Process", "Contact Us", "Call Us Today", "Select Your Location", "Words From Our Fans", "All Services Covered", "Don't Wait", "Areas We Serve", "Get A Quote"

## Body Content Triples (0-25 pts)
- **25**: 5+ semantic triple patterns in body text, well-distributed
- **20**: 3-4 triple patterns
- **15**: Content describes services with some entity connections
- **10**: 1-2 triple patterns
- **5**: Content is thin or generic
- **0**: No meaningful content

Triple patterns to detect:
- `[Brand] provides/offers/specializes in [service]`
- `professional/expert/licensed [service] in [Location]`
- `[Location] [service] service/company/contractor`
- `[Brand] is a/the [category]`
- `We/our provide/offer [service] in [Location]`

**Optional guidance:** Aim for triples distributed throughout the content, not clustered in one paragraph. Recommend adding triples where they're missing, but no hard density requirement.

## Entity Associations (0-20 pts)
- **20**: Brand explicitly associated with service category AND location AND related entities
- **15**: Brand connected to service and location (2+ associations)
- **10**: Brand and location both mentioned 3+ times
- **5**: Brand mentioned at least once
- **0**: No entity associations

## Answer-First Phrasing (0-10 pts)
- **10**: 50%+ of sentences start with key entity/topic
- **7**: 30-49% answer-first
- **5**: 15-29% answer-first
- **2**: Less than 15% — key info buried

## Category Positioning (0-10 pts)
- **10**: 3+ positioning statements (leading, trusted, certified, 10+ years, etc.)
- **7**: 2 positioning statements
- **5**: 1 positioning statement
- **2**: No category positioning
