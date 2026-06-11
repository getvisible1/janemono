---
name: entity-influence-planner
description: Build and apply site-level and page-level entity guidance for SEO audits. Use when turning raw keyword targets, page entities, and entity gaps into rewrite direction before semantic brief generation or when you need a compact entity-direction block in the implementation guide.
---

# Entity Influence Planner

Use this when the audit needs a deterministic layer between raw entity data and rewrite generation.

## What it does
- Builds a **site entity profile** from keyword targets + page entities + entity gaps.
- Builds **page entity guidance** with:
  - primary entities
  - supporting entities
  - excluded/downweighted entities
  - approved verbs
  - banned verbs
  - recommended H2 themes
  - rewrite focus / entity direction
- Feeds that guidance into `materialize_semantic_briefs.py`.
- Lets the implementation guide render a compact **Entity Direction** block instead of only raw entity dumps.

## Run order
1. `tools/page_keyword_target_selector.py`
2. `tools/entity_influence_planner.py`
3. `tools/materialize_semantic_briefs.py`
4. `tools/materialize_semantic_actions.py`
5. `tools/generate_implementation_guide.py`

In Lobster v2, the planner belongs after page keyword targets and entity extraction, before semantic brief materialization.

## Commands

### Build guidance for an audit
```bash
python tools/entity_influence_planner.py --audit-id 34 --campaign-id 1771777 --db data/rankings.db --wipe-existing
```

### Inspect the stored shape
Read `references/spec.md` for table/field expectations.

## Guardrails
- Do **not** dump raw recursive entity lists into client docs.
- Use site-level entity output as the **allowed pool**, then narrow it per page.
- This tool should influence rewrite planning, not spray entities everywhere.
- If keyword targets are missing, run the keyword selector first instead of guessing.
- Prefer compact doc rendering: primary, supporting, avoid/downweight, approved verbs, rewrite focus.
