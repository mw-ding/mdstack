---
type: fixed
issue: 2061
pr: 2110
date: 2026-11-28
box-skill: none
---

Builder brief: the build pass and the fix-round procedure now name the three proof forms the route `PROOF` check accepts (a fenced block, an attachment URL or `N/A — because …`) and say inline backticks alone fail it. #2047 and #2060 each stalled in review on inline-only proof until a coordinator steer. To keep the session builder brief inside its 16384-byte budget, its setup, scratch-file and closing lines are tightened with no rule change. The check itself is unchanged.
