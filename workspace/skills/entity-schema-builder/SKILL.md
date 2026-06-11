---
name: entity-schema-builder
description: Build complete JSON-LD schema markup for multi-location service businesses. Covers Organization hub (About/entity home), Homepage, and all location pages with full entity linking, FAQ preservation, and validator-ready output. Adaptable to any vertical (home services, law firms, medical practices, etc).
---

# Entity Schema Builder

## Version
- **Current:** 1.1
- **Last Updated:** 2026-03-13
- **Status:** active

### Changelog
- 1.1 (Mar 13) — SEO Crawler: add --render flag for JS-rendered content (Playwright headless), accordion expansion, locations-hub schema
- 1.0 (Mar 13) — Initial build


## Purpose
Build production-ready JSON-LD schema for multi-location service businesses. The output is one complete JSON-LD block per page — full replacement, not patches. Every block must preserve existing data (FAQs, reviews, services) while adding entity authority improvements.

## WHEN TO USE
- New client onboarding — building schema from scratch
- Schema overhaul — replacing fragmented/incomplete schema with a unified entity graph
- AI Overview remediation — when Google sources entity info from third parties instead of the client's own site
- Adding new location pages that need schema
- Post-audit schema implementation

## WHEN NOT TO USE
- Minor schema tweaks (single property change) — just edit directly
- Blog posts or non-entity pages — use Article/BlogPosting schema instead
- E-commerce product pages — different schema pattern entirely

## INPUT
- **Live crawl data** (from seo-crawler) — extracts current schema, FAQs, service lists
- **GMB/Google Maps data** — CIDs, addresses, phone numbers, hours, ratings, review counts
- **Client info** — founding date, founders, CEO, service areas, sameAs profile URLs
- **Existing schema JSON** — MUST be pulled from live pages to prevent data loss

## OUTPUT
- One `.json` file per page (valid JSON-LD, ready for `<script type="application/ld+json">`)
- ZIP bundle of all files for delivery
- Validation report (schema.org validator results)

## PROCESS

### Phase 1: Discovery & Extraction
1. **Crawl all target pages** using seo-crawler to get current schema
2. **Extract all existing JSON-LD blocks** from every page — save to `data/{client}-live-schema.json`
3. **Inventory what exists**: For each page, list all entity types (Organization, LocalBusiness, FAQPage, BreadcrumbList, WebPage, Service, Review, etc.)
4. **Pull GMB data** for every location: CID, address, phone, hours, rating, review count, geo coordinates
5. **Collect sameAs URLs**: Google Maps, Yelp, Facebook, Instagram, LinkedIn, BBB, YouTube, industry directories

### Phase 2: Architecture Design
1. **Identify the Entity Home** — usually the About page. This anchors the Organization entity with `@id: /#organization`
2. **Map the entity graph**:
   - Organization (About page) → referenced by all locations via `parentOrganization`
   - WebSite (Homepage) → referenced by all pages via `isPartOf`
   - LocalBusiness (each location) → own `@id`, links to parent Organization
   - Service pages → linked from location `hasOfferCatalog`
3. **Decide entity types** per vertical:
   - Home services: `HomeAndConstructionBusiness` + `LocalBusiness`
   - Law firms: `LegalService` + `LocalBusiness`  
   - Medical: `MedicalBusiness` or `Physician` + `LocalBusiness`
   - Dental: `Dentist` + `LocalBusiness`
   - General: `ProfessionalService` + `LocalBusiness`

### Phase 3: Build Complete Schemas
For each page, build ONE `@graph` array containing ALL entities for that page.

#### About Page (Entity Home) — Organization Hub
Required entities in `@graph`:
- `Organization` with `@id: /#organization`
- `WebPage` with `@id: /about/#webpage`

Organization MUST include:
- `name`, `alternateName`, `url`, `logo`, `image`
- `alternateName`: short name without "Company"/"Inc"/etc. E.g., `["[REDACTED_NAME]"]`
- `description` (match across all third-party profiles for corroboration)
- `foundingDate`, `founder[]`, `employee[]` (key leadership)
- `award` (notable warranties, certifications)

