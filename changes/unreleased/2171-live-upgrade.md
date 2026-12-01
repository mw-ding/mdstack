---
type: added
issue: 2171
pr: 2185
date: 2026-12-01
box-skill: none
---

Live upgrade: a running tmux crew now learns of a newer mdstack release and can upgrade in place at a quiet point. New `runtime.options.auto_upgrade` of `off`, `notify` (default) or `apply`; `apply` is tmux only and refused on `session`. `mdstack poll` reads the github `[install]` source's latest release at most hourly and queues one coordinator `upgrade-available` wake per newer version (deduplicated in `poll-state.json` across restarts), with `from`, `to`, `mode` and `breaking`; a major bump, a `**Breaking:**` entry or unreadable notes is `breaking=yes`, never applied and an owner ask. With `apply`, the coordinator runs the new `mdstack upgrade --version vX.Y.Z --yes --detach`, which re-runs outside the crew session (log `upgrade.log`), holds dispatch with `wake/upgrade.hold` (the scheduler defers with `upgrade-hold`), waits for a quiet point (no pause, handoff, land lock, open release cut or busy window), upgrades with the coordinator last, re-arms the watcher, removes the hold on every exit path and queues `upgrade-done` only after a successful reload. It upgrades only its own crew: no other project in the same `releases/` directory, and `releases/current` stays. A failure or wait timeout retries once; a retry after a written install with a failed reload reloads again instead of reporting `no changes`; after the second failure a changed install is rolled back to `from`, then `upgrade-failed` (with `install` and the log) drives one escalation. Each `upgrade-*` record's `read` names the rendered on-demand `runtime/coordinator-upgrade.md` procedure the coordinator reads on that wake, so the coordinator entry brief carries no upgrade rule and stays under its bootstrap size guard.
