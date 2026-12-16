# Discovery output contract

- `coverage`: exactly every assigned source ID, each with `status` (checked,
  empty, failed), `note`, `observed_on`, `ingestion` (permitted, blocked, unknown),
  and `ingestion_note` stating access method and permission basis. Unknown/blocked
  ingestion requires failed coverage. Empty means no eligible lead.
- `leads`: one object per distinct story with `source_id`, `url`, `discovery_url`,
  `key`, `kind`, `date`, `date_basis`, and boolean `carried_over`; optional
  `title_hint`. Kinds: article, model-release, model-comparison, sdlc-case-study.
  Use stable lowercase identities: repo:owner/name, release:provider:version, or
  story:publisher:topic. Ground identity and URLs in the approved discovery page.
  For new leads, `date`, `date_basis`, and `kind` may be null when the index does
  not establish them. Do not guess or omit a promising lead merely because this
  metadata is unknown; its item researcher will resolve it from original evidence.
  Actual carried-over backlog entries retain their original date, date_basis and kind.
  A known `date_basis` is published, updated, or discovered. Use the exact approved index
  when the source has `require_discovery`; never broaden its article prefixes.
- Only Engineering discovery also returns `sdlc_coverage` as specified in its task.
