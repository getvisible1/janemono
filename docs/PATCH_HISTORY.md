# Patch History

Generated from patch cabinet databases and sanitized for external review.
Entries explain the decision, reason, rejected alternatives, and approval context when recorded.

## Source: root

### Patch 293

**Decision:** Keep all implementation in plaudit sandbox and defer production port.

**Why This Way:** Matches explicit approval scope and protects production audit tooling while proving the curation/gate design on [REDACTED_NAME] 90050.

**Rejected Alternatives:** Rejected hand-patching final doc; rejected production tool changes; rejected rendering SEMrush zero rows; rejected treating raw SpyFu global overlap as final competitor set.

**Approval Context:** Telegram 7743: ?Go ? sandbox only? Production port is a separate approval.?

### Patch 292

**Decision:** Use status-aware no-op filtering and styling-aware DOCX size validation

**Why This Way:** These keep the gates strict for real fallback/minimal output and active no-op payloads while allowing intentionally scoped docs and superseded backlog rows.

**Rejected Alternatives:** Rejected disabling DOCX style gate; rejected deleting superseded sitemap rows solely to satisfy a status-blind hook.

**Approval Context:** Operational repair during [REDACTED_NAME] plaudit 90050 fix-up.

### Patch 291

**Decision:** Use documented unavailable fallback instead of accepting fake SEMrush rows

**Why This Way:** The gate should stay strict about real competitor evidence, but SEMrush zero/ebay output is not real evidence. SpyFu plus live SERP fallback gives usable competitor data while preserving transparency.

**Rejected Alternatives:** Rejected accepting ebay.com/zero SEMrush rows; rejected fully bypassing competitor gate; rejected copying SpyFu metrics into SEMrush rows.

**Approval Context:** Operational repair during [REDACTED_NAME] plaudit 90050 fix-up after user asked for progress.

### Patch 290

**Decision:** Patch sandbox source-layer generators and quarantine weaker rows

**Why This Way:** Fixes the source of contaminated/missing action rows before document generation instead of hiding issues in the renderer.

**Rejected Alternatives:** Do not bypass Casey/industry/confusion gates; do not render with contaminated rows.

**Approval Context:** [REDACTED_NAME] approved sandboxed plaudit copying/continuation and API key copy for required tools.

### Patch 289

**Decision:** Patch sandbox sitemap auditor only

**Why This Way:** Matches [REDACTED_NAME]'s sandboxing instruction for plaudit and prevents cross-domain sitemap evidence without touching production pipeline.

**Rejected Alternatives:** Do not accept the robots directive blindly; do not patch production until separately approved.

**Approval Context:** [REDACTED_NAME] previously approved sandboxed plaudit pipeline/tool copying and continuation.

### Patch 288

**Decision:** Do not bypass Skill Workshop apply failure with manual live skill edits.

**Why This Way:** Workspace rules require proposal lifecycle changes through skill_workshop; apply route is unavailable in this environment.

**Rejected Alternatives:** Rejected manually editing the live skill outside Skill Workshop because lifecycle changes must not be done through filesystem edits.

**Approval Context:** [REDACTED_NAME] approved baking in the rule, but the tool approval route is unavailable.

### Patch 288

**Decision:** Use the chosen developed-page reference screenshots as layout cues instead of generated placeholder graphics.

**Why This Way:** The Attic DOCX handoff is a template/reference workflow; developers need the real layout pattern, not invented mock art.

**Rejected Alternatives:** Rejected generated placeholder graphics as the default because they drift from the agreed reference-page workflow. They may be used only if [REDACTED_NAME] explicitly asks for mockups.

**Approval Context:** [REDACTED_NAME] correction on 2026-06-09 after v3 delivery.

### Patch 288

**Decision:** Prioritize clean DOCX mapping and visual relevance over maximum content volume for this v3.

**Why This Way:** [REDACTED_NAME] explicitly said content can be lower if needed, and the visible failures were caused by overfilled/mis-mapped DOCX sections and stale visuals.

**Rejected Alternatives:** Rejected preserving the original long draft unchanged because it reproduced list-style and visual carryover failures. Rejected using a Lobster CLI wrapper as the first fix because the missing piece was QA rules, not orchestration.

**Approval Context:** [REDACTED_NAME] requested the fix and asked whether Lobster CLI would help on 2026-06-09.

### Patch 287

**Decision:** Implement as a lightweight deterministic hook instead of importing a full external scoring framework.

**Why This Way:** The audit system already has source-of-truth data gates and many delivery hooks. A small hook adds the useful GEO/content-quality behavior without creating another opaque score or replacing existing validation.

**Rejected Alternatives:** Rejected wholesale import of external CORE-EEAT 80-item scoring because it would overlap existing hooks and increase false positives; rejected prompt-only guidance because Lobster needs an enforceable gate.

**Approval Context:** [REDACTED_NAME] explicitly asked to add it into the SEO audit and Lobster flow.

### Patch 286

**Decision:** continue without Google Ads fallback

**Why This Way:** GSC and AA are fresh source-of-truth data; Ads is enrichment only

**Rejected Alternatives:** Stopping would block the audit on unavailable optional credentials

**Approval Context:** [REDACTED_NAME] approved option 1

### Patch 285

**Decision:** Adapt selected GEO and quality-gate patterns instead of importing the full external skill set.

**Why This Way:** The Attic rewrite workflow already has source retention, template preservation, transcript-backed FAQs, and entity-first SEO rules. A targeted adaptation adds the useful citation/readiness behavior without replacing the existing workflow.

**Rejected Alternatives:** Rejected wholesale import of seo-geo-claude-skills because its generic workflows do not enforce Attic source retention, DOCX image preservation, transcript FAQ sourcing, or [REDACTED_NAME]-specific template rules.

**Approval Context:** [REDACTED_NAME] explicitly asked to add repo recommendations 1 and 2 to the skill.

### Patch 284

**Decision:** Bake CLI fallback into [REDACTED_NAME] handoff skill

**Why This Way:** The recurring failure is procedural, so the reusable [REDACTED_NAME] handoff skill is the right place to store the target-workspace and CLI fallback rule. The CLI remains Skill Workshop lifecycle, not a manual edit.

**Rejected Alternatives:** Rejected relying only on memory or chat history. Rejected direct manual live-skill edits. Rejected assuming [REDACTED_NAME] skill updates affect [REDACTED_NAME].

**Approval Context:** [REDACTED_NAME] explicitly requested the fix be used for future [REDACTED_NAME] skill updates.

### Patch 283

**Decision:** Use official Skill Workshop CLI fallback after dynamic apply route failed

**Why This Way:** OpenClaw docs state chat, CLI, and Gateway all call the same Skill Workshop service. The dynamic tool failed because plugin approval was unavailable, while the CLI lifecycle command applied the pending proposal cleanly without manual filesystem edits.

**Rejected Alternatives:** Rejected direct SKILL.md editing and proposal JSON editing. The CLI path preserved proposal scanning, status, rollback metadata, and Skill Workshop lifecycle semantics.

**Approval Context:** [REDACTED_NAME] explicitly said 'can we bake that in' after requesting the Problems We Fix section be built into the skill.

### Patch 283

**Decision:** Use full-replacement Skill Workshop proposal, pending application

**Why This Way:** Prior Patch Cabinet entry 274 showed addendum-style proposals can replace the full skill and wipe existing rules. A full replacement proposal preserves existing transcript, FAQ, retention, duplicate consolidation, and DOCX template requirements.

**Rejected Alternatives:** Rejected a short addendum-only proposal because Skill Workshop update proposals replace the entire live SKILL.md when applied. Rejected direct filesystem editing because durable skill proposals must go through Skill Workshop.

**Approval Context:** [REDACTED_NAME] requested the section be built into the skill; Skill Workshop lifecycle still requires explicit apply/approval before changing the live skill.

### Patch 282

**Decision:** relax sandbox gate only for proven zero internal-link candidates

**Why This Way:** Avoids artificial link recommendations while keeping real missing-action failures blocking

**Rejected Alternatives:** Force-generating internal links would create weak/artificial work

**Approval Context:** [REDACTED_NAME] approved option 1

### Patch 281

**Decision:** rerun DB-writing analysis serially

**Why This Way:** Avoids SQLite write contention and preserves completed technical SEO rows

**Rejected Alternatives:** Rebuilding the DB from scratch would waste verified fresh collection; ignoring failed tables would break downstream gates

**Approval Context:** [REDACTED_NAME] approved in Telegram

### Patch 280

**Decision:** wait for AA rankings then rerun GSC alone

**Why This Way:** Prevents repeated SQLite lock while preserving fresh data collection

**Rejected Alternatives:** Killing AA could lose live ranking progress; leaving partial GSC would be incomplete

**Approval Context:** [REDACTED_NAME] approved with ok

### Patch 279

**Decision:** patch sandbox GA4 copy only

**Why This Way:** Preserves production tool while keeping the fresh plaudit run isolated

**Rejected Alternatives:** Skipping GA4 would leave fresh collection incomplete

**Approval Context:** [REDACTED_NAME] approved option 1 in Telegram

### Patch 278

**Decision:** copy required pipeline code assets into plaudit

**Why This Way:** Keeps execution sandbox-local while honoring existing-tools-only constraint

**Rejected Alternatives:** Running production tools directly would reduce isolation; cloning old audit data was explicitly rejected

**Approval Context:** [REDACTED_NAME] approved in Telegram

### Patch 277

**Decision:** copy existing importer into sandbox

**Why This Way:** Keeps the fresh plaudit run sandbox-local while using the existing approved tool unchanged

**Rejected Alternatives:** Running the original importer from the main workspace against sandbox DB would work but blur the sandbox boundary

**Approval Context:** [REDACTED_NAME] approved option 1 in Telegram

### Patch 276

**Decision:** Use sandbox audit_id 90049 cloned from [REDACTED_NAME] audit 49 and deliver from plaudit/.

**Why This Way:** Keeps original audit 49 and production audit files untouched while producing a complete validation-passing plaudit.

**Rejected Alternatives:** Editing original audit 49 rows/artifacts or running the renderer against root data/rankings.db.

**Approval Context:** Direct user instruction to create the full audit in sandbox.

### Patch 275

**Decision:** Use plaudit/ sandbox copies for Wave 1 plaudit work.

**Why This Way:** Keeps original audit pipeline files and databases untouched while allowing implementation/testing.

**Rejected Alternatives:** Editing tools/ and hooks/ in place before sandboxing.

**Approval Context:** Direct user request in Telegram message 7600.

### Patch 274

**Decision:** Use a full replacement proposal for the live skill, not an addendum proposal.

**Why This Way:** Skill Workshop apply writes proposal content as the new SKILL.md. A full replacement preserves existing workflow and safely adds the Slack transcript rule.

**Rejected Alternatives:** Leaving the short applied skill in place; manually editing live SKILL.md outside Skill Workshop; keeping the duplicate older pending proposal.

**Approval Context:** [REDACTED_NAME] said “ok do it and let me know when i can test it” and then “Find the problem.”

### Patch 272

**Decision:** Mirror DB locally and propose skill update

**Why This Way:** The DB is small enough when gzipped, queries are faster locally, and Attic rewrite tasks should not depend on a live Mac A2A session for every FAQ search.

**Rejected Alternatives:** Per-task [REDACTED_NAME] A2A querying adds latency and can fail if Mac session is unavailable; hardcoded Mac path fails on Windows.

**Approval Context:** [REDACTED_NAME] asked to fix the database issue before regenerating the Attic humane rodent removal page.

### Patch 271

**Decision:** Make duplicate consolidation a required Attic skill step before DOCX mapping.

**Why This Way:** This catches repeated tone/section logic while preserving source-faithful rewrite and transcript FAQ rules.

**Rejected Alternatives:** Only patching the current sanitation page would not prevent the same failure on future Attic templates.

**Approval Context:** [REDACTED_NAME] explicitly requested the new optimization layer and rerun.

### Patch 270

**Decision:** Use the dedicated SQLite FTS database as the first FAQ-mining source in the Attic developer-template skill.

**Why This Way:** It is append-friendly, faster to query than the 5.25 MB CSV, and preserves the CSV as provenance while exposing sanitized searchable fields.

**Rejected Alternatives:** Manual raw CSV scanning only; relying only on the local sanitized markdown fallback; pasting raw call text into skill instructions.

**Approval Context:** [REDACTED_NAME] requested the DB after the canonical transcript file was found; [REDACTED_NAME] completed import and verification.

### Patch 269

**Decision:** Put canonical source paths directly in the skill.

**Why This Way:** The failure was discoverability, so the durable fix is a direct path and search order inside the workflow agents already read.

**Rejected Alternatives:** Leaving the path only in memory or a one-off sourcing note would not reliably trigger during future skill use.

**Approval Context:** [REDACTED_NAME] explicitly requested the connection be put in the skill.

### Patch 268

**Decision:** Make FAQ sourcing a blocking skill requirement rather than a suggestion

**Why This Way:** The observed failure mode was process-level, not a single draft issue; future DOCX handoffs need evidence of transcript/source search and unique service-specific FAQ selection.

**Rejected Alternatives:** Leaving FAQ guidance as generic SEO QA; allowing reused generic FAQs; inventing FAQs without a sourcing note.

**Approval Context:** [REDACTED_NAME] explicitly asked to bake this into the skill and always optimize these pages for SEO and natural writing.

### Patch 267

**Decision:** Source-layer hardening plus renderer source-order fix

**Why This Way:** Fixed the sources that recreated the confusion instead of hand-editing the generated markdown.

**Rejected Alternatives:** Only suppressing DB rows after render; hand-editing the doc; ignoring manual QA keyword overrides.

**Approval Context:** [REDACTED_NAME] explicitly requested regeneration and verification on 2026-06-04.

### Patch 266

**Decision:** Place sweep before suggestions and again before doc generation

**Why This Way:** The first gate stops dirty context before it becomes suggestions; the second gate catches generated source rows before rendering. Pre-delivery hook keeps the same rule active for historical/manual runs.

**Rejected Alternatives:** Only adding a final doc reviewer was rejected because it would catch problems after bad source rows already exist. Only extending industry-consistency was rejected because the issue class includes keyword, client, stale-row, and protected-module confusion too.

**Approval Context:** [REDACTED_NAME] asked to build it into Lobster somewhere before suggestion generation.

### Patch 265

**Decision:** Fix planner fallback, validator, and source data together

**Why This Way:** The bad output came from planner-generated semantic source rows and dirty briefs, while the existing hook lacked the vocabulary to catch it. Fixing only the rendered doc would leave the generator and DB dirty.

**Rejected Alternatives:** Do not hand-edit only the markdown/DOCX; do not leave stale planned rows renderable; do not rely on manual QA to catch pest/property language in future healthcare audits.

**Approval Context:** [REDACTED_NAME] explicitly flagged the pest/property language and asked whether it was cross-contaminated from another client/database row.

### Patch 264

**Decision:** Exclude protected copy before materialization and gate active source rows

**Why This Way:** The bad output came from source implementation_actions rows, so the fix must happen before rendering and be enforced by a hook.

**Rejected Alternatives:** Do not manually edit only the markdown/DOCX; do not merely change renderer wording; do not allow testimonial placements into backlog as actionable rows.

**Approval Context:** [REDACTED_NAME] explicitly said editing links inside a testimonial is never ok and asked how to fix the source problem.

### Patch 263

**Decision:** Make page body/content a source-layer scoring and trust signal instead of a manual QA note.

**Why This Way:** The primary keyword selector owns the decision before rendering and rewrites. Body validation belongs there so every downstream consumer inherits the corrected target.

**Rejected Alternatives:** Only adding a doc hook or manually overriding the [REDACTED_NAME] page would not prevent future AA/GSC-supported but content-mismatched targets.

**Approval Context:** [REDACTED_NAME] explicitly asked to improve the selector so page content helps make the decision.

### Patch 262

**Decision:** Fix the selector/source table and renderer contract, not a hand edit of the markdown.

**Why This Way:** The visible doc was wrong because consumers did not honor the selected source row and no hook compared the two. Source + contract fixes prevent recurrence.

**Rejected Alternatives:** Hand-editing Audit 49 v3 or only changing the final markdown would leave Lobster and future audits vulnerable to the same mistake.

**Approval Context:** [REDACTED_NAME] explicitly said he thinks it is a logic issue and wants to fix the source problem.

### Patch 260

**Decision:** Store specificity in Lobster implementation_actions source payloads, then render from those rows.

**Why This Way:** This keeps the requirement upstream and testable before document generation.

**Rejected Alternatives:** Renderer-only wording patches; generic worklist labels without exact fix payloads.

**Approval Context:** [REDACTED_NAME] explicitly requested the Shopify suggestions be made specific after reviewing the sample.

### Patch 259

**Decision:** Materialize template/component worklist as implementation_actions instead of only rendering a static list.

**Why This Way:** The action layer is Lobster source of truth. Persisting rows makes the worklist auditable, gateable, and reusable across renderers.

