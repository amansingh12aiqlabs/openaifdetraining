# Tech Bytes

A locally invoked **Codex skill** that researches approved engineering, programming-language, and AI sources, then prepares a compact weekly Markdown newsletter. Security is outside this first version.

## Try it in Codex

1. Clone this repository (or pull its latest changes) and open its folder as a Codex project. Start a fresh chat so it reads the repository instructions instead of an earlier pasted skill.
2. Give Codex access to web research and repository files. Python 3.10+ runs the included helper; it has no third-party dependencies.
3. Start a chat in that project:

```text
Use $tech-bytes to create a local preview for this week. Do not push yet.
```

If the skill is not shown, start a fresh chat or explicitly ask Codex to read `.agents/skills/tech-bytes/SKILL.md` and follow it. Repository-scoped discovery is documented in the [Codex skills guide](https://developers.openai.com/codex/skills/).

The helper should report **Tech Bytes 0.3.0** with `python .agents/skills/tech-bytes/scripts/newsletter.py --version`. A chat response alone is not a completed run: Codex must return a generated Markdown file or PR, the Engineering/AI counts, and the recorded judge status.

To publish after previewing:

```text
Use $tech-bytes to publish this week's prepared draft to a branch and open a pull request in amansingh12aiqlabs/openaifdetraining.
```

Use an authenticated GitHub connector, or Git plus the GitHub CLI, for publishing. The skill uses the model and tools already available in Codex; it needs no separate OpenAI API key. It is a Codex skill, not an OpenAI Platform API deployment.

## What gets produced

- `newsletters/YYYY-MM-DD.md`: up to 12 clickable headlines, no authors or prose summaries. Requires 3 Engineering and at least 3 AI items; allows up to 4 Language updates and 5 AI items. A run with too few qualifying Engineering/AI items reports the shortage instead of producing an underfilled issue.
- `reviews/YYYY-MM-DD.json`: evidence, source coverage, one LLM judge's decisions and scores, final Markdown hash, and the default-branch revision used for history. This is for the reviewer, not the email.
- `backlog.json`: eligible overflow to reconsider next week, after checking freshness and duplication again.

Preview bundles live under ignored `work/tech-bytes/YYYY-MM-DD/draft/`. Rerunning replaces the same unapproved draft and updates its existing branch/PR. A failed validation or review preserves the previous draft. Publishing copies the three outputs to the issue branch. A human reviews the PR, edits the Markdown, and merges it. Only newsletter Markdown on the default branch counts as approved history. Merging means “approved for this newsletter”; drafts and backlog entries do not count as sent. If an approved issue is never emailed, correct the approved history before the next run.

## Editorial quality review

Codex researches a candidate pool with reserves, then an LLM judge reviews it **once** for source support, relevance, concrete learning value, headline specificity, and repetition. Prefer a fresh-context Codex reviewer; where delegation is unavailable, record an explicit host-model self-review. No separate OpenAI API key is needed. The helper validates the judge's saved result; Python itself does not call an LLM.

Only accepted items can enter the final newsletter. If the judge drops weak items, accepted reserves fill their places; if fewer than 3 Engineering or 3 AI remain, the run reports the shortage rather than publishing. Reviews are tied to the exact candidates, evidence, catalog, and approved history, so a stale review cannot finalize changed input. There is no automatic judging loop. The [judge rubric](.agents/skills/tech-bytes/references/judge.md) defines the quality thresholds.

Copy the **rendered** Markdown from GitHub into Outlook and check links and spacing before sending. The layout deliberately uses simple headings and linked bullets; exact columns, typography, and Outlook rendering are not guaranteed. Email sending stays manual.

## Source policy

The [curated catalog](.agents/skills/tech-bytes/references/sources.json) includes engineering blogs, Java/Python/Rust/JavaScript sources, OpenAI and Anthropic engineering blogs and cookbooks, Hugging Face, SWE-bench, arXiv AI, and GitHub Trending. Only approved discovery pages may introduce repositories; their README may be read for grounding. Source approval does not make its claims independently verified: benchmarks keep their conditions, preprints are identified, and popularity is not inferred from stars alone.

Engineering can draw from the **past six calendar months**, including architecture, system design, tradeoffs, distributed systems, reliability, and scale. Learning value matters more than being published this week. Every pick must still be absent from approved newsletters and rechecked for the current issue. Languages and AI use the weekly window, with up to 28 days for revalidated backlog items. Older Engineering reads retain their original dates in the evidence report.

## Verify the helper

```text
python -m unittest discover -s tests -v
```

The helper validates source scope, dates, evidence fields, duplicate URLs/identities, and output size. Codex still has to read each source, verify its discovery chain and factual support, and compare stories across different URLs. Automated validation cannot establish factual grounding by itself.
