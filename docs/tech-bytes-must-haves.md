# Tech Bytes — must-have changes and verification

Updated: 2026-12-16 after 0.5.0 implementation. Checked items have code, documentation and local validation. Unchecked items need further live or human acceptance. See [the updated plan](tech-bytes-plan.md) and [verification record](tech-bytes-verification.md).

## P1 — capability and acceptance status

- [ ] **Shared workflow with Codex and standalone agent entry points.** Support either execution mode independently. Share the catalog, schemas, editorial rubric, deduplication, selection, review/finalization logic, and artifact formats. Isolate model calls, research tools, repository access, and optional subagents behind runtime adapters. Codex uses host capabilities without separate API credentials; the standalone command uses configurable providers, starting with OpenAI, without an interactive Codex session. Acceptance: demonstrate the full workflow in each mode; identical candidate/history/catalog/judge inputs produce equivalent finalized artifacts; missing required tools report blockers and unavailable subagents fall back to sequential work. Keep credentials outside Git and record model access and representative cost where available. A second live provider is not required for v1.
- [x] **Editable five-provider coverage watchlist.** Extend the repository catalog with OpenAI, Anthropic, Google DeepMind, Meta, and xAI and approved official model-release discovery URLs. Keep this independent from the generation/judge provider. Acceptance: report each provider as checked, empty, or failed; edits to the watchlist affect coverage; missing providers are visible without forcing one item per provider.
- [x] **Model-release and comparison evidence.** Explicitly research new releases and comparisons under AI. Capture exact versions, evaluation conditions, attribution, independent/vendor status, and caveats in reviewer data and judge instructions. Acceptance: incomplete or incompatible comparisons are qualified or rejected; no unsupported universal model rankings; meaningful validation covers the new requirements.
- [x] **Explicit AI-across-SDLC discovery.** Add research guidance covering requirements, design, coding, review, testing, CI/CD, deployment, and maintenance, and classify qualifying implementation case studies as Engineering. Acceptance: record which stages were searched and any gaps; demonstrate a source-grounded classification example without requiring a story for every stage.

## P1 — evidence required before declaring v1 complete

- [ ] **Verify the full approved catalog.** Check access and permitted ingestion for every source, including the new official release sources. Record dated results and blockers. Acceptance: demonstrate grounded sample candidates from Engineering, Languages, and AI; unavailable sources produce coverage gaps rather than unapproved substitutions.
- [ ] **Prove the complete GitHub review lifecycle.** Exercise preview, requested draft PR publication, same-date rerun, failure preservation, concurrent-edit handling, and output readback. With a human performing the merge, demonstrate that the next run skips approved stories and can reconsider eligible overflow. Acceptance: retain reproducible steps and observed results; never have the agent send email or merge the PR.
- [ ] **Verify the Outlook handoff.** Have a human copy rendered GitHub Markdown into the intended Outlook version and check headings, spacing, and every link. Record the Outlook version and result. Acceptance: usable compact output and working links; separately validate the screenshot size expectation if the reference is available. Do not claim visual equivalence from word limits alone.

## P2 — align documentation and existing pending changes

- [x] **Align operational documentation with the consolidated plan.** Update the README, skill, workflow, and judge guidance as capabilities land. Clearly distinguish implemented behavior from pending work, and distinguish provider coverage gaps from the 3-Engineering/3-AI publication gate.
- [x] **Finish review of the existing uncommitted additions.** The working tree already adds section research delegation, consulting-focused relevance, and a relevance eligibility/ranking test. These are incorporated in the updated plan, but remain uncommitted. Acceptance: review these changes together; do not treat the score-handling test as proof of an LLM's qualitative judgment or subagent execution.

## Preserve existing controls

These are already represented in the implementation and should not be rebuilt as missing features: curated-source restrictions; compact Markdown; default-branch history instructions and helper deduplication; eligible overflow output; single-pass judge validation; matching review hashes; section minimums; and safe local draft replacement. Preserve manual human approval and email sending.

The original 44 tests are preserved and the expanded suite covers shared orchestration, evidence validation and a disposable local Git lifecycle. See the verification record for reproducible commands. Live model access returned HTTP 401; no live full-run cost is available. GitHub and Outlook acceptance remain separate obligations.

## Implementation evidence and remaining blockers

- Shared orchestration and OpenAI/Git adapters are implemented, with separate discovery and per-item research agents, focused prompts and individual task/result files. Identical candidate/history/catalog/judge fixtures produce equivalent artifacts; sequential fallback and single-review failure preservation are tested. The first checkbox remains open because the real standalone workflow is blocked by HTTP 401 and live parity has not been demonstrated.
- The editable watchlist drives provider status in packets and reviewer reports independently of the generation provider. Model conditions, qualification preservation and SDLC classification have validation tests.
- All 20 catalog indexes and their hosts' robots URLs were checked. The dated audit records one partial index and ingestion restrictions/unknowns. Grounded samples exist for all three sections; full permitted-ingestion acceptance remains open.
- Publication code and a real disposable Git fixture cover branch reuse, readback and approved-history/overflow behavior with mocked PR responses. Live GitHub acceptance is pending; `gh` is unavailable and this coding request did not request a real issue publication.
- Outlook/screenshot verification remains human work. No version or reference screenshot was supplied.
- Pending delegation and consulting-relevance edits were reviewed together and retained. Score-validation tests do not establish LLM quality or actual subagent execution. Nothing has been committed or merged by this task.