#### Location Page — alternateName Pattern
Every location MUST have `alternateName` array with common name variations people search:
- Short company name (e.g., "[REDACTED_NAME]")
- Company + City (e.g., "[REDACTED_NAME] San Diego")
- Full Company + City (e.g., "[REDACTED_NAME] Company San Diego")
- Common abbreviations (e.g., "[REDACTED_NAME] LA", "[REDACTED_NAME] OC", "[REDACTED_NAME] IE")
- Alternate city spellings if applicable (e.g., "Mt Vernon" and "Mount Vernon")
- `areaServed` (states/regions — high level)
- `aggregateRating` (company-wide)
- `knowsAbout[]` with `sameAs` Wikipedia/Wikidata links
- `sameAs[]` — ALL verified third-party profile URLs
- `contactPoint` with phone, email, contactType
- `hasOfferCatalog` — master service list
- `subOrganization[]` — all locations with `@id` references
- `mainEntityOfPage` → About page WebPage `@id`

#### Homepage
Required entities in `@graph`:
- `WebSite` with SearchAction
- `WebPage` with primaryImageOfPage
- `HomeAndConstructionBusiness` (or vertical-specific type) referencing `@id: /#organization`
- `FAQPage` if FAQs exist on page

Homepage Organization entity should:
- Keep `@id: /#organization` (same as About page — they share the entity)
- Include `subOrganization[]` linking to all locations
- Update `sameAs` to full list
- Fix any property errors (`employees` → `employee`, etc.)

#### Location Pages
Required entities in `@graph`:
- `[VerticalType, LocalBusiness]` with `@id: /locations/{slug}/#business`
- `BreadcrumbList`
- `WebPage`
- `FAQPage` if FAQs exist (NEVER drop existing FAQs)
- `Service` if a service entity exists (NEVER drop)

LocalBusiness MUST include:
- `name`, `alternateName[]` (location-specific variations)
- `url`, `telephone`, `email`
- `priceRange`, `paymentAccepted`, `currenciesAccepted`
- `image`, `logo`, `hasMap` (Google Maps CID URL)
- `description` (location-specific)
- `address` (PostalAddress)
- `geo` (GeoCoordinates)
- `areaServed[]` — specific cities/neighborhoods served
- `openingHoursSpecification[]`
- `aggregateRating` (location-specific from GMB)
- `sameAs[]` (Google Maps CID, Yelp, Facebook, BBB, etc.)
- `knowsAbout[]` with Wikipedia/Wikidata sameAs
- `hasOfferCatalog` — location-specific service URLs (PRESERVE all existing services)
- `parentOrganization` referencing `@id: /#organization` with name + url
- `slogan` (if exists — PRESERVE)
- `award` (if exists — PRESERVE)
- `makesOffer` (if exists — PRESERVE)
- `review[]` (if exists — NEVER drop review snippets)
- `foundingDate` (location-specific if different from org)

#### Service Area Pages (no dedicated GMB)
Same as location pages but:
- Use parent location's GMB CID in `hasMap`
- Use parent location's address
- Set `areaServed` GeoCircle midpoint to the SERVICE AREA center (not the office)
- Note in comments which GMB this references

### Phase 4: Preservation Checklist (MANDATORY)
Before finalizing ANY schema file, verify:
- [ ] All existing FAQPage questions preserved (count must match)
- [ ] All existing Review snippets preserved
- [ ] All existing Service entities preserved
- [ ] All existing hasOfferCatalog services preserved (count must match or increase)
- [ ] All existing areaServed entries preserved (count must match or increase)
- [ ] All existing sameAs URLs preserved
- [ ] Slogan, award, makesOffer properties preserved if they existed
- [ ] WebPage properties preserved (datePublished, keywords, primaryImageOfPage)
- [ ] WebSite SearchAction preserved on homepage
- [ ] BreadcrumbList preserved

### Phase 4b: Cross-Contamination Audit (MANDATORY)
Before finalizing, audit ALL location schemas for data that belongs to a DIFFERENT location:
- [ ] sameAs URLs: BBB, Yelp, Google Maps CIDs must match the CORRECT location (not HQ/SD data copied to other locations)
- [ ] Address: each location must have ITS OWN address, not HQ
- [ ] Phone: each location must have ITS OWN phone number
- [ ] hasMap CID: must match the location's own GMB listing
- If a location doesn't have a BBB/Yelp/etc listing, REMOVE IT — do NOT substitute another location's URL. Create a follow-up task instead.

