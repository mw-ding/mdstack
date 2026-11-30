---
type: added
issue: 2143
pr: 2147
date: 2026-11-29
box-skill: none
---

Usage limits on every team session, not only workers: the watcher reads the reset time from a harness's own quota line (`try again at 3:45 AM`, `resets in 1 day`, `resets 3pm (America/Los_Angeles)`; `[runtime] timezone` when the line names no zone) and writes `quota/<window>.json` with `{engine, account, detected_at, resets_at, source_line}`. One detection marks every session on that engine's account `quota-wait`, and spawn, restart and lead relaunch skip that engine until its reset. A pool or synthesizer lead out of quota relaunches at once on the next default-order engine with its inbox carried over, or waits until the reset (an unknown one retries every 15 minutes, doubling, capped at 5 hours), then relaunches by itself and re-delivers its unfinished inbox: one `quota` wake per stall and one `quota-resumed` wake. `mdstack schedule summary` lists sessions in `quota-wait`, and the scheduler treats a lead in `quota-wait` as down. Lead records now carry their engine and model.
