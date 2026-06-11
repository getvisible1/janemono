# Known Risks Review Guide

Use this as the review map for Claude or another reviewer.

## Highest-Risk Areas

- Renderer/source mismatch: verify generated implementation documents always render from selected source-of-truth rows.
- Internal-link placement safety: verify links never target testimonials, reviews, protected proof copy, nav, footer, forms, or templates.
- Industry contamination: verify fallback content is industry-neutral unless page/source evidence supports the domain language.
- Zero-data handling: verify failed provider output is documented as unavailable instead of rendered as real evidence.
- DOCX/Markdown parity: verify styled DOCX generation cannot silently degrade to minimal or raw-table output.
- Hook coverage: verify all high-risk output sections have blocking gates, not advisory-only checks.

## Open Issues

- **SYSTEMIC: Heading rewrites (H1-H5) introduce topics with no supporting body copy underneath** (critical) - semantic rewrite planner / H2 materializer / Section 7-8 coordination
- **SYSTEMIC: Heading rewrites (H1-H5) drop intentional keyword variants without checking search data** (critical) - semantic rewrite planner / H2 materializer / rewrite_planning_pipeline
- **[REDACTED_NAME] Audit 48 hidden/source-only alert must include new hidden H1 finding** (high) - audit rendering SW-10A / Section 3B

## Reviewer Instructions

1. Start with `docs/FAILURE_HISTORY.md` to understand prior regressions.
2. Read `docs/PATCH_HISTORY.md` for design decisions and rejected approaches.
3. Review hooks before renderers, because hooks define what delivery is allowed to ship.
4. Review renderers against source tables/contracts and generated-action payload expectations.
5. Flag places where a failure would produce plausible-looking but wrong SEO recommendations.