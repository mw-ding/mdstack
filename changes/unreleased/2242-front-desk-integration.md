---
type: added
issue: 2242
pr: 2266
date: 2026-12-15
box-skill: none
---

Wire M71's front desk / dispatcher split into the tmux runtime behind `runtime.options.wake_target = "dispatcher-lead"`, so the watcher's wakes go to the dispatcher lead's window and never to window 0. Leaving it unset keeps today's single coordinator. With the split, `mdstack up` and `mdstack restart ash` run window 0 from the front-desk brief with its own durable inbox and receipts, and `mdstack up` ensures the dispatcher lead in window 4. Bootstrap points the coordinator skill and launch line at the front-desk brief and self-tests both split briefs. `mdstack up --team` refuses the split before startup, since it is single-project. Both split briefs carry the coordinator's core memory. A dispatcher ask resent to window 0 before the front desk marks it `done:` keeps its id, so a lost receipt or a restart never creates a second owner ask. The tmux runtime and multi-device docs cover authority, primary-host placement, the channel, ownership and recovery.