### Phase 5: Validation
1. **JSON syntax**: Every file must parse as valid JSON
2. **Schema.org validator**: Test each file at [URL_REDACTED]
3. **Google Rich Results Test**: Test each URL at [URL_REDACTED]
4. **Cross-reference check**: Every `@id` reference must resolve to an actual entity in the graph
5. **URL check**: Every sameAs, hasMap, and service URL must return 200 (not 404)

### Phase 6: Delivery
1. One `.json` file per page, named by slug (e.g., `about.json`, `homepage.json`, `orange-county-ca.json`)
2. All files in a ZIP bundle
3. Include a `README.md` with: page URL → file mapping, what changed vs current, implementation notes
4. **GATE**: Present to [REDACTED_NAME] for review before any upload or handoff

## VERTICAL ADAPTATIONS

### Law Firms
- Organization type: `LegalService`
- `knowsAbout`: Practice areas with Wikipedia links (e.g., "Personal injury" → wiki link)
- `employee[]`: Attorneys with `jobTitle`, `sameAs` (bar profile, Avvo, LinkedIn)
- `hasOfferCatalog`: Practice area pages
- Common sameAs: Avvo, Justia, FindLaw, Martindale-Hubbell, state bar directory
- `award`: Notable verdicts, Super Lawyers, Best Lawyers, etc.

### Medical Practices
- Organization type: `MedicalBusiness` or `Physician`
- `medicalSpecialty`: Use MedicalSpecialty enum values
- `employee[]`: Doctors with NPI, board certifications
- Common sameAs: Healthgrades, Vitals, WebMD, Zocdoc, state medical board
- `availableService`: Medical procedures with CPT context

### Dental
- Organization type: `Dentist`
- Similar to medical but with dental-specific services
- Common sameAs: Healthgrades, 1-800-Dentist, dental association directories

## STANDARD LOCATION PAGE @graph STRUCTURE
Every location page MUST contain these entities in its `@graph`:

1. **`[VerticalType, LocalBusiness]`** — the business entity
2. **`BreadcrumbList`** — navigation path
3. **`WebPage`** — page metadata, `dateModified` goes HERE (never on business entity)
4. **`WebSite`** — ALWAYS include, even on location pages. References `/#website` with `publisher` pointing to `/#organization`. Without this, the `isPartOf` on WebPage is an orphaned reference.
5. **`FAQPage`** — if FAQs exist on page (PRESERVE all existing)
6. **`Service`** — if exists on page (PRESERVE)

### WebSite Node (required on EVERY page)
```json
{
  "@type": "WebSite",
  "@id": "[URL_REDACTED]",
  "url": "[URL_REDACTED]",
  "name": "Business Name",
  "publisher": {"@id": "[URL_REDACTED]"},
  "inLanguage": "en-US"
}
```

### Credentials / Licenses
Use `hasCredential` on business entities for government licenses. **Type must be `EducationalOccupationalCredential`** — `GovernmentPermit` is NOT a valid target type for `hasCredential`:
```json
"hasCredential": {
  "@type": "EducationalOccupationalCredential",
  "name": "State Contractor License",
  "credentialCategory": "License Classification",
  "identifier": "LICENSE_NUMBER",
  "sameAs": "https://verify-url-if-crawlable (only if crawlable)",
  "recognizedBy": {
    "@type": "GovernmentOrganization",
    "name": "Licensing Board Name",
    "url": "https://board-url"
  }
}
```
- Only add `sameAs` if the license verification page is **crawlable** (direct URL, not behind a form/postback)
- CA CSLB: NOT crawlable (ASP.NET postback). Use `hasCredential` without `sameAs`.
- WA L&I: IS crawlable. Add `sameAs` with direct verify URL + add to `sameAs` array.
- **Do NOT use `validFrom`/`validThrough`** on `EducationalOccupationalCredential` — not valid properties for this type. Use `credentialCategory` to describe the license classification instead.
- **Do NOT use `warrantyScope`** on `WarrantyPromise` — the validator rejects all values. Use `name` and `description` to describe coverage instead.

## SEMANTIC TRIPLE DESCRIPTIONS (MANDATORY)

Every `description` field must be written as a semantic triple: **Brand + Service + Location** in natural language.

### Business Entity Description Pattern
"[Brand] is a licensed [Location] [service vertical] contractor specializing in [core services] for homeowners across [geographic area], from [city1] and [city2] to [city3] and [city4]."

