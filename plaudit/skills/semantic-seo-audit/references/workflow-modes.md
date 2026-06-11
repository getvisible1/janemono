# Semantic SEO Audit Workflow Modes

Use this file to decide which parts of the semantic SEO system to run.

## 1. Analysis Mode
Use when the goal is diagnosis, scoring, and implementation planning.

Run:
- `scripts/recrawl.py`
- `tools/entity_analyzer.py`
- `scripts/semantic_score.py`

Output:
- checklist failures
- entity gaps
- page-level semantic weaknesses
- internal link opportunities

This is the default production mode.

## 2. Triple Extraction Mode
Use when you specifically need subject-predicate-object extraction from real page text.

Run:
- `tools/semantic_triple_extractor.py`

Current status:
- built
- testable
- useful for research and targeted audits
- not yet fully proven as a mandatory production pipeline step on every audit

Use this mode when:
- [REDACTED_NAME] asks for semantic triples explicitly
- you need evidence of actual triples present/missing
- you are validating whether rewrite outputs carry the intended triples

## 3. Rewrite Guidance Mode
Use when translating semantic findings into implementation recommendations.

Primary references:
- `references/triple-rewrite-guide.md`
- `references/scoring-rubric.md`
- `C:\Users\1099\.openclaw\workspace\docs\universal-semantic-seo-rules.md`

Rules:
- H1 stays keyword-first, no brand
- brand belongs in opening paragraph triple
- body rewrites must improve entity alignment, not just add keywords
- recommendations must cite the failed rule or entity gap

## 4. Experimental Enrichment Mode
Use only when working inside the implementation framework and you need semantic context attached to actions.

Code path:
- `tools/implementation_framework/semantic_enricher.py`

Current status:
- Phase 1 stub only
- attaches available triple data to actions
- does not yet fully generate rewrite payloads from semantic gaps
- does not yet verify improved semantic coverage after rewrite

Do not present this mode as fully production-complete.

## Production Readiness Summary

Production-ready:
- recrawl
- entity analysis
- semantic scoring
- rules-based rewrite guidance

Partially built:
- semantic triple extractor at full audit scale
- implementation framework semantic enricher
- automatic rewrite generation from extracted triple gaps