**Rejected Alternatives:** Rejected renderer-only patches and doc-only gates because they can pass after source data is still missing.

**Approval Context:** [REDACTED_NAME] explicitly requested that this be worked into Lobster, not just patched.

### Patch 258

**Decision:** Render a concrete worklist and make it a required delivery gate.

**Why This Way:** The failure was not missing evidence; it was missing implementation navigation. The section now starts with where to work before explaining what to fix.

**Rejected Alternatives:** Rejected another prose-only rewrite because it could still omit the actual Shopify surfaces. Rejected evidence dump because it makes developers sort raw audit data instead of executing a worklist.

**Approval Context:** [REDACTED_NAME] directly requested the section be redone and called out the missing template visibility.

### Patch 257

**Decision:** Move PageRank source-page ownership into Lobster materialization and add a DB payload gate.

**Why This Way:** The renderer can only display what the action layer gives it. The durable fix is to make the DB row itself implementation-ready and fail Lobster before doc generation when it is not.

**Rejected Alternatives:** Renderer-only wording patch; appendix-only source-page output; target-page support mode with later formatting cleanup.

**Approval Context:** [REDACTED_NAME] corrected the prior approach and asked for the Lobster/source fix directly.

### Patch 256

**Decision:** Enforce source-page edit ownership in renderer and hooks.

**Why This Way:** This fixes the root cause instead of editing one document. The same rule now applies to future audits and source-only PageRank sections.

**Rejected Alternatives:** Only changing V12 wording manually; leaving the hook blind to source-only sections; keeping ambiguous On this page language.

**Approval Context:** [REDACTED_NAME] explicitly corrected the rule in Telegram message 38690.

### Patch 255

**Decision:** Render a compact developer handoff first and hide raw Shopify evidence behind @[REDACTED_NAME] request prompts.

**Why This Way:** The developer needs a verified change list, not raw audit counts. Verification-first language prevents recommending Shopify changes that may depend on theme/app/admin access.

**Rejected Alternatives:** Keeping bucket counts and sample evidence rows in the main recommendation; hand-editing only the uploaded Google Doc without fixing the renderer.

**Approval Context:** [REDACTED_NAME] approved the direction in Telegram and asked for normal language plus full-list prompts.

### Patch 254

**Decision:** Separate title/meta/H1 future-state keys from generic text replacement keys

**Why This Way:** Title and H1 can legitimately share current text, but they are separate implementation surfaces and must not overwrite each other.

**Rejected Alternatives:** Manually patching V9 markdown; disabling future-state composition globally.

**Approval Context:** Validation found doc-payload-coverage failures after V9 generation.

### Patch 254

**Decision:** Group Shopify heading findings by theme component instead of URL row dump

**Why This Way:** A developer can fix one Liquid/snippet pattern across many URLs; 222 individual DEMOTE rows are technically true but not implementation-friendly.

**Rejected Alternatives:** Leaving the 222-row list as the primary recommendation; inventing per-page H3 rewrites for UI labels.

**Approval Context:** [REDACTED_NAME] asked for actionable Shopify suggestions after seeing the vague output.

### Patch 253

**Decision:** PageRank examples must render in the source URL section, not an appendix.

**Why This Way:** The implementer works URL by URL. A source-page edit hidden at the end is technically present but operationally missed, which is exactly the failure [REDACTED_NAME] caught.

**Rejected Alternatives:** Rejected allowing supplemental appendix blocks to satisfy the gate. Rejected moving source edits under target pages because that recreates the old directionality bug.

**Approval Context:** [REDACTED_NAME] explicitly corrected the PageRank rendering standard after seeing the appendix-only output.

### Patch 252

**Decision:** Gate rendered Section 7 decisions, not just DB row existence.

**Why This Way:** The failure mode was a delivered/rendered doc problem: heading inventory existed, but decisions were missing or wrong. The hook must inspect the output the client/team would receive.

**Rejected Alternatives:** Rejected a DB-only h3/h4 action count gate because lower-heading decisions can be demote/suppress/keep guidance, not only rewrite action rows; rejected a count-only gate because it would incentivize fake H4-H6 recs.

**Approval Context:** [REDACTED_NAME] explicitly asked for hooks for both issues after calling out missing PageRank examples and H2-H6 recommendations.

### Patch 251

**Decision:** Gate by DB action ID instead of counting rendered rows.

**Why This Way:** A rendered row count can hide missing source-page examples or duplicate one example across multiple actions. DB-ID matching proves each source-of-truth action is visible and implementable.

**Rejected Alternatives:** Rejected relying only on section10-actionability, section10-interlink-coverage, or checklist task counts because those already missed the Good Boy Bob failure mode.

**Approval Context:** [REDACTED_NAME] explicitly requested a tight gate after identifying missing PageRank content suggestions.

### Patch 250

**Decision:** Use DEMOTE actions for Shopify/template lower headings instead of fake topical rewrites.

**Why This Way:** Template UI labels should not be rewritten into invented page sections. The correct implementation is to convert them to styled non-heading UI text or remove hidden/modal heading markup.

**Rejected Alternatives:** Rejected generating H3/H4 topical replacements for every product-card label because that would create fake content recommendations and break modify-existing-first discipline.

**Approval Context:** [REDACTED_NAME] had already approved source-level audit fixes and explicitly corrected the H2-H6 recommendation miss.

### Patch 249

**Decision:** Render only DB-backed missing-source PageRank actions in a supplemental appendix.

**Why This Way:** This preserves Section 10 source/target directionality while preventing source-page actions outside the main doc set from disappearing.

**Rejected Alternatives:** Rejected re-enabling heuristic supplemental recommendations because that recreated non-DB-backed source-page suggestions and inflated the implementation count.

**Approval Context:** [REDACTED_NAME] had already approved fixing audit source and baking behavior into Lobster/current audit path; this was a bug fix from his review.

### Patch 248

**Decision:** Patch framework renderer and regenerate V5 rather than manually editing the doc.

**Why This Way:** The bug was source-level rendering logic, so fixing the renderer preserves Lobster/future-audit behavior and avoids a one-off document cleanup.

**Rejected Alternatives:** Manual Google Doc edits; rerunning h2 generation unnecessarily; treating H3 as missing data when no h3_rewrite rows exist.

**Approval Context:** [REDACTED_NAME] explicitly asked why no H2/H3 header suggestions appeared after the prior V4 upload.

### Patch 247

**Decision:** Fix hook blockers in source DB and regenerate V4 rather than hand-editing the doc.

**Why This Way:** Keeps DB as source of truth and lets the renderer produce a reproducible final doc.

**Rejected Alternatives:** Manual DOCX edits; ignoring warnings; shipping V3 with failures.

**Approval Context:** [REDACTED_NAME] approved generation if the future-state source/test path worked.

### Patch 246

**Decision:** Use deterministic source-level composer plus hook/Lobster gate and renderer adapters.

**Why This Way:** It keeps generation deterministic, testable, and reusable across both legacy and framework rendering paths.

**Rejected Alternatives:** One-off Audit 50 row cleanup; prompt-only future-state instruction; post-render manual review only.

**Approval Context:** [REDACTED_NAME] explicitly approved source patching and Lobster baking before generation.

### Patch 245

**Decision:** Treat zero redirect_chains as valid for redirect analyzer

**Why This Way:** Zero redirect chains is a legitimate clean result and should not force junk client data into DB.

**Rejected Alternatives:** Keeping foreign Shopify auth redirect; adding fake same-domain redirect row; bypassing client validation.

**Approval Context:** [REDACTED_NAME] asked to keep Phase 2 going; this was gate cleanup, not doc generation.

### Patch 244

**Decision:** Use targeted data gap fill after broad rewrite run stalled

**Why This Way:** The remaining gaps were one element per page and all grounded in crawl/page data; this avoided rerunning all pages and SQLite/API churn.

**Rejected Alternatives:** Leaving slow broad run alive; using legal-only content_rewriter.py on ecommerce content; generating docs before gates passed.

**Approval Context:** [REDACTED_NAME] said keep going; standing rule remains stop before implementation-doc generation.

### Patch 242

**Decision:** Use production mappings and DB registry instead of one-off research script

**Why This Way:** Lobster Phase 1 tools require normal client key/campaign mappings.

**Rejected Alternatives:** Continuing research-mode only would leave Phase 1 incomplete; hard-coding in validation hook was avoided by using DB registry.

**Approval Context:** [REDACTED_NAME] requested restart/fill Phase 1.

### Patch 241

**Decision:** Classify inside the workbook builder instead of manually editing one sheet.

**Why This Way:** Durable automation applies the rule to future GSC indexing exports and reduces repeated manual cleanup.

**Rejected Alternatives:** Manual spreadsheet-only update would fix one workbook but not future exports; submitting directly to SpeedyIndex was rejected because the workflow requires preview/approval before actual submission.

**Approval Context:** [REDACTED_NAME] explicitly requested the classification and suggestion behavior in Telegram.

### Patch 240

**Decision:** Use labeled reference screenshots as reusable developer visual cues when exact service images are unavailable.

**Why This Way:** Developers need page-layout references to place content correctly; screenshots from a developed related page communicate rhythm, modules, and spacing better than note-only placeholders.

**Rejected Alternatives:** Rejected note-only placeholders because they remove needed visual guidance; rejected pretending mismatched images are final assets because that causes semantic confusion.

**Approval Context:** [REDACTED_NAME] explicitly requested saving this approach to the skill and reusing the images for other pages.

### Patch 239

**Decision:** Add a DB-backed OBJ-1 objective-fit layer rather than only adding Good Boy Bob notes.

**Why This Way:** Objectives need to drive checks, recommendations, and rendering across Lobster audits.

**Rejected Alternatives:** Manual per-client notes only; burying objectives in client context; adding Good Boy Bob-specific template text.

**Approval Context:** [REDACTED_NAME] said yes build the scope, build the database, and change the implementation template conditionally.

### Patch 237

**Decision:** Add a blocking intake packet before live data pulls instead of relying only on client_context_gate.

**Why This Way:** The packet gives [REDACTED_NAME] a clean questionnaire/output artifact and prevents GSC/GA4 pulls before core audit assumptions are confirmed.

**Rejected Alternatives:** Rejected only adding documentation because Lobster needed an executable gate; rejected replacing client_context_gate because it still validates context after access checks.

**Approval Context:** [REDACTED_NAME] explicitly said: ok bake that in for every audit.

### Patch 236

**Decision:** Use dedicated Shopify evidence tables with campaign_id on every table.

**Why This Way:** The new Shopify module needs raw evidence, run state, and doc/backlog routing that can be queried and validated before rendering.

**Rejected Alternatives:** Rejected squeezing all module output into recommendations/implementation_actions JSON because it would be hard to validate and easy to contaminate across clients.

**Approval Context:** [REDACTED_NAME] explicitly said "ok so build it" after reviewing the missing database-field gap.

### Patch 235

**Decision:** Make Shopify/ecommerce scope a mandatory Phase 0 Lobster argument and branch document generation by that answer.

**Why This Way:** This keeps the normal audit flow intact while making Shopify activation explicit, auditable, and hard to forget before crawl/doc generation.

**Rejected Alternatives:** Rejected relying only on renderer auto-detection because [REDACTED_NAME] wants to be asked. Rejected always-on Shopify output because it would contaminate non-ecommerce audits.

**Approval Context:** [REDACTED_NAME]: "i want to run a regular audit, and when you ask me if there is shopify, that is when this audit kicks in this needs to be baked in".

### Patch 234

**Decision:** Add a conditional SHOP-1 site-wide output section rather than adding Shopify fields to every page section.

**Why This Way:** Shopify findings cut across product templates, collection opportunities, metafields, indexation, and AI visibility, so one conditional site-wide add-on keeps ecommerce logic isolated and prevents leakage into normal audit docs.

**Rejected Alternatives:** Rejected always-on template sections because [REDACTED_NAME] explicitly said not every order. Rejected per-page-only output because collection/metafield/template findings are often site-wide or backlog-routed.

**Approval Context:** [REDACTED_NAME] approved: "Ok let?s do it" and added that template output should incorporate the changes only for Shopify audits.

### Patch 233

**Decision:** Implement metafield audit as a skill/process spec before code.

**Why This Way:** The first full Shopify audit needs the review and output rules immediately; a deterministic exporter/parser can follow after real audit data proves the shape.

**Rejected Alternatives:** Leaving the existing short note; building a production Shopify Admin/metafield integration before testing; treating metafields as hidden admin cleanup only.

**Approval Context:** [REDACTED_NAME] approved building the remaining core Shopify module before audit execution.

### Patch 232

**Decision:** Implement as skill/process spec before code.

**Why This Way:** The audit needs deterministic review and output rules immediately; a DB-backed script should wait until the first full Shopify audit proves the data shape and edge cases.

**Rejected Alternatives:** Building a production script immediately; leaving collection opportunities as ad hoc analyst judgment; adding only a short bullet list.

**Approval Context:** [REDACTED_NAME] asked to build module 1 before running the full Shopify audit.

### Patch 231

**Decision:** Make AI/GEO Golden Prompts a core Shopify audit layer while keeping advanced AI commerce readiness separate.

**Why This Way:** Core prompt monitoring identifies source, citation, competitor, and owned-page gaps that affect modern buyer discovery. Advanced protocol/readiness checks remain separate to avoid mixing settled audit work with emerging concepts.

**Rejected Alternatives:** Leaving AI/GEO prompt checks as optional monitoring only; folding UCP/C2PA/generative UI into core checks.

**Approval Context:** [REDACTED_NAME] said all clients now care about core AI and accepted the live output as good.

### Patch 230

**Decision:** Keep as a skill/process spec first, not a production sampling script.

**Why This Way:** The sampling rules need to guide the first real Shopify audit before deciding whether DB-backed automation is warranted.

**Rejected Alternatives:** Building a full automated sampler immediately or leaving sampling as chat-only guidance.

**Approval Context:** [REDACTED_NAME] said OK, let us save that skill.

### Patch 229

**Decision:** Keep as skill/process spec first, not a production DB-writing script.

**Why This Way:** The detector needs to be validated during the first real Shopify audit before adding schema/tooling overhead.

**Rejected Alternatives:** Building a full DB-backed detector immediately.

**Approval Context:** [REDACTED_NAME] said to save it as a skill.

### Patch 228

**Decision:** Add advanced AI commerce concepts as guarded readiness checks inside the Shopify skill.

**Why This Way:** The concepts are relevant to Shopify ecommerce AI-search/GEO audits but several are emerging or speculative, so the skill needs caveats and evidence requirements.

**Rejected Alternatives:** Treating C2PA/UCP/generative UI/sentiment indices as mandatory SEO requirements; leaving advanced AI-commerce ideas only in chat; adding them to core Lobster for all audits.

**Approval Context:** [REDACTED_NAME] directly requested adding the supplied material after the Shopify opportunity-layer update.

### Patch 227

**Decision:** Add a competitive opportunity layer inside the Shopify skill instead of creating a separate Ahrefs-only skill.

**Why This Way:** The video additions are Shopify audit prioritization rules and belong with the Shopify ecommerce module that is loaded conditionally with Lobster.

**Rejected Alternatives:** Leaving opportunity sizing only in chat notes; adding generic revenue-gap language to core Lobster; making a separate video-specific workflow.

**Approval Context:** [REDACTED_NAME] said "ok do that" after reviewing the proposed additions.

### Patch 226

**Decision:** Keep Shopify ecommerce audit guidance in a dedicated conditional skill instead of changing the core Lobster framework.

**Why This Way:** Shopify has platform-specific crawl, schema, metafield, app/theme, product, and collection considerations that should apply only when Shopify ecommerce is confirmed.

**Rejected Alternatives:** Baking Shopify checks into every Lobster audit; keeping notes only in memory; creating a generic ecommerce checklist without Shopify implementation constraints.

**Approval Context:** [REDACTED_NAME] asked to save the Shopify guidance as a skill and approved creation with go.

### Patch 225

**Decision:** Use existing audit redesign DOCX helper functions

**Why This Way:** Matches the new template proof [REDACTED_NAME] referenced and avoids inventing a new visual style.

**Rejected Alternatives:** Plain markdown export; generic DOCX without cards/metrics.

**Approval Context:** Requested directly by [REDACTED_NAME] in Telegram.

### Patch 224

**Decision:** Make benefit/trust proof bullets mandatory in the top checkmark section for Attic template outputs.

**Why This Way:** This makes the reusable workflow match [REDACTED_NAME]?s requested system-wide template behavior and improves conversion relevance.

**Rejected Alternatives:** Leaving service/process bullets in that section; making it optional per page.

**Approval Context:** Direct [REDACTED_NAME] instruction in Telegram direct chat.

### Patch 223

**Decision:** Aggregate sitemap evidence in crawler instead of relying on a separate post-crawl note

**Why This Way:** The crawler is the source of crawl scope and delivery evidence, so sitemap coverage must be fixed before downstream audit rendering.

