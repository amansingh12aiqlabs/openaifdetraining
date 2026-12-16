# Tech Bytes agent responsibilities

Version 0.5.0 separates discovery, individual story research and editorial judgment.
The coordinator owns orchestration and deterministic validation; prompt files contain
only the instructions needed by their role.

```mermaid
flowchart TD
    C[Coordinator: catalog, dates, approved history] --> D[Engineering discovery]
    C --> L[Languages discovery]
    C --> A[AI discovery]
    D --> U[Validate and deduplicate leads]
    L --> U
    A --> U
    U --> I1[Item agent: one story]
    U --> I2[Item agent: one story]
    U --> IN[Item agent: one story]
    I1 --> J[Join candidates and research findings]
    I2 --> J
    IN --> J
    J --> P[Prepare shared review packet]
    P --> R[One editorial judge]
    R --> F[Validate, finalize and read back]
```

## Modules and prompts

| Responsibility | Module | Prompt |
| --- | --- | --- |
| Section discovery | `scripts/agents/discovery.py` | Separate `discover-engineering.md`, `discover-languages.md`, `discover-ai.md` |
| Individual story research | `scripts/agents/item.py` | `research-item.md` |
| Combined editorial judgment | `scripts/agents/editorial.py` | `judge.md` |
| Prompt composition | `scripts/agents/prompts.py` | Shared rules; discovery contract only for discovery agents |
| Dispatch, join and artifact lifecycle | `scripts/runtime.py` | No embedded editorial prose |
| Model transport and read evidence checks | `scripts/providers.py` | No role-specific prompts |

Paths above are relative to `.agents/skills/tech-bytes/`. The
[prompt index](../.agents/skills/tech-bytes/references/research.md) links each prompt.

Discovery sees its assigned source entries, dates, matching backlog and approved
identities. It returns coverage and lightweight leads. Item research sees exactly
one lead/source, dates and its matching backlog entry; it receives neither the
entire catalog, publication workflow nor other workers' candidates. Each standalone
item invocation is a separate Responses request with no shared conversation.

A lead includes `source_id`, `url`, `discovery_url`, `key`, `kind`, `date`,
`date_basis` and boolean `carried_over`. A new lead's date/date_basis/kind can be null
when the index does not establish them. The item worker resolves or corrects those
fields from the original evidence; actual backlog dates/classification remain locked.
Source, URLs, key and carryover identity are always fixed. If reading the article
disproves the story identity or discovery chain, the worker rejects the lead rather
than replacing it. Accepted results still need editorial review.

```json
{"status": "accepted", "candidate": {"...": "one full candidate"}}
```

```json
{"status": "rejected", "note": "A concise source-grounded deficiency, at most 400 characters"}
```

## Separate artifacts

```text
work/tech-bytes/YYYY-MM-DD/
  research/<run-id>/
    discovery/engineering/task.json
    discovery/engineering/result.json
    discovery/languages/...
    discovery/ai/...
    items/<stable-id>/task.json
    items/<stable-id>/result.json
    items/<stable-id>/error.json  # only if that worker fails
    manifest.json
  candidates.json              # derived input for the shared validator
  review-packet.json
  judge.json
  draft/...
```

Stable IDs are the first 24 hex characters of the shared digest over the normalized
source ID, identity key and URL; use `agents.item.identity` rather than reimplementing
the algorithm. Every rerun archives a fresh set of research artifacts. The host file
adapter consumes explicit per-item files and never falls back to an older aggregate.
The delivered newsletter remains one compact issue; splitting research does not
fragment its final presentation or change the three published artifact formats.

## Execution and failures

Standalone `max_workers` defaults to 3 and accepts 1–8. Setting 1 runs the same
individual agent tasks sequentially. The coordinator joins results in discovery
order, so completion timing does not alter selection. Each usage record includes an
agent ID. Codex delegates discovery and each item through host subagents when
available, or records an explicit sequential fallback.

Unsupported evidence is an explicit rejection; it is omitted and included in review
findings. Missing files, malformed outputs, wrong assignments and tool/model failures
block finalization and preserve the prior valid draft. There is no hidden retry.
All workers finish before one global judge evaluates the eligible pool and reserves.
Source/date rules, aggregate excerpt limits, matching review hashes, minimum counts,
safe reruns and human approval remain enforced by the shared helper.

`--prepare-only` supports host review without a circular dependency: collect files,
prepare a packet, save one matching judge result, then replay the same host files
without that flag. The replay rechecks default-branch history before finalization.

Tests exercise dispatch counts, assignment isolation, thin prompts, bounded overlap,
deterministic join, separate files, rejected/failed workers, prior-draft preservation
and prepare-only/finalize. These are offline tests, not a claim of successful live
API execution; the earlier authentication blocker remains separately recorded in
[verification](tech-bytes-verification.md).
