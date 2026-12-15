---
type: added
issue: 2234
pr: 2256
date: 2026-12-15
box-skill: none
---

Add the watcher's owner-quiet window: the tmux coordinator stamps `wake/owner.ts` at each owner turn, and `mdstack watch` holds ordinary wakes for `runtime.options.owner_quiet` seconds after it (default 300, `0` off, `--owner-quiet` overrides). The records stay durable in the queue meanwhile. Main red, dialog, quota and ask-deadline wakes bypass only this delay, and a missing, unreadable, malformed or future stamp holds nothing. Before every typed nudge the watcher now also probes the coordinator's input line. An owner draft or an unreadable probe gets nothing typed, and the batch is retried until the draft clears. A harness whose adapter declares no composer is typed into as before. `owner_quiet = 0` now also resolves, where the profile check had refused it.