**Rejected Alternatives:** Leaving only a rewritten audit note would describe the problem but would not prevent another incomplete crawl.

**Approval Context:** Direct follow-up from [REDACTED_NAME] to fix and rerun/gate sitemap handling.

### Patch 222

**Decision:** Add condensed sitewide pages before the one-page packet instead of expanding every raw row.

**Why This Way:** This gives the full audit picture while preserving the redesigned scan-friendly format; full row dumps remain available from [REDACTED_NAME]/source tables.

**Rejected Alternatives:** Pasting every sitewide row into the mockup would recreate the wall-of-text audit and defeat the redesign test.

**Approval Context:** [REDACTED_NAME] asked for as much as possible but supported short [REDACTED_NAME]-detail handling earlier in the thread.

### Patch 221

**Decision:** Use native DOCX tables/callouts for the proof while keeping HTML as visual standard.

**Why This Way:** Native Word tables are the realistic path for implementation docs; the coverage map prevents losing regular audit sections during compression.

**Rejected Alternatives:** Direct HTML-to-DOCX conversion was avoided for the proof because it would not test the native Word renderer constraints we need to solve.

**Approval Context:** [REDACTED_NAME] said yes after the proposed rebuild/coverage-map direction.

### Patch 220

**Decision:** Build a static one-page proof before generator integration.

**Why This Way:** This tests the information architecture and exposes QA needs without risking the production audit renderer.

**Rejected Alternatives:** Rejected wiring into generate_implementation_guide.py immediately because the mapping rules and QA states need review first.

**Approval Context:** [REDACTED_NAME] liked v1 and asked to try one page.

### Patch 219

**Decision:** Fix source DB/tool behavior and regenerate instead of hand-editing rendered deliverables.

**Why This Way:** Keeps audit pipeline reproducible and preserves hook guarantees across MD/DOCX outputs.

**Rejected Alternatives:** Manual final-MD patching; weakening hooks; ignoring stale DB rows.

**Approval Context:** [REDACTED_NAME] asked to fix Audit 49; delivery blocked until hooks pass.

### Patch 218

**Decision:** Normalize hook matching

**Why This Way:** Matches existing service-page-coverage behavior and fixes false negatives without duplicating entity rows.

**Rejected Alternatives:** Duplicate page_entities rows with slash variants; ignore entity coverage.

**Approval Context:** [REDACTED_NAME] asked all hooks pass.

### Patch 217

**Decision:** Patch extractor instead of manually inserting ABCD row

**Why This Way:** body_text is a crawler-standard visible text field; scorer should support it globally.

**Rejected Alternatives:** Manual one-off ABCD insert; reclassifying page; excluding gallery page.

**Approval Context:** [REDACTED_NAME] asked for clean hooks without redo.

### Patch 216

**Decision:** Manual data cleanup instead of rerunning legal-only content_rewriter

**Why This Way:** content_rewriter.py is legal-focused and had already been avoided for this medical/cosmetic gynecology audit; manual QA allowed exact page-specific fixes.

**Rejected Alternatives:** Rerun legal content_rewriter; accept hook-only fixes without manual inspection.

**Approval Context:** [REDACTED_NAME] asked for all hooks to pass and detailed final check.

### Patch 215

**Decision:** Patch validation field semantics

**Why This Way:** Competitor URL lists are evidence, not client-owned URLs; deleting evidence would reduce audit quality.

**Rejected Alternatives:** Deleting competitor URLs from entity_gaps; suppressing client validation entirely.

**Approval Context:** [REDACTED_NAME] asked to fix all hooks and produce one good audit.

### Patch 214

**Decision:** Patch scorer taxonomy rather than reclassify pages

**Why This Way:** service_page is the correct audit classification and other hooks already recognize it.

**Rejected Alternatives:** Changing page_classifications to service would hide the taxonomy mismatch and conflict with the Audit 49 scoped-money-page decision.

**Approval Context:** [REDACTED_NAME] asked to fix all hooks and produce one good audit.

### Patch 213

**Decision:** Create page-level entity enrichment actions, not one action per raw entity

**Why This Way:** The audit doc needs implementation guidance, not raw entity rows. Grouping entities by page keeps recommendations usable and avoids stuffing.

**Rejected Alternatives:** Rejected dumping raw entity_gaps into the doc; rejected preserving competitor-local place entities; rejected keeping wrong-service terms like PicoWay/labiaplasty on laser vaginal rejuvenation.

**Approval Context:** [REDACTED_NAME] said “Ok go for it” after the controlled [REDACTED_NAME] pipeline handoff succeeded.

### Patch 212

**Decision:** Only medium/high competitor_page_matches should feed entity gaps

**Why This Way:** Low-confidence rows remain reviewable but should not become content recommendations. This preserves suggestion-layer discipline.

**Rejected Alternatives:** Rejected feeding low confidence rows into entity gaps; rejected broad all-page rerun for [REDACTED_NAME].

**Approval Context:** [REDACTED_NAME] asked to use [REDACTED_NAME] as the real controlled pipeline test to complete the audit.

### Patch 211

**Decision:** Use raw geo tokenization separate from service-token filtering

**Why This Way:** Geo names can overlap common/SEO stopword lists; service matching still needs stopword removal, but geo detection does not.

**Rejected Alternatives:** Rejected removing California from stopwords globally because that could pollute service terms.

**Approval Context:** [REDACTED_NAME] requested another dry-run test with [REDACTED_NAME]; issue found during validation.

### Patch 210

**Decision:** Keep fallback matches conservative and suggestion-grade

**Why This Way:** Known competitor matches remain stronger; fallback search is useful only when the same service is visible in URL/title/H1 and the page is not a directory.

**Rejected Alternatives:** Rejected treating body/entity overlap alone as sufficient; rejected allowing directory/listing pages as reference competitors.

**Approval Context:** [REDACTED_NAME] requested tighter behavior plus [REDACTED_NAME] and Attic validation.

### Patch 209

**Decision:** Require primary service token for fallback matches

**Why This Way:** Prevents same-category but wrong-service pages from being treated as useful entity comparison inputs.

**Rejected Alternatives:** Rejected allowing body/entity overlap alone to create medium-confidence matches.

**Approval Context:** Refinement during [REDACTED_NAME]-requested [REDACTED_NAME] example output test.

### Patch 208

**Decision:** Use known-competitor service-page matches first, then Brave fallback only when no match exists.

**Why This Way:** Keeps competitor context useful but conservative, avoids treating weak/noisy competitor data as a ranking signal, and avoids storing full competitor crawls.

**Rejected Alternatives:** Rejected storing full competitor crawls permanently; rejected using fallback results as high-confidence ranking evidence; rejected directory/wiki/forum results.

**Approval Context:** [REDACTED_NAME] explicitly approved build/test after discussing service-only and suggestion-grade behavior.

### Patch 207

**Decision:** Build compatibility layer around entity_analyzer v4 rather than resurrect old competitive function

**Why This Way:** V4 is the current analyzer source of truth; a thin comparison layer preserves the legacy entity_gaps table contract without forking old code.

**Rejected Alternatives:** Leaving stub in place; manually inserting placeholder gaps; rebuilding the full entity analyzer.

**Approval Context:** [REDACTED_NAME] approved fixing the script and pulling density on 2026-05-14.

### Patch 206

**Decision:** Strengthen existing competitor-data-required hook rather than creating a separate hook.

**Why This Way:** The existing Lobster Phase 2 competitor gate is already wired into the pipeline, so strengthening it protects future runs without adding another command that could be forgotten.

**Rejected Alternatives:** A separate SERP-only hook was rejected because SEMrush/SpyFu placeholder failures were part of the same failure mode: row presence without real usable competitor data.

**Approval Context:** [REDACTED_NAME] explicitly requested a future hook after the [REDACTED_NAME] Audit 49 competitor/SERP rerun.

### Patch 205

**Decision:** Update template and Lobster with the same contract

**Why This Way:** Renderer behavior must be matched by template/process contract so future regenerations do not drift.

**Rejected Alternatives:** Only change Python renderer.

**Approval Context:** User explicitly asked if template needed updating.

### Patch 205

**Decision:** Use page-level group actions before individual child rows

**Why This Way:** Semantic child clusters under demoted H2s should not create dozens of repeated implementation tasks.

**Rejected Alternatives:** Render GROUP_WITH_TEMPLATE_BLOCK_REVIEW on every child heading.

**Approval Context:** [REDACTED_NAME] smoke test confirms group rows are summarized as PAGE ACTION.

### Patch 205

**Decision:** Run H3-H6 after H2 V5.3

**Why This Way:** Lower headings need the future-state parent map; current H2s can be template/CTA/proof pollution.

**Rejected Alternatives:** Evaluate H3-H6 directly under current parent headings.

**Approval Context:** [REDACTED_NAME] approved production bake after sandbox tests.

### Patch 204

**Decision:** Keep REMOVE_HEADER_TAG for true template/CTA labels

**Why This Way:** Template and CTA labels should still stop counting as semantic headings.

**Rejected Alternatives:** Treat every non-editorial label as KEEP_AS_CARD_TEXT.

**Approval Context:** Preserves H2 V5.3 demotion behavior and CTA cleanup.

### Patch 204

**Decision:** Use KEEP_AS_CARD_TEXT for module labels

**Why This Way:** Card/list/module labels are implementation structure, not editorial heading rewrite opportunities.

**Rejected Alternatives:** Continue generating REWRITE tasks for labels like Areas We Serve / From Our Video Library.

**Approval Context:** [REDACTED_NAME] asked to tighten noisy Attic rewrite flags.

### Patch 203

**Decision:** Still demote true template/global H2s

**Why This Way:** CTA/proof/global blocks can have real child cards beneath them; parent H2 should be demoted while child items are preserved/reassigned as a group.

**Rejected Alternatives:** Keeping template H2s just because they have children.

**Approval Context:** Attic and Unlock tests showed template H2s often wrap valid cards.

### Patch 203

**Decision:** Protect H2s with strong semantic children

**Why This Way:** If an H2 looks generic but has 2+ strong semantic H3 children, it is usually a weak parent label, not a section to delete.

**Rejected Alternatives:** Blind demotion of parent H2 and all children.

**Approval Context:** [REDACTED_NAME] asked for child heading guard.

### Patch 202

**Decision:** Evaluate H3-H6 against V5.3 future-state H2 map

**Why This Way:** Current H2 parents include template/proof/CTA blocks like Wall of Love and Request A Consultation, which create false lower-heading judgments.

**Rejected Alternatives:** Judging H3-H6 directly against current H2s, or rewriting every orphan H3 individually.

**Approval Context:** [REDACTED_NAME] asked how to deal with suggested H1/H2 vs current headings, then approved sandbox test.

### Patch 201

**Decision:** Do not add a separate Lobster H2 command; route through existing production scripts

**Why This Way:** Lobster already runs h1_h2_rewriter.py and generate_implementation_guide.py. The final renderer is the safer enforcement point because it can suppress/demote old rows even if legacy content_rewrites exist.

**Rejected Alternatives:** Duplicating V5.3 as a separate Lobster step or bypassing the renderer.

**Approval Context:** [REDACTED_NAME] asked for verification that it is part of Lobster and replaces old H2 behavior.

### Patch 200

**Decision:** Keep blog/resource pages conservative

**Why This Way:** Prevents false positives on short, numbered, conversational article H2s.

**Rejected Alternatives:** Demote article H2s based on generic wording alone.

**Approval Context:** Observed targeted helper scan on [REDACTED_NAME] article URLs before tightening.

### Patch 200

**Decision:** Use demotion action for repeated template/styling H2 misuse

**Why This Way:** Matches V5.3 decision that generic CTA/proof/nav headings should often become H5/styled text/non-heading rather than fake SEO H2s.

**Rejected Alternatives:** Blindly rewrite Call Us/Request Consultation style H2s into topical sections.

**Approval Context:** V5.3 sandbox decision summary.

### Patch 200

**Decision:** Integrate V5.3 in renderer plus rewrite prompt, not broad pipeline rewrite

**Why This Way:** Small production-safe change: generator is the final delivery gate; prompt update improves upstream rows without requiring schema changes.

**Rejected Alternatives:** Large normalized-action schema/router rebuild deferred; no hook changes yet.

**Approval Context:** [REDACTED_NAME] approved baking in V5.3 after sandbox readiness.

### Patch 196

**Decision:** Keep V4 as sandbox-only until [REDACTED_NAME] reviews examples.

**Why This Way:** Fallback rules need review before production renderer/hook integration.

**Rejected Alternatives:** Direct production integration; updating implementation_actions; generating docs.

**Approval Context:** [REDACTED_NAME] explicitly asked to test in sandbox and on other clients.

### Patch 195

**Decision:** Calibrate sandbox scoring rather than production renderer.

**Why This Way:** We need lower-noise examples before production integration.

**Rejected Alternatives:** Bake V2 directly into renderer/hooks; ignore low-score false positives.

**Approval Context:** [REDACTED_NAME] said go ahead after asking what the V2 result meant.

### Patch 194

**Decision:** Keep as sandbox review harness before production integration.

**Why This Way:** The H2 method needs human review on real examples before renderer/hooks/DB changes.

**Rejected Alternatives:** Direct production integration; doc regeneration; writing implementation_actions.

**Approval Context:** [REDACTED_NAME] approved sandbox build/test after reviewing method.

### Patch 193

**Decision:** Sandbox first; do not touch production renderer/hooks yet.

**Why This Way:** [REDACTED_NAME] previously wanted review before production integration, and H2 rules need example inspection.

**Rejected Alternatives:** Direct production renderer change; regenerating final doc immediately; DB writes to implementation_actions.

**Approval Context:** [REDACTED_NAME] replied OK after sandbox-first implementation plan.

### Patch 192

**Decision:** Keep Bartholin current H1

**Why This Way:** The current H1 is already cleaner than a cosmetic reorder produced by V4, so no implementation task should be rendered.

**Rejected Alternatives:** Render same-length punctuation/location-order rewrite.

**Approval Context:** Observed in [REDACTED_NAME] Audit 48 suppressed-case review.

### Patch 192

**Decision:** Repair only proven suppressed cases

**Why This Way:** The failures split cleanly into gate-normalization issues and narrow candidate guardrails. This avoids weakening the quality gate globally.

**Rejected Alternatives:** Disable the quality gate; loosen all dropped GSC terms; touch H2 logic.

**Approval Context:** [REDACTED_NAME] approved the focused attempt.

### Patch 191

**Decision:** Keep H1 quality gate after V4 generation

**Why This Way:** The gate is still valuable for suppressing unsafe rewrites and preserves previous safety behavior.

**Rejected Alternatives:** Bypassing existing gate or replacing it during this pass.

**Approval Context:** Preserve current H1 quality gate behavior unless intentionally changed.

### Patch 191

**Decision:** Use page classifier as H1 decision-maker

**Why This Way:** Page type must control H1 branch behavior; site-level/client-level signals are context only.

**Rejected Alternatives:** Letting entity analysis or keyword map choose the H1 directly; changing H2s in the same pass.

**Approval Context:** User approved starting the H1/V4 process; prior discussion selected page classifier over site classifier.

### Patch 190

**Decision:** Align hooks to current renderer contract instead of reverting correct renderer fixes

**Why This Way:** Preserves source-page implementation grouping and H1 safety suppression while keeping hooks meaningful.

**Rejected Alternatives:** Re-add target-page inbound blocks; count quality-gate suppressions as missing payload; ignore hook failures.

**Approval Context:** [REDACTED_NAME] asked to finish the H1 gate verification cleanly.

### Patch 189

**Decision:** Suppress unsafe H1 rewrites at render time

**Why This Way:** Matches H2-H6 gate behavior and prevents implementers from applying keyword-loss/body-mismatch H1 rewrites.

**Rejected Alternatives:** Let unsafe H1 rows render and rely only on after-the-fact hooks; mutate source DB rows during render.

**Approval Context:** User asked to finish the H1 quality-gate repair.

### Patch 187

**Decision:** Render verified_live rows inside the doc as completion evidence

**Why This Way:** Keeps audit history visible while preventing duplicated implementation tasks.

**Rejected Alternatives:** Dropping verified_live rows entirely would hide completed work; converting recommendation statuses would mutate unrelated tracking data.

**Approval Context:** User requested fix before regeneration.

### Patch 186

**Decision:** Merge at render time for opening-targeted support items while preserving DB source IDs.

**Why This Way:** The renderer has both the opening replacement and support item context, so it can produce one cumulative implementable paragraph without rewriting source rows destructively.

**Rejected Alternatives:** Leaving a separate support ADD creates ambiguity; changing only the one DB row would not prevent the same pattern on future pages.

**Approval Context:** Bug fix from [REDACTED_NAME] audit QA; audit-related patch logged per Patch Cabinet rule.

### Patch 185

**Decision:** Block bad SpyFu data at validation gates rather than letting renderer display zeros.

