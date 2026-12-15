---
type: added
issue: 2236
pr: 2254
date: 2026-12-15
box-skill: none
---

`mdstack route` now absorbs informational records into `wake/digest.jsonl` instead of waking the coordinator: a triage sweep's `done:`, typed `main-green` and `release-published` records, stale wakes for removed runs, and transient source errors below the failure threshold. The next real wake carries a single summary, counted by class with refs and tracked across restarts by `wake/digest.cursor`. Unknown or unconfirmed records still wake.
