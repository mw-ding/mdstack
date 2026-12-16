---
title: D1's merge-up left its round-1 render finding open, so round 2 only re-confirmed it and the fix landed in round 3 of 3 (#2240, #2253)
date: 2026-12-16
status: open
source: M71 PR #2253 (closes #2240), its round-1 validation at 11b7694, merge-up at 5e061fa, round-2 verdict and round-3 fix at 687f528
---

# A merge-up with a red finding still open spent a review round, 2026-12-16

## Fix open findings in the push that merges up

- **Date:** 2026-12-16
- **Source / evidence:** M71 PR #2253 (D1, closes #2240). Round-1
  validation at `11b7694` found `test-crew-render.py` failing two tests,
  because the new `dispatcher-lead.md` template rendered without a golden
  fixture or core-memory entry. Main then moved (#2241 landed), and the
  next push at `5e061fa` was a merge-up that resolved a
  `test-tmux-briefs.py` conflict but left the finding open, as its note
  said. The round-2 delta review re-confirmed the same finding. The fix
  came at `687f528`, and round 3 passed.
- **Finding:** A merge-up push started a new review round, even though it
  left the open red finding untouched. That round could only restate the
  finding.
- **Impact:** One of D1's three capped rounds was spent re-confirming a
  known finding; D1 passed at the cap, with no round left for a later
  finding.
- **Fix:** Proposed: when a builder merges up while a red finding is open,
  it fixes that finding in the same push, or the merge-up waits for the fix
  round, so a review round never starts on a head that still carries a
  known red finding.
- **Status:** open: no rule on `main` asks a merge-up to carry open
  findings' fixes; this lesson only proposes it.
- **Linked issue/PR:** #2240, #2253
