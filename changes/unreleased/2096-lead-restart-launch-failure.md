---
type: fixed
issue: 2096
pr: 2163
date: 2026-11-30
box-skill: none
---

A pool lead's restart is spent only when its window is created. `mdstack lead
ensure` used to write the lead record with the incremented restart count before
`tmux new-window` ran, so a launch that failed with no tmux server left a
missing lead with one restart already spent, blocked until an owner-directed
repair. The record is now written once the window exists, so a failed launch
keeps the prior count and the next healthy launch makes the one crash restart.
