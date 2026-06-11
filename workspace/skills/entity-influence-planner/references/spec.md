# Entity Influence Planner Spec

## Tables

### `site_entity_profiles`
One row per audit/site scope.

Key fields:
- `audit_id`
- `site_scope`
- `industry`
- `core_entities_json`
- `supporting_entities_json`
- `excluded_entities_json`
- `approved_verbs_json`
- `banned_verbs_json`
- `service_keyword_families_json`
- `notes_json`

### `page_entity_guidance`
One row per page.

Key fields:
- `audit_id`
- `page_url`
- `page_type`
- `page_tier`
- `primary_entities_json`
- `supporting_entities_json`
- `excluded_entities_json`
- `approved_verbs_json`
- `banned_verbs_json`
- `recommended_h2_themes_json`
- `rewrite_focus`
- `entity_direction`
- `source_signals_json`
- `source_tools_json`

## Current integration points
- `tools/entity_influence_planner.py` writes both tables.
- `tools/materialize_semantic_briefs.py` reads `page_entity_guidance` and folds it into:
  - `primary_entity`
  - `h2_sections_json`
  - `notes_json`
  - `entity_guidance_json`
  - `source_tools_json`
- `tools/materialize_semantic_actions.py` carries `entity_influence_planner` into action provenance/source signals.
- `tools/generate_implementation_guide.py` renders a compact **Entity Direction** block per page when `page_entity_guidance` exists.

## Render shape in implementation docs
Expected compact block:
- Primary entities
- Supporting entities
- Avoid/downweight
- Approved verbs
- Recommended H2 themes (optional)
- Rewrite focus

Do not render full raw entity inventories here. Keep those in the diagnostic entity section only.
