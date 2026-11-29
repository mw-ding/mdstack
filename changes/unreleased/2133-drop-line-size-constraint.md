---
type: changed
issue: 2133
pr: 2134
date: 2026-11-28
box-skill: none
---

Planning no longer treats a ~100-line change size as a constraint. The build-issue prefaces in `docs/express-lane.md`, `docs/scheduling.md` and `docs/triage.md` drop "about 100 lines each", the doc-move principle 9 in `docs/README.md` keeps hunk ordering but calls line count information, never a reason to split. `AGENTS.md` review posture adds that change size alone is never a finding; scope creep and mixed concerns still are. The rule stays one PR per issue in logical commits.