**Why This Way:** Row count is not data quality. The source_url and metric values are available in DB, so gates can distinguish real SpyFu pulls from placeholders before doc generation/delivery.

**Rejected Alternatives:** Renderer-only fixes would hide the symptom but still let incomplete data pass pipeline verification.

**Approval Context:** Bug fix from [REDACTED_NAME] report; audit-related patch logged per Patch Cabinet rule.

### Patch 184

**Decision:** Patch crawler parser rather than adding a checker-only regex fallback.

**Why This Way:** The crawl output is the source of truth for hooks and audit rendering; fixing parser state prevents hidden descendant text from polluting visible heading analysis and gives downstream tools structured ancestor evidence.

**Rejected Alternatives:** Regexing rendered docs or old crawl heading text would be brittle and would not distinguish visible text from sr-only descendants.

**Approval Context:** Bug fix from [REDACTED_NAME] report; audit-related patch logged per Patch Cabinet rule.

### Patch 183

**Decision:** Place location model after crawl import/URL normalization and before keyword mapping/rewrite stages.

**Why This Way:** The model needs crawl_pages evidence, but it must exist before keyword/semantic/action tools start making geography-sensitive decisions.

**Rejected Alternatives:** Rejected Phase 0 before crawl because page evidence would be unavailable; rejected waiting until render/planner because bad location assumptions could already be materialized.

**Approval Context:** [REDACTED_NAME] approved implementation after Attic homepage failure.

### Patch 182

**Decision:** Add a DB-backed Phase 0 location model and make rewrite planner consume it before doc-ready rendering.

**Why This Way:** Location ownership is structural audit context. It must be established once and reused by keyword mapping, semantic rewriting, and internal-link planning.

**Rejected Alternatives:** Rejected a one-off Attic homepage patch; rejected relying on --locations; rejected renderer-only cleanup because bad copy should not reach rendering.

**Approval Context:** [REDACTED_NAME] explicitly approved building this and moving forward to bake the rewrite system in.

### Patch 181

**Decision:** Patch only the exposed domain-generalization bug; do not alter the rewrite/link engine or write implementation_actions.

**Why This Way:** Preserves the planner gate scope while making the existing composer/enricher safe enough for second-client sanity checks.

**Rejected Alternatives:** Rejected a client-specific Attic profile as overfitting; rejected changing planner statuses because the gate behavior already passed.

**Approval Context:** [REDACTED_NAME] approved running Attic test; scope allowed fixing real bugs exposed during testing.

### Patch 179

**Decision:** Add a standalone dry-run composer with optional implementation_actions writer rather than directly replacing existing generators yet.

**Why This Way:** This lets us validate rewrite quality and context use before wiring it as the default source-layer materializer, reducing risk to current audit generation.

**Rejected Alternatives:** Blindly editing renderer output; one-off [REDACTED_NAME] copy patches; sending rewrite rows straight to delivery without dry-run review.

**Approval Context:** [REDACTED_NAME] explicitly instructed to build the next piece with semantic triples, anti-slop, content style, headers, and SEO skill rules.

### Patch 178

**Decision:** Put component-scope validation before rendering and in pre-delivery hooks.

**Why This Way:** The bug originates in source-layer action generation/materialization; renderer-only cleanup would hide bad data instead of preventing it.

**Rejected Alternatives:** [REDACTED_NAME]-only text patch; report-only cleanup; accepting opening rewrites without confirmed component context.

**Approval Context:** [REDACTED_NAME] explicitly approved building/testing the core reusable rewrite skill/gate before regenerating the report.

### Patch 177

**Decision:** Mirror reference document sections while preserving batch-report usefulness

**Why This Way:** The shared doc is a single-page editorial brief; [REDACTED_NAME] needs batch output, so the generator now applies the same section logic across prioritized pages instead of pretending every page has a bespoke human review.

**Rejected Alternatives:** Only changing surface formatting; reducing report to one page and losing batch findings.

**Approval Context:** [REDACTED_NAME] asked to do more after asking whether the output was compared to the reference doc.

### Patch 177

**Decision:** Use deterministic topic profiles for common [REDACTED_NAME] pages

**Why This Way:** Improves copy specificity without introducing unverified LLM generation into the audit renderer.

**Rejected Alternatives:** Leaving generic reusable sentences; using live LLM calls during report generation without QA controls.

**Approval Context:** [REDACTED_NAME] requested one more pass to make the output better.

### Patch 177

**Decision:** Include DB IDs and action-keyword lines

**Why This Way:** DB IDs satisfy audit traceability and trigger styled DOCX blue shading; ACTION/ADD/REPLACE lines trigger green action shading.

**Rejected Alternatives:** Plain markdown-only report without styled conversion support.

**Approval Context:** Needed to pass existing styled DOCX gate.

### Patch 177

**Decision:** Create separate action-report generator instead of altering hook output

**Why This Way:** Hooks should stay gate/check oriented; implementation brief rendering belongs in a report generator.

**Rejected Alternatives:** Replacing hooks/llm-readability-check.py output directly; hand-editing one DOCX.

**Approval Context:** [REDACTED_NAME] approved moving toward the GitHub-style actionable format.

### Patch 175

**Decision:** Merge same-FIND support items at materialization and fail any rendered duplicate same-FIND rows.

**Why This Way:** The contradiction exists before rendering, so cumulative merge belongs in source/action materialization; the hook prevents regression in rendered docs.

**Rejected Alternatives:** Rejected relying on reviewer/manual QA or renderer-only suppression, because either would hide valid semantic additions or let future source rows remain contradictory.

**Approval Context:** [REDACTED_NAME] explicitly asked for this verification/prevention after noticing the risk.

### Patch 174

**Decision:** Fix at source/materialization/render/gate layers, not DOCX manual edits.

**Why This Way:** The defect would recur across audits unless Lobster/materialization and hooks prevent meta-instructions from reaching client-facing docs.

**Rejected Alternatives:** Rejected one-off DOCX editing and renderer-only string replacement because they would not ensure future semantic support items are actionable.

**Approval Context:** [REDACTED_NAME] explicitly requested a permanent generation-layer fix in Telegram message 33676.

### Patch 173

**Decision:** Make the H1-H6 matrix the single source of truth for Section 7 header decisions.

**Why This Way:** One matrix preserves full heading inventory while removing duplicate instructions and keeping implementation decisions traceable.

**Rejected Alternatives:** Keeping legacy H2 Changes below the matrix; leaving H3-H6 in a separate recommendation block; adding generic WHY to every no-change row.

**Approval Context:** [REDACTED_NAME] explicitly requested one set of header rewrites aside from the H1 and no WHY when there is no suggestion.

### Patch 172

**Decision:** Codify in process docs and Lobster, plus enforce with hook, not just renderer code.

**Why This Way:** Renderer-only fixes can regress through alternate workflows or future instructions; template/Lobster/hook makes the rule visible and gated.

**Rejected Alternatives:** Only telling [REDACTED_NAME] yes; only leaving renderer patch without process/hook update.

**Approval Context:** [REDACTED_NAME] direct follow-up after SW-2 table fix.

### Patch 171

**Decision:** Fix renderer/template, not only hand-edit the DOCX.

**Why This Way:** The same raw side-audit JSON would recur on future audits unless SW-2 rendering converts nested conflict evidence into tables.

**Rejected Alternatives:** Manual DOCX cleanup only; suppressing top conflicts entirely.

**Approval Context:** [REDACTED_NAME] explicitly requested template fix and regeneration.

### Patch 170

**Decision:** Patch Lobster before next suggestion generation, not just final render QA.

**Why This Way:** The bug happened before rendering: suggestions were allowed to start from dirty source labels.

**Rejected Alternatives:** Only fixing [REDACTED_NAME] artifact; only adding another after-the-fact DOCX grep.

**Approval Context:** [REDACTED_NAME] correction in Telegram.

### Patch 169

**Decision:** Repair generator/source payload and final artifact; do not only hand-edit screenshot sentence.

**Why This Way:** The issue was systematic dirty label rendering across semantic support sections.

**Rejected Alternatives:** Leaving current DOCX patched only; suppressing semantic support entirely.

**Approval Context:** [REDACTED_NAME] flagged screenshot and asked where the H1/before-after context was.

### Patch 168

**Decision:** Add visible H3-H6 Recommendations subsection in addition to full matrix

**Why This Way:** The matrix rows existed but were too easy to miss and did not satisfy the visible H3/H4 recommendation expectation.

**Rejected Alternatives:** Leaving H3/H4 decisions only inside the generic matrix.

**Approval Context:** [REDACTED_NAME] explicitly flagged missing H3/H4 recs in delivered DOCX.

### Patch 168

**Decision:** Durable generator/pipeline rule instead of one-off [REDACTED_NAME] doc edit

**Why This Way:** This prevents future audits from silently omitting H3-H6 or keep-as-is decisions when only H1/H2 rewrite actions exist.

**Rejected Alternatives:** Manual [REDACTED_NAME]-only doc edit; renderer-only cleanup without Lobster contract update.

**Approval Context:** [REDACTED_NAME] requested on Telegram 2026-05-11: yes do that and bake it into the lobster pipeline to do it for all future audits.

### Patch 167

**Decision:** Fix the source label cleaner and rematerialize rows instead of hiding the bad example.

**Why This Way:** The example revealed a real source-label quality issue; fixing the cleaner makes future regenerations cleaner.

**Rejected Alternatives:** Pretending the example was acceptable or only manually editing the output was rejected.

**Approval Context:** [REDACTED_NAME] asked to see an example of the better fix.

### Patch 166

**Decision:** Store clean coordinated Section 8 writing in implementation_actions/content_rewrites and regenerate from source.

**Why This Way:** This makes regeneration durable and inspectable. The renderer no longer has to rescue generic fallback lines for [REDACTED_NAME] because the clean writing plan exists in the DB.

**Rejected Alternatives:** Leaving the fix only in renderer fallback was rejected after [REDACTED_NAME] asked for the better fix. Hand-editing final MD/DOCX was rejected as non-reproducible.

**Approval Context:** [REDACTED_NAME] explicitly approved the better source-layer fix.

### Patch 165

**Decision:** Fix generator/rendering sources and regenerate final MD/DOCX rather than hand-editing the document.

**Why This Way:** The blockers were systemic rendering/source-selection issues; fixing the generator prevents the same failures in future audits and keeps the final doc reproducible.

**Rejected Alternatives:** Manual doc edits were rejected as non-durable. Disabling hooks was rejected because the failures represented real delivery-safety checks.

**Approval Context:** [REDACTED_NAME] asked to fix and regenerate the audit.

### Patch 164

**Decision:** Create a dedicated rendered-output duplicate/generic quality hook and add it to Lobster before final hook/doc review.

**Why This Way:** The problem is rendered recommendation quality, not just DB row coverage. A rendered-output hook catches generic/repeated support text regardless of which generator produced it.

**Rejected Alternatives:** Only updating prompt instructions was rejected because prompts can drift. Only manual QA was rejected because the same issue already slipped through.

**Approval Context:** [REDACTED_NAME] explicitly asked to add the QA failures and send them to [REDACTED_NAME] as examples.

### Patch 163

**Decision:** Put the rewrite regeneration contract directly in Lobster and add an explicit rendered coverage gate before run_hooks.

**Why This Way:** Lobster is the orchestration source for full audit runs; making the contract visible there prevents future agents from treating semantic collection as equivalent to semantic rewrite implementation.

**Rejected Alternatives:** Only relying on memory/template docs was rejected because operators may run Lobster directly. Only relying on run_hooks was rejected because the workflow should explain why the gate exists and how to regenerate correctly.

**Approval Context:** [REDACTED_NAME] explicitly requested the Lobster instruction update.

### Patch 162

**Decision:** Make heading inventory/rendered semantic coverage a blocking pre-delivery contract, not a manual QA checklist.

**Why This Way:** The failure was another source-of-truth/rendering gap: data existed but the doc did not expose enough implementation-ready work. A rendered-output hook catches both generator and template regressions.

**Rejected Alternatives:** Only adding more DB rewrite rows was rejected because the renderer could still suppress them. Only updating docs/template was rejected because no blocking gate would enforce it.

**Approval Context:** [REDACTED_NAME] explicitly requested the fix, stronger gate, and hard-coded header process/template update.

### Patch 161

**Decision:** Create a blocking source-of-truth coverage hook rather than expanding only the renderer fix.

**Why This Way:** The failure class was completeness drift: the DB had actions that the doc did not expose. A coverage hook catches future renderer/package regressions across audits.

**Rejected Alternatives:** Only relying on section10-actionability was rejected because it validates rows that render, not rows that were dropped. Manual spot-checking was rejected because it already failed here.

**Approval Context:** [REDACTED_NAME] explicitly requested the gate update after identifying the missing interlink coverage issue.

### Patch 160

**Decision:** Add explicit target-page inbound support blocks instead of pretending the full suite did not run.

**Why This Way:** This preserves current-page outbound edits where available while making source-page actions targeting the service page visible and implementation-ready. It avoids a separate appendix that can drift away from page context.

**Rejected Alternatives:** Leaving backlog notes hid real DB-backed actions. Re-enabling a generic supplemental appendix was rejected because prior patches found that ambiguous appendices caused directionality confusion.

**Approval Context:** [REDACTED_NAME] flagged the issue directly and asked whether the full interlink/PageRank suite was being run.

### Patch 159

**Decision:** Make side-audit evidence first-class in SW-2 generation, not merely a hook failure or emergency fallback.

**Why This Way:** Side-audit data has the best migration-aware cannibalization evidence because it combines AA URL history, GSC multi-URL queries, duplicate AA rows, and old/new-domain separation.

**Rejected Alternatives:** Only relying on the new hook; only relying on url_cannibalization; blindly using keyword_page_map first despite known over-detection.

**Approval Context:** [REDACTED_NAME] explicitly pushed for generator evidence-path correction.

### Patch 158

**Decision:** Add a dedicated consistency hook rather than relying only on renderer fallback.

**Why This Way:** A renderer fix prevents future correct rerenders, but a hook catches stale artifacts and any future pipeline path that bypasses the renderer.

**Rejected Alternatives:** Only fixing the current document; only adding a generator fallback; folding this into generic doc-data-coverage where the failure message would be less clear.

**Approval Context:** [REDACTED_NAME] explicitly asked for a hook after reviewing the contradiction.

### Patch 157

**Decision:** Use side-audit JSON fallback and patch affected Audit 48 artifacts.

**Why This Way:** This preserves the distinction between full-audit DB cannibalization rows and the stronger focused AA/GSC migration-separation report, while preventing false no-conflict summaries.

**Rejected Alternatives:** Leaving artifact-only correction would allow future rerenders to reintroduce the bug; rerunning the side-audit was unnecessary because the evidence file already exists.

**Approval Context:** [REDACTED_NAME] flagged contradiction directly in Telegram and expected the main audit to align with the cannibalization side-audit.

### Patch 156

**Decision:** Add deterministic semantic-slop gate plus repair data, not just one-off rewrite.

**Why This Way:** The failure class is pattern-detectable and can recur across audits; a hook prevents future structural-pass/content-fail deliveries.

**Rejected Alternatives:** Only manually editing the DOCX; suppressing the issue as formatting; relying on reviewer memory.

**Approval Context:** [REDACTED_NAME] explicitly pushed to use SEO/semantic triple judgment and avoid AI slop after [REDACTED_NAME] surfaced the example.

### Patch 155

**Decision:** Apply visual polish automatically after styled DOCX conversion.

**Why This Way:** Keeps the existing styled converter and DOCX style gate while layering the approved readability design as final post-processing.

**Rejected Alternatives:** Replacing md_to_docx entirely; leaving visual polish as a manual forgotten step.

**Approval Context:** [REDACTED_NAME] approved next step by saying “ok”.

### Patch 154

**Decision:** Use a blocking rendered-doc hook plus route correction, not just operator discipline.

**Why This Way:** The failure was an output-contract problem; a rendered-doc hook catches bad scope regardless of command flags or upstream routing.

**Rejected Alternatives:** Only remembering not to pass --all; only changing package builder; deleting artifact without a guardrail.

**Approval Context:** [REDACTED_NAME] explicitly requested a hook after identifying the oversized wrong DOCX.

### Patch 153

**Decision:** Repair gates and Audit 48 payloads in place; do not deliver until full hooks rerun.

**Why This Way:** Smallest safe repair path: fix false-negative hooks, materialize implementation-ready rows, then rerender and rerun gates.

**Rejected Alternatives:** Ignoring hooks; sending styled DOCX despite blockers; broad template rewrite before delivery.

**Approval Context:** [REDACTED_NAME] approved by saying “ok fix it”.

### Patch 152

**Decision:** Use tool_runs fallback for clean zero-result cannibalization instead of inserting fake url_cannibalization rows.

**Why This Way:** Zero conflicts is a valid completed result; fake rows would contaminate downstream audit synthesis and reporting.

