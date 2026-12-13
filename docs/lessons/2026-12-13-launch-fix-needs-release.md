---
title: The K1 fix for Claude Code's added-folder prompt merged mid-M69, yet later Claude Code launches still parked on it until a release (#2210, #2225)
date: 2026-12-13
status: open
source: M69 tracker #2208 coordinator asks, PR #2225 (closes #2210) and the S1 launch of #2207
---

# A launch-path fix reached the live crew only with a release, 2026-12-13

## Release a crew launch fix before relying on it

- **Date:** 2026-12-13
- **Source / evidence:** M69 coordinator asks on the tracker #2208 and on
  #2207. With Codex out of quota, builders and merge-train workers fell
  back to Claude Code, whose run-copy launch stopped at the "Adding a new
  directory" prompt. K1 (#2210, PR #2225) fixed the launch on `main`
  mid-milestone (merged 2026-12-13 12:47Z), but the crew launches from
  its installed release, so the merge-train 3 worker and the S1 builder,
  both launched after the merge, still parked on the same prompt.
- **Finding:** A fix to the crew's own launch path does not change the
  running crew until a release installs it. The milestone kept paying for
  the bug after its fix landed.
- **Impact:** Five owner asks on #2208 and #2207 to answer the prompt by
  hand, two of them after K1 merged; each parked window waited for the
  owner.
- **Fix:** Proposed: when a member fixes a crew-blocking launch or wake
  path, cut a patch release for it once it lands instead of waiting for
  the milestone's closing cut.
- **Status:** open: K1 is on `main` (PR #2225) but in no release yet, and
  no rule asks for an early patch release.
- **Linked issue/PR:** #2210, #2225, #2208
