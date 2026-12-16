---
name: tech-bytes
description: Discover approved tech stories, delegate each item to a research subagent, and prepare a compact newsletter through one editorial review.
---

# Tech Bytes coordinator

Use this repository's current skill and run `python .agents/skills/tech-bytes/scripts/newsletter.py --version` (expected: `0.5.0`). Codex uses host tools without separate API credentials. Standalone uses `scripts/agent.py`. Never send email, merge a PR, or compose a substitute newsletter in chat.

## Establish the run

Default to today's local date and the current repository; verify its remote. Read the editable [catalog](references/sources.json) and [workflow/schema](references/workflow.md). Use only approved discovery/article paths. Security/CVE news is excluded.

Verify the current default-branch SHA. Snapshot all approved `newsletters/**/*.md`, including earlier years, and read its backlog. Drafts, reviewer sidecars and backlog are not approval history. Empty history is valid only after verifying the default branch. If history cannot be read, report the blocker before finalization.

Use `work/tech-bytes/YYYY-MM-DD/`. Read the existing dated draft branch/PR and human edits before a rerun. A requested rerun replaces that unapproved draft and reuses its PR; never overwrite an approved issue automatically.

## Delegate focused tasks

Follow the [agent roles](references/research.md). Do not send the whole skill/workflow or other candidates to every worker.

1. **Discover:** delegate Engineering, Languages and AI discovery separately. Each gets common rules, the discovery contract, its section prompt, assigned sources, dates, matching backlog and approved identities. It returns coverage and story leads, not completed candidates.
2. **Dispatch:** the coordinator validates coverage and source scope, removes exact duplicate/approved leads, and creates one task per remaining story. Stable item IDs come from `agents.item.identity` after `validate_lead`.
3. **Research each item:** launch one fresh-context subagent per lead. Give it common rules, the item prompt, one lead, its source entry, issue dates and matching backlog entry. Each returns one candidate or a concise rejection. It must not research replacement stories, judge peers or publish.
4. **Join:** validate every result against its assignment and assemble the shared review input. Preserve separate task/result files and rejection notes. The combined `candidates.json` is a derived input for review, not a worker's document.

Use bounded concurrency. If host delegation is unavailable, perform the same isolated tasks sequentially and record that fallback; do not claim subagents ran. Standalone uses independent model requests with `max_workers` (default 3; 1 means sequential). Failed tool/model tasks are blockers; evidence-based item rejections can be excluded before checking minimums.

Per-item host output layout:

```text
host/discovery/{engineering,languages,ai}/result.json
host/items/<stable-id>/result.json
host/judge.json
```

Runtime invocations retain `research/<run-id>/discovery/<section>/{task,result}.json`, `research/<run-id>/items/<stable-id>/{task,result}.json`, and a manifest. Only current invocation results enter aggregation.

## Review once and finalize

The coordinator owns semantic deduplication, coverage and aggregate quotation limits. Provider/SDLC gaps are visible without quotas. Keep original dates: Engineering has six calendar months; Languages/AI have the issue window, with up to 28 days only for actual revalidated backlog.

Run the helper with `--prepare-review` (commands in workflow.md), or use `agent.py --mode codex-files --host-files <host-folder> --prepare-only`. Inspect the packet before giving it to one fresh-context editorial subagent with [judge.md](references/judge.md). If unavailable, perform one explicitly recorded host self-review. Save the matching JSON; never invent a pass or automatically loop the judge.

Finalize with `--judge` and the same candidates/history/catalog, or replay the Codex file adapter after saving `host/judge.json`. Only the shared finalizer produces delivered Markdown. It checks review hashes, accepted titles, freshness, deduplication, 3 Engineering/3 AI minimums, title limits and compact output. No post-review title edits or freehand substitute.

If structural validation or judging leaves a shortage, report it and preserve the prior valid draft. Do further research before the one judge pass; changed inputs after judging require a new user-requested run.

## Read back and publish when requested

Read the generated Markdown, evidence report, judge findings, counts and gaps. Validate final links and supported titles. Keep plain UTF-8 Markdown and all reviewer evidence outside the email.

A local preview stays local. An explicit publication/PR request authorizes branch, commit, push and draft PR creation/update. Follow workflow.md: recheck default history, reuse the dated branch/PR, detect concurrent edits with current SHAs/expected head, preserve human changes and read back uploaded content. Never force push.

Return the generated file/PR link, Engineering/AI counts and judge status. A human approves by merging, copies rendered Markdown to Outlook, verifies appearance/links and sends manually.