**Rejected Alternatives:** Rejected dummy url_cannibalization rows and rejected marking cannibalization as skipped because the tool did run successfully.

**Approval Context:** [REDACTED_NAME] asked to run missing Phase 3 tools and prepare readiness.

### Patch 151

**Decision:** Use SW-10A for site-wide alert and Section 3B for page-level implementation instructions.

**Why This Way:** This matches [REDACTED_NAME]’s requested audit shape: an alert with affected-page count plus concrete remove-from-source-code instruction where the issue appears.

**Rejected Alternatives:** Only failing the hook was rejected because [REDACTED_NAME] needs the issue surfaced in the audit, not just blocked internally. Only a per-page note was rejected because shared age gates/modals are often template-level and need site-wide visibility.

**Approval Context:** [REDACTED_NAME] explicitly directed the placement and wording direction in Telegram.

### Patch 150

**Decision:** Filter hidden/modal headings at the crawler and add a delivery hook.

**Why This Way:** Fixing extraction at the data producer prevents bad H2 recommendations across every downstream audit tool while the hook makes hidden source text a deliberate SEO issue instead of invisible pipeline noise.

**Rejected Alternatives:** Only editing the [REDACTED_NAME] document was rejected because the same age-gate/modal pattern can recur on other clients; only adding a doc checklist was rejected because crawler data would remain polluted.

**Approval Context:** [REDACTED_NAME] explicitly asked whether a tool can find hidden text and whether we can add it as an item to look for.

### Patch 149

**Decision:** Keep the Phase 1 doc narrow and internal; fix true QA issues but do not fabricate full-site coverage just to satisfy full-delivery hooks.

**Why This Way:** The user explicitly wanted a focused six-page priority implementation package. Full audit gates require broader tools and 90% coverage that are outside this selected scope.

**Rejected Alternatives:** Rejected padding the doc or inserting fake skip reasons; rejected client-ready delivery before [REDACTED_NAME] review.

**Approval Context:** [REDACTED_NAME] approved proceeding with exact implementation recommendations and a focused draft; final client delivery not approved.

### Patch 148

**Decision:** Keep workflow side-audit scoped, not full audit pipeline

**Why This Way:** Avoids falsely implying full audit coverage; focuses on URL ownership, AA swapping, GSC overlap, and migration lag.

**Rejected Alternatives:** Do not bolt this onto full audit delivery as a required doc-generation phase; do not rely only on ad hoc tmp scripts.

**Approval Context:** [REDACTED_NAME] explicitly requested a side skill and separate Lobster file.

### Patch 147

**Decision:** Keep deterministic fixes in the materialization/gate layer rather than hand-editing final markdown.

**Why This Way:** The same rebuild path must survive future regeneration; hand edits would disappear on the next guide render.

**Rejected Alternatives:** Manual markdown cleanup only; suppressing hook failures; shipping stale DOCX after DOCX conversion failed.

**Approval Context:** [REDACTED_NAME] explicitly asked for the Pacific clean rebuild and full hooks after approving the heading gate direction.

### Patch 146

**Decision:** Implement deterministic upstream gate rather than relying only on prompt instructions or downstream rendering hooks.

**Why This Way:** Prompt-only rules were not enough; headings must be filtered before semantic briefs/actions are materialized.

**Rejected Alternatives:** Only editing the prompt; only relying on rewrite-headline-gate after actions are already created.

**Approval Context:** [REDACTED_NAME] explicitly requested hard-code and test.

### Patch 145

**Decision:** Add a blocking delivery hook plus materializer quarantine instead of only patching Pacific output

**Why This Way:** The failure was systemic: bad actions passed because gates checked completeness, not rewrite provenance/editable heading safety.

**Rejected Alternatives:** Manual Pacific-only cleanup; allowing semantic brief H2 lists to render; relying on visual review.

**Approval Context:** [REDACTED_NAME] explicitly asked to hardcode this for all audits before new work.

### Patch 144

**Decision:** Keep Section 2B diagnostic and route implementation to Section 8

**Why This Way:** Prevents duplicate editor instructions while preserving semantic evidence and DB traceability.

**Rejected Alternatives:** Leaving raw JSON; making Section 2B a separate edit table on every page; removing semantic info entirely.

**Approval Context:** [REDACTED_NAME] approved updating current audit and future audits.

### Patch 143

**Decision:** Rename table fields and special-case self-loop target display

**Why This Way:** Keeps all technical data but makes the implementation row labels reflect what the developer needs to edit.

**Rejected Alternatives:** Removing target row entirely; keeping duplicate labels; showing only shortened URLs.

**Approval Context:** [REDACTED_NAME] requested the label/system fix in Telegram.

### Patch 142

**Decision:** Detect self-loops from redirect_chains.chain_json and render different language

**Why This Way:** chain_json contains each URL/location pair, so the generator can distinguish repeated same-URL redirects from multi-URL chains without recrawling.

**Rejected Alternatives:** Only changing Pacific text; hiding hop count; treating self-loop as normal 9-hop chain.

**Approval Context:** [REDACTED_NAME] requested current audit and future audit fix.

### Patch 141

**Decision:** Use stored crawl JSON as the link-source layer for SW-5 generation

**Why This Way:** Crawler already captures internal link locations/anchors, so generator can enrich redirect findings without a recrawl.

**Rejected Alternatives:** Manual per-audit lookup only; DB schema migration before fixing generator; leaving template ambiguous.

**Approval Context:** [REDACTED_NAME] approved and requested the system/template patch in Telegram.

### Patch 140

**Decision:** Patch current Pacific deliverable with implementation table and update existing Google Doc

**Why This Way:** Fastest way to make [REDACTED_NAME]/dev implementation-ready while preserving existing Google Doc URL.

**Rejected Alternatives:** Leaving bullet list as-is; creating a separate sheet-only note; creating new Google Doc URL.

**Approval Context:** [REDACTED_NAME] requested format correction in Telegram during Pacific audit review.

### Patch 139

**Decision:** Gate raw pipe rows in DOCX

**Why This Way:** If a markdown table appears in DOCX as text, it is visually broken despite hooks passing.

**Rejected Alternatives:** Relying on visual review.

**Approval Context:** Screenshot exposed a converter-level failure.

### Patch 139

**Decision:** Fix converter, not one DOCX by hand

**Why This Way:** The markdown template can still own table content while DOCX converter turns it into real Word table structure for all future releases.

**Rejected Alternatives:** Manually editing the Pacific DOCX only.

**Approval Context:** [REDACTED_NAME] explicitly asked to change it in the template/future release path.

### Patch 138

**Decision:** Gate actual DOCX XML

**Why This Way:** The only reliable proof is inspecting the generated DOCX package for expected shading fills.

**Rejected Alternatives:** Checking only markdown/template validation.

**Approval Context:** The issue was in conversion output, not markdown content.

### Patch 138

**Decision:** Fail instead of fallback

**Why This Way:** An unstyled DOCX is worse than a blocked generation because it looks deliverable while losing implementer guidance highlights.

**Rejected Alternatives:** Keeping the minimal fallback converter as graceful degradation.

**Approval Context:** [REDACTED_NAME] explicitly asked never to repeat this.

### Patch 137

**Decision:** Skip image, do not downgrade DOCX

**Why This Way:** Formatting/highlights are more important than failing the whole DOCX over a blocked remote page image.

**Rejected Alternatives:** Keeping fallback behavior that silently strips styling.

**Approval Context:** [REDACTED_NAME] wants the prior highlighted template format preserved.

### Patch 136

**Decision:** Keep current-page outbound contract

**Why This Way:** The hook requires current-page editor FIND/REPLACE instructions and rejects no-action masking when DB actions exist.

**Rejected Alternatives:** Restoring target-page/source-page mode or supplemental appendices.

**Approval Context:** Matches final [REDACTED_NAME]/Pacific Section 10 direction.

### Patch 136

**Decision:** Validate rendered included pages, not every DB action

**Why This Way:** Phase 1 docs may exclude blog/location/backlog pages even though the DB has actions for them; the hook must block only included deliverable pages with actions that fail to render concrete Section 10 edits.

**Rejected Alternatives:** Failing excluded pages that are not part of the current deliverable.

**Approval Context:** [REDACTED_NAME] wants future-audit enforcement without breaking scoped docs.

### Patch 135

**Decision:** Treat hooks plus content inspection as required

**Why This Way:** The failure mode was visible only by inspecting Section 10 implementation clarity; hook pass alone is not enough.

**Rejected Alternatives:** Relying only on green hook status.

**Approval Context:** Pacific audit 47 launch QA.

### Patch 135

**Decision:** Keep PageRank objective, not one-link-per-page forcing

**Why This Way:** Internal-link recommendations should maximize total equity and only render grounded outbound edits; pages can correctly have backlog/no-action notes if no safe current-page edit exists.

**Rejected Alternatives:** Forcing filler homepage/service links into every page section.

**Approval Context:** [REDACTED_NAME] prior durable rule plus Telegram 30430 verification ask.

### Patch 134

**Decision:** Enhance existing SW-5 instead of creating a new section

**Why This Way:** SW-5 already owns redirect summaries, so strengthening it avoids duplicate sections and keeps Template v2 structure stable.

**Rejected Alternatives:** Only relying on per-page Section 17; adding raw markdown table blocked by template table rules.

**Approval Context:** [REDACTED_NAME]: ok maybe we should do that.

### Patch 133

**Decision:** Removed stale no-op rewrites, removed false-positive blog title/H1 technical recs, sanitized legacy slop text in DB rows, and backfilled coverage rows/suggestions needed by hooks.

**Why This Way:** Keeps canonical generator path intact while making recurring hook rules deterministic.

**Rejected Alternatives:** Manual one-off doc edits only; disabling hooks.

**Approval Context:** [REDACTED_NAME] said go for final generation and validation.

### Patch 132

**Decision:** Added deterministic fallback DB ID line when a page has no keyword_page_map or GSC keyword rows.

**Why This Way:** Keeps canonical generator path intact while making recurring hook rules deterministic.

**Rejected Alternatives:** Manual one-off doc edits only; disabling hooks.

**Approval Context:** [REDACTED_NAME] said go for final generation and validation.

### Patch 131

**Decision:** Added pipeline last-mile phrase sanitizer and deterministic Supplemental Linguistic Gap Actions section from context_map_scores D/F rows.

**Why This Way:** Keeps canonical generator path intact while making recurring hook rules deterministic.

**Rejected Alternatives:** Manual one-off doc edits only; disabling hooks.

**Approval Context:** [REDACTED_NAME] said go for final generation and validation.

### Patch 130

**Decision:** Sanitize at final pipeline boundary

**Why This Way:** Catches source-page and upstream text that bypasses individual section sanitizers while preserving deterministic output.

**Rejected Alternatives:** Manually editing one output file only would not prevent recurrence; weakening no-em-dash rule would violate doc standards.

**Approval Context:** No-em-dash rule in standard implementation doc process.

### Patch 129

**Decision:** Allow approved SW-1 tables instead of removing them

**Why This Way:** Preserves [REDACTED_NAME]-approved competitor table format while keeping no-table enforcement for task/checklist sections.

**Rejected Alternatives:** Removing tables or bypassing validation would either violate [REDACTED_NAME] preference or weaken QA.

**Approval Context:** [REDACTED_NAME] previously required SW-1 detailed SEMrush + SpyFu markdown tables by default.

### Patch 125

**Decision:** Patch the audit DB payload rather than generating a document.

**Why This Way:** [REDACTED_NAME] has a hard rule that the implementation doc is not generated without explicit approval, but DB payload coverage work is required to get the audit ready for review.

**Rejected Alternatives:** Rejected final doc generation; rejected leaving repeated H2s because the hook blocks low-quality H2 payloads; rejected ignoring partial coverage because rewrites-required is blocking.

**Approval Context:** Ongoing Pacific audit prep during heartbeat; no external delivery or doc generation performed.

### Patch 124

**Decision:** Regenerate upstream semantic H2 briefs/actions instead of only hiding bad headings in the final renderer.

**Why This Way:** Fixes the source payload so future renders and sheets consume better H2 data.

**Rejected Alternatives:** Renderer-only suppression; leaving generic scraped H2 plans in semantic_rewrite_briefs.

**Approval Context:** Direct user request from [REDACTED_NAME] to regenerate proper H2s.

### Patch 110

**Decision:** Integrate keyword selection as a Phase 2 QA/export gate before entity influence and downstream rewrite planning, not as an unconditional rewrite driver.

**Why This Way:** This preserves abstention when live data is weak, makes selected targets reviewable, and prevents bad targets from silently contaminating titles/H1s/metas.

**Rejected Alternatives:** Rejected: feeding all selected targets directly into rewrites without a gate; blocking on abstentions; running this after semantic/action materialization when it is too late to prevent contamination.

**Approval Context:** [REDACTED_NAME] approved the integration in Telegram message 30163 on 2026-04-28.

### Patch 109

**Decision:** Patch only the selector filter/scoring layer and test on five known-bad sample pages before broad reruns or doc generation.

**Why This Way:** This keeps the test bounded to keyword selection, avoids regenerating implementation docs, and proves whether the selector can abstain or pick cleaner keyword families before downstream tools consume the rows.

**Rejected Alternatives:** Rejected: full audit regen, DOCX generation, broad all-page rewrite generation, or manual DB cleanup without source-level filtering.

**Approval Context:** [REDACTED_NAME] asked to fix filtering and try just that piece on a couple pages in Telegram message 30158 on 2026-04-28.

### Patch 108

**Decision:** Implement the styling in both md_to_docx.py and md_to_google_doc.py while documenting it in the canonical template/process docs.

**Why This Way:** That keeps the behavior durable across both formatter paths and prevents future drift between process docs and actual output.

**Rejected Alternatives:** DOCX-only styling with no template/process rule

**Approval Context:** [REDACTED_NAME] request context

### Patch 108

**Decision:** Apply the light-blue treatment globally to every explicit DB ID / DB IDs line, not just Section 10.

**Why This Way:** [REDACTED_NAME] asked for every database ID mention to stand out, and traceability lines appear throughout the audit, not only in internal-link sections.

**Rejected Alternatives:** Section-10-only highlighting

**Approval Context:** [REDACTED_NAME] request context

### Patch 107

**Decision:** Label IDs by table when possible, using implementation_actions for materialized edits and internal_link_depth for deterministic fallback edits.

**Why This Way:** This keeps the meaning of the identifier clear and reduces confusion when multiple tables contain similar numeric IDs.

**Rejected Alternatives:** Generic unlabeled DB ID lines that require guesswork

**Approval Context:** [REDACTED_NAME] request context

### Patch 107

**Decision:** Print DB IDs inline under every Section 10 interlink item rather than only once at the bottom of the section.

**Why This Way:** Reviewers need the exact row beside the specific edit they are checking, not a detached source row later in the block.

**Rejected Alternatives:** Relying only on bottom-of-section internal_link_depth IDs or mixed unlabeled states

**Approval Context:** [REDACTED_NAME] request context

### Patch 106

**Decision:** Leave true hub/thin-copy pages as backlog/no-op instead of forcing weak or invented link placements.

**Why This Way:** Protect implementation quality and avoid fake Section 10 coverage.

**Rejected Alternatives:** Forced filler/internal-link drift/back to source-page mode

**Approval Context:** [REDACTED_NAME] request context

### Patch 106

**Decision:** Keep Section 10 locked to current-page outbound edits; do not reintroduce inbound/source-page filler.

**Why This Way:** Protect implementation quality and avoid fake Section 10 coverage.

**Rejected Alternatives:** Forced filler/internal-link drift/back to source-page mode

**Approval Context:** [REDACTED_NAME] request context

### Patch 105

**Decision:** Keep Section 10 page-by-page and current-page only, but require a real grounding check before an outbound target becomes actionable.

**Why This Way:** This preserves the editor-facing contract [REDACTED_NAME] wants while preventing junk targets or hub filler from reappearing in future audits.

**Rejected Alternatives:** Rejected restoring inbound/source-page mode, rejected keeping supplemental Section 10 plans, rejected one-off document edits, and rejected hook suppression that would hide newly generated jargon.

**Approval Context:** Telegram direct chat with [REDACTED_NAME], message 30041 on 2026-04-27.

### Patch 104

**Decision:** Render source-page internal-link support inline in each weak page Section 10 and align the validator to that contract.

**Why This Way:** This matches [REDACTED_NAME]'s stated audit requirement and keeps the implementation instructions attached to the page being audited.

**Rejected Alternatives:** Keeping source-page edits only in a supplemental plan or leaving backlog notes in weak-page sections was rejected because it hides the actual work from the page section.

**Approval Context:** Telegram direct chat with [REDACTED_NAME], message 30025 on 2026-04-27.

### Patch 103

**Decision:** Keep weak target pages page-first, move concrete source-page instructions into the shared supplemental equity plan, and block inbound suggestions from masquerading as current-page outbound fallback links.

**Why This Way:** This keeps the main page section truthful while still delivering implementation-ready source-page work in one place the editor can actually use.

