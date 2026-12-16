# Research agents

Use one focused prompt per task with [shared rules](prompts/common.md).
Discovery agents also receive the [discovery output contract](prompts/discovery-contract.md).
Individual item researchers do not receive that discovery schema.

| Agent | Responsibility | Prompt |
| --- | --- | --- |
| Engineering discovery | Index/archive leads and all eight SDLC coverage records | [Engineering](prompts/discover-engineering.md) |
| Languages discovery | Java, Python, Rust and JavaScript leads | [Languages](prompts/discover-languages.md) |
| AI discovery | AI leads and every assigned provider/source | [AI](prompts/discover-ai.md) |
| Individual item researcher | Original-page evidence for one assigned lead | [Item research](prompts/research-item.md) |
| Editorial judge | One review of the complete eligible pool and history | [Judge rubric](judge.md) |

Discovery agents return lightweight leads and coverage, not completed candidates.
Each lead receives a separate task with only its source, dates and matching backlog
entry. Keep each task's input and accepted/rejected result in its own artifact.
New leads may have unknown date/date_basis/kind; their item researcher resolves or
corrects these from original evidence. Backlog entries retain their original metadata.
If concurrency is unavailable, execute these same isolated tasks sequentially.

The coordinator combines results, resolves overlap, checks aggregate excerpt limits
and coverage, and prepares one review packet. Item acceptance is research completion,
not editorial approval. One global judge evaluates the eligible pool, including
reserves; no per-item judge loop. The shared helper alone finalizes the newsletter.

[sources.json](sources.json) defines approved discovery; [workflow.md](workflow.md)
documents schemas and publication. Do not inject that entire operational document,
other agents' candidates, or publication instructions into each research task.
