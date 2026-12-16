# Tech Bytes

A locally invoked **Codex skill or standalone agent** that researches approved engineering, programming-language, and AI sources, then prepares a compact weekly Markdown newsletter. Both entry points share validation, editorial rules and artifact formats. Security is outside this first version. See the [verification record](docs/tech-bytes-verification.md) for tested behavior and remaining live blockers; v1 acceptance is not yet complete.

## Try it in Codex

1. Clone this repository (or pull its latest changes) and open its folder as a Codex project. Start a fresh chat so it reads the repository instructions instead of an earlier pasted skill.
2. Give Codex access to web research and repository files. Python 3.10+ runs the included helper; it has no third-party dependencies.
3. Start a chat in that project:

```text
Use $tech-bytes to create a local preview for this week. Do not push yet.
```

If the skill is not shown, start a fresh chat or explicitly ask Codex to read `.agents/skills/tech-bytes/SKILL.md` and follow it. Repository-scoped discovery is documented in the [Codex skills guide](https://developers.openai.com/codex/skills/).

The helper should report **Tech Bytes 0.5.0** with `python .agents/skills/tech-bytes/scripts/newsletter.py --version`. A chat response alone is not a completed run: Codex must return a generated Markdown file or PR, the Engineering/AI counts, and the recorded judge status.

To publish after previewing:

```text
Use $tech-bytes to publish this week's prepared draft to a branch and open a pull request in amansingh12aiqlabs/openaifdetraining.
```

Use an authenticated GitHub connector, or Git plus the GitHub CLI, for publishing. The Codex skill uses the host's model and tools and needs no separate OpenAI API key. New review PRs are drafts; new branches use `codex/tech-bytes/YYYY-MM-DD`, with existing legacy branches reused.

## Run independently of Codex

Use Python 3.10+, Git, an OpenAI API credential in the process environment or ignored
`.env.local`, and a model supporting Responses web search. Configure the model in
[standalone-config.example.json](docs/standalone-config.example.json); keep secrets
out of that file. No SDK dependency or interactive Codex session is needed.

```text
python .agents/skills/tech-bytes/scripts/agent.py --config docs/standalone-config.example.json --check-model
python .agents/skills/tech-bytes/scripts/agent.py --config docs/standalone-config.example.json --issue 2026-12-16
```

The agent verifies remote default-branch history, uses separate Engineering,
Languages and AI discovery agents, then assigns **one research subagent per story**.
Each item gets a fresh model context, its own source/lead, and separate task/result
files. Standalone runs up to `max_workers` item requests concurrently (default 3;
set 1 for sequential execution). Codex uses host subagents when available.
The coordinator assembles results, calls one global judge, finalizes, and reads the
Markdown back. Missing tools and failed model calls are blockers; source gaps and
evidence-based item rejections remain visible. Runtime adapters keep model calls
and repository access out of the shared editorial/finalization core.
Only OpenAI is implemented as a live standalone provider in v1. See the
[agent architecture](docs/tech-bytes-agents.md) and [focused prompt index](.agents/skills/tech-bytes/references/research.md).

Add `--publish` to explicitly request generation and draft PR publication; this
requires authenticated Git and `gh`. It reuses the dated branch/PR and detects
concurrent changes. It never merges or sends email. Without that flag, output stays
local. See [workflow.md](.agents/skills/tech-bytes/references/workflow.md) for schemas,
failure handling and publication details. `run.json` records actual model usage and
cost availability; configure dated per-model rates for an estimate.

## What gets produced

- `newsletters/YYYY-MM-DD.md`: up to 12 clickable headlines, no authors or prose summaries. Requires 3 Engineering and at least 3 AI items; allows up to 4 Language updates and 5 AI items. A run with too few qualifying Engineering/AI items reports the shortage instead of producing an underfilled issue.
- `reviews/YYYY-MM-DD.json`: evidence, source coverage, one LLM judge's decisions and scores, final Markdown hash, and the default-branch revision used for history. This is for the reviewer, not the email.
- `backlog.json`: eligible overflow to reconsider next week, after checking freshness and duplication again.

Preview bundles live under ignored `work/tech-bytes/YYYY-MM-DD/draft/`. Rerunning replaces the same unapproved draft and updates its existing branch/PR. A failed validation or review preserves the previous draft. Publishing copies the three outputs to the issue branch. A human reviews the PR, edits the Markdown, and merges it. Only newsletter Markdown on the default branch counts as approved history. Merging means “approved for this newsletter”; drafts and backlog entries do not count as sent. If an approved issue is never emailed, correct the approved history before the next run.

## Editorial quality review

Codex delegates discovery to Engineering, Languages and AI agents, then delegates each distinct story to its own research subagent. Each gets only its assignment and writes its own result. If delegation is unavailable, the host performs the same isolated tasks sequentially. One LLM judge reviews the combined pool **once** for source support, relevance to a traditional IT consulting firm's client delivery, concrete learning value, headline specificity, and repetition. Prefer a fresh-context Codex reviewer; where delegation is unavailable, record an explicit host-model self-review. No separate OpenAI API key is needed. The shared helper validates the saved result without model access; the standalone adapter makes the API calls.

Only accepted items can enter the final newsletter. If the judge drops weak items, accepted reserves fill their places; if fewer than 3 Engineering or 3 AI remain, the run reports the shortage rather than publishing. Reviews are tied to the exact candidates, evidence, catalog, and approved history, so a stale review cannot finalize changed input. There is no automatic judging loop. The [judge rubric](.agents/skills/tech-bytes/references/judge.md) defines the quality thresholds.

Copy the **rendered** Markdown from GitHub into Outlook and check links and spacing before sending. The layout deliberately uses simple headings and linked bullets; exact columns, typography, and Outlook rendering are not guaranteed. Email sending stays manual.

## Source policy

The [curated catalog](.agents/skills/tech-bytes/references/sources.json) includes engineering blogs, Java/Python/Rust/JavaScript sources, OpenAI and Anthropic engineering blogs and cookbooks, Hugging Face, SWE-bench, arXiv AI, and GitHub Trending. Its editable release watchlist covers OpenAI, Anthropic, Google DeepMind, Meta, and xAI independently of the model used to generate/judge. Every provider is reported as checked, empty, or failed; there is no one-story-per-provider quota. Only approved discovery pages may introduce repositories; their README may be read for grounding. Source approval does not make claims independently verified or establish permitted ingestion.

Model releases/comparisons record exact versions, attribution, vendor/independent
status, evaluation conditions and caveats. Incomplete/incompatible comparisons must
be qualified or rejected; universal rankings are prohibited. AI discovery explicitly
covers requirements, design, coding, review, testing, CI/CD, deployment and maintenance.
Grounded implementation case studies are classified as Engineering. Coverage gaps
stay in reviewer reports, separately from the 3-Engineering/3-AI publication gate.

Engineering can draw from the **past six calendar months**, including architecture, system design, tradeoffs, distributed systems, reliability, and scale. Learning value matters more than being published this week. Every pick must still be absent from approved newsletters and rechecked for the current issue. Languages and AI use the weekly window, with up to 28 days for revalidated backlog items. Older Engineering reads retain their original dates in the evidence report.

## Verify the helper

```text
python -m unittest discover -s tests -v
```

The helper validates source scope, dates, evidence fields, duplicate URLs/identities, and output size. Codex still has to read each source, verify its discovery chain and factual support, and compare stories across different URLs. Automated validation cannot establish factual grounding by itself.