**Rejected Alternatives:** Rejected leaving backlog-only notes in place; rejected continuing to render bogus current-page hub links; rejected hiding the source-page work entirely in non-concrete bullet summaries.

**Approval Context:** [REDACTED_NAME] approved immediate implementation in Telegram on 2026-04-27 while waiting to deliver the audit.

### Patch 102

**Decision:** Keep the Section 10 routing/materialization logic intact and harden the real contextual-sentence generator instead of papering over the markdown output.

**Why This Way:** That preserves the downstream pipeline [REDACTED_NAME] already approved while fixing the actual copy produced by needs_contextual_sentence rows and keeping renderer behavior aligned with the final rendered state.

**Rejected Alternatives:** Rejected: a renderer-only wording patch, manual markdown cleanup, or broad logic rewrites that would risk changing Section 10 coverage/routing behavior.

**Approval Context:** [REDACTED_NAME] approved this direction in telegram:[PHONE_REDACTED] message 29987 on 2026-04-27.

### Patch 101

**Decision:** Add a real blocking hook and fix the shared renderer instead of trusting manual spot checks or patching the markdown by hand.

**Why This Way:** That keeps the production path honest: every future doc regen now has to clear the self-link/example/PageRank gate, and the framing fix lives in the canonical shared renderer used by the generator.

**Rejected Alternatives:** Rejected manual markdown cleanup because it would bypass the real generator path, and rejected relying on the existing section10-contract hook alone because it did not explicitly enforce self-link absence or example/PageRank completeness as one user-requested gate.

**Approval Context:** [REDACTED_NAME] explicitly requested the extra gate and final doc pass on 2026-04-26 before considering the doc done.

### Patch 100

**Decision:** Fix the real downstream handoff instead of papering over the output in one spot.

**Why This Way:** The issue chained across three layers — materializer semantics, payload enrichment, and renderer filtering — so the clean fix was to make the stored actions survive each downstream contract instead of hacking a doc-only exception.

**Rejected Alternatives:** Rejected calling the audit ready based on stored internal_link_depth suggestions alone, rejected a renderer-only patch that ignored the payload contract gap, and rejected skipping live rerun after the proof DB passed.

**Approval Context:** [REDACTED_NAME] approved the downstream readiness investigation on 2026-04-26 and explicitly required testing before calling it ready.

### Patch 99

**Decision:** Recover coverage in the shared selector by widening inbound source eligibility to editorial pages and using a narrow fallback only when outbound target selection produces nothing.

**Why This Way:** That fixes the real storage path instead of faking coverage later, preserves the all-audit family hardening, and keeps runtime acceptable by limiting the fallback to relevant blog URLs and caching repeated lookups.

**Rejected Alternatives:** Rejected broad fallback for every page because it made the full audit run far too slow and would over-expand inbound recommendations outside the actual holdout shape.

**Approval Context:** [REDACTED_NAME] approved fixing the live zero-suggestion cases on 2026-04-26 with "Yes fix it" in reply to [REDACTED_NAME]'s audit 39 inspection.

### Patch 98

**Decision:** Fix semantic drift in the shared selector upstream with explicit topical families instead of papering over wrong results downstream.

**Why This Way:** The drift happened in the live scoring path inside internal_link_depth_checker. Hardening the selector itself means the DB, materializer, coverage checks, and future audits all inherit the cleaner topic boundaries automatically.

**Rejected Alternatives:** Rejected a render-only suppression because that would leave wrong targets in the DB and still allow future audits to drift before rendering.

**Approval Context:** Approved in practice by [REDACTED_NAME] on 2026-04-26 when he demanded the work actually be finished, tested, saved, and logged after the previous delay.

### Patch 97

**Decision:** Fix the selection contract upstream rather than papering over results in the renderer.

**Why This Way:** The real bug was that target selection favored stronger pages. Tightening the weak-page contract and outbound target filter upstream makes every downstream renderer/materializer path inherit the right behavior.

**Rejected Alternatives:** Rejected a render-only fix because that would still let the DB and hooks carry wrong targets forward into future audits.

**Approval Context:** Approved in practice by [REDACTED_NAME] on 2026-04-25 when he asked for the permanent all-audit fix and told [REDACTED_NAME] to keep going autonomously until it was tested.

### Patch 96

**Decision:** Use the existing renderer/materialization pipeline but remove the target-page presentation mode from the implementation doc.

**Why This Way:** The data source was not the core issue; the problem was that the renderer reversed the page being edited. Fixing render_s10 and the contract around it preserves the same pipeline while restoring editor-facing execution.

**Rejected Alternatives:** Rejected leaving target-page mode in place with clearer wording, because [REDACTED_NAME] explicitly said that was not the desired implementation view.

**Approval Context:** Approved by [REDACTED_NAME] in Telegram on 2026-04-25 when he asked to fix the renderer so Section 10 stays page-you-are-editing first.

### Patch 94

**Decision:** Close the loop with legacy-path parity tests instead of trusting the old generator to stay aligned.

**Why This Way:** This turns the final legacy risk into explicit, repeatable checks on real audits and keeps the suite aligned with current Section 10 output expectations.

**Rejected Alternatives:** Rejected leaving the stale supplement regression in place because it was testing an outdated state, and rejected relying only on canonical renderer tests because that would miss regressions in the legacy page builder entry point.

**Approval Context:** Approved by [REDACTED_NAME] when he said to go to a final legacy suite.

### Patch 93

**Decision:** Harden the shared behavior with generic regressions plus a second-audit proof run.

**Why This Way:** This turns the Unlock fix into a framework expectation instead of trusting memory or a single client artifact.

**Rejected Alternatives:** Rejected stopping at Unlock-only tests because they would not prove cross-audit behavior. Rejected forcing every non-Unlock backlog case into fallback because legitimate no-grounding cases should still be allowed to stay backlog.

**Approval Context:** Approved by [REDACTED_NAME] when he said to make the cross-audit bake-in happen.

### Patch 92

**Decision:** Let the safe hub fallback fire for weak pages with zero deterministic siblings, but cap hub-only fallback to one source.

**Why This Way:** This preserves the cleaner source-quality rules from the previous pass while recovering implementation-ready coverage in a controlled way.

**Rejected Alternatives:** Rejected restoring broad sibling-page fallbacks because that would reintroduce junk cross-license matches. Rejected unlimited hub stacking because it creates noisy repetitive recommendations.

**Approval Context:** Approved by [REDACTED_NAME] as the requested follow-up pass after the first system-level quality tightening.

### Patch 91

**Decision:** Fix the shared slug-overlap bug first and use hub fallback as the safer generic backstop.

**Why This Way:** This attacks a real root cause in the shared scorer while avoiding a return to broad random sibling-page matches.

**Rejected Alternatives:** Rejected keeping the broken overlap logic and rejected immediately restoring full coverage via the old broad fallback because that would preserve low-quality link pairs across future audits.

**Approval Context:** [REDACTED_NAME] asked whether the pass would affect only this audit or future audits, then approved the system-level fix.

### Patch 90

**Decision:** Use a guarded last-resort renderer fallback for strong deterministic source suggestions instead of allowing backlog notes to persist.

**Why This Way:** This satisfies the all-pages coverage goal while still requiring a scored source page, real source evidence, and no self-links.

**Rejected Alternatives:** Rejected leaving known holdout backlog notes in place and rejected an unbounded scorer expansion that would have inflated unrelated matches sitewide.

**Approval Context:** [REDACTED_NAME]: make sure every page has a link recommendation; if not, find out why.

### Patch 89

**Decision:** Use body-derived semantic cluster labels instead of raw body tokens in the upstream scorer.

**Why This Way:** This recovers pages whose topic is expressed mainly in on-page body language while avoiding a flood of low-quality matches from arbitrary paragraph vocabulary.

**Rejected Alternatives:** Rejected keeping the zero-suggestion state and rejected the first raw-body-token expansion because it exploded suggestions across too many unrelated pages.

**Approval Context:** [REDACTED_NAME] said: "Okay, go ahead and execute that."

### Patch 88

**Decision:** Treat inbound source suggestions as first-class materialized actions and render them from the target page perspective.

**Why This Way:** This keeps the DB and doc aligned instead of recomputing weak-page source pages heuristically during render.

**Rejected Alternatives:** Rejected leaving the render on backlog-note fallback and rejected recomputing source pages only in the renderer because both hide already-grounded DB work.

**Approval Context:** [REDACTED_NAME] said to keep going after the self-test and asked for the remaining failure explanation.

### Patch 84

**Decision:** Make the weak-page source-page instruction explicitly say OTHER PAGE and print the source URL instead of only relying on SOURCE PAGE shorthand

**Why This Way:** This fixes the real client-facing reading problem without changing the underlying PageRank logic or the target-page/source-page contract.

**Rejected Alternatives:** Leaving the logic alone and just explaining it in chat would keep the doc easy to misread. Reverting to the older ambiguous labels would keep causing the same confusion.

**Approval Context:** [REDACTED_NAME] flagged the screenshot as still recommending linking to the same page, which showed the wording needed one more clarity pass.

### Patch 83

**Decision:** Enforce the Section 10 contract at delivery time with a dedicated hook, then update the older PageRank hook to understand the new contract instead of weakening the new rule

**Why This Way:** This keeps the exact client-facing wording and directionality durable across future renders and avoids false failures from older hook assumptions.

**Rejected Alternatives:** Only regenerating the doc would let the format drift later. Weakening the new hook to satisfy the old pagerank-recs logic would preserve hidden drift instead of fixing the actual guardrail mismatch.

**Approval Context:** [REDACTED_NAME] approved the Section 10 format and then explicitly asked to bake it in, add a hook, and regenerate the doc.

### Patch 82

**Decision:** Normalize all actionable Section 10 link outputs to FIND/REPLACE blocks and force weak-page rendering into inbound source-page mode

**Why This Way:** That keeps the doc editor-facing, implementation-ready, and consistent with [REDACTED_NAME]'s exact example while preserving the older durable PageRank rule that weak pages should receive support from stronger pages.

**Rejected Alternatives:** Leaving add-sentence wording in the final doc would keep mixed formats. Treating weak pages as outbound tasks on themselves would keep the UX ambiguity [REDACTED_NAME] called out.

**Approval Context:** [REDACTED_NAME] said the page-rank link idea is that the recommendation page should include suggestions from other pages linking to it, then explicitly asked for the exact FIND THIS TEXT / REPLACE WITH example format.

### Patch 81

**Decision:** Enforce WHY at the renderer/template layer instead of relying on every upstream tool to always populate a reason

**Why This Way:** This makes the client-facing doc deterministic even when upstream rows are sparse, and it covers both change-required and no-change outputs in one place.

**Rejected Alternatives:** Leaving it to upstream generators would keep the inconsistency. Forcing rewrites instead of explaining no-change would make the doc less truthful.

**Approval Context:** [REDACTED_NAME] requested that every recommendation set have a why and explicitly said that if a change is not needed the doc should say why instead of rewriting every H1.

### Patch 80

**Decision:** Fix the H1 blocker at the data layer and only add a small renderer guard for the contractor singular/plural case

**Why This Way:** The hook conflict came from stale or missing H1 rewrite rows. Cleaning the actual rewrite payloads keeps the database, renderer, and hooks in sync instead of hiding the mismatch in the doc output.

**Rejected Alternatives:** A renderer-only no-change path would keep failing rewrites-required, and a hook downgrade would hide real payload gaps instead of fixing them.

**Approval Context:** [REDACTED_NAME] approved the cleanup pass and said he understood template v2 might need an update because of the new consolidated link report.

### Patch 79

**Decision:** Default fallback Section 10 output to one source paragraph per target page

**Why This Way:** [REDACTED_NAME] explicitly wanted one paragraph pair per page unless a split is truly necessary. The current bug was caused by the fallback renderer returning multiple source-page blocks by default.

**Rejected Alternatives:** Keeping the old limit=3 behavior would continue producing multi-block output that contradicted the intended implementation format.

**Approval Context:** [REDACTED_NAME] said: Go and make sure to fix the paragraph so that it will only generate one paragraph unless it is an emergency.

### Patch 79

**Decision:** Log as source-path bug, not a doc-only cleanup item

**Why This Way:** The problem is in how the tool groups and emits internal-link actions, so the durable fix has to happen in the materialization/rendering logic.

**Rejected Alternatives:** Editing only the current doc would not prevent the same multi-block output from recurring on the next regeneration.

**Approval Context:** [REDACTED_NAME] explicitly said the tool needs to change.

### Patch 78

**Decision:** Treat zero-link-row pages as valid no-op Section 10 states

**Why This Way:** Healthy pages with no internal-link action rows should not be forced into fake backlog output just to satisfy a page-count audit script.

**Rejected Alternatives:** Manufacturing filler link recommendations for pages that do not need them would make the doc worse.

**Approval Context:** [REDACTED_NAME] asked for every interlink recommendation to be concrete, not for every page to invent an interlink task.

### Patch 78

**Decision:** Use general hub pages as grounded inbound-link fallback sources

**Why This Way:** When topical peers fail to yield safe placements, high-authority hub pages like the homepage or defense-of-license page still provide truthful, editor-ready source-page placements for weak service pages.

**Rejected Alternatives:** Leaving backlog notes in the doc would keep the recommendation non-implementable.

**Approval Context:** [REDACTED_NAME] required every interlink recommendation to be concrete.

### Patch 77

**Decision:** Suppress untrustworthy legacy H1 output when no valid H1 rewrite exists

**Why This Way:** The criminal-defense H1 is already strong; surfacing a generic License Defense rewrite is worse than leaving the H1 unchanged.

**Rejected Alternatives:** Blindly showing the first legacy H1 rewrite row would keep shipping degraded output.

**Approval Context:** [REDACTED_NAME] approved fixing both Unlock 39 issues

### Patch 77

**Decision:** Prefer scoped deterministic homepage fallback actions over stale legacy rows

**Why This Way:** Homepage Section 10 should reflect the current scoped payload and grounded body placements, not old generic internal-link rewrites.

**Rejected Alternatives:** Continuing to render legacy rows would keep the doc inconsistent with the intended implementation-action source of truth.

**Approval Context:** [REDACTED_NAME] approved fixing both Unlock 39 issues

### Patch 77

**Decision:** Use source-layer guards instead of prompt tweaks

**Why This Way:** Fix selector/materializer/renderer logic so bad audit output cannot recur from stored rows or scoped proof generation.

**Rejected Alternatives:** Prompt-only edits would not stop the same contaminated rows from resurfacing.

**Approval Context:** [REDACTED_NAME] approved fixing both Unlock 39 issues

### Patch 76

**Decision:** Tighten the phase-3 sentence generator itself rather than masking the wording in the renderer

**Why This Way:** The selection logic was already producing valid placement/evidence rows. The remaining quality issue lived in the sentence builder, so the durable fix was to improve the generated add_text before it hit the DB and the renderer.

**Rejected Alternatives:** Renderer-only phrasing cleanup was rejected because it would leave weak stored add_text rows in the database. Re-scoping the whole 3-phase matcher again was rejected because the weak behavior was isolated to the final sentence-construction layer.

**Approval Context:** Approved after [REDACTED_NAME] said “ok please do” in response to tightening the remaining weak row class.

### Patch 75

**Decision:** Rebuild the real generator/materializer path instead of polishing rendered wording

**Why This Way:** The bug lived in the DB-backed internal-link action generation contract, so the fix had to happen before rendering. Renderer trust changes were added only to preserve the rebuilt rows faithfully.

**Rejected Alternatives:** Renderer-only wording cleanup was rejected because it would still sit on top of weak rows. A brand new parallel path was rejected because the existing implementation_actions flow already owns Section 10.

**Approval Context:** Approved by [REDACTED_NAME] after he said to redo the tool and then clarified the specific 3-phase logic to implement and test.

### Patch 74

**Decision:** Use a shared softening guard in both renderer and generator paths

**Why This Way:** The current audit already had aggressive opening rows stored, so render-time protection was needed immediately, while generator-time protection prevents the same class on future runs.

**Rejected Alternatives:** Renderer-only patch was rejected because it would not prevent future generated opening rewrites; generator-only patch was rejected because Unlock 39 already had bad stored rows.

**Approval Context:** Approved after [REDACTED_NAME] replied: yes let's do that and test a few pages.

### Patch 73

**Decision:** Prefer honest backlog notes over fake implementation-ready PageRank steps, while still naming candidate source pages for hook visibility.

**Why This Way:** This keeps the main doc truthful about what is and is not sentence-grounded, while still preserving specific next-source guidance for low-PR pages and satisfying the delivery gate.

**Rejected Alternatives:** Rejected leaving the vague supplemental plan wording in place, and rejected suppressing low-PR guidance entirely because that broke hook coverage and hid the remaining link-materialization gap.

**Approval Context:** Triggered directly by [REDACTED_NAME] calling out the missing H1 recs, weak semantic-triple usage, and PageRank/content gaps in the delivered doc screenshots.

