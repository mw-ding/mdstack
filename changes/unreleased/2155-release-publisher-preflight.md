---
type: added
issue: 2155
pr: 2189
date: 2026-12-01
box-skill: none
---

Release publisher preflight: a new read-only `release-trigger.py preflight --pr <n>` mode lets the synthesizer check an open release cut before it lands. It reads the `RELEASE_OWNER` repository variable, the merging login and the cut PR's reviews and comments, prints one line naming the publisher, merging login, merge-ok author and publishing coordinator (`CREW_IDENTITY`), and exits 1, naming the fix, when the variable is unset or unreadable, the merging login is not `RELEASE_OWNER`, no merge-ok by it sits at the PR head or the release-issue linkage is wrong. It reuses the publish job's `approved()` and `release_issue()` checks, so it refuses only what `release.yml` would refuse after landing; the 8.4.0 cut (#2153) merged and then failed to publish twice for this reason. The synthesizer merge gate runs it for cut PRs only and blocks on exit 1 with `blocked: #<n> <head-sha> release-preflight`; `release.yml` and its checks are unchanged.
