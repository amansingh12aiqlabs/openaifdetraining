# Tech Bytes — updated implementation plan

Updated: 2026-12-16

This revision combines the supplied `Tech Bytes.md` plan with requirements added during implementation. It records the intended scope; it does not claim that every requirement is verified. Version 0.5.0 separates section discovery, per-item research and editorial roles into focused prompts/modules with individual artifacts and bounded concurrency. It retains runtime adapters, standalone execution, provider coverage, model evidence and SDLC validation. Remaining acceptance is tracked in [the must-have checklist](tech-bytes-must-haves.md) and [verification record](tech-bytes-verification.md).

## Purpose and operating model

Tech Bytes helps software engineers keep up through short, grounded weekly updates, prioritizing transferable learning and practical client delivery for a traditional IT consulting firm. Relevance must be supported by the source; emerging technology is not excluded simply because it is new.

A person starts the agent locally. There are no servers, scheduled services, automatic emails, or automatic merges. Store the editable source catalog and approved newsletter Markdown in GitHub. A human reviews and merges the draft PR, copies the rendered Markdown into Outlook, checks links and formatting, and sends the email manually.

Support two equal ways to run the workflow: inside Codex or as a standalone local agent. Users choose the execution mode; neither mode requires the other to be running. The Codex skill remains the host entry point. Standalone orchestration is implemented in `agent.py` with shared `runtime.py`, an OpenAI adapter, and a Git/gh repository adapter. Local parity and lifecycle tests pass; live standalone acceptance remains blocked by HTTP 401. The validation/rendering helper alone is not the research agent.

Keep the source catalog, candidate and review schemas, editorial rubric, deduplication, selection, finalization, and output formats shared across both modes. Put environment-specific model calls, research tools, repository access, and optional subagent execution behind small adapters. Avoid separate copies of editorial rules or a dependency on Codex-specific tools in the shared core.

- **Codex mode:** use the host model, available research/GitHub tools, and skill instructions. Do not require a separate API key or standalone-agent setup.
- **Standalone agent mode:** start from a local command, supply research and repository tools through configured adapters, and support OpenAI first with configurable model selection and an interface for future LLM providers. Do not require an interactive Codex session.
- **Both modes:** run the same research -> review packet -> one LLM judge pass -> finalization workflow. Delegate only when the runtime supports it; otherwise perform the discovery and individual item tasks sequentially and explicitly record self-review when applicable. Missing required tools produce a clear blocker, never a bypass of validation.

Generation/judge provider configuration is separate from the five-provider news coverage watchlist. Credentials stay outside the repository. Verify model access and record representative run cost during implementation.

## Content and approved sources

Use the fixed, editable source catalog in GitHub for every section. Do not silently broaden discovery. Record checked, empty, or failed coverage and useful notes for each source. Verify access and permitted ingestion before declaring full coverage complete.

| Section | Required coverage | Approved starting sources |
| --- | --- | --- |
| Engineering | Architecture, system design, tradeoffs, distributed systems, reliability, scale, and practical lessons. Explicitly search for AI use across requirements, design, coding, review, testing, CI/CD, deployment, and maintenance; place qualifying implementation case studies here. | Netflix TechBlog, Uber Engineering, Cloudflare Blog |
| Languages | Substantive Java, Python, Rust, and JavaScript language/runtime releases, features, compatibility changes, or significant ecosystem developments. | Inside Java, Python Insider, Rust Blog, Chrome for Developers |
| AI | Tools, practical techniques, major research, benchmarks, new model releases, model comparisons, and trending repositories. | Hugging Face Blog, SWE-bench, arXiv AI, GitHub Trending, OpenAI and Anthropic cookbooks and technical blogs, plus official model-release sources for the provider watchlist |

Keep an editable watchlist initially containing OpenAI, Anthropic, Google DeepMind, Meta, and xAI, with approved discovery URLs in the source catalog. Check every listed provider and report gaps; this is a coverage list, not a ranking or a requirement to include one item per provider.

For comparisons, identify exact model versions and relevant evaluation conditions. Distinguish vendor-reported results from independent evaluations and avoid comparisons across incompatible setups. Preserve caveats and label preprints. Keep detailed supporting evidence in reviewer data; qualify the headline when necessary for accuracy.

Approved discovery sources may introduce repositories not individually listed in advance. Read a discovered repository's README to ground its summary, retain discovery evidence, and link to the repository. Stars alone do not establish current trending status. Never execute code from discovered repositories.

Security/CVE coverage remains deferred beyond v1. Security may be a source-supported engineering tradeoff, but it is not a separate news section.

## Format, freshness, and selection

