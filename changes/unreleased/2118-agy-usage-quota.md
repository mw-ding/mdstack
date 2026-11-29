---
type: added
issue: 2118
pr: 2140
date: 2026-11-29
box-skill: none
---

Antigravity (agy) usage and quota readout: the adapter declares `QUOTA`, `agy`'s own usage-limit line (the Pro login's 5-hour and weekly limit, shared across the family group, or an API-key or Cloud quota), so a run showing it probes `quota` and `mdstack restart` moves it once to the next engine in its role's order, and `TRANSIENT`, its retried 429 or 5xx line and retry countdown, each anchored so tool output, diffs and quoted text never match. No usage reader: `agy` 1.5.19 keeps no token log, so `run-usage.py` prints `tokens n/a` for an `antigravity` run. The agy runtime spec's G4 section records option 3 and this finding. Line wording stays unverified until the M66 live smoke.
