---
type: added
issue: 2235
pr: 2255
date: 2026-12-15
box-skill: none
---

`mdstack watch` batches coordinator wakes: retained records wait as one batch for `runtime.options.wake_hold` seconds (default 60, `0` delivers at once; `--wake-hold` overrides it) from the batch's first record, so a burst drains in one coordinator turn. Later records join without moving the start, the start survives a watcher restart in `wake/watch-state.json`, a drained queue consumes the batch, and an urgent record (a `main red` status line, `dialog`, `quota`, `ask`) delivers it at once while every idle, dialog and other delivery guard still applies.
