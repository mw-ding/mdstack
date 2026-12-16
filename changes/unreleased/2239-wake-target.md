---
type: added
issue: 2239
pr: 2264
date: 2026-12-15
box-skill: none
---

`mdstack watch` can nudge a window other than the coordinator's window 0: `runtime.options.wake_target` (or `--target`) names the tmux window, such as the M71 dispatcher, that gets the typed `wake: watcher` line. Unset keeps window 0. Every idle, dialog, owner-quiet, draft and batching guard applies at that window, and window 0 gets no watcher nudge. A missing target types nothing; the wakes stay pending in `wake/queue.jsonl` and the batch is retried each scan, never falling back to window 0. An empty `wake_target` is refused.
