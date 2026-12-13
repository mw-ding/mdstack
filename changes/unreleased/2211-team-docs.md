---
type: fixed
issue: 2211
pr: 2224
date: 2026-12-12
box-skill: none
---

Team files accept the docs-pass opt-in under `[team.docs]` and as a per-repo `docs` table in `[repos.<name>]`, which overrides the team defaults key by key, with the same validation and defaults as a project profile's `[docs]`. Researcher briefs include `--label docs:log` when creating the docs log issue.
