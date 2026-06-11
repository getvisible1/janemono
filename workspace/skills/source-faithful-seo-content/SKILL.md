---
name: source-faithful-seo-content
description: Source-faithful SEO content rewriting for service pages and page sections. Use when adapting client-provided copy into a website template while preserving about 60% of the unique source content, using natural semantic triples, avoiding generic AI-style filler, and performing an SEO clarity check. Do not use for document highlighting or tracked-change workflows.
---

# Source-Faithful SEO Content

Use this skill when client-provided source copy needs to be adapted into a service page, local landing page, or page section without turning it into generic marketing copy. Preserve the client's wording and style, make only useful edits, and improve SEO through clear entity alignment and semantic triples.

## Core Rule

Preserve about **60% of the unique source content**, unless [REDACTED_NAME] gives a different percentage. Treat this as a wording-retention target, not just conceptual overlap. Keep distinctive source phrases, nouns, problem descriptions, process steps, and service-specific language. Rewrite only when needed for grammar, template fit, location clarity, semantic triples, factual caution, or readability.

Do **not** create highlighted documents, tracked changes, or developer-markup files unless requested separately.

## Workflow

### 1. Extract and separate content types

Identify source copy and separate it from template boilerplate.

Source copy includes client-written service details, symptoms, benefits, process steps, FAQs, and calls to action.

Template boilerplate includes forms, service-area blocks, navigation labels, footer lists, reusable trust badges, and repeated sitewide copy.

If an existing page template is provided, match its structure and rhythm, but do not count template text toward the 60% source-content target.

### 2. Preserve 60% of unique source content

Keep roughly 60% of the source's unique content words or distinctive phrases. Use close-to-exact wording for retained passages. Remove or reduce repeated phrases, off-topic claims, unsupported medical/legal claims, and lines that do not fit the page intent.

Practical target range:

| Target | Acceptable range | Meaning |
|---|---:|---|
| 60% unique source-content retention | 55% to 65% | Close enough for page production without forcing awkward wording |

When exact measurement is helpful, save the original source and draft as text files and run:

```powershell
python skills/source-faithful-seo-content/scripts/measure_source_usage.py --source source.txt --draft draft.txt --target 0.60
```

The script measures unique normalized source words found in the draft. Use the score as a guardrail, then use editorial judgment to make sure the final copy still sounds human.

### 3. Use semantic triples naturally

Build the page around clear **entity + action + object/outcome** relationships. Place the strongest triples in headings, intro sentences, bullets, and process sections without keyword stuffing.

Examples:

| Service type | Natural semantic triples |
|---|---|
| Rodent waste removal | Rodents leave droppings. Rodent waste contaminates insulation. [REDACTED_NAME] removes rodent waste. Crew sanitizes attic areas. Crew seals entry points. |
| Vapor barrier insulation | Ground moisture enters crawl space. Vapor barrier blocks ground moisture. Moisture damages insulation. [REDACTED_NAME] installs vapor barrier insulation. Crew prepares crawl space for insulation. |
| Attic insulation removal | Old insulation hides air leaks. Damaged insulation traps moisture. Crew removes contaminated insulation. Clean attic floor prepares new insulation. |

Do not force triples into every line. Use them to make the page easier for users and search engines to understand.

### 4. Match the existing style

Keep the client's style direct and practical. Prefer short sentences. Avoid generic phrases such as "comprehensive solution," "peace of mind," "optimize your home," "transform your space," "tailored to your needs," and "high-quality service."

Use specific entities instead: **droppings, urine, nesting material, damaged insulation, ground moisture, damp soil, crawl space, attic floor, entry points, air ducts, wiring, wood framing, odor, mold, mildew, vapor barrier, insulation replacement, San Diego crew**.

### 5. Keep edits minimal but useful

Only change source wording when the edit clearly improves the page. Valid reasons include correcting grammar, making the subject explicit, adding the service location once in a natural place, reducing repeated wording, removing unsupported claims, clarifying the service action, or fitting the existing page template.

When creating a new section, use the same layout requested. For example, if asked for a section like "Signs You May Need Professional Rodent Removal," write an uppercase headline, a two-sentence intro, and concise bullets.

## SEO Check

Before delivery, run this checklist and revise if needed:

| Check | Pass condition |
|---|---|
| Primary service entity | The exact service appears in the headline or first paragraph, e.g. "San Diego Vapor Barrier Insulation." |
| Location entity | The location appears naturally, usually once in the intro or service paragraph. |
| Main problem entities | The copy names concrete problems, e.g. moisture, droppings, damaged insulation, odors, mold, pests, air leaks, or entry points. |
| Service action verbs | The copy uses clear verbs: removes, installs, seals, sanitizes, blocks, cleans, inspects, prepares, replaces. |
| Semantic triples | At least three clear entity-action-object statements appear in headings, intro, bullets, or body text. |
| Source retention | About 55% to 65% of unique source content is retained when a 60% target is requested. |
| No AI filler | Generic, vague, or inflated phrases are removed. |
| No unsupported claims | Medical, structural, energy-savings, or safety claims are softened unless supported by the source or credible citation. |
| Template fit | The copy follows the existing page structure without adding unnecessary new sections. |

## Delivery Format

Deliver rewritten copy directly in Markdown unless [REDACTED_NAME] asks for a file. If useful, include a short summary such as: "This version keeps about 60% of the unique source wording, uses semantic triples naturally, and passed the SEO clarity check."

Do not include a long explanation unless asked how much source content was used or why edits were made.
