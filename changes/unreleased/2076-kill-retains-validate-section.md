---
type: fixed
issue: 2076
pr: 2124
date: 2026-11-28
box-skill: none
---

`mdstack kill` without `--discard`, and every internal reclaim that calls it, now moves a validate run's finished section and its round `-verdict` file under `retained/reviewer/` with the run's start time as suffix before removing the run. A same-named respawn of the validate pass reused the section's path and deleted the earlier run's passing validation. `--discard` still deletes both files, and review-file retention is unchanged.
