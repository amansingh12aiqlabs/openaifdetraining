# Tech Bytes

A locally invoked **Codex skill** that researches approved engineering, programming-language, and AI sources, then prepares a compact weekly Markdown newsletter. Security is outside this first version.

## Try it in Codex

1. Clone this repository and open its folder as a Codex project.
2. Give Codex access to web research and repository files. Python 3.10+ runs the included helper; it has no third-party dependencies.
3. Start a chat in that project:

```text
Use $tech-bytes to create a local preview for this week. Do not push yet.
```

If the skill is not shown, start a fresh chat or explicitly ask Codex to read `.agents/skills/tech-bytes/SKILL.md` and follow it. Repository-scoped discovery is documented in the [Codex skills guide](https://developers.openai.com/codex/skills/).

To publish after previewing:

```text
Use $tech-bytes to publish this week's prepared draft to a branch and open a pull request in amansingh12aiqlabs/openaifdetraining.
```

Use an authenticated GitHub connector, or Git plus the GitHub CLI, for publishing. The skill uses the model and tools already available in Codex; it needs no separate OpenAI API key. It is a Codex skill, not an OpenAI Platform API deployment.

## What gets produced

- `newsletters/YYYY-MM-DD.md`: up to 12 clickable headlines, no authors or prose summaries, across Engineering, Languages, and AI. Default allocation: 3 / 4 / 5. Shorter issues are fine.
- `reviews/YYYY-MM-DD.json`: evidence, source coverage, selection decisions, and the default-branch revision used for history. This is for the reviewer, not the email.
- `backlog.json`: eligible overflow to reconsider next week, after checking freshness and duplication again.

Preview bundles live under ignored `work/tech-bytes/`. Publishing copies the three outputs to an issue branch. A human reviews the PR, edits the Markdown, and merges it. Only newsletter Markdown on the default branch counts as approved history. Merging means “approved for this newsletter”; drafts and backlog entries do not count as sent. If an approved issue is never emailed, correct the approved history before the next run.

Copy the **rendered** Markdown from GitHub into Outlook and check links and spacing before sending. The layout deliberately uses simple headings and linked bullets; exact columns, typography, and Outlook rendering are not guaranteed. Email sending stays manual.

## Source policy

The [curated catalog](.agents/skills/tech-bytes/references/sources.json) includes engineering blogs, Java/Python/Rust/JavaScript sources, OpenAI and Anthropic engineering blogs and cookbooks, Hugging Face, SWE-bench, arXiv AI, and GitHub Trending. Only approved discovery pages may introduce repositories; their README may be read for grounding. Source approval does not make its claims independently verified: benchmarks keep their conditions, preprints are identified, and popularity is not inferred from stars alone.

## Verify the helper

```text
python -m unittest discover -s tests -v
```

The helper validates source scope, dates, evidence fields, duplicate URLs/identities, and output size. Codex still has to read each source, verify its discovery chain and factual support, and compare stories across different URLs. Automated validation cannot establish factual grounding by itself.
