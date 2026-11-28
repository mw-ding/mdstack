---
type: fixed
issue: 2072
pr: 2123
date: 2026-11-28
box-skill: none
---

The delivery probe no longer reads a busy Claude Code worker as idle. Current Claude Code drops `esc to interrupt` from its spinner line and cycles the spinner through `✳`, which the adapter's busy pattern left out, so roughly one probe in six of a mid-turn pane, queued steers included, saw only the `❯` composer and reported `idle`. The busy pattern now includes `✳`. The watcher also queues at most one `delivery … nudge` wake per message and run, so a pane flipping between busy and idle no longer wakes the pool lead on every flip; restart and escalate wakes are unchanged.
