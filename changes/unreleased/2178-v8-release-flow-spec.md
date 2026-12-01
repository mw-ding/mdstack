---
type: added
issue: 2178
pr: 2181
date: 2026-12-01
box-skill: none
---

Release flow and live upgrade spec: a new `docs/specs/v8-release-flow.md` opens M68. It records the settled design, named paths and numbered ACs for each member (a crew-side preflight of the release publisher, merging account and merge-ok author before a cut lands; body files written with the file tool and deleted by a separate simple `rm`, so no chained heredoc trips the Claude Code safety dialog; release detection with one `upgrade-available` wake per version and an opt-in `runtime.options.auto_upgrade` of `off`, `notify` (default) or `apply`, whose detached upgrade waits for a quiet point and never auto-applies a Breaking or major release; and an informational size meter with no cap or gate), the member order D1→M1 and the closing slice S1. The portable spec gains an M68 status table and the docs index a row. The findings buffer applies the three bumps accepted on #2173: complete action contract 24 → 25 (#2172), production-path consumer coverage 18 → 19 (#2165) and evidence keyed on incidental prose 4 → 5 (#2161).