### Patch 72

**Decision:** Require source-page to target-topic alignment before allowing a new-sentence internal-link action.

**Why This Way:** Issue overlap alone was still letting a few cross-topic case-study links survive. Alignment filtering keeps the remaining rows tied to pages that actually share the same profession or domain context.

**Rejected Alternatives:** Rejected leaving the remaining rows as-is and rejected suppressing all remaining needs_contextual_sentence rows wholesale.

**Approval Context:** [REDACTED_NAME] approved continuing the tightening pass after the first source fix on bucket #1.

### Patch 71

**Decision:** Fix the Section 10 problem in materialization instead of only masking it in render output.

**Why This Way:** The renderer was not the real source of the weak rows. Tightening the materializer makes the DB-backed actions truer and keeps the legacy and contract-driven outputs aligned.

**Rejected Alternatives:** Rejected leaving the source rows intact and only changing phrasing in the doc. Rejected keeping multiple add-sentence links on the same evidence sentence.

**Approval Context:** [REDACTED_NAME] approved continuing on bucket #1 and explicitly asked for a real fix rather than a patch-only workaround.

### Patch 69

**Decision:** Fix the generator, add a render-time safety guard, and only keep legacy audit rows that can be matched to real crawl text.

**Why This Way:** This removes the root cause for future audits, protects both render paths, and keeps audit 39 truthful without inventing replacement sentences for pages that do not have usable body text.

**Rejected Alternatives:** Rejected hiding all legacy rows without repair, and rejected keeping ungrounded rows on sparse pages such as department-of-fish-and-wildlife, CPA, our-services, defense-of-license, and criminal-defense-for-professionals.

**Approval Context:** User said: Let’s do option 2.

### Patch 64

**Decision:** Fix semantic/opening duplication at the source generator and keep hook coverage at both source and rendered-doc layers

**Why This Way:** Renderer-only suppression would keep the doc clean but leave duplicate implementation rows in the DB. Source cleanup prevents downstream drift and keeps hooks honest.

**Rejected Alternatives:** Leave duplicates in the DB and rely on renderer suppression only, or manually delete the seven offending rows for audit 39 without fixing the general rule.

**Approval Context:** Triggered by [REDACTED_NAME] asking for an all-pages verification pass on April 22, 2026.

### Patch 63

**Decision:** Let semantic triple implementation_actions own the paragraph and suppress the overlapping Section 8 legacy content rewrite

**Why This Way:** The semantic triple row is the normalized implementation-action source of truth for that paragraph. Keeping the legacy content rewrite alongside it created duplicate instructions in the rendered doc.

**Rejected Alternatives:** Keep both recommendations, or delete the semantic triple and let the legacy content rewrite survive.

**Approval Context:** Triggered by [REDACTED_NAME] review on Telegram on April 22, 2026 after the v12 upload.

### Patch 62

**Decision:** Preserve the rest of the bundled rewrite but drop only the opening-overlap sub-pair

**Why This Way:** The row still contained legitimate non-opening body changes. Deleting the whole row would lose useful guidance, while keeping the overlapping opening sub-pair still produced contradictory instructions.

**Rejected Alternatives:** Drop the entire bundled content rewrite row, or keep the row intact and hope readers ignore the duplicate opening pair.

**Approval Context:** Triggered by [REDACTED_NAME] review and follow-up messages on Telegram on April 22, 2026.

### Patch 61

**Decision:** Guard it at render time and in Lobster, not just at the source data layer

**Why This Way:** The source semantic fix removed one collision class, but the user-visible defect still lived in Section 8. A rendered-doc hook plus Section 8 filtering catches what the editor actually sees and keeps Lobster honest.

**Rejected Alternatives:** Assume the source semantic-action suppression was enough and leave legacy content_rewrites rows free to echo the same opening change in the doc.

**Approval Context:** Requested directly by [REDACTED_NAME] in Telegram on April 22, 2026.

### Patch 60

**Decision:** Suppress at materialization time, then keep renderer and hook guardrails behind it

**Why This Way:** The bad row should never enter downstream doc generation when the opening rewrite already covers that paragraph, but renderer and hook safety keep the contract durable if older data survives.

**Rejected Alternatives:** Only hide the duplicate in the DOCX/Markdown renderer while leaving the conflicting implementation_actions rows in the database.

**Approval Context:** Approved step-by-step by [REDACTED_NAME] on Telegram on April 22, 2026.

### Patch 59

**Decision:** Add preview-only provider routing to the real wrapper path, but do not replace GCP as the default Lobster entity source

**Why This Way:** This let us test the actual audit-facing impact without pretending the single-page analyzer preview was equivalent to the wrapper output.

**Rejected Alternatives:** Judge TextRazor from analyze-mode only, or swap the production wrapper to combined before checking page_entities and downstream guidance quality.

**Approval Context:** [REDACTED_NAME] explicitly asked to compare current entity_analyzer_wrapper.py output, current page_entities, and downstream audit entity shape with TextRazor added.

### Patch 58

**Decision:** Add a combined preview path in the real analyzer instead of inventing a separate experiment script

**Why This Way:** This keeps the test aligned with the production tool contract and shows whether TextRazor can improve the final output shape rather than just raw extraction.

**Rejected Alternatives:** Continue using only compare mode, or judge TextRazor quality from a standalone wrapper outside the main analyzer.

**Approval Context:** [REDACTED_NAME] explicitly asked whether entity_analyzer.py can be improved by adding TextRazor data for a cleaner, more complete table.

### Patch 57

**Decision:** Use existing graph/hierarchy relevance shaping before inventing a separate TextRazor-only cleanup framework

**Why This Way:** This keeps the provider test honest inside the current tool mix and lets the same semantic hierarchy suppress generic raw entities.

**Rejected Alternatives:** Keep raw TextRazor entities in the final list, or build a brand-new standalone cleanup stack before validating the shared analyzer path.

**Approval Context:** [REDACTED_NAME] asked for TextRazor to be tested inside the real analyzer process and for the next cleanup pass to be rerun on the same page.

### Patch 56

**Decision:** Integrate TextRazor as an internal provider path in analyze mode before wider scan/full rollout

**Why This Way:** This gives us an honest apples-to-apples preview inside the real tool contract without prematurely replacing the rest of the entity pipeline.

**Rejected Alternatives:** Keep TextRazor as a separate sidecar wrapper, or promote it globally before validating output quality inside the main analyzer.

**Approval Context:** [REDACTED_NAME] explicitly asked on April 22, 2026 to test TextRazor as part of the tool if it passes.

### Patch 55

**Decision:** Remove the junk deterministic triple heuristics instead of weakening the Casey gate

**Why This Way:** The gate was correct to look for semantic-source triple actions when planned_triples existed. The real bug was the planner manufacturing fake planned_triples that were never meant to render.

**Rejected Alternatives:** Loosen the Casey hook to ignore planned triples entirely, or manually patch only the [REDACTED_NAME] audit rows without fixing the planner source.

**Approval Context:** [REDACTED_NAME] explicitly asked to fix the gaps in the Casey-default coverage on April 22, 2026.

### Patch 54

**Decision:** Add a dedicated Casey-defaults hook plus renderer/template enforcement instead of relying on implicit action priority alone

**Why This Way:** This makes the semantic-brief default explicit at the workflow, renderer, and template layers and gives Lobster a clean blocking checkpoint.

**Rejected Alternatives:** Rely only on implementation_action priority scoring, or patch only the template text without a real workflow gate.

**Approval Context:** [REDACTED_NAME] explicitly asked on April 22, 2026 to bake the [REDACTED_NAME] system into the pipeline and audit template v2.

### Patch 53

**Decision:** Treat empty PageSpeed shells as no data, not failed coverage

**Why This Way:** This preserves audit integrity: the gate now distinguishes real metrics from rate-limited placeholders, instead of forcing fake recommendations or misreporting PageSpeed as collected.

**Rejected Alternatives:** Rejected fabricating PageSpeed recommendations without metrics; rejected keeping null rows and weakening the gate to ignore missing recs globally.

**Approval Context:** [REDACTED_NAME] asked to fix everything tonight, so the chosen path had to produce an honest pass while preserving source-level correctness.

### Patch 52

**Decision:** Use true SQLite upserts for content_rewrites

**Why This Way:** This matches the table uniqueness model and makes reruns safe and idempotent.

**Rejected Alternatives:** Keep the manual existence check and hope duplicates do not recur.

**Approval Context:** Audit 41 needed rewrite coverage without another brittle rerun failure.

### Patch 51

**Decision:** Repair malformed H1/H2 JSON inside the generator instead of accepting near-empty rewrite coverage

**Why This Way:** This preserves real batch output and makes the fix durable for future audits.

**Rejected Alternatives:** Leave the generator untouched and hope rewrite_generator alone fills the gap, or rerun tiny batches manually forever.

**Approval Context:** Audit 41 needs rewrite coverage soon and malformed JSON was the clear root cause.

### Patch 50

**Decision:** Commit incrementally inside semantic brief materialization

**Why This Way:** This removes the write-lock bottleneck at the source and gives visible progress for long runs.

**Rejected Alternatives:** Keep the single end-of-run commit and just retry blocked writers around it.

**Approval Context:** Audit 41 was actively blocked by this lock during direct Phase 2 recovery.

### Patch 49

**Decision:** Repair malformed JSON inside the extractor instead of accepting missing semantic pages

**Why This Way:** This keeps the fix durable at the source and avoids repeated one-off reruns or manual row fabrication.

**Rejected Alternatives:** Manual inserts for the missing page, or ignoring the page until a later gate fails.

**Approval Context:** Audit 41 is time-sensitive and the missing page would threaten downstream semantic coverage gates.

### Patch 48

**Decision:** Normalize the remaining workflow commands now instead of waiting for each later step to fail one by one

**Why This Way:** This makes the fix durable at the framework layer and avoids repeated resume loops on the same audit.

**Rejected Alternatives:** Leave later steps untouched until they crash, or patch each tool parser individually.

**Approval Context:** [REDACTED_NAME] audit 41 is time-sensitive and already proved the workflow placeholder style is unsafe.

### Patch 47

**Decision:** Fix the Lobster command string instead of changing semantic_score.py

**Why This Way:** The script works when run directly, so the real bug is workflow argument quoting and should be fixed at the orchestration layer.

**Rejected Alternatives:** Adding more parser hacks inside semantic_score.py for malformed shell arguments.

**Approval Context:** [REDACTED_NAME] Phase 2 was blocked and needed the cleanest root-cause fix.

### Patch 46

**Decision:** Make ABCD mode configurable in Lobster and default it to rules-only for proof runs

**Why This Way:** This keeps the framework test moving while still leaving a clean override path for future full LLM scoring.

**Rejected Alternatives:** Keeping the default full LLM ABCD path in the proof workflow and repeatedly timing out.

**Approval Context:** Rules-only was the recommended next move for the framework test once ABCD was confirmed as the slow step.

### Patch 45

**Decision:** Separate canonical industry resolution from tool-specific accepted enum mapping

**Why This Way:** This lets the audit framework keep one coherent industry model while still satisfying older or narrower downstream tools.

**Rejected Alternatives:** Keeping local one-off alias lists inside each tool such as qrg_scorer only.

**Approval Context:** [REDACTED_NAME] explicitly asked for a system to map industries after the QRG SaaS mismatch surfaced in the Lobster run.

### Patch 44

**Decision:** Use explicit skip behavior for missing GCP credentials instead of fatal exits

**Why This Way:** This preserves the audit framework test and lets non-GCP-dependent analysis continue while making the missing credential visible in logs and approvals.

**Rejected Alternatives:** Leaving the workflow hard-fail on missing GCP key or trying to invent a secret that is not available in .credentials.

**Approval Context:** [REDACTED_NAME] asked to continue the Lobster run, and the workspace .credentials file currently lacks GCP_API_KEY.

### Patch 43

**Decision:** Add an explicit semantic collision gate plus carry-forward approval text in Lobster v2

**Why This Way:** This makes the repeated-suggestions lesson visible and enforceable inside the A-to-Z workflow instead of relying on hidden context from one debugging session.

**Rejected Alternatives:** Leaving the protections only in generator/hooks without reflecting them in the Lobster workflow state or approvals.

**Approval Context:** [REDACTED_NAME] asked that the just-finished repeated-suggestions session be included when resuming the Lobster framework test.

### Patch 42

**Decision:** Use a reusable actionable-line matcher in md_to_docx instead of one-off per-doc styling

**Why This Way:** This makes the formatting behavior automatic for future implementation exports and keeps the rule close to the formatter.

**Rejected Alternatives:** Manually styling individual docs or limiting green shading only to existing blockquote patterns.

**Approval Context:** [REDACTED_NAME] said the green suggestion treatment needs to be baked in permanently.

### Patch 41

**Decision:** Treat redirecting sitemap URLs as warnings after redirect resolution

**Why This Way:** The two remaining sitemap misses now redirect to /blog/, so they are an on-site sitemap hygiene issue, not a crawl coverage failure.

**Rejected Alternatives:** Hard-failing any sitemap URL that no longer 200s even when the final destination is present in the crawl.

**Approval Context:** Needed to make sitemap-coverage reflect the real state of audit 39.

### Patch 41

**Decision:** Scope doc-payload coverage to packaged doc pages only

**Why This Way:** The implementation-package builder already routes doc, sheet, sitewide, and excluded pages. The hook must validate the implementation-doc bucket, not every crawl section dumped into Part B.

**Rejected Alternatives:** Trying to force implementation-ready title/meta/body payloads for all 425 crawl pages, including blog archives, author pagination, privacy pages, and sheet backlog pages.

**Approval Context:** Needed to clear the 4 remaining audit 39 blockers without weakening delivery quality for real doc pages.

### Patch 40

**Decision:** Fix at source by merging semantic triple actions at the paragraph level, then add renderer and hook guardrails.

**Why This Way:** Hand-editing one guide would hide the real bug. Materialization owns the paragraph collision, renderer owns the clipping, and hooks must block recurrence.

**Rejected Alternatives:** Rejected doc-only cleanup because it would not prevent future audits from producing duplicate/conflicting same-paragraph recommendations.

**Approval Context:** [REDACTED_NAME] explicitly asked how to solve this audit and prevent other audits from repeating it, then approved starting the fix.

### Patch 39

**Decision:** Release crawler queue lock via atexit after successful audit lock acquisition

**Why This Way:** Smallest durable fix in the crawler itself, so ordinary failures stop leaving stale lock entries behind.

**Rejected Alternatives:** Continue manually clearing locks before each rerun, or weaken queue enforcement globally.

**Approval Context:** Applied during continued Lobster proof-run debugging on 2026-04-21 after repeated stale-lock failures.

### Patch 38

**Decision:** Treat SEMrush-only steps as skippable when auth is unavailable

**Why This Way:** This keeps the Lobster proof run focused on workflow/runtime validity instead of blocking on missing third-party credentials not required for every environment.

**Rejected Alternatives:** Leave SEMrush as a hard requirement and stop the proof run, or fake SEMrush rows in the database.

**Approval Context:** Applied while continuing the Lobster proof run after [REDACTED_NAME] asked whether work was still progressing on 2026-04-21.

### Patch 37

**Decision:** Normalize None PageSpeed payloads in the DB writer

**Why This Way:** This is the smallest fix that preserves partial API results while letting fail-fast DB persistence complete cleanly.

**Rejected Alternatives:** Drop rows with missing strategies or treat partial results as fatal before persistence.

**Approval Context:** [REDACTED_NAME] approved this pagespeed_check.py patch on 2026-04-21.

### Patch 36

**Decision:** Persist DB state before optional JSON export and fail hard on DB save problems

**Why This Way:** Audit framework truth depends on DB state more than temp JSON artifacts, so stale DB rows must block success instead of hiding behind a completed file.

**Rejected Alternatives:** Keep current JSON-first order and only print DB errors without failing the tool.

**Approval Context:** [REDACTED_NAME] approved patching pagespeed_check.py on 2026-04-21 after the [REDACTED_NAME] 10-URL test exposed stale DB state.

### Patch 35

**Decision:** Add explicit exact-crawl-list mode and hard-wire throttled top-page PageSpeed defaults into Lobster

**Why This Way:** This fixes custom test runs cleanly while also encoding [REDACTED_NAME]'s approved home-plus-top-service throttling rule into the production workflow.

**Rejected Alternatives:** Continue relying on audit_id-only classification workarounds, or leave Lobster PageSpeed unconstrained and high-volume.

**Approval Context:** [REDACTED_NAME] approved patching the tool and putting the PageSpeed behavior into the Lobster framework on 2026-04-21.

### Patch 34

**Decision:** Keep docs explicit that audit_pipeline.py is legacy/reference

**Why This Way:** Search hits and old habits would keep pulling people back to the Python runner unless the docs and file banner are explicit.

**Rejected Alternatives:** Silently updating one workflow file while leaving the old production language intact.

