# ILoveSEO: A Guide to Semantics — Visibility in Search and LLMs (2025)

Source: [URL_REDACTED]
Author: Gianluca Fiorelli

## Core Thesis
SEO optimized for semantics (entities, embeddings, cosine similarity) automatically optimizes for LLM visibility. GEO/LLMO are not separate disciplines — they're just good semantic SEO. Proven with case study (Tratos - industrial cables) that ranked in ChatGPT, Perplexity, Gemini, AI Overviews without any LLM-specific optimization.

## The Semantic SEO Strategy (Tactical Steps)

1. **Define ontology domain** — what the business is about
2. **Define entities** — industries served, products, components, services
3. **Use Google as entity discovery tool** — scrape topic filters, PAA, PASF, Image tags, Suggests
4. **Named Entity Recognition (NER) analysis** on retrieved queries to find more entities
5. **Build taxonomy** based on entity search
6. **Analyze audience search journeys** — discovery → evaluation → decision
7. **Cluster search journey phases** via internal linking to build topical authority
8. **Embeddings & cosine similarity analysis** on existing content to find gaps
9. **Update/create content** with entity salience and monosemanticity as key elements

## Key Concepts (Deeper Than SE Ranking Article)

### Embeddings
- Words/entities converted to vectors (numbers) in multi-dimensional space
- Similar meanings cluster together ("cat" near "dog", far from "car")
- LLMs don't see words — they see embeddings
- Content visibility depends on how well its embeddings match query embeddings

### Cosine Similarity
- When LLM receives query, calculates cosine similarity between query embedding and stored content embeddings
- **High cosine similarity = high relevance = more likely to appear in answer**
- Acts as the relevance score for both search engines and LLMs
- Also handles entity disambiguation ("Apple" company vs fruit based on context vectors)

### How to Increase Cosine Similarity
1. **Strengthen entity clusters** — write about related concepts to increase embedding density
2. **Use natural language + structured data** to label it
3. **Mirror top-ranking content structure** — similar entity relationships = same cosine vicinity
4. **Include semantic variations** — synonyms increase embeddings linked to your content
5. **Entity co-occurrence** — related entities mentioned together strengthen the cluster even without exact keyword match

### Entity Salience
- Which entities matter MOST on a page — determined by placement and frequency
- Put key entities in: title, intro, headings, and key structural elements
- Support with semantically related terms throughout
- **High salience = improved cosine similarity = better ranking + LLM retrieval**

### Monosemanticity (Critical New Concept)
- Content should have SINGLE, UNAMBIGUOUS meaning for entities
- Reduce ambiguity → increase cosine similarity precision
- How to achieve:
  - **Strengthen entity embedding clusters** — mention related terms close together
  - **Use Schema markup** to disambiguate (Organization, brand, sameAs properties)
  - **Increase context density** — more supporting entities = clearer meaning
  - **Internal linking** reinforces monosemanticity across the cluster
  - **Synonyms used thoughtfully** — don't introduce ambiguity

**Example of monosemantic writing:**
- BAD: "Shatterpoint is a fun game"
- GOOD: "Star Wars: Shatterpoint by Atomic Mass Games features dynamic skirmish battles between iconic characters like Anakin Skywalker and Darth Maul"
(Additional entities clarify context, increase cosine similarity)

### Multimodal Visibility
- Latest LLMs (including Google AI Mode) are multimodal
- Cross-modal cosine similarity: text, image, video, audio all mapped to shared embedding space
- Adding images/video INCREASES cosine similarity (procedural + conceptual clarity)
- **Optimize**: Image SEO, schema for media, enrich content with multimedia
- This is NOT new work — it's image/video SEO we should have always been doing

### Brand Mentions — Semantic Authority, Not Link Authority
- Brand mentions matter because they **strengthen entity embedding position**, NOT because of link-based authority
- **High-value mentions**: contextually relevant, alongside related entities, on authoritative topical content
- **Low-value mentions**: random, no context, spam sites, no entity reinforcement
- You don't need links back — you need semantic co-occurrence in trusted sources

### Structured Data Still Matters for LLMs
- LLMs don't directly process schema, BUT:
  - Search engines process schema → build Knowledge Graphs → LLMs trained on Knowledge Graph data
  - Schema resolves polysemy (disambiguation)
  - RAG systems benefit from structured data (improves retrieval accuracy)
  - Schema powers AI Overviews and similar features
- **Schema is indirect but critical** for LLM visibility

### RAG (Retrieval-Augmented Generation) Relevance
- Many LLMs use RAG: query → search embedding database → retrieve highest cosine similarity → generate answer
- If your content isn't close enough in cosine similarity, it WON'T be retrieved even if technically relevant
- Entity-rich, well-structured content = better embeddings = better RAG retrieval

## Application to Our Client Work

### For Audits
- Check **entity salience**: Are key entities (brand, service, location) in title, H1, intro, H2s?
- Check **monosemanticity**: Is each page clearly about ONE thing? Any ambiguous language?
- Check **cosine similarity signals**: Does content use related entities, synonyms, variations?
- Check **multimodal**: Unique images with proper alt text? Videos? Not just text walls?
- Check **internal linking as entity reinforcement**: Do links strengthen semantic clusters?

### For Implementation Guides
- Ensure opening paragraphs establish entity salience immediately (brand + service + location)
- Internal links should use entity-rich anchor text (semantic triples)
- Prefer hyperlinking existing natural entity mentions over adding new sentences
- FAQ sections integrated throughout (not just bottom) — proven 4.9 vs 4.4 AI citations
- Schema markup as indirect but critical LLM signal

### For Content Strategy
- Think in **ontology domains** and **entity clusters**, not keyword lists
- Map the full search journey (discovery → evaluation → decision)
- Content hubs with strong internal linking = dense embedding clusters = high cosine similarity
- Multimodal content (images, video) increases cross-modal cosine similarity
- Entity-rich natural language > keyword-stuffed text

### Key Quote
"Optimizing for classic Search and visibility in LLMs are NOT two very different things... Semantics and SEO [are the answer]."
