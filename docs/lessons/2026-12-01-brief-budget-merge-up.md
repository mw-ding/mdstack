---
title: A merge-up put the tmux coordinator brief 23 bytes over its bootstrap guard; procedures now move to on-demand companion files instead of trimming wording (#2185, #2187)
date: 2026-12-01
status: applied
source: M68 PRs #2187 (closes #2184) and #2185 (closes #2171), the U1 round-3 validation at 8324f10 and the reset round at 45d2343
---

# A merge-up overran a rendered brief's byte budget, 2026-12-01

## Move procedures out of a brief near its budget, not words

- **Date:** 2026-12-01
- **Source / evidence:** M68 tmux briefs under the bootstrap size guard
  (`test-crew-bootstrap.py`, 16384 bytes minus 1 KiB headroom). The
  synthesizer brief sat at 15354 of 15360 bytes, so #2184 (PR #2187) moved
  its land/train block to an on-demand runtime file before P1 and D1 could
  land. U1 (PR #2185) fit the coordinator brief by trimming one sentence;
  its merge-up took `main`'s longer wording back, and round-3 validation at
  `8324f10` found the brief 23 bytes over the guard, the only failure in
  full PR CI.
- **Finding:** Each branch fit the budget alone, and a wording trim made to
  fit was undone by the conflict resolution. A trim near the limit buys
  bytes that any later merge can take back, and it risks dropping a
  required condition, as D1's round 1 did.
- **Impact:** One extra member (#2184), one changes-requested validation
  and a reset round on #2185. Nothing wrong merged.
- **Fix:** Level 5, a pattern: a role procedure read only on a trigger
  moves to a rendered companion that the brief or the wake names as a
  required read, as `builder-fix.md` already did. #2187 added the
  synthesizer land companion and #2185 the coordinator upgrade companion,
  each byte-identical to the text it moved. The guard is unchanged.
- **Status:** applied: both companions are on `main`. No check requires
  the pattern, so it is not `encoded`.
- **Linked issue/PR:** #2184, #2187, #2171, #2185
