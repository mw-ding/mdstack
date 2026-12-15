---
type: changed
issue: 2233
pr: 2252
date: 2026-12-15
box-skill: none
---

The tmux coordinator answers owner input, even mid-turn, before ordinary wake
records, acknowledges first and delegates long owner tasks. Only the M70
urgent classes (main red, dialog, quota, ask deadline) go first, listed once
in a shared coordinator policy. To keep the entry brief within its size
budget, the owner-ask and merge-ok recording rules move unchanged into an
on-demand procedure, `coordinator-ask.md`.