- Produce linked headlines only, with no author names, introduction, or trailing summaries. Use plain Markdown headings and bullets, not decorative HTML. Invisible identity comments may support deduplication.
- Select exactly 3 Engineering items, up to 4 Language items (at most one per language), and 3–5 AI items. Omit Languages when nothing qualifies. Maximum: 12 headlines, 14 words and 110 characters per title, and 200 visible words overall.
- Engineering may draw from the preceding six calendar months, inclusive of the cutoff, ranked by learning value rather than recency alone. Search archives when useful.
- New Language and AI candidates use the seven calendar dates ending on the issue date. Actual revalidated Language/AI backlog items may be up to 28 days old. Engineering backlog uses the six-month window. Preserve original dates and reread evidence in the current observation window.
- These numerical limits were added during implementation as a compact interpretation of the screenshot requirement. They do not prove a pixel-identical layout or Outlook compatibility.
- Check approved default-branch newsletter Markdown for repeated URLs, identities, and stories, including alternate URLs. Drafts, review reports, and backlog are not approval history. Human-edited final Markdown should match the sent email.
- Retain eligible, judge-accepted overflow for later consideration; do not carry rejected, stale, duplicate, or already-approved items.

Coverage gaps must never be filled with invented, unsupported, stale, or repeated items. The later minimum-count rule adds a publication gate: if fewer than 3 Engineering or 3 AI items qualify, report the shortage and produce no new final issue. There are no per-provider quotas.

## Weekly workflow

1. Read local configuration, the approved catalog, current default-branch revision, approved newsletter history, and backlog. Check for the existing dated draft branch/PR.
2. Discover leads with separate Engineering, Languages and AI agents, then delegate each distinct story to one fresh-context item researcher. Keep separate task/results and use bounded concurrency (or sequential fallback). Combine evidence, resolve overlaps and semantic duplicates, and verify coverage before one global judge. Research subagents do not finalize or judge the issue.
3. Assemble candidates and reserves, including concrete learning takeaways, source excerpts, original links, discovery evidence, dates, coverage gaps, and uncertain claims. Aim for at least 5 Engineering and 6 AI candidates when approved sources support them.
4. Run the helper to prepare the review packet. This is not final newsletter output.
5. Perform one LLM editorial judge pass over the complete eligible pool, preferably in a fresh context. Record host self-review explicitly when needed. Assess grounding, consulting/client-delivery relevance, learning value, specificity, and duplication. Kept items require grounding 5/5 and at least 4/5 on the other dimensions. Save the judge result tied to the exact packet.
6. Finalize using the matching judge result. Use only accepted titles and candidates, including accepted reserves. Recheck source/date rules, deduplication, size, and minimum counts. No automatic judge loop; changed input requires a new user-requested run. If judging leaves a shortage, report it and preserve the previous valid draft.
7. Read the generated Markdown and report. A local preview remains local. When publication is requested, recheck the default-branch revision, commit the newsletter, reviewer report, and backlog together, and open or update the dated draft PR. Verify uploaded content and return the file/PR link, Engineering/AI counts, and judge status.
8. The human edits and merges the PR, checks the rendered GitHub-to-Outlook handoff, and sends manually. The agent never merges or sends email.

Reruns replace the same unapproved dated draft and reuse its existing branch/PR. Preserve prior output on validation/review failure. Use current file revisions or an expected-head lease to detect concurrent edits and reread conflicts. Protect approved newsletters from replacement unless the user explicitly requests a correction.

## Outputs

- `newsletters/YYYY-MM-DD.md`: compact issue for human review and email handoff.
- `reviews/YYYY-MM-DD.json`: source coverage, evidence, judge decisions and scores, approved-history revision, and final Markdown hash.
- `backlog.json`: eligible accepted overflow for future reconsideration.
- Ignored `work/tech-bytes/YYYY-MM-DD/`: candidate inputs, review packet, judge result, and local draft bundle.

## Implementation and completion evidence

1. **Local foundation:** Establish the shared workflow and runtime adapters, preserving the working Codex entry point while adding the standalone local agent and configurable OpenAI integration. Demonstrate each mode independently. Verify startup, configuration, credentials outside Git, provider/model selection where configurable, and representative cost where available. For identical candidates, history, catalog, and judge results, both modes must produce equivalent finalized artifacts; independent LLM research runs need not choose identical stories.
2. **Collection and grounding:** Complete the provider watchlist and release sources; explicitly cover AI across the SDLC. Verify sample evidence from all three sections, source access, ingestion constraints, and failure reporting.
3. **Selection and review:** Preserve the existing helper controls. Verify approved-history deduplication, overflow reconsideration, all new coverage/comparison requirements, and the single judge/finalization path.
4. **Publication and handoff:** Demonstrate the draft PR flow, same-issue rerun, conflict handling, human edits/merge, and subsequent-run history use. A human verifies the intended Outlook version and records formatting/link results.

Start with a small approved source set to prove the flow; complete the remaining catalog before declaring v1 done. Passing helper unit tests does not establish live source availability, actual LLM access, GitHub publication, or Outlook rendering.

## Requirements incorporated after the original plan

The revision explicitly incorporates: the current Codex entry point; optional three-section research delegation; consulting-focused relevance; the one-pass LLM judge and hash-matched finalization; reviewer sidecars; numerical section/title/word limits; the six-month Engineering and 28-day carryover rules; headline-only output; and safe same-date regeneration. These additions are now visible alongside the original requirements, rather than being implicit implementation behavior. They do not remove the original standalone/provider-configurability, watchlist, SDLC, or handoff-verification requirements.
