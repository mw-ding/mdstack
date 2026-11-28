---
type: fixed
issue: 2075
pr: 2111
date: 2026-11-28
box-skill: none
---

The tmux reviewer brief now matches the validation-skip rules `mdstack verdict` enforces: only the review session records an eligible skip, writing the skipped Validation section into its review file. Under `behaviour` a skip is eligible only when every changed path is Markdown under `docs/`, so a `changes/` fragment makes it ineligible. A dispatched validate session always runs bounded validation. The reviewer lead no longer starts a validate pass after a review file that recorded a skip. Eligibility and actor rules are unchanged.
