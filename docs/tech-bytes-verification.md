# Tech Bytes verification record

Observed: 2026-12-16. Version: 0.5.0. **v1 acceptance remains incomplete.**
Implementation tests, live service checks and human acceptance are distinguished below.
No production newsletter was published, no PR was merged, and no email was sent.

## Implementation and reproducible checks

The Codex skill and standalone `agent.py` use the same catalog, research/schema
guidance, judge rubric, `prepare_review`, `finalize`, selection and artifact writer.
`runtime.py` provides runtime/repository protocols, a Codex file bridge and bounded
per-item execution after section discovery. Focused agent modules/prompts separate
discovery, individual story research and editorial review. `providers.py` implements OpenAI Responses with domain-filtered
web search and original-page read checks. `repository.py` snapshots remote
default-branch Markdown/backlog and provides explicitly requested draft publication.

Tests cover editable provider coverage; gaps without provider quotas; eight SDLC
stages; case-study classification; model versions, attribution and evaluation
conditions; qualifications preserved after judging; missing research tools/read
evidence; one judge invocation; equivalent artifacts for identical adapter inputs;
same-date replacement; stale history/concurrent-head detection; failure preservation.
External model responses in these tests are synthetic, not evidence of live LLM access.

The Git integration test uses a disposable local bare remote and synthetic `gh`
responses. It exercises real snapshot/fetch/commit/push/readback, draft-PR arguments,
same-branch reruns and PR reuse. It writes a simulated human-approved snapshot to
that disposable default branch and confirms the next selection skips six approved
stories while reconsidering overflow. This does **not** prove a live GitHub lifecycle
or human approval. No real repository merge occurs.

```text
python -m unittest discover -s tests -v
python .agents/skills/tech-bytes/scripts/newsletter.py --version
python .agents/skills/tech-bytes/scripts/agent.py --help
git diff --check
```

The Git integration test needs permission to create temporary local repositories.
The sandbox initially blocked `git init`; the suite passed with that permission.
The 0.4.0 baseline passed 66 tests, including the original 44 helper tests and the pending consulting-relevance test.
Relevance score handling is not proof of qualitative LLM correctness, and fixture
tests do not establish actual subagent execution.

All 79 tests passed after the 0.5.0 refactor, including the disposable Git lifecycle.
The added tests cover one worker per distinct lead; source/identity
isolation; narrowly scoped prompts; bounded overlap and deterministic join order;
separate task/result/error files; rejected and failed workers; prepare-only plus
matching review replay; and resolving missing dates/classification from original
pages while protecting backlog metadata. See [agent architecture](tech-bytes-agents.md).
This refactor makes no new live API call; the earlier authentication result below
remains the latest live evidence.

## Live model access and cost

```text
python .agents/skills/tech-bytes/scripts/agent.py --config docs/standalone-config.example.json --check-model --work work/tech-bytes/verification/model-check
```

Credential presence was checked without displaying its value; `.env.local` is ignored
and untracked. The sandbox initially blocked network access. The authorized external
retry reached OpenAI and returned **HTTP 401**. No successful model response, research
run or live judge result was obtained. Model access remains unverified and
representative cost is unavailable. Correct the credential through secure setup and
rerun the model check before a full run. Never put a key in a tracked file.

`run.json` records actual returned model IDs, usage and web tool counts when available.
Cost is null without configured rates. Each `rates[returned_model_id]` entry needs
`input_per_million`, `cached_input_per_million`, `output_per_million`, and
`web_search_per_thousand` in USD; retain the pricing date/source in the config.
Estimates are not invoices. No pricing was guessed for this run.

Implementation references: [Responses API](https://developers.openai.com/api/reference/resources/responses/methods/create)
and [web search](https://developers.openai.com/api/docs/guides/tools-web-search).
The example model is configurable; HTTP 401 establishes no model entitlement.
A second live provider is not required for v1.

## Catalog access and ingestion audit

[source-audit-2026-12-16.json](source-audit-2026-12-16.json) records all 20 approved
sources, their URLs, observation date, access, ingestion status and blockers. All
indexes were requested through Codex web: 19 returned readable indexes and Chrome
returned a partial shell without usable listings. Robots URLs were requested for
every distinct host; several were inaccessible. This audit is not a completed
issue's coverage report. Unknown/blocked ingestion becomes failed coverage in a run.

- The verified OpenAI release index is [news](https://openai.com/news/);
  `/news/releases/` failed, so the catalog uses the verified index.
- [x.ai/news](https://x.ai/news) redirected to the verified
  [SpaceX Super Intelligence news index](https://spacexsi.com/news/).
  The catalog explicitly records that official target.
- [Cloudflare robots](https://blog.cloudflare.com/robots.txt) explicitly permits
  AI input on public content while excluding administrative, preview and fragment paths.
- [Meta robots](https://ai.meta.com/robots.txt) has an express-permission notice
  for automated collection. The audit blocks automated ingestion pending verification.
- [Netflix](https://netflixtechblog.com/robots.txt), [GitHub](https://github.com/robots.txt)
  and [arXiv](https://arxiv.org/robots.txt) specify crawler/path or rate restrictions.
  Tool compliance and applicable terms need confirmation. Other unresolved cases are
  recorded individually. Accessibility alone is not permitted-ingestion acceptance.

[source-samples-2026-12-16.json](source-samples-2026-12-16.json) contains three short
original-page-grounded examples for schema/classification review, **not a newsletter**:

- Engineering: [Uber's Vibe implementation](https://www.uber.com/us/en/blog/ai-vibe-coding/)
  uses staging and headless-browser verification before publishing. The concrete
  mechanism supports Engineering classification and coding/testing/deployment/
  maintenance stages. Productivity estimates are not independently verified.
- Languages: [Python abi3t](https://blog.python.org/2026/12/abi3t/) concerns extension
  ABI compatibility and source-change tradeoffs rather than generic tooling.
- AI: [GPT-6.3 Astra's release](https://openai.com/index/introducing-gpt-6-3-astra/)
  describes audio/video processing. The sample records exact version, vendor
  attribution and caveats without a comparative ranking claim.

These samples require ingestion clearance, approved-history checks and one real
judge pass before selection. They do not satisfy the publication minimums.

## Remaining GitHub acceptance

`gh` was not found. This coding request did not request publishing a real issue, so
no live branch/PR was created. After model access and ingestion are resolved:

1. Produce a local preview in each mode; inspect the generated Markdown and report.
2. Explicitly request publication. Record draft PR URL, default SHA, draft SHA and
   readback of exactly the newsletter, reviewer JSON and backlog.
3. Request a same-date rerun; verify reuse of the branch/PR and output readback.
4. Induce a validation/judge shortage and compare hashes to prove prior output is
   preserved. Do not automatically retry the judge.
5. Make a human edit after the recorded draft head. Verify publication blocks on
   conflict; re-read changes before a new user-requested invocation.
6. Have a **human** merge. On the next run, retain evidence that approved URLs and
   identities are skipped and eligible overflow is reconsidered.

The agent never performs the merge or sends email. Local tests do not replace these
live observations. Record actual URLs, revisions, dates and pass/fail results here.

## Remaining Outlook and screenshot acceptance

Pending human verification; Outlook version and the reference screenshot were not supplied.
After a real reviewed issue exists, a human copies **rendered GitHub Markdown** into
the intended Outlook build and records version/platform, headings, spacing, every
clickable link, wrapping problems and corrections. If the screenshot becomes
available, separately compare dimensions and visible layout. Title/word caps alone
do not establish visual equivalence.
