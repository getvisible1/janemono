# Audit Architecture V2 — Pipeline-Driven Framework
_Created: March 26, 2026. Source: [REDACTED_NAME] + Manis analysis of failure modes._

## Core Principle
Transition from agent-orchestrated toolset to pipeline-orchestrated agent system.
The LLM calls tools. Tools enforce rules. Not the other way around.

## Seven Architectural Changes

### 1. Deterministic Orchestrator
- **Implementation:** `tools/run_audit.py` (Python, not YAML)
- **What it does:** Enforces exact phase order (0-5), runs hooks between phases, hard-stops on failure
- **Rule:** Agent never runs tools manually. Always through orchestrator.

### 2. Shared URL Normalization Layer
- **Implementation:** `hooks/url-normalize.py` runs ONCE after crawl, before any analysis
- **Rule:** Every URL in DB is normalized at write time: strip www, force https, strip trailing slash
- **Enforcement:** Tools read from DB only — never raw crawl JSON

### 3. Evidence-First Tool Design
- **Rule:** Before writing ANY recommendation, tool must query `crawl_pages` for that URL's current state
- **Example:** QRG scorer checks if /about/ exists before recommending "create bio page"
- **Enforcement:** Tools that skip this check get blocked by `content-aware-recs.py` hook

### 4. Default-Deny Quality Hooks
- **Rule:** Missing required field = hard FAIL. Pipeline stops.
- **Hooks:** `content-aware-recs.py`, `placement-check.py`, `no-duplicate-page-recs.py`, `pre-delivery.py`
- **Enforcement:** Orchestrator runs all hooks between phases. Any exit(1) = full stop.

### 5. Hardcoded Data Routing
- **Rule:** Generator reads from `recommendations` table. Period. Not `audit_synthesis`.
- **Enforcement:** Table name is hardcoded in `tools/generate_implementation_guide.py`. No LLM decision.

### 6. Hash-Based Deduplication at Write Time
- **Rule:** Before INSERT into recommendations, compute hash of `(normalized_url + category + title)`
- **If hash exists:** Skip insert (or append as additional source to existing rec)
- **Enforcement:** Dedup function in shared DB utility, called by every tool that writes recs

### 7. Code-Enforced Rules (Not Memory Files)
- **Rule:** Operational rules go in tool code and input schemas, not MEMORY.md
- **Examples:**
  - Task ID prefixes (C-, A-, K-) enforced at INSERT time
  - Required fields (WHERE clause for link recs) enforced at INSERT time
  - URL normalization enforced at crawl time
- **Principle:** If the agent forgets a rule, the code catches it. Memory loss cannot corrupt data.

## Migration Summary

| Failure | Old (Agent-Driven) | New (Pipeline-Driven) |
|---|---|---|
| Orchestration | Manual, ad-hoc | Deterministic Python orchestrator |
| Data Integrity | Independent formats per tool | Centralized DB with strict URL normalization |
| Recommendations | Assumption-based | Evidence-first DB querying before generation |
| Quality Control | Fail-open, passive | Default-deny, pipeline-halting hooks |
| Data Routing | LLM decides which table | Hardcoded table queries in tool logic |
| Deduplication | None (read-time only) | Hash-based dedup at write time |
| Rule Enforcement | LLM memory/prompts | Strict tool input schemas |

## Build Order
1. `tools/run_audit.py` — orchestrator (cron job tonight, March 27 2AM)
2. Shared dedup utility — hash-based INSERT guard
3. Refactor each tool to evidence-first pattern
4. Small domain test runs (5-10 pages) to validate
5. 10 clean runs before scaling to full client audits
