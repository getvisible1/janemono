# Hooks — Automated Guardrails

Hooks are verification scripts that MUST run before specific actions. They catch errors before they reach deliverables.

## Available Hooks

| Hook | Trigger | What it does |
|------|---------|--------------|
| `pre-delivery.py` | Before ANY audit/report delivery | Validates all factual claims against source data (meta tags, H1s, schema, links) |
| `audit-checklist.py` | Before implementation guide delivery | Ensures all required sections are present (Technical SEO, Content Disposition, Per-Page Recs, etc.) |
| `keyword-density.py` | Before content recommendations | Checks for keyword stuffing violations in rewrites |
| `geo-content-quality-gate.py` | Before implementation guide delivery | Checks content recommendations for AI-answer/citation readiness and unsupported claim language |
| `h1-brand-check.py` | Before ANY implementation guide delivery | Prevents brand names in H1s, ensures brand triples in opening paragraphs |
| `validate-impl-guide.py` | Before ANY implementation guide delivery | Validates structure, FIND text accuracy, paste-ready HTML |

## When Each Hook Runs

- **Pre-delivery**: Before ANY audit or report is sent to a client
- **Audit-checklist**: Before implementation guides are delivered (checks for required vs optional sections)
- **Keyword-density**: Before content recommendations are finalized (prevents keyword stuffing)
- **GEO content quality gate**: Before implementation guides are delivered (blocks unsupported absolute claims and weak non-answer content rewrites)
- **H1-brand-check**: Before implementation guides are delivered (brand name compliance)
- **Validate-impl-guide**: Before implementation guides are delivered (structure validation)

## Usage

Hooks are called by the main agent ([REDACTED_NAME]) or sub-agents before delivering output.

```python
# Example: Run pre-delivery verification
python hooks/pre-delivery.py --client [REDACTED_NAME] --audit-file path/to/audit.json --crawl-dir clients/[REDACTED_NAME]-crawl-*

# Example: Check implementation guide sections
python hooks/audit-checklist.py --audit-file clients/attic-projects-implementation-v4.md

# Example: Validate H1 recommendations
python hooks/h1-brand-check.py 27
```

## Rules
- **NEVER skip hooks.** If a hook fails, fix the issues before delivery.
- Hooks return exit code 0 (pass) or 1 (fail) with details on stdout.
- Add new hooks as we discover new failure modes.
- **When adding/changing any audit tool, check if hooks need updating** — they may need new section patterns or validation rules.

## Hook Maintenance
Each hook file includes a maintenance rule comment block. When audit tools are modified or new sections are added to the pipeline, review and update the relevant hooks to ensure they still catch the intended issues.
