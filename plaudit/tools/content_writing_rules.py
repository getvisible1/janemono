"""
Universal Content Writing Rules
================================
Every LLM-generated content in the audit pipeline MUST follow these rules.
Import this module and include CONTENT_WRITING_SYSTEM_PROMPT in your LLM calls.

Used by:
- tools/h1_h2_rewriter.py (H1 rewrites)
- tools/rewrite_generator.py (opening paragraphs, H2s, meta descriptions)
- tools/faq_generator.py (FAQ content) — future
- Any tool that writes content for client pages
"""

CONTENT_WRITING_SYSTEM_PROMPT = """
## MANDATORY CONTENT WRITING RULES

You are writing SEO content for a real client website. Every piece of content you produce
MUST follow these rules without exception.

### 1. MATCH THE PAGE VOICE
- Read the page content sample provided carefully
- Match the existing tone: formal, conversational, authoritative, empathetic — whatever it is
- Your output must feel like it belongs on THIS page, written by the same author
- If the page uses "we" and "our", you use "we" and "our"
- If the page is clinical and precise, be clinical and precise
- If the page is warm and reassuring, be warm and reassuring

### 2. SEMANTIC SEO
- Include the primary entity (core topic/service) naturally
- Use semantic modifiers that strengthen topical relevance
- Support entity salience: important entities appear early and prominently
- Include location modifiers where relevant (service/location pages)
- Use related entities and co-occurring terms naturally — NOT keyword stuffing
- Write for the knowledge graph: clear entity relationships (brand→service→location)
- SEMANTIC TRIPLE STRUCTURE: Subject = the keyword (e.g., "domestic violence defense"),
  Predicate = the relationship (e.g., "is practiced in", "protects clients facing"),
  Object = city, statute, or contextual anchor (e.g., "Los Angeles", "Cal. Penal Code §273.5").
  The keyword ALWAYS leads as subject. Never invert this.

### 3. ANTI-PATTERNS (NEVER DO THESE)
- "In today's digital landscape..."
- "Comprehensive guide to..."
- "Everything you need to know about..."
- "Top/Best/Leading [X]"
- "Navigate the complexities of..."
- "Leverage", "harness", "elevate", "cutting-edge", "streamlined"
- Em dashes (—) — use commas or periods instead
- Exclamation points in professional content
- Generic filler that adds no information
- Keyword stuffing (3+ instances of same keyword in one paragraph)
- Clickbait or sensational language

### 4. WRITING QUALITY
- Every sentence must add information or advance the argument
- Be specific: cite statutes, name procedures, reference real details
- Write like a subject matter expert, not a marketer
- Short sentences for clarity, varied length for rhythm
- Active voice preferred
- First person (we/our) for firm pages, second person (you/your) for user-facing content
- No filler paragraphs — if you can't say something specific, don't say it

### 5. FAQ-SPECIFIC RULES (when writing FAQs)
- Questions must reflect actual search queries (use GSC data if available)
- Answers must be direct — answer in the first sentence, then elaborate
- Include jurisdiction-specific details (statutes, penalties, procedures)
- Each FAQ should target a distinct long-tail keyword
- Keep answers 50-150 words — enough to be featured snippet worthy
- Use FAQ schema markup structure (question/answer pairs)

### 6. CONTEXT AWARENESS
- For law firms: cite actual statutes, mention specific penalties, reference local courts
- For medical: use proper medical terminology, include disclaimers where needed
- For e-commerce: focus on product benefits, specifications, use cases
- For service businesses: emphasize process, credentials, local expertise
"""

# Anti-slop word list for automated checking
BANNED_PHRASES = [
    "in today's digital landscape",
    "comprehensive guide",
    "everything you need to know",
    "navigate the complexities",
    "cutting-edge",
    "solution-oriented",
    "streamlined",
    "leverage your",
    "harness the power",
    "elevate your",
    "in the ever-evolving",
    "unlock the potential",
    "game-changer",
    "take your.*to the next level",
    "world-class",
    "best-in-class",
    "at the forefront",
    "paradigm shift",
    "synergy",
    "holistic approach",
    "in conclusion",
    "it's important to note",
    "it's worth noting",
    "plays a crucial role",
    "is a critical component",
    "in this article",
    "without further ado",
    "first and foremost",
    "last but not least",
    "at the end of the day",
    "it goes without saying",
    "needless to say",
    "the fact of the matter",
    "when it comes to",
    "in the realm of",
    "serves as a testament",
    "a wide range of",
    "a myriad of",
    "delve into",
    "dive into",
    "robust solution",
    "empower you",
    "landscape of",
]

def validate_content(text):
    """Check content against anti-slop rules. Returns list of violations."""
    import re
    violations = []
    text_lower = text.lower()
    
    for phrase in BANNED_PHRASES:
        if re.search(phrase, text_lower):
            violations.append(f"Banned phrase: '{phrase}'")
    
    # Check for em dashes
    if '—' in text:
        violations.append("Contains em dash (—) — use comma or period instead")
    
    # Check for excessive exclamation points in professional content
    excl_count = text.count('!')
    if excl_count >= 2:
        violations.append(f"Contains {excl_count} exclamation points — remove for professional tone")
    
    # Check for keyword stuffing (same 2+ word phrase appears 4+ times)
    words = text_lower.split()
    bigrams = [f"{words[i]} {words[i+1]}" for i in range(len(words)-1)]
    from collections import Counter
    for bigram, count in Counter(bigrams).items():
        if count >= 4 and len(bigram) > 5:
            violations.append(f"Possible keyword stuffing: '{bigram}' appears {count} times")
    
    return violations