Example: "[REDACTED_NAME] Company is a licensed San Diego attic and crawl space contractor specializing in insulation removal and installation, rodent proofing, mold remediation, crawl space restoration, air duct repair, and whole house fan installation for homeowners across San Diego County, from La Jolla and Pacific Beach to Escondido and Chula Vista."

### WebPage Description Pattern
"[Brand] provides professional [services] in [Location], including [service list]. Licensed [Location] contractor serving [cities]. Call [phone] for a free inspection."

### Service Description Pattern (hasOfferCatalog items)
"[Brand] provides [specific service] in [Location], [benefit statement connecting service to homeowner outcome]."

Every service in hasOfferCatalog MUST have a description — blank descriptions are wasted signals. Each description must contain Brand + specific Service + Location.

### Why This Matters
- Google doesn't have to INFER connections — we SPELL THEM OUT
- Each description reinforces the entity relationship between business, service, and geography
- This works WITH the hub architecture: the hub page concentrates the geographic claim, descriptions reinforce it
- Does NOT require restructuring the schema — just makes existing text fields work harder

### What NOT To Do
- Don't put `areaServed` on individual Service entities — that fragments the hub's geographic authority
- Don't duplicate the full city list in every service description — keep it natural
- Don't keyword-stuff — one clear semantic triple per description is enough

## HARD RULES
0. **`dateModified` goes on WebPage, NOT on LocalBusiness/Organization** — schema.org does not recognize `dateModified` on business entities.
1. **NEVER drop existing data** — the new schema must be a SUPERSET of the old
2. **ALWAYS pull live schema first** — never build from memory or assumptions
3. **ALWAYS validate before delivery** — syntax + schema.org validator
4. **One file per page** — complete replacement, not patches
5. **FAQ data is sacred** — losing FAQ rich results is unacceptable
6. **Every `@id` must resolve** — no orphaned references. If WebPage says `isPartOf: /#website`, a WebSite node MUST exist in the graph.
7. **Present sample for review** before building the full set — GATED
8. **Match descriptions across profiles** — Organization description should be identical on website, LinkedIn, Facebook, BBB, etc.
9. **`aggregateRating` requires visible page display** — only include if the page visibly shows the star rating AND review count. If not visible, REMOVE from schema and create a task for the dev to add the widget. Same for `review` snippets.
10. **`award` must be a real award** — warranties, guarantees, and certifications are NOT awards. Put warranties in service descriptions or page copy. Real awards: "Super Lawyers", "Best of Houzz", "BBB A+ Rating", etc.
11. **`foundingDate` on locations is usually wrong** — if the company was founded in 2012 but a branch opened in 2016, putting `foundingDate: 2016` on the branch is misleading. Only use on the Organization entity (About page). Use slogan/copy for "serving [area] since [year]".
12. **`employee` — keep NESTED inside business entity** — standalone `Person` nodes at the top of the `@graph` cause validator errors (6 errors, 6 warnings on homepage). Keep employees as nested objects inside the business entity's `employee` array. Only use standalone `Person` nodes on the About page where they are the primary content.
13. **`numberOfEmployees` must be precise** — "minValue: 50" is vague and adds nothing. Either use an exact number or remove it.
14. **`knowsAbout` with Wikipedia/Wikidata `sameAs` IS valuable** — this is a core entity disambiguation signal, NOT fluff. Keep it. It connects the business to Knowledge Graph entities.
15. **`areaServed` cities MUST have Wikidata `sameAs`** — add `"sameAs": "[URL_REDACTED]"` to every City in `areaServed`. This disambiguates common city names (Vista, Alpine, Burlington, Ontario) for Google's Knowledge Graph. Look up Wikidata IDs at wikidata.org.
16. **Every location page needs a WebSite node** — even though it's the same website, the node must exist in each page's `@graph` for the `isPartOf` reference to resolve.

## REFERENCE
- [REDACTED_NAME] Barnard / Kalicube: Entity Home concept, Knowledge Panel optimization
- [REDACTED_NAME]: Entity alignment framework (H1 = keyword, brand in opening paragraph)
- Schema.org docs: [URL_REDACTED] [URL_REDACTED]
- Google structured data docs: [URL_REDACTED]
