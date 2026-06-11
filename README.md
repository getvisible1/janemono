# Sanitized Audit Skill Review Package

Generated: 2026-06-11

This package is a sanitized local export for external code review. It is intentionally not a raw clone of the working workspace.

## Included

- Audit process documentation and implementation-guide specs.
- Audit-facing skills and selected plaudit skills.
- Hook files and selected audit/rendering/tooling scripts.
- Sanitized failure history from `data/bugs.db`.
- Sanitized patch history from patch cabinet databases.
- A known-risks review guide for Claude.

## Excluded

- Credentials, secrets, OAuth/token files, raw databases, client folders, crawl artifacts, generated client reports, archives, and temporary outputs.
- Git history from the working workspace.

## Suggested Review Order

1. `docs/KNOWN_RISKS.md`
2. `docs/FAILURE_HISTORY.md`
3. `docs/PATCH_HISTORY.md`
4. `workspace/hooks/`
5. `workspace/tools/generate_implementation_guide.py`
6. `workspace/tools/implementation_action_orchestrator.py`
7. `workspace/tools/run_hooks.py`
8. `plaudit/hooks/`
9. `plaudit/tools/`

## Sanitization Notes

Names, emails, URLs, phone numbers, obvious secrets, token-like strings, and known private/client labels are redacted. Before publishing, review `SCAN_REPORT.md`.
