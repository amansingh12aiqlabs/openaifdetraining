# Tech Bytes in Codex chat

For requests to generate, regenerate, or publish Tech Bytes, read the current repository's `.agents/skills/tech-bytes/SKILL.md` and run its helper. Do not answer with a newsletter composed directly in chat or rely on an older installed copy of the skill.

The required path is: research -> prepare review packet -> one LLM judge pass -> finalize with the judge result -> read the generated Markdown -> show its file/PR link. The CLI refuses final output without a matching judge result and at least 3 Engineering and 3 AI items. If the tools or source access are unavailable, report the blocker instead of producing a plausible-looking newsletter.

Reruns replace the same unapproved dated draft and reuse its branch/PR. Approved newsletters on the default branch remain the deduplication history. Do not send emails or merge PRs.