**Approval Context:** Part of the production cutover approval.

### Patch 34

**Decision:** Port legacy pipeline-only quality stages into Lobster v2 instead of only changing docs

**Why This Way:** The cutover would be fake if rec enrichment, spot checks, H1/H2 rewrite pass, cleanup, completeness, and doc review stayed outside Lobster.

**Rejected Alternatives:** A docs-only cutover that left real audit quality checks stranded in audit_pipeline.py.

**Approval Context:** Required by the approved “move everything” instruction.

### Patch 34

**Decision:** Make Lobster v2 the canonical audit workflow without deleting audit_pipeline.py

**Why This Way:** This flips production ownership cleanly while preserving the Python script as a legacy/reference fallback during transition.

**Rejected Alternatives:** Leaving audit_pipeline.py as the documented default, or deleting it immediately and losing a fallback/reference implementation.

**Approval Context:** Approved directly by [REDACTED_NAME] in Telegram on April 20, 2026.

### Patch 33

**Decision:** Run page_keyword_target_selector in Lobster before entity guidance

**Why This Way:** Entity direction should inherit actual keyword targeting instead of guessing from page text alone.

**Rejected Alternatives:** Assuming page_keyword_targets already existed or inferring targets ad hoc inside the planner.

**Approval Context:** Needed to satisfy the approved pipeline order.

### Patch 33

**Decision:** Use a DB-backed planner layer instead of raw entity dumps

**Why This Way:** The audit needed durable, reusable entity guidance that influences rewrite planning and can be rendered compactly in docs.

**Rejected Alternatives:** Rendering raw recursive entity inventories in the client doc; bolting entity logic directly inside the brief generator.

**Approval Context:** Approved by [REDACTED_NAME] during the April 20 design discussion and execution approval.

### Patch 32

**Decision:** Use a standalone REST tool plus conservative selector read-path

**Why This Way:** This keeps Google Ads isolated from the selector's primary logic, avoids making Google Ads the source of truth, and leaves a clean insertion point for later Lobster integration.

**Rejected Alternatives:** Rejected making Google Ads the primary selector input or blocking on the official google-ads Python package before building anything usable.

**Approval Context:** User direction on April 20, 2026: build the reminder first, then move forward with the tool build while approval is pending.

### Patch 31

**Decision:** Patch the active v2 Lobster workflow instead of only relying on downstream hooks or memory notes.

**Why This Way:** The failure mode happened before regeneration, so the durable fix belongs in the orchestration path itself, with verify_pipeline_output used before doc generation rather than only at the end.

**Rejected Alternatives:** Rejected: leaving the lesson only in memory; relying only on hooks/competitor-data-required.py; patching only the legacy lobster file instead of the active v2 workflow.

**Approval Context:** [REDACTED_NAME] explicitly approved proceeding with the Lobster patch on 2026-04-19.

### Patch 29

**Decision:** Add a dedicated blocking hook instead of relying only on renderer suppression.

**Why This Way:** This catches the defect regardless of which upstream writer produced the bad row, and it gives a clear failure reason during delivery checks.

**Rejected Alternatives:** Rejected relying on generator-only cleanup because another renderer or later regression could still trust bogus rows.

**Approval Context:** Direct user request to make the protection permanent.

### Patch 28

**Decision:** Fix generator output globally instead of hand-editing only the delivered markdown.

**Why This Way:** The same defect can recur on any audit rerun, so the render logic needs the guardrails, and homepage needs a fallback path when interlink source rows are absent.

**Rejected Alternatives:** Rejected one-off markdown-only cleanup because it would not survive regeneration.

**Approval Context:** [REDACTED_NAME] asked to update the homepage and all other pages, not just patch one visible section.

### Patch 23

**Decision:** Fix the triple planner/materializer and narrow semantic wipe behavior instead of patching the renderer.

**Why This Way:** The renderer was faithfully showing the bad rows. The real bug was low-quality semantic triple generation/materialization plus an overly broad wipe path that removed stronger rewrite authority.

**Rejected Alternatives:** Rejected renderer-only suppression, rejected leaving the wipe path broad, rejected keeping the bad opening triple in the semantic brief and only hiding it at render time.

**Approval Context:** [REDACTED_NAME] approved fixing the remaining semantic triple garbage immediately after the semantic title/H1/H2 repair.

### Patch 22

**Decision:** Fix both generation guardrails and authority selection instead of patching the v2 template.

**Why This Way:** The template contract for Section 10 was already correct. The live bug was semantic row quality plus normalized-url authority ordering. Patching those layers fixes current and future output.

**Rejected Alternatives:** Rejected patching only the template, rejected suppressing all semantic rows globally, rejected leaving the bad rows in DB and hoping renderer order would self-correct.

**Approval Context:** [REDACTED_NAME] said: yes fix the semantic; asked whether the interlink generator needed any v2 template patch.

### Patch 21

**Decision:** Track the internal-link/PageRank bug as a distinct audit defect, separate from page filtering and rewrite authority, and diagnose it as a generation/materialization problem first rather than assuming the renderer alone is wrong.

**Why This Way:** This preserves clarity. The page-scope and rewrite-authority issue was one defect. The internal-link rule failure is another defect with different evidence and likely different repair points.

**Rejected Alternatives:** Rejected bundling this into the earlier patch id 20 because that would blur two different failures and make it harder to prove which change fixed which bug.

**Approval Context:** Logged after [REDACTED_NAME] explicitly called out the internal-link existing-content-first rule as a separate recurring audit problem and asked for it to be tracked in the database with full detail.

### Patch 20

**Decision:** Make implementation_actions the single rendered rewrite authority, with semantic/triple-aware rows preferred and fallback rewrite rows used only when semantic data is absent; also narrow important-pages default scope.

**Why This Way:** This fixes both the user-visible doc problem and the longer-term system rule that there should be one rendered rec set rather than competing layers.

**Rejected Alternatives:** Rejected leaving multiple rewrite layers active and trying to explain the conflict in the doc, because the issue is authority and precedence, not missing data.

**Approval Context:** [REDACTED_NAME] approved starting the fix on April 17, 2026 and explicitly required the database to be updated with the problem and planned patch before proceeding.

### Patch 19

**Decision:** Explicit Anthropic provider requests are routed to Claude CLI.

**Why This Way:** This keeps Claude usage on the authenticated local CLI path and prevents accidental drift back to the broken direct API route.

**Rejected Alternatives:** Rejected leaving anthropic as a separate direct API backend, because the live test proved that path does not support the required OAuth authentication mode.

**Approval Context:** Approved by [REDACTED_NAME] in chat on 2026-04-17 after the live auth tests.

### Patch 18

**Decision:** Anthropic auth is OAuth-only in the implementation rewrite backend.

**Why This Way:** This matches [REDACTED_NAME]'s explicit directive and prevents silent fallback to the wrong credential path.

**Rejected Alternatives:** Rejected keeping API key as primary or fallback for Anthropic, because it contradicts the required auth mode and hides misconfiguration.

**Approval Context:** Approved directly by [REDACTED_NAME] in chat on 2026-04-17 after asking whether the backend used OAuth or API.

### Patch 16

**Decision:** Defer renderer/hooks bake-in until the stronger tool-layer path is actually wired

**Why This Way:** The current decision is about tool-path authority, not final rendering. Renderer/hooks should be changed after the stronger path is truly integrated so downstream logic bakes in the right outputs.

**Rejected Alternatives:** Change renderer/hooks first while the stronger path is still only documented rather than wired.

**Approval Context:** Same approval context.

### Patch 16

**Decision:** Keep the weak rewrite path as fallback or guardrail, not the main authoring path

**Why This Way:** The hardening passes improved rejection quality and diagnostics, but the weak path still either fails out or produces generic copy on the same pages where the stronger path stays grounded.

**Rejected Alternatives:** Continue treating rewrite_generator-only output as the primary intended result for these rewrite families.

**Approval Context:** Same approval context.

### Patch 16

**Decision:** Treat the Claude-backed rewrite path as the primary bake-in direction for the tested rewrite families

**Why This Way:** The Glenn + Unlock side-by-side examples show materially better voice matching, entity/process specificity, preservation of legal-intent terms like Attorney, and fewer unusable null outputs than the weak path.

**Rejected Alternatives:** Keep doing more weak-path-only hardening before acknowledging the stronger path as the intended primary authoring route.

**Approval Context:** [REDACTED_NAME] said the output was good enough and told me to bake it in, after reviewing the concrete examples.

### Patch 15

**Decision:** Use a compact fallback prompt for H2s on the final retry

**Why This Way:** The model kept failing the rich prompt shape, so a simpler exact-5-block fallback is a reasonable bounded rescue attempt before concluding the model/path is the bottleneck.

**Rejected Alternatives:** Keep retrying the same verbose H2 prompt and hope the shape fixes itself.

**Approval Context:** Same context.

### Patch 15

**Decision:** Use current-page voice hints as retry guidance for openings

**Why This Way:** The main Glenn quality failure is voice flattening, so the retry needed stronger grounding in the source page voice rather than only generic anti-slop feedback.

**Rejected Alternatives:** Do another generic anti-slop-only pass without addressing voice preservation directly.

**Approval Context:** Approved by [REDACTED_NAME] during the same bounded hardening cycle.

### Patch 14

**Decision:** Target openings and H2s specifically

**Why This Way:** Those were the two weakest output families in the bounded test. Title/meta/H1 were imperfect but directionally improving.

**Rejected Alternatives:** Spend this pass tightening title/meta/H1 instead of addressing the most obvious quality failures.

**Approval Context:** Same context.

### Patch 14

**Decision:** Add retry-with-feedback rather than only harsher rejection

**Why This Way:** The failures were specific and often recoverable, so a bounded second pass with explicit feedback offered a higher-value next layer than immediately changing renderer/hooks or doing another broad prompt rewrite.

**Rejected Alternatives:** Leave one-shot generation in place and accept frequent null outputs.

**Approval Context:** Approved by [REDACTED_NAME] after reviewing the first bounded Glenn + Unlock hardening results.

### Patch 13

**Decision:** Run bounded tests on Glenn and [REDACTED_NAME] immediately after patching

**Why This Way:** Old docs do not prove the new prompt/enforcement layer. The patched path must be judged on fresh raw output.

**Rejected Alternatives:** Use only existing Glenn artifacts and skip [REDACTED_NAME] validation.

**Approval Context:** [REDACTED_NAME] explicitly asked to also test on [REDACTED_NAME].

### Patch 13

**Decision:** Reject slop instead of silently rewriting around it

**Why This Way:** Silent cleanup can make weak copy look superficially cleaner while still violating semantic intent.

**Rejected Alternatives:** Keep stripping bad words out of generated text and hope the remaining sentence is acceptable.

**Approval Context:** Part of the same approved hardening pass.

### Patch 13

**Decision:** Patch rewrite_generator.py before renderer/hooks

**Why This Way:** The Glenn verdict showed the next real gap was weak generation-path enforcement, not renderer formatting.

**Rejected Alternatives:** Move directly into renderer/hooks while the weak rewrite path still leaks generic output.

**Approval Context:** Approved by [REDACTED_NAME] after the Glenn partial-pass verdict.

### Patch 12

**Decision:** Record a high-detail session narrative in the database

**Why This Way:** Per-patch rows alone were not enough for another crawler to understand the whole repair sequence and rationale.

**Rejected Alternatives:** Leave the story fragmented across multiple small patch entries and chat history.

**Approval Context:** Approved by [REDACTED_NAME] message 28100.

### Patch 12

**Decision:** Intentionally defer renderer/hooks after prompt-layer repairs

**Why This Way:** Prompt authority needed to be stabilized first, and [REDACTED_NAME] wanted another stop point before touching downstream enforcement layers.

**Rejected Alternatives:** Continue directly into renderer and hook changes in the same pass.

**Approval Context:** Renderer/hooks remain pending separate approval.

### Patch 12

**Decision:** Do a read-only Casey/semantic-framework coverage audit before adding more concepts

**Why This Way:** [REDACTED_NAME] asked to verify coverage against the semantic learning files and Casey notes before more edits.

**Rejected Alternatives:** Assume the earlier prompt-alignment passes already covered everything.

**Approval Context:** Approved before the final Casey coverage pass.

### Patch 12

**Decision:** Use saved Claude prompt artifacts as source authority for prompt alignment

**Why This Way:** Those artifacts captured the tighter semantic rewrite contract that the production path was missing.

**Rejected Alternatives:** Invent a fresh prompt contract from scratch without anchoring to the saved prompt trail.

**Approval Context:** Used during generator and rewrite_generator alignment.

### Patch 12

**Decision:** Roll out prompt repairs in narrow approval-gated steps

**Why This Way:** [REDACTED_NAME] explicitly wanted controlled checkpoints and did not want a broad unapproved redesign.

**Rejected Alternatives:** Patch generator, rewrite generator, renderer, and hooks all at once.

**Approval Context:** Applies to Step 2 and Step 3a approvals.

### Patch 12

**Decision:** Create and seed a durable patch cabinet before more rewrite changes

**Why This Way:** Historical rewrite logic was scattered and risked being lost or reintroduced later without a central audit patch history.

**Rejected Alternatives:** Keep relying only on git commits, tmp prompt files, and memory notes.

**Approval Context:** Approved earlier in the session before live rewrite patching continued.

### Patch 11

**Decision:** Patch both live prompt layers without changing renderer/hooks yet

**Why This Way:** [REDACTED_NAME] asked specifically to check the semantic learning files and make sure the prompt covered those areas. This was a prompt-layer coverage pass, not a renderer/hook/dataflow pass.

**Rejected Alternatives:** Pause for another spec before adding the missing Casey items to the live prompt layer.

**Approval Context:** Approved after direct coverage check request.

### Patch 10

**Decision:** Patch rewrite_generator.py only in Step 3a

**Why This Way:** The legacy rewrite path was a likely source of future drift, so it needed prompt-level alignment before moving to renderer or hooks.

**Rejected Alternatives:** Patch renderer and hooks first while leaving the legacy generator untouched.

**Approval Context:** Checkpointed rollout after Step 2 generator patch.

### Patch 9

**Decision:** Patch generator.py only in Step 2

**Why This Way:** [REDACTED_NAME] approved a checkpointed rollout. The generator prompt needed to move closer to the saved Claude contract before touching renderer or hooks.

**Rejected Alternatives:** Patch generator, renderer, hooks, and legacy rewrite path all at once.

**Approval Context:** Step 2 approved after patch cabinet creation and seeding.

### Patch 8

**Decision:** Only render implementation-ready instructions

**Why This Way:** The final delivery should not contain vague add/improve/update guidance without exact payload text.

**Rejected Alternatives:** Allow generic shorthand if the underlying intent was obvious.

**Approval Context:** Driven directly by [REDACTED_NAME] during the final Unlock specificity pass.

### Patch 7

**Decision:** Restore exact payloads directly in the delivery path

**Why This Way:** The delivery document had to be brought back to a clean, hook-passing state before any additional refinement.

**Rejected Alternatives:** Leave missing payloads for later cleanup.

**Approval Context:** Approved repair pass before the final specificity pass.

### Patch 6

**Decision:** Lock H2 formatting in docs/template, not just code

**Why This Way:** The renderer/template contract has to be documented so future patches do not drift the output shape.

**Rejected Alternatives:** Leave H2 format implicit inside renderer code only.

**Approval Context:** Part of keeping template and renderer synced.

### Patch 5

**Decision:** Patch the real production path instead of relying on ad hoc prompts

**Why This Way:** [REDACTED_NAME] wanted the permanent system updated so audits always use the same real generator path.

**Rejected Alternatives:** Keep semantic rewrite logic as bounded test prompts only.

**Approval Context:** Explicitly approved as the permanent defined system.

### Patch 4

**Decision:** Keep iterative bounded payloads

**Why This Way:** Multiple bounded payload slices were safer than immediately promoting the prompt into the live generator.

**Rejected Alternatives:** Jump straight to full production rollout.

**Approval Context:** Part of staged Claude prompt tightening.

### Patch 3

**Decision:** Force exact internal-link truthfulness

**Why This Way:** Implementation docs cannot tell editors to link text that does not actually exist. Exactness had to be enforced in the prompt itself.

**Rejected Alternatives:** Continue allowing paraphrased existing-text claims.

**Approval Context:** Prompt tightened after service-page test review.

### Patch 2

**Decision:** Move from one-page to 3-page service-page testing

**Why This Way:** The tighter semantic rewrite contract needed multi-page service-page validation, not just homepage/single-page checks.

**Rejected Alternatives:** Stay on one-page tests only.

**Approval Context:** Approved iterative tightening via bounded tests.

### Patch 1

**Decision:** Use bounded one-page fixtures first

**Why This Way:** Smaller fixtures made it easier to inspect prompt behavior before touching production code.

**Rejected Alternatives:** Jumping straight to full-audit prompting.

**Approval Context:** Checkpointed bounded testing before production rollout.

## Source: plaudit
