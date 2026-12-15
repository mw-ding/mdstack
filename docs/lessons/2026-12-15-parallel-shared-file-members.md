---
title: M70's parallel members edited files that other members also changed, so a merge train dropped two of them and each needed more merge-ups and rechecks (#2252, #2255, #2256)
date: 2026-12-15
status: open
source: M70 PRs #2252 (closes #2233), #2255 (closes #2235) and #2256 (closes #2234), their merge-up notes and verdicts, and the S1 sync of #2237
---

# Parallel members on one file paid at landing, 2026-12-15

## Plan an integration order for parallel members that share a file

- **Date:** 2026-12-15
- **Source / evidence:** The M70 spec let O1, Q1, W1 and D1 build in
  parallel after S0 and left overlapping edits to merge-ups, beside M71
  members on the same files. Q1 (PR #2256) and W1 (PR #2255) both changed
  `environments/terminal/crew.d/watch.py`, `core/crew-config.py` and
  `test-crew-config.py`. O1 (PR #2252) clashed with M71's #2241 and #2253
  on the test lists of rendered coordinator files. Merge train 6 landed Q1
  and dropped O1 and W1 for conflicts. O1 took three merge-ups, each with
  a recheck. W1 took two; the second brought in Q1 and added the combined
  quiet/hold tests that W1 AC3 had left to whichever member landed second.
  Its recheck asked for guard controls, and W1 needed a round 2.
- **Finding:** Members that may build in parallel still land in some
  order. When two of them edit the same function or fixture, the one that
  lands second redoes integration work after review, and the work they
  share (here the combined tests) has no clear owner until landing.
- **Impact:** Five merge-ups with rechecks, a train drop for two members,
  one changes verdict and a round 2 on W1. Nothing wrong merged.
- **Fix:** Proposed: when an S0 lets members that edit the same file
  build in parallel, name which member lands first and give the other
  member the shared tests and the integration up front.
- **Status:** open: no planning rule asks for this.
- **Linked issue/PR:** #2233, #2234, #2235, #2252, #2255, #2256, #2241, #2253, #2237
